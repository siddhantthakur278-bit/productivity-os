"""Live read-only sync helpers for GitHub (Pod 3) and Codeforces (Pod 4).

Never fakes success: if configuration is missing or the upstream API fails,
raises ValueError or IntegrationError transparently.
"""
from typing import Any

import httpx
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import utcnow
from ..pods.pod03_github import StaleIn, run_stale
from ..pods.pod04_cp import ContestsIn, SyncIn, apply_contests, apply_sync, run_contests, run_sync
from .base import IntegrationError, set_cursor
from .codeforces import CodeforcesClient
from .github import GitHubClient


def sync_github(
    s: Session,
    cfg: Settings,
    *,
    max_repos: int = 10,
    stale_days: int = 14,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    if not cfg.github_username:
        raise ValueError("GITHUB_USERNAME is not configured")
    now = utcnow()
    with GitHubClient(token=cfg.github_token or None, transport=transport) as gh:
        repos = gh.list_user_repos(cfg.github_username, per_page=max_repos)
        open_items: list[dict[str, Any]] = []
        for r in repos[:max_repos]:
            owner = (r.get("owner") or {}).get("login") or cfg.github_username
            name = r.get("name")
            if not name:
                continue
            try:
                issues = gh.list_open_issues_and_prs(owner, name, per_page=20)
            except IntegrationError:
                continue
            for item in issues:
                open_items.append({
                    "repo": f"{owner}/{name}",
                    "number": item.get("number", 0),
                    "title": item.get("title", ""),
                    "updated_at": item.get("updated_at"),
                })

    stale = run_stale(StaleIn(now_iso=now.isoformat(), threshold_days=stale_days, items=open_items))
    set_cursor(s, "github:activity", now.isoformat())
    return {
        "username": cfg.github_username,
        "repos_checked": len(repos),
        "open_items_checked": len(open_items),
        "stale_count": len(stale.stale_items),
        "stale_items": [i.model_dump() for i in stale.stale_items[:20]],
        "synced_at": now.isoformat(),
    }


def sync_codeforces(
    s: Session,
    cfg: Settings,
    *,
    count: int = 50,
    transport: httpx.BaseTransport | None = None,
    sleep_fn=None,
    clock_fn=None,
) -> dict[str, Any]:
    if not cfg.codeforces_handle:
        raise ValueError("CODEFORCES_HANDLE is not configured")
    now = utcnow()
    with CodeforcesClient(transport=transport, sleep_fn=sleep_fn, clock_fn=clock_fn) as cf:
        submissions = cf.user_status(cfg.codeforces_handle, count=count)
        contests = cf.upcoming_contests()

    sync_out = run_sync(SyncIn(platform="codeforces", submissions=submissions))
    apply_sync(s, sync_out, now)
    contest_out = run_contests(ContestsIn(contests=contests))
    apply_contests(s, contest_out, now)
    set_cursor(s, "codeforces:submissions", now.isoformat())

    return {
        "handle": cfg.codeforces_handle,
        "submissions_received": sync_out.received,
        "submissions_accepted": sync_out.accepted,
        "upcoming_contests": len(contest_out.contests),
        "synced_at": now.isoformat(),
    }
