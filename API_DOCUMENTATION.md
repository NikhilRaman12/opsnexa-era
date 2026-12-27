# OpsNexa Era — API Documentation

Base URL: `/api/v1` · Interactive OpenAPI: `/docs`

## System
- `GET /health` — DB status, dialect, and honest adapter modes (`irys_mode`, `gemini_mode`, `github_mode`, `jira_mode`).

## Authentication & RBAC
- `POST /auth/login` — `{ email, password }` → JWT bearer token + user profile.
- `POST /auth/register` — Public registration (always assigns least-privilege `Incident Reporter`).
- `GET /auth/me` — Current authenticated user profile.
- `GET /auth/demo-accounts` — Lists synthetic hackathon demo accounts.

## Dashboard & Incidents
- `GET /dashboard` — Real SQL-aggregated KPIs, 7-day trend, severity breakdown, and 5-app health matrix.
- `GET /incidents?search=&severity=&status=&application_id=&priority=&approval_pending=` — Filtered incident list.
- `POST /incidents` — Ingest incident & optionally trigger full 9-agent workflow (supports `interrupt_after` for recovery demos).
- `GET /incidents/{id_or_key}` — Full Investigation Workspace payload (findings, executions, tickets, cluster, checkpoints, blackboard, events).
- `POST /incidents/{id_or_key}/investigate?interrupt_after=` — Run workflow for an incident.
- `POST /incidents/{id_or_key}/resume` — Restore latest persisted checkpoint and run only incomplete agents.
- `POST /incidents/{id_or_key}/approval` — `{ decision: "approve"|"reject", notes }` (enforces RBAC: Admin / Ops Manager / Ops Engineer).

## Multi-Agent, IRYS & Enterprise Views
- `GET /agents` — All 9 agents with live stats, avg confidence, retries, and recent executions.
- `GET /irys/state` — Global blackboard/checkpoint counts, recent checkpoints, and provenance log.
- `GET /irys/verify/{id_or_key}` — Recompute and verify SHA-256 hash chain integrity for an incident.
- `GET /ownership` — Applications, components, CODEOWNERS, recent commits, teams, developers.
- `GET /tickets` — Ticket list with provider/simulation badges.
- `PATCH /tickets/{id_or_key}` — Update status, escalate, or record resolution notes.
- `GET /knowledge` — Runbooks, historical incidents, and known errors.
- `POST /knowledge/search` — `{ query, top_k }` TF-IDF cosine similarity retrieval.
- `GET /clusters` — Correlated incident clusters.
- `GET /integrations` — Live vs demo adapter statuses & SLA policies.
- `PUT /sla-policies/{priority}` — Update SLA policy thresholds.
- `GET /audit` — Recent security & operational audit records.

## Scenarios & Evaluation
- `POST /scenarios/a` — Production API Failure (Yield Analytics HTTP 500).
- `POST /scenarios/b` — Incident Storm (20 related API Gateway 502 alerts).
- `POST /scenarios/c` — Stateful Recovery (interrupt after Agent 4, restore & resume 5–9).
- `POST /scenarios/d` — Uncertain Ownership (human approval gate, no arbitrary dev).
- `POST /benchmarks/run` — Execute 60 synthetic labeled benchmark cases live and record results.
- `GET /benchmarks` — Historical benchmark runs.
