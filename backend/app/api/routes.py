"""Core API routers: dashboard, agents, IRYS state explorer, ownership, tickets, knowledge, integrations, scenarios, benchmarks, audit, health."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.llm_client import gemini_client
from app.agents.orchestrator import get_graph_topology, get_stack_info
from app.agents.state import AGENT_CATALOG
from app.api.schemas import GitLabIngestRequest, KnowledgeSearchRequest, SLAPolicyUpdateRequest, TicketUpdateRequest
from app.core.config import get_settings
from app.core.security import get_optional_user, record_audit, require_roles
from app.db.models import (
    AgentExecution,
    Application,
    AuditRecord,
    BenchmarkRun,
    BlackboardEntry,
    Component,
    Developer,
    Incident,
    IncidentCluster,
    IntegrationConfig,
    KnowledgeDocument,
    OwnershipMapping,
    Runbook,
    SLAPolicy,
    Team,
    Ticket,
    User,
    WorkflowCheckpoint,
)
from app.db.session import get_db
from app.integrations.github_adapter import github_adapter
from app.integrations.gitlab_adapter import gitlab_adapter
from app.integrations.irys_adapter import irys_adapter
from app.integrations.jira_adapter import jira_adapter
from app.integrations.servicenow_adapter import servicenow_adapter
from app.services.benchmarks import execute_benchmark_suite
from app.services.metrics import compute_dashboard_metrics
from app.services.scenarios import run_scenario_a, run_scenario_b, run_scenario_c, run_scenario_d
from app.services.search import rank_documents

router = APIRouter()


@router.get("/health", tags=["System"])
def health(db: Session = Depends(get_db)):
    settings = get_settings()
    try:
        db.query(func.count(Application.id)).scalar()
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_connected": db_ok,
        "database_dialect": "postgresql" if settings.is_postgres else "sqlite",
        "irys_mode": irys_adapter.mode,
        "gemini_mode": gemini_client.mode,
        "github_mode": github_adapter.get_mode(),
        "jira_mode": jira_adapter.get_mode(),
        "orchestrator_stack": get_stack_info(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/agents/graph", tags=["Agents"])
def get_agent_graph_topology():
    """Return compiled LangGraph StateGraph topology, conditional edges, and LangChain tool catalog."""
    return get_graph_topology()


@router.get("/dashboard", tags=["Dashboard"])
def get_dashboard(db: Session = Depends(get_db)):
    return compute_dashboard_metrics(db)


@router.get("/agents", tags=["Agents"])
def get_agents_overview(db: Session = Depends(get_db)):
    overview = []
    for meta in AGENT_CATALOG:
        name = meta["name"]
        rows = db.query(AgentExecution).filter(AgentExecution.agent_name == name).all()
        completed = sum(1 for r in rows if r.status == "Completed")
        running = sum(1 for r in rows if r.status == "Running")
        failed = sum(1 for r in rows if r.status == "Failed")
        awaiting = sum(1 for r in rows if r.status == "Awaiting_Approval")
        retries = sum(r.retries for r in rows)
        confs = [r.confidence for r in rows if r.confidence is not None]
        durs = [r.duration_ms for r in rows if r.duration_ms is not None]
        last = max(rows, key=lambda r: r.completed_at or r.started_at or datetime.min.replace(tzinfo=timezone.utc), default=None)
        overview.append({
            **meta,
            "total_executions": len(rows),
            "completed_count": completed,
            "running_count": running,
            "failed_count": failed,
            "awaiting_approval_count": awaiting,
            "total_retries": retries,
            "avg_confidence": round(sum(confs) / len(confs), 3) if confs else None,
            "avg_duration_ms": round(sum(durs) / len(durs), 1) if durs else None,
            "current_status": "Running" if running > 0 else ("Awaiting_Approval" if awaiting > 0 else ("Idle" if completed == 0 else "Healthy")),
            "last_engine_mode": last.engine_mode if last else gemini_client.mode,
            "last_run_at": (last.completed_at or last.started_at).isoformat() if (last and (last.completed_at or last.started_at)) else None,
        })
    recent = (
        db.query(AgentExecution)
        .order_by(AgentExecution.started_at.desc())
        .limit(30)
        .all()
    )
    return {
        "agents": overview,
        "recent_executions": [
            {
                "id": r.id,
                "incident_id": r.incident_id,
                "agent_name": r.agent_name,
                "status": r.status,
                "confidence": r.confidence,
                "duration_ms": r.duration_ms,
                "retries": r.retries,
                "engine_mode": r.engine_mode,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in recent
        ],
    }


@router.get("/irys/state", tags=["IRYS State Explorer"])
def get_irys_state(
    incident_id: Optional[str] = Query(default=None),
    entry_type: Optional[str] = Query(default=None),
    limit: int = Query(default=80, ge=1, le=300),
    db: Session = Depends(get_db),
):
    stats = irys_adapter.get_global_stats(db)
    cp_q = db.query(WorkflowCheckpoint)
    bb_q = db.query(BlackboardEntry)
    if incident_id:
        cp_q = cp_q.filter(WorkflowCheckpoint.incident_id == incident_id)
        bb_q = bb_q.filter(BlackboardEntry.incident_id == incident_id)
    if entry_type:
        bb_q = bb_q.filter(BlackboardEntry.entry_type == entry_type)

    checkpoints = cp_q.order_by(WorkflowCheckpoint.created_at.desc()).limit(limit).all()
    entries = bb_q.order_by(BlackboardEntry.created_at.desc()).limit(limit).all()

    inc_map = {i.id: i.incident_key for i in db.query(Incident.id, Incident.incident_key).all()}
    return {
        **stats,
        "checkpoints": [
            {
                "id": cp.id,
                "incident_id": cp.incident_id,
                "incident_key": inc_map.get(cp.incident_id, cp.incident_id[:8]),
                "sequence_num": cp.sequence_num,
                "last_completed_agent": cp.last_completed_agent,
                "completed_agents": cp.completed_agents,
                "workflow_status": cp.workflow_status,
                "content_hash": cp.content_hash,
                "prev_hash": cp.prev_hash,
                "persistence_adapter": cp.persistence_adapter,
                "irys_tx_id": cp.irys_tx_id,
                "irys_gateway_url": cp.irys_gateway_url,
                "irys_receipt_verified": cp.irys_receipt_verified,
                "restored_count": cp.restored_count,
                "sanitization_rules_applied": cp.sanitization_rules_applied or [],
                "created_at": cp.created_at.isoformat(),
            }
            for cp in checkpoints
        ],
        "blackboard_entries": [
            {
                "id": e.id,
                "incident_id": e.incident_id,
                "incident_key": inc_map.get(e.incident_id, e.incident_id[:8]),
                "sequence_num": e.sequence_num,
                "entry_type": e.entry_type,
                "source_agent": e.source_agent,
                "parent_entry_ids": e.parent_entry_ids or [],
                "evidence_refs": e.evidence_refs or [],
                "confidence": e.confidence,
                "payload": e.payload,
                "content_hash": e.content_hash,
                "prev_hash": e.prev_hash,
                "persistence_mode": e.persistence_mode,
                "irys_tx_id": e.irys_tx_id,
                "sanitization_applied": e.sanitization_applied or [],
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }


@router.get("/irys/verify/{incident_id}", tags=["IRYS State Explorer"])
def verify_irys_chain(incident_id: str, db: Session = Depends(get_db)):
    inc = db.query(Incident).filter((Incident.id == incident_id) | (Incident.incident_key == incident_id)).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return irys_adapter.verify_incident_chain(db, inc.id)


@router.get("/ownership", tags=["Ownership Intelligence"])
def get_ownership_catalog(db: Session = Depends(get_db)):
    apps = db.query(Application).order_by(Application.name.asc()).all()
    teams = db.query(Team).order_by(Team.name.asc()).all()
    devs = db.query(Developer).order_by(Developer.full_name.asc()).all()

    app_data = []
    for a in apps:
        co = github_adapter.get_codeowners(a.slug)
        commits = github_adapter.get_recent_commits(a.slug)
        comps = []
        for c in a.components:
            m = db.query(OwnershipMapping).filter(OwnershipMapping.component_id == c.id).first()
            comps.append({
                "id": c.id,
                "name": c.name,
                "path_pattern": c.path_pattern,
                "domain": c.domain,
                "runtime": c.runtime,
                "is_critical": c.is_critical,
                "ownership": {
                    "team_name": m.team.name if (m and m.team) else None,
                    "resolver_group": m.team.resolver_group if (m and m.team) else None,
                    "primary_developer": m.primary_developer.full_name if (m and m.primary_developer) else None,
                    "backup_developer": m.backup_developer.full_name if (m and m.backup_developer) else None,
                    "source": m.source if m else "missing",
                    "codeowners_line": m.codeowners_line if m else None,
                    "confidence": m.confidence if m else 0.0,
                    "is_verified": m.is_verified if m else False,
                },
            })
        app_data.append({
            "id": a.id,
            "name": a.name,
            "slug": a.slug,
            "description": a.description,
            "tier": a.tier,
            "business_criticality": a.business_criticality,
            "repository_url": a.repository_url,
            "owner_team_name": a.owner_team.name if a.owner_team else None,
            "codeowners_mode": co["mode"],
            "codeowners_is_simulated": co["is_simulated"],
            "codeowners_raw": co["raw"],
            "recent_commits": commits[:3],
            "components": comps,
        })

    return {
        "applications": app_data,
        "teams": [
            {
                "id": t.id,
                "name": t.name,
                "slug": t.slug,
                "resolver_group": t.resolver_group,
                "slack_channel": t.slack_channel,
                "escalation_email": t.escalation_email,
                "on_call_rotation": t.on_call_rotation,
                "member_count": len(t.developers),
            }
            for t in teams
        ],
        "developers": [
            {
                "id": d.id,
                "full_name": d.full_name,
                "email": d.email,
                "github_handle": d.github_handle,
                "title": d.title,
                "team_name": d.team.name if d.team else None,
                "is_on_call": d.is_on_call,
                "is_available": d.is_available,
                "expertise_tags": d.expertise_tags or [],
            }
            for d in devs
        ],
    }


@router.get("/tickets", tags=["Tickets"])
def list_tickets(status_filter: Optional[str] = Query(default=None, alias="status"), db: Session = Depends(get_db)):
    q = db.query(Ticket)
    if status_filter:
        q = q.filter(Ticket.status == status_filter)
    rows = q.order_by(Ticket.created_at.desc()).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": t.id,
                "ticket_key": t.ticket_key,
                "external_id": t.external_id,
                "provider": t.provider,
                "is_simulated": t.is_simulated,
                "incident_id": t.incident_id,
                "incident_key": t.incident.incident_key if t.incident else None,
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "resolver_group": t.resolver_group,
                "assigned_team_name": t.assigned_team.name if t.assigned_team else None,
                "assigned_developer_name": t.assigned_developer.full_name if t.assigned_developer else None,
                "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
                "escalation_level": t.escalation_level,
                "escalation_history": t.escalation_history or [],
                "resolution_notes": t.resolution_notes,
                "created_at": t.created_at.isoformat(),
                "updated_at": t.updated_at.isoformat(),
            }
            for t in rows
        ],
    }


@router.get("/tickets/{ticket_id}", tags=["Tickets"])
def get_ticket_detail(ticket_id: str, db: Session = Depends(get_db)):
    t = db.query(Ticket).filter((Ticket.id == ticket_id) | (Ticket.ticket_key == ticket_id)).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    provider_lookup = (
        servicenow_adapter.get_ticket(t.external_id or t.ticket_key)
        if t.provider == "servicenow"
        else jira_adapter.get_ticket(t.external_id or t.ticket_key)
    )
    return {
        "id": t.id,
        "ticket_key": t.ticket_key,
        "external_id": t.external_id,
        "provider": t.provider,
        "is_simulated": t.is_simulated,
        "incident_id": t.incident_id,
        "incident_key": t.incident.incident_key if t.incident else None,
        "title": t.title,
        "description": t.description,
        "priority": t.priority,
        "status": t.status,
        "resolver_group": t.resolver_group,
        "assigned_team_name": t.assigned_team.name if t.assigned_team else None,
        "assigned_developer_name": t.assigned_developer.full_name if t.assigned_developer else None,
        "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
        "escalation_level": t.escalation_level,
        "escalation_history": t.escalation_history or [],
        "resolution_notes": t.resolution_notes,
        "provider_lookup": provider_lookup,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


@router.patch("/tickets/{ticket_id}", tags=["Tickets"])
def update_ticket(
    ticket_id: str,
    payload: TicketUpdateRequest,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    t = db.query(Ticket).filter((Ticket.id == ticket_id) | (Ticket.ticket_key == ticket_id)).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    old_status = t.status
    actor_email = user.email if user else "unauthenticated-demo-operator"
    actor_role = user.role if user else "Demo Operator"
    t.status = payload.status
    if payload.resolution_notes:
        t.resolution_notes = payload.resolution_notes
    if payload.status == "Escalated":
        t.escalation_level += 1
        hist = list(t.escalation_history or [])
        hist.append({
            "at": datetime.now(timezone.utc).isoformat(),
            "level": t.escalation_level,
            "by": actor_email,
            "comment": payload.comment or "Manual escalation",
        })
        t.escalation_history = hist
    if payload.status in ("Resolved", "Closed") and t.incident:
        t.incident.status = payload.status
        t.incident.resolved_at = datetime.now(timezone.utc)
    jira_adapter.update_ticket_status(t.external_id or t.ticket_key, payload.status, payload.comment or "")
    record_audit(db, "ticket_updated", "ticket", t.id, actor_email, actor_role, {"from": old_status, "to": payload.status})
    db.commit()
    return {"ok": True, "ticket_key": t.ticket_key, "status": t.status}


@router.get("/knowledge", tags=["Knowledge Centre"])
def list_knowledge(db: Session = Depends(get_db)):
    docs = db.query(KnowledgeDocument).order_by(KnowledgeDocument.doc_type.asc(), KnowledgeDocument.ref_code.asc()).all()
    runbooks = db.query(Runbook).order_by(Runbook.code.asc()).all()
    return {
        "documents": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "ref_code": d.ref_code,
                "title": d.title,
                "application_name": d.application_name,
                "content": d.content,
                "resolution": d.resolution,
                "tags": d.tags or [],
            }
            for d in docs
        ],
        "runbooks": [
            {
                "id": r.id,
                "code": r.code,
                "title": r.title,
                "application_name": r.application_name,
                "component_domain": r.component_domain,
                "error_patterns": r.error_patterns or [],
                "summary": r.summary,
                "steps": r.steps or [],
                "tags": r.tags or [],
            }
            for r in runbooks
        ],
    }


@router.post("/knowledge/search", tags=["Knowledge Centre"])
def search_knowledge(payload: KnowledgeSearchRequest, db: Session = Depends(get_db)):
    docs = db.query(KnowledgeDocument).all()
    items = [
        {
            "id": d.id,
            "doc_type": d.doc_type,
            "ref_code": d.ref_code,
            "title": d.title,
            "application_name": d.application_name,
            "content": d.content,
            "resolution": d.resolution,
            "tags": d.tags or [],
        }
        for d in docs
    ]
    results = rank_documents(payload.query, items, top_k=payload.top_k, min_score=0.05)
    return {"query": payload.query, "method": "tfidf_cosine_similarity", "total_matches": len(results), "results": results}


@router.get("/clusters", tags=["Correlation"])
def list_clusters(db: Session = Depends(get_db)):
    clusters = db.query(IncidentCluster).order_by(IncidentCluster.updated_at.desc()).all()
    return {
        "items": [
            {
                "id": c.id,
                "cluster_key": c.cluster_key,
                "title": c.title,
                "error_signature": c.error_signature,
                "shared_root_cause": c.shared_root_cause,
                "parent_incident_id": c.parent_incident_id,
                "member_count": c.member_count,
                "status": c.status,
                "created_at": c.created_at.isoformat(),
            }
            for c in clusters
        ]
    }


@router.get("/integrations", tags=["Integrations & Settings"])
def get_integrations(db: Session = Depends(get_db)):
    configs = db.query(IntegrationConfig).order_by(IntegrationConfig.provider.asc()).all()
    slas = db.query(SLAPolicy).order_by(SLAPolicy.priority.asc()).all()
    return {
        "integrations": [
            {
                "provider": c.provider,
                "display_name": c.display_name,
                "mode": c.mode,
                "enabled": c.enabled,
                "endpoint_url": c.endpoint_url,
                "config_metadata": c.config_metadata or {},
                "last_status": c.last_status,
                "last_checked_at": c.last_checked_at.isoformat() if c.last_checked_at else None,
            }
            for c in configs
        ],
        "live_adapters": {
            "irys": irys_adapter.get_status(),
            "gemini": {"mode": gemini_client.mode, "live_enabled": gemini_client.is_live_enabled},
            "github": {"mode": github_adapter.get_mode(), "is_live": github_adapter.is_live},
            "jira": {"mode": jira_adapter.get_mode(), "is_live": jira_adapter.is_live},
            "servicenow": {"mode": servicenow_adapter.get_mode(), "is_live": False},
        },
        "sla_policies": [
            {
                "priority": s.priority,
                "name": s.name,
                "response_minutes": s.response_minutes,
                "resolution_minutes": s.resolution_minutes,
                "escalation_minutes": s.escalation_minutes,
                "auto_escalate": s.auto_escalate,
                "description": s.description,
            }
            for s in slas
        ],
    }


@router.put("/sla-policies/{priority}", tags=["Integrations & Settings"])
def update_sla_policy(
    priority: str,
    payload: SLAPolicyUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("Administrator", "Operations Manager")),
):
    policy = db.query(SLAPolicy).filter(SLAPolicy.priority == priority.upper()).first()
    if not policy:
        raise HTTPException(status_code=404, detail="SLA policy not found")
    policy.response_minutes = payload.response_minutes
    policy.resolution_minutes = payload.resolution_minutes
    policy.escalation_minutes = payload.escalation_minutes
    policy.auto_escalate = payload.auto_escalate
    record_audit(db, "sla_policy_updated", "sla_policy", policy.id, user.email, user.role, {"priority": policy.priority})
    db.commit()
    return {"ok": True, "priority": policy.priority}


@router.post("/scenarios/{scenario_id}", tags=["Demo Scenarios"])
def trigger_scenario(
    scenario_id: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    actor = user.email if user else "demo@opsnexa.local"
    sid = scenario_id.lower()
    if sid in ("a", "api-failure"):
        return run_scenario_a(db, actor)
    if sid in ("b", "incident-storm"):
        return run_scenario_b(db, count=20, actor_email=actor)
    if sid in ("c", "stateful-recovery"):
        return run_scenario_c(db, actor)
    if sid in ("d", "uncertain-ownership"):
        return run_scenario_d(db, actor)
    raise HTTPException(status_code=400, detail="Unknown scenario. Valid options: a, b, c, d")


@router.get("/gitlab/issues", tags=["GitLab OSS Issues"])
def list_gitlab_oss_issues(
    prefer_live: bool = Query(default=False),
    project: Optional[str] = Query(default=None),
    limit: int = Query(default=12, ge=1, le=20),
):
    """Fetch real open-source GitLab issues (live API v4 or verified local snapshot)."""
    return gitlab_adapter.list_issues(prefer_live=prefer_live, project_path=project, limit=limit)


@router.post("/gitlab/ingest", tags=["GitLab OSS Issues"])
def ingest_gitlab_oss_issues(
    payload: GitLabIngestRequest = GitLabIngestRequest(),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    """Ingest real open-source GitLab issues idempotently and run 9-agent LangChain+LangGraph triage."""
    actor = user.email if user else "gitlab-oss-sync"
    res = gitlab_adapter.ingest_batch(
        db=db,
        limit=payload.limit,
        prefer_live=payload.prefer_live,
        selected_refs=payload.selected_refs,
        actor_email=actor,
    )
    record_audit(
        db,
        "gitlab_oss_ingested",
        "gitlab_batch",
        f"batch-{res['total_processed']}",
        actor,
        user.role if user else "Demo Operator",
        {"mode": res["source_mode"], "newly_ingested": res["newly_ingested"], "already_existed": res["already_existed"]},
    )
    db.commit()
    return res


@router.post("/benchmarks/run", tags=["Benchmarks"])
def run_benchmarks(db: Session = Depends(get_db)):
    return execute_benchmark_suite(db)


@router.get("/benchmarks", tags=["Benchmarks"])
def list_benchmarks(db: Session = Depends(get_db)):
    runs = db.query(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()).limit(20).all()
    return {
        "items": [
            {
                "run_id": r.id,
                "total_cases": r.total_cases,
                "classification_accuracy": r.classification_accuracy,
                "resolver_group_accuracy": r.resolver_group_accuracy,
                "duplicate_precision": r.duplicate_precision,
                "duplicate_recall": r.duplicate_recall,
                "priority_accuracy": r.priority_accuracy,
                "evidence_diagnosis_rate": r.evidence_diagnosis_rate,
                "ticket_success_rate": r.ticket_success_rate,
                "recovery_success_rate": r.recovery_success_rate,
                "human_review_rate": r.human_review_rate,
                "duration_ms": r.duration_ms,
                "engine_mode": r.engine_mode,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }


@router.get("/audit", tags=["Security & Audit"])
def list_audit_records(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    rows = db.query(AuditRecord).order_by(AuditRecord.created_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": r.id,
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "actor_email": r.actor_email,
                "actor_role": r.actor_role,
                "details": r.details or {},
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
