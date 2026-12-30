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
    "fellow", "fellows", "award", "awards", "grant", "grants", "workshop", "workshops",
    "volunteer", "volunteers", "volunteering", "funded", "funding",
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
    text = _YEAR_OR_CYCLE_RE.sub(" ", _norm_text(strip_value_prefix(title)))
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


# ------------------------------------------------------------------ skepticism audit
# Owner policy (2026-12-29): an approved opportunity should publish
# automatically unless it looks genuinely skeptical. Five signals are checked;
# when THREE OR MORE are true the row stays as a draft for review.
SKEPTICISM_KEYS = (
    "no_social_media",
    "money_before_access",
    "crafty_website",
    "no_external_coverage",
    "no_track_record",
)
SKEPTICISM_THRESHOLD = 3

_SOCIAL_HOST_RE = re.compile(
    r"(?i)(facebook\.com|fb\.com|instagram\.com|twitter\.com|x\.com|linkedin\.com|"
    r"youtube\.com|youtu\.be|tiktok\.com|threads\.net|t\.me|wa\.me|whatsapp\.com|"
    r"discord\.gg|snapchat\.com|pinterest\.com)"
)
_CRAFTY_HOST_RE = re.compile(
    r"(?i)(bit\.ly|tinyurl\.com|rb\.gy|cutt\.ly|shorturl\.at|linktr\.ee|"
    r"blogspot\.|wixsite\.com|weebly\.com|wordpress\.com|sites\.google\.com|"
    r"glitch\.me|000webhostapp\.com|infinityfreeapp\.com|free\.fr|"
    r"\.(?:tk|ml|ga|cf|gq)(?:/|$)|^\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?$)"
)
_MONEY_BEFORE_ACCESS_RE = re.compile(
    r"(?i)("
    r"(?:pay|send|transfer|deposit)\s+(?:a\s+|the\s+)?(?:fee|money|amount|registration fee|processing fee)?\s*"
    r"(?:to|before|for)\s+(?:access|accessing|view|viewing|download|downloading|receive|receiving|get|getting|unlock|unlocking|see|seeing)\b"
    r".{0,80}\b(?:application|form|details|link|portal|information|requirements)\b"
    r"|(?:registration|application|processing)\s+fee\s+(?:is\s+|must be\s+)?(?:required|needed|payable)\s+"
    r"(?:before|prior to|to)\s+(?:access|accessing|view|viewing|download|downloading|receive|getting|unlock|see)\b"
    r"|(?:buy|purchase)\s+(?:the\s+|a\s+)?(?:application\s+)?form\b"
    r"|(?:pay|payment)\s+(?:to|for)\s+(?:unlock|access|view|see)\s+(?:the\s+)?(?:application|form|link|details)\b"
    r"|only\s+(?:paid|registered\s+paid|fee[- ]paying)\s+(?:members|applicants|users)\s+(?:can|may)\s+(?:access|view|apply|see)\b"
    r"|pay\s+(?:now|first)\s+(?:to|before)\s+(?:apply|access|view|see|get)\b"
    r"|(?:provide|send|pay)\s+(?:a\s+)?(?:refundable\s+)?(?:deposit|fee)\s+(?:before|to)\s+(?:receiving|getting|accessing|viewing)\s+(?:the\s+)?(?:application|form|link|details)\b"
    r")"
)
_NO_TRACK_RECORD_RE = re.compile(
    r"(?i)("
    r"\bfirst\s+(?:ever\s+)?(?:edition|cohort|annual|year|cycle|competition|summit|conference)\b"
    r"|\binaugural\s+(?:edition|cohort|programme|program|competition|summit|conference|award|grant)\b"
    r"|\bpilot\s+(?:edition|cohort|programme|program|cycle)\b"
    r"|\bnewly\s+(?:launched|established|created|founded)\b"
    r"|\b(?:just\s+)?launched\s+in\s+20(?:2[5-9])\b"
    r"|\bno\s+(?:prior|previous)\s+(?:edition|cohort|track\s+record|experience)\b"
    r")"
)
_CRAFTY_TEXT_RE = re.compile(
    r"(?i)(under\s+construction|website\s+coming\s+soon|template\s+site|"
    r"click\s+the\s+link\s+below\s+to\s+pay|pay\s+via\s+whatsapp|send\s+money\s+to\s+(?:the\s+)?(?:account|number))"
)
_GENERIC_ORG_WORDS = {
    "the", "and", "for", "of", "foundation", "foundations", "trust", "initiative",
    "program", "programme", "project", "global", "international", "africa", "african",
    "youth", "students", "student", "scholarship", "scholarships", "fellowship",
    "fellowships", "grant", "grants", "award", "awards", "opportunity",
    "opportunities", "university", "college", "institute", "center", "centre",
    "council", "society", "association", "organization", "organisation", "inc",
    "ltd", "limited", "group", "network", "alliance", "fund", "office", "ministry",
    "department", "school", "academy", "company", "corp", "corporation", "lab",
    "labs", "forum", "summit", "conference", "competition", "challenge",
}


def _organizer_tokens(organizer: object) -> set[str]:
    text = _norm_text(organizer)
    return {
        tok for tok in re.findall(r"[a-z0-9]+", text)
        if len(tok) >= 3 and tok not in _GENERIC_ORG_WORDS
    }


def normalize_llm_skepticism(value: object) -> dict[str, bool]:
    """Accept either a bool dict or a list of triggered signal keys."""
    out: dict[str, bool] = {}
    if isinstance(value, dict):
        aliases = {
            "no_social": "no_social_media",
            "no_social_media_pages": "no_social_media",
            "money_before_form": "money_before_access",
            "pay_before_access": "money_before_access",
            "crafty_site": "crafty_website",
            "website_looks_crafty": "crafty_website",
            "no_aggregator_coverage": "no_external_coverage",
            "no_other_sites": "no_external_coverage",
            "no_coverage": "no_external_coverage",
            "no_history": "no_track_record",
            "no_track_record_of_work": "no_track_record",
        }
        for raw_k, raw_v in value.items():
            k = aliases.get(str(raw_k).strip().lower(), str(raw_k).strip().lower())
            if k not in SKEPTICISM_KEYS:
                continue
            if isinstance(raw_v, str):
                out[k] = raw_v.strip().lower() in ("true", "yes", "1", "y")
            else:
                out[k] = bool(raw_v)
    elif isinstance(value, (list, tuple, set)):
        for raw_k in value:
            k = str(raw_k).strip().lower()
            if k in SKEPTICISM_KEYS:
                out[k] = True
    return out


def assess_skepticism(
    opp: dict | None,
    page_text: object = "",
    *,
    links: list[str] | None = None,
    source: str = "",
    listing_url: str = "",
    source_url: str = "",
    llm_signals: object = None,
) -> dict[str, bool]:
    """Evaluate the five owner-defined skepticism signals.

    LLM judgment is merged with deterministic fallbacks:
      * `money_before_access` and `crafty_website` trigger if either the text
        heuristics or the auditor flags them.
      * `no_social_media` / `no_track_record` prefer the auditor when present;
        deterministic checks are conservative (we do not accuse an aggregator
        page of having no social media just because its footer links its own
        accounts).
      * `no_external_coverage` is False when the listing itself is on a known
        aggregator/platform (that is coverage); otherwise the auditor decides
        or we fall back to "official-only source with no known aggregator".
    """
    opp = opp if isinstance(opp, dict) else {}
    text = " ".join(str(x or "") for x in (
        page_text,
        opp.get("title"), opp.get("organizer"), opp.get("summary"),
        opp.get("instructions"), opp.get("award"),
    ))
    links = [str(u) for u in (links or []) if u]
    app_link = str(opp.get("application_link") or "")
    all_urls = list(dict.fromkeys([u for u in links + [app_link, listing_url, source_url] if u]))
    llm = normalize_llm_skepticism(llm_signals)

    aggregator_covered = any(
        _is_aggregator_url(u) for u in (listing_url, source_url, app_link) if u
    )
    if source and str(source).startswith(("wp:", "rss:", "yoma", "search")):
        aggregator_covered = True
    if not aggregator_covered:
        # Links from a page to aggregator hosts also prove external coverage.
        aggregator_covered = any(_is_aggregator_url(u) for u in links)

    org_tokens = _organizer_tokens(opp.get("organizer"))
    social_links = [u for u in all_urls if _SOCIAL_HOST_RE.search(u)]
    social_matches_org = any(
        any(tok in u.lower() for tok in org_tokens) for u in social_links
    ) if org_tokens else False
    page_is_aggregator = any(_is_aggregator_url(u) for u in (listing_url, source_url) if u) or (
        str(source or "").startswith("wp:")
        and not bool(_is_official_host(listing_url or source_url))
    )
    if social_matches_org:
        det_no_social = False
    elif social_links and not page_is_aggregator:
        det_no_social = False
    elif social_links and page_is_aggregator:
        # Aggregator footer/share icons do not prove the organizer has socials;
        # leave this to the LLM auditor unless the URL clearly names the organizer.
        det_no_social = True if not org_tokens else ("@" + next(iter(org_tokens)) in text.lower())
    else:
        det_no_social = True if not page_is_aggregator else False

    det_money = bool(_MONEY_BEFORE_ACCESS_RE.search(text))
    official_host_candidates = [u for u in (app_link, listing_url, source_url) if u]
    det_crafty = any(
        _CRAFTY_HOST_RE.search((re.sub(r"^https?://", "", u).split("/", 1)[0] or ""))
        for u in official_host_candidates
    ) or bool(_CRAFTY_TEXT_RE.search(text))
    det_no_track = bool(_NO_TRACK_RECORD_RE.search(text))

    if aggregator_covered:
        det_no_coverage = False
    else:
        # Direct official source with no known aggregator post -> signal true.
        det_no_coverage = bool(listing_url or source_url or app_link)

    out: dict[str, bool] = {}
    out["no_social_media"] = llm["no_social_media"] if "no_social_media" in llm else det_no_social
    out["money_before_access"] = bool(det_money or llm.get("money_before_access", False))
    out["crafty_website"] = bool(det_crafty or llm.get("crafty_website", False))
    out["no_external_coverage"] = False if aggregator_covered else (
        llm["no_external_coverage"] if "no_external_coverage" in llm else det_no_coverage
    )
    out["no_track_record"] = llm["no_track_record"] if "no_track_record" in llm else det_no_track
    return {k: bool(out.get(k, False)) for k in SKEPTICISM_KEYS}


def _host_of(url: str) -> str:
    m = re.match(r"^https?://([^/:#]+)", str(url or "").strip(), re.I)
    return (m.group(1) if m else "").lower()


def _is_aggregator_url(url: str) -> bool:
    """Local copy of the aggregator check to keep quality.py standalone."""
    host = _host_of(url)
    if not host:
        return False
    host = host[4:] if host.startswith("www.") else host
    for dom in (
        "opportunitiesforafricans.com", "opportunitydesk.org", "scholars4dev.com",
        "afterschoolafrica.com", "oyaop.com", "globalsouthopportunities.com",
        "opportunitiescorners.com", "scholarshiproar.com", "greatyop.com",
        "opportunitiesforyouth.org", "scholarshipunion.com", "opportunitiescircle.com",
        "mladiinfo.eu", "profellow.com", "studyinternational.com", "youthop.com",
        "yoma.world", "yoma.org", "scholarshipregion.com", "fullyscholarships.com",
    ):
        if host == dom or host.endswith("." + dom):
            return True
    return False


def _is_official_host(url: str) -> bool:
    host = _host_of(url)
    if not host or _is_aggregator_url(url):
        return False
    return True


def skepticism_triggered(signals: dict | None, threshold: int = SKEPTICISM_THRESHOLD) -> list[str]:
    sig = signals if isinstance(signals, dict) else {}
    return [k for k in SKEPTICISM_KEYS if bool(sig.get(k))]


def skepticism_score(signals: dict | None) -> int:
    return len(skepticism_triggered(signals))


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


# ------------------------------------------------------------------ value-led titles
# Titles lead with the strongest known value: "Fully Funded" for verified full
# rides / explicit full-funding awards, otherwise the headline monetary amount
# in ISO currency notation (e.g. "100,000 USD", "15,000 GBP", "25,000 EUR/year").
# The conversion is idempotent: strip_value_prefix() reverses generated labels
# so renames can be rerun safely after an award or full_ride flag changes.

_CURRENCY_ALIASES: dict[str, str] = {
    "us$": "USD", "us $": "USD", "usd $": "USD", "usd": "USD", "$": "USD",
    "us dollars": "USD", "us dollar": "USD", "dollars": "USD", "dollar": "USD",
    "ca$": "CAD", "c$": "CAD", "cad": "CAD", "canadian dollars": "CAD",
    "au$": "AUD", "a$": "AUD", "aud": "AUD", "australian dollars": "AUD",
    "sg$": "SGD", "s$": "SGD", "sgd": "SGD",
    "hk$": "HKD", "hkd": "HKD",
    "nz$": "NZD", "nzd": "NZD",
    "nt$": "TWD", "ntd": "TWD", "twd": "TWD",
    "chf": "CHF", "swiss francs": "CHF", "swiss franc": "CHF",
    "sek": "SEK", "nok": "NOK", "dkk": "DKK",
    "£": "GBP", "gbp": "GBP", "british pounds": "GBP", "british pound": "GBP",
    "pounds": "GBP", "pound": "GBP",
    "€": "EUR", "eur": "EUR", "euros": "EUR", "euro": "EUR",
    "¥": "JPY", "jpy": "JPY", "yen": "JPY",
    "cny": "CNY", "rmb": "CNY", "yuan": "CNY", "元": "CNY",
    "₩": "KRW", "krw": "KRW",
    "₹": "INR", "inr": "INR", "rs.": "INR", "rs": "INR", "rupees": "INR", "rupee": "INR",
    "₦": "NGN", "ngn": "NGN", "naira": "NGN",
    "kes": "KES", "ksh": "KES", "shillings": "KES", "shilling": "KES",
    "ghs": "GHS", "gh₵": "GHS", "cedis": "GHS", "cedi": "GHS",
    "zar": "ZAR", "rand": "ZAR",
    "ils": "ILS", "nis": "ILS", "₪": "ILS", "shekels": "ILS", "shekel": "ILS",
    "idr": "IDR", "rp": "IDR",
    "thb": "THB", "baht": "THB",
    "myr": "MYR", "rm": "MYR",
    "php": "PHP", "₱": "PHP",
    "pkr": "PKR",
    "rwf": "RWF", "ugx": "UGX", "tzs": "TZS", "zmw": "ZMW", "mwk": "MWK",
    "bwp": "BWP", "nad": "NAD", "mzn": "MZN",
    "brl": "BRL", "r$": "BRL",
    "mxn": "MXN",
    "try": "TRY", "₺": "TRY",
    "aed": "AED", "sar": "SAR", "qar": "QAR", "egp": "EGP",
    "mad": "MAD", "dzd": "DZD", "tnd": "TND",
    # Common mojibake renderings of currency symbols found in source data.
    "â‚¬": "EUR", "â‚¦": "NGN", "â‚¹": "INR", "Â£": "GBP",
}


def _currency_alt(aliases: dict[str, str]) -> str:
    parts: list[str] = []
    for key in sorted(aliases, key=len, reverse=True):
        esc = re.escape(key)
        if key[0].isalpha():
            esc = r"(?<![A-Za-z])" + esc
        if key[-1].isalpha() or key[-1] == ".":
            esc = esc + r"(?![A-Za-z])"
        parts.append(esc)
    return "(?:" + "|".join(parts) + ")"


_TITLE_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_TITLE_MAG = r"(?:\s*(?:million|billion|thousand|k)\b)?"
_TITLE_AMOUNT_RE = re.compile(
    rf"(?:(?P<cur1>{_currency_alt(_CURRENCY_ALIASES)})\s?"
    rf"(?P<num1>{_TITLE_NUM}{_TITLE_MAG}\+?)"
    rf"|(?P<num2>{_TITLE_NUM}{_TITLE_MAG}\+?)\s*"
    rf"(?P<cur2>{_currency_alt(_CURRENCY_ALIASES)}))",
    re.I,
)
_TITLE_BARE_RANGE_RE = re.compile(rf"^\s*(?:[-–—]|\bto\b)\s*(?P<num>{_TITLE_NUM}{_TITLE_MAG}\+?)", re.I)
_TITLE_PARTIAL_RE = re.compile(
    r"\b(?:partially[\s-]?funded|partial[\s-]?funding|partial\s+scholarships?|"
    r"part\s+or\s+all|small\s+number\s+of\s+fully[\s-]?funded|some\s+fully[\s-]?funded|"
    r"full\s+or\s+partial|partial\s+or\s+full)\b",
    re.I,
)
_TITLE_FULL_START_RE = re.compile(
    r"^\s*(?:a\s+|the\s+|this\s+)?(?:fully[\s-]?funded|full[\s-]?funding|"
    r"full[\s-]?ride|full\s+scholarship|full\s+financial\s+support)\b",
    re.I,
)
_TITLE_FULL_PRIMARY_RE = re.compile(
    r"^\s*(?:a\s+|the\s+)?full\s+scholarship\s+cover(?:s|ing)\b", re.I,
)
_TITLE_FULL_IS_RE = re.compile(
    r"\b(?:scholarship|programme|program|fellowship|opportunity|position|place|places|"
    r"training|internship|participation|exchange|workshop|course|degree|phd|"
    r"studentship|study)\s+(?:is|are)\s+fully[\s-]?funded\b",
    re.I,
)
_TITLE_FULL_SPOTS_RE = re.compile(
    r"\bfully[\s-]?funded\s+(?:spots?|places?|recipients?|delegates?)\b", re.I,
)
_TITLE_FULL_TAGS = {"fully funded", "fully-funded", "full funding", "full scholarship", "full ride"}
_TITLE_VALUE_PREFIX_RE = re.compile(
    r"^(?:Fully Funded|(?:Up to )?\d[\d,]*(?:\.\d+)?\+?"
    r"(?:–\d[\d,]*(?:\.\d+)?\+?)?(?: (?:million|billion|thousand|k))? "
    r"[A-Z]{3}(?:/(?:year|month|week|day|hour))?) "
)


def _title_text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _title_currency(raw: str) -> str:
    key = re.sub(r"\s+", " ", raw.strip()).lower()
    return _CURRENCY_ALIASES.get(key) or raw.strip().upper()


def _title_number(raw: str) -> str:
    raw = _title_text(raw)
    plus = raw.endswith("+")
    if plus:
        raw = raw[:-1].strip()
    m = re.match(r"^(.*?)(?:\s+(million|billion|thousand|k))?$", raw, re.I)
    core = m.group(1) if m else raw
    magnitude = m.group(2) if m else None
    # "5.375" in EUR-style notation means 5,375, not five point three seven five.
    if re.fullmatch(r"\d{1,3}\.\d{3}", core):
        core = core.replace(".", "")
    if "." in core:
        head, tail = core.split(".", 1)
        core_out = f"{int(head.replace(',', '')):,}.{tail}"
    else:
        core_out = f"{int(core.replace(',', '')):,}"
    out = core_out + (f" {magnitude.lower()}" if magnitude else "")
    return out + ("+" if plus else "")


def _title_amount_match(match: re.Match) -> tuple[str, str]:
    if match.group("cur1"):
        return _title_number(match.group("num1")), _title_currency(match.group("cur1"))
    return _title_number(match.group("num2")), _title_currency(match.group("cur2"))


def _skip_amount_context(text: str, match: re.Match) -> bool:
    """Ignore costs/fees that are paid by the applicant rather than awarded."""
    before = text[max(0, match.start() - 80):match.start()]
    after = text[match.end():match.end() + 30]
    if re.search(r"(?:application|registration|entry)\s+fee\b", after, re.I):
        return True
    if re.search(r"(?:application|registration|entry)\s+fee(?:\s+of)?\s*$", before[-30:], re.I):
        return True
    if re.search(r"weekly\s+contribution", before, re.I):
        return True
    if re.search(r"tuition\s+is\s*$", before[-20:], re.I):
        return True
    if re.search(r"(?:applicants?|you)\s+(?:will\s+)?pay\s*$", before[-30:], re.I):
        return True
    if re.search(r"^\s*program(?:me)?\s+fee\b", after, re.I) and re.search(
        r"waiv", before[-50:], re.I
    ):
        return True
    return False


def extract_funding_amount(award: object) -> str:
    """Return a value-first money label from an award sentence, or ''."""
    text = _title_text(award)
    if not text:
        return ""
    matches = [
        match
        for match in _TITLE_AMOUNT_RE.finditer(text)
        if not _skip_amount_context(text, match)
    ]
    if not matches:
        return ""
    first = matches[0]
    amount, currency = _title_amount_match(first)
    first_end = first.end()
    before = text[max(0, first.start() - 32):first.start()]

    # Ranges: "$500 - $10,000", "£4,000 to £9,000", "between ₦250,000 and ₦2m",
    # and shorthand like "USD 5,000 - 20,000" or "KSh 2,100,000–4,550,000".
    is_range = False
    if len(matches) > 1:
        second = matches[1]
        gap = text[first_end:second.start()]
        range_gap = re.fullmatch(r"\s*(?:[-–—]|\bto\b)\s*", gap, re.I) or (
            re.search(r"\bbetween\s*$", before, re.I) and re.fullmatch(r"\s*and\s*", gap, re.I)
        )
        if range_gap:
            amount2, currency2 = _title_amount_match(second)
            if currency2 == currency:
                amount = f"{amount.rstrip('+')}–{amount2.rstrip('+')}"
                first_end = second.end()
                is_range = True
    if not is_range:
        bare = _TITLE_BARE_RANGE_RE.match(text[first_end:])
        if bare:
            amount2 = _title_number(bare.group("num"))
            amount = f"{amount.rstrip('+')}–{amount2.rstrip('+')}"
            first_end = first_end + bare.end()
            is_range = True

    qualifier = ""
    if not is_range and re.search(
        r"\b(?:up\s+to|max(?:imum)?(?:\s+of)?|as\s+much\s+as)\s*$", before, re.I
    ):
        qualifier = "Up to "

    after = text[first_end:first_end + 22]
    period = ""
    unit_match = re.match(
        r"^\s*(?:(?:/|per\s+)(year|month|week|day|hour|mo)\b|"
        r"(annually|monthly|weekly|daily|hourly)\b)",
        after,
        re.I,
    )
    if unit_match:
        unit = (unit_match.group(1) or unit_match.group(2)).lower()
        unit = {"mo": "month", "annually": "year", "monthly": "month",
                "weekly": "week", "daily": "day", "hourly": "hour"}.get(unit, unit)
        period = f"/{unit}"
    return f"{qualifier}{amount} {currency}{period}".strip()


def is_fully_funded_opportunity(opp: dict) -> bool:
    """Whether an opportunity can truthfully lead with 'Fully Funded'."""
    if bool(opp.get("full_ride")):
        return True
    tags = [_title_text(tag).lower() for tag in (opp.get("tags") or []) if _title_text(tag)]
    partial_tag = any("partial" in tag for tag in tags)
    full_tag = any(tag in _TITLE_FULL_TAGS for tag in tags)
    award = _title_text(opp.get("award"))
    partial_award = bool(_TITLE_PARTIAL_RE.search(award))
    primary_full_scholarship = bool(_TITLE_FULL_PRIMARY_RE.match(award))
    if full_tag and not partial_tag and not (partial_award and not primary_full_scholarship):
        return True
    if award:
        if _TITLE_FULL_START_RE.search(award):
            if _TITLE_FULL_SPOTS_RE.search(award):
                return False
            if re.search(r"\b(?:partial|partially)\b", award[:100], re.I) and not primary_full_scholarship:
                return False
            return True
        if _TITLE_FULL_IS_RE.search(award) and not partial_award:
            return True
    return False


def strip_value_prefix(title: object) -> str:
    """Remove any generated value label from the front of a title."""
    text = _title_text(title)
    while True:
        m = _TITLE_VALUE_PREFIX_RE.match(text)
        if not m:
            return text
        text = text[m.end():].strip()


def funding_value_label(opp: dict) -> str:
    """Return the generated leading value label for an opportunity, or ''."""
    if is_fully_funded_opportunity(opp):
        return "Fully Funded"
    return extract_funding_amount(opp.get("award"))


MAX_TITLE_WORDS = 10
_TITLE_WORD_RE = re.compile(
    r"\d{1,3}(?:,\d{3})+(?:\.\d+)?\+?(?:/\w+)?"
    r"|\d+(?:\.\d+)?\+?(?:/\w+)?"
    r"|[^\W\d_]+(?:['’\-/.][^\W\d_]+)*",
    re.UNICODE,
)
_TITLE_DANGLING = {
    "a", "an", "and", "at", "by", "for", "from", "in", "into", "of", "on", "or",
    "the", "to", "with", "&", "–", "—", "-",
}


def title_word_count(title: object) -> int:
    """Count real title words (punctuation separators and slash years count once)."""
    return len(_TITLE_WORD_RE.findall(_title_text(title)))


def shorten_title(title: object, *, max_words: int = MAX_TITLE_WORDS) -> str:
    """Keep titles scannable: aim for 6-7 words and never exceed 10."""
    text = _title_text(title)
    if not text or title_word_count(text) <= max_words:
        return text
    # Drop long parenthetical expansions/subtitles first; keep the core name.
    text = re.sub(r"\s*\([^)]*\)", "", text)
    text = _title_text(text)
    if title_word_count(text) <= max_words:
        return text
    # A dash/colon subtitle is usually secondary detail (e.g. track names).
    type_re = re.compile(
        r"(?i)\b(?:scholarships?|fellowships?|programmes?|programs?|awards?|prizes?|"
        r"grants?|internships?|competitions?|conferences?|workshops?|exchanges?|"
        r"volunteers?|challenges?|summits?|forums?|courses?)\b"
    )
    parts = re.split(r"\s+[–—-]\s+|\s*:\s+", text, maxsplit=1)
    if len(parts) == 2 and title_word_count(parts[0]) >= 4:
        candidate = _title_text(parts[0])
        if not type_re.search(candidate):
            tail_words = parts[1].split()
            extra = " ".join(tail_words[:2])
            if type_re.search(extra) and title_word_count(f"{candidate} {extra}") <= max_words:
                candidate = f"{candidate} {extra}"
        if title_word_count(candidate) <= max_words:
            return candidate
    # Prefer a clean earlier boundary over cutting mid-name: trim a trailing
    # descriptive clause ("at the ...", "for the ...", "& ...") when the core
    # already names the opportunity type.
    if " & " in text and title_word_count(text.split(" & ", 1)[0]) >= 4:
        head = _title_text(text.split(" & ", 1)[0])
        if title_word_count(head) <= max_words:
            text = head
    # Drop a trailing cycle/year first; it is never part of the core name.
    yearless = re.sub(
        r"(?:\s+|^)(?:19|20)\d{2}(?:[/–—-](?:19|20)?\d{2,4})?\s*$", "", text
    ).strip()
    if yearless:
        text = yearless
    # Edition ordinals ("4th", "12th") are optional once the title is long.
    if title_word_count(text) > max_words:
        text = _title_text(re.sub(r"\s+\d{1,2}(?:st|nd|rd|th)\b", "", text, count=1))
    # Prefer a clean earlier boundary when the result is still long: trim
    # trailing descriptive clauses ("at the ...", "for the ...", "& ...").
    target_words = 7
    for _ in range(3):
        if title_word_count(text) <= target_words:
            break
        words_matches = list(_TITLE_WORD_RE.finditer(text))
        if len(words_matches) <= 4:
            break
        cut_at = None
        for m in reversed(words_matches[3:-1]):
            if m.group(0).lower() in {"for", "at", "in", "of", "with", "from", "by", "on", "to"}:
                head = text[:m.start()].strip(" ,;:–—-/|&")
                tail = text[m.start():]
                if type_re.search(head) or not type_re.search(tail):
                    cut_at = head
                    break
        if not cut_at or cut_at == text or title_word_count(cut_at) < 3:
            break
        text = cut_at
    # Hard cap at max_words while preserving the leading value + core name.
    matches = list(_TITLE_WORD_RE.finditer(text))
    if len(matches) > max_words:
        end = matches[max_words - 1].end()
        text = text[:end].rstrip(" ,;:–—-/&|")
    # Remove dangling trailing connectors left by the cut.
    while True:
        words = _TITLE_WORD_RE.findall(text)
        if not words:
            break
        last_match = list(_TITLE_WORD_RE.finditer(text))[-1]
        if last_match.group(0).lower() not in _TITLE_DANGLING:
            break
        text = text[:last_match.start()].rstrip(" ,;:–—-/&|")
    return text.strip(" ,;:–—-/|")


def format_value_led_title(title: object, opp: dict) -> str:
    """Return a concise value-led title built from the un-prefixed base title."""
    base = strip_value_prefix(title)
    label = funding_value_label(opp)
    if not base:
        return label
    combined = f"{label} {base}".strip() if label else base
    return shorten_title(combined)


def apply_value_led_title(opp: dict) -> dict:
    """Return a copy of `opp` whose title leads with its known value label."""
    out = dict(opp)
    out["title"] = format_value_led_title(out.get("title"), out)
    return out
