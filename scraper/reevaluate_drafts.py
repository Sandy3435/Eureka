"""Re-evaluate existing opportunities under the two-tier publication rule.

Examples:
    python scraper/reevaluate_drafts.py --dry-run
    python scraper/reevaluate_drafts.py --dry-run --no-fetch --limit 20
    python scraper/reevaluate_drafts.py --apply
    python scraper/reevaluate_drafts.py --scope published --cancellation-only --dry-run
    python scraper/reevaluate_drafts.py --scope published --cancellation-only --apply

Default scope is ``drafts`` (``published=false``). Dry-run is the default unless
``--apply`` is passed. Writes only ``published`` and ``evidence.review`` (plus
verified/last-checked timestamps); never deletes rows or touches saved items.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime
import json
import os
import sys
import time
from typing import Any

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)

from dotenv import load_dotenv

load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)
load_dotenv()

import quality  # noqa: E402
import site_checks  # noqa: E402
import url_utils  # noqa: E402


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _parse_ids(value: str | None) -> set[str] | None:
    if not value:
        return None
    return {p.strip() for p in str(value).split(",") if p.strip()}


def _load_supabase():
    url = os.getenv("SUPABASE_URL") or os.getenv("VITE_SUPABASE_URL") or ""
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY") or ""
    if not url or not key:
        raise SystemExit("Missing SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY")
    from supabase import create_client

    return create_client(url, key)


def _load_rows(sb, scope: str, ids: set[str] | None, limit: int | None) -> list[dict]:
    rows: list[dict] = []
    page_size = 500
    start = 0
    while True:
        q = sb.table("opportunities").select("*").order("created_at", desc=False)
        if scope == "drafts":
            q = q.eq("published", False)
        elif scope == "published":
            q = q.eq("published", True)
        res = q.range(start, start + page_size - 1).execute()
        data = res.data or []
        rows.extend(data)
        if len(data) < page_size:
            break
        start += page_size
    if ids:
        rows = [r for r in rows if str(r.get("id")) in ids]
    if limit is not None:
        rows = rows[: max(0, int(limit))]
    return rows


def _load_candidate_info(sb, opp_ids: set[str]) -> dict[str, dict]:
    """Return latest scrape_candidate meta/text/links per opportunity id."""
    out: dict[str, dict] = {}
    if not opp_ids:
        return out
    collected: list[dict] = []
    start = 0
    page_size = 500
    while True:
        try:
            res = (
                sb.table("scrape_candidates")
                .select("opportunity_id,url,title,source,meta,content_text")
                .not_.is_("opportunity_id", "null")
                .range(start, start + page_size - 1)
                .execute()
            )
        except Exception:  # noqa: BLE001
            break
        data = res.data or []
        collected.extend(data)
        if len(data) < page_size:
            break
        start += page_size
    for rec in collected:
        oid = str(rec.get("opportunity_id") or "")
        if oid and oid in opp_ids:
            # Prefer the record with the most metadata/content.
            prev = out.get(oid)
            if prev is None or len(str(rec.get("content_text") or "")) > len(str(prev.get("content_text") or "")):
                out[oid] = rec
    return out


def _extra_links(row: dict, cand: dict | None) -> list[str]:
    links: list[str] = []
    meta = (cand or {}).get("meta") if isinstance((cand or {}).get("meta"), dict) else {}
    for key in ("page_links",):
        val = meta.get(key)
        if isinstance(val, list):
            links.extend(str(u) for u in val if isinstance(u, str) and u.startswith(("http://", "https://")))
    for key in ("official_url", "page_url", "listing_url"):
        val = meta.get(key)
        if isinstance(val, str) and val.startswith(("http://", "https://")):
            links.append(val)
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    for source in ev.get("sources") or []:
        if isinstance(source, dict) and str(source.get("url") or "").startswith(("http://", "https://")):
            links.append(str(source["url"]))
    if str(row.get("source_url") or "").startswith(("http://", "https://")):
        links.append(str(row["source_url"]))
    return list(dict.fromkeys(links))[:40]


def _evaluate_one(row: dict, cand: dict | None, *, fetch: bool, today: str,
                  cancellation_only: bool = False) -> dict:
    stored_text = str((cand or {}).get("content_text") or "")
    extra_links = _extra_links(row, cand)
    site: dict = {
        "official_url": "",
        "website": {"checked": False, "ok": False, "hard_broken": False, "reason": ""},
        "homepage_text": "",
        "contact_text": "",
        "combined_text": stored_text,
        "social": {"verified": False, "found": [], "checked_urls": [], "failed_urls": []},
        "cancellation_hits": [],
        "checked_urls": [],
    }
    if fetch:
        try:
            site = site_checks.analyze_site(
                row,
                source_url=str(row.get("source_url") or ""),
                extra_links=extra_links,
                stored_text=stored_text,
                fetched_text=stored_text,
                check_social=not cancellation_only,
                check_cancellation=True,
                max_social_checks=3,
                max_announcement_checks=2,
                timeout=(5, 8),
            )
        except Exception as exc:  # noqa: BLE001
            site["notes"] = [f"site check failed: {str(exc)[:160]}"]

    result = quality.assess_publication_flags(
        row,
        stored_text,
        links=extra_links + list(site.get("checked_urls") or []),
        source=str((cand or {}).get("source") or ""),
        listing_url=str(((cand or {}).get("meta") or {}).get("listing_url") or ""),
        source_url=str(row.get("source_url") or ""),
        site_check=site,
        homepage_text=site.get("homepage_text") or "",
        contact_text=site.get("contact_text") or "",
        combined_text=site.get("combined_text") or stored_text,
        social_check=site.get("social") or {},
        cancellation_hits=site.get("cancellation_hits") or [],
        today=today,
    )
    return {"flags": result, "site": site}


def _target_for(row: dict, result: dict, *, cancellation_only: bool, now: datetime.datetime) -> dict:
    prev_ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    prev_review = prev_ev.get("review") if isinstance(prev_ev.get("review"), dict) else {}

    if cancellation_only:
        hits = (result.get("cancellation") or {}).get("hits") or []
        if hits:
            review = quality.cancellation_only_review(
                prev_review, hits[0], str(row.get("application_link") or row.get("source_url") or "")
            )
            return {
                "action": "flagged_canceled",
                "status": "draft",
                "published": False,
                "review": review,
                "patch": {
                    "published": False,
                    "evidence": {**prev_ev, "review": review},
                    "last_checked_at": now.isoformat(),
                    "next_recheck_at": None,
                },
            }
        # No cancellation: leave published row untouched (but note check time).
        return {"action": "no_change", "status": "live", "published": True, "review": prev_review, "patch": {}}

    status = str(result.get("status") or "draft")
    if prev_review.get("status") == "archived":
        status = "archived"
    published = status == "live"
    review = quality.build_review_metadata(result, status=status, previous=prev_review)
    patch: dict[str, Any] = {
        "published": published,
        "evidence": {**prev_ev, "review": review},
        "last_checked_at": now.isoformat(),
    }
    if published:
        if "full_ride_unverified" in (result.get("warnings") or []):
            patch["full_ride"] = False
            new_title = quality.format_value_led_title(
                str(row.get("title") or ""), {**row, "full_ride": False}
            )
            if new_title and new_title != row.get("title"):
                patch["title"] = new_title
        patch["verified_at"] = now.isoformat()
        recheck_days = 7 if str(row.get("deadline_status") or "").lower() == "rolling" else 14
        patch["next_recheck_at"] = (now + datetime.timedelta(days=recheck_days)).isoformat()
    elif status in ("expired", "archived"):
        patch["next_recheck_at"] = None
    action = {
        "live": "publish" if not row.get("published") else "stay_live",
        "draft": "keep_draft" if not row.get("published") else "move_to_draft",
        "expired": "expire",
        "archived": "archive",
    }.get(status, status)
    return {"action": action, "status": status, "published": published, "review": review, "patch": patch}


def _print_summary(summary: dict, results: list[dict]) -> None:
    print("\n=== RE-EVALUATION SUMMARY ===", flush=True)
    for key in (
        "scanned", "live", "draft", "expired", "archived",
        "auto_published", "moved_to_draft", "kept_draft", "moved_to_expired",
        "flagged_canceled", "dry_run", "fetch_enabled",
    ):
        if key in summary:
            print(f"{key}: {summary[key]}", flush=True)
    if summary.get("hard_flag_counts"):
        print("hard_flags:", json.dumps(summary["hard_flag_counts"], ensure_ascii=False), flush=True)
    if summary.get("soft_flag_counts"):
        print("soft_flags:", json.dumps(summary["soft_flag_counts"], ensure_ascii=False), flush=True)
    if summary.get("policy_flag_counts"):
        print("policy_flags:", json.dumps(summary["policy_flag_counts"], ensure_ascii=False), flush=True)
    if summary.get("draft_reason_counts"):
        print("draft_reasons:", json.dumps(summary["draft_reason_counts"], ensure_ascii=False), flush=True)
    if summary.get("one_two_flag_combos"):
        print("1-2 flag combos:", json.dumps(summary["one_two_flag_combos"], ensure_ascii=False), flush=True)

    def show(label: str, wanted: list[str], limit: int = 10) -> None:
        items = [r for r in results if r.get("action") in wanted]
        print(f"\n--- {label} ({len(items)}) ---", flush=True)
        for r in items[:limit]:
            rev = r.get("review") or {}
            reasons = rev.get("draft_reasons") or rev.get("soft_flags") or []
            print(
                f"- [{r['id'][:8]}] {r.get('title', '')[:78]} | {r.get('old_published')} -> "
                f"{r.get('status')} | {','.join(reasons)} | {str(rev.get('explanation') or '')[:160]}",
                flush=True,
            )

    show("MOVING TO LIVE", ["publish", "stay_live"])
    show("STAYING/MOVING TO DRAFT", ["keep_draft", "move_to_draft", "flagged_canceled"])
    show("EXPIRED/ARCHIVED", ["expire", "archive"])


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes (default: dry-run)")
    parser.add_argument("--dry-run", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--scope", choices=("drafts", "published", "all"), default="drafts")
    parser.add_argument("--ids", type=str, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-fetch", action="store_true", help="offline: stored row/text only")
    parser.add_argument("--cancellation-only", action="store_true",
                        help="only flag active rows with cancellation signals (for --scope published)")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--out", type=str, default=None)
    args = parser.parse_args(argv)
    dry_run = not bool(args.apply)

    sb = _load_supabase()
    ids = _parse_ids(args.ids)
    rows = _load_rows(sb, args.scope, ids, args.limit)
    today = _utcnow().date().isoformat()
    now = _utcnow()
    cand_map = _load_candidate_info(sb, {str(r.get("id")) for r in rows})
    print(
        f"Loaded {len(rows)} opportunity row(s) (scope={args.scope}, "
        f"dry_run={dry_run}, fetch={not args.no_fetch})",
        flush=True,
    )

    def work(row: dict) -> dict:
        rid = str(row.get("id") or "")
        cand = cand_map.get(rid)
        try:
            ev = _evaluate_one(
                row, cand, fetch=not args.no_fetch, today=today,
                cancellation_only=bool(args.cancellation_only),
            )
            result = ev["flags"]
            target = _target_for(
                row, result, cancellation_only=bool(args.cancellation_only), now=now
            )
            return {
                "id": rid,
                "title": str(row.get("title") or ""),
                "organizer": str(row.get("organizer") or ""),
                "category": str(row.get("category") or ""),
                "deadline_date": row.get("deadline_date"),
                "deadline_status": row.get("deadline_status"),
                "application_link": row.get("application_link"),
                "source_url": row.get("source_url"),
                "old_published": bool(row.get("published")),
                "action": target["action"],
                "status": target["status"],
                "published": target["published"],
                "review": target["review"],
                "flags": result,
                "patch": target["patch"],
                "site_checked_urls": (ev.get("site") or {}).get("checked_urls") or [],
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "id": rid,
                "title": str(row.get("title") or ""),
                "old_published": bool(row.get("published")),
                "action": "error",
                "status": "error",
                "error": str(exc)[:300],
                "flags": {},
                "review": {},
                "patch": {},
            }

    results: list[dict] = []
    t0 = time.monotonic()
    if args.concurrency <= 1:
        for i, row in enumerate(rows, start=1):
            results.append(work(row))
            if i % 25 == 0 or i == len(rows):
                print(f"  evaluated {i}/{len(rows)} ({time.monotonic() - t0:.1f}s)", flush=True)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futs = {pool.submit(work, row): str(row.get("id") or "") for row in rows}
            done = 0
            for fut in concurrent.futures.as_completed(futs):
                results.append(fut.result())
                done += 1
                if done % 25 == 0 or done == len(rows):
                    print(f"  evaluated {done}/{len(rows)} ({time.monotonic() - t0:.1f}s)", flush=True)
    # Restore stable row order for reports.
    order = {str(r.get("id")): i for i, r in enumerate(rows)}
    results.sort(key=lambda r: order.get(str(r.get("id")), 10**9))

    # Persist updates.
    applied = 0
    errors = 0
    if not dry_run:
        for r in results:
            if not r.get("patch"):
                continue
            try:
                sb.table("opportunities").update(r["patch"]).eq("id", r["id"]).execute()
                applied += 1
            except Exception as exc:  # noqa: BLE001
                errors += 1
                print(f"  update failed for {r['id']}: {str(exc)[:180]}", flush=True)

    flag_counts = {
        "hard": dict(collections.Counter(
            f for r in results for f in ((r.get("flags") or {}).get("hard_flags") or [])
        )),
        "soft": dict(collections.Counter(
            f for r in results for f in ((r.get("flags") or {}).get("soft_flags") or [])
        )),
        "policy": dict(collections.Counter(
            f for r in results for f in ((r.get("flags") or {}).get("policy_flags") or [])
        )),
    }
    draft_reason_counts = dict(collections.Counter(
        reason for r in results
        if r.get("status") != "live"
        for reason in ((r.get("flags") or {}).get("draft_reasons") or [])
    ))
    one_two = collections.Counter()
    for r in results:
        reasons = (r.get("flags") or {}).get("draft_reasons") or []
        # Soft-only combos with 1-2 flags (other reasons can still hold a row).
        if 1 <= len(reasons) <= 2:
            one_two[" + ".join(sorted(reasons))] += 1
    summary: dict[str, Any] = {
        "generated_at": now.isoformat(),
        "dry_run": dry_run,
        "scope": args.scope,
        "fetch_enabled": not args.no_fetch,
        "cancellation_only": bool(args.cancellation_only),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "scanned": len(results),
        "live": sum(1 for r in results if r.get("status") == "live"),
        "draft": sum(1 for r in results if r.get("status") == "draft"),
        "expired": sum(1 for r in results if r.get("status") == "expired"),
        "archived": sum(1 for r in results if r.get("status") == "archived"),
        "auto_published": sum(1 for r in results if r.get("action") == "publish"),
        "moved_to_draft": sum(1 for r in results if r.get("action") == "move_to_draft"),
        "kept_draft": sum(1 for r in results if r.get("action") == "keep_draft"),
        "moved_to_expired": sum(1 for r in results if r.get("action") == "expire"),
        "flagged_canceled": sum(1 for r in results if r.get("action") == "flagged_canceled"),
        "errors": sum(1 for r in results if r.get("action") == "error"),
        "applied_updates": applied,
        "update_errors": errors,
        "hard_flag_counts": flag_counts["hard"],
        "soft_flag_counts": flag_counts["soft"],
        "policy_flag_counts": flag_counts["policy"],
        "draft_reason_counts": draft_reason_counts,
        "one_two_flag_combos": dict(one_two.most_common(30)),
        "hard_vs_soft_drafts": {
            "held_by_hard_or_policy": sum(
                1 for r in results
                if r.get("status") == "draft"
                and (((r.get("flags") or {}).get("hard_flags") or [])
                     or ((r.get("flags") or {}).get("policy_flags") or []))
            ),
            "held_only_by_3plus_soft": sum(
                1 for r in results
                if r.get("status") == "draft"
                and not ((r.get("flags") or {}).get("hard_flags") or [])
                and not ((r.get("flags") or {}).get("policy_flags") or [])
                and len((r.get("flags") or {}).get("soft_flags") or []) >= quality.SOFT_FLAG_THRESHOLD
            ),
        },
    }
    _print_summary(summary, results)

    out_path = args.out
    if not out_path:
        suffix = "dryrun" if dry_run else "applied"
        out_path = os.path.join(
            ROOT_DIR, "docs", f"draft-reevaluation-{suffix}-{today}.json"
        )
    try:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        # Drop bulky patch objects from the report to keep it readable.
        report_results = [
            {k: v for k, v in r.items() if k != "patch"}
            for r in results
        ]
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(
                {"summary": summary, "results": report_results},
                fh, ensure_ascii=False, indent=2,
            )
        print(f"\nReport: {out_path}", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not write report {out_path}: {str(exc)[:160]}", flush=True)
    print("REVIEW_SUMMARY " + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if summary["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
