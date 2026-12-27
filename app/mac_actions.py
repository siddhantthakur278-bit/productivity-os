"""Safe, strictly allowlisted local macOS desktop actions.

Security guarantees:
- Disabled automatically on non-macOS hosts (e.g., Render cloud server).
- Never executes arbitrary shell strings (`shell=False` everywhere, strict allowlists).
- Never accepts instructions from untrusted emails, web pages, or documents.
"""
from pathlib import Path
import platform
import plistlib
import re
import subprocess
from typing import Any
from urllib.parse import quote_plus

import httpx

ALLOWED_APPS: dict[str, str] = {
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "brave": "Brave Browser",
    "brave browser": "Brave Browser",
    "bravr": "Brave Browser",
    "bravr browser": "Brave Browser",
    "safari": "Safari",
    "finder": "Finder",
    "notes": "Notes",
    "vscode": "Visual Studio Code",
    "vs code": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",
    "code": "Visual Studio Code",
    "terminal": "Terminal",
    "spotify": "Spotify",
    "music": "Music",
    "apple music": "Music",
    "calendar": "Calendar",
    "reminders": "Reminders",
    "calculator": "Calculator",
    "settings": "System Settings",
    "system settings": "System Settings",
    "slack": "Slack",
    "discord": "Discord",
    "whatsapp": "WhatsApp",
    "loggy": "Loggy3",
    "loggy3": "Loggy3",
    "loggy 3": "Loggy3",
    "logi": "Loggy3",
    "logi3": "Loggy3",
    "logi 3": "Loggy3",
    "logie3": "Loggy3",
    "logie 3": "Loggy3",
}

_SYSTEM_EVENTS_PROCESS: dict[str, str] = {
    "Visual Studio Code": "Code",
    "Loggy3": "loggy3-gui",
}


def _resolve_process_name(app_name: str) -> str:
    """Resolve the real macOS System Events process name for any .app bundle."""
    if app_name in _SYSTEM_EVENTS_PROCESS:
        return _SYSTEM_EVENTS_PROCESS[app_name]
    app_dirs = (
        Path("/Applications"),
        Path("/System/Applications"),
        Path("/System/Applications/Utilities"),
        Path.home() / "Applications",
    )
    for directory in app_dirs:
        bundle = directory / f"{app_name}.app"
        plist_path = bundle / "Contents" / "Info.plist"
        if plist_path.is_file():
            try:
                data = plistlib.loads(plist_path.read_bytes())
                exe = data.get("CFBundleExecutable")
                if isinstance(exe, str) and exe.strip():
                    return exe.strip()
            except Exception:
                pass
    return app_name


def _find_installed_app(name: str) -> str | None:
    """Resolve an app name to an alias or an actual installed .app bundle in macOS app dirs."""
    key = name.strip().lower()
    if not key:
        return None
    if key in ALLOWED_APPS:
        return ALLOWED_APPS[key]
    cleaned = key.removesuffix(".app").strip()
    if not cleaned or any(ch in cleaned for ch in ("/", "\\", "..")):
        return None
    app_dirs = (
        Path("/Applications"),
        Path("/System/Applications"),
        Path("/System/Applications/Utilities"),
        Path.home() / "Applications",
    )
    cleaned_compact = re.sub(r"[\s_-]+", "", cleaned)
    for directory in app_dirs:
        if not directory.is_dir():
            continue
        for entry in directory.iterdir():
            if entry.suffix == ".app":
                stem_low = entry.stem.lower()
                if stem_low == cleaned or re.sub(r"[\s_-]+", "", stem_low) == cleaned_compact:
                    return entry.stem
    return None


def is_macos() -> bool:
    return platform.system() == "Darwin"


def _run(cmd: list[str], *, run_fn=subprocess.run) -> None:
    run_fn(cmd, check=True, shell=False, timeout=10)


ALLOWED_WEBSITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "github": "https://github.com",
    "codeforces": "https://codeforces.com",
    "cf": "https://codeforces.com",
    "leetcode": "https://leetcode.com",
    "gmail": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "google": "https://www.google.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "linkedin": "https://www.linkedin.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com",
    "spotify": "https://open.spotify.com",
    "notion": "https://www.notion.so",
    "vercel": "https://vercel.com",
    "render": "https://dashboard.render.com",
    "neon": "https://console.neon.tech",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
    "docs": "https://docs.google.com",
    "calendar": "https://calendar.google.com",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
}

_DOMAIN_RE = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[a-zA-Z0-9._~:/?#\[\]@!$&'()*+,;=%-]*)?$", re.I)


def open_website(site: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "Opening websites is only available on your local Mac."}
    raw = site.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
    if not raw:
        return {"ok": False, "error": "Please tell me which website to open."}
    if raw in ALLOWED_WEBSITES:
        url = ALLOWED_WEBSITES[raw]
    elif _DOMAIN_RE.match(raw) and "localhost" not in raw and not raw.startswith("127."):
        url = f"https://{raw}"
    else:
        return {"ok": False, "error": f"'{site}' is not a valid website URL or known shortcut."}
    _run(["open", url], run_fn=run_fn)
    return {"ok": True, "url": url, "reply": f"Opening {raw}."}


def open_app(name: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "macOS desktop actions are only available on your local Mac."}
    app_name = _find_installed_app(name)
    if not app_name:
        return {"ok": False, "error": f"No installed macOS app named '{name}' found."}
    _run(["open", "-a", app_name], run_fn=run_fn)
    return {"ok": True, "app": app_name, "reply": f"Opened {app_name}."}


def open_chrome_profile(profile_dir: str, url: str = "https://www.google.com", *, run_fn=subprocess.run) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "macOS desktop actions are only available on your local Mac."}
    safe_profile = profile_dir.strip() or "Default"
    if not all(ch.isalnum() or ch in (" ", "-", "_") for ch in safe_profile):
        return {"ok": False, "error": "Invalid Chrome profile name."}
    if not url.startswith("https://"):
        return {"ok": False, "error": "Only https:// URLs are permitted."}
    _run(
        ["open", "-na", "Google Chrome", "--args", f"--profile-directory={safe_profile}", url],
        run_fn=run_fn,
    )
    return {"ok": True, "profile": safe_profile, "url": url, "reply": f"Opened Chrome profile {safe_profile}."}


_YT_VIDEO_ID_RE = re.compile(r'"videoId":"([A-Za-z0-9_-]{11})"')


def resolve_first_youtube_video(
    query: str,
    *,
    timeout_seconds: float = 6.0,
    transport: httpx.BaseTransport | None = None,
) -> str | None:
    """Return the first YouTube video watch URL for a song query, or None if unavailable."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 ProductivityOS/1.0"}
        with httpx.Client(timeout=timeout_seconds, headers=headers, transport=transport, follow_redirects=True) as client:
            resp = client.get("https://www.youtube.com/results", params={"search_query": query})
        if resp.status_code >= 400:
            return None
        match = _YT_VIDEO_ID_RE.search(resp.text)
        if not match:
            return None
        return f"https://www.youtube.com/watch?v={match.group(1)}&autoplay=1"
    except httpx.HTTPError:
        return None


def play_song(
    query: str,
    *,
    service: str = "youtube",
    run_fn=subprocess.run,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "macOS desktop actions are only available on your local Mac."}
    cleaned = query.strip()[:120]
    if not cleaned:
        return {"ok": False, "error": "Please tell me which song to play."}
    encoded = quote_plus(cleaned)
    direct_url: str | None = None
    if service == "spotify":
        url = f"https://open.spotify.com/search/{encoded}"
    else:
        direct_url = resolve_first_youtube_video(cleaned, transport=transport)
        url = direct_url or f"https://music.youtube.com/search?q={encoded}"
    _run(["open", url], run_fn=run_fn)
    msg = (
        f"Playing {cleaned} directly on YouTube!"
        if direct_url
        else f"Searching and opening {cleaned} on {service.title()}."
    )
    return {"ok": True, "song": cleaned, "url": url, "direct_play": bool(direct_url), "reply": msg}


def web_search(query: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "Opening browser search is only available on your local Mac."}
    cleaned = query.strip()[:200]
    if not cleaned:
        return {"ok": False, "error": "Please tell me what to search."}
    url = f"https://www.google.com/search?q={quote_plus(cleaned)}"
    _run(["open", url], run_fn=run_fn)
    return {"ok": True, "query": cleaned, "url": url, "reply": f"Opened web search for: {cleaned}."}


def scroll(direction: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "macOS desktop actions are only available on your local Mac."}
    d = direction.strip().lower()
    scripts = {
        "up": 'tell application "System Events" to key code 116',
        "down": 'tell application "System Events" to key code 121',
        "top": 'tell application "System Events" to key code 126 using {command down}',
        "bottom": 'tell application "System Events" to key code 125 using {command down}',
    }
    script = scripts.get(d)
    if not script:
        return {"ok": False, "error": "Direction must be 'up', 'down', 'top', or 'bottom'."}
    _run(["osascript", "-e", script], run_fn=run_fn)
    return {"ok": True, "direction": d, "reply": f"Scrolled {d}."}


def media_control(action: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    if not is_macos():
        return {"ok": False, "error": "macOS desktop actions are only available on your local Mac."}
    act = action.strip().lower()
    aliases = {
        "pause": "pause_media",
        "stop": "pause_media",
        "resume": "resume_media",
        "play": "resume_media",
    }
    act = aliases.get(act, act)
    scripts = {
        "mute": "set volume with output muted",
        "unmute": "set volume without output muted",
        "vol_up": "set volume output volume ((output volume of (get volume settings)) + 15)",
        "vol_down": "set volume output volume ((output volume of (get volume settings)) - 15)",
        "play_pause": (
            'if application "Spotify" is running then\n'
            '  tell application "Spotify" to playpause\n'
            'else if application "Music" is running then\n'
            '  tell application "Music" to playpause\n'
            'else\n'
            '  tell application "System Events" to keystroke "k"\n'
            'end if'
        ),
        "pause_media": (
            'if application "Spotify" is running then tell application "Spotify" to pause\n'
            'if application "Music" is running then tell application "Music" to pause\n'
            'tell application "Google Chrome" to activate\n'
            'delay 0.1\n'
            'tell application "System Events" to keystroke "k"'
        ),
        "resume_media": (
            'if application "Spotify" is running then tell application "Spotify" to play\n'
            'if application "Music" is running then tell application "Music" to play\n'
            'tell application "Google Chrome" to activate\n'
            'delay 0.1\n'
            'tell application "System Events" to keystroke "k"'
        ),
    }
    script = scripts.get(act)
    if not script:
        return {"ok": False, "error": f"Unknown media action '{action}'."}
    _run(["osascript", "-e", script], run_fn=run_fn)
    return {"ok": True, "action": act, "reply": f"Executed media control: {act.replace('_', ' ')}."}


def _as_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def split_view(left_app: str, right_app: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    """Open two installed apps and tile them side-by-side (left half / right half)."""
    if not is_macos():
        return {"ok": False, "error": "Split view is only available on your local Mac."}
    left = _find_installed_app(left_app)
    right = _find_installed_app(right_app)
    if not left:
        return {"ok": False, "error": f"No installed macOS app named '{left_app}' found."}
    if not right:
        return {"ok": False, "error": f"No installed macOS app named '{right_app}' found."}

    _run(["open", "-a", left], run_fn=run_fn)
    _run(["open", "-a", right], run_fn=run_fn)

    left_proc = _SYSTEM_EVENTS_PROCESS.get(left, left)
    right_proc = _SYSTEM_EVENTS_PROCESS.get(right, right)
    script = (
        'tell application "Finder" to set b to bounds of window of desktop\n'
        "set x0 to item 1 of b\n"
        "set y0 to (item 2 of b) + 25\n"
        "set x1 to item 3 of b\n"
        "set y1 to item 4 of b\n"
        "set midX to round ((x0 + x1) / 2)\n"
        "set winW to midX - x0\n"
        "set winH to y1 - y0\n"
        f'tell application "{_as_escape(left)}" to activate\n'
        f'tell application "{_as_escape(right)}" to activate\n'
        "delay 0.8\n"
        'tell application "System Events"\n'
        f'  if exists process "{_as_escape(left_proc)}" then\n'
        f'    tell process "{_as_escape(left_proc)}"\n'
        "      if (count of windows) > 0 then\n"
        "        set position of window 1 to {x0, y0}\n"
        "        set size of window 1 to {winW, winH}\n"
        "      end if\n"
        "    end tell\n"
        "  end if\n"
        f'  if exists process "{_as_escape(right_proc)}" then\n'
        f'    tell process "{_as_escape(right_proc)}"\n'
        "      if (count of windows) > 0 then\n"
        "        set position of window 1 to {midX, y0}\n"
        "        set size of window 1 to {x1 - midX, winH}\n"
        "      end if\n"
        "    end tell\n"
        "  end if\n"
        "end tell"
    )
    try:
        _run(["osascript", "-e", script], run_fn=run_fn)
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "left": left,
            "right": right,
            "error": (
                f"Opened {left} and {right}, but window tiling needs Accessibility permission "
                "(System Settings → Privacy & Security → Accessibility)."
            ),
        }
    return {
        "ok": True,
        "left": left,
        "right": right,
        "reply": f"Split view set: {left} on the left, {right} on the right.",
    }


def _resolve_user_folder(
    folder: str,
    *,
    home: Path | None = None,
    search_roots: tuple[Path, ...] | None = None,
) -> Path | None:
    """Safely resolve a folder name or ~/path strictly within the user's home directory."""
    home_dir = (home or Path.home()).resolve()
    raw = folder.strip().strip('"\'.,')
    if not raw or ".." in raw:
        return None

    low = raw.lower()
    common_map: dict[str, Path] = {
        "home": home_dir,
        "downloads": home_dir / "Downloads",
        "desktop": home_dir / "Desktop",
        "documents": home_dir / "Documents",
        "projects": home_dir / "Projects",
        "music": home_dir / "Music",
        "pictures": home_dir / "Pictures",
        "movies": home_dir / "Movies",
    }
    if low in common_map and common_map[low].is_dir():
        return common_map[low].resolve()

    if raw.startswith("~") or raw.startswith("/"):
        try:
            candidate = Path(raw).expanduser().resolve()
        except OSError:
            return None
        if candidate.is_dir() and candidate.is_relative_to(home_dir):
            return candidate
        return None

    roots = search_roots or (
        home_dir,
        home_dir / "Downloads",
        home_dir / "Desktop",
        home_dir / "Documents",
        home_dir / "Projects",
        home_dir / "Developer",
        home_dir / "Code",
    )

    def _safe_children(directory: Path) -> list[Path]:
        if not directory.is_dir():
            return []
        try:
            return [
                child
                for child in directory.iterdir()
                if child.is_dir() and not child.name.startswith(".") and child.resolve().is_relative_to(home_dir)
            ]
        except OSError:
            return []

    # 1. Exact case-insensitive match at depth 1
    for root in roots:
        for child in _safe_children(root):
            if child.name.lower() == low:
                return child.resolve()

    # 2. Exact case-insensitive match at depth 2
    for root in roots:
        for child in _safe_children(root):
            for grandchild in _safe_children(child):
                if grandchild.name.lower() == low:
                    return grandchild.resolve()

    # 3. Substring match at depth 1 (ignore very short needles)
    if len(low) >= 3:
        for root in roots:
            for child in _safe_children(root):
                if low in child.name.lower():
                    return child.resolve()

    return None


def open_folder_in_vscode(
    folder: str,
    *,
    run_fn=subprocess.run,
    home: Path | None = None,
    search_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    """Open a folder inside the user's home directory in Visual Studio Code."""
    if not is_macos():
        return {"ok": False, "error": "Opening folders in VS Code is only available on your local Mac."}
    resolved = _resolve_user_folder(folder, home=home, search_roots=search_roots)
    if not resolved:
        return {"ok": False, "error": f"Could not find folder '{folder}' inside your home directory."}
    _run(["open", "-a", "Visual Studio Code", str(resolved)], run_fn=run_fn)
    return {"ok": True, "folder": str(resolved), "reply": f"Opened {resolved.name} in VS Code."}


def window_action(action: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    """Perform safe hands-free window & browser tab actions on the active macOS app."""
    if not is_macos():
        return {"ok": False, "error": "Window actions are only available on your local Mac."}
    act = action.strip().lower()
    if act in ("snap_left", "snap_right", "center_window", "maximize"):
        bounds_expr = {
            "snap_left": "{x0, y0}",
            "snap_right": "{midX, y0}",
            "center_window": "{x0 + round((winW - round(winW * 0.72)) / 2), y0 + round((winH - round(winH * 0.78)) / 2)}",
            "maximize": "{x0, y0}",
        }[act]
        size_expr = {
            "snap_left": "{halfW, winH}",
            "snap_right": "{x1 - midX, winH}",
            "center_window": "{round(winW * 0.72), round(winH * 0.78)}",
            "maximize": "{winW, winH}",
        }[act]
        script = (
            'tell application "Finder" to set b to bounds of window of desktop\n'
            "set x0 to item 1 of b\n"
            "set y0 to (item 2 of b) + 25\n"
            "set x1 to item 3 of b\n"
            "set y1 to item 4 of b\n"
            "set winW to x1 - x0\n"
            "set winH to y1 - y0\n"
            "set midX to round ((x0 + x1) / 2)\n"
            "set halfW to midX - x0\n"
            'tell application "System Events"\n'
            "  set frontProc to first application process whose frontmost is true\n"
            "  tell frontProc\n"
            "    if (count of windows) > 0 then\n"
            f"      set position of window 1 to {bounds_expr}\n"
            f"      set size of window 1 to {size_expr}\n"
            "    end if\n"
            "  end tell\n"
            "end tell"
        )
    else:
        scripts = {
            "fullscreen": 'tell application "System Events" to keystroke "f" using {command down, control down}',
            "minimize": 'tell application "System Events" to keystroke "m" using {command down}',
            "close_window": 'tell application "System Events" to keystroke "w" using {command down}',
            "switch_app": 'tell application "System Events" to key code 48 using {command down}',
            "show_desktop": 'tell application "System Events" to key code 103',
            "new_tab": 'tell application "System Events" to keystroke "t" using {command down}',
            "close_tab": 'tell application "System Events" to keystroke "w" using {command down}',
            "next_tab": 'tell application "System Events" to key code 48 using {control down}',
            "prev_tab": 'tell application "System Events" to key code 48 using {control down, shift down}',
            "go_back": 'tell application "System Events" to keystroke "[" using {command down}',
            "go_forward": 'tell application "System Events" to keystroke "]" using {command down}',
            "refresh_page": 'tell application "System Events" to keystroke "r" using {command down}',
        }
        script = scripts.get(act)
        if not script:
            return {"ok": False, "error": f"Unknown window action '{action}'."}
    try:
        _run(["osascript", "-e", script], run_fn=run_fn)
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "error": "This action needs Accessibility permission (System Settings → Privacy & Security → Accessibility).",
        }
    return {"ok": True, "action": act, "reply": f"Done: {act.replace('_', ' ')}."}


def accessibility_action(action: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    """Perform safe macOS accessibility controls (zoom, dark mode, VoiceOver, settings, lock)."""
    if not is_macos():
        return {"ok": False, "error": "Accessibility controls are only available on your local Mac."}
    act = action.strip().lower()
    if act == "open_accessibility_settings":
        _run(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"], run_fn=run_fn)
        return {"ok": True, "action": act, "reply": "Opened Accessibility permission settings."}
    if act == "open_zoom_settings":
        _run(["open", "x-apple.systempreferences:com.apple.Accessibility-Settings.extension?Zoom"], run_fn=run_fn)
        return {"ok": True, "action": act, "reply": "Opened Accessibility Zoom settings."}
    scripts = {
        "zoom_in": 'tell application "System Events" to keystroke "=" using {command down}',
        "zoom_out": 'tell application "System Events" to keystroke "-" using {command down}',
        "zoom_reset": 'tell application "System Events" to keystroke "0" using {command down}',
        "toggle_voiceover": 'tell application "System Events" to key code 96 using {command down}',
        "toggle_dark_mode": (
            'tell application "System Events" to tell appearance preferences '
            "to set dark mode to not dark mode"
        ),
        "brightness_up": 'tell application "System Events" to key code 144',
        "brightness_down": 'tell application "System Events" to key code 145',
        "lock_screen": 'tell application "System Events" to keystroke "q" using {command down, control down}',
    }
    script = scripts.get(act)
    if not script:
        return {"ok": False, "error": f"Unknown accessibility action '{action}'."}
    try:
        _run(["osascript", "-e", script], run_fn=run_fn)
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "error": "This accessibility action needs permission (System Settings → Privacy & Security → Accessibility).",
        }
    return {"ok": True, "action": act, "reply": f"Accessibility action done: {act.replace('_', ' ')}."}


def editing_action(action: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    """Perform safe hands-free editing & keyboard shortcuts (copy, paste, undo, save, enter, escape)."""
    if not is_macos():
        return {"ok": False, "error": "Editing shortcuts are only available on your local Mac."}
    act = action.strip().lower()
    scripts = {
        "copy": 'tell application "System Events" to keystroke "c" using {command down}',
        "paste": 'tell application "System Events" to keystroke "v" using {command down}',
        "cut": 'tell application "System Events" to keystroke "x" using {command down}',
        "select_all": 'tell application "System Events" to keystroke "a" using {command down}',
        "undo": 'tell application "System Events" to keystroke "z" using {command down}',
        "redo": 'tell application "System Events" to keystroke "z" using {command down, shift down}',
        "save": 'tell application "System Events" to keystroke "s" using {command down}',
        "find": 'tell application "System Events" to keystroke "f" using {command down}',
        "press_enter": 'tell application "System Events" to key code 36',
        "escape": 'tell application "System Events" to key code 53',
    }
    script = scripts.get(act)
    if not script:
        return {"ok": False, "error": f"Unknown editing action '{action}'."}
    try:
        _run(["osascript", "-e", script], run_fn=run_fn)
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "error": "Keyboard shortcuts need Accessibility permission (System Settings → Privacy & Security → Accessibility).",
        }
    return {"ok": True, "action": act, "reply": f"Done: {act.replace('_', ' ')}."}


def read_clipboard(*, run_fn=subprocess.run) -> dict[str, Any]:
    """Read macOS clipboard text for spoken accessibility playback (treated strictly as untrusted data)."""
    if not is_macos():
        return {"ok": False, "error": "Clipboard reading is only available on your local Mac."}
    proc = run_fn(["pbpaste"], check=True, shell=False, capture_output=True, text=True, timeout=5)
    text = (getattr(proc, "stdout", "") or "").strip()
    if not text:
        return {"ok": True, "text": "", "reply": "Clipboard abhi khali hai."}
    snippet = text[:500]
    return {"ok": True, "text": snippet, "reply": f"Clipboard me yeh likha hai: {snippet}"}


def take_screenshot(*, run_fn=subprocess.run) -> dict[str, Any]:
    """Save a screenshot to ~/Desktop without playing sound."""
    if not is_macos():
        return {"ok": False, "error": "Screenshots are only available on your local Mac."}
    from datetime import datetime

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path.home() / "Desktop" / f"HUD_Screenshot_{stamp}.png"
    _run(["screencapture", "-x", str(out)], run_fn=run_fn)
    return {"ok": True, "path": str(out), "reply": f"Screenshot saved to Desktop as {out.name}."}


def close_other_tabs(browser: str = "chrome", *, run_fn=subprocess.run) -> dict[str, Any]:
    """Close all tabs except the active tab in the front window of Chrome, Brave, or Safari."""
    if not is_macos():
        return {"ok": False, "error": "Closing browser tabs is only available on your local Mac."}
    resolved = _find_installed_app(browser) or "Google Chrome"
    if resolved in ("Google Chrome", "Brave Browser"):
        script = (
            f'tell application "{_as_escape(resolved)}"\n'
            "  if (count of windows) > 0 then\n"
            "    set curTabId to id of active tab of front window\n"
            "    close (every tab of front window whose id is not curTabId)\n"
            "  end if\n"
            "end tell"
        )
    elif resolved == "Safari":
        script = (
            'tell application "Safari"\n'
            "  if (count of windows) > 0 then\n"
            "    set curIdx to index of current tab of front window\n"
            "    repeat with i from (count of tabs of front window) to 1 by -1\n"
            "      if i is not curIdx then close tab i of front window\n"
            "    end repeat\n"
            "  end if\n"
            "end tell"
        )
    else:
        return {"ok": False, "error": f"Closing other tabs is supported for Chrome, Brave, and Safari (not '{browser}')."}
    try:
        _run(["osascript", "-e", script], run_fn=run_fn)
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "error": (
                f"Could not close other tabs in {resolved}. Make sure {resolved} is open and Automation permission "
                "is granted (System Settings → Privacy & Security → Automation)."
            ),
        }
    return {"ok": True, "browser": resolved, "reply": f"Closed all other tabs in {resolved}."}


def app_recording_action(app_name: str, action: str = "start", *, run_fn=subprocess.run) -> dict[str, Any]:
    """Open an installed recorder app (e.g. Loggy3) and click its Start/Stop Recording button via Accessibility."""
    if not is_macos():
        return {"ok": False, "error": "App recording control is only available on your local Mac."}
    cleaned = re.sub(r"\s+app$", "", app_name.strip(), flags=re.I)
    resolved = _find_installed_app(cleaned)
    if not resolved:
        return {"ok": False, "error": f"No installed macOS app named '{cleaned}' found."}
    act = action.strip().lower()
    if act not in ("start", "stop"):
        return {"ok": False, "error": "Action must be 'start' or 'stop'."}

    _run(["open", "-a", resolved], run_fn=run_fn)
    proc_name = _resolve_process_name(resolved)
    if act == "start":
        targets = '{"start recording", "record", "start"}'
    else:
        targets = '{"stop recording", "stop"}'

    script = (
        f'tell application "{_as_escape(resolved)}" to activate\n'
        "delay 1.0\n"
        'tell application "System Events"\n'
        f'  if not (exists process "{_as_escape(proc_name)}") then return "NO_PROCESS"\n'
        f'  tell process "{_as_escape(proc_name)}"\n'
        f"    set targets to {targets}\n"
        "    if (count of windows) > 0 then\n"
        "      repeat with w in windows\n"
        "        try\n"
        "          repeat with b in (every button of w)\n"
        "            set bn to (name of b as text)\n"
        "            if bn is not \"missing value\" then\n"
        "              repeat with t in targets\n"
        "                if bn contains t then\n"
        "                  click b\n"
        '                  return "CLICKED:" & bn\n'
        "                end if\n"
        "              end repeat\n"
        "            end if\n"
        "          end repeat\n"
        "        end try\n"
        "        try\n"
        "          repeat with g in (every group of w)\n"
        "            repeat with b in (every button of g)\n"
        "              set bn to (name of b as text)\n"
        "              if bn is not \"missing value\" then\n"
        "                repeat with t in targets\n"
        "                  if bn contains t then\n"
        "                    click b\n"
        '                    return "CLICKED:" & bn\n'
        "                  end if\n"
        "                end repeat\n"
        "              end if\n"
        "            end repeat\n"
        "          end repeat\n"
        "        end try\n"
        "      end repeat\n"
        "    end if\n"
        "    try\n"
        "      repeat with mb in (every menu bar item of menu bar 1)\n"
        "        repeat with mi in (every menu item of menu 1 of mb)\n"
        "          set mn to (name of mi as text)\n"
        "          if mn is not \"missing value\" then\n"
        "            repeat with t in targets\n"
        "              if mn contains t then\n"
        "                click mi\n"
        '                return "CLICKED_MENU:" & mn\n'
        "              end if\n"
        "            end repeat\n"
        "          end if\n"
        "        end repeat\n"
        "      end repeat\n"
        "    end try\n"
        '    return "NOT_FOUND"\n'
        "  end tell\n"
        "end tell"
    )
    try:
        proc = run_fn(["osascript", "-e", script], check=True, shell=False, capture_output=True, text=True, timeout=15)
        out = (getattr(proc, "stdout", "") or "").strip()
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "app": resolved,
            "error": (
                f"Opened {resolved}, but clicking {act} recording needs Accessibility permission "
                "(System Settings → Privacy & Security → Accessibility)."
            ),
        }
    if out.startswith("CLICKED"):
        return {"ok": True, "app": resolved, "action": act, "reply": f"Opened {resolved} and clicked {act} recording."}
    return {
        "ok": False,
        "app": resolved,
        "action": act,
        "error": (
            f"Opened {resolved}, but could not find a '{act} recording' button automatically via Accessibility. "
            "Check Accessibility permission or click it in the app window."
        ),
    }


def app_ui_action(app_name: str, target_label: str, *, run_fn=subprocess.run) -> dict[str, Any]:
    """Open ANY installed macOS app and click a matching button/menu item via Accessibility.

    Uses `on run argv` so neither the app name nor the target label is interpolated into AppleScript.
    """
    if not is_macos():
        return {"ok": False, "error": "App UI automation is only available on your local Mac."}
    cleaned_app = re.sub(r"\s+app$", "", app_name.strip(), flags=re.I)
    label = target_label.strip()[:80]
    if not label:
        return {"ok": False, "error": "Please tell me which button or menu item to click."}
    resolved = _find_installed_app(cleaned_app)
    if not resolved:
        return {"ok": False, "error": f"No installed macOS app named '{cleaned_app}' found."}

    _run(["open", "-a", resolved], run_fn=run_fn)
    proc_name = _resolve_process_name(resolved)

    script = (
        "on run argv\n"
        "  set appName to item 1 of argv\n"
        "  set procName to item 2 of argv\n"
        "  set needle to item 3 of argv\n"
        "  tell application appName to activate\n"
        '  tell application "System Events"\n'
        "    repeat 10 times\n"
        "      if exists process procName then exit repeat\n"
        "      delay 0.3\n"
        "    end repeat\n"
        "    if not (exists process procName) then return \"NO_PROCESS\"\n"
        "    tell process procName\n"
        "      set frontmost to true\n"
        "      repeat 10 times\n"
        "        if (count of windows) > 0 then exit repeat\n"
        "        delay 0.3\n"
        "      end repeat\n"
        "      -- 1. Search all buttons across every window (including nested groups/toolbars/webviews)\n"
        "      repeat with w in windows\n"
        "        try\n"
        "          set allItems to entire contents of w\n"
        "          repeat with elem in allItems\n"
        "            try\n"
        "              set cls to (class of elem as text)\n"
        "              if cls is \"button\" or cls is \"menu button\" then\n"
        "                set bn to \"\"\n"
        "                try\n"
        "                  set bn to (name of elem as text)\n"
        "                end try\n"
        "                if bn is \"\" or bn is \"missing value\" then\n"
        "                  try\n"
        "                    set bn to (description of elem as text)\n"
        "                  end try\n"
        "                end if\n"
        "                if bn is \"\" or bn is \"missing value\" then\n"
        "                  try\n"
        "                    set bn to (title of elem as text)\n"
        "                  end try\n"
        "                end if\n"
        "                if bn is not \"\" and bn is not \"missing value\" and bn contains needle then\n"
        "                  click elem\n"
        '                  return "CLICKED:" & bn\n'
        "                end if\n"
        "              end if\n"
        "            end try\n"
        "          end repeat\n"
        "        end try\n"
        "      end repeat\n"
        "      -- 2. Fallback: search menu bar items\n"
        "      try\n"
        "        repeat with mb in (every menu bar item of menu bar 1)\n"
        "          repeat with mi in (every menu item of menu 1 of mb)\n"
        "            set mn to \"\"\n"
        "            try\n"
        "              set mn to (name of mi as text)\n"
        "            end try\n"
        "            if mn is not \"\" and mn is not \"missing value\" and mn contains needle then\n"
        "              click mi\n"
        '              return "CLICKED_MENU:" & mn\n'
        "            end if\n"
        "          end repeat\n"
        "        end repeat\n"
        "      end try\n"
        '      return "NOT_FOUND"\n'
        "    end tell\n"
        "  end tell\n"
        "end run"
    )
    try:
        proc = run_fn(
            ["osascript", "-e", script, resolved, proc_name, label],
            check=True,
            shell=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = (getattr(proc, "stdout", "") or "").strip()
    except subprocess.CalledProcessError:
        return {
            "ok": False,
            "app": resolved,
            "error": (
                f"Opened {resolved}, but clicking '{label}' needs Accessibility permission "
                "(System Settings → Privacy & Security → Accessibility)."
            ),
        }
    if out.startswith("CLICKED"):
        clicked_name = out.split(":", 1)[1] if ":" in out else label
        return {
            "ok": True,
            "app": resolved,
            "clicked": clicked_name,
            "reply": f"Opened {resolved} and clicked '{clicked_name}'.",
        }
    return {
        "ok": False,
        "app": resolved,
        "error": (
            f"Opened {resolved}, but could not find a button or menu item matching '{label}'. "
            "Make sure Accessibility permission is enabled and the app exposes that control."
        ),
    }
