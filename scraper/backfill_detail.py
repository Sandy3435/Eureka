"""Backfill structured opportunity detail content and official media.

Usage:
    python scraper/backfill_detail.py --dry-run --limit 5
    python scraper/backfill_detail.py --concurrency 4
    python scraper/backfill_detail.py --only-images --force --ids id1,id2

For each published opportunity it fetches the official application page first
and the source/listing page second, validates a real hero image (HTTP 200,
image content type, not SVG, >15 KB, not an obvious placeholder/logo), derives
missing detail fields deterministically, and writes the new columns. If the new
columns are not in the live schema yet it falls back to patching only
`evidence` with the camelCase `evidence.detail` bridge.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlparse

from dotenv import load_dotenv

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)
load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)
load_dotenv()

import enrichment  # noqa: E402
import url_utils  # noqa: E402
import webfetch  # noqa: E402

DEFAULT_UA = webfetch.DEFAULT_UA
MIN_IMAGE_BYTES = 15_000

_BAD_IMAGE_NAME_RE = re.compile(
    r"(?:^|[-_.])(?:logo|logos|favicon|icon|icons|sprite|sprites|placeholder|"
    r"default|blank|spacer|pixel|avatar|badge|og[-_]?default|share[-_]?default|"
    r"site[-_]?icon|apple[-_]?touch|gravatar)(?:[-_.]|$)",
    re.I,
)
_PLACEHOLDER_HOSTS = (
    "placehold.co", "via.placeholder.com", "placeholder.com", "dummyimage.com",
    "picsum.photos", "loremflickr.com", "gravatar.com", "doubleclick.net",
    "googletagmanager.com", "google-analytics.com", "s.w.org", "wp.com",
)
_BAD_HOST_PARTS = (
    "facebook.com/tr", "google.com/images/branding", "pixel.",
)


# --------------------------------------------------------------- Supabase REST
class SupabaseRest:
    """Tiny stdlib Supabase REST client (works before any migration)."""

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

    def fetch_published(self, ids: list[str] | None = None, limit: int | None = None) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        page_size = 500
        while True:
            if limit is not None and len(rows) >= limit:
                break
            want = page_size
            if limit is not None:
                want = min(want, max(1, limit - len(rows)))
            params = ["select=*", "published=eq.true", "order=created_at.asc"]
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


# ------------------------------------------------------------------- HTTP fetch
def safe_fetch_page(
    url: str,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (6, 10),
    max_bytes: int = 1_500_000,
) -> dict:
    """Fetch an HTML page with redirect-safe SSRF checks and extract its assets."""
    empty = {"url": url, "text": "", "image": "", "image_alt": "", "logo": ""}
    if not url or not str(url).startswith(("http://", "https://")):
        return empty
    if not webfetch.is_safe_public_url(url):
        return empty
    r = None
    try:
        try:
            webfetch.polite_wait(url)
        except Exception:  # noqa: BLE001
            pass
        r, final_url = webfetch._get(
            url,
            {
                "User-Agent": ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout,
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
            if len(buf) >= max_bytes:
                break
        if not buf:
            return empty
        final_url = final_url or url
        extracted = webfetch.extract_from_html(bytes(buf[:max_bytes]), final_url)
        return {
            "url": final_url,
            "text": (extracted.get("text") or "")[:30_000],
            "image": extracted.get("image") or "",
            "image_alt": extracted.get("image_alt") or "",
            "logo": extracted.get("logo") or "",
        }
    except Exception:  # noqa: BLE001
        return empty
    finally:
        if r is not None:
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass


def _obvious_bad_image(url: str) -> bool:
    try:
        p = urlparse(str(url or ""))
    except Exception:  # noqa: BLE001
        return True
    low = str(url or "").lower()
    host = p.netloc.lower()
    path = p.path.lower()
    if path.endswith(".svg") or ".svg" in path:
        return True
    if any(h in host for h in _PLACEHOLDER_HOSTS):
        return True
    if any(part in low for part in _BAD_HOST_PARTS):
        return True
    filename = path.rsplit("/", 1)[-1]
    if _BAD_IMAGE_NAME_RE.search(filename):
        return True
    return False


def validate_image_url(
    url: str,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (6, 10),
    *,
    allow_svg: bool = False,
    min_bytes: int = MIN_IMAGE_BYTES,
    check_name: bool = True,
) -> bool:
    """Validate an image URL: HTTP 200, image content type, sane size."""
    if not url or not str(url).startswith(("http://", "https://")):
        return False
    if not allow_svg and check_name and _obvious_bad_image(url):
        return False
    if not webfetch.is_safe_public_url(url):
        return False
    r = None
    try:
        try:
            webfetch.polite_wait(url)
        except Exception:  # noqa: BLE001
            pass
        r, final_url = webfetch._get(
            url,
            {"User-Agent": ua, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"},
            timeout,
            5,
        )
        if r.status_code != 200:
            return False
        if not allow_svg and ".svg" in urlparse(final_url or url).path.lower():
            return False
        ctype = (r.headers.get("content-type") or "").lower().split(";")[0].strip()
        if not ctype.startswith("image/"):
            return False
        if not allow_svg and "svg" in ctype:
            return False
        clen = r.headers.get("content-length")
        if clen:
            try:
                if int(clen) < min_bytes:
                    return False
            except (TypeError, ValueError):
                pass
        total = 0
        head = b""
        for chunk in r.iter_content(8192):
            if not chunk:
                continue
            if len(head) < 64:
                head += chunk[: 64 - len(head)]
            total += len(chunk)
            if min_bytes <= 0 or total >= min_bytes:
                break
        if total < min_bytes:
            return False
        head_low = head.lstrip().lower()
        if not allow_svg and (head_low.startswith(b"<svg") or head_low.startswith(b"<?xml")):
            return False
        return True
    except Exception:  # noqa: BLE001
        return False
    finally:
        if r is not None:
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass


def validate_logo_url(url: str, ua: str = DEFAULT_UA, timeout: tuple[float, float] = (6, 10)) -> bool:
    return validate_image_url(
        url, ua, timeout, allow_svg=True, min_bytes=0, check_name=False
    )


# ------------------------------------------------------------------ row backfill
def _is_empty_detail(value) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _merged_existing_detail(row: dict) -> dict:
    top = enrichment.sanitize_detail_fields(row)
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    bridge = enrichment.detail_to_fields(ev.get("detail")) if ev.get("detail") else {}
    merged: dict = {}
    for key in enrichment.DETAIL_SNAKE_KEYS:
        val = top.get(key)
        if _is_empty_detail(val):
            val = bridge.get(key)
        if not _is_empty_detail(val):
            merged[key] = val
    return enrichment.sanitize_detail_fields(merged)


def _norm_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _cols_changed(row: dict, cols: dict) -> bool:
    for key, new_val in cols.items():
        cur = row.get(key)
        if key == "key_dates":
            if _norm_json(cur if isinstance(cur, list) else []) != _norm_json(new_val):
                return True
        elif key in ("benefits", "activities", "notes"):
            if isinstance(cur, (list, tuple)):
                cur_list = [str(x) for x in cur]
            elif cur in (None, ""):
                cur_list = []
            else:
                cur_list = [str(cur)]
            if cur_list != list(new_val):
                return True
        else:
            if str(cur or "").strip() != str(new_val or "").strip():
                return True
    return False


def _schema_error(message: str) -> bool:
    low = str(message or "").lower()
    if "duplicate key" in low or "23505" in low:
        return False
    if "schema cache" in low or "could not find the" in low or "unknown column" in low:
        return True
    if "column" in low and (
        "does not exist" in low or "not exist" in low or "not found" in low
    ):
        return True
    return any(col in low for col in enrichment.DETAIL_SNAKE_KEYS) and "column" in low


def process_row(
    row: dict,
    client: SupabaseRest | None = None,
    *,
    dry_run: bool = False,
    skip_images: bool = False,
    force: bool = False,
    only_images: bool = False,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (6, 10),
    image_cache: dict | None = None,
    logo_cache: dict | None = None,
) -> dict:
    """Backfill one opportunity row. Never raises; returns a result summary."""
    rid = str(row.get("id") or "")
    result = {
        "id": rid, "status": "skipped", "updated": False, "fallback": False,
        "failed": False, "image_updated": False, "logo_updated": False,
        "error": "",
    }
    try:
        existing = _merged_existing_detail(row)
        base = dict(row)

        if force:
            for key in enrichment.DETAIL_SNAKE_KEYS:
                base.pop(key, None)
        else:
            for key in enrichment.DETAIL_SNAKE_KEYS:
                if not _is_empty_detail(existing.get(key)):
                    base[key] = existing[key]

        network_enabled = (not skip_images) and not (only_images and skip_images)
        page_text = ""
        fetched_official = {"image": "", "image_alt": "", "logo": "", "text": ""}
        fetched_source = {"image": "", "image_alt": "", "logo": "", "text": ""}
        if network_enabled:
            app_url = str(row.get("application_link") or "").strip()
            source_url = str(row.get("source_url") or "").strip()
            if app_url:
                fetched_official = safe_fetch_page(app_url, ua, timeout)
            if source_url and source_url != app_url:
                fetched_source = safe_fetch_page(source_url, ua, timeout)
            page_text = (
                (fetched_official.get("text") or "") + "\n" + (fetched_source.get("text") or "")
            )[:50_000]

        existing_image_url = existing.get("image_url") or ""
        existing_logo_url = existing.get("organizer_logo_url") or ""
        image_locked = bool(existing_image_url) and not force
        logo_locked = bool(existing_logo_url) and not force

        chosen_image = ""
        chosen_alt = ""
        chosen_source = ""
        chosen_logo = ""
        if network_enabled and not image_locked:
            official_img = enrichment.sanitize_http_url(fetched_official.get("image"))
            source_img = enrichment.sanitize_http_url(fetched_source.get("image"))
            if official_img:
                cache = image_cache if image_cache is not None else {}
                ok = cache.get(official_img)
                if ok is None:
                    ok = validate_image_url(official_img, ua, timeout)
                    cache[official_img] = bool(ok)
                if ok:
                    chosen_image = official_img
                    chosen_alt = fetched_official.get("image_alt") or ""
                    chosen_source = "official"
            if not chosen_image and source_img:
                cache = image_cache if image_cache is not None else {}
                ok = cache.get(source_img)
                if ok is None:
                    ok = validate_image_url(source_img, ua, timeout)
                    cache[source_img] = bool(ok)
                if ok:
                    chosen_image = source_img
                    chosen_alt = fetched_source.get("image_alt") or ""
                    chosen_source = "listing"
        if network_enabled and not logo_locked:
            logo_candidates: list[str] = []
            official_logo = enrichment.sanitize_http_url(fetched_official.get("logo"))
            if official_logo:
                logo_candidates.append(official_logo)
            source_logo = enrichment.sanitize_http_url(fetched_source.get("logo"))
            # Never adopt an aggregator/listing site's own logo as the organiser logo.
            source_url = str(row.get("source_url") or "").strip()
            if source_logo and not url_utils.is_aggregator(source_url):
                logo_candidates.append(source_logo)
            for candidate in logo_candidates:
                if not candidate:
                    continue
                cache = logo_cache if logo_cache is not None else {}
                ok = cache.get(candidate)
                if ok is None:
                    ok = validate_logo_url(candidate, ua, timeout)
                    cache[candidate] = bool(ok)
                if ok:
                    chosen_logo = candidate
                    break

        if chosen_image:
            base["image_url"] = chosen_image
            base["image_alt"] = chosen_alt[:300]
            base["image_source"] = chosen_source
        elif existing_image_url:
            base["image_url"] = existing_image_url
            base["image_alt"] = existing.get("image_alt") or base.get("image_alt") or ""
            base["image_source"] = (
                existing.get("image_source")
                or enrichment.infer_image_source(base, existing_image_url)
            )
        if chosen_logo:
            base["organizer_logo_url"] = chosen_logo
        elif existing_logo_url:
            base["organizer_logo_url"] = existing_logo_url

        if only_images:
            detail_fields = dict(existing)
            for key in ("image_url", "image_alt", "image_source", "organizer_logo_url"):
                if key in base and base.get(key) is not None:
                    detail_fields[key] = base.get(key)
            derived = enrichment.sanitize_detail_fields(detail_fields)
        else:
            derived = enrichment.derive_detail_fields(base, page_text=page_text)

        merged_evidence = enrichment.merge_detail_into_evidence(
            row.get("evidence"), derived
        )
        existing_ev_detail = (
            (row.get("evidence") or {}).get("detail")
            if isinstance(row.get("evidence"), dict) else None
        )
        image_keys = ("image_url", "image_alt", "image_source", "organizer_logo_url")
        if only_images:
            patch_cols = {k: derived.get(k, "") for k in image_keys}
            cols_changed = bool(force) or _cols_changed(row, patch_cols)
            if not cols_changed and not chosen_image and not chosen_logo:
                result["status"] = "skipped"
                return result
            evidence_changed = cols_changed or bool(chosen_image or chosen_logo)
        else:
            patch_cols = {k: derived[k] for k in enrichment.DETAIL_SNAKE_KEYS}
            cols_changed = bool(force) or _cols_changed(row, patch_cols)
            evidence_changed = _norm_json(existing_ev_detail) != _norm_json(
                merged_evidence.get("detail")
            )

        if not force and not cols_changed and not evidence_changed:
            result["status"] = "skipped"
            return result

        if dry_run:
            result.update({
                "status": "would_update", "updated": False,
                "image_updated": bool(chosen_image),
                "logo_updated": bool(chosen_logo),
            })
            return result

        if client is None:
            raise RuntimeError("Supabase client not configured")

        payload = dict(patch_cols)
        payload["evidence"] = merged_evidence
        try:
            client.patch_row(rid, payload)
            result.update({
                "status": "updated_columns", "updated": True,
                "image_updated": bool(chosen_image),
                "logo_updated": bool(chosen_logo),
            })
            return result
        except Exception as exc:  # noqa: BLE001
            if not _schema_error(str(exc)):
                raise
            # New detail columns not in the live schema yet: store the bridge in
            # evidence only (preserving normal evidence keys).
            client.patch_row(rid, {"evidence": merged_evidence})
            result.update({
                "status": "updated_evidence_fallback", "updated": True,
                "fallback": True,
                "image_updated": bool(chosen_image),
                "logo_updated": bool(chosen_logo),
            })
            return result
    except Exception as exc:  # noqa: BLE001
        result.update({
            "status": "failed", "failed": True, "error": str(exc)[:240],
        })
        return result


def detail_from_snake(fields: dict) -> dict:
    return enrichment.detail_from_fields(fields)


def run_backfill(
    rows: list[dict],
    *,
    client: SupabaseRest | None = None,
    dry_run: bool = False,
    skip_images: bool = False,
    force: bool = False,
    only_images: bool = False,
    concurrency: int = 4,
    ua: str = DEFAULT_UA,
    timeout: tuple[float, float] = (6, 10),
    progress: bool = True,
) -> dict:
    summary = {
        "scanned": len(rows),
        "processed": 0,
        "updated": 0,
        "updated_columns": 0,
        "updated_evidence_fallback": 0,
        "would_update": 0,
        "skipped": 0,
        "failed": 0,
        "images_updated": 0,
        "logos_updated": 0,
        "dry_run": bool(dry_run),
    }
    if not rows:
        return summary
    workers = max(1, int(concurrency or 1))
    image_cache: dict = {}
    logo_cache: dict = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                process_row,
                row,
                client,
                dry_run=dry_run,
                skip_images=skip_images,
                force=force,
                only_images=only_images,
                ua=ua,
                timeout=timeout,
                image_cache=image_cache,
                logo_cache=logo_cache,
            ): row
            for row in rows
        }
        done = 0
        for fut in concurrent.futures.as_completed(futures):
            try:
                res = fut.result()
            except Exception as exc:  # noqa: BLE001 - worker should never raise
                res = {"id": "", "status": "failed", "failed": True, "error": str(exc)[:240]}
            done += 1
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
            if res.get("image_updated"):
                summary["images_updated"] += 1
            if res.get("logo_updated"):
                summary["logos_updated"] += 1
            if progress:
                err = f" ({res.get('error')})" if res.get("error") else ""
                print(
                    f"[{done}/{summary['scanned']}] {str(res.get('id'))[:8]} "
                    f"{st}{err}",
                    flush=True,
                )
    return summary


def _parse_ids(value: str | None) -> list[str] | None:
    if not value:
        return None
    ids = [p.strip() for p in str(value).split(",") if p.strip()]
    return ids or None


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Backfill Eureka opportunity detail content and official media"
    )
    p.add_argument("--limit", type=int, default=None, help="Process only the first N rows")
    p.add_argument("--dry-run", action="store_true", help="Fetch/derive but write nothing")
    p.add_argument("--skip-images", action="store_true", help="Skip page fetches/image validation")
    p.add_argument("--force", action="store_true", help="Overwrite existing non-empty detail/image values")
    p.add_argument("--only-images", action="store_true", help="Only update image/logo fields")
    p.add_argument("--concurrency", type=int, default=4, help="Worker threads (default 4)")
    p.add_argument("--ids", default="", help="Comma-separated opportunity ids to process")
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
    try:
        rows = client.fetch_published(ids=ids, limit=args.limit)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not load published opportunities: {str(exc)[:240]}")
        return 1
    summary = run_backfill(
        rows,
        client=client,
        dry_run=bool(args.dry_run),
        skip_images=bool(args.skip_images),
        force=bool(args.force),
        only_images=bool(args.only_images),
        concurrency=max(1, int(args.concurrency or 4)),
    )
    print(json.dumps(summary, sort_keys=True))
    return 1 if summary.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
