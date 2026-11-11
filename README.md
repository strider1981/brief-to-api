# Brief to API

Turn a business brief into confirmed requirements, a validated OpenAPI contract, and an interactive mock API.

The guided workbench makes assumptions, source evidence, requirements coverage, and changes visible. It is intended for local product discovery and API design.

## Quick start — Windows

Requires Python 3.12+, Node.js 22+ and npm. No Docker or model key is needed for sample mode.

```powershell
cd D:\Amit\Projects\brief-to-api
.\scripts\setup.ps1
.\scripts\start.ps1
```

Open http://127.0.0.1:8000 yourself. The start command does not launch a browser. If PowerShell blocks scripts, run the commands below individually, or use `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1` for that invocation only.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd ci
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
$env:PYTHONPATH = "$PWD\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Sample and live modes

- Sample mode uses three recorded, original scenarios: bicycle rental, appointment booking, and equipment loans. It makes no AI calls. Custom briefs are deliberately disabled in this mode. Edits adjust the existing recorded design; use live mode for new operations/resources.
- Live mode uses the official Google GenAI SDK with schema-constrained requirements and design generation. Copy `.env.example` to `.env`, set `GEMINI_API_KEY` privately, select a model available to your account, and restart. Obtain a key at https://aistudio.google.com/api-keys. Free-tier availability and quotas depend on model/account; this application does not claim unlimited free use.
- No key is sent to the browser or included in exports. Do not commit `.env`.

## Demo walkthrough

1. Choose Bicycle rental and click Clarify my brief.
2. Answer who can modify reservations. Accept or reject the timestamp/identifier assumption.
3. Review the extracted requirements, source evidence, and scenarios.
4. Confirm & generate. Inspect operations, validation findings and read-only Swagger documentation.
5. Open Try it, start the mock, and select success or conflict responses.
6. Edit the cancellation rule from two hours to four hours. Confirm and generate again; inspect Changes and the preserved first version.
7. Download the bundle: JSON/YAML OpenAPI, requirements, validation findings, change report, metadata, and a human-review scenario checklist.

**Mock limitation:** Prism returns documented examples. It does not store records, implement authentication, detect overlapping bookings, or execute any other business rule. A 409 example illustrates an error contract; it does not prove conflict detection.

## Architecture

React/TypeScript/Vite frontend -> FastAPI -> SQLite project/job/version store -> serial worker -> provider adapter -> typed API design -> deterministic OpenAPI rendering -> OpenAPI validator + Spectral -> bounded repair -> versioned artifact -> Prism.

One app process and one active mock are supported. Use one Uvicorn worker. Model calls use timeouts and no automatic SDK retries; design repair is capped at two attempts. Interrupted jobs are marked at startup for explicit retry. Artifacts and confirmed requirements are immutable snapshots; stale edits are rejected.

The supported design subset uses scalar entity fields, GET/POST/PATCH/DELETE, collection/item paths, JSON request bodies, and 200/201/204 success responses. This is intentionally a contract prototype rather than production backend generation.

## Development and verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m mypy backend/app
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
.\.venv\Scripts\python.exe evaluations/run.py
```

Frontend development: run the API on port 8000 and `npm.cmd --prefix frontend run dev`; use http://127.0.0.1:5173. Tests include a real Prism process and example requests. Normal tests mock the provider and make no paid model calls.

Docker alternative: `docker compose up --build`; Docker is optional and must be installed separately. The container recipe is provided; consult docs/STATUS.md for what was verified on the development host.

## Data and boundaries

All projects, original briefs, confirmed requirements, and job attempt artifacts are stored under `data/`. Treat the directory as potentially sensitive. The application sends no telemetry; the provided startup script and Docker recipe disable Scarf analytics. Dependency installation follows your local npm settings. A live provider receives the brief and confirmed design context. Use original/public fictional data when trying a provider's free tier.

The app binds to loopback by default, rejects foreign origins and external contract references, and runs Prism with fixed arguments. It has no user authentication or tenant isolation and is not ready for shared public hosting. Stop the application before backing up/removing `data/`. There is no automatic deletion of project history; mocks expire after one hour.

## Evaluation and release

See evaluations/README.md for the held-out brief dataset and methodology. Deterministic sample verification and live model evaluation are different activities; no live model accuracy claims are made without a measured report.

See docs/STATUS.md for implementation status, limitations, and pending verification. Contributions are welcome; see CONTRIBUTING.md. Licensed under Apache-2.0.

Optional running-app smoke test: `.\.venv\Scripts\python.exe scripts/smoke.py`. It creates a recorded sample project, checks the full HTTP workflow, and stops its mock. Start the app first.

