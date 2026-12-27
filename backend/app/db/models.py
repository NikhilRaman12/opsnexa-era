"""Relational database models for OpsNexa Era (PostgreSQL + SQLite compatible)."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(64), nullable=False, default="Incident Reporter")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Team(Base):
    __tablename__ = "teams"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(128), unique=True, nullable=False, index=True)
    slug = Column(String(64), unique=True, nullable=False)
    resolver_group = Column(String(128), nullable=False)
    slack_channel = Column(String(128), nullable=True)
    escalation_email = Column(String(255), nullable=True)
    on_call_rotation = Column(String(128), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    developers = relationship("Developer", back_populates="team")
    applications = relationship("Application", back_populates="owner_team")


class Developer(Base):
    __tablename__ = "developers"

    id = Column(String(36), primary_key=True, default=_uuid)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    github_handle = Column(String(128), unique=True, nullable=True)
    title = Column(String(128), nullable=True)
    team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)
    is_on_call = Column(Boolean, default=False, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    expertise_tags = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    team = relationship("Team", back_populates="developers")


class Application(Base):
    __tablename__ = "applications"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(128), unique=True, nullable=False, index=True)
    slug = Column(String(64), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    business_criticality = Column(String(32), default="High", nullable=False)  # Critical, High, Medium, Low
    tier = Column(String(16), default="Tier-1", nullable=False)
    repository_url = Column(String(512), nullable=True)
    default_branch = Column(String(64), default="main")
    health_status = Column(String(32), default="Healthy", nullable=False)  # Healthy, Degraded, Critical
    owner_team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)
    environment = Column(String(64), default="production")
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    owner_team = relationship("Team", back_populates="applications")
    components = relationship("Component", back_populates="application", cascade="all, delete-orphan")


class Component(Base):
    __tablename__ = "components"

    id = Column(String(36), primary_key=True, default=_uuid)
    application_id = Column(String(36), ForeignKey("applications.id"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    path_pattern = Column(String(255), nullable=False)
    domain = Column(String(64), nullable=False)  # Backend API, Frontend UI, Data Pipeline, Infrastructure, Auth, Database
    runtime = Column(String(64), nullable=True)
    description = Column(Text, nullable=True)
    is_critical = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("application_id", "name", name="uq_app_component_name"),)

    application = relationship("Application", back_populates="components")
    ownership_mappings = relationship("OwnershipMapping", back_populates="component", cascade="all, delete-orphan")


class OwnershipMapping(Base):
    __tablename__ = "ownership_mappings"

    id = Column(String(36), primary_key=True, default=_uuid)
    component_id = Column(String(36), ForeignKey("components.id"), nullable=False, index=True)
    team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)
    primary_developer_id = Column(String(36), ForeignKey("developers.id"), nullable=True)
    backup_developer_id = Column(String(36), ForeignKey("developers.id"), nullable=True)
    source = Column(String(64), nullable=False, default="CODEOWNERS")  # CODEOWNERS, registry, manual_verified
    codeowners_line = Column(String(512), nullable=True)
    confidence = Column(Float, default=0.9, nullable=False)
    is_verified = Column(Boolean, default=True, nullable=False)
    last_verified_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    component = relationship("Component", back_populates="ownership_mappings")
    team = relationship("Team")
    primary_developer = relationship("Developer", foreign_keys=[primary_developer_id])
    backup_developer = relationship("Developer", foreign_keys=[backup_developer_id])


class SLAPolicy(Base):
    __tablename__ = "sla_policies"

    id = Column(String(36), primary_key=True, default=_uuid)
    priority = Column(String(8), unique=True, nullable=False)  # P1, P2, P3, P4
    name = Column(String(64), nullable=False)
    response_minutes = Column(Integer, nullable=False)
    resolution_minutes = Column(Integer, nullable=False)
    escalation_minutes = Column(Integer, nullable=False)
    auto_escalate = Column(Boolean, default=True, nullable=False)
    description = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class IncidentCluster(Base):
    __tablename__ = "incident_clusters"

    id = Column(String(36), primary_key=True, default=_uuid)
    cluster_key = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    error_signature = Column(String(255), nullable=False, index=True)
    shared_root_cause = Column(Text, nullable=True)
    parent_incident_id = Column(String(36), nullable=True)
    member_count = Column(Integer, default=1, nullable=False)
    status = Column(String(32), default="Active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_key = Column(String(32), unique=True, nullable=False, index=True)  # e.g. INC-2026-0001
    idempotency_key = Column(String(128), unique=True, nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    raw_logs = Column(Text, nullable=True)
    error_signature = Column(String(255), nullable=True, index=True)
    source = Column(String(64), default="manual", nullable=False)  # manual, monitoring, api, scenario
    environment = Column(String(64), default="production", nullable=False)
    reporter_email = Column(String(255), nullable=True)

    # Classification & Relationships
    application_id = Column(String(36), ForeignKey("applications.id"), nullable=True, index=True)
    component_id = Column(String(36), ForeignKey("components.id"), nullable=True)
    category = Column(String(64), nullable=True)
    technical_domain = Column(String(64), nullable=True)
    classification_confidence = Column(Float, nullable=True)

    # Priority & SLA
    severity = Column(String(16), default="Medium", nullable=False, index=True)  # Critical, High, Medium, Low
    priority = Column(String(8), default="P3", nullable=False, index=True)  # P1, P2, P3, P4
    sla_due_at = Column(DateTime(timezone=True), nullable=True)
    sla_risk = Column(String(32), default="Low", nullable=False)  # Critical, High, Medium, Low
    sla_breached = Column(Boolean, default=False, nullable=False)

    # Status & Workflow
    status = Column(String(32), default="Open", nullable=False, index=True)
    # Open, Investigating, Interrupted, Pending Approval, Ticketed, Resolved, Closed
    workflow_status = Column(String(32), default="Pending", nullable=False)
    # Pending, Running, Interrupted, Awaiting_Approval, Completed, Failed
    is_duplicate = Column(Boolean, default=False, nullable=False)
    parent_incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=True, index=True)
    cluster_id = Column(String(36), ForeignKey("incident_clusters.id"), nullable=True, index=True)

    # Ownership & Assignment
    assigned_team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)
    assigned_developer_id = Column(String(36), ForeignKey("developers.id"), nullable=True)
    ownership_confidence = Column(Float, nullable=True)
    ownership_uncertain = Column(Boolean, default=False, nullable=False)

    # Human Approval
    requires_human_approval = Column(Boolean, default=False, nullable=False)
    approval_status = Column(String(32), default="Not Required", nullable=False)
    # Not Required, Pending, Approved, Rejected
    approval_reason = Column(Text, nullable=True)
    approved_by = Column(String(255), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)

    # Intelligence Metadata
    diagnosis_summary = Column(Text, nullable=True)
    root_cause_hypotheses = Column(JSON, default=list)
    recommended_steps = Column(JSON, default=list)
    evidence_refs = Column(JSON, default=list)
    triage_time_seconds = Column(Float, nullable=True)
    execution_mode = Column(String(64), default="deterministic_engine", nullable=False)
    scenario_tag = Column(String(64), nullable=True, index=True)
    is_synthetic = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    application = relationship("Application")
    component = relationship("Component")
    assigned_team = relationship("Team")
    assigned_developer = relationship("Developer")
    cluster = relationship("IncidentCluster")
    events = relationship("IncidentEvent", back_populates="incident", cascade="all, delete-orphan")
    executions = relationship("AgentExecution", back_populates="incident", cascade="all, delete-orphan")
    findings = relationship("AgentFinding", back_populates="incident", cascade="all, delete-orphan")
    tickets = relationship("Ticket", back_populates="incident", cascade="all, delete-orphan")


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    actor = Column(String(128), nullable=False, default="system")
    summary = Column(Text, nullable=False)
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    incident = relationship("Incident", back_populates="events")


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False, index=True)
    agent_order = Column(Integer, nullable=False)
    status = Column(String(32), nullable=False, default="Pending")
    # Pending, Running, Completed, Skipped_Restored, Failed, Interrupted, Awaiting_Approval
    idempotency_key = Column(String(160), unique=True, nullable=True)
    retries = Column(Integer, default=0, nullable=False)
    confidence = Column(Float, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    engine_mode = Column(String(64), default="deterministic_engine", nullable=False)
    input_snapshot = Column(JSON, default=dict)
    output_snapshot = Column(JSON, default=dict)
    error_message = Column(Text, nullable=True)
    checkpoint_id = Column(String(36), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    incident = relationship("Incident", back_populates="executions")


class AgentFinding(Base):
    __tablename__ = "agent_findings"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False, index=True)
    finding_type = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    summary = Column(Text, nullable=False)
    confidence = Column(Float, default=0.0, nullable=False)
    evidence_refs = Column(JSON, default=list)
    structured_data = Column(JSON, default=dict)
    blackboard_entry_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    incident = relationship("Incident", back_populates="findings")


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(String(36), primary_key=True, default=_uuid)
    ticket_key = Column(String(64), unique=True, nullable=False, index=True)
    external_id = Column(String(128), nullable=True, index=True)
    provider = Column(String(32), default="demo_jira", nullable=False)  # demo_jira, live_jira, servicenow
    is_simulated = Column(Boolean, default=True, nullable=False)
    idempotency_key = Column(String(160), unique=True, nullable=True)

    incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    diagnostic_evidence = Column(JSON, default=dict)
    priority = Column(String(8), default="P3", nullable=False)
    status = Column(String(32), default="Open", nullable=False)  # Open, In Progress, Escalated, Resolved, Closed
    resolver_group = Column(String(128), nullable=True)
    assigned_team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)
    assigned_developer_id = Column(String(36), ForeignKey("developers.id"), nullable=True)
    sla_due_at = Column(DateTime(timezone=True), nullable=True)
    escalation_level = Column(Integer, default=0, nullable=False)
    escalation_history = Column(JSON, default=list)
    resolution_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    incident = relationship("Incident", back_populates="tickets")
    assigned_team = relationship("Team")
    assigned_developer = relationship("Developer")
    assignments = relationship("TicketAssignment", back_populates="ticket", cascade="all, delete-orphan")


class TicketAssignment(Base):
    __tablename__ = "ticket_assignments"

    id = Column(String(36), primary_key=True, default=_uuid)
    ticket_id = Column(String(36), ForeignKey("tickets.id"), nullable=False, index=True)
    team_id = Column(String(36), ForeignKey("teams.id"), nullable=True)
    developer_id = Column(String(36), ForeignKey("developers.id"), nullable=True)
    assigned_by = Column(String(128), nullable=False, default="ticket_execution")
    reason = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    ticket = relationship("Ticket", back_populates="assignments")
    team = relationship("Team")
    developer = relationship("Developer")


class Runbook(Base):
    __tablename__ = "runbooks"

    id = Column(String(36), primary_key=True, default=_uuid)
    code = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    application_name = Column(String(128), nullable=True)
    component_domain = Column(String(64), nullable=True)
    error_patterns = Column(JSON, default=list)
    summary = Column(Text, nullable=False)
    steps = Column(JSON, default=list)
    tags = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id = Column(String(36), primary_key=True, default=_uuid)
    doc_type = Column(String(64), nullable=False, index=True)  # historical_incident, runbook, known_error, architecture
    ref_code = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    application_name = Column(String(128), nullable=True)
    content = Column(Text, nullable=False)
    resolution = Column(Text, nullable=True)
    tags = Column(JSON, default=list)
    embedding_json = Column(JSON, nullable=True)  # TF-IDF/vector representation (pgvector optional in prod)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class WorkflowCheckpoint(Base):
    """Persistent workflow checkpoint stored via IRYS Stateful Blackboard Adapter."""
    __tablename__ = "workflow_checkpoints"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=False, index=True)
    sequence_num = Column(Integer, nullable=False)
    last_completed_agent = Column(String(64), nullable=False)
    completed_agents = Column(JSON, default=list, nullable=False)
    workflow_status = Column(String(32), nullable=False)
    state_snapshot = Column(JSON, nullable=False)  # Sanitized state snapshot
    content_hash = Column(String(64), nullable=False)
    prev_hash = Column(String(64), nullable=False)

    # Honest IRYS persistence tracking
    persistence_adapter = Column(String(64), nullable=False, default="local_blackboard_verifiable")
    irys_tx_id = Column(String(128), nullable=True)
    irys_gateway_url = Column(String(512), nullable=True)
    irys_receipt_verified = Column(Boolean, default=False, nullable=False)
    sanitization_rules_applied = Column(JSON, default=list)

    restored_count = Column(Integer, default=0, nullable=False)
    last_restored_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    __table_args__ = (Index("ix_checkpoint_inc_seq", "incident_id", "sequence_num"),)


class BlackboardEntry(Base):
    """Append-only, typed, provenance-tracked IRYS Stateful Swarms Blackboard entry."""
    __tablename__ = "blackboard_entries"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id"), nullable=False, index=True)
    sequence_num = Column(Integer, nullable=False)
    entry_type = Column(String(64), nullable=False, index=True)
    # signal, classification, diagnosis, knowledge, correlation, priority, ownership, ticket, followup, checkpoint, recovery, approval
    source_agent = Column(String(64), nullable=False)
    parent_entry_ids = Column(JSON, default=list, nullable=False)
    evidence_refs = Column(JSON, default=list, nullable=False)
    confidence = Column(Float, nullable=True)
    payload = Column(JSON, nullable=False)  # Sanitized structured payload
    content_hash = Column(String(64), nullable=False, index=True)
    prev_hash = Column(String(64), nullable=False)
    persistence_mode = Column(String(64), default="local_blackboard_verifiable", nullable=False)
    irys_tx_id = Column(String(128), nullable=True)
    sanitization_applied = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AuditRecord(Base):
    __tablename__ = "audit_records"

    id = Column(String(36), primary_key=True, default=_uuid)
    action = Column(String(128), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False, index=True)
    entity_id = Column(String(128), nullable=False)
    actor_email = Column(String(255), nullable=False, default="system")
    actor_role = Column(String(64), nullable=False, default="system")
    details = Column(JSON, default=dict)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


class IntegrationConfig(Base):
    __tablename__ = "integration_configs"

    id = Column(String(36), primary_key=True, default=_uuid)
    provider = Column(String(64), unique=True, nullable=False)  # irys, github, jira, servicenow, gemini, notifications
    display_name = Column(String(128), nullable=False)
    mode = Column(String(64), nullable=False)  # live, demo_mode, local_blackboard_verifiable, not_configured_untested
    enabled = Column(Boolean, default=True, nullable=False)
    endpoint_url = Column(String(512), nullable=True)
    config_metadata = Column(JSON, default=dict)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_status = Column(String(128), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"

    id = Column(String(36), primary_key=True, default=_uuid)
    total_cases = Column(Integer, nullable=False)
    classification_accuracy = Column(Float, nullable=False)
    resolver_group_accuracy = Column(Float, nullable=False)
    duplicate_precision = Column(Float, nullable=False)
    duplicate_recall = Column(Float, nullable=False)
    priority_accuracy = Column(Float, nullable=False)
    evidence_diagnosis_rate = Column(Float, nullable=False)
    ticket_success_rate = Column(Float, nullable=False)
    recovery_success_rate = Column(Float, nullable=False)
    human_review_rate = Column(Float, nullable=False)
    duration_ms = Column(Integer, nullable=False)
    engine_mode = Column(String(64), nullable=False)
    case_results = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
