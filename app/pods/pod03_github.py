"""Pod 3: GitHub and Tech Discovery (tier 3, 100% deterministic core with optional digest model)."""
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import models as m
from ..integrations import get_cursor
from ..registry import Helper, LeadConfig
from ..schemas import EventType

LEAD = LeadConfig(
    id="pod3.lead",
    pod_id=3,
    pod_name="GitHub and Tech Discovery",
    tier=3,
    responsibilities=("repository activity", "stale PRs and issues", "topic discovery", "activity digest"),
    system_prompt="Summarize repository activity and stale items from verified read-only GitHub data.",
    permitted_tools=("github.read", "db.repo_health"),
    permissions=("read:github",),
    voice_id="voice-pod3",
    briefing_cadence="3x_weekly",
)


class ActivityIn(BaseModel):
    cursor: str | None = None
    repos: list[dict] = Field(default_factory=list)
    events: list[dict] = Field(default_factory=list)


class ActivityOut(BaseModel):
    cursor: str | None
    repo_count: int
    event_count: int
    by_repo: dict[str, int]


def load_activity(s, params, now):
    return ActivityIn(
        cursor=get_cursor(s, "github:activity"),
        repos=params.get("repos", []),
        events=params.get("events", []),
    )


def run_activity(d: ActivityIn) -> ActivityOut:
    by_repo: dict[str, int] = {}
    for ev in d.events:
        repo = str(ev.get("repo", "unknown"))
        by_repo[repo] = by_repo.get(repo, 0) + 1
    return ActivityOut(
        cursor=d.cursor,
        repo_count=len(d.repos) or len(by_repo),
        event_count=len(d.events),
        by_repo=dict(sorted(by_repo.items())),
    )


class StaleItem(BaseModel):
    repo: str
    number: int
    title: str
    age_days: int


class StaleIn(BaseModel):
    now_iso: str
    threshold_days: int = 14
    items: list[dict] = Field(default_factory=list)


class StaleOut(BaseModel):
    threshold_days: int
    stale_items: list[StaleItem]


def load_stale(s, params, now):
    return StaleIn(
        now_iso=now.isoformat(),
        threshold_days=int(params.get("threshold_days", 14)),
        items=params.get("items", []),
    )


def run_stale(d: StaleIn) -> StaleOut:
    now = datetime.fromisoformat(d.now_iso)
    cutoff = now - timedelta(days=d.threshold_days)
    stale: list[StaleItem] = []
    for item in d.items:
        updated_raw = item.get("updated_at")
        if not updated_raw:
            continue
        updated = datetime.fromisoformat(str(updated_raw).replace("Z", "+00:00"))
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if updated <= cutoff:
            age_days = max(0, (now - updated).days)
            stale.append(StaleItem(
                repo=str(item.get("repo", "unknown")),
                number=int(item.get("number", 0)),
                title=str(item.get("title", "")),
                age_days=age_days,
            ))
    stale.sort(key=lambda x: (-x.age_days, x.repo, x.number))
    return StaleOut(threshold_days=d.threshold_days, stale_items=stale)


class DiscoverIn(BaseModel):
    topics: list[str] = Field(default_factory=list)
    candidates: list[dict] = Field(default_factory=list)
    limit: int = 10


class DiscoveredRepo(BaseModel):
    full_name: str
    stars: int
    matched_topics: list[str]
    score: float


class DiscoverOut(BaseModel):
    recommended: list[DiscoveredRepo]


def load_discover(s, params, now):
    return DiscoverIn(
        topics=[str(t).lower() for t in params.get("topics", [])],
        candidates=params.get("candidates", []),
        limit=int(params.get("limit", 10)),
    )


def run_discover(d: DiscoverIn) -> DiscoverOut:
    wanted = set(d.topics)
    ranked: list[DiscoveredRepo] = []
    for cand in d.candidates:
        name = str(cand.get("full_name", "")).strip()
        if not name:
            continue
        stars = max(0, int(cand.get("stargazers_count", cand.get("stars", 0))))
        repo_topics = {str(t).lower() for t in cand.get("topics", [])}
        matched = sorted(wanted & repo_topics) if wanted else sorted(repo_topics)
        if wanted and not matched:
            continue
        score = round(len(matched) * 100.0 + min(stars, 10000) / 100.0, 2)
        ranked.append(DiscoveredRepo(full_name=name, stars=stars, matched_topics=matched, score=score))
    ranked.sort(key=lambda r: (-r.score, -r.stars, r.full_name))
    return DiscoverOut(recommended=ranked[: max(1, d.limit)])


class DigestIn(BaseModel):
    latest_activity: dict | None = None
    latest_stale: dict | None = None
    latest_discover: dict | None = None


class DigestOut(BaseModel):
    summary: str
    event_count: int
    stale_count: int
    recommended_count: int


def _latest_result(s, agent_id: str) -> dict | None:
    job = s.scalars(
        select(m.Job).where(m.Job.agent_id == agent_id, m.Job.status == "succeeded")
        .order_by(m.Job.finished_at.desc()).limit(1)
    ).first()
    return job.result if job else None


def load_digest(s, params, now):
    return DigestIn(
        latest_activity=_latest_result(s, "pod3.activity"),
        latest_stale=_latest_result(s, "pod3.stale"),
        latest_discover=_latest_result(s, "pod3.discover"),
    )


def run_digest(d: DigestIn) -> DigestOut:
    ev_n = int((d.latest_activity or {}).get("event_count", 0))
    stale_n = len((d.latest_stale or {}).get("stale_items", []))
    rec_n = len((d.latest_discover or {}).get("recommended", []))
    summary = (
        f"GitHub digest: {ev_n} tracked event(s), {stale_n} stale PR/issue(s), "
        f"{rec_n} recommended repo(s)."
    )
    return DigestOut(
        summary=summary,
        event_count=ev_n,
        stale_count=stale_n,
        recommended_count=rec_n,
    )


HELPERS = [
    Helper("pod3.activity", 3, "Track GitHub activity counts since cursor", ActivityIn, ActivityOut,
           load_activity, run_activity, every_minutes=360, on_events=(EventType.SPRINT_LOCK,)),
    Helper("pod3.stale", 3, "Flag stale open PRs and issues past age threshold", StaleIn, StaleOut,
           load_stale, run_stale, every_minutes=1440),
    Helper("pod3.discover", 3, "Rank candidate repositories by topic match and stars", DiscoverIn, DiscoverOut,
           load_discover, run_discover, every_minutes=1440),
    Helper("pod3.digest", 3, "Build 3x weekly GitHub summary digest", DigestIn, DigestOut,
           load_digest, run_digest, every_minutes=2880),
]
