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


def test_accessibility_window_editing_and_clipboard():
    from types import SimpleNamespace
    from app.commands import _rules_parse

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(stdout="hello accessibility world")

    if not mac_actions.is_macos():
        return

    assert mac_actions.scroll("top", run_fn=fake_run)["ok"] is True
    assert mac_actions.scroll("bottom", run_fn=fake_run)["ok"] is True
    assert mac_actions.window_action("snap_left", run_fn=fake_run)["ok"] is True
    assert mac_actions.window_action("new_tab", run_fn=fake_run)["ok"] is True
    assert mac_actions.window_action("bad_action", run_fn=fake_run)["ok"] is False

    assert mac_actions.accessibility_action("zoom_in", run_fn=fake_run)["ok"] is True
    assert mac_actions.accessibility_action("toggle_dark_mode", run_fn=fake_run)["ok"] is True
    assert mac_actions.accessibility_action("open_accessibility_settings", run_fn=fake_run)["ok"] is True
    assert "Privacy_Accessibility" in calls[-1][0][1]
    assert mac_actions.accessibility_action("nope", run_fn=fake_run)["ok"] is False

    assert mac_actions.editing_action("copy", run_fn=fake_run)["ok"] is True
    assert mac_actions.editing_action("press_enter", run_fn=fake_run)["ok"] is True
    assert mac_actions.editing_action("nope", run_fn=fake_run)["ok"] is False

    clip = mac_actions.read_clipboard(run_fn=fake_run)
    assert clip["ok"] is True and clip["text"] == "hello accessibility world"
    assert calls[-1][0] == ["pbpaste"]
    assert calls[-1][1]["shell"] is False

    shot = mac_actions.take_screenshot(run_fn=fake_run)
    assert shot["ok"] is True
    assert calls[-1][0][:2] == ["screencapture", "-x"]
    assert calls[-1][1]["shell"] is False

    # Parser checks (English + Hinglish)
    assert _rules_parse("zoom in").intent == "accessibility_action"
    assert _rules_parse("toggle dark mode").argument == "toggle_dark_mode"
    assert _rules_parse("open accessibility settings").argument == "open_accessibility_settings"
    assert _rules_parse("snap left").argument == "snap_left"
    assert _rules_parse("naya tab").argument == "new_tab"
    assert _rules_parse("clipboard padho").intent == "read_clipboard"
    assert _rules_parse("take screenshot").intent == "take_screenshot"
    assert _rules_parse("copy").argument == "copy"
    assert _rules_parse("scroll to bottom").argument == "bottom"


def test_close_other_tabs():
    from app.commands import _rules_parse

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))

    if not mac_actions.is_macos():
        return

    res = mac_actions.close_other_tabs("chrome", run_fn=fake_run)
    assert res["ok"] is True
    assert res["browser"] == "Google Chrome"
    assert calls[-1][0][0] == "osascript"
    assert 'tell application "Google Chrome"' in calls[-1][0][2]
    assert calls[-1][1]["shell"] is False

    res_brave = mac_actions.close_other_tabs("brave", run_fn=fake_run)
    assert res_brave["ok"] is True and res_brave["browser"] == "Brave Browser"

    res_safari = mac_actions.close_other_tabs("safari", run_fn=fake_run)
    assert res_safari["ok"] is True and res_safari["browser"] == "Safari"

    assert _rules_parse("close other tabs in chrome").intent == "close_other_tabs"
    assert _rules_parse("close other tabs in chrome").argument == "chrome"
    assert _rules_parse("close all other tabs in brave").argument == "brave"
    assert _rules_parse("chrome me baaki tabs band karo").argument == "chrome"


def test_app_recording_loggy3():
    from types import SimpleNamespace
    from app.commands import _rules_parse

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(stdout="CLICKED:Start Recording")

    if not mac_actions.is_macos():
        return

    res = mac_actions.app_recording_action("loggy3", "start", run_fn=fake_run)
    assert res["ok"] is True
    assert res["app"] == "Loggy3"
    assert calls[0][0] == ["open", "-a", "Loggy3"]
    assert calls[1][0][0] == "osascript"
    assert calls[1][1]["shell"] is False

    p1 = _rules_parse("open loggy3 app and start the recording in it")
    assert p1 is not None and p1.intent == "app_recording"
    assert p1.argument == "loggy3|||start"

    p2 = _rules_parse("loggy3 me recording band karo")
    assert p2 is not None and p2.intent == "app_recording"
    assert p2.argument == "loggy3|||stop"


def test_universal_app_ui_action():
    from types import SimpleNamespace
    from app.commands import _rules_parse

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(stdout="CLICKED:New Note")

    if not mac_actions.is_macos():
        return

    res = mac_actions.app_ui_action("notes", "New Note", run_fn=fake_run)
    assert res["ok"] is True
    assert res["app"] == "Notes"
    assert res["clicked"] == "New Note"
    assert calls[0][0] == ["open", "-a", "Notes"]
    assert calls[1][0][:2] == ["osascript", "-e"]
    assert calls[1][0][3:] == ["Notes", "Notes", "New Note"]
    assert calls[1][1]["shell"] is False

    bad = mac_actions.app_ui_action("nonexistent_xyz_app", "Start", run_fn=fake_run)
    assert bad["ok"] is False

    p1 = _rules_parse("open notes app and click New Note button")
    assert p1 is not None and p1.intent == "app_ui_action"
    assert p1.argument == "notes|||New Note"

    p2 = _rules_parse("click New Tab in brave")
    assert p2 is not None and p2.intent == "app_ui_action"
    assert p2.argument == "brave|||New Tab"

    p3 = _rules_parse("notes kholo aur New Note pe click karo")
    assert p3 is not None and p3.intent == "app_ui_action"
    assert p3.argument == "notes|||New Note"

    # Exact voice transcript reported by user ("logi 3" + "on my Mac" + "click on record")
    p4 = _rules_parse("open logi 3 app on my Mac and click on record")
    assert p4 is not None and p4.intent == "app_ui_action"
    assert p4.argument == "logi 3|||record"

    res_logi = mac_actions.app_ui_action("logi 3", "record", run_fn=fake_run)
    assert res_logi["ok"] is True
    assert res_logi["app"] == "Loggy3"
    assert calls[-1][0][3:] == ["Loggy3", "loggy3-gui", "record"]

    # Exact voice transcript reported in second screenshot
    p5 = _rules_parse("open logi 3 and in app click start")
    assert p5 is not None and p5.intent == "app_ui_action"
    assert p5.argument == "logi 3|||start"
