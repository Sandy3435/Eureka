"""One-time catalogue cleanup & deduplication for Eureka.

Fixes existing rows written before the aggregator/media/provider/description
rules were tightened:

  1. Purges aggregator/listing/flyer/generated logo-card media URLs and clears
     media provenance that came from a third-party aggregator.
  2. Merges/deletes duplicate opportunities using canonical official URL and
     normalized/fuzzy title matching (ignoring years, punctuation, case and
     provider mislabelling by aggregators), keeping the most complete/official
     record.
  3. Enforces draft/expired status for rows missing a real provider, verified
     official URL, valid deadline or complete description; marks past-deadline
     rows as expired.

Usage:
    python scripts/cleanup_catalogue.py                 # dry-run report
    python scripts/cleanup_catalogue.py --apply         # apply changes
    python scripts/cleanup_catalogue.py --media-only
    python scripts/cleanup_catalogue.py --dedupe-only

Requires SUPABASE_URL (or VITE_SUPABASE_URL) and SUPABASE_SERVICE_ROLE_KEY.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRAPER_DIR = ROOT / "scraper"
if str(SCRAPER_DIR) not in sys.path:
    sys.path.insert(0, str(SCRAPER_DIR))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    load_dotenv(SCRAPER_DIR / ".env", override=True)
except Exception:  # pragma: no cover
    pass

import enrichment  # noqa: E402
import main as core  # noqa: E402
import quality  # noqa: E402
import url_utils  # noqa: E402

try:
    from rapidfuzz import fuzz as _fuzz
except Exception:  # noqa: BLE001
    _fuzz = None


# ----------------------------------------------------------------- Supabase REST
class RestClient:
    def __init__(self, url: str, key: str, timeout: int = 60):
        self.url = (url or "").rstrip("/")
        self.key = key or ""
        self.timeout = timeout
        self.status_columns_available: bool | None = None
        self.allow_columns: set[str] | None = None

    def _request(self, method: str, path: str, body=None, prefer: str | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        req = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(f"HTTP {exc.code}: {detail[:500]}") from exc
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return raw.decode("utf-8", "replace")

    def fetch_all(self, table: str = "opportunities", page_size: int = 500) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        while True:
            q = f"/rest/v1/{table}?select=*&order=created_at.asc&limit={page_size}&offset={offset}"
            chunk = self._request("GET", q)
            if not isinstance(chunk, list) or not chunk:
                break
            rows.extend(chunk)
            if len(chunk) < page_size:
                break
            offset += len(chunk)
        return rows

    def patch(self, table: str, row_id: str, payload: dict) -> None:
        rid = urllib.parse.quote(str(row_id), safe="")
        if self.allow_columns is not None and table == "opportunities":
            payload = {k: v for k, v in payload.items() if k in self.allow_columns}
            if "status" not in self.allow_columns:
                self.status_columns_available = False
        if self.status_columns_available is False:
            payload = {k: v for k, v in payload.items() if k not in ("status", "draft_reason")}
        if not payload:
            return
        try:
            self._request(
                "PATCH", f"/rest/v1/{table}?id=eq.{rid}", body=payload, prefer="return=minimal"
            )
            if self.status_columns_available is None and (
                "status" in payload or "draft_reason" in payload
            ):
                self.status_columns_available = True
        except Exception as exc:
            if "status" in payload or "draft_reason" in payload:
                if "column" in str(exc).lower() or "schema" in str(exc).lower():
                    self.status_columns_available = False
                    fallback = {k: v for k, v in payload.items() if k not in ("status", "draft_reason")}
                    self._request(
                        "PATCH", f"/rest/v1/{table}?id=eq.{rid}", body=fallback,
                        prefer="return=minimal",
                    )
                    return
            raise

    def delete(self, table: str, row_id: str) -> None:
        rid = urllib.parse.quote(str(row_id), safe="")
        self._request("DELETE", f"/rest/v1/{table}?id=eq.{rid}", prefer="return=minimal")

    def reassign_reference(self, table: str, col: str, old_id: str, new_id: str) -> bool:
        try:
            old = urllib.parse.quote(str(old_id), safe="")
            self._request(
                "PATCH",
                f"/rest/v1/{table}?{col}=eq.{old}",
                body={col: new_id},
                prefer="return=minimal",
            )
            return True
        except Exception:  # noqa: BLE001 - table/column may not exist
            return False


def _is_aggregator_url(url: str) -> bool:
    return bool(url) and (url_utils.is_aggregator(url) or url_utils.is_known_hub(url))


def _valid_http(url: str) -> bool:
    return bool(url) and str(url).startswith(("http://", "https://"))


def _media_urls(row: dict) -> list[str]:
    urls: list[str] = []
    for key in ("image_url", "image_original_url", "organizer_logo_url", "logo_original_url"):
        val = str(row.get(key) or "").strip()
        if val.startswith(("http://", "https://")):
            urls.append(val)
    variants = row.get("image_variants")
    if isinstance(variants, dict):
        for val in variants.values():
            if isinstance(val, str) and val.startswith(("http://", "https://")):
                urls.append(val)
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    detail = ev.get("detail") if isinstance(ev.get("detail"), dict) else {}
    for key in ("imageUrl", "imageOriginalUrl", "organizerLogoUrl", "logoOriginalUrl"):
        val = str(detail.get(key) or "").strip()
        if val.startswith(("http://", "https://")):
            urls.append(val)
    dv = detail.get("imageVariants")
    if isinstance(dv, dict):
        for val in dv.values():
            if isinstance(val, str) and val.startswith(("http://", "https://")):
                urls.append(val)
    return urls


def _same_official_host(asset_url: str, app_url: str, source_url: str) -> bool:
    if not _valid_http(asset_url):
        return False
    for page in (app_url, source_url):
        if _valid_http(page) and not _is_aggregator_url(page):
            if url_utils.same_site_host(asset_url, page):
                return True
    return False


def _clear_image_patch(row: dict) -> dict:
    patch = {
        "image_url": "",
        "image_alt": "",
        "image_source": "",
        "image_attribution": "",
        "image_status": "missing",
        "image_checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "image_hash": "",
        "image_width": None,
        "image_height": None,
        "image_bytes": None,
        "image_format": "",
        "image_variants": {},
        "image_original_url": "",
        "media_tier": "",
    }
    row.update(patch)
    ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    detail = dict(ev.get("detail") or {}) if isinstance(ev.get("detail"), dict) else {}
    detail.update({
        "imageUrl": "", "imageAlt": "", "imageSource": "", "imageAttribution": "",
        "imageStatus": "missing", "imageCheckedAt": patch["image_checked_at"],
        "imageHash": "", "imageWidth": None, "imageHeight": None, "imageBytes": None,
        "imageFormat": "", "imageVariants": {}, "imageOriginalUrl": "", "mediaTier": "",
    })
    ev["detail"] = detail
    row["evidence"] = ev
    return patch


def _clear_logo_patch(row: dict) -> dict:
    patch = {
        "organizer_logo_url": "",
        "logo_source": "",
        "logo_original_url": "",
        "logo_width": None,
        "logo_height": None,
    }
    row.update(patch)
    ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    detail = dict(ev.get("detail") or {}) if isinstance(ev.get("detail"), dict) else {}
    detail.update({
        "organizerLogoUrl": "", "logoSource": "",
        "logoOriginalUrl": "", "logoWidth": None, "logoHeight": None,
    })
    ev["detail"] = detail
    row["evidence"] = ev
    return patch


def media_cleanup_decision(row: dict) -> dict | None:
    """Mutate row to purge aggregator/unverified image or logo media.

    Returns a non-empty patch when anything was cleared, else None.
    Image and logo are evaluated separately so a bad logo never deletes a valid
    official content image (and vice versa).
    """
    app_url = str(row.get("application_link") or "")
    source_url = str(row.get("source_url") or "")
    app_is_aggr = _is_aggregator_url(app_url)
    source_is_aggr = _is_aggregator_url(source_url)
    img_source = str(row.get("image_source") or "").strip().lower()
    img_url = str(row.get("image_url") or "").strip()
    orig = str(row.get("image_original_url") or "").strip()
    logo_url = str(row.get("organizer_logo_url") or "").strip()
    logo_orig = str(row.get("logo_original_url") or "").strip()
    logo_source = str(row.get("logo_source") or "").strip().lower()

    image_bad = False
    if img_url:
        if url_utils.is_blocked_media_url(img_url) or _is_aggregator_url(img_url):
            image_bad = True
        elif orig and (url_utils.is_blocked_media_url(orig) or _is_aggregator_url(orig)):
            image_bad = True
        elif img_source in (
            "logo_card", "monogram", "stock", "listing", "official", "og_image",
            "json_ld", "",
        ):
            # Generated cards, listing images, generic OG/JSON-LD share images and
            # legacy unverified "official" hotlinks are not verified source photos.
            image_bad = True
        elif app_is_aggr:
            image_bad = True

    logo_bad = False
    if logo_url:
        if url_utils.is_blocked_media_url(logo_url) or _is_aggregator_url(logo_url):
            logo_bad = True
        elif logo_orig and (url_utils.is_blocked_media_url(logo_orig) or _is_aggregator_url(logo_orig)):
            logo_bad = True
        elif logo_source in ("google_s2", "duckduckgo", "monogram"):
            logo_bad = True
        elif app_is_aggr:
            logo_bad = True
        elif logo_orig and not _same_official_host(logo_orig, app_url, source_url):
            logo_bad = True

    patch: dict = {}
    if image_bad:
        patch.update(_clear_image_patch(row))
    if logo_bad:
        patch.update(_clear_logo_patch(row))
    return patch or None


# --------------------------------------------------------------- enforce status
def _deadline_state(row: dict, today: str) -> tuple[str, str]:
    dd = str(row.get("deadline_date") or "").strip()
    status = str(row.get("deadline_status") or "").strip().lower()
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    if re.match(r"^\d{4}-\d{2}-\d{2}$", dd) and dd < today:
        return "expired", "deadline_passed"
    if status == "fixed" and re.match(r"^\d{4}-\d{2}-\d{2}$", dd):
        return "valid", ""
    if status == "rolling":
        open_ev = ev.get("open_status")
        if isinstance(open_ev, dict) and open_ev.get("verified"):
            return "valid", ""
        if isinstance(open_ev, str) and open_ev.strip():
            return "valid", ""
        return "invalid", "missing_deadline"
    if re.match(r"^\d{4}-\d{2}-\d{2}$", dd):
        # machine date exists even if status wasn't normalised yet
        return "valid", ""
    return "invalid", "missing_deadline"


def _append_review(row: dict, *, current_status: str, reasons: list[str], explanations: dict[str, str]) -> None:
    ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
    prev = ev.get("review") if isinstance(ev.get("review"), dict) else {}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    hard = list(prev.get("hard_flags") or [])
    policy = list(prev.get("policy_flags") or [])
    soft = list(prev.get("soft_flags") or [])
    all_reasons = list(dict.fromkeys([*(prev.get("draft_reasons") or []), *reasons]))
    for r in reasons:
        if r in quality.HARD_FLAGS and r not in hard:
            hard.append(r)
        elif r in ("missing_provider",):
            if r not in hard:
                hard.append(r)
        elif r not in policy and r not in soft and r not in ("deadline_passed",):
            policy.append(r)
    if current_status == "published":
        all_reasons = []
    if current_status == "expired":
        review = quality.expired_review_metadata(row)
    else:
        review = {
            **prev,
            "status": current_status,
            "hard_flags": hard,
            "soft_flags": soft,
            "policy_flags": policy,
            "draft_reasons": all_reasons if current_status != "published" else [],
            "explanations": {**(prev.get("explanations") or {}), **explanations},
            "explanation": (
                "; ".join(explanations.get(r, r.replace("_", " ")) for r in all_reasons)[:500]
                if current_status != "published" and all_reasons
                else str(prev.get("explanation") or "")
            ),
            "checked_at": now,
            "manual_override": bool(prev.get("manual_override")),
        }
    ev["review"] = review
    row["evidence"] = ev


def enforce_row(row: dict, today: str) -> dict:
    """Mutate row in memory: repair descriptions + enforce draft/expired status."""
    original_summary = str(row.get("summary") or "").strip()
    original_about = str(row.get("about") or "").strip()
    if original_summary:
        row["summary"] = enrichment.sanitize_summary(original_summary)
    if original_about:
        row["about"] = enrichment.sanitize_about(original_about)
    reasons: list[str] = []
    explanations: dict[str, str] = {}

    # Provider
    org = str(row.get("organizer") or "").strip()
    if not enrichment.sanitize_provider_name(org):
        row["organizer"] = ""
        reasons.append("missing_provider")
        explanations["missing_provider"] = (
            "No verified real provider/organizer name; extract it from the official page before publishing."
        )
    else:
        row["organizer"] = enrichment.sanitize_provider_name(org)

    # Official URL
    app_link = str(row.get("application_link") or "").strip()
    if not _valid_http(app_link) or _is_aggregator_url(app_link):
        reasons.append("missing_official_url")
        explanations["missing_official_url"] = (
            "Application/source link is missing or points to a third-party aggregator/hub, not the official provider."
        )

    # Deadline / expiry
    dstate, dreason = _deadline_state(row, today)
    if dstate == "expired":
        row["published"] = False
        row["status"] = "expired"
        row["draft_reason"] = "deadline_passed"
        _append_review(row, current_status="expired", reasons=["deadline_passed"],
                       explanations={"deadline_passed": f"Deadline {row.get('deadline_date')} has passed."})
        return row
    if dstate == "invalid":
        reasons.append(dreason)
        explanations[dreason] = "No verified valid fixed deadline or rolling-open evidence."

    # Description completeness
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    truncated = bool(ev.get("description_truncated")) or (
        (original_summary and enrichment.is_incomplete_description(original_summary))
        or (original_about and enrichment.is_incomplete_description(original_about))
    )
    if truncated:
        reasons.append("truncated_description")
        explanations["truncated_description"] = (
            "Description/summary was truncated mid-sentence; re-extract complete sentences from the official page."
        )
    elif not str(row.get("summary") or "").strip() and not str(row.get("about") or "").strip():
        reasons.append("missing_description")
        explanations["missing_description"] = "No summary/about description stored."

    if reasons:
        row["published"] = False
        row["status"] = "draft"
        row["draft_reason"] = ",".join(reasons)[:300]
        _append_review(row, current_status="draft", reasons=reasons, explanations=explanations)
    else:
        published = row.get("published") is True
        row["published"] = published
        row["status"] = "published" if published else "draft"
        if not published:
            review = ev.get("review") if isinstance(ev.get("review"), dict) else {}
            reason = str(review.get("explanation") or "")
            if not reason and isinstance(review.get("draft_reasons"), list):
                reason = ",".join(str(x) for x in review["draft_reasons"])
            row["draft_reason"] = reason[:300]
        else:
            row["draft_reason"] = ""
        _append_review(row, current_status="published" if published else "draft", reasons=[], explanations={})
    return row


# ------------------------------------------------------------------- dedupe
def _richness_score(row: dict) -> int:
    app = str(row.get("application_link") or "")
    src = str(row.get("source_url") or "")
    score = 0
    if _valid_http(app) and not _is_aggregator_url(app):
        score += 100
    if src and not _is_aggregator_url(src):
        score += 20
    if row.get("published") is True:
        score += 10
    if enrichment.sanitize_provider_name(row.get("organizer")):
        score += 25
    for key, weight in (
        ("about", 15), ("summary", 10), ("benefits", 8), ("activities", 8),
        ("key_dates", 8), ("notes", 6), ("contact_email", 5),
        ("image_url", 8), ("organizer_logo_url", 5), ("instructions", 5),
        ("eligibility", 5), ("deadline_date", 5),
    ):
        val = row.get(key)
        if isinstance(val, str) and val.strip():
            score += weight
        elif isinstance(val, (list, dict)) and len(val) > 0:
            score += weight
    return score


def _titles_are_duplicates(a: dict, b: dict) -> bool:
    ta, tb = str(a.get("title") or ""), str(b.get("title") or "")
    if not ta or not tb:
        return False
    # Reuse scraper canonical/fuzzy matcher (provider-insensitive for distinctive titles).
    return bool(core._is_duplicate(
        {"title": ta, "organizer": a.get("organizer") or "",
         "application_link": a.get("application_link") or "",
         "program_key": a.get("program_key") or ""},
        tb, str(b.get("application_link") or ""), str(b.get("organizer") or ""),
    ))


def _url_key(row: dict) -> str:
    app = str(row.get("application_link") or "").strip()
    if not _valid_http(app) or _is_aggregator_url(app):
        return ""
    return url_utils.canonicalize_url(app)


def find_duplicate_groups(rows: list[dict]) -> list[list[dict]]:
    """Find duplicate clusters using canonical URL + token-indexed title match."""
    ordered = sorted(rows, key=lambda r: (-_richness_score(r), str(r.get("created_at") or "")))
    parent: dict[str, str] = {str(r.get("id") or ""): str(r.get("id") or "") for r in ordered}
    by_id: dict[str, dict] = {str(r.get("id") or ""): r for r in ordered}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # 1) Canonical official URL matches.
    url_first: dict[str, str] = {}
    for row in ordered:
        rid = str(row.get("id") or "")
        key = _url_key(row)
        if not key:
            continue
        if key in url_first:
            union(url_first[key], rid)
        else:
            url_first[key] = rid

    # 2) Title matches via an inverted token index (only plausible pairs).
    token_index: dict[str, list[str]] = defaultdict(list)
    title_index: dict[str, list[str]] = defaultdict(list)
    for row in ordered:
        rid = str(row.get("id") or "")
        tokens = url_utils.dedup_title_tokens(str(row.get("title") or ""))
        norm_title = url_utils.normalize_title_for_dedup(str(row.get("title") or ""))
        counts: dict[str, int] = defaultdict(int)
        for tok in tokens:
            for other in token_index[tok]:
                counts[other] += 1
        candidates = {o for o, c in counts.items() if c >= 2}
        if norm_title:
            candidates.update(title_index.get(norm_title, []))
        for other in candidates:
            if _titles_are_duplicates(by_id.get(other, {}), row):
                union(other, rid)
        for tok in tokens:
            token_index[tok].append(rid)
        if norm_title:
            title_index[norm_title].append(rid)

    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in ordered:
        grouped[find(str(row.get("id") or ""))].append(row)
    # Keeper is the richest/first row in each cluster (ordered already richest-first).
    return [g for g in grouped.values() if len(g) > 1]


_DEDUPE_MERGE_FIELDS = (
    "organizer", "about", "summary", "instructions", "benefits", "activities", "key_dates", "notes",
    "contact_email", "required_documents", "eligibility", "tags", "award",
    "deadline", "deadline_date", "deadline_status", "cycle_label", "program_key",
    "image_url", "image_alt", "image_source", "image_status", "image_variants",
    "image_original_url", "image_width", "image_height", "image_bytes", "image_format",
    "organizer_logo_url", "logo_source", "evidence",
)


def merge_duplicate(keeper: dict, dup: dict) -> None:
    for key in _DEDUPE_MERGE_FIELDS:
        cur = keeper.get(key)
        new = dup.get(key)
        cur_empty = cur in (None, "", [], {})
        if cur_empty and new not in (None, "", [], {}):
            keeper[key] = copy.deepcopy(new)
            continue
        if key in ("about", "summary", "instructions") and isinstance(new, str) and isinstance(cur, str):
            if len(new) > len(cur) and not enrichment.is_incomplete_description(new):
                keeper[key] = new
        elif key in ("benefits", "activities", "notes", "required_documents", "tags") and isinstance(new, list):
            if isinstance(cur, list):
                for item in new:
                    if item not in cur:
                        cur.append(item)
        elif key == "key_dates" and isinstance(new, list) and isinstance(cur, list):
            seen = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in cur}
            for item in new:
                sig = json.dumps(item, sort_keys=True, ensure_ascii=False)
                if sig not in seen:
                    seen.add(sig)
                    cur.append(item)
        elif key == "eligibility" and isinstance(new, dict) and isinstance(cur, dict):
            for k, v in new.items():
                if cur.get(k) in (None, "", [], {}) and v not in (None, "", [], {}):
                    cur[k] = copy.deepcopy(v)
    # Always keep the official (non-aggregator) URL + canonical dedup key.
    app = str(keeper.get("application_link") or "")
    if not _valid_http(app) or _is_aggregator_url(app):
        dup_app = str(dup.get("application_link") or "")
        if _valid_http(dup_app) and not _is_aggregator_url(dup_app):
            keeper["application_link"] = dup_app
    key = url_utils.canonicalize_url(str(keeper.get("application_link") or ""))
    if key:
        keeper["dedup_key"] = key
    keeper["program_key"] = quality.normalize_program_key(
        keeper.get("title") or "", keeper.get("organizer") or ""
    )


def run_cleanup(*, client: RestClient, apply: bool, media_only: bool = False,
                dedupe_only: bool = False, log=print) -> dict:
    rows = client.fetch_all("opportunities")
    if rows:
        client.allow_columns = set().union(*(set(r.keys()) for r in rows))
    today = core.today_utc()
    original_by_id = {str(r.get("id")): copy.deepcopy(r) for r in rows}
    work = [copy.deepcopy(r) for r in rows]

    report = {
        "rows": len(work),
        "media_rows_cleared": 0,
        "duplicate_groups": 0,
        "duplicates_removed": 0,
        "expired": 0,
        "drafted_missing_provider": 0,
        "drafted_missing_official_url": 0,
        "drafted_missing_deadline": 0,
        "drafted_truncated_description": 0,
        "drafted_other": 0,
        "apply": bool(apply),
        "samples": [],
    }

    if not dedupe_only:
        for row in work:
            if media_cleanup_decision(row) is not None:
                report["media_rows_cleared"] += 1
                if len(report["samples"]) < 30:
                    report["samples"].append(
                        f"MEDIA {str(row.get('title'))[:72]} :: {url_utils.host_of(str(row.get('application_link') or row.get('source_url') or ''))}"
                    )
            if not media_only:
                enforce_row(row, today)

    if media_only:
        pass
    elif dedupe_only:
        for row in work:
            enforce_row(row, today)
    else:
        pass

    # Dedupe pass (uses the already media-cleaned rows in memory).
    if not media_only:
        groups = find_duplicate_groups(work)
        if not dedupe_only:
            # Refresh status after merging later; still count groups now.
            pass
        delete_ids: set[str] = set()
        for grp in groups:
            keeper = grp[0]
            for dup in grp[1:]:
                merge_duplicate(keeper, dup)
                delete_ids.add(str(dup.get("id")))
            # Re-enforce provider/deadline/description after merge.
            enforce_row(keeper, today)
            report["duplicate_groups"] += 1
            report["duplicates_removed"] += len(grp) - 1
            if len(report["samples"]) < 60:
                report["samples"].append(
                    "DUP keep=" + str(keeper.get("title"))[:60]
                    + " :: drop=" + "; ".join(str(d.get("title"))[:45] for d in grp[1:])
                )
        # Enforce rows not touched by dedupe (only when not dedupe_only; already done above)
        if dedupe_only:
            for row in work:
                if str(row.get("id")) not in delete_ids:
                    enforce_row(row, today)
        work = [r for r in work if str(r.get("id")) not in delete_ids]
        for row in work:
            if isinstance(row.get("evidence"), dict):
                rev = (row["evidence"].get("review") or {})
                if isinstance(rev, dict):
                    if row.get("status") == "expired":
                        report["expired"] += 1
                    elif row.get("published") is False:
                        reasons = rev.get("draft_reasons") or []
                        if "missing_provider" in reasons:
                            report["drafted_missing_provider"] += 1
                        elif "missing_official_url" in reasons:
                            report["drafted_missing_official_url"] += 1
                        elif "missing_deadline" in reasons:
                            report["drafted_missing_deadline"] += 1
                        elif "truncated_description" in reasons:
                            report["drafted_truncated_description"] += 1
                        else:
                            report["drafted_other"] += 1
        if apply:
            # Reassign references from removed dupes to keeper where possible.
            keep_for: dict[str, str] = {}
            for grp in groups:
                k = str(grp[0].get("id"))
                for dup in grp[1:]:
                    keep_for[str(dup.get("id"))] = k
            for dup_id, keep_id in keep_for.items():
                for table in ("saved_opportunities", "info_sessions", "scrape_candidates"):
                    client.reassign_reference(table, "opportunity_id", dup_id, keep_id)
                try:
                    client.delete("opportunities", dup_id)
                except Exception as exc:  # noqa: BLE001
                    log(f"  FAILED delete duplicate {dup_id}: {str(exc)[:160]}")
            for row in work:
                rid = str(row.get("id") or "")
                orig = original_by_id.get(rid) or {}
                patch = {k: v for k, v in row.items() if orig.get(k) != v and k != "id"}
                if patch:
                    try:
                        client.patch("opportunities", rid, patch)
                    except Exception as exc:  # noqa: BLE001
                        log(f"  FAILED patch {rid}: {str(exc)[:160]}")
        elif dedupe_only:
            pass
        if dedupe_only:
            # For dedupe-only also report media/enforcement counts? keep zeros.
            pass
    else:
        if apply:
            for row in work:
                rid = str(row.get("id") or "")
                orig = original_by_id.get(rid) or {}
                patch = {k: v for k, v in row.items() if orig.get(k) != v and k != "id"}
                if patch:
                    try:
                        client.patch("opportunities", rid, patch)
                    except Exception as exc:  # noqa: BLE001
                        log(f"  FAILED patch {rid}: {str(exc)[:160]}")
    report["kept_rows"] = len(work)
    return report


def main_entry(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-time Eureka catalogue cleanup/dedupe")
    parser.add_argument("--apply", action="store_true", help="Write changes (default: dry-run)")
    parser.add_argument("--media-only", action="store_true", help="Only purge aggregator/unverified media")
    parser.add_argument("--dedupe-only", action="store_true", help="Only merge/delete duplicates")
    parser.add_argument("--json", action="store_true", help="Print JSON summary only")
    args = parser.parse_args(argv)
    url = os.getenv("SUPABASE_URL") or os.getenv("VITE_SUPABASE_URL") or ""
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not url or not key:
        print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required", file=sys.stderr)
        return 1
    client = RestClient(url, key)
    report = run_cleanup(
        client=client,
        apply=bool(args.apply),
        media_only=bool(args.media_only),
        dedupe_only=bool(args.dedupe_only),
        log=(lambda *a, **k: None) if args.json else print,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
