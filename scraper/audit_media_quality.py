"""Audit and repair live opportunity pictures and organiser logos.

Picture policy:
  * every public card picture must be a real photograph of people or
    infrastructure (official page photo preferred, otherwise HD free stock);
  * flyers, posters, share-cards, logos and other graphics are replaced;
  * the organiser logo must be the organiser's own logo (not a sponsor/partner).

Usage:
    python scraper/audit_media_quality.py --dry-run --limit 5
    python scraper/audit_media_quality.py --limit 20
    python scraper/audit_media_quality.py --concurrency 4
    python scraper/audit_media_quality.py --ids id1,id2 --pictures-only
    python scraper/audit_media_quality.py --published-only --logos-only

Rows with admin-uploaded pictures/logos or removed pictures are preserved.
The script is safe to re-run; results are cached by image hash so repeated
runs do not repeat Gemini vision calls.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import threading
import urllib.parse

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

VALID_PICTURE_SOURCES = ("og_image", "json_ld", "content_img", "stock", "monogram")
_LOGO_AUDIT_CACHE: dict[tuple[str, str, str], dict] = {}
_LOGO_AUDIT_LOCK = threading.Lock()


def existing_logo_url(row: dict) -> str:
    col = str(row.get("organizer_logo_url") or "").strip()
    if col:
        return col
    return str(backfill_media.bridge_detail(row).get("organizerLogoUrl") or "").strip()


def existing_logo_source(row: dict) -> str:
    col = str(row.get("logo_source") or "").strip().lower()
    if col:
        return col
    return str(backfill_media.bridge_detail(row).get("logoSource") or "").strip().lower()


def _download_raster(url: str):
    if not url or not str(url).startswith(("http://", "https://")):
        return None
    fetched = media.fetch_image(url, timeout=(6, 12))
    if not fetched or fetched.get("kind") != "raster":
        return None
    return media.decode_raster(fetched["data"])


def audit_picture(row: dict, classifier, *, replace_stock: bool = False,
                  force_pictures: bool = False) -> dict:
    """Return {ok, reason, kind, protected} for the current card picture."""
    status = backfill_media.existing_image_status(row)
    source = backfill_media.existing_image_source(row)
    url = backfill_media.existing_image_url(row)
    if status == "removed":
        return {"ok": True, "protected": "removed"}
    if source == "admin_upload":
        return {"ok": True, "protected": "admin_upload"}
    if force_pictures:
        return {"ok": False, "reason": "forced_reprocess"}
    if not url:
        return {"ok": False, "reason": "missing"}
    if source == "stock" and replace_stock:
        return {"ok": False, "reason": "legacy_stock_replaced"}
    if source == "monogram":
        # Clean deterministic Eureka fallback is always an acceptable state.
        return {"ok": True, "protected": "monogram_fallback"}
    if source == "logo_card":
        return {"ok": False, "reason": f"non_photo_source:{source}"}
    img = _download_raster(url)
    if img is None:
        return {"ok": False, "reason": "current_image_unreadable"}
    title = str(row.get("title") or "")
    organizer = str(row.get("organizer") or "")
    category = str(row.get("category") or "")
    context = media.MediaResolver._row_context(
        row, title=title, organizer=organizer, category=category,
    )
    try:
        try:
            verdict = classifier(
                img,
                url=url if url.startswith(("http://", "https://")) else "",
                alt=backfill_media.existing_image_original_url(row),
                title=title,
                organizer=organizer,
                category=category,
                location=context.get("location") or "",
                summary=context.get("summary") or "",
                context_kind="stock" if source == "stock" else "official_announcement",
            )
        except TypeError:
            verdict = classifier(
                img,
                url=url if url.startswith(("http://", "https://")) else "",
                alt=backfill_media.existing_image_original_url(row),
                title=title,
                organizer=organizer,
            )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": f"classifier_error:{str(exc)[:80]}"}
    if isinstance(verdict, dict) and verdict.get("accepted"):
        return {"ok": True, "kind": verdict.get("kind") or "",
                "reason": verdict.get("reason") or ""}
    return {
        "ok": False,
        "kind": (verdict or {}).get("kind") if isinstance(verdict, dict) else "",
        "reason": str((verdict or {}).get("reason") if isinstance(verdict, dict) else "rejected")[:140],
    }


def audit_logo(row: dict, validator) -> dict:
    """Return {ok, reason, source, protected} for the current organiser logo."""
    source = existing_logo_source(row)
    url = existing_logo_url(row)
    if source == "admin_upload":
        return {"ok": True, "protected": "admin_upload"}
    if not url:
        return {"ok": False, "reason": "missing"}
    if url.startswith("data:"):
        return {"ok": True, "reason": "inline_data"}
    if not url.startswith(("http://", "https://")):
        return {"ok": True, "reason": "local_or_relative"}
    if source == "svg_logo" or url.lower().split("?")[0].endswith(".svg"):
        return {"ok": True, "reason": "vector_svg"}
    official_host, _, _ = media.MediaResolver._official_context(row)
    organizer = str(row.get("organizer") or "").strip() or official_host
    cache_key = (url, organizer.lower(), official_host.lower())
    with _LOGO_AUDIT_LOCK:
        cached = _LOGO_AUDIT_CACHE.get(cache_key)
    if cached:
        return dict(cached)
    fetched = media.fetch_image(url, timeout=(6, 12))
    if not fetched:
        result = {"ok": False, "reason": "logo_unreadable"}
    else:
        processed = media.process_logo_bytes(fetched)
        if not processed:
            result = {"ok": False, "reason": "logo_invalid_or_too_small"}
        elif processed.get("kind") == "svg":
            result = {"ok": True, "reason": "vector_svg"}
        else:
            try:
                verdict = validator(processed, organizer=organizer, domain=official_host)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": True, "reason": f"validator_error:{str(exc)[:80]}"}
            else:
                if isinstance(verdict, dict) and verdict.get("match") is False:
                    result = {"ok": False, "reason": str(verdict.get("reason") or "wrong_logo")[:140],
                              "source": source}
                else:
                    result = {"ok": True, "reason": (verdict or {}).get("reason", "unverified")
                              if isinstance(verdict, dict) else "unverified"}
    with _LOGO_AUDIT_LOCK:
        _LOGO_AUDIT_CACHE[cache_key] = dict(result)
    return result


def _patch_row(client, row_id: str, row: dict, fields: dict) -> str:
    """Persist fields using columns when available, else evidence.detail bridge."""
    ext_patch, ev_patch = backfill_media.build_patch(row, fields)
    try:
        client.patch_row(row_id, ext_patch)
        return "updated_columns"
    except Exception as exc:  # noqa: BLE001
        if not backfill_media._schema_error(str(exc)):
            raise
        client.patch_row(row_id, ev_patch)
        return "updated_evidence_fallback"


def process_one(row: dict, row_lookup: dict, resolver: media.MediaResolver,
                client, *, dry_run: bool, audit_pictures: bool,
                audit_logos: bool, classifier, validator,
                replace_stock: bool = False, force_pictures: bool = False) -> dict:
    rid = str(row.get("id") or "")
    out = {
        "id": rid, "title": str(row.get("title") or "")[:90],
        "status": "skipped", "tier": "", "image_source": "", "logo_source": "",
        "picture_audit": {}, "logo_audit": {}, "error": "",
    }
    try:
        pic = (
            audit_picture(row, classifier, replace_stock=replace_stock,
                          force_pictures=force_pictures)
            if audit_pictures else {"ok": True, "skipped": True}
        )
        out["picture_audit"] = pic
        needs_pic = not pic.get("ok")
        if needs_pic and audit_pictures:
            # The full resolver also repairs the logo (using the validated logo
            # pipeline); skip a separate logo audit call for this row.
            logo = {"ok": True, "skipped_for_picture_fix": True}
            needs_logo = False
        else:
            logo = audit_logo(row, validator) if audit_logos else {"ok": True, "skipped": True}
            needs_logo = not logo.get("ok")
        out["logo_audit"] = logo
        if not needs_pic and not needs_logo:
            out["status"] = "ok"
            return out
        if needs_pic:
            resolution = resolver.resolve(row, keep_existing_logo=True)
            fields = dict(resolution.fields or {})
            report = dict(resolution.report or {})
            out["tier"] = str(report.get("tier") or fields.get("image_source") or "")
            out["image_source"] = str(fields.get("image_source") or "")
            out["logo_source"] = str(fields.get("logo_source") or "")
            if (fields.get("image_source") not in VALID_PICTURE_SOURCES
                    or fields.get("image_status") not in ("ready", "fallback")):
                out["status"] = "no_picture_found"
                out["error"] = str(report.get("notes") or "")[:200]
                # Still repair the logo if the wrong/missing logo was resolved.
                if needs_logo and fields.get("organizer_logo_url"):
                    if dry_run:
                        out["status"] = "would_update_logo"
                    else:
                        out["status"] = _patch_row(
                            client, rid, row_lookup[rid],
                            {"organizer_logo_url": fields["organizer_logo_url"],
                             "logo_source": fields.get("logo_source", "")},
                        )
                return out
            if dry_run:
                out["status"] = "would_update"
            else:
                out["status"] = _patch_row(client, rid, row_lookup[rid], fields)
            return out
        # Picture is fine (or protected); repair only the logo.
        resolution = resolver.resolve_logo_only(row)
        fields = dict(resolution.fields or {})
        out["logo_source"] = str(fields.get("logo_source") or "")
        if not fields.get("organizer_logo_url"):
            out["status"] = "no_logo_found"
            out["error"] = str((resolution.report or {}).get("notes") or "")[:200]
            return out
        if dry_run:
            out["status"] = "would_update_logo"
        else:
            out["status"] = _patch_row(client, rid, row_lookup[rid], fields)
        return out
    except Exception as exc:  # noqa: BLE001
        out["status"] = "failed"
        out["error"] = str(exc)[:240]
        return out


class AuditClient(backfill_media.SupabaseRest):
    """SupabaseRest + row lookup for partial (logo-only) patches."""

    def __init__(self, url: str, key: str, rows: list[dict]):
        super().__init__(url, key)
        self._rows_by_id = {str(r.get("id")): r for r in rows}


def _parse_ids(value: str | None) -> set[str]:
    return {p.strip() for p in str(value or "").split(",") if p.strip()}


def main_entry(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Audit and repair opportunity pictures + organiser logos")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--ids", default="")
    p.add_argument("--published-only", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--concurrency", type=int, default=8)
    p.add_argument("--pictures-only", action="store_true")
    p.add_argument("--logos-only", action="store_true")
    p.add_argument("--skip-pictures", action="store_true")
    p.add_argument("--skip-logos", action="store_true")
    p.add_argument("--missing-logos-only", action="store_true",
                   help="Only resolve logos currently missing (implies --logos-only)")
    p.add_argument("--replace-stock", action="store_true",
                   help="Replace every existing stock picture with freshly sourced, relevance-checked media")
    p.add_argument("--force-pictures", action="store_true",
                   help="Re-resolve all selected non-protected pictures (useful with --ids for targeted QA fixes)")
    p.add_argument("--shard", default="", help="Process one shard, e.g. 0/3 (index modulo)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key:
        print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")
        return 1
    client = AuditClient(supabase_url, service_key, [])
    try:
        all_rows = client.fetch_rows(published_only=bool(args.published_only))
    except Exception as exc:  # noqa: BLE001
        print(f"Could not load opportunities: {str(exc)[:240]}")
        return 1
    client._rows_by_id = {str(r.get("id")): r for r in all_rows}
    id_set = _parse_ids(args.ids)
    rows = [r for r in all_rows if str(r.get("id")) in id_set] if id_set else list(all_rows)
    shard = str(args.shard or "").strip()
    if shard:
        try:
            part_s, total_s = shard.split("/", 1)
            part, total = int(part_s), max(1, int(total_s))
            rows = rows[part::total]
        except Exception:  # noqa: BLE001
            print("ERROR: --shard must look like 0/3")
            return 2
    if args.limit is not None:
        rows = rows[: max(0, int(args.limit))]

    if args.missing_logos_only:
        rows = [r for r in rows if not existing_logo_url(r)]
        audit_pictures = False
        audit_logos = True
    else:
        audit_pictures = not (args.logos_only or args.skip_pictures)
        audit_logos = not (args.pictures_only or args.skip_logos)

    resolver = media.build_resolver_from_env(dry_run=bool(args.dry_run))
    try:
        resolver.seed_seen_heroes(all_rows)
    except Exception:  # noqa: BLE001
        pass
    try:
        media.seed_used_stock([
            backfill_media.existing_image_original_url(r) for r in all_rows
            if backfill_media.existing_image_source(r) == "stock"
            and backfill_media.existing_image_original_url(r)
        ])
    except Exception:  # noqa: BLE001
        pass

    classifier = resolver.content_classifier
    validator = resolver.logo_validator
    if not args.json:
        print(
            f"Loaded {len(all_rows)} row(s); auditing {len(rows)} "
            f"(pictures={audit_pictures}, logos={audit_logos}, "
            f"dry_run={bool(args.dry_run)}, concurrency={max(1, int(args.concurrency or 4))})",
            flush=True,
        )

    summary = {
        "scanned": len(rows), "ok": 0, "updated": 0, "would_update": 0,
        "skipped": 0, "failed": 0, "no_picture_found": 0, "no_logo_found": 0,
        "tiers": {}, "statuses": {},
    }
    lock = threading.Lock()
    workers = max(1, int(args.concurrency or 4))

    def _run(row):
        return process_one(
            row, client._rows_by_id, resolver, client,
            dry_run=bool(args.dry_run), audit_pictures=audit_pictures,
            audit_logos=audit_logos, classifier=classifier, validator=validator,
            replace_stock=bool(args.replace_stock),
            force_pictures=bool(args.force_pictures),
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run, row): row for row in rows}
        for idx, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            row = futures[fut]
            try:
                res = fut.result()
            except Exception as exc:  # noqa: BLE001
                res = {"id": row.get("id"), "title": row.get("title"), "status": "failed", "error": str(exc)[:240]}
            with lock:
                status = res.get("status") or "skipped"
                summary["statuses"][status] = summary["statuses"].get(status, 0) + 1
                if status == "ok":
                    summary["ok"] += 1
                elif status.startswith("updated"):
                    summary["updated"] += 1
                elif status.startswith("would_update"):
                    summary["would_update"] += 1
                elif status == "failed":
                    summary["failed"] += 1
                elif status == "no_picture_found":
                    summary["no_picture_found"] += 1
                elif status == "no_logo_found":
                    summary["no_logo_found"] += 1
                else:
                    summary["skipped"] += 1
                tier = res.get("tier") or ""
                if tier and status != "ok":
                    summary["tiers"][tier] = summary["tiers"].get(tier, 0) + 1
            if not args.json:
                pa = res.get("picture_audit") or {}
                la = res.get("logo_audit") or {}
                bits = [f"{status}"]
                if res.get("tier"):
                    bits.append(f"tier={res['tier']}")
                if pa and not pa.get("ok", True):
                    bits.append(f"pic_fix={pa.get('reason')}")
                if la and not la.get("ok", True):
                    bits.append(f"logo_fix={str(la.get('reason'))[:60]}")
                if res.get("error"):
                    bits.append(f"err={str(res['error'])[:120]}")
                print(
                    f"[{idx}/{len(rows)}] {res.get('id','')[:8]} {str(res.get('title') or '')[:48]} :: " + " | ".join(bits),
                    flush=True,
                )
    print(json.dumps(summary, sort_keys=True))
    return 1 if summary.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
