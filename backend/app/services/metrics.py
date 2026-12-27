"""Real SQL-aggregated metrics for the Executive Command Centre."""

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import (
    Application,
    Incident,
    IncidentCluster,
    Ticket,
    WorkflowCheckpoint,
)


def compute_dashboard_metrics(db: Session) -> dict[str, Any]:
    total_incidents = db.query(func.count(Incident.id)).scalar() or 0
    open_incidents = db.query(func.count(Incident.id)).filter(Incident.status.notin_(["Resolved", "Closed"])).scalar() or 0
    critical_incidents = (
        db.query(func.count(Incident.id))
        .filter(Incident.severity == "Critical", Incident.status.notin_(["Resolved", "Closed"]))
        .scalar()
        or 0
    )
    auto_routed = (
        db.query(func.count(Incident.id))
        .filter(Incident.assigned_team_id.isnot(None), Incident.ownership_uncertain == False)
        .scalar()
        or 0
    )
    pending_approvals = (
        db.query(func.count(Incident.id))
        .filter(Incident.approval_status == "Pending")
        .scalar()
        or 0
    )
    now = datetime.now(timezone.utc)
    sla_breaches = (
        db.query(func.count(Incident.id))
        .filter(
            Incident.status.notin_(["Resolved", "Closed"]),
            (Incident.sla_breached == True) | ((Incident.sla_due_at.isnot(None)) & (Incident.sla_due_at < now)),
        )
        .scalar()
        or 0
    )
    avg_triage = db.query(func.avg(Incident.triage_time_seconds)).filter(Incident.triage_time_seconds.isnot(None)).scalar()
    total_tickets = db.query(func.count(Ticket.id)).scalar() or 0
    duplicate_suppressed = db.query(func.count(Incident.id)).filter(Incident.is_duplicate == True).scalar() or 0
    total_clusters = db.query(func.count(IncidentCluster.id)).scalar() or 0
    total_checkpoints = db.query(func.count(WorkflowCheckpoint.id)).scalar() or 0

    # Incidents by severity
    sev_rows = db.query(Incident.severity, func.count(Incident.id)).group_by(Incident.severity).all()
    by_severity = {s: c for s, c in sev_rows}

    # Incidents by priority
    prio_rows = db.query(Incident.priority, func.count(Incident.id)).group_by(Incident.priority).all()
    by_priority = {p: c for p, c in prio_rows}

    # Incidents by status
    status_rows = db.query(Incident.status, func.count(Incident.id)).group_by(Incident.status).all()
    by_status = {st: c for st, c in status_rows}

    # Application health computed from real open incidents
    apps = db.query(Application).order_by(Application.name.asc()).all()
    app_health = []
    for app in apps:
        app_open = (
            db.query(func.count(Incident.id))
            .filter(Incident.application_id == app.id, Incident.status.notin_(["Resolved", "Closed"]))
            .scalar()
            or 0
        )
        app_crit = (
            db.query(func.count(Incident.id))
            .filter(
                Incident.application_id == app.id,
                Incident.severity == "Critical",
                Incident.status.notin_(["Resolved", "Closed"]),
            )
            .scalar()
            or 0
        )
        status = "Critical" if app_crit > 0 else ("Degraded" if app_open > 0 else "Healthy")
        app_health.append({
            "id": app.id,
            "name": app.name,
            "slug": app.slug,
            "tier": app.tier,
            "business_criticality": app.business_criticality,
            "open_incidents": app_open,
            "critical_incidents": app_crit,
            "health_status": status,
        })

    # Trend series over last 7 UTC buckets (real counts from DB timestamps)
    trend = []
    for days_ago in range(6, -1, -1):
        day = (now - timedelta(days=days_ago)).date()
        start_dt = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        end_dt = start_dt + timedelta(days=1)
        day_total = (
            db.query(func.count(Incident.id))
            .filter(Incident.created_at >= start_dt, Incident.created_at < end_dt)
            .scalar()
            or 0
        )
        day_crit = (
            db.query(func.count(Incident.id))
            .filter(Incident.created_at >= start_dt, Incident.created_at < end_dt, Incident.severity == "Critical")
            .scalar()
            or 0
        )
        day_dup = (
            db.query(func.count(Incident.id))
            .filter(Incident.created_at >= start_dt, Incident.created_at < end_dt, Incident.is_duplicate == True)
            .scalar()
            or 0
        )
        trend.append({
            "date": day.strftime("%b %d"),
            "total": day_total,
            "critical": day_crit,
            "correlated": day_dup,
        })

    return {
        "kpis": {
            "total_incidents": total_incidents,
            "open_incidents": open_incidents,
            "critical_incidents": critical_incidents,
            "auto_routed_incidents": auto_routed,
            "pending_approvals": pending_approvals,
            "sla_breaches": sla_breaches,
            "avg_triage_time_seconds": round(float(avg_triage), 2) if avg_triage is not None else 0.0,
            "total_tickets": total_tickets,
            "duplicate_suppressed": duplicate_suppressed,
            "active_clusters": total_clusters,
            "total_checkpoints": total_checkpoints,
        },
        "by_severity": [{"name": k, "value": by_severity.get(k, 0)} for k in ("Critical", "High", "Medium", "Low")],
        "by_priority": [{"name": k, "value": by_priority.get(k, 0)} for k in ("P1", "P2", "P3", "P4")],
        "by_status": [{"name": k, "value": v} for k, v in by_status.items()],
        "application_health": app_health,
        "trend_7d": trend,
        "data_source": "live_database_queries",
    }
