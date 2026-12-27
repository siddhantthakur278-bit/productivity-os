"""Pod 20: Weekly Strategist and OKR Alignment (tier 1, cross-pod rollup)."""
from datetime import date, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import models as m
from ..registry import Helper, LeadConfig
from ..schemas import EventType

LEAD = LeadConfig(
    id="pod20.lead",
    pod_id=20,
    pod_name="Weekly Strategist and OKR Alignment",
    tier=1,
    responsibilities=("weekly cross-pod rollup", "OKR progress", "time alignment", "weekly priorities"),
    system_prompt="Synthesize weekly facts across pods into realistic OKRs without fabricating progress.",
    permitted_tools=("db.all_read", "db.weekly_okrs"),
    permissions=("read:all", "write:okrs"),
    voice_id="voice-pod20",
    briefing_cadence="weekly",
)


class RollupIn(BaseModel):
    tasks_done_7d: int
    tasks_open: int
    cp_accepted: int
    knowledge_items: int
    emails_tracked: int
    dead_jobs: int


class RollupOut(RollupIn):
    summary: str


def load_rollup(s, params, now):
    week_ago = now - timedelta(days=7)
    tasks_done = s.scalar(select(func.count()).select_from(m.UserTask).where(
        m.UserTask.done.is_(True), m.UserTask.completed_at >= week_ago
    )) or 0
    tasks_open = s.scalar(select(func.count()).select_from(m.UserTask).where(m.UserTask.done.is_(False))) or 0
    cp_acc = s.scalar(select(func.count()).select_from(m.CPSubmission).where(m.CPSubmission.verdict == "OK")) or 0
    kn = s.scalar(select(func.count()).select_from(m.KnowledgeItem)) or 0
    em = s.scalar(select(func.count()).select_from(m.EmailItem)) or 0
    dead = s.scalar(select(func.count()).select_from(m.Job).where(m.Job.status == "dead")) or 0
    return RollupIn(
        tasks_done_7d=int(tasks_done),
        tasks_open=int(tasks_open),
        cp_accepted=int(cp_acc),
        knowledge_items=int(kn),
        emails_tracked=int(em),
        dead_jobs=int(dead),
    )


def run_rollup(d: RollupIn) -> RollupOut:
    summary = (
        f"Weekly rollup: {d.tasks_done_7d} task(s) done, {d.tasks_open} open, "
        f"{d.cp_accepted} CP accepted, {d.knowledge_items} knowledge item(s), "
        f"{d.emails_tracked} email(s), {d.dead_jobs} dead job(s)."
    )
    return RollupOut(**d.model_dump(), summary=summary)


class OKRProgressIn(BaseModel):
    week_start: str
    updates: list[dict] = Field(default_factory=list)  # [{objective, progress_percent}]
    existing_count: int = 0


class OKRItem(BaseModel):
    week_start: str
    objective: str
    progress_percent: int


class OKRProgressOut(BaseModel):
    items: list[OKRItem]
    average_progress: float


def load_okr_progress(s, params, now):
    ws = params.get("week_start") or (now.date() - timedelta(days=now.weekday())).isoformat()
    existing = s.scalar(select(func.count()).select_from(m.OKR).where(m.OKR.week_start == date.fromisoformat(ws))) or 0
    return OKRProgressIn(week_start=ws, updates=params.get("updates", []), existing_count=int(existing))


def run_okr_progress(d: OKRProgressIn) -> OKRProgressOut:
    items = [
        OKRItem(
            week_start=d.week_start,
            objective=str(u["objective"])[:200],
            progress_percent=max(0, min(100, int(u.get("progress_percent", 0)))),
        )
        for u in d.updates
        if str(u.get("objective", "")).strip()
    ]
    avg = round(sum(i.progress_percent for i in items) / len(items), 1) if items else 0.0
    return OKRProgressOut(items=items, average_progress=avg)


def apply_okr_progress(s, out: OKRProgressOut, now):
    for item in out.items:
        ws = date.fromisoformat(item.week_start)
        row = s.scalars(select(m.OKR).where(m.OKR.week_start == ws, m.OKR.objective == item.objective)).first()
        if row:
            row.progress_percent = item.progress_percent
        else:
            s.add(m.OKR(week_start=ws, objective=item.objective, progress_percent=item.progress_percent))


class AlignmentIn(BaseModel):
    by_kind_minutes: dict[str, int] = Field(default_factory=dict)


class AlignmentOut(BaseModel):
    total_minutes: int
    shares: dict[str, float]


def load_alignment(s, params, now):
    rows = s.execute(select(m.UserTask.kind, func.sum(m.UserTask.estimate_minutes)).group_by(m.UserTask.kind)).all()
    return AlignmentIn(by_kind_minutes={str(k): int(v or 0) for k, v in rows})


def run_alignment(d: AlignmentIn) -> AlignmentOut:
    total = sum(max(0, v) for v in d.by_kind_minutes.values())
    shares = {k: round(max(0, v) / total, 4) for k, v in sorted(d.by_kind_minutes.items())} if total else {}
    return AlignmentOut(total_minutes=total, shares=shares)


class PlanIn(BaseModel):
    open_tasks: list[dict] = Field(default_factory=list)  # [{title, importance, effort}]
    limit: int = 5


class PlanOut(BaseModel):
    top_priorities: list[str]


def load_plan(s, params, now):
    rows = s.scalars(select(m.UserTask).where(m.UserTask.done.is_(False))).all()
    return PlanIn(
        open_tasks=[{"title": t.title, "importance": t.importance, "effort": t.effort} for t in rows],
        limit=max(1, int(params.get("limit", 5))),
    )


def run_plan(d: PlanIn) -> PlanOut:
    ranked = sorted(
        d.open_tasks,
        key=lambda t: (-int(t.get("importance", 3)) / max(1, int(t.get("effort", 3))), str(t.get("title", ""))),
    )
    return PlanOut(top_priorities=[str(t["title"]) for t in ranked[: d.limit]])


HELPERS = [
    Helper("pod20.rollup", 20, "Cross-pod weekly activity rollup", RollupIn, RollupOut,
           load_rollup, run_rollup, every_minutes=10080),
    Helper("pod20.okr_progress", 20, "Track and persist weekly OKR progress", OKRProgressIn, OKRProgressOut,
           load_okr_progress, run_okr_progress, apply=apply_okr_progress, every_minutes=1440),
    Helper("pod20.alignment", 20, "Compute estimated time share by task kind", AlignmentIn, AlignmentOut,
           load_alignment, run_alignment, every_minutes=10080),
    Helper("pod20.plan", 20, "Rank top priorities for next week", PlanIn, PlanOut,
           load_plan, run_plan, every_minutes=10080,
           on_events=(EventType.DEADLINE_APPROACHING, EventType.HACKATHON_ACTIVE)),
]
