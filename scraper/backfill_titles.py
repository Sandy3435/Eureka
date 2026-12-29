"""Rename opportunities so every title leads with its known value.

Rules (implemented in quality.format_value_led_title):
  * full_ride / explicitly fully-funded programmes -> "Fully Funded <name>"
  * otherwise a headline monetary amount -> "<amount> <ISO currency> <name>"
    (e.g. "Up to 100,000 USD <name>", "25,000 EUR/year <name>")

The rename is idempotent: running this script again strips the previous
generated prefix before applying the current value label.

Usage:
    python scraper/backfill_titles.py --dry-run
    python scraper/backfill_titles.py
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import main  # noqa: E402
import quality  # noqa: E402


def _fetch_all(supabase, columns: str, page_size: int = 500) -> list[dict]:
    rows: list[dict] = []
    start = 0
    while True:
        res = (
            supabase.table("opportunities")
            .select(columns)
            .order("created_at", desc=False)
            .range(start, start + page_size - 1)
            .execute()
        )
        chunk = res.data or []
        rows.extend(chunk)
        if len(chunk) < page_size:
            return rows
        start += page_size


def main_entry(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Value-led opportunity titles backfill")
    parser.add_argument("--dry-run", action="store_true", help="show changes without writing")
    parser.add_argument("--limit", type=int, default=None, help="only process the first N rows")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    supabase = main.get_supabase()
    try:
        rows = _fetch_all(supabase, "id,title,award,full_ride,tags")
    except Exception as exc:  # noqa: BLE001
        print(f"Could not read opportunities: {str(exc)[:200]}")
        return 1
    if args.limit:
        rows = rows[: args.limit]

    planned: list[tuple[str, str, str]] = []
    for row in rows:
        new_title = quality.format_value_led_title(row.get("title"), row)
        old_title = str(row.get("title") or "")
        if new_title and new_title != old_title:
            planned.append((str(row.get("id")), old_title, new_title))

    print(f"rows scanned: {len(rows)} | titles to rename: {len(planned)}")
    for _row_id, old_title, new_title in planned[:25]:
        print(f"  {old_title}")
        print(f"    -> {new_title}")
    if len(planned) > 25:
        print(f"  ... and {len(planned) - 25} more")

    if args.dry_run:
        print("dry-run: no rows written")
        return 0

    updated = 0
    failed = 0
    for row_id, _old_title, new_title in planned:
        try:
            supabase.table("opportunities").update({"title": new_title}).eq("id", row_id).execute()
            updated += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  update failed for {row_id}: {str(exc)[:120]}")
    print(f"titles updated: {updated} | failed: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
