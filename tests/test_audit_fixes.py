"""Regression tests for the 2026-12-31 catalogue audit fixes."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from PIL import Image

import enrichment
import main
import media
import quality
import url_utils

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import cleanup_catalogue as cleanup  # noqa: E402


def _png(width=1400, height=800, color=(40, 100, 180)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def _fetched(data, mime="image/png", url="", kind="raster"):
    return {"data": data, "mime": mime, "kind": kind, "final_url": url, "bytes": len(data)}


# ------------------------------------------------------------ aggregator/media
def test_aggregator_and_blocked_media_hosts():
    assert url_utils.is_aggregator(
        "https://worldopportunitieshub.com/opportunities/competition/human-rights-essay-award-2027"
    )
    assert url_utils.is_aggregator(
        "https://studentcompetitions.com/competitions/youthx-global-campus-innovation-challenge-2027"
    )
    assert url_utils.is_blocked_media_url(
        "https://bddlm2jpz13qdpen.public.blob.vercel-storage.com/uploads/hult-prize-2027.webp"
    )
    assert url_utils.is_blocked_media_url("https://worldopportunitieshub.com/flyer.png")
    assert url_utils.is_blocked_media_url("https://www.google.com/s2/favicons?domain=example.org")
    assert not url_utils.is_blocked_media_url("https://www.wcl.american.edu/hero.jpg")
    assert enrichment.sanitize_image_url("https://worldopportunitieshub.com/flyer.png") == ""
    assert enrichment.sanitize_image_url(
        "https://bddlm2jpz13qdpen.public.blob.vercel-storage.com/uploads/hult-prize-2027.webp"
    ) == ""


def test_apply_detail_enrichment_discards_aggregator_assets():
    opp = {
        "title": "Human Rights Essay Award 2027",
        "application_link": "https://www.wcl.american.edu/hraward/",
        "source_url": "https://worldopportunitieshub.com/opportunities/competition/hraa-2027",
    }
    out = enrichment.apply_detail_enrichment(
        opp,
        source_assets={
            "image": "https://bddlm2jpz13qdpen.public.blob.vercel-storage.com/uploads/hult-prize.webp",
            "logo": "https://worldopportunitieshub.com/logo.png",
        },
        official_assets={"image": "", "logo": ""},
    )
    assert out["image_url"] == ""
    assert out["organizer_logo_url"] == ""


def test_media_rejects_generic_og_and_aggregator_flyers_and_leaves_image_null(tmp_path):
    seen = []

    def fake_fetch(url, **kwargs):
        seen.append(url)
        return _fetched(_png(), url=url)

    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)),
        dry_run=False,
        image_fetcher=fake_fetch,
        page_fetcher=lambda url, **kwargs: {
            "url": url,
            "html": (
                b'<html><head><meta property="og:image" content="https://example.org/generic-og.jpg">'
                b'<meta property="og:site_name" content="Example University"></head>'
                b"<body><aside class='related-posts'><img src='https://example.org/related.jpg'></aside></body></html>"
            ),
        },
    )
    res = resolver.resolve(
        {
            "id": "x1",
            "title": "Example Fellowship",
            "organizer": "Example University",
            "category": "Fellowship",
            "application_link": "https://example.org/fellowship",
        }
    )
    assert res.fields["image_url"] == ""
    assert res.fields["image_status"] == "missing"
    assert res.report["tier"] == "placeholder"
    assert res.fields["organizer_logo_url"] == ""
    assert not any("generic-og" in u or "related" in u for u in seen)


def test_media_accepts_verified_official_content_image(tmp_path):
    hero = _png(1400, 800)
    html = (
        b"<html><head><link rel='apple-touch-icon' sizes='256x256' href='https://example.org/touch.png'></head>"
        b"<body><main><img src='https://example.org/students.jpg' width='1400' height='800' alt='Students'></main></body></html>"
    )
    image_data = {
        "https://example.org/students.jpg": _fetched(hero, url="https://example.org/students.jpg"),
        "https://example.org/touch.png": _fetched(_png(256, 256), url="https://example.org/touch.png"),
    }
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "media")),
        dry_run=False,
        image_fetcher=lambda url, **kwargs: image_data.get(url),
        page_fetcher=lambda url, **kwargs: {"url": url, "html": html},
        content_classifier=lambda img, **kw: {"accepted": True, "kind": "people", "reason": "ok"},
    )
    res = resolver.resolve(
        {
            "id": "x2",
            "title": "Example Fellowship",
            "organizer": "Example University",
            "category": "Fellowship",
            "application_link": "https://example.org/fellowship",
        }
    )
    assert res.fields["image_status"] == "ready"
    assert res.fields["image_original_url"] == "https://example.org/students.jpg"
    assert res.report["tier"] == "opportunity_hero"


# --------------------------------------------------------------- provider/desc
def test_provider_placeholder_removed_and_extracted_from_official_page():
    assert enrichment.sanitize_provider_name("Official Provider") == ""
    assert enrichment.sanitize_provider_name("Official Organizer") == ""
    assert enrichment.sanitize_provider_name("Unknown") == ""
    assert enrichment.sanitize_provider_name("World Opportunities Hub") == ""
    assert enrichment.extract_provider_name(
        site_name="American University Washington College of Law",
        page_title="Human Rights Essay Award 2027 | American University",
        page_text="",
    ) == "American University Washington College of Law"
    opp, err = main.validate_opportunity({
        "title": "Test Award 2027",
        "organizer": "Official Provider",
        "summary": "A complete summary sentence about the award.",
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
    })
    assert err is None and opp["organizer"] == ""


def test_missing_provider_and_truncated_description_hold_draft():
    base = {
        "title": "Example Award 2027",
        "organizer": "Official Provider",
        "application_link": "https://example.org/award",
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
        "summary": "This summary is cut off mid-sentence and ends with and...",
        "evidence": {"open_status": {"quote": "", "verified": False}},
    }
    flags = quality.assess_publication_flags(base, "Applications open.")
    assert flags["status"] == "draft"
    assert "missing_provider" in flags["hard_flags"]
    assert "truncated_description" in flags["policy_flags"]
    assert main.should_publish_final(base, flags=flags) is False


def test_missing_deadline_holds_draft_but_verified_rolling_is_valid():
    opp = {
        "title": "Rolling Fellowship",
        "organizer": "Example Foundation",
        "application_link": "https://example.org/apply",
        "deadline_status": "rolling",
        "deadline_date": None,
        "summary": "A complete description for the rolling fellowship.",
        "evidence": {"open_status": {"quote": "Applications are accepted on a rolling basis.", "verified": True}},
    }
    flags = quality.assess_publication_flags(opp, "Applications are accepted on a rolling basis.")
    assert "missing_deadline" not in flags["policy_flags"]
    missing = {**opp, "deadline_status": "fixed", "deadline_date": None}
    flags2 = quality.assess_publication_flags(missing, "Applications are open.")
    assert "missing_deadline" in flags2["policy_flags"]


def test_summary_not_cut_at_300_chars_and_truncated_flag():
    summary = (
        "The Universitas Nusa Putra scholarship supports outstanding international students "
        "with full tuition and living costs across several selection stages, including "
        "document screening, computer-based testing, and an interview round with the faculty panel. "
        "Applicants should carefully review the official eligibility requirements and submit all "
        "supporting documents before the published deadline in the current application cycle."
    )
    assert len(summary) > 300
    opp, err = main.validate_opportunity({
        "title": "Nusa Putra Scholarship",
        "organizer": "Universitas Nusa Putra",
        "summary": summary,
        "deadline_status": "fixed",
        "deadline_date": "2099-01-01",
    })
    assert err is None
    assert len(opp["summary"]) > 300
    assert opp["summary"].endswith(".")
    assert "and" not in opp["summary"].split()[-1]

    _, _ = main.validate_opportunity({"title": "X"})
    trunc, err = main.validate_opportunity({
        "title": "Truncated",
        "summary": "This description stops at document screening, computer-based testing, and...",
    })
    assert err is None
    assert trunc["evidence"].get("description_truncated") is True
    assert enrichment.is_incomplete_description("... computer-based testing, and") is True
    assert enrichment.sanitize_summary("First complete sentence. Second sentence ends with and...") == "First complete sentence."


# ------------------------------------------------------------------- dedupe
def test_dedup_ignores_provider_mislabel_and_year_punctuation():
    row = {
        "title": "YouthX Global Campus Innovation Challenge 2027",
        "organizer": "YouthX",
        "application_link": "https://studentcompetitions.com/competitions/youthx-global-campus-innovation-challenge-2027",
    }
    assert main._is_duplicate(
        row,
        "YouthX Global Campus Innovation Competition",
        "https://unicornnext.com/youthx/",
        "Unicorn Next",
    )
    # Different institutions/programmes must stay separate.
    assert not main._is_duplicate(
        {"title": "Mastercard Foundation Scholars Program at UGHE", "organizer": "UGHE",
         "application_link": "https://ughe.org/mcf"},
        "Mastercard Foundation Scholars Program at Ashesi University",
        "https://ashesi.edu.gh/mcf",
        "Ashesi University",
    )
    assert not main._is_duplicate(
        {"title": "FASPE 2027", "organizer": "", "application_link": "https://faspe-ethics.org/how-to-apply/"},
        "FASPE Journalism Fellowship 2027",
        "https://faspe-ethics.org/fellowships/",
        "",
    )
    # Canonical URL: utm, www/protocol, trailing slash all collapse.
    assert url_utils.canonicalize_url("http://www.example.org/apply/?utm_source=x&b=2&a=1") == \
        url_utils.canonicalize_url("https://example.org/apply?a=1&b=2")


def test_cleanup_media_clears_aggregator_flyer_but_keeps_official_image():
    row = {
        "id": "hre",
        "title": "Human Rights Essay Award 2027",
        "application_link": "https://worldopportunitieshub.com/opportunities/competition/hraa",
        "source_url": "https://worldopportunitieshub.com/opportunities/competition",
        "image_url": "https://pvdinipmblqwlihnhlnz.supabase.co/storage/v1/object/public/opportunity-media/x.webp",
        "image_original_url": "https://bddlm2jpz13qdpen.public.blob.vercel-storage.com/uploads/hult-prize-2027.webp",
        "image_source": "content_img",
        "organizer_logo_url": "https://pvdinipmblqwlihnhlnz.supabase.co/storage/v1/object/public/opportunity-media/logo.png",
        "logo_source": "icon",
        "evidence": {},
    }
    patch = cleanup.media_cleanup_decision(row)
    assert patch is not None
    assert row["image_url"] == ""
    assert row["organizer_logo_url"] == ""

    official = {
        "id": "official",
        "title": "Official Programme",
        "application_link": "https://www.american.edu/program",
        "source_url": "https://www.american.edu/program",
        "image_url": "https://pvdinipmblqwlihnhlnz.supabase.co/storage/v1/object/public/opportunity-media/y.webp",
        "image_original_url": "https://www.american.edu/hero.jpg",
        "image_source": "content_img",
        "organizer_logo_url": "https://pvdinipmblqwlihnhlnz.supabase.co/storage/v1/object/public/opportunity-media/logo.png",
        "logo_source": "icon",
        "logo_original_url": "https://www.american.edu/icon.png",
        "evidence": {},
    }
    assert cleanup.media_cleanup_decision(official) is None
    assert official["image_url"]


def test_opendoors_is_blocked_as_aggregator():
    assert url_utils.is_aggregator("https://opendoors.to/some-scholarship")
    assert url_utils.is_aggregator("https://www.opendoors.to/fellowships")
    assert main.is_aggregator("https://opendoors.to/some-scholarship")


def test_titles_duplicate_handles_degree_synonyms_and_distinct_institutions():
    assert main._titles_duplicate(
        "Gates Cambridge Postgraduate Scholarship 2027",
        "Gates Cambridge Masters Scholarship",
    )
    assert main._titles_duplicate(
        "African Leadership Fellowship",
        "African Leaders Fellowship 2027",
    ) or main._titles_duplicate(
        "Global Climate Innovators Fellowship",
        "Global Climate Innovator Fellowship",
    )
    # Distinct institutions stay separate.
    assert not main._titles_duplicate(
        "Mastercard Foundation Scholars Program at UGHE",
        "Mastercard Foundation Scholars Program at Ashesi",
    )


def test_load_existing_and_history_paginate_past_1000_rows():
    class _FakeResp:
        def __init__(self, data):
            self.data = data

    class _FakeQuery:
        def __init__(self, rows):
            self._rows = rows
            self._start = 0
            self._end = len(rows) - 1

        def select(self, *_a, **_kw):
            return self

        def gte(self, *_a, **_kw):
            return self

        def order(self, *_a, **_kw):
            return self

        def limit(self, n):
            self._end = min(self._end, self._start + n - 1)
            return self

        def range(self, start, end):
            self._start = start
            self._end = end
            return self

        def execute(self):
            return _FakeResp(self._rows[self._start : self._end + 1])

    class _FakeSupabase:
        def __init__(self, tables):
            self._tables = tables

        def table(self, name):
            return _FakeQuery(self._tables[name])

    opp_rows = [
        {"id": str(i), "title": f"Opp {i}", "application_link": f"https://example.org/{i}"}
        for i in range(1350)
    ]
    cand_rows = [
        {
            "canonical_url": f"https://example.org/c/{i}",
            "url": f"https://example.org/c/{i}",
            "source": "search",
            "status": "rejected",
            "title": f"Cand {i}",
            "attempts": 1,
            "meta": {},
        }
        for i in range(1250)
    ]
    fake = _FakeSupabase({"opportunities": opp_rows, "scrape_candidates": cand_rows})
    loaded = main.load_existing(fake)
    assert len(loaded) == 1350

    import queue_store

    store = queue_store.CandidateStore(fake)
    store.available = True
    hist = store.load_history(days=200, limit=5000)
    assert len(hist) == 1250


def test_browser_worker_runs_outside_asyncio_loop_thread():
    import asyncio
    import threading
    import browser

    seen = {}

    async def _call():
        caller_thread = threading.current_thread().ident
        worker_thread = browser._run_on_worker(lambda: threading.current_thread().ident, timeout=5.0)
        seen["caller"] = caller_thread
        seen["worker"] = worker_thread

    asyncio.run(_call())
    assert seen["worker"] is not None
    assert seen["worker"] != seen["caller"]
