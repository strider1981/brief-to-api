from typing import Any
import hashlib
import json
import threading
import time
from pydantic import ValidationError
from . import store
from .config import settings
from .contracts import render, validate, differences
from .llm import Provider, PROMPT_VERSION
from .models import RequirementsDraft


class Cancelled(Exception):
    pass


def checkpoint(job):
    if store.get_job(job["id"]).get("cancel_requested"):
        raise Cancelled()


def run_once():
    job = store.claim()
    if job is None:
        return False
    start = time.monotonic()
    provider = None
    try:
        checkpoint(job)
        project = store.project(job["project_id"])
        provider = Provider(project)
        if job["kind"] == "analysis":
            job["step"] = "Reading the brief"
            store.save_job(job)
            draft = provider.analyse()
            checkpoint(job)
            if project["mode"] == "gemini":
                for r in draft.requirements:
                    if r.source and r.source not in project["brief"]:
                        raise ValueError(f"{r.id} cites a source passage absent from the brief. Retry analysis.")
            project["draft"] = draft.model_dump()
            project["revision"] += 1
            store.save_project(project)
        else:
            version = job["payload"]["requirements_version"]
            snapshot = next(x for x in project["confirmed"] if x["version"] == version)
            draft = RequirementsDraft.model_validate(snapshot["draft"])
            design = None
            spec = None
            findings: list[dict[str, Any]] = []
            for attempt in range(min(settings.max_repairs, 2) + 1):
                job["step"] = "Designing the API" if attempt == 0 else f"Repairing contract ({attempt}/2)"
                store.save_job(job)
                try:
                    design = provider.design(draft, design.model_dump() if design else None, findings)
                    checkpoint(job)
                    spec = render(design, draft)
                    findings = validate(spec)
                except (ValueError, ValidationError) as exc:
                    findings = [{"severity": "error", "check": "design", "message": str(exc)[:2000]}]
                job["attempts"].append(
                    {
                        "attempt": attempt + 1,
                        "findings": findings,
                        "design": design.model_dump() if design else None,
                        "openapi": spec,
                    }
                )
                store.save_job(job)
                if not any(x["severity"] == "error" for x in findings):
                    break
            previous = store.artifacts(project["id"])
            valid = spec is not None and not any(x["severity"] == "error" for x in findings)
            artifact = dict(
                requirements_version=version,
                requirements=snapshot["draft"],
                openapi=spec,
                findings=findings,
                valid=valid,
                mode=project["mode"],
                model=settings.gemini_model if project["mode"] == "gemini" else "recorded-sample",
                prompt_version=PROMPT_VERSION,
                created=time.time(),
                checksum=hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
                diff=differences(previous[-1]["openapi"], spec) if previous and spec else [],
                attempts=len(job["attempts"]),
            )
            checkpoint(job)
            saved = store.save_artifact(project["id"], artifact)
            job["artifact_version"] = saved["version"]
            if not valid:
                raise ValueError(
                    "Contract still has validation errors after the repair limit. Review findings and revise requirements."
                )
        job.update(status="succeeded", step="Complete")
    except Cancelled:
        job.update(status="cancelled", step="Cancelled", error=None)
    except Exception as exc:
        # Never persist provider exception text: it can contain a request URL or credentials.
        message = (
            str(exc)[:1500]
            if isinstance(exc, (ValueError, KeyError))
            else "Provider or tool request failed. Check configuration, connectivity, model availability and quota; then retry."
        )
        if settings.gemini_api_key:
            message = message.replace(settings.gemini_api_key, "[redacted]")
        job.update(status="failed", step="Needs attention", error=message)
    finally:
        job["seconds"] = round(time.monotonic() - start, 2)
        job["usage"] = provider.usage if provider else []
        store.save_job(job)
    return True


def worker(stop: threading.Event):
    from .mock import manager

    while not stop.is_set():
        manager.status()
        if not run_once():
            stop.wait(0.3)
