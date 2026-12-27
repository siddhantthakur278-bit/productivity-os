from datetime import datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import func, select

from .. import models as m
from ..registry import Helper, LeadConfig, NoParams
from ..schemas import EventType, NewEvent

CRUNCH_DAYS = 7

LEAD = LeadConfig(
    id="pod8.lead", pod_id=8, pod_name="Academic Assistant", tier=2,
    responsibilities=("attendance", "assignments", "exams", "study planning"),
    system_prompt="You summarise the student's academic position using only the supplied data.",
    permitted_tools=("db.academic",), permissions=("read:academic", "write:study_tasks"), voice_id="voice-pod8")


# ---- attendance
class CourseCount(BaseModel):
    code: str
    required_percent: int
    attended: int
    held: int


class AttendanceIn(BaseModel):
    courses: list[CourseCount]


class CourseStatus(CourseCount):
    percent: float | None
    low: bool
    must_attend_next: int | None  # None = the target can no longer be reached
    can_miss_next: int


class AttendanceOut(BaseModel):
    courses: list[CourseStatus]


def attendance_status(c: CourseCount) -> CourseStatus:
    p, a, h = c.required_percent, c.attended, c.held
    low = h > 0 and a * 100 < p * h
    need: int | None = 0
    miss = 0
    if low:
        need = None if p >= 100 else -(-(p * h - 100 * a) // (100 - p))  # integer ceil
    elif p > 0:
        miss = (100 * a - p * h) // p
    return CourseStatus(**c.model_dump(), percent=round(100 * a / h, 2) if h else None,
                        low=low, must_attend_next=need, can_miss_next=miss)


def load_attendance(s, params, now):
    rows = s.execute(
        select(m.Course.code, m.Course.required_percent,
               func.count(m.Attendance.id).filter(m.Attendance.present.is_(True)), func.count(m.Attendance.id))
        .outerjoin(m.Attendance, m.Attendance.course_id == m.Course.id)
        .group_by(m.Course.id).order_by(m.Course.code)).all()
    return AttendanceIn(courses=[CourseCount(code=r[0], required_percent=r[1], attended=r[2], held=r[3]) for r in rows])


def emit_attendance(out: AttendanceOut):
    return [NewEvent(event_type=EventType.ATTENDANCE_LOW, source_pod=8, target_pods=[2], priority="high",
                     payload=c.model_dump(), dedupe=f"{c.code}:{c.attended}/{c.held}")
            for c in out.courses if c.low]


# ---- assignments -> tasks
class Due(BaseModel):
    id: int
    title: str
    due_at: datetime
    submitted: bool


class AssignmentIn(BaseModel):
    assignments: list[Due]


class AssignmentOut(BaseModel):
    open: list[Due]
    submitted_ids: list[int]


def load_assignments(s, params, now):
    rows = s.execute(select(m.Assignment, m.Course.code).join(m.Course)).all()
    return AssignmentIn(assignments=[Due(id=a.id, title=f"{code}: {a.title}", due_at=a.due_at,
                                         submitted=a.submitted) for a, code in rows])


def apply_assignments(s, out: AssignmentOut, now):
    for a in out.open:
        key = f"assignment:{a.id}"
        task = s.scalar(select(m.UserTask).where(m.UserTask.source_key == key))
        if task is None:
            s.add(m.UserTask(title=a.title, due_at=a.due_at, source_key=key, estimate_minutes=120, importance=4))
        else:
            task.title, task.due_at = a.title, a.due_at
    for aid in out.submitted_ids:
        task = s.scalar(select(m.UserTask).where(m.UserTask.source_key == f"assignment:{aid}"))
        if task and not task.done:
            task.done, task.completed_at = True, now


# ---- exam crunch
class ExamInfo(BaseModel):
    id: int
    course: str
    title: str
    starts_at: datetime


class ExamIn(BaseModel):
    now: datetime
    exams: list[ExamInfo]


class CrunchOut(BaseModel):
    crunch: list[ExamInfo]


def load_exams(s, params, now):
    rows = s.execute(select(m.Exam, m.Course.code).join(m.Course).where(m.Exam.starts_at > now)
                     .order_by(m.Exam.starts_at)).all()
    return ExamIn(now=now, exams=[ExamInfo(id=e.id, course=c, title=e.title, starts_at=e.starts_at) for e, c in rows])


def emit_crunch(out: CrunchOut):
    # One event per exam and date, so moving an exam raises a fresh event.
    return [NewEvent(event_type=EventType.EXAM_CRUNCH_MODE, source_pod=8, target_pods=[2, 8], priority="high",
                     payload=e.model_dump(mode="json"), dedupe=f"{e.id}:{e.starts_at.isoformat()}")
            for e in out.crunch]


# ---- study plan
class StudySession(BaseModel):
    source_key: str
    title: str
    due_at: datetime


class StudyOut(BaseModel):
    sessions: list[StudySession]


def study_sessions(data: ExamIn) -> StudyOut:
    out = []
    for e in data.exams:
        left = e.starts_at - data.now
        if left > timedelta(days=CRUNCH_DAYS):
            continue
        for n in range(1, max(1, min(left.days, 5)) + 1):
            due = e.starts_at - timedelta(days=n - 1, hours=1)
            if due > data.now:
                out.append(StudySession(source_key=f"study:{e.id}:{n}", due_at=due,
                                        title=f"Revise {e.course} {e.title} ({n} before exam)"))
    return StudyOut(sessions=out)


def apply_study(s, out: StudyOut, now):
    for x in out.sessions:
        if s.scalar(select(m.UserTask.id).where(m.UserTask.source_key == x.source_key)) is None:
            s.add(m.UserTask(title=x.title, kind="study", source_key=x.source_key, due_at=x.due_at,
                             estimate_minutes=90, importance=5))


HELPERS = [
    Helper("pod8.attendance", 8, "Attendance percentage, classes needed and classes safe to miss",
           AttendanceIn, AttendanceOut, load_attendance,
           lambda d: AttendanceOut(courses=[attendance_status(c) for c in d.courses]),
           emit=emit_attendance, every_minutes=360),
    Helper("pod8.assignments", 8, "Mirror open assignments into the task list", AssignmentIn, AssignmentOut,
           load_assignments, lambda d: AssignmentOut(open=[a for a in d.assignments if not a.submitted],
                                                     submitted_ids=[a.id for a in d.assignments if a.submitted]),
           apply=apply_assignments, every_minutes=30, then=("pod2.planner",)),
    Helper("pod8.exam_crunch", 8, f"Detect exams within {CRUNCH_DAYS} days", ExamIn, CrunchOut, load_exams,
           lambda d: CrunchOut(crunch=[e for e in d.exams if e.starts_at - d.now <= timedelta(days=CRUNCH_DAYS)]),
           emit=emit_crunch, every_minutes=60),
    Helper("pod8.study_plan", 8, "Create revision sessions before an exam", ExamIn, StudyOut, load_exams,
           study_sessions, apply=apply_study, on_events=(EventType.EXAM_CRUNCH_MODE,), priority=2, then=("pod2.planner",)),
]
