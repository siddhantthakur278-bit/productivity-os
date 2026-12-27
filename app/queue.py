"""Durable queue on the application database: leases, retries with backoff, dead-lettering, cancel."""
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models as m
from .db import utcnow


def enqueue(s: Session, agent_id: str, key: str, params: dict | None = None, *, priority: int = 5,
            max_attempts: int = 3, run_after: datetime | None = None) -> int | None:
    """Returns the new job id, or None if this idempotency key already exists."""
    if s.scalar(select(m.Job.id).where(m.Job.idempotency_key == key)) is not None:
        return None
    job = m.Job(agent_id=agent_id, idempotency_key=key, params=params or {}, priority=priority,
                max_attempts=max_attempts, run_after=run_after or utcnow())
    try:
        with s.begin_nested():
            s.add(job)
    except IntegrityError:
        if s.scalar(select(m.Job.id).where(m.Job.idempotency_key == key)) is None:
            raise  # not a duplicate key: a real integrity failure
        return None
    return job.id


def claim(s: Session, owner: str, lease_seconds: int, *, critical_only: bool = False) -> m.Job | None:
    now = utcnow()
    query = select(m.Job).where(m.Job.status == "queued", m.Job.run_after <= now)
    if critical_only:
        query = query.where(m.Job.priority == 0)
    job = s.scalars(query.order_by(m.Job.priority, m.Job.run_after, m.Job.id)
                    .limit(1).with_for_update(skip_locked=True)).first()
    if job is None:
        return None
    job.status, job.lease_owner = "running", owner
    job.lease_until = now + timedelta(seconds=lease_seconds)
    job.attempts += 1
    s.flush()
    return job


def _owned(job_id: int, owner: str):
    return update(m.Job).where(m.Job.id == job_id, m.Job.lease_owner == owner, m.Job.status == "running")


def heartbeat(s: Session, job_id: int, owner: str, lease_seconds: int) -> bool:
    """False means the job was cancelled or the lease was lost, so the caller should stop."""
    res = s.execute(_owned(job_id, owner).where(m.Job.cancel_requested.is_(False))
                    .values(lease_until=utcnow() + timedelta(seconds=lease_seconds)))
    return res.rowcount == 1


def succeed(s: Session, job_id: int, owner: str, result: dict) -> bool:
    res = s.execute(_owned(job_id, owner).where(m.Job.cancel_requested.is_(False)).values(
        status="succeeded", result=result, error=None, finished_at=utcnow(), lease_owner=None, lease_until=None))
    return res.rowcount == 1


def backoff_seconds(attempt: int) -> int:
    return min(2 ** attempt, 300)


def _retry_or_bury(job: m.Job, error: str) -> str:
    now = utcnow()
    job.error, job.lease_owner, job.lease_until = error[:2000], None, None
    if job.cancel_requested:
        job.status, job.finished_at = "cancelled", now
    elif job.attempts >= job.max_attempts:
        job.status, job.finished_at = "dead", now
    else:
        job.status, job.run_after = "queued", now + timedelta(seconds=backoff_seconds(job.attempts))
    return job.status


def fail(s: Session, job_id: int, owner: str, error: str) -> str | None:
    job = s.scalars(select(m.Job).where(m.Job.id == job_id, m.Job.lease_owner == owner,
                                        m.Job.status == "running").with_for_update()).first()
    return _retry_or_bury(job, error) if job else None


def recover_expired(s: Session) -> int:
    """Requeue jobs whose worker died. A crash counts as an attempt, so poison jobs end up dead."""
    jobs = s.scalars(select(m.Job).where(m.Job.status == "running", m.Job.lease_until < utcnow())
                     .with_for_update(skip_locked=True)).all()
    for job in jobs:
        _retry_or_bury(job, "lease expired (worker stopped or hung)")
    return len(jobs)


def cancel(s: Session, job_id: int) -> str | None:
    job = s.get(m.Job, job_id, with_for_update=True)
    if job is None:
        return None
    if job.status == "queued":
        job.status, job.finished_at = "cancelled", utcnow()
    elif job.status == "running":
        job.cancel_requested = True
    return job.status


def replay(s: Session, job_id: int) -> bool:
    job = s.get(m.Job, job_id, with_for_update=True)
    if job is None or job.status != "dead":
        return False
    job.status, job.attempts, job.run_after, job.finished_at = "queued", 0, utcnow(), None
    s.add(m.AuditLog(action="job.replay", detail={"job_id": job_id}))
    return True
