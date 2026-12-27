"""Sitemap index / urlset adapter with ``lastmod`` filtering."""

from __future__ import annotations

import datetime
import re

from adapters.base import AdapterContext, AdapterResult, Candidate, SourceSpec
import url_utils


def parse_sitemap_xml(data: bytes) -> tuple[list[tuple[str, str]], list[str]]:
    try:
        from lxml import etree
    except Exception:  # noqa: BLE001
        return [], []
    try:
        root = etree.fromstring(data)
    except Exception:  # noqa: BLE001
        return [], []
    entries: list[tuple[str, str]] = []
    children: list[str] = []
    for node in root.xpath('//*[local-name()="url"]'):
        locs = node.xpath('./*[local-name()="loc"]/text()')
        if not locs:
            continue
        lms = node.xpath('./*[local-name()="lastmod"]/text()')
        entries.append((locs[0].strip(), (lms[0].strip() if lms else "")))
    for loc in root.xpath('//*[local-name()="sitemap"]/*[local-name()="loc"]/text()'):
        if loc.strip():
            children.append(loc.strip())
    return entries, children


_SKIP_CHILD_RE = re.compile(r"(?i)(image|attachment|media|product|author|category|tag|user|taxonomy|gallery|video)")
_PREFER_CHILD_RE = re.compile(r"(?i)(post|page|opportunit|scholar|fellow|grant|news|event|program)")


class SitemapAdapter:
    name = "sitemap"

    async def discover(self, spec: SourceSpec, ctx: AdapterContext) -> AdapterResult:
        result = AdapterResult()
        params = spec.params or {}
        max_items = max(1, int(spec.max_items or 200))
        max_children = max(1, int(params.get("max_children") or 20))
        lookback_days = max(1, int(params.get("lookback_days") or 180))
        today = datetime.datetime.now(datetime.timezone.utc).date()
        cutoff = (today - datetime.timedelta(days=lookback_days)).isoformat()

        st = ctx.state.get(spec.url)
        cursor = st.get("cursor") if isinstance(st.get("cursor"), dict) else {}
        lastmod_seen = str(cursor.get("lastmod_seen") or "")
        overlap = str(cursor.get("lastmod_seen_day") or "")  # same-day dedup safety

        req_headers = {"Accept": "application/xml,text/xml,*/*;q=0.8"}
        req_headers.update(ctx.state.conditional_headers(spec.url))
        r = await ctx.fetcher.fetch(spec.url, headers=req_headers, max_bytes=8_000_000)
        result.etag = r.get("etag")
        result.last_modified = r.get("last_modified")
        if r.get("not_modified"):
            result.status = "not_modified"
            result.cursor = cursor
            return result
        if r.get("error") or not r.get("content"):
            result.status = "error"
            result.error = str(r.get("error") or "empty sitemap")[:300]
            return result

        entries, children = parse_sitemap_xml(r.get("content") or b"")
        if children:
            # Prefer post/page/opportunity children, skip media/taxonomy children.
            ranked = []
            for c in children:
                if _SKIP_CHILD_RE.search(c):
                    continue
                score = 2 if _PREFER_CHILD_RE.search(c) else 0
                ranked.append((score, c))
            ranked.sort(key=lambda x: (-x[0], x[1]))
            # If the filtered list is empty, fall back to the first few original children.
            ordered_children = [c for _, c in ranked] or children
            for child in ordered_children[:max_children]:
                if len(result.candidates) >= max_items * 3:
                    break
                cr = await ctx.fetcher.fetch(
                    child,
                    headers={"Accept": "application/xml,text/xml,*/*;q=0.8",
                             **ctx.state.conditional_headers(child)},
                    max_bytes=10_000_000,
                )
                if cr.get("not_modified") or cr.get("error") or not cr.get("content"):
                    continue
                more, _ = parse_sitemap_xml(cr.get("content") or b"")
                entries.extend(more)
                result.meta.setdefault("children_fetched", 0)
                result.meta["children_fetched"] += 1

        if not entries:
            result.status = "empty"
            result.cursor = cursor
            return result
        result.fetched = len(entries)
        newest = lastmod_seen
        ranked_entries: list[tuple[float, str, str, str]] = []
        seen: set[str] = set()
        for u, lm in entries:
            if not u or u in seen:
                continue
            lm_date = (lm or "")[:10]
            if re.match(r"^\d{4}-\d{2}-\d{2}$", lm_date) and lm_date < cutoff:
                continue
            if not url_utils.looks_like_sitemap_candidate(u):
                continue
            seen.add(u)
            # Cursor overlap: entries modified on the same day as the cursor are
            # re-checked (dedup drops known ones) so same-day additions are not missed.
            if lastmod_seen and lm_date and lm_date < lastmod_seen[:10]:
                continue
            score = float(url_utils.score_sitemap_url(u))
            if lm_date:
                score += min(3, max(0, (today - datetime.date.fromisoformat(lm_date)).days) * -0.05)
                if not newest or lm_date > newest[:10]:
                    newest = lm_date
            ranked_entries.append((score, lm, u, lm_date))
            if len(ranked_entries) >= max_items * 4:
                break

        ranked_entries.sort(key=lambda x: (x[3] or "", x[0]), reverse=True)
        for score, lm, u, _lm_date in ranked_entries[:max_items]:
            result.candidates.append(Candidate(
                url=u,
                source=spec.id,
                platform=self.name,
                title="",
                text="",
                published_at=lm,
                external_id="",
                score=score,
                meta={
                    "lastmod": lm,
                    "sitemap_url": spec.url,
                    "content_complete": False,
                    "needs_js": spec.needs_js,
                    "tags": spec.tags,
                },
            ))
        cursor_out = dict(cursor)
        if newest:
            cursor_out["lastmod_seen"] = newest
            cursor_out["lastmod_seen_day"] = newest[:10]
        result.cursor = cursor_out
        result.status = "ok" if result.candidates else "empty"
        return result
