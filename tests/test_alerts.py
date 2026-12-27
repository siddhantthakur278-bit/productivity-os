import json

import httpx
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.db import Base, Database
from app.notifications import alerts_status, dispatch_alert
from app.pods import build_registry


def test_alerts_unconfigured_noop():
    cfg = Settings(discord_webhook_url="", telegram_bot_token="", telegram_chat_id="")
    assert alerts_status(cfg) == {
        "discord_configured": False,
        "telegram_configured": False,
        "any_configured": False,
    }
    res = dispatch_alert(cfg, "Hello", "World")
    assert res == {"configured": False, "sent": [], "failed": []}


def test_alerts_discord_and_telegram_dispatch():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), json.loads(request.content.decode())))
        return httpx.Response(200, json={"ok": True})

    cfg = Settings(
        discord_webhook_url="https://discord.example/webhook/secret",
        telegram_bot_token="tg_secret_token",
        telegram_chat_id="123456",
    )
    res = dispatch_alert(
        cfg,
        "INTERVIEW_DETECTED",
        "Check Gmail",
        priority="high",
        transport=httpx.MockTransport(handler),
    )
    assert res["configured"] is True
    assert res["sent"] == ["discord", "telegram"]
    assert res["failed"] == []
    assert seen[0][1]["content"].startswith("[HIGH] Productivity OS")
    assert seen[1][1]["chat_id"] == "123456"


def test_alerts_partial_failure_does_not_leak_secrets():
    def handler(request: httpx.Request) -> httpx.Response:
        if "discord" in str(request.url):
            return httpx.Response(500)
        return httpx.Response(200, json={"ok": True})

    cfg = Settings(
        discord_webhook_url="https://discord.example/webhook/TOPSECRET",
        telegram_bot_token="TOPSECRET_BOT",
        telegram_chat_id="999",
    )
    res = dispatch_alert(cfg, "Test", transport=httpx.MockTransport(handler))
    assert res["sent"] == ["telegram"]
    assert len(res["failed"]) == 1
    assert "TOPSECRET" not in str(res)


def test_alerts_api_endpoints(tmp_path):
    cfg = Settings(
        database_url=f"sqlite:///{tmp_path / 'al.db'}",
        api_token="a" * 32,
        discord_webhook_url="",
        telegram_bot_token="",
        telegram_chat_id="",
    )
    db = Database(cfg.database_url)
    Base.metadata.create_all(db.engine)
    with db.session() as s:
        build_registry().sync(s)

    client = TestClient(create_app(cfg))
    headers = {"Authorization": f"Bearer {cfg.api_token}"}

    st = client.get("/alerts/status", headers=headers)
    assert st.status_code == 200
    assert st.json()["any_configured"] is False

    test_res = client.post("/alerts/test", headers=headers)
    assert test_res.status_code == 200
    assert test_res.json()["configured"] is False
