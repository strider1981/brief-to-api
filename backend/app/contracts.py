import copy
from typing import Any
import json
import re
import subprocess
import tempfile
from pathlib import Path
from openapi_spec_validator import validate as validate_openapi
from .config import ROOT, settings

LIMITATION = "Stateless mock: responses are examples. Authentication, persistence, availability checks and other business rules are not executed."


def scalar(field):
    if field.type == "integer":
        return int(field.example)
    if field.type == "number":
        return float(field.example)
    if field.type == "boolean":
        if field.example.lower() not in ("true", "false"):
            raise ValueError(f"{field.name}: boolean example must be true or false")
        return field.example.lower() == "true"
    return field.example


def render(design, draft):
    entities = {e.name: e for e in design.entities}
    if len(entities) != len(design.entities):
        raise ValueError("Duplicate entity names")
    schemas: dict[str, Any] = {}
    for entity in design.entities:
        if len({f.name for f in entity.fields}) != len(entity.fields):
            raise ValueError("Duplicate entity field names")
        props = {f.name: dict(type=f.type, description=f.description, example=scalar(f)) for f in entity.fields}
        schema = dict(type="object", properties=props)
        required = [f.name for f in entity.fields if f.required]
        if required:
            schema["required"] = required
        schemas[entity.name] = schema
    spec: dict[str, Any] = dict(
        openapi="3.1.0",
        info=dict(title=design.title, version="1.0.0", description=design.description + "\n\n" + LIMITATION),
        servers=[{"url": f"http://127.0.0.1:{settings.mock_port}"}],
        paths={},
        components={"schemas": schemas},
        tags=[{"name": n, "description": f"Operations on {n} records"} for n in entities],
        **{"x-business-rules": [r.model_dump() for r in draft.requirements if r.kind == "rule"]},
    )
    ids = {r.id for r in draft.requirements}
    for index, op in enumerate(design.operations):
        if op.entity not in entities:
            raise ValueError(f"Unknown entity {op.entity}")
        if not set(op.requirement_ids).issubset(ids):
            raise ValueError("Operation references an unknown requirement")
        path_item = spec["paths"].setdefault(op.path, {})
        if op.method in path_item:
            raise ValueError("Duplicate method/path pair")
        entity = entities[op.entity]
        sample = {f.name: scalar(f) for f in entity.fields}
        response_schema: dict[str, Any] = {"$ref": f"#/components/schemas/{op.entity}"}
        list_response = op.method == "get" and "{" not in op.path
        if list_response:
            response_schema = {"type": "array", "items": response_schema}
        success: dict[str, Any] = {"description": "Successful response"}
        if op.success_status != 204:
            success["content"] = {
                "application/json": {
                    "schema": response_schema,
                    "examples": {"success": {"value": [sample] if list_response else sample}},
                }
            }
        operation: dict[str, Any] = dict(
            operationId=f"{op.method}_{op.entity.lower()}_{index + 1}",
            summary=op.summary,
            description=op.description + "\n\n" + LIMITATION,
            tags=[op.entity],
            responses={str(op.success_status): success},
            **{"x-requirement-ids": op.requirement_ids},
        )
        for code, message in [
            ("400", "Invalid request"),
            ("404", "Record not found"),
            ("409", "Business-rule conflict (documented example only)"),
        ]:
            operation["responses"][code] = {
                "description": message,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {"message": {"type": "string"}},
                            "required": ["message"],
                        },
                        "examples": {"error": {"value": {"message": message}}},
                    }
                },
            }
        names = re.findall(r"\{([^}]+)\}", op.path)
        if names:
            operation["parameters"] = [
                dict(name=n, **{"in": "path"}, required=True, schema={"type": "string"}, example="demo-001")
                for n in names
            ]
        if op.request_fields:
            if op.method in ("get", "delete"):
                raise ValueError("GET/DELETE cannot declare a request body in this subset")
            props = schemas[op.entity]["properties"]
            if not set(op.request_fields).issubset(props):
                raise ValueError("Request refers to an unknown field")
            body_schema = {
                "type": "object",
                "properties": {k: props[k] for k in op.request_fields},
                "additionalProperties": False,
            }
            required = [f.name for f in entity.fields if f.required and f.name in op.request_fields]
            if required and op.method != "patch":
                body_schema["required"] = required
            if op.method == "patch":
                body_schema["minProperties"] = 1
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {"schema": body_schema, "example": {k: sample[k] for k in op.request_fields}}
                },
            }
        path_item[op.method] = operation
    covered = {r for op in design.operations for r in op.requirement_ids}
    missing = [r.id for r in draft.requirements if r.kind == "operation" and r.id not in covered]
    if missing:
        raise ValueError(f"Uncovered operation requirements: {missing}")
    return spec


def references_safe(value):
    if isinstance(value, dict):
        if "$ref" in value and not str(value["$ref"]).startswith("#/"):
            return False
        return all(references_safe(v) for v in value.values())
    if isinstance(value, list):
        return all(references_safe(v) for v in value)
    return True


def validate(spec):
    findings = []
    if not references_safe(spec):
        return [{"severity": "error", "check": "references", "message": "External references are forbidden"}]
    try:
        validate_openapi(spec)
    except Exception as exc:
        findings.append({"severity": "error", "check": "openapi", "message": str(exc)[:1800]})
    cli = ROOT / "node_modules/@stoplight/spectral-cli/dist/index.js"
    if not cli.exists():
        findings.append(
            {
                "severity": "error",
                "check": "spectral",
                "message": "Install root Node dependencies before generating contracts.",
            }
        )
        return findings
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=settings.data_dir) as tmp:
        path = Path(tmp) / "openapi.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        result = subprocess.run(
            [
                settings.node_binary,
                str(cli),
                "lint",
                str(path),
                "-r",
                str(ROOT / "tooling/spectral.yaml"),
                "-f",
                "json",
                "--quiet",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=35,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            entries = json.loads(result.stdout or "[]")
            findings.extend(
                dict(
                    severity="error" if x.get("severity", 0) == 0 else "warning",
                    check=str(x.get("code")),
                    message=x.get("message", ""),
                    path=x.get("path", []),
                )
                for x in entries
            )
            if result.returncode not in (0, 1) or (result.returncode and not entries):
                raise ValueError("Spectral failed to execute")
        except (ValueError, TypeError):
            findings.append(
                {
                    "severity": "error",
                    "check": "spectral",
                    "message": "Spectral did not return a usable validation report.",
                }
            )
    return findings


def differences(old, new, path=""):
    result = []
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(old.keys() | new.keys()):
            p = f"{path}/{key}"
            if key not in old:
                result.append({"kind": "added", "path": p})
            elif key not in new:
                result.append({"kind": "removed", "path": p})
            else:
                result.extend(differences(old[key], new[key], p))
    elif old != new:
        result.append({"kind": "changed", "path": path, "before": copy.deepcopy(old), "after": copy.deepcopy(new)})
    return result
