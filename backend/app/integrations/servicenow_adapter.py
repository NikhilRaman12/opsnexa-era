"""ServiceNow ITSM adapter interface.

Per specification: Compatible provider interface ONLY. Does NOT claim a live
integration until configured and verified against an actual ServiceNow instance.
"""

from typing import Any, Optional
from app.integrations.base import TicketingProvider


class ServiceNowAdapter(TicketingProvider):
    def get_mode(self) -> str:
        return "not_configured_untested"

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
        return {
            "provider": "servicenow",
            "is_simulated": True,
            "external_id": None,
            "status": "not_configured_untested",
            "note": "ServiceNow provider interface is defined, but not connected or tested against a live instance.",
        }

    def get_ticket(self, external_id: str) -> dict[str, Any]:
        return {
            "provider": "servicenow",
            "is_simulated": True,
            "external_id": external_id,
            "found": False,
            "status": "not_configured_untested",
            "note": "ServiceNow provider interface is defined, but not connected or tested against a live instance.",
        }

    def update_ticket_status(self, external_id: str, status: str, comment: str = "") -> dict[str, Any]:
        return {"provider": "servicenow", "is_simulated": True, "status": "not_configured_untested"}

    def add_evidence_comment(self, external_id: str, evidence: dict[str, Any]) -> dict[str, Any]:
        return {"provider": "servicenow", "is_simulated": True, "ok": False, "status": "not_configured_untested"}


servicenow_adapter = ServiceNowAdapter()
