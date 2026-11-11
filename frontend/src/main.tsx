import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

import "./style.css";

const ApiDocumentation = React.lazy(() => import("./ApiDocumentation"));
type Requirement = {
  id: string;
  kind: string;
  description: string;
  source: string;
  scenarios: string[];
};
type Draft = {
  title: string;
  summary: string;
  requirements: Requirement[];
  questions: {
    id: string;
    question: string;
    answer: string;
    blocking: boolean;
  }[];
  assumptions: {
    id: string;
    description: string;
    status: "pending" | "accepted" | "rejected";
  }[];
};
type Project = {
  id: string;
  brief: string;
  mode: "sample" | "gemini";
  sample: string;
  draft: Draft | null;
  revision: number;
  confirmed: { version: number; revision: number; draft: Draft }[];
};
type Artifact = {
  version: number;
  requirements_version: number;
  requirements: Draft;
  valid: boolean;
  openapi: Record<string, unknown> | null;
  mode: string;
  model: string;
  checksum: string;
  attempts: number;
  findings: { severity: string; check: string; message: string }[];
  diff: { kind: string; path: string }[];
};
type Job = {
  id: string;
  status: string;
  step: string;
  error: string | null;
  seconds?: number;
  artifact_version?: number;
  usage: { input_tokens: number; output_tokens: number }[];
};
type Operation = {
  summary: string;
  description: string;
  responses: Record<string, unknown>;
  requestBody?: { content: { "application/json": { example: unknown } } };
  "x-requirement-ids": string[];
};
type Session = { project_id: string; version: number; origin: string } | null;
type Example = { title: string; brief: string };
async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const res = await fetch("/api" + path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    let msg = text;
    try {
      const parsed = JSON.parse(text);
      msg =
        typeof parsed.detail === "string"
          ? parsed.detail
          : JSON.stringify(parsed.detail);
    } catch {
      /* text response */
    }
    throw Error(msg);
  }
  return res.json() as Promise<T>;
}
const terminal = ["succeeded", "failed", "interrupted", "cancelled"];
export function App() {
  const [examples, setExamples] = useState<Record<string, Example>>({});
  const [health, setHealth] = useState<{
    gemini_configured: boolean;
    model: string;
    mock: Session;
  } | null>(null);
  const [projects, setProjects] = useState<
    { id: string; title: string; mode: string }[]
  >([]);
  const [project, setProject] = useState<Project | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [selected, setSelected] = useState<number>(0);
  const [mode, setMode] = useState<"sample" | "gemini">("sample");
  const [sample, setSample] = useState("rental");
  const [brief, setBrief] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [tab, setTab] = useState("overview");
  const [session, setSession] = useState<Session>(null);
  const [opKey, setOpKey] = useState("");
  const [responseStatus, setResponseStatus] = useState("200");
  const [requestBody, setRequestBody] = useState("{}");
  const [result, setResult] = useState<unknown>(null);
  const artifact = artifacts.find((a) => a.version === selected);
  const working = busy || Boolean(job && !terminal.includes(job.status));
  const paths = (artifact?.openapi?.paths || {}) as Record<
    string,
    Record<string, Operation>
  >;
  const operations = Object.entries(paths).flatMap(([path, item]) =>
    Object.entries(item).map(([method, op]) => ({
      path,
      method,
      op,
      key: method + " " + path,
    })),
  );
  const selectedOp = operations.find((o) => o.key === opKey) || operations[0];
  const dirty = Boolean(
    project?.draft &&
      draft &&
      JSON.stringify(project.draft) !== JSON.stringify(draft),
  );
  async function refreshList() {
    setProjects(await api("/projects"));
  }
  async function load(id: string) {
    const p = await api<Project>("/projects/" + id);
    setProject(p);
    setDraft(p.draft);
    const a = await api<Artifact[]>("/projects/" + id + "/artifacts");
    setArtifacts(a);
    setSelected(a.at(-1)?.version || 0);
    setJob(null);
    setResult(null);
    setTab("overview");
  }
  async function act(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNote("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    void act(async () => {
      const e = await api<Record<string, Example>>("/examples");
      setExamples(e);
      setBrief(e.rental.brief);
      const h = await api<typeof health>("/health");
      setHealth(h);
      setSession(h?.mock || null);
      await refreshList();
    });
  }, []);
  useEffect(() => {
    if (!job || terminal.includes(job.status)) return;
    let cancelled = false;
    const id = job.id;
    const timer = setInterval(() => {
      void (async () => {
        try {
          const j = await api<Job>("/jobs/" + id);
          if (cancelled) return;
          setJob(j);
          if (terminal.includes(j.status) && project) {
            clearInterval(timer);
            const p = await api<Project>("/projects/" + project.id);
            const a = await api<Artifact[]>(
              "/projects/" + project.id + "/artifacts",
            );
            if (cancelled) return;
            setProject(p);
            setDraft(p.draft);
            setArtifacts(a);
            setSelected(a.at(-1)?.version || 0);
            await refreshList();
            if (j.error) setError(j.error);
          }
        } catch (e) {
          if (!cancelled) setError((e as Error).message);
        }
      })();
    }, 700);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [job?.id, project?.id]);
  useEffect(() => {
    setOpKey("");
    setResult(null);
  }, [selected]);
  useEffect(() => {
    if (selectedOp) {
      setResponseStatus(
        Object.keys(selectedOp.op.responses).find((k) => k.startsWith("2")) ||
          "200",
      );
      setRequestBody(
        JSON.stringify(
          selectedOp.op.requestBody?.content["application/json"].example || {},
          null,
          2,
        ),
      );
      setResult(null);
    }
  }, [selectedOp?.key, selected]);
  useEffect(() => {
    const timer = setInterval(() => {
      void api<{ mock: Session }>("/health")
        .then((h) => setSession(h.mock))
        .catch(() => {});
    }, 10000);
    return () => clearInterval(timer);
  }, []);
  function editRequirement(index: number, description: string) {
    if (!draft) return;
    setDraft({
      ...draft,
      requirements: draft.requirements.map((r, i) =>
        i === index ? { ...r, description } : r,
      ),
    });
  }
  async function save() {
    if (!project || !draft) throw Error("No draft");
    const p = await api<Project>(
      `/projects/${project.id}/requirements`,
      "PUT",
      { revision: project.revision, draft },
    );
    setProject(p);
    setDraft(p.draft);
    return p;
  }
  async function create() {
    await act(async () => {
      const p = await api<Project>("/projects", "POST", {
        brief,
        mode,
        sample,
      });
      setProject(p);
      setDraft(null);
      setArtifacts([]);
      setSelected(0);
      setJob(await api(`/projects/${p.id}/analysis`, "POST"));
      await refreshList();
    });
  }
  async function confirmAndGenerate() {
    await act(async () => {
      const p = await save();
      const confirmed = await api<Project>(
        `/projects/${p.id}/requirements/confirm`,
        "POST",
        { revision: p.revision },
      );
      setProject(confirmed);
      setJob(
        await api(`/projects/${p.id}/generations`, "POST", {
          requirements_version: confirmed.confirmed.at(-1)!.version,
        }),
      );
    });
  }
  async function retry() {
    if (!project) return;
    await act(async () => {
      const confirmed = project.confirmed.at(-1);
      setJob(
        await api(
          `/projects/${project.id}/${confirmed ? "generations" : "analysis"}`,
          "POST",
          confirmed ? { requirements_version: confirmed.version } : undefined,
        ),
      );
    });
  }
  const step = artifact ? 4 : project?.draft ? 2 : project ? 1 : 0;
  return (
    <div className="shell">
      <header>
        <a
          className="brand"
          href="/"
          onClick={(e) => {
            e.preventDefault();
            if (working || dirty) {
              setNote("Finish the current task or save your draft first.");
              return;
            }
            setProject(null);
            setDraft(null);
            setArtifacts([]);
            setJob(null);
          }}
        >
          <span className="brand-mark">
            b<span>→</span>a
          </span>
          <span>
            brief to api<small>FROM IDEA TO INTERFACE</small>
          </span>
        </a>
        <div className="header-right">
          <span className="local-dot" />
          Local workspace<span className="version">v0.1</span>
        </div>
      </header>
      <div className="layout">
        <aside>
          <p className="eyebrow">YOUR WORKFLOW</p>
          <nav aria-label="Workflow">
            {[
              "Describe the idea",
              "Clarify requirements",
              "Confirm the decisions",
              "Explore the API",
            ].map((label, i) => (
              <div
                className={"step " + (i <= step ? "active" : "")}
                key={label}
              >
                <span>
                  {i === 3 && artifact ? "✓" : String(i + 1).padStart(2, "0")}
                </span>
                {label}
              </div>
            ))}
          </nav>
          <div className="aside-bottom">
            <p className="eyebrow">SAVED BRIEFS</p>
            {projects.length === 0 ? (
              <p className="muted">Your first API starts here.</p>
            ) : (
              projects.map((p) => (
                <button
                  key={p.id}
                  className={
                    "project-link " + (p.id === project?.id ? "selected" : "")
                  }
                  disabled={working || dirty}
                  onClick={() => void act(() => load(p.id))}
                >
                  {p.title}
                  <small>{p.mode === "sample" ? "Sample" : "Gemini"}</small>
                </button>
              ))
            )}
            <div className="aside-note">
              <span>↗</span>
              <p>
                A working agreement between a business idea and the people
                building it.
              </p>
            </div>
          </div>
        </aside>
        <main>
          <div className="page-heading">
            <p className="eyebrow">THE API DESIGN WORKBENCH</p>
            <span className="pill">
              {project?.mode === "gemini"
                ? "GEMINI CONNECTED"
                : mode === "gemini"
                  ? "LIVE GENERATION"
                  : "SAMPLE WORKSPACE"}
            </span>
          </div>
          {!project && (
            <>
              <h1>
                Start with the idea.
                <br />
                <em>Make the interface clear.</em>
              </h1>
              <p className="lead">
                Describe what your business needs. Turn the important decisions
                into a reviewable API contract you can explore.
              </p>
              <section className="card brief-card">
                <div className="section-title">
                  <div>
                    <span className="eyebrow">01 / THE BRIEF</span>
                    <h2>What are you building?</h2>
                  </div>
                  <span className="document-icon">≡</span>
                </div>
                <div
                  className="mode-toggle"
                  role="group"
                  aria-label="Generation mode"
                >
                  <button
                    className={mode === "sample" ? "chosen" : ""}
                    onClick={() => {
                      setMode("sample");
                      setBrief(examples[sample]?.brief || "");
                    }}
                  >
                    Try a sample
                  </button>
                  <button
                    className={mode === "gemini" ? "chosen" : ""}
                    onClick={() => setMode("gemini")}
                  >
                    Use Gemini
                  </button>
                </div>
                {mode === "sample" ? (
                  <>
                    <p className="hint">
                      Recorded examples. No API key or AI call. Review the
                      decisions and explore the complete workflow.
                    </p>
                    <div className="sample-options">
                      {Object.entries(examples).map(([key, e]) => (
                        <button
                          key={key}
                          className={sample === key ? "chosen" : ""}
                          onClick={() => {
                            setSample(key);
                            setBrief(e.brief);
                          }}
                        >
                          {e.title}
                          <span>↗</span>
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <p className="hint">
                    {health?.gemini_configured
                      ? `Configured model: ${health.model}`
                      : "Set GEMINI_API_KEY in the root .env file and restart the server to enable custom briefs."}
                  </p>
                )}
                <label htmlFor="brief">Business brief</label>
                <textarea
                  id="brief"
                  rows={6}
                  value={brief}
                  readOnly={mode === "sample"}
                  onChange={(e) => setBrief(e.target.value)}
                  maxLength={12000}
                />
                <div className="brief-footer">
                  <span className="muted">
                    {brief.length.toLocaleString()} / 12,000 characters
                  </span>
                  <button
                    className="primary"
                    disabled={
                      working ||
                      brief.length < 20 ||
                      (mode === "gemini" && !health?.gemini_configured)
                    }
                    onClick={() => void create()}
                  >
                    Clarify my brief <span>→</span>
                  </button>
                </div>
              </section>
              <div className="benefits">
                {[
                  [
                    "01",
                    "Decisions before endpoints",
                    "Resolve ambiguity before it becomes a contract.",
                  ],
                  [
                    "02",
                    "A contract you can inspect",
                    "Trace operations back to your requirements.",
                  ],
                  [
                    "03",
                    "Explore before you build",
                    "Try documented responses with a stateless mock.",
                  ],
                ].map(([n, t, d]) => (
                  <div key={n}>
                    <span>{n}</span>
                    <h3>{t}</h3>
                    <p>{d}</p>
                  </div>
                ))}
              </div>
            </>
          )}
          {project && (
            <>
              <div className="project-heading">
                <div>
                  <h1>{draft?.title || "Reading your brief…"}</h1>
                  <p className="lead">
                    {project.mode === "sample"
                      ? "Recorded sample · no AI calls"
                      : "Live Gemini generation"}{" "}
                    · Requirements revision {project.revision}
                  </p>
                </div>
                <button
                  className="secondary"
                  disabled={working || dirty}
                  onClick={() => {
                    setProject(null);
                    setDraft(null);
                    setArtifacts([]);
                    setJob(null);
                    setError("");
                  }}
                >
                  + New brief
                </button>
              </div>
              <details className="original">
                <summary>Original business brief</summary>
                <p>{project.brief}</p>
              </details>
              {draft && (
                <section className="card">
                  <div className="section-title">
                    <div>
                      <p className="eyebrow">02 / REQUIREMENTS & DECISIONS</p>
                      <h2>Make the important details explicit.</h2>
                    </div>
                    <span className="pill">
                      {draft.requirements.length} REQUIREMENTS
                    </span>
                  </div>
                  <label htmlFor="project-title">Project title</label>
                  <input
                    id="project-title"
                    value={draft.title}
                    disabled={working}
                    onChange={(e) =>
                      setDraft({ ...draft, title: e.target.value })
                    }
                  />
                  <label htmlFor="summary">Business summary</label>
                  <textarea
                    id="summary"
                    rows={2}
                    value={draft.summary}
                    disabled={working}
                    onChange={(e) =>
                      setDraft({ ...draft, summary: e.target.value })
                    }
                  />
                  <div className="requirements">
                    {draft.requirements.map((r, i) => (
                      <div className="requirement" key={r.id}>
                        <div className="requirement-tag">
                          <b>{r.id}</b>
                          <span>{r.kind}</span>
                        </div>
                        <div>
                          <label className="sr-only" htmlFor={r.id}>
                            {r.id} description
                          </label>
                          <textarea
                            id={r.id}
                            rows={2}
                            value={r.description}
                            disabled={working}
                            onChange={(e) => editRequirement(i, e.target.value)}
                          />
                          <details>
                            <summary>Source evidence & scenarios</summary>
                            <blockquote>
                              {r.source ||
                                "No source excerpt supplied; review this requirement."}
                            </blockquote>
                            <ul>
                              {r.scenarios.map((s, j) => (
                                <li key={j}>{s}</li>
                              ))}
                            </ul>
                          </details>
                        </div>
                      </div>
                    ))}
                  </div>
                  {draft.questions.length > 0 && (
                    <>
                      <h3>Before we design</h3>
                      {draft.questions.map((q, i) => (
                        <div className="question" key={q.id}>
                          <label htmlFor={q.id}>
                            {q.question}{" "}
                            {q.blocking && (
                              <span className="required">Required</span>
                            )}
                          </label>
                          <textarea
                            id={q.id}
                            rows={2}
                            placeholder="Your decision…"
                            value={q.answer}
                            disabled={working}
                            onChange={(e) =>
                              setDraft({
                                ...draft,
                                questions: draft.questions.map((x, j) =>
                                  i === j
                                    ? { ...x, answer: e.target.value }
                                    : x,
                                ),
                              })
                            }
                          />
                        </div>
                      ))}
                    </>
                  )}
                  <h3>Proposed assumptions</h3>
                  {draft.assumptions.length === 0 ? (
                    <p className="muted">No additional assumptions.</p>
                  ) : (
                    draft.assumptions.map((a, i) => (
                      <div className="assumption" key={a.id}>
                        <label htmlFor={a.id}>{a.description}</label>
                        <select
                          id={a.id}
                          value={a.status}
                          disabled={working}
                          onChange={(e) =>
                            setDraft({
                              ...draft,
                              assumptions: draft.assumptions.map((x, j) =>
                                i === j
                                  ? {
                                      ...x,
                                      status: e.target.value as typeof a.status,
                                    }
                                  : x,
                              ),
                            })
                          }
                        >
                          <option value="pending">Review decision</option>
                          <option value="accepted">Accept</option>
                          <option value="rejected">Reject</option>
                        </select>
                      </div>
                    ))
                  )}
                  {project.mode === "sample" && (
                    <p className="hint">
                      Sample mode supports editing existing requirements and
                      decisions. Accept the recorded conventions for this
                      sample. Use Gemini for rejected conventions or a newly
                      designed resource or operation.
                    </p>
                  )}
                  <div className="actions">
                    <button
                      className="secondary"
                      disabled={working || !dirty}
                      onClick={() =>
                        void act(async () => {
                          await save();
                          setNote(
                            "Draft saved. Confirm to generate a new artifact version.",
                          );
                        })
                      }
                    >
                      Save draft
                    </button>
                    <button
                      className="primary"
                      disabled={
                        working ||
                        draft.questions.some(
                          (q) => q.blocking && !q.answer.trim(),
                        ) ||
                        draft.assumptions.some((a) => a.status === "pending")
                      }
                      onClick={() => void confirmAndGenerate()}
                    >
                      Confirm & generate API <span>→</span>
                    </button>
                  </div>
                </section>
              )}
              {artifact && (
                <section className="card artifact">
                  <div className="section-title">
                    <div>
                      <p className="eyebrow">03 / THE CONTRACT</p>
                      <h2>Your idea, with an interface.</h2>
                    </div>
                    <select
                      aria-label="Artifact version"
                      value={selected}
                      onChange={(e) => setSelected(Number(e.target.value))}
                    >
                      {artifacts.map((a) => (
                        <option value={a.version} key={a.version}>
                          Version {a.version}
                          {a.valid ? " · valid" : " · needs review"}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="artifact-stats">
                    <span
                      className={
                        "status " + (artifact.valid ? "valid" : "invalid")
                      }
                    >
                      {artifact.valid
                        ? "✓ Contract checks passed"
                        : "! Contract needs review"}
                    </span>
                    <span>{operations.length} operations</span>
                    <span>
                      {artifact.attempts} design attempt
                      {artifact.attempts === 1 ? "" : "s"}
                    </span>
                    <span>Requirements v{artifact.requirements_version}</span>
                  </div>
                  <p className="notice">
                    A mock returns example responses. It does not persist data,
                    authenticate users, or enforce booking conflicts and other
                    business rules.
                  </p>
                  <div
                    className="tabs"
                    role="tablist"
                    aria-label="Contract views"
                  >
                    {[
                      "overview",
                      "contract",
                      "documentation",
                      "validation",
                      "changes",
                      "try it",
                    ].map((t) => (
                      <button
                        role="tab"
                        aria-selected={tab === t}
                        key={t}
                        onClick={() => setTab(t)}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                  {tab === "overview" && (
                    <div className="endpoint-list">
                      {operations.map((o) => (
                        <div className="endpoint" key={o.key}>
                          <span className={"method " + o.method}>
                            {o.method.toUpperCase()}
                          </span>
                          <code>{o.path}</code>
                          <div>
                            <strong>{o.op.summary}</strong>
                            <small>
                              Requirements:{" "}
                              {o.op["x-requirement-ids"].join(", ")}
                            </small>
                          </div>
                        </div>
                      ))}
                      <p className="hint">
                        Model: {artifact.model} · Prompt version 1.0.0 · SHA-256{" "}
                        {artifact.checksum.slice(0, 12)}…
                      </p>
                    </div>
                  )}
                  {tab === "contract" && (
                    <pre className="code">
                      {JSON.stringify(artifact.openapi, null, 2)}
                    </pre>
                  )}
                  {tab === "documentation" && artifact.openapi && (
                    <div className="swagger">
                      <p className="hint">
                        Read-only API documentation. Use the Try it tab to send
                        requests to the active local mock.
                      </p>
                      <React.Suspense fallback={<p>Loading documentation…</p>}>
                        <ApiDocumentation spec={artifact.openapi} />
                      </React.Suspense>
                    </div>
                  )}
                  {tab === "validation" && (
                    <div>
                      {artifact.findings.length === 0 ? (
                        <p className="success-box">
                          OpenAPI validation, Spectral linting, reference checks
                          and operation coverage checks passed.
                        </p>
                      ) : (
                        artifact.findings.map((f, i) => (
                          <div className="finding" key={i}>
                            <b>
                              {f.severity} · {f.check}
                            </b>
                            <p>{f.message}</p>
                          </div>
                        ))
                      )}
                      <p className="hint">
                        These checks verify structure and selected consistency
                        rules. Review the design to establish business
                        correctness.
                      </p>
                    </div>
                  )}
                  {tab === "changes" && (
                    <div>
                      {artifact.diff.length === 0 ? (
                        <p className="muted">
                          No changes to compare for this version.
                        </p>
                      ) : (
                        artifact.diff.map((d, i) => (
                          <div className="change" key={i}>
                            <span>{d.kind}</span>
                            <code>{d.path}</code>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                  {tab === "try it" && (
                    <div>
                      <div className="actions">
                        <button
                          className="primary"
                          disabled={working || !artifact.valid}
                          onClick={() =>
                            void act(async () =>
                              setSession(
                                await api(
                                  `/projects/${project.id}/mock`,
                                  "POST",
                                  { version: artifact.version },
                                ),
                              ),
                            )
                          }
                        >
                          Start mock for v{artifact.version}
                        </button>
                        <button
                          className="secondary"
                          disabled={
                            working || session?.project_id !== project.id
                          }
                          onClick={() =>
                            void act(async () => {
                              await api(
                                `/projects/${project.id}/mock`,
                                "DELETE",
                              );
                              setSession(null);
                            })
                          }
                        >
                          Stop mock
                        </button>
                      </div>
                      <p className="hint">
                        {session
                          ? `Active mock: ${session.project_id === project.id ? "this project" : "another project"}, v${session.version} · ${session.origin}`
                          : "No mock is running."}
                      </p>
                      <label htmlFor="operation">Operation</label>
                      <select
                        id="operation"
                        value={selectedOp?.key || ""}
                        onChange={(e) => setOpKey(e.target.value)}
                      >
                        {operations.map((o) => (
                          <option key={o.key} value={o.key}>
                            {o.method.toUpperCase()} {o.path} — {o.op.summary}
                          </option>
                        ))}
                      </select>
                      <label htmlFor="response-code">Documented response</label>
                      <select
                        id="response-code"
                        value={responseStatus}
                        onChange={(e) => setResponseStatus(e.target.value)}
                      >
                        {Object.keys(selectedOp?.op.responses || {}).map(
                          (code) => (
                            <option key={code}>{code}</option>
                          ),
                        )}
                      </select>
                      {selectedOp?.op.requestBody && (
                        <>
                          <label htmlFor="request-body">
                            Request body (JSON)
                          </label>
                          <textarea
                            className="mono"
                            id="request-body"
                            rows={7}
                            value={requestBody}
                            onChange={(e) => setRequestBody(e.target.value)}
                          />
                        </>
                      )}
                      <div className="actions">
                        <button
                          className="primary"
                          disabled={
                            working ||
                            session?.project_id !== project.id ||
                            session?.version !== artifact.version
                          }
                          onClick={() =>
                            void act(async () => {
                              if (!selectedOp) return;
                              setResult(
                                await api(
                                  `/projects/${project.id}/mock/request`,
                                  "POST",
                                  {
                                    path: selectedOp.path,
                                    method: selectedOp.method,
                                    status: responseStatus,
                                    body: selectedOp.op.requestBody
                                      ? JSON.parse(requestBody)
                                      : undefined,
                                  },
                                ),
                              );
                            })
                          }
                        >
                          Send mock request →
                        </button>
                      </div>
                      {result !== null && (
                        <pre className="code">
                          {JSON.stringify(result, null, 2)}
                        </pre>
                      )}
                    </div>
                  )}
                  <div className="artifact-footer">
                    <span className="muted">
                      Immutable artifact · version {artifact.version}
                    </span>
                    <a
                      className="secondary"
                      href={`/api/projects/${project.id}/artifacts/${artifact.version}/download`}
                    >
                      Download bundle ↓
                    </a>
                  </div>
                </section>
              )}
            </>
          )}
          {job && (
            <div
              className={
                "job " + (terminal.includes(job.status) ? "finished" : "")
              }
              role="status"
            >
              <span className={!terminal.includes(job.status) ? "spinner" : ""}>
                {terminal.includes(job.status)
                  ? job.status === "succeeded"
                    ? "✓"
                    : "!"
                  : ""}
              </span>
              <div>
                <strong>{job.step}</strong>
                <small>
                  {job.status}
                  {job.seconds !== undefined ? ` · ${job.seconds}s` : ""}
                </small>
              </div>
              {!terminal.includes(job.status) && (
                <button
                  className="secondary"
                  onClick={() =>
                    void act(async () =>
                      setJob(await api("/jobs/" + job.id, "DELETE")),
                    )
                  }
                >
                  Cancel
                </button>
              )}
              {["failed", "interrupted", "cancelled"].includes(job.status) && (
                <button
                  className="secondary"
                  disabled={working}
                  onClick={() => void retry()}
                >
                  Retry
                </button>
              )}
            </div>
          )}
          {error && (
            <div className="error" role="alert">
              <strong>Something needs attention</strong>
              <p>{error}</p>
              <button onClick={() => setError("")}>Dismiss</button>
            </div>
          )}
          {note && (
            <p className="success-box" role="status">
              {note}
            </p>
          )}
          <footer>
            <span>Designed to make decisions visible.</span>
            <span>Local-first · Open source · Human reviewed</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
const root = document.getElementById("root");
if (root)
  createRoot(root).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>,
  );
