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

# Long-form, informative descriptions are expected (about 90-160 words) so
# "About this opportunity" is genuinely useful instead of a one-line teaser.
MAX_ABOUT_WORDS = 160
MAX_LIST_ITEMS = 8
MAX_BENEFITS = 8
MAX_ACTIVITIES = 8
MAX_NOTES = 8
MAX_KEY_DATES = 12
MAX_ITEM_CHARS = 360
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
    """Allow http(s), compressed admin-upload data URLs and local media paths.

    Aggregator/listing/flyer/generic-media hosts are always rejected, even if a
    legacy row or model output tries to save one.
    """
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
    cleaned = sanitize_http_url(raw)
    if not cleaned:
        return ""
    if url_utils.is_blocked_media_url(cleaned):
        return ""
    return cleaned


# ------------------------------------------------------- provider / description
_GENERIC_PROVIDER_RE = re.compile(
    r"^(?:"
    r"(?:the\s+)?official\s+(?:provider|organizer|organiser|organisation|organization|host|source|website|sponsor|body|entity|institution)"
    r"|(?:provider|organizer|organiser|organisation|organization|host|sponsor|source|opportunity\s+provider|opportunity\s+organizer|organiser)"
    r"|unknown(?:\s+(?:provider|organizer|organiser|organization))?"
    r"|not\s+(?:stated|specified|provided|available|listed|known)"
    r"|n/?a|none|tba|tbd|various|other|unlisted|not\s+applicable"
    r")$",
    re.I,
)
_PROVIDER_FROM_TEXT_RE = re.compile(
    r"(?:organized|organised|hosted|offered|administered|provided|presented|run|led|awarded|funded)\s+by\s+"
    r"([A-Z][A-Za-z0-9&.,'’()\-]*(?:\s+(?:of|for|and|&|the|[A-Z][A-Za-z0-9&.,'’()\-]*)){0,12})",
)
_ORG_HINT_RE = re.compile(
    r"\b(?:university|college|school|institute|institution|foundation|trust|fund|"
    r"council|society|association|organization|organisation|agency|ministry|"
    r"department|office|academy|centre|center|commission|authority|board|"
    r"network|alliance|federation|union|group|company|corp|corporation|inc\.?|ltd\.?)\b",
    re.I,
)


def is_generic_provider_name(value) -> bool:
    text = re.sub(r"\s+", " ", str(value or "")).strip(" -–—:;|,")
    if not text:
        return True
    low = text.casefold()
    if re.search(r"world\s*opportunit|opportunit(?:y|ies)\s+(?:hub|desk|portal|tracker|radar)|scholars?\s?bee|student\s?competitions", low):
        return True
    if _GENERIC_PROVIDER_RE.match(text):
        return True
    if re.fullmatch(r"[\W_]+", text):
        return True
    return False


def sanitize_provider_name(value, max_len: int = 160) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip(" -–—:;|,")
    if not text or is_generic_provider_name(text):
        return ""
    text = text[:max_len].strip(" -–—:;|,")
    return text


def extract_provider_name(
    *,
    site_name: str = "",
    page_title: str = "",
    page_text: str = "",
    official_url: str = "",
    opportunity_title: str = "",
) -> str:
    """Best-effort real organiser name from the verified official page only."""
    candidate = sanitize_provider_name(site_name)
    if candidate:
        return candidate
    title = re.sub(r"\s+", " ", str(page_title or "")).strip()
    op_title = re.sub(r"\s+", " ", str(opportunity_title or "")).strip().casefold()
    if title:
        parts = [p.strip(" -–—:;|,") for p in re.split(r"\s*[|–—]\s*|\s+-\s+|\s*:\s*", title) if p.strip()]
        for part in [parts[-1], *parts, parts[0]] if parts else []:
            if not part or is_generic_provider_name(part):
                continue
            if op_title and part.casefold() == op_title:
                continue
            if _ORG_HINT_RE.search(part) or (len(part.split()) <= 10 and part == part.title()):
                cleaned = sanitize_provider_name(part)
                if cleaned and len(cleaned.split()) <= 12:
                    return cleaned
    for match in _PROVIDER_FROM_TEXT_RE.finditer(str(page_text or "")[:40_000]):
        cand = sanitize_provider_name(match.group(1))
        if cand and len(cand.split()) <= 12:
            return cand
    return ""


# ------------------------------------------------------- description completeness
_TRUNCATED_END_RE = re.compile(
    r"(?:\.\.\.|…|[,;:\-–—])\s*$|"
    r"\b(?:and|or|but|with|without|for|from|to|of|in|on|at|by|the|a|an|as|"
    r"including|such\s+as|etc|plus|including\s+the)\s*\.?\s*$",
    re.I,
)


def is_incomplete_description(value) -> bool:
    """True when a description looks cut off mid-sentence/mid-clause."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return False
    if re.search(r"(?:\.\.\.|…)\s*[\"')]*\s*$", text):
        return True
    if text.endswith((",", ";", ":", "–", "—", "-")):
        return True
    words = text.split()
    if not words:
        return True
    last = words[-1].strip(".,;:!?\"')]}").lower()
    if last in (
        "and", "or", "but", "with", "without", "for", "from", "to", "of",
        "in", "on", "at", "by", "the", "a", "an", "as", "including",
        "such", "plus",
    ):
        return True
    # A trailing sentence that starts with a conjunction/comma splice fragment
    # and has no terminal punctuation for a short/medium snippet is suspicious.
    if len(text) >= 80 and not re.search(r"[.!?][\"')\]]?$", text):
        return bool(_TRUNCATED_END_RE.search(text))
    return False


def _last_sentence_boundary(text: str, start: int = 0) -> int:
    best = -1
    for i, ch in enumerate(text):
        if i < start:
            continue
        if ch in ".!?":
            # Ignore common abbreviations/decimals like "e.g." / "3.5".
            prev = text[i - 1] if i > 0 else ""
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if ch == "." and (prev.isdigit() and nxt.isdigit()):
                continue
            best = i
    return best


def complete_sentence_text(value, *, max_chars: int = 900, max_words: int | None = None) -> str:
    """Return whole sentences only, cutting at a sentence boundary when needed."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    text = re.sub(r"(?:\.\.\.|…)+\s*$", "", text).rstrip()
    if is_incomplete_description(text):
        # Keep the complete-sentence prefix; never preserve a dangling tail.
        cut = _last_sentence_boundary(text)
        if cut >= 0:
            text = text[: cut + 1].strip()
        else:
            text = _strip_dangling_end(text).rstrip(" ,;:-–—")
    over_len = len(text) > max_chars
    words = text.split()
    over_words = max_words is not None and len(words) > max_words
    if over_len or over_words:
        limit = len(text) if not over_len else max_chars
        if over_words:
            # Approximate character cap nearest the word boundary.
            limit = min(limit, len(" ".join(words[:max_words])))
        cut = _last_sentence_boundary(text[:limit + 1])
        if cut >= 0:
            text = text[: cut + 1].strip()
        else:
            text = " ".join(text[:limit].split()[:-1]).rstrip(" ,;:-–—")
            text = _strip_dangling_end(text)
    if text and not re.search(r"[.!?][\"')\]]?$", text):
        text = _strip_dangling_end(text).rstrip(" ,;:-–—")
        if text:
            text += "."
    return text[:2000]


def sanitize_summary(value) -> str:
    """Clean opportunity summary: complete sentences, no mid-sentence cuts."""
    return complete_sentence_text(value, max_chars=900)


def is_truncated_description(opp: dict) -> bool:
    if not isinstance(opp, dict):
        return False
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    if ev.get("description_truncated"):
        return True
    for key in ("about", "summary"):
        val = str(opp.get(key) or "").strip()
        if val and is_incomplete_description(val):
            return True
    return False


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


_FRAGMENT_END_WORDS = _DANGLING_WORDS | {
    "is", "are", "was", "were", "will", "be", "been", "has", "have", "had",
    "that", "which", "who", "as", "than", "but", "if", "when", "while",
}
_FRAGMENT_NOTE_RE = re.compile(
    r"^\s*(?:note|notes?|upcoming|info|information|details?|more\s+info(?:rmation)?|"
    r"stay\s+tuned|coming\s+soon|tba|tbd|see\s+below|see\s+above|click\s+here|"
    r"learn\s+more)\b",
    re.I,
)


def _strip_dangling_end(text: str) -> str:
    words = text.split()
    while words and words[-1].strip(".,;:!?\"')]}").lower() in _FRAGMENT_END_WORDS:
        words.pop()
    return " ".join(words).rstrip(" ,;:-–—")


def is_incomplete_fragment(value: object) -> bool:
    """True for headings, truncated phrases and sentence fragments that must
    never be displayed as standalone opportunity information.

    Short noun phrases such as "Tuition" are valid benefit labels and are kept;
    the filter targets obviously broken text like "Note: upcoming info...",
    "Deadline details:", "and accommodation" or trailing ellipses.
    """
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) < 2:
        return True
    if text.endswith(("...", "\u2026")) or text.endswith((":", "\u2013", "\u2014")):
        return True
    words = text.split()
    last = words[-1].strip(".,;:!?\"')]}").lower()
    if last in _FRAGMENT_END_WORDS:
        return True
    if _FRAGMENT_NOTE_RE.match(text):
        # "Note: Contact us..." is fine if it is a full sentence; "Note:
        # upcoming info" or "Upcoming info sessions" without a verb/date is not.
        body = re.sub(r"^\s*(?:note|notes?|info|information|details?)\s*[:\-–—]\s*", "", text, flags=re.I).strip()
        if not body or body.endswith(("...", "\u2026", ":")):
            return True
        if len(body.split()) < 4 and not re.search(r"\d", body):
            return True
        if not re.search(r"[.!?]$", body) and len(body.split()) <= 3:
            return True
    # A single dangling lowercase connective or two-word broken phrase.
    if len(words) == 1 and last in _DANGLING_WORDS:
        return True
    if len(words) <= 2 and re.match(r"^(?:and|or|the|of|for|to|in|on|at|with|by|from)\b", text, re.I):
        return True
    return False


def _complete_sentence(value, max_len: int = MAX_ITEM_CHARS) -> str:
    text = _text(value, max_len)
    text = _BULLET_PREFIX_RE.sub("", text).strip()
    if not text or is_incomplete_fragment(text):
        return ""
    # Repair obvious truncation artefacts at the end of a longer sentence.
    words = text.split()
    if len(words) > 3:
        trimmed = _strip_dangling_end(text)
        if trimmed:
            text = trimmed
    if text.endswith((",", ";", ":")):
        text = text.rstrip(" ,;:-–—")
    if len(text.split()) >= 4 and not re.search(r"[.!?]$", text):
        text = text.rstrip(" ,;:-–—") + "."
    return text


def sanitize_about(value) -> str:
    """Clean an about string: <=160 words, complete sentences, no fragments."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    # Drop a leading heading-like fragment such as "Note: upcoming info".
    if is_incomplete_fragment(text) and len(text.split()) <= 8:
        return ""
    return complete_sentence_text(text, max_chars=2000, max_words=MAX_ABOUT_WORDS)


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
        text = _complete_sentence(item, max_len)
        if not text:
            continue
        key = re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()
        if not key or key in seen:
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
        if is_incomplete_fragment(label):
            continue
        approx_raw = None
        for key in ("approximate", "approx", "estimated", "tentative"):
            if key in item:
                approx_raw = item.get(key)
                break
        if approx_raw is None and "confirmed" in item:
            conf = item.get("confirmed")
            if isinstance(conf, bool):
                approx_raw = not conf
            elif isinstance(conf, str):
                approx_raw = conf.strip().lower() in ("false", "no", "0", "unconfirmed")
        date_status = str(item.get("date_status") or item.get("status") or "").strip().lower()
        if date_status in ("approximate", "approx", "estimated", "tentative", "unconfirmed"):
            approx_raw = True
        approximate = bool(approx_raw) if not isinstance(approx_raw, str) else approx_raw.strip().lower() in ("true", "yes", "1", "approximate", "tentative")
        if re.search(r"\b(?:approx(?:imate(?:ly)?)?\.?|tentative(?:ly)?|expected|estimated|tbc|tba|around|early|late|mid[- ]?)\b", date, re.I):
            approximate = True
        entry: dict = {"label": label, "date": date}
        if iso:
            entry["iso_date"] = iso
        if approximate:
            entry["approximate"] = True
        # Keep the original index for a stable sort of unparseable dates.
        out.append({**entry, "_idx": idx, "_sort": iso or _approx_month_sort(date)})
    out.sort(key=lambda d: (0, d["_sort"]) if d.get("_sort") else (1, f"{d['_idx']:08d}"))
    for entry in out:
        entry.pop("_idx", None)
        entry.pop("_sort", None)
    return out


_MONTH_NAMES = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _approx_month_sort(date: str) -> str:
    """Sort key for approximate month-only dates (e.g. 'mid-March 2027')."""
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s*,?\s*(20\d{2})\b", str(date or ""))
    if not m:
        m2 = re.search(r"\b(20\d{2})\s+([A-Za-z]{3,9})\b", str(date or ""))
        if m2:
            month = _MONTH_NAMES.get(m2.group(2).lower())
            year = int(m2.group(1))
        else:
            return ""
    else:
        month = _MONTH_NAMES.get(m.group(1).lower())
        year = int(m.group(2))
    if not month:
        return ""
    return f"{year:04d}-{month:02d}-01"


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
    benefits = _clean_list(_first_value(out, "benefits", "benefits"), max_items=MAX_BENEFITS)
    activities = _clean_list(_first_value(out, "activities", "activities"), max_items=MAX_ACTIVITIES)
    key_dates = sanitize_key_dates(_first_value(out, "key_dates", "keyDates"))[:MAX_KEY_DATES]
    notes = _clean_list(_first_value(out, "notes", "notes"), max_items=MAX_NOTES)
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
        if d.get("approximate"):
            entry["approximate"] = True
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
    return _clean_list(out, max_items=MAX_BENEFITS)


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
        cleaned = _complete_sentence(line, MAX_ITEM_CHARS)
        if not cleaned:
            continue
        notes.append(cleaned)
        if len(notes) >= MAX_NOTES:
            break
    return notes


def extract_first_email(*texts) -> str:
    for txt in texts:
        if not txt:
            continue
        for match in _EMAIL_FIND_RE.finditer(str(txt)):
            email = sanitize_email(match.group(1))
            if not email:
                continue
            local = email.lower().split("@", 1)[0]
            if email.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")) or local.endswith(
                (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
            ):
                continue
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
    # Notes should surface official contact details (including addresses found
    # on application forms/FAQs) as a complete sentence, not hide them.
    if contact_email and not any(contact_email.lower() in n.lower() for n in notes):
        notes = _clean_list(
            list(notes) + [f"For questions about the application process, contact the organising team at {contact_email}."],
            max_items=MAX_NOTES,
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
    source_url = str(base.get("source_url") or base.get("sourceUrl") or "")
    app_url = str(base.get("application_link") or "")
    source_is_listing = bool(source_url and url_utils.is_aggregator(source_url))
    # Only verified official assets are accepted. Aggregator/listing page
    # images and logos are discarded at intake, never downgraded to "listing".
    if official["image"] and url_utils.same_site_host(official["image"], app_url):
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
    elif source["image"] and not source_is_listing and url_utils.same_site_host(source["image"], source_url):
        image_url = source["image"]
        image_alt = source["image_alt"] or (image_alt if image_url == existing["image_url"] else "")
        if image_url != existing["image_url"]:
            image_source = "official"
            existing["image_variants"] = {}
            existing["image_width"] = None
            existing["image_height"] = None
            existing["image_bytes"] = None
            existing["image_format"] = ""
            existing["image_hash"] = ""
    elif image_url and not image_source:
        image_source = infer_image_source(base, image_url)
    if image_url and (url_utils.is_blocked_media_url(image_url) or image_source == "listing"):
        image_url = ""
        image_alt = ""
        image_source = ""
        existing["image_variants"] = {}
        existing["image_width"] = None
        existing["image_height"] = None
        existing["image_bytes"] = None
        existing["image_format"] = ""
        existing["image_hash"] = ""

    # Never adopt a listing/aggregator site's own logo as the organiser logo.
    source_logo = "" if source_is_listing else source["logo"]
    official_logo = official["logo"] if url_utils.same_site_host(official["logo"], app_url) else ""
    organizer_logo_url = official_logo or source_logo or existing["organizer_logo_url"]
    if organizer_logo_url and (
        url_utils.is_blocked_media_url(organizer_logo_url)
        or url_utils.is_aggregator(organizer_logo_url)
        or image_source == "listing"
    ):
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
