"""Official opportunity imagery pipeline (100% free, no paid APIs).

Every scraped opportunity gets a crisp, uniform 16:9 card picture:

  1. official page hero   (og:image / twitter:image / JSON-LD / largest content img)
  2. official org logo    (SVG > apple-touch/manifest/JSON-LD/header logo > icon > favicon)
     rendered deterministically into a clean brand-matched logo card (SVG)
  3. free stock photo     (Pexels when PEXELS_API_KEY is set, otherwise the free
                           Wikimedia Commons API — thematic HD photos with credit)
  4. zero-network card    (deterministic SVG with category icon + 2-letter monogram)

Hero photos are validated for real pixel dimensions, smart-cropped to 16:9 and
stored as responsive WebP variants (480/800/1200w, never upscaled). Logos and
fallback cards are stored as crisp SVGs. Storage is the existing free Supabase
Storage tier (bucket ``opportunity-media``) or a local public directory; when
storage is unavailable the SVG card is embedded as a safe data URL so a card
picture still exists.

All network access goes through the scraper's SSRF guard (``webfetch``) with
timeouts, browser-like headers and download size caps. Nothing here raises on
bad networks: every failure lands on the next tier of the fallback chain.
"""

from __future__ import annotations

import base64
import colorsys
import datetime
import hashlib
import io
import json
import math
import os
import re
import threading
import time
import warnings
from dataclasses import dataclass, field
from html import escape as html_escape
from urllib.parse import quote, urljoin, urlparse
from xml.sax.saxutils import escape as xml_escape

import requests
from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

try:
    import lxml.html as lxml_html
except Exception:  # pragma: no cover
    lxml_html = None

try:
    from lxml import etree as lxml_etree
except Exception:  # pragma: no cover
    lxml_etree = None

import url_utils
import webfetch

# --------------------------------------------------------------------- constants
DEFAULT_UA = webfetch.DEFAULT_UA
MIN_HERO_WIDTH = 600
MIN_HERO_HEIGHT = 315
IDEAL_HERO_WIDTH = 1200
IDEAL_HERO_HEIGHT = 630
HERO_ASPECT_MIN = 1.1
HERO_ASPECT_MAX = 2.6
TARGET_ASPECT = 16 / 9
TARGET_WIDTH = 1200
TARGET_HEIGHT = 675
VARIANT_WIDTHS = (480, 800, 1200)
WEBP_QUALITY = 84
# Stock ("free pics platforms") photos should be genuine HD landscape photos.
STOCK_MIN_WIDTH = 1200
STOCK_MIN_HEIGHT = 630
STOCK_HD_WIDTH = 1600
STOCK_HD_HEIGHT = 900
STOCK_THUMB_WIDTH = 1920
MAX_IMAGE_BYTES = 12_000_000
MAX_SVG_BYTES = 400_000
MAX_PAGE_BYTES = 2_000_000
MIN_LOGO_DIM = 128
PREFERRED_LOGO_DIM = 256
DEFAULT_MEDIA_BUCKET = "opportunity-media"
DEFAULT_CACHE_CONTROL = "public, max-age=31536000, immutable"

MAX_DECODED_PIXELS = 42_000_000
try:
    Image.MAX_IMAGE_PIXELS = MAX_DECODED_PIXELS
except Exception:  # pragma: no cover
    pass
warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning)

# Hosts that are never an organiser's own official site / image source:
# third-party form/application portals, link shorteners, social networks,
# login/OAuth portals, event platforms and PDF/asset hosts.
GENERIC_HOSTS = (
    "forms.cloud.microsoft", "forms.office.com", "docs.google.com", "forms.gle",
    "google.com", "sites.google.com", "link.jobjack.co.za", "linkedin.com",
    "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com",
    "bit.ly", "tinyurl.com", "jotform.com", "jotfor.ms", "myjotform.com", "alison-static.net",
    "embark.com", "workable.com", "miniextensions.com", "survey.ohchr.org",
    "s0.wp.com", "site-ym.com", "yourmembership.com",
    # Form / application / event portals (never the host organisation's domain).
    "submittable.com", "form.submittable.com", "typeform.com", "form.typeform.com",
    "surveymonkey.com", "eventbrite.com", "tally.so", "airtable.com",
    "paperform.co", "cognito-forms.com", "aidaform.com", "zohoforms.com",
    "smartrecruiters.com", "greenhouse.io", "lever.co", "applyweb.com",
    "notion.site", "forms.yandex.com", "wufoo.com", "123formbuilder.com",
    "alison.com", "course.alison.com", "podio.com", "formstack.com",
    "smapply.io", "smapply.us", "webportalapp.com", "elluciancrmrecruit.com", "auraams.app",
    "oraclecloud.com", "lnkd.in", "myresearchapp.com", "fluidreview.com",
    "myworkdayjobs.com", "workday.com", "csod.com", "csodfed.com", "qualtrics.com",
    "erecruit.co", "successfactors.com", "sapsf.com", "icims.com", "taleo.net",
    "brassring.com", "jobvite.com", "bamboohr.com", "recruitee.com", "breezy.hr",
    "jazzhr.com", "applytojob.com", "ultipro.com", "ukg.com", "adp.com",
    "sharepoint.com", "sharepoint.cn",
    # Login / OAuth / SSO portals.
    "login.microsoftonline.com", "accounts.google.com", "auth0.com",
    "okta.com", "onelogin.com", "duosecurity.com",
)
# Third-party flyer / social / design platforms: never use as an opportunity
# picture unless the image is actually hosted on the organiser's own domain.
FLYER_HOSTS = (
    "canva.com", "canva.cn", "facebook.com", "fbcdn.net", "fbsbx.com",
    "instagram.com", "cdninstagram.com", "linkedin.com", "licdn.com",
    "twitter.com", "twimg.com", "x.com", "tiktok.com", "youtube.com",
    "ytimg.com", "drive.google.com", "docs.google.com", "dropbox.com",
    "dropboxusercontent.com", "eventbrite.com", "medium.com", "pinterest.com",
    "pinimg.com", "lookaside.fbsbx.com", "scontent.", "snapchat.com",
    "telegram.org", "t.me", "wa.me", "whatsapp.com",
)
# Listing / directory sites beyond the scraper's aggregator list (mirrors the
# frontend LISTING_HOSTS and hosts seen in the live catalogue). Never treat
# their pages, logos or flyers as the organiser's official media.
EXTRA_LISTING_HOSTS = (
    "opportunitytracker.ug", "yournextopportunity.org", "studentcompetitions.com",
    "workinrwanda.com", "afri-carrieres.com",
    "opportunitydesk.org", "opportunitiesforafricans.com", "afterschoolafrica.com",
    "scholars4dev.com", "globalsouthopportunities.com", "opportunitiescorners.com",
    "scholarshiproar.com", "greatyop.com", "oyaop.com", "scholarshipunion.com",
    "opportunitiesforyouth.org", "youthop.com", "scholarshipregion.com",
    # Aggregators / listing portals observed in the live catalogue that were
    # previously mistaken for official hosts.
    "app.tripdoc.net", "tripdoc.net", "sas.cas.moe", "opendoors.to",
    "seamlesslife.co", "mindshipglobal.com", "theworldcontests.com",
    "internshala.com", "un-internships.com", "borderless.so", "getfund.space",
    "opportunityportal.com", "scholarshipdesk.com", "studyinternational.com",
    "opportunitiesradar.com", "edutu.org", "worldscholarshub.com",
)
# Legacy / non-compliant logo provenance that must be re-resolved under the
# strict browser-tab / site-icon policy.
LEGACY_LOGO_SOURCES = ("svg_logo", "header_logo", "json_ld_logo", "official", "listing")
VALID_LOGO_SOURCES = (
    "apple_touch_icon", "icon", "favicon", "manifest_icon",
    "google_s2", "duckduckgo", "monogram", "admin_upload",
)
# Platform default favicons that are never the host organisation's own icon.
_DEFAULT_ICON_URL_RE = re.compile(
    r"(?:assets\.squarespace\.com/universal/default-favicon|"
    r"/universal/default-favicon|"
    r"static\.wixstatic\.com/.*(?:default|blank)[-_]?favicon|"
    r"wixstatic\.com/.*favicon\.ico|"
    r"wordpress\.org/.*favicon|"
    r"drupal\.org/.*favicon|"
    r"joomla\.org/.*favicon|"
    r"weebly\.com/.*favicon|"
    r"webflow\.com/.*favicon|"
    r"shopify\.com/.*favicon|"
    r"godaddy\.com/.*favicon|"
    r"default[-_]?favicon\.(?:ico|png)|"
    r"/favicon[-_]default\.(?:ico|png))",
    re.I,
)
# Curated organizer-name -> official domain hints used ONLY when the stored
# application/source links point at a third-party form/aggregator host. Each
# domain is verified by fetching its public homepage before use.
ORG_DOMAIN_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("massachusetts institute of technology", " mit ", "mit climate", "mit "), "mit.edu"),
    (("royal society",), "royalsociety.org"),
    (("osce", "organization for security and co-operation in europe",
      "organisation for security and co-operation in europe"), "osce.org"),
    (("kfupm", "king fahd university of petroleum and minerals"), "kfupm.edu.sa"),
    (("kaust", "king abdullah university of science and technology"), "kaust.edu.sa"),
    (("massey university",), "massey.ac.nz"),
    (("e-just", "ejust", "egypt-japan university of science and technology"), "ejust.edu.eg"),
    (("the do school", "do school fellowships"), "thedoschool.org"),
    (("maastricht university",), "maastrichtuniversity.nl"),
    (("durham university", "ruth first scholarship"), "dur.ac.uk"),
    (("university of global health equity", "ughe"), "ughe.org"),
    (("riken",), "riken.jp"),
    (("okinawa institute of science and technology", "oist"), "oist.jp"),
    (("harvard",), "harvard.edu"),
    (("institute for law & ai", "institute for law and ai", "law & ai", "law-ai"), "law-ai.org"),
    (("global peace chain",), "globalpeacechain.org"),
    (("headway institute", "headwayinstitute"), "headwayinstitute.org"),
    (("techleaders", "american councils"), "techleaderscetexchange.org"),
    (("mastercard foundation", "ughe"), "ughe.org"),
    (("aisca", "aisc africa", "africa aipreneur", "aipreneur prize"), "aiscafrica.org"),
    (("unltd", "un ltd"), "unltd.org.uk"),
    (("ellen johnson sirleaf", "ejs center", "amujae"), "ejscenter.org"),
    (("trust for sustainable living",), "trustforsustainableliving.org"),
    (("unesco-unevoc", "unevoc"), "unevoc.unesco.org"),
    (("graduate women in science", "gwis"), "gwis.org"),
    (("stipendium hungaricum",), "stipendiumhungaricum.hu"),
    (("bevisioneers",), "bevisioneers.world"),
)
PLACEHOLDER_HOSTS = (
    "placehold.co", "via.placeholder.com", "placeholder.com", "dummyimage.com",
    "picsum.photos", "loremflickr.com", "gravatar.com", "doubleclick.net",
    "googletagmanager.com", "google-analytics.com", "googlesyndication.com",
    "scorecardresearch.com", "adservice.google.com", "s.w.org",
)
TRACKER_HOST_PARTS = (
    "google.com/tr", "google.com/images/branding", "pixel.", "analytics.",
    "adsystem", "adservice", "tracking.", "beacon.",
)
_BAD_HERO_NAME_RE = re.compile(
    r"(?:^|[-_.])(?:logo|logos|favicon|icon|icons|sprite|sprites|placeholder|"
    r"default|blank|spacer|pixel|1x1|tracker|beacon|avatar|badge|emoji|smiley|"
    r"og[-_]?default|share[-_]?default|site[-_]?logo|site[-_]?icon|"
    r"apple[-_]?touch|gravatar|ogp|opengraph|og[-_]?image|og[-_]?img|"
    r"open[-_]?graph|share[-_]?image|seo[-_]?image|seo[-_]?banner|certificate|"
    r"screenshot|banner|flag)(?:[-_.]|$)",
    re.I,
)
_LOGO_HINT_RE = re.compile(r"(?:^|[\s_-])(?:logo|brand|site-logo|org-logo|wordmark)(?:$|[\s_-])", re.I)
_BAD_LOGO_HINT_RE = re.compile(r"(?:sprite|placeholder|avatar|default|blank|grey|gray|pixel|tracker|badge)", re.I)
_SKIP_IMG_HINT_RE = re.compile(
    r"(?:logo|icon|avatar|sprite|emoji|smiley|badge|spacer|pixel|tracker|"
    r"placeholder|flag|qr|barcode|author|profile|sponsor|partner|funder|"
    r"footer|social|share|facebook|twitter|instagram|linkedin|youtube|"
    r"wordmark|brand-mark|brandmark|emblem|crest|shield|coat[-_ ]of[-_ ]arms)",
    re.I,
)
# CSS classes / ids / alt text that mark a logo, sponsor, footer or social icon.
_BAD_HERO_HINT_RE = re.compile(
    r"(?<![a-z])(?:logos?|wordmarks?|sponsors?|sponsorships?|partners?|partners?hip|"
    r"funders?|funded[-_ ]by|social[-_ ]?(?:icons?|links?|share|media)|share[-_ ]?(?:icons?|buttons?)|"
    r"footer|site[-_ ]?header|navbar|menu[-_ ]?icon|icons?|emblems?|crests?|flags?|"
    r"badges?|avatars?|favicons?|qr[-_ ]?codes?)(?![a-z])",
    re.I,
)
# File names / alt text that reveal a flyer, poster, logo, share card or
# illustration rather than a real photo of people or infrastructure. These are
# never accepted as the card picture, even when they are hosted officially.
_GRAPHIC_METADATA_RE = re.compile(
    r"(?<![a-z])(?:flyers?|posters?|share[-_ ]?cards?|social[-_ ]?cards?|og[-_ ]?cards?|"
    r"twitter[-_ ]?cards?|wordmarks?|infographics?|illustrations?|clip[-_ ]?art|diagrams?|"
    r"screenshots?|templates?|qr[-_ ]?codes?|barcodes?|avatars?|emblems?|"
    r"coat[-_ ]of[-_ ]arms|logos?|icons?|badges?|adverts?|visuals?|certificates?|"
    r"screenshots?|opengraph|open[-_ ]?graph|seo[-_ ]?(?:image|banner)|"
    r"share[-_ ]?(?:image|card)|website[-_ ]?banner|job[-_ ]?post|hiring|"
    r"call[-_ ]?for[-_ ]?applications?|market[-_ ]?place|gradient[-_ ]?image|"
    r"awards?[-_ ]?funds?|announcements?|flag|key[-_ ]?visual|main[-_ ]?visual|"
    r"mobile[-_ ]?app(?:lication)?|google[-_ ]?play|app[-_ ]?store|"
    r"download[-_ ]?(?:the|our)?[-_ ]?app|promo(?:tional)?[-_ ]?(?:banner|image|card)|"
    r"hero[-_ ]?(?:graphic|illustration)|vector[-_ ]?(?:art|graphic)|"
    r"getty[-_ ]?images?|istock|shutterstock|adobe[-_ ]?stock|alamy|dreamstime|"
    r"depositphotos)(?![a-z])",
    re.I,
)
# Filenames that reveal a main-visual poster or an embedded stock-photo asset
# rather than an organisation's own real photo of people/infrastructure.
_GRAPHIC_FILENAME_RE = re.compile(
    r"(?:^|[-_.])(?:mv|kv)(?:[-_.]|$)|"
    r"photo-\d{13}-[0-9a-f]{10,}|"
    r"(?:^|[-_.])(?:websiteh\d|keyvisual|mainvisual)(?:[-_.]|$)",
    re.I,
)
# Stock-agency asset filenames embedded on official pages are not the
# organisation's own photo of people/infrastructure.
_STOCK_ASSET_RE = re.compile(
    r"(?:gettyimages|istockphoto|shutterstock|adobestock|dreamstime|depositphotos|"
    r"alamy|123rf|pexels-photo|images\.unsplash|pixabay|stock[-_]?photo|"
    r"shutterstock_|gettyimages-|istock-|adobe-stock)",
    re.I,
)
# Subjects that are never appropriate for an opportunity cover even when they
# appear in the official page metadata (political/celebrity/military photos).
_UNSAFE_SUBJECT_RE = re.compile(
    r"(?<![a-z])(?:putin|medvedev|trump|biden|obama|macron|modi|zelensky|"
    r"dalai[-_ ]?lama|kremlin|white[-_ ]?house|pentagon|nato|military|soldier|"
    r"troops|army|navy|air[-_ ]?force|warship|tank|weapon|rifle|protest|riot|"
    r"funeral|celebrity)(?![a-z])",
    re.I,
)
# Multi-part public suffixes for registrable-domain resolution (root-domain
# logo fallback for subdomains such as cep.mit.edu -> mit.edu).
_MULTIPART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "net.uk", "sch.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au",
    "co.nz", "net.nz", "org.nz", "ac.nz", "govt.nz",
    "co.jp", "ac.jp", "go.jp", "or.jp", "ne.jp",
    "co.kr", "ac.kr", "or.kr", "go.kr",
    "co.in", "ac.in", "org.in", "gov.in", "net.in", "edu.in",
    "co.za", "ac.za", "gov.za", "org.za",
    "com.sg", "edu.sg", "gov.sg", "org.sg",
    "com.hk", "edu.hk", "gov.hk", "org.hk",
    "com.cn", "edu.cn", "gov.cn", "org.cn",
    "com.tw", "edu.tw", "gov.tw", "org.tw",
    "com.br", "edu.br", "gov.br", "org.br",
    "com.my", "edu.my", "gov.my", "org.my",
    "com.ng", "edu.ng", "gov.ng", "org.ng",
    "co.ke", "ac.ke", "go.ke", "or.ke",
    "com.gh", "edu.gh", "gov.gh", "org.gh",
    "co.ug", "ac.ug", "go.ug", "or.ug",
    "com.pk", "edu.pk", "gov.pk", "org.pk",
    "com.bd", "edu.bd", "gov.bd", "org.bd",
    "com.ph", "edu.ph", "gov.ph", "org.ph",
    "com.vn", "edu.vn", "gov.vn", "org.vn",
    "com.tr", "edu.tr", "gov.tr", "org.tr",
    "com.mx", "edu.mx", "gob.mx", "org.mx",
    "com.ar", "edu.ar", "gob.ar", "org.ar",
    "com.co", "edu.co", "gov.co", "org.co",
    "com.pe", "edu.pe", "gob.pe", "org.pe",
    "com.sa", "edu.sa", "gov.sa", "org.sa",
    "ac.ae", "edu.ae", "gov.ae", "org.ae",
    "com.eg", "edu.eg", "gov.eg", "org.eg",
    "co.il", "ac.il", "gov.il", "org.il",
    "com.ua", "edu.ua", "gov.ua", "org.ua",
    "com.pl", "edu.pl", "gov.pl", "org.pl",
    "com.es", "edu.es", "gob.es", "org.es",
    "com.it", "edu.it", "gov.it", "org.it",
    "com.fr", "edu.fr", "gouv.fr", "asso.fr",
    "com.de", "edu.de", "gov.de", "org.de",
}


def _registrable_domain(host: str) -> str:
    """Best-effort eTLD+1 for a host (cep.mit.edu -> mit.edu)."""
    h = (host or "").strip().lower().strip(".")
    if not h:
        return ""
    parts = [p for p in h.split(".") if p]
    if len(parts) <= 2:
        return h
    suffix = ".".join(parts[-2:])
    if suffix in _MULTIPART_SUFFIXES and len(parts) >= 3:
        return ".".join(parts[-3:])
    return suffix


# ----------------------------------------------------------------- tiny helpers
def _utcnow_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _host(url: str) -> str:
    try:
        h = (urlparse(str(url or "")).netloc or "").lower().split(":")[0]
    except Exception:  # noqa: BLE001
        return ""
    return h[4:] if h.startswith("www.") else h


def _same_site(host_a: str, host_b: str) -> bool:
    """True when both hosts belong to the same registrable organisation domain."""
    if not host_a or not host_b:
        return False
    a = _registrable_domain(host_a)
    b = _registrable_domain(host_b)
    if not a or not b:
        return host_a == host_b
    return a == b


_BLOCKED_OFFICIAL_HOSTS = (
    "submittable.com", "typeform.com", "eventbrite.com", "jotform.com",
    "jotfor.ms", "myjotform.com", "site-ym.com", "yourmembership.com",
    "myworkdayjobs.com", "workday.com", "csod.com", "csodfed.com", "qualtrics.com",
    "erecruit.co", "successfactors.com", "sapsf.com", "icims.com", "taleo.net",
    "brassring.com", "jobvite.com", "bamboohr.com", "recruitee.com", "breezy.hr",
    "jazzhr.com", "applytojob.com", "ultipro.com", "ukg.com", "adp.com",
    "sharepoint.com", "sharepoint.cn",
    "surveymonkey.com", "forms.cloud.microsoft", "forms.office.com",
    "docs.google.com", "forms.gle", "drive.google.com", "dropbox.com",
    "linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com",
    "youtube.com", "tiktok.com", "bit.ly", "tinyurl.com", "canva.com",
    "wufoo.com", "tally.so", "airtable.com", "paperform.co", "notion.site",
    "googleusercontent.com", "supabase.co",
)


def _is_blocked_official_host(host: str) -> bool:
    """Hosts that can never be the official organisation domain."""
    h = (host or "").strip().lower().strip(".")
    if not h:
        return True
    if _is_generic_host(h) or _is_placeholder_host(h):
        return True
    if any(h == b or h.endswith("." + b) for b in _BLOCKED_OFFICIAL_HOSTS):
        return True
    if h.split(".")[0] in ("login", "auth", "sso", "accounts", "signin", "oauth", "id"):
        return True
    return False


_ICON_CDN_HOSTS = (
    "cloudfront.net", "squarespace-cdn.com", "website-files.com", "wixstatic.com",
    "wp.com", "azurewebsites.net", "netlify.app", "vercel.app", "herokuapp.com",
    "s3.amazonaws.com", "storage.googleapis.com", "b-cdn.net", "fastly.net",
    "cloudinary.com", "imgix.net", "github.io", "gitlab.io", "cdn.jsdelivr.net",
)


def _is_favicon_cdn(host: str) -> bool:
    h = (host or "").strip().lower()
    return bool(h) and any(h == c or h.endswith("." + c) for c in _ICON_CDN_HOSTS)


def _is_default_icon_url(url: str) -> bool:
    u = str(url or "").strip()
    if not u:
        return True
    if _DEFAULT_ICON_URL_RE.search(u):
        return True
    low = u.lower()
    if any(part in low for part in (
        "google.com/s2/favicons", "icons.duckduckgo.com", "gstatic.com/favicon",
        "facebook.com/tr", "google-analytics.com", "doubleclick.net",
    )):
        return True
    return False


def _is_generic_host(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in GENERIC_HOSTS)


def _is_placeholder_host(host: str) -> bool:
    return any(h in host for h in PLACEHOLDER_HOSTS)


def _is_listing_url(url: str) -> bool:
    """True for known opportunity blogs/directories (never an official host)."""
    try:
        if url_utils.is_aggregator(url):
            return True
    except Exception:  # noqa: BLE001
        pass
    host = _host(url)
    return bool(host) and any(host == h or host.endswith("." + h) for h in EXTRA_LISTING_HOSTS)


def _looks_like_spa_shell(value) -> bool:
    """True for an empty client-rendered shell (Vite/CRA/Next/root div).

    Static fetches of these pages contain no real content images even when the
    HTTP response is 200; they must be rendered with Playwright.
    """
    if not value:
        return False
    try:
        text = value.decode("utf-8", errors="ignore") if isinstance(value, (bytes, bytearray)) else str(value)
    except Exception:  # noqa: BLE001
        return False
    low = text[:120_000].lower()
    img_count = len(re.findall(r"<img\b", low))
    vite_module = bool(re.search(
        r'<script[^>]+type=["\']module["\'][^>]*src=["\'][^"\']*/assets/',
        low,
    )) or "/assets/index-" in low
    if vite_module and img_count <= 2:
        return True
    shell_marker = any(
        marker in low
        for marker in (
            'id="root"', "id='root'", 'id="__next"', "id='__next'",
            'id="app"', "id='app'", "<app-root",
        )
    )
    if shell_marker and img_count <= 1:
        visible = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", low)
        visible = re.sub(r"<[^>]+>", " ", visible)
        if len(re.sub(r"\s+", " ", visible).strip()) < 600:
            return True
    return False


def _is_flyer_host(host: str, official_host: str = "") -> bool:
    if official_host and _same_site(host, official_host):
        return False
    return any(host == h or host.endswith("." + h) or h in host for h in FLYER_HOSTS)


def _normalize_asset_url(url: str) -> str:
    if not url:
        return ""
    try:
        p = urlparse(url)
    except Exception:  # noqa: BLE001
        return ""
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return ""
    return p._replace(fragment="").geturl()


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _int_from_header(value) -> int:
    try:
        m = re.search(r"(\d{1,5})", str(value or ""))
        return int(m.group(1)) if m else 0
    except Exception:  # noqa: BLE001
        return 0


def _parse_sizes(value) -> int:
    """Largest pixel dimension declared in a sizes attribute ('180x180 512x512')."""
    best = 0
    for m in re.finditer(r"(\d{1,5})\s*[xX]\s*(\d{1,5})", str(value or "")):
        try:
            best = max(best, int(m.group(1)), int(m.group(2)))
        except ValueError:
            continue
    if str(value or "").strip().lower() == "any":
        return 1024
    return best


# ---------------------------------------------------------------- candidates
@dataclass
class HeroCandidate:
    url: str
    source: str = "og_image"       # stored enum: og_image | json_ld | content_img
    origin: str = "og:image"       # report detail
    priority: int = 10
    alt: str = ""
    declared_width: int = 0
    declared_height: int = 0
    page_url: str = ""

    @property
    def declared_area(self) -> int:
        return max(0, self.declared_width) * max(0, self.declared_height)


@dataclass
class LogoCandidate:
    url: str
    source: str = "icon"           # svg_logo | apple_touch_icon | manifest_icon | json_ld_logo | header_logo | icon | favicon | google_s2 | duckduckgo
    priority: int = 20
    declared_size: int = 0
    page_url: str = ""


@dataclass
class ExtractedAssets:
    heroes: list[HeroCandidate] = field(default_factory=list)
    logos: list[LogoCandidate] = field(default_factory=list)
    manifest_url: str = ""
    manifests: list[str] = field(default_factory=list)
    page_url: str = ""
    links: list[dict] = field(default_factory=list)


# --------------------------------------------------------------- HTML parsing
def parse_srcset(srcset: str, base_url: str) -> list[tuple[str, float]]:
    """Return ``[(absolute_url, rank)]`` for a srcset, largest candidate first."""
    out: list[tuple[str, float]] = []
    if not srcset:
        return out
    for part in str(srcset).split(","):
        piece = part.strip()
        if not piece:
            continue
        bits = piece.split()
        raw_url = bits[0].strip()
        if not raw_url or raw_url.lower().startswith(("data:", "javascript:", "blob:")):
            continue
        desc = " ".join(bits[1:]).strip().lower()
        rank = 0.0
        m = re.match(r"^([0-9.]+)\s*w$", desc)
        if m:
            rank = float(m.group(1))
        else:
            m = re.match(r"^([0-9.]+)\s*x$", desc)
            if m:
                rank = float(m.group(1)) * 1000.0
        url = _normalize_asset_url(urljoin(base_url, raw_url))
        if url:
            out.append((url, rank))
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def _jsonld_asset_urls(value) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        if value.strip():
            out.append(value.strip())
    elif isinstance(value, list):
        for item in value:
            out.extend(_jsonld_asset_urls(item))
    elif isinstance(value, dict):
        for key in ("url", "contentUrl", "thumbnailUrl", "@id"):
            if key in value:
                out.extend(_jsonld_asset_urls(value.get(key)))
    return out


def _walk_jsonld(node):
    if isinstance(node, dict):
        yield node
        for val in node.values():
            if isinstance(val, (dict, list)):
                yield from _walk_jsonld(val)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_jsonld(item)


def _add_unique(cands: list, seen: set, item, key: str = "url") -> None:
    url = getattr(item, key)
    if not url or url in seen:
        return
    seen.add(url)
    cands.append(item)


def extract_candidates(html: bytes | str, base_url: str) -> ExtractedAssets:
    """Collect ranked hero + logo candidates from a page's HTML."""
    result = ExtractedAssets(page_url=base_url)
    if not html or lxml_html is None:
        return result
    try:
        raw = html.encode("utf-8", errors="ignore") if isinstance(html, str) else html
        tree = lxml_html.fromstring(raw)
    except Exception:  # noqa: BLE001
        return result

    hero_seen: set[str] = set()
    logo_seen: set[str] = set()
    here = base_url

    def _add_hero(url: str, source: str, origin: str, priority: int, alt: str = "",
                  width: int = 0, height: int = 0) -> None:
        norm = _normalize_asset_url(url)
        if not norm:
            return
        _add_unique(result.heroes, hero_seen, HeroCandidate(
            url=norm, source=source, origin=origin, priority=priority,
            alt=(alt or "").strip()[:300], declared_width=width,
            declared_height=height, page_url=here,
        ))

    def _add_logo(url: str, source: str, priority: int, size: int = 0) -> None:
        norm = _normalize_asset_url(url)
        if not norm:
            return
        _add_unique(result.logos, logo_seen, LogoCandidate(
            url=norm, source=source, priority=priority,
            declared_size=int(size or 0), page_url=here,
        ))

    # ---- meta tags: og:image / twitter:image / itemprop=image
    metas = []
    try:
        metas = tree.xpath("//meta[@content]")
    except Exception:  # noqa: BLE001
        metas = []
    meta_rows: list[tuple[str, str]] = []
    alt_map: dict[str, str] = {}
    dim_map: dict[str, tuple[int, int]] = {}
    for meta in metas:
        try:
            key = (meta.get("property") or meta.get("name") or meta.get("itemprop") or "").strip().lower()
            content = (meta.get("content") or "").strip()
        except Exception:  # noqa: BLE001
            continue
        if not key or not content:
            continue
        meta_rows.append((key, content))
        if key in ("og:image:alt", "twitter:image:alt"):
            alt_map[key] = content
        if key in ("og:image:width", "twitter:image:width"):
            dim_map.setdefault("w", (0, 0))
            dim_map["w"] = (max(dim_map["w"][0], _int_from_header(content)), dim_map["w"][1])
        if key in ("og:image:height", "twitter:image:height"):
            dim_map.setdefault("h", (0, 0))
            dim_map["h"] = (dim_map["h"][0], max(dim_map["h"][1], _int_from_header(content)))
    og_w = dim_map.get("w", (0, 0))[0]
    og_h = dim_map.get("h", (0, 0))[1]
    og_alt = alt_map.get("og:image:alt") or alt_map.get("twitter:image:alt") or ""
    tw_alt = alt_map.get("twitter:image:alt") or og_alt
    for key, content in meta_rows:
        if key in ("og:image", "og:image:url", "og:image:secure_url"):
            _add_hero(urljoin(here, content), "og_image", "og:image", 10, og_alt, og_w, og_h)
        elif key in ("twitter:image", "twitter:image:src"):
            _add_hero(urljoin(here, content), "og_image", "twitter:image", 20, tw_alt)
        elif key == "image":
            _add_hero(urljoin(here, content), "content_img", "meta:image", 45)

    # ---- link tags: image_src + icons + manifest
    try:
        links = tree.xpath("//link[@href]")
    except Exception:  # noqa: BLE001
        links = []
    for link in links:
        try:
            rel = (link.get("rel") or "").strip().lower()
            href = (link.get("href") or "").strip()
            sizes = link.get("sizes") or ""
        except Exception:  # noqa: BLE001
            continue
        if not rel or not href:
            continue
        rel_tokens = rel.split()
        url = urljoin(here, href)
        low = url.lower()
        if "image_src" in rel or "image_src" in rel.replace("-", "_"):
            _add_hero(url, "content_img", "link:image_src", 35)
        if "manifest" in rel_tokens:
            murl = _normalize_asset_url(url)
            if murl:
                if not result.manifest_url:
                    result.manifest_url = murl
                if murl not in result.manifests:
                    result.manifests.append(murl)
        is_apple = "apple-touch-icon" in rel or "apple-touch-icon-precomposed" in rel
        is_icon = is_apple or "icon" in rel_tokens or "shortcut" in rel_tokens
        if not is_icon:
            continue
        # Strict logo policy: only exact site icons (apple-touch-icon / icon /
        # shortcut icon / manifest) from the official page or root domain.
        if _is_default_icon_url(url):
            continue
        size = _parse_sizes(sizes)
        is_svg = low.split("?")[0].endswith(".svg") or "image/svg" in (link.get("type") or "").lower()
        if is_svg:
            size = max(size, 1024)
        if is_apple:
            _add_logo(url, "apple_touch_icon", 10, size or 180)
        else:
            _add_logo(url, "icon", 12, size)

    # ---- JSON-LD image / logo
    try:
        scripts = tree.xpath("//script")
    except Exception:  # noqa: BLE001
        scripts = []
    for script in scripts:
        try:
            stype = (script.get("type") or "").lower()
            raw = (script.text or "").strip()
        except Exception:  # noqa: BLE001
            continue
        if "ld+json" not in stype or not raw:
            continue
        raw = raw.replace("<!--", "").replace("-->", "").strip()
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            continue
        for node in _walk_jsonld(data):
            if not isinstance(node, dict):
                continue
            # JSON-LD "logo" is intentionally ignored as a logo source: the
            # strict policy only accepts browser-tab/site icons + verified
            # favicon endpoints + monogram badge.
            if "image" in node:
                for val in _jsonld_asset_urls(node.get("image")):
                    _add_hero(urljoin(here, val), "json_ld", "json-ld", 35)

    # ---- <picture><source srcset> + <img> (logos + content images)
    try:
        pictures = tree.xpath("//picture")
    except Exception:  # noqa: BLE001
        pictures = []
    for pic in pictures:
        try:
            in_pic_chrome = bool(pic.xpath("ancestor::header|ancestor::footer|ancestor::nav|ancestor::aside"))
        except Exception:  # noqa: BLE001
            in_pic_chrome = False
        if in_pic_chrome:
            continue
        try:
            pic_alts = [str(x).strip() for x in pic.xpath(".//img/@alt") if str(x).strip()]
        except Exception:  # noqa: BLE001
            pic_alts = []
        pic_alt = pic_alts[0] if pic_alts else ""
        try:
            sources = pic.xpath(".//source[@srcset or @data-srcset]")
        except Exception:  # noqa: BLE001
            sources = []
        for source in sources:
            srcset = source.get("srcset") or source.get("data-srcset") or ""
            ranked = parse_srcset(srcset, here)
            if ranked:
                _add_hero(ranked[0][0], "content_img", "picture:srcset", 55, pic_alt)

    try:
        imgs = tree.xpath("//img")
    except Exception:  # noqa: BLE001
        imgs = []
    for img in imgs:
        try:
            src = (img.get("src") or img.get("data-src") or img.get("data-lazy-src") or "").strip()
            srcset = img.get("srcset") or img.get("data-srcset") or ""
            alt = (img.get("alt") or "").strip()
            hint = " ".join(str(img.get(k) or "") for k in ("class", "id", "alt", "itemprop", "src")).lower()
            w_attr = _int_from_header(img.get("width"))
            h_attr = _int_from_header(img.get("height"))
        except Exception:  # noqa: BLE001
            continue
        ranked = parse_srcset(srcset, here) if srcset else []
        best_url = ranked[0][0] if ranked else (urljoin(here, src) if src else "")
        if not best_url:
            continue
        best_rank = ranked[0][1] if ranked else float(max(w_attr, h_attr) or 0)
        best_src = re.sub(r"\s+", " ", (src or "")).strip()
        low_src = (src or best_url).lower()
        if low_src.startswith(("data:", "javascript:", "blob:")):
            continue
        # Body/header <img> logos, sponsor/partner marks, footer/social icons
        # are NEVER used as the organiser logo or as a cover photo.
        if _SKIP_IMG_HINT_RE.search(hint) or _SKIP_IMG_HINT_RE.search(src or ""):
            continue
        if _BAD_HERO_HINT_RE.search(hint):
            continue
        if (w_attr and w_attr < 300) or (h_attr and h_attr < 160):
            continue
        in_chrome = False
        try:
            in_chrome = bool(img.xpath("ancestor::header|ancestor::footer|ancestor::nav|ancestor::aside"))
        except Exception:  # noqa: BLE001
            pass
        if in_chrome:
            continue
        if best_rank and best_rank < 500:
            continue
        _add_hero(best_url, "content_img", "img", 60, alt, w_attr, h_attr)

    # ---- CSS background-image banners (inline styles + <style> hero rules)
    # and <video poster> banners. These are common on React/Next/Webflow sites
    # where the hero is a CSS background rather than an <img>.
    _css_url_re = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.I)

    def _el_marker(el) -> str:
        try:
            return " ".join(str(el.get(k) or "") for k in ("class", "id", "aria-label", "title", "data-testid")).lower()
        except Exception:  # noqa: BLE001
            return ""

    def _in_site_chrome(el) -> bool:
        try:
            return bool(el.xpath("ancestor::header|ancestor::footer|ancestor::nav|ancestor::aside"))
        except Exception:  # noqa: BLE001
            return False

    try:
        all_els = list(tree.iter())
    except Exception:  # noqa: BLE001
        all_els = []
    for el in all_els:
        tag = (el.tag or "").lower() if isinstance(el.tag, str) else ""
        if tag in ("html", "head", "body", "script", "link", "meta"):
            continue
        style_val = (el.get("style") or "").strip()
        if "url(" not in style_val.lower():
            continue
        if _in_site_chrome(el):
            continue
        marker = _el_marker(el)
        if marker and (_BAD_HERO_HINT_RE.search(marker) or _SKIP_IMG_HINT_RE.search(marker)):
            continue
        alt = (el.get("aria-label") or el.get("title") or "")[:300]
        for m in _css_url_re.finditer(style_val):
            raw = (m.group(2) or "").strip()
            if not raw or raw.lower().startswith(("data:", "blob:", "javascript:", "#")):
                continue
            _add_hero(urljoin(here, raw), "content_img", "css_background", 50, alt)

    for style_el in (tree.xpath("//style") if lxml_html is not None else []):
        try:
            css = style_el.text or ""
        except Exception:  # noqa: BLE001
            continue
        for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            sel_low = sel.lower()
            if not re.search(r"hero|banner|masthead|jumbotron|splash|page[-_]?cover|featured|landing", sel_low):
                continue
            if re.search(r"footer|sponsor|partner|logo|icon|navbar|site-header|navigation|social|share|widget", sel_low):
                continue
            if "url(" not in decl.lower():
                continue
            for m in _css_url_re.finditer(decl):
                raw = (m.group(2) or "").strip()
                if not raw or raw.lower().startswith(("data:", "blob:", "javascript:", "#")):
                    continue
                _add_hero(urljoin(here, raw), "content_img", "css_style_banner", 58)

    try:
        videos = tree.xpath("//video[@poster]")
    except Exception:  # noqa: BLE001
        videos = []
    for video in videos:
        poster = (video.get("poster") or "").strip()
        if not poster or poster.lower().startswith(("data:", "blob:")):
            continue
        if _in_site_chrome(video):
            continue
        _add_hero(urljoin(here, poster), "content_img", "video:poster", 48)

    # ---- same-page links (used later to discover relevant subpages on the
    # organisation's official website when the announcement page has no photo)
    try:
        anchors = tree.xpath("//a[@href]")
    except Exception:  # noqa: BLE001
        anchors = []
    links_seen: set[str] = set()
    for anchor in anchors:
        try:
            raw_href = (anchor.get("href") or "").strip()
        except Exception:  # noqa: BLE001
            continue
        if not raw_href or raw_href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
            continue
        href = _normalize_asset_url(urljoin(here, raw_href))
        if not href or href in links_seen:
            continue
        links_seen.add(href)
        try:
            text = " ".join(str(t) for t in anchor.itertext()).strip()
        except Exception:  # noqa: BLE001
            text = ""
        result.links.append({"url": href, "text": re.sub(r"\s+", " ", text)[:140]})
        if len(result.links) >= 120:
            break

    # ---- manifest icons are added later once the manifest is fetched
    result.heroes.sort(key=lambda c: (c.priority, -c.declared_area))
    result.logos.sort(key=lambda c: (c.priority, -c.declared_size))
    return result


def extract_manifest_icons(manifest_text: str, manifest_url: str, page_url: str = "") -> list[LogoCandidate]:
    out: list[LogoCandidate] = []
    try:
        data = json.loads(manifest_text or "")
    except Exception:  # noqa: BLE001
        return out
    icons = data.get("icons") if isinstance(data, dict) else None
    if not isinstance(icons, list):
        return out
    for icon in icons:
        if not isinstance(icon, dict):
            continue
        src = str(icon.get("src") or "").strip()
        if not src:
            continue
        url = _normalize_asset_url(urljoin(manifest_url, src))
        if not url:
            continue
        sizes = icon.get("sizes") or ""
        size = _parse_sizes(sizes)
        is_svg = url.lower().split("?")[0].endswith(".svg") or "svg" in str(icon.get("type") or "").lower()
        out.append(LogoCandidate(
            url=url, source="manifest_icon", priority=10,
            declared_size=1024 if is_svg else (size or 192), page_url=page_url,
        ))
    out.sort(key=lambda c: (c.priority, -c.declared_size))
    return out


# ----------------------------------------------------------------- image fetch
def sniff_image_bytes(data: bytes, content_type: str = "") -> tuple[str, str]:
    """Return (mime, kind) where kind is raster/svg/ico/empty. Never trusts headers alone."""
    if not data:
        return "", ""
    ctype = (content_type or "").split(";")[0].strip().lower()
    head = data[:512].lstrip()
    low = head.lower()
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "raster"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "raster"
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a"):
        return "image/gif", "raster"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp", "raster"
    if len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis"):
        return "image/avif", "raster"
    if head.startswith((b"\x00\x00\x01\x00", b"\x00\x00\x02\x00")):
        return "image/x-icon", "ico"
    if b"<svg" in low[:1024] and (low.startswith(b"<svg") or low.startswith(b"<?xml") or low.startswith(b"<!")):
        return "image/svg+xml", "svg"
    # Markup / JSON served under a fake image content-type is an error page, not
    # an image. Never trust the header for text-like bodies.
    if head.startswith((b"<", b"{", b"[")):
        return "", ""
    if ctype.startswith("image/") and kind_from_mime(ctype):
        return ctype, kind_from_mime(ctype)
    return "", ""


def kind_from_mime(mime: str) -> str:
    m = (mime or "").lower()
    if m == "image/svg+xml":
        return "svg"
    if m in ("image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif", "image/avif", "image/apng"):
        return "raster"
    if m in ("image/x-icon", "image/vnd.microsoft.icon"):
        return "ico"
    return ""


def fetch_image(url: str, *, timeout=(6, 12), max_bytes: int = MAX_IMAGE_BYTES,
                referer: str = "", ua: str = DEFAULT_UA) -> dict | None:
    """Download an image safely (SSRF guard, redirect cap, size cap, MIME sniff).

    Returns ``{data, mime, kind, final_url, bytes}`` or ``None``. Never raises.
    """
    if not url or not str(url).startswith(("http://", "https://")):
        return None
    try:
        if not webfetch.is_safe_public_url(url):
            return None
    except Exception:  # noqa: BLE001
        return None
    headers = {
        "User-Agent": ua,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if referer:
        try:
            p = urlparse(referer)
            if p.scheme in ("http", "https") and p.netloc:
                headers["Referer"] = f"{p.scheme}://{p.netloc}/"
        except Exception:  # noqa: BLE001
            pass
    r = None
    for attempt in range(3):
        r = None
        try:
            r, final_url = webfetch._get(url, headers, timeout, 5)
            if r.status_code != 200:
                if r.status_code >= 500 and attempt < 2:
                    time.sleep(0.4 * (attempt + 1))
                    continue
                return None
            break
        except Exception:  # noqa: BLE001
            if attempt < 2:
                time.sleep(0.45 * (attempt + 1))
                continue
            return None
    try:
        if r is None:
            return None
        ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
        if ctype and not (ctype.startswith("image/") or ctype in (
            "application/octet-stream", "binary/octet-stream", "text/xml", "application/xml",
        )):
            return None
        clen = r.headers.get("content-length")
        if clen:
            try:
                if int(clen) > max_bytes:
                    return None
            except (TypeError, ValueError):
                pass
        buf = bytearray()
        for chunk in r.iter_content(65536):
            if not chunk:
                continue
            buf.extend(chunk)
            if len(buf) > max_bytes:
                return None
        data = bytes(buf)
        mime, kind = sniff_image_bytes(data, ctype)
        if not data or not kind:
            return None
        # HTML error pages served with an image content-type are rejected by sniffing.
        return {"data": data, "mime": mime, "kind": kind, "final_url": final_url or url, "bytes": len(data)}
    except Exception:  # noqa: BLE001
        return None
    finally:
        if r is not None:
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass


def fetch_html_page(url: str, *, timeout=(4, 8), max_bytes: int = MAX_PAGE_BYTES,
                    ua: str = DEFAULT_UA) -> dict | None:
    """Fetch an HTML page safely (robots-aware, SSRF guard, size cap)."""
    if not url or not str(url).startswith(("http://", "https://")):
        return None
    try:
        if not webfetch.is_safe_public_url(url):
            return None
        if not webfetch.robots_allowed(url, ua, timeout=3.0):
            return None
    except Exception:  # noqa: BLE001
        return None
    # Some hosts close the first connection abruptly (flaky HTTP/2 edge/WAF).
    # Retry briefly before giving up or falling through to Playwright.
    for attempt in range(3):
        r = None
        try:
            try:
                webfetch.polite_wait(url)
            except Exception:  # noqa: BLE001
                pass
            r, final_url = webfetch._get(url, {
                "User-Agent": ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }, timeout, 5)
            if r.status_code != 200:
                if r.status_code >= 500 and attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                return None
            ctype = (r.headers.get("content-type") or "").lower()
            if ctype and "html" not in ctype and "xml" not in ctype:
                return None
            buf = bytearray()
            for chunk in r.iter_content(65536):
                if not chunk:
                    continue
                buf.extend(chunk)
                if len(buf) >= max_bytes:
                    break
            if not buf:
                if attempt < 2:
                    time.sleep(0.4 * (attempt + 1))
                    continue
                return None
            return {"html": bytes(buf[:max_bytes]), "url": final_url or url}
        except Exception:  # noqa: BLE001
            if attempt < 2:
                time.sleep(0.45 * (attempt + 1))
                continue
            return None
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:  # noqa: BLE001
                    pass
    return None


def _tinyfish_fetch_text(url: str, timeout=(8, 20)) -> str:
    """Managed TinyFetch fallback for bot-protected official JSON/API pages."""
    key = os.getenv("TINYFISH_API_KEY", "").strip()
    if not key or not url.startswith(("http://", "https://")):
        return ""
    try:
        resp = requests.post(
            "https://api.fetch.tinyfish.ai",
            headers={"X-API-Key": key, "Content-Type": "application/json"},
            json={"urls": [url], "format": "html", "ttl": 0},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return ""
        data = resp.json()
        results = data.get("results") or []
        if results and isinstance(results[0], dict):
            return str(results[0].get("text") or "")
    except Exception:  # noqa: BLE001
        return ""
    return ""


def _tinyfish_search(query: str, max_results: int = 8) -> list[dict]:
    """Managed web search used only to locate the official organiser domain."""
    key = os.getenv("TINYFISH_API_KEY", "").strip()
    if not key or not query.strip():
        return []
    try:
        resp = requests.get(
            "https://api.search.tinyfish.ai",
            params={"query": query[:240]},
            headers={"X-API-Key": key},
            timeout=(6, 14),
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        out: list[dict] = []
        for item in (data.get("results") or [])[: max_results * 2]:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            out.append({
                "url": url,
                "title": str(item.get("title") or ""),
                "snippet": str(item.get("snippet") or ""),
            })
            if len(out) >= max_results:
                break
        return out
    except Exception:  # noqa: BLE001
        return []


def fetch_text(url: str, *, timeout=(5, 8), max_bytes: int = 300_000, ua: str = DEFAULT_UA) -> str:
    if not url or not str(url).startswith(("http://", "https://")):
        return ""
    try:
        if not webfetch.is_safe_public_url(url):
            return ""
    except Exception:  # noqa: BLE001
        return ""
    for attempt in range(3):
        r = None
        try:
            webfetch.polite_wait(url)
            r, _ = webfetch._get(url, {"User-Agent": ua, "Accept": "application/manifest+json,application/json,*/*;q=0.8"}, timeout, 4)
            if r.status_code != 200:
                if r.status_code >= 500 and attempt < 2:
                    time.sleep(0.45 * (attempt + 1))
                    continue
                return ""
            buf = bytearray()
            for chunk in r.iter_content(32768):
                if not chunk:
                    continue
                buf.extend(chunk)
                if len(buf) >= max_bytes:
                    break
            return bytes(buf[:max_bytes]).decode("utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            if attempt < 2:
                time.sleep(0.45 * (attempt + 1))
                continue
            return ""
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:  # noqa: BLE001
                    pass
    return ""


# ---------------------------------------------------------------- validation
def hero_dimension_problem(width: int, height: int) -> str:
    """Return a rejection reason for a full-bleed hero, or '' when acceptable."""
    if not width or not height:
        return "missing_dimensions"
    if width < MIN_HERO_WIDTH or height < MIN_HERO_HEIGHT:
        return "too_small"
    ratio = width / height
    if ratio < HERO_ASPECT_MIN or ratio > HERO_ASPECT_MAX:
        return "aspect_ratio_out_of_range"
    return ""


def _hero_quality_score(width: int, height: int, priority: int) -> float:
    """Pick the best 16:9 cover source.

    Resolution is capped at the delivery target (extra pixels beyond ~1400w
    do not improve a 1200x675 crop) and landscape closeness to 16:9 is
    weighted strongly so a near-square portrait/headshot never beats a real
    landscape hero/banner photo.
    """
    w_score = min(width, 1400) / IDEAL_HERO_WIDTH
    h_score = min(height, 800) / IDEAL_HERO_HEIGHT
    ratio = width / height if height else 0.0
    ratio_penalty = abs(ratio - TARGET_ASPECT) * 130
    return w_score * 1000.0 + h_score * 300.0 + (100 - min(priority, 90)) * 1.8 - ratio_penalty


def decode_raster(data: bytes):
    """Decode raster bytes with Pillow; return a loaded RGB/RGBA image or None."""
    try:
        img = Image.open(io.BytesIO(data))
        if img.width <= 0 or img.height <= 0:
            return None
        # Reject giant decoded canvases (memory/DoS safety) before load().
        if img.width * img.height > MAX_DECODED_PIXELS:
            return None
        img.load()
        return img
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None
    except Exception:  # noqa: BLE001
        return None


def transparent_ratio(img: Image.Image) -> float:
    """Share of near-transparent pixels in an RGBA image (0.0 for opaque)."""
    if "A" not in img.getbands():
        return 0.0
    try:
        alpha = img.getchannel("A")
        hist = alpha.histogram()
        total = sum(hist) or 1
        return sum(hist[:24]) / total
    except Exception:  # noqa: BLE001
        return 0.0


# --------------------------------------------------------------------- SVG
_BLOCKED_SVG_TAGS = {
    "script", "foreignobject", "iframe", "object", "embed", "audio", "video",
    "handler", "listener", "set", "animate", "animatemotion", "animatetransform",
}
_SVG_NS = "http://www.w3.org/2000/svg"
_XLINK_NS = "http://www.w3.org/1999/xlink"


def _local_name(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def sanitize_svg(raw: bytes, max_bytes: int = MAX_SVG_BYTES) -> bytes:
    """Strip active content and external references from an SVG logo.

    Allowed: shapes, paths, gradients, inline styles without external url().
    Removed: scripts, foreignObject, event handlers, javascript:/data:/http
    href/src references, @import and non-local url() values.
    """
    if not raw or len(raw) > max_bytes or lxml_etree is None:
        return b""
    text = raw.decode("utf-8", errors="ignore").strip()
    text = re.sub(r"^\ufeff", "", text)
    if "<svg" not in text.lower():
        return b""
    parser = lxml_etree.XMLParser(
        resolve_entities=False, no_network=True, remove_comments=True,
        huge_tree=False, recover=False,
    )
    try:
        root = lxml_etree.fromstring(text.encode("utf-8"), parser)
    except Exception:  # noqa: BLE001
        return b""
    if _local_name(root.tag) != "svg":
        return b""

    for el in list(root.iter()):
        if not isinstance(el.tag, str):
            continue
        tag = _local_name(el.tag)
        if tag in _BLOCKED_SVG_TAGS:
            parent = el.getparent()
            if parent is not None:
                parent.remove(el)
            continue
        for attr in list(el.attrib.keys()):
            aname = _local_name(attr)
            val = str(el.attrib.get(attr) or "").strip()
            low = val.lower()
            if aname.startswith("on") or aname in ("srcdoc", "formaction", "action"):
                del el.attrib[attr]
                continue
            if aname in ("href", "src", "poster", "data") or aname.endswith("href"):
                # Only same-document fragment references (#gradient) are allowed.
                if not low.startswith("#"):
                    del el.attrib[attr]
                continue
            if "javascript:" in low or "expression(" in low or "vbscript:" in low:
                del el.attrib[attr]
                continue
            if "url(" in low:
                # Allow local paint references only; drop external url(...) values.
                if re.search(r"url\(\s*['\"]?[^#)]", low):
                    if aname == "style":
                        el.attrib[attr] = re.sub(
                            r"url\(\s*['\"]?[^#)]*\)", "none", val, flags=re.I
                        )
                    else:
                        del el.attrib[attr]
                continue
            if aname == "style" and ("@import" in low or "behavior:" in low):
                del el.attrib[attr]
        if tag == "style" and el.text:
            style = el.text
            style = re.sub(r"(?is)@import[^;]+;?", "", style)
            style = re.sub(r"(?is)url\(\s*['\"]?(?!#)[^)]*\)", "none", style)
            if "expression(" in style.lower() or "javascript:" in style.lower():
                style = ""
            el.text = style

    try:
        out = lxml_etree.tostring(root, encoding="utf-8", xml_declaration=False)
    except Exception:  # noqa: BLE001
        return b""
    if not out or len(out) > max_bytes * 2:
        return b""
    low_out = out.decode("utf-8", errors="ignore").lower()
    if any(tok in low_out for tok in ("<script", "javascript:", "<foreignobject", "onerror=", "onload=")):
        return b""
    # Ensure standalone SVG has the SVG namespace for <img> rendering.
    if b"xmlns=" not in out[:300]:
        try:
            root.set("xmlns", _SVG_NS)
            if "xlink:" in text and f"xmlns:xlink" not in text:
                root.set(f"{{{_XLINK_NS}}}xlink", _XLINK_NS)
            out = lxml_etree.tostring(root, encoding="utf-8", xml_declaration=False)
        except Exception:  # noqa: BLE001
            pass
    return out


def svg_dimensions(svg_bytes: bytes) -> tuple[float, float]:
    """Best-effort intrinsic dimensions from viewBox / width / height."""
    text = svg_bytes.decode("utf-8", errors="ignore")[:2000]
    vb = re.search(r"viewBox\s*=\s*['\"]\s*[-0-9.]+\s+[-0-9.]+\s+([0-9.]+)\s+([0-9.]+)", text, re.I)
    if vb:
        try:
            w, h = float(vb.group(1)), float(vb.group(2))
            if w > 0 and h > 0:
                return w, h
        except ValueError:
            pass
    wm = re.search(r"<svg[^>]*\bwidth\s*=\s*['\"]\s*([0-9.]+)", text, re.I)
    hm = re.search(r"<svg[^>]*\bheight\s*=\s*['\"]\s*([0-9.]+)", text, re.I)
    try:
        w = float(wm.group(1)) if wm else 0.0
        h = float(hm.group(1)) if hm else 0.0
        if w > 0 and h > 0:
            return w, h
    except ValueError:
        pass
    return 512.0, 512.0


def _hex_luminance(hex_color: str) -> float | None:
    m = re.match(r"^#([0-9a-fA-F]{3,8})$", hex_color.strip())
    if not m:
        return None
    h = m.group(1)
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h[:3])
    elif len(h) in (6, 8):
        h = h[:6]
    else:
        return None
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def detect_svg_theme(svg_bytes: bytes) -> str:
    """Return 'dark' or 'light' describing the logo strokes/fills."""
    text = svg_bytes.decode("utf-8", errors="ignore")
    colors = []
    for match in re.finditer(r"#[0-9a-fA-F]{3,8}\b", text):
        lum = _hex_luminance(match.group(0))
        if lum is not None:
            colors.append(lum)
    if colors:
        avg = sum(colors) / len(colors)
        return "dark" if avg < 150 else "light"
    if re.search(r"fill\s*=\s*['\"]white|fill\s*:\s*#fff|stroke\s*=\s*['\"]white", text, re.I):
        return "light"
    return "dark"


# ----------------------------------------------------------- raster logos
def inspect_raster_logo(data: bytes, *, min_dim: int = MIN_LOGO_DIM) -> dict | None:
    """Validate a raster logo and detect its theme/opacity.

    Site icons must be >=128px (never a blurry 16px favicon when a larger icon
    exists). Verified favicon-endpoint fallbacks may pass a lower ``min_dim``.
    """
    img = decode_raster(data)
    if img is None:
        return None
    w, h = img.size
    if max(w, h) < max(16, int(min_dim)) or min(w, h) < 16:
        return None
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    amin, _amax = alpha.getextrema()
    transparent = amin < 250
    # Average luminance of visible pixels.
    small = rgba.resize((min(w, 96), min(h, 96)), Image.Resampling.BILINEAR)
    px = small.load()
    total = 0.0
    count = 0
    for y in range(small.height):
        for x in range(small.width):
            r, g, b, a = px[x, y]
            if a < 24:
                continue
            total += 0.2126 * r + 0.7152 * g + 0.0722 * b
            count += 1
    lum = total / count if count else 128.0
    theme = "dark" if lum < 140 else "light"
    return {"img": rgba, "width": w, "height": h, "theme": theme,
            "transparent": transparent, "luminance": lum, "size": max(w, h)}


def process_logo_bytes(fetched: dict, *, min_dim: int = MIN_LOGO_DIM) -> dict | None:
    """Turn fetched logo bytes into a sanitized/processed logo descriptor."""
    kind = fetched.get("kind")
    data = fetched.get("data") or b""
    mime = fetched.get("mime") or ""

    def _raster_result(info: dict) -> dict | None:
        img: Image.Image = info["img"]
        w, h = img.size
        orig_w, orig_h = w, h
        # Downscale very large logos (never upscale) and store as optimized PNG.
        max_dim = max(w, h)
        if max_dim > 512:
            scale = 512 / max_dim
            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            img = img.resize((nw, nh), Image.Resampling.LANCZOS)
            w, h = nw, nh
        # Light/white transparent logos disappear on the white organiser-logo
        # chip; bake a deep neutral tile behind them so they stay visible.
        transparent = bool(info["transparent"])
        opaque = not transparent
        theme = info["theme"]
        if transparent and theme == "light":
            base = Image.new("RGBA", img.size, (15, 23, 42, 255))
            base.alpha_composite(img.convert("RGBA"))
            img = base
            transparent = False
            opaque = True
        buf = io.BytesIO()
        try:
            img.save(buf, format="PNG", optimize=True)
        except Exception:  # noqa: BLE001
            return None
        png = buf.getvalue()
        return {
            "kind": "raster", "mime": "image/png", "ext": "png", "data": png,
            "width": w, "height": h, "orig_width": orig_w, "orig_height": orig_h,
            "theme": theme, "transparent": transparent,
            "opaque": opaque, "size": info["size"], "low_res": info["size"] < PREFERRED_LOGO_DIM,
        }

    if kind == "svg":
        # Some site icons are SVG wrappers around an embedded base64 raster
        # (<image xlink:href="data:image/png;base64,...">). Extract the safe
        # raster bytes instead of letting SVG sanitisation blank the icon.
        m = re.search(
            r"data:image/(?:png|jpe?g|webp|gif);base64,([A-Za-z0-9+/=\s]+)",
            data.decode("utf-8", errors="ignore"), re.I,
        )
        if m:
            try:
                raw = base64.b64decode(re.sub(r"\s+", "", m.group(1)), validate=False)
            except Exception:  # noqa: BLE001
                raw = b""
            if raw:
                info = inspect_raster_logo(raw, min_dim=min_dim)
                if info is not None:
                    return _raster_result(info)
                # Wrapper held only an invalid/tiny raster -> reject this icon.
                return None
        clean = sanitize_svg(data)
        if not clean:
            return None
        clean_text = clean.decode("utf-8", errors="ignore").lower()
        # A sanitized SVG with no drawable element left (e.g. only an external
        # <image href> that was stripped) must not be stored as a blank icon.
        if not re.search(
            r"<(?:path|rect|circle|ellipse|polygon|polyline|line|text|image|use)\b",
            clean_text,
        ):
            return None
        w, h = svg_dimensions(clean)
        return {
            "kind": "svg", "mime": "image/svg+xml", "ext": "svg", "data": clean,
            "width": int(round(w)), "height": int(round(h)),
            "orig_width": int(round(w)), "orig_height": int(round(h)),
            "theme": detect_svg_theme(clean),
            "transparent": True, "opaque": False, "size": max(w, h), "low_res": False,
        }
    if kind not in ("raster", "ico"):
        return None
    info = inspect_raster_logo(data, min_dim=min_dim)
    if info is None:
        return None
    return _raster_result(info)


# ------------------------------------------------------------------- cropping
def _crop_energy_box(img: Image.Image, target_ratio: float) -> tuple[int, int, int, int]:
    """Pick a crop window with the highest edge energy (attention-aware crop)."""
    w, h = img.size
    if w <= 0 or h <= 0:
        return (0, 0, w, h)
    ratio = w / h
    if abs(ratio - target_ratio) < 0.005:
        return (0, 0, w, h)
    sample_w = 80
    scale = min(1.0, sample_w / max(1, w))
    sw = max(8, int(round(w * scale)))
    sh = max(8, int(round(h * scale)))
    try:
        gray = img.convert("L").resize((sw, sh), Image.Resampling.BILINEAR)
        edges = gray.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(1.1))
        epx = edges.load()
        integ = [[0.0] * (sw + 1) for _ in range(sh + 1)]
        for y in range(sh):
            row_acc = 0.0
            for x in range(sw):
                row_acc += float(epx[x, y])
                integ[y + 1][x + 1] = integ[y][x + 1] + row_acc
    except Exception:  # noqa: BLE001
        integ = None
        sw = sh = 0
    if ratio > target_ratio:
        # Wide image: crop width, slide horizontally.
        win_h_s = sh or max(1, int(round(h * min(1.0, 80 / w))))
        if integ is not None:
            win_w_s = max(1, int(round(win_h_s * target_ratio)))
            if win_w_s >= sw:
                return (0, 0, w, int(round(w / target_ratio)))
            best_x, best_score = 0, -1.0
            for x in range(0, sw - win_w_s + 1):
                s = (integ[win_h_s][x + win_w_s] - integ[0][x + win_w_s]
                     - integ[win_h_s][x] + integ[0][x])
                # tiny centre preference only to break ties on flat images
                centre = 1.0 - abs((x + win_w_s / 2) - sw / 2) / (sw / 2 or 1)
                s_score = s + centre * 0.001
                if s_score > best_score:
                    best_score, best_x = s_score, x
            if best_score <= 0.01:
                best_x = max(0, (sw - win_w_s) // 2)
            left = int(round(best_x * w / sw))
            right = int(round((best_x + win_w_s) * w / sw))
            crop_w = min(w, max(1, int(round(h * target_ratio))))
            if right - left != crop_w:
                right = min(w, left + crop_w)
                if right - left < crop_w:
                    left = max(0, right - crop_w)
            return (left, 0, right, h)
        crop_w = max(1, int(round(h * target_ratio)))
        left = max(0, (w - crop_w) // 2)
        return (left, 0, min(w, left + crop_w), h)
    # Tall image: crop height, slide vertically.
    if integ is not None:
        win_w_s = sw
        win_h_s = max(1, int(round(sw / target_ratio)))
        if win_h_s >= sh:
            return (0, 0, w, h)
        best_y, best_score = 0, -1.0
        for y in range(0, sh - win_h_s + 1):
            s = (integ[y + win_h_s][win_w_s] - integ[y][win_w_s]
                 - integ[y + win_h_s][0] + integ[y][0])
            centre = 1.0 - abs((y + win_h_s / 2) - sh / 2) / (sh / 2 or 1)
            s_score = s + centre * 0.001
            if s_score > best_score:
                best_score, best_y = s_score, y
        if best_score <= 0.01:
            best_y = max(0, (sh - win_h_s) // 2)
        top = int(round(best_y * h / sh))
        bottom = int(round((best_y + win_h_s) * h / sh))
        crop_h = min(h, max(1, int(round(w / target_ratio))))
        if bottom - top != crop_h:
            bottom = min(h, top + crop_h)
            if bottom - top < crop_h:
                top = max(0, bottom - crop_h)
        return (0, top, w, bottom)
    crop_h = max(1, int(round(w / target_ratio)))
    top = max(0, (h - crop_h) // 2)
    return (0, top, w, min(h, top + crop_h))


def smart_crop_16_9(img: Image.Image) -> Image.Image:
    """Smart-crop an image to 16:9 using edge-energy saliency (no upscaling)."""
    box = _crop_energy_box(img, TARGET_ASPECT)
    left, top, right, bottom = box
    if right <= left or bottom <= top:
        return img
    if (left, top, right, bottom) == (0, 0, img.width, img.height):
        return img
    return img.crop((left, top, right, bottom))


def render_hero_variants(img: Image.Image, *, quality: int = WEBP_QUALITY) -> dict[int, bytes]:
    """Smart-crop to 16:9 and render responsive WebP bytes at widths <= source."""
    cropped = smart_crop_16_9(img)
    if cropped.mode not in ("RGB", "RGBA"):
        cropped = cropped.convert("RGB")
    if cropped.mode == "RGBA":
        # Flatten any transparency onto a neutral white canvas for photo cards.
        bg = Image.new("RGB", cropped.size, (255, 255, 255))
        bg.paste(cropped, mask=cropped.getchannel("A"))
        cropped = bg
    src_w, src_h = cropped.size
    widths = [w for w in VARIANT_WIDTHS if w <= src_w]
    native_target = min(src_w, TARGET_WIDTH)
    if not widths or max(widths) < native_target:
        widths.append(native_target)
    widths = sorted(set(w for w in widths if w >= 1))
    out: dict[int, bytes] = {}
    for width in widths:
        height = max(1, int(round(width * 9 / 16)))
        resized = cropped if (width, height) == cropped.size else cropped.resize(
            (width, height), Image.Resampling.LANCZOS
        )
        buf = io.BytesIO()
        try:
            resized.save(buf, format="WEBP", quality=quality, method=4)
        except Exception:  # noqa: BLE001
            resized.convert("RGB").save(buf, format="WEBP", quality=quality)
        out[width] = buf.getvalue()
    return out


# ----------------------------------------------------------------- palette/cards
_CATEGORY_HUE = {
    "Scholarship": 221,
    "Fellowship": 252,
    "Internship": 192,
    "Grant": 162,
    "Award": 42,
    "Awards": 42,
    "Conference": 24,
    "Competition": 286,
    "Workshop": 318,
    "Exchange": 198,
    "Volunteer": 130,
}
_CATEGORY_ICON_PATHS = {
    "Scholarship": "M12 3 1 9l11 6 9-4.91V17h2V9L12 3zm0 13.5L5 12.8v3.7l7 3.5 7-3.5v-3.7L12 16.5z",
    "Fellowship": "M12 2l2.9 6.26L21.5 9.3l-4.9 4.6 1.3 6.7L12 17.3 6.1 20.6l1.3-6.7L2.5 9.3l6.6-1.04L12 2z",
    "Internship": "M9 3h6a2 2 0 0 1 2 2v2h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2h3V5a2 2 0 0 1 2-2zm0 4h6V5H9v2zm-5 4v2h16v-2H4zm7 2h2v2h-2v-2z",
    "Grant": "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 15.9V19h-2v-1.1a4 4 0 0 1-3-3.9h2a2 2 0 0 0 4 0c0-1.1-.9-2-2-2-2.2 0-4-1.8-4-4a4 4 0 0 1 3-3.9V3h2v1.1a4 4 0 0 1 3 3.9h-2a2 2 0 0 0-4 0c0 1.1.9 2 2 2 2.2 0 4 1.8 4 4a4 4 0 0 1-3 3.9z",
    "Award": "M7 3h10v2h4v4a5 5 0 0 1-4.6 5A6 6 0 0 1 13 16.9V19h3v2H8v-2h3v-2.1A6 6 0 0 1 7.6 14 5 5 0 0 1 3 9V5h4V3zm0 4H5v2a3 3 0 0 0 2 2.8V7zm10 0v4.8A3 3 0 0 0 19 9V7h-2z",
    "Awards": "M7 3h10v2h4v4a5 5 0 0 1-4.6 5A6 6 0 0 1 13 16.9V19h3v2H8v-2h3v-2.1A6 6 0 0 1 7.6 14 5 5 0 0 1 3 9V5h4V3zm0 4H5v2a3 3 0 0 0 2 2.8V7zm10 0v4.8A3 3 0 0 0 19 9V7h-2z",
    "Workshop": "M22.7 19l-9.1-9.1c.9-2.3.4-5-1.5-6.9-2-2-5-2.4-7.4-1.3L9 6 6 9 1.6 4.7C.4 7.1.9 10.1 2.9 12.1c1.9 1.9 4.6 2.4 6.9 1.5l9.1 9.1c.4.4 1 .4 1.4 0l2.3-2.3c.5-.4.5-1.1.1-1.4z",
    "Volunteer": "M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z",
    "Conference": "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm6.9 6h-3a15.7 15.7 0 0 0-1.4-3.1A8 8 0 0 1 18.9 8zM12 4c.8 1 1.4 2.3 1.8 4h-3.6C10.6 6.3 11.2 5 12 4zM4.3 14a8 8 0 0 1 0-4h3.4a16.6 16.6 0 0 0 0 4H4.3zm.8 2h3a15.7 15.7 0 0 0 1.4 3.1A8 8 0 0 1 5.1 16zm3.5-2a14.7 14.7 0 0 1 0-4h6.8a14.7 14.7 0 0 1 0 4H8.6zm3.4 6c-.8-1-1.4-2.3-1.8-4h3.6c-.4 1.7-1 3-1.8 4zm1.5-2.2A15.7 15.7 0 0 0 15.1 16h3a8 8 0 0 1-5.4 3.1zM16.3 12a16.6 16.6 0 0 0 0-4h3.4a8 8 0 0 1 0 4h-3.4zm-.6-8.1c.6.9 1.1 2 1.4 3.1h3a8 8 0 0 0-4.4-3.1z",
    "Competition": "M7 3h10v2h4v4a5 5 0 0 1-4.6 5A6 6 0 0 1 13 16.9V19h3v2H8v-2h3v-2.1A6 6 0 0 1 7.6 14 5 5 0 0 1 3 9V5h4V3zm0 4H5v2a3 3 0 0 0 2 2.8V7zm10 0v4.8A3 3 0 0 0 19 9V7h-2z",
    "Exchange": "M21 3 3 10.5l7.2 2.3L12.5 20 21 3zM9.6 11.8l7.4-5-5 7.4-.5 2.8-1.9-5.2z",
    "default": "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 15h-2v-2h2v2zm2.1-6.8-.9.9c-.7.7-1.2 1.3-1.2 2.9h-2v-.5c0-1.1.5-2.1 1.2-2.8l1.2-1.2c.4-.4.6-.9.6-1.5a2 2 0 0 0-4 0H8a4 4 0 1 1 8 0c0 .8-.3 1.5-.9 2.2z",
}


def _hash_bytes(seed: str) -> bytes:
    return hashlib.sha256((seed or "eureka").encode("utf-8")).digest()


def _hsl_hex(h: float, s: float, l: float) -> str:
    h = (h % 360) / 360.0
    s = max(0.0, min(1.0, s))
    l = max(0.0, min(1.0, l))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))


def _category_hue(category: str) -> int:
    key = (category or "").strip().title()
    return _CATEGORY_HUE.get(key, 221)


def palette_for(domain: str, category: str, theme: str = "dark") -> dict:
    """Deterministic brand-matched gradient palette (category hue + domain jitter)."""
    seed = _hash_bytes(f"{domain}|{category}")
    base_h = _category_hue(category) + (seed[0] % 17) - 8
    angle = 115 + (seed[1] % 41)
    if theme == "light":
        return {
            "bg1": _hsl_hex(base_h, 0.68, 0.965),
            "bg2": _hsl_hex(base_h + 18, 0.62, 0.90),
            "accent": _hsl_hex(base_h, 0.78, 0.50),
            "fg": _hsl_hex(base_h, 0.62, 0.20),
            "muted": _hsl_hex(base_h, 0.28, 0.42),
            "grid": _hsl_hex(base_h, 0.50, 0.35),
            "glow": _hsl_hex(base_h + 26, 0.85, 0.72),
            "angle": angle,
            "seed": seed,
        }
    return {
        "bg1": _hsl_hex(base_h, 0.72, 0.205),
        "bg2": _hsl_hex(base_h + 20, 0.76, 0.36),
        "accent": _hsl_hex(base_h + 8, 0.86, 0.62),
        "fg": "#ffffff",
        "muted": "rgba(255,255,255,0.78)",
        "grid": "#ffffff",
        "glow": _hsl_hex(base_h + 34, 0.90, 0.66),
        "angle": angle,
        "seed": seed,
    }


def _initials(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", text or "")
    words = [w for w in words if w.lower() not in ("the", "of", "for", "and", "de", "la", "du")]
    if not words:
        return "EU"
    if len(words) == 1:
        w = words[0]
        return w[:2].upper() if len(w) > 1 else (w + w).upper()
    return (words[0][0] + words[1][0]).upper()


def _category_shape(category: str) -> str:
    key = (category or "").strip().title()
    return _CATEGORY_ICON_PATHS.get(key, _CATEGORY_ICON_PATHS["default"])


def _svg_card_defs(pal: dict, seed: bytes) -> str:
    angle = pal["angle"]
    rad = math.radians(angle)
    x2 = 600 + math.cos(rad) * 700
    y2 = 675 + math.sin(rad) * 700
    return f"""
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="{x2:.0f}" y2="{y2:.0f}" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{pal['bg1']}"/>
      <stop offset="1" stop-color="{pal['bg2']}"/>
    </linearGradient>
    <radialGradient id="glow" cx="82%" cy="18%" r="62%">
      <stop offset="0" stop-color="{pal['glow']}" stop-opacity="{0.34 if pal['fg'] == '#ffffff' else 0.30}"/>
      <stop offset="1" stop-color="{pal['glow']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="grid" width="48" height="48" patternUnits="userSpaceOnUse">
      <path d="M48 0H0V48" fill="none" stroke="{pal['grid']}" stroke-opacity="{0.07 if pal['fg'] == '#ffffff' else 0.08}" stroke-width="1"/>
    </pattern>
    <filter id="soft" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="26"/>
    </filter>
  </defs>
  <rect width="1200" height="675" fill="url(#bg)"/>
  <rect width="1200" height="675" fill="url(#glow)"/>
  <rect width="1200" height="675" fill="url(#grid)"/>
  <g opacity="{0.16 if pal['fg'] == '#ffffff' else 0.12}">
    <circle cx="{950 + (seed[2] % 80)}" cy="{90 + (seed[3] % 60)}" r="230" fill="none" stroke="{pal['fg']}" stroke-width="2"/>
    <circle cx="{950 + (seed[2] % 80)}" cy="{90 + (seed[3] % 60)}" r="150" fill="none" stroke="{pal['fg']}" stroke-width="2"/>
    <rect x="-80" y="{500 + (seed[4] % 50)}" width="360" height="360" rx="96" fill="none" stroke="{pal['fg']}" stroke-width="2" transform="rotate({-18 + seed[5] % 36} 80 680)"/>
  </g>"""


def build_logo_card_svg(*, logo: dict, organizer: str, domain: str, category: str) -> bytes:
    """Compose a 1200x675 SVG card with the official logo centered on a clean canvas."""
    theme = logo.get("theme") or "dark"
    opaque = bool(logo.get("opaque"))
    # High-contrast pairing: dark transparent logo -> light canvas; light or
    # opaque logo -> deep brand canvas (opaque logos sit on a white rounded plate).
    canvas_theme = "light" if (theme == "dark" and not opaque) else "dark"
    pal = palette_for(domain, category, theme=canvas_theme)
    seed = pal["seed"]
    # Fit the logo into a generous whitespace box (never stretch).
    lw = max(1.0, float(logo.get("width") or 512))
    lh = max(1.0, float(logo.get("height") or 512))
    max_box = 270.0 if logo.get("low_res") else 380.0
    if opaque:
        max_box = min(max_box, 300.0) if logo.get("low_res") else 370.0
    scale = min(max_box / lw, max_box / lh)
    # Never display tiny raster assets far above their native size (keeps a
    # 32–48px verified favicon crisp instead of a blurry 270px upscale).
    if logo.get("kind") == "raster":
        native_max = max(lw, lh)
        if logo.get("low_res"):
            scale = min(scale, 2.5)
        elif native_max < max_box and native_max < 200:
            scale = min(scale, 1.0)
    dw, dh = lw * scale, lh * scale
    x = (1200 - dw) / 2
    y = (675 - dh) / 2
    mime = logo.get("mime") or "image/png"
    data = logo.get("data") or b""
    href = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    plate = ""
    if opaque:
        # White-background / opaque logo: frame it on a clean white plate so the
        # original bounding box blends seamlessly into the card.
        pad_x, pad_y = 56, 44
        pw, ph = min(760, dw + pad_x * 2), min(440, dh + pad_y * 2)
        px, py = (1200 - pw) / 2, (675 - ph) / 2
        plate = (
            f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="34" '
            f'fill="#ffffff" fill-opacity="0.97"/>'
            f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="34" '
            f'fill="none" stroke="#ffffff" stroke-opacity="0.35" stroke-width="2"/>'
        )
    elif canvas_theme == "light":
        # subtle white halo plate behind a dark transparent logo
        plate = (
            f'<rect x="{(1200 - dw) / 2 - 56:.1f}" y="{(675 - dh) / 2 - 44:.1f}" '
            f'width="{dw + 112:.1f}" height="{dh + 88:.1f}" rx="36" '
            f'fill="#ffffff" fill-opacity="0.72"/>'
        )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675" role="img" aria-label="{xml_escape(organizer or domain or 'Organisation')} logo">
{_svg_card_defs(pal, seed)}
  {plate}
  <image x="{x:.1f}" y="{y:.1f}" width="{dw:.1f}" height="{dh:.1f}" preserveAspectRatio="xMidYMid meet" href="{href}"/>
</svg>"""
    return svg.encode("utf-8")


def build_monogram_badge_svg(*, organizer: str, domain: str = "") -> bytes:
    """Clean 2-letter monogram badge used when no verified site icon exists."""
    initials = _initials(organizer or domain or "Eureka")
    seed = _hash_bytes(f"{organizer}|{domain}|monogram")
    # Eureka blue family with deterministic subtle hue variation.
    h1 = 221 + (seed[0] % 9) - 4
    c1 = _hsl_hex(h1, 0.82, 0.46)
    c2 = _hsl_hex(h1 + 12, 0.84, 0.30)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512" role="img" aria-label="{xml_escape(organizer or domain or 'Organisation')} monogram">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="512" y2="512" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{c1}"/>
      <stop offset="1" stop-color="{c2}"/>
    </linearGradient>
  </defs>
  <rect x="8" y="8" width="496" height="496" rx="112" fill="url(#bg)"/>
  <rect x="24" y="24" width="464" height="464" rx="98" fill="none" stroke="#ffffff" stroke-opacity="0.22" stroke-width="4"/>
  <circle cx="392" cy="118" r="118" fill="none" stroke="#ffffff" stroke-opacity="0.10" stroke-width="6"/>
  <text x="256" y="326" text-anchor="middle" font-family="Poppins, 'Segoe UI', Arial, Helvetica, sans-serif" font-size="208" font-weight="800" letter-spacing="-6" fill="#ffffff">{xml_escape(initials)}</text>
</svg>"""
    return svg.encode("utf-8")


def make_monogram_logo(organizer: str, domain: str = "") -> dict:
    """Descriptor for the deterministic 2-letter monogram badge (no network)."""
    data = build_monogram_badge_svg(organizer=organizer, domain=domain)
    return {
        "kind": "svg", "mime": "image/svg+xml", "ext": "svg", "data": data,
        "width": 512, "height": 512, "orig_width": 512, "orig_height": 512,
        "theme": "dark", "transparent": False, "opaque": False, "size": 512,
        "low_res": False, "source": "monogram", "origin_url": "",
        "hash": _sha256_hex(data),
    }


def build_monogram_card_svg(*, organizer: str, title: str, domain: str, category: str) -> bytes:
    """Zero-network deterministic 1200x675 SVG cover: category icon + monogram."""
    pal = palette_for(domain or organizer or title, category, theme="dark")
    seed = pal["seed"]
    initials = _initials(organizer or domain or title)
    shape = _category_shape(category)
    tagline = {
        "Scholarship": "STUDY FUNDING",
        "Fellowship": "LEADERSHIP PROGRAMME",
        "Internship": "CAREER EXPERIENCE",
        "Grant": "PROJECT FUNDING",
        "Award": "AWARD & RECOGNITION",
        "Awards": "AWARD & RECOGNITION",
        "Conference": "GLOBAL GATHERING",
        "Competition": "CHALLENGE & PRIZE",
        "Workshop": "HANDS-ON LEARNING",
        "Exchange": "INTERNATIONAL EXCHANGE",
        "Volunteer": "SERVICE & ADVOCACY",
    }.get((category or "").strip().title(), "OPPORTUNITY")
    # Decorative icon ring top-left/right based on hash for subtle variety.
    ring_x = 950 + (seed[2] % 80)
    ring_y = 95 + (seed[3] % 55)
    mon_x = 600 + ((seed[6] % 41) - 20)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675" role="img" aria-label="{xml_escape(organizer or title or 'Opportunity')} cover">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1200" y2="675" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{pal['bg1']}"/>
      <stop offset="1" stop-color="{pal['bg2']}"/>
    </linearGradient>
    <radialGradient id="glow" cx="78%" cy="20%" r="65%">
      <stop offset="0" stop-color="{pal['glow']}" stop-opacity="0.42"/>
      <stop offset="1" stop-color="{pal['glow']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="grid" width="48" height="48" patternUnits="userSpaceOnUse">
      <path d="M48 0H0V48" fill="none" stroke="#ffffff" stroke-opacity="0.07" stroke-width="1"/>
    </pattern>
    <pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1.5" fill="#ffffff" fill-opacity="0.16"/>
    </pattern>
  </defs>
  <rect width="1200" height="675" fill="url(#bg)"/>
  <rect width="1200" height="675" fill="url(#glow)"/>
  <rect width="1200" height="675" fill="url(#grid)"/>
  <g opacity="0.14">
    <circle cx="{ring_x}" cy="{ring_y}" r="240" fill="none" stroke="#ffffff" stroke-width="2"/>
    <circle cx="{ring_x}" cy="{ring_y}" r="160" fill="none" stroke="#ffffff" stroke-width="2"/>
    <rect x="-90" y="510" width="420" height="420" rx="110" fill="url(#dots)" transform="rotate({-16 + seed[5] % 32} 100 690)"/>
  </g>
  <g transform="translate(600 270)">
    <g opacity="0.95">
      <rect x="-132" y="-150" width="264" height="68" rx="34" fill="#ffffff" fill-opacity="0.13"/>
      <rect x="-128" y="-146" width="256" height="60" rx="30" fill="none" stroke="#ffffff" stroke-opacity="0.28" stroke-width="1.5"/>
      <g transform="translate(-108 -134) scale(1.45)">
        <path d="{shape}" fill="{pal['accent']}"/>
      </g>
      <text x="-36" y="-100" font-family="Poppins, 'Segoe UI', Arial, Helvetica, sans-serif" font-size="23" font-weight="600" letter-spacing="3.2" fill="#ffffff" fill-opacity="0.92">{xml_escape(tagline)}</text>
    </g>
    <text x="0" y="128" text-anchor="middle" font-family="Poppins, 'Segoe UI', Arial, Helvetica, sans-serif" font-size="232" font-weight="800" letter-spacing="-6" fill="#ffffff">{xml_escape(initials)}</text>
  </g>
  <text x="600" y="612" text-anchor="middle" font-family="Poppins, 'Segoe UI', Arial, Helvetica, sans-serif" font-size="30" font-weight="600" fill="#ffffff" fill-opacity="0.86">{xml_escape((organizer or domain or 'Eureka').strip()[:44])}</text>
</svg>"""
    return svg.encode("utf-8")


# -------------------------------------------------------------------- storage
class LocalMediaStorage:
    """Filesystem storage for dev/tests (writes under a public directory)."""

    def __init__(self, root_dir: str, public_base: str = "/opportunity-media"):
        self.root = os.path.abspath(root_dir)
        self.public_base = "/" + public_base.strip("/")

    def upload_bytes(self, path: str, data: bytes, content_type: str,
                     cache_control: str = DEFAULT_CACHE_CONTROL) -> str:
        clean = path.replace("\\", "/").lstrip("/")
        if ".." in clean.split("/"):
            raise ValueError("unsafe media path")
        full = os.path.abspath(os.path.join(self.root, *clean.split("/")))
        if not full.startswith(self.root + os.sep) and full != self.root:
            raise ValueError("unsafe media path")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(data)
        return f"{self.public_base}/{clean}"


class SupabaseStorage:
    """Free-tier Supabase Storage uploader (public bucket, service-role key)."""

    def __init__(self, supabase_url: str, service_key: str, bucket: str = DEFAULT_MEDIA_BUCKET,
                 timeout: int = 30):
        self.base = (supabase_url or "").rstrip("/")
        self.key = service_key or ""
        self.bucket = (bucket or DEFAULT_MEDIA_BUCKET).strip()
        self.timeout = timeout
        self._bucket_ready = False
        self._lock = threading.Lock()
        self._session = requests.Session()

    def _headers(self, content_type: str | None = None, extra: dict | None = None) -> dict:
        h = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "x-upsert": "true",
        }
        if content_type:
            h["Content-Type"] = content_type
        if extra:
            h.update(extra)
        return h

    def ensure_bucket(self) -> None:
        with self._lock:
            if self._bucket_ready:
                return
            url = f"{self.base}/storage/v1/bucket"
            payload = {
                "id": self.bucket,
                "name": self.bucket,
                "public": True,
                "file_size_limit": 10 * 1024 * 1024,
                "allowed_mime_types": [
                    "image/webp", "image/png", "image/jpeg", "image/svg+xml", "image/gif",
                ],
            }
            try:
                r = self._session.post(
                    url, headers=self._headers("application/json"), json=payload, timeout=self.timeout
                )
                if r.status_code < 300 or r.status_code == 409 or "already exists" in r.text.lower() or "duplicate" in r.text.lower():
                    self._bucket_ready = True
                    return
                raise RuntimeError(f"bucket create HTTP {r.status_code}: {r.text[:200]}")
            except requests.RequestException as exc:
                raise RuntimeError(f"bucket create failed: {str(exc)[:200]}") from exc

    def public_url(self, path: str) -> str:
        clean = path.replace("\\", "/").lstrip("/")
        return f"{self.base}/storage/v1/object/public/{self.bucket}/{quote(clean, safe='/')}"

    def upload_bytes(self, path: str, data: bytes, content_type: str,
                     cache_control: str = DEFAULT_CACHE_CONTROL) -> str:
        clean = path.replace("\\", "/").lstrip("/")
        self.ensure_bucket()
        last = ""
        for attempt in range(2):
            try:
                r = self._session.post(
                    f"{self.base}/storage/v1/object/{self.bucket}/{quote(clean, safe='/')}",
                    headers=self._headers(content_type, {"cache-control": cache_control}),
                    data=data,
                    timeout=self.timeout,
                )
                if r.status_code < 300:
                    return self.public_url(clean)
                last = f"HTTP {r.status_code}: {r.text[:200]}"
                low = r.text.lower()
                if attempt == 0 and ("bucket" in low or r.status_code == 404):
                    self._bucket_ready = False
                    self.ensure_bucket()
                    continue
                if attempt == 0 and r.status_code >= 500:
                    time.sleep(0.4)
                    continue
                break
            except requests.RequestException as exc:
                last = str(exc)[:200]
                if attempt == 0:
                    time.sleep(0.4)
                    continue
        raise RuntimeError(f"upload failed: {last}")


def build_uploader_from_env(*, dry_run: bool = False):
    """Supabase Storage when configured, else optional local public dir."""
    if dry_run:
        return None
    local_dir = os.getenv("MEDIA_LOCAL_DIR", "").strip()
    if local_dir:
        return LocalMediaStorage(local_dir, os.getenv("MEDIA_PUBLIC_BASE", "/opportunity-media"))
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if url and key:
        return SupabaseStorage(url, key, os.getenv("MEDIA_BUCKET", DEFAULT_MEDIA_BUCKET).strip() or DEFAULT_MEDIA_BUCKET)
    return None


# ------------------------------------------------------- AI visual verification
# Free Gemini vision (existing GEMINI_API_KEY) classifies card pictures as
# people/infrastructure photographs vs flyers/graphics, and verifies that a
# logo belongs to the organiser rather than a sponsor/partner. Everything is
# cached on disk so backfills never repeat a request. Without a key the
# pipeline falls back to metadata rules and still works offline.
_VISION_PHOTO_PROMPT = """You are selecting the cover photograph for an opportunity listing on Eureka (scholarships, fellowships, internships, grants, conferences, competitions, exchanges). Classify the attached image.

STEP 1 — Is this a clean real photograph?
REJECT every flyer, poster, banner, announcement card, share card, infographic, logo, wordmark, emblem, illustration, drawing, painting, 3D render, icon, chart, diagram, screenshot, text-heavy graphic, abstract/tech background, code/binary image, or AI-looking graphic.
ALSO REJECT any photo with an overlaid graphic, watermark, logo, caption, text banner, quote, credit, URL/link or sticker burned into or superimposed on the image.

STEP 2 — Is the subject appropriate and genuinely relevant to THIS opportunity?
ACCEPT only if the photo clearly illustrates this specific opportunity's theme/category/organizer and would not mislead a viewer:
- conference / summit -> conference audience, speakers, lecture hall, delegation
- scholarship / exchange -> university students, campus, graduation, library/study, international students
- fellowship / leadership -> young professionals, leaders meeting/workshop, community project
- internship -> professionals at work, office/team, laboratory/research
- grant / climate / health / research -> volunteers, solar/wind, medical lab/health workers, scientists
- competition / entrepreneurship -> student teams, award ceremony, startup/pitch/workshop
- awards / prizes (category Award ONLY) -> real photographs of trophies, medals, award statuettes, plaques, winners holding trophies/awards, or an award ceremony/stage. This is the one exception to the people/infrastructure rule: return kind "award" for trophy/medal/award-imagery. Still reject illustrations, 3D renders, logos, flat graphics and flyers.
REJECT generic or random buildings, anonymous skylines/real-estate shots, random crowds, unrelated stock photos, and anything only loosely connected to the opportunity.
REJECT political/celebrity/religious/military/news-event photos (politicians, presidents, first ladies, Putin/Trump/Biden/Dalai Lama, soldiers, war, protests).
REJECT images whose main subjects are children/minors, or whose visible region/demographic would clearly mislead about the opportunity's stated location or audience.

Entry source: SOURCE_KIND
Opportunity context: CONTEXT
Return ONLY JSON: {"accept": true|false, "kind": "people"|"infrastructure"|"award"|"reject", "relevance": 0-10, "reason": "short"}.
Accept only when it is a clean real photo AND relevance >= 7."""
_VISION_LOGO_PROMPT = """You verify organisation logos. The organisation is: ORGANIZER (official website domain: DOMAIN).
Look at the attached logo image. Does it belong to THIS organisation itself (its own name/wordmark/emblem/monogram or its own named programme), rather than being a sponsor, partner, funder, client, or unrelated company logo?
Return ONLY JSON: {"match": true|false, "reason": "short"}."""
_VISION_MODEL_FALLBACKS = ("gemini-3.1-flash-lite", "gemini-3.8-flash")
_VISION_LOCK = threading.Lock()
_VISION_CACHE: dict[str, dict] = {}
_VISION_CACHE_READY = False
_VISION_RATE_LOCK = threading.Lock()
_VISION_LAST = {"at": 0.0}
_VISION_COOLDOWN = {"until": 0.0}
_VISION_CLIENT: dict[str, object] = {"key": "", "client": None, "types": None}


def _vision_cache_path() -> str:
    explicit = os.getenv("MEDIA_VISION_CACHE", "").strip()
    if explicit:
        return explicit
    state_dir = os.getenv("MEDIA_VISION_STATE_DIR", "").strip()
    if not state_dir:
        state_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".state")
    return os.path.join(state_dir, "media_vision_cache.json")


def _vision_cache_load() -> None:
    global _VISION_CACHE_READY
    if _VISION_CACHE_READY:
        return
    with _VISION_LOCK:
        if _VISION_CACHE_READY:
            return
        try:
            with open(_vision_cache_path(), "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                for key, val in data.items():
                    if isinstance(val, dict):
                        _VISION_CACHE[str(key)] = val
        except Exception:  # noqa: BLE001
            pass
        _VISION_CACHE_READY = True


def _vision_cache_get(key: str) -> dict | None:
    _vision_cache_load()
    with _VISION_LOCK:
        val = _VISION_CACHE.get(key)
        return dict(val) if isinstance(val, dict) else None


def _vision_cache_put(key: str, value: dict) -> None:
    _vision_cache_load()
    with _VISION_LOCK:
        _VISION_CACHE[key] = dict(value)
        path = _vision_cache_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(_VISION_CACHE, fh, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception:  # noqa: BLE001
            pass


def reset_vision_state() -> None:
    """Clear the in-process vision cache (used by tests)."""
    global _VISION_CACHE_READY
    with _VISION_LOCK:
        _VISION_CACHE.clear()
        _VISION_CACHE_READY = False
    _VISION_LAST["at"] = 0.0
    _VISION_COOLDOWN["until"] = 0.0


def _vision_mark_cooldown(reason: str = "") -> None:
    try:
        cooldown = float(os.getenv("MEDIA_VISION_COOLDOWN_S", "900"))
    except (TypeError, ValueError):
        cooldown = 900.0
    _VISION_COOLDOWN["until"] = max(_VISION_COOLDOWN["until"], time.monotonic() + max(0.0, cooldown))


def _vision_enabled() -> bool:
    if os.getenv("MEDIA_VISION", "1").strip().lower() in ("0", "false", "no", "off"):
        return False
    if time.monotonic() < float(_VISION_COOLDOWN.get("until") or 0.0):
        return False
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def _vision_client():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None, None
    with _VISION_LOCK:
        if _VISION_CLIENT.get("key") == key and _VISION_CLIENT.get("client") is not None:
            return _VISION_CLIENT["client"], _VISION_CLIENT["types"]
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=key)
        except Exception:  # noqa: BLE001
            return None, None
        _VISION_CLIENT.update({"key": key, "client": client, "types": types})
        return client, types


def _vision_throttle() -> None:
    try:
        gap = float(os.getenv("MEDIA_VISION_MIN_INTERVAL", "0.35"))
    except (TypeError, ValueError):
        gap = 0.35
    gap = max(0.0, min(gap, 10.0))
    with _VISION_RATE_LOCK:
        now = time.monotonic()
        wait = _VISION_LAST["at"] + gap - now
        if wait > 0:
            time.sleep(min(wait, 10.0))
        _VISION_LAST["at"] = time.monotonic()


def _extract_json_object(text: str):
    if not text:
        return None
    raw = re.sub(r"```(?:json)?", "", str(text)).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(raw[start:end + 1])
        return obj if isinstance(obj, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _vision_jpeg(img: Image.Image, *, max_side: int = 512, quality: int = 82,
                 background: tuple[int, int, int] | None = None) -> bytes:
    im = img
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        bg_color = background or (255, 255, 255)
        flat = Image.new("RGB", rgba.size, bg_color)
        flat.paste(rgba, mask=rgba.getchannel("A"))
        im = flat
    elif im.mode != "RGB":
        im = im.convert("RGB")
    else:
        im = im.copy()
    im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _vision_generate_json(jpeg: bytes, prompt: str) -> dict | None:
    if not jpeg or not _vision_enabled():
        return None
    client, types = _vision_client()
    if client is None or types is None:
        return None
    models: list[str] = []
    primary = (os.getenv("MEDIA_VISION_MODEL", "").strip()
               or os.getenv("GEMINI_VISION_MODEL", "").strip()
               or "gemini-3.5-flash-lite")
    for m in (primary, *_VISION_MODEL_FALLBACKS):
        if m and m not in models:
            models.append(m)
    try:
        timeout_ms = int(os.getenv("MEDIA_VISION_TIMEOUT_MS", "20000"))
    except (TypeError, ValueError):
        timeout_ms = 20000
    attempts = 2
    for model in models:
        for attempt in range(attempts):
            _vision_throttle()
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=[
                        types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0,
                        response_mime_type="application/json",
                        http_options=types.HttpOptions(timeout=timeout_ms),
                    ),
                )
                parsed = _extract_json_object((getattr(resp, "text", None) or "").strip())
                if isinstance(parsed, dict):
                    return parsed
            except Exception as exc:  # noqa: BLE001
                msg = str(exc).lower()
                code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                if (
                    code == 429
                    or "resource_exhausted" in msg
                    or "quota" in msg
                    or "exceeded your current quota" in msg
                ):
                    # Quota exhausted: stop hammering the API and let the
                    # deterministic metadata relevance checks take over.
                    _vision_mark_cooldown(msg[:120])
                    return None
                retryable = (
                    code in (500, 503)
                    or any(tok in msg for tok in (
                        "503", "unavailable", "timeout", "deadline",
                        "overloaded", "500",
                    ))
                )
                if retryable and attempt + 1 < attempts:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                if retryable:
                    continue  # try next fallback model
                break  # bad model/key for this model; try next model or return None
    return None


def classify_photo_content(img: Image.Image, *, url: str = "", alt: str = "",
                           title: str = "", organizer: str = "",
                           category: str = "", location: str = "",
                           summary: str = "", context_kind: str = "official",
                           use_ai: bool = True) -> dict:
    """Decide whether an image is a clean, relevant opportunity cover photo.

    Returns ``{accepted, kind, reason, source, relevance}`` where ``kind`` is
    ``people``, ``infrastructure``, ``photo`` (metadata-only heuristic) or
    ``reject``. Obvious flyer/logo/share-card names and unsafe subjects
    (politicians, military, etc.) are rejected without AI. When AI vision is
    enabled, an AI verdict is required — an unavailable vision call falls back
    to a safe deterministic card rather than accepting an unchecked image.
    """
    meta = f"{url} {alt}".strip()
    if meta and _GRAPHIC_METADATA_RE.search(meta):
        return {"accepted": False, "kind": "reject", "reason": "graphic_metadata",
                "source": "metadata", "relevance": 0}
    if meta and _UNSAFE_SUBJECT_RE.search(meta):
        return {"accepted": False, "kind": "reject", "reason": "unsafe_subject_metadata",
                "source": "metadata", "relevance": 0}
    award_context = str(category or "").strip().lower() in ("awards", "award")
    award_meta = bool(re.search(r"troph|medal|award|plaque|ceremony|winner|prize", meta, re.I))
    flat_reason = _flat_graphic_reason(img)
    if flat_reason and not (award_context and award_meta):
        return {"accepted": False, "kind": "reject", "reason": flat_reason,
                "source": "image_metrics", "relevance": 0}
    try:
        jpeg = _vision_jpeg(img)
    except Exception:  # noqa: BLE001
        jpeg = b""
    vision_on = bool(use_ai and _vision_enabled())
    context_key = "|".join([
        str(title or "")[:160], str(organizer or "")[:100],
        str(category or "")[:40], str(location or "")[:120],
        str(summary or "")[:300], str(alt or "")[:160],
        str(context_kind or "official")[:20],
    ])
    # Version the cache key whenever the classifier prompt/policy changes, and
    # bind relevance verdicts to the opportunity context (the same stock photo
    # can be relevant to one opportunity but not another).
    cache_key = (
        f"photo-v3:{_sha256_hex(jpeg)}:{_sha256_hex(context_key.encode('utf-8'))[:24]}"
        if (jpeg and vision_on) else ""
    )
    if cache_key:
        cached = _vision_cache_get(cache_key)
        if cached:
            return cached
    if jpeg and vision_on:
        context = (
            f'title="{str(title or "")[:140]}"; category="{str(category or "")[:60]}"; '
            f'organizer="{str(organizer or "")[:100]}"; location="{str(location or "")[:120]}"; '
            f'summary="{str(summary or "")[:300]}"; alt="{str(alt or "")[:180]}"; '
            f'url="{str(url or "")[:180]}"'
        )
        prompt = (
            _VISION_PHOTO_PROMPT
            .replace("SOURCE_KIND", str(context_kind or "official"))
            .replace("CONTEXT", context)
        )
        parsed = _vision_generate_json(jpeg, prompt)
        if isinstance(parsed, dict):
            raw_kind = str(parsed.get("kind") or "").strip().lower()
            kind = raw_kind if raw_kind in ("people", "infrastructure", "award") else "reject"
            if kind == "award" and not award_context:
                kind = "reject"
            try:
                relevance = float(parsed.get("relevance", 10))
            except (TypeError, ValueError):
                relevance = 0.0
            accepted = (
                parsed.get("accept") is True
                and kind in ("people", "infrastructure", "award")
                and relevance >= 7
            )
            verdict = {
                "accepted": accepted,
                "kind": kind if accepted else "reject",
                "reason": str(parsed.get("reason") or "")[:160],
                "source": "ai",
                "relevance": max(0, min(10, int(round(relevance)))),
            }
            if cache_key:
                _vision_cache_put(cache_key, verdict)
            return verdict
        # Vision was requested but unavailable/quota-limited: fall through to
        # the deterministic metadata check below instead of blocking every
        # picture on the platform.
    # Metadata heuristic fallback (offline tests / AI intentionally disabled).
    blob = f"{url} {alt} {title} {category} {summary}".lower()
    if award_context and re.search(
        r"troph|medal|award|plaque|ceremony|winner|prize|statuette|cup", blob
    ):
        return {"accepted": True, "kind": "award", "reason": "award_metadata",
                "source": "heuristic", "relevance": 8}
    if re.search(r"people|student|fellow|scholar|leader|team|women|girls|youth|"
                 r"audience|speaker|researcher|scientist|medical|volunteer|"
                 r"participant|graduate|intern|worker|crowd|conference|workshop|"
                 r"meeting|community|classroom|faculty|mentor|entrepreneur|startup|"
                 r"journalis|nurse|doctor|teacher|professional", blob):
        kind = "people"
    elif re.search(r"campus|building|librar|laborator|\blab\b|institute|university|"
                   r"hospital|bridge|solar|wind|turbine|facility|"
                   r"center|centre|hall|infrastructure|construction|architecture|"
                   r"research|science|engineering|technology|office", blob):
        kind = "infrastructure"
    else:
        kind = "photo"
    return {"accepted": True, "kind": kind, "reason": "metadata_ok",
            "source": "heuristic", "relevance": 8}


def validate_logo_identity(logo: dict, *, organizer: str = "", domain: str = "",
                           use_ai: bool = True) -> dict | None:
    """Check that a raster logo belongs to the organiser (not a sponsor).

    Returns ``{match, reason, source}`` or ``None`` when AI is unavailable or
    the candidate cannot be checked (caller then accepts it on other signals).
    """
    if not logo or logo.get("kind") != "raster" or not use_ai or not _vision_enabled():
        return None
    try:
        img = decode_raster(logo.get("data") or b"")
        if img is None:
            return None
        # Light/white transparent logos need a dark backdrop to stay visible.
        bg = (36, 40, 48) if (logo.get("transparent") and logo.get("theme") == "light") else None
        jpeg = _vision_jpeg(img, max_side=384, quality=84, background=bg)
    except Exception:  # noqa: BLE001
        return None
    cache_key = (
        f"logo:{_sha256_hex(jpeg)}|{str(organizer or '').strip().lower()[:80]}|"
        f"{str(domain or '').strip().lower()[:120]}"
    )
    cached = _vision_cache_get(cache_key)
    if cached:
        return cached
    prompt = (
        _VISION_LOGO_PROMPT
        .replace("ORGANIZER", str(organizer or domain or "this organisation")[:160])
        .replace("DOMAIN", str(domain or "")[:120])
    )
    parsed = _vision_generate_json(jpeg, prompt)
    if not isinstance(parsed, dict):
        return None
    verdict = {
        "match": parsed.get("match") is True,
        "reason": str(parsed.get("reason") or "")[:160],
        "source": "ai",
    }
    _vision_cache_put(cache_key, verdict)
    return verdict


# -------------------------------------------------------------- stock fallback
WIKIMEDIA_UA = (
    "EurekaOpportunityImages/1.0 (https://github.com/Sandy3435/Eureka; "
    "opportunity picture fallback)"
)
_STOCK_LOCK = threading.Lock()
_STOCK_USED: set[str] = set()
_COMMONS_POOLS: dict[str, list[dict]] = {}
_COMMONS_POOL_LOCK = threading.Lock()
_COMMONS_RATE_LOCK = threading.Lock()
_COMMONS_LAST = {"at": 0.0}
_COMMONS_MIN_INTERVAL = float(os.getenv("MEDIA_COMMONS_MIN_INTERVAL", "1.0"))
_BAD_STOCK_TITLE_RE = re.compile(
    r"\b(?:logos?|maps?|diagrams?|charts?|posters?|flyers?|signage|coat of arms|seals?|"
    r"drawings?|paintings?|graphs?|screenshots?|pdf|flags?|banknotes?|stamps?|books?|"
    r"cover|plaque|statue|sculpture|monument|infographic|illustrations?|clipart|"
    r"cartoons?|comics?|sketches?|blueprints?|svg|army|navy|air force|"
    r"marines?|soldiers?|troops?|military|combat|tank|weapons?|rifle|warship|aircraft|"
    r"vehicles?|jeep|trucks?|spangdahlem|church|cathedral|mosque|temple|funeral|"
    r"putin|medvedev|trump|biden|obama|macron|modi|zelensky|valdai|kremlin|"
    r"white house|pentagon|nato|president|prime minister|chancellor|senator|"
    r"congressman|parliament|protest|riot|police|prison|trial|courtroom)\b",
    re.I,
)
_STOCK_INFRASTRUCTURE_QUERIES: dict[str, list[str]] = {
    "Scholarship": [
        "university students walking campus", "university library reading room",
        "graduation ceremony students", "students studying university",
    ],
    "Fellowship": [
        "young professionals conference", "research institute laboratory",
        "university library reading room", "workshop participants discussion",
    ],
    "Internship": [
        "young professionals office meeting", "science laboratory researchers",
        "research laboratory equipment", "team meeting office",
    ],
    "Grant": [
        "community volunteers project", "solar panels field",
        "wind turbines farm", "community garden volunteers",
    ],
    "Award": [
        "trophy award ceremony", "winner holding trophy",
        "gold medal award", "award trophy close up",
        "award ceremony stage",
    ],
    "Awards": [
        "trophy award ceremony", "winner holding trophy",
        "gold medal award", "award trophy close up",
        "award ceremony stage",
    ],
    "Workshop": [
        "students workshop classroom", "hands-on training session",
        "youth leadership workshop", "bootcamp participants laptops",
    ],
    "Volunteer": [
        "community volunteers group", "volunteers planting trees",
        "students volunteering community", "volunteer team charity work",
    ],
    "Conference": [
        "conference audience", "conference speaker stage",
        "university auditorium lecture", "conference hall audience",
    ],
    "Competition": [
        "students competition presentation", "innovation lab students",
        "award ceremony students", "hackathon students",
    ],
    "Exchange": [
        "international students campus", "university students walking campus",
        "students travel airport", "students campus library",
    ],
    "default": [
        "university students campus", "students library studying",
        "research laboratory researchers", "young people workshop",
    ],
}
_STOCK_CATEGORY_QUERIES: dict[str, list[str]] = {
    "Scholarship": [
        "students graduation", "university students smiling",
        "students campus event", "happy students university",
    ],
    "Fellowship": [
        "young leaders meeting", "youth leadership workshop",
        "young people collaboration", "fellows meeting",
    ],
    "Internship": [
        "young professionals meeting", "interns office work",
        "team meeting young", "students internship work",
    ],
    "Grant": [
        "community volunteers project", "young people teamwork",
        "community meeting", "volunteers group photo",
    ],
    "Award": [
        "trophy award", "person holding trophy", "gold medal winner",
        "award trophy close up", "trophy cup", "award ceremony trophy",
    ],
    "Awards": [
        "trophy award", "person holding trophy", "gold medal winner",
        "award trophy close up", "trophy cup", "award ceremony trophy",
    ],
    "Workshop": [
        "students workshop", "hands-on training workshop",
        "youth workshop discussion", "skills training session",
    ],
    "Volunteer": [
        "volunteers group", "community volunteers project",
        "students volunteering", "charity volunteers teamwork",
    ],
    "Conference": [
        "conference audience", "youth forum speaker",
        "people conference hall", "students conference",
    ],
    "Competition": [
        "students award ceremony", "young people celebration",
        "team celebration trophy", "competition winners students",
    ],
    "Exchange": [
        "international students", "students travel airport",
        "young people travel", "exchange students group",
    ],
    "default": [
        "happy youth students", "young people meeting",
        "students campus", "young people workshop",
    ],
}
_STOCK_TOPIC_QUERIES: list[tuple[str, list[str]]] = [
    (r"\b(?:climate|environment(?:al)?|sustainab\w*|green|ecolog\w*|energy|conservation|renewab\w*|solar|wind)\b",
     ["youth climate volunteers", "students planting trees", "solar panels field",
      "wind turbines farm", "university campus trees"]),
    (r"\b(?:health|medical|medicine|pharma\w*|pharmacy|nurs\w*|wellbeing|mental|hospital|vaccin\w*|epidemi\w*)\b|\bpublic health\b",
     ["medical students", "young health workers", "nurses hospital",
      "medical research laboratory", "public health team meeting"]),
    (r"\b(?:tech|technology|computer\w*|ai|data|software|coding|robot\w*|digital|innovation|cyber\w*|informatics|machine learning)\b",
     ["students coding computer", "young engineers workshop", "computer science laboratory",
      "robotics laboratory", "modern research laboratory"]),
    (r"\b(?:business|entrepreneur\w*|finance|financial|econom\w*|management|startup\w*|commerce|trade|marketing)\b",
     ["young entrepreneurs meeting", "business students workshop",
      "business students meeting", "startup office team", "startup pitch event"]),
    (r"\b(?:law|legal|policy|governance|diplom\w*|politics|ethics|peace|democracy|citizenship)\b|\bhuman rights\b|\binternational relations\b",
     ["law students", "youth conference debate", "law library interior",
      "students discussion seminar", "conference audience"]),
    (r"\b(?:photo|photograph\w*|camera|photography)\b",
     ["photography students workshop", "camera crew filming",
      "journalists working", "film production students"]),
    (r"\b(?:art|arts|artist\w*|design\w*|music\w*|film\w*|creative|culture|cultural|writing)\b",
     ["students art workshop", "young artists", "film production students",
      "design students workshop", "photography students workshop"]),
    (r"\b(?:journalis\w*|media|press|newsroom|reporting|broadcast\w*|communication)\b",
     ["journalists working", "newsroom journalists", "reporter interviewing",
      "students journalism", "camera crew filming"]),
    (r"\b(?:education|teaching|teacher\w*|tvet|vocational|curriculum|literacy|training)\b",
     ["adult students classroom", "students vocational training",
      "teacher training workshop", "university students classroom"]),
    (r"\b(?:social work|community development|nonprofit|non-profit|ngo|humanitarian|volunteer\w*)\b",
     ["community volunteers project", "community meeting", "volunteers group photo",
      "young people workshop"]),
    (r"\b(?:research|science|scientific|laborator\w*|stem|physics|chemistry|biology|math\w*|neuro\w*|brain|biotech\w*|genetic\w*)\b",
     ["students laboratory research", "young scientists", "science laboratory equipment",
      "microscope laboratory", "university researchers lab"]),
    (r"\b(?:women|woman|girls|female|gender)\b",
     ["young women students", "women leadership meeting", "women in science laboratory",
      "university campus library"]),
    (r"\b(?:africa|african|kenya|nigerian|nigeria|ghana|rwanda|uganda|ethiopia|tanzania|zambia|malawi)\b|\bsouth africa\b",
     ["african students university", "african university campus", "african professionals meeting",
      "african city skyline"]),
    (r"\b(?:sport|sports|football|soccer|athlet\w*|basketball|olympic\w*|swimming|coaching)\b",
     ["students sports competition", "university sports field",
      "athletes training track", "sports team celebration"]),
    (r"\b(?:engineer\w*|mechanical|electrical|civil|architecture|construction|urban|planning|manufactur\w*|oil|gas|petroleum|mining)\b",
     ["engineering students project", "young engineers team", "makers workshop",
      "engineering laboratory students", "architecture students model"]),
    (r"\b(?:philosophy|humanities|history|literature|psychology|sociology|anthropology)\b|\bdevelopment studies\b",
     ["students library studying", "university library reading room",
      "students discussion seminar", "students group discussion"]),
    (r"\b(?:conference|summit|forum|symposium|convention|congress)\b",
     ["conference audience", "conference speaker stage", "university auditorium lecture",
      "conference hall audience", "students conference"]),
    (r"\b(?:essay|writing|composition|debate|quiz)\b",
     ["students library studying", "university library reading room",
      "youth conference debate", "students discussion seminar"]),
    (r"\b(?:water|sanitation|agricultur\w*|farm\w*|food|rural|irrigation|fisher\w*)\b",
     ["students planting trees", "young farmers field", "community volunteers project",
      "university agriculture students"]),
    (r"\b(?:aviation|aerospace|space|astronomy|satellite\w*|transport\w*|logistics|tourism|hospitality)\b",
     ["airport terminal interior", "students engineering project", "space research laboratory",
      "tourism students group"]),
    (r"\b(?:disabilit\w*|inclusion|accessib\w*|refugee\w*|migrant\w*|indigenous|minority|diversity)\b",
     ["community volunteers group", "young people workshop", "students group discussion",
      "volunteers community project"]),
]
_STOCK_GLOBAL_QUERIES = [
    "happy youth students", "university students campus", "young people meeting",
    "university library students", "students campus", "youth workshop",
    "volunteers group photo", "young people teamwork", "students group discussion",
    "youth volunteers community",
]


def reset_stock_state() -> None:
    """Clear in-process stock caches (used by tests)."""
    with _STOCK_LOCK:
        _STOCK_USED.clear()
    with _COMMONS_POOL_LOCK:
        _COMMONS_POOLS.clear()
    _COMMONS_LAST["at"] = 0.0


def seed_used_stock(urls) -> None:
    """Remember already-used stock URLs so new rows pick different pictures."""
    with _STOCK_LOCK:
        for u in urls or []:
            key = _normalize_asset_url(str(u or ""))
            if key:
                _STOCK_USED.add(key)


def _stock_key_used(*urls: str) -> bool:
    keys = [_normalize_asset_url(str(u or "")) for u in urls]
    with _STOCK_LOCK:
        return any(k and k in _STOCK_USED for k in keys)


def _mark_stock_used(*urls: str) -> None:
    with _STOCK_LOCK:
        for u in urls:
            key = _normalize_asset_url(str(u or ""))
            if key:
                _STOCK_USED.add(key)


def _reserve_stock(*urls: str) -> bool:
    """Atomically reserve one or more stock keys; False if any was already used."""
    keys = []
    for u in urls:
        key = _normalize_asset_url(str(u or "")) or str(u or "").strip()
        if key:
            keys.append(key)
    if not keys:
        return False
    with _STOCK_LOCK:
        if any(k in _STOCK_USED for k in keys):
            return False
        for k in keys:
            _STOCK_USED.add(k)
        return True


_STOCK_GENERIC_TOKENS = {
    "the", "and", "for", "with", "from", "that", "this", "your", "you",
    "free", "photo", "stock", "image", "photos", "a", "an", "of", "in",
    "on", "at", "to", "is", "are", "people", "young", "student", "students",
    "university", "college", "campus", "school", "international", "happy",
    "smiling", "smile", "walking", "studying", "study", "group", "team",
    "meeting", "workshop", "community", "volunteers", "volunteer", "project",
    "professionals", "professional", "office", "work", "workers", "event",
    "program", "programme", "global", "world", "youth", "education",
}


def _stock_candidate_score(item: dict, query: str, title: str, category: str,
                           organizer: str = "") -> float:
    """Rank a stock candidate by how specifically its alt text matches the theme."""
    alt = str(item.get("alt") or "").lower()
    if not alt:
        return 0.0
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "your", "you",
        "free", "photo", "stock", "image", "photos", "a", "an", "of", "in",
        "on", "at", "to", "is", "are",
    }
    def _tokens(text: str) -> set[str]:
        return {
            w for w in re.findall(r"[a-z]{3,}", text.lower())
            if w not in stop
        } or set()
    q_tokens = _tokens(query)
    title_tokens = _tokens(f"{title} {category} {organizer}") - q_tokens
    alt_words = {w for w in re.findall(r"[a-z]{3,}", alt)}

    def _matches(tok: str) -> bool:
        if tok in alt_words:
            return True
        if len(tok) >= 5:
            stem = tok[:6]
            return any(w.startswith(stem) for w in alt_words if len(w) >= 5)
        return False

    score = 0.0
    score += sum((0.5 if tok in _STOCK_GENERIC_TOKENS else 3.0) for tok in q_tokens if _matches(tok))
    score += sum((0.25 if tok in _STOCK_GENERIC_TOKENS else 1.5) for tok in title_tokens if _matches(tok))
    # A match on only generic words ("students", "meeting") is not specific
    # enough on its own: require a topic/category-defining word.
    if re.search(r"close[- ]?up|portrait|selfie", alt):
        score -= 0.5
    return score


def _validate_stock_candidate(fetched: dict | None, *, url: str, alt: str,
                              context: dict, context_kind: str = "stock") -> tuple[dict | None, dict | None]:
    """Decode/validate + vision relevance check for one downloaded stock photo."""
    if not fetched or fetched.get("kind") != "raster":
        return None, None
    img = decode_raster(fetched["data"])
    if img is None or hero_dimension_problem(img.width, img.height):
        return None, None
    if img.width < STOCK_MIN_WIDTH or img.height < STOCK_MIN_HEIGHT:
        return None, None
    if transparent_ratio(img) > 0.35:
        return None, None
    if not _image_is_colorful(img):
        return None, None
    verdict = classify_photo_content(
        img,
        url=url,
        alt=alt,
        title=str(context.get("title") or ""),
        organizer=str(context.get("organizer") or ""),
        category=str(context.get("category") or ""),
        location=str(context.get("location") or ""),
        summary=str(context.get("summary") or ""),
        context_kind=context_kind,
    )
    if not verdict.get("accepted"):
        return None, verdict
    return img, verdict


def stock_queries(category: str, title: str = "", *, organizer: str = "",
                  summary: str = "", location: str = "") -> list[str]:
    """Ordered thematic search queries for a category + opportunity title.

    Topic-specific queries come first so a brain-science lab, journalism
    fellowship or climate grant gets relevant photos, not a generic office.
    """
    key = (category or "").strip().title()
    out: list[str] = []
    title_text = f"{title or ''} {organizer or ''} {location or ''}".lower()
    desc_text = str(summary or "")[:260].lower()
    # Title/organiser-matched topics win; summary-only matches come later.
    primary_topics: list[str] = []
    secondary_topics: list[str] = []
    for pattern, queries in _STOCK_TOPIC_QUERIES:
        is_region = pattern.startswith(r"\b(?:africa")
        if re.search(pattern, title_text, re.I):
            primary_topics.extend(queries)
        elif not is_region and desc_text and re.search(pattern, desc_text, re.I):
            secondary_topics.extend(queries)
    out.extend(primary_topics)
    out.extend(secondary_topics)
    people = list(_STOCK_CATEGORY_QUERIES.get(key, _STOCK_CATEGORY_QUERIES["default"]))
    infra = list(_STOCK_INFRASTRUCTURE_QUERIES.get(key, _STOCK_INFRASTRUCTURE_QUERIES["default"]))
    category_queries: list[str] = []
    for i in range(max(len(people), len(infra))):
        if i < len(people):
            category_queries.append(people[i])
        if i < len(infra):
            category_queries.append(infra[i])
    if key in ("Award", "Awards"):
        # Award uses the trophy/medal/ceremony exception first regardless of
        # incidental title topics (e.g. "Education" in an award name).
        out = category_queries + out
    else:
        out.extend(category_queries)
    out.extend(_STOCK_GLOBAL_QUERIES)
    # Broader fallback pool from every category so large catalogues stay varied.
    for cat_key, queries in _STOCK_CATEGORY_QUERIES.items():
        out.extend(queries)
        out.extend(_STOCK_INFRASTRUCTURE_QUERIES.get(cat_key, []))
    seen: set[str] = set()
    ordered: list[str] = []
    for q in out:
        qn = " ".join(str(q).split()).strip()
        if qn and qn.lower() not in seen:
            seen.add(qn.lower())
            ordered.append(qn)
    return ordered


def _flat_graphic_reason(img: Image.Image) -> str:
    """Detect logos / illustrations / flyers / app-promo cards without vision.

    Deterministic guard used when no AI verdict is available:
      * one dominant colour covering most of the canvas => flat graphic / logo;
      * top three colours covering most of the canvas => vector illustration;
      * a large share of near-uniform 8x8 blocks => text-heavy poster/banner
        or flat app-promo card;
      * almost no luminance variation => blank gradient placeholder.
    """
    if os.getenv("MEDIA_FLAT_GUARD", "1").strip().lower() in ("0", "false", "no", "off"):
        return ""
    try:
        base = img.convert("RGB")
        w, h = base.size
        if w <= 0 or h <= 0:
            return ""
        tw = 96 if w >= h else max(32, int(round(96 * w / h)))
        th = max(32, int(round(tw * h / w)))
        small = base.resize((tw, th), Image.Resampling.BILINEAR)
        total = tw * th
        quant16 = small.quantize(colors=16).convert("RGB")
        c16 = sorted((c for c, _ in (quant16.getcolors(total) or [])), reverse=True)
        top1 = (c16[0] if c16 else 0) / float(total)
        quant8 = small.quantize(colors=8).convert("RGB")
        c8 = sorted((c for c, _ in (quant8.getcolors(total) or [])), reverse=True)
        top3 = sum(c8[:3]) / float(total)
        gray_img = small.convert("L")
        gray_std = ImageStat.Stat(gray_img).stddev[0]
        raw = list(gray_img.tobytes())
        gray = [raw[y * tw:(y + 1) * tw] for y in range(th)]
        flat = 0
        blocks = 0
        for by in range(0, max(0, th - 7), 4):
            for bx in range(0, max(0, tw - 7), 4):
                vals = [gray[by + dy][bx + dx] for dy in range(8) for dx in range(8)]
                if not vals:
                    continue
                mean = sum(vals) / 64.0
                std = (sum((v - mean) ** 2 for v in vals) / 64.0) ** 0.5
                blocks += 1
                if std < 6.0:
                    flat += 1
        flat_share = flat / blocks if blocks else 0.0
        try:
            unique_colors = len(small.getcolors(total) or [])
        except Exception:  # noqa: BLE001
            unique_colors = total
        # Text-line detector: posters/flyers have rows with dozens of sharp
        # alternating dark/light transitions (letters); real photos rarely do.
        lw = 320
        lh = max(32, int(round(lw * h / w)))
        line_img = base.convert("L").resize((lw, lh), Image.Resampling.BILINEAR)
        line_px = list(line_img.tobytes())
        max_changes = 0
        for y in range(lh):
            row = line_px[y * lw:(y + 1) * lw]
            changes = 0
            prev_sign = 0
            for x in range(1, lw):
                d = row[x] - row[x - 1]
                if d >= 28 or d <= -28:
                    sign = 1 if d > 0 else -1
                    if prev_sign and sign != prev_sign:
                        changes += 1
                    prev_sign = sign
            if changes > max_changes:
                max_changes = changes
    except Exception:  # noqa: BLE001
        return ""
    if top1 >= 0.48:
        return "flat_graphic_or_logo"
    if gray_std < 8.0:
        return "blank_or_flat_placeholder"
    if top3 >= 0.58:
        return "flat_illustration_or_graphic"
    if max_changes >= 95:
        return "text_heavy_flyer_or_poster"
    if flat_share >= 0.44:
        return "flat_graphic_or_banner"
    # Flat canvases with a small colour palette are promo cards/app banners/3D
    # graphics (photos with dark/plain backdrops keep thousands of colours).
    if flat_share >= 0.23 and unique_colors < 3800:
        return "flat_graphic_or_banner"
    return ""


def _image_is_colorful(img: Image.Image, min_saturation: float = 20.0) -> bool:
    """Reject black-and-white / archival photos for the cheerful stock tier."""
    try:
        small = img.convert("RGB").resize((64, 36))
        hsv = small.convert("HSV")
        sat = float(ImageStat.Stat(hsv.getchannel("S")).mean[0])
        gray = ImageStat.Stat(small.convert("L")).stddev[0]
        # Flat/blank images are useless too.
        return sat >= min_saturation and gray >= 12.0
    except Exception:  # noqa: BLE001
        return True


def _clean_wikimedia_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    text = (
        text.replace("&amp;", "&").replace("&#039;", "'").replace("&quot;", '"')
        .replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
    )
    text = re.sub(r"\s+", " ", text).strip(" ,;.-")
    return text


def _commons_get_json(url: str, params: dict, timeout: float = 10.0):
    """Rate-limited, retrying JSON GET for the free Wikimedia APIs."""
    for attempt in range(3):
        with _COMMONS_RATE_LOCK:
            wait = _COMMONS_LAST["at"] + _COMMONS_MIN_INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(min(wait, 2.5))
            _COMMONS_LAST["at"] = time.monotonic()
        try:
            r = requests.get(
                url, params=params,
                headers={"User-Agent": WIKIMEDIA_UA, "Accept": "application/json"},
                timeout=timeout,
            )
        except Exception:  # noqa: BLE001
            time.sleep(0.6 * (attempt + 1))
            continue
        if r.status_code == 200:
            try:
                return r.json()
            except Exception:  # noqa: BLE001
                return None
        if r.status_code == 429:
            try:
                retry = float(r.headers.get("Retry-After") or 3)
            except (TypeError, ValueError):
                retry = 3.0
            time.sleep(min(max(retry, 1.0), 10.0))
            continue
        if r.status_code >= 500:
            time.sleep(0.8 * (attempt + 1))
            continue
        return None
    return None


def _commons_pool(query: str, timeout: float = 10.0) -> list[dict]:
    """Return (and cache) licensed HD landscape photo candidates for a query."""
    qkey = " ".join(query.lower().split())
    with _COMMONS_POOL_LOCK:
        if qkey in _COMMONS_POOLS:
            return list(_COMMONS_POOLS[qkey])
        pool: list[dict] = []
        search = _commons_get_json(
            "https://commons.wikimedia.org/w/rest.php/v1/search/page",
            {"q": query, "limit": 30}, timeout,
        )
        pages = search.get("pages", []) if isinstance(search, dict) else []
        titles: list[str] = []
        seen_titles: set[str] = set()
        for p in pages:
            title = str((p or {}).get("title") or "").strip()
            if not title.startswith("File:") or title in seen_titles:
                continue
            if not re.search(r"\.(?:jpe?g|png|webp)$", title, re.I):
                continue
            if _BAD_STOCK_TITLE_RE.search(title):
                continue
            # Skip archival/historical collections (1800s/1900s) for the stock tier.
            if re.search(r"\b(?:18|19)\d{2}\b", title):
                continue
            seen_titles.add(title)
            titles.append(title)
            if len(titles) >= 24:
                break
        if titles:
            info = _commons_get_json(
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query", "format": "json",
                    "titles": "|".join(titles),
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata|canonicaltitle",
                    "iiurlwidth": STOCK_THUMB_WIDTH,
                },
                timeout,
            )
            order = {t: i for i, t in enumerate(titles)}
            pages_map = (info.get("query") or {}).get("pages", {}) if isinstance(info, dict) else {}
            rows: list[tuple[int, int, dict]] = []
            for p in pages_map.values():
                if not isinstance(p, dict):
                    continue
                title = str(p.get("title") or "").strip()
                ii = (p.get("imageinfo") or [{}])[0]
                if not isinstance(ii, dict):
                    continue
                width, height = int(ii.get("width") or 0), int(ii.get("height") or 0)
                mime = str(ii.get("mime") or "").lower()
                if mime not in ("image/jpeg", "image/png", "image/webp"):
                    continue
                if width < STOCK_MIN_WIDTH or height < STOCK_MIN_HEIGHT:
                    continue
                if not (HERO_ASPECT_MIN <= width / max(1, height) <= HERO_ASPECT_MAX):
                    continue
                em = ii.get("extmetadata") or {}
                lic = _clean_wikimedia_text((em.get("LicenseShortName") or {}).get("value") or "")
                if not re.match(r"^(?:cc0|public domain|pd|cc by)", lic, re.I):
                    continue
                if re.search(r"(?:^|[- ])(?:nc|nd)(?:[- ]|$)|noncommercial|no ?deriv", lic, re.I):
                    continue
                artist = _clean_wikimedia_text((em.get("Artist") or {}).get("value") or "")
                if not artist:
                    artist = _clean_wikimedia_text((em.get("Credit") or {}).get("value") or "")
                if not artist:
                    artist = "Wikimedia Commons contributor"
                if len(artist) > 70:
                    artist = artist[:67].rstrip() + "…"
                original = str(ii.get("url") or "")
                thumb = str(ii.get("thumburl") or "")
                download = thumb if (width > STOCK_THUMB_WIDTH + 200 and thumb) else (original or thumb)
                if not download:
                    continue
                attribution = f"Photo: {artist} / Wikimedia Commons ({lic})"[:240]
                hd_rank = 0 if (width >= STOCK_HD_WIDTH and height >= STOCK_HD_HEIGHT) else 1
                rows.append((hd_rank, order.get(title, 999), {
                    "url": original or download,
                    "download_url": download,
                    "landing_url": str(ii.get("descriptionurl") or original or download),
                    "width": width, "height": height, "title": title,
                    "license": lic, "artist": artist, "attribution": attribution,
                }))
            rows.sort(key=lambda item: (item[0], item[1]))
            pool = [item[2] for item in rows]
        _COMMONS_POOLS[qkey] = pool
        return list(pool)


def fetch_commons_stock_image(category: str, title: str = "", *,
                              timeout=(6, 12), context: dict | None = None) -> dict | None:
    """Free HD thematic stock fallback from Wikimedia Commons (opt-in only)."""
    context = context or {}
    for query in stock_queries(
        category, title,
        organizer=str(context.get("organizer") or ""),
        summary=str(context.get("summary") or ""),
        location=str(context.get("location") or ""),
    ):
        try:
            pool = _commons_pool(query)
        except Exception:  # noqa: BLE001
            pool = []
        for cand in pool:
            download_url = str(cand.get("download_url") or "")
            original_url = str(cand.get("url") or "")
            landing_url = str(cand.get("landing_url") or "")
            if _stock_key_used(download_url, original_url, landing_url):
                continue
            # Reserve before downloading so concurrent workers never pick the
            # same stock picture for two different opportunities.
            _mark_stock_used(download_url, original_url, landing_url)
            fetched = fetch_image(download_url, timeout=timeout, ua=WIKIMEDIA_UA)
            if (not fetched or fetched.get("kind") != "raster") and original_url and original_url != download_url:
                fetched = fetch_image(original_url, timeout=timeout, ua=WIKIMEDIA_UA)
            if not fetched or fetched.get("kind") != "raster":
                continue
            img = decode_raster(fetched["data"])
            if img is None or hero_dimension_problem(img.width, img.height):
                continue
            if img.width < STOCK_MIN_WIDTH or img.height < STOCK_MIN_HEIGHT:
                continue
            if transparent_ratio(img) > 0.35:
                continue
            if not _image_is_colorful(img):
                continue
            verdict = classify_photo_content(
                img,
                url=str(cand.get("landing_url") or original_url or download_url),
                alt=str(cand.get("title") or ""),
                title=str(context.get("title") or title),
                organizer=str(context.get("organizer") or ""),
                category=str(context.get("category") or category),
                location=str(context.get("location") or ""),
                summary=str(context.get("summary") or ""),
                context_kind="stock",
            )
            if not verdict.get("accepted"):
                continue
            return {
                "data": fetched["data"], "img": img,
                "url": str(cand.get("landing_url") or original_url or download_url),
                "attribution": str(cand.get("attribution") or "")[:240],
                "provider": "wikimedia_commons",
                "content_kind": verdict.get("kind") or "",
            }
    return None


def _stock_queries_for(category: str, title: str, context: dict) -> list[str]:
    return stock_queries(
        category, title,
        organizer=str(context.get("organizer") or ""),
        summary=str(context.get("summary") or ""),
        location=str(context.get("location") or ""),
    )


def _fetch_pexels_stock(category: str, title: str, api_key: str,
                        timeout=(6, 12), context: dict | None = None) -> dict | None:
    context = context or {}
    queries = _stock_queries_for(category, title, context)[:6]
    for query in queries:
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "orientation": "landscape", "size": "large", "per_page": 15},
                headers={"Authorization": api_key},
                timeout=timeout,
            )
            if r.status_code != 200:
                continue
            photos = (r.json() or {}).get("photos") or []
        except Exception:  # noqa: BLE001
            continue
        for photo in photos:
            if not isinstance(photo, dict):
                continue
            src = photo.get("src") or {}
            url = src.get("original") or src.get("large2x") or src.get("large") or ""
            if not url:
                continue
            landing = str(photo.get("url") or url)
            pid = str(photo.get("id") or "")
            keys = (url, landing, f"pexels:{pid}" if pid else "")
            if not _reserve_stock(*keys):
                continue
            w = int(photo.get("width") or 0)
            h = int(photo.get("height") or 0)
            if w and h and (hero_dimension_problem(w, h) or w < STOCK_MIN_WIDTH or h < STOCK_MIN_HEIGHT):
                continue
            fetched = fetch_image(url, timeout=timeout)
            img, verdict = _validate_stock_candidate(
                fetched, url=landing, alt=str(photo.get("alt") or ""),
                context={"title": title, **context}, context_kind="stock",
            )
            if img is None:
                continue
            photographer = str(photo.get("photographer") or "Pexels contributor").strip()
            return {
                "data": fetched["data"], "img": img, "url": landing,
                "attribution": f"Photo by {photographer} on Pexels", "provider": "pexels",
                "content_kind": (verdict or {}).get("kind") or "",
                "alt": str(photo.get("alt") or "").strip()[:300],
            }
    return None


def _fetch_unsplash_stock(category: str, title: str, access_key: str,
                          timeout=(6, 12), context: dict | None = None) -> dict | None:
    context = context or {}
    queries = _stock_queries_for(category, title, context)[:6]
    for query in queries:
        try:
            r = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": 15, "orientation": "landscape",
                        "content_filter": "high"},
                headers={"Authorization": f"Client-ID {access_key}"},
                timeout=timeout,
            )
            if r.status_code != 200:
                continue
            photos = (r.json() or {}).get("results") or []
        except Exception:  # noqa: BLE001
            continue
        for photo in photos:
            if not isinstance(photo, dict):
                continue
            urls = photo.get("urls") if isinstance(photo.get("urls"), dict) else {}
            url = urls.get("regular") or urls.get("full") or urls.get("small") or ""
            if not url:
                continue
            links = photo.get("links") if isinstance(photo.get("links"), dict) else {}
            landing = str(links.get("html") or photo.get("id") or url)
            pid = str(photo.get("id") or "")
            if not _reserve_stock(url, landing, f"unsplash:{pid}" if pid else ""):
                continue
            w = int(photo.get("width") or 0)
            h = int(photo.get("height") or 0)
            if w and h and (hero_dimension_problem(w, h) or w < STOCK_MIN_WIDTH or h < STOCK_MIN_HEIGHT):
                continue
            fetched = fetch_image(url, timeout=timeout)
            alt = str(photo.get("alt_description") or photo.get("description") or "")
            img, verdict = _validate_stock_candidate(
                fetched, url=landing, alt=alt,
                context={"title": title, **context}, context_kind="stock",
            )
            if img is None:
                continue
            user = photo.get("user") if isinstance(photo.get("user"), dict) else {}
            photographer = str(user.get("name") or "Unsplash contributor").strip()
            return {
                "data": fetched["data"], "img": img, "url": landing,
                "attribution": f"Photo by {photographer} on Unsplash",
                "provider": "unsplash",
                "content_kind": (verdict or {}).get("kind") or "",
                "alt": alt[:300],
            }
    return None


def _fetch_pixabay_stock(category: str, title: str, api_key: str,
                         timeout=(6, 12), context: dict | None = None) -> dict | None:
    context = context or {}
    queries = _stock_queries_for(category, title, context)[:6]
    for query in queries:
        try:
            r = requests.get(
                "https://pixabay.com/api/",
                params={"key": api_key, "q": query, "image_type": "photo",
                        "orientation": "horizontal", "per_page": 20, "safesearch": "true"},
                timeout=timeout,
            )
            if r.status_code != 200:
                continue
            photos = (r.json() or {}).get("hits") or []
        except Exception:  # noqa: BLE001
            continue
        for photo in photos:
            if not isinstance(photo, dict):
                continue
            url = photo.get("largeImageURL") or photo.get("webformatURL") or ""
            if not url:
                continue
            landing = str(photo.get("pageURL") or url)
            pid = str(photo.get("id") or "")
            if not _reserve_stock(url, landing, f"pixabay:{pid}" if pid else ""):
                continue
            fetched = fetch_image(url, timeout=timeout)
            alt = str(photo.get("tags") or "")
            img, verdict = _validate_stock_candidate(
                fetched, url=landing, alt=alt,
                context={"title": title, **context}, context_kind="stock",
            )
            if img is None:
                continue
            photographer = str(photo.get("user") or "Pixabay contributor").strip()
            return {
                "data": fetched["data"], "img": img, "url": landing,
                "attribution": f"Photo by {photographer} on Pixabay",
                "provider": "pixabay",
                "content_kind": (verdict or {}).get("kind") or "",
                "alt": alt[:300],
            }
    return None


def _fetch_pexels_web_stock(category: str, title: str, timeout=(6, 12),
                            context: dict | None = None) -> dict | None:
    """No-key Pexels search-page provider backed by the cached local pool."""
    context = context or {}
    try:
        import stock_web
    except Exception:  # noqa: BLE001
        return None
    queries = _stock_queries_for(category, title, context)
    attempted = 0
    max_attempts = int(os.getenv("MEDIA_STOCK_CANDIDATES", "16") or 16)
    allow_scrape = os.getenv("MEDIA_STOCK_NO_SCRAPE", "0").strip().lower() in ("0", "false", "no", "off")
    for query in queries[:18]:
        try:
            items = stock_web.get_query_items(query, allow_scrape=allow_scrape)
        except Exception:  # noqa: BLE001
            items = []
        if not items:
            continue
        organizer = str(context.get("organizer") or "")
        scored = [
            (_stock_candidate_score(item, query, title, category, organizer), idx, item)
            for idx, item in enumerate(items)
        ]
        # Require real alt-text overlap with the query/opportunity: Pexels
        # search pages occasionally include unrelated sponsored/related photos,
        # so a candidate must describe something thematically connected.
        positive = [
            row for row in scored
            if row[0] >= 1.5 and str(row[2].get("alt") or "").strip()
        ]
        ranked = sorted(positive, key=lambda row: (-row[0], row[1]))
        for _score, _idx, item in ranked[:5]:
            if attempted >= max_attempts:
                return None
            pid = str(item.get("id") or "")
            keys = (item.get("hd_url") or "", item.get("landing") or "",
                    f"pexels:{pid}" if pid else "")
            if not _reserve_stock(*keys):
                continue
            attempted += 1
            fetched = fetch_image(str(item.get("hd_url") or ""), timeout=timeout)
            img, verdict = _validate_stock_candidate(
                fetched, url=str(item.get("landing") or ""),
                alt=str(item.get("alt") or ""),
                context={"title": title, **context}, context_kind="stock",
            )
            if img is None:
                continue
            return {
                "data": fetched["data"], "img": img,
                "url": str(item.get("landing") or item.get("hd_url") or ""),
                "attribution": "Photo from Pexels (free to use)",
                "provider": "pexels_web",
                "content_kind": (verdict or {}).get("kind") or "",
                "alt": str(item.get("alt") or "").strip()[:300],
            }
    return None


def fetch_stock_image(category: str, title: str = "", *, api_key: str = "",
                      timeout=(6, 12), context: dict | None = None) -> dict | None:
    """Free themed HD photo fallback from Pexels / Unsplash / Pixabay.

    Provider order: official API keys when configured (``PEXELS_API_KEY``,
    ``UNSPLASH_ACCESS_KEY``, ``PIXABAY_API_KEY``), then the cached Pexels
    search-page provider (no key needed). Every candidate is checked by the
    relevance vision classifier before it can be used. Wikimedia Commons is
    opt-in only via ``MEDIA_STOCK_PROVIDER=wikimedia`` (its generic search
    results are too unreliable for opportunity covers by default).
    Set ``MEDIA_STOCK=0`` to disable stock fallback entirely.
    """
    if os.getenv("MEDIA_STOCK", "1").strip().lower() in ("0", "false", "no", "off"):
        return None
    context = context or {}
    provider = os.getenv("MEDIA_STOCK_PROVIDER", "").strip().lower()
    if provider == "wikimedia":
        return fetch_commons_stock_image(category, title, timeout=timeout, context=context)
    key = (api_key or os.getenv("PEXELS_API_KEY", "")).strip()
    if key:
        try:
            result = _fetch_pexels_stock(category, title, key, timeout, context=context)
        except Exception:  # noqa: BLE001
            result = None
        if result is not None:
            return result
    unsplash_key = (os.getenv("UNSPLASH_ACCESS_KEY", "")
                    or os.getenv("UNSPLASH_API_KEY", "")).strip()
    if unsplash_key:
        try:
            result = _fetch_unsplash_stock(category, title, unsplash_key, timeout, context=context)
        except Exception:  # noqa: BLE001
            result = None
        if result is not None:
            return result
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if pixabay_key:
        try:
            result = _fetch_pixabay_stock(category, title, pixabay_key, timeout, context=context)
        except Exception:  # noqa: BLE001
            result = None
        if result is not None:
            return result
    if provider not in ("", "auto", "pexels", "pexels_web"):
        return None
    return _fetch_pexels_web_stock(category, title, timeout, context=context)


# -------------------------------------------------------------------- resolver
class MediaResolution:
    def __init__(self, fields: dict, report: dict):
        self.fields = fields
        self.report = report


class MediaResolver:
    """Resolve and cache official media for opportunities.

    Shared across one scraper run / backfill process so multiple opportunities
    from the same organisation reuse its verified logo, card and hero dedup set.
    """

    def __init__(self, uploader=None, *, dry_run: bool = False,
                 image_fetcher=None, page_fetcher=None, text_fetcher=None,
                 stock_fetcher=None, media_renderer=None, ua: str = DEFAULT_UA,
                 timeout=(5, 10), max_hero_candidates: int = 12,
                 max_logo_candidates: int = 10, content_classifier=None,
                 logo_validator=None):
        self.uploader = uploader
        self.dry_run = bool(dry_run)
        self.image_fetcher = image_fetcher or fetch_image
        self.page_fetcher = page_fetcher or fetch_html_page
        self.text_fetcher = text_fetcher or fetch_text
        # Stock/web-search fallback is retired: keep the attribute only for
        # backwards-compatible constructor calls; resolve() never uses it.
        self.stock_fetcher = stock_fetcher
        # Headless renderer (Playwright) used only when static HTML finds zero
        # valid large images; injected by build_resolver_from_env, disabled by
        # default so unit tests stay fully offline.
        self.media_renderer = media_renderer
        self.content_classifier = content_classifier or classify_photo_content
        self.logo_validator = logo_validator or validate_logo_identity
        self.ua = ua
        self.timeout = timeout
        self.max_hero_candidates = max(1, int(max_hero_candidates))
        self.max_logo_candidates = max(1, int(max_logo_candidates))
        self._image_cache: dict[str, dict | None] = {}
        self._page_cache: dict[str, dict | None] = {}
        self._render_cache: dict[str, dict | None] = {}
        self._default_favicon_hashes: dict[str, str] = {}
        self._domain_logo: dict[str, dict] = {}
        self._domain_card: dict[tuple[str, str], dict] = {}
        self._seen_hero_urls: dict[str, set[str]] = {}
        self._seen_hero_hashes: dict[str, set[str]] = {}
        self._hero_owner: dict[str, str] = {}
        self._render_failed_hosts: set[str] = set()
        self._lock = threading.Lock()

    # ----------------------------------------------------------- cache helpers
    def seed_seen_heroes(self, rows: list[dict]) -> None:
        """Pre-populate generic-image detection from existing DB rows."""
        for row in rows or []:
            host = _host(row.get("application_link") or row.get("source_url") or "")
            if not host:
                continue
            ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
            detail = ev.get("detail") if isinstance(ev.get("detail"), dict) else {}
            orig = str(row.get("image_original_url") or detail.get("imageOriginalUrl") or "").strip()
            h = str(row.get("image_hash") or detail.get("imageHash") or "").strip()
            src = str(row.get("image_source") or detail.get("imageSource") or "").strip()
            owner = str(row.get("id") or orig or "")
            if orig:
                self._seen_hero_urls.setdefault(host, set()).add(_normalize_asset_url(orig))
                if owner:
                    self._hero_owner.setdefault(orig, owner)
            if h and (src in ("og_image", "json_ld", "content_img", "official", "listing")):
                self._seen_hero_hashes.setdefault(host, set()).add(h.lower())

    def _cached_image(self, url: str) -> dict | None:
        with self._lock:
            if url in self._image_cache:
                return self._image_cache[url]
        fetched = self.image_fetcher(url, timeout=self.timeout, referer="")
        if not fetched and "/wp-content/uploads/" in str(url):
            # Jetpack/WordPress CDN mirrors official uploads when the origin
            # host's WAF intermittently drops data-centre connections.
            try:
                p = urlparse(url)
                mirror = f"https://i0.wp.com/{p.netloc}{p.path}"
                if p.query:
                    mirror += f"?{p.query}"
                fetched = self.image_fetcher(mirror, timeout=self.timeout, referer="")
            except Exception:  # noqa: BLE001
                fetched = None
            if not fetched:
                try:
                    p = urlparse(url)
                    fetched = self.image_fetcher(
                        f"https://i1.wp.com/{p.netloc}{p.path}",
                        timeout=self.timeout, referer="",
                    )
                except Exception:  # noqa: BLE001
                    fetched = None
        with self._lock:
            if len(self._image_cache) < 300:
                self._image_cache[url] = fetched
        return fetched

    @staticmethod
    def _www_variant(url: str) -> str:
        """Toggle leading www. on a URL host (many sites only serve one of the two)."""
        try:
            p = urlparse(url)
            host = (p.netloc or "").lower()
            if not host or p.scheme not in ("http", "https"):
                return ""
            if host.startswith("www."):
                new_host = host[4:]
            else:
                new_host = "www." + host
            if new_host == host:
                return ""
            return p._replace(netloc=new_host).geturl()
        except Exception:  # noqa: BLE001
            return ""

    def _wordpress_fallback_page(self, url: str) -> dict | None:
        """Fetch a WordPress post's featured image via its official JSON API.

        Some WordPress sites (e.g. ejscenter.org) intermittently drop plain
        HTML connections from data-centre IPs while their own wp-json endpoint
        stays reachable. The featured image is the post's official cover image.
        """
        if self.page_fetcher is not fetch_html_page:
            return None
        try:
            parsed = urlparse(url)
            host = parsed.netloc
            segments = [s for s in (parsed.path or "").split("/") if s]
            slug = segments[-1] if segments else ""
            if not host or not slug or "." in slug:
                return None
            for api_host in dict.fromkeys((host, host[4:] if host.startswith("www.") else "www." + host)):
                api = f"https://{api_host}/wp-json/wp/v2/posts?slug={quote(slug)}&_embed"
                raw = self.text_fetcher(api, timeout=(5, 10), ua=self.ua)
                if not raw:
                    raw = _tinyfish_fetch_text(api)
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except Exception:  # noqa: BLE001
                    continue
                if not isinstance(data, list) or not data:
                    continue
                item = data[0] if isinstance(data[0], dict) else {}
                media = {}
                emb = item.get("_embedded") if isinstance(item.get("_embedded"), dict) else {}
                feats = emb.get("wp:featuredmedia")
                if isinstance(feats, list) and feats and isinstance(feats[0], dict):
                    media = feats[0]
                src = str(media.get("source_url") or "").strip()
                if not src:
                    sizes = ((media.get("media_details") or {}).get("sizes") or {})
                    for key in ("full", "large", "1536x1536", "1024x1024"):
                        cand = (sizes.get(key) or {}).get("source_url") if isinstance(sizes, dict) else ""
                        if cand:
                            src = str(cand)
                            break
                title_obj = item.get("title") if isinstance(item.get("title"), dict) else {}
                title = re.sub(r"<[^>]+>", "", str(title_obj.get("rendered") or ""))
                if not src:
                    continue
                media_title = media.get("slug") or title or "featured image"
                content = ((item.get("content") or {}).get("rendered") or "") if isinstance(item.get("content"), dict) else ""
                extra_imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)', content, re.I)[:4]
                img_tags = "".join(
                    f'<img src="{html_escape(u, quote=True)}" alt="{html_escape(str(media_title), quote=True)}">'
                    for u in [src, *extra_imgs]
                )
                doc = (
                    "<html><head><title>" + html_escape(title) + "</title>"
                    f'<meta property="og:image" content="{html_escape(src, quote=True)}">'
                    f'<meta property="og:image:alt" content="{html_escape(str(media_title), quote=True)}">'
                    f'<meta property="og:title" content="{html_escape(title, quote=True)}">'
                    "</head><body><main>" + img_tags + "</main></body></html>"
                )
                return {"html": doc.encode("utf-8"), "url": str(item.get("link") or url)}
        except Exception:  # noqa: BLE001
            return None
        return None

    def _cached_page(self, url: str) -> dict | None:
        if url in self._page_cache:
            return self._page_cache[url]
        page = self.page_fetcher(url, timeout=(4, 8), ua=self.ua)
        if not page or not page.get("html"):
            wp_page = self._wordpress_fallback_page(url)
            if wp_page and wp_page.get("html"):
                page = wp_page
        if not page or not page.get("html"):
            alt = self._www_variant(url)
            if alt:
                alt_page = self.page_fetcher(alt, timeout=(4, 8), ua=self.ua)
                if alt_page and alt_page.get("html"):
                    page = alt_page
                    if len(self._page_cache) < 100:
                        self._page_cache[alt] = alt_page
        if len(self._page_cache) < 100:
            self._page_cache[url] = page
        return page

    def _search_official_context(
        self,
        row: dict,
        notes: list,
    ) -> tuple[str, str, list[str], bool] | None:
        """Locate an official organiser site when stored links are forms/aggregators."""
        title = str(row.get("title") or "").strip()
        organizer = str(row.get("organizer") or "").strip()
        category = str(row.get("category") or "").strip()
        query = f"{title} {organizer}".strip()
        if not query:
            return None
        results = _tinyfish_search(query + " official")
        if not results:
            return None
        stop = {
            "the", "and", "for", "with", "from", "that", "this", "your", "you",
            "fully", "funded", "program", "programme", "apply", "application",
            "opportunity", "opportunities", "2026", "2027", "2028", "open",
            "global", "international", "award", "awards", "prize", "grant",
            "scholarship", "scholarships", "fellowship", "fellowships",
            "internship", "internships", "conference", "competition", "workshop",
            "volunteer", "exchange",
        }
        tokens = [
            w for w in re.findall(r"[a-z0-9]{3,}", f"{title} {organizer} {category}".lower())
            if w not in stop
        ]
        best: tuple[int, str] | None = None
        for res in results:
            url = str(res.get("url") or "")
            host = _host(url)
            if not host or _is_blocked_official_host(host) or _is_listing_url(url):
                continue
            if _is_placeholder_host(host) or _is_flyer_host(host):
                continue
            if url.lower().split("?")[0].endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp", ".zip")):
                continue
            path = (urlparse(url).path or "").lower()
            if any(tok in path for tok in ("/login", "/signin", "/register", "/privacy", "/terms")):
                continue
            host_plain = host.replace(".", "").replace("-", "").lower()
            text_blob = f"{res.get('title','')} {res.get('snippet','')}".lower()
            path_text = f"{path} {text_blob}".lower()
            score = 0
            for tok in tokens:
                if tok in host_plain:
                    score += 6
                elif tok in path_text:
                    score += 2
            if re.search(
                r"apply|application|award|prize|program|programme|fellow|grant|"
                r"scholar|competit|conference|summit|workshop|volunteer|opportunit",
                path_text,
            ):
                score += 2
            if any(tok in host_plain for tok in (
                "scholarship", "opportunit", "fellowship", "grants", "awards",
                "jobs", "careers", "vacanc",
            )):
                score -= 6
            reg = _registrable_domain(host) or host
            if reg.endswith((".edu", ".gov", ".ac.uk", ".ac.za", ".edu.au")):
                score += 5
            elif reg.endswith(".org"):
                score += 1
            if score < 5:
                continue
            if best is None or score > best[0]:
                best = (score, url)
        if not best:
            return None
        url = best[1]
        host = _registrable_domain(_host(url)) or _host(url)
        if not host or _is_blocked_official_host(host):
            return None
        base_host = f"{(urlparse(url).scheme or 'https')}://{host}/"
        pages = [url]
        if _normalize_asset_url(url) != _normalize_asset_url(base_host):
            pages.append(base_host)
        notes.append(f"official_host_found_by_search:{host}")
        return host, url, pages[:2], False

    def _wordpress_media_assets(
        self,
        official_host: str,
        *,
        title: str,
        organizer: str,
        category: str,
        notes: list,
    ) -> ExtractedAssets:
        """Find official WordPress media uploads when the site blocks HTML/render."""
        out = ExtractedAssets()
        if not official_host or self.page_fetcher is not fetch_html_page:
            return out
        stop = {
            "the", "and", "for", "with", "from", "that", "this", "your", "you",
            "fully", "funded", "program", "programme", "apply", "application",
            "opportunity", "opportunities", "2026", "2027", "2028", "open",
            "global", "international", "award", "awards", "prize", "grant",
            "scholarship", "fellowship", "internship", "conference", "workshop",
            "volunteer", "cohort", "sixth", "seventh", "eighth", "initiative",
            "center", "centre", "foundation", "presidential", "development",
            "women", "girls",
        }
        tokens: list[str] = []
        for w in re.findall(r"[a-z0-9]{4,}", f"{title} {organizer}".lower()):
            if w not in stop and w not in tokens:
                tokens.append(w)
        host = _registrable_domain(official_host) or official_host
        seen_url: set[str] = set()
        rendered_ok = any(n.startswith("headless_render_used:") for n in notes)
        for term in tokens[:2]:
            api = (
                f"https://{host}/wp-json/wp/v2/media?"
                f"search={quote(term)}&per_page=25&_fields=source_url,media_details,alt_text,title"
            )
            raw = self.text_fetcher(api, timeout=(5, 10), ua=self.ua)
            if not raw and self.text_fetcher is fetch_text and not rendered_ok:
                raw = _tinyfish_fetch_text(api)
            if not raw:
                continue
            try:
                rows = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(rows, list):
                continue
            for item in rows[:25]:
                if not isinstance(item, dict):
                    continue
                src = str(item.get("source_url") or "").strip()
                if not src or src in seen_url or not src.lower().split("?")[0].endswith(
                    (".jpg", ".jpeg", ".png", ".webp")
                ):
                    continue
                seen_url.add(src)
                details = item.get("media_details") if isinstance(item.get("media_details"), dict) else {}
                alt_obj = item.get("title") if isinstance(item.get("title"), dict) else {}
                alt = str(item.get("alt_text") or re.sub(r"<[^>]+>", "", str(alt_obj.get("rendered") or "")))
                out.heroes.append(HeroCandidate(
                    url=_normalize_asset_url(src) or src,
                    source="content_img", origin="wordpress_media", priority=54,
                    alt=alt[:300],
                    declared_width=int(details.get("width") or 0),
                    declared_height=int(details.get("height") or 0),
                    page_url=f"https://{host}/",
                ))
            if len(out.heroes) >= 8:
                break
        if out.heroes:
            notes.append(f"wordpress_media_api_used:{host}")
        return out

    def _discover_official_from_source(
        self,
        row: dict,
        official_host: str,
        notes: list,
    ) -> tuple[str, str, list[str], bool] | None:
        """Find the organiser's real page from an aggregator/form source page.

        Many listings store a JotForm/Submittable application link and an
        aggregator `source_url`. The aggregator article itself links to the
        official organiser page (e.g. aiscafrica.org/aipreneur-prize). Follow
        only outbound links to a real (non-listing, non-form, non-social) host.
        """
        source = str(row.get("source_url") or "").strip()
        app = str(row.get("application_link") or "").strip()
        title = str(row.get("title") or "").strip()
        organizer = str(row.get("organizer") or "").strip()
        token_blob = f"{title} {organizer} {row.get('category') or ''}".lower()
        tokens = {
            w for w in re.findall(r"[a-z0-9]{3,}", token_blob)
            if w not in {
                "the", "and", "for", "with", "from", "that", "this", "your", "you",
                "fully", "funded", "program", "programme", "apply", "application",
                "opportunity", "opportunities", "2026", "2027", "2028", "open",
                "global", "international", "award", "awards", "prize", "grant",
                "scholarship", "fellowship", "internship", "conference",
            }
        }
        candidate_sources: list[str] = []
        for u in (source, app):
            if not u.startswith(("http://", "https://")):
                continue
            host = _host(u)
            if official_host and _same_site(host, official_host) and not _is_listing_url(u):
                continue
            if _is_blocked_official_host(host) and not _is_listing_url(u):
                continue
            candidate_sources.append(u)
        best: tuple[int, str] | None = None
        for src in dict.fromkeys(candidate_sources):
            page = self._cached_page(src)
            if not page or not page.get("html"):
                continue
            try:
                extracted = extract_candidates(page["html"], page.get("url") or src)
            except Exception:  # noqa: BLE001
                continue
            for link in extracted.links or []:
                url = str(link.get("url") or "")
                if not url.startswith(("http://", "https://")) or url == src:
                    continue
                host = _host(url)
                if not host or _is_blocked_official_host(host) or _is_listing_url(url):
                    continue
                if _is_placeholder_host(host) or _is_flyer_host(host, official_host):
                    continue
                if official_host and not _same_site(host, official_host):
                    continue
                path = (urlparse(url).path or "").lower()
                if path.endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp", ".zip", ".doc", ".docx")):
                    continue
                if any(tok in path for tok in ("/login", "/signin", "/sign-in", "/register", "/privacy", "/terms")):
                    continue
                text = str(link.get("text") or "").lower()
                host_blob = host.replace(".", "").replace("-", "").lower()
                blob = f"{path} {text} {host}".lower()
                score = 0
                if official_host and _same_site(host, official_host):
                    score += 8
                if any(tok in host_blob or tok in path or tok in text for tok in tokens):
                    score += 4
                if re.search(r"apply|application|award|prize|program|fellow|grant|scholar|competition|conference|summit|workshop|volunteer|opportunity", blob):
                    score += 3
                if any(tok in path for tok in ("/about", "/contact")):
                    score -= 2
                if not official_host and score < 4:
                    continue
                if score > 0 and (best is None or score > best[0]):
                    best = (score, url)
        if not best:
            return None
        url = best[1]
        host = _registrable_domain(_host(url)) or _host(url)
        if not host or _is_blocked_official_host(host):
            return None
        home = f"{(urlparse(url).scheme or 'https')}://{host}/"
        pages = [url]
        if _normalize_asset_url(url) != _normalize_asset_url(home):
            pages.append(home)
        notes.append(f"official_page_discovered_from_source:{host}")
        return host, url, pages[:2], False

    # -------------------------------------------------------------- upload helpers
    def _store_bytes(self, path: str, data: bytes, mime: str) -> str:
        """Upload bytes; returns '' on failure or dry-run."""
        if self.dry_run or self.uploader is None:
            return ""
        try:
            return self.uploader.upload_bytes(path, data, mime)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"upload failed: {str(exc)[:180]}") from exc

    def _store_or_inline_svg(self, path: str, svg: bytes) -> tuple[str, bool]:
        """Store SVG card; if storage is unavailable embed base64 data URL."""
        try:
            url = self._store_bytes(path, svg, "image/svg+xml")
            if url:
                return url, True
        except Exception:  # noqa: BLE001
            pass
        if self.dry_run:
            return "", False
        return _data_uri(svg, "image/svg+xml"), False

    # ------------------------------------------------------------- official URLs
    @staticmethod
    def _looks_like_login_url(url: str, host: str) -> bool:
        h = (host or "").lower()
        if h.split(".")[0] in ("login", "auth", "sso", "accounts", "signin", "oauth", "id"):
            return True
        path = (urlparse(url).path or "").lower()
        query = (urlparse(url).query or "").lower()
        if any(tok in path for tok in ("oauth", "b2c_", "signin", "sign-in", "/login", "/sso", "/saml", "/auth")):
            return True
        if "client_id=" in query and "redirect_uri=" in query:
            return True
        return False

    @staticmethod
    def _hint_domain_for_organizer(organizer: str) -> str:
        """Curated organizer -> official domain hint (verified later by fetch)."""
        def _norm(s: str) -> str:
            return " " + " ".join(re.findall(r"[a-z0-9]+", (s or "").lower())) + " "
        blob = _norm(organizer)
        if not blob.strip():
            return ""
        for needles, domain in ORG_DOMAIN_HINTS:
            for needle in needles:
                n = _norm(needle)
                if n.strip() and n in blob:
                    return domain
        return ""

    @staticmethod
    def _resolved_official_context(row: dict) -> tuple[str, str, list[str], bool]:
        """Return ``(org_domain, official_base_url, page_urls, from_hint)``.

        ``from_hint`` is True when the stored links were all third-party and
        the official domain came from the curated organizer hint, i.e. there is
        no stored official opportunity page (only the host homepage is known).
        """
        app = str(row.get("application_link") or "").strip()
        src = str(row.get("source_url") or "").strip()
        organizer = str(row.get("organizer") or "").strip()
        org_domain = ""
        pages: list[str] = []
        first_scheme = "https"
        from_hint = False
        for u in (app, src):
            if not u.startswith(("http://", "https://")):
                continue
            if _is_listing_url(u):
                continue
            h = _host(u)
            if not h or _is_blocked_official_host(h):
                continue
            dom = _registrable_domain(h)
            if not dom or _is_blocked_official_host(dom):
                continue
            if not org_domain:
                org_domain = dom
                first_scheme = urlparse(u).scheme or "https"
            if dom != org_domain:
                continue
            if MediaResolver._looks_like_login_url(u, h):
                continue
            norm = _normalize_asset_url(u)
            if norm and norm not in pages:
                pages.append(norm)
        hint = MediaResolver._hint_domain_for_organizer(organizer)
        if hint and not _is_blocked_official_host(hint):
            # A curated organiser-domain hint is authoritative: if the stored
            # link points at a referral/council/search host on another domain
            # (e.g. UnLtd via bathnes.gov.uk), use the organiser's own site.
            if not org_domain or not _same_site(org_domain, hint):
                org_domain = hint
                pages = []
                first_scheme = "https"
                from_hint = True
        if not org_domain:
            return "", "", [], False
        home = f"{first_scheme}://{org_domain}/"
        if not pages:
            pages = [home]
            from_hint = True
        elif not any(_normalize_asset_url(p) == _normalize_asset_url(home) for p in pages):
            # Always also inspect the root domain so root-level site icons and
            # manifest.json icons are discovered (e.g. cep.mit.edu -> mit.edu).
            if len(pages) < 2:
                pages.append(home)
        base = pages[0]
        return org_domain, base, pages[:2], from_hint

    @staticmethod
    def _official_context(row: dict) -> tuple[str, str, list[str]]:
        """Return (org_domain, official_base_url, page_urls_to_inspect)."""
        host, base, pages, _from_hint = MediaResolver._resolved_official_context(row)
        return host, base, pages

    @staticmethod
    def _extract_rendered_assets(rendered: dict, base_url: str = "") -> ExtractedAssets:
        """Convert Playwright-rendered DOM media (imgs/backgrounds/icons/meta) to candidates."""
        out = ExtractedAssets(page_url=str(rendered.get("url") or base_url or ""))
        if not rendered or rendered.get("error"):
            return out
        here = out.page_url or base_url
        # Reuse the static HTML extractor for head tags (meta / JSON-LD / icons).
        html = rendered.get("html") or ""
        if html:
            try:
                base_assets = extract_candidates(html, here)
                out.heroes.extend(base_assets.heroes)
                out.logos.extend(base_assets.logos)
                out.links.extend(base_assets.links)
                out.manifest_url = base_assets.manifest_url
                out.manifests.extend(base_assets.manifests)
            except Exception:  # noqa: BLE001
                pass
        seen_hero = {c.url for c in out.heroes}
        seen_logo = {c.url for c in out.logos}

        def _add_hero(url: str, origin: str, priority: int, alt: str = "",
                      width: int = 0, height: int = 0, source: str = "content_img") -> None:
            norm = _normalize_asset_url(urljoin(here, str(url or "")))
            if not norm or norm in seen_hero:
                return
            seen_hero.add(norm)
            out.heroes.append(HeroCandidate(
                url=norm, source=source, origin=origin, priority=priority,
                alt=(alt or "")[:300], declared_width=int(width or 0),
                declared_height=int(height or 0), page_url=here,
            ))

        # Client-side/updated meta tags (og:image / twitter:image / dimensions).
        meta_rows = rendered.get("meta") or []
        meta_vals = {}
        for m in meta_rows:
            try:
                meta_vals[str(m.get("key") or "").lower()] = str(m.get("content") or "")
            except Exception:  # noqa: BLE001
                continue
        alt = meta_vals.get("og:image:alt") or meta_vals.get("twitter:image:alt") or ""
        try:
            mw = int(_int_from_header(meta_vals.get("og:image:width")))
            mh = int(_int_from_header(meta_vals.get("og:image:height")))
        except Exception:  # noqa: BLE001
            mw = mh = 0
        for key in ("og:image", "og:image:url", "og:image:secure_url"):
            if meta_vals.get(key):
                _add_hero(meta_vals[key], "og:image", 10, alt, mw, mh, source="og_image")
        for key in ("twitter:image", "twitter:image:src"):
            if meta_vals.get(key):
                _add_hero(meta_vals[key], "twitter:image", 20, alt, 0, 0, source="og_image")
        for v in rendered.get("videos") or []:
            try:
                _add_hero(v.get("poster") or "", "video:poster", 48)
            except Exception:  # noqa: BLE001
                continue

        for img in rendered.get("images") or []:
            try:
                if img.get("inChrome"):
                    continue
                urls = [
                    img.get("pictureSrcset"),
                    img.get("srcset"),
                    img.get("bestSrcset"),
                    img.get("currentSrc"),
                    img.get("src"),
                ]
                raw_hint = " ".join(
                    str(img.get(k) or "") for k in ("hint", "alt", "bestSrcset", "currentSrc", "src")
                ).lower()
                if _SKIP_IMG_HINT_RE.search(raw_hint) or _BAD_HERO_HINT_RE.search(raw_hint):
                    continue
                w = int(img.get("naturalWidth") or img.get("width") or 0)
                h = int(img.get("naturalHeight") or img.get("height") or 0)
                seen_local: set[str] = set()
                for url in urls:
                    norm_url = _normalize_asset_url(urljoin(here, str(url or "")))
                    if not norm_url or norm_url in seen_local:
                        continue
                    seen_local.add(norm_url)
                    _add_hero(url, "rendered_img", 50, str(img.get("alt") or ""), w, h)
            except Exception:  # noqa: BLE001
                continue
        for bg in rendered.get("backgrounds") or []:
            try:
                if bg.get("inChrome"):
                    continue
                hint = " ".join(str(bg.get(k) or "") for k in ("hint", "url")).lower()
                if _SKIP_IMG_HINT_RE.search(hint) or _BAD_HERO_HINT_RE.search(hint):
                    continue
                _add_hero(bg.get("url") or "", "rendered_background", 52,
                          str(bg.get("hint") or "")[:120],
                          int(bg.get("width") or 0), int(bg.get("height") or 0))
            except Exception:  # noqa: BLE001
                continue
        for icon in rendered.get("icons") or []:
            try:
                url = _normalize_asset_url(urljoin(here, str(icon.get("url") or "")))
                if not url or url in seen_logo or _is_default_icon_url(url):
                    continue
                rel = str(icon.get("rel") or "").lower()
                size = int(icon.get("size") or _parse_sizes(icon.get("sizes") or "") or 0)
                is_svg = url.lower().split("?")[0].endswith(".svg") or "svg" in str(icon.get("type") or "").lower()
                if is_svg:
                    size = max(size, 1024)
                source = "apple_touch_icon" if ("apple-touch" in rel or "apple-touch-icon" in rel) else "icon"
                seen_logo.add(url)
                out.logos.append(LogoCandidate(
                    url=url, source=source, priority=10 if source == "apple_touch_icon" else 12,
                    declared_size=size, page_url=here,
                ))
            except Exception:  # noqa: BLE001
                continue
        out.heroes.sort(key=lambda c: (c.priority, -c.declared_area))
        out.logos.sort(key=lambda c: (c.priority, -c.declared_size))
        return out

    def _collect_assets(self, row: dict, *, page_assets: dict | None = None,
                        html: bytes | str | None = None, html_url: str = "",
                        official_host: str = "", official_base: str = "",
                        page_urls: list[str] | None = None,
                        notes: list | None = None) -> ExtractedAssets:
        """Extract hero/logo candidates from the official page(s) only."""
        notes = notes if notes is not None else []
        assets = ExtractedAssets()
        hero_seen: set[str] = set()
        logo_seen: set[str] = set()
        manifest_seen: set[str] = set()
        fetched_pages = 0
        merged_links: set[str] = set()

        def _merge_assets(new: ExtractedAssets) -> None:
            for c in new.heroes:
                if c.url not in hero_seen:
                    hero_seen.add(c.url)
                    assets.heroes.append(c)
            for c in new.logos:
                if c.url not in logo_seen:
                    logo_seen.add(c.url)
                    assets.logos.append(c)
            for link in new.links or []:
                url = str(link.get("url") or "")
                if url and url not in merged_links and len(assets.links) < 250:
                    merged_links.add(url)
                    assets.links.append(dict(link))
            for m in ([new.manifest_url] if new.manifest_url else []) + list(new.manifests or []):
                if m and m not in manifest_seen:
                    manifest_seen.add(m)
                    assets.manifests.append(m)
            if new.manifest_url and not assets.manifest_url:
                assets.manifest_url = new.manifest_url
            if new.page_url and not assets.page_url:
                assets.page_url = new.page_url

        html_url_norm = ""
        if html:
            url_for_html = html_url or official_base or ((page_urls or [""])[0] if page_urls else "")
            html_url_norm = _normalize_asset_url(url_for_html)
            if _looks_like_spa_shell(html):
                notes.append(f"spa_shell_detected:{_host(url_for_html)}")
            _merge_assets(extract_candidates(html, url_for_html))
            fetched_pages = 1
        # Scraper page assets are only trusted when hosted on the official
        # organiser domain; the page "logo" asset is ignored under the strict
        # browser-tab/site-icon policy.
        seen_page_assets_urls: set[str] = set()
        if page_assets and official_host:
            raw = _normalize_asset_url(str(page_assets.get("image") or ""))
            if (raw and raw not in seen_page_assets_urls and raw not in hero_seen
                    and _same_site(_host(raw), official_host)
                    and not _is_flyer_host(_host(raw), official_host)):
                seen_page_assets_urls.add(raw)
                hero_seen.add(raw)
                alt = str(page_assets.get("image_alt") or "")
                assets.heroes.append(HeroCandidate(
                    url=raw, source="og_image", origin="page_asset", priority=30, alt=alt,
                ))

        for page_idx, page_url in enumerate(page_urls or []):
            if fetched_pages >= 2:
                break
            if not official_host:
                break
            if not _same_site(_host(page_url), official_host):
                continue
            if html_url_norm and _normalize_asset_url(page_url) == html_url_norm:
                continue
            page = self._cached_page(page_url)
            if not page or not page.get("html"):
                notes.append(f"page_unreachable:{_host(page_url)}")
                continue
            final_url = str(page.get("url") or page_url)
            if not _same_site(_host(final_url), _host(page_url)):
                # Redirected to a parking/registrar/third-party domain: never
                # trust its icons, manifest or media as the official site.
                notes.append(f"page_redirected_off_domain:{_host(page_url)}->{_host(final_url)}")
                notes.append(f"page_unreachable:{_host(page_url)}")
                continue
            fetched_pages += 1
            if _looks_like_spa_shell(page["html"]):
                notes.append(f"spa_shell_detected:{_host(final_url)}")
            extracted = extract_candidates(page["html"], final_url)
            if page_idx > 0:
                # Extra root-domain page: only its icons/manifest/links feed the
                # logo + link discovery; its hero images belong to Tier 2
                # ("host_homepage"), not the opportunity page tier.
                extracted = ExtractedAssets(
                    logos=extracted.logos, manifest_url=extracted.manifest_url,
                    manifests=extracted.manifests, links=extracted.links,
                    page_url=extracted.page_url,
                )
            if not assets.page_url:
                assets.page_url = page.get("url") or page_url
            _merge_assets(extracted)

        # Manifest icons (small JSON request, optional) from official pages.
        if official_host:
            for murl in list(assets.manifests)[:3]:
                if not _same_site(_host(murl), official_host) and not _is_favicon_cdn(_host(murl)):
                    continue
                manifest_text = self.text_fetcher(murl, timeout=(5, 8), ua=self.ua)
                if manifest_text:
                    for c in extract_manifest_icons(manifest_text, murl, assets.page_url):
                        if c.url not in logo_seen and not _is_default_icon_url(c.url):
                            logo_seen.add(c.url)
                            assets.logos.append(c)
        if official_host and not _is_blocked_official_host(official_host):
            # Verified favicon endpoints strictly for the host org's domain
            # (tried only after the page/root's own icons).
            dom = _registrable_domain(official_host)
            for url, src, prio, size in (
                (f"https://www.google.com/s2/favicons?domain={dom}&sz=128", "google_s2", 40, 128),
                (f"https://icons.duckduckgo.com/ip3/{dom}.ico", "duckduckgo", 42, 48),
            ):
                if url not in logo_seen:
                    logo_seen.add(url)
                    assets.logos.append(LogoCandidate(url=url, source=src, priority=prio, declared_size=size))
        return assets

    @staticmethod
    def _row_context(row: dict, *, title: str, organizer: str, category: str) -> dict:
        """Compact opportunity context used for stock selection + vision relevance."""
        summary = str(row.get("summary") or "").strip()
        about = str(row.get("about") or "").strip()
        tags_raw = row.get("tags")
        tags = [str(t) for t in tags_raw] if isinstance(tags_raw, list) else []
        elig = row.get("eligibility") if isinstance(row.get("eligibility"), dict) else {}
        countries = elig.get("countries") if isinstance(elig.get("countries"), list) else []
        nationalities = elig.get("nationalities") if isinstance(elig.get("nationalities"), list) else []
        places: list[str] = []
        for item in [*countries, *nationalities]:
            text = str(item or "").strip()
            if text and text.lower() not in ("global", "international", "all") and text not in places:
                places.append(text)
        location = ", ".join(places[:4])
        detail = " ".join(part for part in (summary[:320], about[:320]) if part)
        return {
            "title": title,
            "organizer": organizer,
            "category": category,
            "summary": detail.strip(),
            "location": location[:160],
            "tags": " ".join(tags[:12])[:180],
        }

    def _collect_official_site_assets(self, base_assets: ExtractedAssets, official_host: str,
                                      official_base: str, page_urls: list[str], *,
                                      title: str, category: str, organizer: str,
                                      notes: list) -> ExtractedAssets:
        """Tier 2: relevant picture from the organisation's official website.

        Fetches the organisation's homepage/root domain and at most two of its
        own subpages whose URL/anchor text matches the opportunity. Only the
        official domain (or its registrable root) is inspected; every candidate
        is later subject to the same relevance/quality vision check as Tier 1.
        """
        site = ExtractedAssets()
        if not official_host:
            return site
        seen_urls: set[str] = set()
        for p in page_urls:
            norm = _normalize_asset_url(p)
            if norm:
                seen_urls.add(norm)
        base_page = _normalize_asset_url(base_assets.page_url)
        if base_page:
            seen_urls.add(base_page)
        try:
            scheme = urlparse(official_base or "").scheme or "https"
        except Exception:  # noqa: BLE001
            scheme = "https"
        root_domain = _registrable_domain(official_host)
        # For a subdomain opportunity (apply.cis.mpg.de / summer.harvard.edu)
        # the organisation's registrable root is the better official website
        # source and avoids waiting on a slow application subdomain.
        home_host = root_domain if (root_domain and not _is_generic_host(root_domain)) else official_host
        home_urls = [f"{scheme}://{home_host}/"] if home_host else []

        fetched_here: list[ExtractedAssets] = []
        fetched_homes: set[str] = set()
        for home in home_urls:
            if home in fetched_homes:
                continue
            fetched_homes.add(home)
            page = self._cached_page(home)
            if not page or not page.get("html"):
                notes.append(f"official_site_unreachable:{_host(home)}")
                continue
            seen_urls.add(home)
            try:
                final_page_url = page.get("url") or home
                extracted = extract_candidates(page["html"], final_page_url)
            except Exception:  # noqa: BLE001
                continue
            for cand in extracted.heroes:
                cand.origin = f"official_site_home:{cand.origin}"
                cand.priority += 12
            fetched_here.append(extracted)

        # Gather links from the announcement pages + fetched homepages.
        all_links: list[dict] = []
        for source in (base_assets, *fetched_here):
            all_links.extend(source.links or [])
        stop = {
            "the", "and", "for", "with", "from", "that", "this", "your", "you",
            "fully", "funded", "program", "programme", "apply", "application",
            "opportunity", "opportunities", "2026", "2027", "2028", "open",
        }
        tokens = {
            w for w in re.findall(r"[a-z]{4,}", f"{title} {category} {organizer}".lower())
            if w not in stop
        }
        generic_terms = (
            "about", "program", "programme", "fellowship", "scholarship",
            "internship", "grant", "conference", "competition", "exchange",
            "research", "academic", "department", "faculty", "school",
            "students", "education", "training", "community",
        )
        scored: list[tuple[int, str]] = []
        for link in all_links:
            url = str(link.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue
            host = _host(url)
            if not host:
                continue
            same = _same_site(host, official_host) or (
                root_domain and (host == root_domain or host.endswith("." + root_domain))
            )
            if not same or _is_flyer_host(host, official_host) or _is_placeholder_host(host):
                continue
            if url in seen_urls or _normalize_asset_url(url) in seen_urls:
                continue
            path_low = (urlparse(url).path or "").lower()
            if path_low.endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp", ".zip", ".doc", ".docx")):
                continue
            if any(tok in path_low for tok in ("login", "signin", "sign-in", "register", "logout", "privacy", "terms")):
                continue
            blob = f"{urlparse(url).path.lower()} {str(link.get('text') or '').lower()}"
            score = sum(3 for tok in tokens if len(tok) >= 4 and tok in blob)
            score += sum(1 for term in generic_terms if term in blob)
            if score > 0:
                scored.append((score, url))
        scored.sort(key=lambda item: (-item[0], item[1]))
        subpages: list[str] = []
        for _score, url in scored:
            norm = _normalize_asset_url(url)
            if norm and norm not in seen_urls and norm not in subpages and _same_site(_host(norm), official_host):
                subpages.append(norm)
            if len(subpages) >= 2:
                break
        for sub in subpages:
            page = self._cached_page(sub)
            if not page or not page.get("html"):
                continue
            seen_urls.add(sub)
            try:
                extracted = extract_candidates(page["html"], page.get("url") or sub)
            except Exception:  # noqa: BLE001
                continue
            for cand in extracted.heroes:
                cand.origin = f"official_site_subpage:{cand.origin}"
                cand.priority += 20
            fetched_here.append(extracted)

        if not fetched_here:
            return site
        hero_seen: set[str] = set()
        logo_seen: set[str] = set()
        for extracted in fetched_here:
            for cand in extracted.heroes:
                if cand.url not in hero_seen:
                    hero_seen.add(cand.url)
                    site.heroes.append(cand)
            for logo in extracted.logos:
                if logo.url not in logo_seen:
                    logo_seen.add(logo.url)
                    site.logos.append(logo)
            if extracted.page_url and not site.page_url:
                site.page_url = extracted.page_url
        # Keep the original page's logo candidates so a logo image is never used
        # as a cover photo.
        existing_logo_urls = {c.url for c in site.logos}
        for logo in base_assets.logos:
            if logo.url not in existing_logo_urls:
                existing_logo_urls.add(logo.url)
                site.logos.append(logo)
        site.heroes.sort(key=lambda c: (c.priority, -c.declared_area))
        notes.append(f"official_site_pages_inspected:{len(fetched_here)}")
        return site

    def _logo_fields_for(self, assets: ExtractedAssets, official_host: str, *,
                         organizer: str, notes: list, rejected: list
                         ) -> tuple[dict, dict]:
        """Resolve + store the organiser's own logo; returns (fields, descriptor).

        Always returns a descriptor: verified site icon -> verified favicon
        endpoint -> clean 2-letter monogram badge (never a wrong logo).
        """
        logo_info: dict | None = None
        try:
            logo_info = self._resolve_logo(
                assets, official_host, notes=notes, rejected=rejected, organizer=organizer,
            )
        except Exception as exc:  # noqa: BLE001
            notes.append(f"logo_resolve_failed:{str(exc)[:100]}")
        if not logo_info:
            logo_info = make_monogram_logo(organizer or official_host, official_host)
            notes.append("logo_monogram_fallback")
        try:
            fields = self._store_logo(logo_info, notes=notes) or {}
        except Exception as exc:  # noqa: BLE001
            notes.append(f"logo_store_failed:{str(exc)[:100]}")
            fields = {}
        return fields, logo_info

    @staticmethod
    def _existing_logo_fields(row: dict) -> dict:
        """Existing logo stored in columns or the evidence.detail bridge."""
        url = str(row.get("organizer_logo_url") or "").strip()
        source = str(row.get("logo_source") or "").strip()
        if not url:
            ev = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
            detail = ev.get("detail") if isinstance(ev.get("detail"), dict) else {}
            url = str(detail.get("organizerLogoUrl") or "").strip()
            if not source:
                source = str(detail.get("logoSource") or "").strip()
        if not url:
            return {}
        return {"organizer_logo_url": url, "logo_source": source}

    @staticmethod
    def _attach_logo(fields: dict, report: dict, logo_fields: dict) -> tuple[dict, dict]:
        if logo_fields:
            fields.update(logo_fields)
            report["logo_source"] = logo_fields.get("logo_source") or ""
            report["logo_url"] = logo_fields.get("organizer_logo_url") or ""
            report["logo_original_url"] = logo_fields.get("logo_original_url") or ""
            report["logo_width"] = logo_fields.get("logo_width") or 0
            report["logo_height"] = logo_fields.get("logo_height") or 0
        return fields, report

    def resolve_logo_only(self, row: dict, *, page_assets: dict | None = None,
                          html: bytes | str | None = None, html_url: str = "") -> MediaResolution:
        """Resolve + store only the organiser logo (used by logo-repair audits)."""
        title = str(row.get("title") or "").strip()
        organizer = str(row.get("organizer") or "").strip()
        category = str(row.get("category") or "").strip() or "Scholarship"
        row_id = str(row.get("id") or title or organizer or "")
        notes: list = []
        rejected: list = []
        report: dict = {
            "id": row_id, "title": title[:120], "tier": "logo_only",
            "image_source": "", "logo_source": "", "logo_url": "",
            "resolved_host": "", "logo_original_url": "", "logo_width": 0,
            "logo_height": 0, "notes": notes, "rejected": rejected,
        }
        official_host, official_base, page_urls = self._official_context(row)
        report["resolved_host"] = official_host
        if not organizer:
            organizer = official_host or title or "Organisation"
        if not official_host:
            # No verifiable official domain -> clean 2-letter monogram badge.
            logo_fields, _logo = self._logo_fields_for(
                ExtractedAssets(), "", organizer=organizer, notes=notes, rejected=rejected,
            )
            report = {**report, **{k: logo_fields.get(k) for k in (
                "logo_source", "logo_original_url", "logo_width", "logo_height")}}
            report["logo_url"] = logo_fields.get("organizer_logo_url") or ""
            return MediaResolution(logo_fields, report)
        try:
            assets = self._collect_assets(
                row, page_assets=page_assets, html=html, html_url=html_url,
                official_host=official_host, official_base=official_base,
                page_urls=page_urls, notes=notes,
            )
            # JS-only / unreachable static page: render once for site icons.
            if self.media_renderer is not None and self._page_failed(notes, official_base):
                rendered = self._render_assets(official_base, notes)
                if rendered is not None:
                    assets = self._merge_extracted(assets, rendered)
            logo_fields, _logo = self._logo_fields_for(
                assets, official_host, organizer=organizer, notes=notes, rejected=rejected,
            )
        except Exception as exc:  # noqa: BLE001
            notes.append(f"logo_resolve_failed:{str(exc)[:100]}")
            logo_fields, _logo = self._logo_fields_for(
                ExtractedAssets(), official_host, organizer=organizer, notes=notes, rejected=rejected,
            )
        report["logo_source"] = logo_fields.get("logo_source") or ""
        report["logo_url"] = logo_fields.get("organizer_logo_url") or ""
        report["logo_original_url"] = logo_fields.get("logo_original_url") or ""
        report["logo_width"] = logo_fields.get("logo_width") or 0
        report["logo_height"] = logo_fields.get("logo_height") or 0
        return MediaResolution(logo_fields, report)

    # ------------------------------------------------------- render / merge utils
    def _page_failed(self, notes: list, url: str) -> bool:
        host = _host(url)
        return bool(host) and f"page_unreachable:{host}" in notes

    def _render_assets(self, url: str, notes: list) -> ExtractedAssets | None:
        """Render a page with a headless browser and extract DOM media."""
        if not url or self.media_renderer is None:
            return None
        host_key = _host(url)
        with self._lock:
            if host_key and host_key in self._render_failed_hosts:
                notes.append(f"headless_render_skipped:host_failed:{host_key}")
                return None
        norm = _normalize_asset_url(url) or url
        with self._lock:
            cached = self._render_cache.get(norm, "__miss__")
        if cached != "__miss__":
            rendered = cached
        else:
            try:
                rendered = self.media_renderer(url)
            except Exception as exc:  # noqa: BLE001
                notes.append(f"headless_render_error:{str(exc)[:80]}")
                rendered = None
            if not rendered or rendered.get("error"):
                alt = self._www_variant(url)
                if alt:
                    try:
                        alt_rendered = self.media_renderer(alt)
                    except Exception:  # noqa: BLE001
                        alt_rendered = None
                    if alt_rendered and not alt_rendered.get("error"):
                        rendered = alt_rendered
            with self._lock:
                if len(self._render_cache) < 120:
                    self._render_cache[norm] = rendered
        if not rendered or rendered.get("error"):
            raw_err = str((rendered or {}).get("error") or "unavailable")
            err = raw_err[:80]
            notes.append(f"headless_render_failed:{err}")
            if host_key and any(tok in raw_err for tok in (
                "ERR_HTTP2_PROTOCOL_ERROR", "ERR_CONNECTION_RESET",
                "ERR_CONNECTION_REFUSED", "ERR_NAME_NOT_RESOLVED",
            )):
                with self._lock:
                    self._render_failed_hosts.add(host_key)
            return None
        final_host = _host(rendered.get("url") or url)
        if final_host and not _same_site(final_host, _host(url)):
            notes.append(f"headless_render_off_domain:{_host(url)}->{final_host}")
            with self._lock:
                if len(self._render_cache) < 120:
                    self._render_cache[norm] = None
            return None
        title_low = str(rendered.get("title") or "").lower()
        html_low = str(rendered.get("html") or "")[:4000].lower()
        if any(tok in title_low for tok in ("client challenge", "just a moment", "attention required")) or any(
            tok in html_low for tok in ("cf-challenge", "challenges.cloudflare.com/cdn-cgi", "px-captcha")
        ):
            notes.append(f"headless_render_bot_challenge:{final_host or _host(url)}")
            with self._lock:
                if len(self._render_cache) < 120:
                    self._render_cache[norm] = None
            return None
        assets = self._extract_rendered_assets(rendered, rendered.get("url") or url)
        notes.append(f"headless_render_used:{_host(rendered.get('url') or url)}")
        return assets

    @staticmethod
    def _merge_extracted(base: ExtractedAssets, new: ExtractedAssets) -> ExtractedAssets:
        hero_seen = {c.url for c in base.heroes}
        logo_seen = {c.url for c in base.logos}
        link_seen = {str(l.get("url") or "") for l in base.links}
        for c in new.heroes:
            if c.url not in hero_seen:
                hero_seen.add(c.url)
                base.heroes.append(c)
        for c in new.logos:
            if c.url not in logo_seen:
                logo_seen.add(c.url)
                base.logos.append(c)
        for link in new.links or []:
            u = str(link.get("url") or "")
            if u and u not in link_seen and len(base.links) < 250:
                link_seen.add(u)
                base.links.append(dict(link))
        for m in ([new.manifest_url] if new.manifest_url else []) + list(new.manifests or []):
            if m and m not in base.manifests:
                base.manifests.append(m)
        if new.manifest_url and not base.manifest_url:
            base.manifest_url = new.manifest_url
        if new.page_url and not base.page_url:
            base.page_url = new.page_url
        base.heroes.sort(key=lambda c: (c.priority, -c.declared_area))
        base.logos.sort(key=lambda c: (c.priority, -c.declared_size))
        return base

    def _fetch_stock(self, category: str, title: str, context: dict) -> dict | None:
        """Legacy stock hook kept for API compatibility; never used by resolve()."""
        if self.stock_fetcher is None:
            return None
        try:
            return self.stock_fetcher(category, title, context=context)
        except TypeError:
            return self.stock_fetcher(category, title)

    # ------------------------------------------------------------------ resolver
    def resolve(self, row: dict, *, page_assets: dict | None = None,
                html: bytes | str | None = None, html_url: str = "",
                force_stock: bool = False,
                keep_existing_logo: bool = False) -> MediaResolution:
        """Resolve the cover picture + organiser logo under the strict policy.

        Cover cascade:
          1. official opportunity page: og:image / twitter:image / JSON-LD first,
             then visible hero <img>/<picture>/srcset/CSS background banners;
             if static HTTP finds zero valid large images, render the page with
             a headless browser and extract the rendered DOM media;
          2. host organisation's official homepage (+ up to 2 relevant internal
             pages such as /about or /programs) when (1) has no valid photo;
          3. clean Eureka-branded `logo_card` with the verified host logo (or
             2-letter monogram badge) centred on it — NEVER stock/web-search.
        """
        title = str(row.get("title") or "").strip()
        organizer = str(row.get("organizer") or "").strip()
        category = str(row.get("category") or "").strip() or "Scholarship"
        row_id = str(row.get("id") or title or organizer or "")
        notes: list[str] = []
        rejected: list[dict] = []
        report: dict = {
            "id": row_id, "title": title[:120], "tier": "", "image_tier": "",
            "image_source": "", "logo_source": "", "resolved_host": "",
            "logo_original_url": "", "logo_width": 0, "logo_height": 0,
            "original_width": 0, "original_height": 0,
            "final_width": 0, "final_height": 0, "aspect_ratio": 0.0,
            "format": "", "bytes": 0, "stored_url": "", "logo_url": "",
            "page_url": "", "manual_review": False,
            "notes": notes, "rejected": rejected,
        }
        official_host, official_base, page_urls, from_hint = self._resolved_official_context(row)
        # If the stored link is a bare form/aggregator and we only have a host
        # hint (or no host at all), follow the official link in the source
        # article to the organiser's actual opportunity page.
        if not official_host or from_hint:
            discovered = self._discover_official_from_source(row, official_host, notes)
            if discovered:
                official_host, official_base, page_urls, from_hint = discovered
        if not official_host:
            searched = self._search_official_context(row, notes)
            if searched:
                official_host, official_base, page_urls, from_hint = searched
        report["resolved_host"] = official_host
        report["page_url"] = official_base or (page_urls[0] if page_urls else "")
        if not organizer:
            organizer = official_host or title or "Organisation"
        context = self._row_context(row, title=title, organizer=organizer, category=category)

        logo_fields: dict = {}
        logo_info: dict | None = None
        try:
            assets = self._collect_assets(
                row, page_assets=page_assets, html=html, html_url=html_url,
                official_host=official_host, official_base=official_base,
                page_urls=page_urls, notes=notes,
            )
            rendered_official = False
            spa_shell = any(n.startswith("spa_shell_detected:") for n in notes) or _looks_like_spa_shell(html or "")
            # Static page might be JS-only / blocked; render once so page icons
            # and hero images are still discovered before falling back.
            if (self.media_renderer is not None and official_host
                    and (self._page_failed(notes, official_base) or spa_shell)):
                rendered = self._render_assets(official_base, notes)
                rendered_official = rendered is not None
                if rendered is not None:
                    assets = self._merge_extracted(assets, rendered)
            # Hint-derived domains (stored links were all third-party) must be
            # verified live and on-domain; otherwise fall back to a monogram
            # badge rather than trusting a parked/unrelated domain.
            if from_hint and official_host:
                render_ok = any(n.startswith("headless_render_used:") for n in notes)
                if self._page_failed(notes, official_base) and not render_ok:
                    notes.append(f"hint_domain_unverified:{official_host}")
                    report["hint_domain_rejected"] = official_host
                    official_host = ""
                    official_base = ""
                    page_urls = []
                    rendered_official = True
            report["resolved_host"] = official_host

            # ---- Logo first (strict icon policy) so every tier has its logo.
            existing_logo = self._existing_logo_fields(row)
            if keep_existing_logo and existing_logo and (
                existing_logo.get("logo_source") in VALID_LOGO_SOURCES
            ):
                logo_fields = existing_logo
                logo_info = {"kind": "raster", "data": b"", "theme": "dark"}
            else:
                logo_fields, logo_info = self._logo_fields_for(
                    assets, official_host, organizer=organizer, notes=notes, rejected=rejected,
                )

            # ---- Tier 1: official opportunity page (OG/JSON-LD -> hero -> render).
            # When the official domain came only from an organizer hint (stored
            # links were all third-party), there is no official opportunity page:
            # its homepage images belong to Tier 2 (host_homepage).
            hero = None
            if not from_hint:
                hero = self._pick_hero(
                    assets, row_id=row_id, official_host=official_host, organizer=organizer,
                    category=category, title=title, notes=notes, rejected=rejected,
                    context=context, context_kind="official_announcement",
                    tier_label="opportunity",
                )
            if (not hero and not from_hint and not rendered_official
                    and self.media_renderer is not None and official_base):
                rendered = self._render_assets(official_base, notes)
                if rendered is not None:
                    rendered_official = True
                    # Re-resolve the logo if we only had a monogram before and the
                    # rendered page exposes real site icons.
                    if logo_fields.get("logo_source") in ("monogram", "", None):
                        assets = self._merge_extracted(assets, rendered)
                        new_logo_fields, new_logo_info = self._logo_fields_for(
                            assets, official_host, organizer=organizer, notes=notes,
                            rejected=rejected,
                        )
                        if new_logo_fields.get("logo_source") not in ("monogram", "", None):
                            logo_fields, logo_info = new_logo_fields, new_logo_info
                    hero = self._pick_hero(
                        rendered, row_id=row_id, official_host=official_host,
                        organizer=organizer, category=category, title=title,
                        notes=notes, rejected=rejected, context=context,
                        context_kind="official_announcement",
                        tier_label="opportunity",
                    )
            if hero:
                try:
                    fields, report = self._finalize_hero(
                        hero, row, title=title, organizer=organizer, official_host=official_host,
                        report=report, notes=notes, rejected=rejected,
                    )
                    fields, report = self._attach_logo(fields, report, logo_fields)
                    return MediaResolution(fields, report)
                except Exception as exc:  # noqa: BLE001
                    notes.append(f"hero_finalize_failed:{str(exc)[:120]}")

            # ---- Tier 2: host organisation's official homepage (+ subpages)
            site_assets = self._collect_official_site_assets(
                assets, official_host, official_base, page_urls,
                title=title, category=category, organizer=organizer, notes=notes,
            )
            site_hero = None
            if site_assets.heroes:
                site_hero = self._pick_hero(
                    site_assets, row_id=row_id, official_host=official_host,
                    organizer=organizer, category=category, title=title,
                    notes=notes, rejected=rejected, context=context,
                    context_kind="official_site", tier_label="host_homepage",
                )
            if not site_hero and official_host and self.media_renderer is not None:
                scheme = (urlparse(official_base or "").scheme or "https")
                home = f"{scheme}://{official_host}/"
                targets = [
                    ("home", home),
                    ("about", urljoin(home, "about")),
                ]
                for label, target in targets:
                    rendered_page = self._render_assets(target, notes)
                    if rendered_page is None:
                        continue
                    for cand in rendered_page.heroes:
                        cand.origin = f"official_site_{label}:{cand.origin}"
                        cand.priority += 12 if label == "home" else 18
                    site_hero = self._pick_hero(
                        rendered_page, row_id=row_id, official_host=official_host,
                        organizer=organizer, category=category, title=title,
                        notes=notes, rejected=rejected, context=context,
                        context_kind="official_site", tier_label="host_homepage",
                    )
                    if site_hero:
                        break
            if not site_hero and official_host and self.page_fetcher is fetch_html_page:
                # WordPress sites with bot protection may block rendered HTML
                # while their official media library endpoint stays reachable.
                wp_assets = self._wordpress_media_assets(
                    official_host, title=title, organizer=organizer,
                    category=category, notes=notes,
                )
                if wp_assets.heroes:
                    site_hero = self._pick_hero(
                        wp_assets, row_id=row_id, official_host=official_host,
                        organizer=organizer, category=category, title=title,
                        notes=notes, rejected=rejected, context=context,
                        context_kind="official_site", tier_label="host_homepage",
                    )
            if site_hero:
                try:
                    fields, report = self._finalize_hero(
                        site_hero, row, title=title, organizer=organizer,
                        official_host=official_host, report=report,
                        notes=notes, rejected=rejected,
                    )
                    fields, report = self._attach_logo(fields, report, logo_fields)
                    return MediaResolution(fields, report)
                except Exception as exc:  # noqa: BLE001
                    notes.append(f"site_hero_finalize_failed:{str(exc)[:120]}")

            # ---- Tier 3: NO stock / web-search fallback. Clean Eureka logo card
            # with the verified host logo (or 2-letter monogram badge) centred.
            if not logo_info or not logo_info.get("data"):
                usable: dict | None = None
                ex_url = str(existing_logo.get("organizer_logo_url") or "")
                if existing_logo.get("logo_source") in VALID_LOGO_SOURCES and ex_url.startswith(("http://", "https://")):
                    fetched_ex = self._cached_image(ex_url)
                    if fetched_ex:
                        usable = process_logo_bytes(fetched_ex)
                        if usable:
                            usable["source"] = existing_logo.get("logo_source") or "icon"
                            usable["origin_url"] = existing_logo.get("logo_original_url") or ex_url
                            usable["hash"] = _sha256_hex(usable["data"])
                if usable:
                    logo_info = usable
                elif logo_fields.get("logo_source") == "monogram" or not logo_fields:
                    if not (logo_fields.get("logo_source") == "monogram" and logo_info and logo_info.get("data")):
                        logo_info = make_monogram_logo(organizer or official_host, official_host)
                else:
                    # Keep the stored verified logo chip; draw the monogram badge
                    # on the fallback card if the stored logo bytes are unavailable.
                    logo_info = make_monogram_logo(organizer or official_host, official_host)
            fields, report = self._finalize_logo_card(
                logo_info, row, title=title, organizer=organizer,
                official_host=official_host, category=category, report=report,
                notes=notes, logo_fields=logo_fields,
            )
            notes.append("manual_review:no_verified_photo")
            return MediaResolution(fields, report)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"resolver_error:{str(exc)[:140]}")
            try:
                fallback_logo = logo_info if (logo_info and logo_info.get("data")) else make_monogram_logo(
                    organizer or official_host, official_host,
                )
                fields, report = self._finalize_logo_card(
                    fallback_logo, row, title=title, organizer=organizer,
                    official_host=official_host, category=category, report=report,
                    notes=notes, logo_fields=logo_fields,
                )
                notes.append("manual_review:no_verified_photo")
                return MediaResolution(fields, report)
            except Exception:  # noqa: BLE001
                out = self._empty_fields("logo_card", "fallback")
                out.update(logo_fields or {})
                return MediaResolution(
                    out,
                    {**report, "tier": "logo_card", "image_tier": "logo_card",
                     "image_source": "logo_card", "manual_review": True},
                )

    # ----------------------------------------------------------------- hero pick
    def _hero_candidate_blocked(self, cand: HeroCandidate, official_host: str) -> str:
        url = cand.url
        if not url or not url.startswith(("http://", "https://")):
            return "not_http"
        host = _host(url)
        if not host:
            return "bad_host"
        if host == official_host or _same_site(host, official_host):
            pass
        elif _is_flyer_host(host, official_host):
            return "third_party_platform"
        if _is_placeholder_host(host):
            return "placeholder_host"
        low = url.lower()
        if any(part in low for part in TRACKER_HOST_PARTS):
            return "tracker_host"
        path = urlparse(url).path.lower()
        if path.endswith((".svg", ".ico", ".gif")):
            return "not_photo_format"
        if re.search(r"(?:^|/)(?:pixel|tracker|beacon|spacer|1x1)(?:[._/-]|$)", path):
            return "tracking_pixel"
        filename = path.rsplit("/", 1)[-1]
        if _STOCK_ASSET_RE.search(url):
            return "stock_photo_asset"
        if _BAD_HERO_NAME_RE.search(filename) or _BAD_HERO_HINT_RE.search(filename):
            return "logo_or_sponsor_name"
        if _GRAPHIC_FILENAME_RE.search(filename):
            return "flyer_or_graphic_name"
        if re.search(
            r"(?<![a-z])(?:flyers?|posters?|share[-_]?cards?|social[-_]?cards?|"
            r"og[-_]?cards?|wordmarks?|infographics?|illustrations?|diagrams?|"
            r"screenshots?)(?![a-z])",
            filename, re.I,
        ):
            return "flyer_or_graphic_name"
        if re.search(r"(?:^|[-_.])(?:1x1|pixel|tracker|spacer|blank)(?:[-_.]|$)", filename):
            return "tracking_pixel"
        return ""

    def _content_verdict(self, cand: HeroCandidate, img: Image.Image, *,
                         organizer: str, title: str, category: str = "",
                         summary: str = "", location: str = "",
                         context_kind: str = "official_announcement") -> dict:
        """Check that a hero photo is real, appropriate and relevant."""
        full_kwargs = dict(
            url=cand.url, alt=cand.alt, title=title, organizer=organizer,
            category=category, location=location, summary=summary,
            context_kind=context_kind,
        )
        try:
            try:
                verdict = self.content_classifier(img, **full_kwargs)
            except TypeError:
                # Custom/test classifiers with the minimal signature.
                verdict = self.content_classifier(
                    img, url=cand.url, alt=cand.alt, title=title, organizer=organizer,
                )
        except Exception as exc:  # noqa: BLE001
            if _vision_enabled():
                return {"accepted": False, "kind": "reject",
                        "reason": f"classifier_error:{str(exc)[:80]}"}
            return {"accepted": True, "kind": "photo", "reason": f"classifier_error:{str(exc)[:80]}"}
        if not isinstance(verdict, dict):
            return {"accepted": True, "kind": "photo", "reason": "classifier_no_verdict"}
        if not verdict.get("accepted"):
            return {
                "accepted": False,
                "kind": verdict.get("kind") or "reject",
                "reason": verdict.get("reason") or "not_people_or_infrastructure",
                "source": verdict.get("source") or "",
            }
        kind = str(verdict.get("kind") or "photo").strip().lower()
        if kind not in ("people", "infrastructure", "award", "photo"):
            kind = "photo"
        # An explicit AI rejection is already handled above. If AI was
        # unavailable/quota-limited, metadata relevance checks are the fallback
        # (see classify_photo_content), so accept that heuristic verdict.
        return {"accepted": True, "kind": kind, "reason": verdict.get("reason") or "",
                "source": verdict.get("source") or ""}

    @staticmethod
    def _homepage_candidate_relevant(cand: HeroCandidate, title: str,
                                     organizer: str, category: str) -> bool:
        """Require metadata topic overlap for a generic homepage hero (no vision)."""
        stop = {
            "the", "and", "for", "with", "from", "that", "this", "your", "you",
            "fully", "funded", "program", "programme", "apply", "application",
            "opportunity", "opportunities", "2026", "2027", "2028", "open",
            "international", "global", "national", "award", "prize", "grant",
            "scholarship", "fellowship", "internship", "conference", "competition",
            "exchange", "training", "student", "students", "university", "school",
            "college", "institute", "center", "centre", "foundation", "society",
        }
        org_tokens = set(re.findall(r"[a-z]{4,}", (organizer or "").lower()))
        title_tokens = {
            w for w in re.findall(r"[a-z]{4,}", (title or "").lower())
            if w not in stop and w not in org_tokens
        }
        cat = (category or "").strip().lower()
        synonyms = {
            "scholarship": {"student", "students", "study", "studying", "campus",
                            "library", "graduation", "graduate", "university", "classroom"},
            "fellowship": {"leader", "leaders", "meeting", "workshop", "fellows",
                           "students", "professionals", "conference", "discussion"},
            "internship": {"intern", "interns", "office", "team", "laboratory",
                           "research", "students", "professionals"},
            "grant": {"community", "volunteers", "project", "research", "climate",
                      "students", "team"},
            "conference": {"conference", "summit", "audience", "speaker", "audience",
                           "attendees", "lecture", "students"},
            "competition": {"competition", "award", "ceremony", "team", "students",
                            "winners", "presentation"},
            "exchange": {"international", "students", "campus", "travel", "exchange",
                         "university"},
        }.get(cat, {"students", "people", "research", "campus", "learning"})
        tokens = title_tokens | synonyms
        path = (urlparse(cand.url).path or "").lower()
        blob = f"{cand.alt or ''} {path} {cand.page_url or ''}".lower()
        blob = re.sub(r"https?://[^/]*", " ", blob)
        if not tokens:
            return False
        return any(re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", blob) for tok in tokens)

    def _pick_hero(self, assets: ExtractedAssets, *, row_id: str, official_host: str,
                   organizer: str, category: str, title: str,
                   notes: list, rejected: list, context: dict | None = None,
                   context_kind: str = "official_announcement",
                   tier_label: str = "hero") -> dict | None:
        context = context or {}
        logo_urls = {c.url for c in assets.logos}
        candidates = sorted(
            assets.heroes,
            key=lambda c: (c.priority, -c.declared_area),
        )
        best: dict | None = None
        checked = 0
        seen_urls: set[str] = set()
        for cand in candidates:
            if checked >= self.max_hero_candidates:
                break
            if cand.url in seen_urls:
                continue
            seen_urls.add(cand.url)
            blocked = self._hero_candidate_blocked(cand, official_host)
            if blocked:
                rejected.append({"url": cand.url[:200], "reason": blocked})
                continue
            if cand.alt and _BAD_HERO_HINT_RE.search(cand.alt):
                rejected.append({"url": cand.url[:200], "reason": "logo_or_sponsor_alt"})
                continue
            if cand.url in logo_urls:
                rejected.append({"url": cand.url[:200], "reason": "same_as_site_logo"})
                continue
            # Per-host dedup: a picture already used by another opportunity from
            # the same organisation is a generic site-wide default and rejected.
            if official_host:
                with self._lock:
                    bucket = self._seen_hero_urls.setdefault(official_host, set())
                    if cand.url in bucket:
                        rejected.append({"url": cand.url[:200], "reason": "generic_site_default"})
                        continue
            checked += 1
            fetched = self._cached_image(cand.url)
            if not fetched:
                rejected.append({"url": cand.url[:200], "reason": "fetch_or_mime_failed"})
                continue
            if fetched.get("kind") != "raster":
                rejected.append({"url": cand.url[:200], "reason": "not_raster_photo"})
                continue
            data = fetched["data"]
            src_hash = _sha256_hex(data)
            if official_host and src_hash in self._seen_hero_hashes.get(official_host, set()):
                rejected.append({"url": cand.url[:200], "reason": "generic_site_default_hash"})
                continue
            # If it matches the organiser's own cached logo hash it's a logo,
            # not a full-bleed photo.
            cached = self._domain_logo.get(official_host) if official_host else None
            if cached and cached.get("hash") and cached["hash"] == src_hash:
                rejected.append({"url": cand.url[:200], "reason": "same_as_site_logo_hash"})
                continue
            img = decode_raster(data)
            if img is None:
                rejected.append({"url": cand.url[:200], "reason": "decode_failed"})
                continue
            problem = hero_dimension_problem(img.width, img.height)
            if problem:
                rejected.append({
                    "url": cand.url[:200], "reason": problem,
                    "dimensions": f"{img.width}x{img.height}",
                })
                continue
            if transparent_ratio(img) > 0.35:
                rejected.append({"url": cand.url[:200], "reason": "mostly_transparent_graphic"})
                continue
            verdict = self._content_verdict(
                cand, img, organizer=organizer, title=title, category=category,
                summary=str(context.get("summary") or ""),
                location=str(context.get("location") or ""),
                context_kind=context_kind,
            )
            if not verdict.get("accepted"):
                rejected.append({
                    "url": cand.url[:200],
                    "reason": f"not_people_or_infrastructure:{verdict.get('kind') or 'reject'}",
                    "detail": str(verdict.get("reason") or "")[:120],
                })
                continue
            # Claim the URL for this host only after it passed every check, so
            # invalid candidates never masquerade as generic defaults later.
            if official_host:
                with self._lock:
                    bucket = self._seen_hero_urls.setdefault(official_host, set())
                    if cand.url in bucket:
                        rejected.append({"url": cand.url[:200], "reason": "generic_site_default"})
                        continue
                    bucket.add(cand.url)
            score = _hero_quality_score(img.width, img.height, cand.priority)
            if (context_kind == "official_site"
                    and self._homepage_candidate_relevant(cand, title, organizer, category)):
                score += 45.0  # prefer a topical host-homepage hero on ties
            # Tier label required by the media policy:
            #   opportunity_og | opportunity_hero | host_homepage | logo_card
            if tier_label == "host_homepage":
                tier_value = "host_homepage"
            elif (cand.source in ("og_image", "json_ld")
                  or cand.origin in ("og:image", "twitter:image", "json-ld",
                                     "meta:image", "link:image_src", "page_asset")):
                tier_value = "opportunity_og"
            else:
                tier_value = "opportunity_hero"
            evaluation = {
                "cand": cand, "fetched": fetched, "img": img, "hash": src_hash,
                "width": img.width, "height": img.height, "score": score,
                "content_kind": verdict.get("kind") or "photo",
                "tier": tier_value,
            }
            if best is None or score > best["score"]:
                best = evaluation
        return best

    def _finalize_hero(self, hero: dict, row: dict, *, title: str, organizer: str,
                       official_host: str, report: dict, notes: list, rejected: list):
        cand: HeroCandidate = hero["cand"]
        img: Image.Image = hero["img"]
        fetched = hero["fetched"]
        src_hash = hero["hash"]
        orig_w, orig_h = img.width, img.height
        report.update({
            "tier": hero.get("tier") or "opportunity_hero",
            "image_tier": hero.get("tier") or "opportunity_hero",
            "image_source": cand.source, "origin": cand.origin,
            "original_width": orig_w, "original_height": orig_h,
            "content_kind": hero.get("content_kind") or "",
            "manual_review": False,
            "notes": notes, "rejected": rejected,
        })
        try:
            variants_bytes = render_hero_variants(img)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"render_failed:{str(exc)[:100]}")
            variants_bytes = {}
        if not variants_bytes:
            raise RuntimeError("no hero variants rendered")
        max_width = max(variants_bytes)
        max_bytes = variants_bytes[max_width]
        # Crop dims for the final (and largest) variant.
        final_h = max(1, int(round(max_width * 9 / 16)))
        variant_urls: dict[str, str] = {}
        stored_main = ""
        if self.uploader is not None and not self.dry_run:
            try:
                for width in sorted(variants_bytes):
                    path = f"opportunities/{src_hash[:2]}/{src_hash}-{width}.webp"
                    url = self._store_bytes(path, variants_bytes[width], "image/webp")
                    variant_urls[str(width)] = url
                    if width == max_width:
                        stored_main = url
            except Exception as exc:  # noqa: BLE001
                notes.append(f"upload_failed:{str(exc)[:100]}")
                variant_urls = {}
                stored_main = ""
        hotlink = fetched.get("final_url") or cand.url
        image_url = stored_main or ("" if self.dry_run else hotlink)
        if not stored_main and not self.dry_run:
            # Storage unavailable/failed: keep the original as a safe hotlink
            # fallback only when no storage is configured; when storage failed
            # transiently fall back to the official logo card/monogram below.
            if self.uploader is None:
                notes.append("storage_not_configured_hotlink")
            else:
                raise RuntimeError("storage_upload_failed")
        alt = (cand.alt or fetched.get("alt") or "").strip()
        if not alt:
            alt = f"{organizer} — {title}" if title else f"{organizer} opportunity image"
        # Mark this hero as used for this host to detect generic site defaults.
        if official_host:
            with self._lock:
                self._seen_hero_urls.setdefault(official_host, set()).add(cand.url)
                self._seen_hero_hashes.setdefault(official_host, set()).add(src_hash)
        fields = self._empty_fields(cand.source, "ready")
        fields.update({
            "image_url": image_url,
            "image_alt": alt[:300],
            "image_source": cand.source,
            "image_attribution": "",
            "image_status": "ready",
            "image_checked_at": _utcnow_iso(),
            "image_hash": src_hash,
            "image_width": max_width,
            "image_height": final_h,
            "image_bytes": len(max_bytes),
            "image_format": "webp",
            "image_variants": variant_urls,
            "image_original_url": hotlink if hotlink.startswith(("http://", "https://")) else "",
            "media_tier": hero.get("tier") or "opportunity_hero",
        })
        report.update({
            "final_width": max_width, "final_height": final_h,
            "aspect_ratio": round(max_width / final_h, 3) if final_h else 0.0,
            "format": "webp", "bytes": len(max_bytes),
            "stored_url": image_url, "variants": dict(variant_urls),
            "source_original": cand.url,
        })
        if self.dry_run:
            notes.append("dry_run_no_upload")
        return fields, report

    # ------------------------------------------------------------------ logo pick
    def _favicon_endpoint_is_default(self, service: str, data: bytes, sha: str) -> bool:
        """Compare a favicon-endpoint response to the service's blank-globe default."""
        if service == "google_s2":
            sentinel = "https://www.google.com/s2/favicons?domain=nonexistent-eureka-sentinel-9f8a7b6c.invalid&sz=128"
        else:
            sentinel = "https://icons.duckduckgo.com/ip3/nonexistent-eureka-sentinel-9f8a7b6c.invalid.ico"
        key = service
        default_hash = self._default_favicon_hashes.get(key)
        if default_hash is None:
            with self._lock:
                default_hash = self._default_favicon_hashes.get(key)
            if default_hash is None:
                fetched = self._cached_image(sentinel)
                default_hash = _sha256_hex(fetched["data"]) if (fetched and fetched.get("data")) else ""
                with self._lock:
                    self._default_favicon_hashes[key] = default_hash
        return bool(default_hash) and default_hash == sha

    def _resolve_logo(self, assets: ExtractedAssets, official_host: str, *,
                      notes: list, rejected: list, organizer: str = "") -> dict | None:
        """Strict logo priority:
          1. apple-touch-icon / icon / shortcut icon / manifest icon directly
             from the host organisation's official page or root domain
             (highest-resolution valid PNG/SVG/ICO, >=128px preferred);
          2. verified favicon endpoint strictly for the host org domain
             (Google s2 sz=128, else DuckDuckGo), rejecting blank-globe defaults;
          3. caller renders a clean 2-letter monogram badge when None is returned.
        Header/body/footer logos, JSON-LD logos and sponsor/partner marks are
        never considered.
        """
        if not official_host:
            return None
        org_domain = _registrable_domain(official_host)
        with self._lock:
            cached = self._domain_logo.get(official_host)
            if cached:
                return cached

        # ---- Priority 1: exact site icons from the official page / root domain
        site_cands = [
            c for c in assets.logos
            if c.source in ("apple_touch_icon", "icon", "manifest_icon", "favicon")
        ]
        # Never accept icon links that point at third-party form/aggregator hosts.
        def _site_rank(c: LogoCandidate):
            is_svg = c.url.lower().split("?")[0].endswith(".svg")
            src_rank = {"apple_touch_icon": 0, "manifest_icon": 1, "icon": 2, "favicon": 3}.get(c.source, 4)
            return (0 if is_svg else 1, -c.declared_size, src_rank, c.url)
        site_cands.sort(key=_site_rank)

        best: dict | None = None
        checked = 0
        seen: set[str] = set()
        for cand in site_cands:
            if checked >= self.max_logo_candidates:
                break
            if cand.url in seen:
                continue
            seen.add(cand.url)
            host = _host(cand.url)
            if (not host or _is_default_icon_url(cand.url) or _is_placeholder_host(host)
                    or _is_flyer_host(host, official_host) or _is_generic_host(host)
                    or _is_listing_url(cand.url)
                    or _is_blocked_official_host(host)):
                rejected.append({"url": cand.url[:200], "reason": "logo_host_blocked"})
                continue
            # Icons linked from the official page must live on the official org
            # domain or a site-asset CDN (never a third-party listing/portal).
            if not (_same_site(host, official_host) or _is_favicon_cdn(host)):
                rejected.append({"url": cand.url[:200], "reason": "logo_third_party_host"})
                continue
            checked += 1
            fetched = self._cached_image(cand.url)
            if not fetched:
                rejected.append({"url": cand.url[:200], "reason": "logo_fetch_failed"})
                continue
            # Site icons must be at least 48px (>=128px preferred and scored
            # higher). Tiny 16/32px favicons are rejected in favour of the
            # verified endpoint or a clean monogram badge.
            processed = process_logo_bytes(fetched, min_dim=48)
            if not processed:
                rejected.append({"url": cand.url[:200], "reason": "logo_invalid_or_too_small"})
                continue
            processed["source"] = cand.source
            processed["origin_url"] = fetched.get("final_url") or cand.url
            processed["hash"] = _sha256_hex(processed["data"])
            is_svg = processed["kind"] == "svg"
            size = 2048 if is_svg else int(processed.get("size") or 0)
            score = min(size, 2048) + (
                60 if cand.source in ("apple_touch_icon", "manifest_icon") else 0
            ) + (40 if size >= PREFERRED_LOGO_DIM else 0)
            if best is None or score > best.get("_score", -1):
                processed["_score"] = score
                best = processed
            if score >= 2048 or (size >= 512):
                break
        if best:
            best.pop("_score", None)
            with self._lock:
                self._domain_logo[official_host] = best
            return best

        # ---- Priority 2: verified favicon endpoint strictly for org_domain
        endpoint_cands: list[tuple[str, str]] = [
            (f"https://www.google.com/s2/favicons?domain={org_domain}&sz=128", "google_s2"),
            (f"https://icons.duckduckgo.com/ip3/{org_domain}.ico", "duckduckgo"),
        ]
        for url, service in endpoint_cands:
            if url in seen:
                continue
            seen.add(url)
            fetched = self._cached_image(url)
            if not fetched:
                rejected.append({"url": url[:200], "reason": f"favicon_endpoint_unavailable:{service}"})
                continue
            raw_data = fetched.get("data") or b""
            sha = _sha256_hex(raw_data)
            if self._favicon_endpoint_is_default(service, raw_data, sha):
                rejected.append({"url": url[:200], "reason": f"favicon_default_globe:{service}"})
                continue
            # Endpoint favicons can legitimately be 32–128px (the service decides
            # the largest available); reject only 16px or smaller blanks.
            processed = process_logo_bytes(fetched, min_dim=32)
            if not processed:
                rejected.append({"url": url[:200], "reason": f"favicon_endpoint_too_small:{service}"})
                continue
            processed["source"] = service
            processed["origin_url"] = url
            processed["hash"] = _sha256_hex(processed["data"])
            with self._lock:
                self._domain_logo[official_host] = processed
            return processed
        return None

    def _store_logo(self, logo: dict, *, notes: list) -> dict:
        """Upload the processed logo once per domain and return logo fields."""
        logo_url = ""
        logo_hash = logo.get("hash") or _sha256_hex(logo.get("data") or b"")
        logo["hash"] = logo_hash
        if self.uploader is not None and not self.dry_run:
            try:
                path = f"logos/{logo_hash[:2]}/{logo_hash}.{logo.get('ext') or 'png'}"
                logo_url = self._store_bytes(path, logo["data"], logo.get("mime") or "image/png")
            except Exception as exc:  # noqa: BLE001
                notes.append(f"logo_upload_failed:{str(exc)[:80]}")
        if not logo_url:
            # no storage: keep the verified source URL, or inline the safe SVG
            # badge (monogram) so the chip still renders.
            origin = str(logo.get("origin_url") or "")
            if origin.startswith(("http://", "https://")):
                logo_url = origin
            elif logo.get("kind") == "svg" and logo.get("data"):
                logo_url = _data_uri(logo["data"], logo.get("mime") or "image/svg+xml")
        return {
            "organizer_logo_url": logo_url,
            "logo_source": logo.get("source") or "monogram",
            "logo_original_url": str(logo.get("origin_url") or ""),
            "logo_width": int(logo.get("orig_width") or logo.get("width") or 0),
            "logo_height": int(logo.get("orig_height") or logo.get("height") or 0),
        }

    def _finalize_logo_card(self, logo: dict, row: dict, *, title: str, organizer: str,
                            official_host: str, category: str, report: dict, notes: list,
                            logo_fields: dict | None = None):
        domain = official_host or _host(logo.get("origin_url") or "") or organizer
        cache_key = (domain, category, logo.get("hash") or "")
        with self._lock:
            cached = self._domain_card.get(cache_key)
        if cached:
            fields = dict(cached["fields"])
            if logo_fields:
                fields.update(logo_fields)
            report.update({
                k: v for k, v in cached["report"].items()
                if k not in ("notes", "rejected", "resolved_host", "logo_original_url",
                             "logo_width", "logo_height", "logo_source", "logo_url")
            })
            if logo_fields:
                report["logo_source"] = logo_fields.get("logo_source") or ""
                report["logo_url"] = logo_fields.get("organizer_logo_url") or ""
                report["logo_original_url"] = logo_fields.get("logo_original_url") or ""
                report["logo_width"] = logo_fields.get("logo_width") or 0
                report["logo_height"] = logo_fields.get("logo_height") or 0
            report["notes"] = notes
            report["rejected"] = report.get("rejected") or []
            notes.append("logo_card_cached")
            return fields, report
        svg = build_logo_card_svg(
            logo=logo, organizer=organizer, domain=domain, category=category,
        )
        svg_hash = _sha256_hex(svg)
        url, uploaded = self._store_or_inline_svg(f"cards/{svg_hash[:2]}/{svg_hash[:16]}-logo.svg", svg)
        if not logo_fields:
            logo_fields = self._store_logo(logo, notes=notes)
        fields = self._empty_fields("logo_card", "fallback")
        fields.update({
            "image_url": "" if self.dry_run else url,
            "image_alt": f"{organizer or domain} logo",
            "image_source": "logo_card",
            "image_status": "fallback",
            "image_checked_at": _utcnow_iso(),
            "image_hash": svg_hash,
            "image_width": 1200,
            "image_height": 675,
            "image_bytes": len(svg),
            "image_format": "svg",
            "image_variants": {},
            "image_original_url": (
                logo.get("origin_url") or ""
                if str(logo.get("origin_url") or "").startswith(("http://", "https://")) else ""
            ),
            "media_tier": "logo_card",
            **logo_fields,
        })
        report.update({
            "tier": "logo_card", "image_tier": "logo_card",
            "image_source": "logo_card", "manual_review": True,
            "logo_source": logo_fields.get("logo_source") or logo.get("source") or "",
            "logo_original_url": logo_fields.get("logo_original_url") or "",
            "logo_width": logo_fields.get("logo_width") or logo.get("width") or 0,
            "logo_height": logo_fields.get("logo_height") or logo.get("height") or 0,
            "original_width": 0, "original_height": 0,
            "final_width": 1200, "final_height": 675, "aspect_ratio": 1.778,
            "format": "svg", "bytes": len(svg), "stored_url": "" if self.dry_run else url,
            "logo_url": logo_fields.get("organizer_logo_url") or "",
            "notes": notes, "rejected": report.get("rejected") or [],
            "uploaded": bool(uploaded),
        })
        with self._lock:
            self._domain_card[cache_key] = {"fields": dict(fields), "report": dict(report)}
        if self.dry_run:
            notes.append("dry_run_no_upload")
        return fields, report

    # ----------------------------------------------------------------- stock tier
    def _finalize_stock(self, stock: dict, row: dict, *, title: str, organizer: str,
                        official_host: str, report: dict, notes: list):
        img: Image.Image = stock["img"]
        data = stock.get("data") or b""
        src_hash = _sha256_hex(data)
        variants_bytes = render_hero_variants(img)
        if not variants_bytes:
            raise RuntimeError("stock variants failed")
        max_width = max(variants_bytes)
        max_bytes = variants_bytes[max_width]
        final_h = max(1, int(round(max_width * 9 / 16)))
        variant_urls: dict[str, str] = {}
        stored_main = ""
        if self.uploader is not None and not self.dry_run:
            try:
                for width in sorted(variants_bytes):
                    path = f"stock/{src_hash[:2]}/{src_hash}-{width}.webp"
                    url = self._store_bytes(path, variants_bytes[width], "image/webp")
                    variant_urls[str(width)] = url
                    if width == max_width:
                        stored_main = url
            except Exception as exc:  # noqa: BLE001
                notes.append(f"stock_upload_failed:{str(exc)[:90]}")
                variant_urls = {}
                stored_main = ""
        if not stored_main and self.uploader is not None and not self.dry_run:
            raise RuntimeError("stock upload failed")
        fields = self._empty_fields("stock", "ready")
        stock_alt = str(stock.get("alt") or "").strip()
        fields.update({
            "image_url": "" if self.dry_run else (stored_main or stock.get("url") or ""),
            "image_alt": (stock_alt or
                          f"{category_label(row.get('category'))} photo — {organizer}").strip(" —")[:300],
            "image_source": "stock",
            "image_attribution": str(stock.get("attribution") or "")[:240],
            "image_status": "ready",
            "image_checked_at": _utcnow_iso(),
            "image_hash": src_hash,
            "image_width": max_width,
            "image_height": final_h,
            "image_bytes": len(max_bytes),
            "image_format": "webp",
            "image_variants": variant_urls,
            "image_original_url": str(stock.get("url") or "")[:2000],
        })
        report.update({
            "tier": "stock", "image_source": "stock",
            "original_width": img.width, "original_height": img.height,
            "final_width": max_width, "final_height": final_h,
            "aspect_ratio": round(max_width / final_h, 3),
            "format": "webp", "bytes": len(max_bytes),
            "stored_url": fields["image_url"],
            "attribution": fields["image_attribution"],
            "content_kind": stock.get("content_kind") or "",
            "notes": notes, "rejected": report.get("rejected") or [],
        })
        if self.dry_run:
            notes.append("dry_run_no_upload")
        return fields, report

    # -------------------------------------------------------------- monogram tier
    def _finalize_monogram(self, row: dict, *, title: str, organizer: str,
                           official_host: str, category: str, report: dict, notes: list):
        domain = official_host or organizer or title or "eureka"
        svg = build_monogram_card_svg(
            organizer=organizer, title=title, domain=domain, category=category,
        )
        svg_hash = _sha256_hex(svg)
        url, uploaded = self._store_or_inline_svg(f"cards/{svg_hash[:2]}/{svg_hash[:16]}-mono.svg", svg)
        fields = self._empty_fields("monogram", "fallback")
        fields.update({
            "image_url": "" if self.dry_run else url,
            "image_alt": f"{organizer or title or 'Opportunity'} cover",
            "image_source": "monogram",
            "image_status": "fallback",
            "image_checked_at": _utcnow_iso(),
            "image_hash": svg_hash,
            "image_width": 1200,
            "image_height": 675,
            "image_bytes": len(svg),
            "image_format": "svg",
            "image_variants": {},
            "image_original_url": "",
        })
        report.update({
            "tier": "monogram", "image_source": "monogram",
            "original_width": 0, "original_height": 0,
            "final_width": 1200, "final_height": 675, "aspect_ratio": 1.778,
            "format": "svg", "bytes": len(svg),
            "stored_url": "" if self.dry_run else url,
            "logo_source": "", "logo_url": "",
            "notes": notes, "rejected": report.get("rejected") or [],
            "uploaded": bool(uploaded),
        })
        if self.dry_run:
            notes.append("dry_run_no_upload")
        return fields, report

    @staticmethod
    def _empty_fields(source: str, status: str) -> dict:
        return {
            "image_url": "",
            "image_alt": "",
            "image_source": source,
            "image_attribution": "",
            "image_status": status,
            "image_checked_at": _utcnow_iso(),
            "image_hash": "",
            "image_width": None,
            "image_height": None,
            "image_bytes": None,
            "image_format": "",
            "image_variants": {},
            "image_original_url": "",
            "organizer_logo_url": "",
            "logo_source": "",
            "media_tier": "",
        }


def category_label(value) -> str:
    return str(value or "Opportunity").strip() or "Opportunity"


def apply_media_fields(opp: dict, fields: dict) -> dict:
    """Apply resolver fields to an opportunity row and refresh the evidence bridge."""
    import enrichment

    out = dict(opp)
    for key in enrichment.DETAIL_SNAKE_KEYS:
        if key in fields and (key.startswith("image_") or key in ("organizer_logo_url", "logo_source")):
            out[key] = fields[key]
    out = enrichment.sanitize_detail_fields(out)
    if isinstance(out.get("evidence"), dict):
        out["evidence"] = enrichment.merge_detail_into_evidence(
            out["evidence"], enrichment.detail_from_fields(out)
        )
    return out


def default_media_renderer(url: str) -> dict | None:
    """Lazy headless renderer (Playwright) used only when static HTML has no valid image."""
    if os.getenv("MEDIA_HEADLESS", "1").strip().lower() in ("0", "false", "no", "off"):
        return None
    try:
        import browser
        return browser.render_media(url)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"renderer unavailable: {str(exc)[:120]}"}


def build_resolver_from_env(*, dry_run: bool = False, uploader=None) -> MediaResolver:
    if uploader is None and not dry_run:
        uploader = build_uploader_from_env()
    # Stock / web-search fallback is intentionally retired: no-verified-photo
    # opportunities fall back to the clean `logo_card` canvas instead.
    return MediaResolver(
        uploader=uploader, dry_run=dry_run,
        stock_fetcher=None,
        media_renderer=default_media_renderer,
    )
