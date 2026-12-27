"""Full relational schema. Tables marked (later) are defined now but not used until their pod ships."""
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, Numeric,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, UTCDateTime, utcnow

PK = lambda: mapped_column(Integer, primary_key=True)
Created = lambda: mapped_column(UTCDateTime, default=utcnow)


class Pod(Base):
    __tablename__ = "pods"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    tier: Mapped[int] = mapped_column(Integer)


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    pod_id: Mapped[int] = mapped_column(ForeignKey("pods.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    config: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (CheckConstraint("kind in ('lead','helper')", name="ck_agent_kind"),)


class Job(Base):
    """The durable task queue."""
    __tablename__ = "jobs"
    id: Mapped[int] = PK()
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    priority: Mapped[int] = mapped_column(Integer, default=5)  # 0 = critical
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = Created()
    lease_owner: Mapped[str | None] = mapped_column(String(64))
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = Created()
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    __table_args__ = (
        Index("ix_jobs_claim", "status", "priority", "run_after"),
        CheckConstraint("status in ('queued','running','succeeded','dead','cancelled')", name="ck_job_status"),
    )


class ExecutionLog(Base):
    __tablename__ = "execution_logs"
    id: Mapped[int] = PK()
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(String(80), index=True)
    attempt: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(12))
    duration_ms: Mapped[int] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = Created()


class Event(Base):
    __tablename__ = "events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    source_pod: Mapped[int] = mapped_column(Integer)
    target_pods: Mapped[list] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    payload: Mapped[dict] = mapped_column(JSON)
    priority: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(16), default="dispatched")
    replay_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = Created()


class DeadEvent(Base):
    __tablename__ = "dead_events"
    id: Mapped[int] = PK()
    raw: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = Created()


class Preference(Base):
    __tablename__ = "preferences"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class UserTask(Base):
    __tablename__ = "user_tasks"
    id: Mapped[int] = PK()
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(12), default="task")  # task | study | idea
    source_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    estimate_minutes: Mapped[int] = mapped_column(Integer, default=60)
    importance: Mapped[int] = mapped_column(Integer, default=3)
    effort: Mapped[int] = mapped_column(Integer, default=3)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = Created()


class ScheduleBlock(Base):
    __tablename__ = "schedule_blocks"
    id: Mapped[int] = PK()
    task_id: Mapped[int] = mapped_column(ForeignKey("user_tasks.id", ondelete="CASCADE"), index=True)
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = PK()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    required_percent: Mapped[int] = mapped_column(Integer, default=75)


class Attendance(Base):
    __tablename__ = "attendance"
    id: Mapped[int] = PK()
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    session_date: Mapped[date] = mapped_column(Date)
    session_no: Mapped[int] = mapped_column(Integer, default=1)
    present: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (UniqueConstraint("course_id", "session_date", "session_no"),)


class Assignment(Base):
    __tablename__ = "assignments"
    id: Mapped[int] = PK()
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    due_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("course_id", "title"),)


class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[int] = PK()
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    __table_args__ = (UniqueConstraint("course_id", "title"),)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = PK()
    action: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    payload_hash: Mapped[str] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    outcome: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = Created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = PK()
    action: Mapped[str] = mapped_column(String(60), index=True)
    detail: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = Created()


class LLMUsage(Base):
    __tablename__ = "llm_usage"
    id: Mapped[int] = PK()
    task: Mapped[str] = mapped_column(String(80), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))
    request_hash: Mapped[str] = mapped_column(String(64), index=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="ok", index=True)
    response_json: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = Created()
    __table_args__ = (
        Index("ix_llm_usage_created_status", "created_at", "status"),
    )


class SyncCursor(Base):
    __tablename__ = "sync_cursors"
    source: Mapped[str] = mapped_column(String(120), primary_key=True)
    cursor: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


# ---------------------------------------------------------------- (later) phases

class EmailItem(Base):
    __tablename__ = "email_items"
    id: Mapped[int] = PK()
    provider_id: Mapped[str] = mapped_column(String(128), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str | None] = mapped_column(String(30))
    summary: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[int] = PK()
    url_hash: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = PK()
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20))


class CPSubmission(Base):
    __tablename__ = "cp_submissions"
    id: Mapped[int] = PK()
    platform: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(40))
    verdict: Mapped[str] = mapped_column(String(30))
    rating: Mapped[int | None] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint("platform", "external_id"),)


class RepoHealth(Base):
    __tablename__ = "repo_health"
    id: Mapped[int] = PK()
    repo: Mapped[str] = mapped_column(String(160))
    commit_sha: Mapped[str] = mapped_column(String(40))
    report: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("repo", "commit_sha"),)


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"
    id: Mapped[int] = PK()
    content_hash: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)


class Flashcard(Base):
    __tablename__ = "flashcards"
    id: Mapped[int] = PK()
    item_id: Mapped[int] = mapped_column(ForeignKey("knowledge_items.id", ondelete="CASCADE"), index=True)
    front: Mapped[str] = mapped_column(Text)
    back: Mapped[str] = mapped_column(Text)
    next_review: Mapped[date] = mapped_column(Date, index=True)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[int] = PK()
    source_hash: Mapped[str] = mapped_column(String(64), unique=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    category: Mapped[str] = mapped_column(String(40))
    spent_on: Mapped[date] = mapped_column(Date, index=True)


class SecurityAlert(Base):
    __tablename__ = "security_alerts"
    id: Mapped[int] = PK()
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    severity: Mapped[str] = mapped_column(String(10))
    detail: Mapped[dict] = mapped_column(JSON)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


class OKR(Base):
    __tablename__ = "weekly_okrs"
    id: Mapped[int] = PK()
    week_start: Mapped[date] = mapped_column(Date)
    objective: Mapped[str] = mapped_column(String(200))
    progress_percent: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("week_start", "objective"),)


class VoiceBriefing(Base):
    __tablename__ = "voice_briefings"
    id: Mapped[int] = PK()
    pod_id: Mapped[int] = mapped_column(ForeignKey("pods.id"))
    text_hash: Mapped[str] = mapped_column(String(64), unique=True)
    audio_path: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = Created()
