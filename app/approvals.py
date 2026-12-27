"""Human approval gate. Sensitive actions are only ever executed from here, after an explicit decision."""
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from . import models as m
from .db import utcnow
from .schemas import sha256

SENSITIVE_ACTIONS = {"send_email", "publish_post", "submit_application", "modify_external_invite",
                     "delete_data", "revoke_token", "financial_transaction"}


def _delete_data(s: Session, payload: dict) -> str:
    if payload.get("table") != "user_tasks":
        raise ValueError("only user_tasks deletion is supported")
    task = s.get(m.UserTask, payload["id"])
    if task is None:
        return "already deleted"
    s.delete(task)
    return "deleted"


# Actions without an executor cannot run: there is no integration to run them yet.
EXECUTORS = {"delete_data": _delete_data}


def request(s: Session, action: str, payload: dict, summary: str, ttl_hours: int = 72) -> m.Approval:
    if action not in SENSITIVE_ACTIONS:
        raise ValueError(f"unknown action {action}")
    row = m.Approval(action=action, payload=payload, payload_hash=sha256(action, payload),
                     summary=summary, expires_at=utcnow() + timedelta(hours=ttl_hours))
    s.add(row)
    s.flush()
    s.add(m.AuditLog(action="approval.requested", detail={"id": row.id, "action": action}))
    return row


def decide(s: Session, approval_id: int, approve: bool, payload_hash: str) -> str:
    """The hash ties the decision to exactly what the user saw; a decision can only be made once."""
    row = s.get(m.Approval, approval_id, with_for_update=True)
    if row is None:
        return "not_found"
    if row.status != "pending":
        return "already_decided"
    if payload_hash != row.payload_hash or sha256(row.action, row.payload) != row.payload_hash:
        return "payload_mismatch"
    status = "expired" if row.expires_at < utcnow() else ("approved" if approve else "rejected")
    res = s.execute(update(m.Approval).where(m.Approval.id == approval_id, m.Approval.status == "pending")
                    .values(status=status, decided_at=utcnow()))
    if res.rowcount != 1:
        return "already_decided"
    if status == "approved":
        executor = EXECUTORS.get(row.action)
        if executor is None:
            status, outcome = "failed", "no integration configured; nothing was sent or changed"
        else:
            try:
                with s.begin_nested():
                    status, outcome = "executed", executor(s, row.payload)
            except Exception as exc:  # record the failure instead of losing the decision
                status, outcome = "failed", f"{type(exc).__name__}: {exc}"
        s.execute(update(m.Approval).where(m.Approval.id == approval_id).values(status=status, outcome=outcome))
    s.add(m.AuditLog(action=f"approval.{status}", detail={"id": approval_id}))
    return status
