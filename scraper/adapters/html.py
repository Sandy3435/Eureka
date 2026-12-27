"""Generic HTML / listing adapter (and optional JS fallback for ``needs_js``)."""

from __future__ import annotations

import asyncio
import re
from urllib.parse import urlparse

from adapters.base import AdapterContext, AdapterResult, Candidate, SourceSpec
import browser
import content
import url_utils


class HtmlAdapter:
    name = "html"

    async def discover(self, spec: SourceSpec, ctx: AdapterContext) -> AdapterResult:
        result = AdapterResult()
        cfg = {**dict(spec.config or {}), **dict(spec.params or {})}
        headers = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                   **ctx.state.conditional_headers(spec.url)}
        r = await ctx.fetcher.fetch(spec.url, headers=headers, max_bytes=3_000_000)
        result.etag = r.get("etag")
        result.last_modified = r.get("last_modified")
        if r.get("not_modified"):
            result.status = "not_modified"
            return result

        body = r.get("content") or b""
        final_url = r.get("url") or spec.url
        link_pairs: list[tuple[str, str]] = []
        text = ""
        if r.get("error") or not body or spec.needs_js or bool(cfg.get("needs_js")):
            # Strict fallback: only render with Playwright when explicitly flagged or
            # when the page returns an empty/challenge body.
            if spec.needs_js or bool(cfg.get("needs_js")) or (r.get("error") and cfg.get("allow_js_fallback")):
                rendered = await asyncio.to_thread(browser.render, spec.url)
                if not rendered.get("error"):
                    link_pairs = rendered.get("link_pairs") or []
                    text = content.clean_page_text(rendered.get("text") or "")
                    final_url = rendered.get("url") or spec.url
                    result.meta["rendered_with"] = "playwright"
                elif not body:
                    result.status = "error"
                    result.error = str(rendered.get("error"))[:300]
                    return result
            if not body and not link_pairs:
                result.status = "error"
                result.error = str(r.get("error") or "empty body")[:300]
                return result
        if body:
            link_pairs = content.extract_links_with_text(body, final_url)
            text = content.html_to_text(body)
        if not text:
            # readable short page fallback
            pass

        max_items = max(1, int(spec.max_items or 50))
        is_listing = bool(
            cfg.get("listing")
            or (url_utils.is_aggregator(spec.url) and re.search(
                r"/(category|tag|page|archive)/|/category/?$", urlparse(spec.url).path, re.I))
        )
        is_aggregator_listing = is_listing and url_utils.is_aggregator(spec.url)
        emitted: list[tuple[str, str, str]] = []  # (url, title, kind)

        if is_aggregator_listing:
            dated: list[tuple[str, str]] = []
            keyword: list[tuple[str, str]] = []
            for u, anchor in link_pairs:
                if url_utils.host_of(u) != url_utils.host_of(spec.url):
                    continue
                if url_utils._AGG_JUNK_RE.search(u):
                    continue
                path = urlparse(u).path.lower()
                if re.search(r"/20\d\d/\d{1,2}/", path):
                    dated.append((u, anchor))
                elif re.search(
                    r"/opportunit|/scholarship|/fellow|/internship|/vacanc|/award|/grant|"
                    r"/conference|/contest|/competition", path
                ) and path.count("/") >= 3:
                    keyword.append((u, anchor))
            ordered = dated if len(dated) >= 3 else dated + keyword
            for u, anchor in ordered[:max_items]:
                emitted.append((u, anchor, "post"))
        else:
            # Watched/source pages and official hubs: queue the page itself. The vet
            # stage fetches once and unpacks hubs/listicles if needed.
            if cfg.get("include_self", True):
                title = ""
                m = re.search(r"<title[^>]*>(.*?)</title>", r.get("text") or "", re.I | re.S)
                if m:
                    title = re.sub(r"\s+", " ", content.html_to_text(m.group(1))).strip()[:300]
                if not title:
                    # first heading-ish line
                    title = (text.splitlines()[0][:200] if text else "")
                emitted.append((final_url, title, "page"))
            if cfg.get("extract_links"):
                for u, anchor in link_pairs:
                    if not url_utils.is_discoverable_url(u, anchor):
                        continue
                    if url_utils.canonicalize_url(u) == url_utils.canonicalize_url(final_url):
                        continue
                    emitted.append((u, anchor, "link"))
                    if len(emitted) >= max_items:
                        break

        seen: set[str] = set()
        self_page_links = [u for u, _ in link_pairs[:120]]
        for u, anchor, kind in emitted[:max_items]:
            ck = url_utils.canonicalize_url(u)
            if not ck or ck in seen:
                continue
            seen.add(ck)
            is_self = kind == "page"
            cand = Candidate(
                url=u,
                source=spec.id,
                platform=self.name,
                title=(anchor or "")[:300],
                text=(text[:30000] if is_self else ""),
                published_at="",
                external_id="",
                score=float(url_utils.score_sitemap_url(u)),
                meta={
                    "listing_url": spec.url if kind == "post" else (final_url if is_self else spec.url),
                    "page_links": self_page_links if is_self else [],
                    "content_complete": bool(is_self and len(text) >= 350),
                    "needs_js": spec.needs_js,
                    "tags": spec.tags,
                    "candidate_kind": kind,
                    "recheck_existing": bool(is_self),
                },
            )
            result.candidates.append(cand)
        result.fetched = len(link_pairs) if is_listing else 1
        result.status = "ok" if result.candidates else "empty"
        return result
