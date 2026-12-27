"""WordPress REST adapter: ``/wp-json/wp/v2/posts?per_page=100``.

Pulls structured posts (title, rendered content, dates, link, categories) in
JSON instead of scraping category HTML pages. Category/listing URLs are resolved
to their WordPress category ID automatically. Aggregator posts are resolved to
the official application link embedded in the post content (no extra fetch);
the article text is kept so the vetter still sees the full deadline/fee details.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from adapters.base import (
    AdapterContext, AdapterResult, Candidate, SourceSpec, fill_template,
    render_text, timestamp_to_iso,
)
import content
import url_utils


class WordPressAdapter:
    name = "wordpress"

    async def discover(self, spec: SourceSpec, ctx: AdapterContext) -> AdapterResult:
        result = AdapterResult()
        params_cfg = spec.params or {}
        parsed = urlparse(spec.url)
        origin = f"{parsed.scheme or 'https'}://{parsed.netloc}"
        api_base = str(params_cfg.get("api_base") or f"{origin}/wp-json/wp/v2").rstrip("/")
        if "/wp-json/wp/v2" in spec.url:
            api_base = spec.url.split("/posts")[0].split("/categories")[0].rstrip("/")

        per_page = max(1, min(100, int(params_cfg.get("per_page") or 50)))
        max_pages = max(1, int(params_cfg.get("max_pages") or 2))
        max_items = max(1, int(spec.max_items or 100))
        fields = "_fields=id,date,date_gmt,modified,link,title,excerpt,content,categories"

        extra_params: dict = {"per_page": per_page, "_fields": None}
        # Build query manually because _fields contains commas but requests encodes fine.
        base_params: dict = {"per_page": per_page}
        for k in ("categories", "tags", "author", "search", "after", "modified_after", "sticky"):
            if params_cfg.get(k) not in (None, ""):
                base_params[k] = params_cfg[k]

        # Resolve /category/<slug>/ to a category ID via the categories endpoint.
        category_slug = params_cfg.get("category_slug")
        if not category_slug:
            m = re.match(r"^/category/([^/]+)", parsed.path or "", re.I)
            if m:
                category_slug = m.group(1)
        if category_slug and "categories" not in base_params:
            cat_url = f"{api_base}/categories"
            r = await ctx.fetcher.fetch(
                cat_url,
                headers={"Accept": "application/json"},
                params={"slug": category_slug, "_fields": "id,name,slug"},
                check_robots=True,
            )
            if not r.get("error") and r.get("status") == 200:
                import json
                try:
                    cats = json.loads(r.get("text") or "[]")
                    if isinstance(cats, list) and cats and cats[0].get("id"):
                        base_params["categories"] = cats[0]["id"]
                except Exception:  # noqa: BLE001
                    pass

        st = ctx.state.get(spec.url)
        cursor = st.get("cursor") if isinstance(st.get("cursor"), dict) else {}
        last_pub = str(cursor.get("last_published_at") or "")
        if last_pub and "after" not in base_params and not params_cfg.get("ignore_cursor"):
            # WordPress `after` is exclusive and accepts ISO8601.
            base_params["after"] = last_pub

        seen_ids: set[str] = set()
        newest_pub = last_pub
        items_out: list[Candidate] = []
        truncated = False

        for page in range(1, max_pages + 1):
            params = dict(base_params)
            params["page"] = page
            req_headers = {"Accept": "application/json"}
            # Conditional headers only make sense for the first page (page 2+ has
            # its own ETag and is only requested when page 1 has more posts).
            if page == 1:
                req_headers.update(ctx.state.conditional_headers(spec.url))
            r = await ctx.fetcher.fetch(
                f"{api_base}/posts",
                headers=req_headers,
                params={**params, "_fields": "id,date,date_gmt,modified,link,title,excerpt,content,categories"},
                max_bytes=12_000_000,
            )
            if page == 1:
                result.etag = r.get("etag")
                result.last_modified = r.get("last_modified")
                if r.get("not_modified"):
                    result.status = "not_modified"
                    result.cursor = cursor
                    return result
            if r.get("error"):
                # WP returns 400 rest_post_invalid_page_number when page > total.
                if page > 1 and r.get("status") == 400:
                    break
                result.error = str(r.get("error"))[:300]
                result.status = "error"
                if not items_out:
                    return result
                break
            import json
            try:
                posts = json.loads(r.get("text") or "[]")
            except Exception as exc:  # noqa: BLE001
                result.error = f"invalid JSON: {str(exc)[:100]}"
                result.status = "error"
                if not items_out:
                    return result
                break
            if not isinstance(posts, list) or not posts:
                break
            result.fetched += len(posts)
            for post in posts:
                if len(items_out) >= max_items:
                    truncated = True
                    break
                if not isinstance(post, dict):
                    continue
                pid = str(post.get("id") or "")
                link = str(post.get("link") or "").strip()
                if not link or (pid and pid in seen_ids):
                    continue
                if pid:
                    seen_ids.add(pid)
                title_html = ""
                t = post.get("title")
                if isinstance(t, dict):
                    title_html = str(t.get("rendered") or "")
                else:
                    title_html = str(t or "")
                title = content.html_to_text(title_html) or title_html
                title = re.sub(r"\s+", " ", content._decode(title)).strip()[:300]
                c = post.get("content")
                content_html = str(c.get("rendered") or "") if isinstance(c, dict) else str(c or "")
                if not content_html:
                    e = post.get("excerpt")
                    content_html = str(e.get("rendered") or "") if isinstance(e, dict) else str(e or "")
                article_text = content.html_to_text(content_html)
                published = timestamp_to_iso(post.get("date_gmt") or post.get("date"))
                if published and (not newest_pub or published > newest_pub):
                    newest_pub = published
                anchors = content.extract_links_with_text(content_html, link)
                hrefs = [u for u, _ in anchors]
                official = None
                if url_utils.is_aggregator(link):
                    # Prefer an embedded external official link (seen in post body).
                    anchor_hint = {u: a for u, a in anchors}
                    ext = url_utils.external_links(link, hrefs)
                    candidates = [
                        u for u in ext
                        if not url_utils.is_known_hub(u)
                        and not any(b in url_utils.host_of(u) for b in url_utils.BLOCKED_DOMAINS)
                        and (url_utils.is_program_url(u, anchor_hint.get(u, "")) or url_utils.is_discoverable_url(u, anchor_hint.get(u, "")))
                    ]
                    official = url_utils.resolve_official_link(link, candidates or ext)
                    if official and not url_utils.is_program_url(official):
                        official = url_utils.resolve_official_link(link, candidates or ext)
                cand_url = official or link
                text_parts = [title, article_text]
                cand = Candidate(
                    url=cand_url,
                    source=spec.id,
                    platform=self.name,
                    title=title,
                    text=article_text[:30000],
                    published_at=published,
                    external_id=pid,
                    score=float(url_utils.score_sitemap_url(cand_url) + (2 if title else 0)),
                    meta={
                        "listing_url": link,
                        "page_url": link,
                        "official_url": official or "",
                        "page_links": hrefs[:80],
                        "content_complete": len(article_text) >= 500,
                        "needs_js": False,
                        "categories": post.get("categories") or [],
                        "wordpress_id": pid,
                        "tags": spec.tags,
                    },
                )
                items_out.append(cand)
            # Stop pagination when fewer than per_page returned or cap reached.
            if len(posts) < per_page or len(items_out) >= max_items:
                break
            total_pages_hdr = r.get("headers", {}).get("x-wp-totalpages")
            try:
                if total_pages_hdr and page >= int(total_pages_hdr):
                    break
            except ValueError:
                pass

        result.candidates = items_out
        if truncated:
            # Do not advance the cursor past posts that were not emitted (they
            # will be picked up next run after the known ones are deduped).
            result.cursor = cursor
        elif newest_pub and newest_pub != last_pub:
            result.cursor = {"last_published_at": newest_pub}
        else:
            result.cursor = cursor
        if items_out:
            result.status = "ok"
        elif result.status != "error":
            result.status = "empty"
        return result
