# Brief to API — Implementation Plan

Status: Implementation authorised by the owner on 11 November 2026. Gemini and recorded sample mode replace the proposed Claude dependency. See docs/STATUS.md for delivered scope and verification.
Date: 11 November 2026
Working directory: D:\Amit\Projects\brief-to-api

## 1. Product goal

Turn a plain-language business brief into a reviewable, validated REST API contract and an interactive mock. The primary users are product managers, business analysts, founders, and developers exploring a new service.

Portfolio objective: demonstrate requirements reasoning, structured LLM output, tool-driven validation and correction, traceability, and measurable evaluation through an understandable end-to-end product.

Example: a bicycle rental owner describes reservations and returns. The application asks about missing rules, presents requirements for confirmation, and generates an API that the user can explore and download.

## 2. Proposed MVP scope

Include:
- Paste a text brief or choose a bundled example.
- Extract actors, entities, operations, rules, assumptions, and unresolved questions.
- Ask up to five prioritised clarification questions per round, with at most two rounds before requiring explicit user decisions on remaining blockers.
- Let the user edit and confirm structured requirements.
- Generate an OpenAPI 3.1.0 contract, examples, and a plain-language explanation.
- Validate the contract and run a bounded repair loop using tool feedback.
- Show validation findings and links from requirements to operations.
- Explore the valid contract through interactive API documentation and a Prism mock.
- Revise requirements, generate a new version, and compare changes.
- Download the contract, requirements, validation report, and scenario checklist.
- Run locally with a user-supplied model API key.

Initial supported domains: bicycle reservations, appointment booking, and equipment inventory. These are examples and evaluation boundaries, not separate hard-coded generators.

Defer: production backend generation, database migrations, real authentication implementation, deployment to user cloud accounts, stateful business-rule execution, arbitrary generated-code execution, repository ingestion, file uploads, team collaboration, public multi-tenant hosting, fine-tuning, vector databases, and autonomous multi-agent orchestration.

A mock can return a documented booking-conflict example. It does not detect overlapping reservations or enforce cancellation deadlines. The interface must communicate this distinction.

## 3. User journey

1. Describe: enter a brief or load an example.
2. Clarify: answer targeted questions; distinguish explicit requirements, assumptions, and unknowns.
3. Confirm: review editable requirements and accept or reject assumptions. Block generation only for unresolved decisions that materially affect the contract.
4. Generate: display progress through generation, validation, and optional repair.
5. Review: inspect an endpoint summary, full contract, requirements coverage, and validation results.
6. Explore: select documented examples and try requests against the mock.
7. Revise: change a requirement, inspect its impact, and generate a new immutable version.
8. Export: download artifacts with a brief README explaining the mock's limitations.

The primary interface is a guided workflow with optional conversational clarification. It should expose decisions and generated artifacts rather than rely on an unstructured chat transcript.

## 4. Proposed technical architecture

- Frontend: React, TypeScript, Vite; guided forms, artifact review, semantic change summary, and embedded Swagger UI.
- Backend: Python, FastAPI, Pydantic; application workflow and model adapter.
- Storage: SQLite for local project metadata and workflow state; generated artifacts stored in a configurable local data directory. Use migrations from the start.
- LLM: one configurable Claude Sonnet model through the official Anthropic SDK. Exact model ID is an environment setting and must be confirmed against the account before implementation. Add a second provider only after the first vertical slice works.
- Validation: openapi-spec-validator for specification validation; Spectral for linting and project rules; explicit reference/example checks where needed.
- Mocking: a separate Prism process/container serving a validated contract.
- Local packaging: Docker Compose for the web application, worker, and mock runtime; documented native development commands.
- Quality: pytest, Ruff, mypy, frontend type checking, and Playwright for the central user journey.

Use explicit Python workflow steps initially. Add a workflow framework only if persistence, branching, or resumption needs outgrow the existing implementation.

Architecture flow:
Browser -> FastAPI -> persisted job -> worker -> LLM adapter -> typed artifacts -> validators -> bounded repair -> versioned artifacts -> mock runtime.

Jobs are persisted before execution. A worker claims one job at a time for the local MVP. On restart, stale running jobs become interrupted and can be explicitly retried; external model requests are not assumed to resume exactly once.

## 5. AI workflow and responsibilities

A. Requirements extraction
Input: original brief and recorded answers.
Output: a schema-constrained RequirementsDraft with stable IDs and supporting source excerpts.

B. Clarification
Prioritise missing decisions affecting entities, permissions, operations, and constraints. Do not invent business policy. Allow users to choose documented defaults explicitly.

C. API design
Input: confirmed requirements version.
Output: a bounded ApiDesign model describing resources, operations, schemas, examples, errors, and requirement mappings. Serialize this typed design deterministically into OpenAPI JSON/YAML. Keep the supported design subset explicit so generation remains tractable.

D. Validation and repair
Run deterministic checks first. Provide structured failures to the model to revise the typed design. Allow at most two repair attempts; retain all attempts and errors. A failed artifact remains reviewable but cannot be activated as the mock.

E. Revision
Update requirements first, request confirmation for material assumptions, and generate a new design version. Preserve previous versions and calculate structural differences in code. An LLM may explain the diff but cannot replace the computed facts.

Validation guarantees syntax and selected consistency rules, not complete business correctness. Surface unsupported rules and require user review of the generated design.

## 6. Core data model

- Project: id, title, brief, timestamps.
- Requirement: stable id, type, description, source reference, status, acceptance scenarios.
- Clarification: question, options if appropriate, answer, affected requirement IDs.
- Assumption: description, rationale, pending/accepted/rejected state.
- RequirementsVersion: immutable confirmed snapshot and revision number.
- ApiDesign: entities, schema fields, operations, responses, examples, requirement mappings.
- ArtifactVersion: requirements version, generated files, checksums, model/prompt versions.
- GenerationJob: status, current step, attempts, timing, provider usage, error summary.
- ValidationFinding: check, severity, artifact path, message, repair status.
- MockSession: active artifact version, status, expiry, runtime reference.

Every endpoint maps to at least one requirement or an explicitly documented design convention. Cross-record business rules are labelled documented-only unless implemented by a future runtime.

## 7. Application API outline

- POST /projects — create from a brief.
- GET /projects/{id} — project and current workflow state.
- POST /projects/{id}/analysis — enqueue requirements extraction.
- PUT /projects/{id}/requirements — save user-reviewed draft and clarification answers, with revision checking.
- POST /projects/{id}/requirements/confirm — create a confirmed snapshot.
- POST /projects/{id}/generations — enqueue generation against a confirmed version.
- GET /jobs/{id} — poll progress and findings.
- GET /projects/{id}/artifacts — list versions.
- GET /projects/{id}/artifacts/{version} — inspect a version.
- GET /projects/{id}/artifacts/{version}/download — export bundle.
- POST /projects/{id}/mock — activate a validated version.
- DELETE /projects/{id}/mock — stop the mock.

These are the application's own endpoints, separate from APIs generated for users. Final request/response shapes will be defined during the contract milestone.

## 8. Mock runtime boundaries

For the local MVP, support one active mock at a time. Activation is serialised and replaces the previous session visibly. Only validated, self-contained generated contracts can be activated.

Reject external file/URL references, ignore generated server destinations, use a fixed local mock origin, and invoke tooling with fixed executable arguments rather than model-generated shell commands. Explicitly test the chosen OpenAPI subset against the pinned Prism version before expanding generation.

Use a dedicated mock origin without application credentials. Restrict cross-origin access to the application origin. Show which artifact version is active, health status, and a stop control. Stop orphaned mock processes and clean up expired artifacts according to documented local retention settings.

## 9. Milestones and acceptance criteria

### M0 — Scope and architecture agreement
Deliver: reviewed plan, sample brief, proposed screens, initial API-design subset, and architecture decisions.
Accept when: MVP/deferred scope and mock limitations are agreed. Implementation starts only after plan review.

### M1 — Repository foundation and deterministic prototype
Deliver: backend/frontend structure, configuration, local storage, migrations, CI, and a committed example contract rendered in Swagger UI and Prism.
Accept when: a fresh checkout runs with documented commands; the chosen OpenAPI subset validates and mocks successfully without an LLM.

### M2 — Brief to confirmed requirements
Deliver: model adapter, versioned prompts, typed extraction, clarification UI, editable requirements, source references, and confirmation.
Accept when: the three example domains produce reviewable requirements; unresolved blocking questions prevent confirmation; model failures preserve user edits and allow retry.

### M3 — Validated API generation
Deliver: typed API design, deterministic OpenAPI conversion, validators, requirement coverage, repair loop, and persisted job progress.
Accept when: a confirmed rental brief yields a valid contract with meaningful examples; invalid output triggers bounded repair; remaining failures are displayed and block mock activation.

### M4 — Interactive demo and exports
Deliver: artifact review, documentation, mock lifecycle, example selection, and downloadable bundle.
Accept when: a user completes brief -> clarification -> contract -> mock request -> export; success/error examples are selectable; documented-only rules are clearly labelled.

### M5 — Revisions and evaluation
Deliver: requirement/artifact versioning, structural diff, regression dataset, and evaluation report.
Accept when: changing the cancellation requirement preserves the prior version, updates relevant operations/documentation, and highlights the impact. Deterministic regression checks pass, and model results are reported against the targets below.

### M6 — Open-source release preparation
Deliver: README, architecture diagram, demo recording, screenshots, original sample briefs, contribution guide, issue templates, LICENSE (proposed Apache-2.0), and reproducible setup.
Accept when: a clean-checkout demo works, no secrets are included, limitations and benchmark methodology are published, and a release checklist is complete. Creating/publishing the GitHub repository is a separate action after review.

Planning estimate: approximately 20–30 focused engineering days for one developer, subject to UI polish and evaluation findings. Review this estimate after M2.

## 10. Evaluation and testing

Create 20 original briefs covering the three initial domains, including ambiguous, contradictory, incomplete, and out-of-scope inputs. Separate prompt-development examples from held-out evaluation cases. Record expected facts, critical questions, rules, and supported operations rather than demanding one exact API design.

Proposed release targets, to be measured rather than claimed:
- At least 90% of supported held-out cases produce a valid contract within two repairs.
- Zero unresolved structural validation errors in artifacts activated as mocks.
- At least 90% coverage of explicitly requested supported operations, based on reviewed mappings.
- Every generated operation has traceability; material inferred business policies require user confirmation.
- No regression in the checked cancellation-change scenario or previous artifact immutability.
- Report latency, input/output token usage, estimated provider cost per successful generation, repair frequency, and manual correctness findings.

Run each held-out case three times when measuring model variability. Manually review evidence/requirement mappings: model-generated mappings are not automatically correct. An optional second-model assessment supplements human and deterministic checks.

Tests: unit tests for serialization, rule mapping, revision handling, and repair limits; integration tests for validators and Prism; one browser end-to-end path plus failure/retry and revision cases. Normal CI uses recorded or fake model responses and never requires paid API calls. Live evaluations are an explicit opt-in command with a budget limit.

## 11. Reliability and cost controls

- Keep API keys on the server and out of exports, logs, and browser bundles.
- Bound brief size, output size, model calls, retries, and job duration; expose configurable limits.
- Distinguish provider transient failures from invalid model output; cap both independently.
- Treat brief content as user data, not authority to run tools or alter system rules.
- Escape model content in the UI; generated specifications cannot trigger external network fetches.
- Record model ID, prompt version, timings, usage, and validation findings without logging secrets or full briefs by default.
- Handle refusal, truncation, rate limits, cancellation, interrupted jobs, and invalid structured output explicitly.
- Bind local services to loopback by default. Shared hosting requires a separate authentication, isolation, rate-limit, and data-retention design.

## 12. Suggested repository layout

```text
brief-to-api/
  backend/
    app/
      api/
      models/
      workflows/
      llm/
      prompts/
      validation/
      artifacts/
      persistence/
    tests/
  frontend/
    src/
    tests/
  tooling/
    spectral/
    mock/
  examples/
  evaluations/
    datasets/
    reports/
  docs/
    architecture.md
    decisions/
  compose.yaml
  .env.example
  README.md
  IMPLEMENTATION_PLAN.md
```

## 13. Review decisions and defaults

Proposed defaults: local-first application; React/FastAPI; SQLite; Claude Sonnet through a configurable model setting; OpenAPI 3.1.0 supported subset; one active stateless mock; Apache-2.0 license; no production-code generation in the MVP.

The main review question is whether the first release should remain a validated contract-and-mock tool or include a stateful backend. The recommended MVP is contract-and-mock because it is a complete, demonstrable product with a manageable scope. A stateful generator is a separate subsequent milestone.

## 14. Technical references

Checked 11 November 2026. Pin and smoke-test actual package/model versions during M1/M2.

- OpenAPI 3.1.0: https://spec.openapis.org/oas/v3.1.0.html
- Claude structured outputs: https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- Spectral: https://github.com/stoplightio/spectral
- Prism: https://github.com/stoplightio/prism

OpenAPI defines the contract format; Spectral supplies configurable linting; Prism supplies mock serving. These tools do not establish that the generated API correctly implements the user's business rules.
