"""LangChain `@tool` interfaces for OpsNexa Era agents & MCP-compatible adapters.

Every tool delegates to verified local database queries or provider adapters,
maintaining honest mode attribution (`demo_mode`, `local_blackboard_verifiable`,
`not_configured_untested`) and never claiming unconfigured external access.
"""

from typing import Any

from langchain_core.tools import tool

from app.core.sanitization import sanitize_text
from app.db.models import KnowledgeDocument
from app.db.session import SessionLocal
from app.integrations.github_adapter import github_adapter
from app.integrations.gitlab_adapter import gitlab_adapter
from app.integrations.irys_adapter import irys_adapter
from app.integrations.jira_adapter import jira_adapter
from app.integrations.servicenow_adapter import servicenow_adapter
from app.services.search import rank_documents


@tool
def search_knowledge_base(query: str, top_k: int = 5) -> dict[str, Any]:
    """Search historical incidents, known errors, and runbooks using TF-IDF cosine similarity."""
    db = SessionLocal()
    try:
        docs = db.query(KnowledgeDocument).all()
        items = [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "ref_code": d.ref_code,
                "title": d.title,
                "application_name": d.application_name,
                "content": d.content,
                "resolution": d.resolution,
                "tags": d.tags or [],
            }
            for d in docs
        ]
        results = rank_documents(query, items, top_k=top_k, min_score=0.05)
        return {"query": query, "method": "tfidf_cosine_similarity", "total_matches": len(results), "results": results}
    finally:
        db.close()


@tool
def inspect_repo_codeowners(repo_slug: str) -> dict[str, Any]:
    """Retrieve repository metadata, CODEOWNERS rules, and recent commits from GitHub (or demo_mode store)."""
    return {
        "metadata": github_adapter.get_repository_metadata(repo_slug),
        "codeowners": github_adapter.get_codeowners(repo_slug),
        "recent_commits": github_adapter.get_recent_commits(repo_slug),
    }


@tool
def check_ticket_status(external_id: str, provider: str = "jira") -> dict[str, Any]:
    """Retrieve ticket status/metadata from the configured ticketing adapter (Jira or ServiceNow)."""
    if provider.lower() == "servicenow":
        return servicenow_adapter.get_ticket(external_id)
    return jira_adapter.get_ticket(external_id)


@tool
def verify_irys_blackboard(incident_id: str) -> dict[str, Any]:
    """Cryptographically verify the SHA-256 hash chain for an incident's IRYS Blackboard and checkpoints."""
    db = SessionLocal()
    try:
        return irys_adapter.verify_incident_chain(db, incident_id)
    finally:
        db.close()


@tool
def sanitize_sensitive_text(text: str) -> dict[str, Any]:
    """Redact credentials, API keys, tokens, emails, and PII before persisting to shared state or external chains."""
    cleaned, rules = sanitize_text(text)
    return {"sanitized_text": cleaned, "redaction_rules_applied": rules}


@tool
def fetch_gitlab_oss_issues(project_path: str = "", limit: int = 5, prefer_live: bool = False) -> dict[str, Any]:
    """Fetch real open-source GitLab issues from gitlab.com API v4 or the verified local snapshot."""
    return gitlab_adapter.list_issues(
        prefer_live=prefer_live,
        project_path=project_path or None,
        limit=max(1, min(limit, 12)),
    )


OPS_TOOLS = [
    search_knowledge_base,
    inspect_repo_codeowners,
    check_ticket_status,
    verify_irys_blackboard,
    sanitize_sensitive_text,
    fetch_gitlab_oss_issues,
]


def get_tool_catalog() -> list[dict[str, str]]:
    """Return structured metadata for all registered LangChain tools."""
    return [{"name": t.name, "description": (t.description or "").strip()} for t in OPS_TOOLS]

