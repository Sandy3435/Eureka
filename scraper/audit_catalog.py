"""Read-only catalogue audit for Eureka opportunities.

Usage:
    python scraper/audit_catalog.py              # summary + issues
    python scraper/audit_catalog.py --json out.json

Checks published and draft rows for expired/undated live listings, ambiguous
multi-cycle deadlines, broken/aggregator application links, eligibility gaps,
unsubstantiated full-ride claims and duplicate URLs/series keys.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from collections import Counter, defaultdict

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import main  # noqa: E402
import quality  # noqa: E402


def audit_rows(rows: list[dict], today: str | None = None) -> tuple[list[dict], dict]:
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    issues: list[dict] = []

    def add(row: dict, severity: str, code: str, detail: str) -> None:
        issues.append({
            "id": row.get("id"),
            "title": row.get("title") or "",
            "published": bool(row.get("published")),
            "severity": severity,
            "code": code,
            "detail": detail,
            "application_link": row.get("application_link") or "",
        })

    by_url: dict[str, list[dict]] = defaultdict(list)
    by_series: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        title = row.get("title") or ""
        link = row.get("application_link") or ""
        dd = str(row.get("deadline_date") or "").strip()
        dead = str(row.get("deadline") or "").strip()
        elig = row.get("eligibility") or {}
        published = row.get("published") is not False

        if dd and not re.match(r"^\d{4}-\d{2}-\d{2}$", dd):
            add(row, "P1", "deadline_not_iso", f"deadline_date={dd!r}")
        if dd and re.match(r"^\d{4}-\d{2}-\d{2}$", dd) and dd < today:
            add(row, "P0" if published else "P3", "expired", f"deadline {dd} is before {today}")
        if published and not dd:
            add(row, "P1", "published_without_deadline", f"deadline={dead!r}")

        if quality.cycle_is_ambiguous(dead, row.get("cycle_label") or ""):
            add(row, "P0" if published else "P2", "ambiguous_cycle", f"deadline={dead!r}")
        if published and not (elig.get("countries") or []):
            add(row, "P1", "missing_countries", "published row has no country eligibility")
        if published and not (elig.get("educationLevels") or []):
            add(row, "P1", "missing_education_levels", "published row has no study-level eligibility")
        if "Global" in (elig.get("countries") or []) and len(elig.get("countries") or []) > 1:
            add(row, "P2", "mixed_global_countries", f"countries={elig.get('countries')}")
        for key in ("majors", "interests", "notes"):
            if not isinstance(elig.get(key, []), list):
                add(row, "P2", "eligibility_shape", f"{key} is not a list")
        if elig.get("ageMin") and elig.get("ageMax") and elig["ageMin"] > elig["ageMax"]:
            add(row, "P2", "age_range", f"{elig['ageMin']} > {elig['ageMax']}")

        if not link.startswith(("http://", "https://")):
            add(row, "P0" if published else "P2", "missing_application_link", repr(link[:80]))
        elif main.is_aggregator(link) or main.is_known_hub(link):
            add(row, "P0" if published else "P2", "aggregator_or_hub_link", link[:120])

        if row.get("full_ride"):
            text = " ".join(str(x or "") for x in (row.get("award"), row.get("summary"), row.get("instructions")))
            cov = quality.funding_coverage(text)
            missing = [k for k, ok in cov.items() if not ok]
            if missing:
                add(
                    row,
                    "P1" if published else "P3",
                    "full_ride_unsubstantiated",
                    "award/summary missing coverage: " + ", ".join(missing),
                )

        if link:
            by_url[main.canonicalize_url(link)].append(row)
        pk = quality.normalize_program_key(title, row.get("organizer") or "")
        if pk and len(pk) >= 4:
            by_series[pk].append(row)

    for key, group in by_url.items():
        if key and len(group) > 1:
            add(group[0], "P1", "duplicate_application_url", f"{len(group)} rows share {key}")
    for pk, group in by_series.items():
        if len(group) > 1:
            add(group[0], "P2", "possible_series_duplicate",
                f"{len(group)} rows share programme key {pk!r}: " + " | ".join(r.get("title") or "" for r in group[:4]))

    counts = Counter(i["code"] for i in issues)
    summary = {
        "today": today,
        "rows": len(rows),
        "published": sum(1 for r in rows if r.get("published") is not False),
        "issues": len(issues),
        "by_code": dict(counts),
        "by_severity": dict(Counter(i["severity"] for i in issues)),
    }
    return issues, summary


def main_entry() -> int:
    parser = argparse.ArgumentParser(description="Audit Eureka's opportunity catalogue")
    parser.add_argument("--json", dest="json_path", default="", help="write full findings/JSON summary here")
    args = parser.parse_args()

    supabase = main.get_supabase()
    try:
        rows = supabase.table("opportunities").select("*").execute().data or []
    except Exception as exc:  # noqa: BLE001
        print(f"Could not read opportunities: {exc}")
        return 1
    issues, summary = audit_rows(rows)
    print(json.dumps(summary, indent=2))
    for code in sorted({i["code"] for i in issues}):
        print(f"\n[{code}]")
        for i in [x for x in issues if x["code"] == code][:20]:
            print(f"  {i['severity']} {i['title'][:70]} :: {i['detail'][:130]}")
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as f:
            json.dump({"summary": summary, "issues": issues}, f, indent=2, ensure_ascii=False)
        print(f"\nWrote {args.json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
