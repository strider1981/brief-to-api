# System diagram

```mermaid
flowchart TD
    U[Business brief] --> R[React workbench]
    R --> A[FastAPI]
    A --> DB[(SQLite projects and jobs)]
    DB --> W[Serial worker]
    W --> P{Provider adapter}
    P --> S[Recorded samples]
    P --> G[Gemini structured output]
    S --> D[Typed requirements and design]
    G --> D
    D --> C[Confirm decisions]
    C --> O[Deterministic OpenAPI renderer]
    O --> V[OpenAPI validator and Spectral]
    V -->|errors; at most two repairs| P
    V -->|valid| H[Immutable artifact version]
    H --> Z[ZIP export]
    H --> M[Local Prism mock]
    M --> T[Documented example requests]
```

No generated code is executed. A valid contract is a design artifact, not proof that its business rules have been implemented.
