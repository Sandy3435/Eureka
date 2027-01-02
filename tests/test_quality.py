"""Tests for the scraper's deterministic quality gates (no network/DB)."""

import datetime

import main
import quality


PAGE = """
2027 Global Leadership Fellowship
Applications are open now and close on 15 February 2027.
Who can apply: nationals of any African country aged 18-30 who hold an undergraduate degree.
What you get: full tuition, return airfare, accommodation and a monthly living stipend.
How to apply: submit the online form on the official fellowship portal.
"""


def test_quote_in_text_accepts_exact_and_rejects_paraphrase_or_placeholder():
    assert quality.quote_in_text("close on 15 February 2027", PAGE)
    assert quality.quote_in_text("Applications are open now ... a monthly living stipend", PAGE)
    # curly apostrophes/case/whitespace are normalised
    assert quality.quote_in_text("  FULL TUITION, return airfare ", PAGE)
    # paraphrases and placeholders never pass
    assert not quality.quote_in_text("deadline is February 15", PAGE)
    assert not quality.quote_in_text("not stated", PAGE)
    assert not quality.quote_in_text("", PAGE)
    assert not quality.quote_in_text("short", PAGE)


def test_verify_evidence_marks_each_field():
    ev = quality.verify_evidence(
        {
            "deadline": {"quote": "close on 15 February 2027"},
            "open_status": {"quote": "Applications are open now"},
            "eligibility": {"quote": "nationals of any African country aged 18-30"},
            "funding": {"quote": "full tuition, return airfare, accommodation and a monthly living stipend"},
            "application": {"quote": "submit the online form on the official fellowship portal"},
        },
        PAGE,
    )
    assert all(ev[k]["verified"] for k in quality.EVIDENCE_KEYS)
    assert quality.evidence_status(ev)[0] is True

    bad = quality.verify_evidence({"deadline": "made-up quote from nowhere"}, PAGE)
    assert bad["deadline"]["verified"] is False
    assert set(quality.evidence_status(bad)[1]) == set(quality.CRITICAL_EVIDENCE_KEYS)


def test_cycle_is_ambiguous_catches_partner_clusters():
    assert quality.cycle_is_ambiguous("Rolling / Varies by Partner Conference")
    assert quality.cycle_is_ambiguous("Deadlines vary by course")
    assert quality.cycle_is_ambiguous("Each partner university runs its own separate deadline")
    assert quality.cycle_is_ambiguous("Aligns with Tulane admission deadlines")
    assert not quality.cycle_is_ambiguous("15 February 2027")
    assert not quality.cycle_is_ambiguous("Rolling admissions")


def test_assess_deadline_fixed_future_can_auto_publish():
    res = quality.assess_deadline(
        "2027-02-15", "fixed", "15 February 2027", {}, today="2026-12-26"
    )
    assert res["status"] == "fixed"
    assert res["reject_stage"] is None
    assert res["auto_publish_ok"] is True


def test_assess_deadline_rejects_past_upcoming_ambiguous_and_unknown():
    past = quality.assess_deadline(
        "2026-12-20", "fixed", "20 December 2026", {}, today="2026-12-26"
    )
    assert past["reject_stage"] == "NOT_OPEN"

    upcoming = quality.assess_deadline(
        None, "upcoming", "Applications open in March 2027", {}, today="2026-12-26"
    )
    assert upcoming["reject_stage"] == "NOT_OPEN"
    assert upcoming["status"] == "upcoming"

    amb = quality.assess_deadline(
        None, "rolling", "Rolling / Varies by Partner Conference", {}, today="2026-12-26"
    )
    assert amb["reject_stage"] == "NOT_OPEN"
    assert "ambiguous" in amb["reject_reason"]

    unknown = quality.assess_deadline(
        None, "unknown", "Check the official portal for dates", {}, today="2026-12-26"
    )
    assert unknown["reject_stage"] == "NOT_OPEN"
    assert unknown["status"] == "unknown"


def test_assess_deadline_rolling_requires_verified_open_evidence_and_stays_draft():
    no_evidence = quality.assess_deadline(
        None, "rolling", "Rolling admissions", {}, today="2026-12-26"
    )
    assert no_evidence["reject_stage"] == "NOT_OPEN"

    opened = quality.assess_deadline(
        None,
        "rolling",
        "Applications are accepted on a rolling basis",
        {"open_status": {"verified": True, "quote": "Applications are accepted on a rolling basis"}},
        today="2026-12-26",
    )
    assert opened["reject_stage"] is None
    assert opened["status"] == "rolling"
    assert opened["auto_publish_ok"] is True


def test_assess_deadline_fixed_without_parseable_date_is_draft_only():
    res = quality.assess_deadline(
        None, "fixed", "Mid-February 2027", {}, today="2026-12-26"
    )
    assert res["reject_stage"] is None
    assert res["auto_publish_ok"] is False
    assert any("parsed" in n for n in res["notes"])


def test_audit_opportunity_attaches_program_key_status_and_evidence():
    opp = {
        "title": "2027 Global Leadership Fellowship",
        "organizer": "Example Foundation",
        "deadline": "15 February 2027",
        "deadline_date": "2027-02-15",
        "deadline_status": "fixed",
        "full_ride": True,
        "award": "Full tuition + airfare + accommodation + stipend",
        "summary": "Fully funded.",
        "eligibility": {"countries": ["Global"], "educationLevels": ["All Levels"]},
        "evidence": {
            "deadline": "close on 15 February 2027",
            "open_status": "",
            "eligibility": "nationals of any African country aged 18-30",
            "funding": "full tuition, return airfare, accommodation and a monthly living stipend",
            "application": "submit the online form on the official fellowship portal",
        },
    }
    audit = quality.audit_opportunity(opp, PAGE, today="2026-12-26")
    gate = audit["gate"]
    assert gate["reject_stage"] is None
    assert gate["evidence_ok"] is True
    assert gate["funding_ok"] is True
    assert gate["auto_publish_ok"] is True
    assert "example" in opp["program_key"] and "leadership" in opp["program_key"]
    assert opp["deadline_status"] == "fixed"

    # A paraphrased eligibility quote drops auto-publish but does not reject the row.
    opp2 = {**opp, "evidence": {**opp["evidence"], "eligibility": "must be African"}}
    audit2 = quality.audit_opportunity(dict(opp2), PAGE, today="2026-12-26")
    assert audit2["gate"]["reject_stage"] is None
    assert audit2["gate"]["auto_publish_ok"] is False
    assert "eligibility" in audit2["gate"]["missing_evidence"]


def test_program_key_collapses_yearly_editions_but_keeps_tracks_apart():
    a = quality.normalize_program_key("Chevening Scholarships 2027", "Chevening")
    b = quality.normalize_program_key("Chevening Scholarship 2026", "Chevening")
    assert a == b == "chevening"

    faspe_general = quality.normalize_program_key("FASPE Fellowship 2027", "FASPE")
    faspe_journalism = quality.normalize_program_key("FASPE Journalism Fellowship 2027", "FASPE")
    assert faspe_general != faspe_journalism

    acme = quality.normalize_program_key("Leadership Fellowship 2027", "Acme Foundation")
    beta = quality.normalize_program_key("Leadership Fellowship 2027", "Beta Trust")
    assert acme != beta


def test_is_duplicate_matches_program_series_and_catches_aggregator_link():
    row = {
        "title": "Chevening Scholarships 2026",
        "organizer": "Chevening",
        "application_link": "https://www.chevening.org/scholarships/2026/",
        "program_key": quality.normalize_program_key("Chevening Scholarships 2026", "Chevening"),
    }
    assert main._is_duplicate(
        row, "Chevening Scholarship 2027", "https://www.chevening.org/scholarships/2027/", "Chevening"
    )
    # Same generic title but a different organizer is not a duplicate.
    other = {
        "title": "Leadership Fellowship 2027",
        "organizer": "Beta Trust",
        "application_link": "https://beta.example/leadership",
        "program_key": quality.normalize_program_key("Leadership Fellowship 2027", "Beta Trust"),
    }
    assert not main._is_duplicate(
        other,
        "Leadership Fellowship 2027",
        "https://acme.example/leadership",
        "Acme Foundation",
    )


def test_aggregator_detection_includes_live_blog_and_not_official():
    assert main.is_aggregator("https://scholarships.co.zw/scholarships/foo-2027")
    assert main.is_aggregator("https://www.opportunitiesforafricans.com/foo/")
    assert main.is_aggregator("https://www.bold.org/scholarships/foo")
    assert not main.is_aggregator("https://www.chevening.org/scholarships/")
    assert not main.is_aggregator("https://apply.jhu.edu/tuition-aid/")
    # Suffix matching must not treat "notbold.org" as bold.org.
    assert not main.is_aggregator("https://notbold.org/scholarships/x")


def test_roundup_and_application_link_support_helpers():
    assert main.looks_like_roundup("Top 10 Fully Funded Scholarships for 2027")
    assert main.looks_like_roundup("Best Fellowships for African Students")
    assert not main.looks_like_roundup("Chevening Scholarship 2027")
    assert main.application_link_supported(
        "https://example.org/scholarships/foo",
        "https://apply.example.org/foo",
        ["https://apply.example.org/foo"],
    )
    assert not main.application_link_supported(
        "https://example.org/scholarships/foo",
        "https://unrelated.example/apply",
        ["https://example.org/about"],
    )


def test_candidate_memory_skip_reason_and_retry_delays():
    now = datetime.datetime(2026, 12, 26, tzinfo=datetime.timezone.utc)
    future = (now + datetime.timedelta(days=5)).isoformat()
    past = (now - datetime.timedelta(days=1)).isoformat()
    assert quality.candidate_skip_reason(
        {"status": "rejected", "next_retry_at": future}, now
    )
    assert quality.candidate_skip_reason({"status": "queued"}, now)
    assert not quality.candidate_skip_reason(
        {"status": "rejected", "next_retry_at": past}, now
    )
    assert not quality.candidate_skip_reason(None, now)
    assert quality.candidate_retry_delay_seconds("rejected", "RULE_0", "DIRECTORY_HUB") == 30 * 86400
    assert quality.candidate_retry_delay_seconds("rejected", "RULE_0", "NOT_OPEN") == 14 * 86400
    assert quality.candidate_retry_delay_seconds("error", "SCRAPE") == 86400
    assert quality.candidate_retry_delay_seconds("approved") == 180 * 86400


def test_rolling_evidence_and_auto_publish_gate():
    ev = quality.verify_evidence(
        {
            "open_status": {"quote": "Applications are accepted on a rolling basis"},
            "eligibility": {"quote": "nationals of any African country aged 18-30"},
            "funding": {"quote": "full tuition, return airfare, accommodation and a monthly living stipend"},
            "application": {"quote": "submit the online form on the official fellowship portal"},
        },
        "Applications are accepted on a rolling basis. " + PAGE,
    )
    ok, missing = quality.evidence_status(ev, "rolling")
    assert ok and not missing
    ok_fixed, missing_fixed = quality.evidence_status(ev, "fixed")
    assert not ok_fixed and missing_fixed == ["deadline"]

    opp = {
        "match": 80,
        "title": "Example Fellowship",
        "organizer": "Example Foundation",
        "summary": "A rolling fellowship for African students.",
        "full_ride": False,
        "deadline_status": "rolling",
        "deadline_date": None,
        "eligibility": {"countries": ["Africa"], "educationLevels": ["Undergraduate"]},
        "application_link": "https://example.org/fellowship/apply",
        "evidence": ev,
    }
    assert main.should_auto_publish(opp)
    assert not main.should_auto_publish({**opp, "evidence": {**ev, "open_status": {"quote": "", "verified": False}}})


def test_feed_entry_links_reads_official_links_from_entry_body():
    entry = {
        "summary": (
            '<p>Apply here: <a href="https://www.chevening.org/scholarships/">'
            "official page</a> or https://www.opportunitiesforafricans.com/foo/</p>"
        ),
        "content": [{"value": '<a href="https://apply.example.org/apply">Apply</a>'}],
    }
    links = main.feed_entry_links(
        entry, "https://www.opportunitiesforafricans.com/2027/01/example/"
    )
    assert "https://www.chevening.org/scholarships/" in links
    assert "https://apply.example.org/apply" in links
    assert not any(main.is_aggregator(u) for u in links)
    assert main.feed_entry_links({}, "https://x.org") == []


def test_recheck_interval_days():
    import recheck

    assert recheck.recheck_interval_days("rolling") == 7
    assert recheck.recheck_interval_days("fixed") == 14


def test_sanitize_countries_collapses_contradictory_global_mix():
    assert main.sanitize_countries(["Global", "United States", "Kenya"]) == ["Global"]
    assert main.sanitize_countries(["Kenya", "USA"]) == ["Kenya", "United States"]


def test_value_led_titles_lead_with_full_funding_or_headline_amount():
    assert quality.format_value_led_title(
        "Mastercard Foundation Scholars Program at UGHE",
        {"full_ride": True, "award": "Full tuition, stipend, flights and housing"},
    ) == "Fully Funded Mastercard Foundation Scholars Program at UGHE"

    assert quality.format_value_led_title(
        "University of Rwanda Scholarship",
        {"full_ride": False, "award": "Up to $10,000 award for tuition"},
    ) == "Up to 10,000 USD University of Rwanda Scholarship"

    assert quality.format_value_led_title(
        "Western University National Scholarship Program",
        {"award": "Up to $100,000"},
    ) == "Up to 100,000 USD Western University National Scholarship Program"

    assert quality.format_value_led_title(
        "Lee Global Education Awards", {"award": "$500 - $10,000"}
    ) == "500–10,000 USD Lee Global Education Awards"

    assert quality.format_value_led_title(
        "Research Ireland Empower PhD Scholarship",
        {"award": "€25,000/year stipend and full tuition for up to 4 years."},
    ) == "25,000 EUR/year Research Ireland Empower PhD Scholarship"

    assert quality.format_value_led_title(
        "Master Mind Scholarships",
        {"award": "Grant of €5.375 or €10.750 per academic year plus a tuition fee waiver."},
    ) == "5,375 EUR Master Mind Scholarships"

    assert quality.format_value_led_title(
        "LVMH Prize", {"award": "Up to 400,000€ endowment and a one-year mentorship"}
    ) == "Up to 400,000 EUR LVMH Prize"

    assert quality.format_value_led_title(
        "L'Oréal Paris Women for Worth Awards",
        {"award": "AU$32,000 charitable grant and mentorship"},
    ) == "32,000 AUD L'Oréal Paris Women for Worth Awards"

    assert quality.format_value_led_title(
        "Klaus J. Jacobs Research Prize",
        {"award": "1 million Swiss Francs endowment"},
    ) == "1 million CHF Klaus J. Jacobs Research Prize"

    assert quality.format_value_led_title(
        "PIN@20 Essay Competition",
        {"award": "USD 1,500 education scholarship, computer, certificates"},
    ) == "1,500 USD PIN@20 Essay Competition"

    # Compact magnitude suffix without a space must not crash _title_number.
    assert quality.format_value_led_title(
        "Innovation Challenge",
        {"award": "$100K grand prize for winning team"},
    ) == "100 k USD Innovation Challenge"
    assert quality.format_value_led_title(
        "Climate Grant",
        {"award": "Up to €50k+ in seed funding"},
    ) == "Up to 50 k+ EUR Climate Grant"
    assert quality.format_value_led_title(
        "Research Award",
        {"award": "£1million endowment"},
    ) == "1 million GBP Research Award"


def test_titles_are_shortened_to_at_most_ten_words():
    long_title = (
        "310 EUR/month Ghent University Special Research Fund - Doctoral Scholarships "
        "for Candidates from the Global South 2027"
    )
    out = quality.format_value_led_title(long_title, {"award": "310 EUR/month"})
    assert quality.title_word_count(out) <= 10
    assert out.startswith("310 EUR/month Ghent University")
    assert "Scholarships" in out

    out2 = quality.format_value_led_title(
        "African STARS Fellowship Programme - Advanced and Translational Training "
        "(ATT) Fellowship 2027",
        {"full_ride": True},
    )
    assert out2 == "Fully Funded African STARS Fellowship Programme"
    assert quality.title_word_count(out2) <= 10

    for title in (
        "Fully Funded Sustainability and Conservation Science Postdoctoral Fellowship "
        "at the University of Pennsylvania",
        "Up to 600 USD Leadership & Advocacy for Women in Africa (LAWA) Fellowship Program 2027/2028",
        "UN DESA Fellowships Programme for Technical Cooperation Capacity Building and "
        "Human Resources Development",
    ):
        short = quality.shorten_title(title)
        assert quality.title_word_count(short) <= 10
        assert short.split()[-1].lower() not in {"and", "for", "of", "the", "with", "at"}


def test_value_led_titles_do_not_overclaim_or_duplicate_prefixes():
    # Partial or ambiguous schemes must not be labelled Fully Funded.
    for award in (
        "Fully funded, partially funded, and forum access scholarship places available.",
        "Fully funded spots waive the USD 910 program fee and cover accommodation.",
        "Fully Funded delegate position covering program fee and stay (applicants pay $10 registration fee).",
        "Partial or full tuition fee waiver for selected students.",
        "Full tuition fee waiver for one year.",
        "Fully or partially funded delegate packages (subject to selection and a $22 application fee).",
        "Partially subsidised accommodation with a weekly contribution to $350 per week.",
        "Tuition waivers available (Note: Tuition is $12,000/year; living costs are self-funded).",
    ):
        label = quality.funding_value_label({"award": award, "full_ride": False})
        assert label == "", (award, label)

    # Existing generated prefixes are replaced/stripped instead of stacked.
    assert quality.format_value_led_title(
        "Fully Funded Old Scholarship", {"full_ride": True}
    ) == "Fully Funded Old Scholarship"
    assert quality.format_value_led_title(
        "Up to 5,000 USD Old Scholarship", {"award": "Up to $10,000"}
    ) == "Up to 10,000 USD Old Scholarship"
    assert quality.strip_value_prefix(
        "Up to 10,000 USD University of Rwanda Scholarship"
    ) == "University of Rwanda Scholarship"
    # A raw title that merely starts with "Full" is left untouched.
    assert quality.strip_value_prefix("Full ADOPT Grant: Round 11") == "Full ADOPT Grant: Round 11"


def test_value_prefix_is_ignored_for_programme_keys_and_title_matching():
    base = "MIT Climate & Energy Prize 2027"
    prefixed = "100,000+ USD MIT Climate & Energy Prize 2027"
    assert quality.normalize_program_key(prefixed, "MIT") == quality.normalize_program_key(base, "MIT")
    assert main.normalize_title(prefixed) == main.normalize_title(base)
    assert main._is_duplicate(
        {"title": prefixed, "application_link": "https://example.org/old", "program_key": ""},
        base,
        "https://example.org/new",
        "MIT",
    )
