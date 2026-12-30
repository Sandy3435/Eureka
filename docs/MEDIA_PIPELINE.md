# Opportunity media pipeline (strict real-source policy)

Every opportunity in Eureka gets a crisp 16:9 cover picture and the host
organisation's **exact browser-tab/site icon** (or a clean 2-letter monogram
badge). No paid APIs, no AI image generation, and **no stock-photo or
web-search fallback**. Storage is the free Supabase Storage tier
(`opportunity-media` bucket) or a local public directory.

## Strict cover cascade

```
1. Official opportunity page — fast static extraction first
   • og:image / twitter:image / JSON-LD image first
   • visible hero/banner <img>, <picture>/<source>/srcset (highest-resolution
     variant), <video poster>, and CSS background-image banners
   • switch to Playwright (headless Chromium; images + CSS enabled) whenever
     static HTML has NO valid large photo OR looks like an SPA shell
     (#root, #__next, #app, <app-root>, Vite /assets/index-*.js)
   • rendered pass waits for network/DOM, scrolls once to trigger lazy images,
     waits for images to complete, then extracts <img>/picture/srcset, computed
     CSS background-image URLs and JS-injected og:image / twitter:image
2. Host organisation's official domain — before giving up
   • discover the real official page from an aggregator source_url when the
     stored application link is a JotForm/Submittable/listing link
   • use curated organiser→domain hints and TinyFish web search when the
     organiser/title has no stored official domain
   • inspect the root homepage, then render homepage + /about with Playwright
     when no valid static photo exists
   • for bot-protected WordPress sites, use the official WP featured-media or
     media-library endpoint; image downloads fall back to the official
     Jetpack/i0.wp.com CDN mirror of /wp-content/uploads/...
3. Strict quality filter (reject junk):
   - banners < 600px wide or < 315px tall; extreme aspect ratio outside 1.1–2.6
   - 1x1 tracking pixels, tiny thumbnails, transparent graphics
   - sponsor/partner/funder logos, header/footer/social icons, share cards
   - flyers/posters/announcement graphics/text-heavy images/flat illustrations
   - stock-photo filenames embedded on pages, duplicate site-wide defaults
   - never upscaled (480/800/1200w WebP variants capped at the source width)
4. NO rubbish fallback:
   If steps 1–2 produce zero valid photos from the opportunity page OR the
   host org's website, do NOT use stock/web search. Store image_source="logo_card"
   and render the clean, centred verified host logo (or 2-letter monogram badge)
   on a subtle Eureka-branded 1200×675 SVG canvas; log manual_review:no_verified_photo
   so the listing can be reviewed manually.
```

Third-party application/event/form portals (Workday, SharePoint, Qualtrics,
JotForm, Submittable, Typeform, Smapply, Oracle Cloud, SuccessFactors, etc.) are
never treated as the organiser's official domain. TINYFISH_API_KEY enables the
search and managed fetch fallbacks; the pipeline still works without it using
direct HTTP + Playwright.

Tier labels persisted in evidence.detail.mediaTier:
opportunity_og (OG/Twitter/JSON-LD on the official opportunity page),
opportunity_hero (visible img/picture/CSS/rendered hero),
host_homepage (host organisation's website), logo_card (fallback canvas).
image_source keeps the existing enum (og_image, json_ld, content_img,
logo_card, plus legacy stock/monogram/admin_upload for older rows).

## Strict logo extraction (exact browser-tab / site icon)

Always resolve the **real host organisation's official domain first** — never a
third-party form/application portal (Submittable, Typeform, Google Forms,
Microsoft Forms, Eventbrite, SurveyMonkey, Smapply, etc.), aggregator/listing
site (Opportunity Desk, Opportunities Corners, Opportunity Tracker, TripDoc,
SAS CAS, OpenDoors, Your Next Opportunity, …), social network, PDF host or
login/OAuth portal. If stored links are all third-party, a curated
organizer→domain hint is used only after its homepage is verified live and
on-domain; parked/redirected/unknown domains fall to the monogram badge.

Priority order:
1. `<link rel="apple-touch-icon">`, `<link rel="icon">`,
   `<link rel="shortcut icon">`, or `manifest.json` icon directly from the host
   organisation's official page or root domain — highest-resolution valid
   PNG/SVG/ICO (≥128px preferred, ≥48px minimum; never blurry 16/32px favicons
   when a larger icon exists; platform default favicons rejected).
2. Verified favicon endpoint strictly for that host organisation's domain:
   `https://www.google.com/s2/favicons?domain=<host_domain>&sz=128`, else
   `https://icons.duckduckgo.com/ip3/<host_domain>.ico` — the response is
   compared against the service's blank-globe default and rejected if it is a
   generic placeholder.
3. If no verified icon exists, render a clean **2-letter monogram badge**
   (`logo_source: "monogram"`); never guess or attach a wrong logo.

Header/body/footer `<img>` logos, JSON-LD `logo`, sponsor/partner marks and
third-party form/aggregator favicons are never used as the organiser logo.

## Files

| Area | Files |
|---|---|
| Core pipeline | `scraper/media.py` (`MediaResolver`, extraction, quality guards, logo card + monogram badge) |
| Headless render | `scraper/browser.py` (`render_media()` with thread-local Playwright context, images + CSS enabled, lazy-image scroll, highest-res srcset selection; `render()` remains the text-only fallback) |
| Official-site discovery | `scraper/media.py` (`_discover_official_from_source`, `_search_official_context`, `_wordpress_fallback_page`, `_wordpress_media_assets`, Jetpack CDN mirror in `_cached_image`) |
| Scraper integration | `scraper/pipeline.py` (`_resolve_media_sync`), `scraper/enrichment.py` (provenance fields), `scraper/main.py` |
| Cleanup / re-run / proof | `scraper/repair_media.py` (`--dry-run-list`, `--purge --confirm`, `--rerun`, `--verify`) |
| Legacy helpers | `scraper/backfill_media.py`, `scraper/audit_media_quality.py` (updated to the strict sources; stock is retired) |
| Schema | `supabase/migrations/20261230010000_opportunity_media_pipeline.sql` |
| UI | `src/components/OpportunityImage.tsx`, `OrganizerLogo.tsx`, `OpportunityMediaEditor.tsx` |
| Tests | `tests/test_media.py` |

## Database columns + evidence bridge

`opportunities` has: `image_url`, `image_alt`, `image_source`,
`image_attribution`, `image_status`, `image_checked_at`, `image_hash`,
`image_width`, `image_height`, `image_bytes`, `image_format`,
`image_variants`, `image_original_url`, `organizer_logo_url`, `logo_source`.
The same payload is mirrored into `evidence.detail` (camelCase) together with
provenance: `mediaTier`, `logoOriginalUrl`, `logoWidth`, `logoHeight`.

## Commands

```bash
# 1. Dry-run list of stored pictures/logos breaking the strict policy
python scraper/repair_media.py --dry-run-list

# 2. Invalidate the listed legacy stock / wrong logos (requires --confirm)
python scraper/repair_media.py --purge --confirm

# 3. Re-run the strict pipeline on selected real opportunities
python scraper/repair_media.py --rerun --titles "MIT Climate" --featured --recent 8

# 4. Backfill all missing/legacy rows (dry-run first)
python scraper/backfill_media.py --dry-run --limit 10
python scraper/backfill_media.py --concurrency 5
python scraper/backfill_media.py --force --ids id1,id2

# 5. Verify + write Markdown table and self-contained HTML preview
python scraper/repair_media.py --verify --report docs/media-verification-2026-12-30.json \
  --html docs/media-verification-2026-12-30.html

# 6. Normalize opportunity title length (6–7 words ideal, max 10)
python scraper/backfill_titles.py --dry-run
python scraper/backfill_titles.py

# Tests
python -m pytest -q
node --test tests/discovery.test.mjs tests/valueTitle.test.mjs tests/opportunityDetail.test.mjs
```

## Guardrails — mistakes not to repeat

- **Never rely on static HTML alone for cover extraction.** React/Vite/Next/
  Webflow pages can return HTTP 200 with an empty shell (`#root`, `#__next`,
  `#app`, Vite `/assets/index-*.js`). Trigger Playwright whenever static
  extraction finds no valid large image or the SPA-shell detector fires; scroll
  once for lazy images and check `img.complete` before reading the DOM.
- **Never treat a form/application/referral portal as the official domain.**
  Workday, SharePoint, Qualtrics, JotForm, Submittable, Typeform, Smapply,
  Oracle Cloud, SuccessFactors, eRecruit, etc. are blocked from official host
  resolution (`GENERIC_HOSTS` / `_BLOCKED_OFFICIAL_HOSTS`). If a new portal
  appears, add it to both lists, then resolve the real organiser site from the
  aggregator source link / organiser hint / web search.
- **Never use an aggregator article's own image as the opportunity photo.**
  Aggregator pages are only used to discover the outbound official link and
  page text; official media comes from the official page, host homepage, or
  official WordPress media API.
- **Never reintroduce stock photos, web-search images or blank monogram tiles as
  the default cover.** When no valid real official photo passes filtering, store
  `image_source="logo_card"` (verified logo or 2-letter monogram badge on the
  branded SVG canvas) and record `manual_review:no_verified_photo`.
- **Never treat a tiny image/logo/flyer as a hero.** Keep the minimum
  600x315 dimensions, aspect ratio 1.1–2.6, metadata/vision checks and
  duplicate-host filtering; `picture/srcset` must choose the highest-resolution
  variant, not the first or last arbitrary string.
- **Never insert new opportunities with empty media fields.** The scraper runs
  the media pipeline before insert; if rows ever arrive with `image_status =
  missing` / empty `image_source`, run `backfill_media.py` immediately and verify
  counts with `repair_media.py --verify`.
- **Never remove fallback-card padding.** The bottom-left category tab overlaps
  organizer text if `OpportunityImage` loses its `pb-8` clearance; browser-check
  a forced fallback card after touching that component.
- **Never trust `TINYFISH_API_KEY` as guaranteed.** The media fallbacks degrade to
  direct HTTP + Playwright without it; keep timeouts bounded and avoid calling
  managed fetch for every row unless the official host actually fails.
- **Keep title rules in sync** across `scraper/quality.py`,
  `src/lib/valueTitle.ts` and `.opencode/skills/scholarship-vetter/SKILL.md`.
  The target is 6–7 words and the hard cap is 10; run `backfill_titles.py
  --dry-run` after changing the shortener.

## 2026-12-30 SPA + full backfill results (proof)

- Root cause: 276 rows had empty image fields (`image_source` empty,
  `image_status=missing`) and rendered the blue monogram fallback; many were
  JS-only React/Vite SPAs whose static shell contains no `<img>` tags.
- Extractor fixes: SPA-shell detection + Playwright render fallback with lazy
  scroll; highest-resolution `<picture>/srcset` selection; host-domain discovery
  from aggregator source pages, organiser hints, and web search; host homepage +
  `/about` render fallback; WordPress featured-media / media-library and
  Jetpack CDN fallback; expanded portal blocklist.
- First 6 verification cards (Africa AiPreneur, AT Spark Africa, UnLtd,
  UNESCO-UNEVOC, Trust for Sustainable Living, EJS Center/Amujae): 6/6 real
  source photos, original dims 1024–2560px → stored 1200×675 WebP (or native
  capped width).
- Full remaining backfill: **270 processed, 0 failed, 270 updated columns**;
  selected rows now: **179 real source photos**, **91 logo-card fallbacks**,
  **0 monogram cards**.
- Overall DB after run: **503 total rows** → **407 real source photos**
  (293 `content_img`, 107 `og_image`, 5 `json_ld`, 2 `admin_upload`),
  **96 logo-card fallbacks** (57 published / 39 drafts), **0 empty images**.
  The 96 logo-card fallbacks are intentional when no relevant real official
  photo passes validation (common culprits: Workday/SharePoint/Qualtrics/
  JotForm/Oracle portals, bot-protected sites, or only logos/flyers exposed).
- Fallback UI fix: `OpportunityImage` fallback card reserves bottom padding so
  the bottom-left category tab never overlaps organizer text (browser-measured
  gap: 12px on a forced fallback card).
- Title cleanup: `backfill_titles.py` updated 52 titles; all 503 titles are now
  ≤10 words (0 over limit).

## 2026-12-30 repair run (proof)

- Dry-run plan: `docs/media-purge-dryrun-2026-12-30.json` — **423 / 503** rows
  flagged (292 pictures, 263 logos); applied purge: `docs/media-purge-applied-2026-12-30.json`
  (**423** rows, 0 failures). Admin uploads/removed pictures preserved.
- DB after purge: **0 stock covers**, **0 legacy logo sources** remaining;
  276 legacy rows await the same batch re-run (their UI shows the deterministic
  card fallback until processed).
- Re-ran **25** real opportunities including **MIT Climate & Energy Prize**
  (`docs/media-verification-2026-12-30.json` / `.md` / `.html` and full
  provenance log `.log`): 25/25 updated, 107 stored media URLs all HTTP 200
  `image/*`, 0 blank logos, 5 rows flagged `logo_card` for manual review
  (Ruth First — Durham crest card; OIST — bot-protected pages, verified favicon
  card; RIKEN CBS — poster rejected, verified icon card; 1000 YE + FFC — no
  verified official domain, 2-letter monogram cards; DO School admin picture
  preserved, logo fixed).
