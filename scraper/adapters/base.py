"""Shared candidate schema and adapter contracts.

Every discovery adapter (WordPress REST, sitemap, JSON/Next.js API, RSS, HTML)
returns ``AdapterResult`` containing unified ``Candidate`` records. The vetting
stage only consumes this schema, so platforms stay isolated behind adapters.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from content import html_to_text
from http_client import AsyncFetcher
from source_state import SourceStateStore
import url_utils


@dataclass
class Candidate:
    url: str
    source: str
    platform: str = ""
    title: str = ""
    text: str = ""
    published_at: str = ""
    external_id: str = ""
    score: float = 0.0
    meta: dict = field(default_factory=dict)

    @property
    def canonical_url(self) -> str:
        return url_utils.canonicalize_url(self.url)

    def to_row(self) -> dict:
        return {
            "url": self.url[:2000],
            "source": (self.source or "unknown")[:80],
            "platform": self.platform[:80],
            "title": (self.title or "")[:300],
            "text": self.text or "",
            "published_at": self.published_at or "",
            "external_id": str(self.external_id or "")[:200],
            "score": int(max(0, min(100, self.score or 0))),
            "meta": self.meta or {},
        }


@dataclass
class SourceSpec:
    id: str
    adapter: str
    url: str
    enabled: bool = True
    method: str = ""
    interval_seconds: int = 3600
    max_items: int = 100
    priority: int = 0
    needs_js: bool = False
    params: dict = field(default_factory=dict)
    filters: dict = field(default_factory=dict)
    tags: list = field(default_factory=list)
    config: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "SourceSpec":
        d = dict(data or {})
        url = str(d.get("url") or d.get("site") or d.get("endpoint") or "").strip()
        adapter_name = str(d.get("adapter") or d.get("type") or "html").strip().lower()
        sid = str(d.get("id") or d.get("name") or url).strip()
        raw_max = d.get("max_items") or d.get("max_pages") or 100
        try:
            max_items = int(raw_max)
        except (TypeError, ValueError):
            max_items = 100
        return cls(
            id=sid,
            adapter=adapter_name,
            url=url,
            enabled=bool(d.get("enabled", True)),
            method=str(d.get("method") or "").strip().lower(),
            interval_seconds=int(d.get("interval_seconds") or d.get("interval") or 3600),
            max_items=max(1, max_items),
            priority=int(d.get("priority") or 0),
            needs_js=bool(d.get("needs_js", False)),
            params=dict(d.get("params") or {}),
            filters=dict(d.get("filters") or {}),
            tags=list(d.get("tags") or []),
            config=dict(d),
        )


@dataclass
class AdapterResult:
    candidates: list[Candidate] = field(default_factory=list)
    fetched: int = 0
    etag: str | None = None
    last_modified: str | None = None
    status: str = "ok"
    error: str = ""
    cursor: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)


@dataclass
class AdapterContext:
    fetcher: AsyncFetcher
    state: SourceStateStore
    log: Callable[[str], None] = lambda _msg: None


# ---------------------------------------------------------------- path helpers
def get_path(obj: Any, path: str, default: Any = None) -> Any:
    """Resolve a dot/index path like ``props.pageProps.items.0.title``."""
    if not path:
        return default
    cur = obj
    for part in str(path).split("."):
        if cur is None:
            return default
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
                continue
            return default
        if isinstance(cur, (list, tuple)):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return default
            continue
        # object with attributes
        if hasattr(cur, part):
            cur = getattr(cur, part)
            continue
        return default
    return default if cur is None else cur


def get_paths(obj: Any, paths: list[str]) -> list[Any]:
    out: list[Any] = []
    for p in paths or []:
        v = get_path(obj, p, None)
        if isinstance(v, list):
            out.extend(v)
        elif v is not None:
            out.append(v)
    return out


def _stringify_value(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, (list, tuple)):
        parts = []
        for x in val:
            if isinstance(x, dict):
                parts.append(str(x.get("name") or x.get("title") or x.get("label") or x.get("value") or ""))
            else:
                parts.append(str(x))
        return ", ".join(p for p in parts if p)
    if isinstance(val, dict):
        return ", ".join(str(v) for v in val.values() if v is not None)
    return str(val)


def render_text(item: Any, fields: list, strip_html: bool = True) -> str:
    """Join configured item fields into readable text for the vetter.

    ``fields`` items can be a path string or ``{"path": "...", "label": "..."}``.
    """
    lines: list[str] = []
    for entry in fields or []:
        if isinstance(entry, dict):
            path = entry.get("path") or entry.get("field") or ""
            label = entry.get("label") or ""
            do_strip = bool(entry.get("strip_html", strip_html))
        else:
            path, label, do_strip = str(entry), "", strip_html
        val = get_path(item, path, None)
        s = _stringify_value(val).strip()
        if not s:
            continue
        if do_strip and ("<" in s and ">" in s):
            s = html_to_text(s)
        if s:
            lines.append(f"{label}: {s}" if label else s)
    return "\n".join(lines)


def fill_template(template: str, item: Any) -> str:
    if not template:
        return ""
    def repl(match):
        key = match.group(1)
        v = get_path(item, key, "")
        return _stringify_value(v)
    return re.sub(r"\{([^{}]+)\}", repl, str(template)).strip()


def timestamp_to_iso(value: Any) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        import datetime
        try:
            return datetime.datetime.fromtimestamp(float(value), tz=datetime.timezone.utc).isoformat()
        except (ValueError, OSError, OverflowError):
            return ""
    s = str(value).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s
    return ""
