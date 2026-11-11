import io
import json
import socket
import zipfile
import pytest
from fastapi.testclient import TestClient
from app import store
from app.config import settings
from app.contracts import references_safe, render, validate
from app.main import app
from app.mock import manager
from app.samples import SAMPLES, sample_draft, sample_design
from app.workflows import run_once


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setattr(settings, "mock_port", port)
    store.init()
    yield TestClient(app)
    manager.stop()


def create(client, key="rental"):
    response = client.post("/api/projects", json={"brief": SAMPLES[key]["brief"], "mode": "sample", "sample": key})
    assert response.status_code == 201, response.text
    p = response.json()
    assert client.post(f"/api/projects/{p['id']}/analysis").status_code == 202
    assert run_once()
    return client.get(f"/api/projects/{p['id']}").json()


def confirm(client, p):
    p["draft"]["questions"][0]["answer"] = (
        "Only staff can create or change records; customers can view their own records."
    )
    p["draft"]["assumptions"][0]["status"] = "accepted"
    r = client.put(f"/api/projects/{p['id']}/requirements", json={"revision": p["revision"], "draft": p["draft"]})
    assert r.status_code == 200, r.text
    p = r.json()
    r = client.post(f"/api/projects/{p['id']}/requirements/confirm", json={"revision": p["revision"]})
    assert r.status_code == 200, r.text
    return r.json()


def generate(client, p):
    r = client.post(
        f"/api/projects/{p['id']}/generations", json={"requirements_version": p["confirmed"][-1]["version"]}
    )
    assert r.status_code == 202, r.text
    j = r.json()
    assert run_once()
    j = client.get("/api/jobs/" + j["id"]).json()
    assert j["status"] == "succeeded", j
    return client.get(f"/api/projects/{p['id']}/artifacts/{j['artifact_version']}").json()


@pytest.mark.parametrize("key", list(SAMPLES))
def test_full_contract_workflow(client, key):
    p = create(client, key)
    blocked = client.post(f"/api/projects/{p['id']}/requirements/confirm", json={"revision": p["revision"]})
    assert blocked.status_code == 409
    p = confirm(client, p)
    a = generate(client, p)
    assert a["valid"]
    assert all(f["severity"] != "error" for f in a["findings"])
    assert a["model"] == "recorded-sample"
    archive = client.get(f"/api/projects/{p['id']}/artifacts/1/download")
    assert archive.status_code == 200
    with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
        assert {"openapi.json", "openapi.yaml", "requirements.json", "SCENARIOS.md"} <= set(z.namelist())
        assert json.loads(z.read("openapi.json")) == a["openapi"]


def test_real_prism_mock_and_examples(client):
    p = confirm(client, create(client))
    a = generate(client, p)
    r = client.post(f"/api/projects/{p['id']}/mock", json={"version": a["version"]})
    assert r.status_code == 200, r.text
    for status in (200, 409):
        result = client.post(
            f"/api/projects/{p['id']}/mock/request",
            json={"path": "/reservations", "method": "get", "status": str(status)},
        )
        assert result.status_code == 200, result.text
        assert result.json()["status"] == status, result.text
    assert (
        client.post(
            f"/api/projects/{p['id']}/mock/request",
            json={"path": "http://example.com", "method": "get", "status": "200"},
        ).status_code
        == 400
    )
    # Closing the owner pipe also cleans up after an abruptly stopped parent.
    manager.process.stdin.close()
    manager.process.wait(timeout=10)
    assert manager.status() is None
    assert client.delete(f"/api/projects/{p['id']}/mock").status_code == 200
    assert manager.status() is None


def test_revision_preserves_old_contract_and_computes_diff(client):
    p = confirm(client, create(client))
    original = generate(client, p)
    original_json = json.dumps(original, sort_keys=True)
    p = client.get(f"/api/projects/{p['id']}").json()
    rule = next(r for r in p["draft"]["requirements"] if r["kind"] == "rule")
    rule["description"] = "Allow cancellations until four hours before pickup."
    p = confirm(client, p)
    newer = generate(client, p)
    assert newer["version"] == 2 and newer["diff"]
    assert "four hours" in json.dumps(newer["openapi"])
    assert json.dumps(client.get(f"/api/projects/{p['id']}/artifacts/1").json(), sort_keys=True) == original_json
    assert p["confirmed"][0]["draft"] != p["confirmed"][1]["draft"]


def test_optimistic_concurrency_and_busy_project(client):
    p = create(client)
    response = client.put(f"/api/projects/{p['id']}/requirements", json={"revision": 0, "draft": p["draft"]})
    assert response.status_code == 409
    p = confirm(client, p)
    url = f"/api/projects/{p['id']}/generations"
    assert client.post(url, json={"requirements_version": 1}).status_code == 202
    assert client.post(url, json={"requirements_version": 1}).status_code == 409
    assert (
        client.put(
            f"/api/projects/{p['id']}/requirements", json={"revision": p["revision"], "draft": p["draft"]}
        ).status_code
        == 409
    )


def test_repair_limit_and_invalid_artifact_cannot_mock(client, monkeypatch):
    p = confirm(client, create(client))
    monkeypatch.setattr(
        "app.workflows.validate",
        lambda spec: [{"severity": "error", "check": "injected", "message": "Broken contract"}],
    )
    j = client.post(f"/api/projects/{p['id']}/generations", json={"requirements_version": 1}).json()
    run_once()
    job = store.get_job(j["id"])
    assert job["status"] == "failed" and len(job["attempts"]) == 3
    a = store.artifact(p["id"], 1)
    assert not a["valid"]
    assert client.post(f"/api/projects/{p['id']}/mock", json={"version": 1}).status_code == 409


def test_repair_can_recover(client, monkeypatch):
    p = confirm(client, create(client))
    calls = []

    def validator(spec):
        calls.append(1)
        return [{"severity": "error", "check": "injected", "message": "Retry this"}] if len(calls) == 1 else []

    monkeypatch.setattr("app.workflows.validate", validator)
    a = generate(client, p)
    assert a["attempts"] == 2


def test_restart_marks_running_jobs_interrupted(client):
    p = store.uid()
    j = store.enqueue(p, "analysis", {})
    store.claim()
    store.init()
    assert store.get_job(j["id"])["status"] == "interrupted"


def test_external_references_are_rejected_before_resolution(client):
    unsafe = {"$ref": "http://127.0.0.1:9/private"}
    assert not references_safe(unsafe)
    assert validate(unsafe)[0]["check"] == "references"


def test_missing_key_and_sample_honesty(client):
    assert (
        client.post(
            "/api/projects", json={"mode": "gemini", "brief": "A custom business brief for a rental shop."}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/projects", json={"mode": "sample", "brief": "A custom business brief for a rental shop."}
        ).status_code
        == 400
    )


def test_local_origin_boundary(client):
    assert client.post("/api/projects", headers={"Origin": "https://untrusted.example"}, json={}).status_code == 403
    assert client.get("/api/health", headers={"Host": "untrusted.example"}).status_code == 403
    assert client.get("/api/health").status_code == 200


def test_unknown_requirements_and_duplicate_operations_rejected():
    draft = sample_draft("rental")
    design = sample_design("rental", draft)
    design.operations[0].requirement_ids = ["R999"]
    with pytest.raises(ValueError, match="unknown requirement"):
        render(design, draft)
    design = sample_design("rental", draft)
    design.operations.append(design.operations[0])
    with pytest.raises(ValueError, match="Duplicate method"):
        render(design, draft)


def test_cancel_queued_job_and_running_result(client, monkeypatch):
    from app.llm import Provider

    p = client.post("/api/projects", json={"brief": SAMPLES["rental"]["brief"]}).json()
    j = client.post(f"/api/projects/{p['id']}/analysis").json()
    assert client.delete("/api/jobs/" + j["id"]).json()["status"] == "cancelled"
    assert not run_once()
    j = client.post(f"/api/projects/{p['id']}/analysis").json()
    original = Provider.analyse

    def cancel_during_call(self):
        store.cancel_job(j["id"])
        return original(self)

    monkeypatch.setattr(Provider, "analyse", cancel_during_call)
    run_once()
    assert store.get_job(j["id"])["status"] == "cancelled"
    assert store.project(p["id"])["draft"] is None


def test_rejected_sample_conventions_are_not_silently_applied():
    draft = sample_draft("rental")
    draft.assumptions[0].status = "rejected"
    with pytest.raises(ValueError, match="rejected conventions"):
        sample_design("rental", draft)
