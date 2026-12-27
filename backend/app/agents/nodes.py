"""Implementations of all 9 specialized OpsNexa Era agents.

Each agent:
- Reads typed state from the shared IncidentWorkflowState
- Uses verified database/adapter queries (no hallucinated external access)
- Writes structured AgentFinding rows and append-only IRYS Blackboard entries
- Records confidence, evidence references, duration, and honest engine_mode
"""

import hashlib
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agents.llm_client import gemini_client
from app.agents.state import AGENT_ORDER, IncidentWorkflowState
from app.core.config import get_settings
from app.core.sanitization import sanitize_text
from app.db.models import (
    AgentExecution,
    AgentFinding,
    Application,
    Component,
    Developer,
    Incident,
    IncidentCluster,
    IncidentEvent,
    KnowledgeDocument,
    OwnershipMapping,
    Runbook,
    SLAPolicy,
    Team,
    Ticket,
    TicketAssignment,
)
from app.integrations.github_adapter import github_adapter
from app.integrations.irys_adapter import irys_adapter
from app.integrations.jira_adapter import jira_adapter
from app.integrations.notifications import notification_adapter
from app.services.search import rank_documents, text_similarity

HTTP_CODE_RE = re.compile(r"\b(?:HTTP[/\s]?\d?\.\d?\s*)?(4\d{2}|5\d{2})\b", re.IGNORECASE)
PATH_RE = re.compile(r"(/(?:src|api|pipelines|monitors|portal|gateway|deployer|v\d)[A-Za-z0-9_/\-.*]*)")
EXCEPTION_RE = re.compile(
    r"\b([A-Za-z]+(?:Error|Exception|Fault|Timeout|Exhausted|Failure|Refused|Panic|Denied|CrashLoopBackOff|ImagePullBackOff|OOMKilled))\b"
)


def _record_event(db: Session, incident_id: str, event_type: str, actor: str, summary: str, payload: dict | None = None):
    db.add(IncidentEvent(incident_id=incident_id, event_type=event_type, actor=actor, summary=summary, payload=payload or {}))
    db.flush()


def _upsert_execution_start(db: Session, incident_id: str, agent_name: str, input_snapshot: dict) -> AgentExecution:
    idemp = f"{incident_id}:{agent_name}"
    existing = db.query(AgentExecution).filter(AgentExecution.idempotency_key == idemp).first()
    now = datetime.now(timezone.utc)
    if existing:
        existing.status = "Running"
        existing.retries += 1
        existing.started_at = now
        existing.error_message = None
        existing.input_snapshot = input_snapshot
        db.flush()
        return existing
    ex = AgentExecution(
        incident_id=incident_id,
        agent_name=agent_name,
        agent_order=AGENT_ORDER[agent_name],
        status="Running",
        idempotency_key=idemp,
        retries=0,
        input_snapshot=input_snapshot,
        started_at=now,
    )
    db.add(ex)
    db.flush()
    return ex


def _finish_agent(
    db: Session,
    state: IncidentWorkflowState,
    ex: AgentExecution,
    start_ts: float,
    entry_type: str,
    finding_title: str,
    finding_summary: str,
    confidence: float,
    evidence_refs: list[str],
    output_data: dict[str, Any],
    engine_mode: str = "deterministic_engine",
    status: str = "Completed",
) -> str:
    duration_ms = int((time.monotonic() - start_ts) * 1000)
    parents = list(state.get("blackboard_head_ids") or [])[-2:]
    bb = irys_adapter.append_entry(
        db=db,
        incident_id=state["incident_id"],
        entry_type=entry_type,
        source_agent=ex.agent_name,
        payload={"title": finding_title, "summary": finding_summary, **output_data},
        parent_entry_ids=parents,
        evidence_refs=evidence_refs,
        confidence=round(confidence, 4),
    )
    db.add(AgentFinding(
        incident_id=state["incident_id"],
        agent_name=ex.agent_name,
        finding_type=entry_type,
        title=finding_title,
        summary=finding_summary,
        confidence=round(confidence, 4),
        evidence_refs=evidence_refs,
        structured_data=output_data,
        blackboard_entry_id=bb.id,
    ))
    ex.status = status
    ex.confidence = round(confidence, 4)
    ex.duration_ms = duration_ms
    ex.engine_mode = engine_mode
    ex.output_snapshot = output_data
    ex.completed_at = datetime.now(timezone.utc)
    db.flush()

    heads = list(state.get("blackboard_head_ids") or [])
    heads.append(bb.id)
    state["blackboard_head_ids"] = heads[-10:]
    completed = list(state.get("completed_agents") or [])
    if status == "Completed" and ex.agent_name not in completed:
        completed.append(ex.agent_name)
    state["completed_agents"] = completed
    return bb.id


# ---------------------------------------------------------------------------
# Agent 1 — Intake Intelligence
# ---------------------------------------------------------------------------
def run_intake_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    ex = _upsert_execution_start(db, state["incident_id"], "intake_intelligence", {
        "title": state.get("title"),
        "source": state.get("source"),
        "logs_present": bool((state.get("raw_logs") or "").strip()),
    })
    title = (state.get("title") or "").strip()
    desc = (state.get("description") or "").strip()
    logs = (state.get("raw_logs") or "").strip()
    combined = f"{title}\n{desc}\n{logs}".strip()

    http_codes = sorted({int(m) for m in HTTP_CODE_RE.findall(combined)})
    exceptions = sorted({m for m in EXCEPTION_RE.findall(combined)})[:10]
    paths = sorted({m for m in PATH_RE.findall(combined)})[:10]

    # Build normalized error signature for correlation & dedup
    sig_parts = []
    if http_codes:
        sig_parts.append("HTTP_" + "_".join(str(c) for c in http_codes[:2]))
    if exceptions:
        sig_parts.append(exceptions[0].upper())
    if paths:
        sig_parts.append(paths[0].split("?")[0].lower())
    if not sig_parts:
        key_words = [w for w in re.findall(r"[a-z]{4,}", (title + " " + desc).lower())][:4]
        sig_parts = [w.upper() for w in key_words] or ["GENERIC_SIGNAL"]
    error_signature = "|".join(sig_parts)[:180]

    valid = len(title) >= 3 and len(desc) >= 5
    state["normalized_text"] = combined
    state["extracted_http_codes"] = http_codes
    state["extracted_errors"] = exceptions
    state["extracted_paths"] = paths
    state["error_signature"] = error_signature
    state["intake_valid"] = valid
    state["logs_supplied"] = bool(logs)

    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    if incident:
        incident.error_signature = error_signature
        incident.status = "Investigating"
        incident.workflow_status = "Running"
        db.flush()

    evidence = [f"report:{state['incident_key']}"]
    if logs:
        evidence.append(f"supplied_logs:{len(logs)}B")
    for p in paths[:3]:
        evidence.append(f"path:{p}")

    output = {
        "valid": valid,
        "http_codes": http_codes,
        "exceptions": exceptions,
        "paths": paths,
        "error_signature": error_signature,
        "logs_supplied": bool(logs),
    }
    _finish_agent(
        db, state, ex, t0, "signal",
        "Signal Normalized & Validated",
        f"Signature '{error_signature}' extracted from {state.get('source', 'manual')} signal ({len(http_codes)} HTTP codes, {len(exceptions)} error tokens, logs={'yes' if logs else 'no'}).",
        0.95 if valid else 0.4,
        evidence,
        output,
    )
    _record_event(db, state["incident_id"], "agent_completed", "intake_intelligence", f"Normalized signal with signature {error_signature}", output)
    return state


# ---------------------------------------------------------------------------
# Agent 2 — Classification Intelligence
# ---------------------------------------------------------------------------
APP_KEYWORDS: dict[str, list[str]] = {
    "yield-analytics": ["yield", "analytics", "portfolio", "aggregation", "dashboard"],
    "data-pipeline-monitor": ["pipeline", "etl", "kafka", "ingest", "ingestion", "offset", "lag", "freshness", "dbt", "spark", "schema mismatch", "dlq"],
    "customer-portal": ["customer portal", "portal", "login", "sso", "oidc", "billing", "checkout", "subscription"],
    "api-gateway": ["api gateway", "gateway", "envoy", "502", "503", "504", "bad gateway", "rate limit", "ratelimit", "routing", "edge", "upstream timeout"],
    "cloud-deployment-manager": ["cloud deployment", "terraform", "kubernetes", "k8s", "helm", "rollout", "canary", "crashloopbackoff", "imagepullbackoff", "state lock", "deployment manager"],
}


def run_classification_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    ex = _upsert_execution_start(db, state["incident_id"], "classification_intelligence", {
        "error_signature": state.get("error_signature"),
        "paths": state.get("extracted_paths", []),
    })
    text = (state.get("normalized_text") or "").lower()
    hint = (state.get("reported_app_hint") or "").lower()
    apps = db.query(Application).all()

    best_app = None
    best_score = 0.0
    for app in apps:
        score = 0.0
        if hint and (app.slug in hint or app.name.lower() in hint):
            score += 0.65
        if app.name.lower() in text or app.slug in text:
            score += 0.50
        for kw in APP_KEYWORDS.get(app.slug, []):
            if kw in text:
                score += 0.16 if len(kw.split()) > 1 else 0.10
        # Check component path match
        for comp in app.components:
            prefix = comp.path_pattern.rstrip("*").rstrip("/")
            if prefix and prefix.lower() in text:
                score += 0.45
        if score > best_score:
            best_score = score
            best_app = app

    engine_mode = "deterministic_engine"
    if best_app is None and gemini_client.is_live_enabled:
        llm_res = gemini_client.generate_json(
            "You classify enterprise software incidents. Return JSON with keys: app_slug, category, domain, confidence.",
            f"Available apps: {[a.slug for a in apps]}\nIncident:\n{state.get('normalized_text', '')[:2000]}",
        )
        if llm_res and llm_res.get("app_slug"):
            matched = next((a for a in apps if a.slug == llm_res["app_slug"]), None)
            if matched:
                best_app = matched
                best_score = float(llm_res.get("confidence", 0.72))
                engine_mode = "live_gemini"

    # Match best component within matched application
    best_comp = None
    best_comp_score = 0.0
    if best_app:
        for comp in best_app.components:
            c_score = 0.0
            prefix = comp.path_pattern.rstrip("*").rstrip("/").lower()
            if prefix and prefix in text:
                c_score += 0.75
            for tok in re.findall(r"[a-z]{3,}", comp.name.lower()):
                if tok in text:
                    c_score += 0.18
            if state.get("reported_component_hint") and state["reported_component_hint"].lower() in comp.name.lower():
                c_score += 0.65
            if c_score > best_comp_score:
                best_comp_score = c_score
                best_comp = comp
        if not best_comp and best_app.components:
            # Prefer default API/first component with lower confidence
            best_comp = best_app.components[0]
            best_comp_score = 0.35

    # Determine category & domain
    http_codes = state.get("extracted_http_codes") or []
    if any(k in text for k in ["401", "403", "oauth", "jwt", "sso", "login", "jwks", "auth"]):
        category, domain = "Authentication / IAM Failure", "Auth"
    elif any(k in text for k in ["kafka", "etl", "pipeline", "offset", "lag", "ingest", "dbt"]):
        category, domain = "Data Pipeline Degradation", "Data Pipeline"
    elif any(k in text for k in ["terraform", "state lock", "kubernetes", "canary", "rollout", "deploy"]):
        category, domain = "Deployment / Infrastructure Failure", "Infrastructure"
    elif any(k in text for k in ["502", "503", "504", "bad gateway", "upstream", "rate limit", "envoy"]):
        category, domain = "Edge / Gateway Availability", "Infrastructure"
    elif any(k in text for k in ["pool", "database", "postgres", "sql", "deadlock", "statement timeout"]):
        category, domain = "Database / Persistence Failure", "Database"
    elif any(k in text for k in ["css", "render", "browser", "react", "blank screen", "ui"]):
        category, domain = "Frontend Rendering Issue", "Frontend UI"
    elif 500 in http_codes or any(k in text for k in ["http 500", "500", "internal server error", "traceback", "keyerror", "nullpointer"]):
        category, domain = "Backend API Failure", "Backend API"
    else:
        category = "Operational Incident"
        domain = best_comp.domain if best_comp else "Backend API"

    confidence = round(min(0.97, max(0.30, 0.35 + min(best_score, 0.62))), 3) if best_app else 0.32
    state["application_id"] = best_app.id if best_app else None
    state["application_name"] = best_app.name if best_app else "Unclassified Application"
    state["application_slug"] = best_app.slug if best_app else None
    state["component_id"] = best_comp.id if best_comp else None
    state["component_name"] = best_comp.name if best_comp else None
    state["category"] = category
    state["technical_domain"] = domain
    state["classification_confidence"] = confidence
    state["engine_mode"] = engine_mode

    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    if incident:
        incident.application_id = state["application_id"]
        incident.component_id = state["component_id"]
        incident.category = category
        incident.technical_domain = domain
        incident.classification_confidence = confidence
        incident.execution_mode = engine_mode
        db.flush()

    output = {
        "application_name": state["application_name"],
        "application_slug": state["application_slug"],
        "component_name": state["component_name"],
        "category": category,
        "technical_domain": domain,
        "confidence": confidence,
    }
    evidence = [f"signature:{state.get('error_signature')}"]
    if best_comp:
        evidence.append(f"component_path:{best_comp.path_pattern}")

    _finish_agent(
        db, state, ex, t0, "classification",
        f"Classified as {category} ({state['application_name']})",
        f"Application '{state['application_name']}' / component '{state['component_name'] or 'unknown'}' in domain '{domain}' (confidence {confidence:.0%}).",
        confidence,
        evidence,
        output,
        engine_mode=engine_mode,
    )
    return state


# ---------------------------------------------------------------------------
# Agent 3 — Diagnostic Intelligence
# ---------------------------------------------------------------------------
DIAGNOSTIC_PATTERNS: list[tuple[list[str], str, str, list[str], float]] = [
    (
        ["queuepool", "pool limit", "connection pool", "pool exhausted", "toomanyconnections"],
        "Database connection pool exhaustion blocking request handlers.",
        "High concurrency or unclosed sessions saturated the SQLAlchemy/PostgreSQL connection pool, causing HTTP 500 timeouts.",
        ["Inspect active PostgreSQL connections (pg_stat_activity) and idle-in-transaction queries.", "Review recent changes in DB session lifecycle or aggregation query fan-out.", "Evaluate pool sizing and read-replica routing for heavy dashboard reads."],
        0.92,
    ),
    (
        ["keyerror", "attributeerror", "nonetype", "nullpointer", "typeerror"],
        "Unhandled null/missing-field exception in application serialization layer.",
        "Payload or database schema returned an unexpected null/missing key not guarded by response formatting logic.",
        ["Inspect stack trace frame and compare recent schema/API contract changes.", "Add null-safe guards and regression unit tests for affected response fields.", "Verify upstream producer payloads for missing required attributes."],
        0.88,
    ),
    (
        ["kafka", "consumer lag", "offset", "deserialization", "dlq", "worker"],
        "Streaming ingestion consumer lag / poison-pill message stalling ETL pipeline.",
        "Malformed upstream message or insufficient consumer throughput stalled offset commits and tripped freshness SLA alerts.",
        ["Inspect Kafka consumer group lag and partition skew.", "Check worker crash logs for deserialization exceptions and route malformed records to DLQ.", "Scale worker replicas after validating parser safety."],
        0.90,
    ),
    (
        ["invalidSignature", "jwks", "jwt", "oauth", "401", "token expired", "oidc"],
        "Authentication token verification failure (JWKS / signing key mismatch).",
        "Identity provider key rotation or clock skew caused token signature validation failures returning HTTP 401.",
        ["Compare JWT 'kid' header against active IdP JWKS keys.", "Check pod NTP clock synchronization.", "Refresh JWKS key cache and verify auth middleware rollout."],
        0.91,
    ),
    (
        ["502", "503", "504", "bad gateway", "upstream timeout", "connection refused", "circuit breaker"],
        "Cascading upstream timeout / gateway circuit breaker trip.",
        "Downstream latency or pod unhealthiness triggered Envoy/API Gateway 502/503/504 responses amplified by client retry storms.",
        ["Check upstream pod readiness, CPU throttling, and error rates.", "Verify gateway retry budget and outlier detection thresholds.", "Apply emergency rate limiting if retry storm is active."],
        0.89,
    ),
    (
        ["state lock", "terraform", "error acquiring the state lock"],
        "Concurrent deployment deadlock on Terraform state lock.",
        "A prior aborted CI/CD run left an active state lock blocking subsequent infrastructure deployments.",
        ["Verify no active Terraform apply process is running before taking action.", "Require Platform Lead human approval before any state unlock operation.", "Add CI/CD concurrency guardrails to prevent overlapping applies."],
        0.91,
    ),
    (
        ["crashloopbackoff", "imagepullbackoff", "oomkilled"],
        "Container lifecycle failure during Kubernetes rollout.",
        "Deployed container failed startup probe, exceeded memory limit, or referenced an invalid image/secret.",
        ["Inspect pod describe events and previous container termination logs.", "Verify image digest and secret mounts in target namespace.", "Rollback to last known-good revision with human sign-off if needed."],
        0.87,
    ),
]


def run_diagnostic_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    ex = _upsert_execution_start(db, state["incident_id"], "diagnostic_intelligence", {
        "logs_supplied": state.get("logs_supplied", False),
        "category": state.get("category"),
    })
    combined = (state.get("normalized_text") or "").lower()
    logs_supplied = bool(state.get("logs_supplied"))
    raw_logs = state.get("raw_logs") or ""

    hypotheses: list[dict[str, Any]] = []
    steps: list[str] = []
    evidence: list[str] = []
    for keywords, cause, rationale, rec_steps, base_conf in DIAGNOSTIC_PATTERNS:
        matched_kw = [kw for kw in keywords if kw.lower() in combined]
        if matched_kw:
            conf = round(min(0.96, base_conf - (0.0 if logs_supplied else 0.14)), 3)
            hypotheses.append({
                "hypothesis": cause,
                "rationale": rationale,
                "confidence": conf,
                "matched_signals": matched_kw,
                "evidence_source": "supplied_logs" if logs_supplied else "incident_report_only",
            })
            for s in rec_steps:
                if s not in steps:
                    steps.append(s)
            evidence.append(f"matched_patterns:{','.join(matched_kw[:4])}")

    # Extract key error lines strictly from supplied logs (never invent log access!)
    if logs_supplied:
        err_lines = [
            line.strip()[:220]
            for line in raw_logs.splitlines()
            if any(tok in line.lower() for tok in ("error", "exception", "timeout", "500", "502", "503", "504", "401", "lock", "oom", "traceback"))
        ][:5]
        for i, line in enumerate(err_lines, start=1):
            clean_line, _ = sanitize_text(line)
            evidence.append(f"log_line_{i}:{clean_line[:120]}")
    else:
        evidence.append("honesty_note:no_raw_logs_supplied_analysis_limited_to_report_text")

    if not hypotheses:
        hypotheses.append({
            "hypothesis": f"Unconfirmed {state.get('category', 'operational')} issue requiring targeted log inspection.",
            "rationale": (
                "Supplied text did not match a high-confidence known error signature. "
                + ("Logs were reviewed, no standard pattern matched." if logs_supplied else "No raw logs were supplied; do not assume infrastructure access.")
            ),
            "confidence": 0.45 if logs_supplied else 0.35,
            "matched_signals": state.get("extracted_errors") or [],
            "evidence_source": "supplied_logs" if logs_supplied else "incident_report_only",
        })
        steps = [
            "Request structured application logs and correlation trace ID for the failing time window.",
            "Check recent deployments and dependency health dashboards for the affected component.",
            "Confirm reproduction steps before escalating remediation.",
        ]

    # Optionally enrich via Gemini live if explicitly enabled
    engine_mode = "deterministic_engine"
    if gemini_client.is_live_enabled:
        llm_res = gemini_client.generate_json(
            "You are a senior SRE diagnostic agent. Only reference evidence in the supplied input. Never claim access to live systems or logs not provided. Return JSON: {summary, recommended_steps: [str]}.",
            f"Incident: {state.get('title')}\nDescription: {state.get('description')}\nSupplied Logs: {raw_logs[:2000] if logs_supplied else 'NONE SUPPLIED'}",
        )
        if llm_res and llm_res.get("summary"):
            summary = llm_res["summary"]
            if isinstance(llm_res.get("recommended_steps"), list) and llm_res["recommended_steps"]:
                steps = [str(s) for s in llm_res["recommended_steps"][:5]]
            engine_mode = "live_gemini"
        else:
            summary = hypotheses[0]["hypothesis"] + " " + hypotheses[0]["rationale"]
    else:
        summary = hypotheses[0]["hypothesis"] + " " + hypotheses[0]["rationale"]

    if not logs_supplied:
        summary += " (Note: No raw logs were supplied; OpsNexa Era did not access external production infrastructure.)"

    conf = max(h["confidence"] for h in hypotheses)
    state["diagnosis_summary"] = summary
    state["root_cause_hypotheses"] = hypotheses
    state["recommended_steps"] = steps[:6]
    state["diagnostic_evidence"] = evidence
    state["diagnostic_confidence"] = conf

    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    if incident:
        incident.diagnosis_summary = summary
        incident.root_cause_hypotheses = hypotheses
        incident.recommended_steps = state["recommended_steps"]
        incident.evidence_refs = list(set((incident.evidence_refs or []) + evidence))
        db.flush()

    output = {
        "summary": summary,
        "hypotheses": hypotheses,
        "recommended_steps": state["recommended_steps"],
        "logs_supplied": logs_supplied,
        "evidence": evidence,
    }
    _finish_agent(db, state, ex, t0, "diagnosis", f"Root-Cause Hypothesis ({conf:.0%} conf.)", summary[:500], conf, evidence, output, engine_mode=engine_mode)
    return state


# ---------------------------------------------------------------------------
# Agent 4 — Knowledge Intelligence
# ---------------------------------------------------------------------------
def run_knowledge_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    ex = _upsert_execution_start(db, state["incident_id"], "knowledge_intelligence", {
        "application_name": state.get("application_name"),
        "error_signature": state.get("error_signature"),
    })
    query = f"{state.get('title', '')} {state.get('description', '')} {state.get('application_name', '')} {(state.get('raw_logs') or '')[:600]}"

    kb_rows = db.query(KnowledgeDocument).all()
    kb_dicts = [
        {
            "id": d.id,
            "ref_code": d.ref_code,
            "doc_type": d.doc_type,
            "title": d.title,
            "application_name": d.application_name,
            "content": d.content,
            "resolution": d.resolution,
            "tags": d.tags or [],
        }
        for d in kb_rows
    ]
    matches = rank_documents(query, kb_dicts, top_k=5, min_score=0.10)

    rb_rows = db.query(Runbook).all()
    rb_dicts = [
        {
            "id": r.id,
            "code": r.code,
            "title": r.title,
            "application_name": r.application_name,
            "content": f"{r.summary} {' '.join(r.error_patterns or [])}",
            "steps": r.steps or [],
            "tags": r.tags or [],
        }
        for r in rb_rows
    ]
    rb_matches = rank_documents(query, rb_dicts, top_k=3, min_score=0.12)

    top_score = max([m["similarity_score"] for m in matches + rb_matches], default=0.0)
    confidence = round(min(0.96, max(0.30, top_score * 1.15)), 3)

    state["historical_matches"] = [
        {
            "ref_code": m["ref_code"],
            "doc_type": m["doc_type"],
            "title": m["title"],
            "similarity_score": m["similarity_score"],
            "resolution": m["resolution"],
            "matched_terms": m["matched_terms"],
        }
        for m in matches
    ]
    state["matched_runbooks"] = [
        {
            "code": r["code"],
            "title": r["title"],
            "similarity_score": r["similarity_score"],
            "steps": r["steps"],
        }
        for r in rb_matches
    ]
    state["knowledge_confidence"] = confidence

    evidence = [f"kb:{m['ref_code']}({m['similarity_score']})" for m in matches[:4]]
    evidence += [f"runbook:{r['code']}({r['similarity_score']})" for r in rb_matches[:2]]

    _finish_agent(
        db, state, ex, t0, "knowledge",
        f"Retrieved {len(matches)} historical matches & {len(rb_matches)} runbooks",
        f"Top knowledge match score {top_score:.2f} via TF-IDF cosine similarity across knowledge base and runbooks.",
        confidence,
        evidence or ["kb:no_close_match"],
        {"historical_matches": state["historical_matches"], "matched_runbooks": state["matched_runbooks"]},
    )
    return state


# ---------------------------------------------------------------------------
# Agent 5 — Correlation Intelligence
# ---------------------------------------------------------------------------
def run_correlation_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    settings = get_settings()
    ex = _upsert_execution_start(db, state["incident_id"], "correlation_intelligence", {
        "error_signature": state.get("error_signature"),
        "application_id": state.get("application_id"),
    })
    current_inc = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    candidates = (
        db.query(Incident)
        .filter(
            Incident.id != state["incident_id"],
            Incident.created_at >= cutoff,
            Incident.status != "Closed",
        )
        .order_by(Incident.created_at.asc())
        .all()
    )

    cur_text = f"{state.get('title', '')} {state.get('description', '')} {state.get('error_signature', '')}"
    best_parent = None
    best_sim = 0.0
    related_keys: list[str] = []

    for cand in candidates:
        cand_text = f"{cand.title} {cand.description} {cand.error_signature or ''}"
        sim = text_similarity(cur_text, cand_text)
        same_sig = bool(state.get("error_signature") and cand.error_signature == state.get("error_signature"))
        same_app = bool(state.get("application_id") and cand.application_id == state.get("application_id"))
        if same_sig and same_app:
            sim = max(sim, 0.88)
        elif same_sig:
            sim = max(sim, 0.72)

        if sim >= settings.DUPLICATE_SIMILARITY_THRESHOLD:
            related_keys.append(cand.incident_key)
            # Always attach to the root parent of a matched cluster
            target = cand
            if cand.parent_incident_id:
                parent_row = db.query(Incident).filter(Incident.id == cand.parent_incident_id).first()
                if parent_row:
                    target = parent_row
            if sim > best_sim:
                best_sim = sim
                best_parent = target

    is_dup = best_parent is not None
    cluster_id = None
    cluster_key = None

    if is_dup and best_parent and current_inc:
        if best_parent.cluster_id:
            cluster = db.query(IncidentCluster).filter(IncidentCluster.id == best_parent.cluster_id).first()
        else:
            sig_hash = hashlib.sha256((state.get("error_signature") or best_parent.incident_key).encode()).hexdigest()[:6].upper()
            cluster_key = f"CLU-{sig_hash}"
            cluster = db.query(IncidentCluster).filter(IncidentCluster.cluster_key == cluster_key).first()
            if not cluster:
                cluster = IncidentCluster(
                    cluster_key=cluster_key,
                    title=f"Correlated Incident Group: {best_parent.title[:120]}",
                    error_signature=state.get("error_signature") or best_parent.error_signature or "CORRELATED",
                    shared_root_cause=(state.get("root_cause_hypotheses") or [{}])[0].get("hypothesis"),
                    parent_incident_id=best_parent.id,
                    member_count=1,
                    status="Active",
                )
                db.add(cluster)
                db.flush()
            best_parent.cluster_id = cluster.id

        if cluster:
            cluster_id = cluster.id
            cluster_key = cluster.cluster_key
            current_inc.is_duplicate = True
            current_inc.parent_incident_id = best_parent.id
            current_inc.cluster_id = cluster.id
            # Recalculate exact member count
            count = db.query(Incident).filter(Incident.cluster_id == cluster.id).count()
            cluster.member_count = count
            db.flush()

    state["is_duplicate"] = is_dup
    state["parent_incident_id"] = best_parent.id if best_parent else None
    state["parent_incident_key"] = best_parent.incident_key if best_parent else None
    state["cluster_id"] = cluster_id
    state["cluster_key"] = cluster_key
    state["correlation_similarity"] = round(best_sim, 3)
    state["related_incident_keys"] = related_keys[:10]

    confidence = round(best_sim if is_dup else 0.86, 3)
    summary = (
        f"Correlated as child of parent incident {best_parent.incident_key} in cluster {cluster_key} (similarity {best_sim:.2f}). Duplicate ticket will be suppressed."
        if is_dup and best_parent
        else "No active duplicate or matching incident cluster detected in the past 24 hours."
    )
    evidence = [f"parent:{best_parent.incident_key}", f"cluster:{cluster_key}", f"similarity:{best_sim:.2f}"] if (is_dup and best_parent) else ["correlation:unique_signal"]

    _finish_agent(db, state, ex, t0, "correlation", "Duplicate Cluster Detected" if is_dup else "Unique Incident Signal", summary, confidence, evidence, {
        "is_duplicate": is_dup,
        "parent_incident_key": state["parent_incident_key"],
        "cluster_key": cluster_key,
        "similarity": state["correlation_similarity"],
        "related_keys": state["related_incident_keys"],
    })
    return state


# ---------------------------------------------------------------------------
# Agent 6 — Priority Intelligence
# ---------------------------------------------------------------------------
def run_priority_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    ex = _upsert_execution_start(db, state["incident_id"], "priority_intelligence", {
        "application_name": state.get("application_name"),
        "environment": state.get("environment"),
        "is_duplicate": state.get("is_duplicate"),
    })
    app = db.query(Application).filter(Application.id == state["application_id"]).first() if state.get("application_id") else None
    text = (state.get("normalized_text") or "").lower()
    env = (state.get("environment") or "production").lower()
    http_codes = state.get("extracted_http_codes") or []

    score = 0
    rationale_parts = []
    if env == "production":
        score += 30
        rationale_parts.append("production environment (+30)")
    if app and app.business_criticality == "Critical":
        score += 30
        rationale_parts.append(f"{app.name} Critical tier (+30)")
    elif app and app.business_criticality == "High":
        score += 20
        rationale_parts.append(f"{app.name} High tier (+20)")
    else:
        score += 10

    if any(c in (500, 502, 503, 504) for c in http_codes) or any(k in text for k in ["outage", "down", "not loading", "cannot login", "all users", "cascading"]):
        score += 25
        rationale_parts.append("service availability/5xx impact (+25)")
    elif any(k in text for k in ["lag", "degraded", "timeout", "slow", "401", "state lock", "failed"]):
        score += 15
        rationale_parts.append("functional degradation (+15)")
    else:
        score += 5

    if state.get("is_duplicate"):
        # Check cluster storm size
        cluster = db.query(IncidentCluster).filter(IncidentCluster.id == state.get("cluster_id")).first() if state.get("cluster_id") else None
        if cluster and cluster.member_count >= 5:
            score += 15
            rationale_parts.append(f"active incident storm ({cluster.member_count} alerts, +15)")

    if score >= 80:
        severity, priority, sla_risk, escalate = "Critical", "P1", "Critical", True
    elif score >= 60:
        severity, priority, sla_risk, escalate = "High", "P2", "High", True
    elif score >= 35:
        severity, priority, sla_risk, escalate = "Medium", "P3", "Medium", False
    else:
        severity, priority, sla_risk, escalate = "Low", "P4", "Low", False

    policy = db.query(SLAPolicy).filter(SLAPolicy.priority == priority).first()
    sla_minutes = policy.resolution_minutes if policy else 240
    sla_due_at = datetime.now(timezone.utc) + timedelta(minutes=sla_minutes)

    state["severity"] = severity
    state["priority"] = priority
    state["sla_minutes"] = sla_minutes
    state["sla_risk"] = sla_risk
    state["escalation_recommended"] = escalate
    state["priority_rationale"] = f"Score {score}/100 -> {priority} ({severity}): " + ", ".join(rationale_parts)

    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    if incident:
        incident.severity = severity
        incident.priority = priority
        incident.sla_risk = sla_risk
        incident.sla_due_at = sla_due_at
        db.flush()

    _finish_agent(
        db, state, ex, t0, "priority",
        f"Assigned {priority} / {severity} (SLA {sla_minutes}m)",
        state["priority_rationale"],
        0.92,
        [f"policy:{priority}", f"score:{score}"],
        {
            "severity": severity,
            "priority": priority,
            "score": score,
            "sla_minutes": sla_minutes,
            "sla_risk": sla_risk,
            "escalation_recommended": escalate,
            "rationale": state["priority_rationale"],
        },
    )
    return state


# ---------------------------------------------------------------------------
# Agent 7 — Ownership Intelligence
# ---------------------------------------------------------------------------
def run_ownership_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    settings = get_settings()
    ex = _upsert_execution_start(db, state["incident_id"], "ownership_intelligence", {
        "application_slug": state.get("application_slug"),
        "component_id": state.get("component_id"),
    })
    app = db.query(Application).filter(Application.id == state["application_id"]).first() if state.get("application_id") else None
    comp = db.query(Component).filter(Component.id == state["component_id"]).first() if state.get("component_id") else None

    codeowners_evidence: list[dict[str, Any]] = []
    recent_commits: list[dict[str, Any]] = []
    repo_url = app.repository_url if app else None

    if app:
        co = github_adapter.get_codeowners(app.slug)
        commits = github_adapter.get_recent_commits(app.slug, comp.path_pattern if comp else "")
        recent_commits = commits[:3]
        for rule in co.get("rules", []):
            if comp and (comp.path_pattern.startswith(rule["pattern"].rstrip("*")) or rule["pattern"] == comp.path_pattern):
                codeowners_evidence.append({**rule, "source_mode": co["mode"], "is_simulated": co["is_simulated"]})

    # Inspect verified database OwnershipMapping
    mapping = None
    if comp:
        mapping = db.query(OwnershipMapping).filter(OwnershipMapping.component_id == comp.id).first()

    assigned_team: Team | None = None
    assigned_dev: Developer | None = None
    ownership_confidence = 0.0
    uncertain = False
    uncertainty_reason = None

    if mapping and mapping.is_verified and mapping.team_id:
        assigned_team = db.query(Team).filter(Team.id == mapping.team_id).first()
        ownership_confidence = mapping.confidence
        # Pick primary developer only if verified & available, else check backup
        if mapping.primary_developer_id:
            dev = db.query(Developer).filter(Developer.id == mapping.primary_developer_id).first()
            if dev and dev.is_available:
                assigned_dev = dev
        if not assigned_dev and mapping.backup_developer_id:
            bdev = db.query(Developer).filter(Developer.id == mapping.backup_developer_id).first()
            if bdev and bdev.is_available:
                assigned_dev = bdev
    else:
        # Scenario D safety rule: NEVER arbitrarily assign a developer when ownership evidence is incomplete!
        uncertain = True
        reasons = []
        if not comp:
            reasons.append("No component could be confidently matched to this incident.")
        if not mapping or not mapping.is_verified:
            reasons.append("Ownership metadata for this component is unverified or incomplete.")
        if not codeowners_evidence:
            reasons.append("No matching CODEOWNERS rule found in repository.")
        if mapping and not mapping.primary_developer_id:
            reasons.append("No primary or backup developer is listed in ownership mapping.")
        uncertainty_reason = " ".join(reasons) or "Insufficient ownership evidence."
        ownership_confidence = mapping.confidence if mapping else 0.30
        # Recommend parent application's resolver group if known (NEVER assign an arbitrary individual)
        if app and app.owner_team_id:
            assigned_team = db.query(Team).filter(Team.id == app.owner_team_id).first()

    if ownership_confidence < settings.AUTO_ASSIGN_OWNERSHIP_THRESHOLD:
        uncertain = True
        if not uncertainty_reason:
            uncertainty_reason = f"Ownership confidence ({ownership_confidence:.2f}) is below auto-assignment threshold ({settings.AUTO_ASSIGN_OWNERSHIP_THRESHOLD:.2f})."
        assigned_dev = None  # Never assign individual under low confidence

    state["repository_url"] = repo_url
    state["codeowners_evidence"] = codeowners_evidence
    state["recent_commits"] = recent_commits
    state["assigned_team_id"] = assigned_team.id if assigned_team else None
    state["assigned_team_name"] = assigned_team.name if assigned_team else None
    state["resolver_group"] = assigned_team.resolver_group if assigned_team else "General Operations Triage"
    state["assigned_developer_id"] = assigned_dev.id if assigned_dev else None
    state["assigned_developer_name"] = assigned_dev.full_name if assigned_dev else None
    state["ownership_confidence"] = round(ownership_confidence, 3)
    state["ownership_uncertain"] = uncertain
    state["ownership_uncertainty_reason"] = uncertainty_reason

    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    if incident:
        incident.assigned_team_id = state["assigned_team_id"]
        incident.assigned_developer_id = state["assigned_developer_id"]
        incident.ownership_confidence = state["ownership_confidence"]
        incident.ownership_uncertain = uncertain
        db.flush()

    summary = (
        f"Ownership UNCERTAIN ({ownership_confidence:.0%}). Escalated for human review; NO individual developer arbitrarily assigned. Recommended resolver group: {state['resolver_group']}. Reason: {uncertainty_reason}"
        if uncertain
        else f"Verified owner: {state['assigned_developer_name'] or 'Team Queue'} / resolver group '{state['resolver_group']}' ({ownership_confidence:.0%} confidence via {mapping.source if mapping else 'app_owner'})."
    )
    evidence = [f"resolver_group:{state['resolver_group']}"]
    if repo_url:
        evidence.append(f"repo:{repo_url}")
    if codeowners_evidence:
        evidence.append(f"codeowners:{codeowners_evidence[0]['raw'][:80]}")
    if uncertain:
        evidence.append("governance:no_arbitrary_developer_assignment")

    _finish_agent(db, state, ex, t0, "ownership", "Uncertain Ownership — Human Review Required" if uncertain else f"Mapped to {state['resolver_group']}", summary, ownership_confidence, evidence, {
        "repository_url": repo_url,
        "resolver_group": state["resolver_group"],
        "assigned_team_name": state["assigned_team_name"],
        "assigned_developer_name": state["assigned_developer_name"],
        "codeowners_evidence": codeowners_evidence,
        "recent_commits": recent_commits,
        "ownership_uncertain": uncertain,
        "uncertainty_reason": uncertainty_reason,
    })
    return state


# ---------------------------------------------------------------------------
# Agent 8 — Ticket Execution (Policy & Human Approval Gated)
# ---------------------------------------------------------------------------
def run_ticket_execution(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    settings = get_settings()
    ex = _upsert_execution_start(db, state["incident_id"], "ticket_execution", {
        "priority": state.get("priority"),
        "ownership_uncertain": state.get("ownership_uncertain"),
        "is_duplicate": state.get("is_duplicate"),
        "approval_override": state.get("approval_override", False),
    })
    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()

    # Gate 1: Duplicate incident — suppress duplicate ticket creation!
    if state.get("is_duplicate") and state.get("parent_incident_id"):
        parent_ticket = db.query(Ticket).filter(Ticket.incident_id == state["parent_incident_id"]).first()
        state["ticket_suppressed_duplicate"] = True
        state["ticket_id"] = parent_ticket.id if parent_ticket else None
        state["ticket_key"] = parent_ticket.ticket_key if parent_ticket else None
        state["ticket_provider"] = parent_ticket.provider if parent_ticket else None
        state["ticket_is_simulated"] = parent_ticket.is_simulated if parent_ticket else True
        if incident:
            incident.status = "Ticketed"
            db.flush()
        summary = f"Suppressed duplicate ticket creation; linked to parent incident {state.get('parent_incident_key')}" + (f" ticket {parent_ticket.ticket_key}." if parent_ticket else ".")
        _finish_agent(db, state, ex, t0, "ticket", "Duplicate Ticket Suppressed", summary, 0.96, [f"parent:{state.get('parent_incident_key')}"], {
            "suppressed_duplicate": True,
            "parent_incident_key": state.get("parent_incident_key"),
            "parent_ticket_key": state["ticket_key"],
        })
        return state

    # Gate 2: Policy & Human Approval Gate (uncertain ownership or low classification confidence)
    needs_approval = (
        state.get("ownership_uncertain", False)
        or (state.get("classification_confidence", 0.0) < settings.AUTO_TICKET_CONFIDENCE_THRESHOLD)
    )
    if needs_approval and not state.get("approval_override", False):
        reason = state.get("ownership_uncertainty_reason") or (
            f"Classification confidence {state.get('classification_confidence', 0):.0%} is below auto-ticketing threshold {settings.AUTO_TICKET_CONFIDENCE_THRESHOLD:.0%}."
        )
        state["awaiting_approval"] = True
        state["approval_reason"] = reason
        state["workflow_status"] = "Awaiting_Approval"
        if incident:
            incident.requires_human_approval = True
            incident.approval_status = "Pending"
            incident.approval_reason = reason
            incident.status = "Pending Approval"
            incident.workflow_status = "Awaiting_Approval"
            db.flush()
        _finish_agent(
            db, state, ex, t0, "approval",
            "Human Approval Gate Triggered",
            f"Auto-ticket creation paused pending human review. Reason: {reason}",
            state.get("ownership_confidence", 0.35),
            ["governance:human_approval_gate"],
            {"awaiting_approval": True, "reason": reason, "recommended_resolver_group": state.get("resolver_group")},
            status="Awaiting_Approval",
        )
        _record_event(db, state["incident_id"], "approval_required", "ticket_execution", reason)
        return state

    # Idempotency check: prevent duplicate ticket for same incident
    idemp_key = f"ticket:{state['incident_id']}"
    existing_ticket = db.query(Ticket).filter(Ticket.idempotency_key == idemp_key).first()
    if existing_ticket:
        state["ticket_id"] = existing_ticket.id
        state["ticket_key"] = existing_ticket.ticket_key
        state["ticket_provider"] = existing_ticket.provider
        state["ticket_is_simulated"] = existing_ticket.is_simulated
        _finish_agent(db, state, ex, t0, "ticket", f"Existing Ticket Reused ({existing_ticket.ticket_key})", "Idempotency prevented duplicate ticket creation.", 0.99, [f"ticket:{existing_ticket.ticket_key}"], {"ticket_key": existing_ticket.ticket_key, "reused": True})
        return state

    # Create ticket via Jira adapter (live or explicit demo_mode)
    dev_email = None
    if state.get("assigned_developer_id"):
        dev = db.query(Developer).filter(Developer.id == state["assigned_developer_id"]).first()
        dev_email = dev.email if dev else None

    description = (
        f"Incident: {state.get('incident_key')}\n"
        f"Application: {state.get('application_name')} | Component: {state.get('component_name')}\n"
        f"Category: {state.get('category')} | Priority: {state.get('priority')} ({state.get('severity')})\n\n"
        f"Diagnosis:\n{state.get('diagnosis_summary')}\n\n"
        f"Recommended Steps:\n" + "\n".join(f"- {s}" for s in (state.get("recommended_steps") or [])) + "\n\n"
        f"Resolver Group: {state.get('resolver_group')}"
    )
    adapter_res = jira_adapter.create_ticket(
        title=f"[{state.get('priority')}] {state.get('title')}",
        description=description,
        priority=state.get("priority", "P3"),
        resolver_group=state.get("resolver_group") or "General Operations Triage",
        assignee_email=dev_email,
        labels=[state.get("application_slug") or "unclassified", state.get("priority", "P3").lower()],
        idempotency_key=idemp_key,
    )
    seq = db.query(Ticket).count() + 1
    ticket_key = adapter_res.get("external_id") or f"OPS-{1000 + seq}"
    sla_due_at = incident.sla_due_at if incident else datetime.now(timezone.utc) + timedelta(minutes=state.get("sla_minutes", 240))

    ticket = Ticket(
        ticket_key=ticket_key,
        external_id=adapter_res.get("external_id"),
        provider=adapter_res["provider"],
        is_simulated=adapter_res["is_simulated"],
        idempotency_key=idemp_key,
        incident_id=state["incident_id"],
        title=f"[{state.get('priority')}] {state.get('title')}",
        description=description,
        diagnostic_evidence={
            "error_signature": state.get("error_signature"),
            "root_cause_hypotheses": state.get("root_cause_hypotheses", []),
            "historical_matches": [m["ref_code"] for m in (state.get("historical_matches") or [])],
            "codeowners": [c["raw"] for c in (state.get("codeowners_evidence") or [])],
            "evidence_refs": state.get("diagnostic_evidence", []),
        },
        priority=state.get("priority", "P3"),
        status="Open",
        resolver_group=state.get("resolver_group"),
        assigned_team_id=state.get("assigned_team_id"),
        assigned_developer_id=state.get("assigned_developer_id"),
        sla_due_at=sla_due_at,
    )
    db.add(ticket)
    db.flush()
    db.add(TicketAssignment(
        ticket_id=ticket.id,
        team_id=state.get("assigned_team_id"),
        developer_id=state.get("assigned_developer_id"),
        assigned_by="ticket_execution",
        reason="Automated routing based on verified ownership evidence" if not state.get("ownership_uncertain") else "Human-approved resolver group assignment",
        confidence=state.get("ownership_confidence"),
    ))

    if incident:
        incident.status = "Ticketed"
        db.flush()

    notification_adapter.send(
        channel=f"#ops-{state.get('application_slug') or 'triage'}",
        title=f"Ticket Created: {ticket_key} ({state.get('priority')})",
        message=f"{state.get('title')} -> {state.get('resolver_group')} ({state.get('assigned_developer_name') or 'Team Queue'})",
        severity=state.get("severity", "Medium"),
        metadata={"ticket_key": ticket_key, "incident_key": state.get("incident_key"), "is_simulated": adapter_res["is_simulated"]},
    )

    state["ticket_id"] = ticket.id
    state["ticket_key"] = ticket_key
    state["ticket_provider"] = adapter_res["provider"]
    state["ticket_is_simulated"] = adapter_res["is_simulated"]
    state["ticket_suppressed_duplicate"] = False

    label = "SIMULATED demo_jira" if adapter_res["is_simulated"] else "LIVE Jira"
    _finish_agent(
        db, state, ex, t0, "ticket",
        f"Created Ticket {ticket_key} ({label})",
        f"Assigned to resolver group '{state.get('resolver_group')}' and developer '{state.get('assigned_developer_name') or 'Unassigned (Team Queue)'}'.",
        0.95,
        [f"ticket:{ticket_key}", f"provider:{adapter_res['provider']}"],
        {
            "ticket_id": ticket.id,
            "ticket_key": ticket_key,
            "provider": adapter_res["provider"],
            "is_simulated": adapter_res["is_simulated"],
            "resolver_group": state.get("resolver_group"),
            "assigned_developer": state.get("assigned_developer_name"),
        },
    )
    _record_event(db, state["incident_id"], "ticket_created", "ticket_execution", f"Created {ticket_key} via {adapter_res['provider']}")
    return state


# ---------------------------------------------------------------------------
# Agent 9 — Follow-up Intelligence
# ---------------------------------------------------------------------------
def run_followup_intelligence(db: Session, state: IncidentWorkflowState) -> IncidentWorkflowState:
    t0 = time.monotonic()
    ex = _upsert_execution_start(db, state["incident_id"], "followup_intelligence", {
        "ticket_key": state.get("ticket_key"),
        "priority": state.get("priority"),
        "sla_minutes": state.get("sla_minutes"),
    })
    priority = state.get("priority", "P3")
    next_check = {"P1": 15, "P2": 30, "P3": 120, "P4": 360}.get(priority, 120)
    recs = [
        f"Check ticket {state.get('ticket_key') or 'queue'} acknowledgement within {next_check} minutes.",
        "Collect post-resolution feedback and link verified fix to Knowledge Base.",
    ]
    if state.get("escalation_recommended"):
        recs.insert(0, f"Auto-escalation armed: notify on-call lead if {priority} incident remains unacknowledged after {next_check}m.")
    if state.get("is_duplicate"):
        recs.append(f"Keep synchronized with parent incident {state.get('parent_incident_key')}; close when parent resolves.")

    state["followup_status"] = "Monitoring Active"
    state["followup_recommendations"] = recs
    state["next_check_minutes"] = next_check
    state["workflow_status"] = "Completed"

    incident = db.query(Incident).filter(Incident.id == state["incident_id"]).first()
    if incident:
        incident.workflow_status = "Completed"
        started = state.get("triage_started_at_ts")
        if started:
            incident.triage_time_seconds = round(max(0.05, time.monotonic() - started), 2)
        db.flush()

    _finish_agent(
        db, state, ex, t0, "followup",
        f"SLA Monitoring Active ({priority}, check every {next_check}m)",
        "; ".join(recs),
        0.94,
        [f"sla_check:{next_check}m", f"ticket:{state.get('ticket_key') or 'none'}"],
        {
            "followup_status": "Monitoring Active",
            "next_check_minutes": next_check,
            "recommendations": recs,
            "escalation_armed": bool(state.get("escalation_recommended")),
        },
    )
    _record_event(db, state["incident_id"], "workflow_completed", "followup_intelligence", f"Investigation workflow completed. Monitoring active ({next_check}m cadence).")
    return state
