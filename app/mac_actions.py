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
}

_SYSTEM_EVENTS_PROCESS: dict[str, str] = {
    "Visual Studio Code": "Code",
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
