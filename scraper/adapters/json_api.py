"""Public JSON / Next.js data / JSON-LD adapter.

Supports three cheap structured ingestion modes:

* ``json``: public JSON or XHR endpoint (GET or POST JSON body) with optional
  pagination (e.g. Yoma ``POST /api/v3/opportunity/search`` with
  ``{pageNumber, pageSize, publishedStates}``).
* ``next_data``: fetch an HTML page and read ``<script id="__NEXT_DATA__">``
  (no headless browser needed).
* ``jsonld``: extract ``application/ld+json`` objects from an HTML page.

Field mappings live in ``platforms.json`` so new platforms are config-only.
"""

from __future__ import annotations

import datetime
import json
import os
import re
from urllib.parse import urlparse

from adapters.base import (
    AdapterContext, AdapterResult, Candidate, SourceSpec, fill_template,
    get_path, get_paths, render_text, timestamp_to_iso,
)
import content
import url_utils


def extract_next_data(html: str):
    m = re.search(
        r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
        html or "", re.S | re.I,
    )
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:  # noqa: BLE001
        return None


def extract_jsonld(html: str) -> list:
    out: list = []
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html or "", re.S | re.I,
    ):
        raw = (m.group(1) or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if "@graph" in node and isinstance(node["@graph"], list):
                    stack.extend(node["@graph"])
                typ = node.get("@type") or node.get("type") or ""
                if isinstance(typ, list):
                    typ = " ".join(str(x) for x in typ)
                if re.search(r"(?i)jobposting|event|program|scholarship|grant|course|opportunit", str(typ)):
                    out.append(node)
    return out


def _expand_env(value):
    if isinstance(value, str):
        # Support ${VAR:-default} and $VAR / ${VAR}
        def repl(m):
            name = m.group(1) or m.group(2)
            default = m.group(3) if m.lastindex and m.lastindex >= 3 else ""
            return os.getenv(name, default or "")
        value = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}|\$([A-Za-z_][A-Za-z0-9_]*)", lambda m: os.getenv(m.group(1) or m.group(2) or m.group(3), m.group(2) or ""), value)
        return value
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    return value


class JsonApiAdapter:
    name = "json_api"

    async def discover(self, spec: SourceSpec, ctx: AdapterContext) -> AdapterResult:
        result = AdapterResult()
        cfg = dict(spec.config or {})
        cfg.update(spec.params or {})
        mode = str(spec.method or cfg.get("mode") or "json").strip().lower()
        endpoint = _expand_env(str(cfg.get("endpoint") or spec.url))
        if not endpoint:
            result.status = "error"
            result.error = "missing endpoint"
            return result

        headers = _expand_env(dict(cfg.get("headers") or {}))
        headers.setdefault("Accept", "application/json, text/plain, */*" if mode == "json" else "text/html,application/xhtml+xml,*/*;q=0.8")
        req_method = str(cfg.get("request_method") or cfg.get("http_method") or "").upper()
        query_params = _expand_env(dict(cfg.get("query_params") or cfg.get("request_params") or {}))
        json_body = _expand_env(cfg.get("json_body") or cfg.get("body"))
        if not req_method:
            req_method = "POST" if (json_body is not None or mode == "json" and cfg.get("post")) else "GET"
        if json_body is not None:
            headers.setdefault("Content-Type", "application/json")

        items_paths = cfg.get("items_paths") or [cfg.get("items_path") or "items"]
        if isinstance(items_paths, str):
            items_paths = [items_paths]
        max_pages = max(1, int(cfg.get("max_pages") or 1))
        max_items = max(1, int(spec.max_items or cfg.get("max_items") or 100))
        page_param = str(cfg.get("page_param") or "")
        page_size_param = str(cfg.get("page_size_param") or "")
        page_start = int(cfg.get("page_start") or 1)
        page_size = int(cfg.get("page_size") or cfg.get("per_page") or 100)
        url_field = str(cfg.get("url_field") or "url")
        fallback_url_template = str(cfg.get("fallback_url_template") or "")
        url_template = str(cfg.get("url_template") or "")
        external_id_field = str(cfg.get("external_id_field") or "id")
        title_field = str(cfg.get("title_field") or "title")
        published_field = str(cfg.get("published_at_field") or "published_at")
        text_fields = cfg.get("text_fields") or [
            "description", "summary", "content", "instructions",
        ]
        organizer_field = str(cfg.get("organizer_field") or "organizationName")
        require_fields = [str(x) for x in (cfg.get("require_fields") or []) if x]
        filter_fields = dict(cfg.get("filter_equals") or {})
        page_links_from = cfg.get("page_links_fields") or []

        st = ctx.state.get(spec.url)
        cursor = st.get("cursor") if isinstance(st.get("cursor"), dict) else {}
        newest_pub = str(cursor.get("last_published_at") or "")
        seen_ids: set[str] = set()
        seen_urls: set[str] = set()
        raw_fetched = 0

        for page_offset in range(max_pages):
            page_no = page_start + page_offset
            cur_query = dict(query_params)
            cur_body = json.loads(json.dumps(json_body)) if json_body is not None else None
            if page_param:
                if cur_body is not None:
                    cur_body[page_param] = page_no
                else:
                    cur_query[page_param] = page_no
            if page_size_param:
                if cur_body is not None:
                    cur_body[page_size_param] = page_size
                else:
                    cur_query[page_size_param] = page_size

            req_headers = dict(headers)
            if page_offset == 0:
                req_headers.update(ctx.state.conditional_headers(spec.url))
            r = await ctx.fetcher.fetch(
                endpoint,
                method=req_method,
                headers=req_headers,
                params=cur_query or None,
                json_body=cur_body,
                max_bytes=int(cfg.get("max_bytes") or 6_000_000),
            )
            if page_offset == 0:
                result.etag = r.get("etag")
                result.last_modified = r.get("last_modified")
                if r.get("not_modified"):
                    result.status = "not_modified"
                    result.cursor = cursor
                    return result
            if r.get("error"):
                if not result.candidates:
                    result.status = "error"
                    result.error = str(r.get("error"))[:300]
                break

            payload = None
            if mode in ("next_data", "nextdata"):
                payload = extract_next_data(r.get("text") or "")
                if payload is None:
                    result.status = "error"
                    result.error = "no __NEXT_DATA__ payload"
                    break
            elif mode == "jsonld":
                items = extract_jsonld(r.get("text") or "")
                payload = {"__items__": items}
                items_paths = ["__items__"]
            else:
                try:
                    payload = json.loads(r.get("text") or "")
                except Exception as exc:  # noqa: BLE001
                    result.status = "error"
                    result.error = f"invalid JSON: {str(exc)[:100]}"
                    break

            items = []
            for p in items_paths:
                v = get_path(payload, p, None)
                if isinstance(v, list):
                    items.extend(v)
            if not items:
                break
            raw_fetched += len(items)
            for item in items:
                if not isinstance(item, dict):
                    continue
                if len(result.candidates) >= max_items:
                    break
                if require_fields and any(get_path(item, f, None) in (None, "") for f in require_fields):
                    continue
                if any(str(get_path(item, k, "")) != str(v) for k, v in filter_fields.items()):
                    continue
                external_id = str(get_path(item, external_id_field, "") or "").strip()
                page_url = ""
                if url_template:
                    page_url = fill_template(url_template, item)
                else:
                    page_url = str(get_path(item, url_field, "") or "").strip()
                external = page_url
                if not page_url and fallback_url_template:
                    page_url = fill_template(fallback_url_template, item)
                if not page_url.startswith("http"):
                    continue
                if external_id and external_id in seen_ids:
                    continue
                ck = url_utils.canonicalize_url(page_url)
                if ck in seen_urls:
                    continue
                title_raw = get_path(item, title_field, "")
                if isinstance(title_raw, dict):
                    title_raw = title_raw.get("rendered") or title_raw.get("title") or ""
                title = re.sub(r"\s+", " ", content._decode(str(title_raw or ""))).strip()[:300]
                text = render_text(item, text_fields)
                if external.startswith("http") and external != page_url:
                    text = text + f"\nApplication URL: {external}"
                elif external.startswith("http") and external == page_url:
                    pass
                if not text.strip() and not title:
                    continue
                organizer_val = str(get_path(item, organizer_field, "") or "").strip()[:200]
                published = timestamp_to_iso(get_path(item, published_field, None))
                if published and (not newest_pub or published > newest_pub):
                    newest_pub = published
                page_links = [page_url]
                for lf in page_links_from:
                    val = get_path(item, lf, None)
                    if isinstance(val, str) and val.startswith("http"):
                        page_links.append(val)
                    elif isinstance(val, list):
                        page_links.extend([str(x) for x in val if str(x).startswith("http")])
                if external.startswith("http"):
                    page_links.append(external)
                page_links = list(dict.fromkeys(page_links))
                source_page = ""
                if fallback_url_template:
                    source_page = fill_template(fallback_url_template, item)
                listing_url = source_page or external or page_url
                score = float(url_utils.score_sitemap_url(page_url))
                if published:
                    try:
                        days = (datetime.datetime.now(datetime.timezone.utc).date()
                                - datetime.date.fromisoformat(published[:10])).days
                        if days <= 14:
                            score += 3
                        elif days <= 45:
                            score += 2
                        elif days <= 120:
                            score += 1
                    except ValueError:
                        pass
                cand = Candidate(
                    url=page_url,
                    source=spec.id,
                    platform=self.name,
                    title=title,
                    text=text[:30000],
                    published_at=published,
                    external_id=external_id,
                    score=score,
                    meta={
                        "listing_url": listing_url,
                        "official_url": external if external and external != listing_url else "",
                        "page_links": page_links[:40],
                        "content_complete": len(text) >= int(cfg.get("min_stored_chars") or 350),
                        "needs_js": spec.needs_js,
                        "json_item_id": external_id,
                        "organizer": organizer_val,
                        "tags": spec.tags,
                        "platform_type": str(get_path(item, "type", "") or ""),
                    },
                )
                seen_ids.add(external_id) if external_id else None
                seen_urls.add(ck)
                result.candidates.append(cand)
            # Stop pagination if response shorter than page_size or no pagination configured.
            if not page_param or len(items) < page_size or len(result.candidates) >= max_items:
                break

        result.fetched = raw_fetched
        if newest_pub and newest_pub != cursor.get("last_published_at"):
            result.cursor = {**cursor, "last_published_at": newest_pub}
        else:
            result.cursor = cursor
        if result.status != "error":
            result.status = "ok" if result.candidates else "empty"
        return result
