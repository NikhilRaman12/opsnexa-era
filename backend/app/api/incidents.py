"""Incident management, investigation workspace, recovery, and approval endpoints."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.agents.orchestrator import resume_incident_workflow, run_incident_workflow
from app.api.schemas import ApprovalDecisionRequest, IncidentCreateRequest, ResumeRequest
from app.core.config import get_settings
from app.core.security import get_optional_user, record_audit
from app.db.models import (
    AgentExecution,
    AgentFinding,
    Application,
    BlackboardEntry,
    Component,
    Developer,
    Incident,
    IncidentCluster,
    IncidentEvent,
    Team,
    Ticket,
    User,
    WorkflowCheckpoint,
)
from app.db.session import get_db
from app.integrations.irys_adapter import irys_adapter
from app.services.incidents import create_incident_record

router = APIRouter(prefix="/incidents", tags=["Incidents"])


def _serialize_incident_summary(inc: Incident) -> dict:
    return {
        "id": inc.id,
        "incident_key": inc.incident_key,
        "title": inc.title,
        "severity": inc.severity,
        "priority": inc.priority,
        "status": inc.status,
        "workflow_status": inc.workflow_status,
        "source": inc.source,
        "environment": inc.environment,
        "application_id": inc.application_id,
        "application_name": inc.application.name if inc.application else "Unclassified",
        "component_name": inc.component.name if inc.component else None,
        "category": inc.category,
        "technical_domain": inc.technical_domain,
        "classification_confidence": inc.classification_confidence,
        "assigned_team_name": inc.assigned_team.name if inc.assigned_team else None,
        "resolver_group": inc.assigned_team.resolver_group if inc.assigned_team else None,
        "assigned_developer_name": inc.assigned_developer.full_name if inc.assigned_developer else None,
        "ownership_confidence": inc.ownership_confidence,
        "ownership_uncertain": inc.ownership_uncertain,
        "requires_human_approval": inc.requires_human_approval,
        "approval_status": inc.approval_status,
        "is_duplicate": inc.is_duplicate,
        "parent_incident_id": inc.parent_incident_id,
        "cluster_id": inc.cluster_id,
        "sla_due_at": inc.sla_due_at.isoformat() if inc.sla_due_at else None,
        "sla_risk": inc.sla_risk,
        "sla_breached": inc.sla_breached,
        "triage_time_seconds": inc.triage_time_seconds,
        "execution_mode": inc.execution_mode,
        "scenario_tag": inc.scenario_tag,
        "is_synthetic": inc.is_synthetic,
        "ticket_count": len(inc.tickets),
        "primary_ticket_key": inc.tickets[0].ticket_key if inc.tickets else None,
        "created_at": inc.created_at.isoformat(),
        "updated_at": inc.updated_at.isoformat(),
    }


@router.get("")
def list_incidents(
    search: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    application_id: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    approval_pending: Optional[bool] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Incident)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Incident.title.ilike(term), Incident.description.ilike(term), Incident.incident_key.ilike(term), Incident.error_signature.ilike(term)))
    if severity:
        q = q.filter(Incident.severity == severity)
    if status_filter:
        q = q.filter(Incident.status == status_filter)
    if application_id:
        q = q.filter(Incident.application_id == application_id)
    if priority:
        q = q.filter(Incident.priority == priority)
    if approval_pending is True:
        q = q.filter(Incident.approval_status == "Pending")

    total = q.count()
    rows = q.order_by(Incident.created_at.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_serialize_incident_summary(r) for r in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_incident(
    payload: IncidentCreateRequest,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    inc = create_incident_record(
        db=db,
        title=payload.title,
        description=payload.description,
        raw_logs=payload.raw_logs,
        source=payload.source,
        environment=payload.environment,
        reporter_email=user.email if user else "anonymous@opsnexa.local",
        application_id=payload.application_id,
        component_id=payload.component_id,
        idempotency_key=payload.idempotency_key,
        is_synthetic=True,
    )
    record_audit(db, "incident_created", "incident", inc.id, user.email if user else "anonymous", user.role if user else "public", {"incident_key": inc.incident_key})
    db.commit()

    workflow_result = None
    if payload.auto_investigate:
        workflow_result = run_incident_workflow(db, inc, interrupt_after=payload.interrupt_after)
        db.refresh(inc)

    return {
        "incident": _serialize_incident_summary(inc),
        "workflow": workflow_result,
    }


@router.get("/{incident_id}")
def get_incident_workspace(incident_id: str, db: Session = Depends(get_db)):
    inc = db.query(Incident).filter(or_(Incident.id == incident_id, Incident.incident_key == incident_id)).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    executions = (
        db.query(AgentExecution)
        .filter(AgentExecution.incident_id == inc.id)
        .order_by(AgentExecution.agent_order.asc())
        .all()
    )
    findings = (
        db.query(AgentFinding)
        .filter(AgentFinding.incident_id == inc.id)
        .order_by(AgentFinding.created_at.asc())
        .all()
    )
    events = (
        db.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == inc.id)
        .order_by(IncidentEvent.created_at.asc())
        .all()
    )
    checkpoints = (
        db.query(WorkflowCheckpoint)
        .filter(WorkflowCheckpoint.incident_id == inc.id)
        .order_by(WorkflowCheckpoint.sequence_num.asc())
        .all()
    )
    blackboard = (
        db.query(BlackboardEntry)
        .filter(BlackboardEntry.incident_id == inc.id)
        .order_by(BlackboardEntry.sequence_num.asc())
        .all()
    )
    tickets = db.query(Ticket).filter(Ticket.incident_id == inc.id).all()
    children = db.query(Incident).filter(Incident.parent_incident_id == inc.id).all()
    parent = db.query(Incident).filter(Incident.id == inc.parent_incident_id).first() if inc.parent_incident_id else None
    cluster = db.query(IncidentCluster).filter(IncidentCluster.id == inc.cluster_id).first() if inc.cluster_id else None

    # Find historical matches & ownership evidence from structured findings
    knowledge_finding = next((f for f in findings if f.agent_name == "knowledge_intelligence"), None)
    ownership_finding = next((f for f in findings if f.agent_name == "ownership_intelligence"), None)
    priority_finding = next((f for f in findings if f.agent_name == "priority_intelligence"), None)
    followup_finding = next((f for f in findings if f.agent_name == "followup_intelligence"), None)

    return {
        "incident": {
            **_serialize_incident_summary(inc),
            "description": inc.description,
            "raw_logs": inc.raw_logs,
            "logs_supplied": bool((inc.raw_logs or "").strip()),
            "error_signature": inc.error_signature,
            "reporter_email": inc.reporter_email,
            "diagnosis_summary": inc.diagnosis_summary,
            "root_cause_hypotheses": inc.root_cause_hypotheses or [],
            "recommended_steps": inc.recommended_steps or [],
            "evidence_refs": inc.evidence_refs or [],
            "approval_reason": inc.approval_reason,
            "approved_by": inc.approved_by,
            "approved_at": inc.approved_at.isoformat() if inc.approved_at else None,
        },
        "parent_incident": {"id": parent.id, "incident_key": parent.incident_key, "title": parent.title} if parent else None,
        "child_incidents": [{"id": c.id, "incident_key": c.incident_key, "title": c.title, "status": c.status} for c in children],
        "cluster": {
            "id": cluster.id,
            "cluster_key": cluster.cluster_key,
            "title": cluster.title,
            "member_count": cluster.member_count,
            "shared_root_cause": cluster.shared_root_cause,
        } if cluster else None,
        "knowledge": knowledge_finding.structured_data if knowledge_finding else {"historical_matches": [], "matched_runbooks": []},
        "ownership_evidence": ownership_finding.structured_data if ownership_finding else {},
        "priority_details": priority_finding.structured_data if priority_finding else {},
        "followup_details": followup_finding.structured_data if followup_finding else {},
        "executions": [
            {
                "id": e.id,
                "agent_name": e.agent_name,
                "agent_order": e.agent_order,
                "status": e.status,
                "retries": e.retries,
                "confidence": e.confidence,
                "duration_ms": e.duration_ms,
                "engine_mode": e.engine_mode,
                "error_message": e.error_message,
                "checkpoint_id": e.checkpoint_id,
                "output_snapshot": e.output_snapshot,
                "started_at": e.started_at.isoformat() if e.started_at else None,
                "completed_at": e.completed_at.isoformat() if e.completed_at else None,
            }
            for e in executions
        ],
        "findings": [
            {
                "id": f.id,
                "agent_name": f.agent_name,
                "finding_type": f.finding_type,
                "title": f.title,
                "summary": f.summary,
                "confidence": f.confidence,
                "evidence_refs": f.evidence_refs or [],
                "blackboard_entry_id": f.blackboard_entry_id,
                "created_at": f.created_at.isoformat(),
            }
            for f in findings
        ],
        "tickets": [
            {
                "id": t.id,
                "ticket_key": t.ticket_key,
                "external_id": t.external_id,
                "provider": t.provider,
                "is_simulated": t.is_simulated,
                "priority": t.priority,
                "status": t.status,
                "resolver_group": t.resolver_group,
                "assigned_developer_name": t.assigned_developer.full_name if t.assigned_developer else None,
                "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
                "escalation_level": t.escalation_level,
                "created_at": t.created_at.isoformat(),
            }
            for t in tickets
        ],
        "checkpoints": [
            {
                "id": cp.id,
                "sequence_num": cp.sequence_num,
                "last_completed_agent": cp.last_completed_agent,
                "completed_agents": cp.completed_agents,
                "workflow_status": cp.workflow_status,
                "content_hash": cp.content_hash,
                "prev_hash": cp.prev_hash,
                "persistence_adapter": cp.persistence_adapter,
                "irys_tx_id": cp.irys_tx_id,
                "irys_receipt_verified": cp.irys_receipt_verified,
                "restored_count": cp.restored_count,
                "sanitization_rules_applied": cp.sanitization_rules_applied or [],
                "created_at": cp.created_at.isoformat(),
            }
            for cp in checkpoints
        ],
        "blackboard_entries": [
            {
                "id": b.id,
                "sequence_num": b.sequence_num,
                "entry_type": b.entry_type,
                "source_agent": b.source_agent,
                "parent_entry_ids": b.parent_entry_ids or [],
                "evidence_refs": b.evidence_refs or [],
                "confidence": b.confidence,
                "payload": b.payload,
                "content_hash": b.content_hash,
                "prev_hash": b.prev_hash,
                "persistence_mode": b.persistence_mode,
                "irys_tx_id": b.irys_tx_id,
                "sanitization_applied": b.sanitization_applied or [],
                "created_at": b.created_at.isoformat(),
            }
            for b in blackboard
        ],
        "events": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "actor": ev.actor,
                "summary": ev.summary,
                "payload": ev.payload,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
    }


@router.post("/{incident_id}/investigate")
def investigate_incident(
    incident_id: str,
    interrupt_after: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(or_(Incident.id == incident_id, Incident.incident_key == incident_id)).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return run_incident_workflow(db, inc, interrupt_after=interrupt_after)


@router.post("/{incident_id}/resume")
def resume_incident(
    incident_id: str,
    payload: ResumeRequest = ResumeRequest(),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    inc = db.query(Incident).filter(or_(Incident.id == incident_id, Incident.incident_key == incident_id)).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    result = resume_incident_workflow(db, inc, approval_override=payload.approval_override, interrupt_after=payload.interrupt_after)
    record_audit(
        db,
        "workflow_resumed",
        "incident",
        inc.id,
        user.email if user else "unauthenticated-demo-operator",
        user.role if user else "Demo Operator",
        {"restored_seq": result.get("restored_from_checkpoint_seq")},
    )
    db.commit()
    return result


@router.post("/{incident_id}/approval")
def decide_approval(
    incident_id: str,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    inc = db.query(Incident).filter(or_(Incident.id == incident_id, Incident.incident_key == incident_id)).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    if not user and get_settings().ENVIRONMENT.lower() == "production":
        raise HTTPException(status_code=401, detail="Authentication required for approval decisions in production")

    actor_email = user.email if user else "unauthenticated-demo-operator"
    actor_role = user.role if user else "Demo Operator"
    if user and user.role not in ("Administrator", "Operations Manager", "Operations Engineer"):
        raise HTTPException(status_code=403, detail="Insufficient role for human approval decisions")

    now = datetime.now(timezone.utc)
    inc.approved_by = actor_email
    inc.approved_at = now

    if payload.override_team_id:
        if db.query(Team).filter(Team.id == payload.override_team_id).first():
            inc.assigned_team_id = payload.override_team_id
    if payload.override_developer_id:
        if db.query(Developer).filter(Developer.id == payload.override_developer_id).first():
            inc.assigned_developer_id = payload.override_developer_id

    if payload.decision == "approve":
        inc.approval_status = "Approved"
        irys_adapter.append_entry(
            db, inc.id, "approval", actor_email,
            {"decision": "approved", "notes": payload.notes, "actor_role": actor_role},
            evidence_refs=["human_approval:approved"],
        )
        db.add(IncidentEvent(incident_id=inc.id, event_type="approval_granted", actor=actor_email, summary=f"Human approval granted by {actor_email}. {payload.notes}"))
        record_audit(db, "approval_granted", "incident", inc.id, actor_email, actor_role, {"notes": payload.notes})
        db.commit()
        resumed = resume_incident_workflow(db, inc, approval_override=True)
        return {"decision": "approved", "incident_key": inc.incident_key, "workflow": resumed}
    else:
        inc.approval_status = "Rejected"
        inc.status = "Open"
        inc.workflow_status = "Failed"
        irys_adapter.append_entry(
            db, inc.id, "approval", actor_email,
            {"decision": "rejected", "notes": payload.notes, "actor_role": actor_role},
            evidence_refs=["human_approval:rejected"],
        )
        db.add(IncidentEvent(incident_id=inc.id, event_type="approval_rejected", actor=actor_email, summary=f"Human review rejected auto-ticketing: {payload.notes}"))
        record_audit(db, "approval_rejected", "incident", inc.id, actor_email, actor_role, {"notes": payload.notes})
        db.commit()
        return {"decision": "rejected", "incident_key": inc.incident_key}
