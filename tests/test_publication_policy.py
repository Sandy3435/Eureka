"""Offline tests for the 2026-12-30 two-tier publication policy."""

import main
import quality


def _opp(**overrides):
    base = {
        "title": "Global Fellowship 2027",
        "organizer": "Example University",
        "category": "Fellowship",
        "application_link": "https://www.example.edu/fellowship/apply",
        "deadline": "1 January 2099",
        "deadline_date": "2099-01-01",
        "deadline_status": "fixed",
        "full_ride": False,
        "summary": "A fellowship for students.",
        "evidence": {
            "eligibility_screen": {"decision": "suitable", "reason": "open"},
            "funding_assessment": {"decision": "acceptable", "reason": "ok"},
        },
    }
    base.update(overrides)
    return base


def _site(**overrides):
    site = {
        "website": {"checked": True, "ok": True, "hard_broken": False, "reason": ""},
        "homepage_text": "Example University fellowship homepage.",
        "contact_text": "",
        "combined_text": "",
        "social": {"verified": True, "found": ["https://facebook.com/exampleuniversity"]},
        "cancellation_hits": [],
    }
    site.update(overrides)
    return site


def test_clean_opportunity_publishes_with_zero_or_two_soft_flags():
    opp = _opp()
    res = quality.assess_publication_flags(
        opp,
        "Applications for the 2027 fellowship are open.",
        site_check=_site(),
        social_check={"verified": True, "found": ["https://facebook.com/exampleuniversity"]},
    )
    assert res["status"] == "live"
    assert res["publish"] is True
    assert res["hard_flags"] == []
    assert res["draft_reasons"] == []
    assert main.should_publish_final(opp, flags=res) is True

    # 1-2 soft flags are metadata only, not a draft hold.
    soft_only = quality.assess_publication_flags(
        opp,
        "Applications for the 2027 fellowship are open.",
        site_check=_site(),
        social_check={"verified": True, "found": []},
    )
    assert soft_only["status"] == "live"
    assert "no_social_media" in soft_only["soft_flags"]
    assert len(soft_only["soft_flags"]) < 3


def test_one_hard_flag_holds_draft_with_reason_and_explanation():
    opp = _opp(
        application_link="https://paytoapply.example/grant",
        title="Global Youth Grant 2027",
        organizer="Bright Futures Collective",
    )
    res = quality.assess_publication_flags(
        opp,
        "The 2027 grant is open. Pay the mandatory $25 application fee to submit your application.",
        site_check=_site(website={"checked": True, "ok": True, "hard_broken": False}),
        social_check={"verified": True, "found": ["https://facebook.com/brightfutures"]},
    )
    assert res["status"] == "draft"
    assert "upfront_payment_required" in res["hard_flags"]
    assert "upfront_payment_required" in res["draft_reasons"]
    assert res["explanation"]
    assert main.should_publish_final(opp, flags=res) is False


def test_standard_university_fee_tuition_and_refundable_deposit_are_not_traps():
    uni = {"title": "Example University Scholarship", "organizer": "Example University"}
    assert not quality.detect_upfront_payment(
        uni, "There is a $60 application fee for admission."
    )[0]
    assert not quality.detect_upfront_payment(
        {"title": "Example University Scholarship", "organizer": "Example University"},
        "Applicants should complete the portal but do not pay the 60 EUR registration fee. "
        "Full tuition fees are covered; an optional refundable deposit may apply.",
    )[0]
    assert quality.detect_upfront_payment(
        {"title": "Mystery Prize", "organizer": "Unknown Collective"},
        "Pay a registration fee to unlock the application form.",
    )[0]


def test_broken_or_missing_website_is_hard_flag_and_holds_draft():
    opp = _opp()
    res = quality.assess_publication_flags(
        opp,
        "Applications open.",
        site_check=_site(website={
            "checked": True, "ok": False, "hard_broken": True,
            "reason": "official page not found (HTTP 404)",
        }),
        social_check={"verified": False, "found": []},
    )
    assert res["status"] == "draft"
    assert "broken_or_missing_website" in res["hard_flags"]
    assert "404" in res["explanation"]

    missing = quality.assess_publication_flags(
        _opp(application_link=""),
        "Applications open.",
        site_check={},
    )
    assert "broken_or_missing_website" in missing["hard_flags"]


def test_cancellation_signal_flags_social_snippet_and_ignores_benign_text():
    snippet = "The 2027 Africa Youth Summit has been cancelled due to funding cuts."
    hits = quality.detect_cancellation(snippet, "https://www.instagram.com/p/abc123/")
    assert hits and hits[0]["keyword"] in ("cancelled", "canceled")
    assert hits[0]["source_url"] == "https://www.instagram.com/p/abc123/"
    assert "cancelled" in hits[0]["snippet"].lower()

    assert not quality.detect_cancellation(
        "Refusing the room means your scholarship will be cancelled."
    )
    assert not quality.detect_cancellation(
        "04/21/2020 8th Heidelberg Laureate Forum postponed until 2021"
    )
    assert not quality.detect_cancellation(
        "The start date may need to be postponed depending on visa processing."
    )
    assert quality.detect_cancellation("Applications are suspended until further notice.")
    assert quality.detect_cancellation("We are no longer accepting applications for 2027.")

    opp = _opp()
    res = quality.assess_publication_flags(
        opp,
        "Applications for the 2027 fellowship are open.",
        site_check=_site(),
        cancellation_hits=hits,
        social_check={"verified": True, "found": ["https://instagram.com/example"]},
    )
    assert res["status"] == "draft"
    assert "possible_cancellation" in res["hard_flags"]
    assert res["cancellation"]["flagged_canceled"] is True
    assert res["cancellation"]["source_url"] == "https://www.instagram.com/p/abc123/"


def test_three_soft_flags_hold_but_established_institution_never_gets_no_track_record():
    opp = _opp(
        title="Global Innovation Grant 2027",
        organizer="Bright Futures Collective",
        application_link="https://example.org/apply",
    )
    res = quality.assess_publication_flags(
        opp,
        "First edition of the grant. Applications are open.",
        site_check=_site(
            homepage_text="Welcome to the Bright Futures Collective.",
            contact_text="Contact us by email.",
            social={"verified": True, "found": []},
        ),
        social_check={"verified": True, "found": []},
    )
    assert set(res["soft_flags"]) == {
        "no_track_record", "no_social_media", "unaffiliated_org",
    }
    assert res["status"] == "draft"
    assert set(res["draft_reasons"]) == {
        "no_track_record", "no_social_media", "unaffiliated_org",
    }
    assert "3+ soft flags" in res["explanation"]

    # Established university / government / UN body: first edition is fine.
    for organizer in ("University of Example", "Ministry of Education", "United Nations", "UNESCO"):
        inst = _opp(organizer=organizer, title="First Annual Innovation Grant 2027")
        out = quality.assess_publication_flags(
            inst,
            "First edition of the grant. Applications are open.",
            site_check=_site(homepage_text=f"{organizer} official page."),
            social_check={"verified": True, "found": ["https://facebook.com/org"]},
        )
        assert "no_track_record" not in out["soft_flags"]


def test_unverified_social_scrape_does_not_trigger_no_social_media():
    res = quality.assess_publication_flags(
        _opp(),
        "Applications are open.",
        site_check=_site(social={"verified": False, "found": [], "failed_urls": ["https://example.edu/contact"]}),
        social_check={"verified": False, "found": [], "failed_urls": ["https://example.edu/contact"]},
    )
    assert "no_social_media" not in res["soft_flags"]


def test_expired_deadline_sets_expired_and_never_publishes():
    opp = _opp(deadline_date="2020-01-01")
    res = quality.assess_publication_flags(opp, "Applications open.", site_check=_site())
    assert res["status"] == "expired"
    assert res["expired"] is True
    assert res["publish"] is False
    assert "deadline_passed" in res["draft_reasons"]
    assert main.should_publish_final(opp, flags=res) is False

    review = quality.expired_review_metadata(opp, "2026-12-30")
    assert review["status"] == "expired"
    assert review["draft_reasons"] == ["deadline_passed"]


def test_review_metadata_stores_soft_flags_and_blank_draft_reasons_when_live():
    res = quality.assess_publication_flags(
        _opp(),
        "Applications are open.",
        site_check=_site(),
        social_check={"verified": True, "found": []},
    )
    review = quality.build_review_metadata(res)
    assert review["status"] == "live"
    assert review["soft_flags"] == ["no_social_media"]
    assert review["draft_reasons"] == []
