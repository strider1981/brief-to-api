# Architecture decisions

## Explicit workflow

The application uses a serial persisted job worker. A job is enqueued transactionally and only one active job per project is allowed. Project edits use revision checks and are blocked during processing. A restart marks running jobs interrupted. Run one app process; multi-worker coordination and distributed scheduling are out of scope.

## Typed intermediate design

Gemini generates Pydantic requirements and a bounded ApiDesign rather than arbitrary YAML or executable code. A deterministic renderer checks entity/field references, duplicate paths, and operation requirement coverage. OpenAPI validation and Spectral then provide feedback for at most two repairs. Failures and intermediate attempts remain in the local job record.

## Mock isolation

Prism runs as a child Node process, separate from the API server. Only validated self-contained contracts are activated. A same-origin request bridge permits documented method/path/status selections and sends them to a fixed local destination; it cannot proxy arbitrary URLs. Swagger UI is read-only and uses no external online validator. Mock requests never include application credentials. A parent-owned stdin pipe makes the Node process exit if the Python owner disappears, including an abrupt exit.

## Provider choice

Gemini replaces the draft plan's Claude dependency because the owner has no Claude API key. The Provider adapter isolates schema-constrained calls and usage accounting. No ChatGPT web session or subscription credential is used as an API key. Sample mode is explicitly recorded and custom briefs require live mode.

## Versioning

Requirements confirmation appends an immutable snapshot. Generation binds to that snapshot, and each artifact is inserted with a new version. A recursive structural diff is computed against the prior artifact. Requirement coverage is a consistency check, not evidence that a model correctly understood business intent.

## Packaging adjustment

For the local MVP, the app and serial worker share one process, with Prism as a child process. Docker packages the same layout into one application container, avoiding a separate worker coordination service. A future hosted release should split these concerns and add authentication/isolation.
