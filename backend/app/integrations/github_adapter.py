"""GitHub integration adapter with live REST v3 support and explicit demo_mode fallback."""

import base64
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.seed import SYNTHETIC_CODEOWNERS
from app.integrations.base import SourceControlProvider

logger = get_logger(__name__)

DEMO_COMMITS: dict[str, list[dict[str, Any]]] = {
    "yield-analytics": [
        {"sha": "a91f4c2", "message": "fix(dashboard): refactor yield aggregation query batching", "author": "liam-oconnor", "path": "/src/api/dashboard/summary.py", "pr": "#482", "date": "2026-12-26T09:14:00Z"},
        {"sha": "7c2e8b1", "message": "chore(metrics): add currency normalization field", "author": "maya-patel", "path": "/src/services/metrics/aggregator.py", "pr": "#479", "date": "2026-12-25T16:40:00Z"},
    ],
    "data-pipeline-monitor": [
        {"sha": "e4d12a0", "message": "feat(ingest): bump Kafka consumer batch size to 2000", "author": "arjun-mehta", "path": "/pipelines/ingest/worker.py", "pr": "#311", "date": "2026-12-26T06:22:00Z"},
    ],
    "customer-portal": [
        {"sha": "b38c9d4", "message": "chore(auth): update OIDC JWKS cache config", "author": "zara-ali", "path": "/portal/auth/oidc.ts", "pr": "#219", "date": "2026-12-25T20:10:00Z"},
    ],
    "api-gateway": [
        {"sha": "f90a11b", "message": "perf(routing): adjust Envoy upstream retry policy", "author": "daniel-brooks", "path": "/gateway/routing/envoy.yaml", "pr": "#604", "date": "2026-12-26T10:05:00Z"},
    ],
    "cloud-deployment-manager": [
        {"sha": "d11b3e8", "message": "feat(k8s): add canary webhook prototype", "author": "unknown-contractor", "path": "/deployer/experimental-canary/hook.py", "pr": "#148", "date": "2026-12-24T14:18:00Z"},
    ],
}


def parse_codeowners(content: str) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            rules.append({
                "pattern": parts[0],
                "owners": parts[1:],
                "raw": line,
            })
    return rules


class GitHubAdapter(SourceControlProvider):
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live(self) -> bool:
        return bool(self.settings.GITHUB_TOKEN)

    def get_mode(self) -> str:
        return "live" if self.is_live else "demo_mode"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def get_repository_metadata(self, repo_slug: str) -> dict[str, Any]:
        if self.is_live:
            url = f"{self.settings.GITHUB_API_URL.rstrip('/')}/repos/{self.settings.GITHUB_DEFAULT_ORG}/{repo_slug}"
            try:
                with httpx.Client(timeout=6.0) as client:
                    resp = client.get(url, headers=self._headers())
                    if resp.status_code == 200:
                        data = resp.json()
                        return {
                            "mode": "live",
                            "is_simulated": False,
                            "repo": data.get("full_name"),
                            "default_branch": data.get("default_branch", "main"),
                            "html_url": data.get("html_url"),
                            "updated_at": data.get("updated_at"),
                            "visibility": data.get("visibility"),
                        }
            except Exception as exc:
                logger.warning(f"GitHub live metadata call failed for {repo_slug}: {exc}")

        return {
            "mode": "demo_mode",
            "is_simulated": True,
            "repo": f"{self.settings.GITHUB_DEFAULT_ORG}/{repo_slug}",
            "default_branch": "main",
            "html_url": f"https://github.com/{self.settings.GITHUB_DEFAULT_ORG}/{repo_slug}",
            "updated_at": "2026-12-26T10:00:00Z",
            "note": "Simulated local metadata (GITHUB_TOKEN not configured).",
        }

    def get_codeowners(self, repo_slug: str) -> dict[str, Any]:
        if self.is_live:
            for candidate in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"):
                url = f"{self.settings.GITHUB_API_URL.rstrip('/')}/repos/{self.settings.GITHUB_DEFAULT_ORG}/{repo_slug}/contents/{candidate}"
                try:
                    with httpx.Client(timeout=6.0) as client:
                        resp = client.get(url, headers=self._headers())
                        if resp.status_code == 200:
                            payload = resp.json()
                            raw = base64.b64decode(payload.get("content", "")).decode("utf-8", errors="replace")
                            return {
                                "mode": "live",
                                "is_simulated": False,
                                "path": candidate,
                                "raw": raw,
                                "rules": parse_codeowners(raw),
                            }
                except Exception as exc:
                    logger.warning(f"GitHub CODEOWNERS fetch failed for {repo_slug}/{candidate}: {exc}")

        raw = SYNTHETIC_CODEOWNERS.get(repo_slug, "")
        return {
            "mode": "demo_mode",
            "is_simulated": True,
            "path": ".github/CODEOWNERS (synthetic demo store)",
            "raw": raw,
            "rules": parse_codeowners(raw),
        }

    def get_recent_commits(self, repo_slug: str, path_prefix: str = "") -> list[dict[str, Any]]:
        if self.is_live:
            url = f"{self.settings.GITHUB_API_URL.rstrip('/')}/repos/{self.settings.GITHUB_DEFAULT_ORG}/{repo_slug}/commits"
            params: dict[str, Any] = {"per_page": 5}
            if path_prefix:
                params["path"] = path_prefix.lstrip("/").rstrip("/*")
            try:
                with httpx.Client(timeout=6.0) as client:
                    resp = client.get(url, headers=self._headers(), params=params)
                    if resp.status_code == 200:
                        return [
                            {
                                "sha": c.get("sha", "")[:7],
                                "message": c.get("commit", {}).get("message", "").splitlines()[0],
                                "author": (c.get("author") or {}).get("login") or c.get("commit", {}).get("author", {}).get("name"),
                                "date": c.get("commit", {}).get("author", {}).get("date"),
                                "url": c.get("html_url"),
                                "is_simulated": False,
                            }
                            for c in resp.json()
                        ]
            except Exception as exc:
                logger.warning(f"GitHub commits fetch failed for {repo_slug}: {exc}")

        commits = DEMO_COMMITS.get(repo_slug, [])
        return [{**c, "is_simulated": True} for c in commits]


github_adapter = GitHubAdapter()
