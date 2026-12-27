"""Deterministic text briefings for Phase 1 Lead Agents (Pods 2, 6, 8)."""
from datetime import datetime, timedelta
from typing import Any

import psutil
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as m
from .db import utcnow
from .state import is_paused


def _pod6_briefing(s: Session, now: datetime) -> dict[str, Any]:
    job_counts = dict(s.execute(select(m.Job.status, func.count()).group_by(m.Job.status)).all())
    dead = job_counts.get("dead", 0)
    queued = job_counts.get("queued", 0)
    running = job_counts.get("running", 0)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage(".").percent
    paused = is_paused(s)
    pending_approvals = s.scalar(select(func.count()).select_from(m.Approval).where(m.Approval.status == "pending")) or 0

    lines = [
        f"Automation is {'PAUSED' if paused else 'active'}. Queue: {queued} queued, {running} running, {dead} dead.",
        f"Host resources: memory {mem:.0f}%, disk {disk:.0f}%.",
    ]
    if pending_approvals:
        lines.append(f"Action required: {pending_approvals} pending approval(s).")
    if dead:
        lines.append("Review dead jobs in the triage queue before replaying.")
    return {
        "pod_id": 6,
        "agent_id": "pod6.lead",
        "title": "System Supervisor Briefing",
        "summary": " ".join(lines),
        "metrics": {"jobs": job_counts, "memory_percent": mem, "disk_percent": disk,
                    "paused": paused, "pending_approvals": pending_approvals},
        "generated_at": now.isoformat(),
    }


def _pod2_briefing(s: Session, now: datetime) -> dict[str, Any]:
    open_tasks = s.scalars(select(m.UserTask).where(m.UserTask.done.is_(False), m.UserTask.kind != "idea")).all()
    soon_cutoff = now + timedelta(hours=48)
    overdue = [t for t in open_tasks if t.due_at and t.due_at < now]
    due_soon = [t for t in open_tasks if t.due_at and now <= t.due_at <= soon_cutoff]
    next_blocks = s.execute(
        select(m.ScheduleBlock, m.UserTask.title)
        .join(m.UserTask)
        .where(m.ScheduleBlock.ends_at > now, m.UserTask.done.is_(False))
        .order_by(m.ScheduleBlock.starts_at)
        .limit(3)
    ).all()

    lines = [f"{len(open_tasks)} open task(s): {len(overdue)} overdue, {len(due_soon)} due within 48h."]
    if next_blocks:
        first_block, first_title = next_blocks[0]
        lines.append(f"Next block: {first_title} at {first_block.starts_at.isoformat()}.")
    elif open_tasks:
        lines.append("No upcoming schedule blocks found; run pod2.planner to schedule open work.")
    return {
        "pod_id": 2,
        "agent_id": "pod2.lead",
        "title": "Tasks & Schedule Briefing",
        "summary": " ".join(lines),
        "metrics": {"open": len(open_tasks), "overdue": len(overdue), "due_48h": len(due_soon),
                    "upcoming_blocks": len(next_blocks)},
        "generated_at": now.isoformat(),
    }


def _pod8_briefing(s: Session, now: datetime) -> dict[str, Any]:
    courses = s.scalars(select(m.Course).order_by(m.Course.code)).all()
    low_courses: list[str] = []
    for c in courses:
        rows = s.scalars(select(m.Attendance).where(m.Attendance.course_id == c.id)).all()
        if not rows:
            continue
        present = sum(1 for r in rows if r.present)
        pct = present / len(rows) * 100.0
        if pct < c.required_percent:
            low_courses.append(f"{c.code} ({pct:.0f}% < {c.required_percent}%)")

    exam_cutoff = now + timedelta(days=7)
    upcoming_exams = s.scalars(
        select(m.Exam).where(m.Exam.starts_at >= now, m.Exam.starts_at <= exam_cutoff).order_by(m.Exam.starts_at)
    ).all()
    pending_assignments = s.scalar(
        select(func.count()).select_from(m.Assignment).where(m.Assignment.submitted.is_(False))
    ) or 0

    lines = [
        f"Tracking {len(courses)} course(s), {pending_assignments} unsubmitted assignment(s), "
        f"and {len(upcoming_exams)} exam(s) within 7 days."
    ]
    if low_courses:
        lines.append(f"Attendance warning: {', '.join(low_courses)}.")
    elif courses:
        lines.append("All tracked courses meet attendance requirements.")
    return {
        "pod_id": 8,
        "agent_id": "pod8.lead",
        "title": "Academic Briefing",
        "summary": " ".join(lines),
        "metrics": {"courses": len(courses), "low_attendance": low_courses,
                    "upcoming_exams_7d": len(upcoming_exams),
                    "pending_assignments": pending_assignments},
        "generated_at": now.isoformat(),
    }


def generate_briefings(s: Session, now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or utcnow()
    return [
        _pod6_briefing(s, now),
        _pod2_briefing(s, now),
        _pod8_briefing(s, now),
    ]
