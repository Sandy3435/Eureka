"""Lightweight official-site checks for the publication review policy.

Network helpers used by the ingestion pipeline, recheck job and the draft
re-evaluation script:

* website health after retry (404/410, unreachable, parked/scammy host);
* homepage + footer + contact-page social-link verification;
* official-page and linked social/announcement cancellation snippets;
* page text used for track-record / affiliation soft flags.

The pure decision logic lives in ``quality.py`` so both paths share the exact
same hard/soft flag rules.
"""

from __future__ import annotations

import html
import re
import threading
import time
from urllib.parse import urljoin, urlparse

import quality
import webfetch

_SOCIAL_RE = re.compile(
    r"(?i)(?:^|\.)(?:facebook\.com|fb\.com|instagram\.com|twitter\.com|x\.com|"
    r"linkedin\.com|youtube\.com|youtu\.be|tiktok\.com|threads\.net|t\.me|wa\.me|"
    r"whatsapp\.com|discord\.gg|snapchat\.com|pinterest\.com)$"
)
_PARKED_RE = re.compile(
    r"(?i)(domain\s+(?:is\s+)?for\s+sale|buy\s+this\s+domain|this\s+domain\s+(?:is\s+)?(?:parked|expired)|"
    r"parked\s+(?:free|domain|page)|site\s+not\s+published|account\s+suspended|"
    r"website\s+coming\s+soon|default\s+web\s+site\s+page|hosting\s+expired)"
)
_SOFT_404_RE = re.compile(
    r"(?i)(page\s+not\s+found|404\s+not\s+found|404\s+error|this\s+page\s+does\s+not\s+exist|"
    r"this\s+page\s+doesn'?t\s+exist|the\s+page\s+you\s+(?:are\s+looking\s+for|requested)\s+"
    r"(?:does\s+not\s+exist|could\s+not\s+be\s+found)|sorry,\s+this\s+page\s+isn'?t\s+available)"
)
_CONTACT_PATH_RE = re.compile(
    r"(?i)(?:/contact(?:[-_/]?us)?|/kontakt|/contacto|/contatti|/about(?:[-_/]?us)?|"
    r"/impressum|/get-in-touch|/reach-us)(?:/|\?|$)"
)
_ANNOUNCEMENT_PATH_RE = re.compile(
    r"(?i)(?:/news(?:/|$)|/announcement|/announcements|/updates?/|/notice|/statement|"
    r"/press(?:/|$)|/closure|/advisory)"
)
_TRACK_KEYWORDS = ("contact", "about", "privacy", "terms")

_TRANSIENT_STATUSES = {401, 403, 406, 412, 418, 429, 451}
_CACHE: dict[str, dict] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_LIMIT = 2000


def _root_url(url: str) -> str:
    try:
        p = urlparse(str(url or "").strip())
        if p.scheme in ("http", "https") and p.netloc:
            return f"{p.scheme}://{p.netloc}/"
    except Exception:  # noqa: BLE001
        pass
    return ""


def _host(url: str) -> str:
    try:
        return (urlparse(str(url or "")).netloc or "").lower().split(":")[0]
    except Exception:  # noqa: BLE001
        return ""


def _registrable(host: str) -> str:
    parts = [p for p in str(host or "").lower().split(".") if p]
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net", "ac", "gov", "edu") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _is_social_url(url: str) -> bool:
    host = _host(url).removeprefix("www.")
    return bool(host and _SOCIAL_RE.search(host))


def _cache_get(url: str) -> dict | None:
    with _CACHE_LOCK:
        hit = _CACHE.get(url)
    if hit:
        return dict(hit)
    return None


def _cache_put(url: str, value: dict) -> None:
    if len(_CACHE) >= _CACHE_LIMIT:
        return
    with _CACHE_LOCK:
        _CACHE[url] = dict(value)


def fetch_page(url: str, *, retries: int = 2, timeout: tuple[float, float] = (6, 10), use_cache: bool = True) -> dict:
    """Fetch a public page with one retry. Records status, text and links."""
    url = str(url or "").strip()
    empty = {
        "url": url, "final_url": url, "ok": False, "status": None, "text": "",
        "title": "", "links": [], "error": None, "blocked": False,
        "not_found": False, "unreachable": False, "html": "",
    }
    if not url or not url.startswith(("http://", "https://")):
        empty["error"] = "missing/unsafe URL"
        empty["unreachable"] = True
        return empty
    if not webfetch.is_safe_public_url(url):
        empty["error"] = "unsafe URL"
        empty["unreachable"] = True
        return empty
    if use_cache:
        hit = _cache_get(url)
        if hit is not None:
            return hit

    last_error = ""
    last_status: int | None = None
    for attempt in range(max(1, retries)):
        try:
            res = webfetch.local_fetch(url, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            res = {"url": url, "status": None, "title": "", "text": "", "links": [], "error": str(exc)[:160]}
        status = res.get("status")
        last_status = status
        err = str(res.get("error") or "")
        text = str(res.get("text") or "")
        title = str(res.get("title") or "")
        if status == 404 or status == 410:
            out = {**empty, "status": status, "final_url": res.get("url") or url,
                   "title": title, "not_found": True, "error": f"HTTP {status}"}
            if use_cache:
                _cache_put(url, out)
            return out
        if status in _TRANSIENT_STATUSES or (status and int(status) >= 500) or "robots_disallowed" in err.lower():
            # Bot protection / rate limit / temporary server error is not proof
            # of a permanently dead website, but it is also not a verified
            # homepage/contact footprint for social-link checks.
            out = {**empty, "status": status, "final_url": res.get("url") or url,
                   "title": title, "ok": False, "blocked": True,
                   "error": err or f"HTTP {status}"}
            if use_cache:
                _cache_put(url, out)
            return out
        if status and 200 <= int(status) < 400 and err and (
            "blocked or empty content" in err.lower()
            or "thin content" in err.lower()
            or "pdf_no_text" in err.lower()
        ):
            # HTTP 200 with JS-only/empty body: not proof of a dead website,
            # but not a verified page footprint either.
            out = {**empty, "status": status, "final_url": res.get("url") or url,
                   "title": title, "ok": False, "blocked": True,
                   "text": text, "error": err}
            if use_cache:
                _cache_put(url, out)
            return out
        if not err and text:
            short = len(text) < 1800
            is_soft_404 = bool(
                short and (_SOFT_404_RE.search(title) or _SOFT_404_RE.search(text[:1200]))
            )
            parked = bool(short and _PARKED_RE.search(text[:2500]))
            out = {
                **empty,
                "url": url,
                "final_url": res.get("url") or url,
                "ok": not is_soft_404 and not parked,
                "status": status,
                "text": text,
                "title": title,
                "links": [str(u) for u in (res.get("links") or []) if isinstance(u, str)],
                "error": ("soft 404 / page-not-found content" if is_soft_404
                          else "parked/expired domain page" if parked else None),
                "not_found": is_soft_404,
                "unreachable": parked,
            }
            if use_cache:
                _cache_put(url, out)
            return out
        last_error = err or ("thin content" if status else "network error")
        # 5xx / empty / network failure: retry once with a short pause.
        if attempt + 1 < retries:
            time.sleep(0.75)

    out = {
        **empty,
        "status": last_status,
        "ok": False,
        "error": last_error or "fetch failed",
        "unreachable": True,
    }
    if use_cache:
        _cache_put(url, out)
    return out


def _fetch_social_snippet(url: str, timeout: tuple[float, float] = (5, 8)) -> dict:
    """Fetch a public social/announcement URL and extract accessible text/meta."""
    url = str(url or "").strip()
    out = {"url": url, "ok": False, "status": None, "text": "", "error": None}
    if not url.startswith(("http://", "https://")) or not webfetch.is_safe_public_url(url):
        out["error"] = "unsafe URL"
        return out
    cached = _cache_get("social:" + url)
    if cached is not None:
        return cached
    try:
        r, final_url = webfetch._get(
            url,
            {
                "User-Agent": webfetch.DEFAULT_UA,
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout,
            4,
        )
        try:
            out["status"] = r.status_code
            if r.status_code >= 400:
                out["error"] = f"HTTP {r.status_code}"
                _cache_put("social:" + url, out)
                return out
            ctype = (r.headers.get("content-type") or "").lower()
            if ctype and "html" not in ctype and "text" not in ctype and "json" not in ctype:
                out["error"] = "non-text response"
                _cache_put("social:" + url, out)
                return out
            buf = bytearray()
            for chunk in r.iter_content(65536):
                if not chunk:
                    continue
                buf.extend(chunk)
                if len(buf) >= 500_000:
                    break
            raw = bytes(buf).decode("utf-8", errors="ignore")
            parts: list[str] = []
            for pat in (
                r'<meta[^>]+(?:property|name)=["\'](?:og:description|twitter:description|description)["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:description|twitter:description|description)["\']',
                r'<title[^>]*>([^<]+)</title>',
            ):
                for m in re.finditer(pat, raw, re.I | re.S):
                    parts.append(html.unescape(m.group(1)))
            extracted = webfetch.extract_from_html(bytes(buf[:250_000]), final_url or url)
            if extracted.get("text"):
                parts.append(str(extracted.get("text"))[:6000])
            out["text"] = "\n".join(dict.fromkeys(p.strip() for p in parts if p and p.strip()))
            out["ok"] = bool(out["text"])
            if not out["ok"]:
                out["error"] = "no accessible snippet"
        finally:
            r.close()
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:160]
    _cache_put("social:" + url, out)
    return out


def _contact_link(urls: list[str], base_url: str, official_hosts: set[str]) -> str:
    for raw in urls:
        url = urljoin(base_url, raw)
        if not url.startswith(("http://", "https://")):
            continue
        host = _host(url)
        if official_hosts and not any(
            host == h or host.endswith("." + h) or h.endswith("." + host) for h in official_hosts
        ):
            continue
        if _CONTACT_PATH_RE.search(urlparse(url).path or url):
            return url
    return ""


def _same_host_or_registrable(url: str, hosts: set[str]) -> bool:
    host = _host(url)
    if not host:
        return False
    for h in hosts:
        if host == h or host.endswith("." + h) or h.endswith("." + host):
            return True
        if _registrable(host) and _registrable(host) == _registrable(h):
            return True
    return False


def _official_urls(opp: dict, source_url: str) -> tuple[str, str]:
    app = str(opp.get("application_link") or "").strip()
    src = str(source_url or opp.get("source_url") or "").strip()
    app_ok = bool(
        app.startswith(("http://", "https://"))
        and not quality._is_aggregator_url(app)
        and not quality.is_suspicious_url(app)
    )
    src_ok = bool(
        src.startswith(("http://", "https://"))
        and not quality._is_aggregator_url(src)
        and not quality.is_suspicious_url(src)
    )
    return (app if app_ok else ""), (src if src_ok else "")


def analyze_site(
    opp: dict,
    *,
    source_url: str = "",
    extra_links: list[str] | None = None,
    stored_text: str = "",
    fetched_text: str = "",
    check_social: bool = True,
    check_cancellation: bool = True,
    max_social_checks: int = 5,
    max_announcement_checks: int = 4,
    timeout: tuple[float, float] = (6, 10),
) -> dict:
    """Run website/social/cancellation checks for one opportunity."""
    opp = opp if isinstance(opp, dict) else {}
    source_url = str(source_url or opp.get("source_url") or "").strip()
    app_url, src_url = _official_urls(opp, source_url)
    official_url = app_url or src_url
    result: dict = {
        "official_url": official_url,
        "application_url": str(opp.get("application_link") or "").strip(),
        "website": {"checked": False, "ok": False, "hard_broken": False, "reason": "", "url": official_url},
        "homepage_text": "",
        "contact_text": "",
        "combined_text": str(fetched_text or stored_text or ""),
        "social": {"verified": False, "found": [], "checked_urls": [], "failed_urls": []},
        "cancellation_hits": [],
        "checked_urls": [],
        "notes": [],
    }
    if not official_url:
        reason = "no official application/source page"
        if quality.is_suspicious_url(opp.get("application_link")):
            reason = "suspicious application link domain"
        elif quality._is_aggregator_url(opp.get("application_link") or source_url):
            reason = "only an aggregator/hub page is linked"
        result["website"].update({"hard_broken": True, "reason": reason, "checked": True})
        return result
    if quality.is_suspicious_url(official_url):
        result["website"].update({
            "hard_broken": True, "reason": "suspicious domain/shortener/template host",
            "checked": True,
        })
        return result

    app_res = fetch_page(official_url, timeout=timeout)
    result["checked_urls"].append(official_url)
    if app_res.get("not_found"):
        result["website"].update({
            "checked": True, "hard_broken": True, "url": official_url,
            "status": app_res.get("status"),
            "reason": f"official page not found ({app_res.get('error')})",
        })
    elif app_res.get("unreachable"):
        result["website"].update({
            "checked": True, "hard_broken": True, "url": official_url,
            "status": app_res.get("status"),
            "reason": f"official page unreachable after retry ({app_res.get('error')})",
        })
    else:
        result["website"].update({
            "checked": True, "ok": True, "hard_broken": False, "url": official_url,
            "status": app_res.get("status"),
            "reason": "protected/transient response (not marked broken)" if app_res.get("blocked") else "",
        })

    app_text = str(app_res.get("text") or "")
    if app_text:
        result["combined_text"] = (str(fetched_text or stored_text or "") + "\n" + app_text).strip()

    official_hosts = {h for h in {_host(official_url), _host(app_url), _host(src_url)} if h}
    # Homepage: always check root of the official host (also gives footer links).
    home_url = _root_url(official_url)
    home_res = app_res
    if home_url and home_url.rstrip("/") != official_url.rstrip("/"):
        home_res = fetch_page(home_url, timeout=timeout)
        result["checked_urls"].append(home_url)
    home_text = str(home_res.get("text") or "")
    result["homepage_text"] = home_text
    if home_res.get("ok") and home_text:
        result["combined_text"] = (result["combined_text"] + "\n" + home_text).strip()

    link_pool: list[str] = []
    for src in (app_res, home_res):
        link_pool.extend(str(u) for u in (src.get("links") or []) if isinstance(u, str))

    # Contact/about page linked from the official site.
    contact_url = _contact_link(link_pool, home_url or official_url, official_hosts)
    contact_res = None
    contact_text = ""
    contact_ok = False
    if contact_url:
        contact_res = fetch_page(contact_url, timeout=timeout)
        result["checked_urls"].append(contact_url)
        contact_text = str(contact_res.get("text") or "")
        contact_ok = bool(contact_res.get("ok") and contact_text)
        if contact_text:
            result["combined_text"] = (result["combined_text"] + "\n" + contact_text).strip()
    result["contact_text"] = contact_text

    # Social links found on official pages (never aggregator footer links).
    social_links: list[str] = []
    seen_links: set[str] = set()
    for raw in link_pool:
        url = urljoin(home_url or official_url, raw)
        if url in seen_links:
            continue
        seen_links.add(url)
        if _is_social_url(url):
            social_links.append(url)
    social_links = list(dict.fromkeys(social_links))[:12]

    if check_social:
        social_checked = [u for u in (home_url or official_url, contact_url) if u]
        homepage_ok = bool(home_res.get("ok") and home_text)
        # If a contact page exists, it must load too; otherwise homepage/footer
        # plus app page is the verified footprint. Failed scrapes never count.
        failed = []
        if not homepage_ok:
            failed.append(home_url or official_url)
        if contact_url and not contact_ok:
            failed.append(contact_url)
        verified = bool(homepage_ok and not failed and (app_res.get("ok") or home_res.get("ok")))
        result["social"] = {
            "verified": verified,
            "found": social_links,
            "checked_urls": social_checked,
            "failed_urls": failed,
            "homepage_checked": homepage_ok,
            "contact_checked": bool(contact_url and contact_ok),
            "contact_found": bool(contact_url),
        }

    # Cancellation scan across the official page, homepage, contact and linked
    # public social/announcement snippets.
    if check_cancellation:
        hits: list[dict] = []
        for label, txt, src_url_for_hit in (
            ("official page", app_text, official_url),
            ("homepage", home_text, home_url or official_url),
            ("contact page", contact_text, contact_url),
        ):
            if not txt:
                continue
            for hit in quality.detect_cancellation(txt, src_url_for_hit):
                hit["source"] = label
                hits.append(hit)
        # Announcement links on the official site.
        ann_links = []
        for url in seen_links:
            if not _same_host_or_registrable(url, official_hosts):
                continue
            if _ANNOUNCEMENT_PATH_RE.search(urlparse(url).path or ""):
                ann_links.append(url)
            elif any(k in (urlparse(url).path or "").lower() for k in _TRACK_KEYWORDS) and url not in (contact_url,):
                # About/newsroom pages sometimes carry cancellation notices.
                if "/about" not in (urlparse(url).path or "").lower():
                    continue
        for url in list(dict.fromkeys(ann_links))[:max_announcement_checks]:
            if any(h.get("source_url") == url for h in hits):
                continue
            res = fetch_page(url, timeout=timeout)
            result["checked_urls"].append(url)
            for hit in quality.detect_cancellation(res.get("text") or "", url):
                hit["source"] = "announcement page"
                hits.append(hit)

        # Social links: fetch only publicly accessible snippets (no login).
        for url in social_links[:max_social_checks]:
            res = _fetch_social_snippet(url)
            if not res.get("text"):
                continue
            for hit in quality.detect_cancellation(res.get("text") or "", url):
                hit["source"] = "social/announcement snippet"
                hits.append(hit)

        # Extra stored page links (e.g. candidate meta page_links/evidence.sources)
        # limited to official/social/announcement URLs.
        for raw in extra_links or []:
            url = str(raw or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            if any(h.get("source_url") == url for h in hits):
                continue
            is_social = _is_social_url(url)
            is_ann = _same_host_or_registrable(url, official_hosts) and _ANNOUNCEMENT_PATH_RE.search(
                urlparse(url).path or ""
            )
            if not is_social and not is_ann:
                continue
            if is_social and len([1 for h in hits if h.get("source") == "social/announcement snippet"]) >= max_social_checks:
                continue
            res = _fetch_social_snippet(url) if is_social else fetch_page(url, timeout=timeout)
            if not res.get("text"):
                continue
            result["checked_urls"].append(url)
            for hit in quality.detect_cancellation(res.get("text") or "", url):
                hit["source"] = "social/announcement snippet" if is_social else "announcement page"
                hits.append(hit)
            if len(hits) >= 5:
                break

        # Deduplicate hits.
        deduped: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for hit in hits:
            key = (str(hit.get("keyword") or ""), str(hit.get("snippet") or "")[:120].lower())
            if key in seen:
                continue
            seen.add(key)
            deduped.append(hit)
            if len(deduped) >= 5:
                break
        result["cancellation_hits"] = deduped

    result["checked_urls"] = list(dict.fromkeys(u for u in result["checked_urls"] if u))
    return result


def check_cancellation_for_row(row: dict, *, extra_links: list[str] | None = None) -> list[dict]:
    """Convenience wrapper for recheck/scripts: return cancellation hits for a DB row."""
    opp = row if isinstance(row, dict) else {}
    text = str(row.get("text") or row.get("content_text") or "")
    site = analyze_site(
        opp,
        source_url=str(row.get("source_url") or ""),
        extra_links=extra_links or [],
        stored_text=text,
        check_social=False,
        check_cancellation=True,
        max_social_checks=4,
        max_announcement_checks=3,
        timeout=(5, 8),
    )
    return list(site.get("cancellation_hits") or [])
