from app import mac_actions


def test_open_app_allowlist_and_rejection():
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))

    ok = mac_actions.open_app("chrome", run_fn=fake_run)
    if mac_actions.is_macos():
        assert ok["ok"] is True
        assert calls[0][0] == ["open", "-a", "Google Chrome"]
        assert calls[0][1]["shell"] is False

        bad = mac_actions.open_app("nonexistent_app_xyz", run_fn=fake_run)
        assert bad["ok"] is False
    else:
        assert ok["ok"] is False


def test_play_song_and_chrome_profile_and_scroll():
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))

    if not mac_actions.is_macos():
        return

    s = mac_actions.play_song("Believer", service="spotify", run_fn=fake_run)
    assert s["ok"] is True
    assert "open.spotify.com/search/Believer" in calls[-1][0][1]

    import httpx

    def yt_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text='{"videoId":"dQw4w9WgXcQ"}')

    yt = mac_actions.play_song("Believer", service="youtube", run_fn=fake_run, transport=httpx.MockTransport(yt_handler))
    assert yt["ok"] is True
    assert yt["direct_play"] is True
    assert yt["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1"

    p = mac_actions.open_chrome_profile("Profile 1", run_fn=fake_run)
    assert p["ok"] is True
    assert "--profile-directory=Profile 1" in calls[-1][0]

    bad_url = mac_actions.open_chrome_profile("Default", url="javascript:alert(1)", run_fn=fake_run)
    assert bad_url["ok"] is False

    sc = mac_actions.scroll("down", run_fn=fake_run)
    assert sc["ok"] is True
    assert calls[-1][0][0] == "osascript"

    ws = mac_actions.open_website("github", run_fn=fake_run)
    assert ws["ok"] is True and ws["url"] == "https://github.com"

    ws2 = mac_actions.open_website("reddit.com", run_fn=fake_run)
    assert ws2["ok"] is True and ws2["url"] == "https://reddit.com"

    ws_bad = mac_actions.open_website("127.0.0.1:8000", run_fn=fake_run)
    assert ws_bad["ok"] is False
