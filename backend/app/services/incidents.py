"""Incident lifecycle service helpers."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import Incident, IncidentEvent


def next_incident_key(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    count = db.query(Incident).count() + 1
    candidate = f"INC-{year}-{count:04d}"
    while db.query(Incident).filter(Incident.incident_key == candidate).first():
        count += 1
        candidate = f"INC-{year}-{count:04d}"
    return candidate


def create_incident_record(
    db: Session,
    title: str,
    description: str,
    raw_logs: str = "",
    source: str = "manual",
    environment: str = "production",
    reporter_email: Optional[str] = None,
    application_id: Optional[str] = None,
    component_id: Optional[str] = None,
    scenario_tag: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    is_synthetic: bool = True,
) -> Incident:
    if idempotency_key:
        existing = db.query(Incident).filter(Incident.idempotency_key == idempotency_key).first()
        if existing:
            return existing

    inc = Incident(
        incident_key=next_incident_key(db),
        idempotency_key=idempotency_key,
        title=title.strip()[:250],
        description=description.strip(),
        raw_logs=raw_logs or "",
        source=source,
        environment=environment,
        reporter_email=reporter_email,
        application_id=application_id,
        component_id=component_id,
        scenario_tag=scenario_tag,
        is_synthetic=is_synthetic,
        status="Open",
        workflow_status="Pending",
    )
    db.add(inc)
    db.flush()
    db.add(IncidentEvent(
        incident_id=inc.id,
        event_type="incident_ingested",
        actor=reporter_email or source,
        summary=f"Incident {inc.incident_key} ingested from {source} ({environment}).",
        payload={"scenario_tag": scenario_tag, "logs_supplied": bool(raw_logs)},
    ))
    db.commit()
    db.refresh(inc)
    return inc
