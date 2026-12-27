"""Typed shared state and 9-agent registry for OpsNexa Era LangGraph orchestration."""

from typing import Any, Optional, TypedDict

AGENT_CATALOG: list[dict[str, Any]] = [
    {
        "order": 1,
        "name": "intake_intelligence",
        "display_name": "Intake Intelligence",
        "short_role": "Normalizes signals, extracts errors, validates payloads",
        "autonomy": "automatic",
        "depends_on": [],
    },
    {
        "order": 2,
        "name": "classification_intelligence",
        "display_name": "Classification Intelligence",
        "short_role": "Identifies application, component, category, and domain",
        "autonomy": "automatic",
        "depends_on": ["intake_intelligence"],
    },
    {
        "order": 3,
        "name": "diagnostic_intelligence",
        "display_name": "Diagnostic Intelligence",
        "short_role": "Analyzes supplied logs and stack traces for probable root causes",
        "autonomy": "automatic",
        "depends_on": ["classification_intelligence"],
    },
    {
        "order": 4,
        "name": "knowledge_intelligence",
        "display_name": "Knowledge Intelligence",
        "short_role": "Searches historical incidents, runbooks, and known errors",
        "autonomy": "automatic",
        "depends_on": ["classification_intelligence"],
    },
    {
        "order": 5,
        "name": "correlation_intelligence",
        "display_name": "Correlation Intelligence",
        "short_role": "Detects duplicates, clusters incidents, links parent-child",
        "autonomy": "automatic",
        "depends_on": ["diagnostic_intelligence", "knowledge_intelligence"],
    },
    {
        "order": 6,
        "name": "priority_intelligence",
        "display_name": "Priority Intelligence",
        "short_role": "Scores impact, urgency, SLA risk, and escalation policy",
        "autonomy": "automatic",
        "depends_on": ["correlation_intelligence"],
    },
    {
        "order": 7,
        "name": "ownership_intelligence",
        "display_name": "Ownership Intelligence",
        "short_role": "Maps component to repo, CODEOWNERS, team, and verified owner",
        "autonomy": "automatic",
        "depends_on": ["priority_intelligence"],
    },
    {
        "order": 8,
        "name": "ticket_execution",
        "display_name": "Ticket Execution",
        "short_role": "Creates deduplicated tickets with diagnostic evidence & assignments",
        "autonomy": "policy_gated",
        "depends_on": ["ownership_intelligence"],
    },
    {
        "order": 9,
        "name": "followup_intelligence",
        "display_name": "Follow-up Intelligence",
        "short_role": "Monitors SLA deadlines, stalled incidents, and escalations",
        "autonomy": "automatic",
        "depends_on": ["ticket_execution"],
    },
]

AGENT_NAMES = [a["name"] for a in AGENT_CATALOG]
AGENT_ORDER = {a["name"]: a["order"] for a in AGENT_CATALOG}


class IncidentWorkflowState(TypedDict, total=False):
    incident_id: str
    incident_key: str
    title: str
    description: str
    raw_logs: str
    source: str
    environment: str
    reported_app_hint: Optional[str]
    reported_component_hint: Optional[str]

    # Control flags
    completed_agents: list[str]
    interrupt_after: Optional[str]
    interrupted: bool
    awaiting_approval: bool
    approval_override: bool
    approval_reason: Optional[str]
    workflow_status: str
    engine_mode: str
    blackboard_head_ids: list[str]
    errors: list[str]
    triage_started_at_ts: float

    # Agent 1 — Intake
    normalized_text: str
    extracted_errors: list[str]
    extracted_http_codes: list[int]
    extracted_paths: list[str]
    error_signature: str
    intake_valid: bool

    # Agent 2 — Classification
    application_id: Optional[str]
    application_name: Optional[str]
    application_slug: Optional[str]
    component_id: Optional[str]
    component_name: Optional[str]
    category: Optional[str]
    technical_domain: Optional[str]
    classification_confidence: float

    # Agent 3 — Diagnostic
    diagnosis_summary: str
    root_cause_hypotheses: list[dict[str, Any]]
    recommended_steps: list[str]
    diagnostic_evidence: list[str]
    diagnostic_confidence: float
    logs_supplied: bool

    # Agent 4 — Knowledge
    matched_runbooks: list[dict[str, Any]]
    historical_matches: list[dict[str, Any]]
    knowledge_confidence: float

    # Agent 5 — Correlation
    is_duplicate: bool
    parent_incident_id: Optional[str]
    parent_incident_key: Optional[str]
    cluster_id: Optional[str]
    cluster_key: Optional[str]
    correlation_similarity: float
    related_incident_keys: list[str]

    # Agent 6 — Priority
    severity: str
    priority: str
    sla_minutes: int
    sla_risk: str
    escalation_recommended: bool
    priority_rationale: str

    # Agent 7 — Ownership
    repository_url: Optional[str]
    codeowners_evidence: list[dict[str, Any]]
    recent_commits: list[dict[str, Any]]
    assigned_team_id: Optional[str]
    assigned_team_name: Optional[str]
    resolver_group: Optional[str]
    assigned_developer_id: Optional[str]
    assigned_developer_name: Optional[str]
    ownership_confidence: float
    ownership_uncertain: bool
    ownership_uncertainty_reason: Optional[str]

    # Agent 8 — Ticket
    ticket_id: Optional[str]
    ticket_key: Optional[str]
    ticket_provider: Optional[str]
    ticket_is_simulated: bool
    ticket_suppressed_duplicate: bool

    # Agent 9 — Follow-up
    followup_status: str
    followup_recommendations: list[str]
    next_check_minutes: int
