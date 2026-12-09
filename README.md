# MEMORY — Enterprise AI Company Operating & Memory Platform (V1)

Built with **FastAPI**, **CrewAI**, **Qdrant** (free embedded vector database), **SQLAlchemy**, and **React + TypeScript + Tailwind CSS**.

## Core Capabilities Implemented
1. **5 Specialized CrewAI AI Managers + Single-Box Router** (`app/services/crew_agents.py`):
   - **Operations / Executive Manager** — Tasks, follow-ups, meetings, standups, weekly reports.
   - **HR Manager** — Employee documents, onboarding/offboarding, leave, payroll workflows.
   - **Documentation Manager** — SOPs, templates, drafting, versioning, review reminders.
   - **Technology Manager** — Architecture records (ADRs), API/backend docs, releases.
   - **Legal / Compliance Manager** — Contracts, NDAs, renewals, compliance alerts.
   - **Single Search Box**: One unified input box (`POST /api/v1/ai/query`) routes intent to the right CrewAI manager(s), executes RBAC-checked actions, and returns grounded Qdrant citations.
2. **Corporate Hierarchy Login & Security** (`app/core/security.py`):
   - 5-tier RBAC hierarchy: `executive` (L5) > `hr_admin` (L4) > `dept_manager` (L3) > `team_lead` (L2) > `employee` (L2 scoped).
   - Bcrypt password hashing, HS256 JWT auth, HTTP security headers, sliding-window rate limiting, immutable `AuditLog`, and **Qdrant clearance-level filtering** (`clearance_required <= user.clearance_level`) to prevent cross-tier data leakage.
3. **Meeting & Call Notes + Document Vault**:
   - Upload PDF, DOCX, TXT, MD, CSV, VTT/SRT files.
   - Capture live meeting notes & transcripts, automatically extracting **Summary**, **Decisions**, and **Action Items** -> auto-created **Tasks** + Qdrant vector indexing.
4. **Scalable V2 Integrations Hub** (`app/services/integrations/`):
   - Modular `IntegrationAdapter` interface & webhook endpoints (`/api/v1/integrations/webhooks/{provider}`) ready for **Microsoft Meet/Teams**, **Google Meet**, **Slack**, **Gmail**, **Google Drive**, and **GitHub**.

---

## Quick Start

### 1. Backend (FastAPI + CrewAI + Qdrant)
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env  # then edit .env if using a hosted AI provider
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
SQLite and embedded Qdrant are the free local defaults. For hosted generation, set `LLM_PROVIDER=openai` with `OPENAI_API_KEY`, or `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` in `backend/.env`. Ollama works with `LLM_PROVIDER=ollama` and a locally running Ollama server. Retrieval and deterministic local responses need no provider key. Replace `SECRET_KEY` with a strong random value before deployment. Qdrant Cloud is optional; configure its URL/key only for remote mode.

For hosted use, set `DATABASE_URL` to PostgreSQL and configure Qdrant Cloud with `QDRANT_MODE=remote`, `QDRANT_URL`, and `QDRANT_API_KEY`. Uploaded originals use local filesystem storage; on hosts with ephemeral filesystems, configure a persistent disk or uploaded files can be lost on redeploy. Use `SENDGRID_API_KEY` plus `SMTP_FROM_EMAIL` for email alerts over HTTPS, or configure SMTP. Meeting reminders are stored in the notification inbox and can also be dispatched from a scheduled job with `python -m app.services.reminder_job`. See [Render deployment notes](deploy/render/README.md) for required environment values and plan limitations.

### 2. Frontend (React + Vite + Tailwind)
```powershell
cd frontend
npm ci
npm run dev
```
Open `http://localhost:5173`.

### Demo Corporate Hierarchy Accounts (Password: `Memory@2026!`)
| Role | Clearance | Email |
| :--- | :--- | :--- |
| Executive / CEO | L5 | `ceo@memory.ai` |
| HR & Compliance Officer | L4 | `hr@memory.ai` |
| Engineering Manager | L3 | `tech.manager@memory.ai` |
| Platform Team Lead | L2 | `lead@memory.ai` |
| Software Engineer | L2 (Scoped) | `employee@memory.ai` |

### 3. Run Automated Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
