from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app import models as m
from app.api import create_app
from app.config import Settings
from app.db import utcnow
from app.integrations import IntegrationError, RateLimitError, ServiceClient, get_cursor, set_cursor
from app.llm import BudgetExceededError, LLMGateway, ProviderResponse, ProviderUnavailableError, budget_status


class SummaryOut(BaseModel):
    label: str
    score: int


class FakeProvider:
    def __init__(self, name: str, model: str, responses: list[ProviderResponse | Exception]):
        self.name = name
        self.model = model
        self._responses = list(responses)
        self.calls = 0

    def complete_json(self, *, task, prompt, input_data, schema_json, max_tokens, repair_error=None):
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_service_client_cursor_and_retry(db):
    with db.session() as s:
        assert get_cursor(s, "github:test") is None
        set_cursor(s, "github:test", "cursor-1")
    with db.session() as s:
        assert get_cursor(s, "github:test") == "cursor-1"

    attempts = {"n": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        if attempts["n"] == 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    with ServiceClient(
        "demo",
        "https://example.test",
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
        max_retries=3,
    ) as client:
        data = client.request_json("GET", "/items")

    assert data == {"ok": True}
    assert attempts["n"] == 3
    assert sleeps == [1.0, 1.0]


def test_service_client_rate_limit_exhaustion_and_4xx():
    def always_429(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    with ServiceClient(
        "cf",
        "https://example.test",
        transport=httpx.MockTransport(always_429),
        sleep_fn=lambda _: None,
        max_retries=2,
    ) as client:
        with pytest.raises(RateLimitError):
            client.request_json("GET", "/api/user.info")

    def bad_request(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    with ServiceClient(
        "gh",
        "https://example.test",
        transport=httpx.MockTransport(bad_request),
        sleep_fn=lambda _: None,
        max_retries=3,
    ) as client:
        with pytest.raises(IntegrationError, match="HTTP 404"):
            client.request_json("GET", "/repos/missing")


def test_llm_gateway_cache_repair_and_fallback(db):
    cfg = Settings(daily_llm_budget_usd=1.0, monthly_llm_budget_usd=10.0)
    primary = FakeProvider(
        "primary",
        "small-1",
        [
            ProviderResponse("primary", "small-1", {"label": "bad"}, 10, 5, 0.001),  # missing score
            ProviderResponse("primary", "small-1", {"label": "good", "score": 9}, 12, 6, 0.001),
        ],
    )
    gw = LLMGateway(cfg, providers=[primary])

    with db.session() as s:
        res1 = gw.complete(s, task="classify", schema=SummaryOut, prompt="p", input_data={"x": 1})
        assert res1.data == SummaryOut(label="good", score=9)
        assert res1.cached is False
        assert primary.calls == 2  # initial + 1 repair retry

        # Second identical call hits cache without calling provider
        res2 = gw.complete(s, task="classify", schema=SummaryOut, prompt="p", input_data={"x": 1})
        assert res2.data == SummaryOut(label="good", score=9)
        assert res2.cached is True
        assert res2.cost_usd == 0.0
        assert primary.calls == 2

    # Fallback provider when primary errors
    failing = FakeProvider("primary", "down", [RuntimeError("timeout")])
    backup = FakeProvider(
        "backup",
        "fallback-1",
        [ProviderResponse("backup", "fallback-1", {"label": "ok", "score": 7}, 10, 5, 0.002)],
    )
    gw2 = LLMGateway(cfg, providers=[failing, backup])
    with db.session() as s:
        res3 = gw2.complete(s, task="classify", schema=SummaryOut, prompt="p", input_data={"x": 2})
        assert res3.provider == "backup"
        assert res3.data == SummaryOut(label="ok", score=7)


def test_llm_gateway_budget_thresholds_and_no_provider(db):
    cfg = Settings(daily_llm_budget_usd=1.0, monthly_llm_budget_usd=10.0)
    gw_empty = LLMGateway(cfg, providers=[])
    with db.session() as s:
        with pytest.raises(ProviderUnavailableError, match="no LLM provider"):
            gw_empty.complete(s, task="t", schema=SummaryOut, prompt="p", input_data={"a": 1})

    # Spend $0.82 today -> 82% (throttle_80): priority >= 5 blocked, priority < 5 allowed
    with db.session() as s:
        s.add(m.LLMUsage(task="seed", provider="p", model="m", request_hash="h1",
                         input_tokens=100, output_tokens=50, cost_usd=0.82, cached=False, status="ok"))
        s.flush()
        status = budget_status(s, cfg)
        assert status["tier"] == "throttle_80"

    prov = FakeProvider(
        "p",
        "m",
        [
            ProviderResponse("p", "m", {"label": "hi", "score": 1}, 1, 1, 0.01),
            ProviderResponse("p", "m", {"label": "crit", "score": 1}, 1, 1, 0.01),
        ],
    )
    gw = LLMGateway(cfg, providers=[prov])
    with db.session() as s:
        with pytest.raises(BudgetExceededError, match=">=80%"):
            gw.complete(s, task="low", schema=SummaryOut, prompt="p", input_data={"b": 1}, priority=5)
        res = gw.complete(s, task="high", schema=SummaryOut, prompt="p", input_data={"b": 2}, priority=2)
        assert res.data.label == "hi"

    # Push spend to $0.91 -> 91% (critical_only_90): only critical=True allowed
    with db.session() as s:
        s.add(m.LLMUsage(task="seed2", provider="p", model="m", request_hash="h2",
                         input_tokens=100, output_tokens=50, cost_usd=0.09, cached=False, status="ok"))
        s.flush()
        assert budget_status(s, cfg)["tier"] == "critical_only_90"
        with pytest.raises(BudgetExceededError, match=">=90%"):
            gw.complete(s, task="high", schema=SummaryOut, prompt="p", input_data={"b": 3}, priority=0, critical=False)
        res_crit = gw.complete(s, task="sec", schema=SummaryOut, prompt="p", input_data={"b": 4}, priority=0, critical=True)
        assert res_crit.data.label == "crit"


def test_briefings_and_budget_api(tmp_path):
    cfg = Settings(
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        api_token="x" * 32,
        daily_llm_budget_usd=2.0,
        monthly_llm_budget_usd=20.0,
    )
    app = create_app(cfg)
    from app.db import Base, Database
    from app.pods import build_registry
    db = Database(cfg.database_url)
    Base.metadata.create_all(db.engine)
    with db.session() as s:
        build_registry().sync(s)
        c = m.Course(code="CS301", name="OS", required_percent=75)
        s.add(c)
        s.flush()
        s.add(m.Attendance(course_id=c.id, session_date=utcnow().date(), session_no=1, present=False))
        s.add(m.UserTask(title="Finish lab", due_at=utcnow() + timedelta(hours=12)))

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {cfg.api_token}"}

    b = client.get("/briefings", headers=headers)
    assert b.status_code == 200
    items = b.json()
    assert [i["pod_id"] for i in items] == [6, 2, 8]
    assert "CS301 (0% < 75%)" in items[2]["summary"]
    assert "1 open task(s)" in items[1]["summary"]

    bud = client.get("/budget", headers=headers)
    assert bud.status_code == 200
    assert bud.json()["tier"] == "normal"
    assert bud.json()["daily_budget_usd"] == 2.0
