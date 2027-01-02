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


def test_skepticism_signals_trigger_three_or_more_for_draft():
    import quality
    opp = {
        "title": "Global Innovation Grant 2027",
        "organizer": "Brand New Collective",
        "summary": "Pay a registration fee to unlock the application form.",
        "application_link": "https://bit.ly/abc123",
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
    }
    signals = quality.assess_skepticism(
        opp,
        "First edition of the grant. Pay a registration fee to unlock the application form. Website under construction.",
        links=[],
        source="source:official",
        listing_url="https://brandnew.example.org/grant",
        source_url="https://brandnew.example.org/grant",
    )
    assert signals["money_before_access"] is True
    assert signals["crafty_website"] is True
    assert signals["no_track_record"] is True
    assert quality.skepticism_score(signals) >= 3
    assert len(quality.skepticism_triggered(signals)) >= quality.SKEPTICISM_THRESHOLD


def test_skepticism_aggregator_coverage_is_not_no_external_coverage():
    import quality
    opp = {
        "title": "Legit Fellowship 2027",
        "organizer": "Well Known Foundation",
        "application_link": "https://foundation.org/apply",
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
    }
    signals = quality.assess_skepticism(
        opp,
        "Applications are open until 1 January 2099.",
        links=["https://facebook.com/aggregatorpage", "https://twitter.com/aggregatorpage"],
        source="wp:opportunitydesk",
        listing_url="https://opportunitydesk.org/2026/12/26/legit-fellowship/",
        source_url="https://foundation.org/apply",
        llm_signals={"no_social_media": False, "no_external_coverage": True},
    )
    # The aggregator post itself is external coverage; its footer socials are
    # not treated as the organizer's socials.
    assert signals["no_external_coverage"] is False
    assert signals["no_social_media"] is False


def test_final_publish_policy_publishes_non_skeptical_even_with_low_priority():
    opp = {
        "title": "Local Grant",
        "category": "Grant",
        "organizer": "Official Grant Foundation",
        "summary": "A local grant for community projects.",
        "application_link": "https://official.org/apply",
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
        "match": 40,
        "eligibility": {"countries": ["Global"], "educationLevels": ["Early Career"]},
        "evidence": {
            "eligibility_screen": {
                "decision": "suitable", "institutional_restrictions": [], "reason": "open",
            },
            "funding_assessment": {"decision": "acceptable", "level": "unclear", "reason": "grant"},
        },
    }
    signals = {
        "no_social_media": False,
        "money_before_access": False,
        "crafty_website": False,
        "no_external_coverage": False,
        "no_track_record": False,
    }
    assert main.should_publish_final(opp, signals) is True
    # Eligibility/funding exclusions and unclear eligibility never publish.
    excluded_elig = {
        **opp,
        "evidence": {
            **opp["evidence"],
            "eligibility_screen": {
                "decision": "excluded", "institutional_restrictions": ["Harvard University"],
                "reason": "institution restricted",
            },
        },
    }
    assert main.should_publish_final(excluded_elig, signals) is False
    unclear = {**opp, "eligibility": {}, "evidence": {}}
    assert main.should_publish_final(unclear, signals) is False
    skeptical = {**signals, "no_social_media": True, "no_track_record": True, "crafty_website": True}
    assert main.should_publish_final(opp, skeptical) is False
    assert main.should_publish_final({**opp, "deadline_date": "2020-01-01"}, signals) is False
    assert main.should_publish_final({**opp, "application_link": "https://opportunitydesk.org/post"}, signals) is False


def test_validate_days_left_computed_from_deadline_date():
    opp, err = main.validate_opportunity({
        "title": "Test", "deadline_date": "2099-01-01", "days_left": 999,
    })
    assert err is None
    assert opp["days_left"] > 0 and opp["days_left"] != 999
    rolling, err = main.validate_opportunity({"title": "Rolling Test", "deadline_status": "rolling"})
    assert err is None and rolling["days_left"] is None


def test_inspect_app_link_fails_closed_on_error(monkeypatch):
    import asyncio

    def _boom(_url, _ua):
        raise TimeoutError("timed out")

    monkeypatch.setattr(pipeline.webfetch, "inspect_url", _boom)
    monkeypatch.setattr(asyncio, "sleep", lambda _s: _noop_coro())

    async def _noop_coro():
        return None

    res = asyncio.run(pipeline._inspect_app_link("https://example.org/broken"))
    assert res["ok"] is False
    assert "timeout" in res["error"].lower()


def test_vetter_soonest_cooldown_seconds():
    import time
    from ai_vetter import Vetter

    v = Vetter("", "", "gemini-3.5-flash-lite", "")
    assert v.soonest_cooldown_seconds() is None
    v.gemini = object()
    v.model_chain = ["m1", "m2"]
    now = time.monotonic()
    v._model_cooldowns = {"m1": now + 45.0, "m2": now + 120.0}
    wait = v.soonest_cooldown_seconds()
    assert wait is not None and 35.0 <= wait <= 46.0


def test_platforms_cursors_not_truncated_and_403_source_disabled():
    import json
    import os

    path = os.path.join(os.path.dirname(__file__), "..", "scraper", "platforms.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    by_id = {s["id"]: s for s in data["sources"]}
    for sid in ("wp:opportunitydesk", "wp:opportunitiesforafricans"):
        s = by_id[sid]
        expected = s["params"]["per_page"] * s["params"]["max_pages"]
        assert s["max_items"] >= expected, f"{sid} max_items {s['max_items']} < {expected}"
    yoma = by_id["yoma"]
    assert yoma["max_items"] >= yoma["params"]["page_size"] * yoma["params"]["max_pages"]
    assert by_id["wp:opportunitiesforyouth"]["enabled"] is False
    assert by_id["wp:scholarshipregion"]["enabled"] is False
    for sid in (
        "wp:brightscholarship",
        "wp:fullyscholarships",
        "wp:scholarshipscorner",
        "wp:youthopportunitieshub",
        "rss:opportunitiesforyouth",
        "api:devpost",
    ):
        assert sid in by_id and by_id[sid]["enabled"] is True, f"expected {sid} enabled"


def test_triage_batch_drops_obvious_junk_and_fails_open(monkeypatch):
    import json
    from ai_vetter import Vetter

    v = Vetter("", "", "gemini-3.5-flash-lite", "")
    v.gemini = object()
    v.model_chain = ["m1"]

    class _FakeResp:
        def __init__(self, text):
            self.text = text

    def _fake_gen(prompt, system=None, json_mode=False):
        assert json_mode is True
        return _FakeResp(json.dumps([
            {"id": "0", "keep": False, "stage": "RULE_0", "kind": "DIRECTORY_HUB", "reason": "listicle"},
            {"id": "1", "keep": True, "stage": "", "kind": "", "reason": ""},
        ]))

    monkeypatch.setattr(v, "gemini_generate", _fake_gen)
    items = [
        {"id": "0", "url": "https://example.org/top-10", "text": "Top 10 scholarships"},
        {"id": "1", "url": "https://example.org/real", "text": "Real fellowship open now"},
    ]
    res = v.triage_batch(items)
    assert res["0"]["keep"] is False
    assert res["0"]["kind"] == "DIRECTORY_HUB"
    assert res["1"]["keep"] is True

    # Fail open if AI raises.
    def _boom(*_a, **_kw):
        raise RuntimeError("transient 503")

    monkeypatch.setattr(v, "gemini_generate", _boom)
    res2 = v.triage_batch(items)
    assert res2["0"]["keep"] is True
    assert res2["1"]["keep"] is True


def test_scholarshipscorner_is_blocked_as_aggregator():
    import url_utils

    assert url_utils.is_aggregator("https://scholarshipscorner.website/some-fellowship")
    assert main.is_aggregator("https://scholarshipscorner.website/some-fellowship")


def test_google_alerts_rss_skips_robots_and_unwraps_redirects():
    import asyncio
    from adapters import rss
    from adapters.base import AdapterContext, SourceSpec

    assert rss._is_google_alerts_feed("https://www.google.com/alerts/feeds/12345/67890") is True
    assert rss._is_google_alerts_feed("https://example.org/alerts/feeds/123") is False
    assert rss._is_google_alerts_feed("https://www.google.com/search?q=test") is False

    wrapped = (
        "https://www.google.com/url?rct=j&sa=t&url="
        "https%3A%2F%2Fmit.edu%2Ffellowship-2027&ct=ga&cd=1&usg=abc"
    )
    assert rss._unwrap_google_redirect(wrapped) == "https://mit.edu/fellowship-2027"
    assert rss._unwrap_google_redirect("https://mit.edu/apply") == "https://mit.edu/apply"

    seen: list[tuple[str, bool | None]] = []
    atom_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>tag:google.com,2027:alert:1</id>
        <title>MIT Fellowship 2027</title>
        <link href="{wrapped.replace('&', '&amp;')}" rel="alternate"/>
        <content type="html">Applications open for 2027.</content>
      </entry>
    </feed>""".encode("utf-8")

    class _FakeFetcher:
        async def fetch(self, url, **_kw):
            seen.append((url, _kw.get("check_robots")))
            return {"status": 200, "content": atom_xml, "error": None}

    class _FakeState:
        def conditional_headers(self, _url):
            return {}

        def get(self, _url):
            return {}

    ctx = AdapterContext(fetcher=_FakeFetcher(), state=_FakeState(), log=lambda *_: None)
    spec_alert = SourceSpec(
        id="rss:google.com",
        adapter="rss",
        url="https://www.google.com/alerts/feeds/12345/67890",
    )
    res_alert = asyncio.run(rss.RssAdapter().discover(spec_alert, ctx))
    assert seen[-1][1] is False
    assert len(res_alert.candidates) == 1
    assert res_alert.candidates[0].url == "https://mit.edu/fellowship-2027"

    spec_normal = SourceSpec(id="rss:example.org", adapter="rss", url="https://example.org/feed/")
    asyncio.run(rss.RssAdapter().discover(spec_normal, ctx))
    assert seen[-1][1] is None


def test_drop_failed_drafts_enabled_in_workflows():
    import os

    root = os.path.join(os.path.dirname(__file__), "..")
    for wf in ("vet.yml", "audit.yml"):
        with open(os.path.join(root, ".github", "workflows", wf), "r", encoding="utf-8") as f:
            text = f.read()
        assert 'DROP_FAILED_DRAFTS: "1"' in text, f"{wf} missing DROP_FAILED_DRAFTS: \"1\""
    assert hasattr(pipeline, "DROP_FAILED_DRAFTS")
