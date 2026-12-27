from fastapi.testclient import TestClient

from app import commands, models as m
from app.api import create_app
from app.config import Settings
from app.db import Base, Database
from app.pods import build_registry


def test_rules_command_add_delete_approval_and_pause(db, reg):
    cfg = Settings(gemini_api_key="")
    with db.session() as s:
        r_add = commands.execute_command(s, cfg, reg, "add task Finish OS assignment")
        assert r_add["intent"] == "add_task" and r_add["executed"] is True and r_add["pod_id"] == 2
        assert s.query(m.UserTask).count() == 1

        # Deleting a task MUST request approval, never delete directly
        r_del = commands.execute_command(s, cfg, reg, "delete task Finish OS")
        assert r_del["intent"] == "request_delete_task"
        assert r_del["requires_approval"] is True
        assert s.query(m.UserTask).count() == 1
        assert s.query(m.Approval).filter(m.Approval.status == "pending").count() == 1

        r_pause = commands.execute_command(s, cfg, reg, "pause automation")
        assert r_pause["intent"] == "pause" and r_pause["executed"] is True

        r_pod = commands.execute_command(s, cfg, reg, "open pod 14")
        assert r_pod["intent"] == "select_pod" and r_pod["pod_id"] == 14


def test_web_search_command_parsing():
    parsed = commands._rules_parse("go to the browsers web search 10 project ideas necessary to build or improve CV")
    assert parsed is not None
    assert parsed.intent == "web_search"
    assert "10 project ideas" in parsed.argument
    assert parsed.pod_id == 15


def test_hinglish_song_command_parsing():
    parsed = commands._rules_parse("koi accha gaana suna do")
    assert parsed is not None
    assert parsed.intent == "play_song"
    assert parsed.pod_id == 7
    assert "trending hindi songs" in parsed.argument


def test_pause_and_resume_media_parsing():
    p = commands._rules_parse("pause song")
    assert p is not None and p.intent == "media_control" and p.argument == "pause_media"
    p2 = commands._rules_parse("gana roko")
    assert p2 is not None and p2.intent == "media_control" and p2.argument == "pause_media"
    r = commands._rules_parse("resume video")
    assert r is not None and r.intent == "media_control" and r.argument == "resume_media"


def test_command_api_endpoint(tmp_path):
    cfg = Settings(
        database_url=f"sqlite:///{tmp_path / 'cmd.db'}",
        api_token="c" * 32,
        gemini_api_key="",
    )
    db = Database(cfg.database_url)
    Base.metadata.create_all(db.engine)
    with db.session() as s:
        build_registry().sync(s)

    client = TestClient(create_app(cfg))
    headers = {"Authorization": f"Bearer {cfg.api_token}"}

    res = client.post("/command", headers=headers, json={"text": "remind me to study graphs"})
    assert res.status_code == 200
    assert res.json()["intent"] == "add_task"
    assert res.json()["pod_id"] == 2
