# Verification report

Verified on 11 November 2026. No browser was opened.

| Check | Result |
| --- | --- |
| Python regression/integration tests | 17 passed |
| Browser-free React component tests (jsdom) | 2 passed |
| Python Ruff checks | Passed |
| Python mypy checks | Passed; 10 application source files |
| TypeScript checking and production build | Passed |
| Recorded rental, appointment, inventory contracts | All three passed OpenAPI and Spectral checks |
| HTTP homepage, JavaScript asset, health and example endpoints | HTTP 200 |
| Running-app background analysis and generation | Passed |
| Real Prism success and conflict examples | HTTP 200 and HTTP 409 as selected |
| Mock stop and owner-pipe cleanup regression | Passed |
| Export ZIP and embedded contract equality | Passed |

The HTTP smoke test left one recorded Bicycle rental project, with a confirmed requirements snapshot and artifact v1, for review. Its mock was stopped. The local app was left running at http://127.0.0.1:8000.

Non-failing output: the current Starlette test helper emits an AnyIO deprecation warning. Swagger UI's documentation-only chunk is large; it is lazy-loaded and excluded from the initial application bundle (approximately 164 kB JavaScript before gzip).

Not verified: live Gemini requests/model quality (no API key configured), actual-browser visual/accessibility review (owner requested no browser), and Docker execution (Docker unavailable). No GitHub repository was published. The held-out model benchmark targets remain unmeasured.
