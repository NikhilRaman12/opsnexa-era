"""Deterministic synthetic enterprise seed data for OpsNexa Era.

All users, teams, developers, repositories, incidents, and logs are synthetic.
"""

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import (
    Application,
    Component,
    Developer,
    IntegrationConfig,
    KnowledgeDocument,
    OwnershipMapping,
    Runbook,
    SLAPolicy,
    Team,
    User,
)

DEMO_USERS = [
    ("admin@opsnexa.local", "Elena Vance", "Admin@1234", "Administrator"),
    ("manager@opsnexa.local", "Marcus Chen", "Manager@1234", "Operations Manager"),
    ("engineer@opsnexa.local", "Priya Nair", "Engineer@1234", "Operations Engineer"),
    ("developer@opsnexa.local", "Liam O'Connor", "Dev@1234", "Developer"),
    ("reporter@opsnexa.local", "Sofia Reyes", "Reporter@1234", "Incident Reporter"),
]


SYNTHETIC_CODEOWNERS = {
    "yield-analytics": """# OpsNexa Synthetic CODEOWNERS — Yield Analytics
/src/api/dashboard/*          @opsnexa-analytics-be @liam-oconnor @maya-patel
/src/services/metrics/*       @opsnexa-analytics-be @maya-patel
/src/web/dashboard/*          @opsnexa-analytics-fe @chloe-kim
/src/db/migrations/*          @opsnexa-data-platform @arjun-mehta
""",
    "data-pipeline-monitor": """# OpsNexa Synthetic CODEOWNERS — Data Pipeline Monitor
/pipelines/ingest/*           @opsnexa-data-platform @arjun-mehta @david-park
/pipelines/transform/*        @opsnexa-data-platform @david-park
/monitors/sla_alerts/*        @opsnexa-data-platform @arjun-mehta
""",
    "customer-portal": """# OpsNexa Synthetic CODEOWNERS — Customer Portal
/portal/web/*                 @opsnexa-portal @noah-garcia @hannah-wright
/portal/auth/*                @opsnexa-platform-sec @zara-ali
/portal/billing/*             @opsnexa-portal @hannah-wright
""",
    "api-gateway": """# OpsNexa Synthetic CODEOWNERS — API Gateway
/gateway/routing/*            @opsnexa-platform-sre @daniel-brooks @ravi-sharma
/gateway/ratelimit/*          @opsnexa-platform-sre @ravi-sharma
/gateway/auth-middleware/*    @opsnexa-platform-sec @zara-ali
""",
    "cloud-deployment-manager": """# OpsNexa Synthetic CODEOWNERS — Cloud Deployment Manager
/deployer/terraform/*         @opsnexa-cloud-infra @grace-liu @omar-hassan
/deployer/k8s-controller/*    @opsnexa-cloud-infra @omar-hassan
# NOTE: /deployer/experimental-canary/* intentionally unowned for Scenario D verification
""",
}


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently seed all foundational enterprise tables."""
    settings = get_settings()
    counts = {}

    # 1. Users (all 5 roles)
    u_count = 0
    for email, name, pw, role in DEMO_USERS:
        if not db.query(User).filter(User.email == email).first():
            db.add(User(email=email, full_name=name, password_hash=hash_password(pw), role=role))
            u_count += 1
    db.flush()
    counts["users_created"] = u_count

    # 2. Teams
    teams_spec = [
        ("Yield Analytics Engineering", "yield-analytics-eng", "Yield Analytics Backend", "#ops-yield", "yield-oncall@opsnexa.local", "Primary-A", "Owns Yield Analytics APIs, aggregations, and dashboard endpoints."),
        ("Data Platform Engineering", "data-platform-eng", "Data Platform & Pipelines", "#ops-data", "data-oncall@opsnexa.local", "Primary-B", "Owns ETL ingestion, schema transformations, and pipeline SLA monitoring."),
        ("Customer Portal Team", "customer-portal-team", "Customer Experience Engineering", "#ops-portal", "portal-oncall@opsnexa.local", "Primary-C", "Owns customer-facing web portal, sessions, and billing UI."),
        ("Platform SRE & Gateway", "platform-sre", "Platform SRE / API Gateway", "#ops-sre", "sre-oncall@opsnexa.local", "Follow-the-Sun", "Owns API Gateway routing, TLS, rate limiting, and ingress availability."),
        ("Cloud Infrastructure Team", "cloud-infra", "Cloud Deployment & Infra", "#ops-cloud", "cloud-oncall@opsnexa.local", "Primary-D", "Owns Terraform automation, Kubernetes controllers, and CI/CD rollouts."),
        ("Platform Security & IAM", "platform-sec", "Security & Identity Engineering", "#ops-sec", "sec-oncall@opsnexa.local", "Sec-OnCall", "Owns OAuth/JWT middleware, API keys, and access control."),
    ]
    teams: dict[str, Team] = {}
    for name, slug, rg, slack, email, rot, desc in teams_spec:
        t = db.query(Team).filter(Team.slug == slug).first()
        if not t:
            t = Team(name=name, slug=slug, resolver_group=rg, slack_channel=slack, escalation_email=email, on_call_rotation=rot, description=desc)
            db.add(t)
            db.flush()
        teams[slug] = t
    counts["teams"] = len(teams)

    # 3. Synthetic Developers
    devs_spec = [
        ("Liam O'Connor", "liam.oconnor@opsnexa.local", "liam-oconnor", "Staff Backend Engineer", "yield-analytics-eng", True, True, ["python", "fastapi", "postgres", "dashboard-api"]),
        ("Maya Patel", "maya.patel@opsnexa.local", "maya-patel", "Senior Backend Engineer", "yield-analytics-eng", False, True, ["python", "sql", "analytics", "caching"]),
        ("Chloe Kim", "chloe.kim@opsnexa.local", "chloe-kim", "Senior Frontend Engineer", "yield-analytics-eng", False, True, ["react", "typescript", "charts"]),
        ("Arjun Mehta", "arjun.mehta@opsnexa.local", "arjun-mehta", "Principal Data Engineer", "data-platform-eng", True, True, ["spark", "airflow", "kafka", "etl"]),
        ("David Park", "david.park@opsnexa.local", "david-park", "Senior Data Engineer", "data-platform-eng", False, True, ["dbt", "bigquery", "python"]),
        ("Noah Garcia", "noah.garcia@opsnexa.local", "noah-garcia", "Tech Lead - Portal", "customer-portal-team", True, True, ["react", "nextjs", "graphql"]),
        ("Hannah Wright", "hannah.wright@opsnexa.local", "hannah-wright", "Senior Full-Stack Engineer", "customer-portal-team", False, True, ["node", "payments", "billing"]),
        ("Daniel Brooks", "daniel.brooks@opsnexa.local", "daniel-brooks", "Staff SRE", "platform-sre", True, True, ["envoy", "nginx", "kubernetes", "tls"]),
        ("Ravi Sharma", "ravi.sharma@opsnexa.local", "ravi-sharma", "Senior SRE", "platform-sre", False, True, ["ratelimit", "redis", "prometheus"]),
        ("Grace Liu", "grace.liu@opsnexa.local", "grace-liu", "Staff Cloud Architect", "cloud-infra", True, True, ["terraform", "gcp", "cloud-run"]),
        ("Omar Hassan", "omar.hassan@opsnexa.local", "omar-hassan", "Senior Platform Engineer", "cloud-infra", False, True, ["kubernetes", "helm", "argocd"]),
        ("Zara Ali", "zara.ali@opsnexa.local", "zara-ali", "Principal Security Engineer", "platform-sec", True, True, ["oauth", "jwt", "iam", "mtls"]),
    ]
    devs: dict[str, Developer] = {}
    for full_name, email, gh, title, team_slug, on_call, avail, tags in devs_spec:
        d = db.query(Developer).filter(Developer.email == email).first()
        if not d:
            d = Developer(
                full_name=full_name,
                email=email,
                github_handle=gh,
                title=title,
                team_id=teams[team_slug].id,
                is_on_call=on_call,
                is_available=avail,
                expertise_tags=tags,
            )
            db.add(d)
            db.flush()
        devs[gh] = d
    counts["developers"] = len(devs)

    # 4. Applications (5 required enterprise applications)
    apps_spec = [
        ("Yield Analytics", "yield-analytics", "Real-time portfolio yield & financial analytics dashboard and aggregation APIs.", "Critical", "Tier-1", "https://github.com/opsnexa-demo/yield-analytics", "yield-analytics-eng"),
        ("Data Pipeline Monitor", "data-pipeline-monitor", "Streaming ETL observability, Kafka ingestion pipelines, and freshness SLA monitors.", "High", "Tier-1", "https://github.com/opsnexa-demo/data-pipeline-monitor", "data-platform-eng"),
        ("Customer Portal", "customer-portal", "External customer self-service portal, SSO authentication, and subscription billing.", "Critical", "Tier-1", "https://github.com/opsnexa-demo/customer-portal", "customer-portal-team"),
        ("API Gateway", "api-gateway", "Central edge routing, TLS termination, rate limiting, and JWT verification layer.", "Critical", "Tier-0", "https://github.com/opsnexa-demo/api-gateway", "platform-sre"),
        ("Cloud Deployment Manager", "cloud-deployment-manager", "GitOps deployment orchestration, Terraform runner, and Kubernetes canary controller.", "High", "Tier-2", "https://github.com/opsnexa-demo/cloud-deployment-manager", "cloud-infra"),
    ]
    apps: dict[str, Application] = {}
    for name, slug, desc, crit, tier, repo, owner_slug in apps_spec:
        a = db.query(Application).filter(Application.slug == slug).first()
        if not a:
            a = Application(
                name=name,
                slug=slug,
                description=desc,
                business_criticality=crit,
                tier=tier,
                repository_url=repo,
                health_status="Healthy",
                owner_team_id=teams[owner_slug].id,
            )
            db.add(a)
            db.flush()
        apps[slug] = a
    counts["applications"] = len(apps)

    # 5. Components & Ownership Mappings
    comps_spec = [
        # Yield Analytics
        ("yield-analytics", "Dashboard API", "/src/api/dashboard/*", "Backend API", "Python 3.11 / FastAPI", True, "yield-analytics-eng", "liam-oconnor", "maya-patel", "/src/api/dashboard/* @opsnexa-analytics-be @liam-oconnor @maya-patel", 0.96, True),
        ("yield-analytics", "Metrics Aggregation Service", "/src/services/metrics/*", "Backend API", "Python / SQLAlchemy", True, "yield-analytics-eng", "maya-patel", "liam-oconnor", "/src/services/metrics/* @opsnexa-analytics-be @maya-patel", 0.94, True),
        ("yield-analytics", "Dashboard Web UI", "/src/web/dashboard/*", "Frontend UI", "React / TypeScript", False, "yield-analytics-eng", "chloe-kim", "liam-oconnor", "/src/web/dashboard/* @opsnexa-analytics-fe @chloe-kim", 0.92, True),
        ("yield-analytics", "Analytics Schema & Migrations", "/src/db/migrations/*", "Database", "PostgreSQL 16", True, "data-platform-eng", "arjun-mehta", "maya-patel", "/src/db/migrations/* @opsnexa-data-platform @arjun-mehta", 0.90, True),
        # Data Pipeline Monitor
        ("data-pipeline-monitor", "Stream Ingestion Worker", "/pipelines/ingest/*", "Data Pipeline", "Python / Kafka", True, "data-platform-eng", "arjun-mehta", "david-park", "/pipelines/ingest/* @opsnexa-data-platform @arjun-mehta @david-park", 0.95, True),
        ("data-pipeline-monitor", "Transform & Enrichment Job", "/pipelines/transform/*", "Data Pipeline", "dbt / SQL", False, "data-platform-eng", "david-park", "arjun-mehta", "/pipelines/transform/* @opsnexa-data-platform @david-park", 0.93, True),
        ("data-pipeline-monitor", "SLA Freshness Alerter", "/monitors/sla_alerts/*", "Data Pipeline", "Python", False, "data-platform-eng", "arjun-mehta", "david-park", "/monitors/sla_alerts/* @opsnexa-data-platform @arjun-mehta", 0.91, True),
        # Customer Portal
        ("customer-portal", "Portal Frontend", "/portal/web/*", "Frontend UI", "React / Next.js", True, "customer-portal-team", "noah-garcia", "hannah-wright", "/portal/web/* @opsnexa-portal @noah-garcia @hannah-wright", 0.94, True),
        ("customer-portal", "Portal Auth & SSO", "/portal/auth/*", "Auth", "OAuth 2.0 / OIDC", True, "platform-sec", "zara-ali", "noah-garcia", "/portal/auth/* @opsnexa-platform-sec @zara-ali", 0.95, True),
        ("customer-portal", "Billing Checkout Service", "/portal/billing/*", "Backend API", "Node.js", True, "customer-portal-team", "hannah-wright", "noah-garcia", "/portal/billing/* @opsnexa-portal @hannah-wright", 0.92, True),
        # API Gateway
        ("api-gateway", "Edge Routing Engine", "/gateway/routing/*", "Infrastructure", "Envoy Proxy", True, "platform-sre", "daniel-brooks", "ravi-sharma", "/gateway/routing/* @opsnexa-platform-sre @daniel-brooks @ravi-sharma", 0.97, True),
        ("api-gateway", "Rate Limiter & Quota Guard", "/gateway/ratelimit/*", "Infrastructure", "Redis / Go", True, "platform-sre", "ravi-sharma", "daniel-brooks", "/gateway/ratelimit/* @opsnexa-platform-sre @ravi-sharma", 0.94, True),
        ("api-gateway", "JWT Auth Middleware", "/gateway/auth-middleware/*", "Auth", "Go / JWKS", True, "platform-sec", "zara-ali", "daniel-brooks", "/gateway/auth-middleware/* @opsnexa-platform-sec @zara-ali", 0.95, True),
        # Cloud Deployment Manager
        ("cloud-deployment-manager", "Terraform Execution Runner", "/deployer/terraform/*", "Infrastructure", "Terraform / Go", True, "cloud-infra", "grace-liu", "omar-hassan", "/deployer/terraform/* @opsnexa-cloud-infra @grace-liu @omar-hassan", 0.94, True),
        ("cloud-deployment-manager", "Kubernetes Rollout Controller", "/deployer/k8s-controller/*", "Infrastructure", "Go / Operator", True, "cloud-infra", "omar-hassan", "grace-liu", "/deployer/k8s-controller/* @opsnexa-cloud-infra @omar-hassan", 0.92, True),
        # Intentionally incomplete ownership for Scenario D
        ("cloud-deployment-manager", "Experimental Canary Hook", "/deployer/experimental-canary/*", "Infrastructure", "Python / Webhook", False, "cloud-infra", None, None, None, 0.35, False),
    ]
    comp_count = 0
    for app_slug, cname, path_pat, domain, runtime, is_crit, team_slug, p_gh, b_gh, co_line, conf, verified in comps_spec:
        app = apps[app_slug]
        comp = db.query(Component).filter(Component.application_id == app.id, Component.name == cname).first()
        if not comp:
            comp = Component(
                application_id=app.id,
                name=cname,
                path_pattern=path_pat,
                domain=domain,
                runtime=runtime,
                is_critical=is_crit,
                description=f"{cname} component within {app.name}.",
            )
            db.add(comp)
            db.flush()
            mapping = OwnershipMapping(
                component_id=comp.id,
                team_id=teams[team_slug].id if verified else None,
                primary_developer_id=devs[p_gh].id if p_gh else None,
                backup_developer_id=devs[b_gh].id if b_gh else None,
                source="CODEOWNERS" if co_line else "incomplete_metadata",
                codeowners_line=co_line,
                confidence=conf,
                is_verified=verified,
            )
            db.add(mapping)
            comp_count += 1
    db.flush()
    counts["components_created"] = comp_count

    # 6. SLA Policies
    sla_spec = [
        ("P1", "Critical Outage", 15, 120, 30, True, "Production outage or severe revenue-impacting failure."),
        ("P2", "High Impact Degradation", 30, 240, 60, True, "Major functionality degraded for a significant user segment."),
        ("P3", "Moderate Issue", 120, 1440, 360, False, "Partial or non-critical issue with available workaround."),
        ("P4", "Low / Minor", 480, 4320, 1440, False, "Cosmetic issue, minor bug, or operational request."),
    ]
    for prio, name, resp, res, esc, auto, desc in sla_spec:
        if not db.query(SLAPolicy).filter(SLAPolicy.priority == prio).first():
            db.add(SLAPolicy(priority=prio, name=name, response_minutes=resp, resolution_minutes=res, escalation_minutes=esc, auto_escalate=auto, description=desc))
    db.flush()

    # 7. Runbooks
    runbooks_spec = [
        ("RB-YA-500", "Yield Analytics Dashboard HTTP 500 Recovery", "Yield Analytics", "Backend API", ["HTTP 500", "KeyError", "db pool exhausted", "dashboard"], "Immediate triage and recovery procedure for Yield Analytics /api/dashboard HTTP 500 errors.", ["Check PostgreSQL connection pool saturation on yield-analytics-db.", "Inspect recent commits in /src/api/dashboard/* for schema or serialization regressions.", "Verify Redis cache availability and flush stale aggregation keys if corrupted.", "Rollback latest canary release if 5xx error rate exceeds 2% for >5 minutes.", "Confirm p95 latency returns below 400ms and synthetic health probe passes."], ["yield-analytics", "http-500", "backend", "postgres"]),
        ("RB-DP-LAG", "Data Pipeline Ingestion Lag & Kafka Offset Stall", "Data Pipeline Monitor", "Data Pipeline", ["consumer lag", "kafka", "schema mismatch", "pipeline stall", "timeout"], "Steps to diagnose stalled ETL workers and Kafka consumer group lag.", ["Check Kafka broker health and partition leader balance.", "Inspect worker memory/OOMKilled events in Kubernetes.", "Verify upstream schema compatibility in schema registry.", "Scale ingestion replicas horizontally or replay dead-letter queue after fix."], ["data-pipeline", "kafka", "lag", "oom"]),
        ("RB-CP-AUTH", "Customer Portal SSO & Login Failure", "Customer Portal", "Auth", ["401", "oauth", "jwt expired", "sso", "login failed", "jwks"], "Resolve authentication failures affecting Customer Portal logins.", ["Verify IdP JWKS endpoint reachability and certificate expiry.", "Check clock skew across auth pods and API Gateway nodes.", "Inspect recent changes in /portal/auth/* and /gateway/auth-middleware/*.", "Rotate cached signing keys if key ID mismatch is detected."], ["customer-portal", "auth", "sso", "jwt"]),
        ("RB-GW-502", "API Gateway 502/503 Upstream Storm Mitigation", "API Gateway", "Infrastructure", ["502", "503", "504", "bad gateway", "upstream timeout", "connection refused", "circuit breaker"], "Mitigate cascading edge timeouts and circuit breaker trips on API Gateway.", ["Check upstream pod readiness and CPU throttling.", "Verify Envoy outlier detection and circuit breaker thresholds.", "Enable emergency rate-limiting rule for abusive/retry-storm traffic.", "Correlate downstream service health before closing parent incident."], ["api-gateway", "502", "503", "envoy", "timeout"]),
        ("RB-CD-ROLL", "Cloud Deployment Manager Rollout & Terraform Drift", "Cloud Deployment Manager", "Infrastructure", ["terraform", "state lock", "crashloopbackoff", "imagepullbackoff", "deployment failed", "canary"], "Handle failed Cloud Run / Kubernetes rollouts and Terraform state lock issues.", ["Check active Terraform state locks before any manual intervention.", "Inspect pod events for ImagePullBackOff or missing secret references.", "Do NOT force-unlock state or modify prod infrastructure without human approval.", "Roll back to last verified immutable image digest."], ["cloud-deployment", "terraform", "k8s", "deploy"]),
    ]
    for code, title, app_name, dom, pats, summ, steps, tags in runbooks_spec:
        if not db.query(Runbook).filter(Runbook.code == code).first():
            db.add(Runbook(code=code, title=title, application_name=app_name, component_domain=dom, error_patterns=pats, summary=summ, steps=steps, tags=tags))
            if not db.query(KnowledgeDocument).filter(KnowledgeDocument.ref_code == code).first():
                db.add(KnowledgeDocument(
                    doc_type="runbook",
                    ref_code=code,
                    title=title,
                    application_name=app_name,
                    content=f"{summ} Patterns: {', '.join(pats)}. Steps: {' '.join(steps)}",
                    resolution="; ".join(steps),
                    tags=tags,
                ))

    # 8. Historical Incidents & Known Errors (Knowledge Base)
    kb_spec = [
        ("HIST-1042", "historical_incident", "Yield Analytics", "Yield Analytics HTTP 500 after DB connection pool exhaustion", "Dashboard API returned HTTP 500 Internal Server Error during morning traffic peak. Traceback showed sqlalchemy.exc.TimeoutError QueuePool limit of size 10 overflow 20 reached on /src/api/dashboard/summary.", "Increased pool_size to 25, added read-replica routing for heavy yield aggregation queries, and added Redis 60s caching.", ["yield-analytics", "http-500", "pool-exhaustion", "sqlalchemy"]),
        ("HIST-1088", "historical_incident", "Yield Analytics", "NullPointer / KeyError in Yield Analytics dashboard aggregation", "HTTP 500 on /api/v1/dashboard when portfolio yield currency field was null following schema update v2.4. Stack trace in /src/api/dashboard/formatter.py line 118.", "Added defensive null-safe currency normalization and contract tests in CI.", ["yield-analytics", "http-500", "keyerror", "schema"]),
        ("HIST-1105", "historical_incident", "Data Pipeline Monitor", "Kafka consumer group lag spike causing stale SLA alerts", "Stream Ingestion Worker fell 450,000 offsets behind after upstream producer emitted malformed nested JSON payload, causing deserialization crash loop.", "Quarantined malformed events to DLQ, patched parser validation, and scaled workers from 4 to 10.", ["data-pipeline", "kafka", "lag", "dlq"]),
        ("HIST-1129", "historical_incident", "Customer Portal", "OAuth JWT verification failure returning 401 across portal", "Customers unable to log into Customer Portal. Error logs showed InvalidSignatureError due to unrefreshed JWKS cache after scheduled key rotation.", "Updated JWKS cache TTL to refresh immediately on unknown kid header.", ["customer-portal", "auth", "jwt", "401"]),
        ("HIST-1154", "historical_incident", "API Gateway", "Cascading 502 Bad Gateway storm from upstream timeout misconfiguration", "Twenty+ alerts triggered simultaneously with HTTP 502/503/504 across API Gateway Edge Routing Engine after aggressive client retries amplified a 12s downstream stall.", "Enabled Envoy exponential retry budget and circuit breaker cap; consolidated 24 child alerts under single parent incident.", ["api-gateway", "502", "503", "incident-storm", "upstream-timeout"]),
        ("HIST-1190", "historical_incident", "Cloud Deployment Manager", "Terraform state lock deadlock during concurrent deploy", "Cloud Deployment Manager failed with Error acquiring the state lock on production module. Previous CI job terminated abruptly.", "Verified no running apply process, obtained Platform Lead approval, released stale lock, and added CI concurrency group.", ["cloud-deployment", "terraform", "state-lock"]),
        ("KE-201", "known_error", "Yield Analytics", "Known Error: Heavy dashboard query exceeds 30s statement timeout", "During month-end rollups, unindexed filter on yield_events.reporting_date causes HTTP 500/504 timeouts on Dashboard API.", "Workaround: enable cached snapshot endpoint. Permanent fix: composite index (account_id, reporting_date).", ["yield-analytics", "timeout", "database", "http-500"]),
        ("KE-204", "known_error", "Customer Portal", "Known Error: Billing webhook duplicate idempotency key 409", "Retry bursts from payment gateway can trigger HTTP 409 conflict alerts in Billing Checkout Service logs.", "Verify payment status is settled before ignoring duplicate event; add idempotency dedup window.", ["customer-portal", "billing", "webhook", "409"]),
    ]
    for ref, dtype, app_name, title, content, res, tags in kb_spec:
        if not db.query(KnowledgeDocument).filter(KnowledgeDocument.ref_code == ref).first():
            db.add(KnowledgeDocument(
                doc_type=dtype,
                ref_code=ref,
                title=title,
                application_name=app_name,
                content=content,
                resolution=res,
                tags=tags,
            ))

    # 9. Integration Configurations (honest live vs demo/local mode reporting!)
    integrations_spec = [
        ("irys", "IRYS Stateful Blackboard & Datachain", "live_testnet" if (settings.IRYS_ENABLE_EXTERNAL_UPLOAD and settings.IRYS_PRIVATE_KEY) else "local_blackboard_verifiable", True, settings.IRYS_UPLOADER_URL, {"network": settings.IRYS_NETWORK, "gateway_url": settings.IRYS_GATEWAY_URL, "credentials_present": bool(settings.IRYS_PRIVATE_KEY), "hash_chain": "SHA-256", "sanitization_gate": True}),
        ("gemini", "Google Gemini API", "live" if (settings.ENABLE_LIVE_GEMINI and settings.effective_gemini_key) else "deterministic_fallback", True, "https://generativelanguage.googleapis.com", {"model": settings.GEMINI_MODEL, "api_key_detected": bool(settings.effective_gemini_key), "live_calls_enabled": settings.ENABLE_LIVE_GEMINI}),
        ("github", "GitHub Repository & CODEOWNERS", "live" if settings.GITHUB_TOKEN else "demo_mode", True, settings.GITHUB_API_URL, {"org": settings.GITHUB_DEFAULT_ORG, "credentials_present": bool(settings.GITHUB_TOKEN), "repos_indexed": len(SYNTHETIC_CODEOWNERS)}),
        ("jira", "Jira Service Management", "live" if (settings.JIRA_BASE_URL and settings.JIRA_API_TOKEN and settings.JIRA_EMAIL) else "demo_mode", True, settings.JIRA_BASE_URL or "local://demo-jira-store", {"project_key": settings.JIRA_PROJECT_KEY, "credentials_present": bool(settings.JIRA_API_TOKEN)}),
        ("servicenow", "ServiceNow ITSM (Adapter Interface)", "not_configured_untested", False, settings.SERVICENOW_INSTANCE_URL or None, {"credentials_present": bool(settings.SERVICENOW_PASSWORD), "note": "Provider-compatible interface implemented; not tested against a live instance."}),
        ("notifications", "Notification Adapter (Webhook / Audit)", "live" if settings.NOTIFICATION_WEBHOOK_URL else "demo_mode", True, settings.NOTIFICATION_WEBHOOK_URL or "local://audit-log", {"credentials_present": bool(settings.NOTIFICATION_WEBHOOK_URL)}),
    ]
    for prov, disp, mode, enabled, endpoint, meta in integrations_spec:
        existing = db.query(IntegrationConfig).filter(IntegrationConfig.provider == prov).first()
        if not existing:
            db.add(IntegrationConfig(provider=prov, display_name=disp, mode=mode, enabled=enabled, endpoint_url=endpoint, config_metadata=meta, last_status="Initialized", last_checked_at=datetime.now(timezone.utc)))
        else:
            existing.mode = mode
            existing.endpoint_url = endpoint
            existing.config_metadata = meta
    db.flush()

    db.commit()
    return counts
