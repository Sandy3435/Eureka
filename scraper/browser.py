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
    out = {"url": url, "title": "", "text": "", "links": [], "link_pairs": [], "error": None}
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
