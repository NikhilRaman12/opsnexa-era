"""Reproducible runners for all 4 required OpsNexa Era demonstration scenarios."""

from typing import Any
from sqlalchemy.orm import Session

from app.agents.orchestrator import resume_incident_workflow, run_incident_workflow
from app.db.models import Application, Component, Incident, Ticket
from app.services.incidents import create_incident_record


def run_scenario_a(db: Session, actor_email: str = "demo@opsnexa.local") -> dict[str, Any]:
    """Scenario A — Production API Failure (Yield Analytics HTTP 500)."""
    inc = create_incident_record(
        db=db,
        title="Yield Analytics dashboard returning HTTP 500",
        description="The Yield Analytics dashboard is not loading. The application returns HTTP 500 when accessing the dashboard endpoint /src/api/dashboard/summary.",
        raw_logs=(
            "2026-12-26T10:12:04Z ERROR [yield-analytics-api] GET /src/api/dashboard/summary -> HTTP 500 Internal Server Error\n"
            "Traceback (most recent call last):\n"
            "  File '/src/api/dashboard/summary.py', line 94, in get_dashboard_summary\n"
            "    conn = session.connection()\n"
            "sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 20 reached, connection timed out, timeout 30.00\n"
            "2026-12-26T10:12:05Z WARN [pg-monitor] yield-analytics-db active_connections=30/30 idle_in_tx=12"
        ),
        source="scenario",
        environment="production",
        reporter_email=actor_email,
        scenario_tag="scenario_a_api_failure",
    )
    result = run_incident_workflow(db, inc)
    db.refresh(inc)
    return {
        "scenario": "A — Production API Failure",
        "description": "Yield Analytics HTTP 500 with supplied synthetic logs, root cause diagnosis, CODEOWNERS mapping, priority, and demo ticket creation.",
        "incident_id": inc.id,
        "incident_key": inc.incident_key,
        "result": result,
    }


def run_scenario_b(db: Session, count: int = 20, actor_email: str = "demo@opsnexa.local") -> dict[str, Any]:
    """Scenario B — Incident Storm (20 related API Gateway 502/503 alerts)."""
    results = []
    created_keys = []
    suppressed = 0
    parent_key = None
    cluster_key = None

    edge_variants = [
        ("us-east-1a", "pod-gw-7f9b"),
        ("us-east-1b", "pod-gw-4c2d"),
        ("us-west-2a", "pod-gw-9a1e"),
        ("eu-central-1", "pod-gw-3e7f"),
    ]
    for i in range(1, count + 1):
        zone, pod = edge_variants[(i - 1) % len(edge_variants)]
        inc = create_incident_record(
            db=db,
            title=f"API Gateway HTTP 502 Bad Gateway upstream timeout storm [{zone}]",
            description=(
                f"Alert #{i}/{count}: Edge Routing Engine on {pod} ({zone}) returning HTTP 502 Bad Gateway "
                "and upstream timeout on /gateway/routing/envoy. Circuit breaker tripped across API Gateway."
            ),
            raw_logs=(
                f"2026-12-26T10:{20 + (i % 5):02d}:{i:02d}Z ERROR [envoy] zone={zone} pod={pod} "
                "upstream_reset_before_response_started HTTP 502 upstream timeout connection refused"
            ),
            source="monitoring",
            environment="production",
            reporter_email=actor_email,
            scenario_tag="scenario_b_incident_storm",
        )
        res = run_incident_workflow(db, inc)
        created_keys.append(inc.incident_key)
        if not parent_key and not res.get("is_duplicate"):
            parent_key = inc.incident_key
        if res.get("cluster_key"):
            cluster_key = res["cluster_key"]
        if res.get("is_duplicate"):
            suppressed += 1
        results.append({
            "incident_key": inc.incident_key,
            "is_duplicate": res.get("is_duplicate"),
            "cluster_key": res.get("cluster_key"),
            "ticket_key": res.get("ticket_key"),
        })

    unique_tickets = sorted({r["ticket_key"] for r in results if r["ticket_key"]})
    return {
        "scenario": "B — Incident Storm",
        "total_incidents_generated": count,
        "parent_incident_key": parent_key,
        "cluster_key": cluster_key,
        "child_incidents_correlated": suppressed,
        "duplicate_tickets_suppressed": suppressed,
        "unique_tickets_created_or_linked": unique_tickets,
        "incident_keys": created_keys,
        "sample": results[:5],
    }


def run_scenario_c(db: Session, actor_email: str = "demo@opsnexa.local") -> dict[str, Any]:
    """Scenario C — Stateful Recovery (Interrupt after agent 4, restore checkpoint, resume 5-9)."""
    inc = create_incident_record(
        db=db,
        title="Data Pipeline Monitor Kafka consumer lag spike stalling ETL freshness",
        description="Stream Ingestion Worker in Data Pipeline Monitor fell 420,000 offsets behind on /pipelines/ingest/worker causing SLA freshness alert triggers.",
        raw_logs=(
            "2026-12-26T11:02:11Z ERROR [kafka-ingest] consumer lag=420190 group=dpm-ingest-prod\n"
            "DeserializationError: unexpected schema mismatch on field 'event_ts_ms'\n"
            "2026-12-26T11:02:14Z WARN [dpm-sla] freshness delay 47m exceeds threshold 15m"
        ),
        source="scenario",
        environment="production",
        reporter_email=actor_email,
        scenario_tag="scenario_c_stateful_recovery",
    )
    phase_1 = run_incident_workflow(db, inc, interrupt_after="knowledge_intelligence")
    # Simulate restart / fresh query from persisted database + IRYS Blackboard checkpoint
    db.expire_all()
    reloaded = db.query(Incident).filter(Incident.id == inc.id).first()
    assert reloaded is not None
    phase_2 = resume_incident_workflow(db, reloaded)
    return {
        "scenario": "C — Stateful Recovery",
        "incident_id": reloaded.id,
        "incident_key": reloaded.incident_key,
        "phase_1_interrupted": {
            "status": phase_1["workflow_status"],
            "completed_before_interrupt": phase_1["completed_agents"],
        },
        "phase_2_recovered": {
            "restored_from_checkpoint_seq": phase_2.get("restored_from_checkpoint_seq"),
            "skipped_without_rerun": phase_2.get("skipped_completed_agents"),
            "executed_remaining_agents": phase_2.get("executed_remaining_agents"),
            "final_status": phase_2.get("workflow_status"),
            "ticket_key": phase_2.get("ticket_key"),
        },
    }


def run_scenario_d(db: Session, actor_email: str = "demo@opsnexa.local") -> dict[str, Any]:
    """Scenario D — Uncertain Ownership (No arbitrary developer assignment; human review gate)."""
    app = db.query(Application).filter(Application.slug == "cloud-deployment-manager").first()
    comp = (
        db.query(Component)
        .filter(Component.application_id == app.id, Component.name == "Experimental Canary Hook")
        .first()
        if app
        else None
    )
    inc = create_incident_record(
        db=db,
        title="Experimental Canary Hook webhook timeout in Cloud Deployment Manager",
        description="The /deployer/experimental-canary/hook endpoint is timing out during staging-to-prod promotion checks. CODEOWNERS metadata is incomplete.",
        raw_logs=(
            "2026-12-26T11:30:02Z ERROR [experimental-canary] WebhookTimeout after 15s calling /deployer/experimental-canary/hook"
        ),
        source="scenario",
        environment="production",
        reporter_email=actor_email,
        application_id=app.id if app else None,
        component_id=comp.id if comp else None,
        scenario_tag="scenario_d_uncertain_ownership",
    )
    result = run_incident_workflow(db, inc)
    db.refresh(inc)
    return {
        "scenario": "D — Uncertain Ownership",
        "incident_id": inc.id,
        "incident_key": inc.incident_key,
        "ownership_uncertain": inc.ownership_uncertain,
        "assigned_developer_id": inc.assigned_developer_id,
        "requires_human_approval": inc.requires_human_approval,
        "approval_status": inc.approval_status,
        "approval_reason": inc.approval_reason,
        "recommended_resolver_group": result.get("resolver_group"),
        "result": result,
    }
