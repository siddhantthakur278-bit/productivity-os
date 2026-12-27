"""End to end: an upcoming exam becomes revision tasks and a schedule; low attendance raises an event."""
import asyncio
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import models as m, queue
from app.api import create_app
from app.db import utcnow
from app.pods.pod02_tasks import Block, Item, PlanOut, TasksIn, apply_plan, plan
from app.pods.pod08_academic import CourseCount, attendance_status
from app.scheduler import tick
from app.worker import Worker


@pytest.mark.parametrize("attended,held,need,miss", [
    (6, 10, 6, 0), (9, 12, 0, 0), (10, 10, 0, 3), (0, 0, 0, 0)])
def test_attendance_math(attended, held, need, miss):
    out = attendance_status(CourseCount(code="c", required_percent=75, attended=attended, held=held))
    assert (out.must_attend_next, out.can_miss_next) == (need, miss)


def test_unreachable_target():
    out = attendance_status(CourseCount(code="c", required_percent=100, attended=1, held=2))
    assert out.low and out.must_attend_next is None


def test_planner_never_schedules_past_a_deadline():
    now = datetime(2026, 1, 5, 3, 30, tzinfo=timezone.utc)  # 09:00 IST
    item = dict(kind="task", importance=3, done=False, completed_at=None)
    data = TasksIn(now=now, timezone="Asia/Kolkata", tasks=[
        Item(id=1, title="fits", due_at=now + timedelta(hours=2), minutes=60, **item),
        Item(id=2, title="too big", due_at=now + timedelta(hours=2), minutes=240, **item)])
    out = plan(data)
    assert all(b.ends_at <= now + timedelta(hours=2) for b in out.blocks)
    assert out.unscheduled == ["too big: 180 min do not fit"]


def test_full_workflow_over_the_api(cfg, db, reg):
    client = TestClient(create_app(cfg))
    assert client.get("/overview").status_code == 401
    client.headers["Authorization"] = f"Bearer {cfg.api_token}"
    course = client.post("/courses", json={"code": "CS301", "name": "Operating Systems"}).json()["id"]
    assert client.post("/courses", json={"code": "CS301", "name": "again"}).status_code == 409
    for day, present in enumerate([True, False, False, True], 1):
        client.post("/attendance", json={"course_id": course, "session_date": f"2026-01-0{day}", "present": present})
    soon = (utcnow() + timedelta(days=4)).isoformat()
    client.post("/exams", json={"course_id": course, "title": "Midterm", "starts_at": soon})
    client.post("/assignments", json={"course_id": course, "title": "Lab 2", "due_at": soon})

    worker = Worker(db, reg, cfg)
    noon = utcnow().replace(hour=6, minute=30)  # midday in Asia/Kolkata, so nothing is held for sleep
    tick(db, reg, cfg, noon)
    asyncio.run(worker.drain())  # includes the follow-up jobs raised by events

    view = client.get("/overview").json()
    types = {e["event_type"] for e in view["events"]}
    assert {"EXAM_CRUNCH_MODE", "ATTENDANCE_LOW"} <= types
    titles = [t["title"] for t in view["tasks"]]
    assert "CS301: Lab 2" in titles and any(t.startswith("Revise CS301") for t in titles)
    assert view["schedule"] and view["attendance"]["courses"][0]["must_attend_next"] == 4
    assert not view["dead_jobs"]

    before = len(view["tasks"])
    tick(db, reg, cfg, noon + timedelta(days=1))
    asyncio.run(worker.drain())
    with db.session() as s:
        assert len(s.scalars(select(m.UserTask)).all()) == before  # re-running duplicates nothing


def test_new_study_sessions_are_scheduled_and_parallel_planners_do_not_duplicate(cfg, db, reg):
    with db.session() as s:
        s.add(course := m.Course(code="MA201", name="Probability"))
        s.flush()
        s.add(m.Exam(course_id=course.id, title="Quiz", starts_at=utcnow() + timedelta(days=5)))
    with db.session() as s:
        queue.enqueue(s, "pod8.exam_crunch", "go")
    worker = Worker(db, reg, cfg)
    asyncio.run(worker.drain())

    def scheduled():
        with db.session() as s:
            study = set(s.scalars(select(m.UserTask.id).where(m.UserTask.kind == "study")))
            blocks = s.scalars(select(m.ScheduleBlock)).all()
            return study, blocks

    study, blocks = scheduled()
    assert study and study <= {b.task_id for b in blocks}
    with db.session() as s:
        for i in range(8):
            queue.enqueue(s, "pod2.planner", f"parallel-{i}")
    asyncio.run(worker.drain())
    again = scheduled()[1]
    assert len(again) == len({(b.task_id, b.starts_at) for b in again}) == len(blocks)


def test_overlapping_plan_rewrites_leave_one_copy(cfg, db):
    """Forces the interleaving: a second rewrite starts while the first is still uncommitted."""
    start = utcnow() + timedelta(days=1)
    with db.session() as s:
        s.add(task := m.UserTask(title="t"))
        s.flush()
        tid = task.id
    out = PlanOut(blocks=[Block(task_id=tid, title="t", starts_at=start, ends_at=start + timedelta(hours=1))],
                  unscheduled=[])

    def rewrite():
        with db.session() as s:
            apply_plan(s, out, utcnow())

    rewrite()  # existing rows for both writers to delete
    with db.session() as s:
        apply_plan(s, out, utcnow())
        s.flush()
        second = threading.Thread(target=rewrite)
        second.start()
        time.sleep(0.5)
    second.join()
    with db.session() as s:
        assert len(s.scalars(select(m.ScheduleBlock)).all()) == 1


def test_revision_sessions_stay_spaced_and_leave_earlier_time_free():
    now = datetime(2026, 1, 5, 3, 30, tzinfo=timezone.utc)
    base = dict(importance=3, done=False, completed_at=None, minutes=90)
    study_due = now + timedelta(days=4)
    out = plan(TasksIn(now=now, timezone="Asia/Kolkata", tasks=[
        Item(id=1, title="revise", kind="study", due_at=study_due, **base),
        Item(id=2, title="later work", kind="task", due_at=now + timedelta(days=6), **base)]))
    first = {b.task_id: b for b in reversed(out.blocks)}
    assert first[1].starts_at >= study_due - timedelta(days=1) and first[2].starts_at == now
    assert not out.unscheduled
