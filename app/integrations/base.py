"""Base HTTP integration client with timeouts, rate limiting, exponential backoff, and DB cursors."""
import threading
import time
from typing import Any

import httpx
from sqlalchemy.orm import Session

from .. import models as m


class IntegrationError(RuntimeError):
    """Raised when an external service call fails after retries."""


class RateLimitError(IntegrationError):
    """Raised when an external service returns HTTP 429 after retries."""


def get_cursor(s: Session, source: str) -> str | None:
    row = s.get(m.SyncCursor, source)
    return row.cursor if row else None


def set_cursor(s: Session, source: str, cursor: str) -> None:
    s.merge(m.SyncCursor(source=source, cursor=cursor))


class ServiceClient:
    """Thread-safe HTTP client for one external service.

    Enforces per-request timeouts, a minimum interval between calls, and bounded
    exponential backoff on HTTP 429 / 5xx / transient transport errors.
    """

    def __init__(
        self,
        name: str,
        base_url: str,
        *,
        timeout_seconds: float = 10.0,
        min_interval_seconds: float = 0.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 0.5,
        backoff_cap_seconds: float = 8.0,
        headers: dict[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn=time.sleep,
        clock_fn=time.monotonic,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.min_interval_seconds = min_interval_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_cap_seconds = backoff_cap_seconds
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._lock = threading.Lock()
        self._last_call_at: float | None = None
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout_seconds,
            headers=headers or {},
            transport=transport,
        )

    def _wait_rate_limit(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        with self._lock:
            now = self._clock()
            if self._last_call_at is not None:
                elapsed = now - self._last_call_at
                remaining = self.min_interval_seconds - elapsed
                if remaining > 0:
                    self._sleep(remaining)
            self._last_call_at = self._clock()

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._wait_rate_limit()
            try:
                resp = self._client.request(method, path, params=params, headers=headers)
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt == self.max_retries:
                    raise IntegrationError(f"{self.name}: transport error: {exc}") from exc
                self._sleep(min(self.backoff_base_seconds * (2 ** (attempt - 1)), self.backoff_cap_seconds))
                continue

            if resp.status_code == 429:
                if attempt == self.max_retries:
                    raise RateLimitError(f"{self.name}: HTTP 429 rate limited")
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else (
                    self.backoff_base_seconds * (2 ** (attempt - 1))
                )
                self._sleep(min(delay, self.backoff_cap_seconds))
                continue

            if resp.status_code >= 500:
                last_err = IntegrationError(f"{self.name}: HTTP {resp.status_code}")
                if attempt == self.max_retries:
                    raise last_err
                self._sleep(min(self.backoff_base_seconds * (2 ** (attempt - 1)), self.backoff_cap_seconds))
                continue

            if resp.status_code >= 400:
                raise IntegrationError(f"{self.name}: HTTP {resp.status_code}")

            try:
                return resp.json()
            except ValueError as exc:
                raise IntegrationError(f"{self.name}: invalid JSON response") from exc

        raise IntegrationError(f"{self.name}: request failed: {last_err}")

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "ServiceClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
