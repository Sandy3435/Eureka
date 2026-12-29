"""Prefetch the free Pexels search-page candidate pool for the catalogue.

Collects the thematic queries planned for every opportunity (or for the rows
selected with --ids/--published-only) and fills the local cache used by
``media.fetch_stock_image``. Safe to re-run: already-cached queries are skipped.
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)
load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)
load_dotenv()

import backfill_media  # noqa: E402
import media  # noqa: E402
import stock_web  # noqa: E402


def main_entry(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Prefetch Pexels stock candidates for planned queries")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--queries-per-row", type=int, default=7)
    p.add_argument("--ids", default="")
    p.add_argument("--published-only", action="store_true")
    p.add_argument("--wait-ms", type=int, default=1000)
    p.add_argument("--scrolls", type=int, default=4)
    args = p.parse_args(argv)

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key:
        print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")
        return 1
    client = backfill_media.SupabaseRest(supabase_url, service_key)
    rows = client.fetch_rows(published_only=bool(args.published_only))
    if args.ids:
        wanted = {x.strip() for x in args.ids.split(",") if x.strip()}
        rows = [r for r in rows if str(r.get("id")) in wanted]
    if args.limit is not None:
        rows = rows[: max(0, int(args.limit))]

    queries: list[str] = []
    for row in rows:
        qs = media.stock_queries(
            str(row.get("category") or "Scholarship"),
            str(row.get("title") or ""),
            organizer=str(row.get("organizer") or ""),
            summary=str(row.get("summary") or ""),
        )
        queries.extend(qs[: max(1, int(args.queries_per_row))])
    unique = list(dict.fromkeys(" ".join(q.split()) for q in queries if q.strip()))
    print(f"Rows={len(rows)} planned_queries={len(unique)}", flush=True)
    pool = stock_web.prefetch_queries(
        unique, log=lambda msg: print(msg, flush=True),
        wait_ms=max(200, int(args.wait_ms)), scrolls=max(1, int(args.scrolls)),
    )
    covered = sum(1 for q in unique if q.lower() in pool and pool[q.lower()])
    print(f"Done: cached {covered}/{len(unique)} non-empty queries; pool total={len(pool)}", flush=True)
    return 0 if covered == len(unique) else 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
