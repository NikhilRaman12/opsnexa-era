# OpsNexa Era — End-to-End (E2E) Test Suite

Comprehensive automated E2E testing covering **all backend REST endpoints, all 5 RBAC roles, multi-case realistic business payloads across all 5 applications, LangGraph stateful recovery, IRYS SHA-256 tamper detection, GitLab OSS ingestion, 60-case benchmark execution, and all 10 frontend UI routes in real headless Chromium**.

## Folder Structure

```
e2e/
├── payloads/
│   └── business_payloads.json              # Synthetic multi-case business payloads, RBAC users, edge/negative cases
├── backend/
│   ├── conftest.py                         # Isolated temp SQLite DB fixture + seeded TestClient + 5 role JWT tokens
│   ├── test_e2e_auth_rbac.py               # Auth, least-privilege registration, JWT validation, 5-role RBAC matrix
│   ├── test_e2e_incidents_business.py      # All 5 apps, no-logs, secret redaction, unowned approval gate, dedup,
│   │                                       # interrupt/resume without rerun, reject path, filters, 404 & 422 cases
│   ├── test_e2e_workflows_and_irys.py      # Health/stack contract, 9 agents, LangGraph topology, Scenarios A-D,
│   │                                       # IRYS state filters, UUID/key verify, tamper detection, 60-case benchmark
│   └── test_e2e_platform_integrations.py   # Ticket lifecycle & sync, Knowledge TF-IDF search, Ownership catalog,
│                                           # Clusters, Integrations modes, SLA policies, Audit log, GitLab OSS, KPIs
├── frontend/
│   ├── package.json                        # playwright-core (uses installed Chrome/Edge; no 300MB browser download)
│   └── test_frontend_e2e.mjs               # Full browser E2E across all 10 routes, forms, modals, tabs, filters, RBAC
├── run_all_e2e.py                          # Single command runner (backend pytest + frontend build + browser E2E)
└── README.md
```

## Coverage Matrix

| Area | Endpoint / Route | Covered Cases |
|---|---|---|
| Auth & RBAC | `/auth/login`, `/auth/register`, `/auth/me`, `/auth/demo-accounts` | All 5 roles, invalid creds (`401`), bad/missing JWT (`401`), least-privilege registration, duplicate email (`409`), short password (`422`) |
| Incidents & Business Payloads | `POST/GET /incidents`, `GET /incidents/{id\|key}`, `/investigate`, `/resume`, `/approval` | All 5 apps (`Yield Analytics`, `Data Pipeline Monitor`, `Customer Portal`, `API Gateway`, `Cloud Deployment Manager`), no raw logs (`logs_supplied=false`), secret redaction gate, unowned canary (`assigned_developer_name=null`, human approval gate), idempotency dedup, duplicate alert correlation, interrupt/resume zero-retry, approve & reject paths, RBAC (`403`), filters/pagination, `404` & `422` |
| Agents & LangGraph | `/health`, `/agents`, `/agents/graph` | Stack metadata (`fastapi`, `langgraph`, `langchain`), 9 agents, 6 LangChain tools, conditional halt edges |
| Scenarios & Eval | `/scenarios/{a,b,c,d}`, `/benchmarks/run`, `/benchmarks` | Full A/B/C/D assertions, unknown scenario (`400`), 60-case benchmark accuracy thresholds & persistence |
| IRYS Blackboard | `/irys/state`, `/irys/verify/{id\|key}` | Filtering, honest mode labeling (`local_blackboard_verifiable`, `is_live_onchain=false`), live tamper detection & restore, `404` |
| Tickets & SLA | `GET/PATCH /tickets`, `PUT /sla-policies/{priority}` | Full transition walk (`In Progress` -> `Escalated` -> `Resolved` -> `Closed`), incident status sync, provider lookup, SLA RBAC (`401`/`403`/`200`), `404` & `422` |
| Knowledge & Ownership | `/knowledge`, `/knowledge/search`, `/ownership`, `/clusters`, `/integrations`, `/audit`, `/dashboard` | Multi-query TF-IDF search (`HIST-1042`), short query (`422`), 5 apps / 6 teams / 12 devs, `demo_mode` honesty, audit actions, KPI aggregation |
| GitLab OSS | `/gitlab/issues`, `/gitlab/ingest` | Cached OSS snapshot listing, real issue ingestion, idempotent deduplication |
| Frontend UI (all 10 routes) | `/`, `/incidents`, `/incidents/:id`, `/agents`, `/ownership`, `/tickets`, `/irys`, `/knowledge`, `/lab`, `/settings` | KPIs, RBAC Sign in/out modal (invalid + valid), New Incident modal sample submit, all 4 workspace tabs + hash verify, filters, Scenario D approval UI, GitLab OSS ingest UI, 60-case benchmark UI, 5-app Ownership switcher, Ticket status persistence across reload, IRYS verify UI, Knowledge semantic search UI, zero pageerror / console error / HTTP 5xx |

## How to Run

### Run Everything (Recommended)

```bash
cd e2e/frontend && npm install && cd ../..
backend/.venv/Scripts/python.exe e2e/run_all_e2e.py   # Windows
# On Linux/macOS: backend/.venv/bin/python e2e/run_all_e2e.py
```

### Run Backend E2E Only

```bash
cd backend
.venv/Scripts/python.exe -m pytest ../e2e/backend -v
```

### Run Frontend E2E Only (with backend running on `:8000` & frontend on `:4173`)

```bash
cd e2e/frontend
E2E_FRONTEND_URL=http://127.0.0.1:4173 npm run test:e2e
```

## Notes & Honest Scope Boundaries

- All backend and frontend E2E runs execute against **isolated temporary SQLite databases** — your local `backend/opsnexa.db` is never modified.
- External providers run in honest fallback modes during automated tests (`local_blackboard_verifiable`, `deterministic_engine`, `demo_mode`, `cached_oss_snapshot`) so tests are deterministic and require zero live API keys.
- All payloads, credentials, tokens, and emails in `payloads/business_payloads.json` are synthetic test fixtures.

