# OpsNexa Era — Build Status & Verification Log

**Updated:** 2026-12-26  
**Project Root:** `C:\Users\Nikhil Raman K\.gemini\antigravity\scratch\opsnexa-era`

## Completed & Verified Milestones

- [x] Full FastAPI + SQLAlchemy 2.0 + Alembic backend (`backend/app/`) with 21 relational tables compatible with PostgreSQL 16 (`pgvector`) and local SQLite WAL.
- [x] Verified Alembic initial migration (`alembic/versions/0001_initial_schema.py`, fixed `alembic.ini` qualnames + added `script.py.mako` + SQLite `render_as_batch`); `upgrade head` -> `downgrade base` round-trip tested in pytest.
- [x] Synthetic enterprise seed data for all 5 applications, 6 teams, 12 developers, 16 components (including intentionally unowned `Experimental Canary Hook`), 5 runbooks, 8 historical/known-error KB docs, 4 SLA policies, and 5 RBAC demo accounts.
- [x] **9-Agent Stateful LangChain + LangGraph Orchestrator** (`app/agents/`): `langchain` (`1.7.1`), `langchain-core` (`1.9.6`), `langchain-google-genai` (`4.6.1`), and `langgraph` (`1.3.6`). Includes LCEL `ChatPromptTemplate | ChatGoogleGenerativeAI | JsonOutputParser` client (`llm_client.py`), 5 registered LangChain `@tool`s (`tools.py`), `RunnableLambda` nodes, `add_conditional_edges` early-halt routing to `END`, `RunnableConfig` metadata/tags, retries, idempotency, confidence tracking, evidence refs, human approval gate, and `GET /api/v1/agents/graph`.
- [x] **IRYS-First Stateful Blackboard Adapter** (`app/integrations/irys_adapter.py`) implementing the IRYS Stateful Swarms (`dl1683/irys-stateful-swarms`) typed provenance-tracked blackboard with SHA-256 hash chaining, tamper detection, and strict secret-redaction gate (`app/core/sanitization.py`); explicitly distinguished from optional Irys Datachain (`@irys/upload`) anchoring.
- [x] Provider-independent adapters: GitHub, **GitLab Public OSS Issues** (`gitlab_adapter.py`, live REST API v4 + verified 12-issue timestamped snapshot across `gitlab-org/gitlab-runner`, `gitlab-org/gitaly`, `gitlab-org/gitlab-pages`, `fdroid/fdroidserver`, `gitlab-org/cli` ingested idempotently as real `is_synthetic=False` incidents/tickets), Jira Service Management (including `get_ticket`, `GET /api/v1/tickets/{id}`, and explicit `live_attempted` / `fallback_reason` transparency), ServiceNow (explicitly `not_configured_untested`), Gemini API (optional live + `deterministic_engine`), Notifications.
- [x] Hardened RBAC & honest audit attribution: `PUT /api/v1/sla-policies/{priority}` enforces `Administrator` / `Operations Manager`; `decide_approval` rejects unauthenticated requests in production and never spoofs privileged identities in non-production demo mode.
- [x] All 4 demonstration scenarios verified end-to-end (A, B, C, D).
- [x] Pure-Python TF-IDF + cosine similarity semantic search over runbooks and historical incidents.
- [x] **10-screen React + TypeScript + Tailwind CSS v4 + Recharts frontend** (`frontend/`) — fixed `IrysExplorer.tsx` tamper-detection alert styling (red rose alert on invalid chain); production Vite build passed (`tsc -b && vite build`, `dist/` built cleanly in 7.28s).
- [x] Automated pytest suite expanded to **14 tests — 14 passed in 27.11s with zero warnings** (covering health, RBAC, SLA RBAC, sanitization, Scenarios A/B/C/D, tamper detection, knowledge search, 60-case benchmark, adapters/tickets, explorer endpoints, and Alembic migration round-trip).
- [x] Real 60-case benchmark suite executed and recorded in `EVALUATION.md` (`866114af-b4dc-47f0-8b5f-46df7289ed1f`).
- [x] Fixed SHA-256 ticket key collision bug discovered during 60-case stress testing (`jira_adapter.py`).
- [x] Dockerfiles, `docker-compose.yml` (`pgvector/pgvector:pg16`), Cloud Run `cloudbuild.yaml`, `.env.example`, and complete docs (`README.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `SECURITY.md`, `DEMO_GUIDE.md`, `EVALUATION.md`, `CONTRIBUTING.md`).

## Known Limitations & Live Credential Checklist

| Capability | Current Status | Action Required for Live Mode |
|---|---|---|
| IRYS On-Chain Datachain Anchoring | `local_blackboard_verifiable` (SHA-256 hash chain verified locally; NOT labeled as on-chain) | Provide `IRYS_PRIVATE_KEY`, set `IRYS_ENABLE_EXTERNAL_UPLOAD=true`, and connect a funded TypeScript `@irys/sdk` ANS-104 signing relay |
| Gemini Live Reasoning | Key detected in host env; `ENABLE_LIVE_GEMINI=false` by default for deterministic tests | Set `ENABLE_LIVE_GEMINI=true` in `.env` to enable live Gemini JSON calls |
| GitHub API | `demo_mode` (synthetic CODEOWNERS & commits) | Provide `GITHUB_TOKEN` + `GITHUB_DEFAULT_ORG` |
| Jira Service Management | `demo_mode` (`demo_jira`, `is_simulated=true`) | Provide `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT_KEY` |
| ServiceNow | `not_configured_untested` (interface only) | Implement live tests against an actual ServiceNow instance |
| Docker Desktop | Docker CLI installed (`28.5.1`), daemon not running during local session | Start Docker Desktop to test `docker compose up --build` against PostgreSQL 16 + pgvector |
| Playwright E2E | Not installed in local session (disk space constrained at ~3 GB free) | Optional: `npm i -D @playwright/test && npx playwright install chromium` when disk permits |
