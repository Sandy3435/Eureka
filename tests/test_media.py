"""Offline tests for the official opportunity imagery pipeline (scraper/media.py)."""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import enrichment
import main as core
import media


# ------------------------------------------------------------------ fixtures
def make_image(width: int, height: int, *, mode: str = "RGB", color=(40, 100, 200),
               fmt: str = "PNG", detail_box=None, alpha: int | None = None) -> bytes:
    img = Image.new("RGBA" if mode == "RGBA" or alpha is not None else "RGB", (width, height), color)
    if detail_box:
        x0, y0, x1, y1 = detail_box
        draw = ImageDraw.Draw(img)
        for y in range(y0, y1, 12):
            for x in range(x0, x1, 12):
                fill = (255, 255, 255) if ((x // 12) + (y // 12)) % 2 == 0 else (10, 10, 10)
                draw.rectangle([x, y, x + 10, y + 10], fill=fill)
    if alpha is not None:
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        px = img.load()
        for y in range(height):
            for x in range(width):
                if abs(x - width // 2) > width // 3 or abs(y - height // 2) > height // 3:
                    px[x, y] = (0, 0, 0, 0)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def fetched(data: bytes, mime: str, kind: str = "raster", url: str = ""):
    return {"data": data, "mime": mime, "kind": kind, "final_url": url, "bytes": len(data)}


class FakeImageFetcher:
    def __init__(self, mapping: dict[str, dict | None]):
        self.mapping = mapping
        self.calls: list[str] = []

    def __call__(self, url, *, timeout=None, max_bytes=None, referer="", ua=None):
        self.calls.append(url)
        item = self.mapping.get(url)
        if not item:
            return item
        out = dict(item)
        if not out.get("final_url"):
            out["final_url"] = url
        return out


class FakePageFetcher:
    def __init__(self, mapping: dict[str, dict | None]):
        self.mapping = mapping
        self.calls: list[str] = []

    def __call__(self, url, *, timeout=None, max_bytes=None, ua=None):
        self.calls.append(url)
        return self.mapping.get(url)


def page(html: str, url: str = "https://example.org/page") -> dict:
    return {"html": html.encode("utf-8"), "url": url}


def row(**overrides) -> dict:
    base = {
        "id": "row-1",
        "title": "Example Global Fellowship",
        "organizer": "Example Foundation",
        "category": "Fellowship",
        "application_link": "https://example.org/fellowship/apply",
        "source_url": "",
    }
    base.update(overrides)
    return base


# ------------------------------------------------------------- extraction
def test_extract_candidates_resolves_relative_urls_and_ranks_sources():
    html = """
    <html><head>
      <meta property="og:image" content="/images/og-hero.jpg">
      <meta property="og:image:alt" content="Fellows on campus">
      <meta name="twitter:image" content="//cdn.example.org/tw.jpg">
      <meta itemprop="image" content="images/meta.jpg">
      <link rel="image_src" href="/images/image-src.jpg">
      <link rel="icon" type="image/svg+xml" href="icons/logo.svg">
      <link rel="apple-touch-icon" sizes="180x180" href="/icons/touch-180.png">
      <link rel="apple-touch-icon" sizes="512x512" href="/icons/touch-512.png">
      <link rel="manifest" href="/site.webmanifest">
      <script type="application/ld+json">
        {"@context":"https://schema.org","@graph":[
          {"@type":"Organization","logo":{"@type":"ImageObject","url":"/images/org-logo.png"}},
          {"@type":"Event","image":["/images/ld-1.jpg",{"url":"/images/ld-2.jpg"}]}
        ]}
      </script>
    </head><body>
      <header><img src="/images/site-logo.png" alt="Example logo" class="site-logo" width="200" height="60"></header>
      <picture>
        <source srcset="/images/pic-480.jpg 480w, /images/pic-1600.jpg 1600w, /images/pic-800.jpg 800w">
        <img src="/images/pic-1600.jpg" alt="Hero picture">
      </picture>
      <main><img src="/images/content.jpg" alt="Students" width="1200" height="630"></main>
    </body></html>
    """
    extracted = media.extract_candidates(html, "https://example.org/program/apply/")
    hero_urls = [c.url for c in extracted.heroes]
    assert "https://example.org/images/og-hero.jpg" in hero_urls
    assert "https://cdn.example.org/tw.jpg" in hero_urls
    assert "https://example.org/program/apply/images/meta.jpg" in hero_urls
    assert "https://example.org/images/image-src.jpg" in hero_urls
    assert "https://example.org/images/ld-1.jpg" in hero_urls
    assert "https://example.org/images/ld-2.jpg" in hero_urls
    assert "https://example.org/images/pic-1600.jpg" in hero_urls
    assert "https://example.org/images/content.jpg" in hero_urls
    # OG candidate carries its alt + highest priority.
    og = next(c for c in extracted.heroes if c.url.endswith("/og-hero.jpg"))
    assert og.source == "og_image" and og.alt == "Fellows on campus" and og.priority == 10
    assert extracted.heroes[0].url.endswith("/og-hero.jpg")
    # Logos: strict browser-tab/site icons only (apple-touch / icon / manifest).
    # Header <img> logos and JSON-LD "logo" are ignored.
    logo_urls = [c.url for c in extracted.logos]
    assert "https://example.org/program/apply/icons/logo.svg" in logo_urls
    assert "https://example.org/icons/touch-512.png" in logo_urls
    assert "https://example.org/icons/touch-180.png" in logo_urls
    assert "https://example.org/images/site-logo.png" not in logo_urls
    assert "https://example.org/images/org-logo.png" not in logo_urls
    assert "https://example.org/program/apply/images/org-logo.png" not in logo_urls
    assert extracted.manifest_url == "https://example.org/site.webmanifest"
    svg_icon = next(c for c in extracted.logos if c.url.endswith("logo.svg"))
    assert svg_icon.source == "icon" and svg_icon.declared_size == 1024
    touch512 = next(c for c in extracted.logos if c.url.endswith("touch-512.png"))
    assert touch512.source == "apple_touch_icon" and touch512.declared_size == 512
    # srcset picks the largest candidate (1600w), not the first or last.
    assert "https://example.org/images/pic-1600.jpg" in hero_urls


def test_parse_srcset_handles_width_and_density_descriptors():
    ranked = media.parse_srcset(
        "/a-480.jpg 480w, /a-1200.jpg 1200w, /a-800.jpg 800w", "https://example.org/p/"
    )
    assert ranked[0] == ("https://example.org/a-1200.jpg", 1200.0)
    assert [r[0].rsplit("/", 1)[-1] for r in ranked] == ["a-1200.jpg", "a-800.jpg", "a-480.jpg"]
    density = media.parse_srcset("/x.png 1x, /x@3x.png 3x, /x@2x.png 2x", "https://example.org/")
    assert density[0][0] == "https://example.org/x@3x.png"


def test_extract_manifest_icons_chooses_sizes_and_svg():
    manifest = json.dumps({
        "icons": [
            {"src": "/icons/48.png", "sizes": "48x48", "type": "image/png"},
            {"src": "/icons/512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "/icons/vector.svg", "sizes": "any", "type": "image/svg+xml"},
        ]
    })
    icons = media.extract_manifest_icons(manifest, "https://example.org/manifest.webmanifest")
    assert icons[0].url == "https://example.org/icons/vector.svg"
    assert icons[0].source == "manifest_icon" and icons[0].declared_size == 1024
    big = next(c for c in icons if c.url.endswith("512.png"))
    assert big.source == "manifest_icon" and big.declared_size == 512
    assert media.extract_manifest_icons("not json", "https://example.org/m.json") == []


# ------------------------------------------------------------- validation
@pytest.mark.parametrize(
    "w,h,ok",
    [
        (600, 315, True),   # floor accepted
        (599, 315, False),  # under width floor
        (600, 314, False),  # under height floor
        (1200, 630, True),  # ideal
        (1600, 900, True),  # 16:9
        (2000, 400, False), # extreme wide ratio 5.0
        (400, 360, False),  # ratio 1.11 but too small
        (1000, 950, False), # ratio ~1.05 out of range
        (660, 600, True),   # ratio 1.10 boundary-ish
        (780, 300, False),  # ratio 2.6 boundary in range? height < 315 -> reject
        (1300, 500, True),  # ratio 2.6 accepted
        (1400, 500, False), # ratio 2.8 rejected
    ],
)
def test_hero_dimension_thresholds(w, h, ok):
    problem = media.hero_dimension_problem(w, h)
    assert (problem == "") is ok, (w, h, problem)


def test_tiny_tracking_pixels_and_junk_names_are_rejected_by_resolver(tmp_path):
    tiny = make_image(1, 1, fmt="GIF")
    logo_ish = make_image(1200, 630)
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/pixel.gif">
      <meta property="og:image" content="https://example.org/tracker.png">
      <meta property="og:image" content="https://example.org/images/site-logo-default.png">
      <meta property="og:image" content="https://example.org/images/banner.jpg">
      <link rel="apple-touch-icon" sizes="256x256" href="https://example.org/icons/touch.png">
    </head></html>
    """
    images = {
        "https://example.org/pixel.gif": fetched(tiny, "image/gif"),
        "https://example.org/tracker.png": fetched(make_image(2, 2, fmt="PNG"), "image/png"),
        "https://example.org/images/site-logo-default.png": fetched(logo_ish, "image/png"),
        "https://example.org/images/banner.jpg": fetched(make_image(400, 300), "image/jpeg"),
        "https://example.org/icons/touch.png": fetched(make_image(256, 256, mode="RGBA", color=(20, 20, 20, 255)), "image/png"),
    }
    fetcher = FakeImageFetcher(images)
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=fetcher,
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    reasons = {r["reason"] for r in res.report["rejected"]}
    assert "tracking_pixel" in reasons or "logo_or_icon_name" in reasons or "too_small" in reasons
    # No valid official photo -> clean logo_card with the verified site icon
    # centered on the Eureka canvas (never stock/web-search imagery).
    assert res.fields["image_source"] == "logo_card"
    assert res.report["tier"] == "logo_card"
    assert res.fields["image_status"] == "fallback"
    assert res.fields["logo_source"] == "apple_touch_icon"
    assert (tmp_path / "cards").exists()


def test_too_small_and_extreme_aspect_heroes_route_to_fallback():
    small = fetched(make_image(500, 300), "image/jpeg")
    wide = fetched(make_image(2000, 400), "image/jpeg")
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/small.jpg">
      <meta property="og:image" content="https://example.org/wide.jpg">
    </head></html>
    """
    resolver = media.MediaResolver(
        image_fetcher=FakeImageFetcher({
            "https://example.org/small.jpg": small,
            "https://example.org/wide.jpg": wide,
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
        dry_run=False,
    )
    res = resolver.resolve(row())
    assert res.fields["image_source"] == "logo_card"
    assert res.report["tier"] == "logo_card"
    reasons = {r["reason"] for r in res.report["rejected"]}
    assert "too_small" in reasons and "aspect_ratio_out_of_range" in reasons
    # Zero-network fallback still yields a safe inline SVG logo card (no storage),
    # embedding the 2-letter monogram badge.
    assert res.fields["image_url"].startswith("data:image/svg+xml;base64,")
    svg = base64.b64decode(res.fields["image_url"].split(",", 1)[1]).decode("utf-8")
    assert "<svg" in svg and "<image" in svg
    assert res.fields["logo_source"] == "monogram"
    badge = base64.b64decode(res.fields["organizer_logo_url"].split(",", 1)[1]).decode("utf-8")
    assert ">EF<" in badge  # organiser initials


def test_multiple_og_images_pick_largest_genuine_candidate_and_never_upscale(tmp_path):
    medium = make_image(800, 450, color=(10, 80, 160))
    large = make_image(1600, 900, color=(20, 120, 200))
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/medium.jpg">
      <meta property="og:image" content="https://example.org/large.jpg">
    </head></html>
    """
    fetcher = FakeImageFetcher({
        "https://example.org/medium.jpg": fetched(medium, "image/jpeg"),
        "https://example.org/large.jpg": fetched(large, "image/jpeg"),
    })
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=fetcher,
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    assert res.fields["image_source"] == "og_image"
    assert res.report["original_width"] == 1600 and res.report["original_height"] == 900
    assert res.fields["image_width"] == 1200 and res.fields["image_height"] == 675
    assert sorted(res.fields["image_variants"]) == ["1200", "480", "800"]
    for url in res.fields["image_variants"].values():
        assert url.startswith("/opportunity-media/opportunities/")
        rel = url.removeprefix("/opportunity-media/")
        assert (tmp_path / rel).exists()
    # Never upscale a 640x360 source: the largest output stays 640 wide.
    small = fetched(make_image(640, 360), "image/jpeg")
    html2 = '<html><head><meta property="og:image" content="https://example.org/s.jpg"></head></html>'
    resolver2 = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "s")), dry_run=False,
        image_fetcher=FakeImageFetcher({"https://example.org/s.jpg": small}),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html2)}),
    )
    res2 = resolver2.resolve(row())
    assert res2.fields["image_width"] == 640
    assert sorted(res2.fields["image_variants"]) == ["480", "640"]
    assert "800" not in res2.fields["image_variants"]


def test_broken_404_and_hotlink_403_images_fall_back_cleanly(tmp_path):
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/403.jpg">
      <meta property="og:image" content="https://example.org/404.jpg">
      <meta name="twitter:image" content="https://example.org/ok.jpg">
    </head></html>
    """
    ok = make_image(1400, 800, color=(30, 90, 150))
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/403.jpg": None,   # hotlink blocked / HTTP 403
            "https://example.org/404.jpg": None,   # HTTP 404
            "https://example.org/ok.jpg": fetched(ok, "image/jpeg"),
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    assert res.fields["image_source"] == "og_image"
    assert res.report["tier"] == "opportunity_og"
    assert res.fields["image_original_url"].endswith("/ok.jpg")
    failed = [r for r in res.report["rejected"] if r["reason"] == "fetch_or_mime_failed"]
    assert len(failed) == 2


def test_js_only_or_unreachable_page_still_produces_generated_card(tmp_path):
    # Page fetch fails (JS-only / blocked) and favicon services return nothing.
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({}),
        page_fetcher=FakePageFetcher({}),
    )
    res = resolver.resolve(row())
    rel = res.fields["image_url"].removeprefix("/opportunity-media/")
    assert (tmp_path / rel).exists()
    svg = (tmp_path / rel).read_text(encoding="utf-8")
    assert "<svg" in svg and "<image" in svg
    assert res.fields["image_source"] == "logo_card"
    assert res.fields["image_status"] == "fallback"
    assert res.fields["image_width"] == 1200 and res.fields["image_height"] == 675
    assert res.fields["image_format"] == "svg"
    assert res.fields["logo_source"] == "monogram"
    assert res.report["manual_review"] is True
    assert "manual_review:no_verified_photo" in res.report["notes"]
    # Missing page also leaves a note for debugging.
    assert any(n.startswith("page_unreachable") for n in res.report["notes"])


def test_js_rendered_page_assets_can_seed_the_hero(tmp_path):
    # The scraper's Playwright fallback supplies page_assets when HTML fetch fails.
    hero = make_image(1500, 840)
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({"https://example.org/og.jpg": fetched(hero, "image/jpeg")}),
        page_fetcher=FakePageFetcher({}),
    )
    res = resolver.resolve(
        row(),
        page_assets={"image": "https://example.org/og.jpg", "image_alt": "Rendered hero", "logo": ""},
    )
    assert res.fields["image_source"] == "og_image"
    assert res.fields["image_alt"] == "Rendered hero"
    assert res.report["tier"] == "opportunity_og"


def test_generic_site_default_image_is_rejected_and_reused_as_logo_card(tmp_path):
    shared = make_image(1400, 735, color=(60, 60, 160))
    html_page1 = """
    <html><head><meta property="og:image" content="https://example.org/campus-share.jpg"></head></html>
    """
    html_page2 = """
    <html><head><meta property="og:image" content="https://example.org/campus-share.jpg">
      <link rel="apple-touch-icon" sizes="256x256" href="https://example.org/touch.png"></head></html>
    """
    fetcher = FakeImageFetcher({
        "https://example.org/campus-share.jpg": fetched(shared, "image/jpeg"),
        "https://example.org/touch.png": fetched(make_image(256, 256, mode="RGBA", color=(25, 25, 25, 255)), "image/png"),
    })
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=fetcher,
        page_fetcher=FakePageFetcher({
            "https://example.org/programme-one": page(html_page1, "https://example.org/programme-one"),
            "https://example.org/programme-two": page(html_page2, "https://example.org/programme-two"),
        }),
    )
    first = resolver.resolve(row(id="r1", application_link="https://example.org/programme-one"))
    assert first.fields["image_source"] == "og_image"

    # Second unrelated page on the same host serving the identical default OG
    # image must not reuse it as a hero -> deterministic monogram fallback, while
    # the organiser's own logo is still resolved and stored for its chip.
    second = resolver.resolve(row(id="r2", title="Another Programme", application_link="https://example.org/programme-two"))
    assert second.fields["image_source"] == "logo_card"
    assert second.report["tier"] == "logo_card"
    assert second.fields["logo_source"] == "apple_touch_icon"
    assert second.fields["organizer_logo_url"].startswith("/opportunity-media/logos/")
    reasons = {r["reason"] for r in second.report["rejected"]}
    assert "generic_site_default" in reasons or "generic_site_default_hash" in reasons
    # Domain logo cache is reused (image_fetcher called for touch.png only once).
    assert fetcher.calls.count("https://example.org/touch.png") == 1


def test_og_image_equal_to_logo_candidate_is_not_used_as_hero(tmp_path):
    logo = make_image(512, 512, color=(20, 20, 20))
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/site-logo.png">
      <link rel="apple-touch-icon" sizes="512x512" href="https://example.org/site-logo.png">
    </head></html>
    """
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({"https://example.org/site-logo.png": fetched(logo, "image/png")}),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    assert res.fields["image_source"] == "logo_card"
    assert any(
        r["reason"] in ("same_as_site_logo", "logo_or_icon_name", "logo_or_sponsor_name")
        for r in res.report["rejected"]
    )
    assert "same_as_site_logo" in {r["reason"] for r in res.report["rejected"]} or any(
        "site-logo.png" in r["url"] for r in res.report["rejected"]
    )


# ------------------------------------------------------------- SVG sanitize
def test_sanitize_svg_strips_active_content_and_external_refs():
    dirty = b"""<?xml version="1.0"?>
    <svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
         viewBox="0 0 100 100" width="100" height="100" onload="alert(1)">
      <script>alert(1)</script>
      <foreignObject width="100" height="100"><body xmlns="http://www.w3.org/1999/xhtml"><img src="x" onerror="alert(2)"/></body></foreignObject>
      <defs>
        <linearGradient id="g"><stop offset="0" stop-color="#0061EF"/><stop offset="1" stop-color="#0b2a66"/></linearGradient>
        <style>@import url("https://evil.example/x.css"); .a { fill: url(https://evil.example/p.svg); }</style>
      </defs>
      <rect width="100" height="100" fill="url(#g)" onclick="alert(3)" style="fill:url(https://evil.example/x)"/>
      <a xlink:href="https://evil.example"><path d="M0 0h10v10z" fill="#ffffff"/></a>
      <image href="https://evil.example/track.png" width="10" height="10"/>
      <use href="javascript:alert(4)"/>
    </svg>"""
    clean = media.sanitize_svg(dirty)
    assert clean
    low = clean.decode("utf-8").lower()
    assert "<svg" in low
    for bad in ("<script", "foreignobject", "onload", "onclick", "onerror", "javascript:",
                "https://evil", "@import"):
        assert bad not in low
    # Safe vector content survives.
    assert "<path" in low and "lineargradient" in low and "url(#g)" in low
    # Output is valid XML and usable as a logo.
    processed = media.process_logo_bytes(fetched(clean, "image/svg+xml", "svg"))
    assert processed and processed["kind"] == "svg" and processed["theme"] == "dark"
    # Rejects non-svg payloads and empty input.
    assert media.sanitize_svg(b"<html><script>alert(1)</script></html>") == b""
    assert media.sanitize_svg(b"") == b""


# ------------------------------------------------------------- logos & cards
def test_logo_prefers_svg_then_large_icons_and_rejects_tiny_rasters(tmp_path):
    tiny = make_image(32, 32, color=(10, 10, 10))
    touch = make_image(256, 256, mode="RGBA", color=(15, 15, 15, 255))
    svg_logo = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40">'
        b'<rect width="120" height="40" fill="#0061EF"/><text x="10" y="28" fill="#fff">Org</text></svg>'
    )
    html = """
    <html><head>
      <link rel="icon" href="https://example.org/favicon-32.png" sizes="32x32">
      <link rel="apple-touch-icon" sizes="256x256" href="https://example.org/touch.png">
      <link rel="icon" type="image/svg+xml" href="https://example.org/logo.svg">
    </head></html>
    """
    fetcher = FakeImageFetcher({
        "https://example.org/favicon-32.png": fetched(tiny, "image/png"),
        "https://example.org/touch.png": fetched(touch, "image/png"),
        "https://example.org/logo.svg": fetched(svg_logo, "image/svg+xml", "svg"),
    })
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=fetcher,
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    assert res.fields["image_source"] == "logo_card"
    # Strict priority: the SVG site icon wins over the 32px favicon and apple-touch.
    assert res.fields["logo_source"] == "icon"
    assert res.fields["logo_original_url"] == "https://example.org/logo.svg"
    assert res.fields["organizer_logo_url"].endswith(".svg")
    assert res.fields["organizer_logo_url"].startswith("/opportunity-media/logos/")
    # The stored logo is the sanitized official SVG; the cover fallback is safe.
    logo_path = tmp_path / res.fields["organizer_logo_url"].removeprefix("/opportunity-media/")
    svg = logo_path.read_text(encoding="utf-8")
    assert "<svg" in svg and "<script" not in svg.lower()
    cover_path = tmp_path / res.fields["image_url"].removeprefix("/opportunity-media/")
    assert "<svg" in cover_path.read_text(encoding="utf-8")
    # Tiny 32px favicon alone is rejected -> clean 2-letter monogram badge.
    resolver2 = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "b")), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/favicon-32.png": fetched(tiny, "image/png"),
            "https://example.org/touch.png": None,
            "https://example.org/logo.svg": None,
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res2 = resolver2.resolve(row())
    assert res2.fields["image_source"] == "logo_card"
    assert res2.fields["logo_source"] == "monogram"
    assert any(r["reason"] == "logo_invalid_or_too_small" for r in res2.report["rejected"])


def test_logo_card_theme_contrast_and_determinism():
    dark_logo = {"kind": "svg", "mime": "image/svg+xml", "ext": "svg",
                 "data": b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill="#0b1e3a" d="M0 0h10v10z"/></svg>',
                 "width": 10, "height": 10, "theme": "dark", "opaque": False, "low_res": False}
    light_logo = dict(dark_logo, data=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill="#ffffff" d="M0 0h10v10z"/></svg>', theme="light")
    opaque_logo = dict(dark_logo, opaque=True)
    dark_card = media.build_logo_card_svg(logo=dark_logo, organizer="Org", domain="example.org", category="Scholarship").decode()
    light_card = media.build_logo_card_svg(logo=light_logo, organizer="Org", domain="example.org", category="Scholarship").decode()
    opaque_card = media.build_logo_card_svg(logo=opaque_logo, organizer="Org", domain="example.org", category="Scholarship").decode()
    # Dark transparent logo -> light canvas with a subtle white halo plate.
    assert 'fill-opacity="0.72"' in dark_card and 'fill-opacity="0.97"' not in dark_card
    first_stop = dark_card.split('stop-color="', 1)[1].split('"', 1)[0]
    assert (media._hex_luminance(first_stop) or 0) > 180
    # Light transparent logo -> deep brand canvas, direct (no plate).
    assert 'fill-opacity="0.72"' not in light_card and 'fill-opacity="0.97"' not in light_card
    first_stop_light = light_card.split('stop-color="', 1)[1].split('"', 1)[0]
    assert (media._hex_luminance(first_stop_light) or 255) < 100
    # Opaque logo (white box) -> white rounded plate on the deep canvas.
    assert 'fill-opacity="0.97"' in opaque_card
    # Deterministic output for identical inputs.
    again = media.build_logo_card_svg(logo=dark_logo, organizer="Org", domain="example.org", category="Scholarship").decode()
    assert dark_card == again
    # Monogram cards are deterministic, safe XML, and vary by category/domain.
    m1 = media.build_monogram_card_svg(organizer="Example Foundation", title="T", domain="example.org", category="Fellowship")
    m2 = media.build_monogram_card_svg(organizer="Example Foundation", title="T", domain="example.org", category="Fellowship")
    m3 = media.build_monogram_card_svg(organizer="Example Foundation", title="T", domain="example.org", category="Grant")
    assert m1 == m2 and m1 != m3
    assert b"<svg" in m1 and b"EF" in m1  # two-letter monogram


def test_stock_fallback_is_retired_and_never_used(tmp_path):
    stock_img = Image.open(io.BytesIO(make_image(1600, 900, color=(80, 140, 90))))
    calls = []

    def fake_stock(category, title):
        calls.append((category, title))
        return {
            "data": make_image(1600, 900, color=(80, 140, 90)),
            "img": stock_img, "url": "https://images.pexels.com/photos/1/photo.jpeg",
            "attribution": "Photo by Ada Lens on Pexels",
        }

    # No official host/pages/images -> NO stock/web-search fallback; clean
    # Eureka logo_card with the 2-letter monogram badge instead.
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({}), page_fetcher=FakePageFetcher({}),
        stock_fetcher=fake_stock,
    )
    res = resolver.resolve(row(application_link="https://forms.gle/abc123", source_url=""))
    assert res.report["tier"] == "logo_card"
    assert res.fields["image_source"] == "logo_card"
    assert res.fields["image_status"] == "fallback"
    assert res.fields["image_format"] == "svg"
    assert res.fields["logo_source"] == "monogram"
    assert not calls  # stock provider was never invoked

    resolver2 = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "b")), dry_run=False,
        image_fetcher=FakeImageFetcher({}), page_fetcher=FakePageFetcher({}),
        stock_fetcher=fake_stock,
    )
    res2 = resolver2.resolve(row(application_link="https://forms.gle/abc123"))
    assert res2.fields["image_source"] == "logo_card"
    assert not calls


def test_stock_queries_are_thematic_and_unique():
    qs = media.stock_queries("Fellowship", "Youth Climate Leadership Fellowship 2027")
    assert len(qs) == len(set(q.lower() for q in qs))
    assert any("climate" in q for q in qs)
    assert any("leaders meeting" in q for q in qs)
    assert "happy youth students" in qs
    qs2 = media.stock_queries("Scholarship", "Women in STEM Scholarship")
    assert any("women" in q or "girls" in q for q in qs2)
    assert any("laboratory" in q or "scientists" in q for q in qs2)


def test_wikimedia_commons_stock_provider_picks_licensed_hd_photos(monkeypatch):
    media.reset_stock_state()
    img1 = make_image(1600, 900, color=(30, 110, 170), detail_box=(100, 100, 700, 600))
    img2 = make_image(1500, 1000, color=(140, 60, 120), detail_box=(50, 50, 1200, 900))
    calls = {"search": 0, "info": 0, "download": []}

    def fake_json(url, params, timeout=10.0):
        if "rest.php" in url:
            calls["search"] += 1
            if params.get("q") == "students graduation":
                return {"pages": [
                    {"title": "File:Happy students graduation.jpg"},
                    {"title": "File:Logo of university.png"},
                    {"title": "File:Youth meeting workshop.png"},
                    {"title": "File:Tall portrait.jpg"},
                    {"title": "File:NC licensed photo.jpg"},
                ]}
            return {"pages": []}
        calls["info"] += 1
        return {"query": {"pages": {
            "1": {"title": "File:Happy students graduation.jpg", "imageinfo": [{
                "width": 1600, "height": 900, "mime": "image/jpeg",
                "url": "https://upload.wikimedia.org/a.jpg",
                "thumburl": "https://upload.wikimedia.org/thumb/a.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:A",
                "extmetadata": {
                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                    "Artist": {"value": "<a href='#'>Ada Photographer</a>"},
                },
            }]},
            "2": {"title": "File:Youth meeting workshop.png", "imageinfo": [{
                "width": 1500, "height": 1000, "mime": "image/png",
                "url": "https://upload.wikimedia.org/b.png",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:B",
                "extmetadata": {
                    "LicenseShortName": {"value": "CC0"},
                    "Artist": {"value": "Commons Contributor"},
                },
            }]},
            "3": {"title": "File:Tall portrait.jpg", "imageinfo": [{
                "width": 900, "height": 1400, "mime": "image/jpeg",
                "url": "https://upload.wikimedia.org/portrait.jpg", "thumburl": "",
                "extmetadata": {"LicenseShortName": {"value": "CC0"}},
            }]},
            "4": {"title": "File:NC licensed photo.jpg", "imageinfo": [{
                "width": 1600, "height": 900, "mime": "image/jpeg",
                "url": "https://upload.wikimedia.org/nc.jpg", "thumburl": "",
                "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}},
            }]},
        }}}

    def fake_fetch(url, **kwargs):
        calls["download"].append(url)
        data = img1 if "a.jpg" in url else img2
        mime = "image/jpeg" if "a.jpg" in url else "image/png"
        return {"data": data, "mime": mime, "kind": "raster", "final_url": url, "bytes": len(data)}

    monkeypatch.setattr(media, "_commons_get_json", fake_json)
    monkeypatch.setattr(media, "fetch_image", fake_fetch)
    first = media.fetch_commons_stock_image("Scholarship", "Graduation Scholarship")
    assert first and first["provider"] == "wikimedia_commons"
    assert "Ada Photographer" in first["attribution"]
    assert "CC BY-SA 4.0" in first["attribution"] and "Wikimedia Commons" in first["attribution"]
    assert first["url"].startswith("https://commons.wikimedia.org/wiki/File:")
    assert first["img"].size == (1600, 900)
    # Rejected: logo filename, tall portrait, NC license; only 2 valid candidates.
    assert "logo" not in first["attribution"].lower()
    assert all("portrait" not in u and "nc.jpg" not in u for u in calls["download"])
    second = media.fetch_commons_stock_image("Scholarship", "Graduation Scholarship")
    assert second and second["url"] != first["url"]
    assert second["attribution"].startswith("Photo: Commons Contributor / Wikimedia Commons (CC0)")
    # Pool exhausted -> next queries return empty -> None (caller uses monogram).
    third = media.fetch_commons_stock_image("Scholarship", "Graduation Scholarship")
    assert third is None
    media.reset_stock_state()


def test_force_stock_flag_is_ignored_and_strict_pipeline_runs(tmp_path):
    called = {"stock": 0, "pages": []}

    def fake_stock(category, title):
        called["stock"] += 1
        raise AssertionError("stock fallback must never be called")

    def page_fetcher(url, **kwargs):
        called["pages"].append(url)
        return page(
            '<html><head><meta property="og:image" content="https://example.org/hero.jpg"></head></html>',
            "https://example.org/fellowship/apply",
        )

    hero = make_image(1400, 800, color=(70, 130, 90))
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({"https://example.org/hero.jpg": fetched(hero, "image/jpeg")}),
        page_fetcher=page_fetcher,
        stock_fetcher=fake_stock,
    )
    res = resolver.resolve(row(), force_stock=True)
    assert called["stock"] == 0
    assert called["pages"]
    assert res.report["tier"] == "opportunity_og"
    assert res.fields["image_source"] == "og_image"
    assert res.fields["image_variants"] and res.fields["image_format"] == "webp"


def test_collector_never_uses_aggregator_listing_assets_or_third_party_flyers(tmp_path):
    # Official application link is a Google Form; source_url is an aggregator.
    # Only page_assets from the aggregator are available -> must not be used.
    hero = fetched(make_image(1400, 800), "image/jpeg")
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({"https://opportunitydesk.org/wp-content/uploads/flyer.jpg": hero}),
        page_fetcher=FakePageFetcher({"https://opportunitydesk.org/post": page(
            '<html><head><meta property="og:image" content="https://opportunitydesk.org/wp-content/uploads/flyer.jpg"></head></html>'
        )}),
    )
    res = resolver.resolve(
        row(application_link="https://forms.gle/x", source_url="https://www.opportunitydesk.org/2027/01/01/post/"),
        page_assets={"image": "https://opportunitydesk.org/wp-content/uploads/flyer.jpg", "logo": "https://opportunitydesk.org/logo.png"},
    )
    assert res.fields["image_source"] == "logo_card"
    assert res.report["tier"] == "logo_card"
    assert res.fields["logo_source"] == "monogram"
    # Third-party flyer/design hosts on an official page are also blocked.
    html = """
    <html><head>
      <meta property="og:image" content="https://www.canva.com/design/flyer.png">
      <meta property="og:image" content="https://example.org/official-hero.jpg">
    </head></html>
    """
    resolver2 = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "b")), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://www.canva.com/design/flyer.png": hero,
            "https://example.org/official-hero.jpg": hero,
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res2 = resolver2.resolve(row())
    assert res2.fields["image_source"] == "og_image"
    assert any(r["reason"] == "third_party_platform" for r in res2.report["rejected"])
    assert res2.fields["image_original_url"].endswith("official-hero.jpg")


def test_smart_crop_keeps_high_attention_subject_region():
    # Wide 1600x675 image (ratio 2.37): 16:9 crop needs 1200x675 from x in [0,400].
    # Put the detailed subject on the right side; the crop should include it.
    img_src = Image.new("RGB", (1600, 675), (120, 120, 120))
    draw = ImageDraw.Draw(img_src)
    for y in range(100, 600, 10):
        for x in range(1150, 1580, 10):
            fill = (255, 255, 255) if ((x // 10) + (y // 10)) % 2 == 0 else (0, 0, 0)
            draw.rectangle([x, y, x + 8, y + 8], fill=fill)
    box = media._crop_energy_box(img_src, 16 / 9)
    left, top, right, bottom = box
    assert right - left == 1200 and top == 0 and bottom == 675
    assert left >= 300  # window shifted toward the detailed right region
    cropped = media.smart_crop_16_9(img_src)
    assert cropped.size == (1200, 675)
    # Tall image: crop height and keep detailed lower-middle region.
    tall = Image.new("RGB", (800, 1400), (90, 90, 90))
    d2 = ImageDraw.Draw(tall)
    for y in range(950, 1350, 10):
        for x in range(100, 700, 10):
            fill = (250, 250, 250) if ((x // 10) + (y // 10)) % 2 == 0 else (0, 0, 0)
            d2.rectangle([x, y, x + 8, y + 8], fill=fill)
    l2, t2, r2, b2 = media._crop_energy_box(tall, 16 / 9)
    assert l2 == 0 and r2 == 800 and (b2 - t2) == 450
    assert t2 >= 700


# ------------------------------------------------------------- storage/upload
def test_local_storage_paths_and_dry_run_writes_nothing(tmp_path):
    storage = media.LocalMediaStorage(str(tmp_path))
    url = storage.upload_bytes("opportunities/ab/hash-1200.webp", b"webpdata", "image/webp")
    assert url == "/opportunity-media/opportunities/ab/hash-1200.webp"
    assert (tmp_path / "opportunities" / "ab" / "hash-1200.webp").read_bytes() == b"webpdata"
    with pytest.raises(ValueError):
        storage.upload_bytes("../escape.txt", b"x", "text/plain")

    hero = make_image(1300, 731)
    html = '<html><head><meta property="og:image" content="https://example.org/h.jpg"></head></html>'
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "dry")), dry_run=True,
        image_fetcher=FakeImageFetcher({"https://example.org/h.jpg": fetched(hero, "image/jpeg")}),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    assert res.report["tier"] == "opportunity_og"
    assert res.fields["image_url"] == ""  # dry-run uploads/writes nothing
    assert not (tmp_path / "dry").exists()
    assert res.report["final_width"] == 1200 and res.report["format"] == "webp"


def test_supabase_storage_urls_bucket_and_upload(monkeypatch):
    calls = []

    class FakeResp:
        def __init__(self, status, text=""):
            self.status_code = status
            self.text = text

    class FakeSession:
        def post(self, url, headers=None, json=None, data=None, timeout=None):
            calls.append((url, headers, json, data))
            if url.endswith("/storage/v1/bucket"):
                return FakeResp(200, "{}")
            return FakeResp(200, "{}")

    supa = media.SupabaseStorage("https://proj.supabase.co", "service-key", bucket="opportunity-media")
    supa._session = FakeSession()
    url = supa.upload_bytes("cards/ab/abcd.svg", b"<svg/>", "image/svg+xml")
    assert url == "https://proj.supabase.co/storage/v1/object/public/opportunity-media/cards/ab/abcd.svg"
    bucket_call, upload_call = calls[0], calls[1]
    assert bucket_call[2]["public"] is True and bucket_call[2]["name"] == "opportunity-media"
    assert "image/svg+xml" in bucket_call[2]["allowed_mime_types"]
    assert upload_call[1]["x-upsert"] == "true" and upload_call[1]["Authorization"] == "Bearer service-key"
    assert upload_call[2] is None and upload_call[3] == b"<svg/>"


def test_fetch_image_rejects_private_hosts_and_sniffs_content(monkeypatch):
    # SSRF guard blocks loopback/private targets before any request is made.
    called = []
    monkeypatch.setattr(media.webfetch, "_get", lambda *a, **k: called.append(a) or (_ for _ in ()).throw(AssertionError("must not fetch")))
    assert media.fetch_image("http://127.0.0.1/secret.png") is None
    assert media.fetch_image("http://169.254.169.254/latest/meta-data/") is None
    assert called == []
    # MIME sniffing ignores spoofed headers / HTML error pages.
    assert media.sniff_image_bytes(b"<html>not an image</html>", "image/png") == ("", "")
    png = make_image(10, 10)
    assert media.sniff_image_bytes(png, "text/html") == ("image/png", "raster")
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>'
    assert media.sniff_image_bytes(svg, "text/plain")[1] == "svg"


def test_enrichment_persists_media_metadata_and_bridge_roundtrip():
    opp = row(evidence={"deadline": {"quote": "q", "verified": True}})
    fields = {
        "image_url": "https://proj.supabase.co/storage/v1/object/public/opportunity-media/opportunities/ab/x-1200.webp",
        "image_alt": "Example Foundation — Example Global Fellowship",
        "image_source": "og_image",
        "image_attribution": "Photo by Ada Lens on Pexels",
        "image_status": "ready",
        "image_checked_at": "2026-12-29T12:00:00+00:00",
        "image_hash": "abc123",
        "image_width": 1200,
        "image_height": 675,
        "image_bytes": 91234,
        "image_format": "webp",
        "image_variants": {
            "480": "https://proj.supabase.co/storage/v1/object/public/opportunity-media/opportunities/ab/x-480.webp",
            "800": "https://proj.supabase.co/storage/v1/object/public/opportunity-media/opportunities/ab/x-800.webp",
            "1200": "https://proj.supabase.co/storage/v1/object/public/opportunity-media/opportunities/ab/x-1200.webp",
        },
        "image_original_url": "https://example.org/og.jpg",
        "organizer_logo_url": "https://proj.supabase.co/storage/v1/object/public/opportunity-media/logos/cd/y.svg",
        "logo_source": "svg_logo",
    }
    out = media.apply_media_fields(opp, fields)
    assert out["image_source"] == "og_image" and out["logo_source"] == "svg_logo"
    assert out["image_width"] == 1200 and out["image_variants"]["800"].endswith("-800.webp")
    bridge = out["evidence"]["detail"]
    assert bridge["imageAttribution"] == "Photo by Ada Lens on Pexels"
    assert bridge["imageStatus"] == "ready" and bridge["imageVariants"]["1200"].endswith("-1200.webp")
    assert bridge["logoSource"] == "svg_logo"
    # Fallback insert row strips the new columns but keeps the bridge payload.
    fallback, removed = core.prepare_fallback_insert_row(out, {"image_attribution"})
    assert "image_attribution" in removed
    for col in core.NEW_DETAIL_COLUMNS:
        assert col not in fallback
    detail = fallback["evidence"]["detail"]
    assert detail["imageUrl"] == fields["image_url"]
    assert detail["imageWidth"] == 1200 and detail["imageFormat"] == "webp"
    assert detail["imageVariants"]["480"].endswith("-480.webp")
    # Admin-uploaded data URLs survive sanitization; javascript:/svg data URLs are rejected.
    png_data = "data:image/png;base64," + base64.b64encode(make_image(10, 10)).decode()
    clean = enrichment.sanitize_detail_fields({"image_url": png_data, "image_source": "admin_upload", "image_status": "ready"})
    assert clean["image_url"] == png_data and clean["image_source"] == "admin_upload"
    svg_data = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()
    assert enrichment.sanitize_detail_fields({"image_url": svg_data})["image_url"] == svg_data
    bad = enrichment.sanitize_detail_fields({"image_url": "data:image/svg+xml;base64,PHN2Zz48c2NyaXB0Pg==", "image_source": "weird"})
    assert bad["image_url"] == "" and bad["image_source"] == ""
    # Local dev media paths are accepted.
    local = enrichment.sanitize_detail_fields({"image_url": "/opportunity-media/cards/ab/x.svg", "image_source": "monogram"})
    assert local["image_url"].startswith("/opportunity-media/")
    # Removed picture clears derived variant metadata.
    removed = enrichment.sanitize_detail_fields({**fields, "image_url": "", "image_source": "og_image", "image_status": "removed"})
    assert removed["image_url"] == "" and removed["image_variants"] == {} and removed["image_width"] is None
    assert removed["image_status"] == "removed" and removed["image_source"] == ""


# ------------------------------------------------------------- backfill CLI
class FakeBackfillClient:
    def __init__(self, fail_columns: bool = False):
        self.fail_columns = fail_columns
        self.patches: list[tuple[str, dict]] = []

    def patch_row(self, row_id: str, payload: dict):
        self.patches.append((row_id, payload))
        if self.fail_columns and "image_attribution" in payload:
            raise RuntimeError("Could not find the 'image_attribution' column of 'opportunities' in the schema cache")


def test_backfill_skips_existing_and_removed_skips_and_patches_bridge(tmp_path):
    import backfill_media

    managed = "/storage/v1/object/public/opportunity-media/opportunities/ab/x-1200.webp"
    logo = "/storage/v1/object/public/opportunity-media/logos/ab/x.svg"
    r_existing = row(id="has-img", image_url=managed, image_source="og_image", image_status="ready",
                     organizer_logo_url=logo, logo_source="apple_touch_icon")
    r_bridge = row(id="has-bridge", evidence={"detail": {
        "imageUrl": managed, "imageSource": "og_image", "imageStatus": "ready",
        "organizerLogoUrl": logo, "logoSource": "apple_touch_icon",
    }})
    r_removed = row(id="removed", image_url="", image_status="removed")
    r_admin = row(id="admin", image_url="https://cdn.example.org/admin-upload.webp",
                  image_source="admin_upload", image_status="ready")
    r_legacy = row(id="legacy", image_url="https://listing.example/flyer.jpg",
                   image_source="official")
    r_bridge_legacy = row(id="bridge-legacy", evidence={"detail": {
        "imageUrl": "https://listing.example/flyer.jpg", "imageSource": "official",
    }})
    r_missing = row(id="missing")
    assert not backfill_media.needs_media(r_existing)
    assert not backfill_media.needs_media(r_bridge)
    assert not backfill_media.needs_media(r_removed)
    assert not backfill_media.needs_media(r_admin)
    # Legacy stock / legacy logos need reprocessing under the strict policy.
    r_stock = row(id="stock", image_url=managed, image_source="stock", image_status="ready",
                  organizer_logo_url=logo, logo_source="apple_touch_icon")
    r_legacy_logo = row(id="legacy-logo", image_url=managed, image_source="og_image",
                        image_status="ready", organizer_logo_url=logo, logo_source="header_logo")
    assert backfill_media.needs_media(r_stock)
    assert backfill_media.needs_media(r_legacy_logo)
    assert backfill_media.needs_media(r_legacy)       # legacy hotlink upgraded
    assert backfill_media.needs_media(r_bridge_legacy)
    assert backfill_media.needs_media(r_missing)
    assert backfill_media.needs_media(r_removed, force=True)
    assert backfill_media.needs_media(r_admin, force=True)

    hero = make_image(1400, 800)
    html = '<html><head><meta property="og:image" content="https://example.org/og.jpg"></head></html>'
    fetcher = FakeImageFetcher({"https://example.org/og.jpg": fetched(hero, "image/jpeg")})
    page_fetcher = FakePageFetcher({"https://example.org/fellowship/apply": page(html)})
    res_write = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=fetcher, page_fetcher=page_fetcher,
    )
    # An existing evidence.detail payload (about/benefits) must survive the media backfill.
    r_missing_with_detail = {
        **r_missing,
        "evidence": {"deadline": {"quote": "q", "verified": True},
                     "detail": {"about": "Existing about text.", "benefits": ["Tuition"], "imageStatus": "missing"}},
    }
    client = FakeBackfillClient(fail_columns=True)
    out = backfill_media.process_row(r_missing_with_detail, res_write, client, dry_run=False, progress=False)
    assert out["status"] == "updated_evidence_fallback" and out["schema_fallback"] is True
    assert out["tier"] == "opportunity_og"
    assert len(client.patches) == 2
    second = client.patches[1][1]
    assert set(second) == {"evidence"}
    detail = second["evidence"]["detail"]
    assert detail["about"] == "Existing about text."
    assert detail["benefits"] == ["Tuition"]
    assert second["evidence"]["deadline"]["verified"] is True
    assert detail["imageSource"] == "og_image" and detail["imageWidth"] == 1200
    assert detail["imageVariants"]["480"].endswith("-480.webp")
    # Dry-run never uploads or touches the client.
    res_dry = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "dry")), dry_run=True,
        image_fetcher=FakeImageFetcher({"https://example.org/og.jpg": fetched(hero, "image/jpeg")}),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    client2 = FakeBackfillClient()
    out2 = backfill_media.process_row(r_missing, res_dry, client2, dry_run=True, progress=False)
    assert out2["status"] == "would_update" and client2.patches == []
    assert out2["tier"] == "opportunity_og" and not (tmp_path / "dry").exists()
    # Existing column path patches extended columns + evidence in one request.
    client3 = FakeBackfillClient(fail_columns=False)
    out3 = backfill_media.process_row(r_missing, res_write, client3, dry_run=False, progress=False)
    assert out3["status"] == "updated_columns" and len(client3.patches) == 1
    payload = client3.patches[0][1]
    assert "image_attribution" in payload and "image_variants" in payload and "evidence" in payload


# ------------------------------------------- people / infrastructure policy
def test_flyer_hero_is_rejected_and_next_people_photo_wins(tmp_path):
    flyer = make_image(1600, 900, color=(240, 220, 160))
    team = make_image(1400, 800, color=(40, 90, 140))
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/summer-info.jpg">
    </head><body>
      <main><img src="https://example.org/lab-team.jpg" alt="Research team" width="1400" height="800"></main>
    </body></html>
    """

    def classify(img, *, url="", alt="", title="", organizer=""):
        if "summer-info" in url:
            return {"accepted": False, "kind": "reject", "reason": "poster with text", "source": "test"}
        return {"accepted": True, "kind": "people", "reason": "real people", "source": "test"}

    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/summer-info.jpg": fetched(flyer, "image/jpeg"),
            "https://example.org/lab-team.jpg": fetched(team, "image/jpeg"),
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
        content_classifier=classify,
    )
    res = resolver.resolve(row())
    assert res.report["tier"] == "opportunity_hero"
    assert res.fields["image_source"] == "content_img"
    assert res.fields["image_original_url"].endswith("/lab-team.jpg")
    assert res.report["content_kind"] == "people"
    reasons = {r["reason"] for r in res.report["rejected"]}
    assert "not_people_or_infrastructure:reject" in reasons


def test_official_flyer_routes_to_logo_card_and_keeps_verified_logo(tmp_path):
    flyer = make_image(1600, 900, color=(250, 210, 120))
    html = """
    <html><head>
      <meta property="og:image" content="https://example.org/announcement.jpg">
      <link rel="apple-touch-icon" sizes="256x256" href="https://example.org/touch.png">
    </head></html>
    """

    def classify(img, *, url="", alt="", title="", organizer=""):
        return {"accepted": False, "kind": "reject", "reason": "flyer"}

    stock_calls = []

    def fake_stock(category, title):
        stock_calls.append((category, title))
        raise AssertionError("stock fallback must never be called")

    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/announcement.jpg": fetched(flyer, "image/jpeg"),
            "https://example.org/touch.png": fetched(
                make_image(256, 256, mode="RGBA", color=(20, 40, 80, 255)), "image/png"),
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
        stock_fetcher=fake_stock, content_classifier=classify,
    )
    res = resolver.resolve(row())
    assert not stock_calls
    assert res.report["tier"] == "logo_card"
    assert res.report["image_tier"] == "logo_card"
    assert res.fields["image_source"] == "logo_card"
    assert res.fields["image_status"] == "fallback"
    assert res.fields["image_format"] == "svg"
    assert res.report["manual_review"] is True
    assert res.fields["image_attribution"] == ""
    # The organiser's verified site icon is stored + used on the logo card.
    assert res.fields["logo_source"] == "apple_touch_icon"
    assert res.fields["logo_original_url"] == "https://example.org/touch.png"
    assert res.fields["organizer_logo_url"].startswith("/opportunity-media/logos/")
    # The generated card embeds the verified logo bytes as a data URI.
    card = (tmp_path / res.fields["image_url"].removeprefix("/opportunity-media/")).read_text(encoding="utf-8")
    assert "<image" in card and "data:image/png;base64," in card


def test_content_metadata_rejects_flyer_sharecards_and_accepts_people_photos():
    photo = Image.open(io.BytesIO(make_image(1200, 630)))
    verdict = media.classify_photo_content(
        photo, url="https://law-ai.org/wp-content/uploads/LAWAI_sharecard.jpeg",
        use_ai=False,
    )
    assert verdict["accepted"] is False and verdict["reason"] == "graphic_metadata"
    flyer = media.classify_photo_content(
        photo, url="https://example.org/uploads/summer-program-flyer.png",
        use_ai=False,
    )
    assert flyer["accepted"] is False
    people = media.classify_photo_content(
        photo, url="https://example.org/campus.jpg",
        alt="Students on campus", title="Scholarship", use_ai=False,
    )
    assert people["accepted"] is True and people["kind"] == "people"
    infra = media.classify_photo_content(
        photo, url="https://example.org/solar-lab.jpg",
        alt="Solar panels and research laboratory building", use_ai=False,
    )
    assert infra["accepted"] is True and infra["kind"] == "infrastructure"


def test_vision_photo_classifier_uses_ai_and_caches_results(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_VISION", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MEDIA_VISION_CACHE", str(tmp_path / "vision.json"))
    media.reset_vision_state()
    calls = []

    def fake_generate(jpeg, prompt):
        calls.append(prompt)
        return {"accept": True, "kind": "infrastructure", "reason": "campus building"}

    monkeypatch.setattr(media, "_vision_generate_json", fake_generate)
    img = Image.open(io.BytesIO(make_image(1200, 630, color=(60, 90, 130))))
    first = media.classify_photo_content(img, url="https://example.org/campus.jpg", title="T", organizer="O")
    assert first["accepted"] is True and first["kind"] == "infrastructure" and first["source"] == "ai"
    second = media.classify_photo_content(img, url="https://example.org/campus.jpg", title="T", organizer="O")
    assert second["kind"] == "infrastructure"
    assert len(calls) == 1  # cached by image content hash
    # Rejected AI verdict is respected too.
    monkeypatch.setattr(media, "_vision_generate_json", lambda jpeg, prompt: {
        "accept": False, "kind": "reject", "reason": "illustrated flyer",
    })
    flyer = media.classify_photo_content(
        Image.open(io.BytesIO(make_image(1200, 630, color=(240, 230, 170)))),
        url="https://example.org/poster.jpg",
    )
    assert flyer["accepted"] is False
    media.reset_vision_state()


def test_stock_queries_include_people_and_infrastructure_terms():
    queries = media.stock_queries("Fellowship", "Youth Climate Leadership Fellowship 2027")
    assert any("campus" in q or "building" in q for q in queries)
    assert any("solar panels" in q or "wind turbines" in q for q in queries)
    assert any("leaders meeting" in q for q in queries)


def test_extract_candidates_ignores_header_sponsor_and_body_logos():
    html = """
    <html><body>
      <header><div class="header-inner"><h1 id="logoImage"><a href="/">
        <img src="/brand/MIT+CEP+Logo_White.png" alt="MIT Climate & Energy Prize">
      </a></h1></div></header>
      <main>
        <img src="/partners/mintz-logo-social-share.png" alt="Mintz">
        <img src="/partners/acme-logo.png" class="partner-logo" alt="">
        <img src="/images/team.jpg" alt="Our team at work" width="1200" height="630">
      </main>
    </body></html>
    """
    extracted = media.extract_candidates(html, "https://cep.mit.edu/")
    logo_urls = [c.url for c in extracted.logos]
    # No icon links -> no logo candidates at all (header/body/sponsor logos ignored).
    assert logo_urls == []
    hero_urls = [c.url for c in extracted.heroes]
    assert "https://cep.mit.edu/images/team.jpg" in hero_urls
    assert all("logo" not in u.lower() for u in hero_urls)
    # Default Squarespace favicon link is rejected as a logo candidate.
    html_icon = """
    <html><head>
      <link rel="icon" href="https://assets.squarespace.com/universal/default-favicon.ico">
      <link rel="apple-touch-icon" sizes="180x180" href="/custom-touch.png">
    </head></html>
    """
    icons = media.extract_candidates(html_icon, "https://example.org/").logos
    assert [c.url for c in icons] == ["https://example.org/custom-touch.png"]
    assert icons[0].source == "apple_touch_icon"


def test_logo_strict_priority_icon_then_verified_favicon_endpoint_then_monogram(tmp_path):
    png128 = fetched(make_image(128, 128, mode="RGBA", color=(30, 60, 120, 255)), "image/png")
    default_globe = fetched(make_image(128, 128, color=(200, 200, 200)), "image/png")
    sentinel = "https://www.google.com/s2/favicons?domain=nonexistent-eureka-sentinel-9f8a7b6c.invalid&sz=128"

    # (a) Header <img> logo is ignored; page apple-touch icon wins.
    html_icon = """
    <html><head>
      <link rel="apple-touch-icon" sizes="180x180" href="https://example.org/touch.png">
    </head><body>
      <header><img src="https://example.org/header-logo.png" alt="Org logo" class="site-logo"></header>
    </body></html>
    """
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "a")), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/touch.png": fetched(
                make_image(180, 180, mode="RGBA", color=(20, 100, 80, 255)), "image/png"),
            "https://example.org/header-logo.png": png128,
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html_icon)}),
    )
    res = resolver.resolve(row())
    assert res.fields["logo_source"] == "apple_touch_icon"
    assert res.fields["logo_original_url"] == "https://example.org/touch.png"
    assert res.fields["logo_width"] == 180 and res.fields["logo_height"] == 180

    # (b) Only a tiny 16px favicon -> verified google s2 sz=128 endpoint wins.
    html_tiny = """
    <html><head><link rel="icon" sizes="16x16" href="https://example.org/fav16.png"></head></html>
    """
    google_url = "https://www.google.com/s2/favicons?domain=example.org&sz=128"
    resolver_b = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "b")), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/fav16.png": fetched(make_image(16, 16), "image/png"),
            google_url: png128,
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html_tiny)}),
    )
    res_b = resolver_b.resolve(row())
    assert res_b.fields["logo_source"] == "google_s2"
    assert res_b.fields["logo_original_url"] == google_url
    assert res_b.fields["logo_width"] == 128 and res_b.fields["logo_height"] == 128
    assert any(r["reason"] == "logo_invalid_or_too_small" for r in res_b.report["rejected"])

    # (c) Endpoint only returns the default blank globe -> 2-letter monogram badge.
    resolver_c = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "c")), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/fav16.png": fetched(make_image(16, 16), "image/png"),
            google_url: default_globe,
            sentinel: default_globe,
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html_tiny)}),
    )
    res_c = resolver_c.resolve(row())
    assert res_c.fields["logo_source"] == "monogram"
    assert res_c.fields["logo_original_url"] == ""
    reasons = {r["reason"] for r in res_c.report["rejected"]}
    assert any(r.startswith("favicon_default_globe") for r in reasons)
    badge = (tmp_path / "c" / res_c.fields["organizer_logo_url"].removeprefix("/opportunity-media/")).read_text(encoding="utf-8")
    assert ">EF<" in badge  # clean 2-letter monogram badge
    assert res_c.fields["image_source"] == "logo_card"


def test_registrable_domain_handles_subdomains_and_multipart_suffixes():
    assert media._registrable_domain("cep.mit.edu") == "mit.edu"
    assert media._registrable_domain("www.ox.ac.uk") == "ox.ac.uk"
    assert media._registrable_domain("example.org") == "example.org"


def test_official_site_tier_finds_photo_when_announcement_has_no_picture(tmp_path):
    # Announcement page only has a logo; the organisation's homepage has a
    # relevant people photo. Tier 2 should source the official-site photo.
    hero = make_image(1600, 900, color=(40, 90, 140))
    html_announcement = """
    <html><head>
      <link rel="apple-touch-icon" sizes="256x256" href="https://example.org/touch.png">
      <link rel="icon" href="https://example.org/logo.svg">
    </head><body><main><h1>Example Fellowship</h1></main></body></html>
    """
    html_home = """
    <html><head>
      <meta property="og:image" content="https://example.org/students-campus.jpg">
      <meta property="og:image:alt" content="Students on campus at Example University">
    </head><body><header><img src="/logo.svg" alt="Example logo"></header></body></html>
    """
    fetcher = FakeImageFetcher({
        "https://example.org/students-campus.jpg": fetched(hero, "image/jpeg"),
        "https://example.org/touch.png": fetched(
            make_image(256, 256, mode="RGBA", color=(20, 30, 60, 255)), "image/png"),
    })
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=fetcher,
        page_fetcher=FakePageFetcher({
            "https://example.org/fellowship/apply": page(html_announcement),
            "https://example.org/": page(html_home, "https://example.org/"),
        }),
    )
    res = resolver.resolve(row(title="Example Fellowship", organizer="Example University"))
    assert res.report["tier"] == "host_homepage"
    assert res.fields["image_source"] in ("og_image", "content_img")
    assert res.fields["image_original_url"].endswith("/students-campus.jpg")


def test_stock_provider_skips_unrelated_alt_and_picks_thematic_photo(monkeypatch):
    import stock_web

    media.reset_stock_state()
    img = Image.open(io.BytesIO(make_image(1600, 900, color=(60, 120, 160))))
    calls = []

    def fake_items(query, **kwargs):
        if "conference" not in query.lower():
            return []
        return [
            {"id": "101", "alt": "Red sports car parked on a street",
             "hd_url": "https://images.pexels.com/photos/101/pexels-photo-101.jpeg",
             "landing": "https://www.pexels.com/photo/101/"},
            {"id": "102", "alt": "Conference audience listening to a speaker in an auditorium",
             "hd_url": "https://images.pexels.com/photos/102/pexels-photo-102.jpeg",
             "landing": "https://www.pexels.com/photo/102/"},
        ]

    colourful = Image.new("RGB", (1600, 900), (40, 140, 200))
    draw = ImageDraw.Draw(colourful)
    for i in range(0, 900, 60):
        draw.rectangle([0, i, 1600, i + 30], fill=(250, 190, 30))
    colour_buf = io.BytesIO()
    colourful.save(colour_buf, format="JPEG")
    colour_bytes = colour_buf.getvalue()

    def fake_fetch(url, **kwargs):
        calls.append(url)
        return {"data": colour_bytes, "mime": "image/jpeg", "kind": "raster",
                "final_url": url, "bytes": len(colour_bytes)}

    monkeypatch.setattr(stock_web, "get_query_items", fake_items)
    monkeypatch.setattr(media, "fetch_image", fake_fetch)
    result = media._fetch_pexels_web_stock(
        "Conference", "Global Youth Conference",
        context={"title": "Global Youth Conference", "organizer": "Example",
                 "category": "Conference", "summary": "", "location": ""},
    )
    assert result and result["provider"] == "pexels_web"
    assert result["url"].endswith("/102/")
    assert all("/101/" not in u for u in calls)
    assert "pexels" in result["attribution"].lower()
    media.reset_stock_state()


def test_vision_unavailable_falls_back_to_metadata_relevance(monkeypatch):
    monkeypatch.setenv("MEDIA_VISION", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MEDIA_VISION_CACHE", ":memory:")
    media.reset_vision_state()
    monkeypatch.setattr(media, "_vision_generate_json", lambda jpeg, prompt: None)
    photo = Image.open(io.BytesIO(make_image(1200, 630)))
    verdict = media.classify_photo_content(
        photo, url="https://example.org/campus.jpg", alt="Students on campus",
        title="Scholarship", category="Scholarship", context_kind="official_announcement",
    )
    assert verdict["accepted"] is True
    assert verdict["source"] == "heuristic"
    media.reset_vision_state()


def test_stock_query_plan_uses_title_topic_before_summary_topic():
    qs = media.stock_queries(
        "Fellowship", "FASPE Journalism Fellowship 2027",
        summary="Professional ethics program for journalists, lawyers and doctors",
    )
    assert any("art" in q or "film" in q or "photography" in q or "design" in q for q in qs[:5])


def test_host_domain_resolution_ignores_forms_aggregators_and_login_portals():
    # Aggregator links -> curated organizer hint resolves the real host org domain.
    host, base, pages, from_hint = media.MediaResolver._resolved_official_context(row(
        organizer="Massey University",
        application_link="https://app.tripdoc.net/programs/massey",
        source_url="https://app.tripdoc.net/funding/partially-funded",
    ))
    assert host == "massey.ac.nz" and from_hint is True
    assert base == "https://massey.ac.nz/" and pages == ["https://massey.ac.nz/"]
    # Google Form + Opportunity Desk aggregator -> MIT (root domain; official page = cep.mit.edu).
    host2, base2, pages2, from_hint2 = media.MediaResolver._resolved_official_context(row(
        organizer="MIT",
        application_link="https://cep.mit.edu/",
        source_url="https://opportunitydesk.org/2026/12/15/mit-climate-energy-prize-2027/",
    ))
    assert host2 == "mit.edu" and from_hint2 is False
    assert base2 == "https://cep.mit.edu/"
    assert "https://mit.edu/" in pages2
    # OAuth/login portal link -> organization domain, never the login host.
    host3, base3, _pages3, hint3 = media.MediaResolver._resolved_official_context(row(
        organizer="The Royal Society",
        application_link="https://login.royalsociety.org/b2c_1_oauth2/authorize?client_id=x",
        source_url="https://opportunitydesk.org/2026/12/02/royal-society-africa-prize-2027/",
    ))
    # Login portal is not an opportunity page -> only the host homepage is known.
    assert host3 == "royalsociety.org" and hint3 is True
    assert base3 == "https://royalsociety.org/"
    # Unknown organizer + third-party links only -> unresolved (monogram fallback).
    host4, base4, pages4, hint4 = media.MediaResolver._resolved_official_context(row(
        organizer="Qichuang",
        application_link="https://opportunitytracker.ug/opportunity/x",
        source_url="https://opportunitytracker.ug/opportunity/y",
    ))
    assert (host4, base4, pages4) == ("", "", [])
    # Form portals are never official domains.
    host5, base5, pages5, _ = media.MediaResolver._resolved_official_context(row(
        organizer="Some Org",
        application_link="https://form.typeform.com/to/abc",
        source_url="https://submittable.com/submit/xyz",
    ))
    assert host5 == "" and base5 == "" and pages5 == []


def test_css_background_banner_extracted_as_opportunity_hero(tmp_path):
    html = """
    <html><head><title>Programme</title></head>
    <body>
      <section class="hero-banner" style="background-image: url('/images/hero-bg.jpg')"></section>
      <div class="page-bg" style="background: url(/images/pixel.gif)"></div>
    </body></html>
    """
    hero = make_image(1600, 900, color=(30, 110, 160))
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/images/hero-bg.jpg": fetched(hero, "image/jpeg"),
            "https://example.org/images/pixel.gif": fetched(make_image(1, 1, fmt="GIF"), "image/gif"),
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(html)}),
    )
    res = resolver.resolve(row())
    assert res.report["tier"] == "opportunity_hero"
    assert res.fields["image_original_url"].endswith("/images/hero-bg.jpg")
    assert res.fields["image_source"] == "content_img"


def test_headless_render_used_when_static_html_has_no_large_image(tmp_path):
    static_html = """
    <html><head><title>JS App</title></head>
    <body><div id="root"></div></body></html>
    """
    render_calls = []

    def fake_renderer(url):
        render_calls.append(url)
        return {
            "url": url, "title": "JS App", "error": None,
            "html": static_html,
            "meta": [],
            "icons": [{"url": "https://example.org/touch.png", "rel": "apple-touch-icon",
                       "sizes": "180x180", "size": 180, "type": "image/png"}],
            "images": [{
                "currentSrc": "https://example.org/rendered-team.jpg",
                "src": "https://example.org/rendered-team.jpg",
                "alt": "Students building a solar car", "naturalWidth": 1600,
                "naturalHeight": 900, "width": 1600, "height": 900,
                "inChrome": False, "hint": "hero rendered-team.jpg",
            }],
            "backgrounds": [{
                "url": "https://example.org/rendered-bg.jpg", "width": 1200,
                "height": 600, "hint": "hero banner", "inChrome": False,
            }],
            "videos": [],
        }

    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://example.org/rendered-team.jpg": fetched(make_image(1600, 900), "image/jpeg"),
            "https://example.org/rendered-bg.jpg": fetched(make_image(1200, 600), "image/jpeg"),
            "https://example.org/touch.png": fetched(
                make_image(180, 180, mode="RGBA", color=(20, 40, 80, 255)), "image/png"),
        }),
        page_fetcher=FakePageFetcher({"https://example.org/fellowship/apply": page(static_html)}),
        media_renderer=fake_renderer,
    )
    res = resolver.resolve(row())
    assert render_calls == ["https://example.org/fellowship/apply"]
    assert res.report["tier"] == "opportunity_hero"
    assert res.fields["image_original_url"] in (
        "https://example.org/rendered-team.jpg", "https://example.org/rendered-bg.jpg",
    )
    assert res.fields["logo_source"] == "apple_touch_icon"
    assert any(n.startswith("headless_render_used:") for n in res.report["notes"])


def test_hint_domain_homepage_photo_is_host_homepage_tier_and_unverified_hint_falls_back(tmp_path):
    hero = make_image(1200, 800, color=(50, 100, 150))
    html_home = """
    <html><head><meta property="og:image" content="https://massey.ac.nz/campus.jpg"></head></html>
    """
    resolver = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path)), dry_run=False,
        image_fetcher=FakeImageFetcher({
            "https://massey.ac.nz/campus.jpg": fetched(hero, "image/jpeg"),
            "https://www.google.com/s2/favicons?domain=massey.ac.nz&sz=128": fetched(
                make_image(128, 128, color=(20, 40, 80)), "image/png"),
        }),
        page_fetcher=FakePageFetcher({
            "https://massey.ac.nz/": page(html_home, "https://massey.ac.nz/"),
        }),
    )
    res = resolver.resolve(row(
        organizer="Massey University",
        application_link="https://app.tripdoc.net/programs/massey",
        source_url="https://app.tripdoc.net/funding/partially-funded",
    ))
    assert res.report["resolved_host"] == "massey.ac.nz"
    assert res.report["tier"] == "host_homepage"
    assert res.fields["image_original_url"].endswith("/campus.jpg")

    # Hint domain redirects off-domain (parked/registrar) -> reject domain, monogram.
    def parking_page(url, **kwargs):
        if url == "https://globalpeacechain.org/":
            return {"html": b"<html><body>Domain for sale</body></html>", "url": "https://forsale.godaddy.com/"}
        return None

    resolver2 = media.MediaResolver(
        uploader=media.LocalMediaStorage(str(tmp_path / "b")), dry_run=False,
        image_fetcher=FakeImageFetcher({}),
        page_fetcher=parking_page,
    )
    res2 = resolver2.resolve(row(
        organizer="Global Peace Chain",
        application_link="https://opportunitydesk.org/post-x",
        source_url="https://opportunitydesk.org/post-x",
    ))
    assert res2.report["resolved_host"] == ""
    assert res2.fields["logo_source"] == "monogram"
    assert res2.fields["image_source"] == "logo_card"
    assert any(n.startswith("page_redirected_off_domain:") for n in res2.report["notes"])


def test_enrichment_persists_media_tier_and_logo_provenance():
    fields = {
        "image_url": "https://cdn.example.org/x-1200.webp",
        "image_source": "content_img",
        "image_status": "ready",
        "image_original_url": "https://example.org/hero.jpg",
        "image_width": 1200,
        "image_height": 675,
        "organizer_logo_url": "https://cdn.example.org/logo.svg",
        "logo_source": "apple_touch_icon",
        "logo_original_url": "https://example.org/apple-touch-icon.png",
        "logo_width": 180,
        "logo_height": 180,
        "media_tier": "opportunity_hero",
    }
    clean = enrichment.sanitize_detail_fields(fields)
    assert clean["media_tier"] == "opportunity_hero"
    assert clean["logo_original_url"] == "https://example.org/apple-touch-icon.png"
    assert clean["logo_width"] == 180 and clean["logo_height"] == 180
    detail = enrichment.detail_from_fields(clean)
    assert detail["mediaTier"] == "opportunity_hero"
    assert detail["logoOriginalUrl"] == "https://example.org/apple-touch-icon.png"
    assert detail["logoWidth"] == 180 and detail["logoHeight"] == 180
    back = enrichment.detail_to_fields(detail)
    assert back["media_tier"] == "opportunity_hero"
    assert back["logo_width"] == 180 and back["logo_height"] == 180


def test_graphic_metadata_filename_and_text_guards_reject_flyers_and_promos(monkeypatch):
    # Metadata + filename guards (no AI needed).
    photo = Image.open(io.BytesIO(make_image(1200, 630, color=(180, 130, 90))))
    app_promo = media.classify_photo_content(
        photo, url="https://ejust.edu.eg/assets/img/websiteH1-05.jpg",
        alt="E-JUST Mobile Application", title="Scholarship", use_ai=False,
    )
    assert app_promo["accepted"] is False and app_promo["reason"] == "graphic_metadata"
    resolver = media.MediaResolver(image_fetcher=FakeImageFetcher({}), page_fetcher=FakePageFetcher({}))
    for bad_name, expected in (
        ("https://cbs.riken.jp/en/summer/img/mv_summer_2027.webp", "flyer_or_graphic_name"),
        ("https://dur.ac.uk/media/photo-1519681393784-d120267933ba.jpeg", "flyer_or_graphic_name"),
    ):
        cand = media.HeroCandidate(url=bad_name, source="content_img", origin="img")
        assert resolver._hero_candidate_blocked(cand, "example.org") == expected
    # Deterministic flat-graphic guard (enabled outside unit-test default).
    monkeypatch.setenv("MEDIA_FLAT_GUARD", "1")
    solid = Image.open(io.BytesIO(make_image(1200, 630, color=(20, 60, 180))))
    assert media._flat_graphic_reason(solid) == "flat_graphic_or_logo"
    # A dense multi-colour flat illustration (few dominant colours) is rejected.
    illus = Image.new("RGB", (400, 240), (245, 240, 230))
    d = ImageDraw.Draw(illus)
    for i in range(0, 400, 40):
        d.rectangle([i, 80, i + 20, 160], fill=(240, 190, 80))
    for i in range(0, 400, 30):
        d.rectangle([i, 180, i + 15, 200], fill=(60, 60, 70))
    assert media._flat_graphic_reason(illus) in (
        "flat_illustration_or_graphic", "flat_graphic_or_banner", "flat_graphic_or_logo",
    )


def test_quality_score_prefers_landscape_hero_over_large_near_square_portrait():
    landscape = media._hero_quality_score(1402, 789, 72)
    near_square = media._hero_quality_score(2002, 1728, 72)
    assert landscape > near_square


def test_picture_srcset_inherits_img_alt_text():
    html = """
    <html><body><main>
      <picture>
        <source srcset="/img/poster-1600.webp 1600w" type="image/webp">
        <img src="/img/poster-800.jpg" alt="Summer Program 2027 poster">
      </picture>
    </main></body></html>
    """
    extracted = media.extract_candidates(html, "https://example.org/summer/")
    cand = next(c for c in extracted.heroes if c.url.endswith("poster-1600.webp"))
    assert cand.alt == "Summer Program 2027 poster"


def test_award_category_allows_trophy_and_medal_photos():
    photo = Image.open(io.BytesIO(make_image(1200, 630, color=(180, 140, 30))))
    verdict = media.classify_photo_content(
        photo,
        url="https://example.org/winner-holding-trophy.jpg",
        alt="Winner holding a golden trophy at an award ceremony",
        title="Commonwealth Youth Awards",
        category="Award",
        use_ai=False,
    )
    assert verdict["accepted"] is True and verdict["kind"] == "award"
    qs = media.stock_queries("Award", "Commonwealth Youth Awards 2027")
    assert any("troph" in q for q in qs[:5])
    # Legacy rows saved as "Awards" still resolve to the same imagery.
    assert media.stock_queries("Awards", "Commonwealth Youth Awards 2027")[:5] == qs[:5]
