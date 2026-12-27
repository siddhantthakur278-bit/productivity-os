from app import commands, memory, models as m
from app.config import Settings


def test_memory_remembers_favourite_song_and_daily_target(db, reg):
    cfg = Settings(gemini_api_key="")
    with db.session() as s:
        r1 = commands.execute_command(s, cfg, reg, "my favourite song is Tum Hi Ho")
        assert r1["intent"] == "remember_fact"
        assert r1["executed"] is True

        r2 = commands.execute_command(s, cfg, reg, "what is my favourite song")
        assert r2["intent"] == "recall_fact"
        assert "Tum Hi Ho" in r2["reply"]

        r3 = commands.execute_command(s, cfg, reg, "today target is finish OS lab and 2 CF problems")
        assert r3["intent"] == "add_daily_target"
        assert r3["executed"] is True
        assert s.query(m.UserTask).filter(m.UserTask.title.like("[Target]%")).count() == 1

        ctx = memory.memory_context(s)
        assert ctx["saved_facts"]["favourite song"] == "Tum Hi Ho"
        assert "finish OS lab" in ctx["saved_facts"]["today_target"]
        assert len(ctx["recent_conversation"]) == 6

        # Natural Hinglish recall and media pause
        r4 = commands.execute_command(s, cfg, reg, "Tu mere ko yah Bata Mera favourite song kaun sa hai")
        assert r4["intent"] == "recall_fact" and "Tum Hi Ho" in r4["reply"]

        r5 = commands._rules_parse("pause karo gane ko")
        assert r5 is not None and r5.intent == "media_control" and r5.argument == "pause_media"

        r6 = commands._rules_parse("jo mera favourite song hai jo Tumhen Yad Hai vah play karo")
        assert r6 is not None and r6.intent == "play_song" and r6.argument == "youtube:__FAVOURITE__"
