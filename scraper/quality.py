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


# ---------------------------------------------------------------- eligibility screening
# Eureka is for students and young professionals from many countries,
# institutions and socioeconomic backgrounds. Opportunities that are only open
# to people already enrolled at one named institution (or who belong to one
# specific organisation/programme) are rejected. University-hosted programmes
# that accept external applicants remain eligible.
_INSTITUTION_SUFFIX = (
    r"(?:University|Universit\u00e9|Universit\u00e4t|College|Institute|School|"
    r"Polytechnic|Academy|Academia|Hochschule|Grande\s+\u00c9cole)"
)
_INSTITUTION_NAME = (
    rf"(?:"
    rf"(?:[A-Z][\w&.'\u2019-]*(?:\s+(?:of|the|and|for|de|du|la|le|at|in|&))?\s*){{1,5}}{_INSTITUTION_SUFFIX}"
    rf"|(?:University|College|Institute|School|Polytechnic|Academy)\s+of\s+"
    rf"(?:the\s+)?[A-Z][\w&.'\u2019-]*(?:\s+[A-Z][\w&.'\u2019-]*){{0,4}}"
    rf")"
)
_INST_FIRST_WORDS = {
    "any", "all", "every", "a", "an", "the", "this", "that", "such", "your",
    "their", "our", "recognised", "recognized", "accredited", "eligible",
    "international", "local", "national", "public", "private", "regular",
    "partner", "host", "home", "other", "another", "higher", "tertiary",
    "selected", "current", "prospective", "new", "incoming", "existing",
}
_INSTITUTION_TRIGGER_PATTERNS = (
    # "open only to Harvard University students", "restricted to current
    # students of McGill University", "exclusively for University of X members"
    rf"\b(?:(?:open|available)\s+(?:only|exclusively)|restricted|limited|exclusive(?:ly)?)\s+(?:to|for)\s+"
    rf"(?:[\w'-]+\s+){{0,5}}(?:students?|undergraduates?|postgraduates?|graduates?|"
    rf"researchers?|faculty|staff|alumni|members?)\s+(?:who\s+are\s+)?(?:currently\s+|formally\s+)?"
    rf"(?:enrolled|registered|studying)?\s*(?:at|of|in)\s+(?:the\s+)?(?P<inst1>{_INSTITUTION_NAME})",
    # "only/exclusively ... students enrolled at X University"
    rf"\b(?:only|exclusively|restricted\s+to|limited\s+to)\b.{{0,90}}"
    rf"(?:students?|applicants?|participants?|candidates?)\s+(?:who\s+are\s+)?(?:currently\s+)?"
    rf"(?:enrolled|registered|studying|matriculated)\s+(?:at|of|in)\s+(?:the\s+)?(?P<inst8>{_INSTITUTION_NAME})",
    # "students enrolled at X University only may apply"
    rf"\b(?:students?|applicants?)\s+(?:currently\s+)?(?:enrolled|registered)\s+(?:at|of|in)\s+"
    rf"(?:the\s+)?(?P<inst9>{_INSTITUTION_NAME})\s+(?:only|are\s+the\s+only|may\s+only\s+apply)",
    # "current/currently enrolled students at/of X University"
    rf"\b(?:current|currently\s+enrolled|enrolled|registered|full[- ]time|part[- ]time)\s+"
    rf"(?:[\w'-]+\s+){{0,4}}students?\s+(?:at|of|in)\s+(?:the\s+)?(?P<inst2>{_INSTITUTION_NAME})",
    # "must be enrolled at X University", "must be a student of X"
    rf"\bmust\s+be\s+(?:a\s+|an\s+)?(?:currently\s+)?(?:enrolled|registered|matriculated)\s+"
    rf"(?:student|undergraduate|postgraduate|graduate|researcher|fellow)?\s*"
    rf"(?:at|of|in)\s+(?:the\s+)?(?P<inst3>{_INSTITUTION_NAME})",
    # "X University students only", "X students only"
    rf"\b(?P<inst4>{_INSTITUTION_NAME})\s+(?:students?|faculty|staff|alumni|members?)\s+only\b",
    # "employees/staff/faculty/alumni of X University only"
    rf"\b(?:employees?|staff|faculty|alumni|students?|members?)\s+of\s+(?:the\s+)?"
    rf"(?P<inst5>{_INSTITUTION_NAME})\s+only\b",
    # "only students of X University may apply"
    rf"\bonly\s+(?:students?|faculty|staff|alumni|graduates?|members?)\s+(?:of|from|at)\s+"
    rf"(?:the\s+)?(?P<inst6>{_INSTITUTION_NAME})",
    # "available only to X University students" (name precedes 'students')
    rf"\b(?:only|exclusively)\s+(?:available\s+)?(?:to|for)\s+(?:the\s+)?"
    rf"(?P<inst7>{_INSTITUTION_NAME})\s+(?:students?|faculty|staff|alumni|community)\b",
)
_INSTITUTION_TRIGGER_PATTERNS = tuple(re.compile(p, re.I) for p in _INSTITUTION_TRIGGER_PATTERNS)
# Phrases that look like restrictions but name no specific institution.
_GENERIC_INSTITUTION_PHRASES = re.compile(
    r"\b(?:only|exclusively|restricted\s+to)\s+(?:to\s+)?(?:current(?:ly)?\s+)?"
    r"(?:enrolled\s+)?(?:students?|applicants?)\s+(?:at|of|from)\s+"
    r"(?:a|an|the|any|your|their|one)\s+(?:specific|particular|single|home|host|partner)?\s*"
    r"(?:university|college|institution|school)\b"
    r"|\binternal\s+(?:competition|scholarship|call|grant|applicants?|students?)\b"
    r"|\b(?:current|existing)\s+students?\s+only\b"
    r"|\bmust\s+be\s+(?:a\s+)?(?:currently\s+)?(?:enrolled|registered)\s+student\s+at\s+"
    r"(?:a|an|the)\s+(?:specific|particular|single)\s+(?:university|college|institution)\b",
    re.I,
)
_INTERNAL_TO_UNIVERSITY_RE = re.compile(
    r"\b(?:internal|in-house|intramural)\s+(?:competition|challenge|scholarship|grant|call|"
    r"funding|award|programme|program)\b|\bopen\s+only\s+to\b",
    re.I,
)
_MEMBERSHIP_EXCLUSIVE_PATTERNS = (
    re.compile(
        r"\b(?:must|should)\s+be\s+(?:a\s+|an\s+)?(?:active\s+|current\s+|paid\s+|dues[- ]paying\s+)?"
        r"(?:member|fellow|affiliate|employee|staff|faculty|alumni)\s+of\s+"
        r"(?:the\s+|a\s+)?([A-Z][\w&.'\u2019-]*(?:\s+[A-Z][\w&.'\u2019-]*){0,4})",
        re.I,
    ),
    re.compile(
        r"\b(?:only|exclusively)\s+(?:open\s+|available\s+)?(?:(?:to|for)\s+)?"
        r"(?:members?|fellows?|affiliates?|employees?|staff|alumni)\s+of\s+"
        r"(?:the\s+|a\s+)?([A-Z][\w&.'\u2019-]*(?:\s+[A-Z][\w&.'\u2019-]*){0,4})",
        re.I,
    ),
    re.compile(
        r"\b(?:open|available|restricted|limited|exclusive)\s+(?:only\s+|exclusively\s+)?(?:to|for)\s+"
        r"(?:members?|fellows?|affiliates?|employees?|staff|alumni)\s+of\s+"
        r"(?:the\s+|a\s+)?([A-Z][\w&.'\u2019-]*(?:\s+[A-Z][\w&.'\u2019-]*){0,4})",
        re.I,
    ),
)
_UNIVERSITY_OR_COLLEGE_WORDS = re.compile(
    r"\b(?:university|college|institute|school|polytechnic|academy)\b", re.I
)
_INTERNATIONAL_NO_RE = re.compile(
    r"\b(?:not\s+open\s+to\s+international|international\s+(?:applicants?|students?)\s+"
    r"(?:are\s+)?(?:not\s+eligible|ineligible|not\s+accepted|excluded)|"
    r"only\s+(?:us|u\.s\.|uk|domestic|national|local)\s+(?:citizens?|students?|residents?))\b",
    re.I,
)
_EXPERIENCE_RE = re.compile(
    r"\b(?:\d+\+?\s*years?\s+(?:of\s+)?(?:professional|work|relevant|research|leadership)\s+experience|"
    r"minimum\s+of\s+\d+\s+years?\s+experience|prior\s+(?:professional|work|research)\s+experience|"
    r"must\s+have\s+(?:prior|previous)\s+experience|experience\s+(?:is\s+)?required)\b",
    re.I,
)
_NOT_STUDENT_LEVEL_RE = re.compile(
    # Staff/faculty/employee-only roles are not student/early-career opportunities.
    # Note: postdoctoral researchers are early-career professionals and are NOT
    # excluded here (many 13-30/early-career fellowships are open to them).
    r"\b(?:only\s+(?:open\s+)?(?:to|for)|open\s+only\s+to|restricted\s+to|limited\s+to|"
    r"exclusively\s+(?:for|to))\s+(?:faculty|staff|employees?|professors?|"
    r"academic\s+staff)\b"
    r"|\b(?:faculty|staff|employees?|professors?)\s+only\b"
    # Very senior researchers (>10/15 years post-PhD) are outside the target 13-30/
    # early-career audience; ordinary 2-5 years experience requirements are not.
    r"|\b(?:more|over)\s+(?:1[05]|ten|fifteen)\+?\s+years?\s+(?:post[- ]?phd|"
    r"since\s+(?:your\s+)?phd)\b"
    r"|\bsenior\s+(?:stage|researchers?|scientists?|professionals?)\b.{0,60}"
    r"\b(?:more\s+than\s+)?(?:1[05]|ten|fifteen)\+?\s+years?\b",
    re.I,
)

# Sentences that genuinely restrict an opportunity to people already inside one
# institution/organisation. Merely requiring admission/an offer to a university
# programme is NOT an institution restriction — external applicants can and do
# apply for university scholarships/programmes.
_EXCLUSIVE_CUE_RE = re.compile(
    r"\bopen\s+only\s+to\b"
    r"|\b(?:only|exclusively)\s+(?:open\s+)?(?:to|for)\s+[^.]{0,110}\b"
    r"(?:students?|undergraduates?|postgraduates?|graduates?|researchers?|faculty|staff|alumni|members?)\b"
    r"|\b(?:restricted|limited)\s+to\s+[^.]{0,90}\b"
    r"(?:students?|undergraduates?|postgraduates?|faculty|staff|alumni|members?)\b"
    r"|\bcurrent(?:ly)?\s+(?:enrolled\s+)?(?:[\w'-]+\s+){0,6}students?\b"
    r"|\bexisting\s+(?:[\w'-]+\s+){0,4}students?\b"
    r"|\bregistered\s+(?:[\w'-]+\s+){0,6}students?\b"
    r"|\b(?:undergraduate|graduate|postgraduate)\s+student\s+of\s+[A-Z]"
    r"|\benrolled\b[^.]{0,100}\bat\s+the\s+time\s+of\b"
    r"|\bstudents?\s+(?:at|of|from)\s+[^.]{0,90}\bonly\b"
    r"|\bopen\s+to\s+[^.]{0,90}\bstudents?\s+(?:enrolled|registered|currently|during)\b"
    r"|\binternal\s+(?:competition|challenge|scholarship|grant|call|award|funding|programme|program)\b"
    r"|\b(?:exclusively|only)\s+(?:to|for)\s+(?:students?|applicants?)\s+(?:of|from)\b"
    r"|\bpartner\s+institutions?\b[^.]{0,80}\b(?:only|exclusively|select|selected)\b"
    r"|\b(?:exclusively|only)\s+(?:to|for)\s+[^.]{0,70}\bpartner\s+institutions?\b"
    r"|\bnominat(?:ed|ion)\s+by\s+(?:their|your|the)?\s*(?:home|partner)\s+institution\b"
    r"|\b(?:must|should)\s+be\s+(?:a\s+)?(?:currently\s+)?(?:enrolled\s+)?student\s+(?:at|of)\b"
    r"|\b(?:must|should)\s+be\s+(?:currently\s+)?(?:enrolled|registered)\s+at\b"
    r"|\b(?:only|exclusively)\s+(?:open\s+)?(?:to\s+)?(?:members?|fellows?|affiliates?)\s+of\b"
    r"|\bmembers?\s+only\b|\b(?:faculty|staff|employees?|alumni)\s+only\b",
    re.I,
)
_NON_RESTRICTION_SENTENCE_RE = re.compile(
    r"\b(?:are|is)\s+not\s+eligible\b|\bineligible\b|\bcannot\s+apply\b|"
    r"\bnot\s+open\s+to\b|\bnot\s+(?:restricted|limited)\s+to\b|"
    r"\bnot\s+only\b|\bnot\s+just\b|"
    r"\bnot\s+(?:a\s+)?(?:currently\s+)?(?:enrolled|current|registered)\b|"
    r"\bmust\s+not\s+be\b[^.]{0,70}\b(?:student|enrolled|registered)\b|"
    r"\bnot\s+have\s+been\s+(?:enrolled|registered)\b|"
    r"\bfinancial\s+aid\s+(?:is\s+)?(?:restricted|limited|only)\b",
    re.I,
)
_INST_NAME_STOPWORDS = {
    "university", "universite", "universitat", "college", "institute", "school",
    "polytechnic", "academy", "academia", "hochschule", "the", "of", "and", "for",
    "at", "in", "de", "du", "la", "le", "des", "partner", "institutions",
    "students", "student", "applicants", "programme", "program", "select",
}


def _name_tokens(name: object) -> set[str]:
    raw = _norm_text(name)
    return {
        tok for tok in re.findall(r"[a-z0-9]+", raw)
        if len(tok) >= 3 and tok not in _INST_NAME_STOPWORDS
    }


# Page-wide sentences (footer, partner portals, FAQs) are noisy; only treat
# sentences that look like eligibility rules as evidence for exclusions.
_ELIGIBILITY_PAGE_SENTENCE_RE = re.compile(
    r"\b(?:eligib\w*|who can apply|applicants? (?:must|should|need|are required)|"
    r"must be (?:a |an |currently )?(?:enrolled|registered|student|faculty|staff|employee|professor)|"
    r"open only|only open|exclusively (?:open|for|to)|restricted to|limited to|"
    r"internal (?:competition|challenge|scholarship|grant|call|award|funding|programme|program)|"
    r"only\s+(?:open\s+)?(?:to\s+)?(?:members?|fellows?|affiliates?|employees?|staff|alumni)\s+of|"
    r"students? only|partner institutions?|nominat(?:ed|ion) by)\b",
    re.I,
)
_PAGE_NOISE_RE = re.compile(
    r"\b(?:website|web pages?|sharepoint|newsletter|cookie|privacy policy|language pages?|"
    r"staff portal|intranet|log ?in|external links?|terms of use)\b",
    re.I,
)


def _eligibility_page_sentences(text: object) -> list[str]:
    out: list[str] = []
    for sentence in _sentences(text):
        if _NON_RESTRICTION_SENTENCE_RE.search(sentence):
            continue
        if _PAGE_NOISE_RE.search(sentence):
            continue
        if _ELIGIBILITY_PAGE_SENTENCE_RE.search(sentence):
            out.append(sentence)
    return out


def _exclusive_restriction_sentences(text: object) -> list[str]:
    out: list[str] = []
    for sentence in _sentences(text):
        if _NON_RESTRICTION_SENTENCE_RE.search(sentence):
            continue
        if not _EXCLUSIVE_CUE_RE.search(sentence):
            continue
        # Bare "Currently enrolled students must have completed..." describes a
        # condition for an already-open programme (entering OR enrolled), not an
        # institution-only restriction. Require a genuinely restrictive marker
        # when the cue is only the current/enrolled-students alternative.
        if (
            re.search(r"\b(?:current(?:ly)?|registered|existing)\b[^.]{0,40}\bstudents?\b", sentence, re.I)
            and not re.search(
                r"\b(?:only|exclusively|restricted|limited|open to|eligib\w*|"
                r"may apply|can apply|must be|must currently|required to be|"
                r"not eligible|ineligible)\b",
                sentence,
                re.I,
            )
        ):
            continue
        out.append(sentence)
    return out


def _has_not_student_level(focus_text: object, page_text: object = "") -> bool:
    candidates = list(_sentences(focus_text)) + _eligibility_page_sentences(page_text)
    for sentence in candidates:
        if _NON_RESTRICTION_SENTENCE_RE.search(sentence):
            continue
        if _NOT_STUDENT_LEVEL_RE.search(sentence):
            return True
    return False


def _validated_institution_restrictions(
    names: list[str],
    focus_corpus: str,
    regex_names: list[str] | None = None,
) -> list[str]:
    """Keep only names supported by an actual exclusive/current-student cue.

    This filters out the common LLM mistake of labelling every scholarship
    hosted at a university (requiring admission/an offer to study there) as
    "institution-restricted". External applicants can apply for those.

    ``regex_names`` come from our own strict exclusive-pattern extraction and
    are accepted; LLM-supplied names must be backed by an exclusive cue in the
    eligibility-focused text (notes/summary/instructions/eligibility quote) so
    unrelated sentences elsewhere on a long webpage cannot cause a false block.
    """
    regex_set = {str(n).casefold() for n in (regex_names or [])}
    cue_sentences = _exclusive_restriction_sentences(focus_corpus)
    cue_blob = " \n ".join(cue_sentences).lower()
    validated: list[str] = []
    for name in names:
        if name.casefold() in regex_set:
            validated.append(name)
            continue
        if not cue_blob:
            continue
        tokens = _name_tokens(name)
        if not tokens:
            continue
        raw_low = name.lower()
        if raw_low in cue_blob:
            validated.append(name)
            continue
        hits = sum(1 for tok in tokens if re.search(rf"\b{re.escape(tok)}\b", cue_blob))
        if hits >= 1 and (hits >= min(2, len(tokens)) or len(tokens) == 1):
            validated.append(name)
            continue
        if len(tokens) >= 2 and any(
            tok in {"partner", "nomination", "exchange", "consortium"} for tok in tokens
        ) and any(k in cue_blob for k in ("partner institution", "nominat")):
            validated.append(name)
    return validated


def _clean_inst_name(value: object) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip(" .,;:-")
    # Cut trailing sentence fragments accidentally captured from notes.
    text = re.split(r";|\.\s+", text, maxsplit=1)[0].strip(" .,;:-")
    if not text:
        return ""
    if not text[0].isupper():
        return ""
    first = text.split()[0].lower().strip(".'")
    if first in _INST_FIRST_WORDS or first in ("degree-seeking", "secondary", "good", "applicants"):
        return ""
    if len(text) < 4:
        return ""
    # Drop a leading generic word such as "The".
    text = re.sub(r"^The\s+", "", text)
    return text[:160]


def _sentences(text: object) -> list[str]:
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    if not raw:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", raw) if s.strip()]


def _eligibility_focus_text(opp: dict) -> str:
    elig = opp.get("eligibility") if isinstance(opp.get("eligibility"), dict) else {}
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    ev_elig = ev.get("eligibility")
    if isinstance(ev_elig, dict):
        ev_elig = ev_elig.get("quote")
    return " ".join([
        str(opp.get("title") or ""),
        str(opp.get("summary") or ""),
        str(opp.get("award") or ""),
        " ".join(str(n) for n in (elig.get("notes") or []) if isinstance(elig.get("notes"), list)),
        str(opp.get("instructions") or "")[:2000],
        str(ev_elig or ""),
    ])


def _extract_institutional_candidates(opp: dict, text: str) -> tuple[list[str], list[str]]:
    """Return (regex_discovered_names, explicit_llm_names)."""
    elig = opp.get("eligibility") if isinstance(opp.get("eligibility"), dict) else {}
    explicit: list[str] = []
    for key in (
        "institutionalRestrictions", "institutional_restrictions",
        "institutionRestrictions", "institution_restrictions",
    ):
        val = elig.get(key)
        if isinstance(val, (list, tuple)):
            explicit.extend(str(v) for v in val if str(v).strip())
        elif isinstance(val, str) and val.strip():
            explicit.append(val)
    if isinstance(opp.get("institutional_restrictions"), (list, tuple, str)):
        val = opp.get("institutional_restrictions")
        explicit.extend(val if isinstance(val, (list, tuple)) else [val])

    explicit_clean: list[str] = []
    for item in explicit:
        cleaned = _clean_inst_name(item)
        if cleaned and cleaned.casefold() not in {x.casefold() for x in explicit_clean}:
            explicit_clean.append(cleaned)

    found: list[str] = []
    seen: set[str] = set()

    elig_focus = _eligibility_focus_text(opp)
    candidate_sentences = list(_sentences(elig_focus)) + _eligibility_page_sentences(text)
    # Membership in one specific organisation/programme is also exclusive.
    for sentence in candidate_sentences:
        if _NON_RESTRICTION_SENTENCE_RE.search(sentence):
            continue
        for rx in _INSTITUTION_TRIGGER_PATTERNS:
            for match in rx.finditer(sentence):
                # inst2 is the weak "current/enrolled ... students at X" pattern;
                # only treat it as a restriction when the sentence itself is
                # restrictive (not merely a condition for current students).
                if "(?P<inst2>" in rx.pattern and not re.search(
                    r"\b(?:only|exclusively|restricted|limited|must be|must currently|"
                    r"required to be|open to current)\b",
                    sentence,
                    re.I,
                ):
                    continue
                value = next((g for g in match.groups() if g), "")
                cleaned = _clean_inst_name(value)
                if cleaned and cleaned.casefold() not in seen:
                    seen.add(cleaned.casefold())
                    found.append(cleaned)
        for rx in _MEMBERSHIP_EXCLUSIVE_PATTERNS:
            for match in rx.finditer(sentence):
                raw = match.group(1) if match.groups() else match.group(0)
                if _UNIVERSITY_OR_COLLEGE_WORDS.search(raw):
                    continue  # handled by institution patterns
                cleaned = _clean_inst_name(raw)
                if cleaned and len(cleaned.split()) <= 5:
                    tag = f"Member of {cleaned}"
                    if tag.casefold() not in seen:
                        seen.add(tag.casefold())
                        found.append(tag)
    return found, explicit_clean


def screen_eligibility(
    opp: dict | None,
    page_text: object = "",
    *,
    sources: list[str] | None = None,
) -> dict:
    """Structured eligibility audit for accessibility to Eureka's audience.

    Returns extracted restrictions plus a decision:
      * ``suitable`` — open to broad / multi-country / multi-institution applicants;
      * ``restricted_acceptable`` — specific but acceptable limits (nationality,
        region, education level, age, gender, experience) that still leave a
        realistic path for our audience;
      * ``excluded`` — exclusively open to one institution's students/staff/
        alumni or one specific organisation/programme's members;
      * ``unclear`` — eligibility could not be established; keep as draft.
    """
    opp = opp if isinstance(opp, dict) else {}
    elig = opp.get("eligibility") if isinstance(opp.get("eligibility"), dict) else {}
    text = " ".join(str(x or "") for x in (page_text, *[s or "" for s in (sources or [])]))
    notes = [str(n).strip() for n in (elig.get("notes") or []) if str(n).strip()] if isinstance(elig.get("notes"), list) else []
    countries = [str(c).strip() for c in (elig.get("countries") or []) if str(c).strip()] if isinstance(elig.get("countries"), list) else []
    nationalities = [str(c).strip() for c in (elig.get("nationalities") or []) if str(c).strip()] if isinstance(elig.get("nationalities"), list) else []
    levels = [str(c).strip() for c in (elig.get("educationLevels") or []) if str(c).strip()] if isinstance(elig.get("educationLevels"), list) else []

    regex_names, explicit_names = _extract_institutional_candidates(opp, text)
    focus_corpus = _eligibility_focus_text(opp)
    corpus = " ".join([
        str(opp.get("title") or ""), str(opp.get("summary") or ""), str(opp.get("award") or ""),
        str((opp.get("evidence") or {}).get("eligibility", {}).get("quote")
            if isinstance((opp.get("evidence") or {}).get("eligibility"), dict) else ""),
        " ".join(notes), str(opp.get("instructions") or "")[:2000], text[:60_000],
    ])
    page_elig_sentences = _eligibility_page_sentences(text)
    validation_corpus = focus_corpus + (
        "\n" + " ".join(page_elig_sentences) if page_elig_sentences else ""
    )
    institutional = _validated_institution_restrictions(
        regex_names + explicit_names, validation_corpus, regex_names=regex_names
    )
    not_student_level = _has_not_student_level(focus_corpus, text)
    generic_restriction = bool(_GENERIC_INSTITUTION_PHRASES.search(corpus)) or bool(
        re.search(r"\binternal\s+(?:university\s+)?competition\b", corpus, re.I)
    )

    intl_raw = None
    for key in ("internationalAccepted", "international_accepted", "acceptsInternational"):
        if key in elig:
            intl_raw = elig.get(key)
            break
    if isinstance(intl_raw, str):
        low = intl_raw.strip().lower()
        international_accepted = True if low in ("true", "yes", "1") else False if low in ("false", "no", "0") else None
    elif isinstance(intl_raw, bool):
        international_accepted = intl_raw
    else:
        international_accepted = None
    if international_accepted is None:
        if _INTERNATIONAL_NO_RE.search(corpus):
            international_accepted = False
        elif countries and any(c.lower() in ("global", "africa", "worldwide") for c in countries):
            international_accepted = True

    experience: list[str] = []
    for key in ("experienceRequirements", "experience_requirements", "experienceRequired"):
        val = elig.get(key)
        if isinstance(val, (list, tuple)):
            experience.extend(str(v).strip() for v in val if str(v).strip())
        elif isinstance(val, str) and val.strip():
            experience.append(val.strip())
    if not experience:
        for m in _EXPERIENCE_RE.finditer(corpus):
            experience.append(m.group(0).strip())
    experience = list(dict.fromkeys(experience))

    other_limits = list(notes)
    for key in ("otherLimitations", "other_limitations", "otherRestrictions"):
        val = elig.get(key)
        if isinstance(val, (list, tuple)):
            other_limits.extend(str(v).strip() for v in val if str(v).strip())
        elif isinstance(val, str) and val.strip():
            other_limits.append(val.strip())

    flags: list[str] = []
    if institutional:
        flags.append("institution_restricted")
    if generic_restriction and not institutional:
        flags.append("institution_restricted_generic")
    if not_student_level:
        flags.append("not_student_level")
    if international_accepted is False:
        flags.append("international_not_accepted")
    if experience:
        flags.append("experience_required")
    if (elig.get("ageMin") is not None and int(elig.get("ageMin") or 0) > 30) or (
        elig.get("ageMax") is not None and int(elig.get("ageMax") or 100) < 18
    ):
        flags.append("age_restrictive")

    broad_scope = any(
        c.lower() in ("global", "worldwide", "africa", "african union")
        for c in countries + nationalities
    )
    if not countries and not nationalities:
        # Page/eligibility evidence might state broad scope in plain text.
        if re.search(
            r"\b(?:open to (?:all|any) (?:international )?(?:students|applicants)|"
            r"open to both domestic and international|"
            r"international\s+(?:students?|applicants?)|must be international (?:students?|applicants?)|"
            r"international fee[- ]paying students?|overseas fee[- ]paying students?|"
            r"applicants from anywhere|from any country|any country|all nationalities|all countries|"
            r"citizens? (?:from|of) (?:countries |any )?outside the EU|non-EU/EEA|"
            r"developing (?:and emerging )?countries|low[- ]income countries|"
            r"regardless of nationality|worldwide|globally)\b",
            corpus,
            re.I,
        ):
            broad_scope = True
            if international_accepted is None:
                international_accepted = True
    unclear_reasons: list[str] = []
    if not countries and not nationalities and not broad_scope:
        unclear_reasons.append("eligible countries/nationalities not stated")
    if not levels:
        unclear_reasons.append("education levels not stated")
    if generic_restriction and not institutional:
        unclear_reasons.append("institution-only wording without a confidently identified institution")

    if institutional:
        decision = "excluded"
        reason = "exclusively restricted to applicants from a specific institution/organisation: " + "; ".join(institutional[:3])
    elif generic_restriction:
        decision = "excluded"
        reason = "institution-restricted opportunity (not open to external applicants)"
    elif not_student_level:
        decision = "excluded"
        reason = "not open to students or early-career applicants"
    elif unclear_reasons:
        decision = "unclear"
        reason = "; ".join(unclear_reasons)
    elif broad_scope and (not experience) and not flags:
        decision = "suitable"
        reason = "open to broad international/African applicant pool"
    else:
        decision = "restricted_acceptable"
        parts = []
        if countries or nationalities:
            parts.append("eligible locations: " + ", ".join(dict.fromkeys(countries + nationalities))[:160])
        if levels:
            parts.append("education: " + ", ".join(levels)[:120])
        if flags:
            parts.append("flags: " + ", ".join(flags))
        reason = "; ".join(parts) or "specific but acceptable eligibility restrictions"

    return {
        "decision": decision,
        "reason": reason,
        "institutional_restrictions": institutional,
        "institutional_restricted": bool(institutional or generic_restriction),
        "eligible_nationalities": nationalities,
        "eligible_countries": countries,
        "geographic_restrictions": countries if (countries and not broad_scope) else [],
        "education_requirements": levels,
        "age_min": elig.get("ageMin"),
        "age_max": elig.get("ageMax"),
        "gender": elig.get("gender") or "any",
        "experience_requirements": experience,
        "membership_requirements": [
            x for x in institutional if x.lower().startswith("member of ")
        ] + [n for n in notes if re.search(r"\bmember(?:ship)?\b", n, re.I)][:4],
        "international_accepted": international_accepted,
        "other_limitations": list(dict.fromkeys(other_limits))[:8],
        "flags": flags,
        "unclear": decision == "unclear",
    }


# ---------------------------------------------------------------- funding assessment
_FULL_TUITION_RE = re.compile(
    r"\b(?:full\s+tuition|100\s*%\s*(?:of\s*)?(?:the\s+)?(?:tuition|course|programme|program)?\s*"
    r"(?:fees?|costs?|waiver|scholarship)|tuition\s+fee\s+waiver\s+for\s+(?:the\s+)?(?:whole|entire|full)|"
    r"full\s+(?:academic\s+)?(?:course\s+)?(?:tuition\s+)?fees?|course\s+fees?\s+in\s+full|"
    r"full\s+(?:phd\s+|doctoral\s+|research\s+)?studentship|full\s+phd\s+(?:scholarship|funding)|"
    r"tuition[- ]free|no\s+tuition\s+fees?|tuition\s*(?:is\s*)?(?:fully\s+)?covered|"
    r"tuition\s+fee\s+waiver|"
    r"covers?\s+(?:the\s+)?(?:full\s+)?(?:tuition|course\s+fees?|academic\s+fees?)|"
    r"covering\s+(?:the\s+)?(?:full\s+)?(?:tuition|course\s+fees?|academic\s+fees?)|"
    r"full\s+scholarship|full\s+funding|fully[- ]funded|full\s+ride|"
    r"waiver\s+of\s+(?:the\s+)?(?:full\s+)?tuition|100\s*%\s+tuition)\b",
    re.I,
)
_FULL_TUITION_UNAMBIGUOUS_RE = re.compile(
    r"\b(?:full\s+tuition|100\s*%\s*(?:of\s*)?(?:the\s+)?tuition|tuition\s+fee\s+waiver\s+for\s+"
    r"(?:the\s+)?(?:whole|entire|full)|full\s+(?:academic\s+)?(?:course\s+)?fees?|"
    r"course\s+fees?\s+in\s+full|tuition[- ]free|full\s+scholarship|full\s+funding|"
    r"fully[- ]funded|full\s+ride|100\s*%\s+tuition|covering\s+(?:the\s+)?tuition\s+fees?|"
    r"covering\s+tuition\s+fees?\s+and\s+living)\b",
    re.I,
)
_PARTIAL_FUNDING_RE = re.compile(
    r"(?:^|[^A-Za-z0-9])(?:partially?[\s-]?funded|partial\s+(?:scholarship|funding|tuition|support|award|grant)|"
    r"tuition\s+fee\s+(?:discount|reduction)|fee\s+(?:discount|reduction)|merit\s+(?:scholarship|award)s?\s+"
    r"(?:valued|worth)|scholarships?\s+(?:valued|worth|ranging|of\s+(?:up\s+to\s+)?[$\u00a3\u20ac])|"
    r"tuition\s+waivers?\s+(?:ranging|of|up\s+to)|"
    r"(?:award|grant|stipend)\s+of\s+[$\u00a3\u20ac\u20a6\u20b9]|"
    r"up\s+to\s+(?:\d[\d,.]*\s*%|[$\u00a3\u20ac\u20a6\u20b9])|"
    r"towards?\s+(?:tuition|fees|costs)[^.]{0,40}[$\u00a3\u20ac\u20a6\u20b9]|"
    r"[$\u00a3\u20ac\u20a6\u20b9][\d,.]+\s+(?:towards?|for)\s+(?:tuition|fees|costs)|"
    r"contribution\s+(?:towards|to)\s+(?:tuition|fees)|"
    r"discount\s+of\s+[$\u00a3\u20ac]|reduction\s+of\s+[$\u00a3\u20ac]|"
    r"[$\u00a3\u20ac\u20a6\u20b9]\s?[\d,.]+(?:\s*[\u2013-]\s*[$\u00a3\u20ac\u20a6\u20b9]?\s?[\d,.]+)?\+?"
    r"(?:\s*(?:/|per)\s*\w+)?\s+(?:tuition\s+)?(?:fee\s+)?(?:waiver|discount|reduction|award|scholarship)|"
    r"tuition\s+waiver\s+of\s+[$\u00a3\u20ac\u20a6\u20b9]|"
    r"(?:covers?|covering|provides?)\s+(?:only\s+)?(?:part|a\s+portion|some))"
    r"(?=$|[^A-Za-z0-9])",
    re.I,
)
_SOFT_PARTIAL_RE = re.compile(
    r"\b(?:towards?\s+(?:tuition|fees|costs)|financial\s+aid\s+towards|"
    r"contribution\s+(?:towards|to)\s+(?:tuition|fees)|tuition\s+support|"
    r"scholarship\s+worth|scholarship\s+valued)\b",
    re.I,
)
# Partial signals that specifically describe a reduced amount of tuition/funding
# (as opposed to generic "partially funded" wording when full tuition is covered
# and only flights/accommodation are self-funded, which Eureka accepts).
_SPECIFIC_PARTIAL_RE = re.compile(
    r"\b(?:partial\s+tuition|part\s+of\s+(?:the\s+)?tuition|"
    r"tuition\s+fee\s+(?:discount|reduction)|fee\s+(?:discount|reduction)|"
    r"money\s+towards|towards?\s+(?:tuition|fees|costs)[^.]{0,30}[$\u00a3\u20ac\u20a6\u20b9]|"
    r"up\s+to\s+(?:\d[\d,.]*\s*%|[$\u00a3\u20ac\u20a6\u20b9])|"
    r"covers?\s+(?:only\s+)?(?:part|a\s+portion|some)|"
    r"(?:award|grant|stipend)\s+of\s+[$\u00a3\u20ac\u20a6\u20b9]|"
    r"scholarships?\s+(?:valued|worth|ranging)|"
    r"tuition\s+waivers?\s+(?:ranging|of|up\s+to))\b"
    r"|[$\u00a3\u20ac\u20a6\u20b9]\s?[\d,.]+(?:\s*[\u2013-]\s*[$\u00a3\u20ac\u20a6\u20b9]?\s?[\d,.]+)?\+?"
    r"(?:\s*(?:/|per)\s*\w+)?\s+(?:tuition\s+)?(?:fee\s+)?(?:waiver|discount|reduction)",
    re.I,
)
_PERCENT_RE = re.compile(r"(\d{1,3})\s*%\s*(?:of\s+)?(?:the\s+)?(?:tuition|fees?|programme|program|course|scholarship|funding)?", re.I)
_MOST_FUNDING_RE = re.compile(
    r"\b(?:covers?\s+most|most\s+(?:major\s+)?(?:educational\s+|programme\s+|program\s+)?(?:expenses|costs)|"
    r"nearly\s+all\s+(?:expenses|costs)|majority\s+of\s+(?:expenses|costs|tuition))\b",
    re.I,
)
_UNFUNDED_RE = re.compile(
    r"\b(?:unfunded|self[\s-]?funded|not[\s-]?funded|no[\s-]?funding|unpaid|"
    r"applicants?\s+(?:must|will)\s+(?:pay|cover)|student\s+is\s+responsible\s+for)\b",
    re.I,
)


def _normalize_funding_level(value: object) -> str:
    raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not raw:
        return ""
    if raw in ("full", "full_ride", "fully_funded", "full_funding", "all_inclusive", "all_expenses"):
        return "full"
    if raw in ("full_tuition", "tuition_full", "full_tuition_plus", "full_fees", "tuition_only_full"):
        return "full_tuition"
    if raw in ("most", "most_expenses", "most_major_expenses", "majority"):
        return "most"
    if raw in ("partial", "partial_funding", "partial_tuition", "modest", "small_partial", "stipend_only"):
        return "partial"
    if raw in ("none", "unfunded", "no_funding", "self_funded"):
        return "none"
    return ""


def assess_funding(
    opp: dict | None,
    page_text: object = "",
    *,
    sources: list[str] | None = None,
) -> dict:
    """Evaluate what share of the real programme cost a scholarship covers.

    Full-ride, full-tuition (even when flights are not covered) and most-major-
    expense awards are eligible for Scholarships. Modest partial awards (small
    tuition discounts, fixed token amounts toward an expensive degree, stipend-
    only support) are excluded for Scholarships; other categories such as
    grants, prizes, internships and conferences are not excluded by this gate.
    """
    opp = opp if isinstance(opp, dict) else {}
    category = str(opp.get("category") or "").strip().lower()
    text = " ".join(str(x or "") for x in (page_text, *[s or "" for s in (sources or [])]))
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    funding_ev = ev.get("funding")
    funding_quote = ""
    if isinstance(funding_ev, dict):
        funding_quote = str(funding_ev.get("quote") or "")
    elif isinstance(funding_ev, str):
        funding_quote = funding_ev
    blob = " ".join([
        str(opp.get("title") or "x"),
        str(opp.get("award") or ""),
        str(opp.get("summary") or ""),
        str(opp.get("instructions") or "")[:2000],
        funding_quote,
        " ".join(str(t) for t in (opp.get("tags") or []) if isinstance(opp.get("tags"), list)),
    ])
    # For page-derived assessment, focus on funding-looking sentences so
    # unrelated mentions (e.g. "tuition is $40,000") do not become coverage.
    if text:
        funding_sentences = [
            s for s in _sentences(text)
            if re.search(r"\b(?:scholarship|fund|funding|cover|tuition|stipend|allowance|"
                         r"accommodation|housing|airfare|flights?|travel|waiver|discount|"
                         r"fee|living|insurance|grant|prize|award)\b", s, re.I)
        ]
        blob = (blob + " " + " ".join(funding_sentences[:30]))[:12_000]

    explicit = ""
    for key in ("funding_level", "fundingLevel", "fundingCoverage", "funding_coverage"):
        if opp.get(key):
            explicit = _normalize_funding_level(opp.get(key))
            if explicit:
                break

    coverage = funding_coverage(blob)
    full_claim = bool(opp.get("full_ride")) and all(coverage.values()) and bool(
        funding_quote or opp.get("award")
    )
    unambiguous_full_tuition = bool(_FULL_TUITION_UNAMBIGUOUS_RE.search(blob))
    full_tuition = unambiguous_full_tuition or bool(_FULL_TUITION_RE.search(blob))
    most = bool(_MOST_FUNDING_RE.search(blob))

    percents = []
    for m in _PERCENT_RE.finditer(blob):
        try:
            pct = int(m.group(1))
        except ValueError:
            continue
        window = blob[max(0, m.start() - 60): m.end() + 60]
        # Ignore non-funding percentages such as international-student caps,
        # admission quotas, grade averages or place allocations.
        if re.search(
            r"\b(?:cap|capped|caps|quota|allocation|allocated|places?|spots?|seats?|intake|"
            r"international\s+(?:student\s+)?(?:caps?|allocation)|admission|average|grade|gpa)\b",
            window,
            re.I,
        ):
            continue
        if not re.search(
            r"\b(?:tuition|fees?|scholarship|funding|fund|cover(?:s|ed|ing)?|waiver|discount|"
            r"reduction|award|grant|stipend|costs?|expenses?|support)\b",
            window,
            re.I,
        ):
            continue
        if 0 < pct <= 100:
            percents.append(pct)
    max_pct = max(percents) if percents else 0

    # "50% or 100%" / "up to 100%" / "full or partial" advertise a full option.
    full_option = max_pct >= 100 or bool(
        re.search(r"\b(?:up\s+to\s+100\s*%|full\s+or\s+partial|partial\s+or\s+full|"
                  r"can\s+cover\s+part\s+or\s+all|part\s+or\s+all)\b", blob, re.I)
    )
    partial_signal = bool(_PARTIAL_FUNDING_RE.search(blob)) or (0 < max_pct < 100)
    specific_partial = bool(_SPECIFIC_PARTIAL_RE.search(blob)) or (0 < max_pct < 100)
    soft_partial = bool(_SOFT_PARTIAL_RE.search(blob))
    unfunded_signal = bool(_UNFUNDED_RE.search(blob)) and not (full_tuition or most or full_claim)

    level = explicit
    if not level:
        if full_claim:
            level = "full"
        elif most:
            level = "most"
        elif full_tuition or (full_option and re.search(r"\btuition|fees?\b", blob, re.I)):
            level = "full_tuition"
        elif partial_signal:
            level = "partial"
        elif soft_partial:
            # e.g. "financial aid towards tuition fees" with no fuller coverage
            # details: do not guess — hold for review/AI classification.
            level = "unclear"
        elif unfunded_signal:
            level = "none"
        else:
            level = "unclear"

    # A full-tuition offer that also lists "partial" options stays eligible
    # (the applicant can receive full tuition). A "full tuition" phrase must not
    # drown out an explicit tiny partial award like "£7,500 tuition fee waiver".
    if (
        level == "full_tuition"
        and not unambiguous_full_tuition
        and specific_partial
        and not full_option
        and not explicit
    ):
        level = "partial"
    if level == "full" and not full_claim and not _FULL_TUITION_RE.search(blob) and not _MOST_FUNDING_RE.search(blob) and partial_signal:
        level = "partial"

    is_scholarship = category == "scholarship" or (not category and bool(re.search(r"\bscholarship\b", str(opp.get("title") or ""), re.I)))
    # If the official text advertises a full option ("50% or 100%", "partial or
    # full", "up to 100%") or unambiguous full-tuition coverage, a conservative
    # model label of "partial" must not exclude the scholarship: the applicant
    # can receive the full award.
    if explicit == "partial" and level == "partial" and (
        full_option
        or unambiguous_full_tuition
        or (
            re.search(r"\btuition\s+fee\s+waiver\b", blob, re.I)
            and not partial_signal
        )
    ):
        level = "full_tuition"
    if level in ("full", "full_tuition", "most"):
        decision = "acceptable"
        reason = {
            "full": "covers tuition/fees, travel, accommodation and living costs",
            "full_tuition": "covers full tuition (and may add other benefits; smaller costs such as flights may be self-funded)",
            "most": "covers most major programme expenses",
        }[level]
    elif level == "partial":
        decision = "excluded" if is_scholarship else "acceptable"
        reason = (
            "modest partial scholarship leaves most educational/programme costs to the student"
            if is_scholarship else "partial support (not a scholarship funding gate)"
        )
    elif level == "none":
        decision = "excluded" if is_scholarship else "acceptable"
        reason = (
            "scholarship provides no meaningful financial coverage"
            if is_scholarship else "unfunded/self-funded (not a scholarship funding gate)"
        )
    else:
        decision = "unclear" if is_scholarship else "acceptable"
        reason = "scholarship coverage could not be established from the official information"

    return {
        "level": level,
        "decision": decision,
        "reason": reason,
        "category": category or ("Scholarship" if is_scholarship else ""),
        "coverage": coverage,
        "percentages_mentioned": percents[:6],
        "partial_signal": partial_signal,
        "full_tuition": full_tuition,
        "most_expenses": most,
        "unfunded_signal": unfunded_signal,
        "unclear": level == "unclear",
    }


# ------------------------------------------------------------------ aggregate audit
def audit_opportunity(opp: dict, page_text: object, today: str | None = None) -> dict:
    """Attach verified evidence/program key/deadline status and return gates.

    The input dict is updated in-place and returned under `opp`. `gate` holds
    `reject_stage`/`reject_reason` (hard rejection), plus `auto_publish_ok` and
    `notes` for softer draft-only conditions.
    """
    raw_ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    ev = verify_evidence(raw_ev, page_text)
    # Preserve non-quote evidence payloads (detail bridge, official source list,
    # student costs, prior audit metadata) while refreshing the quote checks.
    for _key, _value in raw_ev.items():
        if _key not in ev:
            ev[_key] = _value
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

    eligibility_screen = screen_eligibility(opp, page_text)
    funding_assessment = assess_funding(opp, page_text)
    # Persist assessments inside evidence (no schema change) so every consumer
    # (frontend, admin audit, recheck) can see why a row was accepted/held.
    ev["eligibility_screen"] = eligibility_screen
    ev["funding_assessment"] = funding_assessment
    if opp.get("student_costs"):
        ev["student_costs"] = opp.get("student_costs")
    opp["evidence"] = ev
    # Also expose the structured screening fields on eligibility for the UI
    # matcher/eligibility bullets without changing the standard keys.
    elig = dict(opp.get("eligibility") or {}) if isinstance(opp.get("eligibility"), dict) else {}
    elig["institutionalRestrictions"] = eligibility_screen["institutional_restrictions"]
    if eligibility_screen.get("international_accepted") is not None:
        elig["internationalAccepted"] = eligibility_screen["international_accepted"]
    if eligibility_screen.get("experience_requirements"):
        elig["experienceRequirements"] = eligibility_screen["experience_requirements"]
    elig["accessibility"] = eligibility_screen["decision"]
    opp["eligibility"] = elig

    all_verified, missing = evidence_status(ev, cycle["status"])
    notes = list(cycle["notes"])
    if missing:
        notes.append("unverified evidence: " + ", ".join(missing))
    funding_ok = True
    if opp.get("full_ride") and not funding_claim_ok(opp):
        funding_ok = False
        notes.append("full_ride claim lacks all four coverage types in verified funding evidence")

    reject_stage = cycle["reject_stage"]
    reject_reason = cycle["reject_reason"]
    if eligibility_screen["decision"] == "excluded" and not reject_stage:
        reject_stage = "INELIGIBLE_RESTRICTED"
        reject_reason = eligibility_screen["reason"]
    if funding_assessment["decision"] == "excluded" and not reject_stage:
        reject_stage = "INSUFFICIENT_FUNDING"
        reject_reason = funding_assessment["reason"]

    needs_review = False
    if not reject_stage:
        if eligibility_screen["decision"] == "unclear":
            needs_review = True
            notes.append("eligibility unclear: " + eligibility_screen["reason"])
        if funding_assessment["decision"] == "unclear":
            needs_review = True
            notes.append("funding coverage unclear: " + funding_assessment["reason"])

    auto_pub = bool(
        cycle["auto_publish_ok"]
        and all_verified
        and funding_ok
        and not reject_stage
        and not needs_review
        and eligibility_screen["decision"] in ("suitable", "restricted_acceptable")
        and funding_assessment["decision"] == "acceptable"
    )
    return {
        "opp": opp,
        "gate": {
            "reject_stage": reject_stage,
            "reject_reason": reject_reason,
            "auto_publish_ok": auto_pub,
            "needs_review": needs_review,
            "evidence_ok": all_verified,
            "missing_evidence": missing,
            "funding_ok": funding_ok,
            "eligibility": eligibility_screen,
            "funding": funding_assessment,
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


# ------------------------------------------------------- publication review policy
# Two-tier auto-publish rule (2026-12-30):
#   HARD flags hold a row in draft even when only one fires.
#   SOFT flags hold a row only when THREE OR MORE fire together.
# Clean rows publish immediately; 1-2 soft flags are stored as metadata only.
HARD_FLAGS = (
    "upfront_payment_required",
    "broken_or_missing_website",
    "possible_cancellation",
    "missing_provider",
)
SOFT_FLAGS = (
    "no_track_record",
    "no_social_media",
    "unaffiliated_org",
)
SOFT_FLAG_THRESHOLD = 3

FLAG_LABELS = {
    "upfront_payment_required": "Upfront fee",
    "broken_or_missing_website": "Broken/missing website",
    "possible_cancellation": "Possible cancellation",
    "missing_provider": "Missing provider",
    "missing_deadline": "Missing/invalid deadline",
    "missing_description": "Missing description",
    "truncated_description": "Truncated description",
    "no_track_record": "No track record",
    "no_social_media": "No social media",
    "unaffiliated_org": "Unaffiliated org",
    "eligibility_restricted": "Eligibility restricted",
    "insufficient_funding": "Insufficient funding",
    "eligibility_unclear": "Eligibility unclear",
    "unsubstantiated_full_ride": "Unverified full ride",
    "deadline_passed": "Deadline passed",
    "manual_archive": "Archived by admin",
    "re_vet_closed": "Closed / no longer open",
    "audit_hold": "Audit hold",
}

_CRAFTY_HOST_RE_PUBLIC = _CRAFTY_HOST_RE
_PARKED_TEXT_RE = re.compile(
    r"(?i)(domain\s+(?:is\s+)?for\s+sale|buy\s+this\s+domain|this\s+domain\s+(?:is\s+)?(?:parked|expired)|"
    r"parked\s+(?:free|domain|page)|account\s+suspended|site\s+not\s+published|"
    r"website\s+coming\s+soon|under\s+construction|default\s+web\s+site\s+page)"
)

_APP_FEE_SENTENCE_RE = re.compile(
    r"(?i)\b(?:application|processing|registration|entry|submission|applying)\s+fee\b"
)
_APP_FEE_WAIVER_RE = re.compile(
    r"(?i)(?:fee\s+waiver|waiver\s+of\s+(?:the\s+)?(?:application|registration)?\s*fee|"
    r"(?:application|registration)\s+fee\s+(?:is\s+)?waived|"
    r"cannot\s+pay\s+(?:the\s+)?(?:application\s+)?fee.{0,100}(?:grant|financial\s+aid|waiver|scholarship|support)|"
    r"(?:waive|waived|waiver).{0,40}(?:application|registration)\s+fee)"
)
_AFTER_ACCEPTANCE_FEE_RE = re.compile(
    r"(?i)(?:after|upon|once|following)\s+(?:acceptance|selection|admission|being\s+(?:accepted|selected))|"
    r"(?:accepted|selected)\s+(?:participants|fellows|students|applicants)\s+(?:must|are\s+required\s+to|will)\s+pay|"
    r"(?:delegates|participants|fellows|scholars|recipients|selected\s+(?:delegates|participants))\b"
    r".{0,90}\b(?:registration|participation|program(?:me)?|event|conference)\s+fee|"
    r"(?:registration|participation|program(?:me)?|event|conference)\s+fee\b"
    r".{0,60}\b(?:for\s+)?(?:selected|accepted|admitted|fully\s+funded)\s+"
    r"(?:delegates|participants|fellows|scholars|students|recipients)\b"
)
_FEE_REQUIREMENT_RE = re.compile(
    r"(?i)(?:\b(?:pay|paid|paying|payable|charge[ds]?|require[ds]?|mandatory|must|non[- ]?refundable|"
    r"entry\s+fee|application\s+fee\s+(?:of|is|:)|fee\s+(?:of|is|:)|proof\s+of|transfer|submitted)\b|"
    r"[£$€₦¥]|\b(?:usd|eur|gbp|ngn|myr|jpy|cny|idr|aud|cad)\b)"
)
_POST_SELECTION_FEE_RE = re.compile(
    r"(?i)(?:if\s+selected|shortlisted|after\s+selection|once\s+accepted|upon\s+acceptance|"
    r"qualification\s+round\s+is\s+free|subsequent\s+rounds?\b.{0,50}\bfees?|financial\s+aid\s+available)"
)
_BENIGN_FEE_CONTEXT_RE = re.compile(
    r"(?i)(tuition\s+fee|tuition|scholarship\s+fee|stipend|accommodation|airfare|flight|travel\s+fee|"
    r"visa(?:\s+application)?\s+fee|sevis\s+fee|immigration\s+fee|passport\s+fee|"
    r"health\s+insurance|medical\s+fee|refundable\s+deposit|optional\s+donation|donation|"
    r"optional\s+fee|membership\s+fee|subscription|cancellation\s+fee|late\s+fee)"
)
_PAY_TO_ACCESS_PATTERNS = (
    re.compile(
        r"(?i)(?:pay|send|transfer|wire|deposit)\s+(?:a\s+|the\s+)?(?:fee|money|amount|payment|deposit)?\s*"
        r"(?:to|before|for)\s+(?:access|accessing|view|viewing|download|downloading|receive|receiving|"
        r"get|getting|unlock|unlocking|see|seeing|apply|applying|submit|submitting|register)\b"
    ),
    re.compile(
        r"(?i)(?:pay|send|transfer|wire)\s+(?:a\s+)?(?:fee|money|amount|deposit)\s+"
        r"(?:to|via|through|using)\s+(?:a\s+)?(?:whatsapp|western\s+union|moneygram|mobile\s+money|"
        r"bitcoin|crypto|usdt|gift\s+card|personal\s+account|individual)"
    ),
    re.compile(
        r"(?i)(?:whatsapp|western\s+union|moneygram|mobile\s+money|bitcoin|crypto|usdt|gift\s+card)"
        r".{0,45}\b(?:application|registration|processing|fee|payment)\b"
    ),
    re.compile(
        r"(?i)(?:buy|purchase)\s+(?:the\s+|a\s+|your\s+)?(?:application|registration)\s+form\b|"
        r"only\s+(?:paid|registered\s+paid|fee[- ]paying)\s+(?:members|applicants|users)\s+(?:can|may)\s+"
        r"(?:access|view|apply|see)\b|pay\s+(?:now|first)\s+(?:to|before)\s+(?:apply|access|view|see|get)\b"
    ),
    re.compile(
        r"(?i)(?:provide|send|pay)\s+(?:a\s+)?(?:non[- ]?refundable\s+)?(?:deposit|fee)\s+"
        r"(?:before|to)\s+(?:receiving|getting|accessing|viewing|apply|applying)\s+(?:the\s+)?"
        r"(?:application|form|link|details)\b"
    ),
)

_CANCEL_WORDS_RE = re.compile(r"(?i)\b(cancel(?:l)?ed|postponed|suspended)\b")
_NO_LONGER_RE = re.compile(r"(?i)\bno\s+longer\s+accepting\s+(?:applications|entries|nominations|submissions)\b")
_NEG_PAYMENT_RE = re.compile(
    r"(?i)(\bno\s+(?:one\s+)?(?:application|registration|processing|entry|submission)?\s*fee\b|"
    r"\bno\s+fee\b|\bzero\s+(?:application|registration|processing|entry|submission)?\s*fee\b|"
    r"\bfree\s+to\s+apply\b|\bapplying\s+is\s+free\b|"
    r"\bfree\s+application\b|\bwithout\s+(?:paying|any\s+fee|a\s+fee)\b|"
    r"\bdo\s+not\s+pay\b|\bdon'?t\s+pay\b|\bnever\s+pay\b|\bnot\s+required\s+to\s+pay\b|"
    r"\bdoes\s+not\s+(?:require|charge)\b|\bdoesn'?t\s+(?:require|charge)\b|"
    r"\bnobody\s+(?:may|can)\s+charge\b|\bno\s+one\s+(?:may|can)\s+charge\b|"
    r"\bfee\s+(?:is\s+)?(?:none|waived|not\s+required|free)\b|"
    r"\b(?:registration|entry|application)\b.{0,30}\b(?:is\s+)?free\b|"
    r"\bfree\s+(?:registration|entry)\b|\bfree\s+of\s+charge\b|"
    r"\bwhen\s+a\s+provider\s+lists\s+an\s+application\s+fee\b)"
)
_PROGRAM_TERM_RE = re.compile(
    r"(?i)\b(?:event|programme?|program|competition|scholarship|fellowship|grant|award|summit|"
    r"conference|workshop|exchange|internship|cohort|edition|cycle|call|opportunity|selection|"
    r"season|tournament|challenge|hackathon|festival|forum|camp|course|training)\b"
)
_CANCEL_BENIGN_RE = re.compile(
    r"(?i)(cancellation\s+(?:policy|fee|charge|terms|window|period)|cancel\s+anytime|"
    r"cancel\s+your\s+(?:subscription|membership|registration|booking|reservation|order)|"
    r"non[- ]?cancell?able|right\s+to\s+cancel|free\s+cancellation|"
    r"(?:flight|hotel|travel|visa|ticket|booking|reservation|appointment)\s+cancel(?:l)?ation|"
    r"cancel(?:l)?ation\s+(?:of|by)\s+(?:flight|hotel|travel|visa|ticket|booking|reservation)|"
    r"not\s+(?:have\s+been\s+|be\s+)?cancel(?:l)?ed|"
    r"will\s+not\s+be\s+(?:cancel(?:l)?ed|postponed|suspended)|"
    r"if\s+(?:the\s+)?(?:event|programme?|program|competition|cycle)\s+is\s+cancel(?:l)?ed|"
    r"in\s+case\s+of\s+(?:cancel(?:l)?ation|postponement)|unless\s+(?:cancel(?:l)?ed|postponed)|"
    r"\bmay\s+(?:need\s+to\s+be|be)\s+(?:postponed|cancel(?:l)?ed|suspended)\b|\bdepending\s+on\b|"
    r"\b(?:refus\w*|declin\w*|forfeit\w*|drop(?:ping)?|withdraw\w*|violat\w*|fail\w*|"
    r"ineligib\w*|not\s+meet)\b.{0,120}\b(?:cancel(?:l)?ed|suspended|revoked)\b|"
    r"\b(?:if|otherwise|failure\s+to|fail(?:ed|s|ing)?|may\s+result|non[- ]?funded|"
    r"withdraw(?:n)?\s+if|conditional|incomplete|not\s+meet|violat\w*)\b)"
)
_CANCEL_PROGRAM_PATTERNS = (
    re.compile(
        r"(?i)\b(?:event|programme?|program|competition|scholarship|fellowship|grant|award|summit|"
        r"conference|workshop|exchange|internship|cohort|edition|cycle|call|opportunity|selection|"
        r"season|tournament|challenge|hackathon|festival|forum|camp|course|training)\b"
        r".{0,70}\b(?:has\s+been|have\s+been|was|were|is|are|been)?\s*"
        r"(?:cancel(?:l)?ed|postponed|suspended)\b"
    ),
    re.compile(
        r"(?i)\b(?:cancel(?:l)?ed|postponed|suspended)\b"
        r".{0,50}\b(?:event|programme?|program|competition|scholarship|fellowship|grant|award|summit|"
        r"conference|workshop|exchange|internship|cohort|edition|cycle|call|opportunity|selection|"
        r"season|tournament|challenge|hackathon|festival|forum|camp|course|training)\b"
    ),
    re.compile(
        r"(?i)\b(?:applications?|entries|nominations|registration|submissions)\b"
        r".{0,30}\b(?:are|is|were|was|have\s+been|has\s+been)?\s*"
        r"(?:closed\s+(?:permanently|indefinitely)|suspend(?:ed)?|cancel(?:l)?ed|postponed)\b"
    ),
)

_ESTABLISHED_ORG_RE = re.compile(
    r"(?i)\b(?:university|universit[ée]|universidad|universität|college|polytechnic|"
    r"institute\s+of\s+technology|school\s+of|faculty\s+of|academy\s+of|"
    r"ministry|government|department\s+of\s+state|embassy|consulate|municipality|city\s+of|"
    r"united\s+nations|unesco|unicef|undp|unhcr|world\s+bank|african\s+union|"
    r"european\s+union|european\s+commission|oecd|nato|fao|unfpa|world\s+food\s+programme|"
    r"international\s+organization\s+for\s+migration|islamic\s+development\s+bank|"
    r"african\s+development\s+bank|asian\s+development\s+bank|commonwealth|"
    r"la\s+francophonie|asean)\b"
)
_KNOWN_FOUNDATIONS_RE = re.compile(
    r"(?i)\b(?:mastercard\s+foundation|gates\s+foundation|bill\s*(?:&|and)\s*melinda\s+gates|"
    r"ford\s+foundation|rockefeller|open\s+society|wellcome|mellon|leverhulme|volkswagenstiftung|"
    r"humboldt|daad|chevening|fulbright|erasmus|rotary|soros|camargo|knight|"
    r"schmidt\s+futures|rhodes\s+trust|clarendon|commonwealth\s+scholarship|"
    r"mo\s+ibrahim|dangote|mozilla|linux\s+foundation|apache\s+foundation|"
    r"world\s+monuments\s+fund|ford|macarthur|temasek|azim\s+premji|"
    r"mastercard|undp|unicef|unesco|world\s+bank|african\s+development\s+bank)\b"
)
_ESTABLISHED_DOMAIN_RE = re.compile(
    r"(?i)(?:\.(?:edu|gov|mil|int|ac)(?:\.[a-z]{2})?$|\.gov\.[a-z]{2}$|"
    r"(?:^|\.)(?:europa\.eu|un\.org|unesco\.org|unicef\.org|worldbank\.org|"
    r"undp\.org|who\.int|au\.int|afdb\.org|isdb\.org|commonwealth\.org)$)"
)
_TRACK_RECORD_RE = re.compile(
    r"(?i)(?:\bsince\s+(?:18|19|20)\d{2}\b|\b(?:founded|established|operating|running|active)\s+"
    r"(?:in|since)\s+(?:18|19|20)\d{2}\b|\bfor\s+(?:over\s+)?\d{1,3}\+?\s+years\b|"
    r"\b(?:previous|past)\s+(?:edition|editions|cohort|cohorts|winner|winners|recipient|recipients|"
    r"fellow|fellows|grantee|grantees|alumni)\b|\b(?:alumni|grantees|past\s+winners)\b|"
    r"\b\d{1,3}(?:st|nd|rd|th)\s+(?:edition|annual|cohort|cycle|round)\b|"
    r"\bannual\s+(?:programme|program|competition|summit|conference|award|grant|scholarship|fellowship)\b|"
    r"\bedition\s+(?:#|no\.?\s*)?\d{1,3}\b|\b(?:19\d{2}|20(?:0\d|1\d|2[0-5]))\b"
    r".{0,60}\b(?:edition|cohort|winners?|fellows?|recipients?)\b|"
    r"\b(?:registered\s+charity|501\s*\(c\)\s*\(3\)|non[- ]?profit|not[- ]?for[- ]?profit)\b|"
    r"\b(?:trust\s+reg(?:istration|istered)|company\s+(?:number|no\.?|registration))\b)"
)
_NEWNESS_RE = re.compile(
    r"(?i)(\b(?:first|1st)\s+(?:ever\s+)?(?:edition|cohort|annual|year|cycle|competition|summit|"
    r"conference|programme|program|award|grant|prize)\b|\binaugural\s+(?:edition|cohort|programme|program|"
    r"competition|summit|conference|award|grant|prize)\b|\bpilot\s+(?:edition|cohort|programme|program|cycle|year)\b|"
    r"\bnewly\s+(?:launched|established|created|founded|introduced)\b|\b(?:just\s+)?launched\s+(?:in\s+)?20(?:2[5-9])\b|"
    r"\bno\s+(?:prior|previous)\s+(?:edition|cohort|track\s+record|experience|history)\b|"
    r"\bbrand[- ]new\s+(?:initiative|programme|program|competition|award|grant|fund|organization)\b)"
)
_INSTITUTIONAL_TOKEN_RE = re.compile(
    r"(?i)\b(?:university|college|school|institute|foundation|trust|charity|non[- ]?profit|"
    r"ngo|association|society|council|federation|union|alliance|network|consortium|"
    r"ministry|government|agency|authority|commission|department|office|bureau|"
    r"company|corporation|corp|incorporated|inc\b|ltd\b|limited|llc|plc|gmbh|group|"
    r"bank|fund|academy|center|centre|organization|organisation|institution|"
    r"embassy|consulate|municipality|district|county|province|state|republic|"
    r"college|polytechnic|hospital|museum|library|press|media|lab|labs|studio|studios)\b"
)
_AFFILIATION_TEXT_RE = re.compile(
    r"(?i)(?:registered\s+(?:charity|non[- ]?profit|company|organization|organisation)|"
    r"501\s*\(c\)\s*\(3\)|non[- ]?profit|not[- ]?for[- ]?profit|charity\s+(?:number|no\.?|registration)|"
    r"company\s+(?:number|no\.?|registration)|in\s+partnership\s+with|member\s+of|"
    r"accredited\s+by|affiliated\s+with|founded\s+in\s+(?:18|19|20)\d{2}|"
    r"established\s+in\s+(?:18|19|20)\d{2}|part\s+of\s+(?:the\s+)?[A-Z][\w&.-]+|"
    r"a\s+(?:programme|program|initiative|project)\s+(?:of|by|from)\s+)"
)
_FREE_MAIL_RE = re.compile(r"(?i)@(?:gmail|yahoo|ymail|hotmail|outlook|live|icloud|protonmail|aol)\.com$")


def _publication_sentences(text: object) -> list[str]:
    raw = _norm_text(text)
    raw = re.sub(r"\s+", " ", raw)
    if not raw:
        return []
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", raw) if p.strip()]


def _host_of_url(url: object) -> str:
    return _host_of(str(url or ""))


def is_suspicious_url(url: object) -> bool:
    """True for shorteners, free-hosted template sites, raw IPs and scam TLDs."""
    host = _host_of_url(url)
    if not host:
        return False
    try:
        return bool(_CRAFTY_HOST_RE_PUBLIC.search(host))
    except Exception:  # noqa: BLE001
        return False


def detect_upfront_payment(opp: dict | None, *texts: object) -> tuple[bool, str]:
    """Detect genuine pay-to-apply traps, not tuition/refundable/optional fees."""
    opp = opp if isinstance(opp, dict) else {}
    combined = "\n".join(
        [str(t or "") for t in texts]
        + [str(opp.get(k) or "") for k in ("title", "summary", "instructions", "award", "notes")]
    )
    if not combined.strip():
        return False, ""
    low_all = _norm_text(combined)
    if _APP_FEE_WAIVER_RE.search(low_all):
        # Explicit waiver/financial-aid route for the fee: not an unavoidable trap.
        fee_waived = True
    else:
        fee_waived = False

    for pat in _PAY_TO_ACCESS_PATTERNS:
        m = pat.search(low_all)
        if not m:
            continue
        sent = _publication_sentences(low_all)
        context = next((s for s in sent if m.group(0)[:40].lower() in s.lower()), m.group(0))
        if _CANCEL_BENIGN_RE.search(context) and not _MONEY_BEFORE_ACCESS_RE.search(context):
            continue
        return True, f"payment required before applying/accessing application: \"{context[:150]}\""

    for sentence in _publication_sentences(low_all):
        s_low = sentence.lower()
        if _CANCEL_BENIGN_RE.search(s_low) and "fee" not in s_low:
            continue
        if _AFTER_ACCEPTANCE_FEE_RE.search(s_low) or _POST_SELECTION_FEE_RE.search(s_low):
            continue
        if _NEG_PAYMENT_RE.search(s_low):
            continue
        if not _APP_FEE_SENTENCE_RE.search(s_low):
            continue
        if not _FEE_REQUIREMENT_RE.search(s_low):
            continue
        if _BENIGN_FEE_CONTEXT_RE.search(s_low) and not re.search(
            r"(?i)\b(?:apply|applying|application\s+form|to\s+submit|submit\s+(?:an?\s+)?application)\b", s_low
        ):
            continue
        if fee_waived:
            continue
        if re.search(r"(?i)\b(?:refundable|optional|donation|voluntary)\b", s_low):
            continue
        # Standard application/admission fees at accredited universities,
        # governments and known foundations are not pay-to-apply traps.
        if is_established_institution(opp, sentence, [str(opp.get("application_link") or "")]):
            continue
        return True, f"mandatory application/processing fee: \"{sentence[:150]}\""
    return False, ""


def detect_cancellation(text: object, source_url: str = "") -> list[dict]:
    """Return explicit cancellation/postponement snippets with source URL."""
    hits: list[dict] = []
    seen: set[str] = set()
    current_year = datetime.datetime.now(datetime.timezone.utc).year
    for sentence in _publication_sentences(text):
        if len(sentence) < 8:
            continue
        if _CANCEL_BENIGN_RE.search(sentence):
            continue
        # Old newsroom items ("2020 8th Forum postponed until 2021") do not
        # describe the current opportunity cycle.
        years = [int(y) for y in re.findall(r"\b(20\d{2})\b", sentence)]
        if years and max(years) < current_year:
            continue
        matched = None
        m = _NO_LONGER_RE.search(sentence)
        if m:
            matched = m.group(0)
        elif _CANCEL_WORDS_RE.search(sentence):
            if any(p.search(sentence) for p in _CANCEL_PROGRAM_PATTERNS):
                matched = _CANCEL_WORDS_RE.search(sentence).group(0)  # type: ignore[union-attr]
            elif re.fullmatch(r"\s*(?:cancell?ed|postponed|suspended|discontinued)\s*[.!]*\s*", sentence, re.I):
                matched = sentence.strip(" .!")
        if not matched:
            continue
        key = sentence[:180].lower()
        if key in seen:
            continue
        seen.add(key)
        snippet = sentence[:260]
        hits.append({
            "keyword": matched.lower(),
            "snippet": snippet,
            "source_url": source_url,
            "source": "page",
        })
        if len(hits) >= 5:
            break
    return hits


def is_established_institution(opp: dict | None, text: object = "", urls: list[str] | None = None) -> bool:
    """True for universities, governments, UN/EU bodies and known foundations."""
    opp = opp if isinstance(opp, dict) else {}
    org = str(opp.get("organizer") or "")
    hay = " ".join([org, str(text or ""), str(opp.get("title") or ""), str(opp.get("source_name") or "")])
    if _KNOWN_FOUNDATIONS_RE.search(hay):
        return True
    if _ESTABLISHED_ORG_RE.search(org):
        return True
    # Only treat the page text as institutional evidence when the organisation
    # field itself looks institutional or the page establishes a university/
    # ministry/UN body; a bare "national" in body copy is not enough.
    if _ESTABLISHED_ORG_RE.search(str(opp.get("title") or "")):
        return True
    for url in [*(urls or []), opp.get("application_link"), opp.get("source_url")]:
        host = _host_of_url(url)
        if host and _ESTABLISHED_DOMAIN_RE.search(host):
            return True
    if re.search(
        r"(?i)\b(?:university|college|ministry\s+of|government\s+of|embassy\s+of|"
        r"united\s+nations|european\s+commission|world\s+bank|african\s+development\s+bank)\b",
        hay,
    ) and re.search(
        r"(?i)\b(?:founded|established|charity|non[- ]?profit|public\s+institution|"
        r"registered|accredited|official\s+portal|government\s+agency)\b",
        hay,
    ):
        return True
    return False


def detect_track_record(
    opp: dict | None,
    text: object = "",
    *,
    site_text: object = "",
    urls: list[str] | None = None,
) -> tuple[bool, str]:
    """Return (no_track_record, explanation). Established institutions never trigger."""
    hay = " ".join([
        str(opp.get("title") or "") if isinstance(opp, dict) else "",
        str(opp.get("organizer") or "") if isinstance(opp, dict) else "",
        str(text or ""),
        str(site_text or ""),
    ])
    if is_established_institution(opp, hay, urls):
        return False, ""
    if _TRACK_RECORD_RE.search(hay):
        return False, ""
    if _NEWNESS_RE.search(hay):
        m = _NEWNESS_RE.search(hay)
        return True, f"looks brand-new with no prior edition/history: \"{m.group(0)[:120]}\""
    return False, ""


def detect_unaffiliated_org(
    opp: dict | None,
    text: object = "",
    *,
    site_text: object = "",
    social_check: dict | None = None,
    urls: list[str] | None = None,
) -> tuple[bool, str]:
    """True when no university/nonprofit/foundation/company/institution signal exists."""
    opp = opp if isinstance(opp, dict) else {}
    org = str(opp.get("organizer") or "").strip()
    hay = " ".join([
        str(opp.get("title") or ""),
        org,
        str(text or ""),
        str(site_text or ""),
    ])
    urls_all = [*(urls or []), opp.get("application_link"), opp.get("source_url")]
    if is_established_institution(opp, hay, urls_all):
        return False, ""
    if org and _INSTITUTIONAL_TOKEN_RE.search(org):
        return False, ""
    if _AFFILIATION_TEXT_RE.search(hay):
        return False, ""
    site_text_low = str(site_text or "").lower()
    if site_text_low and _INSTITUTIONAL_TOKEN_RE.search(site_text_low):
        return False, ""
    for url in urls_all:
        host = _host_of_url(url)
        if not host:
            continue
        if _ESTABLISHED_DOMAIN_RE.search(host):
            return False, ""
        # A custom organisation domain with matching organiser tokens is an
        # institutional web presence (not an unaffiliated personal page).
        if org:
            toks = _organizer_tokens(org)
            host_label = host.removeprefix("www.").split(".")[0]
            if toks and any(tok in host_label or host_label in tok for tok in toks):
                return False, ""
    # Nonprofit/company suffix in the organiser field is handled above; check
    # free-mail-only contact with no org name as the clearest unaffiliated case.
    email = str(opp.get("contact_email") or "")
    if not org:
        return True, "no organiser or institutional affiliation stated"
    if email and _FREE_MAIL_RE.search(email) and not _INSTITUTIONAL_TOKEN_RE.search(org):
        return True, "only a free-mail contact with no institutional affiliation"
    return True, "no clear university, nonprofit, foundation, company or institutional affiliation"


def assess_publication_flags(
    opp: dict | None,
    page_text: object = "",
    *,
    links: list[str] | None = None,
    source: str = "",
    listing_url: str = "",
    source_url: str = "",
    site_check: dict | None = None,
    homepage_text: object = "",
    contact_text: object = "",
    combined_text: object = "",
    social_check: dict | None = None,
    cancellation_hits: list[dict] | None = None,
    llm_signals: object = None,
    flags: dict | None = None,
    today: str | None = None,
) -> dict:
    """Evaluate the two-tier auto-publish rule.

    Returns ``{hard_flags, soft_flags, draft_reasons, policy_flags, explanations,
    explanation, status, publish, expired, cancellation, website, social}``.
    """
    opp = opp if isinstance(opp, dict) else {}
    if isinstance(flags, dict) and ("hard_flags" in flags or "soft_flags" in flags):
        return flags
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    site_check = site_check if isinstance(site_check, dict) else {}
    social_check = social_check if isinstance(social_check, dict) else (site_check.get("social") or {})
    if not isinstance(social_check, dict):
        social_check = {}

    all_text = " ".join(
        str(x or "") for x in (
            page_text, combined_text, homepage_text, contact_text,
            opp.get("title"), opp.get("organizer"), opp.get("summary"),
            opp.get("instructions"), opp.get("award"),
        )
    )
    urls = list(dict.fromkeys(
        [str(u) for u in (links or []) if u]
        + [str(u) for u in (listing_url, source_url, opp.get("application_link"), opp.get("source_url")) if u]
    ))
    site_text = " ".join(str(x or "") for x in (homepage_text, contact_text))

    hard: list[str] = []
    soft: list[str] = []
    policy: list[str] = []
    explanations: dict[str, str] = {}

    # --- deadline / expiration -------------------------------------------------
    dd = str(opp.get("deadline_date") or "").strip()
    expired = bool(re.match(r"^\d{4}-\d{2}-\d{2}$", dd) and dd < today)
    if expired:
        explanations["deadline_passed"] = f"deadline {dd} has passed"

    # --- hard: real provider / complete description / valid deadline -----------
    try:
        import enrichment as _enrich
        provider_ok = bool(_enrich.sanitize_provider_name(opp.get("organizer")))
        description_truncated = _enrich.is_truncated_description(opp)
        has_description = bool(
            str(opp.get("summary") or "").strip() or str(opp.get("about") or "").strip()
        )
    except Exception:  # noqa: BLE001
        provider_ok = bool(str(opp.get("organizer") or "").strip())
        description_truncated = False
        has_description = bool(str(opp.get("summary") or "").strip())
    if not provider_ok:
        hard.append("missing_provider")
        explanations["missing_provider"] = (
            "no verified real hosting organization/provider name could be extracted from the official page"
        )
    dstatus = str(opp.get("deadline_status") or "").strip().lower()
    dd = str(opp.get("deadline_date") or "").strip()
    ev0 = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    rolling_verified = (
        dstatus == "rolling"
        and isinstance(ev0.get("open_status"), dict)
        and bool(ev0["open_status"].get("verified"))
    )
    fixed_ok = (
        bool(re.match(r"^\d{4}-\d{2}-\d{2}$", dd))
        and dstatus in ("fixed", "")
    )
    if not fixed_ok and not rolling_verified and not expired:
        policy.append("missing_deadline")
        explanations["missing_deadline"] = (
            "no verified valid deadline (YYYY-MM-DD or verified rolling status)"
        )
    if description_truncated:
        policy.append("truncated_description")
        explanations["truncated_description"] = (
            "description/summary ends mid-sentence or is truncated; needs complete text"
        )
    elif not has_description:
        policy.append("missing_description")
        explanations["missing_description"] = "no summary or description stored"

    # --- hard: upfront payment / pay-to-apply trap ----------------------------
    pay, pay_why = detect_upfront_payment(opp, page_text, combined_text, homepage_text, contact_text)
    if pay:
        hard.append("upfront_payment_required")
        explanations["upfront_payment_required"] = pay_why

    # --- hard: broken / suspicious / missing official website -----------------
    link = str(opp.get("application_link") or "").strip()
    website = site_check.get("website") if isinstance(site_check.get("website"), dict) else {}
    broken = False
    broken_why = ""
    if website and website.get("hard_broken"):
        broken = True
        broken_why = str(website.get("reason") or "official website is dead or missing")
    elif not link or not link.startswith(("http://", "https://")):
        broken = True
        broken_why = "no real official application page"
    elif _is_aggregator_url(link) or is_suspicious_url(link):
        broken = True
        broken_why = "application link is an aggregator/suspicious domain"
    else:
        host = _host_of_url(link)
        # Known hub/aggregator source without an official application host.
        if "known hub" in str(opp.get("source_name") or "").lower():
            broken = True
            broken_why = "no real official page (hub/aggregator only)"
        elif _PARKED_TEXT_RE.search(all_text[:6000]):
            broken = True
            broken_why = "page text looks parked/under construction"
        elif host and is_suspicious_url(link):
            broken = True
            broken_why = "suspicious domain/shortener"
    if broken:
        hard.append("broken_or_missing_website")
        explanations["broken_or_missing_website"] = broken_why

    # --- hard: cancellation / postponement / suspension -----------------------
    cancel_hits = list(cancellation_hits or [])
    if not cancel_hits:
        cancel_hits = detect_cancellation(page_text, source_url or link)
        if not cancel_hits and combined_text:
            cancel_hits = detect_cancellation(combined_text, source_url or link)
        if not cancel_hits and homepage_text:
            cancel_hits = detect_cancellation(homepage_text, source_url or link)
        if not cancel_hits and contact_text:
            cancel_hits = detect_cancellation(contact_text, source_url or link)
    cancellation = {"detected": bool(cancel_hits), "hits": cancel_hits[:5]}
    if cancel_hits:
        hard.append("possible_cancellation")
        first = cancel_hits[0]
        cancellation.update({
            "keyword": first.get("keyword") or "",
            "snippet": first.get("snippet") or "",
            "source_url": first.get("source_url") or source_url or link,
            "flagged_canceled": True,
        })
        explanations["possible_cancellation"] = (
            f"explicit cancellation/postponement signal on "
            f"{first.get('source_url') or source_url or link}: \"{str(first.get('snippet') or '')[:140]}\""
        )

    # --- soft: no track record ------------------------------------------------
    no_track, no_track_why = detect_track_record(
        opp, page_text, site_text=site_text, urls=urls
    )
    if no_track:
        soft.append("no_track_record")
        explanations["no_track_record"] = no_track_why

    # --- soft: no social media (only when verified across official pages) -----
    social_found = social_check.get("found") if isinstance(social_check.get("found"), list) else []
    social_verified = bool(social_check.get("verified"))
    if social_verified and not social_found:
        soft.append("no_social_media")
        checked = social_check.get("checked_urls") or []
        explanations["no_social_media"] = (
            "verified no official social links on homepage/footer/contact page"
            + (f" (checked {', '.join(str(u) for u in checked[:3])})" if checked else "")
        )

    # --- soft: unaffiliated org ------------------------------------------------
    unaff, unaff_why = detect_unaffiliated_org(
        opp, page_text, site_text=site_text, social_check=social_check, urls=urls
    )
    if unaff:
        soft.append("unaffiliated_org")
        explanations["unaffiliated_org"] = unaff_why

    # --- policy gates retained from the accessibility/funding review -----------
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    screen = ev.get("eligibility_screen") if isinstance(ev.get("eligibility_screen"), dict) else None
    if screen:
        decision = str(screen.get("decision") or "")
        if decision == "excluded":
            policy.append("eligibility_restricted")
            explanations["eligibility_restricted"] = (
                "eligibility restricted: " + str(screen.get("reason") or "excluded")
            )[:220]
        elif decision == "unclear":
            policy.append("eligibility_unclear")
            explanations["eligibility_unclear"] = (
                "eligibility unclear: " + str(screen.get("reason") or "needs manual check")
            )[:220]
    fund = ev.get("funding_assessment") if isinstance(ev.get("funding_assessment"), dict) else None
    if fund and str(fund.get("decision") or "") == "excluded":
        policy.append("insufficient_funding")
        explanations["insufficient_funding"] = (
            "funding inadequate: " + str(fund.get("reason") or "excluded")
        )[:220]
    warnings: list[str] = []
    if opp.get("full_ride") and not funding_claim_ok(opp):
        # Old drafts often lack the evidence quote even when the official page
        # supports full coverage. Prefer page coverage, otherwise auto-correct
        # the flag (and value-led title) instead of holding a clean listing.
        page_supported = bool(
            str(combined_text or "").strip()
            and all(funding_coverage(combined_text).values())
        )
        if not page_supported:
            warnings.append("full_ride_unverified")
            explanations["full_ride_unverified"] = (
                "full_ride claim was not substantiated; flag corrected to false on publish"
            )

    # --- decision --------------------------------------------------------------
    soft_hold = len(soft) >= SOFT_FLAG_THRESHOLD
    if expired:
        status = "expired"
    elif hard or soft_hold or policy:
        status = "draft"
    else:
        status = "live"

    draft_reasons: list[str] = []
    if expired:
        draft_reasons.append("deadline_passed")
    draft_reasons.extend(hard)
    if soft_hold:
        draft_reasons.extend(soft)
    draft_reasons.extend(policy)

    explanation = ""
    if status != "live":
        if canceled := explanations.get("possible_cancellation"):
            explanation = f"Possible cancellation: {canceled}"
        elif hard:
            explanation = "; ".join(explanations.get(f, f) for f in hard)[:320]
        elif policy:
            explanation = "; ".join(explanations.get(f, f) for f in policy)[:320]
        elif expired:
            explanation = explanations.get("deadline_passed") or "deadline has passed"
        elif soft_hold:
            explanation = (
                "3+ soft flags together: "
                + ", ".join(f.replace("_", " ") for f in soft)
                + " (" + "; ".join(explanations.get(f, "") for f in soft)[:240] + ")"
            )

    return {
        "hard_flags": hard,
        "soft_flags": soft,
        "policy_flags": policy,
        "warnings": warnings,
        "draft_reasons": draft_reasons,
        "soft_flag_count": len(soft),
        "soft_hold": soft_hold,
        "explanations": explanations,
        "explanation": explanation[:500],
        "status": status,
        "publish": status == "live",
        "expired": expired,
        "cancellation": cancellation,
        "website": website or {"checked": False, "hard_broken": broken, "reason": broken_why},
        "social": social_check,
        "today": today,
    }


def build_review_metadata(
    result: dict,
    *,
    status: str | None = None,
    reason_override: str | None = None,
    manual_override: bool = False,
    previous: dict | None = None,
) -> dict:
    """Shape persisted in ``evidence.review`` for Admin badges and audits."""
    prev = previous if isinstance(previous, dict) else {}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    final_status = status or str(result.get("status") or ("live" if result.get("publish") else "draft"))
    cancellation = result.get("cancellation") if isinstance(result.get("cancellation"), dict) else {}
    review = {
        "status": final_status,
        "hard_flags": list(result.get("hard_flags") or []),
        "soft_flags": list(result.get("soft_flags") or []),
        "policy_flags": list(result.get("policy_flags") or []),
        "warnings": list(result.get("warnings") or []),
        "draft_reasons": list(result.get("draft_reasons") or []) if final_status != "live" else [],
        "explanations": dict(result.get("explanations") or {}),
        "explanation": (reason_override if reason_override is not None else str(result.get("explanation") or ""))[:500],
        "flagged_canceled": bool(cancellation.get("detected")) and final_status != "live",
        "cancellation": cancellation or {"detected": False, "hits": []},
        "website": result.get("website") or {},
        "social": result.get("social") or {},
        "checked_at": now,
        "manual_override": bool(manual_override or prev.get("manual_override")),
    }
    if prev.get("manual_override") and not manual_override:
        review["manual_override"] = True
    return review


def expired_review_metadata(row: dict | None, today: str | None = None) -> dict:
    """Review payload for a row whose deadline has passed (expired/archived)."""
    row = row if isinstance(row, dict) else {}
    dd = str(row.get("deadline_date") or "").strip()
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
    prev = ev.get("review") if isinstance(ev.get("review"), dict) else {}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    return {
        **prev,
        "status": "expired",
        "hard_flags": [],
        "soft_flags": list(prev.get("soft_flags") or []),
        "policy_flags": [],
        "warnings": [],
        "draft_reasons": ["deadline_passed"],
        "explanations": {"deadline_passed": f"deadline {dd or 'date'} has passed"},
        "explanation": f"Deadline {dd or ''} has passed (expired {today})".strip(),
        "flagged_canceled": False,
        "cancellation": prev.get("cancellation") or {"detected": False, "hits": []},
        "checked_at": now,
        "manual_override": bool(prev.get("manual_override")),
    }


def archive_review_metadata(previous: dict | None = None, reason: str = "") -> dict:
    prev = previous if isinstance(previous, dict) else {}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    return {
        **prev,
        "status": "archived",
        "hard_flags": list(prev.get("hard_flags") or []),
        "soft_flags": list(prev.get("soft_flags") or []),
        "policy_flags": list(prev.get("policy_flags") or []),
        "warnings": list(prev.get("warnings") or []),
        "draft_reasons": ["manual_archive"],
        "explanations": {**(prev.get("explanations") or {}), "manual_archive": reason or "archived by admin"},
        "explanation": reason or "Archived by admin",
        "flagged_canceled": False,
        "cancellation": prev.get("cancellation") or {"detected": False, "hits": []},
        "checked_at": now,
        "manual_override": True,
    }


def cancellation_only_review(previous: dict | None, hit: dict, source_url: str = "") -> dict:
    """Build a draft review payload for a live row flagged by cancellation check."""
    result = {
        "hard_flags": ["possible_cancellation"],
        "soft_flags": [],
        "policy_flags": [],
        "draft_reasons": ["possible_cancellation"],
        "explanations": {
            "possible_cancellation": (
                f"explicit cancellation/postponement signal on {hit.get('source_url') or source_url}: "
                f"\"{str(hit.get('snippet') or '')[:140]}\""
            )
        },
        "explanation": (
            f"Possible cancellation: explicit signal on {hit.get('source_url') or source_url}: "
            f"\"{str(hit.get('snippet') or '')[:140]}\""
        ),
        "status": "draft",
        "publish": False,
        "cancellation": {
            "detected": True,
            "keyword": hit.get("keyword") or "",
            "snippet": hit.get("snippet") or "",
            "source_url": hit.get("source_url") or source_url,
            "flagged_canceled": True,
            "hits": [hit],
        },
    }
    review = build_review_metadata(result, status="draft", previous=previous)
    review["flagged_canceled"] = True
    return review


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
              "WRONG_LEVEL", "AUDIT", "INELIGIBLE_RESTRICTED", "INSUFFICIENT_FUNDING"):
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
    m = re.match(r"^(.*?)(?:\s*(million|billion|thousand|k))?$", raw, re.I)
    core = (m.group(1) if m else raw).strip()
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
