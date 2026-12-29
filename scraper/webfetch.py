"""Local, quota-free web fetching for the Eureka scraper.

Most scholarship/opportunity pages are static HTML, so fetching them directly with
`requests` and extracting the main text with `lxml` is free, fast (~0.5-2s) and
avoids burning the paid/managed fetch allowances. Managed fetchers (TinyFish /
Context.dev) and Playwright remain as fallbacks for JS-heavy or bot-protected pages.

This module also implements basic crawling etiquette:
  * robots.txt is honoured (per-origin cache, fail-open on network errors)
  * a minimum delay per host
  * 429/503 Retry-After is respected via a per-host cooldown
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import time
import urllib.robotparser
from urllib.parse import urljoin, urlparse

import requests

try:  # lxml is a hard requirement, but keep the import error readable
    import lxml.html as lxml_html
except Exception:  # pragma: no cover - exercised only when lxml is missing
    lxml_html = None

try:  # BeautifulSoup is a second-opinion extractor for very short pages
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover - declared in requirements.txt
    BeautifulSoup = None

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

POLITE_DELAY = 0.8          # seconds between requests to the same host
ROBOTS_TIMEOUT = 5.0
MAX_BYTES = 2_000_000       # 2 MB is plenty for a scholarship page

# Text of a challenge/consent wall rather than the real page.
BLOCKED_MARKERS = (
    "just a moment",
    "enable javascript",
    "performing security verification",
    "attention required",
    "checking your browser",
    "cf-browser-verification",
    "access denied",
    "captcha",
    "verify you are human",
)

_last_hit: dict[str, float] = {}
_cooldown: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}
_page_cache: dict[str, dict] = {}
PAGE_CACHE_MAX = 200


def origin_of(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme.lower()}://{p.netloc.lower()}"


_BLOCKED_HOST_SUFFIXES = (
    ".local", ".localhost", ".internal", ".home", ".lan", ".arpa",
)
_BLOCKED_HOSTS = {
    "localhost", "metadata", "metadata.google.internal",
    "169.254.169.254", "100.100.100.200",
}


def is_safe_public_url(url: str) -> bool:
    """Reject non-HTTP(S) and private/internal targets before fetching.

    The scraper follows links from untrusted pages, so without this check a page
    could point it at localhost, a private RFC1918 host or a cloud metadata
    endpoint (SSRF). DNS is resolved here and on every redirect; literal IPs are
    checked directly.
    """
    try:
        p = urlparse(url)
    except Exception:  # noqa: BLE001
        return False
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        port = p.port
    except ValueError:
        return False
    # Scholarships never need odd ports; restricting them also blocks internal
    # services such as Redis/Postgres that may listen on a public hostname.
    if port not in (None, 80, 443):
        return False

    host = p.hostname.strip("[]").lower().rstrip(".")
    if not host or host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_HOST_SUFFIXES):
        return False

    try:
        addrs = socket.getaddrinfo(host, port or (443 if p.scheme == "https" else 80),
                                   type=socket.SOCK_STREAM)
    except OSError:
        return False
    for info in addrs:
        raw_ip = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            return False
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


def _get(
    url: str,
    headers: dict,
    timeout: tuple[float, float],
    max_redirects: int = 5,
):
    """GET with a small redirect cap and manual redirect following.

    `requests` defaults to 30 redirects, so a redirect loop can burn 60+ seconds
    before failing. Five hops is enough for real pages.
    """
    current = url
    for _ in range(max_redirects + 1):
        if not is_safe_public_url(current):
            raise ValueError(f"refusing non-public URL: {current[:120]}")
        r = requests.get(
            current,
            headers=headers,
            timeout=timeout,
            allow_redirects=False,
            stream=True,
        )
        if r.is_redirect and r.headers.get("location"):
            nxt = urljoin(current, r.headers["location"])
            r.close()
            if nxt == current:
                break
            current = nxt
            continue
        return r, current
    raise requests.TooManyRedirects(f"exceeded {max_redirects} redirects")


def robots_allowed(url: str, ua: str = DEFAULT_UA, timeout: float = ROBOTS_TIMEOUT) -> bool:
    """True when robots.txt permits fetching `url`. Fails open on network errors."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not is_safe_public_url(url):
        return False
    origin = origin_of(url)
    rp = _robots.get(origin)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r, _ = _get(origin + "/robots.txt", {"User-Agent": ua}, (timeout, timeout), 3)
            try:
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                else:
                    # RFC 9309: 4xx (other than 429) means "no robots rules" → allow.
                    rp.allow_all = True
            finally:
                r.close()
        except Exception:  # noqa: BLE001
            rp.allow_all = True
        _robots[origin] = rp
    try:
        return rp.can_fetch(ua, url)
    except Exception:  # noqa: BLE001
        return True


def polite_wait(url: str) -> None:
    """Sleep so requests to the same host are at least POLITE_DELAY apart."""
    host = urlparse(url).netloc.lower()
    now = time.monotonic()
    wait = max(_last_hit.get(host, 0.0) + POLITE_DELAY - now, _cooldown.get(host, 0.0) - now)
    if wait > 0:
        time.sleep(min(wait, 15.0))
    _last_hit[host] = time.monotonic()


def set_cooldown(url: str, seconds: float) -> None:
    host = urlparse(url).netloc.lower()
    _cooldown[host] = time.monotonic() + max(0.0, seconds)


def looks_blocked(text: str, status: int | None = None) -> bool:
    """Heuristic: did we get a challenge/consent wall instead of the page?"""
    if status in (401, 403, 429):
        return True
    low = (text or "")[:4000].lower()
    if not low:
        return True
    return any(marker in low for marker in BLOCKED_MARKERS) and len(low) < 3000


def _bs4_extract(body: bytes, base_url: str) -> str:
    """Clean <main>/<body> text with BeautifulSoup (for very short pages)."""
    if BeautifulSoup is None:
        return ""
    soup = None
    for parser in ("lxml", "html.parser"):
        try:
            soup = BeautifulSoup(body, parser)
            break
        except Exception:  # noqa: BLE001
            continue
    if soup is None:
        return ""
    for tag in soup(
        ["script", "style", "noscript", "svg", "iframe", "form", "nav", "footer",
         "header", "aside", "button", "input", "select"]
    ):
        try:
            tag.decompose()
        except Exception:  # noqa: BLE001
            continue
    node = soup.find("main") or soup.find("article")
    if node is None:
        for selector in ("#content", "#main", "#main-content", ".entry-content",
                         ".post-content", ".content"):
            node = soup.select_one(selector)
            if node is not None:
                break
    if node is None:
        node = soup.body or soup
    text = node.get_text("\n", strip=True)
    lines = [ln.strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if len(ln) > 2)


def _asset_url(value, base_url: str) -> str:
    """Resolve a candidate asset URL and keep only absolute http(s) URLs."""
    if value is None:
        return ""
    if isinstance(value, dict):
        value = value.get("url") or value.get("contentUrl") or value.get("@id") or ""
    if isinstance(value, (list, tuple)):
        for item in value:
            resolved = _asset_url(item, base_url)
            if resolved:
                return resolved
        return ""
    raw = str(value).strip()
    if not raw:
        return ""
    low = raw.lower()
    if low.startswith(("data:", "javascript:", "mailto:", "tel:", "blob:")):
        return ""
    if raw.startswith("//"):
        raw = "https:" + raw
    try:
        full = urljoin(base_url, raw)
        p = urlparse(full)
    except Exception:  # noqa: BLE001
        return ""
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return ""
    return full


def _jsonld_asset_urls(value) -> list[str]:
    """Extract url-like strings from a JSON-LD image/logo value."""
    out: list[str] = []
    if isinstance(value, str):
        if value.strip():
            out.append(value.strip())
    elif isinstance(value, list):
        for item in value:
            out.extend(_jsonld_asset_urls(item))
    elif isinstance(value, dict):
        for key in ("url", "contentUrl", "@id", "thumbnailUrl"):
            if key in value:
                out.extend(_jsonld_asset_urls(value.get(key)))
    return out


def _walk_jsonld(node):
    if isinstance(node, dict):
        yield node
        for val in node.values():
            if isinstance(val, (dict, list)):
                yield from _walk_jsonld(val)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_jsonld(item)


def _collect_page_assets(tree, base_url: str) -> dict:
    """Collect og/twitter/meta/JSON-LD/icon/logo image assets from a lxml tree."""
    out = {"image": "", "image_alt": "", "logo": ""}
    image_candidates: list[tuple[int, str, str]] = []  # (priority, url, alt key)
    logo_candidates: list[tuple[int, str]] = []
    try:
        metas = tree.xpath("//meta[@content]")
    except Exception:  # noqa: BLE001
        metas = []
    alts: dict[str, str] = {}
    for meta in metas:
        try:
            key = (meta.get("property") or meta.get("name") or meta.get("itemprop") or "").strip().lower()
            content = meta.get("content") or ""
        except Exception:  # noqa: BLE001
            continue
        if not key or not content:
            continue
        if key in ("og:image:alt", "twitter:image:alt"):
            alts[key] = content.strip()
        elif key in ("og:image", "og:image:url", "og:image:secure_url"):
            url = _asset_url(content, base_url)
            if url:
                image_candidates.append((1, url, "og"))
        elif key in ("twitter:image", "twitter:image:src"):
            url = _asset_url(content, base_url)
            if url:
                image_candidates.append((2, url, "twitter"))
        elif key == "image":
            url = _asset_url(content, base_url)
            if url:
                image_candidates.append((4, url, ""))

    # Link tags: image_src + icons (prefer larger apple-touch-icon).
    try:
        links = tree.xpath("//link[@href]")
    except Exception:  # noqa: BLE001
        links = []
    icon_links: list[tuple[int, int, str]] = []
    for link in links:
        try:
            rel = (link.get("rel") or "").lower()
            href = link.get("href") or ""
        except Exception:  # noqa: BLE001
            continue
        if not rel or not href:
            continue
        rel_tokens = rel.split()
        if "image_src" in rel or "image_src" in rel.replace("-", "_"):
            url = _asset_url(href, base_url)
            if url:
                image_candidates.append((3, url, ""))
        is_apple = "apple-touch-icon" in rel or "apple-touch-icon-precomposed" in rel
        is_icon = is_apple or "icon" in rel_tokens or "shortcut" in rel_tokens
        if is_icon:
            url = _asset_url(href, base_url)
            if not url:
                continue
            area = 0
            m = re.search(r"(\d+)\s*[xX]\s*(\d+)", link.get("sizes") or "")
            if m:
                area = int(m.group(1)) * int(m.group(2))
            score = (100 if is_apple else 10) + (min(area, 1_000_000) // 10_000)
            icon_links.append((score, area, url))
    icon_links.sort(key=lambda t: (t[0], t[1]), reverse=True)
    for _score, _area, url in icon_links:
        logo_candidates.append((5, url))

    # JSON-LD image/logo: handle string, list, and object url/contentUrl shapes.
    try:
        scripts = tree.xpath("//script")
    except Exception:  # noqa: BLE001
        scripts = []
    jsonld_logo: list[str] = []
    jsonld_image: list[str] = []
    for script in scripts:
        try:
            stype = (script.get("type") or "").lower()
        except Exception:  # noqa: BLE001
            stype = ""
        if "ld+json" not in stype:
            continue
        raw = (script.text_content() or "").strip()
        if not raw:
            continue
        raw = raw.replace("<!--", "").replace("-->", "").strip()
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        for node in _walk_jsonld(data):
            if "logo" in node:
                for val in _jsonld_asset_urls(node.get("logo")):
                    url = _asset_url(val, base_url)
                    if url:
                        jsonld_logo.append(url)
            if "image" in node:
                for val in _jsonld_asset_urls(node.get("image")):
                    url = _asset_url(val, base_url)
                    if url:
                        jsonld_image.append(url)
    for url in jsonld_logo[:1]:
        logo_candidates.append((8, url))
    for url in jsonld_image:
        image_candidates.append((4, url, ""))

    # Simple <img> logo heuristic (class/id/alt/src containing "logo"/"brand").
    try:
        imgs = tree.xpath("//img")
    except Exception:  # noqa: BLE001
        imgs = []
    for img in imgs:
        try:
            src = img.get("src") or img.get("data-src") or img.get("data-lazy-src") or ""
            hint = " ".join(
                str(img.get(k) or "") for k in ("class", "id", "alt", "itemprop", "src")
            ).lower()
        except Exception:  # noqa: BLE001
            continue
        if not src or not re.search(r"\b(?:logo|brand|site-logo|org-logo)\b|logo", hint):
            continue
        if re.search(r"(?:sprite|placeholder|avatar|default|grey|gray|blank)", hint):
            continue
        url = _asset_url(src, base_url)
        if url:
            logo_candidates.append((1, url))

    image_candidates.sort(key=lambda t: t[0])
    for _prio, url, alt_key in image_candidates:
        if url:
            out["image"] = url
            if alt_key == "og":
                alt = alts.get("og:image:alt") or alts.get("twitter:image:alt") or ""
            elif alt_key == "twitter":
                alt = alts.get("twitter:image:alt") or alts.get("og:image:alt") or ""
            else:
                alt = alts.get("og:image:alt") or alts.get("twitter:image:alt") or ""
            out["image_alt"] = str(alt or "").strip()[:300]
            break
    logo_candidates.sort(key=lambda t: t[0], reverse=True)
    for _prio, url in logo_candidates:
        if url:
            out["logo"] = url
            break
    return out


def extract_page_assets(html_or_tree, base_url: str) -> dict:
    """Return `{image, image_alt, logo}` from raw HTML or an lxml tree."""
    out = {"image": "", "image_alt": "", "logo": ""}
    if lxml_html is None:
        return out
    try:
        if hasattr(html_or_tree, "xpath"):
            tree = html_or_tree
        else:
            body = html_or_tree
            if isinstance(body, str):
                body = body.encode("utf-8", errors="replace")
            tree = lxml_html.fromstring(body)
        return _collect_page_assets(tree, base_url)
    except Exception:  # noqa: BLE001
        return out


def extract_from_html(body: bytes, base_url: str) -> dict:
    """Extract title, main text and absolute links from raw HTML bytes.

    Uses trafilatura for high-quality boilerplate removal when available, falling
    back to a lxml readability-style extraction."""
    out = {"title": "", "text": "", "links": [], "image": "", "image_alt": "", "logo": ""}
    if lxml_html is None:
        return out
    try:
        tree = lxml_html.fromstring(body)
    except Exception:  # noqa: BLE001
        return out

    # Collect media assets up front so every extraction early-return below keeps them.
    try:
        out.update(_collect_page_assets(tree, base_url))
    except Exception:  # noqa: BLE001
        pass

    # Title: <title>, then og:title.
    try:
        titles = tree.xpath("//title/text()")
        out["title"] = (titles[0].strip() if titles else "")
        if not out["title"]:
            og = tree.xpath("//meta[@property='og:title']/@content")
            out["title"] = og[0].strip() if og else ""
    except Exception:  # noqa: BLE001
        pass

    # Links before we strip nav/header (some programme links live in menus).
    try:
        hrefs = tree.xpath("//a/@href")
        out["links"] = [
            urljoin(base_url, h.strip())
            for h in hrefs
            if h and h.strip() and not h.strip().lower().startswith(("#", "mailto:", "javascript:", "tel:"))
        ]
        out["links"] = list(dict.fromkeys(out["links"]))
    except Exception:  # noqa: BLE001
        pass

    # Primary text extraction: trafilatura (best boilerplate removal).
    best = ""
    try:
        import trafilatura  # lazy import keeps startup fast and deps optional

        text = trafilatura.extract(
            body,
            url=base_url,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
            deduplicate=True,
        ) or ""
        best = text.strip()
        if len(best) >= 250:
            out["text"] = best
            return out
    except Exception:  # noqa: BLE001
        pass

    # Short page (fellowship blurb, webinar announcement, ...): trafilatura can
    # legally return very little. Try a direct <main>/<body> extraction with
    # BeautifulSoup before we escalate to Jina/TinyFish.
    bs_text = _bs4_extract(body, base_url)
    if len(bs_text) > len(best):
        best = bs_text
    if len(best) >= 100:
        out["text"] = best
        return out

    # Final fallback: lxml readability-style extraction.
    for bad in tree.xpath(
        "//script | //style | //noscript | //svg | //iframe | //form | //nav | "
        "//footer | //header | //aside | //button | //input | //select"
    ):
        try:
            bad.drop_tree()
        except Exception:  # noqa: BLE001
            continue
    nodes = (
        tree.xpath("//main")
        or tree.xpath("//article")
        or tree.xpath("//*[@id='content' or @id='main' or @id='main-content']")
        or tree.xpath("//body")
    )
    try:
        raw = "\n".join(n.text_content() for n in nodes)
    except Exception:  # noqa: BLE001
        raw = ""
    lines = [ln.strip() for ln in raw.splitlines()]
    out["text"] = "\n".join(ln for ln in lines if len(ln) > 2)
    return out


JINA_READER = "https://r.jina.ai/"


def jina_read(
    url: str,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (8, 30),
    max_chars: int = 30_000,
) -> dict:
    """Free Jina Reader fallback. Returns {url,title,text,links,error}.

    Jina returns a text/markdown rendering of the target. It is used only after the
    local fetch fails or returns too little text, so it costs no TinyFish quota.
    """
    result = {"url": url, "title": "", "text": "", "links": [], "error": None}
    if not is_safe_public_url(url):
        result["error"] = "unsafe URL"
        return result
    target = JINA_READER + url
    try:
        polite_wait(target)
        r, _ = _get(
            target,
            {"User-Agent": ua, "Accept": "text/plain,text/markdown,*/*;q=0.8"},
            timeout,
            3,
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)[:120]
        return result
    try:
        if r.status_code >= 400:
            result["error"] = f"HTTP {r.status_code}"
            return result
        raw = (r.text or "").strip()
    finally:
        r.close()

    if not raw:
        result["error"] = "empty"
        return result

    # Jina emits "Title: ... / URL Source: ... / Markdown Content:" header lines.
    lines = raw.splitlines()
    title = ""
    body_start = 0
    for i, ln in enumerate(lines[:25]):
        low = ln.strip().lower()
        if low.startswith("title:"):
            title = ln.split(":", 1)[1].strip()
        if low.startswith("markdown content:"):
            body_start = i + 1
            break
    text = "\n".join(lines[body_start:]).strip() if body_start else raw
    links = re.findall(r"\]\((https?://[^)\s]+)\)", text)
    result["title"] = title
    result["text"] = text[:max_chars]
    result["links"] = list(dict.fromkeys(links))
    if len(text.strip()) < 200:
        result["error"] = "thin content"
    return result


def _extract_pdf(body: bytes, max_pages: int = 8) -> tuple[str, str]:
    """Extract text from the first pages of a PDF (best-effort)."""
    try:
        from io import BytesIO

        from pypdf import PdfReader
    except Exception:  # noqa: BLE001
        return "", ""
    try:
        reader = PdfReader(BytesIO(body))
        meta = reader.metadata or {}
        title = str(meta.get("/Title") or "").strip()
        chunks: list[str] = []
        for i, page in enumerate(reader.pages):
            if i >= max_pages:
                break
            chunks.append(page.extract_text() or "")
        lines = [ln.strip() for ln in "\n".join(chunks).splitlines()]
        return title, "\n".join(ln for ln in lines if len(ln) > 2)
    except Exception:  # noqa: BLE001
        return "", ""


def local_fetch(
    url: str,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (6, 10),
    max_bytes: int = MAX_BYTES,
) -> dict:
    """Fetch a page directly. Returns {url,status,title,text,links,error}.

    `error` is set for robots disallow, non-HTML content, network failures and
    HTTP 4xx/5xx so callers can fall through to managed fetchers.
    """
    result = {
        "url": url, "status": None, "title": "", "text": "", "links": [],
        "image": "", "image_alt": "", "logo": "", "error": None,
    }
    is_pdf = False
    cached = _page_cache.get(url)
    if cached is not None:
        return cached
    if not is_safe_public_url(url):
        result["error"] = "unsafe URL"
        return result
    if not robots_allowed(url, ua):
        result["error"] = "robots_disallowed"
        return result

    polite_wait(url)
    try:
        r, final_url = _get(
            url,
            {
                "User-Agent": ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout,
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)[:120]
        return result

    try:
        result["status"] = r.status_code
        if r.status_code in (429, 503):
            retry_after = r.headers.get("Retry-After")
            try:
                set_cooldown(url, float(retry_after) if retry_after else 5.0)
            except (TypeError, ValueError):
                set_cooldown(url, 5.0)
        if r.status_code >= 400:
            result["error"] = f"HTTP {r.status_code}"
            return result

        ctype = (r.headers.get("content-type") or "").lower()
        is_pdf = "pdf" in ctype or urlparse(final_url or url).path.lower().endswith(".pdf")
        limit = max(max_bytes, 6_000_000) if is_pdf else max_bytes

        chunks: list[bytes] = []
        size = 0
        for chunk in r.iter_content(65536):
            chunks.append(chunk)
            size += len(chunk)
            if size >= limit:
                break
        body = b"".join(chunks)
        result["url"] = final_url or url
    finally:
        r.close()

    if is_pdf:
        title, text = _extract_pdf(body)
        result["title"] = title
        result["text"] = text
        if len(text.strip()) < 200:
            # Blank/scanned-image PDF: no text layer to vet. Skip cleanly.
            result["error"] = "pdf_no_text"
        elif len(_page_cache) < PAGE_CACHE_MAX:
            _page_cache[url] = result
        return result

    if not body:
        result["error"] = "empty body"
        return result

    extracted = extract_from_html(body, result["url"])
    result["title"] = extracted["title"]
    result["text"] = extracted["text"]
    result["links"] = extracted["links"]
    result["image"] = extracted.get("image") or ""
    result["image_alt"] = extracted.get("image_alt") or ""
    result["logo"] = extracted.get("logo") or ""
    if looks_blocked(result["text"], result["status"]):
        result["error"] = "blocked or empty content"
    if len(_page_cache) < PAGE_CACHE_MAX:
        _page_cache[url] = result
    return result


def fetch_raw(
    url: str,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (6, 12),
    max_bytes: int = 3_000_000,
) -> tuple[bytes, int | None, str | None]:
    """Fetch raw bytes (XML sitemaps etc.). Returns (data, status, error)."""
    if not is_safe_public_url(url):
        return b"", None, "unsafe URL"
    if not robots_allowed(url, ua):
        return b"", None, "robots_disallowed"
    polite_wait(url)
    try:
        r, _ = _get(url, {"User-Agent": ua, "Accept": "application/xml,text/xml,*/*"}, timeout, 5)
    except Exception as exc:  # noqa: BLE001
        return b"", None, str(exc)[:120]
    try:
        if r.status_code >= 400:
            return b"", r.status_code, f"HTTP {r.status_code}"
        buf = bytearray()
        for chunk in r.iter_content(65536):
            buf.extend(chunk)
            if len(buf) >= max_bytes:
                break
        return bytes(buf), r.status_code, None
    finally:
        r.close()


_SOFT_404_MARKERS = (
    "page not found",
    "404 not found",
    "404 error",
    "this page does not exist",
    "this page doesn't exist",
    "the page you requested could not be found",
    "the page you are looking for does not exist",
    "sorry, this page isn't available",
    "sorry, we couldn't find that page",
    "no longer available or has been moved",
)


def inspect_url(url: str, ua: str = DEFAULT_UA, timeout: tuple[float, float] = (8, 12)) -> dict:
    """Check liveness and basic content sanity for an application link.

    Returns {ok, final_url, status, title, soft_404, error}. Clear gone responses
    (404/410) and soft-404 pages are not ok; protected/transient responses
    (401/403/429/5xx) are treated as ok-but-unverified so we do not reject real
    opportunities behind bot protection.
    """
    out = {
        "ok": False, "final_url": url, "status": None, "title": "",
        "image": "", "image_alt": "", "logo": "", "soft_404": False, "error": None,
    }
    if not is_safe_public_url(url):
        out["error"] = "unsafe URL"
        return out
    if not robots_allowed(url, ua):
        out["ok"] = True
        out["error"] = "robots_disallowed"
        return out
    polite_wait(url)
    r = None
    try:
        r, final_url = _get(url, {"User-Agent": ua, "Accept": "text/html,*/*;q=0.8"}, timeout, 5)
        out["final_url"] = final_url or url
        out["status"] = r.status_code
        if r.status_code in (404, 410):
            out["error"] = f"HTTP {r.status_code}"
            return out
        if r.status_code >= 500 or r.status_code in (401, 403, 429):
            out["ok"] = True
            out["error"] = f"unverified HTTP {r.status_code}"
            return out
        ctype = (r.headers.get("content-type") or "").lower()
        if "html" not in ctype and "text" not in ctype:
            out["ok"] = True
            return out
        body = b""
        for chunk in r.iter_content(65536):
            body += chunk
            if len(body) >= 220_000:
                break
        extracted = extract_from_html(body[:220_000], out["final_url"])
        out["title"] = (extracted.get("title") or "")[:300]
        out["image"] = extracted.get("image") or ""
        out["image_alt"] = extracted.get("image_alt") or ""
        out["logo"] = extracted.get("logo") or ""
        text = (extracted.get("text") or "")[:8000].lower()
        title_low = out["title"].lower()
        not_found = any(m in title_low or m in text[:2500] for m in _SOFT_404_MARKERS)
        # Soft-404 pages are normally short; a long legitimate page that happens
        # to mention "404 not found" in a help article should not be rejected.
        if not_found and len(extracted.get("text") or "") < 2500:
            out["soft_404"] = True
            out["error"] = "soft 404 / page-not-found content"
            return out
        out["ok"] = True
        return out
    except Exception as exc:  # noqa: BLE001
        # Transient network failures should not reject an opportunity outright.
        out["ok"] = True
        out["error"] = str(exc)[:120]
        return out
    finally:
        if r is not None:
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass


def check_url(url: str, ua: str = DEFAULT_UA, timeout: tuple[float, float] = (8, 12)) -> bool:
    """Backward-compatible boolean wrapper around inspect_url."""
    return bool(inspect_url(url, ua, timeout).get("ok"))
