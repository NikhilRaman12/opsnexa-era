"""Comprehensive automated test suite for OpsNexa Era backend."""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Use isolated temp DB for every test run
_TMP_DB = os.path.join(tempfile.gettempdir(), "opsnexa_pytest.db")
if os.path.exists(_TMP_DB):
    os.remove(_TMP_DB)
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
os.environ["ENABLE_LIVE_GEMINI"] = "false"
os.environ["IRYS_ENABLE_EXTERNAL_UPLOAD"] = "false"

from app.core.sanitization import sanitize_payload, sanitize_text  # noqa: E402
from app.db.models import AgentExecution, BlackboardEntry, Incident, Ticket  # noqa: E402
from app.db.seed import seed_database  # noqa: E402
from app.db.session import Base, get_db, init_db  # noqa: E402
from app.integrations.irys_adapter import irys_adapter  # noqa: E402
from app.main import app  # noqa: E402
from app.services.benchmarks import execute_benchmark_suite  # noqa: E402
from app.services.scenarios import run_scenario_a, run_scenario_b, run_scenario_c, run_scenario_d  # noqa: E402


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def db_session():
    from app.db.session import SessionLocal
    db = SessionLocal()
    seed_database(db)
    yield db
    db.close()


def test_health_and_honest_modes(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"
    assert data["irys_mode"] == "local_blackboard_verifiable"
    assert data["github_mode"] == "demo_mode"
    assert data["jira_mode"] == "demo_mode"


def test_auth_login_and_rbac(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@opsnexa.local", "password": "Admin@1234"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "Administrator"

    bad = client.post("/api/v1/auth/login", json={"email": "admin@opsnexa.local", "password": "wrong"})
    assert bad.status_code == 401


def test_sanitization_gate_redacts_secrets():
    raw = "Error connecting postgres://admin:supersecret@db:5432/prod api_key=sk_test_1234567890abcdef contact alice@corp.com"
    clean, rules = sanitize_text(raw)
    assert "supersecret" not in clean
    assert "sk_test_1234567890abcdef" not in clean
    assert "alice@corp.com" not in clean
    assert "DB_URL_CRED" in rules
    assert "API_KEY" in rules
    assert "EMAIL" in rules

    obj_clean, obj_rules = sanitize_payload({"raw_logs": "secret stuff", "safe": "ok", "password": "pw"})
    assert "secret stuff" not in str(obj_clean)
    assert obj_clean["safe"] == "ok"
    assert any("raw_logs" in r for r in obj_rules)


def test_scenario_a_yield_analytics_api_failure(db_session):
    res = run_scenario_a(db_session)
    assert res["result"]["workflow_status"] == "Completed"
    assert len(res["result"]["completed_agents"]) == 9
    assert res["result"]["priority"] == "P1"
    assert res["result"]["resolver_group"] == "Yield Analytics Backend"
    assert res["result"]["ticket_key"] is not None

    verify = irys_adapter.verify_incident_chain(db_session, res["incident_id"])
    assert verify["blackboard_valid"] is True
    assert verify["checkpoint_chain_valid"] is True
    assert verify["checkpoints_checked"] == 9
    assert verify["is_live_onchain"] is False  # Honest labeling!


def test_scenario_b_incident_storm_correlation(db_session):
    res = run_scenario_b(db_session, count=20)
    assert res["total_incidents_generated"] == 20
    assert res["child_incidents_correlated"] == 19
    assert res["duplicate_tickets_suppressed"] == 19
    assert res["cluster_key"] is not None
    assert len(res["unique_tickets_created_or_linked"]) == 1


def test_scenario_c_stateful_recovery_no_rerun(db_session):
    res = run_scenario_c(db_session)
    p1 = res["phase_1_interrupted"]
    p2 = res["phase_2_recovered"]
    assert p1["status"] == "Interrupted"
    assert len(p1["completed_before_interrupt"]) == 4
    assert p2["restored_from_checkpoint_seq"] == 4
    assert len(p2["skipped_without_rerun"]) == 4
    assert len(p2["executed_remaining_agents"]) == 5
    assert p2["final_status"] == "Completed"
    assert p2["ticket_key"] is not None

    # Verify completed agents 1..4 were NOT retried (retries == 0)
    execs = (
        db_session.query(AgentExecution)
        .filter(AgentExecution.incident_id == res["incident_id"])
        .all()
    )
    assert len(execs) == 9
    for ex in execs:
        assert ex.retries == 0
        assert ex.status == "Completed"


def test_scenario_d_uncertain_ownership_and_approval(client, db_session):
    res = run_scenario_d(db_session)
    assert res["ownership_uncertain"] is True
    assert res["assigned_developer_id"] is None  # NEVER arbitrarily assign!
    assert res["requires_human_approval"] is True
    assert res["approval_status"] == "Pending"
    assert res["recommended_resolver_group"] == "Cloud Deployment & Infra"

    # Reporter role cannot approve (RBAC check)
    rep_tok = client.post("/api/v1/auth/login", json={"email": "reporter@opsnexa.local", "password": "Reporter@1234"}).json()["access_token"]
    forbid = client.post(
        f"/api/v1/incidents/{res['incident_id']}/approval",
        json={"decision": "approve", "notes": "unauthorized"},
        headers={"Authorization": f"Bearer {rep_tok}"},
    )
    assert forbid.status_code == 403

    # Operations Manager CAN approve -> resumes & creates ticket!
    mgr_tok = client.post("/api/v1/auth/login", json={"email": "manager@opsnexa.local", "password": "Manager@1234"}).json()["access_token"]
    ok = client.post(
        f"/api/v1/incidents/{res['incident_id']}/approval",
        json={"decision": "approve", "notes": "Verified Cloud Infra owns experimental canary queue."},
        headers={"Authorization": f"Bearer {mgr_tok}"},
    )
    assert ok.status_code == 200
    assert ok.json()["workflow"]["workflow_status"] == "Completed"
    assert ok.json()["workflow"]["ticket_key"] is not None


def test_irys_tamper_detection(db_session):
    inc = db_session.query(Incident).first()
    assert inc is not None
    # Tamper a copy via entry payload mutation then verify fails, then restore!
    entry = db_session.query(BlackboardEntry).filter(BlackboardEntry.incident_id == inc.id).first()
    orig_payload = dict(entry.payload)
    entry.payload = {**orig_payload, "tampered": True}
    db_session.flush()
    v_bad = irys_adapter.verify_incident_chain(db_session, inc.id)
    assert v_bad["blackboard_valid"] is False
    # Restore
    entry.payload = orig_payload
    db_session.flush()
    v_good = irys_adapter.verify_incident_chain(db_session, inc.id)
    assert v_good["blackboard_valid"] is True


def test_knowledge_semantic_search_and_dashboard(client):
    sr = client.post("/api/v1/knowledge/search", json={"query": "Yield Analytics HTTP 500 connection pool"})
    assert sr.status_code == 200
    data = sr.json()
    assert data["total_matches"] >= 2
    assert "HIST-1042" in [r["ref_code"] for r in data["results"]]

    dash = client.get("/api/v1/dashboard")
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["total_incidents"] >= 23
    assert kpis["duplicate_suppressed"] >= 19
    assert len(dash.json()["application_health"]) == 5


def test_benchmark_60_cases(db_session):
    bm = execute_benchmark_suite(db_session)
    assert bm["total_cases"] == 60
    assert bm["classification_accuracy"] >= 0.90
    assert bm["resolver_group_accuracy"] >= 0.85
    assert bm["evidence_diagnosis_rate"] >= 0.95
    assert bm["recovery_success_rate"] == 1.0
    assert bm["duplicate_recall"] >= 0.85


def test_sla_policy_rbac(client):
    payload = {
        "response_minutes": 10,
        "resolution_minutes": 90,
        "escalation_minutes": 20,
        "auto_escalate": True,
    }
    # Unauthenticated must be 401 (never spoof Administrator)
    unauth = client.put("/api/v1/sla-policies/P1", json=payload)
    assert unauth.status_code == 401

    # Reporter must be 403
    rep_tok = client.post(
        "/api/v1/auth/login",
        json={"email": "reporter@opsnexa.local", "password": "Reporter@1234"},
    ).json()["access_token"]
    forbid = client.put(
        "/api/v1/sla-policies/P1",
        json=payload,
        headers={"Authorization": f"Bearer {rep_tok}"},
    )
    assert forbid.status_code == 403

    # Administrator must succeed
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@opsnexa.local", "password": "Admin@1234"},
    ).json()["access_token"]
    ok = client.put(
        "/api/v1/sla-policies/P1",
        json=payload,
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert ok.status_code == 200
    assert ok.json()["priority"] == "P1"


def test_adapters_and_ticket_lifecycle(client):
    from app.integrations.github_adapter import github_adapter, parse_codeowners
    from app.integrations.jira_adapter import jira_adapter
    from app.integrations.servicenow_adapter import servicenow_adapter

    rules = parse_codeowners("# comment\n/src/api/* @org/backend\n")
    assert len(rules) == 1 and rules[0]["pattern"] == "/src/api/*"

    gh_meta = github_adapter.get_repository_metadata("yield-analytics")
    assert gh_meta["mode"] == "demo_mode" and gh_meta["is_simulated"] is True
    gh_commits = github_adapter.get_recent_commits("yield-analytics")
    assert len(gh_commits) >= 1 and gh_commits[0]["is_simulated"] is True

    jira_demo = jira_adapter.get_ticket("OPS-DEMO-ABCDEF12")
    assert jira_demo["provider"] == "demo_jira" and jira_demo["found"] is True

    sn = servicenow_adapter.get_ticket("INC001")
    assert sn["status"] == "not_configured_untested" and sn["found"] is False

    tickets_res = client.get("/api/v1/tickets")
    assert tickets_res.status_code == 200
    items = tickets_res.json()["items"]
    assert len(items) >= 1
    t_key = items[0]["ticket_key"]

    detail = client.get(f"/api/v1/tickets/{t_key}")
    assert detail.status_code == 200
    assert detail.json()["provider_lookup"]["provider"] in ("demo_jira", "live_jira", "servicenow")

    esc = client.patch(f"/api/v1/tickets/{t_key}", json={"status": "Escalated", "comment": "SLA breach check"})
    assert esc.status_code == 200
    detail2 = client.get(f"/api/v1/tickets/{t_key}").json()
    assert detail2["escalation_level"] >= 1
    assert len(detail2["escalation_history"]) >= 1


def test_core_explorer_endpoints(client):
    assert client.get("/api/v1/agents").status_code == 200
    assert len(client.get("/api/v1/agents").json()["agents"]) == 9
    assert client.get("/api/v1/ownership").status_code == 200
    assert len(client.get("/api/v1/ownership").json()["applications"]) == 5
    assert client.get("/api/v1/clusters").status_code == 200
    assert client.get("/api/v1/integrations").status_code == 200
    assert client.get("/api/v1/audit").status_code == 200

    irys_state = client.get("/api/v1/irys/state")
    assert irys_state.status_code == 200
    body = irys_state.json()
    assert body["total_checkpoints"] >= 9
    inc_id = body["checkpoints"][0]["incident_id"]
    verify = client.get(f"/api/v1/irys/verify/{inc_id}")
    assert verify.status_code == 200
    assert verify.json()["blackboard_valid"] is True
    assert verify.json()["checkpoint_chain_valid"] is True


def test_alembic_migration_round_trip():
    import sqlite3
    import subprocess
    import sys

    mig_db = os.path.join(tempfile.gettempdir(), "opsnexa_alembic_test.db")
    if os.path.exists(mig_db):
        os.remove(mig_db)
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{mig_db.replace(os.sep, '/')}"}
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alembic_exe = os.path.join(os.path.dirname(sys.executable), "alembic.exe" if os.name == "nt" else "alembic")

    up = subprocess.run([alembic_exe, "upgrade", "head"], cwd=backend_dir, env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr

    conn = sqlite3.connect(mig_db)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert {"incidents", "blackboard_entries", "workflow_checkpoints", "tickets", "audit_records", "alembic_version"}.issubset(tables)

    down = subprocess.run([alembic_exe, "downgrade", "base"], cwd=backend_dir, env=env, capture_output=True, text=True)
    assert down.returncode == 0, down.stderr

    if os.path.exists(mig_db):
        os.remove(mig_db)


def test_langchain_langgraph_fastapi_stack(client):
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda
    from app.agents.llm_client import gemini_client
    from app.agents.tools import OPS_TOOLS, inspect_repo_codeowners, sanitize_sensitive_text, check_ticket_status

    # Verify /health exposes exact FastAPI + LangChain + LangGraph stack metadata
    health = client.get("/api/v1/health").json()
    stack = health["orchestrator_stack"]
    assert stack["backend"] == "fastapi"
    assert stack["graph_orchestrator"] == "langgraph"
    assert stack["llm_framework"] == "langchain"
    assert stack["langchain_version"] != "unknown"
    assert stack["langgraph_version"] != "unknown"
    assert stack["fastapi_version"] != "unknown"

    # Verify /agents/graph exposes compiled StateGraph conditional edges & LangChain tools
    topo = client.get("/api/v1/agents/graph")
    assert topo.status_code == 200
    body = topo.json()
    assert len(body["nodes"]) == 9
    assert any(e["type"] == "conditional" and e["halt_to"] == "__end__" for e in body["edges"])
    assert len(body["tools"]) == len(OPS_TOOLS) == 6

    # Verify real LangChain @tool invocations
    san = sanitize_sensitive_text.invoke({"text": "api_key=sk_test_1234567890abcdef"})
    assert "sk_test_1234567890abcdef" not in san["sanitized_text"]
    co = inspect_repo_codeowners.invoke({"repo_slug": "yield-analytics"})
    assert co["codeowners"]["mode"] == "demo_mode"
    tk = check_ticket_status.invoke({"external_id": "OPS-DEMO-12345678", "provider": "jira"})
    assert tk["provider"] == "demo_jira"

    # Verify LangChain LCEL chain (ChatPromptTemplate | model | JsonOutputParser) end-to-end
    fake_llm = RunnableLambda(lambda _msg: AIMessage(content='{"app":"Yield Analytics","confidence":0.95}'))
    chain = gemini_client.build_json_chain("sys", "user", llm=fake_llm)
    parsed = chain.invoke({"system_prompt": "Return JSON", "user_prompt": "Yield Analytics HTTP 500"})
    assert parsed == {"app": "Yield Analytics", "confidence": 0.95}


def test_gitlab_oss_issues_ingest_and_idempotency(client):
    from app.agents.tools import fetch_gitlab_oss_issues

    # Verify LangChain tool reads verified real OSS GitLab snapshot
    tool_res = fetch_gitlab_oss_issues.invoke({"limit": 4, "prefer_live": False})
    assert tool_res["mode"] == "cached_oss_snapshot"
    assert len(tool_res["issues"]) == 4
    assert all(i["is_real_oss"] is True and i["web_url"].startswith("https://gitlab.com/") for i in tool_res["issues"])

    # Verify REST list endpoint
    listing = client.get("/api/v1/gitlab/issues?prefer_live=false&limit=6")
    assert listing.status_code == 200
    issues = listing.json()["issues"]
    assert len(issues) == 6

    target_ref = f"{issues[0]['project']}#{issues[0]['iid']}"
    # First ingest creates real OSS incident (is_synthetic=False) & runs 9-agent workflow
    r1 = client.post("/api/v1/gitlab/ingest", json={"limit": 1, "prefer_live": False, "selected_refs": [target_ref]})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["newly_ingested"] == 1
    item1 = b1["results"][0]
    assert item1["workflow_status"] in ("Completed", "Awaiting_Approval")
    if item1["workflow_status"] == "Completed":
        assert item1["completed_agents"] == 9
    else:
        # Honest governance gate: paused cleanly after Agent 7 (Ownership) via LangGraph conditional edge!
        assert item1["completed_agents"] == 7

    # Verify incident workspace records is_synthetic=False, source='gitlab_oss', and valid IRYS hash chain
    ws = client.get(f"/api/v1/incidents/{item1['incident_id']}").json()
    assert ws["incident"]["source"] == "gitlab_oss"
    assert ws["incident"]["is_synthetic"] is False
    if item1["workflow_status"] == "Awaiting_Approval":
        assert ws["incident"]["assigned_developer_name"] is None  # Never arbitrarily assign!
    ver = client.get(f"/api/v1/irys/verify/{item1['incident_id']}").json()
    assert ver["blackboard_valid"] is True
    assert ver["checkpoint_chain_valid"] is True

    # Second ingest is idempotent (no duplicate incident!)
    r2 = client.post("/api/v1/gitlab/ingest", json={"limit": 1, "prefer_live": False, "selected_refs": [target_ref]})
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["newly_ingested"] == 0
    assert b2["already_existed"] == 1
    assert b2["results"][0]["incident_id"] == item1["incident_id"]
