import io
import json
import threading
import time
import zipfile
from contextlib import asynccontextmanager
import httpx
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from . import store
from .config import settings, ROOT
from .contracts import LIMITATION
from .mock import manager
from .models import CreateProject, SaveDraft, Revision, Generate, Activate
from .samples import SAMPLES
from .workflows import worker


@asynccontextmanager
async def lifespan(app):
    store.init()
    stop = threading.Event()
    thread = threading.Thread(target=worker, args=(stop,), daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join(timeout=2)
    manager.stop()


app = FastAPI(title="Brief to API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_origin, "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def local_boundary(request: Request, call_next):
    host = request.headers.get("host", "").split(":")[0]
    if host not in ("127.0.0.1", "localhost", "testserver"):
        return Response("Local use only", status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin not in (settings.app_origin, "http://127.0.0.1:5173"):
            return Response("Origin not allowed", status_code=403)
        try:
            size = int(request.headers.get("content-length", "0"))
        except ValueError:
            return Response("Invalid content length", status_code=400)
        if size > 150000:
            return Response("Request too large", status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(KeyError)
async def missing(request, exc):
    return Response(json.dumps({"detail": str(exc)}), status_code=404, media_type="application/json")


@app.exception_handler(ValueError)
async def conflict(request, exc):
    return Response(json.dumps({"detail": str(exc)}), status_code=409, media_type="application/json")


@app.get("/api/health")
def health():
    return dict(
        status="ok",
        gemini_configured=bool(settings.gemini_api_key),
        model=settings.gemini_model,
        sample_mode=True,
        mock=manager.status(),
    )


@app.get("/api/examples")
def examples():
    return SAMPLES


@app.get("/api/projects")
def list_projects():
    with store.connection() as db:
        values = [json.loads(r["body"]) for r in db.execute("SELECT body FROM projects")]
    return [
        dict(
            id=p["id"],
            title=p["draft"]["title"] if p["draft"] else "Untitled brief",
            mode=p["mode"],
            created=p["created"],
        )
        for p in sorted(values, key=lambda p: p["created"], reverse=True)
    ]


@app.post("/api/projects", status_code=201)
def create(data: CreateProject):
    if data.mode == "gemini" and not settings.gemini_api_key:
        raise HTTPException(400, "Configure GEMINI_API_KEY in .env, or use sample mode.")
    if data.mode == "sample" and data.brief != SAMPLES[data.sample]["brief"]:
        raise HTTPException(400, "Sample mode uses the bundled brief. Choose Gemini for a custom brief.")
    p = dict(
        id=store.uid(),
        brief=data.brief,
        mode=data.mode,
        sample=data.sample,
        draft=None,
        revision=0,
        confirmed=[],
        created=time.time(),
    )
    store.save_project(p)
    return p


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return store.project(pid)


@app.post("/api/projects/{pid}/analysis", status_code=202)
def analyse(pid: str):
    p = store.project(pid)
    if p["draft"]:
        raise HTTPException(409, "Analysis already exists. Edit the requirements or create a new project.")
    return store.enqueue(pid, "analysis", {})


@app.put("/api/projects/{pid}/requirements")
def update(pid: str, data: SaveDraft):
    p = store.project(pid)
    p.update(draft=data.draft.model_dump(), revision=data.revision + 1)
    store.save_project(p, expected=data.revision)
    return p


@app.post("/api/projects/{pid}/requirements/confirm")
def confirm(pid: str, data: Revision):
    p = store.project(pid)
    if not p["draft"]:
        raise HTTPException(409, "Analyse the brief first")
    draft = p["draft"]
    if any(q["blocking"] and not q["answer"].strip() for q in draft["questions"]):
        raise HTTPException(409, "Answer the blocking clarification questions first")
    if any(a["status"] == "pending" for a in draft["assumptions"]):
        raise HTTPException(409, "Accept or reject each assumption first")
    snapshot = dict(version=len(p["confirmed"]) + 1, draft=draft, revision=data.revision, created=time.time())
    p["confirmed"].append(snapshot)
    p["revision"] = data.revision + 1
    store.save_project(p, expected=data.revision)
    return p


@app.post("/api/projects/{pid}/generations", status_code=202)
def generate(pid: str, data: Generate):
    p = store.project(pid)
    if not any(x["version"] == data.requirements_version for x in p["confirmed"]):
        raise HTTPException(409, "Confirm this requirements version first")
    return store.enqueue(pid, "generation", data.model_dump())


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    return store.get_job(jid)


@app.delete("/api/jobs/{jid}")
def cancel_job(jid: str):
    return store.cancel_job(jid)


@app.get("/api/projects/{pid}/artifacts")
def list_artifacts(pid: str):
    store.project(pid)
    return store.artifacts(pid)


@app.get("/api/projects/{pid}/artifacts/{version}")
def get_artifact(pid: str, version: int):
    return store.artifact(pid, version)


@app.get("/api/projects/{pid}/artifacts/{version}/download")
def download(pid: str, version: int):
    a = store.artifact(pid, version)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        for filename, value in [
            ("openapi.json", a["openapi"]),
            ("requirements.json", a["requirements"]),
            ("validation.json", a["findings"]),
            ("changes.json", a["diff"]),
            (
                "metadata.json",
                {k: a[k] for k in ("version", "mode", "model", "prompt_version", "checksum", "attempts")},
            ),
        ]:
            z.writestr(filename, json.dumps(value, indent=2))
        z.writestr("openapi.yaml", yaml.safe_dump(a["openapi"], sort_keys=False))
        scenarios = "\n".join(f"- [ ] {s}" for r in a["requirements"]["requirements"] for s in r["scenarios"])
        z.writestr(
            "SCENARIOS.md",
            "# Scenarios for human review\n\n"
            + scenarios
            + "\n\nThese are acceptance scenarios, not evidence that business rules execute in the mock.\n",
        )
        z.writestr(
            "README.md",
            f"# {a['requirements']['title']}\n\n{LIMITATION}\n\nMode: {a['mode']}. Valid contract: {a['valid']}.\nGenerated by Brief to API. Review requirements and validation before implementation.\n",
        )
    return Response(
        output.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="brief-to-api-v{version}.zip"'},
    )


@app.post("/api/projects/{pid}/mock")
def activate(pid: str, data: Activate):
    return manager.activate(pid, store.artifact(pid, data.version))


@app.delete("/api/projects/{pid}/mock")
def stop_mock(pid: str):
    session = manager.status()
    if session and session["project_id"] != pid:
        raise HTTPException(409, "Another project owns the active mock")
    manager.stop()
    return {"status": "stopped"}


@app.post("/api/projects/{pid}/mock/request")
async def try_mock(pid: str, request: Request):
    # Fixed destination; never proxy arbitrary URLs. Browser uses the same-origin bridge.
    session = manager.status()
    if not session or session["project_id"] != pid:
        raise HTTPException(409, "Activate this project mock first")
    data = await request.json()
    a = store.artifact(pid, session["version"])
    path = data.get("path", "")
    method = data.get("method", "").lower()
    op = (a["openapi"]["paths"].get(path) or {}).get(method)
    if not op:
        raise HTTPException(400, "Select a documented operation")
    for param in op.get("parameters", []):
        path = path.replace("{" + param["name"] + "}", "demo-001")
    status = str(data.get("status", "200"))
    if status not in op["responses"]:
        raise HTTPException(400, "Select a documented response status")
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        response = await client.request(
            method, session["origin"] + path, headers={"Prefer": f"code={status}"}, json=data.get("body")
        )
    try:
        body = response.json()
    except ValueError:
        body = response.text
    return dict(status=response.status_code, body=body, version=session["version"])


dist = ROOT / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
