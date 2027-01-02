#!/usr/bin/env python3
"""
Eureka 3-in-1 Opportunity Scraper
=================================

Discovers, vets, and inserts opportunities (and their linked info sessions) into
the Eureka Supabase backend. It reads the vetting rules strictly from
`.opencode/skills/scholarship-vetter/SKILL.md` and enforces the exact
`opportunities` + `info_sessions` table schemas.

Three discovery sources:
  A. Web search (queries.txt)               -> DuckDuckGo (ddgs) -> official URLs
  B. RSS feeds (feeds.txt)                  -> resolve aggregator post -> official URL
  C. Direct official pages (sources.txt)    -> monitored for updates/new info sessions

Dual-AI vetting: Gemini performs the initial extraction + 3-stage vet, then Groq
independently re-audits every Gemini approval for hidden fees / pay-to-play flags /
wrong country names. If Gemini hits 429/503, Groq takes over as primary so the
pipeline never stops. Source A discovery uses DuckDuckGo (ddgs) instead of Gemini
Search grounding, so queries.txt keeps working even when Gemini's grounding quota
is exhausted (429).

Deduplication happens BEFORE vetting (by normalized application_link and page
title) so we never waste AI calls. `sources.txt` pages that already exist are still
re-checked for newly posted info sessions.

Required environment variables:
  SUPABASE_URL               e.g. https://<project>.supabase.co
  SUPABASE_SERVICE_ROLE_KEY  service_role key (bypasses RLS so the scraper can write)
  GEMINI_API_KEY             Google AI Studio key (extraction + vetting only)
  GROQ_API_KEY               Groq key (free second-brain verifier + Gemini fallback)

Optional:
  GEMINI_MODEL               default: gemini-3.5-flash-lite
  GROQ_MODEL                 default: qwen/qwen3.8-27b (llama-3.3-70b-versatile is retired)

Usage:
  pip install -r requirements.txt
  playwright install chromium
  python main.py [--limit N] [--max-seconds S]
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import sys
import threading
import time
from collections import Counter
from html import unescape
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlsplit, urlunsplit

import feedparser
import requests
from dotenv import load_dotenv
from groq import Groq
from playwright.sync_api import sync_playwright
from supabase import create_client

from google import genai
from google.genai import types

import webfetch
import quality
import url_utils
import enrichment
import browser as js_browser

try:  # rapidfuzz gives much better title-duplicate detection when available
    from rapidfuzz import fuzz as _rf_fuzz
except Exception:  # noqa: BLE001
    _rf_fuzz = None

try:
    from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
except Exception:  # noqa: BLE001 - pydantic is a requirement, but keep import error clear
    BaseModel = None  # type: ignore

# ------------------------------------------------------------------- paths/config
SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_PATH = os.path.join(SCRAPER_DIR, "..", ".opencode", "skills", "scholarship-vetter", "SKILL.md")
QUERIES_FILE = os.path.join(SCRAPER_DIR, "queries.txt")
FEEDS_FILE = os.path.join(SCRAPER_DIR, "feeds.txt")
SOURCES_FILE = os.path.join(SCRAPER_DIR, "sources.txt")
SITEMAPS_FILE = os.path.join(SCRAPER_DIR, "sitemaps.txt")

# Load env vars from the project root .env (SUPABASE_* / GEMINI_*), then allow a
# scraper-local .env to override. Also fall back to a .env in the current dir.
load_dotenv(os.path.join(SCRAPER_DIR, "..", ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
TINYFISH_API_KEY = os.getenv("TINYFISH_API_KEY", "")
CONTEXT_API_KEY = os.getenv("CONTEXT_API_KEY", "")

MAX_TEXT_CHARS = 3000        # legacy single-page Groq cap (batch path uses GROQ_ITEM_CHARS)
MAX_TEXT_CHARS_GEMINI = 9000 # legacy single-page cap (batch path uses VET_BATCH_ITEM_CHARS)
LOCAL_FETCH_ENABLED = os.getenv("LOCAL_FETCH", "1") != "0"  # free direct fetch first
# Scaled defaults used by pipeline.py (kept here too for compatibility/scripts).
MAX_QUERY_URLS = int(os.getenv("MAX_QUERY_URLS", "20"))       # search results per query
MAX_FEED_ENTRIES = int(os.getenv("MAX_FEED_ENTRIES", "100")) # newest entries per RSS feed
MAX_SOURCES_PER_RUN = int(os.getenv("MAX_SOURCES_PER_RUN", "80"))
MAX_SITEMAPS_PER_RUN = int(os.getenv("MAX_SITEMAPS_PER_RUN", "20"))
MAX_SITEMAP_URLS = int(os.getenv("MAX_SITEMAP_URLS", "200"))
MAX_RUN_SECONDS = int(os.getenv("MAX_RUN_SECONDS", "900"))
AI_FAIL_LIMIT = 6            # legacy constant; cooldown logic never halts the whole run

# Per-source share of the page budget (queries : feeds : sources = 4 : 3 : 2) so
# a large RSS backlog can't crowd out the custom queries.txt requests.
SEARCH_WEIGHT = 4
RSS_WEIGHT = 3
OFFICIAL_WEIGHT = 2
_TOTAL_WEIGHT = SEARCH_WEIGHT + RSS_WEIGHT + OFFICIAL_WEIGHT

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# The camelCase `eligibility` jsonb shape the Eureka matcher reads.
# Unknown eligibility stays EMPTY (never defaulted to Global / All Levels), so
# the app can honestly say "eligibility unclear — check the official page".
ELIGIBILITY_DEFAULTS = {
    "majors": [],
    "interests": [],
    "countries": [],
    "nationalities": [],
    "educationLevels": [],
    "gender": "any",
    "ageMin": None,
    "ageMax": None,
    "notes": [],
    # Detailed accessibility screening (camelCase keys match the frontend type).
    "institutionalRestrictions": [],
    "internationalAccepted": None,
    "experienceRequirements": [],
    "otherLimitations": [],
    "accessibility": "",
}

# Domains we never treat as the "official" application host (social, CMS/blogging
# platforms, and generic footers that show up in RSS aggregator posts).
BLOCKED_DOMAINS = (
    "facebook.com", "twitter.com", "x.com", "instagram.com", "linkedin.com",
    "youtube.com", "youtu.be", "t.me", "wa.me", "whatsapp.com", "google.com",
    "drive.google.com", "docs.google.com", "pinterest.com", "reddit.com",
    "wordpress.org", "wordpress.com", "medium.com", "blogger.com", "wix.com",
    "squarespace.com", "weebly.com", "tumblr.com", "gravatar.com",
    "cloudflare.com", "cloudflareinsights.com",
    # CDN / analytics / font hosts that show up as junk outbound links.
    "jquery.com", "googletagmanager.com", "google-analytics.com", "googleapis.com",
    "fonts.googleapis.com", "fonts.gstatic.com", "gstatic.com", "doubleclick.net",
    "gravatar.com", "wp.com", "jetpack", "addthis.com", "sharethis.com",
    # Spec/metadata hosts that leak out of malformed RSS entries.
    "gmpg.org", "w3.org", "w3c.org", "schema.org", "purl.org", "creativecommons.org",
    "feedburner.com", "feedpress.me", "feedsportal.com", "rssboard.org",
    # Social / commercial hosts that leak out of nav and footers.
    "tiktok.com", "threads.net", "discord.gg", "snapchat.com", "telegram.org",
    "googlesyndication.com", "pagead2.googlesyndication.com", "doubleclick.net",
    "emailoctopus.com", "mailchimp.com", "hubspot.com", "zoom.us", "eventbrite.com",
    # Pages that are never a scholarship/application page.
    "bbb.org", "moodle.", "studentaid.gov", "fastweb.com", "niche.com",
)

# Opportunity blog/aggregator domains. When a search result lands on one of these
# we resolve it through to the real official host instead of vetting/storing the blog.
AGGREGATOR_DOMAINS = (
    "opportunitiesforafricans.com", "opportunitydesk.org", "scholars4dev.com",
    "youthop.com", "afterschoolafrica.com", "oyaop.com",
    "globalsouthopportunities.com", "fullyscholarships.com",
    "opportunitiescorners.com", "scholarshiproar.com", "greatyop.com",
    "opportunitiesforyouth.org", "scholarshipregion.com", "studyinternational.com",
    "profellow.com", "mladiinfo.eu", "oppvault.app", "scholarshiptab.com",
    "scholarshipbob.com", "scholarshipair.com", "scholarshipset.com",
    "scholarshipunion.com", "scholarship-positions.com", "scholarshipin.com",
    "scholarshipsads.com", "opportunitiescircle.com", "wemakescholars.com",
    "opplore.com", "scholarshipclaude.com", "scholaroutlook.com",
    "edukateafrica.com", "opportunitydesk.org",
    # Directories/roundup sites surfaced by search (resolve through to the host).
    "nexeaapp.com", "scholarships.com", "applykite.com", "mindshipglobal.com",
    "kaistscholarship.com", "edu-live.com", "scholarsregion.com",
    "scholarshipspace.org", "scholarshipca.com", "scholarshipowl.com",
    "cappex.com", "fastweb.com", "niche.com", "bold.org",
    # More blogs/aggregators seen in live rows (e.g. a beVisioneers listing was
    # stored with scholarships.co.zw as its application_link).
    "scholarships.co.zw", "scholarshipscentral.com", "fofyk.com",
    "brightscholarship.com", "scholarshipinfocenter.com", "uninewsletter.com",
    "research.com", "usnews.com", "extern.com", "scholarships360.org",
    "scholarships.com", "scholarshipmonkey.com", "scholarshipbuddy.com",
    "opportunitiesforyouth.org", "youthopportunitieshub.com",
    "scholarshipportal.com", "studyportals.com", "findamasters.com",
    "findaphd.com", "mastersportal.com", "phdportal.com", "bachelorsportal.com",
    "scholarshipdb.net", "scholarshippositions.com", "scholarship-positions.com",
    "scholarshipdesk.com", "opportunityportal.com", "opportunitiesafrica.com",
    "youthop.com", "opportunityspots.com", "opportunitylist.com",
    "menterprise.africa", "opportunities-x.com", "scholarlink.net",
    "worldopportunitieshub.com", "worldopportunitieshub.org",
    "studentcompetitions.com", "scholarsbee.com", "opendoors.to",
    "scholarshipscorner.website",
)

# Canonical education levels stored in eligibility.educationLevels.
EDUCATION_LEVEL_CANON = {
    "high school": "High School", "highschool": "High School", "high-school": "High School",
    "undergraduate": "Undergraduate", "undergrad": "Undergraduate",
    "bachelor": "Undergraduate", "bachelors": "Undergraduate", "bachelor's": "Undergraduate",
    "masters": "Masters", "master": "Masters", "master's": "Masters",
    "msc": "Masters", "ma": "Masters", "postgraduate": "Masters",
    "phd": "PhD", "ph.d": "PhD", "ph.d.": "PhD", "doctorate": "PhD", "doctoral": "PhD",
    "early career": "Early Career", "early-career": "Early Career",
    "all levels": "All Levels", "all": "All Levels", "any": "All Levels",
}


# ------------------------------------------------------------------------ helpers
def log(msg: str) -> None:
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")
    print(f"[eureka-scraper {ts}] {msg}", flush=True)


def call_with_deadline(fn, seconds: float, default, label: str = "call"):
    """Run fn() with a hard wall-clock deadline.

    `requests`/SDK timeouts do NOT cover DNS resolution or a server that trickles
    bytes, either of which can block for many minutes and stall a whole run. This
    runs the call in a daemon thread and abandons it once `seconds` elapse."""
    box: dict = {}

    def _run():
        try:
            box["value"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        log(f"  [timeout] {label} exceeded {seconds:.0f}s; abandoning it")
        return default
    if "error" in box:
        raise box["error"]
    return box.get("value")


def today_utc() -> str:
    """Today's exact date in UTC as YYYY-MM-DD (used for every date gate)."""
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def read_lines(path: str) -> list[str]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]


def source_budgets(page_budget: int | None) -> tuple[int | None, int | None, int | None]:
    """Split the page budget across the three sources (4:3:2) so no one source
    crowds out the others. Returns (None, None, None) when there is no limit."""
    if not page_budget:
        return None, None, None
    search = max(1, math.ceil(page_budget * SEARCH_WEIGHT / _TOTAL_WEIGHT))
    rss = max(1, math.floor(page_budget * RSS_WEIGHT / _TOTAL_WEIGHT))
    official = max(1, math.floor(page_budget * OFFICIAL_WEIGHT / _TOTAL_WEIGHT))
    return search, rss, official


def load_skill() -> str:
    if not os.path.exists(SKILL_PATH):
        log(f"ERROR: skill file not found at {SKILL_PATH}")
        sys.exit(1)
    with open(SKILL_PATH, "r", encoding="utf-8") as f:
        return f.read()


def normalize_title(t: str) -> str:
    if not t:
        return ""
    t = quality.strip_value_prefix(t).lower()
    t = re.sub(r"[\s\|\-\u2022\u00b7]+", " ", t)  # collapse separators/whitespace
    t = re.sub(r"[^\w ]", "", t)                    # drop punctuation
    return re.sub(r"\s+", " ", t).strip()


# Query parameters that only track the visit, never identify the page.
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "utm_name", "utm_cid", "utm_reader", "utm_referrer", "utm_social", "utm_brand",
    "fbclid", "gclid", "dclid", "msclkid", "yclid", "mc_cid", "mc_eid", "igshid",
    "ref", "referrer", "referer", "source", "src", "trk", "trkCampaign", "sc_cid",
    "_ga", "_gl", "gbraid", "wbraid", "spm", "share",
}


def canonicalize_url(u: str) -> str:
    """Stable canonical form used for duplicate detection.

    Normalises the scheme/host, drops fragments and tracking parameters, sorts the
    remaining query parameters, and removes trailing slashes and index files so
    `http://www.x.org/a/?utm_source=y` and `https://x.org/a` compare equal.
    """
    if not u:
        return ""
    u = str(u).strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", u, re.I):
        u = "https://" + u.lstrip("/")
    parts = urlsplit(u)
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host.endswith(":80"):
        host = host[:-3]
    if host.endswith(":443"):
        host = host[:-4]
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    low = path.lower()
    for suffix in ("/index.html", "/index.php", "/index.htm", "/default.aspx"):
        if low.endswith(suffix):
            path = path[: -len(suffix)] + "/"
            break
    if path != "/":
        path = path.rstrip("/")
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    query.sort()
    return urlunsplit(("https", host, path, urlencode(query), ""))


def normalize_url(u: str) -> str:
    """Scheme-less canonical key for in-memory dedup sets."""
    return re.sub(r"^https?://", "", canonicalize_url(u))


def is_aggregator(url: str) -> bool:
    """True when `url` is on a known opportunity blog/aggregator domain."""
    return url_utils.is_aggregator(url)


# Path fragments that mark navigation, boilerplate, or asset pages — never an
# individual scholarship/application page.
_NAV_PATH_RE = re.compile(
    r"(?i)(/calendar|/societies|/places|/support|/representation|/shop|/library|"
    r"/wiki|/health|/news|/blog|/events?|/about|/contact|/faq|/login|/signin|"
    r"/signup|/register|/privacy|/terms|/cookies|/search|/sitemap|/careers?|"
    r"/staff|/alumni|/giving|/press|/media|/podcast|/video|/gallery|/directory)"
)
_ASSET_EXT_RE = re.compile(r"(?i)\.(css|js|mjs|ico|png|jpe?g|gif|svg|webp|woff2?|ttf|zip|exe|docx?|xlsx?|pptx?)$")
# A programme/application page almost always says what it is in the path.
_PROGRAM_HINT_RE = re.compile(
    r"(?i)(scholarship|scholar|fellow|stipend|studentship|bursar|grant|award|"
    r"internship|apply|application|opportunit|fund|programme|program|course|"
    r"degree|study|admission|tuition|aid|conference|competition|workshop|volunteer)"
)
# Funding-specific hint: used to rank same-site links on an official hub page so we
# pick scholarship pages over generic "degree programmes" navigation.
_FUNDING_HINT_RE = re.compile(
    r"(?i)(scholarship|scholar|fellow|stipend|studentship|bursar|grant|award|"
    r"financial-?aid|fund|apply|application|opportunit)"
)


def is_program_url(url: str, anchor_text: str = "") -> bool:
    """True when a URL plausibly points at a single programme/application page.

    `/news/`, `/blog/`, `/events/` and `/careers/` pages are kept when the path,
    query or link anchor carries a funding/opportunity hint. Delegates to the
    shared url_utils implementation used by the adapters.
    """
    return url_utils.is_program_url(url, anchor_text)


def rotate_sources(items: list[str], n: int) -> list[str]:
    """Return a deterministic n-item window of `items`, advancing every 12-hour
    slot so the whole list is covered across consecutive runs."""
    if not items or n <= 0:
        return []
    if len(items) <= n:
        return list(items)
    now = datetime.datetime.now(datetime.timezone.utc)
    slot = now.timetuple().tm_yday * 2 + (1 if now.hour >= 12 else 0)
    start = (slot * n) % len(items)
    return [items[(start + i) % len(items)] for i in range(n)]


def rotate_order(items: list[str], step: int) -> list[str]:
    """Rotate a list's starting offset each 12-hour slot so that, when the budget
    only reaches the first few entries, different ones lead across runs."""
    if not items or step <= 0:
        return list(items)
    now = datetime.datetime.now(datetime.timezone.utc)
    slot = now.timetuple().tm_yday * 2 + (1 if now.hour >= 12 else 0)
    start = (slot * step) % len(items)
    return items[start:] + items[:start]


def extract_json(text: str):
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def extract_json_array(text: str):
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, list) else None
    except json.JSONDecodeError:
        return None


# ------------------------------------------------------------------- Gemini client
# Decoupled, per-model-cooldown, batch-capable AI layer lives in ai_vetter.py.
# The public names below are re-exported so recheck.py and older scripts that do
# `main.Vetter(...)` / `main.COMPACT_SKILL` keep working unchanged.
from ai_vetter import (  # noqa: E402
    COMPACT_SKILL,
    FALLBACK_MODELS,
    GROQ_FALLBACK_MODELS,
    RETRYABLE_CODES,
    BACKOFF_SECONDS,
    THROTTLE_SECONDS,
    GROQ_THROTTLE_SECONDS,
    MAX_ATTEMPTS,
    GEMINI_TIMEOUT_MS,
    GROQ_TIMEOUT_S,
    COOLDOWN_BASE_SECONDS,
    COOLDOWN_MAX_SECONDS,
    Vetter,
    VetterUnavailable,
    extract_json,
    extract_json_array,
    _build_model_chain,
    _build_groq_chain,
)


# ------------------------------------------------------------------ TinyFish
# TinySearch (free, 12k requests/day) replaces DuckDuckGo; TinyFetch (free, 1k
# URLs/day) replaces local Playwright rendering. Both degrade gracefully to the
# local path when no key is set or the API errors.
def tinyfish_configured() -> bool:
    return bool(TINYFISH_API_KEY)


def tinyfish_search(query: str, max_results: int = MAX_QUERY_URLS) -> list[str]:
    """TinySearch: structured, ranked web results. Returns URLs (empty on failure)."""
    if not TINYFISH_API_KEY:
        return []

    def _do() -> list[str]:
        resp = requests.get(
            "https://api.search.tinyfish.ai",
            params={"query": query},
            headers={"X-API-Key": TINYFISH_API_KEY},
            timeout=(8, 15),
        )
        resp.raise_for_status()
        data = resp.json()
        out: list[str] = []
        for r in (data.get("results") or []):
            url = r.get("url")
            if not url:
                continue
            dom = urlparse(url).netloc.lower().replace("www.", "")
            if not dom or any(b in dom for b in BLOCKED_DOMAINS):
                continue
            out.append(url)
        return list(dict.fromkeys(out))[:max_results]

    try:
        return call_with_deadline(_do, 20, [], "tinyfish_search") or []
    except Exception as exc:  # noqa: BLE001
        log(f"  tinyfish search error: {str(exc)[:80]}")
        return []


# Within-run cache of fetched pages (same URL is often fetched during discovery and
# then again while vetting). Successful fetches only.
_FETCH_CACHE: dict[tuple[str, str, str], dict] = {}
_FETCH_CACHE_MAX = 400
_JINA_FAILED: set[str] = set()


def _try_jina(url: str):
    """Jina Reader fallback with a 3s politeness pause; failures cached per run."""
    if url in _JINA_FAILED:
        return None
    time.sleep(3)
    try:
        jina = webfetch.jina_read(url, UA)
    except Exception:  # noqa: BLE001
        _JINA_FAILED.add(url)
        return None
    if jina.get("error") or len(jina.get("text") or "") < 200:
        _JINA_FAILED.add(url)
        return None
    return jina

# Managed fetchers have a small daily free allowance (TinyFish resets at 00:00 UTC).
# Spend a bounded slice per run; when the quota is gone, fall back to local
# headless rendering so a run still produces results.
FETCH_BUDGET_PER_RUN = int(os.getenv("FETCH_BUDGET_PER_RUN", "60"))
_fetch_state = {"used": 0, "exhausted": {"tinyfish": False, "context": False}}


def _fetch_available(provider: str) -> bool:
    return not _fetch_state["exhausted"][provider] and _fetch_state["used"] < FETCH_BUDGET_PER_RUN


def _fetch_note(provider: str, result: dict) -> None:
    """Account for one managed fetch and detect quota exhaustion.
    TinyFish's free fetch allowance is a daily quota (429 until 00:00 UTC);
    Context.dev returns 402 when its credits are exhausted. Context's 429 is only a
    concurrency limit, so it is retried rather than disabled."""
    _fetch_state["used"] += 1
    err = str(result.get("error") or "")
    if provider == "tinyfish" and "429" in err:
        if not _fetch_state["exhausted"]["tinyfish"]:
            log("  [tinyfish] daily fetch allowance exhausted; using Context.dev/local")
        _fetch_state["exhausted"]["tinyfish"] = True
    if provider == "context" and ("402" in err or "payment required" in err.lower()):
        if not _fetch_state["exhausted"]["context"]:
            log("  [context] credits exhausted (402); using local rendering")
        _fetch_state["exhausted"]["context"] = True


def _cache_put(key: tuple[str, str, str], value: dict) -> None:
    if len(_FETCH_CACHE) < _FETCH_CACHE_MAX:
        _FETCH_CACHE[key] = value


def tinyfish_fetch(url: str, fmt: str = "markdown") -> dict:
    """TinyFetch: clean rendered content (JS + anti-bot handled). Returns a dict."""
    if not TINYFISH_API_KEY:
        return {"url": url, "title": "", "text": "", "error": "no key"}
    key = ("tinyfish", fmt, url)
    if key in _FETCH_CACHE:
        return _FETCH_CACHE[key]
    if not _fetch_available("tinyfish"):
        return {"url": url, "title": "", "text": "", "error": "quota"}

    def _do() -> dict:
        resp = requests.post(
            "https://api.fetch.tinyfish.ai",
            headers={"X-API-Key": TINYFISH_API_KEY, "Content-Type": "application/json"},
            json={"urls": [url], "format": fmt, "ttl": 0},
            timeout=(10, 20),
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results") or []
        if results:
            r = results[0]
            return {
                "url": r.get("final_url") or url,
                "title": r.get("title") or "",
                "text": r.get("text") or "",
                "error": None,
            }
        errors = data.get("errors") or []
        err = errors[0].get("error") if errors else "no result"
        return {"url": url, "title": "", "text": "", "error": err}

    try:
        result = call_with_deadline(
            _do, 25, {"url": url, "title": "", "text": "", "error": "tinyfish timeout"}, "tinyfish_fetch"
        )
    except Exception as exc:  # noqa: BLE001
        result = {"url": url, "title": "", "text": "", "error": str(exc)[:80]}
    _fetch_note("tinyfish", result)
    if not result.get("error"):
        _cache_put(key, result)
    return result


def context_dev_fetch(url: str) -> dict:
    """Context.dev scrape → clean Markdown + outbound links in one request."""
    if not CONTEXT_API_KEY:
        return {"url": url, "title": "", "text": "", "links": [], "error": "no key"}
    key = ("context", "markdown", url)
    if key in _FETCH_CACHE:
        return _FETCH_CACHE[key]
    if not _fetch_available("context"):
        return {"url": url, "title": "", "text": "", "links": [], "error": "quota"}

    def _do() -> dict:
        resp = requests.post(
            "https://api.context.dev/v1/web/scrape",
            headers={
                "Authorization": f"Bearer {CONTEXT_API_KEY}",
                "Content-Type": "application/json",
            },
            json={"url": url, "formats": {"markdown": True, "html": True}},
            timeout=(10, 30),
        )
        resp.raise_for_status()
        data = resp.json()
        md = data.get("markdown") or {}
        if md.get("success"):
            html = ((data.get("html") or {}).get("data") or "")
            hrefs = re.findall(r"""href=["']([^"']+)["']""", html)
            links = [urljoin(url, h) for h in hrefs if not h.startswith(("#", "mailto:", "javascript:"))]
            return {
                "url": data.get("url") or url,
                "title": (data.get("metadata") or {}).get("title") or "",
                "text": md.get("data") or "",
                "links": list(dict.fromkeys(links)),
                "error": None,
            }
        return {"url": url, "title": "", "text": "", "links": [], "error": md.get("message") or "context.dev scrape failed"}

    result: dict = {"url": url, "title": "", "text": "", "error": "not attempted"}
    for attempt in range(3):
        try:
            result = call_with_deadline(
                _do, 40, {"url": url, "title": "", "text": "", "error": "context.dev timeout"}, "context_dev_fetch"
            )
        except Exception as exc:  # noqa: BLE001
            result = {"url": url, "title": "", "text": "", "error": str(exc)[:80]}
        _fetch_note("context", result)
        # Context.dev limits concurrency (2), so a 429 usually clears in a moment.
        if "429" not in str(result.get("error")) or attempt == 2:
            break
        log("  [context] concurrency limit hit; retrying shortly")
        time.sleep(2.5)
    if not result.get("error"):
        _cache_put(key, result)
    return result


# ----------------------------------------------------------- DuckDuckGo (Source A)
def ddg_search(query: str, max_results: int = MAX_QUERY_URLS) -> list[str]:
    """Search the web with DuckDuckGo (no Gemini grounding, no API quota).

    Returns deduplicated, non-social, non-blog URLs from the top results. `ddgs` is
    imported lazily so feeds.txt/sources.txt still run if it is not installed.
    """
    try:
        from ddgs import DDGS
    except Exception as exc:  # noqa: BLE001
        log(f"  ddgs not importable ({exc}); install it via requirements.txt")
        return []

    urls: list[str] = []
    for attempt in range(2):
        try:
            with DDGS() as ddgs:
                for r in ddgs.text(query, max_results=max_results):
                    href = (r.get("href") or r.get("url") or "").strip()
                    if not href or not href.startswith(("http://", "https://")):
                        continue
                    dom = urlparse(href).netloc.lower().replace("www.", "")
                    if (
                        not dom
                        or dom == "duckduckgo.com"
                        or any(b in dom for b in BLOCKED_DOMAINS)
                    ):
                        continue
                    urls.append(href)
            break
        except Exception as exc:  # noqa: BLE001
            log(f"  ddg search attempt {attempt + 1}/2 failed: {str(exc)[:80]}")
            time.sleep(2)
    return list(dict.fromkeys(urls))


# ----------------------------------------------------------------------- scraping
# Standalone navigation/footer lines that carry no opportunity signal. These are
# dropped before the page text is capped and sent to the model.
BOILERPLATE_RE = re.compile(
    r"(?i)^(menu|home|about|about us|contact|contact us|search|login|log in|"
    r"sign up|signup|register|subscribe|follow us|share|read more|"
    r"copyright.*|all rights reserved.*|privacy policy|privacy|"
    r"terms of use|terms of service|terms & conditions|terms|cookies?|sitemap|"
    r"back to top|skip to content|language|close|accept)$"
)


def trim_page_text(text: str, max_chars: int = MAX_TEXT_CHARS_GEMINI) -> str:
    """Strip nav/footer boilerplate lines and cap the text to `max_chars` so the
    model (and Groq's free tokens-per-minute limit) only sees the relevant content."""
    if not text:
        return ""
    lines = [ln.strip() for ln in text.splitlines()]
    kept = [ln for ln in lines if ln and len(ln) > 2 and not BOILERPLATE_RE.match(ln)]
    return "\n".join(kept)[:max_chars]


def _playwright_scrape(url: str) -> dict:
    """Render a page with the shared, resource-blocking Playwright context.

    Playwright is a last-resort fallback only; the browser/context is reused
    across the run and images/fonts/stylesheets/analytics requests are blocked.
    """
    out = {
        "url": url, "title": "", "text": "", "links": [],
        "image": "", "image_alt": "", "logo": "", "error": None,
    }
    if not webfetch.is_safe_public_url(url):
        out["error"] = "unsafe URL"
        return out
    rendered = js_browser.render(url)
    out["url"] = rendered.get("url") or url
    out["title"] = rendered.get("title") or ""
    out["text"] = trim_page_text(rendered.get("text") or "")
    out["links"] = rendered.get("links") or []
    out["image"] = rendered.get("image") or ""
    out["image_alt"] = rendered.get("image_alt") or ""
    out["logo"] = rendered.get("logo") or ""
    out["error"] = rendered.get("error")
    return out


def scrape(url: str) -> dict:
    """Return {url,title,text,links,error} using a free-first fetch waterfall:

      1. PDF -> pypdf text extraction (blank/scanned PDFs are skipped cleanly)
      2. local requests + trafilatura (free, fast)
      3. Jina Reader (free) after a 3s pause, when 1-2 fail or are blocked
      4. TinyFish / Context.dev (small daily quotas)
      5. Playwright (local browser)

    robots.txt is honoured before any fetch.
    """
    errors: list[str] = []
    if not webfetch.is_safe_public_url(url):
        log("  refusing non-public URL (SSRF guard)")
        return {"url": url, "title": "", "text": "", "links": [], "error": "unsafe URL"}

    if LOCAL_FETCH_ENABLED:
        try:
            local = webfetch.local_fetch(url, UA)
        except Exception as exc:  # noqa: BLE001
            local = {"error": str(exc)[:100]}
        if local.get("error") == "robots_disallowed":
            log("  robots.txt disallows this page; skipping")
            return {"url": url, "title": "", "text": "", "links": [],
                    "error": "robots_disallowed"}
        if local.get("error") == "pdf_no_text":
            # A scanned/image-only PDF has no text layer: nothing to vet.
            return {"url": url, "title": "", "text": "", "links": [],
                    "error": "pdf_no_text"}
        text = local.get("text") or ""
        if not local.get("error") and len(text) >= 250:
            return {
                "url": local.get("url") or url,
                "title": local.get("title") or "",
                "text": trim_page_text(text),
                "links": local.get("links") or [],
                "image": local.get("image") or "",
                "image_alt": local.get("image_alt") or "",
                "logo": local.get("logo") or "",
                "error": None,
            }
        if local.get("error"):
            errors.append(f"local={str(local.get('error'))[:60]}")
        else:
            errors.append(f"local=thin content ({len(text)} chars)")

    # Free fallback: Jina Reader. Pause first to respect rate limits.
    jina = _try_jina(url)
    if jina and len(jina.get("text") or "") >= 400:
        log("  fetched via Jina Reader")
        return {
            "url": url,
            "title": jina.get("title") or "",
            "text": trim_page_text(jina.get("text") or ""),
            "links": jina.get("links") or [],
            "error": None,
        }
    errors.append("jina=unavailable or thin content")

    providers = []
    if TINYFISH_API_KEY and _fetch_available("tinyfish"):
        providers.append("tinyfish")
    if CONTEXT_API_KEY and _fetch_available("context"):
        providers.append("context")

    for attempt in range(2):
        for provider in providers:
            fetched = (
                tinyfish_fetch(url, "markdown")
                if provider == "tinyfish"
                else context_dev_fetch(url)
            )
            if not fetched.get("error"):
                text = fetched.get("text") or ""
                # Markdown outbound links look like [label](https://...): pull URLs.
                links = re.findall(r"\]\((https?://[^)\s]+)\)", text)
                if not links:
                    # Context.dev returns links with the markdown; TinyFetch may not.
                    links = fetched.get("links") or fetch_html_links(url)
                return {
                    "url": url,
                    "title": fetched.get("title") or "",
                    "text": trim_page_text(text),
                    "links": list(dict.fromkeys(links)),
                    "error": None,
                }
            errors.append(f"{provider}={str(fetched.get('error'))[:60]}")
        # Retry once, but only for errors that look transient (a network blip or a
        # provider hiccup), not for a site that genuinely blocks us.
        transient = any(
            k in e.lower()
            for e in errors
            for k in ("timeout", "timed out", "connection", "reset", "resolution",
                      "getaddrinfo", "temporar", "unavailable", "502", "503", "504")
        )
        if attempt == 0 and transient and any(_fetch_available(p) for p in providers):
            log("  fetch failed transiently; retrying once")
            time.sleep(2)
            continue
        break

    reasons = " ".join(errors).lower()
    if "redirect" in reasons:
        # A redirect loop is a broken page; a browser won't do better.
        log(f"  fetch failed (redirect loop) {errors[:2]}")
        return {"url": url, "title": "", "text": "", "links": [],
                "error": "redirect loop"}
    provider_failed = not any(_fetch_available(p) for p in providers)
    quotaish = any(
        k in reasons
        for k in ("402", "429", "quota", "payment required", "allowance",
                  "timeout", "timed out", "connection", "unavailable")
    )
    if provider_failed or quotaish:
        log("  falling back to local rendering")
        pw = _playwright_scrape(url)
        if not pw.get("error"):
            return pw
    log(f"  fetch failed ({'; '.join(errors)[:160]})")
    return {"url": url, "title": "", "text": "", "links": [],
            "error": f"all fetch providers failed ({'; '.join(errors)[:120]})"}


def external_links(post_url: str, links: list[str]) -> list[str]:
    dom = urlparse(post_url).netloc.lower().replace("www.", "")
    out: list[str] = []
    for lnk in links:
        if not lnk or not lnk.startswith("http"):
            continue
        d = urlparse(lnk).netloc.lower().replace("www.", "")
        if not d or d == dom or any(b in d for b in BLOCKED_DOMAINS):
            continue
        out.append(lnk)
    return list(dict.fromkeys(out))


# Umbrella / multi-partner hub pages that must NEVER be inserted as a single
# opportunity. They are always unpacked into their individual partner links, no
# matter what the LLM vetter says, because these programmes are delivered through
# many separate universities each running its own application cycle.
KNOWN_HUBS = (
    "mastercardfdn.org/all/scholars",
)


def is_known_hub(url: str) -> bool:
    """True when `url` is a known umbrella/multi-partner hub (never a single opp)."""
    return url_utils.is_known_hub(url)


_ROUNDUP_TITLE_RE = re.compile(
    r"(?i)^\s*(?:\d+\s+)?(?:top|best|list of|ultimate guide(?: to)?|complete list(?: of)?|"
    r"roundup)\b.{0,70}\b(?:scholarships?|fellowships?|internships?|grants?|"
    r"opportunities|programmes?|programs?|competitions?|conferences?)\b"
)
_ROUNDUP_TITLE_PLURAL_RE = re.compile(
    r"(?i)\b(?:scholarships|fellowships|internships|grants|opportunities|programmes|"
    r"programs|competitions|conferences)\b.{0,35}\b(?:to study|for international|"
    r"for african|for students|you can apply|still open|closing soon|in \d{4})\b"
)


def looks_like_roundup(title: str, text: str = "") -> bool:
    """Strong heuristic for a listicle/roundup page.

    Only returns True for clear roundup titles, and requires at least one
    link-like hint when the title is merely plural. The LLM remains the final
    judge for borderline pages; this just avoids spending AI calls on obvious
    "Top 10 ..." listicles.
    """
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if not t:
        return False
    if _ROUNDUP_TITLE_RE.search(t):
        return True
    if _ROUNDUP_TITLE_PLURAL_RE.search(t):
        return True
    # "Scholarships in Germany for African students" style listing page.
    if re.search(r"(?i)\b(?:scholarships|fellowships|internships|grants|opportunities)\b", t) \
            and re.search(r"(?i)\b(?:by country|by subject|by course|by level|directory|find|browse|list)\b", t):
        return True
    return False


def _host_of(url: str) -> str:
    host = urlparse(url or "").netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def application_link_supported(source_url: str, app_link: str, page_links: list[str]) -> bool:
    """True when the application link is on the source host or was linked from
    the source page. Prevents an LLM from inventing an unrelated third-party URL."""
    if not app_link or not app_link.startswith("http"):
        return False
    app_host = _host_of(app_link)
    if not app_host:
        return False
    if app_host == _host_of(source_url):
        return True
    linked_hosts = {_host_of(u) for u in (page_links or []) if u and u.startswith("http")}
    return app_host in linked_hosts


def directory_official_links(page_url: str, links: list[str], max_links: int = 6) -> list[str]:
    """Extract up to `max_links` official-looking outbound links from a directory
    hub (listicle or multi-university partner directory) so the individual
    scholarships/partner portals can be scraped and vetted separately. Prefers
    .edu/.gov/.ac.uk hosts and program/apply keywords, and drops social, blog, and
    same-domain links via external_links()."""
    ext = external_links(page_url, links)
    if not ext:
        return []

    def rank(u: str) -> int:
        dom = urlparse(u).netloc.lower()
        score = 0
        if dom.endswith((".edu", ".gov", ".ac.uk", ".ac.nz", ".ac.za", ".edu.au")):
            score += 4
        elif dom.endswith((".org", ".net")):
            score += 2
        if re.search(
            r"apply|scholarship|fellowship|grant|internship|program|programme|"
            r"admission|financial.aid|funding|award|workshop|volunteer|mastercard|scholars",
            u.lower(),
        ):
            score += 2
        if re.search(r"/(home|about|contact|privacy|terms|login|signup|register)(/|$)|/$", u.lower()):
            score -= 3
        return score

    return sorted(ext, key=rank, reverse=True)[:max_links]


def same_domain_program_links(page_url: str, links: list[str], max_links: int = 6) -> list[str]:
    """Individual programme pages on the SAME site as a listing/overview page
    (e.g. chevening.org/scholarships/ → chevening.org/scholarship/<name>/).

    Used when an official listing page has no external links to follow, so the
    listing can still be unpacked into the individual scholarships it links to."""
    dom = urlparse(page_url).netloc.lower().replace("www.", "")
    page_path = urlparse(page_url).path.rstrip("/")
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()
    for lnk in links:
        if not lnk or not lnk.startswith("http"):
            continue
        parsed = urlparse(lnk)
        if parsed.netloc.lower().replace("www.", "") != dom:
            continue
        if _AGG_JUNK_RE.search(lnk) or lnk.rstrip("/") in seen:
            continue
        path = parsed.path.rstrip("/")
        # Deeper than the listing page itself, and specifically a funding page.
        if path.count("/") < 2 or path == page_path:
            continue
        low = path.lower()
        if not _FUNDING_HINT_RE.search(low):
            continue
        score = 3 if re.search(r"scholarship|scholar|fellow|stipend|studentship|bursar|grant|award|financial-?aid", low) else 1
        if re.search(r"apply|application", low):
            score += 1
        scored.append((score, lnk))
        seen.add(lnk.rstrip("/"))
    scored.sort(key=lambda x: -x[0])
    return [u for _, u in scored][:max_links]


_AGG_JUNK_RE = re.compile(
    r"(?i)(\.css|\.js(\?|$)|\.woff2?|\.png|\.jpe?g|\.gif|\.svg|\.xml|\.ico|"
    r"/feed/?|/page/\d|/category/|/tag/|/author/|/wp-content/|/wp-includes/|"
    r"\?ver=|#|mailto:|/comment|/amp/?)"
)


def aggregator_post_links(page_url: str, links: list[str], max_links: int = 8) -> list[str]:
    """Real article/post links from an aggregator category/listing page (e.g.
    opportunitydesk.org/category/... → its `/2026/11/25/post/` URLs).

    Date-based post URLs (`/2026/11/25/slug/`) are strongly preferred; keyword-only
    matches are a fallback because nav links like `/scholarship-recommendation-letter/`
    also contain 'scholarship' and would otherwise be followed instead of posts."""
    dom = urlparse(page_url).netloc.lower().replace("www.", "")
    dated: list[str] = []
    keyword: list[str] = []
    for lnk in links:
        if not lnk or not lnk.startswith("http"):
            continue
        parsed = urlparse(lnk)
        if parsed.netloc.lower().replace("www.", "") != dom:
            continue
        if _AGG_JUNK_RE.search(lnk):
            continue
        # Match against the PATH only — otherwise the domain (e.g. "opportunity…")
        # matches the keywords and every link slips through.
        path = parsed.path.lower()
        if re.search(r"/20\d\d/\d{1,2}/", path):
            dated.append(lnk)
        elif re.search(
            r"/opportunit|/scholarship|/fellow|/internship|/vacanc|/award|/grant|"
            r"/conference|/contest|/competition|/workshop|/volunteer",
            path,
        ) and path.count("/") >= 3:
            keyword.append(lnk)
    # Three or more dated posts means this really is a post listing.
    ordered = dated if len(dated) >= 3 else dated + keyword
    return list(dict.fromkeys(ordered))[:max_links]


def _context_html_links(url: str) -> list[str]:
    resp = requests.post(
        "https://api.context.dev/v1/web/scrape",
        headers={"Authorization": f"Bearer {CONTEXT_API_KEY}", "Content-Type": "application/json"},
        json={"url": url, "formats": {"html": True}},
        timeout=(10, 25),
    )
    resp.raise_for_status()
    html = ((resp.json().get("html") or {}).get("data") or "")
    hrefs = re.findall(r"""href=["']([^"']+)["']""", html)
    return [urljoin(url, h) for h in hrefs if not h.startswith(("#", "mailto:", "javascript:"))]


def fetch_html_links(url: str) -> list[str]:
    """Absolute hrefs from a page. Local HTML first (free), then TinyFetch HTML,
    then Context.dev HTML, then local rendering when the managed quota is spent."""
    if not webfetch.is_safe_public_url(url):
        return []
    if LOCAL_FETCH_ENABLED:
        try:
            local = webfetch.local_fetch(url, UA)
            if local.get("error") == "robots_disallowed":
                return []
            if not local.get("error") and local.get("links"):
                return local["links"]
        except Exception:  # noqa: BLE001
            pass
    jina = _try_jina(url)
    if jina and jina.get("links"):
        return jina["links"]
    if TINYFISH_API_KEY and _fetch_available("tinyfish"):
        tf = tinyfish_fetch(url, "html")
        if not tf.get("error"):
            hrefs = re.findall(r"""href=["']([^"']+)["']""", tf.get("text") or "")
            if hrefs:
                return [urljoin(url, h) for h in hrefs if not h.startswith(("#", "mailto:", "javascript:"))]
    if CONTEXT_API_KEY and _fetch_available("context"):
        try:
            _fetch_state["used"] += 1
            links = call_with_deadline(lambda: _context_html_links(url), 30, [], "context_dev_html") or []
            if links:
                return links
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "429" in msg:
                log("  [context] concurrency limit hit; retrying once")
                time.sleep(2.5)
                try:
                    _fetch_state["used"] += 1
                    links = call_with_deadline(lambda: _context_html_links(url), 30, [], "context_dev_html") or []
                    if links:
                        return links
                except Exception:  # noqa: BLE001
                    pass
            elif "402" in msg or "payment required" in msg.lower():
                _fetch_state["exhausted"]["context"] = True
                log("  [context] credits exhausted (402); using local rendering")
            else:
                log(f"  [context html] error: {msg[:60]}")
    if not _fetch_available("tinyfish") and not _fetch_available("context"):
        return _playwright_scrape(url).get("links") or []
    return []


def _parse_sitemap(data: bytes) -> tuple[list[tuple[str, str]], list[str]]:
    """Return ([(url, lastmod)], [child sitemap urls]) from sitemap XML bytes."""
    try:
        from lxml import etree
    except Exception:  # noqa: BLE001
        return [], []
    try:
        root = etree.fromstring(data)
    except Exception:  # noqa: BLE001
        return [], []
    entries: list[tuple[str, str]] = []
    children: list[str] = []
    for node in root.xpath('//*[local-name()="url"]'):
        locs = node.xpath('./*[local-name()="loc"]/text()')
        if not locs:
            continue
        lms = node.xpath('./*[local-name()="lastmod"]/text()')
        entries.append((locs[0].strip(), (lms[0].strip() if lms else "")))
    for loc in root.xpath('//*[local-name()="sitemap"]/*[local-name()="loc"]/text()'):
        if loc.strip():
            children.append(loc.strip())
    return entries, children


def sitemap_candidates(sitemap_url: str, max_urls: int = MAX_SITEMAP_URLS) -> list[str]:
    """Recent, programme-looking URLs from a sitemap (or sitemap index)."""
    data, status, err = webfetch.fetch_raw(sitemap_url, UA)
    if err or not data:
        log(f"  sitemap error: {err or 'empty'}")
        return []
    entries, children = _parse_sitemap(data)
    if not entries and children:
        for child in children[:3]:
            more_data, _, more_err = webfetch.fetch_raw(child, UA)
            if more_err or not more_data:
                continue
            more, _ = _parse_sitemap(more_data)
            entries.extend(more)
            if len(entries) > 2000:
                break

    # Sitemaps list every page on a site, so score for opportunity-like slugs.
    strong = re.compile(r"scholarship|fellowship|studentship|bursar|grant|award|apply|application|workshop|volunteer", re.I)
    funding = re.compile(r"scholarship|fellowship|studentship|bursar|grant", re.I)
    dated = re.compile(r"20(2[6-9])")
    old_year = re.compile(r"20(1\d|2[0-5])")
    noise = re.compile(
        r"/(news|blog|magazine|winners?|recipients?|meet-the|celebrat|profiles?|class-of|"
        r"scholar-network|guide|fair|stories|article|press|events?|podcast|alumni|donors?|"
        r"about|contact|faq|frequently-asked)/", re.I
    )
    cutoff = (
        datetime.date.fromisoformat(today_utc()) - datetime.timedelta(days=200)
    ).isoformat()

    ranked: list[tuple[int, str, str]] = []
    seen: set[str] = set()
    for u, lm in entries:
        if not u.startswith("http") or u in seen:
            continue
        if old_year.search(u) or noise.search(u) or not strong.search(u):
            continue
        if is_aggregator(u) or is_known_hub(u) or not is_program_url(u):
            continue
        # Prefer pages updated recently; drop clearly stale ones when lastmod exists.
        lm_date = (lm or "")[:10]
        if re.match(r"^\d{4}-\d{2}-\d{2}$", lm_date) and lm_date < cutoff:
            continue
        seen.add(u)
        score = 0
        if dated.search(u):
            score += 3
        if funding.search(u):
            score += 2
        if re.search(r"apply|application", u, re.I):
            score += 2
        ranked.append((score, lm, u))
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [u for _, _, u in ranked][:max_urls]


def feed_entry_links(entry, post_url: str) -> list[str]:
    """Absolute outbound links embedded in an RSS entry's content/summary.

    Most opportunity feeds include the official link in the entry body. Using it
    avoids a separate HTML fetch per entry during discovery (the old path did up
    to 25 extra fetches per feed), which matters a lot on the free tier.
    """
    if not isinstance(entry, dict):
        try:
            entry = dict(entry)
        except Exception:  # noqa: BLE001
            return []
    raw_parts: list[str] = []
    for key in ("summary", "description"):
        if entry.get(key):
            raw_parts.append(str(entry[key]))
    for key in ("content", "content_detail"):
        for block in (entry.get(key) or []):
            if isinstance(block, dict) and block.get("value"):
                raw_parts.append(str(block["value"]))
    for link in (entry.get("links") or []):
        if isinstance(link, dict) and link.get("href"):
            raw_parts.append(str(link["href"]))
    raw = " ".join(raw_parts)
    if not raw.strip():
        return []
    found: list[str] = []
    for href in re.findall(r"""href=["']([^"']+)["']""", raw, re.I):
        found.append(href)
    # Bare URLs in plain-text summaries; strip trailing punctuation/brackets.
    for url in re.findall(r"https?://[^\s<>\"')]+", raw, re.I):
        found.append(url.rstrip(".,;!?"))
    absolute: list[str] = []
    for href in found:
        href = unescape(href).strip()
        if not href or href.lower().startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        absolute.append(urljoin(post_url, href))
    return list(dict.fromkeys(external_links(post_url, absolute)))


def fetch_feed_entries(feed_url: str) -> list:
    """Fetch + parse an RSS feed under a hard wall-clock deadline. We do the HTTP
    fetch with requests rather than letting feedparser fetch the URL itself, which
    has no timeout and can block for minutes on a stuck/hanging feed."""
    headers = {
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.8",
    }
    if not webfetch.is_safe_public_url(feed_url):
        log("  feed skipped (non-public URL)")
        return []

    def _do() -> list:
        # Use the shared redirect-safe GET so a feed cannot redirect the runner
        # to localhost or a cloud metadata endpoint.
        r, _ = webfetch._get(feed_url, headers, (8, 12), 3)
        try:
            if not r.ok or not r.content:
                return []
            parsed = feedparser.parse(r.content)
            entries = getattr(parsed, "entries", None)
            if entries:
                return entries
            log(f"  feedparser returned no entries (bozo={getattr(parsed, 'bozo', None)})")
            return []
        finally:
            r.close()

    try:
        return call_with_deadline(_do, 20, [], f"feed {feed_url[:40]}") or []
    except Exception as exc:  # noqa: BLE001
        log(f"  feed fetch error: {str(exc)[:60]}")
        return []


# ----------------------------------------------------------------------- supabase
class DuplicateOpportunity(RuntimeError):
    """Raised when the unique dedup index rejects an insert (race with another run)."""


def get_supabase():
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        log("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set.")
        sys.exit(1)
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


def load_existing(supabase, max_rows: int = 20000) -> list[dict]:
    page_size = 1000
    cols_full = "id,title,organizer,application_link,program_key,deadline_date,published"
    cols_min = "id,title,application_link"

    def _fetch(cols: str) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        while offset < max_rows:
            end = min(max_rows, offset + page_size) - 1
            q = supabase.table("opportunities").select(cols)
            if hasattr(q, "range"):
                res = q.range(offset, end).execute()
            else:
                res = q.execute()
            batch = res.data or []
            rows.extend(batch)
            if not hasattr(q, "range") or len(batch) < (end - offset + 1):
                break
            offset += len(batch)
        return rows

    try:
        return _fetch(cols_full)
    except Exception:  # noqa: BLE001 - migration not applied yet
        try:
            return _fetch(cols_min)
        except Exception:  # noqa: BLE001
            return []


# ------------------------------------------------------------- durable candidate queue
# Without this table the scraper still works (old behaviour: in-memory dedup only),
# but every run repeats the same rejected directory hubs and loses unprocessed
# candidates on timeout. With it, discoveries survive between runs and rejections
# are remembered for a cooldown period.
_CANDIDATES_TABLE_OK: bool | None = None
_CANDIDATE_ATTEMPTS: dict[str, int] = {}
_CANDIDATE_WARNED = False


def _candidate_table_ok(supabase) -> bool:
    global _CANDIDATES_TABLE_OK, _CANDIDATE_WARNED
    if _CANDIDATES_TABLE_OK is not None:
        return _CANDIDATES_TABLE_OK
    try:
        supabase.table("scrape_candidates").select("id").limit(1).execute()
        _CANDIDATES_TABLE_OK = True
    except Exception:  # noqa: BLE001
        _CANDIDATES_TABLE_OK = False
        if not _CANDIDATE_WARNED:
            _CANDIDATE_WARNED = True
            log(
                "  scrape_candidates table not available; run "
                "supabase/migrations/20261226000000_scraper_pipeline_v2.sql for durable queue/dedup memory"
            )
    return _CANDIDATES_TABLE_OK


def load_candidate_history(supabase, days: int = 200) -> dict[str, dict]:
    """Recent candidate outcomes keyed by canonical URL."""
    if not _candidate_table_ok(supabase):
        return {}
    cutoff = (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    ).isoformat()
    try:
        res = (
            supabase.table("scrape_candidates")
            .select("canonical_url,url,status,reject_stage,reject_kind,attempts,title,next_retry_at,opportunity_id")
            .gte("last_seen_at", cutoff)
            .order("last_seen_at", desc=True)
            .limit(5000)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        log(f"  candidate history load skipped ({str(exc)[:60]})")
        return {}
    out: dict[str, dict] = {}
    for row in (res.data or []):
        key = row.get("canonical_url")
        if key:
            out[key] = row
            _CANDIDATE_ATTEMPTS[key] = int(row.get("attempts") or 0)
    return out


def load_persisted_queue(supabase, limit: int = 150) -> list[tuple[str, str]]:
    """Unfinished candidates left by previous runs (including ones cut off by timeout)."""
    if not _candidate_table_ok(supabase):
        return []
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        res = (
            supabase.table("scrape_candidates")
            .select("url,source,attempts,discovered_at,next_retry_at,status")
            .eq("status", "queued")
            .order("attempts", desc=False)
            .order("discovered_at", desc=False)
            .limit(limit)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        log(f"  persisted queue load skipped ({str(exc)[:60]})")
        return []
    out: list[tuple[str, str]] = []
    for row in (res.data or []):
        nxt = row.get("next_retry_at")
        if nxt and str(nxt) > now:
            continue
        url = str(row.get("url") or "").strip()
        if url.startswith("http"):
            out.append((url, str(row.get("source") or "queued")))
    return out


def mark_candidate(
    supabase,
    url: str,
    source: str,
    status: str,
    *,
    stage: str = "",
    kind: str = "",
    reason: str = "",
    title: str = "",
    opportunity_id: str | None = None,
) -> None:
    """Remember the outcome for one candidate URL (best-effort, never fatal)."""
    if not _candidate_table_ok(supabase) or not url:
        return
    key = canonicalize_url(url)
    if not key:
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    if status == "queued":
        attempts = _CANDIDATE_ATTEMPTS.get(key, 0)
        next_retry = None
    else:
        attempts = _CANDIDATE_ATTEMPTS.get(key, 0) + 1
        _CANDIDATE_ATTEMPTS[key] = attempts
        delay = quality.candidate_retry_delay_seconds(status, stage, kind)
        next_retry = (now + datetime.timedelta(seconds=delay)).isoformat()
    row = {
        "url": url[:2000],
        "canonical_url": key,
        "source": (source or "unknown")[:40],
        "status": status,
        "reject_stage": (stage or "")[:60],
        "reject_kind": (kind or "")[:60],
        "reject_reason": (reason or "")[:400],
        "title": (title or "")[:300],
        "attempts": attempts,
        "last_seen_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "next_retry_at": next_retry,
        "opportunity_id": opportunity_id,
    }
    if status != "queued":
        row["last_attempted_at"] = now.isoformat()
    try:
        supabase.table("scrape_candidates").upsert(row, on_conflict="canonical_url").execute()
    except Exception as exc:  # noqa: BLE001
        log(f"  candidate mark skipped ({str(exc)[:70]})")


def record_run(supabase, stats: dict) -> None:
    """Persist one row per run so yield/regressions are visible over time."""
    try:
        supabase.table("scrape_runs").insert(stats).execute()
    except Exception as exc:  # noqa: BLE001 - table may not be migrated yet
        log(f"  scrape_runs insert skipped ({str(exc)[:80]})")


def send_alert(text: str) -> None:
    """Post a Slack/Discord-compatible message when ALERT_WEBHOOK_URL is set."""
    webhook = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if not webhook:
        return
    if not webfetch.is_safe_public_url(webhook):
        log("  alert webhook skipped (non-public URL)")
        return
    try:
        requests.post(
            webhook,
            json={"text": text, "content": text},
            timeout=10,
            allow_redirects=False,
        )
    except Exception as exc:  # noqa: BLE001
        log(f"  alert webhook failed ({str(exc)[:60]})")


def load_sourcing(supabase) -> list[dict]:
    """Sourcing URLs to (re)check this run. Pending/error every run; closed at most
    every 7 days (so annual programmes that reopen are caught); open/rejected never."""
    try:
        res = supabase.table("sourcing").select("id,url,status,last_checked").execute()
    except Exception as exc:  # noqa: BLE001 - table not migrated yet
        log(f"  sourcing table unavailable ({str(exc)[:60]}); run v1_schema.sql")
        return []
    now = datetime.datetime.now(datetime.timezone.utc)
    out: list[dict] = []
    for r in (res.data or []):
        status = r.get("status")
        if status in ("pending", "error"):
            out.append(r)
        elif status == "closed":
            last = r.get("last_checked")
            if not last:
                out.append(r)
            else:
                try:
                    dt = datetime.datetime.fromisoformat(str(last).replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=datetime.timezone.utc)
                    if (now - dt).days >= 7:
                        out.append(r)
                except Exception:  # noqa: BLE001
                    out.append(r)
    return out


def mark_sourcing(supabase, sourcing_id: str, status: str) -> None:
    """Update a sourcing row's status + last_checked timestamp."""
    try:
        supabase.table("sourcing").update({
            "status": status,
            "last_checked": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }).eq("id", sourcing_id).execute()
    except Exception as exc:  # noqa: BLE001
        log(f"  sourcing status update error: {str(exc)[:60]}")


def generate_profile_queries(supabase) -> list[str]:
    """Derive search queries from real user profiles so discovery reflects actual
    demand (majors, interests, countries), not just the hand-written queries.txt."""
    try:
        res = supabase.table("profiles").select(
            "intended_major,interests,education_level,"
            "country_of_origin,country_of_residence,nationality"
        ).execute()
    except Exception as exc:  # noqa: BLE001
        log(f"  profile query generation skipped ({str(exc)[:50]})")
        return []

    from collections import Counter
    majors: Counter = Counter()
    interests: Counter = Counter()
    countries: Counter = Counter()
    for r in (res.data or []):
        major = (r.get("intended_major") or "").strip().lower()
        if major:
            majors[major] += 1
        for i in (r.get("interests") or []):
            if i and str(i).strip():
                interests[str(i).strip().lower()] += 1
        for c in (r.get("country_of_origin"), r.get("country_of_residence"), r.get("nationality")):
            c = (str(c).strip().lower() if c else "")
            if c and c not in ("global",):
                countries[c] += 1

    now = datetime.datetime.now(datetime.timezone.utc)
    target_year = now.year + (1 if now.month >= 9 else 0)

    queries: list[str] = []
    for major, _ in majors.most_common(6):
        queries.append(f"fully funded {major} scholarship international students {target_year}")
        queries.append(f"fully funded {major} internship fellowship {target_year}")
    for interest, _ in interests.most_common(5):
        queries.append(f"fully funded {interest} fellowship summit {target_year}")
    for country, _ in countries.most_common(3):
        queries.append(f"fully funded scholarship students from {country} {target_year}")

    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        if q.lower() not in seen:
            seen.add(q.lower())
            out.append(q)
    return out[:12]


# Words too generic to distinguish two programmes by title alone.
_TITLE_GENERIC = {
    "2024", "2025", "2026", "2027", "2028", "2029", "the", "for", "and", "of", "in",
    "at", "a", "an", "to", "on", "full", "fully", "funded", "funding", "scholarship",
    "scholarships", "fellowship", "fellowships", "fellow", "program", "programme",
    "programmes", "programs", "opportunity", "opportunities", "international", "student",
    "students", "undergraduate", "graduate", "study", "award", "awards", "grant",
    "grants", "call", "applications", "application", "open", "now", "global", "worldwide",
    "master", "masters", "phd", "doctoral", "doctorate", "scholar", "scholars",
}


def _title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", quality.strip_value_prefix(title).lower())
    return {w for w in words if w not in _TITLE_GENERIC and len(w) > 2}


def _similar_title(a: str, b: str, threshold: float = 0.6) -> bool:
    """Near-duplicate title check.

    Token containment (the original rule) catches reordered/extended titles; when
    rapidfuzz is available an edit-distance score is also used, which catches typos
    and punctuation differences without merging genuinely different programmes.
    """
    ta, tb = _title_tokens(a), _title_tokens(b)
    if not ta or not tb:
        return False
    # Different numeric qualifiers (hours, amounts, cohort numbers) identify
    # different listings even when the surrounding title is identical.
    na = set(re.findall(r"\d+", quality.strip_value_prefix(a or "")))
    nb = set(re.findall(r"\d+", quality.strip_value_prefix(b or "")))
    na = {n for n in na if not re.fullmatch(r"(?:19|20)\d{2}", n)}
    nb = {n for n in nb if not re.fullmatch(r"(?:19|20)\d{2}", n)}
    if na != nb:
        return False
    inter = len(ta & tb)
    if inter / min(len(ta), len(tb)) >= threshold:
        return True
    if _rf_fuzz is not None:
        na, nb = normalize_title(a), normalize_title(b)
        if len(na) >= 12 and len(nb) >= 12:
            if _rf_fuzz.token_sort_ratio(na, nb) >= 92:
                return True
    return False


def _domain(url: str) -> str:
    return normalize_url(url).split("/")[0]


def _organizer_conflict(row: dict, organizer: str) -> bool:
    """True when two records clearly name different organizations.

    Used to stop identical generic titles ("Leadership Fellowship 2027") from
    different organizations being collapsed by the fuzzy-title rule.
    """
    ro = normalize_title(str(row.get("organizer") or ""))
    no = normalize_title(organizer or "")
    if not ro or not no:
        return False
    if ro == no or ro in no or no in ro:
        return False
    rt, nt = set(ro.split()), set(no.split())
    return not (rt & nt)


def _distinctive_title_overlap(a: str, b: str) -> int:
    return len(url_utils.dedup_title_tokens(a) & url_utils.dedup_title_tokens(b))


def _titles_duplicate(a: str, b: str, *, strict: bool = False) -> bool:
    """Normalized canonical-title duplicate check.

    Ignores case, punctuation, years/cycles, whitespace/word order and common
    event-type synonyms. Requires equal distinctive token sets (or a clean
    subset/superset with strong string similarity) so distinct programmes at
    different institutions (e.g. "... at UGHE" vs "... at Ashesi") never merge.
    """
    ta = url_utils.dedup_title_tokens(a)
    tb = url_utils.dedup_title_tokens(b)
    if not ta or not tb:
        return False
    # Numeric qualifiers (amounts, hours, cohort numbers, etc.) must match.
    na = {n for n in re.findall(r"\d+", quality.strip_value_prefix(a or ""))
          if not re.fullmatch(r"(?:19|20)\d{2}", n)}
    nb = {n for n in re.findall(r"\d+", quality.strip_value_prefix(b or ""))
          if not re.fullmatch(r"(?:19|20)\d{2}", n)}
    if na != nb:
        return False
    if ta == tb:
        return True
    shared = ta & tb
    if len(shared) < 2:
        return False
    subset = ta <= tb or tb <= ta
    if not subset:
        if _rf_fuzz is not None:
            try:
                da = url_utils.normalize_title_for_dedup(a)
                db = url_utils.normalize_title_for_dedup(b)
                if _rf_fuzz.token_sort_ratio(da, db) >= (94.0 if strict else 90.0):
                    return True
            except Exception:  # noqa: BLE001
                pass
        return False
    if len(shared) >= 3:
        return True
    if _rf_fuzz is not None:
        try:
            da = url_utils.normalize_title_for_dedup(a)
            db = url_utils.normalize_title_for_dedup(b)
            if max(
                _rf_fuzz.token_sort_ratio(da, db),
                _rf_fuzz.token_set_ratio(da, db),
            ) >= (92.0 if strict else 86.0):
                return True
        except Exception:  # noqa: BLE001
            pass
    return False


def _is_duplicate(row: dict, title: str, app_link: str, organizer: str = "") -> bool:
    rl, rt = row.get("application_link") or "", row.get("title") or ""
    nu, nu_row = normalize_url(app_link), normalize_url(rl)
    if nu and nu_row and nu == nu_row:
        return True
    nt, nt_row = url_utils.normalize_title_for_dedup(title), url_utils.normalize_title_for_dedup(rt)
    orig_conflict = _organizer_conflict(row, organizer)
    ta = url_utils.dedup_title_tokens(title)
    tb = url_utils.dedup_title_tokens(rt)
    shared = ta & tb
    # Exact normalized title (ignoring case/punctuation/years/whitespace).
    if nt and nt_row and nt == nt_row:
        # Generic same-named programmes from different providers stay separate;
        # distinctive titles survive provider mislabelling by aggregators.
        if len(shared) >= 2 or not orig_conflict:
            return True
    # Recurring programme series: same program_key across yearly editions.
    if organizer:
        pk = quality.normalize_program_key(title, organizer)
        rpk = str(row.get("program_key") or "").strip()
        if pk and rpk and pk == rpk:
            return True
        if pk and not rpk:
            legacy = quality.normalize_program_key(rt, str(row.get("organizer") or ""))
            if legacy and legacy == pk:
                return True
    # Canonical/fuzzy title matching ignoring provider labels. Distinctive
    # titles may ignore provider mismatch; generic single-token titles do not.
    if _titles_duplicate(title, rt) and (len(shared) >= 2 or not orig_conflict):
        return True
    # Same official host + canonical/fuzzy title duplicate (never merge
    # separate tracks such as "FASPE" vs "FASPE Journalism").
    if nu and nu_row and _domain(app_link) == _domain(rl) and _titles_duplicate(title, rt) \
            and (len(shared) >= 2 or not orig_conflict):
        return True
    return False


def find_existing(existing: list[dict], title: str, app_link: str, organizer: str = "") -> dict | None:
    for row in existing:
        if _is_duplicate(row, title, app_link, organizer):
            return row
    return None


_DEDUP_COLUMN_OK: bool | None = None


def _has_dedup_column(supabase) -> bool:
    """Whether the optional `dedup_key` column exists (migration may not be run)."""
    global _DEDUP_COLUMN_OK
    if _DEDUP_COLUMN_OK is not None:
        return _DEDUP_COLUMN_OK
    try:
        supabase.table("opportunities").select("dedup_key").limit(1).execute()
        _DEDUP_COLUMN_OK = True
    except Exception:  # noqa: BLE001
        _DEDUP_COLUMN_OK = False
    return _DEDUP_COLUMN_OK


def db_has_duplicate(supabase, title: str, app_link: str, organizer: str = "") -> bool:
    """Fresh DB check before insert so overlapping runs can't insert the same
    opportunity. Exact URL duplicates are a single indexed lookup on `dedup_key`;
    programme-series duplicates use `program_key`; title near-duplicates are
    checked against a bounded recent window."""
    key = canonicalize_url(app_link)
    if key and _has_dedup_column(supabase):
        try:
            r = (
                supabase.table("opportunities")
                .select("id")
                .eq("dedup_key", key)
                .limit(1)
                .execute()
            )
            if r.data:
                return True
        except Exception:  # noqa: BLE001
            pass
    if organizer:
        pk = quality.normalize_program_key(title, organizer)
        if pk:
            try:
                r = (
                    supabase.table("opportunities")
                    .select("id")
                    .eq("program_key", pk)
                    .limit(1)
                    .execute()
                )
                if r.data:
                    return True
            except Exception:  # noqa: BLE001 - program_key migration not applied
                pass
    try:
        r = (
            supabase.table("opportunities")
            .select("title,application_link,program_key,organizer")
            .order("created_at", desc=True)
            .limit(500)
            .execute()
        )
    except Exception:  # noqa: BLE001 - extended columns missing
        try:
            r = (
                supabase.table("opportunities")
                .select("title,application_link")
                .order("created_at", desc=True)
                .limit(500)
                .execute()
            )
        except Exception:  # noqa: BLE001
            return False
    for row in (r.data or []):
        if _is_duplicate(row, title, app_link, organizer):
            return True
    return False


def sanitize_education_levels(val) -> list[str]:
    """Normalize to canonical education levels. Unknown stays [] (not All Levels)."""
    if not isinstance(val, list):
        return []
    levels: list[str] = []
    for v in val:
        canon = EDUCATION_LEVEL_CANON.get(str(v).strip().lower())
        if canon and canon not in levels:
            levels.append(canon)
    if not levels:
        return []
    if "All Levels" in levels:
        return ["All Levels"]
    return levels


# Common variants the model produces for the same country.
_COUNTRY_ALIASES = {
    "usa": "United States", "u.s.": "United States", "u.s.a.": "United States",
    "us": "United States", "united states of america": "United States",
    "america": "United States", "united states": "United States",
    "uk": "United Kingdom", "u.k.": "United Kingdom", "great britain": "United Kingdom",
    "britain": "United Kingdom", "england": "United Kingdom",
    "united kingdom": "United Kingdom",
    "uae": "United Arab Emirates", "u.a.e.": "United Arab Emirates",
    "south korea": "South Korea", "korea, south": "South Korea",
    "republic of korea": "South Korea", "north korea": "North Korea",
    "ivory coast": "Côte d'Ivoire", "cote d'ivoire": "Côte d'Ivoire",
    "côte d'ivoire": "Côte d'Ivoire",
    "drc": "Democratic Republic of the Congo", "dr congo": "Democratic Republic of the Congo",
    "democratic republic of congo": "Democratic Republic of the Congo",
    "republic of the congo": "Republic of the Congo",
    "türkiye": "Türkiye", "turkey": "Türkiye",
    "czech republic": "Czechia", "czechia": "Czechia",
    "russia": "Russia", "russian federation": "Russia",
    "viet nam": "Vietnam", "vietnam": "Vietnam",
    "global": "Global", "worldwide": "Global", "any": "Global", "all countries": "Global",
}


def sanitize_countries(val) -> list[str]:
    """Normalize country/nationality lists. Unknown stays [] (never Global)."""
    if not isinstance(val, list):
        return []
    out: list[str] = []
    for v in val:
        raw = re.sub(r"\s+", " ", str(v or "").strip())
        if not raw:
            continue
        low = raw.lower()
        if low in ("africa", "african countries", "sub-saharan africa", "sub saharan africa"):
            s = "Africa"
        elif low in ("developing countries", "developing country"):
            s = "Developing countries"
        else:
            s = _COUNTRY_ALIASES.get(low, raw)
        if s not in out:
            out.append(s)
    # "Global" already subsumes any country/regional list and mixed lists make
    # the eligibility display contradictory ("Global, United States"). If the
    # model really meant a restriction, the evidence/gate rejects it elsewhere.
    if "Global" in out:
        return ["Global"]
    return out


def _sanitize_gender(val) -> str:
    v = str(val or "any").strip().lower()
    if v in ("female", "women", "woman", "girls", "girl"):
        return "female"
    if v in ("male", "men", "man", "boys", "boy"):
        return "male"
    return "any"


def _sanitize_age(val):
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        n = int(val)
        return n if 10 <= n <= 80 else None
    try:
        n = int(float(str(val).strip()))
        return n if 10 <= n <= 80 else None
    except (TypeError, ValueError):
        return None


def sanitize_eligibility(e) -> dict:
    if not isinstance(e, dict):
        e = {}
    out: dict = {}
    for key, default in ELIGIBILITY_DEFAULTS.items():
        val = e.get(key, default)
        if key == "educationLevels":
            out[key] = sanitize_education_levels(val)
        elif key in ("countries", "nationalities"):
            out[key] = sanitize_countries(val)
        elif key == "gender":
            out[key] = _sanitize_gender(val)
        elif key in ("ageMin", "ageMax"):
            out[key] = _sanitize_age(val)
        elif key in ("notes", "institutionalRestrictions", "experienceRequirements", "otherLimitations"):
            items = val if isinstance(val, list) else ([val] if val else [])
            out[key] = [str(x).strip()[:400] for x in items if str(x or "").strip()][:10]
        elif key == "internationalAccepted":
            if isinstance(val, bool):
                out[key] = val
            elif isinstance(val, str) and val.strip().lower() in ("true", "yes"):
                out[key] = True
            elif isinstance(val, str) and val.strip().lower() in ("false", "no"):
                out[key] = False
            else:
                out[key] = None
        elif key == "accessibility":
            out[key] = str(val or "").strip()[:40]
        elif isinstance(default, list):
            out[key] = [str(x).strip() for x in val if str(x or "").strip()] if isinstance(val, list) else []
        else:
            out[key] = val if val is not None else default
    return out


OPP_COLUMNS = {
    "title", "organizer", "category", "match", "tags", "award", "award_icon", "summary",
    "deadline", "deadline_date", "deadline_status", "cycle_label", "days_left",
    "full_ride", "fly_in", "no_essay", "eligibility", "required_documents",
    "instructions", "application_link", "published", "status", "draft_reason",
    "dedup_key", "program_key", "evidence", "extraction_confidence", "verified_at",
    "last_checked_at", "source_url", "source_name", "next_recheck_at",
    "about", "benefits", "activities", "key_dates", "notes", "contact_email",
    "image_url", "image_alt", "image_source", "image_attribution", "image_status",
    "image_checked_at", "image_hash", "image_width", "image_height", "image_bytes",
    "image_format", "image_variants", "image_original_url", "organizer_logo_url",
    "logo_source",
}
NEW_DETAIL_COLUMNS = set(enrichment.DETAIL_SNAKE_KEYS)
OPTIONAL_OPP_COLUMNS = {
    "dedup_key", "organizer", "deadline_status", "cycle_label", "program_key",
    "status", "draft_reason", "evidence", "extraction_confidence", "verified_at",
    "last_checked_at", "source_url", "source_name", "next_recheck_at",
    "about", "benefits", "activities", "key_dates", "notes", "contact_email",
    "image_url", "image_alt", "image_source", "image_attribution", "image_status",
    "image_checked_at", "image_hash", "image_width", "image_height", "image_bytes",
    "image_format", "image_variants", "image_original_url", "organizer_logo_url",
    "logo_source",
}


# ---------------------------------------------------------------- schema validation
def _coerce_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, str):
        return [p.strip() for p in re.split(r"[,;]", v) if p.strip()]
    if isinstance(v, (list, tuple, set)):
        return [str(x).strip() for x in v if str(x).strip()]
    return []


def _coerce_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    return str(v).strip().lower() in ("1", "true", "yes", "y", "on")


def _parse_deadline(value) -> str | None:
    """Return an ISO YYYY-MM-DD deadline, or None for rolling/unknown."""
    if value is None:
        return None
    s = str(value).strip()
    if not s or re.search(r"rolling|ongoing|varies|not specified|n/?a", s, re.I):
        return None
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", s)
    if m:
        try:
            datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return m.group(0)
        except ValueError:
            return None
    for fmt in ("%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%d %B, %Y",
                "%d %b, %Y", "%B %d %Y", "%b %d %Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


if BaseModel is not None:

    class EligibilityIn(BaseModel):
        model_config = ConfigDict(extra="ignore")

        majors: list[str] = Field(default_factory=list)
        interests: list[str] = Field(default_factory=list)
        countries: list[str] = Field(default_factory=list)
        nationalities: list[str] = Field(default_factory=list)
        educationLevels: list[str] = Field(default_factory=list)
        gender: str = "any"
        ageMin: int | None = None
        ageMax: int | None = None
        notes: list[str] = Field(default_factory=list)
        institutionalRestrictions: list[str] = Field(default_factory=list)
        internationalAccepted: bool | None = None
        experienceRequirements: list[str] = Field(default_factory=list)
        otherLimitations: list[str] = Field(default_factory=list)
        accessibility: str = ""

        @field_validator("majors", "interests", "countries", "nationalities",
                         "educationLevels", "notes", "institutionalRestrictions",
                         "experienceRequirements", "otherLimitations", mode="before")
        @classmethod
        def _lists(cls, v):
            return _coerce_list(v)

        @field_validator("ageMin", "ageMax", mode="before")
        @classmethod
        def _ages(cls, v):
            return _sanitize_age(v)

    class OpportunityIn(BaseModel):
        model_config = ConfigDict(extra="ignore")

        title: str
        organizer: str = ""
        category: str = "Scholarship"
        tags: list[str] = Field(default_factory=list)
        award: str = ""
        award_icon: str = "workspace_premium"
        summary: str = ""
        deadline: str = "Rolling"
        deadline_date: str | None = None
        deadline_status: str = ""
        cycle_label: str = ""
        days_left: int | None = None
        full_ride: bool = False
        fly_in: bool = False
        no_essay: bool = False
        eligibility: EligibilityIn = Field(default_factory=EligibilityIn)
        required_documents: list[str] = Field(default_factory=list)
        instructions: str = ""
        application_link: str = ""
        evidence: dict = Field(default_factory=dict)
        extraction_confidence: int | None = None
        about: str = ""
        benefits: list[str] = Field(default_factory=list)
        activities: list[str] = Field(default_factory=list)
        key_dates: list[dict] = Field(default_factory=list)
        notes: list[str] = Field(default_factory=list)
        contact_email: str = ""
        funding_level: str = ""
        student_costs: list[str] = Field(default_factory=list)
        image_url: str = ""
        image_alt: str = ""
        image_source: str = ""
        organizer_logo_url: str = ""

        @field_validator("title")
        @classmethod
        def _title(cls, v):
            v = re.sub(r"\s+", " ", str(v or "")).strip()
            if not v:
                raise ValueError("title is required")
            return v[:300]

        @field_validator("category")
        @classmethod
        def _category(cls, v):
            v = re.sub(r"\s+", " ", str(v or "")).strip()
            return v[:60] or "Scholarship"

        @field_validator(
            "tags", "required_documents", "benefits", "activities", "notes",
            "student_costs", mode="before"
        )
        @classmethod
        def _lists(cls, v):
            return _coerce_list(v)

        @field_validator("key_dates", mode="before")
        @classmethod
        def _key_dates(cls, v):
            if isinstance(v, dict):
                return [v]
            if isinstance(v, (list, tuple)):
                return [dict(item) for item in v if isinstance(item, dict)]
            return []

        @field_validator("about", mode="before")
        @classmethod
        def _about(cls, v):
            return enrichment.sanitize_about(v)

        @field_validator("summary", mode="before")
        @classmethod
        def _summary(cls, v):
            return enrichment.sanitize_summary(v)

        @field_validator("instructions", mode="before")
        @classmethod
        def _instructions(cls, v):
            return str(v or "").strip()[:12000]

        @field_validator("organizer", mode="before")
        @classmethod
        def _organizer(cls, v):
            return enrichment.sanitize_provider_name(v)

        @field_validator("contact_email", mode="before")
        @classmethod
        def _contact_email(cls, v):
            return enrichment.sanitize_email(v)

        @field_validator("image_url", "organizer_logo_url", mode="before")
        @classmethod
        def _detail_urls(cls, v):
            return enrichment.sanitize_http_url(v)

        @field_validator("image_alt", mode="before")
        @classmethod
        def _image_alt(cls, v):
            return str(v or "").strip()[:300]

        @field_validator("image_source", mode="before")
        @classmethod
        def _image_source(cls, v):
            val = str(v or "").strip().lower()
            return val if val in ("official", "listing") else ""

        @field_validator("full_ride", "fly_in", "no_essay", mode="before")
        @classmethod
        def _bools(cls, v):
            return _coerce_bool(v)

        @field_validator("deadline_date", mode="before")
        @classmethod
        def _deadline(cls, v):
            return _parse_deadline(v)

        @field_validator(
            "award", "deadline", "award_icon", "cycle_label", "deadline_status",
            mode="before",
        )
        @classmethod
        def _text(cls, v):
            return str(v or "").strip()[:300]

        @field_validator("application_link", mode="before")
        @classmethod
        def _link(cls, v):
            return str(v or "").strip()[:2000]

        @field_validator("eligibility", mode="before")
        @classmethod
        def _elig(cls, v):
            return v if isinstance(v, dict) else {}

        @field_validator("evidence", mode="before")
        @classmethod
        def _evidence(cls, v):
            return v if isinstance(v, dict) else {}

        @field_validator("extraction_confidence", mode="before")
        @classmethod
        def _confidence(cls, v):
            if v is None or isinstance(v, bool):
                return None
            try:
                return max(0, min(100, int(float(v))))
            except (TypeError, ValueError):
                return None


def validate_opportunity(raw: dict) -> tuple[dict | None, str | None]:
    """Validate/coerce the model's extracted opportunity before it touches the DB."""
    if not isinstance(raw, dict):
        return None, "opportunity is not an object"
    if BaseModel is None:  # pragma: no cover - pydantic is a requirement
        opp = quality.apply_value_led_title(dict(raw))
        opp = enrichment.sanitize_detail_fields(opp)
        opp.update(enrichment.derive_detail_fields(opp))
        return opp, None
    try:
        model = OpportunityIn(**raw)
    except ValidationError as exc:
        err = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(p) for p in err.get("loc", []))
        return None, f"schema {loc}: {err.get('msg', 'invalid')}"[:200]

    opp = model.model_dump()
    raw_summary = str(raw.get("summary") or "")
    raw_about = str(raw.get("about") or "")
    raw_instructions = str(raw.get("instructions") or "")
    opp["eligibility"] = sanitize_eligibility(opp.get("eligibility"))
    opp["summary"] = enrichment.sanitize_summary(opp.get("summary"))
    opp["instructions"] = str(opp.get("instructions") or "")[:12000]
    opp["organizer"] = enrichment.sanitize_provider_name(opp.get("organizer"))
    opp["published"] = False
    opp["deadline_status"] = str(opp.get("deadline_status") or "").strip().lower()[:20]
    ev_meta = dict(opp.get("evidence") or {}) if isinstance(opp.get("evidence"), dict) else {}
    if (
        enrichment.is_incomplete_description(raw_summary)
        or enrichment.is_incomplete_description(raw_about)
        or re.search(r"(?:\.\.\.|…)\s*$", raw_instructions.strip())
    ):
        ev_meta["description_truncated"] = True
    opp["evidence"] = ev_meta
    opp = quality.apply_value_led_title(opp)
    opp = enrichment.sanitize_detail_fields(opp)
    opp.update(enrichment.derive_detail_fields(opp))

    # days_left is always computed in Python from deadline_date, never trusted
    # from the LLM. Rolling/undated rows have no computed days_left.
    if opp.get("deadline_date"):
        try:
            due = datetime.date.fromisoformat(opp["deadline_date"])
            opp["days_left"] = max((due - datetime.date.fromisoformat(today_utc())).days, 0)
        except ValueError:
            opp["deadline_date"] = None
            opp["days_left"] = None
    else:
        opp["days_left"] = None
    return opp, None


def compute_priority(opp: dict) -> int:
    """Priority score stored in `match` (0-99). Fully-funded opportunities open to
    Africans / globally rank highest; partially-funded next; fee-based, unfunded, or
    US-only / Europe-only rank lowest."""
    elig = opp.get("eligibility") or {}
    scope = " ".join(
        str(c).lower()
        for c in (list(elig.get("countries") or []) + list(elig.get("nationalities") or []))
    )
    text = ((opp.get("award") or "") + " " + (opp.get("summary") or "")).lower()
    full_ride = bool(opp.get("full_ride"))

    score = 65
    # Funding tier: fully funded > partially funded > other.
    if full_ride:
        score += 25
    elif re.search(r"partial|stipend|tuition|portion|co-?fund|contribution|top-?up", text):
        score += 8
    else:
        score -= 6

    # Reach: Global / African-eligible ranks above US-only or Europe-only.
    afr = r"africa|niger|kenya|ghana|cameroon|rwanda|uganda|tanzania|zambia|malawi|ethiopia|egypt|morocco|sub-?saharan|developing|low-income"
    open_global = bool(re.search(r"global|worldwide|any country|all countries", scope))
    african = bool(re.search(afr, scope))
    us_only = bool(re.search(r"united states|u\.s\.|\busa\b|america", scope)) and not (open_global or african)
    eu_only = bool(re.search(r"europe", scope)) and not (open_global or african)
    if open_global or african:
        score += 10
    elif us_only:
        score -= 20
    elif eu_only:
        score -= 12

    # Application/registration fee or self-funded -> deprioritise.
    if re.search(r"application fee|registration fee|self-?funded|ticket|purchase", text) and not full_ride:
        score -= 8

    return max(35, min(99, score))


def should_auto_publish(opp: dict) -> bool:
    """Automated review decision: publish verified, currently-open listings.

    There is no mandatory human review gate. A row is published automatically
    when it is open to African/global applicants (priority >=
    AUTO_PUBLISH_MIN_MATCH, default 75), has stated countries and study levels,
    a live official application link, a fixed future deadline with verified
    verbatim evidence OR a rolling cycle with verified currently-open evidence,
    and every critical claim quote matched the page. A `full_ride` claim must
    also be substantiated by all four coverage types. Everything else stays a
    draft (shown first in Admin) for optional spot-checks.

    Disable with AUTO_PUBLISH=0; tune with AUTO_PUBLISH_MIN_MATCH.
    """
    if os.getenv("AUTO_PUBLISH", "1").strip() == "0":
        return False
    try:
        threshold = int(os.getenv("AUTO_PUBLISH_MIN_MATCH", "75"))
    except ValueError:
        threshold = 75
    if int(opp.get("match") or 0) < threshold:
        return False
    status = str(opp.get("deadline_status") or "").strip().lower()
    deadline = str(opp.get("deadline_date") or "").strip()
    if status == "fixed":
        if not deadline or deadline < today_utc():
            return False
    elif status == "rolling":
        # Verified `open_status` evidence below replaces a fixed deadline.
        if deadline and deadline < today_utc():
            return False
    else:
        return False
    link = opp.get("application_link") or ""
    if not link or is_aggregator(link) or is_known_hub(link):
        return False
    if not enrichment.sanitize_provider_name(opp.get("organizer")):
        return False
    if enrichment.is_truncated_description(opp):
        return False
    # Unknown eligibility must not auto-publish: a model must extract what the
    # provider actually says about who can apply and at what study level.
    elig = opp.get("eligibility") or {}
    if not elig.get("countries") or not elig.get("educationLevels"):
        return False
    # Every critical claim needs a quote that matched the official page.
    ev_ok, _missing = quality.evidence_status(opp.get("evidence"), status)
    if not ev_ok:
        return False
    if opp.get("full_ride") and not quality.funding_claim_ok(opp):
        return False
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    screen = ev.get("eligibility_screen") if isinstance(ev.get("eligibility_screen"), dict) else None
    if screen is None:
        screen = quality.screen_eligibility(opp)
    if screen.get("decision") in ("excluded", "unclear"):
        return False
    fund = ev.get("funding_assessment") if isinstance(ev.get("funding_assessment"), dict) else None
    if fund is None:
        fund = quality.assess_funding(opp)
    if fund.get("decision") in ("excluded", "unclear"):
        return False
    return True


def should_publish_final(opp: dict, signals: dict | None = None,
                         audit_verdict: str | None = None,
                         flags: dict | None = None) -> bool:
    """Two-tier auto-publish policy (2026-12-30).

    Publish immediately when there are **0 hard flags and fewer than 3 soft
    flags** and the deadline has not passed. Hard flags (1 is enough to hold):
      * ``upfront_payment_required`` — genuine pay-to-apply trap;
      * ``broken_or_missing_website`` — dead/suspicious/no official page;
      * ``possible_cancellation`` — explicit cancellation/postponement signal.
    Soft flags (hold only when 3+ fire together):
      ``no_track_record``, ``no_social_media``, ``unaffiliated_org``.

    Existing eligibility/funding exclusions and unsubstantiated full_ride
    claims remain policy gates (never auto-publish those). ``signals`` accepts
    either a new policy-flags dict or the legacy skepticism dict for backward
    compatibility with existing callers/tests.
    """
    if os.getenv("AUTO_PUBLISH", "1").strip() == "0":
        return False
    if not isinstance(flags, dict):
        legacy = signals if isinstance(signals, dict) else {}
        if isinstance(legacy.get("hard_flags"), list) or isinstance(legacy.get("soft_flags"), list):
            flags = legacy
        else:
            flags = quality.assess_publication_flags(
                opp, "", links=[], source="",
                listing_url=str(opp.get("source_url") or ""),
                source_url=str(opp.get("source_url") or ""),
            )
            if legacy:
                if legacy.get("money_before_access"):
                    flags.setdefault("hard_flags", [])
                    if "upfront_payment_required" not in flags["hard_flags"]:
                        flags["hard_flags"].append("upfront_payment_required")
                if legacy.get("crafty_website"):
                    flags.setdefault("hard_flags", [])
                    if "broken_or_missing_website" not in flags["hard_flags"]:
                        flags["hard_flags"].append("broken_or_missing_website")
                for old_key, new_key in (
                    ("no_social_media", "no_social_media"),
                    ("no_track_record", "no_track_record"),
                ):
                    if legacy.get(old_key):
                        flags.setdefault("soft_flags", [])
                        if new_key not in flags["soft_flags"]:
                            flags["soft_flags"].append(new_key)
                flags["status"] = (
                    "draft" if (
                        flags.get("hard_flags")
                        or flags.get("policy_flags")
                        or len(flags.get("soft_flags") or []) >= quality.SOFT_FLAG_THRESHOLD
                        or flags.get("expired")
                    ) else "live"
                )
                flags["publish"] = flags["status"] == "live"
    if flags.get("expired") or flags.get("status") in ("expired", "archived"):
        return False
    if flags.get("hard_flags"):
        return False
    if len(flags.get("soft_flags") or []) >= quality.SOFT_FLAG_THRESHOLD:
        return False
    if flags.get("policy_flags"):
        return False
    # Eligibility/accessibility screening: institution-restricted and modest
    # partial scholarships are excluded; unclear eligibility stays a draft.
    ev = opp.get("evidence") if isinstance(opp.get("evidence"), dict) else {}
    screen = ev.get("eligibility_screen") if isinstance(ev.get("eligibility_screen"), dict) else None
    if screen is None:
        screen = quality.screen_eligibility(opp)
    if screen.get("decision") in ("excluded", "unclear"):
        return False
    fund = ev.get("funding_assessment") if isinstance(ev.get("funding_assessment"), dict) else None
    if fund is None:
        fund = quality.assess_funding(opp)
    if fund.get("decision") in ("excluded", "unclear"):
        return False
    return True


def _schema_column_error(message: str) -> bool:
    low = str(message or "").lower()
    if "duplicate key" in low or "23505" in low:
        return False
    if "schema cache" in low:
        return True
    if "could not find the" in low or "unknown column" in low:
        return True
    if "column" in low and ("does not exist" in low or "not exist" in low or "not found" in low):
        return True
    return any(col in low for col in OPTIONAL_OPP_COLUMNS) and "column" in low


def _columns_named_in_error(message: str, candidates) -> set[str]:
    low = str(message or "").lower()
    found: set[str] = set()
    for col in candidates:
        if re.search(rf"(?<![a-z0-9_]){re.escape(col.lower())}(?![a-z0-9_])", low):
            found.add(col)
    return found


def prepare_fallback_insert_row(row: dict, missing_columns) -> tuple[dict, set[str]]:
    """Build a schema-compatible fallback insert row.

    Only strips columns that are missing/optional, keeps required v2 columns,
    and when any of the new detail columns had to be dropped it writes the
    camelCase detail bridge into ``evidence.detail`` so the frontend can still
    read the detail content before the migration is applied.
    """
    current = dict(row)
    missing = set(missing_columns or ())
    removable = NEW_DETAIL_COLUMNS | OPTIONAL_OPP_COLUMNS
    removed: set[str] = set()
    if missing & NEW_DETAIL_COLUMNS:
        # All detail columns ship in one migration; if one is absent, strip
        # the whole new group so a schema-cache lag can't fail again per column.
        missing = set(missing) | NEW_DETAIL_COLUMNS
    for col in missing:
        if col in removable and col in current:
            current.pop(col, None)
            removed.add(col)
    if removed & NEW_DETAIL_COLUMNS:
        detail = enrichment.detail_from_fields(row)
        current["evidence"] = enrichment.merge_detail_into_evidence(
            current.get("evidence", row.get("evidence")), detail
        )
    return current, removed


def insert_opportunity(supabase, opp: dict, force_draft: bool = False,
                       publish_decision: bool | None = None) -> str:
    opp = dict(opp)
    opp = quality.apply_value_led_title(opp)
    opp = enrichment.sanitize_detail_fields(opp)
    opp.update(enrichment.derive_detail_fields(opp))
    opp["eligibility"] = sanitize_eligibility(opp.get("eligibility"))
    opp["match"] = compute_priority(opp)  # priority: fully-funded + African/global first
    # Automated review decides published vs draft after evidence/cycle gates.
    # `force_draft` is used by the batched-audit pipeline: verified rows land as
    # drafts until the separate Groq audit pass approves and publishes them.
    opp["dedup_key"] = canonicalize_url(opp.get("application_link") or "")
    # Normalize deadline_date to YYYY-MM-DD or None (rolling = None).
    dd = opp.get("deadline_date")
    if dd is not None and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(dd).strip()):
        dd = None
    opp["deadline_date"] = str(dd).strip() if dd else None
    # Keep only real columns — models sometimes add stray top-level keys (e.g. a
    # flattened eligibility field) that would otherwise break the insert.
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    now_iso = now_dt.isoformat()
    opp["last_checked_at"] = now_iso
    if force_draft:
        published = False
    elif publish_decision is not None:
        published = bool(publish_decision)
    else:
        published = should_auto_publish(opp)
    # Final safety gate: never publish without verified provider, official URL,
    # valid deadline or complete description.
    review_meta = ((opp.get("evidence") or {}).get("review") or {}) if isinstance(opp.get("evidence"), dict) else {}
    missing_provider = not enrichment.sanitize_provider_name(opp.get("organizer"))
    missing_url = (
        not str(opp.get("application_link") or "").startswith(("http://", "https://"))
        or is_aggregator(opp.get("application_link") or "")
        or is_known_hub(opp.get("application_link") or "")
    )
    truncated = enrichment.is_truncated_description(opp)
    dstatus = str(opp.get("deadline_status") or "").strip().lower()
    dd = str(opp.get("deadline_date") or "").strip()
    valid_deadline = bool(
        (dstatus == "fixed" and re.match(r"^\d{4}-\d{2}-\d{2}$", dd) and dd >= today_utc())
        or dstatus == "rolling"
    )
    if published and (missing_provider or missing_url or truncated or not valid_deadline):
        published = False
        review_meta = dict(review_meta) if isinstance(review_meta, dict) else {}
        reasons = list(review_meta.get("draft_reasons") or [])
        if missing_provider and "missing_provider" not in reasons:
            reasons.append("missing_provider")
        if missing_url and "missing_official_url" not in reasons:
            reasons.append("missing_official_url")
        if truncated and "truncated_description" not in reasons:
            reasons.append("truncated_description")
        if not valid_deadline and "missing_deadline" not in reasons:
            reasons.append("missing_deadline")
        review_meta["status"] = "draft"
        review_meta["draft_reasons"] = reasons
        review_meta.setdefault("explanation", "; ".join(r.replace("_", " ") for r in reasons)[:500])
        ev = dict(opp.get("evidence") or {}) if isinstance(opp.get("evidence"), dict) else {}
        ev["review"] = review_meta
        opp["evidence"] = ev
    opp["published"] = published
    if published:
        opp["status"] = "published"
        opp["draft_reason"] = ""
        opp["verified_at"] = now_iso
    else:
        review_status = str(review_meta.get("status") or "").strip().lower() if isinstance(review_meta, dict) else ""
        opp["status"] = review_status if review_status in ("expired", "archived") else "draft"
        reasons = list(review_meta.get("draft_reasons") or []) if isinstance(review_meta, dict) else []
        opp["draft_reason"] = (
            ",".join(str(r) for r in reasons)[:300]
            or str(review_meta.get("explanation") or "")[:300]
            if isinstance(review_meta, dict) else ""
        )
    recheck_days = 7 if str(opp.get("deadline_status") or "").lower() == "rolling" else 14
    opp["next_recheck_at"] = (now_dt + datetime.timedelta(days=recheck_days)).isoformat()
    row = {k: v for k, v in opp.items() if k in OPP_COLUMNS}
    # Do not duplicate the detail columns inside evidence.detail on normal
    # inserts: that bridge roughly doubles the row payload and made legacy
    # clients exceed their localStorage quota. `prepare_fallback_insert_row`
    # still writes the bridge when the detail columns are missing from the DB.
    if isinstance(row.get("evidence"), dict):
        row["evidence"] = {k: v for k, v in row["evidence"].items() if k != "detail"}
    current = dict(row)
    last_exc: Exception | None = None
    for _attempt in range(5):
        try:
            res = supabase.table("opportunities").insert(current).execute()
            break
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            low = msg.lower()
            if "duplicate key" in low or "23505" in low:
                raise DuplicateOpportunity("duplicate dedup_key/program_key") from exc
            if not _schema_column_error(msg):
                raise
            last_exc = exc
            named = _columns_named_in_error(msg, set(OPP_COLUMNS) | set(OPTIONAL_OPP_COLUMNS))
            missing = named or set(NEW_DETAIL_COLUMNS)
            fallback, removed = prepare_fallback_insert_row(current, missing)
            if not removed:
                raise
            global _DEDUP_COLUMN_OK
            if "dedup_key" in removed:
                _DEDUP_COLUMN_OK = False
            current = fallback
    else:
        raise last_exc if last_exc is not None else RuntimeError("insert failed")
    if not res.data:
        raise RuntimeError(f"insert returned no rows: {res}")
    return res.data[0]["id"]


def _safe_http_link(value) -> str:
    """Keep only http(s) links from model output (blocks javascript:/data:)."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    if not re.match(r"^https?://", raw, re.I):
        return ""
    return raw[:2000]


def _safe_session_date(value) -> str:
    raw = str(value or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        return ""
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        return ""
    return raw


def session_rows(opp_id: str, sessions) -> list[dict]:
    rows = []
    for s in sessions or []:
        if not isinstance(s, dict) or not s.get("title"):
            continue
        title = re.sub(r"\s+", " ", str(s.get("title", ""))).strip()[:300]
        if not title:
            continue
        rows.append({
            "opportunity_id": opp_id,
            "title": title,
            "session_date": _safe_session_date(s.get("session_date")),
            "session_time": re.sub(r"\s+", " ", str(s.get("session_time", ""))).strip()[:120],
            "registration_link": _safe_http_link(s.get("registration_link")),
        })
    return rows


def insert_info_sessions(supabase, opp_id: str, sessions) -> int:
    rows = session_rows(opp_id, sessions)
    if not rows:
        return 0
    supabase.table("info_sessions").insert(rows).execute()
    return len(rows)


def insert_new_sessions(supabase, opp_id: str, sessions) -> int:
    """Insert only info sessions not already present (dedup by title + date)."""
    res = (
        supabase.table("info_sessions")
        .select("title,session_date")
        .eq("opportunity_id", opp_id)
        .execute()
    )
    existing = {(r.get("title", "").strip().lower(), r.get("session_date", "")) for r in (res.data or [])}
    rows = [
        r for r in session_rows(opp_id, sessions)
        if (r["title"].lower(), r["session_date"]) not in existing
    ]
    if not rows:
        return 0
    supabase.table("info_sessions").insert(rows).execute()
    return len(rows)


# ------------------------------------------------------------ expiration cleanup
def cleanup(supabase) -> None:
    """Delete past info sessions, unpublish expired opportunities, and delete
    unpublished drafts that are more than 7 days past their deadline."""
    today = today_utc()  # YYYY-MM-DD (UTC)
    cutoff = (
        datetime.datetime.now(datetime.timezone.utc).date()
        - datetime.timedelta(days=7)
    ).isoformat()
    log("Cleanup: removing past info sessions and expiring past opportunities")

    try:
        res = supabase.table("info_sessions").delete().lt("session_date", today).execute()
        n = len(res.data or [])
        if n:
            log(f"  deleted {n} past info session(s)")
    except Exception as exc:  # noqa: BLE001
        log(f"  info_sessions cleanup error: {exc}")

    log(
        "  If not run yet, add the deadline column in Supabase:\n"
        "    alter table public.opportunities add column if not exists deadline_date text;"
    )
    # Expire anything past its deadline: keep rows for archive/history, set
    # published=false, and store status="expired" in evidence.review.
    try:
        res = (
            supabase.table("opportunities")
            .select("id,published,deadline_date,evidence")
            .lt("deadline_date", today)
            .execute()
        )
        expired_rows = res.data or []
        n = 0
        for row in expired_rows:
            ev = dict(row.get("evidence") or {}) if isinstance(row.get("evidence"), dict) else {}
            review = quality.expired_review_metadata(row, today)
            if row.get("published") is False and (ev.get("review") or {}).get("status") == "expired":
                continue
            ev["review"] = review
            patch = {
                "published": False,
                "status": "expired",
                "draft_reason": "deadline_passed",
                "evidence": ev,
                "next_recheck_at": None,
            }
            try:
                supabase.table("opportunities").update(patch).eq("id", row["id"]).execute()
            except Exception:  # noqa: BLE001 - status columns may be pending migration
                patch.pop("status", None)
                patch.pop("draft_reason", None)
                supabase.table("opportunities").update(patch).eq("id", row["id"]).execute()
            n += 1
        if n:
            log(f"  marked {n} expired opportunity/opportunities (status=expired)")
    except Exception as exc:  # noqa: BLE001
        log(f"  opportunities expiration error (deadline_date column missing?): {exc}")

    # Previously stale drafts were deleted; keep them archived/expired instead so
    # Admin can audit/restore without losing saved items or foreign keys.
    _ = cutoff


# -------------------------------------------------------------------------- main
def main() -> None:
    """Entry point: delegate to the split discovery/vetting/audit pipeline."""
    from pipeline import cli
    cli()


if __name__ == "__main__":
    main()
