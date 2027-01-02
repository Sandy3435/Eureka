"""Shared, lazy Playwright renderer (strictly a fallback).

A single Chromium browser + context is reused across all renders in a run.
Images, fonts, stylesheets, media and common analytics/tracker requests are
aborted so JS-heavy pages cost much less RAM and time.
"""

from __future__ import annotations

import atexit
import queue as _queue
import threading
import time

import webfetch

try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001
    sync_playwright = None

_LOCK = threading.Lock()
_STATE: dict = {
    "pw": None, "browser": None, "context": None, "media_context": None, "started": 0.0,
}
# Playwright's sync API is thread-affine AND refuses to run inside any thread
# that has an active asyncio loop. A single dedicated daemon worker thread
# guarantees Playwright always runs on a clean OS thread with zero loop conflict.
_MEDIA_LOCAL = threading.local()
_MEDIA_STATES: list[dict] = []
_MEDIA_STATES_LOCK = threading.Lock()
_WORKER_LOCK = threading.Lock()
_WORKER_THREAD: threading.Thread | None = None
_WORKER_QUEUE: "_queue.Queue[tuple | None]" = _queue.Queue()


def _worker_loop() -> None:
    while True:
        item = _WORKER_QUEUE.get()
        if item is None:
            try:
                _close_locked()
                _close_media_locked()
            finally:
                _WORKER_QUEUE.task_done()
            break
        fn, args, kwargs, box, done = item
        try:
            box["value"] = fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc
        finally:
            done.set()
            _WORKER_QUEUE.task_done()


def _ensure_worker() -> None:
    global _WORKER_THREAD
    with _WORKER_LOCK:
        if _WORKER_THREAD is None or not _WORKER_THREAD.is_alive():
            _WORKER_THREAD = threading.Thread(
                target=_worker_loop, name="eureka-playwright-worker", daemon=True
            )
            _WORKER_THREAD.start()


def _run_on_worker(fn, *args, timeout: float = 45.0, **kwargs):
    if threading.current_thread() is _WORKER_THREAD:
        return fn(*args, **kwargs)
    _ensure_worker()
    box: dict = {}
    done = threading.Event()
    _WORKER_QUEUE.put((fn, args, kwargs, box, done))
    if not done.wait(timeout=timeout):
        raise TimeoutError(f"playwright worker timed out after {timeout:.0f}s")
    if "error" in box:
        raise box["error"]
    return box.get("value")

_BLOCK_TYPES = {"image", "media", "font", "stylesheet"}
_BLOCK_URL_PARTS = (
    "google-analytics.com", "googletagmanager.com", "doubleclick.net",
    "facebook.net", "connect.facebook.net", "hotjar.com", "clarity.ms",
    "segment.io", "mixpanel.com", "amplitude.com", "intercom.io",
    "hubspot.com", "analytics.", "adsystem", "adservice", "scorecardresearch",
    "criteo", "taboola", "outbrain", "pinterest.com", "tiktok.com",
)


def _ensure_browser():
    """Start at most ONE sync_playwright() + Chromium instance on the worker thread.

    Calling sync_playwright().start() twice on the same thread triggers Playwright's
    'using Playwright Sync API inside the asyncio loop' error. Reusing one browser
    with two isolated contexts (text vs media) avoids that completely and cuts RAM.
    """
    if sync_playwright is None:
        raise RuntimeError("playwright is not installed")
    if _STATE["browser"] is not None and _STATE["browser"].is_connected():
        return _STATE["browser"]
    _close_locked()
    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        headless=True,
        args=["--disable-dev-shm-usage", "--no-sandbox", "--disable-gpu"],
    )
    _STATE.update({"pw": pw, "browser": browser, "started": time.monotonic()})
    return browser


def _ensure_context():
    browser = _ensure_browser()
    if _STATE.get("context") is not None:
        return _STATE["context"]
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
    _STATE["context"] = context
    return context


def _close_locked() -> None:
    for key in ("media_context", "context", "browser"):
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


def _media_state() -> dict:
    st = getattr(_MEDIA_LOCAL, "state", None)
    if st is None:
        st = {"pw": None, "browser": None, "context": None, "started": 0.0}
        _MEDIA_LOCAL.state = st
        with _MEDIA_STATES_LOCK:
            _MEDIA_STATES.append(st)
    return st


def _close_media_state(st: dict) -> None:
    for key in ("context", "browser"):
        obj = st.get(key)
        if obj is not None:
            try:
                obj.close()
            except Exception:  # noqa: BLE001
                pass
            st[key] = None
    pw = st.get("pw")
    if pw is not None:
        try:
            pw.stop()
        except Exception:  # noqa: BLE001
            pass
        st["pw"] = None


def _ensure_media_context():
    """Isolated media context on the shared worker browser: images + CSS ARE
    allowed so rendered hero/banner images and computed background URLs exist."""
    browser = _ensure_browser()
    if _STATE.get("media_context") is not None:
        return _STATE["media_context"]
    context = browser.new_context(
        user_agent=webfetch.DEFAULT_UA,
        viewport={"width": 1366, "height": 900},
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
        # Block only heavy media/fonts and analytics; allow images + stylesheets.
        if rtype in ("media", "font") or any(p in url for p in _BLOCK_URL_PARTS):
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
    _STATE["media_context"] = context
    return context


def _close_media_locked() -> None:
    with _MEDIA_STATES_LOCK:
        states = list(_MEDIA_STATES)
    for st in states:
        _close_media_state(st)


def close_media_thread() -> None:
    """Close the calling thread's media browser (safe to call from that thread)."""
    st = getattr(_MEDIA_LOCAL, "state", None)
    if st is not None:
        _close_media_state(st)


def close() -> None:
    global _WORKER_THREAD
    with _WORKER_LOCK:
        t = _WORKER_THREAD
        if t is not None and t.is_alive() and threading.current_thread() is not t:
            _WORKER_QUEUE.put(None)
            t.join(timeout=5.0)
            _WORKER_THREAD = None
            return
    with _LOCK:
        _close_locked()
        _close_media_locked()


_MEDIA_EXTRACT_JS = r"""() => {
  const abs = (u) => { try { return new URL(u, location.href).href; } catch (e) { return ''; } };
  const metaRows = [...document.querySelectorAll('meta[property],meta[name],meta[itemprop]')].map(m => ({
    key: (m.getAttribute('property') || m.getAttribute('name') || m.getAttribute('itemprop') || '').trim().toLowerCase(),
    content: (m.getAttribute('content') || '').trim(),
  })).filter(x => x.key && x.content);
  const jsonld = [...document.querySelectorAll('script[type*="ld+json"]')].map(s => (s.textContent || '').trim()).filter(Boolean).slice(0, 20);
  const icons = [...document.querySelectorAll('link[rel*="icon"],link[rel="manifest"]')].map(l => {
    const sizes = l.getAttribute('sizes') || '';
    const m = sizes.match(/(\d+)\s*[xX]\s*(\d+)/);
    return {
      url: abs(l.getAttribute('href') || ''),
      rel: (l.getAttribute('rel') || '').toLowerCase(),
      sizes: sizes,
      size: m ? parseInt(m[1], 10) : 0,
      type: l.getAttribute('type') || '',
    };
  }).filter(x => x.url && /^https?:/i.test(x.url));
  const bestFromSrcset = (raw) => {
    const parts = String(raw || '').split(',').map(s => s.trim()).filter(Boolean).map(s => {
      const bits = s.split(/\s+/);
      const u = bits[0] || '';
      const d = bits[1] || '';
      let score = 1;
      const w = /^(\d+)w$/i.exec(d);
      const x = /^([\d.]+)x$/i.exec(d);
      if (w) score = parseInt(w[1], 10) || 1;
      else if (x) score = Math.round((parseFloat(x[1]) || 1) * 1000);
      return { u, score };
    }).filter(x => x.u);
    if (!parts.length) return '';
    parts.sort((a, b) => b.score - a.score);
    return parts[0].u;
  };
  const imgs = [...document.querySelectorAll('img')].map(img => {
    const srcsetBest = bestFromSrcset(img.getAttribute('srcset') || '');
    let pictureBest = '';
    let pictureAlt = '';
    const pic = img.closest('picture');
    if (pic) {
      const picImg = pic.querySelector('img');
      if (picImg && picImg.alt) pictureAlt = picImg.alt || '';
      for (const source of [...pic.querySelectorAll('source')]) {
        const b = bestFromSrcset(source.getAttribute('srcset') || '');
        if (b) { pictureBest = b; break; }
      }
    }
    const cur = img.currentSrc || img.getAttribute('src') || pictureBest || srcsetBest || '';
    const rect = img.getBoundingClientRect();
    const hint = ((img.className && img.className.baseVal !== undefined ? img.className.baseVal : img.className) || '') + ' ' + (img.id || '') + ' ' + (img.alt || pictureAlt || '') + ' ' + cur;
    return {
      src: img.getAttribute('src') ? abs(img.getAttribute('src')) : '',
      currentSrc: cur ? abs(cur) : '',
      bestSrcset: abs(srcsetBest || pictureBest || '' || ''),
      srcset: abs(srcsetBest || ''),
      pictureSrcset: abs(pictureBest || ''),
      alt: img.alt || pictureAlt || '',
      width: parseInt(img.getAttribute('width') || '0', 10) || 0,
      height: parseInt(img.getAttribute('height') || '0', 10) || 0,
      naturalWidth: img.naturalWidth || 0,
      naturalHeight: img.naturalHeight || 0,
      rect: { x: rect.x, y: rect.y, w: rect.width, h: rect.height },
      inChrome: !!img.closest('header,footer,nav,aside'),
      hint: hint.toLowerCase(),
    };
  }).filter(x => x.currentSrc && /^https?:/i.test(x.currentSrc));
  const backgrounds = [];
  const bgRe = /url\(\s*(['"]?)(.*?)\1\s*\)/gi;
  const all = document.querySelectorAll('body *');
  const limit = Math.min(all.length, 3500);
  for (let i = 0; i < limit; i++) {
    const el = all[i];
    let bg = '';
    try { bg = getComputedStyle(el).backgroundImage || ''; } catch (e) { continue; }
    if (!bg || bg === 'none' || bg.indexOf('url(') === -1) continue;
    const rect = el.getBoundingClientRect();
    const tag = (el.tagName || '').toLowerCase();
    const cls = (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className) || '';
    const hint = (cls + ' ' + (el.id || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + tag).toLowerCase();
    const heroish = /hero|banner|masthead|jumbotron|splash|cover|featured|landing/.test(hint);
    if (!heroish && !(rect.width >= 300 && rect.height >= 160 && rect.top < window.innerHeight * 1.5 && rect.bottom > 0)) continue;
    bgRe.lastIndex = 0;
    let m;
    while ((m = bgRe.exec(bg)) !== null) {
      const raw = (m[2] || '').trim();
      if (!raw || /^data:|^blob:/i.test(raw)) continue;
      backgrounds.push({
        url: abs(raw), width: Math.round(rect.width), height: Math.round(rect.height),
        top: Math.round(rect.top), hint: hint,
        inChrome: !!el.closest('header,footer,nav,aside'),
      });
    }
  }
  const videos = [...document.querySelectorAll('video[poster]')].map(v => ({ poster: abs(v.getAttribute('poster') || '') })).filter(x => x.poster && /^https?:/i.test(x.poster));
  return {
    title: document.title || '',
    url: location.href,
    meta: metaRows,
    jsonld: jsonld,
    icons: icons,
    imgs: imgs,
    backgrounds: backgrounds,
    videos: videos,
    html: document.documentElement ? document.documentElement.outerHTML : '',
  };
}"""


def _render_media_impl(url: str, timeout_ms: int = 12000, wait_ms: int = 700) -> dict:
    """Full headless render (images + CSS enabled) for cover/logo extraction.

    Returns ``{url, title, html, meta, jsonld, icons, images, backgrounds, videos, error}``.
    Only used when the static HTTP fetch finds zero valid large images.
    """
    out = {
        "url": url, "title": "", "html": "", "meta": [], "jsonld": [],
        "icons": [], "images": [], "backgrounds": [], "videos": [],
        "error": None, "rendered": True,
    }
    if not url or not str(url).startswith(("http://", "https://")):
        out["error"] = "bad url"
        return out
    try:
        if not webfetch.is_safe_public_url(url):
            out["error"] = "unsafe URL"
            return out
    except Exception:  # noqa: BLE001
        out["error"] = "unsafe URL"
        return out
    if sync_playwright is None:
        out["error"] = "playwright not installed"
        return out
    try:
        context = _ensure_media_context()
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"browser launch failed: {str(exc)[:140]}"
        return out
    page = None
    try:
        page = context.new_page()
        page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=2500)
        except Exception:  # noqa: BLE001
            pass
        if wait_ms:
            page.wait_for_timeout(wait_ms)
        # Trigger lazy-loaded hero images, wait for in-flight images, then return
        # to the top before reading the rendered DOM.
        try:
            page.evaluate(
                """async () => {
                  try {
                    const h = Math.max(document.body ? document.body.scrollHeight : 0,
                                        document.documentElement ? document.documentElement.scrollHeight : 0);
                    window.scrollTo(0, Math.min(Math.max(420, Math.round(h * 0.35)), 1100));
                    await new Promise(r => setTimeout(r, 300));
                    const pending = [...document.images].filter(img => !img.complete);
                    if (pending.length) {
                      await Promise.race([
                        Promise.all(pending.map(img => new Promise(res => {
                          img.addEventListener('load', res, { once: true });
                          img.addEventListener('error', res, { once: true });
                          setTimeout(res, 1200);
                        }))),
                        new Promise(r => setTimeout(r, 1200)),
                      ]);
                    }
                    window.scrollTo(0, 0);
                    await new Promise(r => setTimeout(r, 80));
                  } catch (e) {}
                }"""
            )
        except Exception:  # noqa: BLE001
            pass
        data = page.evaluate(_MEDIA_EXTRACT_JS) or {}
        out["url"] = str(data.get("url") or page.url or url)
        out["title"] = str(data.get("title") or "")
        html = str(data.get("html") or "")
        out["html"] = html[:1_800_000]
        meta = data.get("meta") or []
        out["meta"] = meta
        # Normalise rendered imgs -> "images" used by media._extract_rendered_assets.
        out["images"] = data.get("imgs") or []
        out["backgrounds"] = data.get("backgrounds") or []
        out["icons"] = data.get("icons") or []
        out["videos"] = data.get("videos") or []
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:200]
    finally:
        if page is not None:
            try:
                page.close()
            except Exception:  # noqa: BLE001
                pass
    return out


def render_media(url: str, timeout_ms: int = 12000, wait_ms: int = 700) -> dict:
    """Full headless render executed on the dedicated non-asyncio worker thread."""
    if not url or not str(url).startswith(("http://", "https://")):
        return {
            "url": url, "title": "", "html": "", "meta": [], "jsonld": [],
            "icons": [], "images": [], "backgrounds": [], "videos": [],
            "error": "bad url", "rendered": True,
        }
    try:
        return _run_on_worker(
            _render_media_impl, url, timeout_ms=timeout_ms, wait_ms=wait_ms,
            timeout=max(20.0, timeout_ms / 1000.0 + 15.0),
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "url": url, "title": "", "html": "", "meta": [], "jsonld": [],
            "icons": [], "images": [], "backgrounds": [], "videos": [],
            "error": f"browser launch failed: {str(exc)[:140]}", "rendered": True,
        }


def _render_impl(url: str, timeout_ms: int = 25000, wait_ms: int = 800) -> dict:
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


def render(url: str, timeout_ms: int = 25000, wait_ms: int = 800) -> dict:
    """Render a URL on the dedicated non-asyncio Playwright worker thread."""
    try:
        return _run_on_worker(
            _render_impl, url, timeout_ms=timeout_ms, wait_ms=wait_ms,
            timeout=max(25.0, timeout_ms / 1000.0 + 15.0),
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "url": url, "title": "", "text": "", "links": [], "link_pairs": [],
            "image": "", "image_alt": "", "logo": "",
            "error": f"browser launch failed: {str(exc)[:140]}",
        }


atexit.register(close)
