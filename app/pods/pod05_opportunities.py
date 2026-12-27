"""Pod 5: Opportunities and Applications (tier 4, submit always requires approval)."""
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import EventType, NewEvent, sha256

LEAD = LeadConfig(
    id="pod5.lead",
    pod_id=5,
    pod_name="Opportunities and Applications",
    tier=4,
    responsibilities=("opportunity collection", "eligibility matching", "application tracking", "application drafts"),
    system_prompt="Track opportunities and prepare application drafts. Never submit applications without approval.",
    permitted_tools=("db.opportunities", "db.applications"),
    permissions=("read:opportunities", "write:opportunities"),
    voice_id="voice-pod5",
    briefing_cadence="weekly",
)


class CollectIn(BaseModel):
    listings: list[dict] = Field(default_factory=list)


class Listing(BaseModel):
    url_hash: str
    title: str
    url: str
    deadline: str | None = None
    skills: list[str] = Field(default_factory=list)


class CollectOut(BaseModel):
    items: list[Listing]


def load_collect(s, params, now):
    return CollectIn(listings=params.get("listings", []))


def run_collect(d: CollectIn) -> CollectOut:
    seen: set[str] = set()
    items: list[Listing] = []
    for raw in d.listings:
        url = str(raw.get("url", "")).strip()
        title = str(raw.get("title", "")).strip()
        if not url and not title:
            continue
        digest = sha256(url or title)
        if digest in seen:
            continue
        seen.add(digest)
        items.append(Listing(
            url_hash=digest,
            title=title[:200],
            url=url[:500],
            deadline=str(raw["deadline"]) if raw.get("deadline") else None,
            skills=[str(sk).lower() for sk in raw.get("skills", [])],
        ))
    return CollectOut(items=items)


def emit_collect(out: CollectOut) -> list[NewEvent]:
    events: list[NewEvent] = []
    now = datetime.now(timezone.utc)
    for item in out.items:
        if not item.deadline:
            continue
        try:
            dt = datetime.fromisoformat(item.deadline.replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        hours = (dt - now).total_seconds() / 3600.0
        if 0 <= hours <= 72:
            events.append(NewEvent(
                event_type=EventType.DEADLINE_APPROACHING,
                source_pod=5,
                target_pods=[6, 20],
                priority="high",
                payload={"title": item.title, "deadline": item.deadline},
                dedupe=f"opp:deadline:{item.url_hash}",
            ))
    return events


class MatchIn(BaseModel):
    skills: list[str] = Field(default_factory=list)
    listings: list[dict] = Field(default_factory=list)


class MatchOut(BaseModel):
    matched: list[dict]


def load_match(s, params, now):
    return MatchIn(
        skills=[str(sk).lower() for sk in params.get("skills", [])],
        listings=params.get("listings", []),
    )


def run_match(d: MatchIn) -> MatchOut:
    have = set(d.skills)
    matched: list[dict] = []
    for item in d.listings:
        req = {str(sk).lower() for sk in item.get("skills", [])}
        overlap = sorted(have & req)
        score = round(len(overlap) / len(req), 2) if req else 1.0
        if not req or overlap:
            matched.append({"title": item.get("title", ""), "overlap": overlap, "score": score})
    matched.sort(key=lambda x: (-x["score"], x["title"]))
    return MatchOut(matched=matched)


class TrackIn(BaseModel):
    applications: list[dict] = Field(default_factory=list)


class TrackOut(BaseModel):
    by_status: dict[str, int]
    total: int


def load_track(s, params, now):
    return TrackIn(applications=params.get("applications", []))


def run_track(d: TrackIn) -> TrackOut:
    counts: dict[str, int] = {}
    for app in d.applications:
        st = str(app.get("status", "draft"))
        counts[st] = counts.get(st, 0) + 1
    return TrackOut(by_status=dict(sorted(counts.items())), total=len(d.applications))


class DraftIn(BaseModel):
    role: str = ""
    company: str = ""
    highlights: list[str] = Field(default_factory=list)


class DraftOut(BaseModel):
    text: str
    requires_approval: bool = True
    submitted: bool = False


def load_draft(s, params, now):
    return DraftIn(
        role=str(params.get("role", "")),
        company=str(params.get("company", "")),
        highlights=[str(h) for h in params.get("highlights", [])],
    )


def run_draft(d: DraftIn) -> DraftOut:
    bullets = "\n".join(f"- {h}" for h in d.highlights)
    text = f"Application draft for {d.role} at {d.company}:\n{bullets}".strip()
    return DraftOut(text=text, requires_approval=True, submitted=False)


HELPERS = [
    Helper("pod5.collect", 5, "Collect and dedupe opportunities, emitting approaching deadlines",
           CollectIn, CollectOut, load_collect, run_collect, emit=emit_collect, every_minutes=1440),
    Helper("pod5.match", 5, "Score opportunities against user skills", MatchIn, MatchOut,
           load_match, run_match, every_minutes=1440),
    Helper("pod5.track", 5, "Summarize application counts by status", TrackIn, TrackOut,
           load_track, run_track, every_minutes=1440, on_events=(EventType.INTERVIEW_DETECTED,)),
    Helper("pod5.draft", 5, "Draft application text (requires approval to submit)", DraftIn, DraftOut,
           load_draft, run_draft),
]
