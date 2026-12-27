"""Pydantic schemas for OpsNexa Era REST API."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=3, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="Incident Reporter")


class IncidentCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=250)
    description: str = Field(..., min_length=5, max_length=8000)
    raw_logs: str = Field(default="", max_length=20000)
    source: str = Field(default="manual", max_length=64)
    environment: str = Field(default="production", max_length=64)
    application_id: Optional[str] = None
    component_id: Optional[str] = None
    auto_investigate: bool = True
    interrupt_after: Optional[str] = None
    idempotency_key: Optional[str] = None


class ResumeRequest(BaseModel):
    approval_override: bool = False
    interrupt_after: Optional[str] = None


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    notes: str = Field(default="", max_length=1000)
    override_team_id: Optional[str] = None
    override_developer_id: Optional[str] = None


class TicketUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(Open|In Progress|Escalated|Resolved|Closed)$")
    resolution_notes: Optional[str] = Field(default=None, max_length=2000)
    comment: Optional[str] = Field(default="", max_length=1000)


class SLAPolicyUpdateRequest(BaseModel):
    response_minutes: int = Field(..., ge=1, le=10080)
    resolution_minutes: int = Field(..., ge=5, le=43200)
    escalation_minutes: int = Field(..., ge=1, le=10080)
    auto_escalate: bool = True


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(default=6, ge=1, le=20)


class GitLabIngestRequest(BaseModel):
    limit: int = Field(default=6, ge=1, le=12)
    prefer_live: bool = False
    selected_refs: Optional[list[str]] = None


class IncidentStatusResponse(BaseModel):
    id: str
    incident_key: str
    status: str
    workflow_status: str
    updated_at: datetime


class GenericMessage(BaseModel):
    ok: bool = True
    message: str
    data: Optional[dict[str, Any]] = None
