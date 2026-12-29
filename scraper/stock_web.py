"""Free stock-photo search-page scraper (Pexels) with a persistent local cache.

Pexels' public search pages are used when no ``PEXELS_API_KEY`` is configured
(the API key path lives in ``media.py``). Search results carry useful alt text,
which lets the media pipeline pick thematically relevant candidates before
vision validation. The pool is cached on disk so the scraper and backfill jobs
do not re-open the browser for queries that were already collected.

Only public Pexels photo pages and images are read. Pexels photos are free to
use under the Pexels licence; attribution is stored with each selected photo.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse

DEFAULT_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".state", "pexels_pool.json")

# Alt text that reveals the photo is unsuitable as an opportunity cover
# (graphics/watermarks, political/military/celebrity imagery, minors, etc.).
SKIP_ALT_RE = re.compile(
    r"\b(?:illustration|vector|drawing|cartoon|clipart|clip\s*art|logo|wordmark|"
    r"poster|flyer|banner|infographic|diagram|chart|graph|screenshot|mockup|"
    r"template|watermark|text\s+overlay|quote|typography|calligraphy|"
    r"3d\s*render|rendering|cgi|"
    r"politician|president|prime\s+minister|first\s+lady|trump|putin|biden|"
    r"obama|macron|modi|zelensky|dalai\s+lama|celebrity|soldier|military|army|"
    r"navy|war|weapon|rifle|tank|protest|riot|police|prison|"
    r"child|children|kid|kids|toddler|infant|baby|elementary|kindergarten|"
    r"pupil|pupils|primary\s+school|middle\s+school|high\s+school|teen|teens|"
    r"teenager|teenagers|adolescent|adolescents|"
    r"schoolchildren|schoolchild|schoolgirl|schoolboy)\b",
    re.I,
)

_PHOTO_ID_RE = re.compile(r"images\.pexels\.com/photos/(\d+)/")
_CACHE_LOCK = threading.Lock()
_SCRAPE_LOCK = threading.Lock()
_MEM_POOLS: dict[str, tuple[float, int, dict[str, list[dict]]]] = {}


def cache_path(explicit: str = "") -> str:
    return (explicit or os.getenv("MEDIA_PEXELS_CACHE", "").strip() or DEFAULT_CACHE)


def _clean_query(query: str) -> str:
    return " ".join(str(query or "").split()).strip().lower()


def load_pool(path: str = "") -> dict[str, list[dict]]:
    target = cache_path(path)
    try:
        st = os.stat(target)
        sig = (st.st_mtime, st.st_size)
    except OSError:
        return {}
    with _CACHE_LOCK:
        cached = _MEM_POOLS.get(target)
        if cached and cached[0] == sig[0] and cached[1] == sig[1]:
            return cached[2]
    try:
        with open(target, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(data, dict):
        return {}
    rows = data.get("queries") if isinstance(data.get("queries"), dict) else data
    out: dict[str, list[dict]] = {}
    for key, items in rows.items():
        if not isinstance(items, list):
            continue
        clean_items = [dict(it) for it in items if isinstance(it, dict) and it.get("hd_url")]
        if clean_items:
            out[str(key)] = clean_items
    with _CACHE_LOCK:
        _MEM_POOLS[target] = (sig[0], sig[1], out)
    return out


def save_pool(pool: dict[str, list[dict]], path: str = "") -> None:
    target = cache_path(path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with _CACHE_LOCK:
        payload = {"updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "queries": {k: v for k, v in pool.items() if v}}
        tmp = f"{target}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, target)
        _MEM_POOLS.pop(target, None)


def _normalize_item(raw: dict) -> dict | None:
    src = str(raw.get("src") or "")
    m = _PHOTO_ID_RE.search(src)
    pid = str(raw.get("id") or (m.group(1) if m else "")).strip()
    if not pid.isdigit():
        return None
    alt = re.sub(r"\s+", " ", str(raw.get("alt") or "")).strip()
    alt = re.sub(r"^Free\s+", "", alt, flags=re.I)
    alt = re.sub(r"\s+Stock Photo$", "", alt, flags=re.I).strip()
    if alt and SKIP_ALT_RE.search(alt):
        return None
    hd_url = (
        f"https://images.pexels.com/photos/{pid}/pexels-photo-{pid}.jpeg"
        "?auto=compress&cs=tinysrgb&w=1920"
    )
    landing = str(raw.get("href") or "").strip()
    if not landing.startswith(("http://", "https://")):
        landing = f"https://www.pexels.com/photo/{pid}/"
    return {
        "id": pid,
        "alt": alt[:300],
        "hd_url": hd_url,
        "landing": landing.split("?", 1)[0],
        "source": "pexels",
    }


def _scrape_batch(queries: list[str], log=print, wait_ms: int = 1000,
                  scrolls: int = 4) -> dict[str, list[dict]]:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        log(f"[stock] playwright unavailable: {str(exc)[:100]}")
        return {}
    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    out: dict[str, list[dict]] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        try:
            for idx, query in enumerate(queries, 1):
                qkey = _clean_query(query)
                url = (
                    "https://www.pexels.com/search/"
                    + urllib.parse.quote_plus(query)
                    + "/?orientation=landscape"
                )
                items: list[dict] = []
                # Pexels returns empty result grids when the same browser
                # context navigates between search queries, so use a fresh
                # context per query (browser itself stays warm).
                ctx = None
                try:
                    ctx = browser.new_context(
                        user_agent=ua, locale="en-US",
                        viewport={"width": 1440, "height": 1000},
                    )
                    page = ctx.new_page()
                    page.goto(url, timeout=30000, wait_until="domcontentloaded")
                    page.wait_for_timeout(wait_ms)
                    for _ in range(max(0, scrolls)):
                        page.mouse.wheel(0, 2400)
                        page.wait_for_timeout(320)
                    raw_items = page.evaluate(
                        """() => {
                          const out = []; const seen = new Set();
                          for (const img of document.querySelectorAll('img')) {
                            const src = img.currentSrc || img.src || '';
                            const m = src.match(/photos\\/(\\d+)\\//);
                            if (!m || seen.has(m[1])) continue;
                            if (src.includes('h=40') || src.includes('w=40')) continue;
                            seen.add(m[1]);
                            const a = img.closest('a');
                            let href = a ? (a.href || '') : '';
                            if (!href || href.includes('/search/')) href = '';
                            out.push({id: m[1], src, alt: img.alt || '', href});
                          }
                          return out;
                        }"""
                    )
                    seen_ids: set[str] = set()
                    for raw in raw_items or []:
                        item = _normalize_item(raw)
                        if not item or item["id"] in seen_ids:
                            continue
                        seen_ids.add(item["id"])
                        items.append(item)
                        if len(items) >= 60:
                            break
                except Exception as exc:  # noqa: BLE001
                    try:
                        log(f"[stock {idx}/{len(queries)}] {query!r} failed: {str(exc)[:140]}")
                    except Exception:  # noqa: BLE001
                        pass
                finally:
                    if ctx is not None:
                        try:
                            ctx.close()
                        except Exception:  # noqa: BLE001
                            pass
                if items:
                    out[qkey] = items
                try:
                    log(f"[stock {idx}/{len(queries)}] {query!r} -> {len(items)} photos")
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.2)
        finally:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
    return out


def prefetch_queries(queries: list[str], *, path: str = "", log=print,
                     wait_ms: int = 1000, scrolls: int = 4) -> dict[str, list[dict]]:
    """Ensure every query has a cached candidate list, scraping only missing ones."""
    pool = load_pool(path)
    missing: list[str] = []
    seen: set[str] = set()
    for query in queries:
        clean = " ".join(str(query or "").split()).strip()
        key = _clean_query(clean)
        if not key or key in seen or key in pool:
            continue
        seen.add(key)
        missing.append(clean)
    if not missing:
        return pool
    with _SCRAPE_LOCK:
        # Another worker may have filled some queries while we waited.
        pool = load_pool(path)
        missing = [q for q in missing if _clean_query(q) not in pool]
        for start in range(0, len(missing), 10):
            batch = missing[start:start + 10]
            fresh = _scrape_batch(batch, log=log, wait_ms=wait_ms, scrolls=scrolls)
            pool.update(fresh)
            save_pool(pool, path)
    return pool


def get_query_items(query: str, *, path: str = "", log=None,
                    allow_scrape: bool = True) -> list[dict]:
    """Return cached candidates for a query, optionally scraping on demand."""
    key = _clean_query(query)
    if not key:
        return []
    pool = load_pool(path)
    if key in pool:
        return pool[key]
    if not allow_scrape:
        return []
    with _SCRAPE_LOCK:
        pool = load_pool(path)
        if key in pool:
            return pool[key]
        fresh = _scrape_batch([query], log=log or (lambda *_: None))
        pool.update({k: v for k, v in fresh.items() if v})
        save_pool(pool, path)
        return pool.get(key, [])
