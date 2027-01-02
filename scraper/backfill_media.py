"""Backfill official opportunity imagery (hero / logo card / monogram).

Usage:
    python scraper/backfill_media.py --dry-run --limit 10
    python scraper/backfill_media.py --only-missing --concurrency 4
    python scraper/backfill_media.py --force --ids id1,id2
    python scraper/backfill_media.py --published-only --limit 50

For every selected opportunity the resolver inspects the official page (never
an aggregator listing), picks the highest-resolution genuine hero (og:image /
twitter:image / JSON-LD / largest content image), or falls back to a logo card /
optional stock / deterministic monogram card. Hero photos are smart-cropped to
16:9 and stored as responsive WebP variants (480/800/1200w) in Supabase Storage
(bucket ``opportunity-media``; create/ensure automatically with the service key)
or a local public directory when ``MEDIA_LOCAL_DIR`` is set.

Persists the visual metadata in the dedicated columns when the media migration
has been applied, and always mirrors the same payload into ``evidence.detail``
(camelCase bridge) so the UI works even before the migration is run.

Safe by default:
  * ``--dry-run`` fetches/validates but uploads and writes NOTHING to DB.
  * rows that already have a picture (or were explicitly cleared by an admin,
    ``image_status='removed'``) are skipped unless ``--force``.
  * concurrency is bounded (``--concurrency``, default 3) with per-domain
    caching so multiple rows from the same organisation reuse its logo/card.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

from dotenv import load_dotenv

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)
load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)
load_dotenv()

import enrichment  # noqa: E402
import media  # noqa: E402

VISUAL_SNAKE_KEYS = tuple(
    k for k in enrichment.DETAIL_SNAKE_KEYS
    if k.startswith("image_") or k in ("organizer_logo_url", "logo_source")
)


# --------------------------------------------------------------- Supabase REST
class SupabaseRest:
    """Small stdlib Supabase REST client (service role; works pre-migration)."""

    def __init__(self, url: str, service_key: str, timeout: int = 30):
        self.base_url = (url or "").rstrip("/")
        self.key = service_key or ""
        self.timeout = timeout

    def request(self, method: str, path: str, body=None, prefer: str | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        req = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                detail = ""
            raise RuntimeError(f"HTTP {exc.code}: {detail[:600]}") from exc
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(str(exc)[:400]) from exc
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return raw.decode("utf-8", errors="replace")

    def fetch_rows(
        self,
        *,
        ids: list[str] | None = None,
        limit: int | None = None,
        published_only: bool = False,
    ) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        page_size = 500
        while True:
            if limit is not None and len(rows) >= limit:
                break
            want = page_size
            if limit is not None:
                want = min(want, max(1, limit - len(rows)))
            params = ["select=*", "order=created_at.asc"]
            if published_only:
                params.append("published=eq.true")
            if ids:
                quoted = ",".join(urllib.parse.quote(str(i), safe="") for i in ids)
                params.append(f"id=in.({quoted})")
            params.append(f"limit={want}")
            params.append(f"offset={offset}")
            chunk = self.request("GET", "/rest/v1/opportunities?" + "&".join(params))
            if not isinstance(chunk, list) or not chunk:
                break
            rows.extend(chunk)
            if len(chunk) < want:
                break
            offset += len(chunk)
        if limit is not None:
            rows = rows[:limit]
        return rows

    def patch_row(self, row_id: str, payload: dict) -> None:
        rid = urllib.parse.quote(str(row_id), safe="")
        self.request(
            "PATCH",
            f"/rest/v1/opportunities?id=eq.{rid}",
            body=payload,
            prefer="return=minimal",
        )


# ----------------------------------------------------------------- row helpers
def bridge_detail(row: dict) -> dict:
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    d = ev.get("detail") if isinstance(ev.get("detail"), dict) else {}
    return d if isinstance(d, dict) else {}


def existing_image_url(row: dict) -> str:
    """Authoritative picture URL from columns or the evidence.detail bridge."""
    col = str(row.get("image_url") or "").strip()
    if col:
        return col
    bridge = bridge_detail(row)
    url = str(bridge.get("imageUrl") or "").strip()
    if url:
        return url
    # Legacy official/listing hotlinks stored only in the bridge.
    return ""


def existing_image_status(row: dict) -> str:
    status = str(row.get("image_status") or "").strip().lower()
    if status:
        return status
    return str(bridge_detail(row).get("imageStatus") or "").strip().lower()


def existing_image_source(row: dict) -> str:
    source = str(row.get("image_source") or "").strip().lower()
    if source:
        return source
    return str(bridge_detail(row).get("imageSource") or "").strip().lower()


def existing_image_original_url(row: dict) -> str:
    url = str(row.get("image_original_url") or "").strip()
    if url:
        return url
    return str(bridge_detail(row).get("imageOriginalUrl") or "").strip()


def _is_managed_url(url: str) -> bool:
    """True when the picture is re-hosted by our pipeline/admin uploader."""
    u = str(url or "").strip()
    return (
        u.startswith("/opportunity-media/")
        or "/storage/v1/object/public/opportunity-media/" in u
        or u.lower().startswith("data:image/")
    )


def needs_media(row: dict, *, force: bool = False) -> bool:
    """Whether this row should be (re)processed by the media pipeline.

    * missing picture -> yes
    * picture explicitly removed by an admin -> no (unless --force)
    * admin upload -> no (respect the admin's chosen picture)
    * verified pipeline picture (managed URL + status) -> no
    * legacy hotlinked picture (old `official`/`listing`/no status, or an
      unmanaged external hotlink that may 404 or be a third-party flyer) ->
      yes, upgrade to a stored, validated picture by default.
    """
    if force:
        return True
    status = existing_image_status(row)
    url = existing_image_url(row)
    source = existing_image_source(row)
    if status == "removed":
        return False
    if not url:
        return True
    if source == "admin_upload":
        return False
    # Legacy stock / monogram / listing / official hotlinks are no longer
    # acceptable: re-resolve to official media or a clean logo_card fallback.
    if source in ("stock", "monogram", "listing", "official", ""):
        return True
    managed = _is_managed_url(url)
    stock_enabled = bool(
        os.getenv("PEXELS_API_KEY", "").strip()
        or os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
        or os.getenv("PIXABAY_API_KEY", "").strip()
        or os.getenv("ENABLE_COMMONS_FALLBACK", "0").strip().lower() in ("1", "true", "yes", "on")
    )
    done_sources = (
        "og_image",
        "json_ld",
        "content_img",
        "pexels",
        "unsplash",
        "pixabay",
        "wikimedia_commons",
    )
    if not stock_enabled:
        done_sources = (*done_sources, "logo_card")
    if managed and status in ("ready", "fallback") and source in done_sources:
        # Also repair missing or legacy (non-strict) organiser logos.
        logo_source = str(row.get("logo_source") or "").strip().lower()
        if not logo_source:
            logo_source = str(bridge_detail(row).get("logoSource") or "").strip().lower()
        logo_url = str(row.get("organizer_logo_url") or "").strip() or str(
            bridge_detail(row).get("organizerLogoUrl") or ""
        ).strip()
        if logo_url and logo_source in media.VALID_LOGO_SOURCES:
            return False
    return True


def _schema_error(message: str) -> bool:
    low = str(message or "").lower()
    if "duplicate key" in low or "23505" in low:
        return False
    if "schema cache" in low or "could not find the" in low:
        return True
    if "column" in low and any(tok in low for tok in ("does not exist", "not exist", "not found")):
        return True
    # New media columns are named in PostgREST schema-cache errors.
    return any(col in low for col in VISUAL_SNAKE_KEYS) and "column" in low


def build_patch(row: dict, fields: dict) -> tuple[dict, dict]:
    """Return (extended_patch, evidence_only_patch), preserving existing detail.

    Works both before and after the detail-content migration: existing columns
    win when present, otherwise existing camelCase values in ``evidence.detail``
    are carried forward so a media backfill never wipes about/benefits/etc.
    """
    merged = enrichment.sanitize_detail_fields(row)
    bridged = enrichment.detail_to_fields(bridge_detail(row))
    for key in enrichment.DETAIL_SNAKE_KEYS:
        cur = merged.get(key)
        legacy = bridged.get(key)
        if cur in (None, "", [], {}) and legacy not in (None, "", [], {}):
            merged[key] = legacy
    merged.update(fields)
    merged = enrichment.sanitize_detail_fields(merged)
    bridge = enrichment.detail_from_fields(merged)
    evidence = enrichment.merge_detail_into_evidence(row.get("evidence"), bridge)
    cols = {k: merged.get(k) for k in VISUAL_SNAKE_KEYS}
    extended = dict(cols)
    extended["evidence"] = evidence
    return extended, {"evidence": evidence}


def process_row(
    row: dict,
    resolver: media.MediaResolver,
    client: SupabaseRest | None = None,
    *,
    dry_run: bool = False,
    force: bool = False,
    progress: bool = True,
    index_label: str = "",
    force_stock: bool = False,
    require_stock: bool = False,
) -> dict:
    """Process one row. Never raises; returns a compact result + report."""
    rid = str(row.get("id") or "")
    out = {
        "id": rid, "title": str(row.get("title") or "")[:90],
        "status": "skipped", "tier": "", "report": {},
        "updated": False, "schema_fallback": False, "error": "",
    }
    try:
        if not force_stock and not needs_media(row, force=force):
            return out
        resolution = resolver.resolve(row, force_stock=force_stock)
        fields = resolution.fields
        # Stock fallback is retired; every resolution now lands on official
        # media or the clean logo_card canvas, so require_stock is obsolete.
        report = dict(resolution.report or {})
        report["id"] = rid
        out["tier"] = str(report.get("tier") or fields.get("image_source") or "")
        out["report"] = report
        ext_patch, ev_patch = build_patch(row, fields)
        if dry_run:
            out["status"] = "would_update"
        elif client is None:
            raise RuntimeError("Supabase client not configured")
        else:
            try:
                client.patch_row(rid, ext_patch)
                out["status"] = "updated_columns"
                out["updated"] = True
            except Exception as exc:  # noqa: BLE001
                if not _schema_error(str(exc)):
                    raise
                client.patch_row(rid, ev_patch)
                out["status"] = "updated_evidence_fallback"
                out["updated"] = True
                out["schema_fallback"] = True
        if progress:
            rep = out["report"]
            orig = (
                f"{rep.get('original_width')}x{rep.get('original_height')}"
                if rep.get("original_width") else "-"
            )
            fin = (
                f"{rep.get('final_width')}x{rep.get('final_height')}"
                if rep.get("final_width") else "-"
            )
            print(
                f"[{index_label or rid[:8]}] {out['status']} tier={out['tier'] or '-'} "
                f"source={rep.get('image_source') or '-'} host={rep.get('resolved_host') or '-'} "
                f"orig={orig} final={fin} "
                f"{rep.get('format') or '-'} {rep.get('bytes') or 0}B "
                f"logo={rep.get('logo_source') or '-'} "
                f"logo_orig={str(rep.get('logo_original_url') or '-')[:90]}"
                + (" [MANUAL REVIEW]" if rep.get("manual_review") else "")
                + (f" ({out['error']})" if out.get("error") else ""),
                flush=True,
            )
        return out
    except Exception as exc:  # noqa: BLE001
        out.update({"status": "failed", "error": str(exc)[:240]})
        if progress:
            print(f"[{index_label or rid[:8]}] failed ({out['error']})", flush=True)
        return out


def run_backfill(
    rows: list[dict],
    *,
    client: SupabaseRest | None = None,
    dr_resolver: media.MediaResolver | None = None,
    dry_run: bool = False,
    force: bool = False,
    concurrency: int = 3,
    progress: bool = True,
    upgrade_monograms: bool = False,
    force_stock_ids: set[str] | None = None,
) -> dict:
    force_stock_ids = set(force_stock_ids or set())
    summary = {
        "scanned": len(rows), "processed": 0, "updated": 0, "would_update": 0,
        "skipped": 0, "failed": 0, "updated_columns": 0,
        "updated_evidence_fallback": 0, "dry_run": bool(dry_run),
        "tiers": {}, "logos": {},
    }
    if not rows:
        return summary
    resolver = dr_resolver or media.build_resolver_from_env(dry_run=dry_run)
    # Seed generic-image detection from existing rows that already have pictures.
    try:
        resolver.seed_seen_heroes([r for r in rows if existing_image_url(r)])
    except Exception:  # noqa: BLE001
        pass
    # Never reuse a stock photo that another opportunity already uses.
    try:
        media.seed_used_stock([
            existing_image_original_url(r) for r in rows
            if existing_image_source(r) == "stock" and existing_image_original_url(r)
        ])
    except Exception:  # noqa: BLE001
        pass
    # Rows that already have images should still contribute their hash/url to the
    # generic-image detector even when they are not being reprocessed; the full
    # table is seeded by the CLI when available.
    lock = threading.Lock()
    workers = max(1, int(concurrency or 1))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        def _force_stock_for(r: dict) -> bool:
            rid = str(r.get("id") or "")
            if rid and rid in force_stock_ids:
                return True
            return bool(
                upgrade_monograms
                and existing_image_source(r) == "monogram"
                and existing_image_status(r) != "removed"
            )

        futures = {
            pool.submit(
                process_row, row, resolver, client,
                dry_run=dry_run, force=force, progress=progress,
                index_label=f"{i + 1}/{len(rows)}",
                force_stock=_force_stock_for(row),
                require_stock=_force_stock_for(row),
            ): row
            for i, row in enumerate(rows)
        }
        for fut in concurrent.futures.as_completed(futures):
            try:
                res = fut.result()
            except Exception as exc:  # noqa: BLE001
                res = {"status": "failed", "error": str(exc)[:240], "report": {}}
            with lock:
                summary["processed"] += 1
                st = res.get("status")
                if st == "updated_columns":
                    summary["updated"] += 1
                    summary["updated_columns"] += 1
                elif st == "updated_evidence_fallback":
                    summary["updated"] += 1
                    summary["updated_evidence_fallback"] += 1
                elif st == "would_update":
                    summary["would_update"] += 1
                elif st == "failed":
                    summary["failed"] += 1
                else:
                    summary["skipped"] += 1
                if res.get("tier"):
                    summary["tiers"][res["tier"]] = summary["tiers"].get(res["tier"], 0) + 1
                rep = res.get("report") or {}
                logo_src = rep.get("logo_source") or ""
                if logo_src:
                    summary["logos"][logo_src] = summary["logos"].get(logo_src, 0) + 1
    return summary


def _parse_ids(value: str | None) -> list[str] | None:
    if not value:
        return None
    ids = [p.strip() for p in str(value).split(",") if p.strip()]
    return ids or None


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Backfill official opportunity pictures (hero / logo card / monogram)"
    )
    p.add_argument("--limit", type=int, default=None, help="Process at most N selected rows")
    p.add_argument("--dry-run", action="store_true", help="Fetch/validate but upload/write nothing")
    p.add_argument("--force", action="store_true", help="Re-process rows that already have a picture")
    p.add_argument("--only-missing", action="store_true", default=True,
                   help="Only rows lacking a picture (default; admins' removed rows are skipped)")
    p.add_argument("--all", action="store_true", help="Scan all rows including ones that already have pictures")
    p.add_argument("--published-only", action="store_true", help="Only published opportunities (default: all incl. drafts)")
    p.add_argument(
        "--upgrade-monograms", action="store_true",
        help="Replace existing deterministic monogram cards with a free themed stock photo (if available)",
    )
    p.add_argument(
        "--dedupe-stock", action="store_true",
        help="Replace duplicate stock photos so every stock-backed opportunity is unique",
    )
    p.add_argument(
        "--refresh-stock", action="store_true",
        help="Reprocess stock-backed rows with fresh unique stock photos (combine with --ids to target rows)",
    )
    p.add_argument("--concurrency", type=int, default=3, help="Worker threads (default 3)")
    p.add_argument("--ids", default="", help="Comma-separated opportunity ids")
    p.add_argument("--json", action="store_true", help="Print only the JSON summary")
    return p


def main_entry(argv: list[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key:
        print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")
        return 1
    client = SupabaseRest(supabase_url, service_key)
    ids = _parse_ids(args.ids)
    id_set = set(ids) if ids else None
    try:
        # Fetch the FULL table so used-stock/hero seeding is complete even when
        # --ids targets a subset, then narrow the selection locally.
        all_rows = client.fetch_rows(published_only=bool(args.published_only))
    except Exception as exc:  # noqa: BLE001
        print(f"Could not load opportunities: {str(exc)[:240]}")
        return 1
    rows = [r for r in all_rows if str(r.get("id") or "") in id_set] if id_set else list(all_rows)

    # Stock rows to force-replace: duplicates (keep the first/oldest) and/or
    # explicit --refresh-stock targets.
    force_stock_ids: set[str] = set()
    if args.dedupe_stock:
        seen_stock: set[str] = set()
        for r in all_rows:
            if existing_image_source(r) != "stock" or existing_image_status(r) == "removed":
                continue
            orig = existing_image_original_url(r).strip().lower()
            if not orig:
                continue
            rid = str(r.get("id") or "")
            if orig in seen_stock:
                if rid and (id_set is None or rid in id_set):
                    force_stock_ids.add(rid)
            else:
                seen_stock.add(orig)
    if args.refresh_stock:
        for r in rows:
            rid = str(r.get("id") or "")
            if rid and existing_image_source(r) == "stock" and existing_image_status(r) != "removed":
                force_stock_ids.add(rid)

    # Select rows to process.
    if args.all or args.force:
        selected = list(rows)
    else:
        selected = [
            r for r in rows
            if needs_media(r, force=False)
            or str(r.get("id") or "") in force_stock_ids
            or (
                args.upgrade_monograms
                and existing_image_source(r) == "monogram"
                and existing_image_status(r) != "removed"
            )
        ]
    if args.limit is not None:
        selected = selected[: max(0, int(args.limit))]
    if not args.json:
        print(
            f"Loaded {len(all_rows)} row(s); selected {len(selected)} for media backfill "
            f"(dry_run={bool(args.dry_run)}, concurrency={max(1, int(args.concurrency or 3))})",
            flush=True,
        )

    resolver = media.build_resolver_from_env(dry_run=bool(args.dry_run))
    try:
        resolver.seed_seen_heroes([r for r in all_rows if existing_image_url(r)])
    except Exception:  # noqa: BLE001
        pass
    # Seed the used-stock set from the FULL table (not just the selected subset)
    # so dedupe/upgrade/refresh runs never pick a photo already used elsewhere.
    try:
        media.seed_used_stock([
            existing_image_original_url(r) for r in all_rows
            if existing_image_source(r) == "stock" and existing_image_original_url(r)
        ])
    except Exception:  # noqa: BLE001
        pass
    summary = run_backfill(
        selected,
        client=client,
        dr_resolver=resolver,
        dry_run=bool(args.dry_run),
        force=bool(args.force),
        concurrency=max(1, int(args.concurrency or 3)),
        progress=not args.json,
        upgrade_monograms=bool(args.upgrade_monograms),
        force_stock_ids=force_stock_ids,
    )
    print(json.dumps(summary, sort_keys=True))
    return 1 if summary.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
