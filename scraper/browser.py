"""Shared, lazy Playwright renderer (strictly a fallback).

A single Chromium browser + context is reused across all renders in a run.
Images, fonts, stylesheets, media and common analytics/tracker requests are
aborted so JS-heavy pages cost much less RAM and time.
"""

from __future__ import annotations

import atexit
import threading
import time

import webfetch

try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001
    sync_playwright = None

_LOCK = threading.Lock()
_STATE: dict = {"pw": None, "browser": None, "context": None, "started": 0.0}

_BLOCK_TYPES = {"image", "media", "font", "stylesheet"}
_BLOCK_URL_PARTS = (
    "google-analytics.com", "googletagmanager.com", "doubleclick.net",
    "facebook.net", "connect.facebook.net", "hotjar.com", "clarity.ms",
    "segment.io", "mixpanel.com", "amplitude.com", "intercom.io",
    "hubspot.com", "analytics.", "adsystem", "adservice", "scorecardresearch",
    "criteo", "taboola", "outbrain", "pinterest.com", "tiktok.com",
)


def _ensure_context():
    if sync_playwright is None:
        raise RuntimeError("playwright is not installed")
    if _STATE["browser"] is not None and _STATE["browser"].is_connected():
        return _STATE["context"]
    _close_locked()
    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        headless=True,
        args=["--disable-dev-shm-usage", "--no-sandbox", "--disable-gpu"],
    )
    context = browser.new_context(
        user_agent=webfetch.DEFAULT_UA,
        viewport={"width": 1280, "height": 900},
        java_script_enabled=True,
    )

    def _route(route):
        req = route.request
        try:
            rtype = req.resource_type
            url = (req.url or "").lower()
        except Exception:  # noqa: BLE001
            route.abort()
            return
        if rtype in _BLOCK_TYPES or any(p in url for p in _BLOCK_URL_PARTS):
            try:
                route.abort()
            except Exception:  # noqa: BLE001
                pass
            return
        try:
            route.continue_()
        except Exception:  # noqa: BLE001
            pass

    context.route("**/*", _route)
    _STATE.update({"pw": pw, "browser": browser, "context": context, "started": time.monotonic()})
    return context


def _close_locked() -> None:
    for key in ("context", "browser"):
        obj = _STATE.get(key)
        if obj is not None:
            try:
                obj.close()
            except Exception:  # noqa: BLE001
                pass
            _STATE[key] = None
    pw = _STATE.get("pw")
    if pw is not None:
        try:
            pw.stop()
        except Exception:  # noqa: BLE001
            pass
        _STATE["pw"] = None


def close() -> None:
    with _LOCK:
        _close_locked()


def render(url: str, timeout_ms: int = 25000, wait_ms: int = 800) -> dict:
    """Render a URL with the shared browser context. Returns
    ``{url,title,text,links,link_pairs,error}``."""
    out = {
        "url": url, "title": "", "text": "", "links": [], "link_pairs": [],
        "image": "", "image_alt": "", "logo": "", "error": None,
    }
    if not webfetch.is_safe_public_url(url):
        out["error"] = "unsafe URL"
        return out
    if sync_playwright is None:
        out["error"] = "playwright not installed"
        return out
    with _LOCK:
        try:
            context = _ensure_context()
        except Exception as exc:  # noqa: BLE001
            out["error"] = f"browser launch failed: {str(exc)[:140]}"
            return out
        page = None
        try:
            page = context.new_page()
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            if wait_ms:
                page.wait_for_timeout(wait_ms)
            out["title"] = page.title() or ""
            out["text"] = page.inner_text("body") or ""
            pairs = page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => [e.href, (e.innerText || e.textContent || '').trim()])",
            )
            out["link_pairs"] = [(str(u), str(t)[:200]) for u, t in pairs if u]
            out["links"] = list(dict.fromkeys(u for u, _ in out["link_pairs"]))
            # Extract media candidates from the rendered DOM (og:image, twitter:image,
            # icons, largest content image). Images/fonts/CSS are blocked in this
            # context, but their DOM attributes are still present and useful for
            # the media pipeline's JS-page fallback.
            try:
                assets = page.evaluate(
                    """() => {
                      const abs = (u) => { try { return new URL(u, location.href).href; } catch (e) { return ''; } };
                      const meta = (sel) => [...document.querySelectorAll(sel)]
                        .map(m => ({ url: abs(m.getAttribute('content') || ''), alt: '' }))
                        .filter(x => x.url && /^https?:/i.test(x.url));
                      const og = meta('meta[property="og:image"],meta[property="og:image:url"],meta[property="og:image:secure_url"]');
                      const tw = meta('meta[name="twitter:image"],meta[name="twitter:image:src"],meta[property="twitter:image"]');
                      const altEl = document.querySelector('meta[property="og:image:alt"],meta[name="twitter:image:alt"]');
                      const alt = altEl ? (altEl.getAttribute('content') || '') : '';
                      const icons = [...document.querySelectorAll('link[rel*="icon"]')].map(l => {
                        const href = abs(l.getAttribute('href') || '');
                        const rel = (l.getAttribute('rel') || '').toLowerCase();
                        const sizes = (l.getAttribute('sizes') || '');
                        const m = sizes.match(/(\\d+)\\s*[xX]\\s*(\\d+)/);
                        let score = 0;
                        if (href.toLowerCase().split('?')[0].endsWith('.svg')) score = 10000;
                        else if (rel.includes('apple-touch')) score = 1000 + (m ? parseInt(m[1], 10) : 180);
                        else score = 100 + (m ? parseInt(m[1], 10) : 32);
                        return { url: href, score };
                      }).filter(x => x.url && /^https?:/i.test(x.url)).sort((a, b) => b.score - a.score);
                      const imgs = [...document.querySelectorAll('img')].map(img => {
                        const srcs = (img.getAttribute('srcset') || '').split(',').map(s => s.trim().split(/\\s+/)[0]).filter(Boolean);
                        const src = abs(img.currentSrc || img.getAttribute('src') || srcs[srcs.length - 1] || '');
                        const w = parseInt(img.getAttribute('width') || '0', 10) || img.naturalWidth || 0;
                        const h = parseInt(img.getAttribute('height') || '0', 10) || img.naturalHeight || 0;
                        const hint = ((img.className || '') + ' ' + (img.id || '') + ' ' + (img.alt || '') + ' ' + src).toLowerCase();
                        const inChrome = !!img.closest('header,footer,nav,aside');
                        return { url: src, w, h, alt: img.alt || '', hint, inChrome };
                      }).filter(x => x.url && /^https?:/i.test(x.url));
                      const hero = og.concat(tw).slice(0, 6).concat(imgs.filter(i => !i.inChrome && !/logo|icon|avatar|badge/.test(i.hint) && (!i.w || i.w >= 300)).sort((a, b) => (b.w * b.h) - (a.w * a.h)).slice(0, 4).map(i => ({ url: i.url, alt: i.alt || '' })));
                      const logoImg = imgs.filter(i => /logo|brand/.test(i.hint) && !/sprite|placeholder/.test(i.hint)).sort((a, b) => (b.w * b.h) - (a.w * a.h))[0];
                      return { hero, logos: icons.map(i => i.url), logoImg: logoImg ? logoImg.url : '' };
                    }"""
                ) or {}
                hero = assets.get("hero") or []
                if hero:
                    out["image"] = str(hero[0].get("url") or "")[:2000]
                    out["image_alt"] = str(alt or hero[0].get("alt") or "")[:300]
                logos = assets.get("logos") or []
                out["logo"] = str((logos[0] if logos else assets.get("logoImg")) or "")[:2000]
            except Exception:  # noqa: BLE001
                pass
        except Exception as exc:  # noqa: BLE001
            out["error"] = str(exc)[:200]
        finally:
            if page is not None:
                try:
                    page.close()
                except Exception:  # noqa: BLE001
                    pass
    return out


atexit.register(close)
