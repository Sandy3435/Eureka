"""Backfill opportunities.dedup_key using the scraper's canonical URL logic.

Run after applying supabase/migrations/*_opportunity_dedup_key.sql:

    python scraper/backfill_dedup.py

It also reports any existing duplicate application URLs so they can be merged.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import main  # noqa: E402


def main_entry() -> int:
    supabase = main.get_supabase()
    try:
        rows = (
            supabase.table("opportunities")
            .select("id,title,application_link,dedup_key")
            .execute()
        ).data or []
    except Exception as exc:  # noqa: BLE001
        print(f"Could not read opportunities: {exc}")
        print("Hint: run supabase/migrations/20261201000000_opportunity_dedup_key.sql first.")
        return 1

    seen: dict[str, str] = {}
    dups: list[tuple[str, str, str, str]] = []
    updated = 0
    for row in rows:
        key = main.canonicalize_url(row.get("application_link") or "")
        if not key:
            continue
        if key in seen:
            dups.append((key, row["id"], seen[key], row.get("title") or ""))
            continue
        seen[key] = row["id"]
        if row.get("dedup_key") != key:
            try:
                supabase.table("opportunities").update({"dedup_key": key}).eq("id", row["id"]).execute()
                updated += 1
            except Exception as exc:  # noqa: BLE001
                print(f"  update failed for {row['id']}: {str(exc)[:120]}")
                print("  (did you run the dedup_key migration?)")
                return 2

    print(f"rows scanned: {len(rows)} | keys written: {updated} | duplicates: {len(dups)}")
    for key, dup_id, kept_id, title in dups:
        print(f"  DUP {key}  keep={kept_id} delete={dup_id}  {title[:70]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
