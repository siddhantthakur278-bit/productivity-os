from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import delete, select, text

from .. import models as m
from ..config import settings
from ..registry import Helper, LeadConfig
from ..schemas import EventType, NewEvent

LEAD = LeadConfig(
    id="pod2.lead", pod_id=2, pod_name="Task, Schedule and Progress", tier=2,
    responsibilities=("deadlines", "daily schedule", "progress", "conflicts"),
    system_prompt="You report the user's schedule and risks using only the supplied data.",
    permitted_tools=("db.tasks",), permissions=("read:tasks", "write:schedule"), voice_id="voice-pod2")

AVAILABILITY = ((time(9, 0), time(12, 0)), (time(16, 0), time(19, 0)), (time(20, 0), time(22, 0)))
HORIZON_DAYS = 7


class Item(BaseModel):
    id: int
    title: str
    kind: str
    due_at: datetime | None
    minutes: int
    importance: int
    done: bool
    completed_at: datetime | None


class TasksIn(BaseModel):
    now: datetime
    timezone: str
    tasks: list[Item]


def load_tasks(s, params, now):
    rows = s.scalars(select(m.UserTask).where(m.UserTask.kind != "idea").order_by(m.UserTask.id)).all()
    return TasksIn(now=now, timezone=settings.timezone, tasks=[Item(
        id=t.id, title=t.title, kind=t.kind, due_at=t.due_at, minutes=t.estimate_minutes,
        importance=t.importance, done=t.done, completed_at=t.completed_at) for t in rows])


def open_by_urgency(data: TasksIn) -> list[Item]:
    far = data.now + timedelta(days=3650)
    live = [t for t in data.tasks if not t.done and not (t.kind == "study" and t.due_at and t.due_at <= data.now)]
    return sorted(live, key=lambda t: (t.due_at or far, -t.importance, t.id))


# ---- deadlines
class Deadline(BaseModel):
    id: int
    title: str
    due_at: datetime
    overdue: bool


class DeadlinesOut(BaseModel):
    deadlines: list[Deadline]


def deadlines(d: TasksIn) -> DeadlinesOut:
    return DeadlinesOut(deadlines=[
        Deadline(id=t.id, title=t.title, due_at=t.due_at, overdue=t.due_at <= d.now)
        for t in open_by_urgency(d) if t.due_at and t.due_at - d.now <= timedelta(hours=48)])


def emit_deadlines(out: DeadlinesOut):
    return [NewEvent(event_type=EventType.DEADLINE_APPROACHING, source_pod=2, target_pods=[6], priority="high",
                     payload=x.model_dump(mode="json"), dedupe=f"{x.id}:{x.due_at.isoformat()}:{x.overdue}")
            for x in out.deadlines]


# ---- planner
class Block(BaseModel):
    task_id: int
    title: str
    starts_at: datetime
    ends_at: datetime


class PlanOut(BaseModel):
    blocks: list[Block]
    unscheduled: list[str]


def free_slots(now: datetime, tz: str):
    zone = ZoneInfo(tz)
    local = now.astimezone(zone)
    for day in range(HORIZON_DAYS):
        date = (local + timedelta(days=day)).date()
        for start, end in AVAILABILITY:
            a = max(datetime.combine(date, start, zone), local)
            b = datetime.combine(date, end, zone)
            if b - a >= timedelta(minutes=15):
                yield [a, b]


def plan(d: TasksIn) -> PlanOut:
    """Earliest deadline first into free slots. Work must finish before its deadline or is reported."""
    slots = list(free_slots(d.now, d.timezone))
    blocks, unscheduled = [], []
    for t in open_by_urgency(d):
        left = timedelta(minutes=t.minutes)
        limit = t.due_at if t.due_at and t.due_at > d.now else None  # overdue work goes first, unbounded
        # Revision is spaced: a study session may only start within the day before its target time.
        earliest = t.due_at - timedelta(days=1) if t.kind == "study" and t.due_at else d.now
        i = 0
        while i < len(slots) and left > timedelta():
            slot = slots[i]
            begin = max(slot[0], earliest)
            take = min(left, (min(slot[1], limit) if limit else slot[1]) - begin)
            if take >= min(left, timedelta(minutes=15)) and take > timedelta():
                blocks.append(Block(task_id=t.id, title=t.title, starts_at=begin, ends_at=begin + take))
                if begin > slot[0]:  # keep the unused time before this block available
                    slots.insert(i, [slot[0], begin])
                    i += 1
                slot[0] = begin + take
                left -= take
            i += 1
        if left > timedelta():
            unscheduled.append(f"{t.title}: {int(left.total_seconds() // 60)} min do not fit")
    return PlanOut(blocks=sorted(blocks, key=lambda b: b.starts_at), unscheduled=unscheduled)


def apply_plan(s, out: PlanOut, now):
    if s.get_bind().dialect.name == "postgresql":  # serialise rewrites; SQLite already does
        s.execute(text("select pg_advisory_xact_lock(2001)"))
    s.execute(delete(m.ScheduleBlock))
    ids = set(s.scalars(select(m.UserTask.id).where(m.UserTask.done.is_(False))))
    for b in out.blocks:
        if b.task_id in ids:
            s.add(m.ScheduleBlock(task_id=b.task_id, starts_at=b.starts_at, ends_at=b.ends_at))


# ---- progress and conflicts
class ProgressOut(BaseModel):
    open: int
    overdue: int
    completed_last_7_days: int
    open_minutes: int


def progress(d: TasksIn) -> ProgressOut:
    live = open_by_urgency(d)
    return ProgressOut(
        open=len(live), overdue=sum(1 for t in live if t.due_at and t.due_at <= d.now),
        completed_last_7_days=sum(1 for t in d.tasks if t.completed_at and d.now - t.completed_at <= timedelta(days=7)),
        open_minutes=sum(t.minutes for t in live))


class ConflictsOut(BaseModel):
    at_risk: list[str]


def conflicts(d: TasksIn) -> ConflictsOut:
    return ConflictsOut(at_risk=plan(d).unscheduled)


HELPERS = [
    Helper("pod2.deadlines", 2, "Deadlines within 48 hours", TasksIn, DeadlinesOut, load_tasks, deadlines,
           emit=emit_deadlines, every_minutes=30),
    Helper("pod2.planner", 2, "Allocate open work into available time", TasksIn, PlanOut, load_tasks, plan,
           apply=apply_plan, every_minutes=60,
           on_events=(EventType.EXAM_CRUNCH_MODE, EventType.ATTENDANCE_LOW)),
    Helper("pod2.progress", 2, "Open, overdue and completed counts", TasksIn, ProgressOut, load_tasks,
           progress, every_minutes=360),
    Helper("pod2.conflicts", 2, "Work that cannot fit before its deadline", TasksIn, ConflictsOut, load_tasks,
           conflicts, every_minutes=120),
]
