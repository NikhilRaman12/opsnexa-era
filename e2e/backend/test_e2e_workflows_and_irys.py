"""E2E tests for Scenarios A-D, LangGraph topology, Agents overview, IRYS tamper detection, and 60-case benchmark."""

from app.db.models import BlackboardEntry, Incident
from app.integrations.irys_adapter import irys_adapter


def test_health_and_orchestrator_stack_contract(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"
    assert body["database_connected"] is True
    assert body["database_dialect"] == "sqlite"
    assert body["irys_mode"] == "local_blackboard_verifiable"
    assert body["gemini_mode"] == "deterministic_engine"
    assert body["github_mode"] == "demo_mode"
    assert body["jira_mode"] == "demo_mode"

    stack = body["orchestrator_stack"]
    assert stack["backend"] == "fastapi"
    assert stack["graph_orchestrator"] == "langgraph"
    assert stack["llm_framework"] == "langchain"
    assert stack["langchain_version"] != "unknown"
    assert stack["langgraph_version"] != "unknown"
    assert stack["fastapi_version"] != "unknown"


def test_agents_overview_and_graph_topology(client):
    agents_res = client.get("/api/v1/agents")
    assert agents_res.status_code == 200
    agents_body = agents_res.json()
    assert len(agents_body["agents"]) == 9
    assert isinstance(agents_body["recent_executions"], list)

    graph_res = client.get("/api/v1/agents/graph")
    assert graph_res.status_code == 200
    g = graph_res.json()
    assert len(g["nodes"]) == 9
    assert len(g["tools"]) == 6
    assert any(e["type"] == "conditional" and e["halt_to"] == "__end__" for e in g["edges"])


def test_all_four_scenarios_via_api_and_unknown_400(client):
    # Scenario A: Yield Analytics HTTP 500
    a = client.post("/api/v1/scenarios/a")
    assert a.status_code == 200
    ab = a.json()
    assert ab["result"]["workflow_status"] == "Completed"
    assert len(ab["result"]["completed_agents"]) == 9
    assert ab["result"]["priority"] == "P1"
    assert ab["result"]["resolver_group"] == "Yield Analytics Backend"
    assert ab["result"]["ticket_key"] is not None

    # Scenario B: 20-alert incident storm correlation
    b = client.post("/api/v1/scenarios/b")
    assert b.status_code == 200
    bb = b.json()
    assert bb["total_incidents_generated"] == 20
    assert bb["child_incidents_correlated"] == 19
    assert bb["duplicate_tickets_suppressed"] == 19
    assert len(bb["unique_tickets_created_or_linked"]) == 1

    # Scenario C: Interrupt after Agent 4 & stateful resume 5-9 without rerun
    c = client.post("/api/v1/scenarios/c")
    assert c.status_code == 200
    cb = c.json()
    assert cb["phase_1_interrupted"]["status"] == "Interrupted"
    assert len(cb["phase_1_interrupted"]["completed_before_interrupt"]) == 4
    assert cb["phase_2_recovered"]["restored_from_checkpoint_seq"] == 4
    assert len(cb["phase_2_recovered"]["skipped_without_rerun"]) == 4
    assert len(cb["phase_2_recovered"]["executed_remaining_agents"]) == 5
    assert cb["phase_2_recovered"]["final_status"] == "Completed"

    # Scenario D: Uncertain ownership & human approval gate
    d = client.post("/api/v1/scenarios/d")
    assert d.status_code == 200
    db_res = d.json()
    assert db_res["ownership_uncertain"] is True
    assert db_res["assigned_developer_id"] is None
    assert db_res["requires_human_approval"] is True
    assert db_res["approval_status"] == "Pending"

    # Scenario alias & invalid scenario
    bad = client.post("/api/v1/scenarios/nonexistent")
    assert bad.status_code == 400


def test_irys_explorer_filters_and_tamper_detection(client, db_session):
    state = client.get("/api/v1/irys/state?limit=25")
    assert state.status_code == 200
    s = state.json()
    assert s["total_checkpoints"] >= 9
    assert s["total_blackboard_entries"] >= 9
    assert s["adapter_status"]["mode"] == "local_blackboard_verifiable"
    assert s["live_irys_anchored_checkpoints"] == 0

    inc_id = s["checkpoints"][0]["incident_id"]
    inc_key = s["checkpoints"][0]["incident_key"]

    # Filter by incident_id
    filtered = client.get(f"/api/v1/irys/state?incident_id={inc_id}")
    assert filtered.status_code == 200
    assert all(cp["incident_id"] == inc_id for cp in filtered.json()["checkpoints"])

    # Verify by BOTH UUID and incident_key
    v_uuid = client.get(f"/api/v1/irys/verify/{inc_id}")
    v_key = client.get(f"/api/v1/irys/verify/{inc_key}")
    assert v_uuid.status_code == 200 and v_key.status_code == 200
    assert v_uuid.json()["blackboard_valid"] is True
    assert v_uuid.json()["checkpoint_chain_valid"] is True
    assert v_uuid.json()["is_live_onchain"] is False

    # Nonexistent incident -> 404
    assert client.get("/api/v1/irys/verify/INC-DOES-NOT-EXIST").status_code == 404

    # Tamper detection & clean restore
    inc = db_session.query(Incident).filter(Incident.id == inc_id).first()
    entry = db_session.query(BlackboardEntry).filter(BlackboardEntry.incident_id == inc.id).first()
    orig_payload = dict(entry.payload)
    try:
        entry.payload = {**orig_payload, "e2e_tampered": True}
        db_session.commit()
        v_bad = client.get(f"/api/v1/irys/verify/{inc.id}")
        assert v_bad.status_code == 200
        assert v_bad.json()["blackboard_valid"] is False
    finally:
        entry.payload = orig_payload
        db_session.commit()

    v_restored = client.get(f"/api/v1/irys/verify/{inc.id}")
    assert v_restored.json()["blackboard_valid"] is True


def test_benchmark_run_and_history_endpoint(client):
    run = client.post("/api/v1/benchmarks/run")
    assert run.status_code == 200
    bm = run.json()
    assert bm["total_cases"] == 60
    assert bm["classification_accuracy"] >= 0.90
    assert bm["resolver_group_accuracy"] >= 0.85
    assert bm["evidence_diagnosis_rate"] >= 0.95
    assert bm["recovery_success_rate"] == 1.0
    assert bm["duplicate_recall"] >= 0.85

    hist = client.get("/api/v1/benchmarks")
    assert hist.status_code == 200
    items = hist.json()["items"]
    assert len(items) >= 1
    assert items[0]["total_cases"] == 60

