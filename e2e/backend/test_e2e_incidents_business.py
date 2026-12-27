"""E2E tests for Incident APIs using multi-case realistic business payloads across all 5 apps."""

import uuid

from conftest import auth_header


def test_all_valid_business_payloads(client, payloads, role_tokens):
    hdr = auth_header(role_tokens["engineer"])

    for case in payloads["valid_incident_payloads"]:
        cid = case["case_id"]
        body = {**case["payload"], "idempotency_key": f"e2e-{cid}-{uuid.uuid4().hex[:8]}"}
        r = client.post("/api/v1/incidents", json=body, headers=hdr)
        assert r.status_code == 201, f"{cid} failed: {r.text}"
        data = r.json()
        inc = data["incident"]
        wf = data["workflow"]
        assert inc["incident_key"].startswith("INC-")
        assert wf is not None

        # Lookup by BOTH UUID and incident_key
        ws_uuid = client.get(f"/api/v1/incidents/{inc['id']}")
        ws_key = client.get(f"/api/v1/incidents/{inc['incident_key']}")
        assert ws_uuid.status_code == 200
        assert ws_key.status_code == 200
        ws = ws_uuid.json()

        expect = case.get("expect", {})
        if "application_name" in expect:
            assert inc["application_name"] == expect["application_name"], f"{cid}: app mismatch"
        if "resolver_group" in expect:
            assert inc["resolver_group"] == expect["resolver_group"], f"{cid}: resolver_group mismatch"
        if "priority_in" in expect:
            assert inc["priority"] in expect["priority_in"], f"{cid}: unexpected priority {inc['priority']}"
        if "workflow_status" in expect:
            assert wf["workflow_status"] == expect["workflow_status"], f"{cid}: workflow status mismatch"
        if "workflow_status_in" in expect:
            assert wf["workflow_status"] in expect["workflow_status_in"], f"{cid}: unexpected workflow status"
        if "completed_agents" in expect:
            assert len(wf["completed_agents"]) == expect["completed_agents"], f"{cid}: agent count mismatch"
        if "logs_supplied" in expect:
            assert ws["incident"]["logs_supplied"] is expect["logs_supplied"], f"{cid}: logs_supplied mismatch"
        if "ownership_uncertain" in expect:
            assert inc["ownership_uncertain"] is expect["ownership_uncertain"], f"{cid}: ownership_uncertain mismatch"
        if "requires_human_approval" in expect:
            assert inc["requires_human_approval"] is expect["requires_human_approval"], f"{cid}: approval flag mismatch"
        if "approval_status" in expect:
            assert inc["approval_status"] == expect["approval_status"], f"{cid}: approval_status mismatch"
        if "assigned_developer_name" in expect:
            assert inc["assigned_developer_name"] is expect["assigned_developer_name"], f"{cid}: dev must remain unassigned"

        # Secret-bearing log case: verify blackboard & checkpoints scrubbed all sensitive tokens
        for forbidden in case.get("forbidden_in_blackboard", []):
            bb_blob = str(ws["blackboard_entries"])
            cp_blob = str(ws["checkpoints"])
            assert forbidden not in bb_blob, f"{cid}: secret leaked into blackboard: {forbidden}"
            assert forbidden not in cp_blob, f"{cid}: secret leaked into checkpoint: {forbidden}"

        # Every processed incident must have a valid IRYS SHA-256 hash chain
        ver = client.get(f"/api/v1/irys/verify/{inc['id']}")
        assert ver.status_code == 200
        assert ver.json()["blackboard_valid"] is True
        assert ver.json()["checkpoint_chain_valid"] is True


def test_incident_idempotency_key_deduplication(client, role_tokens):
    idem_key = f"e2e-idem-{uuid.uuid4().hex}"
    payload = {
        "title": "Yield Analytics idempotency check HTTP 500",
        "description": "Submitting the same alert twice with identical idempotency_key must not create two records.",
        "raw_logs": "ERROR [yield-analytics] HTTP 500 idempotency test",
        "idempotency_key": idem_key,
        "auto_investigate": False,
    }
    r1 = client.post("/api/v1/incidents", json=payload, headers=auth_header(role_tokens["engineer"]))
    r2 = client.post("/api/v1/incidents", json=payload, headers=auth_header(role_tokens["engineer"]))
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["incident"]["id"] == r2.json()["incident"]["id"]

    # Manual /investigate trigger works for an un-investigated incident
    inc_id = r1.json()["incident"]["id"]
    inv = client.post(f"/api/v1/incidents/{inc_id}/investigate")
    assert inv.status_code == 200
    assert inv.json()["workflow_status"] in ("Completed", "Awaiting_Approval")


def test_duplicate_alert_correlation_and_ticket_suppression(client, payloads):
    pair = payloads["duplicate_correlation_pair"]
    r1 = client.post("/api/v1/incidents", json=pair["first"])
    r2 = client.post("/api/v1/incidents", json=pair["second"])
    assert r1.status_code == 201 and r2.status_code == 201

    inc1 = r1.json()["incident"]
    inc2 = r2.json()["incident"]
    assert inc2["is_duplicate"] is True
    assert inc2["parent_incident_id"] == inc1["id"]
    assert inc2["ticket_count"] == 0  # Suppressed duplicate ticket!


def test_interrupt_checkpoint_resume_without_rerun(client, role_tokens):
    hdr = auth_header(role_tokens["manager"])
    payload = {
        "title": "Yield Analytics interrupt & resume verification HTTP 500",
        "description": "Pipeline pauses after knowledge_intelligence and resumes cleanly from persisted checkpoint.",
        "raw_logs": "ERROR [yield-analytics] /src/api/dashboard/summary HTTP 500 QueuePool timeout",
        "auto_investigate": True,
        "interrupt_after": "knowledge_intelligence",
    }
    r = client.post("/api/v1/incidents", json=payload, headers=hdr)
    assert r.status_code == 201
    inc_id = r.json()["incident"]["id"]
    wf1 = r.json()["workflow"]
    assert wf1["workflow_status"] == "Interrupted"
    assert len(wf1["completed_agents"]) == 4

    res = client.post(f"/api/v1/incidents/{inc_id}/resume", json={}, headers=hdr)
    assert res.status_code == 200
    wf2 = res.json()
    assert wf2["workflow_status"] == "Completed"
    assert wf2["restored_from_checkpoint_seq"] == 4
    assert len(wf2["skipped_completed_agents"]) == 4
    assert len(wf2["executed_remaining_agents"]) == 5

    # Ensure zero retries on agents 1..4
    ws = client.get(f"/api/v1/incidents/{inc_id}").json()
    assert len(ws["executions"]) == 9
    for ex in ws["executions"]:
        assert ex["retries"] == 0
        assert ex["status"] == "Completed"


def test_approval_rejection_and_team_override(client, role_tokens):
    # Create a distinct unowned incident (unique HTTP code + path so it isn't deduplicated with BP-08) & reject it
    payload = {
        "title": "Cloud Deployment Manager experimental canary webhook rejection",
        "description": "Testing human rejection path on /deployer/experimental-canary/webhook-sink with missing CODEOWNERS.",
        "raw_logs": "ERROR [cloud-deployment-manager] /deployer/experimental-canary/webhook-sink WebhookDispatchError HTTP 502",
        "auto_investigate": True,
    }
    created = client.post("/api/v1/incidents", json=payload)
    assert created.status_code == 201
    inc_id = created.json()["incident"]["id"]
    assert created.json()["incident"]["approval_status"] == "Pending"

    rej = client.post(
        f"/api/v1/incidents/{inc_id}/approval",
        json={"decision": "reject", "notes": "Known sandbox flake; suppress ticket creation."},
        headers=auth_header(role_tokens["manager"]),
    )
    assert rej.status_code == 200
    assert rej.json()["decision"] == "rejected"

    ws = client.get(f"/api/v1/incidents/{inc_id}").json()
    assert ws["incident"]["approval_status"] == "Rejected"
    assert ws["incident"]["workflow_status"] == "Failed"
    assert len(ws["tickets"]) == 0


def test_incident_filtering_pagination_and_error_cases(client, payloads):
    # Filters & pagination
    all_res = client.get("/api/v1/incidents?limit=5&offset=0")
    assert all_res.status_code == 200
    assert all_res.json()["total"] >= 5
    assert len(all_res.json()["items"]) <= 5

    search_res = client.get("/api/v1/incidents?search=Yield%20Analytics")
    assert search_res.status_code == 200
    assert search_res.json()["total"] >= 1

    sev_res = client.get("/api/v1/incidents?severity=Critical")
    assert sev_res.status_code == 200
    for item in sev_res.json()["items"]:
        assert item["severity"] == "Critical"

    # Approval pending filter
    pend_res = client.get("/api/v1/incidents?approval_pending=true")
    assert pend_res.status_code == 200
    for item in pend_res.json()["items"]:
        assert item["approval_status"] == "Pending"

    # 404 cases
    assert client.get("/api/v1/incidents/does-not-exist-id").status_code == 404
    assert client.post("/api/v1/incidents/does-not-exist-id/investigate").status_code == 404
    assert client.post("/api/v1/incidents/does-not-exist-id/resume", json={}).status_code == 404
    assert client.post("/api/v1/incidents/does-not-exist-id/approval", json={"decision": "approve"}).status_code == 404

    # 422 validation cases
    for inv in payloads["invalid_incident_payloads"]:
        bad = dict(inv["payload"])
        if "repeat_title" in bad:
            bad["title"] = bad["title"] * bad.pop("repeat_title")
        r = client.post("/api/v1/incidents", json=bad)
        assert r.status_code == 422, f"{inv['case_id']} expected 422, got {r.status_code}"

    # Invalid approval decision pattern -> 422
    any_id = all_res.json()["items"][0]["id"]
    bad_dec = client.post(f"/api/v1/incidents/{any_id}/approval", json={"decision": "maybe"})
    assert bad_dec.status_code == 422

