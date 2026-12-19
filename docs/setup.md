# TestMind AI — Setup & Home/Office Sync Guide

## Python & Tooling Decisions
- **Python 3.11.9** is completely sufficient and recommended across Phases 1–9. No upgrade needed.
- **No Redis, Celery, or Qdrant needed.** The platform uses MongoDB as its sole primary datastore.
- **No `pnpm`, `uv`, or `poetry` required.** Standard `npm` and `python -m venv` + `pip` keep setup identical and simple on both computers.

## Prioritized Dependency Roadmap
1. **Priority 1 — Needed Now (Phase 1):**
   - MongoDB Atlas (Free M0 cluster) — recommended so Home and Office PCs share the same database — OR local MongoDB 8.0 (`mongodb://localhost:27017`).
   - Add Git (`C:\Program Files\Git\cmd`) to Windows `PATH` if you want to run `git` without the full path.
   - Python virtual environment (`backend/.venv`) with `requirements.txt` & `requirements-dev.txt`.
   - Frontend dependencies via `npm install` in `frontend/`.
2. **Priority 2 — Needed for Phase 2:**
   - `ruff`, `bandit` (added to `requirements.txt` in Phase 2).
3. **Priority 3 — Needed for Phase 3:**
   - OpenAI (`OPENAI_API_KEY`) and/or Google Gemini (`GEMINI_API_KEY`) API key in `.env`.
4. **Priority 4 — Needed for Phase 4 & 5:**
   - **Docker Desktop** (with WSL2 backend) for isolated non-root test execution and Linux-based mutation testing (`mutmut` / `cosmic-ray`).
   - `coverage`, `pytest-cov`, `hypothesis` (inside worker image and dev env).

## Connecting to MongoDB Atlas (Recommended)
1. Create a free M0 cluster at MongoDB Atlas.
2. Create a database user (strong password, read/write access to `testmind_ai`).
3. Under *Network Access*, allow your Home IP and Office IP (avoid leaving `0.0.0.0/0` permanently enabled).
4. Copy the `mongodb+srv://...` connection string into `backend/.env` as `MONGODB_URI`.
5. Generate a strong JWT secret:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   Paste it into `JWT_SECRET_KEY` in `backend/.env`.

## Working Across Home & Office Computers (Git)
1. Create an empty private repository on GitHub (e.g., `testmind-ai`).
2. From the project root:
   ```powershell
   git remote add origin https://github.com/<your-username>/testmind-ai.git
   git push -u origin main --tags
   ```
3. On your office computer:
   ```powershell
   git clone https://github.com/<your-username>/testmind-ai.git
   ```
   Then recreate `backend/.venv`, copy `.env.example` to `backend/.env` (never commit `.env`), paste your `MONGODB_URI` & `JWT_SECRET_KEY`, and run `npm install` in `frontend/`.
4. Use phase tags (`phase-1-foundation`, `phase-2-source-intelligence`, ...) to track clean milestones.
