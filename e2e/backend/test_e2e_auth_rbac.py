"""E2E tests for Authentication, Registration, JWT validation, and 5-Role RBAC matrix."""

from conftest import auth_header


def test_demo_accounts_catalog(client):
    r = client.get("/api/v1/auth/demo-accounts")
    assert r.status_code == 200
    body = r.json()
    assert len(body["accounts"]) == 5
    roles = {a["role"] for a in body["accounts"]}
    assert roles == {
        "Administrator",
        "Operations Manager",
        "Operations Engineer",
        "Developer",
        "Incident Reporter",
    }
    # Ensure no password hashes or passwords leaked
    for acc in body["accounts"]:
        assert "password" not in acc
        assert "password_hash" not in acc


def test_login_all_five_roles_and_me(client, payloads, role_tokens):
    for role_key, creds in payloads["auth_users"].items():
        me = client.get("/api/v1/auth/me", headers=auth_header(role_tokens[role_key]))
        assert me.status_code == 200
        body = me.json()
        assert body["email"] == creds["email"]
        assert body["role"] == creds["role"]
        assert len(body["available_roles"]) == 5


def test_login_invalid_credentials_and_bad_tokens(client):
    # Wrong password
    bad_pw = client.post("/api/v1/auth/login", json={"email": "admin@opsnexa.local", "password": "WrongPassword!"})
    assert bad_pw.status_code == 401

    # Unknown user
    bad_user = client.post("/api/v1/auth/login", json={"email": "nobody@opsnexa.local", "password": "Password@123"})
    assert bad_user.status_code == 401

    # Missing Bearer header
    assert client.get("/api/v1/auth/me").status_code == 401

    # Malformed JWT
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-jwt"}).status_code == 401


def test_register_enforces_least_privilege_and_uniqueness(client):
    email = "e2e.new.user@opsnexa.local"
    # Attempt privilege escalation by sending role=Administrator
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "E2E Least Privilege User",
            "password": "StrongPassword@123",
            "role": "Administrator",
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["role"] == "Incident Reporter"  # Never grants Administrator!
    assert body["access_token"]

    # Duplicate registration must return 409 Conflict
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": email.upper(),
            "full_name": "Duplicate Attempt",
            "password": "StrongPassword@123",
        },
    )
    assert dup.status_code == 409

    # Short password validation (422)
    short_pw = client.post(
        "/api/v1/auth/register",
        json={"email": "short@opsnexa.local", "full_name": "Short PW", "password": "123"},
    )
    assert short_pw.status_code == 422


def test_sla_policy_rbac_matrix_all_roles(client, role_tokens, payloads):
    case = payloads["sla_update_cases"][0]
    url = f"/api/v1/sla-policies/{case['priority']}"

    # Unauthenticated -> 401
    assert client.put(url, json=case["payload"]).status_code == 401

    # Allowed: Administrator, Operations Manager
    for allowed in ("admin", "manager"):
        r = client.put(url, json=case["payload"], headers=auth_header(role_tokens[allowed]))
        assert r.status_code == 200, f"{allowed} should be allowed to update SLA"
        assert r.json()["priority"] == case["priority"]

    # Forbidden: Operations Engineer, Developer, Incident Reporter
    for denied in ("engineer", "developer", "reporter"):
        r = client.put(url, json=case["payload"], headers=auth_header(role_tokens[denied]))
        assert r.status_code == 403, f"{denied} must NOT be allowed to update SLA"


def test_approval_rbac_matrix(client, role_tokens):
    # Distinct unowned experimental canary incident so it never correlates with BP-08 in other test files
    payload = {
        "title": "Cloud Deployment Manager experimental canary rbac check",
        "description": "Unowned experimental canary queue stalled under /deployer/experimental-canary/rbac-check with missing CODEOWNERS.",
        "raw_logs": "ERROR [cloud-deployment-manager] /deployer/experimental-canary/rbac-check CanaryRbacTimeout HTTP 503",
        "source": "prometheus_alert",
        "environment": "production",
        "auto_investigate": True,
    }
    created = client.post("/api/v1/incidents", json=payload, headers=auth_header(role_tokens["reporter"]))
    assert created.status_code == 201
    inc_id = created.json()["incident"]["id"]
    assert created.json()["incident"]["approval_status"] == "Pending"

    # Developer and Incident Reporter MUST receive 403
    for denied in ("developer", "reporter"):
        r = client.post(
            f"/api/v1/incidents/{inc_id}/approval",
            json={"decision": "approve", "notes": f"Unauthorized attempt by {denied}"},
            headers=auth_header(role_tokens[denied]),
        )
        assert r.status_code == 403, f"{denied} must receive 403 on approval"

    # Operations Engineer IS permitted to approve
    ok = client.post(
        f"/api/v1/incidents/{inc_id}/approval",
        json={"decision": "approve", "notes": "Approved by Ops Engineer during E2E test."},
        headers=auth_header(role_tokens["engineer"]),
    )
    assert ok.status_code == 200
    assert ok.json()["decision"] == "approved"
    assert ok.json()["workflow"]["workflow_status"] == "Completed"

