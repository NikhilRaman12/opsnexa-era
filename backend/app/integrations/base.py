"""Provider-independent integration interfaces for OpsNexa Era."""

from abc import ABC, abstractmethod
from typing import Any, Optional


class SourceControlProvider(ABC):
    @abstractmethod
    def get_mode(self) -> str: ...

    @abstractmethod
    def get_repository_metadata(self, repo_slug: str) -> dict[str, Any]: ...

    @abstractmethod
    def get_codeowners(self, repo_slug: str) -> dict[str, Any]: ...

    @abstractmethod
    def get_recent_commits(self, repo_slug: str, path_prefix: str = "") -> list[dict[str, Any]]: ...


class TicketingProvider(ABC):
    @abstractmethod
    def get_mode(self) -> str: ...

    @abstractmethod
    def create_ticket(
        self,
        title: str,
        description: str,
        priority: str,
        resolver_group: str,
        assignee_email: Optional[str],
        labels: list[str],
        idempotency_key: str,
    ) -> dict[str, Any]: ...

    @abstractmethod
    def get_ticket(self, external_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def update_ticket_status(self, external_id: str, status: str, comment: str = "") -> dict[str, Any]: ...

    @abstractmethod
    def add_evidence_comment(self, external_id: str, evidence: dict[str, Any]) -> dict[str, Any]: ...


class NotificationProvider(ABC):
    @abstractmethod
    def send(self, channel: str, title: str, message: str, severity: str, metadata: dict[str, Any]) -> dict[str, Any]: ...
