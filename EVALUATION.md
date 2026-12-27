# OpsNexa Era — Evaluation & Benchmark Results

All metrics below are **actual measured outputs** from executing `app/services/benchmarks.py` (`execute_benchmark_suite`) on **60 labeled synthetic enterprise incident cases** across all 5 applications (`Yield Analytics`, `Data Pipeline Monitor`, `Customer Portal`, `API Gateway`, `Cloud Deployment Manager`) plus uncertain-ownership and incident-storm edge cases.

No numbers are fabricated or estimated.

## Latest Measured Run

- **Run ID:** `866114af-b4dc-47f0-8b5f-46df7289ed1f`
- **Engine Mode:** `deterministic_engine` (offline/repeatable; live Gemini optional via `ENABLE_LIVE_GEMINI=true`)
- **Total Cases:** `60`
- **Total Execution Duration:** `8,781 ms`

| Metric | Measured Value | Notes |
|---|---:|---|
| Classification Accuracy | **100.0%** | 60 / 60 correctly mapped to target application |
| Resolver-Group Accuracy | **100.0%** | 60 / 60 routed to expected team/queue |
| Duplicate Detection Precision | **100.0%** | `TP = 9, FP = 0` |
| Duplicate Detection Recall | **100.0%** | `TP = 9, FN = 0` |
| Priority Classification Accuracy | **91.67%** | 55 / 60 exact match (`BM-CP-01..05` SSO login outage scored `P1` vs expected `P2` under policy threshold `>= 80`) |
| Evidence-Supported Diagnosis Rate | **100.0%** | 60 / 60 produced diagnosis citing supplied evidence or explicit honesty note |
| Ticket Creation Success Rate | **100.0%** | Every eligible non-duplicate, approved case created a unique SHA-256-keyed `demo_jira` ticket |
| Workflow Recovery Success Rate | **100.0%** | Case interrupted after Agent 3, checkpoint restored, resumed cleanly to completion |
| Human-Review Gate Rate | **16.67%** | Exactly 10 / 60 uncertain-ownership cases paused for human approval with zero arbitrary developer assignment |

## Confusion Counts (Duplicate Detection)

- True Positives (`TP`): `9`
- False Positives (`FP`): `0`
- False Negatives (`FN`): `0`
- True Negatives (`TN`): `51`

## Caveats & Transparency

1. Cases are synthetic, deterministic benchmark templates designed to verify pipeline logic, routing, correlation, recovery, and governance gates — not production enterprise SLA data.
2. Live `GEMINI_API_KEY` inference accuracy, live GitHub REST latency, and live Jira API throughput will differ from `deterministic_engine` / `demo_mode`.
3. Non-storm cases in the benchmark runner temporarily scope prior benchmark records to `Closed` so template reuse does not masquerade as false-positive production clones.

## Reproducing

```bash
cd backend
.venv/Scripts/python.exe -m pytest -v
# Or trigger interactively via UI (/lab -> "Run 60-Case Benchmark Now") or:
curl -X POST http://127.0.0.1:8000/api/v1/benchmarks/run
```
