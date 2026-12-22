# TestMind AI

**Research-Grade, Evidence-Backed AI Software Testing & Quality Intelligence Platform**

TestMind AI is a full-stack software testing laboratory designed to ingest Python source code, analyze it statically, generate and validate test cases using AI, execute tests in an isolated container environment, measure coverage and mutation scores, support feedback-driven test improvement and human-approved AI-assisted self-healing, and run reproducible comparative research experiments.

## Current Status — Phase 3: AI Test Generation & Validation

- [x] Repository layout, Git versioning, environment configuration, and architecture docs
- [x] FastAPI modular monolith backend (`/api/v1`) with MongoDB (Motor), structured logging + correlation IDs, standardized errors, rate limiting
- [x] Secure authentication (`POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`) using direct `bcrypt` hashing and `PyJWT`
- [x] Project management CRUD (`POST/GET/PATCH/DELETE /api/v1/projects`) with strict owner isolation, search, and pagination
- [x] React + TypeScript + Vite + Tailwind CSS frontend with dark/light theme, landing page, auth flows, dashboard, project workspace, and settings
- [x] Phase 2: Source ingestion (`.py` / `.zip` / paste), safe archive validation, immutable `source_versions`, Python AST parser, Ruff & Bandit static analysis (optional Semgrep reported honestly), and Monaco Editor viewer/workspace
- [x] Phase 3: Provider-neutral AI test generation (OpenAI & Google Gemini), nonce-delimited prompt-injection defense, AST-only validation & static safety warnings, human approval workflow, and AI Test Studio UI
- [ ] Phase 4: Isolated Docker execution worker & pytest runner
- [ ] Phase 5: Coverage, mutation testing, & evidence-based defect intelligence
- [ ] Phase 6: Feedback-driven iterative test improvement
- [ ] Phase 7: AI-assisted self-healing with diff review & regression verification
- [ ] Phase 8: Research Laboratory (manual vs. conventional vs. AI benchmarks)
- [ ] Phase 9: End-to-end tests, security audit, CSV/PDF reports & polish

## Quick Start

See [docs/setup.md](docs/setup.md) for full Windows/office-computer setup steps, MongoDB Atlas configuration, and prioritized tool installation.

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
Copy-Item ..\.env.example .\.env
# Edit .env with your MONGODB_URI and a strong JWT_SECRET_KEY
uvicorn app.main:app --reload --port 8010
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Run Backend Tests
```powershell
cd backend
pytest -v
```

## Documentation
- [Architecture](docs/architecture.md)
- [Database Schema & Indexes](docs/database.md)
- [Setup & Home/Office Sync Guide](docs/setup.md)
