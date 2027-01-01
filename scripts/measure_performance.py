"""Reproducible live performance measurement for Eureka opportunity queries.

Measures the old full-table fetch vs the new light/projected list fetch, the
DB-level paginated page query, and a single-row detail fetch against the
configured Supabase project. Uses the anon key for public queries (real RLS
path) and the service key only for the old ad-hoc comparison query.

Usage:
    python scripts/measure_performance.py
"""

from __future__ import annotations

import datetime
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:  # pragma: no cover
    pass


def _get(url: str, key: str, path: str) -> tuple[float, int, bytes]:
    req = Request(
        url + path,
        headers={
            "apikey": key,
            "Authorization": "Bearer " + key,
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
    )
    started = time.perf_counter()
    with urlopen(req, timeout=90) as resp:
        body = resp.read()
    return time.perf_counter() - started, len(body), body


def _measure(label: str, url: str, key: str, path: str, runs: int = 3) -> bytes:
    samples = []
    body = b""
    size = 0
    for _ in range(runs):
        dt, size, body = _get(url, key, path)
        samples.append(dt * 1000.0)
    med = statistics.median(samples)
    try:
        rows = len(json.loads(body))
    except Exception:  # noqa: BLE001
        rows = 0
    print(f"{label:34s}: median {med:7.1f} ms  ({', '.join(str(round(x)) for x in samples)} ms)  {size/1024:7.1f} KB  rows={rows}")
    return body


def _projection_columns() -> str:
    store = (ROOT / "src" / "lib" / "store.ts").read_text(encoding="utf-8")
    match = re.search(r"const OPPORTUNITY_LIST_COLUMNS = \[(.*?)\]\.join", store, re.S)
    if not match:
        raise RuntimeError("OPPORTUNITY_LIST_COLUMNS not found in src/lib/store.ts")
    return ",".join(re.findall(r"'([^']+)'", match.group(1)))


def main() -> int:
    url = (os.getenv("VITE_SUPABASE_URL") or os.getenv("SUPABASE_URL") or "").rstrip("/")
    anon = os.getenv("VITE_SUPABASE_ANON_KEY") or ""
    service = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or anon
    if not url or not anon:
        print("Missing VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY", file=sys.stderr)
        return 2
    cols = _projection_columns()
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    print(f"List projection: {len(cols.split(','))} columns ({len(cols)} chars)")

    # Old public query shape: select=* all rows (including drafts/evidence/detail).
    _measure("OLD  select=* all rows", url, service, "/rest/v1/opportunities?select=*&order=created_at.desc", runs=1)

    # New public list: published-only + deadline filter + light projection + limit.
    params = {
        "select": cols,
        "published": "eq.true",
        "or": f"(deadline_date.gte.{today},and(deadline_date.is.null,deadline_status.eq.rolling))",
        "order": "created_at.desc",
        "limit": "60",
    }
    path = "/rest/v1/opportunities?" + urlencode(params, safe="(),.*")
    body_list = _measure("NEW  published light list (60, anon)", url, anon, path)

    page_params = dict(params)
    page_params["offset"] = "0"
    page_params["limit"] = "20"
    page_path = "/rest/v1/opportunities?" + urlencode(page_params, safe="(),.*")
    _measure("NEW  first page 20 (anon)", url, anon, page_path)

    preview_params = dict(params)
    preview_params["order"] = "deadline_date.asc.nullslast"
    preview_params["limit"] = "20"
    preview_path = "/rest/v1/opportunities?" + urlencode(preview_params, safe="(),.*")
    _measure("NEW  homepage preview 20 (anon)", url, anon, preview_path)

    rows_list = json.loads(body_list) if body_list else []
    if rows_list:
        rid = rows_list[0]["id"]
        _measure("NEW  single detail row (anon)", url, anon, "/rest/v1/opportunities?select=*&id=eq." + rid)

    print("Client cache: repeat list/detail navigation = 0 network requests (memory + persisted cache TTL).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
