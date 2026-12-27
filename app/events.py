"""Event bus. The bus and the queue share one database, so persist + fan-out is a single transaction."""
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models as m
from . import queue
from .registry import Registry
from .schemas import PRIORITY_RANK, EventEnvelope, NewEvent, sha256


def _fan_out(s: Session, reg: Registry, ev: m.Event) -> int:
    count = 0
    for h in reg.helpers.values():
        if h.pod_id in ev.target_pods and ev.event_type in {e.value for e in h.on_events}:
            rank = min(PRIORITY_RANK[ev.priority], h.priority)
            key = f"event:{ev.id}:{h.id}:{ev.replay_count}"
            if queue.enqueue(s, h.id, key, {"event": ev.payload}, priority=rank,
                             max_attempts=h.max_attempts) is not None:
                count += 1
    ev.status = "dispatched" if count else "no_subscriber"
    return count


def publish(s: Session, reg: Registry, envelope: EventEnvelope) -> bool:
    """False if the event was already recorded."""
    exists = select(m.Event.id).where(m.Event.idempotency_key == envelope.idempotency_key)
    if s.scalar(exists) is not None:
        return False
    ev = m.Event(id=str(envelope.event_id), event_type=envelope.event_type.value,
                 source_pod=envelope.source_pod, target_pods=envelope.target_pods,
                 idempotency_key=envelope.idempotency_key, payload=envelope.payload,
                 priority=envelope.priority, created_at=envelope.timestamp)
    try:
        with s.begin_nested():
            s.add(ev)
    except IntegrityError:
        if s.scalar(exists) is None:
            raise
        return False
    _fan_out(s, reg, ev)
    return True


def emit(s: Session, reg: Registry, new: NewEvent) -> bool:
    data = new.model_dump(exclude={"dedupe"})
    key = sha256(new.event_type.value, new.source_pod, new.dedupe)
    return publish(s, reg, EventEnvelope(**data, idempotency_key=key))


def ingest(s: Session, reg: Registry, raw: dict) -> str:
    """Entry point for external events: invalid ones are kept for inspection, never dropped."""
    try:
        envelope = EventEnvelope.model_validate(raw)
    except ValidationError as exc:
        s.add(m.DeadEvent(raw=raw, reason=str(exc)[:2000]))
        return "rejected"
    return "accepted" if publish(s, reg, envelope) else "duplicate"


def replay(s: Session, reg: Registry, event_id: str) -> int | None:
    ev = s.get(m.Event, event_id, with_for_update=True)
    if ev is None:
        return None
    ev.replay_count += 1
    s.add(m.AuditLog(action="event.replay", detail={"event_id": event_id}))
    return _fan_out(s, reg, ev)
