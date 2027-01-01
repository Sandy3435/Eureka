"""Audit and reprocess existing opportunities with the upgraded rules.

Two jobs in one script:

1. Accessibility/funding audit: flag institution-restricted opportunities and
   Scholarships with only modest partial funding, saving the screening result
   inside ``evidence`` and (with --apply) unpublishing violating rows without
   deleting them or touching saved items/sprints.
2. Deep detail reprocessing: follow the official page, FAQ/programme pages and
   application form, run the deep extraction pass and update the complete
   detail record (about / benefits / activities / key dates / notes / email)
   plus eligibility and funding screening fields.

Usage:
    python scraper/backfill_quality.py --dry-run --local-only
    python scraper/backfill_quality.py --dry-run --limit 20
    python scraper/backfill_quality.py --apply --published-only --audit-only
    python scraper/backfill_quality.py --apply --published-only --details --limit 50
    python scraper/backfill_quality.py --apply --ids id1,id2 --force-details
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import json
import os
import re
import sys
import urllib.parse
from typing import Any

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)

from dotenv import load_dotenv

load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)
load_dotenv()

import ai_vetter  # noqa: E402
import backfill_detail as bd  # noqa: E402
import deep_extract  # noqa: E402
import enrichment  # noqa: E402
import quality  # noqa: E402
import webfetch  # noqa: E402

try:
    from http_client import AsyncFetcher
except Exception:  # pragma: no cover
    AsyncFetcher = None


def fetch_rows(
    client: bd.SupabaseRest,
    *,
    ids: list[str] | None = None,
    published_only: bool = False,
    limit: int | None = None,
) -> list[dict]:
    rows: list[dict] = []
    offset = 0
    page_size = 200
    while True:
        if limit is not None and len(rows) >= limit:
            break
        want = page_size if limit is None else min(page_size, max(1, limit - len(rows)))
        params = ["select=*", "order=created_at.asc"]
        if published_only:
            params.append("published=eq.true")
        if ids:
            quoted = ",".join(urllib.parse.quote(str(i), safe="") for i in ids)
            params.append(f"id=in.({quoted})")
        params.append(f"limit={want}")
        params.append(f"offset={offset}")
        chunk = client.request("GET", "/rest/v1/opportunities?" + "&".join(params))
        if not isinstance(chunk, list) or not chunk:
            break
        rows.extend(chunk)
        if len(chunk) < want:
            break
        offset += len(chunk)
    if limit is not None:
        rows = rows[:limit]
    return rows


def _fetch_sync(url: str) -> dict:
    """Fetch one official/source page with SSRF guard and extract text+links."""
    empty = {"url": url, "title": "", "text": "", "links": [], "image": "", "image_alt": "", "logo": ""}
    if not url or not str(url).startswith(("http://", "https://")):
        return empty
    if not webfetch.is_safe_public_url(url):
        return empty
    try:
        try:
            webfetch.polite_wait(url)
        except Exception:  # noqa: BLE001
            pass
        r, final_url = webfetch._get(
            url,
            {
                "User-Agent": webfetch.DEFAULT_UA,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            (6, 12),
            5,
        )
        if r.status_code != 200:
            return empty
        ctype = (r.headers.get("content-type") or "").lower()
        if ctype and "html" not in ctype and "text" not in ctype:
            return empty
        buf = bytearray()
        for chunk in r.iter_content(65536):
            if not chunk:
                continue
            buf.extend(chunk)
            if len(buf) >= 2_000_000:
                break
        if not buf:
            return empty
        extracted = webfetch.extract_from_html(bytes(buf[:2_000_000]), final_url or url)
        return {
            "url": final_url or url,
            "title": extracted.get("title") or "",
            "text": (extracted.get("text") or "")[:40_000],
            "links": [str(u) for u in (extracted.get("links") or []) if isinstance(u, str)],
            "image": extracted.get("image") or "",
            "image_alt": extracted.get("image_alt") or "",
            "logo": extracted.get("logo") or "",
        }
    except Exception:  # noqa: BLE001
        return empty
    finally:
        try:
            r.close()  # type: ignore[possibly-undefined]
        except Exception:  # noqa: BLE001
            pass


def fetch_row_context(row: dict, *, deep: bool = True, max_pages: int | None = None) -> dict:
    """Fetch the official application/programme page plus FAQ/apply sub-pages."""
    import url_utils

    app_url = str(row.get("application_link") or "").strip()
    source_url = str(row.get("source_url") or "").strip()
    if app_url and url_utils.is_aggregator(app_url):
        app_url = ""
    if source_url and url_utils.is_aggregator(source_url):
        source_url = ""
    base_url = app_url or source_url
    if not base_url:
        return {"combined_text": "", "sources": [], "emails": [], "base": {}}
    base = _fetch_sync(base_url)
    source_page = _fetch_sync(source_url) if source_url and source_url != base_url else None
    base_text = base.get("text") or ""
    if not base_text and source_page:
        base_text = source_page.get("text") or ""
    if not deep or not base_text:
        combined = base_text
        if source_page and source_page.get("text") and source_page.get("text") != base_text:
            combined = (
                base_text
                + deep_extract.source_header(source_url, source_page.get("title", ""))
                + source_page["text"][:12000]
            )
        emails = deep_extract.extract_emails(
            base_text, (source_page or {}).get("text", ""), combined
        )
        return {
            "combined_text": combined,
            "sources": (
                [{"url": base.get("url") or base_url, "title": base.get("title") or ""}] if base_text else []
            ),
            "emails": emails,
            "base": base,
        }
    links = list(base.get("links") or [])
    if source_page:
        links = list(dict.fromkeys(links + list(source_page.get("links") or [])))

    async def _run():
        if AsyncFetcher is None:
            return {"sources": [], "combined_text": base_text, "emails": []}
        fetcher = AsyncFetcher(max_per_host=2, min_delay=0.25, jitter=0.25)
        return await deep_extract.collect_official_context(
            fetcher,
            base_url=base.get("url") or base_url,
            base_text=base_text,
            links=links,
            link_pairs=[],
            app_url=app_url or base.get("url") or base_url,
            max_pages=max_pages if max_pages is not None else deep_extract.MAX_DEEP_PAGES,
        )

    try:
        ctx = asyncio.run(_run())
    except Exception:  # noqa: BLE001
        ctx = {"sources": [], "combined_text": base_text, "emails": []}
    combined = str(ctx.get("combined_text") or base_text)
    emails = list(ctx.get("emails") or [])
    if source_page and source_page.get("text"):
        # Keep the original listing as supplementary context only when the
        # official page lacked details; mark it clearly as non-authoritative.
        if len(combined) < 2500:
            combined += (
                deep_extract.source_header(source_url, "LISTING SOURCE (non-authoritative) " + (source_page.get("title") or ""))
                + source_page["text"][:8000]
            )
        emails = list(dict.fromkeys(emails + deep_extract.extract_emails(source_page["text"])))
    return {
        "combined_text": combined,
        "sources": ctx.get("sources") or [],
        "emails": emails,
        "base": base,
    }


def _detail_shallow(row: dict) -> bool:
    about_words = len(str(row.get("about") or "").split())
    benefits = row.get("benefits") if isinstance(row.get("benefits"), list) else []
    activities = row.get("activities") if isinstance(row.get("activities"), list) else []
    dates = row.get("key_dates") if isinstance(row.get("key_dates"), list) else []
    notes = row.get("notes") if isinstance(row.get("notes"), list) else []
    if about_words < 45:
        return True
    if len(benefits) < 2 or len(activities) < 1 or len(dates) < 1 or len(notes) < 1:
        return True
    if any(len(str(i)) < 35 for i in benefits[:3]):
        return True
    return False


def audit_row(row: dict, text: str = "", sources: list[dict] | None = None) -> dict:
    screen = quality.screen_eligibility(row, text, sources=[s.get("text") or "" for s in (sources or [])])
    fund = quality.assess_funding(row, text)
    return {"eligibility_screen": screen, "funding_assessment": fund}


def _merge_screening_evidence(row: dict, screening: dict, sources: list[dict] | None = None) -> dict:
    ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    ev["eligibility_screen"] = screening["eligibility_screen"]
    ev["funding_assessment"] = screening["funding_assessment"]
    if sources:
        ev["sources"] = [
            {"url": s.get("url", ""), "title": s.get("title", "")}
            for s in sources if isinstance(s, dict) and s.get("url")
        ]
    return ev


def _merge_eligibility_fields(row: dict, screening: dict) -> dict:
    elig = dict(row.get("eligibility") or {}) if isinstance(row.get("eligibility"), dict) else {}
    es = screening["eligibility_screen"]
    elig["institutionalRestrictions"] = es.get("institutional_restrictions") or []
    if es.get("international_accepted") is not None:
        elig["internationalAccepted"] = es["international_accepted"]
    if es.get("experience_requirements"):
        elig["experienceRequirements"] = es["experience_requirements"]
    elig["accessibility"] = es.get("decision") or ""
    return elig


def _write_row(client: bd.SupabaseRest, row: dict, payload: dict, *, dry_run: bool) -> None:
    if dry_run:
        return
    try:
        client.patch_row(str(row["id"]), payload)
    except Exception as exc:  # noqa: BLE001
        if not bd._schema_error(str(exc)):
            raise
        fallback = {k: v for k, v in payload.items() if k in ("evidence", "eligibility", "published")}
        client.patch_row(str(row["id"]), fallback)


def _parse_ids(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [p.strip() for p in str(value).split(",") if p.strip()] or None


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true", help="write changes to Supabase")
    parser.add_argument("--ids", type=str, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--published-only", action="store_true")
    parser.add_argument("--local-only", action="store_true", help="audit stored row fields only (no network)")
    parser.add_argument("--deep", action="store_true", default=True, help=argparse.SUPPRESS)
    parser.add_argument("--no-deep", action="store_true", help="only fetch the main official/application page")
    parser.add_argument("--audit-only", action="store_true", help="only run eligibility/funding screening")
    parser.add_argument("--details", action="store_true", help="run deep AI detail extraction")
    parser.add_argument("--force-details", action="store_true", help="re-extract even when detail exists")
    parser.add_argument("--no-ai", action="store_true")
    parser.add_argument("--only-violations", action="store_true", help="skip rows that pass screening")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--max-pages", type=int, default=None)
    args = parser.parse_args(argv)
    dry_run = bool(args.dry_run) or not bool(args.apply)

    url = os.getenv("SUPABASE_URL") or os.getenv("VITE_SUPABASE_URL") or ""
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY") or ""
    if not url or not key:
        print("Missing SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY", file=sys.stderr)
        return 2
    client = bd.SupabaseRest(url, key)
    ids = _parse_ids(args.ids)
    rows = fetch_rows(client, ids=ids, published_only=args.published_only, limit=args.limit)
    if args.details and not args.force_details and not args.audit_only:
        # Resume-friendly: skip rows that already have rich detail content and a
        # stored screening decision when a previous deep run completed them.
        def _already_done(r: dict) -> bool:
            ev = r.get("evidence") if isinstance(r.get("evidence"), dict) else {}
            return (not _detail_shallow(r)) and isinstance(ev.get("eligibility_screen"), dict)
        before = len(rows)
        rows = [r for r in rows if not _already_done(r)]
        if len(rows) != before:
            print(f"Skipping {before - len(rows)} already-completed row(s)", flush=True)
    print(f"Loaded {len(rows)} opportunities (dry_run={dry_run})", flush=True)

    vetter = None
    if args.details and not args.no_ai:
        vetter = ai_vetter.Vetter(
            os.getenv("GEMINI_API_KEY", ""),
            os.getenv("GROQ_API_KEY", ""),
            os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        )
        print("Probing AI provider...", flush=True)
        try:
            vetter.probe()
        except Exception as exc:  # noqa: BLE001
            print(f"AI probe failed: {str(exc)[:120]}", flush=True)

    summary: dict[str, Any] = {
        "scanned": len(rows),
        "dry_run": dry_run,
        "network_fetched": 0,
        "eligible_excluded": 0,
        "funding_excluded": 0,
        "unclear": 0,
        "unpublished": 0,
        "would_unpublish": 0,
        "details_updated": 0,
        "would_update_details": 0,
        "failed": 0,
        "violations": [],
        "unclear_ids": [],
    }

    # Phase 1: fetch official context concurrently (skipped in local-only mode).
    contexts: dict[str, dict] = {}
    if not args.local_only:
        deep = not args.no_deep
        max_pages = args.max_pages if args.max_pages is not None else (0 if not deep else deep_extract.MAX_DEEP_PAGES)

        def _work(row: dict):
            try:
                if deep and max_pages > 0:
                    return fetch_row_context(row, deep=True, max_pages=max_pages)
                return fetch_row_context(row, deep=False)
            except Exception:  # noqa: BLE001
                return {"combined_text": "", "sources": [], "emails": [], "base": {}}

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futs = {pool.submit(_work, row): str(row.get("id")) for row in rows}
            done = 0
            for fut in concurrent.futures.as_completed(futs):
                rid = futs[fut]
                try:
                    ctx = fut.result()
                except Exception:  # noqa: BLE001
                    ctx = {"combined_text": "", "sources": [], "emails": [], "base": {}}
                contexts[rid] = ctx
                done += 1
                if done % 25 == 0 or done == len(rows):
                    print(f"  fetched {done}/{len(rows)} official contexts", flush=True)

    # Phase 2: audit + optional deep detail extraction. When AI is enabled it
    # runs BEFORE any unpublish decision so the funding/eligibility classifier
    # (which reads the full official text) can correct heuristic false positives.
    for idx, row in enumerate(rows, start=1):
        rid = str(row.get("id") or "")
        ctx = contexts.get(rid) or {"combined_text": "", "sources": [], "emails": [], "base": {}}
        combined_text = str(ctx.get("combined_text") or "")
        sources = ctx.get("sources") or []
        if combined_text:
            summary["network_fetched"] += 1
        try:
            working = row
            derived_detail: dict | None = None
            initial_screening = audit_row(row, combined_text, sources)
            es0 = initial_screening["eligibility_screen"]
            fa0 = initial_screening["funding_assessment"]
            want_ai = (
                args.details
                and not args.audit_only
                and vetter is not None
                and bool(combined_text)
                and (
                    args.force_details
                    or _detail_shallow(row)
                    or es0["decision"] == "excluded"
                    or fa0["decision"] == "excluded"
                )
            )
            if want_ai:
                ai_fields = deep_extract.extract_with_ai(
                    vetter,
                    deep_extract.merge_ai_detail(row, {}, sources=sources),
                    combined_text,
                    sources,
                )
                if ai_fields:
                    working = deep_extract.merge_ai_detail(row, ai_fields, sources=sources)
                    derived_detail = enrichment.sanitize_detail_fields(working)
                    # Add contact email sentence if email found on form/pages.
                    email_val = derived_detail.get("contact_email") or (
                        ctx.get("emails")[0] if ctx.get("emails") else ""
                    ) or enrichment.extract_first_email(combined_text)
                    if email_val and not derived_detail.get("contact_email"):
                        derived_detail["contact_email"] = email_val
                    if derived_detail.get("contact_email") and not any(
                        str(derived_detail["contact_email"]).lower() in n.lower()
                        for n in (derived_detail.get("notes") or [])
                    ):
                        notes = list(derived_detail.get("notes") or [])
                        notes.append(
                            f"For questions about the application process, contact the organising team at {derived_detail['contact_email']}."
                        )
                        derived_detail["notes"] = enrichment._clean_list(
                            notes, max_items=enrichment.MAX_NOTES
                        )

            screening = audit_row(working, combined_text, sources)
            es = screening["eligibility_screen"]
            fa = screening["funding_assessment"]
            excluded_elig = es["decision"] == "excluded"
            excluded_fund = fa["decision"] == "excluded"

            if excluded_elig or excluded_fund:
                summary["eligible_excluded" if excluded_elig else "funding_excluded"] += 1
                summary["violations"].append({
                    "id": rid,
                    "title": row.get("title") or "",
                    "category": row.get("category") or "",
                    "published": bool(row.get("published")),
                    "eligibility": "excluded" if excluded_elig else es["decision"],
                    "funding": "excluded" if excluded_fund else fa["decision"],
                    "reason": es["reason"] if excluded_elig else fa["reason"],
                })
                payload: dict[str, Any] = {}
                if row.get("published"):
                    if dry_run:
                        summary["would_unpublish"] += 1
                    else:
                        payload["published"] = False
                        summary["unpublished"] += 1
                if not args.only_violations:
                    payload["evidence"] = _merge_screening_evidence(
                        {**working, "published": False if not dry_run else working.get("published")},
                        screening, sources,
                    )
                    payload["eligibility"] = _merge_eligibility_fields(working, screening)
                    _write_row(client, row, payload, dry_run=dry_run)
                elif payload:
                    payload["evidence"] = _merge_screening_evidence(working, screening, sources)
                    payload["eligibility"] = _merge_eligibility_fields(working, screening)
                    _write_row(client, row, payload, dry_run=dry_run)
                if idx % 25 == 0 or idx == len(rows):
                    print(
                        f"  audited {idx}/{len(rows)} "
                        f"excl={summary['eligible_excluded'] + summary['funding_excluded']} "
                        f"unclear={summary['unclear']} "
                        f"unpub={summary['unpublished'] + summary['would_unpublish']} "
                        f"details={summary['details_updated'] + summary['would_update_details']}",
                        flush=True,
                    )
                continue

            if es["decision"] == "unclear" or fa["decision"] == "unclear":
                summary["unclear"] += 1
                summary["unclear_ids"].append(rid)

            if derived_detail is not None:
                derived = enrichment.sanitize_detail_fields(working)
                evidence = _merge_screening_evidence(derived, screening, sources)
                detail_payload = {
                    k: derived.get(k)
                    for k in (
                        "about", "benefits", "activities", "key_dates", "notes", "contact_email",
                    )
                }
                detail_payload["eligibility"] = _merge_eligibility_fields(derived, screening)
                detail_payload["evidence"] = evidence
                _write_row(client, row, detail_payload, dry_run=dry_run)
                if dry_run:
                    summary["would_update_details"] += 1
                else:
                    summary["details_updated"] += 1
            elif not args.only_violations:
                # Persist screening/sources even without detail extraction.
                payload = {
                    "evidence": _merge_screening_evidence(working, screening, sources),
                    "eligibility": _merge_eligibility_fields(working, screening),
                }
                _write_row(client, row, payload, dry_run=dry_run)
        except Exception as exc:  # noqa: BLE001
            summary["failed"] += 1
            print(f"  [{idx}/{len(rows)}] {rid[:8]} FAILED: {str(exc)[:180]}", flush=True)
            continue
        if idx % 25 == 0 or idx == len(rows):
            print(
                f"  audited {idx}/{len(rows)} "
                f"excl={summary['eligible_excluded'] + summary['funding_excluded']} "
                f"unclear={summary['unclear']} "
                f"unpub={summary['unpublished'] + summary['would_unpublish']} "
                f"details={summary['details_updated'] + summary['would_update_details']}",
                flush=True,
            )

    # Compact output for logs/reports.
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
