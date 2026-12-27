"""Outbound alert notifications via Discord webhook and/or Telegram Bot API.

Security and reliability guarantees:
- Never raises inside core automation paths; failures are reported in the return dict.
- Never echoes webhook URLs, bot tokens, or secrets in logs or error messages.
- No database transaction is held open while sending HTTP requests.
"""
from typing import Any

import httpx

from .config import Settings


def alerts_status(cfg: Settings) -> dict[str, bool]:
    discord = bool(cfg.discord_webhook_url)
    telegram = bool(cfg.telegram_bot_token and cfg.telegram_chat_id)
    return {
        "discord_configured": discord,
        "telegram_configured": telegram,
        "any_configured": discord or telegram,
    }


def _send_discord(
    webhook_url: str,
    text: str,
    *,
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> None:
    with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
        resp = client.post(webhook_url, json={"content": text[:1900]})
    if resp.status_code >= 400:
        raise RuntimeError(f"discord HTTP {resp.status_code}")


def _send_telegram(
    bot_token: str,
    chat_id: str,
    text: str,
    *,
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
        resp = client.post(url, json={"chat_id": chat_id, "text": text[:3900]})
    if resp.status_code >= 400:
        raise RuntimeError(f"telegram HTTP {resp.status_code}")


def dispatch_alert(
    cfg: Settings,
    title: str,
    detail: str = "",
    *,
    priority: str = "high",
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    status = alerts_status(cfg)
    if not status["any_configured"]:
        return {"configured": False, "sent": [], "failed": []}

    tag = priority.upper()
    text = f"[{tag}] Productivity OS — {title}"
    if detail:
        text += f"\n{detail}"

    sent: list[str] = []
    failed: list[dict[str, str]] = []

    if status["discord_configured"]:
        try:
            _send_discord(cfg.discord_webhook_url, text, timeout_seconds=timeout_seconds, transport=transport)
            sent.append("discord")
        except Exception as exc:
            failed.append({"channel": "discord", "error": type(exc).__name__ if "discord HTTP" not in str(exc) else str(exc)})

    if status["telegram_configured"]:
        try:
            _send_telegram(
                cfg.telegram_bot_token,
                cfg.telegram_chat_id,
                text,
                timeout_seconds=timeout_seconds,
                transport=transport,
            )
            sent.append("telegram")
        except Exception as exc:
            failed.append({"channel": "telegram", "error": type(exc).__name__ if "telegram HTTP" not in str(exc) else str(exc)})

    return {"configured": True, "sent": sent, "failed": failed}
