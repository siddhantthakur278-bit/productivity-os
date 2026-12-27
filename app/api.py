import hmac
import html
from datetime import date
from typing import Annotated, Literal

import psutil
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from . import approvals, briefings, commands, events, llm, memory, models as m, notifications, queue
from .llm import BudgetExceededError, ProviderUnavailableError, build_gateway
from .schemas import EventType, NewEvent
from .security import wrap_untrusted
from .integrations import IntegrationError
from .integrations.gmail import (
    GMAIL_READONLY_SCOPE,
    build_auth_url,
    exchange_code_for_tokens,
    gmail_status,
    make_oauth_state,
    sync_gmail,
    verify_oauth_state,
)
from .integrations.live_sync import sync_codeforces, sync_github
from .config import Settings
from .db import Database, utcnow
from .pods import build_registry
from .state import is_paused, set_paused


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskIn(In):
    title: str = Field(min_length=1, max_length=200)
    kind: str = Field("task", pattern="^(task|idea)$")
    due_at: AwareDatetime | None = None
    estimate_minutes: int = Field(60, ge=5, le=2400)
    importance: int = Field(3, ge=1, le=5)
    effort: int = Field(3, ge=1, le=5)


class CourseIn(In):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    required_percent: int = Field(75, ge=0, le=100)


class AttendanceIn(In):
    course_id: int
    session_date: date
    session_no: int = Field(1, ge=1, le=20)
    present: bool


class AssignmentIn(In):
    course_id: int
    title: str = Field(min_length=1, max_length=200)
    due_at: AwareDatetime


class ExamIn(In):
    course_id: int
    title: str = Field(min_length=1, max_length=120)
    starts_at: AwareDatetime


class Decision(In):
    approve: bool
    payload_hash: str


class Pause(In):
    paused: bool


class CommandIn(In):
    text: str = Field(min_length=1, max_length=400)


def row(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def create_app(cfg: Settings | None = None) -> FastAPI:
    cfg = cfg or Settings()
    if len(cfg.api_token) < 16:
        raise RuntimeError("Set API_TOKEN to a random value of at least 16 characters")
    db, reg = Database(cfg.database_url), build_registry()

    def auth(authorization: Annotated[str, Header()] = ""):
        if not hmac.compare_digest(authorization.encode(), f"Bearer {cfg.api_token}".encode()):
            raise HTTPException(401, "invalid token")

    app = FastAPI(title="Productivity OS", version="0.1.0")
    guard = [Depends(auth)]

    @app.get("/health")
    def health():
        with db.session() as s:
            s.execute(text("select 1"))
        return {"status": "ok"}

    def add(obj):
        try:
            with db.session() as s:
                s.add(obj)
                s.flush()
                return row(obj)
        except IntegrityError:
            raise HTTPException(409, "duplicate, or the referenced record does not exist")

    @app.post("/tasks", status_code=201, dependencies=guard)
    def add_task(body: TaskIn):
        return add(m.UserTask(**body.model_dump()))

    @app.post("/tasks/{task_id}/done", dependencies=guard)
    def done(task_id: int):
        with db.session() as s:
            task = s.get(m.UserTask, task_id)
            if not task:
                raise HTTPException(404)
            task.done, task.completed_at = True, task.completed_at or utcnow()
            return row(task)

    @app.delete("/tasks/{task_id}", status_code=202, dependencies=guard)
    def delete_task(task_id: int):
        with db.session() as s:
            task = s.get(m.UserTask, task_id)
            if not task:
                raise HTTPException(404)
            return row(approvals.request(s, "delete_data", {"table": "user_tasks", "id": task_id},
                                         f"Delete task: {task.title}"))

    @app.post("/courses", status_code=201, dependencies=guard)
    def add_course(body: CourseIn):
        return add(m.Course(**body.model_dump()))

    @app.post("/attendance", status_code=201, dependencies=guard)
    def add_attendance(body: AttendanceIn):
        return add(m.Attendance(**body.model_dump()))

    @app.post("/assignments", status_code=201, dependencies=guard)
    def add_assignment(body: AssignmentIn):
        return add(m.Assignment(**body.model_dump()))

    @app.post("/assignments/{assignment_id}/submitted", dependencies=guard)
    def submitted(assignment_id: int):
        with db.session() as s:
            a = s.get(m.Assignment, assignment_id)
            if not a:
                raise HTTPException(404)
            a.submitted = True
            return row(a)

    @app.post("/exams", status_code=201, dependencies=guard)
    def add_exam(body: ExamIn):
        return add(m.Exam(**body.model_dump()))

    @app.get("/overview", dependencies=guard)
    def overview():
        with db.session() as s:
            def latest(agent):
                job = s.scalars(select(m.Job).where(m.Job.agent_id == agent, m.Job.status == "succeeded")
                                .order_by(m.Job.finished_at.desc()).limit(1)).first()
                return job.result if job else None

            blocks = s.execute(select(m.ScheduleBlock, m.UserTask.title).join(m.UserTask)
                               .where(m.ScheduleBlock.ends_at > utcnow(), m.UserTask.done.is_(False))
                               .order_by(m.ScheduleBlock.starts_at).limit(30)).all()
            return {
                "paused": is_paused(s),
                "agents": {"leads": len(reg.leads), "helpers": len(reg.helpers), "total": reg.agent_count},
                "memory_percent": psutil.virtual_memory().percent,
                "disk_percent": psutil.disk_usage(".").percent,
                "jobs": dict(s.execute(select(m.Job.status, func.count()).group_by(m.Job.status)).all()),
                "tasks": [row(t) for t in s.scalars(select(m.UserTask).where(m.UserTask.done.is_(False))
                                                    .order_by(m.UserTask.due_at, m.UserTask.id).limit(50))],
                "schedule": [{**row(b), "title": t} for b, t in blocks],
                "attendance": latest("pod8.attendance"),
                "conflicts": latest("pod2.conflicts"),
                "approvals": [row(a) for a in s.scalars(select(m.Approval).where(m.Approval.status == "pending"))],
                "events": [row(e) for e in s.scalars(select(m.Event).order_by(m.Event.created_at.desc()).limit(10))],
                "dead_jobs": [row(j) for j in s.scalars(select(m.Job).where(m.Job.status == "dead").limit(20))],
            }

    @app.get("/agents", dependencies=guard)
    def agents():
        with db.session() as s:
            return [row(a) for a in s.scalars(select(m.Agent).order_by(m.Agent.id))]

    @app.get("/briefings", dependencies=guard)
    def get_briefings():
        with db.session() as s:
            return briefings.generate_briefings(s)

    @app.get("/budget", dependencies=guard)
    def get_budget():
        with db.session() as s:
            return llm.budget_status(s, cfg)

    @app.get("/llm/status", dependencies=guard)
    def get_llm_status():
        gw = build_gateway(cfg)
        with db.session() as s:
            return {
                "configured": bool(gw.providers),
                "providers": [{"name": p.name, "model": p.model} for p in gw.providers],
                "budget": llm.budget_status(s, cfg),
            }

    class EmailClassOut(BaseModel):
        category: Literal["interview", "deadline", "security", "newsletter", "other"]
        summary: str = Field(max_length=160)

    @app.post("/llm/classify-emails", dependencies=guard)
    def classify_ambiguous_emails(limit: int = 10):
        gw = build_gateway(cfg)
        if not gw.providers:
            raise HTTPException(400, "GEMINI_API_KEY is not configured")
        updated = 0
        emitted = 0
        categories: dict[str, int] = {}
        try:
            with db.session() as s:
                rows = s.scalars(
                    select(m.EmailItem)
                    .where(m.EmailItem.category == "ambiguous")
                    .order_by(m.EmailItem.received_at.desc())
                    .limit(max(1, min(limit, 25)))
                ).all()
                for item in rows:
                    wrapped = wrap_untrusted("email", item.summary or "", max_chars=500)
                    res = gw.complete(
                        s,
                        task="pod1.classify",
                        schema=EmailClassOut,
                        prompt=(
                            "Classify this email summary into one category: "
                            "interview, deadline, security, newsletter, or other. "
                            "Return a concise 1-line summary."
                        ),
                        input_data={"subject_or_summary": wrapped["content"], "flagged": wrapped["flagged"]},
                        priority=5,
                        max_tokens=200,
                    )
                    item.category = res.data.category
                    item.summary = res.data.summary or item.summary
                    categories[res.data.category] = categories.get(res.data.category, 0) + 1
                    updated += 1
                    if res.data.category == "interview":
                        events.emit(s, reg, NewEvent(
                            event_type=EventType.INTERVIEW_DETECTED,
                            source_pod=1,
                            target_pods=[5, 7, 13],
                            priority="high",
                            payload={"provider_id": item.provider_id, "summary": item.summary},
                            dedupe=f"email:interview:{item.provider_id}",
                        ))
                        emitted += 1
                    elif res.data.category == "deadline":
                        events.emit(s, reg, NewEvent(
                            event_type=EventType.DEADLINE_APPROACHING,
                            source_pod=1,
                            target_pods=[6, 20],
                            priority="normal",
                            payload={"provider_id": item.provider_id, "summary": item.summary},
                            dedupe=f"email:deadline:{item.provider_id}",
                        ))
                        emitted += 1
        except BudgetExceededError as exc:
            raise HTTPException(429, str(exc))
        except ProviderUnavailableError as exc:
            raise HTTPException(502, str(exc))
        if categories.get("interview"):
            notifications.dispatch_alert(
                cfg,
                f"INTERVIEW_DETECTED ({categories['interview']})",
                "New interview email classified by Gemini.",
                priority="high",
            )
        if categories.get("security"):
            notifications.dispatch_alert(
                cfg,
                f"Security email alert ({categories['security']})",
                "Security-related email(s) detected in Gmail sync.",
                priority="high",
            )
        return {"classified": updated, "categories": categories, "events_emitted": emitted}

    @app.get("/alerts/status", dependencies=guard)
    def get_alerts_status():
        return notifications.alerts_status(cfg)

    @app.post("/alerts/test", dependencies=guard)
    def send_test_alert():
        return notifications.dispatch_alert(
            cfg,
            "Test alert",
            "Productivity OS outbound notifications are connected.",
            priority="normal",
        )

    @app.post("/command", dependencies=guard)
    def run_command(body: CommandIn):
        with db.session() as s:
            return commands.execute_command(s, cfg, reg, body.text)

    @app.get("/memory", dependencies=guard)
    def get_memory(limit: int = 30):
        with db.session() as s:
            return {
                "facts": memory.get_facts(s),
                "conversation": memory.get_recent_turns(s, limit=max(1, min(limit, 100))),
            }

    @app.post("/sync/github", dependencies=guard)
    def run_github_sync():
        try:
            with db.session() as s:
                return sync_github(s, cfg)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except IntegrationError as exc:
            raise HTTPException(502, str(exc))

    @app.post("/sync/codeforces", dependencies=guard)
    def run_codeforces_sync():
        try:
            with db.session() as s:
                return sync_codeforces(s, cfg)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except IntegrationError as exc:
            raise HTTPException(502, str(exc))

    @app.get("/oauth/google/start", dependencies=guard)
    def google_oauth_start():
        try:
            state = make_oauth_state(cfg.api_token)
            url = build_auth_url(cfg.google_client_id, cfg.google_redirect_uri, state)
            return {"auth_url": url, "redirect_uri": cfg.google_redirect_uri, "scope": GMAIL_READONLY_SCOPE}
        except ValueError as exc:
            raise HTTPException(400, str(exc))

    @app.get("/oauth/google/callback", response_class=HTMLResponse)
    def google_oauth_callback(code: str = "", state: str = "", error: str = ""):
        if error:
            return HTMLResponse(f"<h3>Google OAuth cancelled: {html.escape(error)}</h3>", status_code=400)
        if not verify_oauth_state(cfg.api_token, state):
            return HTMLResponse("<h3>Invalid OAuth state (CSRF check failed).</h3>", status_code=400)
        if not code:
            return HTMLResponse("<h3>Missing authorization code.</h3>", status_code=400)
        try:
            tokens = exchange_code_for_tokens(
                cfg.google_client_id, cfg.google_client_secret, code, cfg.google_redirect_uri
            )
        except (ValueError, IntegrationError) as exc:
            return HTMLResponse(f"<h3>OAuth token exchange failed: {html.escape(str(exc))}</h3>", status_code=502)

        refresh = tokens.get("refresh_token", "")
        if not refresh:
            return HTMLResponse(
                "<h3>Connected, but Google did not return a refresh_token.</h3>"
                "<p>Revoke existing access in your Google Account permissions and retry /oauth/google/start.</p>",
                status_code=200,
            )
        safe_rt = html.escape(str(refresh))
        return HTMLResponse(
            "<h3>Gmail read-only OAuth connected</h3>"
            "<p>Add this line to your local <code>.env</code> and restart the API (never commit it):</p>"
            f"<pre>GOOGLE_REFRESH_TOKEN={safe_rt}</pre>",
            status_code=200,
        )

    @app.get("/sync/gmail/status", dependencies=guard)
    def get_gmail_status():
        return gmail_status(cfg)

    @app.post("/sync/gmail", dependencies=guard)
    def run_gmail_sync(max_results: int = 20):
        try:
            with db.session() as s:
                return sync_gmail(s, cfg, reg, max_results=max_results)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except IntegrationError as exc:
            raise HTTPException(502, str(exc))

    @app.post("/helpers/{agent_id}/run", status_code=202, dependencies=guard)
    def run_helper(agent_id: str, request: Request):
        h = reg.helpers.get(agent_id)
        if not h:
            raise HTTPException(404)
        key = request.headers.get("Idempotency-Key") or str(utcnow().timestamp())
        with db.session() as s:
            job_id = queue.enqueue(s, h.id, f"manual:{h.id}:{key}"[:160], priority=h.priority,
                                   max_attempts=h.max_attempts)
        return {"job_id": job_id, "duplicate": job_id is None}

    @app.post("/jobs/{job_id}/cancel", dependencies=guard)
    def cancel(job_id: int):
        with db.session() as s:
            status = queue.cancel(s, job_id)
        if status is None:
            raise HTTPException(404)
        return {"status": status}

    @app.post("/jobs/{job_id}/replay", dependencies=guard)
    def replay_job(job_id: int):
        with db.session() as s:
            if not queue.replay(s, job_id):
                raise HTTPException(409, "only dead jobs can be replayed")
        return {"status": "queued"}

    @app.post("/events", status_code=202, dependencies=guard)
    def ingest(body: dict):
        with db.session() as s:
            status = events.ingest(s, reg, body)
        if status == "rejected":
            raise HTTPException(422, "invalid envelope; stored in dead_events")
        return {"status": status}

    @app.post("/events/{event_id}/replay", dependencies=guard)
    def replay_event(event_id: str):
        with db.session() as s:
            count = events.replay(s, reg, event_id)
        if count is None:
            raise HTTPException(404)
        return {"jobs_enqueued": count}

    @app.post("/approvals/{approval_id}/decision", dependencies=guard)
    def decide(approval_id: int, body: Decision):
        with db.session() as s:
            status = approvals.decide(s, approval_id, body.approve, body.payload_hash)
        if status in ("not_found", "already_decided", "payload_mismatch"):
            raise HTTPException(404 if status == "not_found" else 409, status)
        return {"status": status}

    @app.put("/automation", dependencies=guard)
    def pause(body: Pause):
        with db.session() as s:
            set_paused(s, body.paused)
        return {"paused": body.paused}

    return app
