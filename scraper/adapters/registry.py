"""Adapter registry + source config loader.

``platforms.json`` lists high-yield platforms with their best ingestion method
(WordPress REST, JSON/Next.js API, sitemap, RSS, HTML). Legacy ``feeds.txt``,
``sitemaps.txt`` and ``sources.txt`` are still supported and converted into
specs; hosts already covered by a WordPress/API platform are skipped to avoid
double work.
"""

from __future__ import annotations

import json
import os

from adapters.base import SourceSpec
from adapters.html import HtmlAdapter
from adapters.json_api import JsonApiAdapter
from adapters.rss import RssAdapter
from adapters.sitemap import SitemapAdapter
from adapters.wordpress import WordPressAdapter
import url_utils

ADAPTERS = {
    "wordpress": WordPressAdapter(),
    "wp": WordPressAdapter(),
    "sitemap": SitemapAdapter(),
    "json_api": JsonApiAdapter(),
    "json": JsonApiAdapter(),
    "next_data": JsonApiAdapter(),
    "rss": RssAdapter(),
    "feed": RssAdapter(),
    "html": HtmlAdapter(),
    "web": HtmlAdapter(),
}


def get_adapter(name: str):
    return ADAPTERS.get((name or "html").strip().lower())


def _read_lines(path: str) -> list[str]:
    if not path or not os.path.exists(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(line)
    return out


def load_platform_specs(path: str) -> list[SourceSpec]:
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:  # noqa: BLE001
        return []
    entries = data.get("sources") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        return []
    specs: list[SourceSpec] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        spec = SourceSpec.from_dict(entry)
        if spec.url and spec.enabled:
            specs.append(spec)
    return specs


def build_source_specs(
    platforms_path: str,
    feeds_path: str = "",
    sitemaps_path: str = "",
    sources_path: str = "",
) -> list[SourceSpec]:
    specs = load_platform_specs(platforms_path)
    seen_urls = {url_utils.canonicalize_url(s.url) for s in specs if s.url}
    wp_hosts = {url_utils.host_of(s.url) for s in specs if s.adapter in ("wordpress", "wp")}

    for feed in _read_lines(feeds_path):
        ck = url_utils.canonicalize_url(feed)
        if ck in seen_urls:
            continue
        host = url_utils.host_of(feed)
        if host in wp_hosts:
            # WordPress REST covers this site with structured full content.
            continue
        seen_urls.add(ck)
        specs.append(SourceSpec(
            id=f"rss:{host}",
            adapter="rss",
            url=feed,
            interval_seconds=1800,
            max_items=100,
            priority=5,
            tags=["rss"],
        ))

    for sm in _read_lines(sitemaps_path):
        ck = url_utils.canonicalize_url(sm)
        if ck in seen_urls:
            continue
        seen_urls.add(ck)
        specs.append(SourceSpec(
            id=f"sitemap:{url_utils.host_of(sm)}",
            adapter="sitemap",
            url=sm,
            interval_seconds=6 * 3600,
            max_items=200,
            priority=4,
            params={"max_children": 20, "lookback_days": 180},
            tags=["sitemap"],
        ))

    for src in _read_lines(sources_path):
        ck = url_utils.canonicalize_url(src)
        if ck in seen_urls:
            continue
        host = url_utils.host_of(src)
        # Skip aggregator category pages on hosts already covered by a WordPress
        # REST platform spec (the REST adapter yields the same posts, richer).
        if host in wp_hosts and url_utils.is_aggregator(src):
            continue
        seen_urls.add(ck)
        specs.append(SourceSpec(
            id=f"source:{host}{urlparse_path(src)}",
            adapter="html",
            url=src,
            interval_seconds=12 * 3600,
            max_items=50,
            priority=3,
            params={"include_self": True},
            tags=["watched"],
        ))
    return specs


def urlparse_path(url: str) -> str:
    from urllib.parse import urlparse
    p = urlparse(url).path.rstrip("/")
    return p[:60] if p else ""
