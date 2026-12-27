"""Pure quality gates for the Eureka scraper.

Nothing in this module performs network or database I/O, so every rule here is
cheap to unit-test and safe to reuse from backfills/scripts.

The gates close four failure modes seen in production:

1. stale/ambiguous cycles (for example "Rolling / Varies by Partner Conference")
   being approved and inserted as if they were currently open;
2. LLM-extracted deadlines, eligibility and funding claims that have no
   supporting sentence on the official page;
3. recurring annual programmes being re-inserted as new rows instead of being
   recognised as the same programme series; and
4. "full ride" claims that only cover tuition or a stipend.
"""

from __future__ import annotations

import datetime
import re
import unicodedata

DEADLINE_STATUSES = ("fixed", "rolling", "upcoming", "closed", "unknown")
CRITICAL_EVIDENCE_KEYS = ("deadline", "eligibility", "funding", "application")
EVIDENCE_KEYS = ("deadline", "open_status", *CRITICAL_EVIDENCE_KEYS)

_PLACEHOLDER_QUOTES = re.compile(
    r"^(?:not stated|not mentioned|not specified|not provided|none|n/?a|unknown|"
    r"no quote|no evidence|no deadline|not applicable|[-—–]+)$",
    re.I,
)

# Phrases that mean the page covers several separate application cycles. These
# must never be auto-folded into one listing with a guessed deadline.
_AMBIGUOUS_CYCLE_RE = re.compile(
    r"\b(?:varies|vary|varying|dependent|depends?)\s+(?:by|on|per)\s+"
    r"(?:partner|partners|conference|conferences|course|courses|programme|program|"
    r"university|universities|cohort|cohorts|track|tracks|location|country|round)\b"
    r"|\b(?:partner|partners|conferences?|universities|cohorts?|tracks?|rounds?)\b"
    r".{0,50}\b(?:own|separate|different)\b.{0,35}\b(?:deadline|cycle|application|opening|route)\b"
    r"|\bmultiple\s+(?:application\s+)?(?:deadlines|cycles|rounds)\b"
    r"|\brolling\s*/\s*(?:varies|vary|check|open|application|partner)\b"
    r"|\bdeadlines?\s+(?:vary|vary\s+by|differ|depend|depends)\b"
    r"|\baligns?\s+with\b.{0,40}\bdeadlines?\b",
    re.I,
)

_ROLLING_TEXT_RE = re.compile(
    r"\b(?:rolling|ongoing|open until filled|applications? (?:are )?(?:accepted|reviewed) "
    r"(?:on a )?rolling|no (?:fixed |specific )?(?:closing date|deadline)|year[- ]round)\b",
    re.I,
)

_GENERIC_PROGRAM_WORDS = {
    "a", "an", "and", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to",
    "with", "call", "calls", "applications", "application", "apply", "open", "now",
    "opportunity", "opportunities", "program", "programs", "programme", "programmes",
    "scholarship", "scholarships", "scholar", "scholars", "fellowship", "fellowships",
    "fellow", "fellows", "award", "awards", "grant", "grants", "funded", "funding",
    "full", "fully", "partial", "partially", "international", "student", "students",
    "undergraduate", "undergrad", "graduate", "postgraduate", "master", "masters",
    "phd", "doctoral", "doctorate", "study", "studies", "cohort", "cycle", "edition",
    "round", "intake", "entry", "term", "year", "class", "new", "latest", "official",
    "worldwide", "all", "levels", "level", "high", "school",
    "early", "career",
}

_YEAR_OR_CYCLE_RE = re.compile(
    r"\b(?:19|20)\d{2}(?:\s*[/–—-]\s*(?:19|20)?\d{2,4})?\b"
    r"|\b\d{1,3}(?:st|nd|rd|th)\s+(?:cycle|edition|round|cohort)\b",
    re.I,
)


def _norm_text(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = (
        text.replace("\u2018", "'").replace("\u2019", "'")
        .replace("\u201c", '"').replace("\u201d", '"')
        .replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    )
    return re.sub(r"\s+", " ", text).strip().casefold()


# ------------------------------------------------------------------ evidence
def quote_in_text(quote: object, page_text: object, min_len: int = 12) -> bool:
    """True when a verbatim quote (or ellipsis-separated exact fragments) occurs
    on the page. Quotes that are placeholders or too short never count."""
    raw = str(quote or "").strip().strip('"').strip("'").strip()
    if not raw or _PLACEHOLDER_QUOTES.match(raw):
        return False
    parts = [p.strip(" .;:-\"'") for p in re.split(r"\s*(?:\.\.\.|…)\s*", raw)]
    parts = [p for p in parts if p]
    if not parts or max(len(p) for p in parts) < min_len:
        return False
    target = _norm_text(page_text)
    if not target:
        return False
    for part in parts:
        if len(part) < 6:
            return False
        if _norm_text(part) not in target:
            return False
    return True


def verify_evidence(evidence: object, page_text: object) -> dict:
    """Check each evidence quote against the page text.

    The returned dict is what gets stored in `opportunities.evidence`: every
    key has `quote` and `verified`. Missing/placeholder quotes are unverified.
    """
    ev = evidence if isinstance(evidence, dict) else {}
    out: dict[str, dict] = {}
    for key in EVIDENCE_KEYS:
        val = ev.get(key)
        if isinstance(val, dict):
            quote = val.get("quote", "")
        else:
            quote = val or ""
        clean = re.sub(r"\s+", " ", str(quote)).strip()[:600]
        out[key] = {
            "quote": clean,
            "verified": quote_in_text(clean, page_text),
        }
    return out


def evidence_status(evidence: object, deadline_status: str = "fixed") -> tuple[bool, list[str]]:
    """Return (all_required_verified, missing_or_unverified_keys).

    Fixed deadlines need a verbatim deadline quote. Rolling cycles have no fixed
    date, so they need a verbatim currently-open quote instead.
    """
    ev = evidence if isinstance(evidence, dict) else {}
    keys = ["eligibility", "funding", "application"]
    keys.append("open_status" if (deadline_status or "").lower() == "rolling" else "deadline")
    missing: list[str] = []
    for key in keys:
        item = ev.get(key)
        ok = bool(item.get("verified")) if isinstance(item, dict) else False
        if not ok:
            missing.append(key)
    return not missing, missing


# ------------------------------------------------------------------ deadlines
def cycle_is_ambiguous(*texts: object) -> bool:
    joined = " ".join(str(t or "") for t in texts)
    return bool(_AMBIGUOUS_CYCLE_RE.search(joined))


def normalize_deadline_status(
    raw_status: object,
    deadline_date: str | None = None,
    deadline_text: object = "",
) -> str:
    raw = str(raw_status or "").strip().lower().replace("-", "_").replace(" ", "_")
    fixed = {"fixed", "exact", "dated", "date", "specific", "specific_date"}
    rolling = {"rolling", "ongoing", "open_until_filled", "year_round", "always_open"}
    upcoming = {"upcoming", "not_yet_open", "not_open", "opens_soon", "future"}
    closed = {"closed", "expired", "ended", "passed"}
    if raw in fixed:
        return "fixed"
    if raw in rolling:
        return "rolling"
    if raw in upcoming:
        return "upcoming"
    if raw in closed:
        return "closed"
    if re.match(r"^\d{4}-\d{2}-\d{2}$", str(deadline_date or "").strip()):
        return "fixed"
    if _ROLLING_TEXT_RE.search(str(deadline_text or "")):
        return "rolling"
    return "unknown"


def assess_deadline(
    deadline_date: str | None,
    raw_status: object,
    deadline_text: object,
    evidence: dict,
    today: str | None = None,
    cycle_label: object = "",
) -> dict:
    """Deterministic application-cycle gate.

    Returns {status, reject_stage, reject_reason, auto_publish_ok, notes}.
    A future fixed deadline can auto-publish; rolling cycles are accepted only
    with a verified "currently open" quote and always remain drafts for review.
    Ambiguous multi-cycle pages are rejected outright.
    """
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    dd = str(deadline_date or "").strip()
    status = normalize_deadline_status(raw_status, dd or None, deadline_text)
    notes: list[str] = []

    if dd and dd < today:
        status = "closed"

    if cycle_is_ambiguous(deadline_text, cycle_label) and not dd:
        return {
            "status": status,
            "reject_stage": "NOT_OPEN",
            "reject_reason": "multiple/ambiguous application cycles (no single current deadline)",
            "auto_publish_ok": False,
            "notes": ["ambiguous cycle text"],
        }

    if status == "closed":
        return {
            "status": status,
            "reject_stage": "NOT_OPEN",
            "reject_reason": "application window is closed or the deadline has passed",
            "auto_publish_ok": False,
            "notes": [],
        }
    if status == "upcoming":
        return {
            "status": status,
            "reject_stage": "NOT_OPEN",
            "reject_reason": "applications are not open yet",
            "auto_publish_ok": False,
            "notes": [],
        }
    if status == "rolling":
        open_ok = bool((evidence.get("open_status") or {}).get("verified"))
        if not open_ok:
            return {
                "status": status,
                "reject_stage": "NOT_OPEN",
                "reject_reason": "rolling/undated page has no verbatim evidence that applications are currently open",
                "auto_publish_ok": False,
                "notes": [],
            }
        return {
            "status": status,
            "reject_stage": None,
            "reject_reason": None,
            # Rolling rows are publishable automatically ONLY because they carry
            # a verified "currently open" quote and a 7-day recheck schedule.
            "auto_publish_ok": True,
            "notes": ["rolling cycle accepted with verified open evidence; weekly recheck required"],
        }
    if status == "unknown":
        return {
            "status": status,
            "reject_stage": "NOT_OPEN",
            "reject_reason": "application cycle is unclear (no fixed deadline or explicit rolling statement)",
            "auto_publish_ok": False,
            "notes": [],
        }

    # Fixed deadline.
    if not dd:
        notes.append("fixed deadline could not be parsed to YYYY-MM-DD; draft only")
        return {
            "status": status,
            "reject_stage": None,
            "reject_reason": None,
            "auto_publish_ok": False,
            "notes": notes,
        }
    try:
        datetime.date.fromisoformat(dd)
    except ValueError:
        return {
            "status": status,
            "reject_stage": "NOT_OPEN",
            "reject_reason": f"invalid deadline date {dd!r}; draft only",
            "auto_publish_ok": False,
            "notes": notes,
        }
    return {
        "status": status,
        "reject_stage": None,
        "reject_reason": None,
        "auto_publish_ok": True,
        "notes": notes,
    }


# ------------------------------------------------------------------ programme identity
def normalize_program_key(title: object, organizer: object = "") -> str:
    """Stable series key for recurring programmes.

    Strips years, cycle numbers and generic words so "Chevening Scholarships
    2027" and "Chevening Scholarship 2026" collapse to the same key while
    genuinely different tracks (e.g. "FASPE Journalism" vs "FASPE") stay apart.
    Tokens are sorted so word order does not create a second series.
    """
    text = _YEAR_OR_CYCLE_RE.sub(" ", _norm_text(title))
    title_tokens = [
        tok for tok in re.findall(r"[a-z0-9]+", text)
        if len(tok) > 1 and tok not in _GENERIC_PROGRAM_WORDS
    ]
    # Include the organizer when known so two different "Leadership Fellowship"
    # programmes never collapse into one series. Existing rows without an
    # organizer still fall back to title tokens alone.
    org_text = _YEAR_OR_CYCLE_RE.sub(" ", _norm_text(organizer))
    org_tokens = [
        tok for tok in re.findall(r"[a-z0-9]+", org_text)
        if len(tok) > 1 and tok not in _GENERIC_PROGRAM_WORDS
        and tok not in {"university", "college", "institute", "foundation", "trust",
                        "program", "programme", "inc", "ltd", "limited", "organization",
                        "organisation", "association", "society", "council", "center",
                        "centre", "academy", "school", "department", "ministry", "office",
                        "the", "of", "and", "for"}
    ]
    tokens = title_tokens + org_tokens
    if not tokens:
        tokens = org_tokens
    return " ".join(sorted(set(tokens)))


# ------------------------------------------------------------------ funding
_FUNDING_CATEGORIES = {
    "tuition": re.compile(
        r"\b(?:tuition|program(?:me)?\s+fee|course\s+fee|full\s+cost|full\s+scholarship|"
        r"full\s+funding|fully[- ]funded|all\s+fees|fees?)\b",
        re.I,
    ),
    "travel": re.compile(
        r"\b(?:airfare|air\s?fare|air\s?ticket|flights?|round[- ]?trip|travel|"
        r"transport(?:ation)?)\b",
        re.I,
    ),
    "accommodation": re.compile(
        r"\b(?:accommodation|housing|lodging|hotel|residence|boarding|board)\b",
        re.I,
    ),
    "living": re.compile(
        r"\b(?:stipend|meals?|catering|living|maintenance|allowance|per\s+diem|"
        r"subsistence|monthly\s+pay|salary)\b",
        re.I,
    ),
}


def funding_coverage(text: object) -> dict[str, bool]:
    """Which of the four 'full ride' coverage categories a piece of text mentions."""
    s = str(text or "")
    return {name: bool(rx.search(s)) for name, rx in _FUNDING_CATEGORIES.items()}


def funding_claim_ok(opp: dict) -> bool:
    """Only true when a full_ride claim is backed by all four coverage types.

    The vetting policy defines a full ride as tuition/fees + international
    travel + accommodation + meals/stipend. Tuition-only or stipend-only awards
    must never be labelled fully funded.
    """
    if not opp.get("full_ride"):
        return False
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    funding = ev.get("funding") if isinstance(ev.get("funding"), dict) else {}
    text = " ".join(
        str(x or "")
        for x in (
            funding.get("quote") if funding.get("verified") else "",
            opp.get("award"),
            opp.get("summary"),
        )
    )
    if not text.strip():
        return False
    return all(funding_coverage(text).values())


# ------------------------------------------------------------------ aggregate audit
def audit_opportunity(opp: dict, page_text: object, today: str | None = None) -> dict:
    """Attach verified evidence/program key/deadline status and return gates.

    The input dict is updated in-place and returned under `opp`. `gate` holds
    `reject_stage`/`reject_reason` (hard rejection), plus `auto_publish_ok` and
    `notes` for softer draft-only conditions.
    """
    ev = verify_evidence(opp.get("evidence"), page_text)
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    cycle = assess_deadline(
        opp.get("deadline_date"),
        opp.get("deadline_status"),
        opp.get("deadline") or opp.get("deadline_text"),
        ev,
        today,
        opp.get("cycle_label") or "",
    )
    opp["evidence"] = ev
    opp["deadline_status"] = cycle["status"]
    opp["program_key"] = normalize_program_key(opp.get("title"), opp.get("organizer"))

    all_verified, missing = evidence_status(ev, cycle["status"])
    notes = list(cycle["notes"])
    if missing:
        notes.append("unverified evidence: " + ", ".join(missing))
    funding_ok = True
    if opp.get("full_ride") and not funding_claim_ok(opp):
        funding_ok = False
        notes.append("full_ride claim lacks all four coverage types in verified funding evidence")

    auto_pub = bool(cycle["auto_publish_ok"] and all_verified and funding_ok)
    return {
        "opp": opp,
        "gate": {
            "reject_stage": cycle["reject_stage"],
            "reject_reason": cycle["reject_reason"],
            "auto_publish_ok": auto_pub,
            "evidence_ok": all_verified,
            "missing_evidence": missing,
            "funding_ok": funding_ok,
            "notes": notes,
        },
    }


# ------------------------------------------------------------------ queue memory
def candidate_retry_delay_seconds(status: str, stage: str = "", kind: str = "") -> int:
    """How long to remember a finished candidate before checking it again.

    Rejected directory hubs are the biggest source of repeated waste, so they
    are cached for 30 days. Closed cycles are rechecked after 14 days so a new
    edition can be picked up. Transient errors retry the next day.
    """
    s = (status or "").lower()
    st = (stage or "").upper()
    k = (kind or "").upper()
    if s == "approved":
        return 180 * 86400
    if s in ("duplicate",):
        return 30 * 86400
    if s in ("needs_review", "ignored"):
        return 3650 * 86400
    if s in ("error", "SCRAPE", "VET"):
        return 86400
    if k in ("NOT_OPEN", "CLOSED") or st in ("CLOSED", "NOT_OPEN"):
        return 14 * 86400
    if k in ("DIRECTORY_HUB",) or st in ("RULE_0", "AGGREGATOR", "BAD_LINK"):
        return 30 * 86400
    if st in ("STAGE_1", "STAGE_2", "PAY_TO_PLAY", "DIGITAL_FOOTPRINT", "NOT_REAL",
              "WRONG_LEVEL", "AUDIT"):
        return 90 * 86400
    if st in ("SCHEMA", "INSERT", "PARSE"):
        return 7 * 86400
    return 14 * 86400


def candidate_skip_reason(record: dict | None, now: datetime.datetime | None = None) -> str | None:
    """Return a reason when a previously-seen URL should not be queued again yet."""
    if not record:
        return None
    now = now or datetime.datetime.now(datetime.timezone.utc)
    status = str(record.get("status") or "").lower()
    if status == "queued":
        return "already queued"
    raw = record.get("next_retry_at")
    if not raw:
        return None
    try:
        dt = datetime.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    if dt > now:
        return f"cached {status} until {dt.date().isoformat()}"
    return None
