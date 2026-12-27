# OpsNexa Era

> **Every signal finds its resolution.**  
> Stateful Agentic Operations Intelligence — built for the **IRYS Hackathon**.

OpsNexa Era is a full-stack enterprise operations platform that transforms production incidents into evidence-backed, correlated, code-ownership-mapped, ticketed, and continuously tracked engineering workflows — powered by **9 specialized LangGraph agents** and an **IRYS-first Stateful Blackboard** with SHA-256 hash-chained checkpoints and secret redaction.

---

## Key Capabilities

- **9-Agent Stateful Orchestrator (LangGraph)** — Intake, Classification, Diagnostic, Knowledge, Correlation, Priority, Ownership, Ticket Execution, and Follow-up agents sharing typed state.
- **IRYS-First Stateful Blackboard & Recovery** — Append-only, typed, provenance-tracked blackboard with SHA-256 hash chaining, secret redaction gate, tamper detection, and checkpoint restore without re-running completed agents.
- **Honest Integration Boundaries** — Live REST adapters for GitHub, Jira Service Management, Gemini API, and IRYS Datachain with explicit `demo_mode` / `local_blackboard_verifiable` / `not_configured_untested` labels. Simulated outputs are never disguised as live results.
- **Enterprise Command Centre UI** — React + TypeScript + Tailwind CSS v4 + Recharts across 10 responsive dark-navy screens backed 100% by live database queries.
- **Governance & RBAC** — JWT authentication across 5 roles (`Administrator`, `Operations Manager`, `Operations Engineer`, `Developer`, `Incident Reporter`), human approval gates for uncertain ownership, audit trails, and rate limiting.
- **4 Reproducible Demonstration Scenarios + 60-Case Benchmark Suite** — Executable directly from the UI (`/lab`) or API.

---

## Quick Start (Local Development)

### Backend (FastAPI + SQLAlchemy + LangGraph)

```bash
cd backend
uv venv .venv --python 3.11
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"   # Windows
# On Linux/macOS: uv pip install --python .venv/bin/python -e ".[dev]"

.venv/Scripts/uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

API Swagger docs: `http://127.0.0.1:8000/docs`

### Frontend (React + Vite + TypeScript + Tailwind CSS)

```bash
cd frontend
npm install
npm run dev
```

UI Command Centre: `http://localhost:5173`

### Docker Compose (PostgreSQL + pgvector + Backend + Frontend)

```bash
docker compose up --build
```

UI: `http://localhost:8080` · API: `http://localhost:8000/api/v1/health`

---

## Synthetic Demo Accounts

| Role | Email | Password |
|---|---|---|
| Administrator | `admin@opsnexa.local` | `Admin@1234` |
| Operations Manager | `manager@opsnexa.local` | `Manager@1234` |
| Operations Engineer | `engineer@opsnexa.local` | `Engineer@1234` |
| Developer | `developer@opsnexa.local` | `Dev@1234` |
| Incident Reporter | `reporter@opsnexa.local` | `Reporter@1234` |

*(All users, developers, teams, repositories, incidents, and logs are synthetic.)*

---

## Running Tests

```bash
cd backend
.venv/Scripts/python.exe -m pytest -v
```

---

## Documentation Index

- [ARCHITECTURE.md](./ARCHITECTURE.md) — System design, 9-agent DAG, IRYS Blackboard model, and schema
- [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) — REST endpoints and payload contracts
- [SECURITY.md](./SECURITY.md) — RBAC, sanitization gate, threat controls, and honest autonomy boundaries
- [DEMO_GUIDE.md](./DEMO_GUIDE.md) — Step-by-step hackathon presentation walkthrough
- [EVALUATION.md](./EVALUATION.md) — Real measured 60-case benchmark execution results
- [CONTRIBUTING.md](./CONTRIBUTING.md) — Contribution guidelines
- [BUILD_STATUS.md](./BUILD_STATUS.md) — Verified milestone log and live-credential checklist
