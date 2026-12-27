import asyncio
import threading
import time
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import func, select, update

from app import approvals, events, models as m, queue
from app.db import utcnow
from app.scheduler import tick
from app.schemas import EventType, NewEvent
from app.state import set_paused
from app.worker import Worker


def count(db, model, *where):
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(model).where(*where))


def job(db, job_id):
    with db.session() as s:
        return s.get(m.Job, job_id)


def add_job(db, agent, key, **kw):
    with db.session() as s:
        return queue.enqueue(s, agent, key, **kw)


def make_due(db):
    with db.session() as s:
        s.execute(update(m.Job).values(run_after=utcnow() - timedelta(seconds=1)))


def test_agents_and_pods_registered(db, reg):
    assert len(reg.helpers) == 4 * len(reg.leads)
    assert reg.agent_count == len(reg.leads) + len(reg.helpers)
    assert count(db, m.Agent) == reg.agent_count and count(db, m.Pod) == len(reg.leads)


def test_enqueue_is_idempotent(db):
    assert add_job(db, "pod6.health", "k") is not None
    assert add_job(db, "pod6.health", "k") is None


def test_concurrent_claims_never_share_a_job(db):
    for i in range(20):
        add_job(db, "pod6.health", f"k{i}")
    claimed, errors = [], []

    def consume(owner):
        try:
            while True:
                with db.session() as s:
                    j = queue.claim(s, owner, 30)
                if j is None:
                    return
                claimed.append(j.id)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=consume, args=(f"w{i}",)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(claimed) == 20 == len(set(claimed))


def test_failure_is_isolated_retried_then_dead_lettered_and_replayable(db, reg, cfg):
    def boom(_):
        raise ValueError("broken helper")

    reg.helpers["pod2.progress"] = replace(reg.helpers["pod2.progress"], run=boom, max_attempts=2)
    bad = add_job(db, "pod2.progress", "bad", max_attempts=2)
    good = add_job(db, "pod6.health", "good")
    worker = Worker(db, reg, cfg)
    asyncio.run(worker.drain())
    assert job(db, good).status == "succeeded"
    assert job(db, bad).status == "queued" and job(db, bad).run_after > utcnow()
    make_due(db)
    asyncio.run(worker.drain())
    assert job(db, bad).status == "dead" and "broken helper" in job(db, bad).error
    with db.session() as s:
        assert queue.replay(s, bad)
    assert job(db, bad).status == "queued"


def test_jobs_survive_a_crashed_worker(db, reg, cfg):
    jid = add_job(db, "pod6.health", "crash")
    with db.session() as s:
        queue.claim(s, "doomed-worker", -1)  # claimed, then the process "dies"
    with db.session() as s:
        assert queue.recover_expired(s) == 1
    make_due(db)
    asyncio.run(Worker(db, reg, cfg).drain())
    assert job(db, jid).status == "succeeded" and job(db, jid).attempts == 2
    with db.session() as s:
        assert not queue.succeed(s, jid, "doomed-worker", {})  # late result is rejected


def test_timeout_discards_the_late_result(db, reg, cfg):
    def slow(d):
        time.sleep(0.6)
        return reg_health(d)

    reg_health = reg.helpers["pod6.health"].run
    reg.helpers["pod6.health"] = replace(reg.helpers["pod6.health"], run=slow, timeout_seconds=0.2)
    jid = add_job(db, "pod6.health", "slow", max_attempts=1)
    asyncio.run(Worker(db, reg, cfg).drain())
    assert job(db, jid).status == "dead" and "exceeded" in job(db, jid).error


def test_running_job_can_be_cancelled(db, reg, cfg):
    cfg.lease_seconds = 0.3

    def slow(d):
        time.sleep(1)
        return reg_health(d)

    reg_health = reg.helpers["pod6.health"].run
    reg.helpers["pod6.health"] = replace(reg.helpers["pod6.health"], run=slow)
    jid = add_job(db, "pod6.health", "cancel-me")

    async def scenario():
        task = asyncio.create_task(Worker(db, reg, cfg).drain())
        await asyncio.sleep(0.05)
        with db.session() as s:
            queue.cancel(s, jid)
        await task

    asyncio.run(scenario())
    assert job(db, jid).status == "cancelled" and job(db, jid).result is None


def crunch(dedupe="x"):
    return NewEvent(event_type=EventType.EXAM_CRUNCH_MODE, source_pod=8, target_pods=[2, 8], dedupe=dedupe)


def test_events_are_idempotent_fanned_out_and_replayable(db, reg):
    with db.session() as s:
        assert events.emit(s, reg, crunch())
    with db.session() as s:
        assert not events.emit(s, reg, crunch())
    assert count(db, m.Event) == 1 and count(db, m.Job) == 2  # planner + study plan
    with db.session() as s:
        eid = s.scalar(select(m.Event.id))
        assert events.replay(s, reg, eid) == 2


def test_invalid_external_event_is_kept(db, reg):
    with db.session() as s:
        assert events.ingest(s, reg, {"event_type": "NOPE"}) == "rejected"
    assert count(db, m.DeadEvent) == 1 and count(db, m.Event) == 0


def test_approval_gate(db):
    with db.session() as s:
        s.add(task := m.UserTask(title="keep me"))
        s.flush()
        row = approvals.request(s, "delete_data", {"table": "user_tasks", "id": task.id}, "delete")
        rid, digest = row.id, row.payload_hash
    assert count(db, m.UserTask) == 1  # requesting does nothing
    with db.session() as s:
        assert approvals.decide(s, rid, True, "0" * 64) == "payload_mismatch"
    with db.session() as s:
        assert approvals.decide(s, rid, True, digest) == "executed"
    with db.session() as s:
        assert approvals.decide(s, rid, True, digest) == "already_decided"
    assert count(db, m.UserTask) == 0


def test_rejected_expired_and_unintegrated_actions_do_nothing(db):
    with db.session() as s:
        a = approvals.request(s, "send_email", {"to": "x"}, "mail")
        b = approvals.request(s, "delete_data", {"table": "user_tasks", "id": 1}, "d")
        c = approvals.request(s, "delete_data", {"table": "user_tasks", "id": 1}, "d", ttl_hours=-1)
    with db.session() as s:
        assert approvals.decide(s, a.id, True, a.payload_hash) == "failed"
        assert approvals.decide(s, b.id, False, b.payload_hash) == "rejected"
        assert approvals.decide(s, c.id, True, c.payload_hash) == "expired"


def test_pause_and_sleep_window(db, reg, cfg):
    night = utcnow().replace(hour=20, minute=0)  # 01:30 in Asia/Kolkata
    expected_critical = sum(1 for h in reg.helpers.values() if h.every_minutes and h.priority == 0)
    assert tick(db, reg, cfg, night) == expected_critical  # only priority-0 critical checks
    assert tick(db, reg, cfg, night) == 0  # same slot is not scheduled twice
    with db.session() as s:
        set_paused(s, True)
    assert tick(db, reg, cfg, night + timedelta(hours=12)) == 0
