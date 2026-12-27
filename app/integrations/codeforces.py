"""Codeforces public API client built on ServiceClient (<= 1 request per 2 seconds)."""
from typing import Any

import httpx

from .base import IntegrationError, ServiceClient


class CodeforcesClient:
    """Enforces Codeforces API limit: at most 1 request per 2 seconds."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        min_interval_seconds: float = 2.0,
        transport: httpx.BaseTransport | None = None,
        sleep_fn=None,
        clock_fn=None,
    ):
        kwargs: dict[str, Any] = {
            "timeout_seconds": timeout_seconds,
            "min_interval_seconds": max(min_interval_seconds, 2.0),
            "transport": transport,
        }
        if sleep_fn is not None:
            kwargs["sleep_fn"] = sleep_fn
        if clock_fn is not None:
            kwargs["clock_fn"] = clock_fn
        self._http = ServiceClient("codeforces", "https://codeforces.com/api", **kwargs)

    def _unwrap(self, payload: Any) -> Any:
        if not isinstance(payload, dict) or payload.get("status") != "OK":
            comment = payload.get("comment", "unknown error") if isinstance(payload, dict) else "invalid payload"
            raise IntegrationError(f"codeforces: {comment}")
        return payload.get("result")

    def user_status(self, handle: str, *, from_index: int = 1, count: int = 50) -> list[dict[str, Any]]:
        data = self._http.request_json(
            "GET",
            "/user.status",
            params={"handle": handle, "from": from_index, "count": min(max(count, 1), 100)},
        )
        result = self._unwrap(data)
        if not isinstance(result, list):
            raise IntegrationError("codeforces: unexpected user.status result")
        return result

    def upcoming_contests(self) -> list[dict[str, Any]]:
        data = self._http.request_json("GET", "/contest.list", params={"gym": "false"})
        result = self._unwrap(data)
        if not isinstance(result, list):
            raise IntegrationError("codeforces: unexpected contest.list result")
        return [c for c in result if c.get("phase") == "BEFORE"]

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "CodeforcesClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
