"""Turns helper schedules into idempotent jobs. No LLM calls and no polling of models."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete

from . import models as m
from . import queue
from .config import Settings
from .db import Database, utcnow
from .registry import Registry
from .state import is_paused


def in_sleep_window(now: datetime, cfg: Settings) -> bool:
    local = now.astimezone(ZoneInfo(cfg.timezone)).time()
    start, end = time.fromisoformat(cfg.sleep_start), time.fromisoformat(cfg.sleep_end)
    return start <= local < end if start <= end else (local >= start or local < end)


def tick(db: Database, reg: Registry, cfg: Settings, now: datetime | None = None) -> int:
    now = now or utcnow()
    created = 0
    with db.session() as s:
        queue.recover_expired(s)
        if is_paused(s):
            return 0
        asleep = in_sleep_window(now, cfg)
        for h in reg.helpers.values():
            if not h.every_minutes or (asleep and h.priority > 0):
                continue
            slot = int(now.timestamp()) // (h.every_minutes * 60)
            if queue.enqueue(s, h.id, f"schedule:{h.id}:{h.every_minutes}:{slot}",
                             priority=h.priority, max_attempts=h.max_attempts) is not None:
                created += 1
    return created


def purge(db: Database, cfg: Settings) -> int:
    """Retention: drop finished job rows (their logs cascade) past the configured age."""
    cutoff = utcnow() - timedelta(days=cfg.log_retention_days)
    with db.session() as s:
        return s.execute(delete(m.Job).where(m.Job.status.in_(["succeeded", "cancelled"]),
                                             m.Job.finished_at < cutoff)).rowcount
