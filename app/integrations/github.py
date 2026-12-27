"""Read-only GitHub REST API client built on ServiceClient."""
from typing import Any

import httpx

from .base import IntegrationError, ServiceClient


class GitHubClient:
    """Minimal read-only GitHub API adapter.

    Requires an explicit token for higher rate limits / private repo reads.
    Never writes or mutates remote GitHub state.
    """

    def __init__(
        self,
        *,
        token: str | None = None,
        timeout_seconds: float = 10.0,
        min_interval_seconds: float = 0.2,
        transport: httpx.BaseTransport | None = None,
    ):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._http = ServiceClient(
            "github",
            "https://api.github.com",
            timeout_seconds=timeout_seconds,
            min_interval_seconds=min_interval_seconds,
            headers=headers,
            transport=transport,
        )

    def list_user_repos(self, username: str, *, per_page: int = 30) -> list[dict[str, Any]]:
        data = self._http.request_json(
            "GET",
            f"/users/{username}/repos",
            params={"sort": "updated", "per_page": min(max(per_page, 1), 100)},
        )
        if not isinstance(data, list):
            raise IntegrationError("github: unexpected response shape for repos")
        return data

    def list_open_issues_and_prs(self, owner: str, repo: str, *, per_page: int = 50) -> list[dict[str, Any]]:
        data = self._http.request_json(
            "GET",
            f"/repos/{owner}/{repo}/issues",
            params={"state": "open", "per_page": min(max(per_page, 1), 100)},
        )
        if not isinstance(data, list):
            raise IntegrationError("github: unexpected response shape for issues")
        return data

    def search_repositories(self, topic: str, *, per_page: int = 10) -> list[dict[str, Any]]:
        data = self._http.request_json(
            "GET",
            "/search/repositories",
            params={"q": f"topic:{topic}", "sort": "stars", "order": "desc",
                    "per_page": min(max(per_page, 1), 50)},
        )
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise IntegrationError("github: unexpected response shape for search")
        return data["items"]

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
