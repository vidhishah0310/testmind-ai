# TestMind AI — Architecture

## Design Style
Modular monolith backend (`FastAPI`) + decoupled isolated execution worker (`execution-worker`, added in Phase 4) + single-page React/TypeScript frontend (`Vite`). No Kubernetes, Redis, Celery, or vector database is introduced until a measured workload requirement justifies it.

## Evidence Provenance Principle
Every finding, metric, and explanation is tagged with its provenance so unverified AI hypotheses are never presented as confirmed defects:
- `CONFIRMED_EXECUTION` — pytest execution outcomes from isolated workers
- `STATIC_ANALYSIS` — AST, Ruff, Bandit (and optional Semgrep) findings
- `MUTATION_EVIDENCE` — surviving/killed mutant outcomes
- `AI_EXPLANATION` — LLM interpretation linked to concrete evidence
- `AI_HYPOTHESIS` — unverified AI speculation
- `VERIFIED_PATCH` — human-approved patch passing defined regression checks

## Phase 1 Backend Layering
```text
backend/app/
├── api/
│   ├── deps.py           # Dependency injection (DB, services, current user)
│   └── v1/               # Versioned HTTP routers (health, auth, projects)
├── core/
│   ├── config.py         # Pydantic Settings (env-driven)
│   ├── database.py       # Motor async client & index management
│   ├── errors.py         # Uniform API error model & exception handlers
│   ├── logging.py        # Structured JSON logger with correlation ID
│   ├── rate_limit.py     # slowapi limiter configuration
│   └── security.py       # Direct bcrypt hashing & PyJWT tokens
├── repositories/         # MongoDB persistence layer (Motor)
├── schemas/              # Request / response Pydantic contracts
├── services/             # Business logic, ownership & validation rules
└── main.py               # App factory & lifespan hooks
```

## Security & Isolation Boundaries
1. **Authentication:** Direct `bcrypt` hashing (avoiding `passlib` 1.7.4 compatibility issues with newer `bcrypt`) + short-lived `HS256` JWTs signed with `JWT_SECRET_KEY` (minimum 32 characters enforced in production).
2. **Authorization:** Every project operation scopes queries by `owner_id`. Cross-user access returns `404 Not Found` to avoid leaking project existence.
3. **Untrusted Execution Boundary (Phase 4+):** FastAPI never runs submitted code or AI-generated tests. All untrusted code runs in disposable, non-root, network-disabled Docker workers with CPU, memory, and timeout caps.
4. **Prompt Injection Defense (Phase 3+):** Uploaded code, comments, and docstrings are delimited as untrusted data and never granted instruction authority.
5. **Immutable Source History (Phase 2+):** Source snapshots are append-only; self-healing patches (Phase 7) always target working copies and require explicit human approval.

## Phase 2 Source Intelligence Pipeline
```text
backend/app/analysis/
├── base.py           # Extensible CodeAnalyzer Protocol & normalized dataclasses
├── registry.py       # Language dispatch (Python AST today; Tree-sitter pluggable later)
├── ingestion.py      # Safe file/ZIP/paste validation (path traversal, symlink, zip-bomb, UTF-8)
├── python_ast.py     # AST extraction (functions, classes, imports, complexity, syntax errors)
└── static_runner.py  # Isolated temp-dir subprocess runner (Ruff, Bandit, optional Semgrep)
```
- **Safety:** Uploaded code is never imported or executed on FastAPI. Ruff and Bandit run with `shell=False`, sanitized environment variables (no DB/JWT/API secrets), explicit timeouts, and disposable temp directories cleaned up automatically.
- **Honesty:** Optional Semgrep availability is probed via `shutil.which("semgrep")`; if unavailable, `tool_statuses` records `"unavailable"` without simulating findings.

## Phase 3 AI Test Generation & Validation Pipeline
```text
backend/app/ai/
├── base.py       # Provider protocol, 10 canonical categories, honest cost estimator, provenance constants
├── prompts.py    # Nonce-delimited untrusted-data fences, prompt-injection scanner, behavioral spec separation
├── providers.py  # OpenAI & Google Gemini adapters with tenacity transient retries & zero silent mock fallbacks
└── validator.py  # AST-only JSON extraction, syntax/assertion/duplicate/safety validator & pytest suite assembler
```
- **Zero Execution Boundary:** Generated tests are strictly parsed with `ast.parse` and inspected statically; they are **never** imported, `eval`'d, `exec`'d, or executed inside FastAPI.
- **Provenance Separation:** Every run and candidate carries `provenance: "AI_GENERATED"` and is labeled unexecuted until Phase 4 isolated Docker execution.
- **Reproducibility & Honesty:** Prompts and optional separate behavioral specs are hashed (`SHA-256`). Token counts, latency, retries, prompt-injection signals, and `FAILED` runs are persisted honestly; estimated USD cost returns `None` for unknown models instead of fabricating values.
- **Human Approval Workflow:** Individual candidates support `PENDING` / `APPROVED` / `REJECTED` toggling, dynamically rebuilding the approved-only `pytest` suite.

## Request / Error Envelope
Every HTTP response includes an `X-Correlation-ID` header. Errors follow a consistent JSON structure:
```json
{
  "error": {
    "code": "PROJECT_NOT_FOUND",
    "message": "Project was not found.",
    "correlation_id": "8f2c..."
  }
}
```
