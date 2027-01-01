"""Tests for eligibility/accessibility screening, scholarship funding adequacy,
deep official-source extraction and complete-sentence detail cleaning."""

import datetime

import deep_extract
import enrichment
import quality


# ------------------------------------------------------------------ eligibility
def test_institution_only_opportunities_are_excluded():
    page = (
        "The Harvard Innovation Challenge is open only to students currently enrolled at "
        "Harvard University. External applicants are not eligible. Apply by 1 March 2027."
    )
    opp = {
        "title": "Harvard Innovation Challenge",
        "category": "Competition",
        "summary": "A competition for Harvard University students.",
        "eligibility": {"countries": ["Global"], "educationLevels": ["Undergraduate"]},
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] == "excluded"
    assert res["institutional_restricted"] is True
    assert any("Harvard" in x for x in res["institutional_restrictions"])


def test_scholarship_restricted_to_current_students_of_one_institution_is_excluded():
    page = (
        "This scholarship is restricted to current students of McGill University. "
        "Applicants must be currently enrolled at McGill University."
    )
    opp = {
        "title": "McGill Research Scholarship",
        "category": "Scholarship",
        "summary": "Scholarship for current McGill students.",
        "eligibility": {"countries": ["Canada"], "educationLevels": ["Masters"],
                        "notes": ["Open only to current students of McGill University."]},
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] == "excluded"
    assert any("McGill" in x for x in res["institutional_restrictions"])


def test_university_hosted_competition_open_to_external_students_remains_eligible():
    page = (
        "The Oxford Student Essay Prize is hosted by Oxford University and is open to "
        "students from any university or country worldwide. Undergraduate and master's "
        "students may apply individually."
    )
    opp = {
        "title": "Oxford Student Essay Prize",
        "category": "Competition",
        "summary": "An international essay competition hosted by Oxford University.",
        "eligibility": {
            "countries": ["Global"], "nationalities": ["Global"],
            "educationLevels": ["Undergraduate", "Masters"],
            "notes": ["Open to students from any university or country worldwide."],
        },
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] in ("suitable", "restricted_acceptable")
    assert res["institutional_restricted"] is False
    assert res["institutional_restrictions"] == []


def test_university_scholarship_requiring_admission_is_not_institution_restricted():
    # External applicants can apply for admission to the university programme;
    # requiring an admission offer is not "already enrolled at one institution".
    page = (
        "The Global Excellence Scholarship is open to international students from any country. "
        "Applicants must hold an offer of admission for a full-time master's programme at "
        "Example University and apply through the scholarship portal."
    )
    opp = {
        "title": "Global Excellence Scholarship",
        "category": "Scholarship",
        "summary": "Merit scholarship for international master's students at Example University.",
        "eligibility": {
            "countries": ["Global"], "educationLevels": ["Masters"],
            "notes": ["Must hold an offer of admission for a full-time master's programme at Example University."],
            "institutionalRestrictions": ["Example University"],
        },
        "award": "Full tuition fee waiver for the duration of the master's programme",
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] in ("suitable", "restricted_acceptable")
    assert res["institutional_restricted"] is False
    assert res["institutional_restrictions"] == []

    # A genuine current-student-only restriction in the same shape is excluded.
    restricted = {
        **opp,
        "summary": "Scholarship for current students of Example University.",
        "eligibility": {
            **opp["eligibility"],
            "notes": ["Restricted to current students of Example University."],
            "institutionalRestrictions": ["Example University"],
        },
    }
    res2 = quality.screen_eligibility(restricted, "Restricted to current students of Example University.")
    assert res2["decision"] == "excluded"
    assert res2["institutional_restricted"] is True


def test_admission_offer_with_financial_aid_subrestriction_is_not_institution_restricted():
    page = (
        "The Summer Programme is open to high-school students worldwide aged 16-18. "
        "Financial aid is restricted to US citizens and permanent residents."
    )
    opp = {
        "title": "Summer Programme",
        "category": "Conference",
        "summary": "Pre-college summer programme.",
        "eligibility": {
            "countries": ["Global"], "educationLevels": ["High School"],
            "notes": ["Open to high-school students worldwide."],
            "institutionalRestrictions": ["degree-seeking Harvard College"],
        },
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] in ("suitable", "restricted_acceptable")
    assert res["institutional_restricted"] is False


def test_postdoctoral_early_career_fellowship_is_not_excluded_as_staff_only():
    page = (
        "The Early Career Research Fellowship is open to African nationals aged 35 or younger "
        "who hold a PhD and are within five years of completing it."
    )
    opp = {
        "title": "Early Career Research Fellowship",
        "category": "Fellowship",
        "eligibility": {
            "countries": ["Africa"], "nationalities": ["Africa"],
            "educationLevels": ["PhD", "Early Career"], "ageMax": 35,
        },
        "award": "$2,000 monthly stipend, accommodation allowance and return air ticket",
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] != "excluded"


def test_full_phd_studentship_and_full_option_scholarships_are_eligible():
    studentship = {
        "category": "Scholarship",
        "award": "Full PhD studentship funding including tuition and stipend, subject to international student caps.",
        "summary": "Fully funded PhD studentship open to UK and international students.",
    }
    assert quality.assess_funding(studentship)["decision"] == "acceptable"
    full_option = {
        "category": "Scholarship",
        "award": "Partial or full tuition fee reduction for international master's students.",
        "summary": "Scholarship with partial or full tuition reduction.",
        "funding_level": "partial",
    }
    assert quality.assess_funding(full_option)["decision"] == "acceptable"
    fixed_waiver = {
        "category": "Scholarship",
        "award": "£7,500 tuition fee waiver for one year.",
        "summary": "Partial tuition fee waiver.",
    }
    assert quality.assess_funding(fixed_waiver)["decision"] == "excluded"


def test_current_students_restriction_with_hyphenated_institution_is_excluded():
    page = "Applicants must be current UNC Kenan-Flagler Business School students."
    opp = {
        "title": "Business Internship Program",
        "category": "Internship",
        "eligibility": {
            "countries": ["United States"], "educationLevels": ["Undergraduate"],
            "notes": ["Applicants must be current UNC Kenan-Flagler Business School students."],
            "institutionalRestrictions": ["UNC Kenan-Flagler Business School"],
        },
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] == "excluded"


def test_partially_funded_label_with_full_tuition_and_self_funded_flights_is_eligible():
    opp = {
        "category": "Scholarship",
        "award": "Masters Research Scholarship",
        "summary": (
            "A partially funded scholarship for new Masters research students. It covers tuition "
            "but does not guarantee accommodation, airfare, or visa expenses."
        ),
    }
    res = quality.assess_funding(opp)
    assert res["decision"] == "acceptable"
    assert res["level"] == "full_tuition"


def test_website_boilerplate_and_entering_or_enrolled_conditions_do_not_exclude():
    page = (
        "Foreign Language Pages: parts of this Website offered in other languages are a service "
        "exclusively for staff and guests of Example University who are not proficient in German. "
        "Potential project supervisors can find information on SharePoint (University staff only). "
        "Applicants must be entering or enrolled in a full-time thesis-based master's programme "
        "at Dalhousie University. Currently enrolled students must have completed no more than "
        "three academic terms. The scholarship is available to both Canadian and international "
        "students. Applicants must be admitted to a master's programme at Maastricht University."
    )
    opp = {
        "title": "International Master's Scholarship",
        "category": "Scholarship",
        "summary": "Open to entering or enrolled master's students at Dalhousie University.",
        "eligibility": {
            "countries": ["Global"], "educationLevels": ["Masters"],
            "notes": [
                "Applicants must be entering or enrolled in a full-time thesis-based master's programme at Dalhousie University.",
                "Currently enrolled students must have completed no more than three academic terms.",
                "The scholarship is available to both Canadian and international students.",
                "Applicants must be admitted to a master's programme at Maastricht University.",
            ],
            "institutionalRestrictions": ["Dalhousie University", "Maastricht University", "Example University"],
        },
        "award": "Full tuition fee waiver",
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] != "excluded"
    assert res["institutional_restricted"] is False


def test_exclusively_for_students_enrolled_at_named_institution_is_excluded():
    page = "This competition is exclusively for students enrolled at the University of Toronto."
    opp = {
        "title": "Toronto Student Case Competition",
        "category": "Competition",
        "eligibility": {"countries": ["Canada"], "educationLevels": ["Undergraduate"]},
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] == "excluded"
    assert any("Toronto" in x for x in res["institutional_restrictions"])


def test_audit_preserves_extra_evidence_keys_while_reverifying_quotes():
    opp = {
        "title": "Global Fellowship", "category": "Fellowship",
        "deadline": "1 February 2027", "deadline_date": "2027-02-01", "deadline_status": "fixed",
        "eligibility": {"countries": ["Global"], "educationLevels": ["Masters"]},
        "evidence": {
            "deadline": "Applications close on 1 February 2027",
            "eligibility": "Open to all international master's students",
            "funding": "A monthly stipend is provided.",
            "application": "Apply through the online form",
            "sources": [{"url": "https://example.org/faq", "title": "FAQ"}],
            "student_costs": ["visa fees"],
        },
    }
    page = (
        "Applications close on 1 February 2027. Open to all international master's students. "
        "A monthly stipend is provided. Apply through the online form."
    )
    audit = quality.audit_opportunity(opp, page, today="2026-12-30")
    assert audit["opp"]["evidence"]["sources"][0]["url"] == "https://example.org/faq"
    assert audit["opp"]["evidence"]["student_costs"] == ["visa fees"]
    assert audit["gate"]["auto_publish_ok"] is True


def test_generic_accredited_university_enrolment_is_not_institution_restricted():
    page = (
        "Applicants must be currently enrolled at an accredited university and have "
        "completed at least two years of undergraduate study."
    )
    opp = {
        "title": "Global Innovation Fellowship",
        "category": "Fellowship",
        "eligibility": {"countries": ["Global"], "educationLevels": ["Undergraduate"]},
    }
    res = quality.screen_eligibility(opp, page)
    assert res["institutional_restricted"] is False
    assert res["decision"] != "excluded"


def test_specific_organisation_membership_is_excluded():
    page = "Only members of the Rotary Club may apply for this grant."
    opp = {
        "title": "Rotary Community Grant",
        "category": "Grant",
        "eligibility": {"countries": ["Global"], "educationLevels": ["Early Career"]},
    }
    res = quality.screen_eligibility(opp, page)
    assert res["decision"] == "excluded"


def test_unclear_eligibility_is_flagged_for_review_not_auto_published():
    opp = {
        "title": "Mystery Fellowship",
        "organizer": "Example Org",
        "category": "Fellowship",
        "deadline": "15 February 2027",
        "deadline_date": "2027-02-15",
        "deadline_status": "fixed",
        "eligibility": {},
        "evidence": {
            "deadline": {"quote": "Applications close on 15 February 2027.", "verified": True},
            "eligibility": {"quote": "Apply online.", "verified": True},
            "funding": {"quote": "Some support may be available.", "verified": True},
            "application": {"quote": "Apply online.", "verified": True},
        },
    }
    audit = quality.audit_opportunity(opp, "Applications close on 15 February 2027. Apply online.", today="2026-12-30")
    assert audit["gate"]["reject_stage"] is None
    assert audit["gate"]["eligibility"]["decision"] == "unclear"
    assert audit["gate"]["auto_publish_ok"] is False
    assert audit["gate"]["needs_review"] is True


# ------------------------------------------------------------------ funding adequacy
def test_full_ride_and_full_tuition_scholarships_are_eligible():
    full_ride = {
        "category": "Scholarship",
        "full_ride": True,
        "award": "Full tuition, round-trip airfare, accommodation and monthly stipend",
        "summary": "Fully funded scholarship.",
        "evidence": {"funding": {"quote": "Full tuition, airfare, accommodation and stipend", "verified": True}},
    }
    assert quality.assess_funding(full_ride)["decision"] == "acceptable"
    assert quality.assess_funding(full_ride)["level"] == "full"

    full_tuition_no_flights = {
        "category": "Scholarship",
        "full_ride": False,
        "award": "Full tuition fee waiver plus a monthly stipend; flights are not covered",
        "summary": "Full tuition scholarship for outstanding students.",
    }
    res = quality.assess_funding(full_tuition_no_flights)
    assert res["decision"] == "acceptable"
    assert res["level"] in ("full_tuition", "full")


def test_most_major_expenses_scholarship_is_eligible():
    opp = {
        "category": "Scholarship",
        "award": "Covers most major expenses including tuition, accommodation and living costs; students cover flights.",
        "summary": "Scholarship covering most educational costs.",
    }
    res = quality.assess_funding(opp)
    assert res["decision"] == "acceptable"
    assert res["level"] == "most"


def test_modest_partial_scholarships_are_excluded():
    examples = [
        {
            "category": "Scholarship",
            "award": "A $15,000 scholarship towards tuition fees for an expensive international degree.",
            "summary": "Partial scholarship.",
        },
        {
            "category": "Scholarship",
            "award": "10% tuition fee reduction for the duration of the course.",
            "summary": "Partial tuition discount.",
        },
        {
            "category": "Scholarship",
            "award": "£7,500 tuition fee waiver for one year.",
            "summary": "Partial tuition fee waiver.",
        },
    ]
    for opp in examples:
        res = quality.assess_funding(opp)
        assert res["decision"] == "excluded", opp["award"]
        assert res["level"] == "partial", opp["award"]


def test_50_or_100_percent_tuition_scholarship_is_eligible():
    opp = {
        "category": "Scholarship",
        "award": "50% or 100% of full-time master's tuition fees.",
        "summary": "Scholarship offering partial or full tuition.",
    }
    res = quality.assess_funding(opp)
    assert res["decision"] == "acceptable"


def test_non_scholarship_categories_not_excluded_by_funding_gate():
    for category, award in (
        ("Grant", "A $5,000 project grant towards research costs."),
        ("Internship", "Monthly stipend of $300."),
        ("Conference", "Registration waiver only; travel not covered."),
        ("Competition", "The top three ideas share a CHF 20,000 prize."),
    ):
        res = quality.assess_funding({"category": category, "award": award, "summary": award})
        assert res["decision"] == "acceptable", category


def test_audit_opportunity_rejects_restricted_and_partial_scholarship():
    page = (
        "Applications close on 15 February 2027. The scholarship is a 10% tuition fee "
        "reduction open to all international students. Apply online."
    )
    opp = {
        "title": "Partial Tuition Scholarship",
        "category": "Scholarship",
        "deadline": "15 February 2027",
        "deadline_date": "2027-02-15",
        "deadline_status": "fixed",
        "award": "10% tuition fee reduction",
        "summary": "Partial tuition discount.",
        "eligibility": {"countries": ["Global"], "educationLevels": ["Masters"]},
        "evidence": {
            "deadline": "Applications close on 15 February 2027",
            "eligibility": "open to all international students",
            "funding": "10% tuition fee reduction",
            "application": "Apply online",
        },
    }
    audit = quality.audit_opportunity(opp, page, today="2026-12-30")
    assert audit["gate"]["reject_stage"] == "INSUFFICIENT_FUNDING"
    assert audit["gate"]["auto_publish_ok"] is False

    restricted = {
        **opp,
        "title": "Institution-restricted Scholarship",
        "award": "Full tuition scholarship",
        "summary": "Restricted to current enrolled students at Harvard University.",
        "eligibility": {"countries": ["Global"], "educationLevels": ["Undergraduate"]},
        "evidence": {
            **opp["evidence"],
            "eligibility": "current enrolled students at Harvard University",
            "funding": "Full tuition scholarship",
        },
    }
    audit2 = quality.audit_opportunity(
        restricted,
        "Applications close on 15 February 2027. Restricted to current enrolled students at Harvard University. "
        "Full tuition scholarship. Apply online.",
        today="2026-12-30",
    )
    assert audit2["gate"]["reject_stage"] == "INELIGIBLE_RESTRICTED"


# ------------------------------------------------------------------ detail depth / cleanup
def test_incomplete_fragments_are_removed_from_detail_lists():
    raw = {
        "benefits": [
            "Selected participants receive full tuition, accommodation and round-trip airfare as part of the programme.",
            "Note: upcoming info",
            "Funding details:",
            "Accommodation and",
            "Selected participants also receive health insurance and a monthly living stipend.",
        ],
        "activities": [
            "Application: Complete the online application form and submit academic transcripts.",
            "Application: Prepare a project proposal...",
            "After selection: Attend weekly workshops and present a final project.",
        ],
        "notes": ["Note: upcoming info", "For questions, contact info@example.org and we will help.", "See details:"],
    }
    clean = enrichment.sanitize_detail_fields(raw)
    assert len(clean["benefits"]) == 2
    assert all(not b.endswith(("...", ":")) for b in clean["benefits"])
    assert all("upcoming info" not in b.lower() for b in clean["benefits"])
    assert len(clean["activities"]) == 2
    assert all("..." not in a for a in clean["activities"])
    assert len(clean["notes"]) == 1
    assert "info@example.org" in clean["notes"][0]


def test_benefits_keep_detailed_explanatory_sentences():
    detailed = (
        "Selected participants receive full tuition for the duration of the master's programme, "
        "single-room accommodation on campus, round-trip economy airfare, health insurance and a "
        "monthly living stipend paid throughout the programme."
    )
    clean = enrichment.sanitize_detail_fields({"benefits": [detailed]})
    assert clean["benefits"] == [detailed]


def test_key_dates_capture_approximate_flag_and_preserve_order():
    dates = enrichment.sanitize_key_dates([
        {"label": "Results announced", "date": "mid-March 2027", "approximate": True},
        {"label": "Application deadline", "date": "1 February 2027", "iso_date": "2027-02-01"},
        {"label": "Programme start", "date": "27 April 2027", "iso_date": "2027-04-27", "confirmed": True},
    ])
    assert [d["label"] for d in dates] == ["Application deadline", "Results announced", "Programme start"]
    assert dates[1].get("approximate") is True
    assert not dates[2].get("approximate")


def test_contact_email_is_added_to_notes_as_complete_sentence():
    out = enrichment.derive_detail_fields({
        "summary": "A fellowship for African students.",
        "contact_email": "fellowships@example.org",
    })
    assert any("fellowships@example.org" in n for n in out["notes"])
    assert any(n.startswith("For questions about the application process") for n in out["notes"])


# ------------------------------------------------------------------ deep extraction helpers
def test_select_official_pages_prioritises_faq_eligibility_and_apply():
    base = "https://example.org/scholarships/global-fellowship"
    links = [
        "https://example.org/scholarships/global-fellowship/faq",
        "https://example.org/scholarships/global-fellowship/eligibility",
        "https://example.org/scholarships/global-fellowship/how-to-apply",
        "https://example.org/about",
        "https://facebook.com/exampleorg",
        "https://opportunitydesk.org/2026/12/01/global-fellowship/",
        "https://example.org/news/2026/party",
    ]
    pages = deep_extract.select_official_pages(
        base,
        links=links,
        link_pairs=[
            ("https://example.org/scholarships/global-fellowship/faq", "Frequently Asked Questions"),
            ("https://example.org/scholarships/global-fellowship/eligibility", "Who can apply"),
            ("https://example.org/scholarships/global-fellowship/how-to-apply", "How to apply"),
        ],
        app_url="https://example.org/scholarships/global-fellowship/apply",
        max_pages=4,
    )
    assert pages[0].endswith("/apply")
    assert any("faq" in p for p in pages)
    assert any("eligibility" in p for p in pages)
    assert not any("facebook.com" in p or "opportunitydesk.org" in p for p in pages)
    assert not any("/news/" in p for p in pages)


def test_build_combined_text_keeps_source_provenance():
    combined = deep_extract.build_combined_text(
        "Main programme page text.",
        [{"url": "https://example.org/faq", "title": "FAQ", "text": "Frequently asked questions and answers."}],
    )
    assert "Main programme page text." in combined
    assert "=== OFFICIAL SOURCE: FAQ" in combined
    assert "https://example.org/faq" in combined
    assert "Frequently asked questions and answers." in combined


def test_extract_emails_from_application_form_and_ignore_junk():
    emails = deep_extract.extract_emails(
        'Contact us at <a href="mailto:Fellowships@OIST.jp">email</a>. '
        "Support: support@example.com. Logo logo.png@assets.oist.jp. "
        'Form value="apply@official.org"'
    )
    assert "Fellowships@OIST.jp" in emails
    assert "apply@official.org" in emails
    assert not any("support@example.com" in e for e in emails)
    assert not any("logo.png" in e for e in emails)


def test_clean_ai_detail_accepts_detailed_fields_and_screening():
    ai = deep_extract.clean_ai_detail({
        "about": "This fellowship brings together young leaders from across Africa to work on community projects with mentorship and training.",
        "benefits": [
            "Selected fellows receive full tuition, accommodation, round-trip airfare and a monthly living stipend as part of the programme.",
            "Note: upcoming info",
        ],
        "activities": [
            "Application: Submit the online application form, essays and two recommendation letters.",
            "After selection: Attend monthly workshops, complete a community project and present results at the closing forum.",
        ],
        "key_dates": [
            {"label": "Application deadline", "date": "15 February 2027", "iso_date": "2027-02-15"},
            {"label": "Results announcement", "date": "mid-March 2027", "approximate": True},
        ],
        "notes": ["For questions about the application process, contact the organising team at info@example.org."],
        "contact_email": "info@example.org",
        "funding_level": "full",
        "institutional_restrictions": [],
        "international_accepted": True,
        "eligibility_notes": ["Open to nationals of any African country aged 18-30."],
    })
    assert ai["about"]
    assert len(ai["benefits"]) == 1
    assert len(ai["activities"]) == 2
    assert ai["key_dates"][1].get("approximate") is True
    assert ai["funding_level"] == "full"
    assert ai["international_accepted"] is True
