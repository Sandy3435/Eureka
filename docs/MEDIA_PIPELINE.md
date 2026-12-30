# Opportunity media pipeline (strict real-source policy)

Every opportunity in Eureka gets a crisp 16:9 cover picture and the host
organisation's **exact browser-tab/site icon** (or a clean 2-letter monogram
badge). No paid APIs, no AI image generation, and **no stock-photo or
web-search fallback**. Storage is the free Supabase Storage tier
(`opportunity-media` bucket) or a local public directory.

## Strict cover cascade

```
1. Official opportunity page (full render, not just static HTML)
   ├─ og:image / twitter:image / JSON-LD image first
   ├─ visible hero/banner <img>, <picture>/srcset (highest-res variant),
   │  <video poster>, and CSS background-image banners above the fold
   └─ if static HTTP finds zero valid large images (React / Next.js / Webflow /
      Cloudflare-protected pages), render the page with headless Chromium
      (Playwright; images + CSS enabled) and extract the rendered DOM media
2. Host organisation's official homepage (+ up to 2 internal pages such as
   /about or /programs) when the opportunity page has no valid photo
3. Strict quality filter (reject junk):
   - banners < 600px wide or < 315px tall; extreme aspect ratio outside 1.1–2.6
   - 1x1 tracking pixels, tiny thumbnails, transparent graphics
   - sponsor/partner/funder logos, header/footer/social icons, share cards
   - flyers/posters/text-heavy graphics, flat illustrations, app-promo cards
   - stock-photo filenames embedded on pages, duplicate site-wide defaults
   - never upscaled (480/800/1200w WebP variants capped at the source width)
4. NO rubbish fallback:
   If steps 1–2 produce zero valid photos from the opportunity page OR the host
   org's website, do NOT use stock/web search. Store `image_source: "logo_card"`
   and render the clean, centred verified host logo (or 2-letter monogram badge)
   on a subtle Eureka-branded 1200×675 SVG canvas; log `manual_review:no_verified_photo`
   so the listing can be reviewed manually.
```

Tier labels persisted in `evidence.detail.mediaTier`:
`opportunity_og` (OG/Twitter/JSON-LD on the official opportunity page),
`opportunity_hero` (visible img/picture/CSS/rendered hero),
`host_homepage` (host organisation's website), `logo_card` (fallback canvas).
`image_source` keeps the existing enum (`og_image`, `json_ld`, `content_img`,
`logo_card`, plus legacy `stock`/`monogram`/`admin_upload` for older rows).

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
| Headless render | `scraper/browser.py` (`render_media()` with thread-local Playwright context, images + CSS enabled; `render()` remains the text-only fallback) |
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

# 4. Verify + write Markdown table and self-contained HTML preview
python scraper/repair_media.py --verify --report docs/media-verification-2026-12-30.json \
  --html docs/media-verification-2026-12-30.html

# Tests
python -m pytest -q
```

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
