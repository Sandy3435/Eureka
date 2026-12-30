"""Structured opportunity detail content and official media helpers.

Pure, deterministic helpers shared by the scraper, the LLM validator and the
backfill script. Nothing here performs network or database I/O.

The canonical bridge shape stored under ``evidence.detail`` is camelCase (the
same shape the frontend reads):

    detail = {
        "about": str,
        "benefits": [str, ...],
        "activities": [str, ...],
        "keyDates": [{"label": str, "date": str, "isoDate": str?}, ...],
        "notes": [str, ...],
        "contactEmail": str,
        "imageUrl": str,
        "imageAlt": str,
        "imageSource": str,
        "imageAttribution": str,
        "imageStatus": str,
        "imageCheckedAt": str,
        "imageHash": str,
        "imageWidth": int | None,
        "imageHeight": int | None,
        "imageBytes": int | None,
        "imageFormat": str,
        "imageVariants": {width: url, ...},
        "imageOriginalUrl": str,
        "organizerLogoUrl": str,
        "logoSource": str,
    }

The Supabase columns / model output use snake_case. ``sanitize_detail_fields``
keeps the top-level snake_case fields in sync and ``merge_detail_into_evidence``
writes the camelCase bridge copy.
"""

from __future__ import annotations

import datetime
import re
from urllib.parse import urlparse

import url_utils

MAX_ABOUT_WORDS = 70
MAX_LIST_ITEMS = 6
MAX_ITEM_CHARS = 300
MAX_DATE_LABEL_CHARS = 160
MAX_DATE_CHARS = 120
MAX_EMAIL_CHARS = 254
MAX_URL_CHARS = 2000
MAX_IMAGE_ALT_CHARS = 300
MAX_IMAGE_SOURCE_CHARS = 40
MAX_IMAGE_ATTRIBUTION_CHARS = 240
MAX_IMAGE_HASH_CHARS = 64
MAX_IMAGE_FORMAT_CHARS = 16
MAX_IMAGE_URL_CHARS = 4_500_000  # admin uploads may be compressed base64 data URLs

IMAGE_SOURCES = (
    "og_image", "json_ld", "content_img",
    "logo_card", "stock", "monogram",
    "official", "listing", "admin_upload",
)
IMAGE_STATUSES = ("ready", "fallback", "failed", "missing", "removed")
LOGO_SOURCES = (
    "apple_touch_icon", "manifest_icon", "icon", "favicon",
    "google_s2", "duckduckgo", "monogram",
    # legacy values kept readable so old rows still display until repaired
    "svg_logo", "json_ld_logo", "header_logo", "official", "listing", "admin_upload",
)
MEDIA_TIERS = ("opportunity_og", "opportunity_hero", "host_homepage", "logo_card")

DETAIL_SNAKE_KEYS = (
    "about",
    "benefits",
    "activities",
    "key_dates",
    "notes",
    "contact_email",
    "image_url",
    "image_alt",
    "image_source",
    "image_attribution",
    "image_status",
    "image_checked_at",
    "image_hash",
    "image_width",
    "image_height",
    "image_bytes",
    "image_format",
    "image_variants",
    "image_original_url",
    "organizer_logo_url",
    "logo_source",
    "media_tier",
    "logo_original_url",
    "logo_width",
    "logo_height",
)
DETAIL_CAMEL_KEYS = (
    "about",
    "benefits",
    "activities",
    "keyDates",
    "notes",
    "contactEmail",
    "imageUrl",
    "imageAlt",
    "imageSource",
    "imageAttribution",
    "imageStatus",
    "imageCheckedAt",
    "imageHash",
    "imageWidth",
    "imageHeight",
    "imageBytes",
    "imageFormat",
    "imageVariants",
    "imageOriginalUrl",
    "organizerLogoUrl",
    "logoSource",
    "mediaTier",
    "logoOriginalUrl",
    "logoWidth",
    "logoHeight",
)
_SNAKE_TO_CAMEL = {
    "about": "about",
    "benefits": "benefits",
    "activities": "activities",
    "key_dates": "keyDates",
    "notes": "notes",
    "contact_email": "contactEmail",
    "image_url": "imageUrl",
    "image_alt": "imageAlt",
    "image_source": "imageSource",
    "image_attribution": "imageAttribution",
    "image_status": "imageStatus",
    "image_checked_at": "imageCheckedAt",
    "image_hash": "imageHash",
    "image_width": "imageWidth",
    "image_height": "imageHeight",
    "image_bytes": "imageBytes",
    "image_format": "imageFormat",
    "image_variants": "imageVariants",
    "image_original_url": "imageOriginalUrl",
    "organizer_logo_url": "organizerLogoUrl",
    "logo_source": "logoSource",
    "media_tier": "mediaTier",
    "logo_original_url": "logoOriginalUrl",
    "logo_width": "logoWidth",
    "logo_height": "logoHeight",
}
_CAMEL_TO_SNAKE = {v: k for k, v in _SNAKE_TO_CAMEL.items()}

_EMAIL_FULL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}$")
_EMAIL_FIND_RE = re.compile(
    r"(?<![A-Za-z0-9._%+\-])([A-Za-z0-9._%+\-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24})(?![A-Za-z0-9\-])"
)

_DANGLING_WORDS = {
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of",
    "on", "or", "the", "to", "with", "without", "via", "per", "plus",
}

_BENEFIT_GENERIC_ONLY = {
    "fully funded", "fully-funded", "full funding", "full ride", "full-ride",
    "funded", "funding", "scholarship", "fellowship", "opportunity", "award",
    "grant", "yes", "none", "n/a", "na", "various", "see page",
}
_BENEFIT_LABEL_RE = re.compile(
    r"^(?:(?:fully[\s\-]*funded|full[\s\-]*ride|funding|funded|benefits?|award|"
    r"what\s+you\s+get|what(?:'s|\s+is)\s+covered|package|support|financial\s+support)"
    r"\s*[:\-–—]\s*)+",
    re.I,
)
_BENEFIT_SENTENCE_PREFIX_RE = re.compile(
    r"^(?:(?:(?:the|this)\s+)?(?:scholarship|fellowship|programme|program|award|grant|"
    r"opportunity|fund|package|it|recipients?|selected\s+\w+)\s+)?"
    r"(?:offers?|provides?|covers?|includes?|awards?|gives?|funds?|receives?|receive)\s+",
    re.I,
)

_CAVEAT_HEADING_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:hidden\s+)?(?:caveats?\s*(?:&|and)\s*costs?|"
    r"costs?\s*(?:&|and)\s*caveats?)\s*:?\s*$",
    re.I,
)
_NEXT_SECTION_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:upcoming\s+info\s+sessions?|info\s+sessions?|"
    r"webinars?|how\s+to\s+apply|application\s+steps?|required\s+documents?|"
    r"eligibility|deadline(?:\s+details)?|contact(?:\s+us)?|about(?:\s+the)?)\b.*$",
    re.I,
)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•·▪◦–—]\s+|\d+[.)]\s+)")


# ------------------------------------------------------------------ primitives
def _text(value, max_len: int = MAX_ITEM_CHARS) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:max_len]


def is_valid_email(value) -> bool:
    s = _text(value, MAX_EMAIL_CHARS)
    if not s or len(s) > MAX_EMAIL_CHARS:
        return False
    if s.lower().startswith("mailto:"):
        s = s[7:]
    return bool(_EMAIL_FULL_RE.match(s))


def sanitize_email(value) -> str:
    s = _text(value, MAX_EMAIL_CHARS)
    if s.lower().startswith("mailto:"):
        s = s[7:].strip()
    s = s.strip(" \t\r\n<>()[]{}.,;:\"'")
    if s and is_valid_email(s):
        return s[:MAX_EMAIL_CHARS]
    return ""


def sanitize_http_url(value) -> str:
    s = _text(value, MAX_URL_CHARS)
    if not s:
        return ""
    try:
        p = urlparse(s)
    except Exception:  # noqa: BLE001
        return ""
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return ""
    return s[:MAX_URL_CHARS]


def sanitize_image_url(value) -> str:
    """Allow http(s), compressed admin-upload data URLs and local media paths."""
    if value is None:
        return ""
    raw = re.sub(r"\s+", "", str(value))
    if not raw:
        return ""
    if re.match(r"^data:image/(png|jpe?g|webp|gif|svg\+xml);base64,[A-Za-z0-9+/=]+$", raw, re.I):
        if raw.lower().startswith("data:image/svg+xml"):
            if len(raw) > 600_000:
                return ""
            # Generated SVG cards are allowed, but never active SVG payloads.
            try:
                import base64 as _b64
                body = _b64.b64decode(raw.split(",", 1)[1], validate=True).decode("utf-8", "ignore").lower()
            except Exception:  # noqa: BLE001
                return ""
            if not body.lstrip().startswith("<svg") or any(
                tok in body for tok in (
                    "<script", "javascript:", "onload=", "onerror=", "onclick=",
                    "<foreignobject", "<iframe", "expression(",
                )
            ):
                return ""
        return raw[:MAX_IMAGE_URL_CHARS]
    if raw.startswith("/opportunity-media/") and ".." not in raw:
        return raw[:500]
    return sanitize_http_url(raw)


def _sanitize_int(value, max_value: int = 100_000) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return None
    if n <= 0 or n > max_value:
        return None
    return n


def sanitize_image_variants(value) -> dict:
    if not isinstance(value, dict):
        return {}
    out: dict = {}
    for key, url in value.items():
        k = str(key).strip().lower().replace("w", "")
        if not k.isdigit():
            continue
        clean = sanitize_image_url(url)
        if clean and len(out) < 6:
            out[k] = clean
    return out


def sanitize_about(value) -> str:
    """Trim an about string to <=70 words at a word boundary, ending cleanly."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    words = text.split()
    truncated = False
    if len(words) > MAX_ABOUT_WORDS:
        words = words[:MAX_ABOUT_WORDS]
        truncated = True
    if truncated:
        while words and words[-1].strip(".,;:!?\"')]}").lower() in _DANGLING_WORDS:
            words.pop()
        text = " ".join(words).rstrip(" ,;:-–—")
        if not text:
            return ""
        if not re.search(r"[.!?…]$", text):
            text += "."
    return text


def parse_iso_date(value) -> str | None:
    """Best-effort parse of common date strings to YYYY-MM-DD."""
    if value is None:
        return None
    s = re.sub(r"\s+", " ", str(value)).strip()
    if not s:
        return None
    if re.search(r"rolling|ongoing|varies|not specified|n/?a\b", s, re.I):
        return None
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?$", s)
    if m:
        try:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return None
    # Strip ordinal suffixes ("15th January 2027", "January 15th, 2027").
    cleaned = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", s, flags=re.I)
    cleaned = cleaned.replace("Sept.", "Sep").replace("Sept ", "Sep ")
    cleaned = re.sub(r"\s*[-–—]\s*.*$", "", cleaned) if re.search(r"\d", cleaned) and " to " not in cleaned.lower() else cleaned
    for fmt in (
        "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y",
        "%B %d %Y", "%b %d %Y", "%d %B, %Y", "%d %b, %Y",
        "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d.%m.%Y",
    ):
        try:
            return datetime.datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _clean_list(value, max_items: int = MAX_LIST_ITEMS, max_len: int = MAX_ITEM_CHARS) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw_items = re.split(r"[\n;]+", value)
    elif isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    else:
        raw_items = [value]
    out: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        if isinstance(item, dict):
            item = item.get("text") or item.get("label") or item.get("value") or ""
        text = _text(item, max_len)
        text = _BULLET_PREFIX_RE.sub("", text).strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
        if len(out) >= max_items:
            break
    return out


def sanitize_key_dates(value) -> list[dict]:
    """Normalize key dates to [{label, date, iso_date?}] sorted chronologically."""
    if value is None:
        return []
    if isinstance(value, dict):
        items = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    elif isinstance(value, str):
        return []
    else:
        return []
    out: list[dict] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        label = _text(item.get("label") or item.get("name"), MAX_DATE_LABEL_CHARS)
        date = _text(item.get("date") or item.get("date_text"), MAX_DATE_CHARS)
        if not label or not date:
            continue
        raw_iso = item.get("iso_date") or item.get("isoDate")
        iso = parse_iso_date(raw_iso) or parse_iso_date(date)
        entry: dict = {"label": label, "date": date}
        if iso:
            entry["iso_date"] = iso
        # Keep the original index for a stable sort of unparseable dates.
        out.append({**entry, "_idx": idx})
    out.sort(key=lambda d: (0, d["iso_date"]) if d.get("iso_date") else (1, f"{d['_idx']:08d}"))
    for entry in out:
        entry.pop("_idx", None)
    return out


def _first_value(opp: dict, snake: str, camel: str):
    if snake in opp and opp.get(snake) not in (None, "", [], {}):
        return opp.get(snake)
    if camel in opp and opp.get(camel) not in (None, "", [], {}):
        return opp.get(camel)
    if snake in opp:
        return opp.get(snake)
    return opp.get(camel)


def sanitize_detail_fields(opp: dict) -> dict:
    """Return a copy of `opp` with normalized detail fields (snake_case)."""
    out = dict(opp) if isinstance(opp, dict) else {}
    about = sanitize_about(_first_value(out, "about", "about"))
    benefits = _clean_list(_first_value(out, "benefits", "benefits"))
    activities = _clean_list(_first_value(out, "activities", "activities"))
    key_dates = sanitize_key_dates(_first_value(out, "key_dates", "keyDates"))
    notes = _clean_list(_first_value(out, "notes", "notes"))
    contact_email = sanitize_email(_first_value(out, "contact_email", "contactEmail"))
    image_url = sanitize_image_url(_first_value(out, "image_url", "imageUrl"))
    image_alt = _text(_first_value(out, "image_alt", "imageAlt"), MAX_IMAGE_ALT_CHARS)
    image_source = _text(_first_value(out, "image_source", "imageSource"), MAX_IMAGE_SOURCE_CHARS).lower()
    if image_source not in IMAGE_SOURCES:
        image_source = ""
    image_attribution = _text(
        _first_value(out, "image_attribution", "imageAttribution"), MAX_IMAGE_ATTRIBUTION_CHARS
    )
    image_status = _text(_first_value(out, "image_status", "imageStatus"), 20).lower()
    if image_status not in IMAGE_STATUSES:
        image_status = ""
    image_checked_at = _text(_first_value(out, "image_checked_at", "imageCheckedAt"), 40)
    image_hash = _text(_first_value(out, "image_hash", "imageHash"), MAX_IMAGE_HASH_CHARS).lower()
    if image_hash and not re.match(r"^[0-9a-f]+$", image_hash):
        image_hash = ""
    image_width = _sanitize_int(_first_value(out, "image_width", "imageWidth"))
    image_height = _sanitize_int(_first_value(out, "image_height", "imageHeight"))
    image_bytes = _sanitize_int(_first_value(out, "image_bytes", "imageBytes"), 50_000_000)
    image_format = _text(_first_value(out, "image_format", "imageFormat"), MAX_IMAGE_FORMAT_CHARS).lower()
    image_variants = sanitize_image_variants(
        _first_value(out, "image_variants", "imageVariants")
    )
    image_original_url = sanitize_http_url(
        _first_value(out, "image_original_url", "imageOriginalUrl")
    )
    organizer_logo_url = sanitize_image_url(
        _first_value(out, "organizer_logo_url", "organizerLogoUrl")
    )
    logo_source = _text(_first_value(out, "logo_source", "logoSource"), MAX_IMAGE_SOURCE_CHARS).lower()
    if logo_source not in LOGO_SOURCES:
        logo_source = ""
    media_tier = _text(_first_value(out, "media_tier", "mediaTier"), MAX_IMAGE_SOURCE_CHARS).lower()
    if media_tier not in MEDIA_TIERS:
        media_tier = ""
    logo_original_url = sanitize_http_url(
        _first_value(out, "logo_original_url", "logoOriginalUrl")
    )
    logo_width = _sanitize_int(_first_value(out, "logo_width", "logoWidth"))
    logo_height = _sanitize_int(_first_value(out, "logo_height", "logoHeight"))
    if not image_url:
        image_source = ""
        image_variants = {}
        image_width = None
        image_height = None
        image_bytes = None
        image_format = ""
        image_hash = ""
    if not image_attribution:
        image_attribution = ""
    if not organizer_logo_url:
        logo_source = ""

    out.update({
        "about": about,
        "benefits": benefits,
        "activities": activities,
        "key_dates": key_dates,
        "notes": notes,
        "contact_email": contact_email,
        "image_url": image_url,
        "image_alt": image_alt,
        "image_source": image_source,
        "image_attribution": image_attribution,
        "image_status": image_status,
        "image_checked_at": image_checked_at,
        "image_hash": image_hash,
        "image_width": image_width,
        "image_height": image_height,
        "image_bytes": image_bytes,
        "image_format": image_format,
        "image_variants": image_variants,
        "image_original_url": image_original_url,
        "organizer_logo_url": organizer_logo_url,
        "logo_source": logo_source,
        "media_tier": media_tier,
        "logo_original_url": logo_original_url,
        "logo_width": logo_width,
        "logo_height": logo_height,
    })
    return out


# ------------------------------------------------------------ detail conversion
def detail_to_fields(detail) -> dict:
    """Convert either a camelCase detail or snake_case field dict to snake_case."""
    src = detail if isinstance(detail, dict) else {}
    fields: dict = {}
    for snake, camel in _SNAKE_TO_CAMEL.items():
        val = _first_value(src, snake, camel)
        if snake == "key_dates" and isinstance(val, list):
            converted = []
            for item in val:
                if not isinstance(item, dict):
                    continue
                entry = dict(item)
                if "isoDate" in entry and "iso_date" not in entry:
                    entry["iso_date"] = entry.get("isoDate")
                entry.pop("isoDate", None)
                converted.append(entry)
            val = converted
        fields[snake] = val
    return sanitize_detail_fields(fields)


def detail_from_fields(opp) -> dict:
    """Build the canonical camelCase detail object from snake/camel fields."""
    clean = sanitize_detail_fields(opp)
    dates = []
    for d in clean.get("key_dates") or []:
        entry = {"label": d.get("label", ""), "date": d.get("date", "")}
        if d.get("iso_date"):
            entry["isoDate"] = d["iso_date"]
        dates.append(entry)
    return {
        "about": clean["about"],
        "benefits": list(clean["benefits"]),
        "activities": list(clean["activities"]),
        "keyDates": dates,
        "notes": list(clean["notes"]),
        "contactEmail": clean["contact_email"],
        "imageUrl": clean["image_url"],
        "imageAlt": clean["image_alt"],
        "imageSource": clean["image_source"],
        "imageAttribution": clean["image_attribution"],
        "imageStatus": clean["image_status"],
        "imageCheckedAt": clean["image_checked_at"],
        "imageHash": clean["image_hash"],
        "imageWidth": clean["image_width"],
        "imageHeight": clean["image_height"],
        "imageBytes": clean["image_bytes"],
        "imageFormat": clean["image_format"],
        "imageVariants": dict(clean["image_variants"]),
        "imageOriginalUrl": clean["image_original_url"],
        "organizerLogoUrl": clean["organizer_logo_url"],
        "logoSource": clean["logo_source"],
        "mediaTier": clean["media_tier"],
        "logoOriginalUrl": clean["logo_original_url"],
        "logoWidth": clean["logo_width"],
        "logoHeight": clean["logo_height"],
    }


def merge_detail_into_evidence(evidence, detail) -> dict:
    """Return a new evidence dict with camelCase `detail` merged in."""
    ev = dict(evidence) if isinstance(evidence, dict) else {}
    fields = detail_to_fields(detail)
    ev["detail"] = detail_from_fields(fields)
    return ev


# -------------------------------------------------------------- deterministic derivation
def _clean_summary_for_about(summary) -> str:
    s = re.sub(r"\s+", " ", str(summary or "")).strip()
    if not s:
        return ""
    words = s.split()
    if s[-1] not in ".!?…\"')]}":
        last = words[-1] if words else ""
        looks_partial = False
        low_last = last.strip(".,;:").lower()
        if len(s) >= 250:
            looks_partial = True
        elif len(low_last) >= 3 and low_last.isalpha():
            for w in words[:-1]:
                wl = w.strip(".,;:!?\"'()[]").lower()
                if len(wl) > len(low_last) + 1 and wl.startswith(low_last):
                    looks_partial = True
                    break
        if looks_partial and len(words) > 1:
            words = words[:-1]
            s = " ".join(words).rstrip(" ,;:-–—")
    if s and s[-1] not in ".!?…":
        # Prefer dropping a short truncated trailing clause after a complete sentence.
        last_end = max(s.rfind("."), s.rfind("!"), s.rfind("?"))
        if last_end >= 60 and len(s) - (last_end + 1) <= 140:
            s = s[: last_end + 1]
        else:
            s = s.rstrip(" ,;:-–—")
            ws = s.split()
            while ws and ws[-1].strip(".,;:!?\"").lower() in _DANGLING_WORDS:
                ws.pop()
            s = " ".join(ws)
            if s and s[-1] not in ".!?…":
                s += "."
    return sanitize_about(s)


def _clauses_from_benefit_source(text: str) -> list[str]:
    s = _text(text, 1000)
    if not s:
        return []
    # Strip leading generic labels/sentence intro repeatedly.
    for _ in range(3):
        before = s
        s = _BENEFIT_LABEL_RE.sub("", s).strip()
        s = _BENEFIT_SENTENCE_PREFIX_RE.sub("", s).strip()
        if s == before:
            break
    s = s.rstrip(" .;")
    if not s:
        return []
    out: list[str] = []
    # Keep a trailing "+" attached to a number ($100,000+) intact; split only
    # standalone separators like "Stipend + mentorship" or semicolons.
    for part in re.split(r"[;\n]|(?<!\d)\+", s):
        part = part.strip(" .")
        if not part:
            continue
        comma_parts = [c.strip(" .") for c in re.split(r",\s+", part) if c.strip(" .")]
        if len(comma_parts) > 1 and all(len(c.split()) <= 8 for c in comma_parts):
            pieces = comma_parts
        else:
            pieces = [part]
        for piece in pieces:
            piece = re.sub(r"^(?:and|or)\s+", "", piece.strip(" ."), flags=re.I).strip()
            if piece:
                out.append(piece)
    return out


def derive_benefits(opp: dict) -> list[str]:
    """Benefits only from `award` and/or a *verified* funding evidence quote."""
    sources: list[str] = []
    award = opp.get("award")
    if award:
        sources.append(str(award))
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    funding = ev.get("funding")
    if isinstance(funding, dict) and funding.get("verified") is True:
        quote = funding.get("quote")
        if quote:
            sources.append(str(quote))
    out: list[str] = []
    seen: set[str] = set()
    for src in sources:
        for clause in _clauses_from_benefit_source(src):
            clause = _BENEFIT_LABEL_RE.sub("", clause).strip(" .:-–—")
            clause = _text(clause, MAX_ITEM_CHARS)
            if not clause:
                continue
            low = clause.casefold().strip(" .")
            if low in _BENEFIT_GENERIC_ONLY:
                continue
            if any(ch.isalpha() for ch in clause) is False and not any(ch.isdigit() for ch in clause):
                continue
            if low in seen:
                continue
            seen.add(low)
            out.append(clause)
            if len(out) >= MAX_LIST_ITEMS:
                return out
        # The award field is already the concise benefit summary; only fall back
        # to the longer funding evidence quote when the award yielded nothing.
        if out:
            break
    return out


def extract_caveat_notes(instructions) -> list[str]:
    """Extract notes from the Hidden Caveats & Costs section of instructions."""
    text = str(instructions or "")
    if not text.strip():
        return []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    notes: list[str] = []
    in_section = False
    for raw_line in lines:
        line = raw_line.strip()
        if not in_section:
            if _CAVEAT_HEADING_RE.match(line):
                in_section = True
            continue
        if not line:
            continue
        if _CAVEAT_HEADING_RE.match(line):
            continue
        if not _BULLET_PREFIX_RE.match(line) and (
            _NEXT_SECTION_RE.match(line) or re.match(r"^#{1,6}\s+\S", line)
        ):
            break
        cleaned = _BULLET_PREFIX_RE.sub("", line).strip()
        cleaned = _text(cleaned, MAX_ITEM_CHARS)
        if not cleaned:
            continue
        notes.append(cleaned)
        if len(notes) >= MAX_LIST_ITEMS:
            break
    return notes


def extract_first_email(*texts) -> str:
    for txt in texts:
        if not txt:
            continue
        for match in _EMAIL_FIND_RE.finditer(str(txt)):
            email = sanitize_email(match.group(1))
            if email and not email.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")):
                return email
    return ""


def _host(url) -> str:
    try:
        h = urlparse(str(url or "")).netloc.lower().split(":")[0]
    except Exception:  # noqa: BLE001
        return ""
    return h[4:] if h.startswith("www.") else h


def _same_site(host_a: str, host_b: str) -> bool:
    if not host_a or not host_b:
        return False
    if host_a == host_b:
        return True
    a = host_a.split(".")
    b = host_b.split(".")
    if len(a) >= 2 and len(b) >= 2:
        return a[-2:] == b[-2:]
    return False


def infer_image_source(opp: dict, image_url: str = "") -> str:
    image_url = image_url or str(opp.get("image_url") or opp.get("imageUrl") or "")
    if not image_url:
        return ""
    app_url = str(opp.get("application_link") or "")
    source_url = str(opp.get("source_url") or opp.get("sourceUrl") or "")
    img_host = _host(image_url)
    app_host = _host(app_url)
    source_host = _host(source_url)
    if app_host and _same_site(img_host, app_host):
        return "official"
    if source_url and url_utils.is_aggregator(source_url):
        return "listing"
    if source_host and img_host and _same_site(img_host, source_host):
        if url_utils.is_aggregator(source_url):
            return "listing"
        if app_host and _same_site(source_host, app_host):
            return "official"
    return ""


def derive_detail_fields(opp: dict, page_text: str = "") -> dict:
    """Deterministically derive missing detail fields from existing row data.

    Never invents benefits, activities, notes or dates: every value comes from
    an explicit field already on the row or from its existing instructions
    Hidden Caveats section.
    """
    src = dict(opp) if isinstance(opp, dict) else {}
    existing = sanitize_detail_fields(src)

    about = existing["about"] or _clean_summary_for_about(src.get("summary"))

    benefits = existing["benefits"] or derive_benefits(src)
    # Explicit activities only; never inferred from free text.
    activities = existing["activities"]

    key_dates = list(existing["key_dates"])
    deadline_iso = parse_iso_date(src.get("deadline_date"))
    deadline_raw = ""
    if deadline_iso:
        deadline_raw = str(src.get("deadline_date") or deadline_iso).strip()
    else:
        deadline_raw = str(src.get("deadline") or "").strip()
        deadline_iso = parse_iso_date(deadline_raw)
    if deadline_iso:
        label = "Application deadline"
        duplicate = any(
            (d.get("iso_date") == deadline_iso and d.get("label", "").casefold() == label.casefold())
            or (d.get("iso_date") == deadline_iso and d.get("date") == deadline_raw)
            for d in key_dates
        )
        if not duplicate:
            key_dates.append({"label": label, "date": deadline_raw or deadline_iso, "iso_date": deadline_iso})
    key_dates = sanitize_key_dates(key_dates)

    explicit_notes = _clean_list(_first_value(src, "notes", "notes"))
    extracted_notes = extract_caveat_notes(src.get("instructions"))
    notes = _clean_list(list(explicit_notes) + extracted_notes)

    page_text_val = page_text or str(src.get("page_text") or src.get("pageText") or "")
    contact_email = existing["contact_email"] or extract_first_email(
        src.get("instructions"), page_text_val
    )

    image_url = existing["image_url"]
    image_alt = existing["image_alt"]
    image_source = existing["image_source"]
    if image_url and not image_source:
        image_source = infer_image_source(src, image_url)
    if image_url and not existing["image_status"]:
        existing["image_status"] = "ready" if image_source in ("og_image", "twitter_image", "json_ld", "content_img", "stock", "official", "listing", "admin_upload") else "fallback"
    organizer_logo_url = existing["organizer_logo_url"]

    derived = {
        "about": about,
        "benefits": benefits,
        "activities": activities,
        "key_dates": key_dates,
        "notes": notes,
        "contact_email": contact_email,
        "image_url": image_url,
        "image_alt": image_alt,
        "image_source": image_source,
        "image_attribution": existing["image_attribution"],
        "image_status": existing["image_status"],
        "image_checked_at": existing["image_checked_at"],
        "image_hash": existing["image_hash"],
        "image_width": existing["image_width"],
        "image_height": existing["image_height"],
        "image_bytes": existing["image_bytes"],
        "image_format": existing["image_format"],
        "image_variants": existing["image_variants"],
        "image_original_url": existing["image_original_url"],
        "organizer_logo_url": organizer_logo_url,
        "logo_source": existing["logo_source"],
    }
    return sanitize_detail_fields(derived)


# ------------------------------------------------------------------ media assets
def _clean_asset_dict(assets) -> dict:
    assets = assets if isinstance(assets, dict) else {}
    return {
        "image": sanitize_http_url(assets.get("image")),
        "image_alt": _text(assets.get("image_alt"), MAX_IMAGE_ALT_CHARS),
        "logo": sanitize_http_url(assets.get("logo")),
    }


def apply_detail_enrichment(
    opp: dict,
    source_assets: dict | None = None,
    official_assets: dict | None = None,
    page_text: str = "",
) -> dict:
    """Attach derived detail fields + prefer official media over source media.

    Returns a new opportunity dict with snake_case detail fields synced and
    `evidence.detail` updated with the camelCase bridge shape.
    """
    base = dict(opp) if isinstance(opp, dict) else {}
    source = _clean_asset_dict(source_assets)
    official = _clean_asset_dict(official_assets)
    existing = sanitize_detail_fields(base)

    image_url = existing["image_url"]
    image_alt = existing["image_alt"]
    image_source = existing["image_source"]
    if official["image"]:
        image_url = official["image"]
        image_alt = official["image_alt"] or (image_alt if image_url == existing["image_url"] else "")
        if image_url != existing["image_url"]:
            image_source = "official"
            existing["image_variants"] = {}
            existing["image_width"] = None
            existing["image_height"] = None
            existing["image_bytes"] = None
            existing["image_format"] = ""
            existing["image_hash"] = ""
    elif source["image"]:
        image_url = source["image"]
        image_alt = source["image_alt"] or (image_alt if image_url == existing["image_url"] else "")
        if image_url != existing["image_url"]:
            image_source = "listing"
            existing["image_variants"] = {}
            existing["image_width"] = None
            existing["image_height"] = None
            existing["image_bytes"] = None
            existing["image_format"] = ""
            existing["image_hash"] = ""
    elif image_url and not image_source:
        image_source = infer_image_source(base, image_url)

    # Never adopt a listing/aggregator site's own logo as the organiser logo.
    source_url = str(base.get("source_url") or base.get("sourceUrl") or "")
    source_logo = "" if (source_url and url_utils.is_aggregator(source_url)) else source["logo"]
    organizer_logo_url = official["logo"] or source_logo or existing["organizer_logo_url"]
    if organizer_logo_url and url_utils.is_aggregator(organizer_logo_url):
        organizer_logo_url = ""

    base.update({
        "image_url": image_url,
        "image_alt": image_alt,
        "image_source": image_source,
        "image_attribution": existing["image_attribution"],
        "image_status": existing["image_status"],
        "image_checked_at": existing["image_checked_at"],
        "image_hash": existing["image_hash"],
        "image_width": existing["image_width"],
        "image_height": existing["image_height"],
        "image_bytes": existing["image_bytes"],
        "image_format": existing["image_format"],
        "image_variants": existing["image_variants"],
        "image_original_url": existing["image_original_url"],
        "organizer_logo_url": organizer_logo_url,
        "logo_source": existing["logo_source"],
    })
    derived = derive_detail_fields(base, page_text=page_text)
    base.update(derived)
    if isinstance(base.get("evidence"), dict):
        base["evidence"] = merge_detail_into_evidence(
            base["evidence"], detail_from_fields(derived)
        )
    return base


def extract_page_assets(html_or_tree, base_url: str) -> dict:
    """Wrapper around webfetch page-asset extraction (kept import-light)."""
    try:
        import webfetch
        return webfetch.extract_page_assets(html_or_tree, base_url)
    except Exception:  # noqa: BLE001
        return {"image": "", "image_alt": "", "logo": ""}
