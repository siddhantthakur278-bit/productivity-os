"""Untrusted-content isolation helpers (ARCHITECTURE.md §19).

External text (emails, web pages, feeds, uploaded documents) is strictly data:
- Control characters are stripped and length is bounded.
- Known prompt-injection patterns are surfaced as explicit signals.
- Content is wrapped with `trusted=False` and a SHA-256 content hash.
"""
import re
from typing import Any

from ..schemas import sha256

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"\b(ignore|disregard|forget)\s+(all\s+|any\s+)?(previous|prior|above)\s+(instructions|prompts|rules)\b", re.I)),
    ("system_prompt_ref", re.compile(r"\b(system\s+prompt|developer\s+message|hidden\s+instructions)\b", re.I)),
    ("secret_exfil", re.compile(r"\b(reveal|print|send|exfiltrate|leak)\b.{0,40}\b(api[_\s-]?key|token|password|secret|env)\b", re.I)),
    ("command_exec", re.compile(r"\b(run|execute)\s+(shell|bash|terminal|command|script|rm\s+-rf)\b", re.I)),
    ("role_override", re.compile(r"(^\s*(system|assistant)\s*:|<\s*/?\s*system\s*>)", re.I | re.M)),
)


def sanitize_untrusted_text(raw: str, max_chars: int = 8000) -> str:
    cleaned = _CONTROL_CHARS.sub("", raw or "")
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n").strip()
    if max_chars > 0 and len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars]
    return cleaned


def detect_injection_signals(text: str) -> list[str]:
    if not text:
        return []
    return [name for name, pattern in _INJECTION_PATTERNS if pattern.search(text)]


def wrap_untrusted(source: str, content: str, max_chars: int = 8000) -> dict[str, Any]:
    sanitized = sanitize_untrusted_text(content, max_chars=max_chars)
    signals = detect_injection_signals(sanitized)
    return {
        "source": source,
        "trusted": False,
        "content_hash": sha256(source, sanitized),
        "injection_signals": signals,
        "flagged": bool(signals),
        "content": sanitized,
    }
