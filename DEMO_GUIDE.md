# OpsNexa Era — Hackathon Demo Guide

**Tagline:** *Every signal finds its resolution.*

## Pre-Flight
1. Start backend on `:8000` and frontend on `:5173` (or run `docker compose up --build`).
2. Open the Command Centre (`/`). Notice live database metrics start clean — zero fabricated numbers.
3. Click **Sign in (RBAC)** in the top right and select **Ops Manager** (`manager@opsnexa.local` / `Manager@1234`).

## 5-Minute Live Demonstration Script

1. **Scenario A — Production API Failure** (`/lab` → *Execute Scenario A*)
   - Submits Yield Analytics HTTP 500 with synthetic SQLAlchemy QueuePool logs.
   - Open the Investigation Workspace to show: root-cause hypothesis citing supplied log lines, historical match `HIST-1042`, CODEOWNERS match `/src/api/dashboard/* → @liam-oconnor`, Priority `P1`, and `OPS-DEMO-*` ticket explicitly badged `SIMULATED · DEMO MODE`.
   - Click **Verify Hash Chain** to cryptographically verify all 9 SHA-256 checkpoints & blackboard entries.

2. **Scenario B — Incident Storm (20 Alerts)** (`/lab` → *Execute Scenario B*)
   - Fires 20 API Gateway HTTP 502/upstream-timeout alerts across zones.
   - Show result: **1 parent incident**, **19 child incidents correlated**, **19 duplicate tickets suppressed**, **1 unique ticket created**.

3. **Scenario C — Stateful Recovery** (`/lab` → *Execute Scenario C*)
   - Pipeline runs Agents 1–4, persists checkpoint `#4`, interrupts, reloads from DB, restores checkpoint `#4`, **skips Agents 1–4 (0 retries!)**, runs Agents 5–9, and creates the ticket.
   - Open `/irys` to inspect checkpoints, `restored_count = 1`, and provenance entries.

4. **Scenario D — Uncertain Ownership** (`/lab` → *Execute Scenario D*)
   - Targets `/deployer/experimental-canary/hook` where CODEOWNERS is incomplete.
   - Verify NO individual developer is arbitrarily assigned, recommended group is `Cloud Deployment & Infra`, and the **Human Approval Gate** pauses ticket creation.
   - Click **Approve & Create Ticket** as Ops Manager to complete execution.

5. **60-Case Live Evaluation** (`/lab` → *Run 60-Case Benchmark Now*)
   - Runs 60 labeled synthetic cases through the real orchestrator and renders live accuracy, precision, recall, evidence, ticket, recovery, and human-review metrics.
