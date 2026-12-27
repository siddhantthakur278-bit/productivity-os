"""Pod 11: Focus, Health and Burnout Guard (tier 5, emits BURNOUT_RISK)."""
from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import EventType, NewEvent

LEAD = LeadConfig(
    id="pod11.lead",
    pod_id=11,
    pod_name="Focus, Health and Burnout Guard",
    tier=5,
    responsibilities=("daily check-ins", "focus sessions", "workload limits", "recovery block proposals"),
    system_prompt="Protect sleep and sustainable pace. Surface burnout risks clearly without shaming.",
    permitted_tools=("db.checkins",),
    permissions=("read:health", "write:health"),
    voice_id="voice-pod11",
    briefing_cadence="event_only",
)


class CheckinIn(BaseModel):
    sleep_hours: float = 7.0
    energy: int = 3  # 1..5
    stress: int = 3  # 1..5


class CheckinOut(CheckinIn):
    score: int
    burnout_risk: bool


def load_checkin(s, params, now):
    return CheckinIn(
        sleep_hours=float(params.get("sleep_hours", 7.0)),
        energy=max(1, min(5, int(params.get("energy", 3)))),
        stress=max(1, min(5, int(params.get("stress", 3)))),
    )


def run_checkin(d: CheckinIn) -> CheckinOut:
    risk = d.sleep_hours < 5.5 or (d.stress >= 4 and d.energy <= 2)
    score = max(0, min(100, int(round(d.sleep_hours * 8 + d.energy * 10 - d.stress * 8))))
    return CheckinOut(**d.model_dump(), score=score, burnout_risk=risk)


def emit_checkin(out: CheckinOut) -> list[NewEvent]:
    if not out.burnout_risk:
        return []
    return [NewEvent(
        event_type=EventType.BURNOUT_RISK,
        source_pod=11,
        target_pods=[7, 18],
        priority="high",
        payload={"sleep_hours": out.sleep_hours, "energy": out.energy, "stress": out.stress},
        dedupe=f"burnout:{out.sleep_hours}:{out.energy}:{out.stress}",
    )]


class FocusIn(BaseModel):
    duration_minutes: int = 25
    topic: str = "deep work"


class FocusOut(FocusIn):
    break_minutes: int


def load_focus(s, params, now):
    return FocusIn(
        duration_minutes=max(5, min(120, int(params.get("duration_minutes", 25)))),
        topic=str(params.get("topic", "deep work"))[:120],
    )


def run_focus(d: FocusIn) -> FocusOut:
    brk = 5 if d.duration_minutes <= 30 else 15
    return FocusOut(**d.model_dump(), break_minutes=brk)


class LoadIn(BaseModel):
    planned_minutes: int = 0
    max_minutes_daily: int = 480


class LoadOut(LoadIn):
    overloaded: bool
    utilization_percent: float


def load_load(s, params, now):
    return LoadIn(
        planned_minutes=max(0, int(params.get("planned_minutes", 0))),
        max_minutes_daily=max(60, int(params.get("max_minutes_daily", 480))),
    )


def run_load(d: LoadIn) -> LoadOut:
    pct = round(d.planned_minutes / d.max_minutes_daily * 100.0, 1)
    return LoadOut(**d.model_dump(), overloaded=d.planned_minutes > d.max_minutes_daily, utilization_percent=pct)


class RecoveryIn(BaseModel):
    severity: str = "moderate"  # moderate | high
    suggestions: list[str] = Field(default_factory=list)


class RecoveryOut(BaseModel):
    rest_minutes: int
    recommendations: list[str]


def load_recovery(s, params, now):
    return RecoveryIn(severity=str(params.get("severity", "moderate")))


def run_recovery(d: RecoveryIn) -> RecoveryOut:
    if d.severity == "high":
        return RecoveryOut(rest_minutes=90, recommendations=[
            "Pause non-essential tasks for today.",
            "Take a 90-minute recovery block or earlier sleep.",
        ])
    return RecoveryOut(rest_minutes=30, recommendations=[
        "Take a 30-minute walk away from screens.",
        "Defer optional reading items until tomorrow.",
    ])


HELPERS = [
    Helper("pod11.checkin", 11, "Log daily sleep/energy/stress and emit BURNOUT_RISK", CheckinIn, CheckinOut,
           load_checkin, run_checkin, emit=emit_checkin, every_minutes=1440),
    Helper("pod11.focus", 11, "Plan a bounded focus block with break interval", FocusIn, FocusOut,
           load_focus, run_focus),
    Helper("pod11.load", 11, "Compare planned workload against daily limit", LoadIn, LoadOut,
           load_load, run_load, every_minutes=1440),
    Helper("pod11.recovery", 11, "Propose recovery blocks on high load events", RecoveryIn, RecoveryOut,
           load_recovery, run_recovery, on_events=(EventType.EXAM_CRUNCH_MODE, EventType.SPRINT_LOCK)),
]
