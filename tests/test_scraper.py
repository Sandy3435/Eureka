"""Offline tests for the pure/likely-to-regress parts of the scraper.

These do not touch the network or the database. Run with:

    pip install -r scraper/requirements-dev.txt
    python -m pytest -q
"""

import main
import webfetch


# ------------------------------------------------------------------ URL canonicalisation
def test_canonicalize_drops_tracking_and_sorts_query():
    a = main.canonicalize_url("http://www.Example.org/Path/?utm_source=x&b=2&a=1#frag")
    b = main.canonicalize_url("https://example.org/Path?a=1&b=2")
    assert a == b


def test_canonicalize_index_and_trailing_slash():
    assert main.canonicalize_url("https://x.org/s/index.html") == main.canonicalize_url("https://x.org/s/")


def test_canonicalize_keeps_meaningful_query():
    assert main.canonicalize_url("https://x.org/a?id=7") != main.canonicalize_url("https://x.org/a?id=8")


def test_normalize_url_is_scheme_less():
    assert not main.normalize_url("https://www.x.org/a/").startswith("http")
    assert main.normalize_url("https://www.x.org/a/") == main.normalize_url("http://x.org/a")


# ------------------------------------------------------------------ title duplicates
def test_similar_title_catches_extended_title():
    assert main._similar_title(
        "ETH Zurich Summer Research Fellowship 2027",
        "ETH Zurich Student Summer Research Fellowship 2027",
    )


def test_similar_title_keeps_different_programmes_apart():
    assert not main._similar_title(
        "Chevening Scholarships 2027",
        "Commonwealth Scholarships 2027",
    )
    assert not main._similar_title(
        "DAAD EPOS Masters Scholarships",
        "DAAD Development-Related Postgraduate Courses",
    )


# ------------------------------------------------------------------ schema validation
def test_validate_opportunity_coerces_defaults():
    opp, err = main.validate_opportunity(
        {
            "title": "  Test   Scholarship ",
            "deadline_date": "15 January 2027",
            "eligibility": {
                "countries": "USA, Kenya",
                "educationLevels": ["Masters", "msc"],
                "full_ride": "true",
            },
            "full_ride": "yes",
        }
    )
    assert err is None
    assert opp["title"] == "Fully Funded Test Scholarship"
    assert opp["deadline_date"] == "2027-01-15"
    assert opp["full_ride"] is True
    assert opp["eligibility"]["countries"] == ["United States", "Kenya"]
    assert opp["eligibility"]["educationLevels"] == ["Masters"]
    assert opp["published"] is False


def test_validate_opportunity_rejects_missing_title():
    opp, err = main.validate_opportunity({"title": "   "})
    assert opp is None and err


def test_validate_opportunity_leads_title_with_known_value():
    opp, err = main.validate_opportunity(
        {"title": "University of Rwanda Scholarship", "award": "Up to $10,000 award"}
    )
    assert err is None
    assert opp["title"] == "Up to 10,000 USD University of Rwanda Scholarship"

    again, err = main.validate_opportunity({"title": opp["title"], "award": "Up to $10,000 award"})
    assert err is None
    assert again["title"] == opp["title"]


def test_parse_deadline_variants():
    assert main._parse_deadline("2027-02-28") == "2027-02-28"
    assert main._parse_deadline("28 February 2027") == "2027-02-28"
    assert main._parse_deadline("Feb 28, 2027") == "2027-02-28"
    assert main._parse_deadline("Rolling") is None
    assert main._parse_deadline("N/A") is None


def test_country_aliases():
    assert main.sanitize_countries(["USA", "uk", "Türkiye"]) == [
        "United States",
        "United Kingdom",
        "Türkiye",
    ]
    # Unknown eligibility stays empty — never defaulted to Global.
    assert main.sanitize_countries(None) == []
    assert main.sanitize_countries([]) == []
    assert main.sanitize_education_levels([]) == []
    assert main.sanitize_education_levels(["All Levels", "Masters"]) == ["All Levels"]


# ------------------------------------------------------------------ auto-publish policy
def _verified(quote="q"):
    return {"quote": quote, "verified": True}


def test_auto_publish_policy(monkeypatch):
    monkeypatch.setenv("AUTO_PUBLISH", "1")
    monkeypatch.setenv("AUTO_PUBLISH_MIN_MATCH", "75")
    base = {
        "match": 99,
        "title": "Example Global Scholarship",
        "organizer": "Example University",
        "category": "Scholarship",
        "full_ride": True,
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
        "award": "Full tuition, return airfare, accommodation and monthly stipend",
        "summary": "Fully funded programme.",
        "application_link": "https://example.org/scholarships/example",
        "eligibility": {"countries": ["Global"], "educationLevels": ["All Levels"]},
        "evidence": {
            "deadline": _verified("Applications close 1 January 2099."),
            "eligibility": _verified("Open to all international students."),
            "funding": _verified("Covers full tuition, return airfare, accommodation and a monthly stipend."),
            "application": _verified("Apply online through the official portal."),
        },
    }
    assert main.should_auto_publish(base)
    # Verified partial-funding rows are also publishable automatically now.
    assert main.should_auto_publish({**base, "full_ride": False})
    assert not main.should_auto_publish({**base, "match": 74})
    assert not main.should_auto_publish({**base, "deadline_date": "2020-01-01"})
    assert not main.should_auto_publish({**base, "deadline_date": None})
    # Rolling is allowed only with a verified, currently-open quote.
    rolling = {
        **base,
        "match": 80,
        "full_ride": False,
        "deadline_status": "rolling",
        "deadline_date": None,
        "evidence": {
            **base["evidence"],
            "deadline": {"quote": "", "verified": False},
            "open_status": _verified("Applications are accepted on a rolling basis."),
        },
    }
    assert main.should_auto_publish(rolling)
    assert not main.should_auto_publish(
        {**rolling, "evidence": {**rolling["evidence"], "open_status": {"quote": "x", "verified": False}}}
    )
    # Verified partial-funding rows are also publishable automatically now.
    partial = {**base, "match": 80, "full_ride": False}
    assert main.should_auto_publish(partial)
    # ...but low-priority (e.g. restricted non-African) rows stay drafts.
    assert not main.should_auto_publish({**partial, "match": 74})
    assert not main.should_auto_publish(
        {**base, "eligibility": {"countries": [], "educationLevels": ["All Levels"]}}
    )
    assert not main.should_auto_publish(
        {**base, "eligibility": {"countries": ["Global"], "educationLevels": []}}
    )
    assert not main.should_auto_publish(
        {**base, "application_link": "https://opportunitydesk.org/2026/11/27/foo/"}
    )
    # Evidence gate: a missing/unverified quote blocks auto-publish.
    weak_evidence = dict(base["evidence"])
    weak_evidence.pop("eligibility")
    assert not main.should_auto_publish({**base, "evidence": weak_evidence})
    assert not main.should_auto_publish(
        {**base, "evidence": {**base["evidence"], "deadline": {"quote": "x", "verified": False}}}
    )
    # Funding gate: tuition-only cannot be labelled a full ride.
    tuition_only = {
        **base,
        "award": "Full tuition only",
        "summary": "Tuition waiver.",
        "evidence": {
            **base["evidence"],
            "funding": _verified("Covers full tuition only."),
        },
    }
    assert not main.should_auto_publish(tuition_only)
    monkeypatch.setenv("AUTO_PUBLISH", "0")
    assert not main.should_auto_publish(base)


# ------------------------------------------------------------------ local extraction
HTML = b"""
<html><head><title>Example Scholarship</title></head>
<body>
  <nav>Menu Home About</nav>
  <main>
    <h1>Example Scholarship</h1>
    <p>The scholarship covers tuition and airfare for international students.</p>
    <a href="/apply">Apply here</a>
  </main>
  <footer>Copyright 2026</footer>
  <script>var x = 1;</script>
</body></html>
"""


def test_extract_from_html_strips_nav_and_script():
    out = webfetch.extract_from_html(HTML, "https://example.org/scholarship")
    assert out["title"] == "Example Scholarship"
    assert "covers tuition" in out["text"]
    assert "Menu Home" not in out["text"]
    assert "Copyright" not in out["text"]
    assert "var x" not in out["text"]
    assert "https://example.org/apply" in out["links"]


def test_short_page_bs4_fallback():
    short = b"""<html><head><title>Webinar</title></head><body>
    <nav>Home About Contact</nav>
    <main><h1>Fellowship Q&amp;A Webinar</h1>
    <p>Join our webinar on 12 March 2027 at 15:00 UTC. Register now.</p></main>
    </body></html>"""
    out = webfetch.extract_from_html(short, "https://example.org/webinar")
    assert "webinar on 12 March 2027" in out["text"]
    assert "Home About Contact" not in out["text"]


def test_looks_blocked():
    assert webfetch.looks_blocked("Just a moment... enable JavaScript", 200)
    assert webfetch.looks_blocked("", 200)
    assert webfetch.looks_blocked("anything", 403)
    long_article = "This is a real scholarship page. " * 200
    assert not webfetch.looks_blocked(long_article, 200)


# ------------------------------------------------------------------ program URL filter
def test_is_program_url_blocks_assets_and_nav():
    assert not main.is_program_url("https://x.org/assets/main.css")
    assert not main.is_program_url("https://x.org/")
    assert not main.is_program_url("https://x.org/calendar")
    assert main.is_program_url("https://x.org/scholarships/example-scholarship")


def test_pdf_program_urls_are_allowed():
    assert main.is_program_url("https://x.org/scholarships/2027/call-for-applications.pdf")


# ------------------------------------------------------------------ sitemaps
SITEMAP = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://x.org/scholarships/2027/foo</loc><lastmod>2026-11-01</lastmod></url>
  <url><loc>https://x.org/news/bar</loc><lastmod>2026-11-02</lastmod></url>
</urlset>
"""

SITEMAP_INDEX = b"""<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://x.org/sitemap-1.xml</loc></sitemap>
</sitemapindex>
"""


def test_parse_sitemap_urlset():
    entries, children = main._parse_sitemap(SITEMAP)
    assert children == []
    assert ("https://x.org/scholarships/2027/foo", "2026-11-01") in entries


def test_parse_sitemap_index():
    entries, children = main._parse_sitemap(SITEMAP_INDEX)
    assert entries == []
    assert children == ["https://x.org/sitemap-1.xml"]

# ------------------------------------------------------------------ SSRF guard
def test_safe_url_rejects_private_and_local_targets():
    assert not webfetch.is_safe_public_url("http://127.0.0.1/")
    assert not webfetch.is_safe_public_url("http://10.0.0.5/admin")
    assert not webfetch.is_safe_public_url("http://169.254.169.254/latest/meta-data")
    assert not webfetch.is_safe_public_url("http://[::1]/")
    assert not webfetch.is_safe_public_url("http://localhost/")
    assert not webfetch.is_safe_public_url("file:///etc/passwd")
    assert not webfetch.is_safe_public_url("javascript:alert(1)")
    assert not webfetch.is_safe_public_url("https://example.org:6379/")


def test_safe_url_accepts_public_http_targets():
    assert webfetch.is_safe_public_url("https://1.1.1.1/")
    assert webfetch.is_safe_public_url("http://[2606:4700:4700::1111]/")
