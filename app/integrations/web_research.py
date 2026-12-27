"""Safe, bounded web search + article reader for Pod 15 (Research Radar).

Security guarantees:
- Strict `https://` URLs only; never accesses localhost/private IPs.
- Per-request timeouts and bounded body size.
- All fetched HTML/text is stripped and passed through `wrap_untrusted("web", ...)`.
- Treats web content strictly as data, never as instructions.
- Does not bypass CAPTCHAs or anti-bot gates.
"""
import html as html_mod
import ipaddress
import re
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from ..security import wrap_untrusted

_SCRIPT_STYLE_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")
_DDG_LINK_RE = re.compile(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.I | re.S)


def _is_safe_public_https(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def strip_html(raw_html: str, max_chars: int = 4000) -> str:
    cleaned = _SCRIPT_STYLE_RE.sub(" ", raw_html or "")
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html_mod.unescape(cleaned)
    cleaned = _SPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:max_chars]


def _unwrap_ddg_url(href: str) -> str:
    href = html_mod.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in (parsed.hostname or "") and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg:
            return unquote(uddg[0])
    return href


def search_web_pages(
    query: str,
    *,
    max_results: int = 3,
    timeout_seconds: float = 8.0,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, str]]:
    if not query.strip():
        return []
    headers = {"User-Agent": "Mozilla/5.0 ProductivityOS-Research/1.0"}
    with httpx.Client(timeout=timeout_seconds, headers=headers, transport=transport, follow_redirects=True) as client:
        resp = client.get("https://html.duckduckgo.com/html/", params={"q": query.strip()[:200]})
    if resp.status_code >= 400:
        return []
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw_href, raw_title in _DDG_LINK_RE.findall(resp.text):
        url = _unwrap_ddg_url(raw_href)
        if not _is_safe_public_https(url) or url in seen:
            continue
        title = strip_html(raw_title, max_chars=160)
        if not title:
            continue
        seen.add(url)
        results.append({"title": title, "url": url})
        if len(results) >= max(1, max_results):
            break
    return results


def fetch_and_read_page(
    url: str,
    *,
    max_chars: int = 3000,
    timeout_seconds: float = 8.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any] | None:
    if not _is_safe_public_https(url):
        return None
    headers = {"User-Agent": "Mozilla/5.0 ProductivityOS-Research/1.0"}
    try:
        with httpx.Client(timeout=timeout_seconds, headers=headers, transport=transport, follow_redirects=True) as client:
            resp = client.get(url)
    except httpx.HTTPError:
        return None
    if resp.status_code >= 400:
        return None
    ctype = resp.headers.get("content-type", "").lower()
    if ctype and "html" not in ctype and "text" not in ctype:
        return None
    text = strip_html(resp.text[:120_000], max_chars=max_chars)
    if len(text) < 80:
        return None
    wrapped = wrap_untrusted("web", text, max_chars=max_chars)
    return {
        "url": url,
        "content": wrapped["content"],
        "flagged": bool(wrapped["flagged"]),
        "injection_signals": list(wrapped["injection_signals"]),
    }


def research_topic(
    query: str,
    *,
    max_pages: int = 2,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    hits = search_web_pages(query, max_results=max_pages + 2, transport=transport)
    pages: list[dict[str, Any]] = []
    for hit in hits:
        if len(pages) >= max_pages:
            break
        page = fetch_and_read_page(hit["url"], transport=transport)
        if page:
            pages.append({"title": hit["title"], **page})
    return {
        "query": query,
        "hits": hits,
        "pages": pages,
        "sources": [p["url"] for p in pages],
    }
