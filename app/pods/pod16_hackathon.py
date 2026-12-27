"""Pod 16: Hackathon and Sprint Coordinator (tier 3, emits HACKATHON_ACTIVE and SPRINT_LOCK)."""
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import EventType, NewEvent

LEAD = LeadConfig(
    id="pod16.lead",
    pod_id=16,
    pod_name="Hackathon and Sprint Coordinator",
    tier=3,
    responsibilities=("hackathon discovery", "registration deadlines", "time-boxed sprints", "submission checklist"),
    system_prompt="Coordinate hackathon sprints and submission deadlines cleanly without conflicting with exams.",
    permitted_tools=("db.tasks",),
    permissions=("read:hackathons", "write:tasks"),
    voice_id="voice-pod16",
    briefing_cadence="event_only",
)


class DiscoverIn(BaseModel):
    events: list[dict] = Field(default_factory=list)


class DiscoverOut(BaseModel):
    upcoming: list[dict]


def load_discover(s, params, now):
    return DiscoverIn(events=params.get("events", []))


def run_discover(d: DiscoverIn) -> DiscoverOut:
    return DiscoverOut(upcoming=sorted(d.events, key=lambda e: str(e.get("starts_at", ""))))


class RegisterIn(BaseModel):
    now_iso: str
    events: list[dict] = Field(default_factory=list)


class RegisterOut(BaseModel):
    closing_soon: list[str]


def load_register(s, params, now):
    return RegisterIn(now_iso=now.isoformat(), events=params.get("events", []))


def run_register(d: RegisterIn) -> RegisterOut:
    now = datetime.fromisoformat(d.now_iso)
    closing: list[str] = []
    for ev in d.events:
        raw = ev.get("registration_deadline")
        if not raw:
            continue
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        hours = (dt - now).total_seconds() / 3600.0
        if 0 <= hours <= 72:
            closing.append(str(ev.get("name", "unnamed")))
    return RegisterOut(closing_soon=closing)


class SprintIn(BaseModel):
    name: str = ""
    hours_remaining: float = 0.0
    lock_threshold_hours: float = 12.0


class SprintOut(BaseModel):
    name: str
    active: bool
    locked: bool


def load_sprint(s, params, now):
    return SprintIn(
        name=str(params.get("name", "")),
        hours_remaining=float(params.get("hours_remaining", 0.0)),
        lock_threshold_hours=float(params.get("lock_threshold_hours", 12.0)),
    )


def run_sprint(d: SprintIn) -> SprintOut:
    active = bool(d.name) and d.hours_remaining > 0
    locked = active and d.hours_remaining <= d.lock_threshold_hours
    return SprintOut(name=d.name, active=active, locked=locked)


def emit_sprint(out: SprintOut) -> list[NewEvent]:
    events: list[NewEvent] = []
    if out.active:
        events.append(NewEvent(
            event_type=EventType.HACKATHON_ACTIVE,
            source_pod=16,
            target_pods=[7, 12, 20],
            priority="high",
            payload={"name": out.name},
            dedupe=f"hackathon:active:{out.name}",
        ))
    if out.locked:
        events.append(NewEvent(
            event_type=EventType.SPRINT_LOCK,
            source_pod=16,
            target_pods=[3, 4, 7, 11],
            priority="high",
            payload={"name": out.name},
            dedupe=f"hackathon:lock:{out.name}",
        ))
    return events


class SubmissionIn(BaseModel):
    items: list[dict] = Field(default_factory=list)  # [{name, done}]


class SubmissionOut(BaseModel):
    done_count: int
    total_count: int
    missing: list[str]


def load_submission(s, params, now):
    return SubmissionIn(items=params.get("items", []))


def run_submission(d: SubmissionIn) -> SubmissionOut:
    missing = [str(i.get("name", "")) for i in d.items if not i.get("done")]
    return SubmissionOut(done_count=len(d.items) - len(missing), total_count=len(d.items), missing=missing)


HELPERS = [
    Helper("pod16.discover", 16, "List upcoming hackathons chronologically", DiscoverIn, DiscoverOut,
           load_discover, run_discover, every_minutes=1440),
    Helper("pod16.register", 16, "Flag hackathon registrations closing within 72h", RegisterIn, RegisterOut,
           load_register, run_register, every_minutes=1440),
    Helper("pod16.sprint", 16, "Track active sprint and emit HACKATHON_ACTIVE / SPRINT_LOCK", SprintIn, SprintOut,
           load_sprint, run_sprint, emit=emit_sprint, on_events=(EventType.BUILD_FAILED,)),
    Helper("pod16.submission", 16, "Track submission checklist completion", SubmissionIn, SubmissionOut,
           load_submission, run_submission, every_minutes=60),
]
