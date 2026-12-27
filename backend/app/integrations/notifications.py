"""Notification adapter supporting optional webhook delivery and demo audit logging."""

from typing import Any
import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.integrations.base import NotificationProvider

logger = get_logger(__name__)


class WebhookNotificationAdapter(NotificationProvider):
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live(self) -> bool:
        return bool(self.settings.NOTIFICATION_WEBHOOK_URL)

    def send(self, channel: str, title: str, message: str, severity: str, metadata: dict[str, Any]) -> dict[str, Any]:
        if self.is_live:
            try:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(
                        self.settings.NOTIFICATION_WEBHOOK_URL,
                        json={"channel": channel, "title": title, "message": message, "severity": severity, "metadata": metadata},
                    )
                    return {"mode": "live_webhook", "is_simulated": False, "status_code": resp.status_code, "delivered": resp.status_code < 300}
            except Exception as exc:
                logger.warning(f"Notification webhook delivery failed: {exc}")
        logger.info(f"[DEMO NOTIFICATION] {channel} | {severity} | {title}: {message}")
        return {"mode": "demo_mode", "is_simulated": True, "delivered": True, "channel": channel}


notification_adapter = WebhookNotificationAdapter()
