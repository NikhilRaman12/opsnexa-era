"""E2E tests for Tickets, Knowledge Base, Ownership, Clusters, Integrations, SLA, Audit, Dashboard, and GitLab OSS."""

from conftest import auth_header


def test_ticket_full_lifecycle_and_error_cases(client, payloads, role_tokens):
    # Ensure at least one ticket exists
    listing = client.get("/api/v1/tickets")
    assert listing.status_code == 200
    items = listing.json()["items"]
    if not items:
        r = client.post("/api/v1/scenarios/a")
        assert r.status_code == 200
        items = client.get("/api/v1/tickets").json()["items"]
    assert len(items) >= 1

    ticket = items[0]
    t_key = ticket["ticket_key"]
    inc_id = ticket["incident_id"]

    # Detail lookup & honest provider boundary
    detail = client.get(f"/api/v1/tickets/{t_key}")
    assert detail.status_code == 200
    assert detail.json()["provider_lookup"]["provider"] in ("demo_jira", "live_jira", "servicenow")

    # Walk through every valid status transition
    hdr = auth_header(role_tokens["engineer"])
    for new_status in payloads["ticket_status_transitions"]:
        upd = client.patch(
            f"/api/v1/tickets/{t_key}",
            json={
                "status": new_status,
                "comment": f"E2E transition to {new_status}",
                "resolution_notes": "Resolved via E2E verification" if new_status == "Resolved" else None,
            },
            headers=hdr,
        )
        assert upd.status_code == 200
        assert upd.json()["status"] == new_status

    after = client.get(f"/api/v1/tickets/{t_key}").json()
    assert after["status"] == "Closed"
    assert after["escalation_level"] >= 1
    assert len(after["escalation_history"]) >= 1
    assert after["resolution_notes"] == "Resolved via E2E verification"

    # Incident status synced to Closed
    ws = client.get(f"/api/v1/incidents/{inc_id}").json()
    assert ws["incident"]["status"] == "Closed"

    # Filter by status
    closed_list = client.get("/api/v1/tickets?status=Closed")
    assert closed_list.status_code == 200
    assert any(t["ticket_key"] == t_key for t in closed_list.json()["items"])

    # Invalid ticket status -> 422; unknown ticket -> 404
    assert client.patch(f"/api/v1/tickets/{t_key}", json={"status": "InvalidStatus"}).status_code == 422
    assert client.get("/api/v1/tickets/TICKET-MISSING").status_code == 404
    assert client.patch("/api/v1/tickets/TICKET-MISSING", json={"status": "Open"}).status_code == 404


def test_knowledge_catalog_and_semantic_search(client, payloads):
    cat = client.get("/api/v1/knowledge")
    assert cat.status_code == 200
    cb = cat.json()
    assert len(cb["documents"]) >= 5
    assert len(cb["runbooks"]) >= 4

    for q in payloads["knowledge_queries"]:
        sr = client.post("/api/v1/knowledge/search", json={"query": q["query"], "top_k": 6})
        assert sr.status_code == 200
        sb = sr.json()
        assert sb["method"] == "tfidf_cosine_similarity"
        if "expect_ref_code" in q:
            assert q["expect_ref_code"] in [r["ref_code"] for r in sb["results"]]
        if "min_matches" in q:
            assert sb["total_matches"] >= q["min_matches"]

    # Query too short -> 422
    assert client.post("/api/v1/knowledge/search", json={"query": "a"}).status_code == 422


def test_ownership_clusters_integrations_sla_and_audit(client, payloads, role_tokens):
    # Ownership catalog
    own = client.get("/api/v1/ownership")
    assert own.status_code == 200
    ob = own.json()
    assert len(ob["applications"]) == 5
    assert len(ob["teams"]) == 6
    assert len(ob["developers"]) == 12
    for app_item in ob["applications"]:
        assert app_item["codeowners_mode"] == "demo_mode"
        assert app_item["codeowners_is_simulated"] is True
        assert app_item["codeowners_raw"]

    # Clusters
    cl = client.get("/api/v1/clusters")
    assert cl.status_code == 200
    assert "items" in cl.json()

    # Integrations transparency
    intg = client.get("/api/v1/integrations")
    assert intg.status_code == 200
    ib = intg.json()
    assert len(ib["integrations"]) >= 4
    assert ib["live_adapters"]["servicenow"]["is_live"] is False
    assert ib["live_adapters"]["irys"]["mode"] == "local_blackboard_verifiable"
    assert len(ib["sla_policies"]) == 4

    # SLA validation 422 & unknown priority 404
    admin_hdr = auth_header(role_tokens["admin"])
    for bad_sla in payloads["invalid_sla_payloads"]:
        assert client.put("/api/v1/sla-policies/P1", json=bad_sla, headers=admin_hdr).status_code == 422
    assert (
        client.put(
            "/api/v1/sla-policies/P9",
            json=payloads["sla_update_cases"][0]["payload"],
            headers=admin_hdr,
        ).status_code
        == 404
    )

    # Audit log captures mutations
    audit = client.get("/api/v1/audit?limit=100")
    assert audit.status_code == 200
    actions = {a["action"] for a in audit.json()["items"]}
    assert "user_login" in actions
    assert "ticket_updated" in actions or "sla_policy_updated" in actions


def test_gitlab_oss_list_ingest_and_idempotency(client):
    listing = client.get("/api/v1/gitlab/issues?prefer_live=false&limit=6")
    assert listing.status_code == 200
    lb = listing.json()
    assert lb["mode"] == "cached_oss_snapshot"
    assert len(lb["issues"]) == 6
    assert all(i["web_url"].startswith("https://gitlab.com/") for i in lb["issues"])

    ref = f"{lb['issues'][0]['project']}#{lb['issues'][0]['iid']}"
    r1 = client.post("/api/v1/gitlab/ingest", json={"limit": 1, "prefer_live": False, "selected_refs": [ref]})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["newly_ingested"] == 1
    assert b1["results"][0]["workflow_status"] in ("Completed", "Awaiting_Approval")

    # Second ingest must deduplicate idempotently
    r2 = client.post("/api/v1/gitlab/ingest", json={"limit": 1, "prefer_live": False, "selected_refs": [ref]})
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["newly_ingested"] == 0
    assert b2["already_existed"] == 1
    assert b2["results"][0]["incident_id"] == b1["results"][0]["incident_id"]


def test_dashboard_kpis_reflect_live_database_state(client):
    dash = client.get("/api/v1/dashboard")
    assert dash.status_code == 200
    db_body = dash.json()
    kpis = db_body["kpis"]
    assert kpis["total_incidents"] >= 1
    assert kpis["total_checkpoints"] >= 9
    assert len(db_body["application_health"]) == 5
    assert len(db_body["trend_7d"]) == 7
    assert len(db_body["by_severity"]) == 4

