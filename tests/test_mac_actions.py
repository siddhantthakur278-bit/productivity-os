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


def test_split_view_and_open_folder_vscode(tmp_path):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))

    if not mac_actions.is_macos():
        return

    sv = mac_actions.split_view("bravr browser", "vscode", run_fn=fake_run)
    assert sv["ok"] is True
    assert sv["left"] == "Brave Browser"
    assert sv["right"] == "Visual Studio Code"
    assert calls[-3][0] == ["open", "-a", "Brave Browser"]
    assert calls[-2][0] == ["open", "-a", "Visual Studio Code"]
    assert calls[-1][0][0] == "osascript"
    assert 'tell process "Code"' in calls[-1][0][2]
    assert 'tell process "Brave Browser"' in calls[-1][0][2]
    assert calls[-1][1]["shell"] is False

    # Folder resolution strictly inside synthetic home directory
    dl = tmp_path / "Downloads"
    proj = dl / "AI_AGENTS"
    proj.mkdir(parents=True)
    ok = mac_actions.open_folder_in_vscode("ai_agents", run_fn=fake_run, home=tmp_path, search_roots=(tmp_path, dl))
    assert ok["ok"] is True
    assert calls[-1][0] == ["open", "-a", "Visual Studio Code", str(proj.resolve())]
    assert calls[-1][1]["shell"] is False

    # Traversal outside home must be rejected
    bad = mac_actions.open_folder_in_vscode("../etc", run_fn=fake_run, home=tmp_path, search_roots=(tmp_path, dl))
    assert bad["ok"] is False

    outside = mac_actions.open_folder_in_vscode("/etc", run_fn=fake_run, home=tmp_path, search_roots=(tmp_path, dl))
    assert outside["ok"] is False


def test_commands_parse_split_view_and_vscode_folder():
    from app.commands import _rules_parse

    p1 = _rules_parse("make split view with bravr browser and vscode")
    assert p1 is not None and p1.intent == "split_view"
    assert p1.argument == "bravr browser|||vscode"

    p2 = _rules_parse("brave aur vscode split view me kholo")
    assert p2 is not None and p2.intent == "split_view"
    assert p2.argument == "brave|||vscode"

    p3 = _rules_parse("open folder AI_AGENTS in vs code")
    assert p3 is not None and p3.intent == "open_folder_vscode"
    assert p3.argument == "AI_AGENTS"

    p4 = _rules_parse("vscode me productivity-os folder kholo")
    assert p4 is not None and p4.intent == "open_folder_vscode"
    assert p4.argument == "productivity-os"
