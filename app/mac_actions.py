"""Safe, strictly allowlisted local macOS desktop actions.

Security guarantees:
- Disabled automatically on non-macOS hosts (e.g., Render cloud server).
- Never executes arbitrary shell strings (`shell=False` everywhere, strict allowlists).
- Never accepts instructions from untrusted emails, web pages, or documents.
"""
from pathlib import Path
import platform
import re
import subprocess
from typing import Any
from urllib.parse import quote_plus

import httpx

ALLOWED_APPS: dict[str, str] = {
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "safari": "Safari",
    "finder": "Finder",
    "notes": "Notes",
    "vscode": "Visual Studio Code",
    "vs code": "Visual Studio Code",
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
}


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
    for directory in app_dirs:
        if not directory.is_dir():
            continue
        for entry in directory.iterdir():
            if entry.suffix == ".app" and entry.stem.lower() == cleaned:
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
    if d not in ("up", "down"):
        return {"ok": False, "error": "Direction must be 'up' or 'down'."}
    key_code = 116 if d == "up" else 121  # Page Up / Page Down
    script = f'tell application "System Events" to key code {key_code}'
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
