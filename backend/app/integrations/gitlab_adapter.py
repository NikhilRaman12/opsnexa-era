"""Real Open-Source GitLab Issues adapter (public REST API v4 + verified snapshot).

Enables OpsNexa Era to ingest authentic, real-world production bugs from public
open-source GitLab repositories (gitlab-org/gitlab-runner, gitlab-org/gitaly,
gitlab-org/gitlab-pages, fdroid/fdroidserver, gitlab-org/cli) as incidents and
external tickets processed by the 9-agent LangChain + LangGraph pipeline.

Honest mode distinction:
- `live_gitlab_api`: Freshly fetched from https://gitlab.com/api/v4
- `cached_oss_snapshot`: Loaded from the verified local snapshot JSON
  (`app/data/gitlab_oss_issues_snapshot.json`) fetched from gitlab.com/api/v4.
Never fabricates issues and never claims a snapshot call was live.
"""

import json
import os
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.sanitization import sanitize_text
from app.db.models import Application, Incident, IncidentEvent, Ticket
from app.integrations.irys_adapter import irys_adapter
from app.services.incidents import create_incident_record

logger = get_logger(__name__)

SNAPSHOT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "gitlab_oss_issues_snapshot.json",
)

DEFAULT_OSS_SOURCES: list[tuple[str, str, int, str]] = [
    ("gitlab-org/gitlab-runner", "bug::availability", 3, "Cloud Deployment Manager"),
    ("gitlab-org/gitaly", "bug::functional", 3, "API Gateway"),
    ("gitlab-org/gitlab-pages", "type::bug", 2, "Customer Portal"),
    ("fdroid/fdroidserver", "", 2, "Data Pipeline Monitor"),
    ("gitlab-org/cli", "type::bug", 2, "Yield Analytics"),
]


class GitLabIssuesAdapter:
    """Fetches real open-source GitLab issues and ingests them as OpsNexa incidents."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _headers(self) -> dict[str, str]:
        headers = {"User-Agent": "OpsNexa-Era/1.0", "Accept": "application/json"}
        if self.settings.GITLAB_TOKEN:
            headers["PRIVATE-TOKEN"] = self.settings.GITLAB_TOKEN
        return headers

    def load_snapshot(self) -> dict[str, Any]:
        if not os.path.exists(SNAPSHOT_PATH):
            return {"mode": "cached_oss_snapshot", "source": "missing", "fetched_at": None, "count": 0, "issues": []}
        with open(SNAPSHOT_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "mode": "cached_oss_snapshot",
            "is_live": False,
            "source": data.get("source", "https://gitlab.com/api/v4"),
            "fetched_at": data.get("fetched_at"),
            "count": len(data.get("issues", [])),
            "issues": data.get("issues", []),
            "note": "Verified real open-source GitLab issues loaded from timestamped local snapshot.",
        }

    def fetch_live_project_issues(
        self,
        project_path: str,
        label: str = "",
        limit: int = 3,
        suggested_app: Optional[str] = None,
        timeout: float = 10.0,
    ) -> list[dict[str, Any]]:
        enc = urllib.parse.quote(project_path, safe="")
        base = self.settings.GITLAB_API_URL.rstrip("/")
        params: dict[str, Any] = {
            "state": "opened",
            "per_page": max(1, min(limit, 20)),
            "order_by": "updated_at",
            "sort": "desc",
        }
        if label:
            params["labels"] = label
        url = f"{base}/projects/{enc}/issues"
        now = datetime.now(timezone.utc).isoformat()
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(url, params=params, headers=self._headers())
            resp.raise_for_status()
            rows = resp.json()
        issues: list[dict[str, Any]] = []
        for it in rows:
            issues.append({
                "gitlab_id": it.get("id"),
                "iid": it.get("iid"),
                "project": project_path,
                "project_short": project_path.split("/")[-1].upper().replace("-", ""),
                "title": (it.get("title") or "").strip(),
                "description": ((it.get("description") or "").strip())[:2000],
                "state": it.get("state", "opened"),
                "labels": it.get("labels", []),
                "web_url": it.get("web_url"),
                "author_username": (it.get("author") or {}).get("username", "oss-reporter"),
                "created_at": it.get("created_at"),
                "updated_at": it.get("updated_at"),
                "suggested_app": suggested_app or "Cloud Deployment Manager",
                "is_real_oss": True,
                "fetched_at": now,
            })
        return issues

    def list_issues(
        self,
        prefer_live: bool = False,
        project_path: Optional[str] = None,
        limit: int = 12,
    ) -> dict[str, Any]:
        """Return real GitLab OSS issues (live API when requested & reachable, else verified snapshot)."""
        if prefer_live:
            fetched: list[dict[str, Any]] = []
            sources = (
                [(project_path, "", min(limit, 10), "Cloud Deployment Manager")]
                if project_path
                else DEFAULT_OSS_SOURCES
            )
            errors: list[str] = []
            for proj, lbl, per_proj, mapped_app in sources:
                try:
                    fetched.extend(self.fetch_live_project_issues(proj, label=lbl, limit=per_proj, suggested_app=mapped_app))
                except Exception as exc:
                    errors.append(f"{proj}: {exc}")
                    logger.warning(f"GitLab live fetch failed for {proj}: {exc}")
            if fetched:
                return {
                    "mode": "live_gitlab_api",
                    "is_live": True,
                    "source": self.settings.GITLAB_API_URL,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "count": len(fetched[:limit]),
                    "issues": fetched[:limit],
                    "partial_errors": errors,
                    "note": "Freshly fetched from public GitLab REST API v4.",
                }
            # Honest fallback with reason
            snap = self.load_snapshot()
            snap["fallback_reason"] = "; ".join(errors) if errors else "No live issues returned"
            snap["issues"] = snap["issues"][:limit]
            snap["count"] = len(snap["issues"])
            return snap

        snap = self.load_snapshot()
        if project_path:
            snap["issues"] = [i for i in snap["issues"] if i.get("project") == project_path]
        snap["issues"] = snap["issues"][:limit]
        snap["count"] = len(snap["issues"])
        return snap

    def ingest_issue(
        self,
        db: Session,
        issue: dict[str, Any],
        actor_email: str = "gitlab-oss-sync",
        run_workflow: bool = True,
    ) -> dict[str, Any]:
        """Ingest one real GitLab OSS issue idempotently as an OpsNexa incident & run 9-agent triage."""
        project = str(issue["project"])
        iid = int(issue["iid"])
        idemp_key = f"gitlab-oss:{project}:{iid}"

        existing = db.query(Incident).filter(Incident.idempotency_key == idemp_key).first()
        if existing:
            return {
                "already_existed": True,
                "incident_id": existing.id,
                "incident_key": existing.incident_key,
                "gitlab_ref": f"{project}#{iid}",
                "web_url": issue.get("web_url"),
                "status": existing.status,
                "workflow_status": existing.workflow_status,
                "priority": existing.priority,
                "resolver_group": existing.assigned_team.resolver_group if existing.assigned_team else None,
                "ticket_key": existing.tickets[0].ticket_key if existing.tickets else None,
            }

        suggested_app_name = issue.get("suggested_app")
        app_row = (
            db.query(Application).filter(Application.name == suggested_app_name).first()
            if suggested_app_name
            else None
        )

        # Sanitize public issue body before storing / passing to agents or Blackboard
        raw_desc = (issue.get("description") or issue.get("title") or "").strip()
        clean_desc, redactions = sanitize_text(raw_desc)
        labels = issue.get("labels") or []
        labels_str = ", ".join(labels[:8]) if labels else "none"
        web_url = issue.get("web_url") or f"https://gitlab.com/{project}/-/issues/{iid}"

        description = (
            f"[Real Open-Source GitLab Issue: {project}#{iid}]\n"
            f"Source URL: {web_url}\n"
            f"Labels: {labels_str}\n"
            f"Upstream State: {issue.get('state', 'opened')} | Reported by: @{issue.get('author_username', 'oss-reporter')}\n\n"
            f"{clean_desc[:1800]}"
        )
        # Explicit honest context block (no fabricated internal server logs!)
        context_block = (
            f"SOURCE=gitlab_oss_public_api\n"
            f"PROJECT={project}\n"
            f"ISSUE_IID={iid}\n"
            f"ISSUE_URL={web_url}\n"
            f"LABELS={labels_str}\n"
            f"UPDATED_AT={issue.get('updated_at', '')}\n"
            f"NOTE=Public GitLab issue report ingested as realistic ticket. No private runtime logs attached."
        )

        inc = create_incident_record(
            db=db,
            title=f"[{project.split('/')[-1]}#{iid}] {issue['title']}"[:245],
            description=description,
            raw_logs=context_block,
            source="gitlab_oss",
            environment="production",
            reporter_email=actor_email,
            application_id=app_row.id if app_row else None,
            scenario_tag="gitlab_oss",
            idempotency_key=idemp_key,
            is_synthetic=False,
        )

        # Store structured GitLab ticket provenance on the event & IRYS Blackboard
        gitlab_ref = f"GITLAB-{issue.get('project_short', 'OSS')}-{iid}"
        db.add(IncidentEvent(
            incident_id=inc.id,
            event_type="gitlab_issue_linked",
            actor="gitlab_adapter",
            summary=f"Linked real open-source GitLab ticket {project}#{iid} ({gitlab_ref}).",
            payload={
                "gitlab_ref": gitlab_ref,
                "project": project,
                "iid": iid,
                "web_url": web_url,
                "labels": labels,
                "is_real_oss": True,
                "redaction_rules_applied": redactions,
            },
        ))
        irys_adapter.append_entry(
            db=db,
            incident_id=inc.id,
            entry_type="external_ticket_source",
            source_agent="gitlab_adapter",
            payload={
                "gitlab_ref": gitlab_ref,
                "project": project,
                "iid": iid,
                "web_url": web_url,
                "labels": labels[:10],
                "is_real_oss": True,
                "sanitization_rules": redactions,
            },
            evidence_refs=[web_url],
        )
        db.commit()

        wf = None
        if run_workflow:
            from app.agents.orchestrator import run_incident_workflow

            wf = run_incident_workflow(db, inc)
        db.refresh(inc)

        # Link upstream GitLab reference onto any created local ticket for traceability
        ticket = db.query(Ticket).filter(Ticket.incident_id == inc.id).first()
        if ticket and not (ticket.external_id or "").startswith("GITLAB-"):
            hist = list(ticket.escalation_history or [])
            hist.append({
                "at": datetime.now(timezone.utc).isoformat(),
                "level": ticket.escalation_level,
                "by": "gitlab_adapter",
                "comment": f"Upstream OSS GitLab issue linked: {project}#{iid} ({web_url})",
            })
            ticket.escalation_history = hist
            db.commit()

        return {
            "already_existed": False,
            "incident_id": inc.id,
            "incident_key": inc.incident_key,
            "gitlab_ref": f"{project}#{iid}",
            "web_url": web_url,
            "application_name": inc.application.name if inc.application else "Unclassified",
            "priority": inc.priority,
            "resolver_group": inc.assigned_team.resolver_group if inc.assigned_team else None,
            "workflow_status": wf.get("workflow_status") if wf else inc.workflow_status,
            "ticket_key": wf.get("ticket_key") if wf else (ticket.ticket_key if ticket else None),
            "completed_agents": len(wf.get("completed_agents", [])) if wf else 0,
            "is_real_oss": True,
        }

    def ingest_batch(
        self,
        db: Session,
        limit: int = 6,
        prefer_live: bool = False,
        selected_refs: Optional[list[str]] = None,
        actor_email: str = "gitlab-oss-sync",
    ) -> dict[str, Any]:
        listing = self.list_issues(prefer_live=prefer_live, limit=max(limit, 12))
        candidates = listing["issues"]
        if selected_refs:
            wanted = set(selected_refs)
            candidates = [i for i in candidates if f"{i['project']}#{i['iid']}" in wanted]
        candidates = candidates[:limit]

        results = [self.ingest_issue(db, iss, actor_email=actor_email, run_workflow=True) for iss in candidates]
        newly_ingested = sum(1 for r in results if not r["already_existed"])
        return {
            "source_mode": listing["mode"],
            "is_live": listing.get("is_live", False),
            "total_processed": len(results),
            "newly_ingested": newly_ingested,
            "already_existed": len(results) - newly_ingested,
            "results": results,
        }


gitlab_adapter = GitLabIssuesAdapter()
