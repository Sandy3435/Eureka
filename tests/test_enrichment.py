"""Offline tests for structured opportunity detail enrichment helpers."""

import pytest

import enrichment
import main
import webfetch


# --------------------------------------------------------------- sanitize detail
def test_sanitize_about_trims_to_160_words_cleanly():
    long_text = " ".join(f"word{i}" for i in range(190)) + " and"
    out = enrichment.sanitize_about(long_text)
    words = out.split()
    assert len(words) <= 160
    assert not out.endswith(" and")
    assert out.endswith(".")
    # Informative descriptions up to 160 words are preserved rather than cut at 70.
    informative = " ".join(["Sentence about the programme."] * 20)
    assert len(enrichment.sanitize_about(informative).split()) > 70


def test_derive_about_cleans_truncated_summary_mid_word():
    summary = (
        "The fellowship supports outstanding African students to pursue graduate study "
        "at a leading university with full funding and mentorship. " + "x" * 170 + " scholarshi"
    )
    out = enrichment.derive_detail_fields({"summary": summary})
    assert out["about"]
    assert len(out["about"].split()) <= 160
    assert "scholarshi" not in out["about"]
    assert out["about"].endswith((".", "!", "?"))


def test_sanitize_detail_fields_normalizes_lists_urls_email_and_dates():
    clean = enrichment.sanitize_detail_fields({
        "about": "  Short   description.  ",
        "benefits": [f"Benefit {i}" for i in range(12)],
        "activities": "Mentoring; Workshops",
        "key_dates": [
            {"label": "Deadline", "date": "15 March 2027"},
            {"label": "No date"},
            {"label": "", "date": "2027-01-01"},
            {"label": "Start", "date": "1 January 2027", "iso_date": "2027-01-01"},
            {"label": "Announcement", "date": "not a date"},
        ],
        "notes": ["One", "Two", "Three", "Four", "Five", "Six", "Seven"],
        "contact_email": " Not-An-Email ",
        "image_url": "javascript:alert(1)",
        "organizer_logo_url": "ftp://example.org/logo.png",
        "image_source": "weird",
    })
    assert clean["about"] == "Short description."
    assert len(clean["benefits"]) == 8
    assert clean["activities"] == ["Mentoring", "Workshops"]
    assert [d["label"] for d in clean["key_dates"]] == ["Start", "Deadline", "Announcement"]
    assert clean["key_dates"][0]["iso_date"] == "2027-01-01"
    assert len(clean["notes"]) == 7
    assert clean["contact_email"] == ""
    assert clean["image_url"] == ""
    assert clean["organizer_logo_url"] == ""
    assert clean["image_source"] == ""

    ok = enrichment.sanitize_detail_fields({
        "contact_email": "admissions@example.org",
        "image_url": "https://example.org/hero.jpg",
        "image_alt": "Students on campus",
        "image_source": "official",
        "organizer_logo_url": "https://example.org/logo.png",
    })
    assert ok["contact_email"] == "admissions@example.org"
    assert ok["image_url"] == "https://example.org/hero.jpg"
    assert ok["image_source"] == "official"
    assert ok["organizer_logo_url"] == "https://example.org/logo.png"


# --------------------------------------------------------------- derivation
def test_derive_benefits_only_from_explicit_award_or_verified_evidence():
    assert enrichment.derive_detail_fields({"summary": "Great opportunity."})["benefits"] == []

    opp = {"award": "Fully funded: Tuition + airfare + accommodation"}
    benefits = enrichment.derive_detail_fields(opp)["benefits"]
    assert benefits == ["Tuition", "airfare", "accommodation"]

    prize = {"award": "$100,000+ in prize money, mentoring, and resources"}
    assert enrichment.derive_detail_fields(prize)["benefits"] == [
        "$100,000+ in prize money.", "mentoring", "resources",
    ]

    unverified = {
        "evidence": {"funding": {"quote": "Covers tuition, airfare, housing", "verified": False}}
    }
    assert enrichment.derive_detail_fields(unverified)["benefits"] == []

    verified = {
        "evidence": {"funding": {
            "quote": "The scholarship covers full tuition, return airfare, accommodation and a monthly stipend.",
            "verified": True,
        }}
    }
    v_benefits = enrichment.derive_detail_fields(verified)["benefits"]
    assert "full tuition" in v_benefits
    assert "return airfare" in v_benefits
    assert all(b.strip() for b in v_benefits)
    assert len(v_benefits) <= 6


def test_activities_only_explicit_not_invented():
    assert enrichment.derive_detail_fields({"instructions": "Attend weekly workshops."})["activities"] == []
    assert enrichment.derive_detail_fields({"activities": ["Mentoring", "Hackathon"]})["activities"] == [
        "Mentoring", "Hackathon",
    ]


def test_notes_extracted_from_hidden_caveats_section():
    instructions = """1. Apply online before the deadline.
2. Submit two references.

Hidden Caveats & Costs
- Application fee: $50 (waivers available).
- International flights are self-funded.
- Reimbursement only after travel is completed.

Upcoming Info Sessions & Webinars
- Join our webinar on 12 March 2027."""
    out = enrichment.derive_detail_fields({"instructions": instructions})
    assert out["notes"] == [
        "Application fee: $50 (waivers available).",
        "International flights are self-funded.",
        "Reimbursement only after travel is completed.",
    ]
    # Explicit notes are kept too, without duplicates.
    out2 = enrichment.derive_detail_fields({
        "instructions": instructions,
        "notes": ["Application fee: $50 (waivers available).", "Portfolio required."],
    })
    assert "Portfolio required." in out2["notes"]
    assert len(out2["notes"]) == len(set(out2["notes"]))
    # Alternative heading spelling.
    alt = enrichment.derive_detail_fields({
        "instructions": "Hidden Costs & Caveats:\n- Deposit required: $200"
    })
    assert alt["notes"] == ["Deposit required: $200"]


def test_contact_email_explicit_else_instructions_or_page_text():
    assert enrichment.derive_detail_fields({
        "contact_email": "apply@scholarship.org",
        "instructions": "Email info@scholarship.org",
    })["contact_email"] == "apply@scholarship.org"
    assert enrichment.derive_detail_fields({
        "instructions": "Questions? Contact info@scholarship.org or help@other.org"
    })["contact_email"] == "info@scholarship.org"
    assert enrichment.derive_detail_fields(
        {}, page_text="Reach the office at fellowships@example.edu."
    )["contact_email"] == "fellowships@example.edu"
    assert enrichment.derive_detail_fields({"instructions": "No email here."})["contact_email"] == ""


def test_key_dates_sorted_chronologically_and_deadline_added():
    out = enrichment.derive_detail_fields({
        "deadline_date": "2027-05-01",
        "key_dates": [
            {"label": "Programme start", "date": "2027-09-01"},
            {"label": "Announcement", "date": "15 June 2027"},
        ],
    })
    labels = [d["label"] for d in out["key_dates"]]
    assert labels == ["Application deadline", "Announcement", "Programme start"]
    assert [d["iso_date"] for d in out["key_dates"]] == ["2027-05-01", "2027-06-15", "2027-09-01"]


def test_merge_detail_into_evidence_preserves_normal_keys_and_uses_camel_case():
    evidence = {
        "deadline": {"quote": "close 1 May", "verified": True},
        "funding": {"quote": "tuition", "verified": True},
    }
    fields = enrichment.derive_detail_fields({
        "summary": "A concise summary for the opportunity.",
        "deadline_date": "2027-05-01",
        "benefits": ["Tuition"],
        "contact_email": "hello@example.org",
    })
    detail = enrichment.detail_from_fields(fields)
    merged = enrichment.merge_detail_into_evidence(evidence, detail)
    assert merged is not evidence
    assert merged["deadline"] == evidence["deadline"]
    assert merged["funding"] == evidence["funding"]
    assert merged["detail"]["about"] == "A concise summary for the opportunity."
    assert merged["detail"]["keyDates"][0]["label"] == "Application deadline"
    assert merged["detail"]["keyDates"][0]["isoDate"] == "2027-05-01"
    assert merged["detail"]["contactEmail"] == "hello@example.org"
    assert "summary" not in merged["detail"]
    # A snake_case fields dict also works.
    merged2 = enrichment.merge_detail_into_evidence(evidence, fields)
    assert merged2["detail"] == merged["detail"]


def test_apply_detail_enrichment_prefers_official_media():
    opp = {
        "title": "Test Fellowship",
        "summary": "A test fellowship summary.",
        "application_link": "https://official.org/apply",
        "source_url": "https://www.opportunitydesk.org/2027/01/01/post/",
        "evidence": {"deadline": {"quote": "q", "verified": True}},
    }
    out = enrichment.apply_detail_enrichment(
        opp,
        source_assets={
            "image": "https://aggregator.example/listing.jpg",
            "image_alt": "Listing image",
            "logo": "https://aggregator.example/logo.png",
        },
        official_assets={
            "image": "https://official.org/hero.jpg",
            "image_alt": "Official hero",
            "logo": "",
        },
    )
    assert out["image_url"] == "https://official.org/hero.jpg"
    assert out["image_alt"] == "Official hero"
    assert out["image_source"] == "official"
    assert out["organizer_logo_url"] == ""
    assert out["evidence"]["detail"]["imageUrl"] == "https://official.org/hero.jpg"

    listing_only = enrichment.apply_detail_enrichment(
        {**opp, "source_url": "https://www.opportunitydesk.org/2027/01/01/test/"},
        source_assets={
            "image": "https://www.opportunitydesk.org/listing.jpg",
            "image_alt": "Listing image",
            "logo": "https://www.opportunitydesk.org/logo.png",
        },
        official_assets={"image": "", "image_alt": "", "logo": ""},
    )
    assert listing_only["image_url"] == ""
    assert listing_only["organizer_logo_url"] == ""

    # A known listing site's logo must not become the organizer logo.
    listed = enrichment.apply_detail_enrichment(
        {**opp, "source_url": "https://www.opportunitydesk.org/2027/01/01/test/"},
        source_assets={
            "image": "https://www.opportunitydesk.org/wp-content/uploads/listing.jpg",
            "image_alt": "Listing image",
            "logo": "https://www.opportunitydesk.org/wp-content/uploads/site-logo.png",
        },
        official_assets={"image": "", "image_alt": "", "logo": ""},
    )
    assert listed["organizer_logo_url"] == ""


# --------------------------------------------------------------- webfetch assets
def _lxml_available():
    return webfetch.lxml_html is not None


def test_extract_from_html_collects_image_alt_and_logo_assets():
    if not _lxml_available():
        pytest.skip("lxml_html not available")
    html = b"""
    <html><head>
      <title>Example Scholarship</title>
      <meta property="og:image" content="/images/hero.jpg">
      <meta property="og:image:alt" content="Students on campus">
      <link rel="icon" href="/favicon.ico" sizes="32x32">
      <link rel="apple-touch-icon" href="/icon-180.png" sizes="180x180">
      <link rel="apple-touch-icon" href="/icon-152.png" sizes="152x152">
      <script type="application/ld+json">
        {"@context":"https://schema.org","@type":"Organization",
         "logo":{"@type":"ImageObject","url":"https://cdn.example.org/org-logo.png"}}
      </script>
    </head><body>
      <main><h1>Example Scholarship</h1>
      <p>The scholarship covers tuition and airfare for international students.</p>
      <a href="/apply">Apply here</a></main>
    </body></html>
    """
    out = webfetch.extract_from_html(html, "https://example.org/scholarship")
    assert out["title"] == "Example Scholarship"
    # Generic og:image share cards are never adopted as opportunity media.
    assert out["image"] == ""
    assert out["image_alt"] == ""
    assert out["logo"] == "https://cdn.example.org/org-logo.png"
    assert "https://example.org/apply" in out["links"]
    # Existing keys remain present.
    assert {"title", "text", "links"} <= set(out)


def test_extract_page_assets_handles_jsonld_lists_and_icons_fallback():
    if not _lxml_available():
        pytest.skip("lxml_html not available")
    html = b"""
    <html><head>
      <title>Fellowship</title>
      <script type="application/ld+json">
        {"@graph":[
          {"@type":"WebPage","image":["https://cdn.example.org/a.jpg","https://cdn.example.org/b.jpg"]}
        ]}
      </script>
      <link rel="icon" href="/favicon.ico">
      <link rel="apple-touch-icon" href="/touch.png" sizes="120x120">
      <link rel="apple-touch-icon" href="/touch-large.png" sizes="180x180">
    </head><body><img class="site-logo" src="/img/brand.png" alt="Logo"></body></html>
    """
    out = webfetch.extract_page_assets(html, "https://example.org/page")
    assert out["image"] == ""
    assert out["logo"] == "https://example.org/touch-large.png"


def test_extract_page_assets_simple_img_logo_heuristic():
    if not _lxml_available():
        pytest.skip("lxml_html not available")
    html = b"""
    <html><head><title>Org</title></head>
    <body><img class="site-logo" src="/img/brand.png" alt="Org logo"></body></html>
    """
    out = webfetch.extract_page_assets(html, "https://example.org/page")
    assert out["image"] == ""
    assert out["logo"] == "https://example.org/img/brand.png"


# --------------------------------------------------------------- fallback insert
def test_prepare_fallback_insert_row_strips_new_columns_and_bridges_evidence():
    row = {
        "title": "Test Scholarship",
        "dedup_key": "https://example.org/apply",
        "program_key": "test-scholarship",
        "source_url": "https://listing.example/post",
        "source_name": "listing.example",
        "evidence": {"deadline": {"quote": "q", "verified": True}},
        "extraction_confidence": 80,
        "about": "Short about.",
        "benefits": ["Tuition"],
        "activities": ["Mentoring"],
        "key_dates": [{"label": "Application deadline", "date": "2027-01-01", "iso_date": "2027-01-01"}],
        "notes": ["Fee applies."],
        "contact_email": "info@example.org",
        "image_url": "https://example.org/hero.jpg",
        "image_alt": "Hero",
        "image_source": "official",
        "organizer_logo_url": "https://example.org/logo.png",
    }
    fallback, removed = main.prepare_fallback_insert_row(row, {"about"})
    assert "about" in removed
    for col in main.NEW_DETAIL_COLUMNS:
        assert col not in fallback
    # Existing v2 columns are preserved.
    assert fallback["dedup_key"] == "https://example.org/apply"
    assert fallback["program_key"] == "test-scholarship"
    assert fallback["source_url"] == "https://listing.example/post"
    assert fallback["evidence"]["deadline"] == {"quote": "q", "verified": True}
    detail = fallback["evidence"]["detail"]
    assert detail["about"] == "Short about."
    assert detail["benefits"] == ["Tuition"]
    assert detail["keyDates"][0]["label"] == "Application deadline"
    assert detail["contactEmail"] == "info@example.org"
    assert detail["imageUrl"] == "https://example.org/hero.jpg"
    assert detail["imageSource"] == "official"
    assert detail["organizerLogoUrl"] == "https://example.org/logo.png"


def test_prepare_fallback_insert_row_only_strips_named_old_optional_column():
    row = {
        "title": "Test",
        "dedup_key": "k",
        "evidence": {},
        "source_url": "https://example.org",
        "about": "About text.",
    }
    fallback, removed = main.prepare_fallback_insert_row(row, {"dedup_key"})
    assert removed == {"dedup_key"}
    assert "dedup_key" not in fallback
    # New detail columns were not the problem here, so they stay.
    assert fallback["about"] == "About text."
    assert fallback["source_url"] == "https://example.org"
    assert "detail" not in fallback["evidence"]


class _FakeResponse:
    def __init__(self, data):
        self.data = data


class _FakeTable:
    def __init__(self, failures):
        self.failures = list(failures)
        self.rows = []

    def insert(self, row):
        self.rows.append(dict(row))
        if self.failures:
            msg = self.failures.pop(0)
            if msg:
                raise Exception(msg)
        return self

    def execute(self):
        return _FakeResponse([{"id": "00000000-0000-0000-0000-000000000001"}])


class _FakeSupabase:
    def __init__(self, failures):
        self.table_obj = _FakeTable(failures)

    def table(self, name):
        return self.table_obj


def test_insert_opportunity_retries_with_evidence_bridge_on_missing_new_column(monkeypatch):
    monkeypatch.setenv("AUTO_PUBLISH", "0")
    fake = _FakeSupabase([
        "Could not find the 'about' column of 'opportunities' in the schema cache",
    ])
    opp = {
        "title": "Test Scholarship",
        "summary": "A short summary about this scholarship.",
        "application_link": "https://example.org/apply",
        "deadline_date": "2027-05-01",
        "deadline_status": "fixed",
        "full_ride": False,
        "eligibility": {"countries": ["Global"], "educationLevels": ["Masters"]},
        "required_documents": ["Transcript"],
        "instructions": "Apply online.",
        "evidence": {
            "deadline": {"quote": "close 1 May 2027", "verified": True},
        },
        "benefits": ["Tuition"],
        "contact_email": "info@example.org",
        "image_url": "https://example.org/hero.jpg",
        "image_source": "official",
    }
    opp_id = main.insert_opportunity(fake, opp, force_draft=True)
    assert opp_id
    table = fake.table_obj
    assert len(table.rows) == 2
    first, second = table.rows
    assert "about" in first and "image_url" in first
    for col in main.NEW_DETAIL_COLUMNS:
        assert col not in second
    assert second["dedup_key"] == main.canonicalize_url("https://example.org/apply")
    assert second["evidence"]["deadline"]["verified"] is True
    assert second["evidence"]["detail"]["about"] == "A short summary about this scholarship."
    assert second["evidence"]["detail"]["benefits"] == ["Tuition"]
    assert second["evidence"]["detail"]["imageUrl"] == "https://example.org/hero.jpg"
