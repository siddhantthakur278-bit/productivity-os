from datetime import datetime, timedelta, timezone

import httpx

from app import models as m
from app.integrations.codeforces import CodeforcesClient
from app.integrations.github import GitHubClient
from app.pods import build_registry
from app.pods.pod03_github import DiscoverIn, StaleIn, run_discover, run_stale
from app.pods.pod04_cp import (
    ContestsIn,
    RecommendIn,
    SyncIn,
    WeaknessIn,
    apply_contests,
    apply_sync,
    run_contests,
    run_recommend,
    run_sync,
    run_weakness,
)


def test_pods_3_and_4_registered():
    reg = build_registry()
    assert {3, 4}.issubset(reg.leads)
    assert {"pod3.activity", "pod3.stale", "pod3.discover", "pod3.digest"}.issubset(reg.helpers)
    assert {"pod4.sync", "pod4.weakness", "pod4.recommend", "pod4.contests"}.issubset(reg.helpers)


def test_github_client_read_only_calls():
    seen_headers = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update(dict(request.headers))
        if request.url.path == "/users/alice/repos":
            return httpx.Response(200, json=[{"full_name": "alice/demo"}])
        if request.url.path == "/search/repositories":
            return httpx.Response(200, json={"items": [{"full_name": "org/ai", "stargazers_count": 500}]})
        return httpx.Response(404)

    with GitHubClient(token="tok_test", transport=httpx.MockTransport(handler)) as gh:
        assert gh.list_user_repos("alice") == [{"full_name": "alice/demo"}]
        assert gh.search_repositories("agents")[0]["full_name"] == "org/ai"
    assert seen_headers.get("authorization") == "Bearer tok_test"


def test_codeforces_client_enforces_2s_rate_limit():
    now = {"t": 100.0}
    sleeps: list[float] = []

    def clock():
        return now["t"]

    def sleep(dt: float):
        sleeps.append(dt)
        now["t"] += dt

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/user.status":
            return httpx.Response(200, json={"status": "OK", "result": [{"id": 1, "verdict": "OK"}]})
        if request.url.path == "/api/contest.list":
            return httpx.Response(200, json={"status": "OK", "result": [
                {"id": 10, "name": "Div 2", "phase": "BEFORE", "startTimeSeconds": 1800000000},
                {"id": 9, "name": "Old", "phase": "FINISHED", "startTimeSeconds": 1700000000},
            ]})
        return httpx.Response(404)

    with CodeforcesClient(transport=httpx.MockTransport(handler), clock_fn=clock, sleep_fn=sleep) as cf:
        subs = cf.user_status("alice")
        contests = cf.upcoming_contests()

    assert len(subs) == 1
    assert [c["id"] for c in contests] == [10]
    assert sleeps == [2.0]


def test_pod3_stale_and_discover():
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    stale_out = run_stale(StaleIn(
        now_iso=now.isoformat(),
        threshold_days=14,
        items=[
            {"repo": "a/b", "number": 1, "title": "Old PR", "updated_at": (now - timedelta(days=20)).isoformat()},
            {"repo": "a/b", "number": 2, "title": "Fresh PR", "updated_at": (now - timedelta(days=3)).isoformat()},
        ],
    ))
    assert [i.number for i in stale_out.stale_items] == [1]

    disc_out = run_discover(DiscoverIn(
        topics=["fastapi", "agents"],
        candidates=[
            {"full_name": "x/one", "stargazers_count": 200, "topics": ["fastapi"]},
            {"full_name": "x/two", "stargazers_count": 100, "topics": ["fastapi", "agents"]},
            {"full_name": "x/skip", "stargazers_count": 9000, "topics": ["rust"]},
        ],
    ))
    assert [r.full_name for r in disc_out.recommended] == ["x/two", "x/one"]


def test_pod4_sync_weakness_recommend_and_contests(db):
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    sync_out = run_sync(SyncIn(submissions=[
        {"id": 101, "verdict": "OK", "problem": {"rating": 1200}},
        {"id": 102, "verdict": "WRONG_ANSWER", "problem": {"rating": 1400}},
        {"id": 103, "verdict": "OK", "problem": {"rating": 1400}},
        {"id": 104, "verdict": "TIME_LIMIT_EXCEEDED", "problem": {"rating": 1600}},
    ]))
    with db.session() as s:
        apply_sync(s, sync_out, now)
        apply_sync(s, sync_out, now)  # idempotent
        count = len(s.query(m.CPSubmission).all())
    assert count == 4

    w = run_weakness(WeaknessIn(submissions=[
        ("OK", 1200), ("WRONG_ANSWER", 1400), ("OK", 1400), ("TIME_LIMIT_EXCEEDED", 1600),
    ]))
    assert w.weakest_band == "1600-1799"

    assert run_recommend(RecommendIn(accepted_ratings=[1200, 1400], mode="normal")).daily_problems == 2
    assert run_recommend(RecommendIn(accepted_ratings=[1200, 1400], mode="exam_crunch")).daily_problems == 1
    assert run_recommend(RecommendIn(accepted_ratings=[1200, 1400], mode="sprint_lock")).daily_problems == 0

    c_out = run_contests(ContestsIn(contests=[
        {"id": 2001, "name": "Round 999", "startTimeSeconds": 1800000000},
    ]))
    with db.session() as s:
        apply_contests(s, c_out, now)
        apply_contests(s, c_out, now)  # idempotent
        tasks = s.query(m.UserTask).filter(m.UserTask.source_key == "cf:contest:2001").all()
    assert len(tasks) == 1
