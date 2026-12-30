"""Shared URL / title / source classification helpers for the Eureka scraper.

This module is intentionally dependency-light (stdlib only) so adapters, the
state store and the vetter can all agree on what counts as a canonical URL,
an aggregator, a known umbrella hub, or a plausible programme page.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlsplit, urlunsplit

# Domains we never treat as the "official" application host (social, CMS/blogging
# platforms, analytics hosts, and generic footers that show up in RSS posts).
BLOCKED_DOMAINS = (
    "facebook.com", "twitter.com", "x.com", "instagram.com", "linkedin.com",
    "youtube.com", "youtu.be", "t.me", "wa.me", "whatsapp.com", "google.com",
    "drive.google.com", "docs.google.com", "pinterest.com", "reddit.com",
    "wordpress.org", "wordpress.com", "medium.com", "blogger.com", "wix.com",
    "squarespace.com", "weebly.com", "tumblr.com", "gravatar.com",
    "cloudflare.com", "cloudflareinsights.com",
    "jquery.com", "googletagmanager.com", "google-analytics.com", "googleapis.com",
    "fonts.googleapis.com", "fonts.gstatic.com", "gstatic.com", "doubleclick.net",
    "wp.com", "jetpack", "addthis.com", "sharethis.com",
    "gmpg.org", "w3.org", "w3c.org", "schema.org", "purl.org", "creativecommons.org",
    "feedburner.com", "feedpress.me", "feedsportal.com", "rssboard.org",
    "tiktok.com", "threads.net", "discord.gg", "snapchat.com", "telegram.org",
    "googlesyndication.com", "pagead2.googlesyndication.com",
    "emailoctopus.com", "mailchimp.com", "hubspot.com", "zoom.us", "eventbrite.com",
    "bbb.org", "moodle.", "studentaid.gov", "fastweb.com", "niche.com",
)

# Opportunity blog/aggregator domains. When a discovery result lands on one of
# these we resolve it through to the real official host (or unpack its posts)
# instead of storing the blog URL as the application link.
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
    "edukateafrica.com",
    # Directories/roundup sites surfaced by search (resolve through to the host).
    "nexeaapp.com", "scholarships.com", "applykite.com", "mindshipglobal.com",
    "bold.org", "fastweb.com", "niche.com",
    "kaistscholarship.com", "edu-live.com", "scholarsregion.com",
    "scholarshipspace.org", "scholarshipca.com", "scholarshipowl.com",
    "cappex.com", "scholarshipmonkey.com", "scholarshipbuddy.com",
    "scholarships.co.zw", "scholarshipscentral.com", "fofyk.com",
    "brightscholarship.com", "scholarshipinfocenter.com", "uninewsletter.com",
    "research.com", "usnews.com", "extern.com", "scholarships360.org",
    "youthopportunitieshub.com", "scholarshipportal.com", "studyportals.com",
    "findamasters.com", "findaphd.com", "mastersportal.com", "phdportal.com",
    "bachelorsportal.com", "scholarshipdb.net", "scholarshippositions.com",
    "scholarshipdesk.com", "opportunityportal.com", "opportunitiesafrica.com",
    "opportunityspots.com", "opportunitylist.com", "menterprise.africa",
    "opportunities-x.com", "scholarlink.net",
    # Multi-opportunity youth platforms where the application link lives on the
    # provider's own external URL.
    "yoma.world", "yoma.org",
)

KNOWN_HUBS = (
    "mastercardfdn.org/all/scholars",
)

_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "utm_name", "utm_cid", "utm_reader", "utm_referrer", "utm_social", "utm_brand",
    "fbclid", "gclid", "dclid", "msclkid", "yclid", "mc_cid", "mc_eid", "igshid",
    "ref", "referrer", "referer", "source", "src", "trk", "trkCampaign", "sc_cid",
    "_ga", "_gl", "gbraid", "wbraid", "spm", "share",
}

_ASSET_EXT_RE = re.compile(
    r"(?i)\.(css|js|mjs|ico|png|jpe?g|gif|svg|webp|woff2?|ttf|zip|exe|docx?|xlsx?|pptx?)$"
)
_AGG_JUNK_RE = re.compile(
    r"(?i)(\.css|\.js(\?|$)|\.woff2?|\.png|\.jpe?g|\.gif|\.svg|\.xml|\.ico|"
    r"/feed/?|/page/\d|/category/|/tag/|/author/|/wp-content/|/wp-includes/|"
    r"\?ver=|#|mailto:|/comment|/amp/?)"
)
_HARD_NAV_PATH_RE = re.compile(
    r"(?i)(/calendar|/societies|/places|/support|/representation|/shop|/library|"
    r"/wiki|/health|/about|/contact|/faq|/login|/signin|/signup|/register|"
    r"/privacy|/terms|/cookies|/search|/sitemap|/staff|/alumni|/giving|/press|"
    r"/media|/podcast|/video|/gallery|/directory)"
)
_SOFT_NAV_PATH_RE = re.compile(r"(?i)(/news|/blog|/events?|/careers?)")
_PROGRAM_HINT_RE = re.compile(
    r"(?i)(scholarship|scholar|fellow|stipend|studentship|bursar|grant|award|"
    r"internship|apply|application|opportunit|fund|programme|program|course|"
    r"degree|study|admission|tuition|aid|cohort|vacanc|conference|summit|"
    r"competition|contest|training|workshop|volunteer|call[-_]for)"
)
_FUNDING_HINT_RE = re.compile(
    r"(?i)(scholarship|scholar|fellow|stipend|studentship|bursar|grant|award|"
    r"financial-?aid|fund|apply|application|opportunit)"
)
_OPPORTUNITY_HINT_RE = re.compile(
    r"(?i)(scholarship|scholar|fellow|stipend|studentship|bursar|grant|award|"
    r"financial-?aid|fund|apply|application|opportunit|internship|conference|"
    r"summit|competition|contest|cohort|programme|program|training|workshop|"
    r"volunteer|call[-_]for|vacanc|job)"
)


def canonicalize_url(u: str) -> str:
    """Stable canonical form used for duplicate detection.

    Normalises scheme/host, drops fragments and tracking params, sorts remaining
    query params, and removes trailing slashes/index files.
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


def normalize_title(t: str) -> str:
    if not t:
        return ""
    import quality

    t = quality.strip_value_prefix(t).lower()
    t = re.sub(r"[\s\|\-\u2022\u00b7]+", " ", t)
    t = re.sub(r"[^\w ]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def host_of(url: str) -> str:
    host = urlparse(url or "").netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def is_aggregator(url: str) -> bool:
    dom = urlparse(url or "").netloc.lower().replace("www.", "").split(":")[0]
    if not dom:
        return False
    for a in AGGREGATOR_DOMAINS:
        a = a.lower().strip(".")
        if "." not in a:
            continue
        if dom == a or dom.endswith("." + a):
            return True
    return False


def is_known_hub(url: str) -> bool:
    nu = normalize_url(url)
    return any(h in nu for h in KNOWN_HUBS)


def is_program_url(url: str, anchor_text: str = "") -> bool:
    """True when a URL plausibly points at a single programme/application page.

    `/news/`, `/blog/`, `/events/` and `/careers/` are allowed when the path,
    query or anchor text carries an opportunity/funding hint (e.g.
    `/news/2027-fellowship-call`, `/blog/daad-scholarship-guide`, `/cohort-7`).
    """
    if not url or not str(url).startswith(("http://", "https://")):
        return False
    parsed = urlparse(url)
    dom = parsed.netloc.lower().replace("www.", "")
    if not dom or any(b in dom for b in BLOCKED_DOMAINS):
        return False
    if dom.startswith(("wiki.", "docs.", "help.", "support.", "shop.", "store.",
                       "library.", "static.")):
        return False
    path = parsed.path or "/"
    if _ASSET_EXT_RE.search(path) or _AGG_JUNK_RE.search(url):
        return False
    if path.rstrip("/") in ("", "/", "/index.html", "/index.php", "/en", "/home"):
        return False
    if _HARD_NAV_PATH_RE.search(path):
        return False
    haystack = " ".join((path, parsed.query, anchor_text or ""))
    hint_source = haystack
    if _SOFT_NAV_PATH_RE.search(path):
        # News/blog/event pages are only kept when the slug or anchor clearly
        # advertises a funding/opportunity/call-for-applications page.
        return bool(_OPPORTUNITY_HINT_RE.search(hint_source))
    if _PROGRAM_HINT_RE.search(haystack):
        return True
    if anchor_text and _FUNDING_HINT_RE.search(anchor_text):
        return True
    return False


def is_discoverable_url(url: str, anchor_text: str = "") -> bool:
    """Slightly broader discovery gate that also accepts aggregator posts/listings
    (which the vet stage unpacks into official links)."""
    if not url or not str(url).startswith(("http://", "https://")):
        return False
    if is_program_url(url, anchor_text):
        return True
    parsed = urlparse(url)
    low_path = (parsed.path or "").lower()
    if is_aggregator(url):
        if _AGG_JUNK_RE.search(url) or _HARD_NAV_PATH_RE.search(low_path):
            return False
        if re.search(r"/\d{4}/\d{1,2}(/\d{1,2})?/", low_path):
            return True
        if _OPPORTUNITY_HINT_RE.search(low_path + " " + (anchor_text or "")):
            return True
    return False


def external_links(base_url: str, links: list[str]) -> list[str]:
    dom = host_of(base_url)
    out: list[str] = []
    for lnk in links or []:
        if not lnk or not str(lnk).startswith("http"):
            continue
        d = host_of(lnk)
        if not d or d == dom or any(b in d for b in BLOCKED_DOMAINS):
            continue
        out.append(lnk)
    return list(dict.fromkeys(out))


def _official_score(url: str) -> float:
    parsed = urlparse(url)
    dom = parsed.netloc.lower()
    path = parsed.path.lower()
    score = 0.0
    if dom.endswith((".edu", ".gov")):
        score += 6
    elif dom.endswith((".org", ".ac.uk", ".ac.nz", ".ac.za", ".edu.au", ".ac.ke", ".ac.ug")):
        score += 3
    if re.search(r"scholarship|fellow|funding|financial-?aid|bursar|studentship|award|grant|apply|opportunit", path):
        score += 5
    if re.search(r"programme|/program|admission|/mba|/msc|/phd|/undergrad|/graduate|/about|/contact|/news|/blog|/event|/podcast", path):
        score -= 4
    score += min(len([p for p in path.split("/") if p]), 4) * 0.5
    return score


def resolve_official_link(post_url: str, links: list[str]) -> str | None:
    """Pick the most specific official page from candidate links, no network."""
    clean = [
        c for c in (links or [])
        if c and str(c).startswith("http") and not is_aggregator(c) and not is_known_hub(c)
        and not any(b in host_of(c) for b in BLOCKED_DOMAINS)
    ]
    if not clean:
        return None
    # Prefer external hosts for aggregator posts; if all links are same-host,
    # fall back to same-domain programme links (official hub unpacking).
    ext = external_links(post_url, clean)
    pool = ext or [c for c in clean if host_of(c) == host_of(post_url)]
    if not pool:
        pool = clean
    return max(pool, key=_official_score)


# Sitemap / listing scoring helpers -----------------------------------------
_STRONG_SITEMAP_RE = re.compile(
    r"scholarship|fellowship|studentship|bursar|grant|award|apply|application|"
    r"opportunit|internship|conference|summit|competition|contest|cohort|"
    r"workshop|volunteer|vacanc",
    re.I,
)
_FUNDING_SITEMAP_RE = re.compile(
    r"scholarship|fellowship|studentship|bursar|grant|award|fund|financial-?aid", re.I
)
_DATED_URL_RE = re.compile(r"/20(2[6-9])")
_OLD_YEAR_RE = re.compile(r"/20(1\d|2[0-5])/")
_NOISE_URL_RE = re.compile(
    r"/(winners?|recipients?|meet-the|celebrat|profiles?|class-of|scholar-network|"
    r"guide|fair|stories|article|podcast|alumni|donors?|about|contact|faq|"
    r"frequently-asked)/", re.I
)


def score_sitemap_url(url: str) -> int:
    score = 0
    if _DATED_URL_RE.search(url):
        score += 3
    if _FUNDING_SITEMAP_RE.search(url):
        score += 2
    if re.search(r"apply|application", url, re.I):
        score += 2
    if _STRONG_SITEMAP_RE.search(url):
        score += 1
    return score


def looks_like_sitemap_candidate(url: str) -> bool:
    if not url or not str(url).startswith("http"):
        return False
    if _OLD_YEAR_RE.search(url) or _NOISE_URL_RE.search(url):
        return False
    if not _STRONG_SITEMAP_RE.search(url):
        return False
    if is_aggregator(url) or is_known_hub(url):
        return False
    return is_program_url(url)
