"""Automated re-verification of published opportunities.

Run daily (`.github/workflows/recheck.yml`):

    python scraper/recheck.py --limit 80

What it does:
  * unpublishes published rows whose fixed deadline has passed;
  * checks every due application link (`inspect_url`: redirects, 404/410,
    soft-404) and unpublishes dead/aggregator-redirected links automatically;
  * re-vets rolling rows weekly (they were published with a verified
    "currently open" quote): if the page still approves with verified open
    evidence the row stays live, otherwise it is unpublished;
  * pushes `next_recheck_at` forward (7 days rolling, 14 days fixed).

Transient AI outages never unpublish a row; only a clear negative result or a
dead link does.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import main  # noqa: E402
import quality  # noqa: E402
import site_checks  # noqa: E402
import webfetch  # noqa: E402


def recheck_interval_days(deadline_status: str) -> int:
    return 7 if (deadline_status or "").strip().lower() == "rolling" else 14


def _update(supabase, row_id: str, patch: dict) -> None:
    try:
        supabase.table("opportunities").update(patch).eq("id", row_id).execute()
    except Exception as exc:  # noqa: BLE001
        main.log(f"  update failed for {row_id}: {str(exc)[:100]}")


def _unpublish(supabase, row: dict, reason: str, *,
               status: str = "draft",
               review: dict | None = None) -> None:
    now = datetime.datetime.now(datetime.timezone.utc)
    ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    if review is not None:
        ev["review"] = review
    patch: dict = {
        "published": False,
        "status": status,
        "draft_reason": (review or {}).get("draft_reasons", [reason])[0]
        if isinstance((review or {}).get("draft_reasons"), list) and (review or {}).get("draft_reasons")
        else reason[:120],
        "last_checked_at": now.isoformat(),
        "next_recheck_at": None,
    }
    if review is not None:
        patch["evidence"] = ev
    try:
        supabase.table("opportunities").update(patch).eq("id", row["id"]).execute()
    except Exception:
        # Status/draft_reason columns are added by migration; fall back cleanly.
        patch.pop("status", None)
        patch.pop("draft_reason", None)
        _update(supabase, row["id"], patch)
    main.log(
        f"  MOVED TO {status.upper()} {row['id']} :: {str(row.get('title'))[:70]} :: {reason}"
    )


def _draft_review(row: dict, reason_key: str, explanation: str, *,
                  cancellation_hit: dict | None = None) -> dict:
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    prev = ev.get("review") if isinstance(ev.get("review"), dict) else {}
    if cancellation_hit is not None:
        return quality.cancellation_only_review(
            prev, cancellation_hit, str(cancellation_hit.get("source_url") or row.get("application_link") or "")
        )
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    hard = list(prev.get("hard_flags") or [])
    if reason_key in quality.HARD_FLAGS and reason_key not in hard:
        hard.append(reason_key)
    return {
        **prev,
        "status": "draft",
        "hard_flags": hard,
        "soft_flags": list(prev.get("soft_flags") or []),
        "policy_flags": list(prev.get("policy_flags") or []),
        "draft_reasons": [reason_key],
        "explanations": {**(prev.get("explanations") or {}), reason_key: explanation[:300]},
        "explanation": explanation[:500],
        "flagged_canceled": bool(cancellation_hit),
        "cancellation": prev.get("cancellation") or {"detected": False, "hits": []},
        "checked_at": now,
        "manual_override": bool(prev.get("manual_override")),
    }


def recheck_row(supabase, vetter, row: dict, today: str, now: datetime.datetime,
                dry_run: bool = False) -> str:
    """Process one due row. Returns a short outcome label for reporting."""
    status = str(row.get("deadline_status") or "").strip().lower()
    dd = str(row.get("deadline_date") or "").strip()
    if (status == "fixed" or dd) and dd and dd < today:
        if not dry_run:
            _unpublish(
                supabase, row, f"deadline {dd} has passed",
                status="expired", review=quality.expired_review_metadata(row, today),
            )
        return "expired"

    app_link = str(row.get("application_link") or "").strip()
    if not app_link:
        if not dry_run:
            _unpublish(
                supabase, row, "application link missing", status="draft",
                review=_draft_review(
                    row, "broken_or_missing_website",
                    "No official application page is linked.",
                ),
            )
        return "no_link"

    # Lightweight cancellation check on the official page + linked official
    # social/announcement snippets (public pages only, no login).
    try:
        site_info = site_checks.analyze_site(
            row,
            source_url=str(row.get("source_url") or ""),
            extra_links=[],
            check_social=False,
            check_cancellation=True,
            max_social_checks=4,
            max_announcement_checks=3,
            timeout=(5, 8),
        )
        cancel_hits = list(site_info.get("cancellation_hits") or [])
    except Exception as exc:  # noqa: BLE001
        main.log(f"  cancellation check failed/non-fatal: {str(exc)[:100]}")
        cancel_hits = []
    if cancel_hits:
        hit = cancel_hits[0]
        if not dry_run:
            _unpublish(
                supabase, row,
                f"cancellation signal on {hit.get('source_url')}: {str(hit.get('snippet'))[:120]}",
                status="draft", review=_draft_review(row, "possible_cancellation", "", cancellation_hit=hit),
            )
        return "flagged_canceled"

    inspection = webfetch.inspect_url(app_link, main.UA)
    if not inspection.get("ok"):
        if not dry_run:
            _unpublish(
                supabase, row, f"application link failed: {inspection.get('error')}",
                status="draft",
                review=_draft_review(
                    row, "broken_or_missing_website",
                    f"Official application page failed link check: {inspection.get('error')}",
                ),
            )
        return "dead_link"
    final_url = str(inspection.get("final_url") or app_link)
    if main.is_aggregator(final_url) or main.is_known_hub(final_url):
        if not dry_run:
            _unpublish(
                supabase, row, "application link redirects to an aggregator/hub",
                status="draft",
                review=_draft_review(
                    row, "broken_or_missing_website",
                    "Application link redirects to an aggregator/hub rather than an official page.",
                ),
            )
        return "aggregator_redirect"

    next_days = recheck_interval_days(status)
    patch: dict = {
        "last_checked_at": now.isoformat(),
        "next_recheck_at": (now + datetime.timedelta(days=next_days)).isoformat(),
        "status": "published",
        "draft_reason": "",
    }
    # Store a live review state once cancellation has been cleared/checked.
    ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    prev_review = ev.get("review") if isinstance(ev.get("review"), dict) else {}
    if not prev_review or prev_review.get("status") != "live":
        patch["evidence"] = {
            **ev,
            "review": {
                **prev_review,
                "status": "live",
                "flagged_canceled": False,
                "checked_at": now.isoformat(timespec="seconds"),
            },
        }
    if final_url and final_url != app_link and not (
        main.is_aggregator(final_url) or main.is_known_hub(final_url)
    ):
        patch["application_link"] = final_url
        patch["dedup_key"] = main.canonicalize_url(final_url)

    # Re-confirm with the vetter when:
    #   * the row is rolling (must still say applications are currently open), or
    #   * it is a legacy pre-v2 published row (created before 2026-12-27 with
    #     no verified_at / unknown deadline_status). Manual admin rows created
    #     after that date are left alone.
    legacy = (
        not row.get("verified_at")
        and str(row.get("created_at") or "") < "2026-12-27"
    )
    needs_vet = status == "rolling" or legacy
    if needs_vet:
        if vetter is None or not vetter.available():
            # Transient provider outage: keep the row live and retry tomorrow.
            patch["next_recheck_at"] = (now + datetime.timedelta(days=1)).isoformat()
            if not dry_run:
                _update(supabase, row["id"], patch)
            return "vet_ai_unavailable"
        url = str(row.get("source_url") or app_link)
        try:
            page = main.scrape(url)
        except Exception as exc:  # noqa: BLE001
            page = {"error": str(exc)}
        if page.get("error"):
            patch["next_recheck_at"] = (now + datetime.timedelta(days=1)).isoformat()
            if not dry_run:
                _update(supabase, row["id"], patch)
            return f"vet_fetch_failed:{str(page.get('error'))[:50]}"
        try:
            result = vetter.vet(url, page.get("text") or "")
        except Exception as exc:  # noqa: BLE001
            patch["next_recheck_at"] = (now + datetime.timedelta(days=1)).isoformat()
            if not dry_run:
                _update(supabase, row["id"], patch)
            return f"vet_error:{str(exc)[:50]}"
        if not result:
            patch["next_recheck_at"] = (now + datetime.timedelta(days=1)).isoformat()
            if not dry_run:
                _update(supabase, row["id"], patch)
            return "vet_no_result"
        if result.get("status") != "APPROVED":
            if not dry_run:
                _unpublish(
                    supabase, row, f"re-vet no longer approved: {str(result.get('reason'))[:100]}",
                    status="draft",
                    review=_draft_review(
                        row, "re_vet_closed",
                        f"Re-verification found the opportunity no longer open: {str(result.get('reason'))[:220]}",
                    ),
                )
            return "vet_closed"
        opp, err = main.validate_opportunity(result.get("opportunity") or {})
        if err or not opp:
            patch["next_recheck_at"] = (now + datetime.timedelta(days=1)).isoformat()
            if not dry_run:
                _update(supabase, row["id"], patch)
            return "vet_schema_error"
        opp["source_url"] = url
        opp["source_name"] = main._host_of(url)
        audit_result = quality.audit_opportunity(opp, page.get("text") or "", today=today)
        opp = audit_result["opp"]
        audit = audit_result
        if audit["gate"]["reject_stage"]:
            if not dry_run:
                _unpublish(
                    supabase, row, f"re-vet cycle gate: {audit['gate']['reject_reason']}",
                    status="draft",
                    review=_draft_review(
                        row, "re_vet_closed",
                        f"Re-verification cycle gate: {audit['gate']['reject_reason']}",
                    ),
                )
            return "vet_cycle_rejected"
        if not audit["gate"]["auto_publish_ok"] or not audit["gate"]["evidence_ok"]:
            if not dry_run:
                _unpublish(
                    supabase, row, "re-vet found insufficient verified evidence for publication",
                    status="draft",
                    review=_draft_review(
                        row, "re_vet_closed",
                        "Re-verification found insufficient verified evidence for publication.",
                    ),
                )
            return "vet_evidence_lost"
        new_status = opp.get("deadline_status") or "unknown"
        new_ev = dict(opp.get("evidence") or {})
        new_ev["review"] = {
            **prev_review,
            "status": "live",
            "flagged_canceled": False,
            "checked_at": now.isoformat(timespec="seconds"),
        }
        patch.update({
            "deadline_status": new_status,
            "deadline_date": opp.get("deadline_date"),
            "deadline": opp.get("deadline") or row.get("deadline") or "",
            "evidence": new_ev,
            "verified_at": now.isoformat(),
            "program_key": opp.get("program_key") or row.get("program_key") or "",
            "next_recheck_at": (
                now + datetime.timedelta(days=recheck_interval_days(new_status))
            ).isoformat(),
        })

    if not dry_run:
        try:
            supabase.table("opportunities").update(patch).eq("id", row["id"]).execute()
        except Exception:
            patch.pop("status", None)
            patch.pop("draft_reason", None)
            _update(supabase, row["id"], patch)
    return "refreshed"


def purge_aggregator_rows(supabase, *, dry_run: bool = False) -> int:
    """Immediately archive every published row whose application_link points to
    an aggregator/third-party directory or hub (without waiting for next_recheck_at)."""
    checked = 0
    archived = 0
    offset = 0
    page_size = 500
    while True:
        res = (
            supabase.table("opportunities")
            .select("id,title,application_link,source_url,evidence")
            .eq("published", True)
            .range(offset, offset + page_size - 1)
            .execute()
        )
        batch = res.data or []
        if not batch:
            break
        for row in batch:
            checked += 1
            app_link = str(row.get("application_link") or "").strip()
            if app_link and (main.is_aggregator(app_link) or main.is_known_hub(app_link)):
                archived += 1
                main.log(f"  PURGE aggregator link: {str(row.get('title'))[:70]} :: {app_link[:90]}")
                if not dry_run:
                    _unpublish(
                        supabase,
                        row,
                        "application_link points to third-party aggregator",
                        status="archived",
                        review={
                            **_draft_review(
                                row,
                                "broken_or_missing_website",
                                "Application link pointed to a third-party aggregator rather than an official page.",
                            ),
                            "status": "archived",
                        },
                    )
        if len(batch) < page_size:
            break
        offset += page_size
    main.log("PURGE_AGGREGATORS_STATUS " + json.dumps({
        "checked": checked, "archived": archived, "dry_run": bool(dry_run),
    }))
    return archived


def main_entry(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-verify published Eureka opportunities")
    parser.add_argument("--limit", type=int, default=80)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--purge-aggregators", action="store_true")
    args = parser.parse_args(argv)

    main.log("Eureka recheck: link health, expiry and rolling-cycle re-verification")
    supabase = main.get_supabase()
    if args.purge_aggregators:
        purge_aggregator_rows(supabase, dry_run=bool(args.dry_run))
        return 0
    today = main.today_utc()
    now = datetime.datetime.now(datetime.timezone.utc)

    try:
        res = (
            supabase.table("opportunities")
            .select(
                "id,title,organizer,application_link,source_url,deadline,deadline_date,"
                "deadline_status,cycle_label,program_key,eligibility,evidence,verified_at,"
                "created_at,published,next_recheck_at"
            )
            .eq("published", True)
            .or_(f"next_recheck_at.is.null,next_recheck_at.lte.{now.isoformat()}")
            .order("next_recheck_at", desc=False)
            .limit(args.limit)
            .execute()
        )
        rows = res.data or []
    except Exception as exc:  # noqa: BLE001
        main.log(f"Could not read opportunities (is the v2 migration applied?): {str(exc)[:160]}")
        return 1

    # Only rows actually due (null next_recheck_at counts as due). We over-fetch
    # with ordering because PostgREST OR filters are awkward, then filter here.
    due = []
    for row in rows:
        due_at = row.get("next_recheck_at")
        if due_at:
            try:
                dt = datetime.datetime.fromisoformat(str(due_at).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=datetime.timezone.utc)
                if dt > now:
                    continue
            except ValueError:
                pass
        due.append(row)
    main.log(f"Due for recheck: {len(due)} of {len(rows)} fetched")

    need_ai = any(
        str(r.get("deadline_status") or "").lower() == "rolling"
        or (not r.get("verified_at") and str(r.get("created_at") or "") < "2026-12-27")
        for r in due
    )
    vetter = None
    if need_ai and (main.GEMINI_API_KEY or main.GROQ_API_KEY):
        vetter = main.Vetter(main.GEMINI_API_KEY, main.GROQ_API_KEY, main.GEMINI_MODEL, main.load_skill())
        vetter.probe()
    elif need_ai:
        main.log("No AI key configured; rolling rows get link checks only and retry tomorrow")

    counts: dict[str, int] = {}
    for row in due:
        main.log(f"Recheck [{row.get('deadline_status') or '?'}] {str(row.get('title'))[:80]}")
        try:
            outcome = recheck_row(supabase, vetter, row, today, now, dry_run=args.dry_run)
        except Exception as exc:  # noqa: BLE001
            outcome = f"error:{str(exc)[:60]}"
        counts[outcome] = counts.get(outcome, 0) + 1

    summary = {
        "checked": len(due),
        "outcomes": counts,
        "dry_run": bool(args.dry_run),
        "unpublished": sum(v for k, v in counts.items() if k in {
            "expired", "no_link", "dead_link", "aggregator_redirect",
            "vet_closed", "vet_cycle_rejected", "vet_evidence_lost",
        }),
    }
    main.log("RECHECK_STATUS " + json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
