"""Safe natural-language command router (rules-first + optional Gemini fallback).

Security rules:
- Only allowlisted, typed intents can be executed. No shell execution.
- Sensitive actions (such as deleting tasks) ALWAYS go through `app/approvals.py`.
- Untrusted command text is bounded and schema-validated when sent to Gemini.
"""
import re
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import approvals, models as m
from .config import Settings
from .integrations.gmail import sync_gmail
from .integrations.live_sync import sync_codeforces, sync_github
from .llm import BudgetExceededError, ProviderUnavailableError, build_gateway
from .registry import Registry
from .state import set_paused

IntentName = Literal[
    "add_task",
    "request_delete_task",
    "pause",
    "resume",
    "sync_github",
    "sync_codeforces",
    "sync_gmail",
    "select_pod",
    "brief",
    "status",
    "unknown",
]


class ParsedCommand(BaseModel):
    intent: IntentName
    pod_id: int = Field(default=6, ge=1, le=20)
    argument: str = Field(default="", max_length=200)
    reply: str = Field(default="", max_length=240)


def _rules_parse(text: str) -> ParsedCommand | None:
    raw = text.strip()
    low = raw.lower()
    if not low:
        return ParsedCommand(intent="unknown", pod_id=6, reply="Say a command like brief, pause, sync mail, or add task.")
    if re.search(r"\b(pause|stop automation|freeze)\b", low):
        return ParsedCommand(intent="pause", pod_id=6, reply="Pausing automation now.")
    if re.search(r"\b(resume|start automation|unpause)\b", low):
        return ParsedCommand(intent="resume", pod_id=6, reply="Resuming automation now.")
    if re.search(r"\b(sync|check|fetch)\b.*\b(mail|email|gmail|inbox)\b", low):
        return ParsedCommand(intent="sync_gmail", pod_id=1, reply="Syncing your Gmail inbox read-only.")
    if re.search(r"\b(sync|check|fetch)\b.*\b(github|repo|repos)\b", low):
        return ParsedCommand(intent="sync_github", pod_id=3, reply="Syncing your GitHub repositories.")
    if re.search(r"\b(sync|check|fetch)\b.*\b(codeforces|cp|contest|contests)\b", low):
        return ParsedCommand(intent="sync_codeforces", pod_id=4, reply="Syncing Codeforces submissions and contests.")
    if re.search(r"\b(brief|briefing|summary|status report|update me)\b", low):
        return ParsedCommand(intent="brief", pod_id=7, reply="Preparing your briefing.")
    m_pod = re.search(r"\b(?:open|show|inspect|go to|select)?\s*pod\s*(\d{1,2})\b", low)
    if m_pod:
        pid = int(m_pod.group(1))
        if 1 <= pid <= 20:
            return ParsedCommand(intent="select_pod", pod_id=pid, argument=str(pid), reply=f"Pod {pid} online and ready.")
    m_add = re.match(r"^(?:add(?:\s+a)?\s+task(?:\s+to)?|remind\s+me\s+to|create\s+task)\s+(.+)$", raw, re.I)
    if m_add:
        title = m_add.group(1).strip()[:200]
        return ParsedCommand(intent="add_task", pod_id=2, argument=title, reply=f"Added task: {title}.")
    m_del = re.match(r"^(?:delete|remove)\s+(?:the\s+)?task\s+(.+)$", raw, re.I)
    if m_del:
        target = m_del.group(1).strip()[:200]
        return ParsedCommand(
            intent="request_delete_task",
            pod_id=2,
            argument=target,
            reply=f"Delete requires your approval for: {target}.",
        )
    if re.search(r"\b(health|status|how are you|systems)\b", low):
        return ParsedCommand(intent="status", pod_id=6, reply="All core systems are online.")
    return None


def parse_command(s: Session, cfg: Settings, text: str) -> ParsedCommand:
    direct = _rules_parse(text)
    if direct is not None:
        return direct
    gw = build_gateway(cfg)
    if not gw.providers:
        return ParsedCommand(
            intent="unknown",
            pod_id=6,
            reply="I didn't recognize that command. Try add task, sync mail, sync github, pause, or pod 1-20.",
        )
    try:
        res = gw.complete(
            s,
            task="hud.command",
            schema=ParsedCommand,
            prompt=(
                "Map the user's request to one allowlisted intent: "
                "add_task, request_delete_task, pause, resume, sync_github, sync_codeforces, "
                "sync_gmail, select_pod, brief, status, or unknown. "
                "Set pod_id (1-20) to the relevant domain pod, argument to the task title or pod number, "
                "and reply to one short spoken sentence as that pod's lead agent. "
                "Never pretend to execute shell commands, send emails, pay money, or delete without approval."
            ),
            input_data={"command": text[:300]},
            priority=2,
            max_tokens=180,
        )
        return res.data
    except (BudgetExceededError, ProviderUnavailableError):
        return ParsedCommand(
            intent="unknown",
            pod_id=6,
            reply="AI router is unavailable right now. Use direct commands like add, sync, pause, brief, or pod.",
        )


def execute_command(s: Session, cfg: Settings, reg: Registry, text: str) -> dict[str, Any]:
    parsed = parse_command(s, cfg, text)
    intent = parsed.intent
    executed = False
    requires_approval = False
    reply = parsed.reply

    if intent == "pause":
        set_paused(s, True)
        executed = True
    elif intent == "resume":
        set_paused(s, False)
        executed = True
    elif intent == "add_task" and parsed.argument:
        s.add(m.UserTask(title=parsed.argument[:200]))
        executed = True
    elif intent == "request_delete_task" and parsed.argument:
        needle = parsed.argument.lower()
        task = next(
            (t for t in s.scalars(select(m.UserTask).where(m.UserTask.done.is_(False)))
             if needle in t.title.lower() or str(t.id) == needle),
            None,
        )
        if task is None:
            reply = f"No open task matched '{parsed.argument}'."
        else:
            approvals.request(
                s,
                "delete_data",
                {"table": "user_tasks", "id": task.id},
                f"Delete task: {task.title}",
            )
            requires_approval = True
            reply = f"Approval requested to delete task: {task.title}."
    elif intent == "sync_github":
        try:
            r = sync_github(s, cfg)
            executed = True
            reply = f"GitHub synced: {r['repos_checked']} repositories checked, {r['stale_count']} stale."
        except Exception as exc:
            reply = f"GitHub sync failed: {exc}"
    elif intent == "sync_codeforces":
        try:
            r = sync_codeforces(s, cfg)
            executed = True
            reply = f"Codeforces synced: {r['submissions_received']} submissions, {r['upcoming_contests']} contests."
        except Exception as exc:
            reply = f"Codeforces sync failed: {exc}"
    elif intent == "sync_gmail":
        try:
            r = sync_gmail(s, cfg, reg, max_results=10)
            executed = True
            reply = f"Gmail synced: {r['new_stored']} new emails, {r['events_emitted']} events emitted."
        except Exception as exc:
            reply = f"Gmail sync failed: {exc}"
    elif intent in ("select_pod", "brief", "status"):
        executed = True

    return {
        "intent": intent,
        "pod_id": parsed.pod_id,
        "argument": parsed.argument,
        "reply": reply,
        "executed": executed,
        "requires_approval": requires_approval,
    }
