"""Persistent per-source discovery state.

Tracks ``last_checked_at``, ``etag``, ``last_modified``, ``next_check_at`` and a
free-form JSON cursor/metrics blob per source URL. Uses the optional Supabase
``scraper_sources`` table when available and falls back to a local JSON file
(``scraper/.state/sources.json``) so the scraper keeps working before the
migration is applied. Dry-run mode reads state but never writes it.
"""

from __future__ import annotations

import datetime
import json
import os
import threading
from typing import Callable

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_STATE_PATH = os.path.join(SCRAPER_DIR, ".state", "sources.json")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _parse_ts(value) -> datetime.datetime | None:
    if not value:
        return None
    try:
        dt = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt
    except ValueError:
        return None


class SourceStateStore:
    def __init__(self, supabase=None, path: str | None = None, dry_run: bool = False):
        self.supabase = supabase
        self.path = path or DEFAULT_STATE_PATH
        self.dry_run = bool(dry_run)
        self._lock = threading.Lock()
        self._state: dict[str, dict] = {}
        self._table_ok: bool | None = None if supabase is not None else False
        self._load()

    # ------------------------------------------------------------- persistence
    def _load(self) -> None:
        if self.supabase is not None:
            try:
                res = self.supabase.table("scraper_sources").select("*").limit(5000).execute()
                for row in (res.data or []):
                    url = row.get("url")
                    if url:
                        self._state[url] = dict(row)
                self._table_ok = True
                return
            except Exception:  # noqa: BLE001 - migration may not be applied
                self._table_ok = False
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f) or {}
                if isinstance(data, dict):
                    self._state = {str(k): dict(v) for k, v in data.items() if isinstance(v, dict)}
        except Exception:  # noqa: BLE001
            self._state = {}

    def _save_local(self) -> None:
        if self.dry_run:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._state, f, ensure_ascii=False, indent=2, default=str)
            os.replace(tmp, self.path)
        except Exception:
            pass

    # --------------------------------------------------------------- public api
    def get(self, url: str) -> dict:
        return dict(self._state.get(url) or {})

    def is_due(self, url: str, interval_seconds: int = 3600, force: bool = False) -> bool:
        if force:
            return True
        st = self.get(url)
        if not st:
            return True
        now = _utcnow()
        nxt = _parse_ts(st.get("next_check_at"))
        if nxt is not None:
            return nxt <= now
        last = _parse_ts(st.get("last_checked_at"))
        if last is None:
            return True
        return (now - last).total_seconds() >= max(0, int(interval_seconds))

    def due(
        self,
        urls: list[str],
        interval_fn: Callable[[str], int] | Callable[[], int] | int = 3600,
        force: bool = False,
    ) -> list[str]:
        out: list[str] = []
        for u in urls:
            if isinstance(interval_fn, int):
                interval = interval_fn
            else:
                try:
                    interval = int(interval_fn(u))  # type: ignore[arg-type]
                except TypeError:
                    interval = int(interval_fn())  # type: ignore[call-arg]
            if self.is_due(u, interval, force=force):
                out.append(u)
        # Oldest checked first, never-checked first.
        def _key(u: str):
            st = self.get(u)
            return str(st.get("last_checked_at") or "")
        out.sort(key=_key)
        return out

    def conditional_headers(self, url: str) -> dict:
        st = self.get(url)
        headers: dict[str, str] = {}
        if st.get("etag"):
            headers["If-None-Match"] = str(st["etag"])
        if st.get("last_modified"):
            headers["If-Modified-Since"] = str(st["last_modified"])
        return headers

    def record(
        self,
        url: str,
        *,
        etag: str | None = None,
        last_modified: str | None = None,
        status: str = "",
        error: str = "",
        metrics: dict | None = None,
        cursor: dict | None = None,
        interval_seconds: int = 3600,
        next_check_at: str | None = None,
        checked_at: datetime.datetime | None = None,
    ) -> dict:
        now = checked_at or _utcnow()
        with self._lock:
            cur = dict(self._state.get(url) or {})
            row = {
                "url": url,
                "method": cur.get("method") or "",
                "etag": etag if etag is not None else cur.get("etag") or "",
                "last_modified": last_modified if last_modified is not None else cur.get("last_modified") or "",
                "last_status": status or cur.get("last_status") or "",
                "last_error": (error or "")[:500],
                "last_checked_at": now.isoformat(),
                "next_check_at": (
                    next_check_at
                    or (now + datetime.timedelta(seconds=max(30, int(interval_seconds)))).isoformat()
                ),
                "cursor": cur.get("cursor") if isinstance(cur.get("cursor"), dict) else {},
                "metrics": cur.get("metrics") if isinstance(cur.get("metrics"), dict) else {},
                "updated_at": now.isoformat(),
            }
            if metrics is not None:
                row["metrics"] = metrics
            if cursor is not None:
                merged = dict(row["cursor"] or {})
                merged.update(cursor)
                row["cursor"] = merged
            merged_cursor = row["cursor"] or {}
            merged_cursor["_last_metrics"] = row["metrics"]
            row["cursor"] = merged_cursor
            self._state[url] = row
            if self.dry_run:
                return dict(row)
            self._write(row)
        return dict(row)

    def _write(self, row: dict) -> None:
        if self._table_ok and self.supabase is not None:
            try:
                self.supabase.table("scraper_sources").upsert(row, on_conflict="url").execute()
                return
            except Exception:  # noqa: BLE001
                self._table_ok = False
        self._save_local()

    def all_metrics(self) -> dict:
        out = {}
        for url, st in self._state.items():
            out[url] = st.get("metrics") or (st.get("cursor") or {}).get("_last_metrics") or {}
        return out
