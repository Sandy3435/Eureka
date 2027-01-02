"""RSS / Atom feed adapter with conditional GET + embedded official link resolution."""

from __future__ import annotations

import calendar
import datetime
import re
from html import unescape
from urllib.parse import parse_qs, urljoin, urlparse

import feedparser

from adapters.base import AdapterContext, AdapterResult, Candidate, SourceSpec
import content
import url_utils


def _is_google_alerts_feed(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return host in {"www.google.com", "google.com"} and parsed.path.startswith("/alerts/feeds/")


def _unwrap_google_redirect(url: str) -> str:
    raw = str(url or "").strip()
    if not raw.startswith("http"):
        return raw
    try:
        parsed = urlparse(raw)
    except ValueError:
        return raw
    host = (parsed.hostname or "").lower()
    if host in {"www.google.com", "google.com"} and parsed.path == "/url":
        qs = parse_qs(parsed.query)
        for key in ("url", "q"):
            vals = qs.get(key)
            if vals and str(vals[0]).startswith(("http://", "https://")):
                return str(vals[0]).strip()
    return raw


def _entry_raw_parts(entry) -> tuple[str, str]:
    if not isinstance(entry, dict):
        try:
            entry = dict(entry)
        except Exception:  # noqa: BLE001
            return "", ""
    html_parts: list[str] = []
    text_parts: list[str] = []
    for key in ("summary", "description"):
        if entry.get(key):
            html_parts.append(str(entry[key]))
            text_parts.append(str(entry[key]))
    for key in ("content", "content_detail"):
        for block in (entry.get(key) or []):
            if isinstance(block, dict) and block.get("value"):
                html_parts.append(str(block["value"]))
                text_parts.append(str(block["value"]))
    for link in (entry.get("links") or []):
        if isinstance(link, dict) and link.get("href"):
            text_parts.append(str(link["href"]))
    return " ".join(html_parts), " ".join(text_parts)


def entry_links(entry, post_url: str) -> list[str]:
    html_raw, raw = _entry_raw_parts(entry)
    found: list[str] = []
    for href in re.findall(r"""href=["']([^"']+)["']""", html_raw, re.I):
        found.append(href)
    for url in re.findall(r"https?://[^\s<>\"')]+", raw, re.I):
        found.append(url.rstrip(".,;!?"))
    absolute: list[str] = []
    for href in found:
        href = unescape(str(href)).strip()
        if not href or href.lower().startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        absolute.append(urljoin(post_url, href))
    return list(dict.fromkeys(url_utils.external_links(post_url, absolute)))


def _entry_published(entry: dict) -> str:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        val = entry.get(key)
        if val:
            try:
                return datetime.datetime.fromtimestamp(calendar.timegm(val), tz=datetime.timezone.utc).isoformat()
            except (ValueError, TypeError, OverflowError):
                pass
    for key in ("published", "updated", "created"):
        val = entry.get(key)
        if val:
            return str(val)
    return ""


class RssAdapter:
    name = "rss"

    async def discover(self, spec: SourceSpec, ctx: AdapterContext) -> AdapterResult:
        result = AdapterResult()
        headers = {
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.8",
            **ctx.state.conditional_headers(spec.url),
        }
        # Google explicitly publishes user-subscribed /alerts/feeds/... Atom URLs
        # for automated feed readers even though www.google.com/robots.txt blocks
        # search crawlers from indexing /alerts/.
        is_google_alert = _is_google_alerts_feed(spec.url)
        r = await ctx.fetcher.fetch(
            spec.url,
            headers=headers,
            max_bytes=6_000_000,
            check_robots=False if is_google_alert else None,
        )
        result.etag = r.get("etag")
        result.last_modified = r.get("last_modified")
        if r.get("not_modified"):
            result.status = "not_modified"
            return result
        if r.get("error") or not r.get("content"):
            result.status = "error"
            result.error = str(r.get("error") or "empty feed")[:300]
            return result
        try:
            parsed = feedparser.parse(r["content"])
            entries = list(getattr(parsed, "entries", None) or [])
        except Exception as exc:  # noqa: BLE001
            result.status = "error"
            result.error = f"feed parse error: {str(exc)[:120]}"
            return result
        result.fetched = len(entries)
        max_items = max(1, int(spec.max_items or 100))
        newest = ""
        for entry in entries[:max_items]:
            try:
                e = dict(entry)
            except Exception:  # noqa: BLE001
                continue
            link = str(e.get("link") or "").strip()
            if not link.startswith("http"):
                for lnk in (e.get("links") or []):
                    if isinstance(lnk, dict) and str(lnk.get("href") or "").startswith("http"):
                        link = str(lnk["href"]).strip()
                        break
            if not link.startswith("http"):
                continue
            link = _unwrap_google_redirect(link)
            title = re.sub(r"\s+", " ", content._decode(str(e.get("title") or ""))).strip()[:300]
            html_raw, _ = _entry_raw_parts(e)
            text = content.html_to_text(html_raw) if html_raw else ""
            published = _entry_published(e)
            if published and (not newest or published > newest):
                newest = published
            external_id = str(e.get("id") or e.get("guid") or "").strip()[:200]
            embedded = [_unwrap_google_redirect(u) for u in entry_links(e, link)]
            embedded = [u for u in dict.fromkeys(embedded) if u.startswith(("http://", "https://"))]
            official = None
            if url_utils.is_aggregator(link):
                candidates = [
                    u for u in embedded
                    if not url_utils.is_known_hub(u)
                    and (url_utils.is_program_url(u) or url_utils.is_discoverable_url(u))
                ]
                official = url_utils.resolve_official_link(link, candidates or embedded)
                if official and url_utils.is_aggregator(official):
                    official = None
            cand_url = official or link
            score = float(url_utils.score_sitemap_url(cand_url) + (2 if title else 0))
            result.candidates.append(Candidate(
                url=cand_url,
                source=spec.id,
                platform=self.name,
                title=title,
                text=text[:30000],
                published_at=published,
                external_id=external_id,
                score=score,
                meta={
                    "listing_url": link,
                    "official_url": official or "",
                    "page_links": embedded[:60] + [link],
                    "content_complete": len(text) >= int((spec.params or {}).get("min_stored_chars") or 750),
                    "needs_js": spec.needs_js,
                    "tags": spec.tags,
                },
            ))
        result.cursor = dict((ctx.state.get(spec.url).get("cursor") or {}))
        if newest:
            result.cursor["last_published_at"] = newest
        result.status = "ok" if result.candidates else "empty"
        return result
