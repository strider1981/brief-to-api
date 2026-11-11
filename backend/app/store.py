import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from .config import settings


def uid():
    return uuid.uuid4().hex


@contextmanager
def connection():
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(settings.data_dir / "brief.db", timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    try:
        yield db
        db.commit()
    finally:
        db.close()


def init():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS migrations(version INTEGER PRIMARY KEY);
        INSERT OR IGNORE INTO migrations VALUES(1);
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, project_id TEXT, kind TEXT,
            status TEXT, body TEXT NOT NULL, created REAL);
        CREATE TABLE IF NOT EXISTS artifacts(project_id TEXT, version INTEGER, body TEXT,
            PRIMARY KEY(project_id,version));
        """)
        for row in db.execute("SELECT id,body FROM jobs WHERE status='running'").fetchall():
            body = json.loads(row["body"])
            body.update(status="interrupted", error="Application stopped during this job. Retry explicitly.")
            db.execute("UPDATE jobs SET status=?,body=? WHERE id=?", ("interrupted", json.dumps(body), row["id"]))


def project(pid):
    with connection() as db:
        row = db.execute("SELECT body FROM projects WHERE id=?", (pid,)).fetchone()
        if row is None:
            raise KeyError("Project not found")
        return json.loads(row["body"])


def save_project(p, expected=None):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if expected is not None:
            row = db.execute("SELECT body FROM projects WHERE id=?", (p["id"],)).fetchone()
            if row is None or json.loads(row["body"])["revision"] != expected:
                raise ValueError("Requirements changed. Reload before saving.")
            busy = db.execute(
                "SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running')", (p["id"],)
            ).fetchone()
            if busy:
                raise ValueError("Wait for the current job to finish before editing requirements.")
        db.execute("INSERT OR REPLACE INTO projects VALUES(?,?)", (p["id"], json.dumps(p)))


def enqueue(pid, kind, payload):
    job = dict(
        id=uid(),
        project_id=pid,
        kind=kind,
        status="queued",
        step="Queued",
        payload=payload,
        created=time.time(),
        attempts=[],
        usage=[],
        error=None,
    )
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running')", (pid,)).fetchone():
            raise ValueError("A job is already active for this project")
        db.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?)", (job["id"], pid, kind, "queued", json.dumps(job), job["created"])
        )
    return job


def save_job(j):
    with connection() as db:
        row = db.execute("SELECT body FROM jobs WHERE id=?", (j["id"],)).fetchone()
        if row and json.loads(row["body"]).get("cancel_requested"):
            j["cancel_requested"] = True
        db.execute("UPDATE jobs SET status=?,body=? WHERE id=?", (j["status"], json.dumps(j), j["id"]))


def get_job(jid):
    with connection() as db:
        row = db.execute("SELECT body FROM jobs WHERE id=?", (jid,)).fetchone()
        if row is None:
            raise KeyError("Job not found")
        return json.loads(row["body"])


def claim():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT body FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if row is None:
            return None
        j = json.loads(row["body"])
        j["status"] = "running"
        db.execute("UPDATE jobs SET status='running',body=? WHERE id=?", (json.dumps(j), j["id"]))
        return j


def artifacts(pid):
    with connection() as db:
        return [
            json.loads(r["body"])
            for r in db.execute("SELECT body FROM artifacts WHERE project_id=? ORDER BY version", (pid,))
        ]


def save_artifact(pid, artifact):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        v = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM artifacts WHERE project_id=?", (pid,)).fetchone()[0]
        artifact["version"] = v
        db.execute("INSERT INTO artifacts VALUES(?,?,?)", (pid, v, json.dumps(artifact)))
    return artifact


def artifact(pid, version):
    with connection() as db:
        row = db.execute("SELECT body FROM artifacts WHERE project_id=? AND version=?", (pid, version)).fetchone()
        if row is None:
            raise KeyError("Artifact not found")
        return json.loads(row["body"])


def cancel_job(jid):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT body FROM jobs WHERE id=?", (jid,)).fetchone()
        if row is None:
            raise KeyError("Job not found")
        j = json.loads(row["body"])
        if j["status"] == "queued":
            j.update(status="cancelled", step="Cancelled")
        elif j["status"] == "running":
            j.update(cancel_requested=True, step="Cancellation requested; waiting for the current call")
        db.execute("UPDATE jobs SET status=?,body=? WHERE id=?", (j["status"], json.dumps(j), jid))
        return j
