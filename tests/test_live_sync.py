import httpx

from app import models as m
from app.config import Settings
from app.integrations.live_sync import sync_codeforces, sync_github


def test_live_sync_github_with_mock_transport(db):
    cfg = Settings(github_username="alice", github_token="tok")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/alice/repos":
            return httpx.Response(200, json=[{"name": "demo", "owner": {"login": "alice"}}])
        if request.url.path == "/repos/alice/demo/issues":
            return httpx.Response(200, json=[
                {"number": 7, "title": "Old issue", "updated_at": "2025-01-01T00:00:00Z"},
            ])
        return httpx.Response(404)

    with db.session() as s:
        res = sync_github(s, cfg, transport=httpx.MockTransport(handler))
    assert res["repos_checked"] == 1
    assert res["stale_count"] == 1
    assert res["stale_items"][0]["number"] == 7


def test_live_sync_codeforces_with_mock_transport(db):
    cfg = Settings(codeforces_handle="alice")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/user.status":
            return httpx.Response(200, json={"status": "OK", "result": [
                {"id": 500, "verdict": "OK", "problem": {"rating": 1200}},
            ]})
        if request.url.path == "/api/contest.list":
            return httpx.Response(200, json={"status": "OK", "result": [
                {"id": 9001, "name": "Codeforces Round 9001", "phase": "BEFORE", "startTimeSeconds": 1800000000},
            ]})
        return httpx.Response(404)

    with db.session() as s:
        res = sync_codeforces(s, cfg, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None)
        assert res["submissions_received"] == 1
        assert res["submissions_accepted"] == 1
        assert res["upcoming_contests"] == 1
        assert s.query(m.CPSubmission).count() == 1
        assert s.query(m.UserTask).filter(m.UserTask.source_key == "cf:contest:9001").count() == 1
