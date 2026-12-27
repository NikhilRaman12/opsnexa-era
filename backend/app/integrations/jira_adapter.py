"""Jira Service Management integration adapter with live REST v3 support & explicit demo_mode."""

from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.integrations.base import TicketingProvider

logger = get_logger(__name__)

PRIORITY_TO_JIRA = {"P1": "Highest", "P2": "High", "P3": "Medium", "P4": "Low"}


class JiraServiceManagementAdapter(TicketingProvider):
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live(self) -> bool:
        return bool(
            self.settings.JIRA_BASE_URL
            and self.settings.JIRA_EMAIL
            and self.settings.JIRA_API_TOKEN
        )

    def get_mode(self) -> str:
        return "live" if self.is_live else "demo_mode"

    def _auth(self) -> tuple[str, str]:
        return (self.settings.JIRA_EMAIL, self.settings.JIRA_API_TOKEN)

    def create_ticket(
        self,
        title: str,
        description: str,
        priority: str,
        resolver_group: str,
        assignee_email: Optional[str],
        labels: list[str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        live_attempted = False
        fallback_reason: Optional[str] = None
        if self.is_live:
            live_attempted = True
            url = f"{self.settings.JIRA_BASE_URL.rstrip('/')}/rest/api/3/issue"
            body = {
                "fields": {
                    "project": {"key": self.settings.JIRA_PROJECT_KEY},
                    "summary": title[:240],
                    "description": {
                        "type": "doc",
                        "version": 1,
                        "content": [
                            {"type": "paragraph", "content": [{"type": "text", "text": description[:4000]}]}
                        ],
                    },
                    "issuetype": {"name": "Incident"},
                    "priority": {"name": PRIORITY_TO_JIRA.get(priority, "Medium")},
                    "labels": list(set(labels + [f"idemp-{idempotency_key[:40]}", "opsnexa-era"])),
                }
            }
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.post(url, auth=self._auth(), json=body)
                    if resp.status_code in (200, 201):
                        data = resp.json()
                        return {
                            "provider": "live_jira",
                            "is_simulated": False,
                            "live_attempted": True,
                            "external_id": data.get("key"),
                            "self_url": data.get("self"),
                            "status": "Open",
                            "resolver_group": resolver_group,
                        }
                    fallback_reason = f"Live Jira returned HTTP {resp.status_code}"
                    logger.warning(f"Jira create_ticket returned {resp.status_code}: {resp.text[:300]}")
            except Exception as exc:
                fallback_reason = f"Live Jira request failed: {exc}"
                logger.warning(f"Jira live create_ticket failed: {exc}")

        # Explicit demo_mode fallback (never masquerades as live Jira)
        import hashlib
        digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:8].upper()
        return {
            "provider": "demo_jira",
            "is_simulated": True,
            "live_attempted": live_attempted,
            "fallback_reason": fallback_reason,
            "external_id": f"{self.settings.JIRA_PROJECT_KEY}-DEMO-{digest}",
            "self_url": None,
            "status": "Open",
            "resolver_group": resolver_group,
            "note": (
                f"Fallback simulated ticket ({fallback_reason})."
                if fallback_reason
                else "Simulated local ticket created in demo_mode (Jira credentials not configured)."
            ),
        }

    def get_ticket(self, external_id: str) -> dict[str, Any]:
        if self.is_live and not external_id.startswith(f"{self.settings.JIRA_PROJECT_KEY}-DEMO-"):
            url = f"{self.settings.JIRA_BASE_URL.rstrip('/')}/rest/api/3/issue/{external_id}"
            try:
                with httpx.Client(timeout=8.0) as client:
                    resp = client.get(url, auth=self._auth())
                    if resp.status_code == 200:
                        data = resp.json()
                        fields = data.get("fields", {})
                        return {
                            "provider": "live_jira",
                            "is_simulated": False,
                            "found": True,
                            "external_id": data.get("key", external_id),
                            "self_url": data.get("self"),
                            "title": fields.get("summary"),
                            "status": (fields.get("status") or {}).get("name"),
                            "priority": (fields.get("priority") or {}).get("name"),
                            "labels": fields.get("labels", []),
                        }
                    if resp.status_code == 404:
                        return {"provider": "live_jira", "is_simulated": False, "found": False, "external_id": external_id}
                    logger.warning(f"Jira get_ticket returned {resp.status_code}: {resp.text[:200]}")
            except Exception as exc:
                logger.warning(f"Jira live get_ticket failed: {exc}")

        return {
            "provider": "demo_jira",
            "is_simulated": True,
            "found": external_id.startswith(f"{self.settings.JIRA_PROJECT_KEY}-DEMO-"),
            "external_id": external_id,
            "note": "Demo-mode lookup; full ticket metadata is stored in the local OpsNexa database.",
        }

    def update_ticket_status(self, external_id: str, status: str, comment: str = "") -> dict[str, Any]:
        if self.is_live and not external_id.startswith(f"{self.settings.JIRA_PROJECT_KEY}-DEMO-"):
            url = f"{self.settings.JIRA_BASE_URL.rstrip('/')}/rest/api/3/issue/{external_id}/comment"
            try:
                with httpx.Client(timeout=8.0) as client:
                    client.post(url, auth=self._auth(), json={
                        "body": {
                            "type": "doc",
                            "version": 1,
                            "content": [{"type": "paragraph", "content": [{"type": "text", "text": f"Status -> {status}. {comment}"}]}],
                        }
                    })
                    return {"provider": "live_jira", "is_simulated": False, "external_id": external_id, "status": status}
            except Exception as exc:
                logger.warning(f"Jira status update failed: {exc}")

        return {"provider": "demo_jira", "is_simulated": True, "external_id": external_id, "status": status}

    def add_evidence_comment(self, external_id: str, evidence: dict[str, Any]) -> dict[str, Any]:
        if self.is_live and not external_id.startswith(f"{self.settings.JIRA_PROJECT_KEY}-DEMO-"):
            url = f"{self.settings.JIRA_BASE_URL.rstrip('/')}/rest/api/3/issue/{external_id}/comment"
            try:
                with httpx.Client(timeout=8.0) as client:
                    resp = client.post(url, auth=self._auth(), json={
                        "body": {
                            "type": "doc",
                            "version": 1,
                            "content": [{"type": "paragraph", "content": [{"type": "text", "text": str(evidence)[:3000]}]}],
                        }
                    })
                    return {"provider": "live_jira", "is_simulated": False, "ok": resp.status_code in (200, 201)}
            except Exception as exc:
                logger.warning(f"Jira evidence comment failed: {exc}")
        return {"provider": "demo_jira", "is_simulated": True, "ok": True}


jira_adapter = JiraServiceManagementAdapter()
