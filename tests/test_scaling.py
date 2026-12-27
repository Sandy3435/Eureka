"""Offline tests for the scaled scraper modules (no network/DB)."""

import json

import content
import main
import pipeline
from ai_vetter import Vetter


def test_is_program_url_relaxed_news_blog_events_with_hints():
    assert main.is_program_url("https://x.org/news/2027-fellowship-call")
    assert main.is_program_url("https://x.org/blog/daad-scholarship-guide")
    assert main.is_program_url("https://x.org/events/global-youth-summit-2027")
    assert main.is_program_url("https://x.org/cohort-7")
    assert main.is_program_url("https://x.org/updates/article", anchor_text="Apply for the 2027 scholarship")
    # No funding/opportunity hint: still a nav/blog page.
    assert not main.is_program_url("https://x.org/news/local-weather-update")
    assert not main.is_program_url("https://x.org/blog/company-picnic-2026")
    assert not main.is_program_url("https://x.org/about")


def test_smart_truncation_keeps_deadline_and_fee_sections():
    intro = "Welcome to our programme. " * 40
    filler = "Lorem ipsum dolor sit amet consectetur adipiscing elit. " * 40
    deadline = "Deadline: 15 January 2027. Applications close at 23:59 UTC."
    fees = "Application fee: There is no application fee. Full tuition, airfare, accommodation and stipend are covered."
    page = "\n".join([intro, filler, deadline, filler, fees])
    out = content.prepare_page_text(page, max_chars=700)
    assert len(out) <= 700
    assert deadline in out or "Deadline: 15 January 2027" in out
    assert "no application fee" in out or "airfare" in out


def test_clean_page_text_strips_boilerplate_and_preserves_quotes():
    raw = "Home\nMenu\nDeadline: 1 March 2027\nSubscribe\nOpen to all African students.\nPrivacy policy"
    out = content.clean_page_text(raw)
    assert "Deadline: 1 March 2027" in out
    assert "Open to all African students." in out
    assert "Subscribe" not in out
    assert "Privacy policy" not in out


def test_batch_parser_requires_every_id_and_valid_shape():
    v = Vetter("", "", "gemini-3.5-flash-lite")
    ids = ["0", "1"]
    good = json.dumps([
        {"id": "0", "status": "REJECTED", "stage": "RULE_0", "kind": "NOT_OPEN", "reason": "closed"},
        {"id": "1", "status": "APPROVED", "opportunity": {"title": "X"}, "info_sessions": []},
    ])
    parsed = v._parse_batch(good, ids)
    assert parsed is not None and set(parsed) == {"0", "1"}
    assert parsed["0"]["status"] == "REJECTED"
    # Missing id -> invalid -> pipeline falls back to singles.
    assert v._parse_batch(json.dumps([{"id": "0", "status": "REJECTED"}]), ids) is None
    assert v._parse_batch("not json", ids) is None


def test_strict_title_dedup_does_not_collapse_distinct_job_listings():
    idx = pipeline.DedupIndex([])
    idx.add_row({"title": "Merchandiser (28 Hour) - Smollan (Cape Town)", "organizer": "JOBJACK",
                 "application_link": "https://example.org/job/28"})
    # Different hours/location under same staffing platform is a different job.
    assert idx.match("Merchandiser (40 Hour) - Smollan (Cape Town)", "", "JOBJACK", strict=True) is None
    # Exact same title/URL is still caught.
    assert idx.match("merchandiser 28 hour smollan cape town", "", "JOBJACK", strict=True) is not None


def test_validate_days_left_computed_from_deadline_date():
    opp, err = main.validate_opportunity({
        "title": "Test", "deadline_date": "2099-01-01", "days_left": 999,
    })
    assert err is None
    assert opp["days_left"] > 0 and opp["days_left"] != 999
    rolling, err = main.validate_opportunity({"title": "Rolling Test", "deadline_status": "rolling"})
    assert err is None and rolling["days_left"] is None
