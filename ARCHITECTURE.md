# OpsNexa Era — Architecture

## 1. End-to-End Flow (FastAPI + LangChain + LangGraph)

- **Backend API:** Python **FastAPI** (`app/main.py`, Pydantic v2, SQLAlchemy 2.0, Alembic)
- **LLM & Tool Framework:** **LangChain** (`langchain`, `langchain-core`, `langchain-google-genai`):
  - `app/agents/llm_client.py`: LCEL pipeline `ChatPromptTemplate | ChatGoogleGenerativeAI | JsonOutputParser` (plus `.with_structured_output()`), falling back honestly to `deterministic_engine` when `ENABLE_LIVE_GEMINI=false`.
  - `app/agents/tools.py`: 5 typed LangChain `@tool` interfaces (`search_knowledge_base`, `inspect_repo_codeowners`, `check_ticket_status`, `verify_irys_blackboard`, `sanitize_sensitive_text`).
- **Stateful Graph Orchestrator:** **LangGraph** (`app/agents/orchestrator.py`):
  - 9-node `StateGraph(IncidentWorkflowState)` wrapping each agent in `langchain_core.runnables.RunnableLambda`.
  - Real `add_conditional_edges` routers halt immediately at `END` on `interrupted` or `awaiting_approval`.
  - `RunnableConfig` metadata/tags passed into `compiled.invoke()`.
  - Topology exposed at `GET /api/v1/agents/graph`; stack versions reported at `GET /api/v1/health`.

```
PRODUCTION SIGNAL
  → Agent 1: Intake Intelligence (normalize, extract HTTP codes/errors/paths, error signature)
  → Agent 2: Classification Intelligence (app, component, category, domain, confidence)
  → Agent 3: Diagnostic Intelligence (evidence-backed hypotheses strictly from supplied logs/report)
  → Agent 4: Knowledge Intelligence (TF-IDF cosine similarity over historical incidents & runbooks)
  → Agent 5: Correlation Intelligence (24h duplicate detection, clustering, parent-child links)
  → Agent 6: Priority Intelligence (impact + urgency scoring, SLA policy & risk)
  → Agent 7: Ownership Intelligence (CODEOWNERS + DB mapping + on-call check; NO arbitrary dev assignment)
  → Agent 8: Ticket Execution (policy & human approval gate, idempotent dedup, Jira/demo_jira adapter)
  → Agent 9: Follow-up Intelligence (SLA monitoring cadence & escalation armed)
```

## 2. IRYS-First Stateful Blackboard

Inspired by the official **IRYS Stateful Swarms** blackboard architecture (`dl1683/irys-stateful-swarms`, distinct from the separate Irys Datachain `@irys/upload` network), agents do **not** pass brittle free-form chat transcripts. Every agent commits typed, structured findings to an append-only **Blackboard** (`blackboard_entries`) and persists a sanitized snapshot (`workflow_checkpoints`) after every node:

- **Canonical hashing:** `SHA-256(prev_hash | seq | entry_type | source_agent | canonical_json(payload))`
- **Provenance links:** Each entry references `parent_entry_ids` and `evidence_refs`.
- **Sanitization gate:** `app/core/sanitization.py` strips API keys, bearer tokens, private keys, DB credentials, passwords, emails, SSNs, credit cards, and `raw_logs` before checkpointing or external upload.
- **Tamper detection:** `GET /api/v1/irys/verify/{incident_id}` recomputes both hash chains from genesis.
- **Honest persistence modes:**
  - `local_blackboard_verifiable` (default): Relational DB persistence implementing the Stateful Swarms blackboard with SHA-256 hash chaining. Explicitly **not** labeled as an on-chain Irys Datachain transaction.
  - `live_devnet` / `live_mainnet`: Optional external Irys Datachain receipt anchoring enabled only with `IRYS_PRIVATE_KEY` + `IRYS_ENABLE_EXTERNAL_UPLOAD=true` and an ANS-104 `@irys/upload` / `@irys/sdk` signing relay.

## 3. Database Schema (19+ Relational Tables)

- Identity & RBAC: `users`, `audit_records`
- Enterprise Catalog: `teams`, `developers`, `applications`, `components`, `ownership_mappings`, `sla_policies`
- Incidents & Correlation: `incidents`, `incident_events`, `incident_clusters`
- Multi-Agent Execution: `agent_executions`, `agent_findings`
- Ticketing: `tickets`, `ticket_assignments`
- Knowledge: `runbooks`, `knowledge_documents`
- IRYS Stateful Layer: `blackboard_entries`, `workflow_checkpoints`
- Config & Evaluation: `integration_configs`, `benchmark_runs`

Compatible with **PostgreSQL 16 + pgvector** (Docker/Cloud Run) and **SQLite WAL** (zero-setup local dev & tests).

## 4. External Integration Boundaries

| Provider | Live Mode | Fallback Mode | Notes |
|---|---|---|---|
| **IRYS** | `live_devnet` / `live_mainnet` | `local_blackboard_verifiable` | Requires ANS-104 signer (`@irys/sdk`) for real tx IDs |
| **Google Gemini** | `live_gemini` | `deterministic_engine` | Controlled via `ENABLE_LIVE_GEMINI=true` |
| **GitHub** | `live` (REST v3) | `demo_mode` | Local synthetic CODEOWNERS & commits |
| **Jira Service Mgmt** | `live` (REST v3) | `demo_jira` (`is_simulated=true`) | Idempotent ticket creation & comments |
| **ServiceNow** | — | `not_configured_untested` | Provider interface only; never claims live |
| **Notifications** | `live_webhook` | `demo_mode` | Structured JSON log output locally |
