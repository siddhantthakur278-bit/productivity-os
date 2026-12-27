"""Persistent user memory stored in the existing `preferences` table (no migration needed).

Stores:
- `user_memory_facts`: key/value preferences & facts (favourite song, goals, etc.), capped at 50 entries.
- `user_conversation_log`: recent user/agent turns, capped at 30 entries so Gemini remembers context.
"""
import re
from typing import Any

from sqlalchemy.orm import Session

from . import models as m
from .db import utcnow

FACTS_KEY = "user_memory_facts"
LOG_KEY = "user_conversation_log"
MAX_FACTS = 100
MAX_LOG = 100


def _get_pref(s: Session, key: str, default: Any) -> Any:
    row = s.get(m.Preference, key)
    return row.value if row and row.value is not None else default


def _set_pref(s: Session, key: str, value: Any) -> None:
    s.merge(m.Preference(key=key, value=value))


def get_facts(s: Session) -> dict[str, str]:
    raw = _get_pref(s, FACTS_KEY, {})
    return dict(raw) if isinstance(raw, dict) else {}


def save_fact(s: Session, key: str, value: str) -> None:
    clean_k = re.sub(r"\s+", " ", key.strip().lower())[:60]
    clean_v = value.strip()[:200]
    if not clean_k or not clean_v:
        return
    facts = get_facts(s)
    facts[clean_k] = clean_v
    if len(facts) > MAX_FACTS:
        for old_k in list(facts.keys())[:-MAX_FACTS]:
            del facts[old_k]
    _set_pref(s, FACTS_KEY, facts)


def find_fact(s: Session, query_key: str) -> tuple[str, str] | None:
    needle = query_key.strip().lower()
    if not needle:
        return None
    facts = get_facts(s)
    if needle in facts:
        return needle, facts[needle]
    for k, v in facts.items():
        if needle in k or k in needle:
            return k, v
    return None


def get_recent_turns(s: Session, limit: int = 10) -> list[dict[str, Any]]:
    raw = _get_pref(s, LOG_KEY, [])
    if not isinstance(raw, list):
        return []
    return raw[-limit:]


def append_turn(s: Session, role: str, text: str, pod_id: int = 6) -> None:
    turns = get_recent_turns(s, limit=MAX_LOG)
    turns.append({
        "t": utcnow().isoformat(),
        "role": role,
        "pod_id": pod_id,
        "text": str(text).strip()[:400],
    })
    _set_pref(s, LOG_KEY, turns[-MAX_LOG:])


def memory_context(s: Session) -> dict[str, Any]:
    return {
        "saved_facts": get_facts(s),
        "recent_conversation": [
            {"role": t.get("role"), "text": t.get("text")}
            for t in get_recent_turns(s, limit=12)
        ],
    }
