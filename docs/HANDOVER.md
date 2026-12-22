# TestMind AI — Cross-Machine Project Handover

> Use this document to resume **TestMind AI** seamlessly in a fresh Antigravity conversation on another machine (e.g., Office PC) after running `git pull origin main --tags`.

---

## 1. Quick Resume Prompt (Paste into Office Antigravity Chat)

> Read `docs/HANDOVER.md`, `README.md`, `docs/architecture.md`, `docs/database.md`, and `docs/setup.md`, check `git status` and `git log -n 5 --oneline --decorate`, then continue TestMind AI strictly phase by phase following all non-negotiable engineering and research rules.

---

## 2. Project Identity & Core Philosophy

- **Name:** TestMind AI — Research-Grade AI-Powered Software Testing & Quality Intelligence SaaS Platform
- **Repo:** `https://github.com/vidhishah0310/testmind-ai.git` (`main` branch)
- **Architecture:** Modular monolith FastAPI backend (`/api/v1`) + React/TypeScript/Vite frontend + separate isolated Docker execution worker (`execution-worker/`, to be added in Phase 4). No Kubernetes, Redis, Celery, or Qdrant until measured workload requires it.
- **Evidence Provenance Separation (Strict Rule):** Never present an AI prediction as a confirmed defect. Every finding/metric carries its provenance:
  - `CONFIRMED_EXECUTION` — pytest execution outcomes from isolated workers (Phase 4+)
  - `STATIC_ANALYSIS` — AST, Ruff, Bandit, optional Semgrep (Phase 2 — active)
  - `MUTATION_EVIDENCE` — surviving/killed mutants (Phase 5+)
  - `AI_GENERATED` — unexecuted AI-generated test candidates (Phase 3)
  - `AI_EXPLANATION` / `AI_HYPOTHESIS` — LLM explanations & unverified speculation
  - `VERIFIED_PATCH` — human-approved patch passing regression checks (Phase 7+)
- **Non-Negotiable Engineering Rules:**
  - Never execute untrusted uploaded code or AI-generated tests inside FastAPI.
  - Preserve immutable `source_versions` (patches always target working copies and require explicit human approval).
  - Never fabricate metrics, analytics, AI outputs, or experimental results; preserve negative/failed outcomes honestly.
  - Treat uploaded code, comments, and docstrings as untrusted data (prompt-injection defense).
  - Keep secrets strictly inside `backend/.env` (git-ignored). Never put credentials in `.env.example` or Git.

---

## 3. Environment & Infrastructure Decisions

| Component | Decision / Current State |
| :--- | :--- |
| **Python** | `3.11.9` — fully sufficient across all phases; no upgrade required |
| **Node.js / npm** | Node `v26.13.1` / npm `11.5.2` on Home PC (use Node LTS + `npm` on Office PC) |
| **Package tools** | Standard `python -m venv` + `pip` and `npm` (no `pnpm`, `uv`, or `poetry` needed) |
| **Database** | **MongoDB Atlas** shared cluster, dedicated DB `testmind_ai` with isolated user (`readWrite` specific privilege on `testmind_ai`, built-in role cleared) |
| **Local Ports** | Backend **`8010`**, Frontend **`5180`** (chosen specifically to avoid colliding with AgentFlow on `8000` / `5173`) |
| **Static Analyzers** | `ruff 0.17.8` and `bandit 1.9.4` installed; `semgrep` optional and honestly reported as `unavailable` when absent |
| **AI SDKs** | `openai 2.54.0` and `google-genai 2.12.1` (`httpx 0.28.1`, `tenacity 9.1.4`) |
| **Docker Desktop** | Not installed yet on Home PC — **required before Phase 4** (isolated worker & Linux mutation testing) |
| **Qdrant / Redis** | **Not needed** — do not install |

### Required `backend/.env` Keys (Copy Securely — Never Commit)
- `MONGODB_URI` (Atlas `mongodb+srv://...` for `testmind_ai`, `?retryWrites=true&w=majority`)
- `MONGODB_DB_NAME=testmind_ai`
- `JWT_SECRET_KEY` (generated random secret, >= 32 chars)
- `CORS_ORIGINS=http://localhost:5180,http://127.0.0.1:5180`
- `OPENAI_API_KEY` and `GEMINI_API_KEY` (Phase 3+)

*(Office PC Checklist: add Office public IP in Atlas **Security → Network Access** before connecting; always edit `backend/.env`, **never** root `.env.example`.)*

---

## 4. Git Milestones (Clean History on `origin/main`)

| Commit / Tag | Description |
| :--- | :--- |
| `7a082e7` (`phase-1-foundation`) | FastAPI core, MongoDB/Motor, bcrypt+PyJWT auth, project CRUD, ownership isolation, rate limiting, React+TS+Vite+Tailwind UI, 6 backend tests, docs |
| `b02bc0e` | Dedicated local ports `8010` (backend) / `5180` (frontend) via Vite `loadEnv` + updated CORS defaults |
| `1eb8748` (`phase-2-source-intelligence`) | Safe `.py`/`.zip`/paste ingestion, immutable `source_versions` (SHA-256), extensible Python AST parser, isolated Ruff/Bandit runner, honest Semgrep `unavailable`, Monaco Editor tabs, 18 backend tests |

---

## 5. Completed Modules Summary

### Phase 1 — Foundation (`phase-1-foundation`)
- **Backend:** `app/core/{config,database,errors,logging,rate_limit,security}.py`, `app/repositories/{user,project}_repository.py`, `app/services/{auth,project}_service.py`, `app/api/v1/{health,auth,projects,router}.py`, `app/api/deps.py`, `app/main.py`.
- **Key choices:** Direct `bcrypt` (12 rounds, avoiding `passlib` 1.7.4 compatibility issues); `HS256` JWT via `PyJWT`; `slowapi` rate limiting on auth; cross-user requests return `404` (no existence leak); `X-Correlation-ID` + structured JSON logs with secret redaction.
- **Frontend:** `LandingPage`, `LoginPage`, `RegisterPage`, `DashboardPage`, `ProjectWorkspacePage`, `SettingsPage`, `AuthContext`, `ThemeContext` (dark/light RGB CSS variables for Tailwind v3 opacity modifiers), `ConfirmDialog`, `ProjectFormModal`.
- **Live verified:** Connected to MongoDB Atlas `testmind_ai`, registered user, created/fetched/deleted project cleanly via `http://localhost:5180` ↔ `http://127.0.0.1:8010`.

### Phase 2 — Source Intelligence (`phase-2-source-intelligence`)
- **Backend:**
  - `app/analysis/base.py`, `registry.py` (extensible `CodeAnalyzer` protocol for future Tree-sitter/multi-language support)
  - `app/analysis/ingestion.py` (UTF-8 & CRLF normalization, 1 MB/file, 5 MB total, 100 `.py` files, 50:1 zip-bomb ratio cap, stream-capped reads, rejects path traversal, absolute/drive paths, symlinks, encrypted ZIPs, binary null bytes)
  - `app/analysis/python_ast.py` (functions, async functions, methods, classes, imports + local dependency resolution, cyclomatic complexity, nesting depth, docstrings, graceful `SYNTAX_ERROR`, `AST_HIGH_COMPLEXITY`, `AST_MUTABLE_DEFAULT`, `AST_BARE_EXCEPT`)
  - `app/analysis/static_runner.py` (isolated temp dir, `shell=False`, explicit timeouts, sanitized env with `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `cwd` pointed into temp dir so Bandit/stevedore never creates stray `~/` folders in the repo)
  - Endpoints in `app/api/v1/sources.py`: `upload`, `source/paste`, `versions`, `versions/{id}`, `versions/{id}/file`, `analyze`, `runs`, `runs/{id}`, `runs/{id}/symbols`, `runs/{id}/findings`
  - Cascade deletion of `source_versions`, `analysis_runs`, `functions`, and `static_findings` on project delete.
- **Frontend:** `@monaco-editor/react` tabs in `ProjectWorkspacePage.tsx`: `UploadSourceTab.tsx`, `SourceViewerTab.tsx` (version selector, file tree, read-only Monaco, AST jump-to-line), `StaticAnalysisTab.tsx` (tool status pills, `STATIC_ANALYSIS` provenance banner, filters, detail drawer, jump-to-line).
- **Verified:** `18 passed in 10.63s` (pytest), `ruff check --select E9,F63,F7,F82` passed, `npm --prefix frontend run build` passed.

---

## 6. Important Note About In-Progress Phase 3 (Home PC Only)

> **Not pushed to GitHub yet!** The Home PC currently has **local uncommitted Phase 3 backend files**:
> - Modified: `.env.example`, `backend/app/api/deps.py`, `backend/app/api/v1/router.py`, `backend/app/core/config.py`, `backend/app/core/database.py`, `backend/app/repositories/project_repository.py`, `backend/requirements.txt`
> - New: `backend/app/ai/{__init__,base,prompts,providers,validator}.py`, `backend/app/api/v1/test_generation.py`, `backend/app/repositories/test_generation_repository.py`, `backend/app/schemas/test_generation.py`, `backend/app/services/test_generation_service.py`, `backend/tests/test_test_generation.py`

### Exact Known Issue in Phase 3 Before Running Tests
In `backend/tests/test_test_generation.py`, line 21 currently has:
```python
from tests.conftest import FakeDatabase
```
On Windows with a global `tests` package in `site-packages`, that resolved to the wrong module (`ImportError: cannot import name 'FakeDatabase'`). Fix it by importing directly from `conftest` (or extracting `FakeDatabase` into a dedicated `backend/tests/fakes.py` helper module).

### Remaining Steps to Finish Phase 3
1. Fix the `FakeDatabase` import in `backend/tests/test_test_generation.py` and run `python -m pytest -c backend/pytest.ini backend/tests -v`.
2. Build `TestGenerationTab.tsx` (AI Test Studio tab in `ProjectWorkspacePage.tsx`): provider availability badges (`/api/v1/ai/providers`), model input, file/AST symbol target selection, 10 category chips, optional behavioral spec textarea, `AI_GENERATED` provenance banner, token/cost/retry/injection-flag metadata, candidate approval toggle (`PATCH /api/v1/generated-tests/{id}/approval`), and assembled `pytest` Monaco viewer with Copy/Download.
3. Update `frontend/src/types/api.ts`, `frontend/src/lib/api.ts`, `README.md`, `docs/architecture.md`, and `docs/database.md`.
4. Run full backend pytest + Ruff check + `npm --prefix frontend run build`.
5. Commit and tag `phase-3-ai-test-generation`, then push to GitHub.

---

## 7. Remaining Roadmap (Phases 4–9)

- **Phase 4 — Execution Engine:** Disposable non-root Docker worker (`execution-worker/`), no network, CPU/mem/timeout caps, no Docker socket/host secrets, job state machine, SSE progress updates, `pytest` runner & logs. *(Install Docker Desktop before Phase 4.)*
- **Phase 5 — Testing Intelligence:** `coverage.py` / `pytest-cov`, mutation testing (`mutmut` or `cosmic-ray` inside Linux Docker worker — avoid `mutmut` fork issues on Windows), coverage & mutation dashboards, evidence-based defects.
- **Phase 6 — Feedback-Driven Testing:** Uncovered branches & surviving mutants fed back to LLM; multi-iteration comparison preserving negative/unchanged results.
- **Phase 7 — AI-Assisted Self-Healing:** Minimal patch proposal, unified diff viewer, explicit human approve/reject, working-copy application, regression verification & rollback.
- **Phase 8 — Research Laboratory:** 20–30 Python benchmark modules + separate specifications, Groups A/B/C (Manual, Conventional/Hypothesis, AI), repeated runs, stats & reproducibility logs.
- **Phase 9 — Finalization:** E2E tests, security review, CSV/PDF reports, UI polish, final documentation & live demo.
