from datetime import timedelta

from pydantic import BaseModel
from sqlalchemy import func, select

from .. import models as m
from ..registry import Helper, LeadConfig
from ..schemas import EventType

LEAD = LeadConfig(
    id="pod6.lead", pod_id=6, pod_name="Supervisor, Ideation and Analytics", tier=1,
    responsibilities=("system health", "analytics", "failure triage", "project ideas"),
    system_prompt="You report system health and priorities using only the supplied data.",
    permitted_tools=("db.system",), permissions=("read:system",), voice_id="voice-pod6")


class Counts(BaseModel):
    by_status: dict[str, int]


class Health(Counts):
    healthy: bool


def load_counts(s, params, now):
    return Counts(by_status=dict(s.execute(select(m.Job.status, func.count()).group_by(m.Job.status)).all()))


class Runs(BaseModel):
    rows: list[tuple[str, str, int, float]]  # agent, outcome, count, mean ms


class Analytics(BaseModel):
    runs_24h: int
    success_rate: float | None
    failing_agents: list[str]


def load_runs(s, params, now):
    rows = s.execute(select(m.ExecutionLog.agent_id, m.ExecutionLog.outcome, func.count(),
                            func.avg(m.ExecutionLog.duration_ms))
                     .where(m.ExecutionLog.created_at > now - timedelta(days=1))
                     .group_by(m.ExecutionLog.agent_id, m.ExecutionLog.outcome)).all()
    return Runs(rows=[(r[0], r[1], r[2], float(r[3] or 0)) for r in rows])


def analytics(d: Runs) -> Analytics:
    total = sum(r[2] for r in d.rows)
    good = sum(r[2] for r in d.rows if r[1] == "succeeded")
    return Analytics(runs_24h=total, success_rate=round(good / total, 4) if total else None,
                     failing_agents=sorted({r[0] for r in d.rows if r[1] == "failed"}))


class Dead(BaseModel):
    jobs: list[dict]


def load_dead(s, params, now):
    rows = s.scalars(select(m.Job).where(m.Job.status == "dead").order_by(m.Job.id.desc()).limit(20))
    return Dead(jobs=[{"id": j.id, "agent": j.agent_id, "error": j.error} for j in rows])


class Idea(BaseModel):
    title: str
    importance: int
    effort: int


class Ideas(BaseModel):
    ideas: list[Idea]


def load_ideas(s, params, now):
    rows = s.scalars(select(m.UserTask).where(m.UserTask.kind == "idea", m.UserTask.done.is_(False)))
    return Ideas(ideas=[Idea(title=t.title, importance=t.importance, effort=t.effort) for t in rows])


HELPERS = [
    Helper("pod6.health", 6, "Queue health", Counts, Health, load_counts,
           lambda d: Health(by_status=d.by_status, healthy=d.by_status.get("dead", 0) == 0),
           every_minutes=15, priority=0),
    Helper("pod6.analytics", 6, "Success rate and failing agents over 24 hours", Runs, Analytics, load_runs,
           analytics, every_minutes=360),
    Helper("pod6.triage", 6, "List dead-lettered jobs and raised deadlines for review", Dead, Dead, load_dead,
           lambda d: d, every_minutes=60, on_events=(EventType.DEADLINE_APPROACHING,)),
    Helper("pod6.ideas", 6, "Rank project ideas by importance over effort", Ideas, Ideas, load_ideas,
           lambda d: Ideas(ideas=sorted(d.ideas, key=lambda i: (-i.importance / i.effort, i.title))),
           every_minutes=1440),
]
