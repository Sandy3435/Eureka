"""End-to-end verification of the media pipeline against real URLs.

Usage:
    python scraper/verify_media.py tests/media_e2e_urls.txt --no-upload
    python scraper/verify_media.py tests/media_e2e_urls.txt --upload --json-out report.json

Each non-comment line in the URLs file is either:
    <url>
or pipe-separated metadata:
    <application_url> | <title> | <category> | <organizer> | <source_url>

With ``--upload`` the resolved images are uploaded through the configured
storage (Supabase Storage when SUPABASE_URL/SERVICE_ROLE_KEY are set, else
MEDIA_LOCAL_DIR); stored URLs are then probed to confirm HTTP 200 + image MIME.
Without ``--upload`` the run validates and reports without writing anywhere.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)
load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)

import media  # noqa: E402


def parse_rows(path: str) -> list[dict]:
    rows: list[dict] = []
    with open(path, "r", encoding="utf-8") as fh:
        for idx, raw in enumerate(fh):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|")]
            url = parts[0]
            title = parts[1] if len(parts) > 1 and parts[1] else f"Opportunity {idx + 1}"
            category = parts[2] if len(parts) > 2 and parts[2] else "Scholarship"
            host = urlparse(url).hostname or ""
            host = host[4:] if host.startswith("www.") else host
            organizer = parts[3] if len(parts) > 3 and parts[3] else (host.split(".")[0].title() if host else "Organisation")
            source_url = parts[4] if len(parts) > 4 else ""
            rows.append({
                "id": f"verify-{idx + 1}", "title": title, "category": category,
                "organizer": organizer, "application_link": url, "source_url": source_url,
            })
    return rows


def probe_stored_url(url: str) -> dict:
    if not url or not url.startswith(("http://", "https://")):
        return {"checked": False, "ok": bool(url), "note": "inline/local/empty"}
    try:
        r = requests.get(url, headers={"User-Agent": media.DEFAULT_UA}, timeout=(6, 12), stream=True)
        ok = r.status_code == 200 and (r.headers.get("content-type") or "").lower().startswith("image/")
        out = {
            "checked": True, "ok": ok, "status": r.status_code,
            "content_type": (r.headers.get("content-type") or "").split(";")[0],
            "bytes": r.headers.get("content-length") or "",
        }
        r.close()
        return out
    except Exception as exc:  # noqa: BLE001
        return {"checked": True, "ok": False, "error": str(exc)[:120]}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verify media pipeline on real URLs")
    p.add_argument("urls_file")
    p.add_argument("--upload", action="store_true", help="Upload images through configured storage")
    p.add_argument("--local-dir", default="", help="Persist uploads under this local dir instead of Supabase")
    p.add_argument("--json-out", default="", help="Write full JSON report to this path")
    p.add_argument("--max-candidates", type=int, default=8)
    args = p.parse_args(argv)
    rows = parse_rows(args.urls_file)
    if not rows:
        print("No URLs found in file.")
        return 1

    uploader = None
    dry_run = not bool(args.upload)
    if args.upload:
        if args.local_dir:
            uploader = media.LocalMediaStorage(args.local_dir, "/opportunity-media")
        else:
            uploader = media.build_uploader_from_env()
            if uploader is None:
                print("ERROR: --upload needs SUPABASE_URL/SERVICE_ROLE_KEY or --local-dir")
                return 1
    stock_enabled = os.getenv("MEDIA_STOCK", "1").strip().lower() not in ("0", "false", "no", "off")
    resolver = media.MediaResolver(
        uploader=uploader, dry_run=dry_run, max_hero_candidates=args.max_candidates,
        stock_fetcher=media.fetch_stock_image if stock_enabled else None,
    )
    results = []
    print(f"Testing {len(rows)} URL(s) (upload={bool(args.upload)})", flush=True)
    for row in rows:
        t0 = time.monotonic()
        res = resolver.resolve(row)
        rep = dict(res.report or {})
        rep["elapsed_s"] = round(time.monotonic() - t0, 2)
        rep["application_link"] = row["application_link"]
        stored_http = probe_stored_url(str(rep.get("stored_url") or "")) if args.upload else {"checked": False}
        rep["stored_http"] = stored_http
        logo_http = probe_stored_url(str(rep.get("logo_url") or "")) if args.upload and rep.get("logo_url") else {"checked": False}
        rep["logo_http"] = logo_http
        rep["fields"] = {k: v for k, v in res.fields.items() if k != "image_url"}
        results.append(rep)
        print(
            f"- {row['application_link'][:88]}\n"
            f"    tier={rep.get('tier') or '-'} source={rep.get('image_source') or '-'} "
            f"logo={rep.get('logo_source') or '-'} "
            f"orig={rep.get('original_width') or 0}x{rep.get('original_height') or 0} "
            f"final={rep.get('final_width') or 0}x{rep.get('final_height') or 0} "
            f"ratio={rep.get('aspect_ratio') or 0} fmt={rep.get('format') or '-'} "
            f"bytes={rep.get('bytes') or 0} time={rep['elapsed_s']}s "
            f"http={stored_http.get('ok') if stored_http.get('checked') else '-'}"
            + (f" notes={'; '.join(rep.get('notes') or [])[:120]}" if rep.get("notes") else ""),
            flush=True,
        )

    tiers: dict[str, int] = {}
    for rep in results:
        t = str(rep.get("tier") or "unknown")
        tiers[t] = tiers.get(t, 0) + 1
    summary = {
        "urls": len(results),
        "tiers": tiers,
        "upload": bool(args.upload),
        "stored_urls_ok": sum(
            1 for r in results
            if not r["stored_http"].get("checked") or r["stored_http"].get("ok")
        ),
        "results": results,
    }
    print("SUMMARY " + json.dumps({k: v for k, v in summary.items() if k != "results"}, sort_keys=True))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2, ensure_ascii=False)
        print(f"Full report: {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
