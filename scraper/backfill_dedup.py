"""Backfill opportunities.dedup_key and opportunities.program_key.

Run after applying the schema migrations:

    python scraper/backfill_dedup.py

It uses the same canonical URL and programme-series normalizer as the scraper
and reports duplicate URLs / duplicate programme keys so they can be merged.
"""

from __future__ import annotations

import os
import sys
from collections import defaultdict

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import main  # noqa: E402
import quality  # noqa: E402


def main_entry() -> int:
    supabase = main.get_supabase()
    try:
        rows = (
            supabase.table("opportunities")
            .select("id,title,organizer,application_link,dedup_key,program_key,deadline_date,published")
            .execute()
        ).data or []
    except Exception as exc:  # noqa: BLE001
        print(f"Could not read extended opportunities columns: {str(exc)[:200]}")
        print(
            "Hint: run supabase/migrations/20261226000000_scraper_pipeline_v2.sql "
            "(and the earlier dedup/security migrations) first."
        )
        return 1

    seen_url: dict[str, str] = {}
    seen_program: dict[str, list[tuple[str, str]]] = defaultdict(list)
    dups: list[tuple[str, str, str, str]] = []
    updated_dedup = 0
    updated_program = 0
    for row in rows:
        url = row.get("application_link") or ""
        key = main.canonicalize_url(url)
        if key:
            if key in seen_url:
                dups.append((key, row["id"], seen_url[key], row.get("title") or ""))
            else:
                seen_url[key] = row["id"]
            if row.get("dedup_key") != key:
                try:
                    supabase.table("opportunities").update({"dedup_key": key}).eq("id", row["id"]).execute()
                    updated_dedup += 1
                except Exception as exc:  # noqa: BLE001
                    print(f"  dedup update failed for {row['id']}: {str(exc)[:120]}")
                    print("  (did you run the dedup_key migration?)")
                    return 2

        pk = quality.normalize_program_key(row.get("title") or "", row.get("organizer") or "")
        if pk:
            seen_program[pk].append((row["id"], row.get("title") or ""))
            if row.get("program_key") != pk:
                try:
                    supabase.table("opportunities").update({"program_key": pk}).eq("id", row["id"]).execute()
                    updated_program += 1
                except Exception as exc:  # noqa: BLE001
                    print(f"  program_key update failed for {row['id']}: {str(exc)[:120]}")
                    return 3

    program_dups = {k: v for k, v in seen_program.items() if len(v) > 1 and k}
    print(
        f"rows scanned: {len(rows)} | dedup keys written: {updated_dedup} | "
        f"program keys written: {updated_program} | duplicate URLs: {len(dups)} | "
        f"programme-series groups with >1 row: {len(program_dups)}"
    )
    for key, dup_id, kept_id, title in dups:
        print(f"  DUP URL {key}  keep={kept_id} delete={dup_id}  {title[:70]}")
    for pk, items in program_dups.items():
        print(f"  SERIES {pk!r}: " + "; ".join(f"{i}:{t[:50]}" for i, t in items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
