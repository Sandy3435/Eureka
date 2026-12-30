"""Strict media cleanup + re-run + verification report.

Commands (run from the repo root):
    # 1. Dry-run list of every stored picture/logo that breaks the strict policy
    python scraper/repair_media.py --dry-run-list

    # 2. Apply the invalidation listed by the dry run (writes DB; explicit --confirm)
    python scraper/repair_media.py --purge --confirm

    # 3. Re-run the strict pipeline on selected real opportunities (writes DB + report)
    python scraper/repair_media.py --rerun --titles "MIT Climate and Energy Prize,..." --featured --recent 8

    # 4. Build/print the verification table + preview HTML from the JSON report
    python scraper/repair_media.py --verify --report docs/media-verification.json

Policy:
  * Pictures: official opportunity page (OG/JSON-LD/hero/CSS/headless render)
    -> host organisation homepage (+ subpages) -> clean `logo_card` canvas.
    Stock / web-search photos, aggregator images and monogram covers are legacy.
  * Logos: apple-touch-icon / icon / shortcut icon / manifest icon from the
    official page or root domain -> verified favicon endpoint for the host org
    domain (not blank globe) -> clean 2-letter monogram badge.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import io
import json
import os
import sys
import threading
import time
import urllib.parse
from urllib.parse import urlparse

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

TODAY = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
LEGACY_PICTURE_SOURCES = ("stock", "monogram", "listing", "official")
STRICT_PICTURE_SOURCES = ("og_image", "json_ld", "content_img", "logo_card")
_EXTRA_IMAGE_CDN_HOSTS = (
    "wildapricot.com", "framerusercontent.com", "smassets.net", "cloudimg.io",
    "amazonaws.com", "uconnectlabs.com", "svdcdn.com", "technolutions.net",
    "squarespace.com", "files.wordpress.com", "bp.blogspot.com", "googleusercontent.com",
    "twimg.com", "fbcdn.net", "licdn.com",
)
_DEFAULT_GLOBE_AHASH: dict[str, str | None] = {}


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _host(url: str) -> str:
    try:
        h = (urlparse(str(url or "")).netloc or "").lower().split(":")[0]
        return h[4:] if h.startswith("www.") else h
    except Exception:  # noqa: BLE001
        return ""


def _is_asset_cdn(host: str) -> bool:
    h = (host or "").lower()
    if not h:
        return False
    return any(h == c or h.endswith("." + c) for c in media._ICON_CDN_HOSTS + _EXTRA_IMAGE_CDN_HOSTS)


def _ahash(img) -> str:
    try:
        from PIL import Image
        g = img.convert("L").resize((8, 8), Image.Resampling.BILINEAR)
        px = list(g.tobytes())
        avg = sum(px) / max(1, len(px))
        return "".join("1" if p >= avg else "0" for p in px)
    except Exception:  # noqa: BLE001
        return ""


def _hamming(a: str, b: str) -> int:
    if not a or not b or len(a) != len(b):
        return 99
    return sum(1 for x, y in zip(a, b) if x != y)


def _default_globe_hash(service: str) -> str | None:
    if service in _DEFAULT_GLOBE_AHASH:
        return _DEFAULT_GLOBE_AHASH[service]
    import requests
    from PIL import Image
    if service == "google_s2":
        url = "https://www.google.com/s2/favicons?domain=nonexistent-eureka-sentinel-9f8a7b6c.invalid&sz=128"
    else:
        url = "https://icons.duckduckgo.com/ip3/nonexistent-eureka-sentinel-9f8a7b6c.invalid.ico"
    out = None
    try:
        r = requests.get(url, headers={"User-Agent": media.DEFAULT_UA}, timeout=12)
        if r.content:
            img = Image.open(io.BytesIO(r.content))
            img.load()
            out = _ahash(img)
    except Exception:  # noqa: BLE001
        out = None
    _DEFAULT_GLOBE_AHASH[service] = out
    return out


def _is_default_globe_logo(logo_url: str, logo_source: str) -> bool:
    """True when a stored favicon-endpoint logo is actually the blank globe."""
    if logo_source not in ("google_s2", "duckduckgo") or not logo_url:
        return False
    if logo_url.startswith("data:"):
        return False
    target = _default_globe_hash(logo_source)
    if not target:
        return False
    fetched = media.fetch_image(logo_url, timeout=(5, 10))
    data = (fetched or {}).get("data") or b""
    if not data:
        return False
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img.load()
        return _hamming(_ahash(img), target) <= 4
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ dry-run list
def build_purge_plan(rows: list[dict], *, check_globes: bool = True) -> list[dict]:
    plan: list[dict] = []
    for row in rows:
        rid = str(row.get("id") or "")
        title = str(row.get("title") or "")
        status = backfill_media.existing_image_status(row)
        if status == "removed":
            continue
        src = backfill_media.existing_image_source(row)
        url = backfill_media.existing_image_url(row)
        orig = backfill_media.existing_image_original_url(row)
        organizer = str(row.get("organizer") or "").strip()
        org_domain, official_base, _pages, from_hint = media.MediaResolver._resolved_official_context(row)
        pic_reasons: list[str] = []
        logo_reasons: list[str] = []
        # ---- picture checks (admin uploads and removed pictures are protected)
        if (url or src) and src != "admin_upload":
            if src in LEGACY_PICTURE_SOURCES:
                pic_reasons.append(f"legacy_picture_source:{src}")
            elif src not in STRICT_PICTURE_SOURCES:
                pic_reasons.append(f"unknown_picture_source:{src or 'none'}")
            if src in ("og_image", "json_ld", "content_img"):
                oh = _host(orig)
                if oh and media._is_listing_url(orig):
                    pic_reasons.append(f"aggregator_image:{oh}")
                elif oh and (media._is_generic_host(oh) or media._is_flyer_host(oh, org_domain)):
                    pic_reasons.append(f"third_party_image:{oh}")
                elif oh and not org_domain:
                    pic_reasons.append(f"unresolved_official_host_for_image:{oh}")
                elif oh and org_domain and not media._same_site(oh, org_domain) and not _is_asset_cdn(oh):
                    pic_reasons.append(f"off_domain_image:{oh}")
            if src == "logo_card" and url and not str(url).lower().split("?")[0].endswith(".svg"):
                pic_reasons.append("non_svg_logo_card")
        # ---- logo checks
        lsrc = str(row.get("logo_source") or "").strip().lower()
        lurl = str(row.get("organizer_logo_url") or "").strip()
        if not lsrc:
            lsrc = str(backfill_media.bridge_detail(row).get("logoSource") or "").strip().lower()
        if not lurl:
            lurl = str(backfill_media.bridge_detail(row).get("organizerLogoUrl") or "").strip()
        if lsrc == "admin_upload":
            pass
        elif lurl and lsrc:
            if lsrc in media.LEGACY_LOGO_SOURCES:
                logo_reasons.append(f"legacy_logo_source:{lsrc}")
            elif lsrc not in media.VALID_LOGO_SOURCES:
                logo_reasons.append(f"invalid_logo_source:{lsrc}")
            # A logo resolved from aggregator/form links came from the wrong org.
            app = str(row.get("application_link") or "")
            source_link = str(row.get("source_url") or "")
            app_bad = (not app.startswith(("http://", "https://"))) or media._is_listing_url(app) or media._is_blocked_official_host(_host(app))
            src_bad = (not source_link.startswith(("http://", "https://"))) or media._is_listing_url(source_link) or media._is_blocked_official_host(_host(source_link))
            if lsrc != "monogram" and lsrc != "admin_upload" and from_hint and app_bad and src_bad:
                logo_reasons.append(f"logo_from_third_party_link:{lsrc}")
            elif lsrc != "monogram" and lsrc != "admin_upload" and not org_domain and (app_bad or src_bad):
                logo_reasons.append(f"logo_from_third_party_link:{lsrc}")
            if check_globes and _is_default_globe_logo(lurl, lsrc):
                logo_reasons.append(f"default_blank_globe_logo:{lsrc}")
        pic_reasons = list(dict.fromkeys(pic_reasons))
        logo_reasons = list(dict.fromkeys(logo_reasons))
        if pic_reasons or logo_reasons:
            plan.append({
                "id": rid, "title": title[:120], "organizer": organizer[:120],
                "application_link": str(row.get("application_link") or "")[:300],
                "source_url": str(row.get("source_url") or "")[:300],
                "resolved_host": org_domain,
                "current_image_source": src, "current_image_url": url,
                "current_image_original_url": orig,
                "current_logo_source": lsrc, "current_logo_url": lurl,
                "picture_reasons": pic_reasons, "logo_reasons": logo_reasons,
            })
    return plan


def _patch_row(client: backfill_media.SupabaseRest, row: dict, fields: dict) -> str:
    ext_patch, ev_patch = backfill_media.build_patch(row, fields)
    try:
        client.patch_row(str(row["id"]), ext_patch)
        return "updated_columns"
    except Exception as exc:  # noqa: BLE001
        if not backfill_media._schema_error(str(exc)):
            raise
        client.patch_row(str(row["id"]), ev_patch)
        return "updated_evidence_fallback"


def cmd_dry_run_list(client, args) -> int:
    rows = client.fetch_rows()
    by_id = {str(r.get("id")): r for r in rows}
    plan = build_purge_plan(rows)
    out_path = args.out or os.path.join(ROOT_DIR, "docs", f"media-purge-dryrun-{TODAY}.json")
    payload = {
        "generated_at": _now_iso(), "dry_run": True, "total_rows": len(rows),
        "flagged_rows": len(plan),
        "picture_flag_rows": sum(1 for p in plan if p["picture_reasons"]),
        "logo_flag_rows": sum(1 for p in plan if p["logo_reasons"]),
        "plan": plan,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(f"DRY-RUN PURGE LIST: {len(plan)}/{len(rows)} rows flagged")
    print(f"  picture flags: {payload['picture_flag_rows']} | logo flags: {payload['logo_flag_rows']}")
    print(f"  saved: {out_path}")
    for p in plan[: max(0, args.limit or 40)]:
        print(f"- {p['title'][:62]:62s} | host={p['resolved_host'] or '-':22s} | "
              f"pic={','.join(p['picture_reasons']) or '-':42s} | logo={','.join(p['logo_reasons']) or '-'}")
    if args.limit and len(plan) > args.limit:
        print(f"  ... ({len(plan) - args.limit} more in JSON)")
    return 0


def cmd_purge(client, args) -> int:
    plan_path = args.plan or os.path.join(ROOT_DIR, "docs", f"media-purge-dryrun-{TODAY}.json")
    if not os.path.exists(plan_path):
        print(f"ERROR: dry-run plan not found: {plan_path} (run --dry-run-list first)")
        return 1
    with open(plan_path, "r", encoding="utf-8") as fh:
        plan_doc = json.load(fh)
    plan = plan_doc.get("plan") or []
    print(f"PURGE PLAN: {len(plan)} rows from {plan_path} (confirm={bool(args.confirm)})")
    if not args.confirm:
        print("Refusing to modify DB without --confirm. Nothing written.")
        return 0
    rows = {str(r.get("id")): r for r in client.fetch_rows()}
    applied: list[dict] = []
    failed = 0
    empty_pic = {
        "image_url": "", "image_alt": "", "image_source": "", "image_attribution": "",
        "image_status": "missing", "image_checked_at": _now_iso(), "image_hash": "",
        "image_width": None, "image_height": None, "image_bytes": None,
        "image_format": "", "image_variants": {}, "image_original_url": "",
        "media_tier": "",
    }
    empty_logo = {
        "organizer_logo_url": "", "logo_source": "",
        "logo_original_url": "", "logo_width": 0, "logo_height": 0,
    }
    for p in plan:
        rid = str(p["id"])
        row = rows.get(rid)
        if not row:
            continue
        if backfill_media.existing_image_status(row) == "removed":
            continue
        fields: dict = {}
        if p.get("picture_reasons"):
            fields.update(empty_pic)
        if p.get("logo_reasons"):
            fields.update(empty_logo)
        if not fields:
            continue
        try:
            how = _patch_row(client, row, fields)
            applied.append({"id": rid, "title": p["title"], "how": how,
                            "picture_reasons": p.get("picture_reasons") or [],
                            "logo_reasons": p.get("logo_reasons") or []})
            print(f"  purged [{how}] {p['title'][:64]} | pic={','.join(p.get('picture_reasons') or []) or '-'} | "
                  f"logo={','.join(p.get('logo_reasons') or []) or '-'}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  FAILED purge {p['title'][:60]}: {str(exc)[:140]}")
    out_path = os.path.join(ROOT_DIR, "docs", f"media-purge-applied-{TODAY}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"applied_at": _now_iso(), "rows": len(applied), "failed": failed, "applied": applied}, fh, ensure_ascii=False, indent=2)
    print(f"PURGED: {len(applied)} rows (failed={failed}); log: {out_path}")
    return 1 if failed else 0


# ------------------------------------------------------------------------ rerun
def select_rows(rows: list[dict], args) -> list[dict]:
    picked: list[dict] = []
    seen: set[str] = set()

    def _add(r: dict) -> None:
        rid = str(r.get("id") or "")
        if rid and rid not in seen:
            seen.add(rid)
            picked.append(r)

    if args.ids:
        ids = {x.strip() for x in args.ids.split(",") if x.strip()}
        for r in rows:
            if str(r.get("id") or "") in ids:
                _add(r)
    if args.titles:
        needles = [x.strip().lower() for x in args.titles.split(",") if x.strip()]
        for r in rows:
            t = str(r.get("title") or "").lower()
            if any(n in t for n in needles):
                _add(r)
    if args.featured:
        for r in rows:
            if r.get("featured"):
                _add(r)
    if args.recent:
        for r in sorted(rows, key=lambda x: str(x.get("created_at") or ""), reverse=True):
            if len(picked) >= (args.recent or 0):
                break
            _add(r)
    if args.limit:
        picked = picked[: args.limit]
    return picked


def _provenance_entry(row: dict, report: dict, fields: dict, db_row: dict | None) -> dict:
    rejected = []
    for r in report.get("rejected") or []:
        item = {
            "url": str(r.get("url") or ""),
            "reason": str(r.get("reason") or ""),
        }
        if r.get("dimensions"):
            item["dimensions"] = str(r.get("dimensions"))
        if r.get("detail"):
            item["detail"] = str(r.get("detail"))
        rejected.append(item)
    return {
        "id": str(row.get("id") or ""),
        "opportunity": str(row.get("title") or ""),
        "organizer": str(row.get("organizer") or ""),
        "application_link": str(row.get("application_link") or ""),
        "source_url": str(row.get("source_url") or ""),
        "resolved_host_domain": report.get("resolved_host") or "",
        "hint_domain_rejected": report.get("hint_domain_rejected") or "",
        "official_page": report.get("page_url") or "",
        "logo_source_method": report.get("logo_source") or "",
        "logo_source_url": report.get("logo_original_url") or "",
        "logo_width": report.get("logo_width") or 0,
        "logo_height": report.get("logo_height") or 0,
        "stored_logo_url": report.get("logo_url") or fields.get("organizer_logo_url") or "",
        "image_source_method": report.get("image_source") or fields.get("image_source") or "",
        "image_tier": report.get("image_tier") or report.get("tier") or "",
        "image_origin": report.get("origin") or "",
        "image_source_url": report.get("source_original") or "",
        "image_original_width": report.get("original_width") or 0,
        "image_original_height": report.get("original_height") or 0,
        "image_final_width": report.get("final_width") or 0,
        "image_final_height": report.get("final_height") or 0,
        "image_format": report.get("format") or "",
        "image_bytes": report.get("bytes") or 0,
        "stored_image_url": report.get("stored_url") or fields.get("image_url") or "",
        "image_variants": report.get("variants") or {},
        "manual_review": bool(report.get("manual_review")),
        "content_kind": report.get("content_kind") or "",
        "notes": list(report.get("notes") or []),
        "rejected_candidates": rejected,
        "db_after": {
            k: db_row.get(k) for k in (
                "image_url", "image_source", "image_status", "image_original_url",
                "image_width", "image_height", "image_format", "image_variants",
                "organizer_logo_url", "logo_source",
            )
        } if db_row else {},
        "db_after_detail": (db_row or {}).get("evidence", {}).get("detail", {}) if db_row else {},
        "status": "updated",
    }


def cmd_rerun(client, args) -> int:
    rows = client.fetch_rows()
    selected = select_rows(rows, args)
    if not selected:
        print("No rows selected.")
        return 1
    print(f"RE-RUN STRICT MEDIA PIPELINE: {len(selected)} row(s), concurrency={max(1, args.concurrency)}")
    resolver = media.build_resolver_from_env(dry_run=False)
    selected_ids = {str(r.get("id") or "") for r in selected}
    try:
        # Seed generic site-wide placeholder detection from OTHER rows still
        # holding pictures so a default background reused across pages is
        # rejected without blocking a selected row's own current (valid) photo.
        resolver.seed_seen_heroes([
            r for r in rows
            if backfill_media.existing_image_url(r) and str(r.get("id") or "") not in selected_ids
        ])
    except Exception:  # noqa: BLE001
        pass
    lock = threading.Lock()
    results: dict[str, dict] = {}

    def _one(idx: int, row: dict) -> dict:
        rid = str(row.get("id") or "")
        title = str(row.get("title") or "")
        try:
            protected_picture = (
                backfill_media.existing_image_source(row) == "admin_upload"
                or backfill_media.existing_image_status(row) == "removed"
            )
            if protected_picture:
                # Preserve an admin-uploaded/removed picture; repair only the logo.
                resolution = resolver.resolve_logo_only(row)
                fields = dict(resolution.fields or {})
                report = dict(resolution.report or {})
                how = _patch_row(client, row, fields)
                db_rows = client.request(
                    "GET",
                    f"/rest/v1/opportunities?select=*&id=eq.{urllib.parse.quote(rid, safe='')}",
                )
                db_row = db_rows[0] if isinstance(db_rows, list) and db_rows else None
                entry = _provenance_entry(row, report, fields, db_row)
                entry["patch_how"] = how
                entry["protected_picture_preserved"] = True
                entry["image_tier"] = "admin_preserved"
                entry["image_source_method"] = (db_row or {}).get("image_source") or backfill_media.existing_image_source(row)
                entry["image_source_url"] = (db_row or {}).get("image_original_url") or ""
                entry["image_original_width"] = (db_row or {}).get("image_width") or 0
                entry["image_original_height"] = (db_row or {}).get("image_height") or 0
                entry["image_final_width"] = (db_row or {}).get("image_width") or 0
                entry["image_final_height"] = (db_row or {}).get("image_height") or 0
                entry["image_format"] = (db_row or {}).get("image_format") or ""
                entry["stored_image_url"] = (db_row or {}).get("image_url") or ""
                entry["manual_review"] = False
                entry["notes"] = list(report.get("notes") or []) + ["admin/removed picture preserved; logo repaired only"]
                return {"idx": idx, "ok": True, "entry": entry, "report": report}
            res = resolver.resolve(row)
            fields = res.fields
            report = dict(res.report or {})
            how = _patch_row(client, row, fields)
            # Fetch the row back to prove what is actually stored.
            db_rows = client.request(
                "GET",
                f"/rest/v1/opportunities?select=*&id=eq.{urllib.parse.quote(rid, safe='')}",
            )
            db_row = db_rows[0] if isinstance(db_rows, list) and db_rows else None
            entry = _provenance_entry(row, report, fields, db_row)
            entry["patch_how"] = how
            return {"idx": idx, "ok": True, "entry": entry, "report": report}
        except Exception as exc:  # noqa: BLE001
            return {"idx": idx, "ok": False, "id": rid, "title": title, "error": str(exc)[:300]}
        finally:
            try:
                import browser as _browser
                _browser.close_media_thread()
            except Exception:  # noqa: BLE001
                pass

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = [pool.submit(_one, i + 1, r) for i, r in enumerate(selected)]
        for fut in concurrent.futures.as_completed(futures):
            out = fut.result()
            idx = out["idx"]
            with lock:
                if not out["ok"]:
                    results[str(out["id"])] = {"id": out.get("id"), "opportunity": out.get("title"), "status": "failed", "error": out.get("error")}
                    print(f"[{idx}/{len(selected)}] FAILED {str(out.get('title') or '')[:60]}: {out.get('error')}")
                    continue
                e = out["entry"]
                rep = out["report"]
                results[e["id"]] = e
                print("=" * 104)
                print(f"[{idx}/{len(selected)}] {e['opportunity']}")
                print(f"  HOST DOMAIN : {e['resolved_host_domain'] or '-'}"
                      + (f"  (rejected hint: {e['hint_domain_rejected']})" if e.get("hint_domain_rejected") else ""))
                print(f"  LOGO        : {e['logo_source_method']} | src={e['logo_source_url'] or '(monogram badge)'} | "
                      f"{e['logo_width']}x{e['logo_height']} | stored={e['stored_logo_url'][:110]}")
                print(f"  COVER       : tier={e['image_tier']} method={e['image_source_method']} | "
                      f"src={e['image_source_url'] or '(logo_card canvas)'} | "
                      f"orig={e['image_original_width']}x{e['image_original_height']} -> "
                      f"final={e['image_final_width']}x{e['image_final_height']} {e['image_format']} | "
                      f"stored={e['stored_image_url'][:110]}")
                print(f"  MANUAL REVIEW: {'YES' if e['manual_review'] else 'no'} | notes={e['notes']}")
                print(f"  REJECTED CANDIDATES ({len(e['rejected_candidates'])}):")
                for rj in e["rejected_candidates"]:
                    dims = f" [{rj['dimensions']}]" if rj.get("dimensions") else ""
                    det = f" ({rj['detail']})" if rj.get("detail") else ""
                    print(f"    - {rj['reason']}{dims}{det}: {rj['url'][:150]}")
                print(f"  DB PATCH: {e.get('patch_how')} | db.image_source={e['db_after'].get('image_source')} "
                      f"| db.logo_source={e['db_after'].get('logo_source')} "
                      f"| detail.mediaTier={e['db_after_detail'].get('mediaTier')}")
    ordered = [results[str(r.get("id"))] for r in selected if str(r.get("id")) in results]
    try:
        import browser as _browser
        _browser.close()
    except Exception:  # noqa: BLE001
        pass
    out_json = args.report or os.path.join(ROOT_DIR, "docs", f"media-verification-{TODAY}.json")
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump({"generated_at": _now_iso(), "count": len(ordered), "rows": ordered}, fh, ensure_ascii=False, indent=2)
    print(f"\nREPORT JSON: {out_json}")
    if args.html:
        write_html(ordered, args.html)
        print(f"REPORT HTML: {args.html}")
    failed = sum(1 for r in ordered if r.get("status") == "failed")
    return 1 if failed else 0


# -------------------------------------------------------------- verify + output
def _md_escape(s: str) -> str:
    return str(s or "").replace("|", "\\|").replace("\n", " ")


def write_markdown(rows: list[dict], path: str) -> None:
    lines = [
        "# Media verification — strict logo + cover pipeline",
        "",
        f"Generated: {_now_iso()} · rows: {len(rows)}",
        "",
        "| # | Opportunity | Resolved host | Logo source URL (method, dims) | Cover tier / method | Cover source URL (original dims) | Stored final | Manual review |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(rows, 1):
        if r.get("status") == "failed":
            lines.append(f"| {i} | {_md_escape(r.get('opportunity'))} | — | — | FAILED | {_md_escape(r.get('error'))} | — | — |")
            continue
        logo = f"{r['logo_source_method']} · {r['logo_source_url'] or '2-letter monogram badge'} ({r['logo_width']}×{r['logo_height']})"
        cover = f"{r['image_tier']} / {r['image_source_method']}"
        src_url = r["image_source_url"] or "(centered verified logo on Eureka logo_card canvas)"
        dims = f"{r['image_original_width']}×{r['image_original_height']}" if r["image_original_width"] else f"logo {r['logo_width']}×{r['logo_height']}"
        final = f"{r['image_final_width']}×{r['image_final_height']} {r['image_format']}"
        lines.append(
            f"| {i} | {_md_escape(r['opportunity'])} | `{r['resolved_host_domain'] or '—'}` | {_md_escape(logo)} | "
            f"{_md_escape(cover)} | {_md_escape(src_url)} ({dims}) | {_md_escape(final)} | {'YES' if r['manual_review'] else 'no'} |"
        )
    lines.append("")
    lines.append("## Rejected candidates (full provenance)")
    for i, r in enumerate(rows, 1):
        if r.get("status") == "failed":
            continue
        lines.append("")
        lines.append(f"### {i}. {r['opportunity']}")
        lines.append(f"- Resolved host: `{r['resolved_host_domain'] or '—'}` · official page: {r.get('official_page') or '—'}")
        lines.append(f"- Logo: `{r['logo_source_method']}` ← {r['logo_source_url'] or '(2-letter monogram badge)'} ({r['logo_width']}×{r['logo_height']})")
        lines.append(f"- Cover: `{r['image_tier']}` ({r['image_source_method']}) ← {r['image_source_url'] or '(logo_card canvas; logo centred)'} · original {r['image_original_width']}×{r['image_original_height']} → final {r['image_final_width']}×{r['image_final_height']} {r['image_format']}")
        lines.append(f"- Notes: {', '.join(r.get('notes') or []) or '—'}")
        if r.get("rejected_candidates"):
            for rj in r["rejected_candidates"]:
                extra = ""
                if rj.get("dimensions"):
                    extra += f" [{rj['dimensions']}]"
                if rj.get("detail"):
                    extra += f" ({rj['detail']})"
                lines.append(f"  - `{rj['reason']}`{extra} — {rj['url']}")
        else:
            lines.append("  - (no rejected candidates recorded)")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def _inline_media_data_uri(url: str) -> str:
    """Download a stored media URL and inline it as a data URI (self-contained HTML)."""
    import base64
    import requests
    if not url or not str(url).startswith(("http://", "https://")):
        return url or ""
    try:
        resp = requests.get(url, headers={"User-Agent": media.DEFAULT_UA}, timeout=25)
        if resp.status_code != 200 or not resp.content:
            return url
        mime = (resp.headers.get("content-type") or "application/octet-stream").split(";")[0].strip()
        if not mime.startswith("image/"):
            mime = "image/svg+xml" if str(url).lower().split("?")[0].endswith(".svg") else "image/webp"
        return f"data:{mime};base64,{base64.b64encode(resp.content).decode('ascii')}"
    except Exception:  # noqa: BLE001
        return url


def write_html(rows: list[dict], path: str) -> None:
    import html as _html
    cards = []
    for i, r in enumerate(rows, 1):
        if r.get("status") == "failed":
            cards.append(f"<tr><td>{i}</td><td colspan='7'>FAILED: {_html.escape(str(r.get('error')))}</td></tr>")
            continue
        rejected = "".join(
            f"<li><code>{_html.escape(rj['reason'])}</code>"
            + (f" [{_html.escape(rj['dimensions'])}]" if rj.get("dimensions") else "")
            + (f" ({_html.escape(rj['detail'])})" if rj.get("detail") else "")
            + f" — <span class='u'>{_html.escape(rj['url'])}</span></li>"
            for rj in r.get("rejected_candidates") or []
        ) or "<li>(none recorded)</li>"
        img_html = (f"<img class='cover' src='{_html.escape(_inline_media_data_uri(r['stored_image_url']))}' alt='cover'>"
                    if r.get("stored_image_url") else "<div class='nocover'>no stored cover</div>")
        logo_html = (f"<img class='logo' src='{_html.escape(_inline_media_data_uri(r['stored_logo_url']))}' alt='logo'>"
                     if r.get("stored_logo_url") else "<div class='nocover'>—</div>")
        cards.append(f"""
        <tr>
          <td>{i}</td>
          <td>
            <div class="media">{img_html}{logo_html}</div>
            <div class="title">{_html.escape(r['opportunity'])}</div>
            <div class="sub">host: <b>{_html.escape(r['resolved_host_domain'] or '—')}</b> · {'<span class="warn">MANUAL REVIEW</span>' if r['manual_review'] else 'verified'}</div>
          </td>
          <td><div class="kv"><span>method</span> {_html.escape(r['logo_source_method'])}</div>
              <div class="u">{_html.escape(r['logo_source_url'] or '(2-letter monogram badge)')}</div>
              <div class="kv">{r['logo_width']}×{r['logo_height']}</div></td>
          <td><div class="kv"><span>tier</span> <b>{_html.escape(r['image_tier'])}</b> / {_html.escape(r['image_source_method'])}</div>
              <div class="u">{_html.escape(r['image_source_url'] or '(logo_card canvas; centered verified logo)')}</div>
              <div class="kv">orig {r['image_original_width']}×{r['image_original_height']} → final {r['image_final_width']}×{r['image_final_height']} {_html.escape(r['image_format'])}</div></td>
          <td><details><summary>{len(r.get('rejected_candidates') or [])} rejected</summary><ul>{rejected}</ul></details></td>
        </tr>""")
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>Eureka media verification</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;color:#0f172a;background:#f7f8fa}}
h1{{font-size:22px;margin:0 0 6px}} p.meta{{color:#64748b;margin:0 0 18px;font-size:13px}}
table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e2e8f0}}
th,td{{border-bottom:1px solid #e2e8f0;padding:12px;vertical-align:top;text-align:left;font-size:13px}}
th{{background:#f1f5f9;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#475569}}
.media{{display:flex;gap:8px;align-items:center;margin-bottom:8px}}
.cover{{width:192px;height:108px;object-fit:cover;border-radius:8px;border:1px solid #e2e8f0;background:#fff}}
.logo{{width:44px;height:44px;object-fit:contain;border-radius:10px;border:1px solid #e2e8f0;background:#fff;padding:3px}}
.nocover{{width:120px;height:60px;display:flex;align-items:center;justify-content:center;background:#e2e8f0;border-radius:8px;font-size:11px}}
.title{{font-weight:650;margin-bottom:3px}} .sub{{color:#64748b;font-size:12px}}
.warn{{background:#fef3c7;color:#92400e;padding:1px 6px;border-radius:6px;font-weight:600}}
.kv{{color:#334155;margin-bottom:3px}} .kv span{{color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:.04em;margin-right:4px}}
.u{{color:#475569;word-break:break-all;font-family:ui-monospace,Consolas,monospace;font-size:11px;margin-bottom:4px}}
details ul{{margin:6px 0 0 16px;padding:0;max-width:420px}} details li{{margin-bottom:4px;font-size:11px;color:#475569}}
</style></head><body>
<h1>Eureka media verification — strict logo + cover pipeline</h1>
<p class="meta">Generated {_html.escape(_now_iso())} · {len(rows)} opportunities · logo: site icon → verified favicon endpoint → monogram badge · cover: opportunity OG/hero/headless render → host homepage → logo_card (no stock)</p>
<table><thead><tr><th>#</th><th>Opportunity / cover / logo</th><th>Logo source</th><th>Cover source</th><th>Rejected candidates</th></tr></thead>
<tbody>{''.join(cards)}</tbody></table></body></html>"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)


def cmd_verify(args) -> int:
    report_path = args.report or os.path.join(ROOT_DIR, "docs", f"media-verification-{TODAY}.json")
    with open(report_path, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    rows = doc.get("rows") or []
    print(f"VERIFY REPORT: {report_path} ({len(rows)} rows)")
    print(f"{'#':>2} | {'Opportunity':44s} | {'Host':22s} | {'Logo method':14s} | {'Logo dims':9s} | {'Cover tier':16s} | {'Orig dims':10s} | {'Final':11s} | Review")
    print("-" * 170)
    ok = 0
    for i, r in enumerate(rows, 1):
        if r.get("status") == "failed":
            print(f"{i:>2} | {str(r.get('opportunity'))[:44]:44s} | FAILED: {str(r.get('error'))[:80]}")
            continue
        dims = f"{r['image_original_width']}x{r['image_original_height']}" if r["image_original_width"] else "-"
        fin = f"{r['image_final_width']}x{r['image_final_height']}"
        logo_dims = f"{r['logo_width']}x{r['logo_height']}" if r["logo_width"] else "-"
        print(f"{i:>2} | {r['opportunity'][:44]:44s} | {r['resolved_host_domain'][:22] or '-':22s} | "
              f"{r['logo_source_method'][:14]:14s} | {logo_dims:9s} | {r['image_tier'][:16]:16s} | {dims:10s} | {fin:11s} | "
              f"{'YES' if r['manual_review'] else 'no'}")
        ok += 1
    md_path = os.path.splitext(report_path)[0] + ".md"
    write_markdown(rows, md_path)
    print(f"\nMarkdown table written: {md_path}")
    if args.html:
        write_html(rows, args.html)
        print(f"HTML preview written: {args.html}")
    return 0


# ------------------------------------------------------------------------- main
def main_entry(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Strict media cleanup, re-run and verification")
    p.add_argument("--dry-run-list", action="store_true", help="List every stored picture/logo breaking the strict policy")
    p.add_argument("--purge", action="store_true", help="Invalidate rows listed in the dry-run plan (needs --confirm)")
    p.add_argument("--confirm", action="store_true", help="Actually write DB changes for --purge")
    p.add_argument("--rerun", action="store_true", help="Re-run the strict media pipeline on selected rows")
    p.add_argument("--verify", action="store_true", help="Print verification table from a JSON report")
    p.add_argument("--plan", default="", help="Path to the dry-run purge plan JSON")
    p.add_argument("--out", default="", help="Output path for --dry-run-list JSON")
    p.add_argument("--report", default="", help="Path to verification JSON")
    p.add_argument("--html", default="", help="Path to write the HTML preview")
    p.add_argument("--ids", default="", help="Comma-separated opportunity ids")
    p.add_argument("--titles", default="", help="Comma-separated title substrings")
    p.add_argument("--featured", action="store_true", help="Select featured opportunities")
    p.add_argument("--recent", type=int, default=0, help="Include up to N most recent opportunities")
    p.add_argument("--limit", type=int, default=0, help="Limit rows (dry-run print limit / rerun selection limit)")
    p.add_argument("--concurrency", type=int, default=4, help="Worker threads for --rerun")
    p.add_argument("--no-globe-check", action="store_true", help="Skip favicon default-globe verification during dry-run")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    if args.verify:
        return cmd_verify(args)
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key:
        print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")
        return 1
    client = backfill_media.SupabaseRest(supabase_url, service_key)
    if args.dry_run_list:
        return cmd_dry_run_list(client, args)
    if args.purge:
        return cmd_purge(client, args)
    if args.rerun:
        return cmd_rerun(client, args)
    p.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
