"""Read-only Gmail OAuth2 & REST API integration (Pod 1).

Least-privilege guarantees:
- Requests only `gmail.readonly` scope. Never sends, modifies, or deletes email.
- All email text passes through Pod 1's untrusted-content isolation (`wrap_untrusted`).
- Never persists OAuth secrets or refresh tokens in the database.
"""
import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events, models as m
from ..config import Settings
from ..db import utcnow
from ..pods.pod01_email import ClassifyIn, DedupeIn, SyncIn, emit_classify, run_classify, run_dedupe, run_sync
from ..registry import Registry
from .base import IntegrationError, ServiceClient, set_cursor

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"


def make_oauth_state(signing_secret: str) -> str:
    nonce = secrets.token_hex(16)
    sig = hmac.new(signing_secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{nonce}.{sig}"


def verify_oauth_state(signing_secret: str, state: str) -> bool:
    if not state or "." not in state:
        return False
    nonce, sig = state.split(".", 1)
    if not nonce or not sig:
        return False
    expected = hmac.new(signing_secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(sig, expected)


def build_auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    if not client_id:
        raise ValueError("GOOGLE_CLIENT_ID is not configured")
    query = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_READONLY_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    return f"{GOOGLE_AUTH_URL}?{query}"


def exchange_code_for_tokens(
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
    *,
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    if not client_id or not client_secret:
        raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are required")
    with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    if resp.status_code >= 400:
        raise IntegrationError(f"google_oauth: token exchange failed (HTTP {resp.status_code})")
    return resp.json()


def refresh_access_token(
    client_id: str,
    client_secret: str,
    refresh_token: str,
    *,
    timeout_seconds: float = 10.0,
    transport: httpx.BaseTransport | None = None,
) -> str:
    if not client_id or not client_secret or not refresh_token:
        raise ValueError("GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REFRESH_TOKEN are required")
    with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
            },
        )
    if resp.status_code >= 400:
        raise IntegrationError(f"google_oauth: token refresh failed (HTTP {resp.status_code})")
    token = resp.json().get("access_token")
    if not token:
        raise IntegrationError("google_oauth: missing access_token in refresh response")
    return str(token)


def _decode_b64url(data: str) -> str:
    padded = data + "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(padded.encode()).decode("utf-8", errors="replace")


def _extract_body(payload: dict[str, Any], snippet: str) -> str:
    mime = str(payload.get("mimeType", ""))
    body_data = (payload.get("body") or {}).get("data")
    if mime == "text/plain" and body_data:
        return _decode_b64url(str(body_data))[:4000]
    for part in payload.get("parts") or []:
        if isinstance(part, dict):
            found = _extract_body(part, "")
            if found:
                return found
    if body_data:
        return _decode_b64url(str(body_data))[:4000]
    return snippet[:4000]


def _parse_received_at(date_header: str, internal_date_ms: str | None) -> datetime:
    if internal_date_ms and str(internal_date_ms).isdigit():
        return datetime.fromtimestamp(int(internal_date_ms) / 1000.0, tz=timezone.utc)
    if date_header:
        try:
            dt = parsedate_to_datetime(date_header)
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except (TypeError, ValueError):
            pass
    return utcnow()


class GmailClient:
    """Read-only Gmail REST API v1 client."""

    def __init__(
        self,
        access_token: str,
        *,
        timeout_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self._http = ServiceClient(
            "gmail",
            GMAIL_API_BASE,
            timeout_seconds=timeout_seconds,
            min_interval_seconds=0.1,
            headers={"Authorization": f"Bearer {access_token}"},
            transport=transport,
        )

    def list_message_ids(self, *, max_results: int = 20, query: str = "") -> list[str]:
        params: dict[str, Any] = {"maxResults": min(max(max_results, 1), 100)}
        if query:
            params["q"] = query
        data = self._http.request_json("GET", "/users/me/messages", params=params)
        messages = data.get("messages") if isinstance(data, dict) else None
        if not messages:
            return []
        return [str(msg["id"]) for msg in messages if isinstance(msg, dict) and msg.get("id")]

    def get_message(self, message_id: str) -> dict[str, Any]:
        raw = self._http.request_json("GET", f"/users/me/messages/{message_id}", params={"format": "full"})
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        headers = {
            str(h.get("name", "")).lower(): str(h.get("value", ""))
            for h in payload.get("headers") or []
            if isinstance(h, dict)
        }
        snippet = str(raw.get("snippet", ""))
        received = _parse_received_at(headers.get("date", ""), raw.get("internalDate"))
        return {
            "id": str(raw.get("id", message_id)),
            "thread_id": str(raw.get("threadId", message_id)),
            "subject": headers.get("subject", ""),
            "sender": headers.get("from", ""),
            "received_at": received.isoformat(),
            "body": _extract_body(payload, snippet),
        }

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "GmailClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def gmail_status(cfg: Settings) -> dict[str, Any]:
    return {
        "scope": GMAIL_READONLY_SCOPE,
        "redirect_uri": cfg.google_redirect_uri,
        "oauth_client_configured": bool(cfg.google_client_id and cfg.google_client_secret),
        "refresh_token_configured": bool(cfg.google_refresh_token),
        "ready": bool(cfg.google_client_id and cfg.google_client_secret and cfg.google_refresh_token),
    }


def sync_gmail(
    s: Session,
    cfg: Settings,
    reg: Registry,
    *,
    max_results: int = 20,
    query: str = "",
    transport: httpx.BaseTransport | None = None,
    token_transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    if not cfg.google_refresh_token:
        raise ValueError(
            "GOOGLE_REFRESH_TOKEN is not configured; complete OAuth via GET /oauth/google/start first"
        )
    access_token = refresh_access_token(
        cfg.google_client_id,
        cfg.google_client_secret,
        cfg.google_refresh_token,
        transport=token_transport,
    )
    now = utcnow()
    fetched: list[dict[str, Any]] = []
    with GmailClient(access_token, transport=transport) as gm:
        for mid in gm.list_message_ids(max_results=max_results, query=query):
            fetched.append(gm.get_message(mid))

    sync_out = run_sync(SyncIn(messages=fetched))
    existing_ids = list(s.scalars(select(m.EmailItem.provider_id)))
    existing_hashes = list(s.scalars(select(m.EmailItem.content_hash)))
    deduped = run_dedupe(DedupeIn(
        existing_ids=existing_ids,
        existing_hashes=existing_hashes,
        messages=[msg.model_dump() for msg in sync_out.messages],
    ))

    classified = run_classify(ClassifyIn(messages=deduped.unique))
    by_pid = {c.provider_id: c for c in classified.classified}
    categories: dict[str, int] = {}
    flagged_count = 0

    for msg in deduped.unique:
        pid = msg["provider_id"]
        cls = by_pid.get(pid)
        cat = cls.category if cls else "ambiguous"
        summary = cls.summary if cls else msg.get("subject", "")[:160]
        if cls and cls.flagged:
            flagged_count += 1
        categories[cat] = categories.get(cat, 0) + 1
        rec_raw = msg.get("received_at") or now.isoformat()
        rec_dt = datetime.fromisoformat(str(rec_raw).replace("Z", "+00:00"))
        if rec_dt.tzinfo is None:
            rec_dt = rec_dt.replace(tzinfo=timezone.utc)
        s.add(m.EmailItem(
            provider_id=pid,
            content_hash=msg["content_hash"],
            category=cat,
            summary=summary,
            received_at=rec_dt,
        ))

    emitted_events = emit_classify(classified)
    for ev in emitted_events:
        events.emit(s, reg, ev)

    set_cursor(s, "gmail:last_sync", now.isoformat())
    return {
        "fetched": len(fetched),
        "new_stored": len(deduped.unique),
        "duplicates_dropped": deduped.duplicates_dropped,
        "flagged_injection_signals": flagged_count,
        "categories": categories,
        "events_emitted": len(emitted_events),
        "synced_at": now.isoformat(),
    }
