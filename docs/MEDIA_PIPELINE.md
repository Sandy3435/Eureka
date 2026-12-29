# Opportunity media pipeline (official pictures, 100% free)

Every opportunity in Eureka gets a crisp, uniform **16:9 card picture** and an
organiser logo wherever one can be retrieved officially — with deterministic
fallbacks so a card never looks blank or shows a broken image.

No paid APIs or image-generation services are used. The pipeline runs on the
free Supabase Storage tier (1 GB storage / 5 GB egress per month) plus Pillow,
`lxml` and the scraper's existing HTTP stack.

## What gets built

```
official page HTML ──► candidate extractor (og:image, twitter:image, JSON-LD,
                        srcset/picture/IMG, apple-touch/manifest/JSON-LD/icon)
        │
        ├─ Tier 1  Official hero ──► validate real pixels + ratio + MIME
        │           smart-crop 16:9 by edge-energy attention map
        │           480/800/1200w WebP (quality 84, never upscaled)
        │           upload → opportunity-media/opportunities/<hash>-<w>.webp
        │
        ├─ Tier 2  Official logo card ──► SVG > apple-touch/manifest/JSON-LD/
        │           header logo > icon ≥128px (>256px preferred) > S2/DDG
        │           sanitize SVG + detect dark/light/opaque theme
        │           1200×675 deterministic brand-matched SVG canvas with the
        │           logo centred (white plate for opaque logos, light canvas for
        │           dark transparent logos, deep canvas for light logos)
        │
        ├─ Tier 3  Free themed stock ──► Pexels if PEXELS_API_KEY is set, else
        │           the free Wikimedia Commons API (no key needed); HD
        │           landscape photos (≥1200×630) matched by category + topic
        │           (happy students, meetings, climate, health, tech, …);
        │           CC0/PD/CC BY/CC BY-SA only; credit stored + shown on image
        │
        └─ Tier 4  Monogram card ──► zero-network deterministic 1200×675 SVG
                    category icon + 2-letter organiser initials (inlined as a
                    data URL when storage is not configured)
```

### Quality / safety rules

- **Official sources only**: media is resolved from the opportunity's official
  application / source host — never aggregator listing pages (Opportunity Desk,
  Opportunities for Africans, Your Next Opportunity, StudentCompetitions, …),
  known flyer/design/social hosts (Canva, Facebook, LinkedIn, Drive, …) or
  generic form/short-link hosts (Google Forms, bit.ly, …).
- **Hero thresholds**: min `600×315`, ideal `≥1200×630`, landscape aspect
  `1.1–2.6`, real dimensions verified with Pillow. Smaller/extreme images are
  rejected as full-bleed banners and route to the logo/monogram fallback.
- **Highest-resolution candidate wins**: all `og:image`/`twitter:image`/JSON-LD
  tags, `srcset`/`<picture>` variants and large content images are compared by
  actual downloaded pixel dimensions (with priority tie-breakers), not filename.
- **No upscaling**: output variants are limited to the cropped source width
  (480/800/1200 standard set + native width below 1200).
- **Smart crop**: `_crop_energy_box()` computes an edge-energy (attention) map
  and slides the 16:9 window over the region with the strongest detail, then
  resizes with Lanczos.
- **Generic image dedup**: an `og:image` matching a site logo candidate, a
  logo-like filename, or already used on another unrelated page of the same host
  is rejected as a site-wide default and routes to the logo card. Host logo/card
  results are cached per domain and reused across opportunities.
- **SSRF / politeness**: every page/image fetch goes through
  `webfetch.is_safe_public_url` (blocks private/loopback/link-local/metadata
  hosts, ports other than 80/443, redirects re-validated), honours `robots.txt`
  for pages, caps redirects at 5 and downloads at 12 MB, uses a browser-like UA
  and strict timeouts. Failures never raise into the scraper.
- **MIME sniffing**: magic bytes decide the real type; HTML/JSON error pages
  served with an image content-type are rejected. SVG is only accepted as a
  logo, and `sanitize_svg()` strips scripts, `foreignObject`, event handlers,
  `javascript:`/`data:`/external `href`, external `url(...)` and `@import`.
- **Responsive UI**: `OpportunityImage` renders `srcset` + `sizes` + explicit
  `width`/`height` (no layout shift), `loading="lazy"` except hero/featured,
  `object-cover` on the 16:9 frame, and falls back to the deterministic
  monogram card on any image error. Stock attribution is rendered on the image.
- **Admin control**: Admin → Opportunities → Edit shows the 16:9 preview (real
  image or live generated fallback), source/status/dimensions/attribution, and
  lets admins upload/replace (auto-cropped to 1200×675 WebP), paste an official
  URL, or delete the picture; logo upload replaces/removes the organiser logo.
  Removed/deleted rows are skipped by backfill (`image_status='removed'`).

## Files

| Area | Files |
|---|---|
| Core pipeline | `scraper/media.py` |
| Scraper integration | `scraper/pipeline.py` (`_resolve_media_sync`, `MEDIA_*` env), `scraper/browser.py` (DOM media extraction for JS pages), `scraper/enrichment.py` (visual metadata + evidence bridge), `scraper/main.py` (columns/fallback insert) |
| CLI / QA | `scraper/backfill_media.py`, `scraper/verify_media.py`, `tests/media_e2e_urls.txt` |
| Schema | `supabase/migrations/20261230010000_opportunity_media_pipeline.sql` |
| UI | `src/components/OpportunityImage.tsx`, `OpportunityCard.tsx`, `OpportunityDetailView.tsx`, `OrganizerLogo.tsx`, `OpportunityMediaEditor.tsx`, `src/lib/opportunityDetail.ts`, `src/lib/mediaStorage.ts`, `src/lib/store.ts`, `src/data/mockData.ts`, `src/pages/AdminPage.tsx` |
| Tests | `tests/test_media.py`, `tests/opportunityMedia.test.mjs` |

## Database columns

`opportunities` gains (idempotent `add column if not exists`):

- `image_url`, `image_alt`, `image_source`, `image_attribution`
- `image_status` (`ready` | `fallback` | `failed` | `missing` | `removed`)
- `image_checked_at`, `image_hash`
- `image_width`, `image_height`, `image_bytes`, `image_format`
- `image_variants` jsonb (`{"480": "...", "800": "...", "1200": "..."}`)
- `image_original_url` (original official asset URL for provenance/dedup)
- `organizer_logo_url`, `logo_source`

The same payload is always mirrored into `evidence.detail` in camelCase, so
the UI and admin editing work **before** the SQL migration is applied. The
migration also creates the public `opportunity-media` bucket (10 MB/file,
WebP/PNG/JPEG/SVG/GIF) and admin-only Storage write policies via
`public.is_admin()`; the scraper creates the public bucket on demand with the
service-role key as well.

## Free resources, env vars, and legal notes

- **Required existing**: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (already
  used by the scraper; also creates/upload the public bucket).
- **Optional**:
  - `MEDIA_ENABLED=1` (set `0` to disable automatic media during scraping)
  - `MEDIA_BUCKET=opportunity-media`
  - `MEDIA_TIMEOUT_S=30`
  - `MEDIA_LOCAL_DIR=public/opportunity-media` + `MEDIA_PUBLIC_BASE=/opportunity-media`
    (local dev/tests instead of Supabase Storage)
  - `MEDIA_STOCK=1` (`0` disables the free stock tier)
  - `PEXELS_API_KEY` (optional free Pexels API key; tried first when present,
    otherwise Wikimedia Commons is used — no key required)
- **Python packages**: `Pillow` added to `scraper/requirements.txt`; all other
  dependencies already existed (`lxml`, `requests`, `beautifulsoup4`, etc.).
  No new npm packages, no paid services, no AI image generation.
- **Attribution / copyright**:
  - Hero/logo assets come from the opportunity's own official website and are
    re-hosted only for editorial opportunity discovery cards, with source
    provenance stored in `image_original_url`. Organiser logos are used as
    identifiers; admins can remove or replace any picture/logo at any time.
  - Stock fallback uses free-licence photos: Pexels when its free key is set,
    otherwise Wikimedia Commons (CC0 / public domain / CC BY / CC BY-SA only;
    NC/ND rejected). Every stock picture stores + displays its credit line
    (`image_attribution`: photographer + licence) and is never reused across
    two opportunities. Requests to Wikimedia APIs are rate-limited with a
    descriptive User-Agent and exponential backoff; curated query results are
    cached per query to avoid repeat calls.
  - SVG uploads from admins are not accepted inline; only sanitized remote SVG
    or PNG/WebP uploads are allowed. Generated SVG cards are self-contained
    (no external references) and safe as `<img>` sources.
  - The pipeline never scrapes or reuses flyers hosted on third-party design or
    social platforms as opportunity pictures.

## Commands

```bash
# Apply the optional media migration in Supabase SQL editor:
#   supabase/migrations/20261230010000_opportunity_media_pipeline.sql

# Preview without uploading/writing anything:
python scraper/backfill_media.py --dry-run --limit 10

# Backfill published rows first, then drafts (admin dashboard):
python scraper/backfill_media.py --published-only --concurrency 6
python scraper/backfill_media.py --concurrency 6

# Replace existing monogram fallback cards with free themed stock photos:
python scraper/backfill_media.py --upgrade-monograms --concurrency 4

# Force reprocess specific rows / all rows:
python scraper/backfill_media.py --force --ids <uuid1>,<uuid2>

# Real-URL end-to-end QA (reports tier, original vs final dimensions, ratio,
# format, bytes, and probes every stored URL for HTTP 200 + image MIME):
python scraper/verify_media.py tests/media_e2e_urls.txt --upload

# Tests:
python -m pytest -q
node --test tests/*.test.mjs
npm run build && npm run lint
```

## Real-URL end-to-end report

Run: `python scraper/verify_media.py tests/media_e2e_urls.txt --upload`
(full JSON: [`docs/media-e2e-report.json`](media-e2e-report.json)).
All 13 stored URLs probed HTTP 200 with an `image/*` content type.

| # | Host | Winning tier / source | Logo source | Original | Final stored | Ratio | Format | Bytes | Stored MIME |
|---|---|---|---|---|---|---|---|---|---|
| 1 | summer.harvard.edu | hero / og_image | svg_logo | 2000×1333 | 1200×675 | 1.778 | webp | 90,798 | image/webp |
| 2 | www.chevening.org | logo_card / logo_card | google_s2 (180px) | 180×180 | 1200×675 | 1.778 | svg | 91,113 | image/svg+xml |
| 3 | www.bath.ac.uk | logo_card / logo_card | svg_logo | 64×64 vector | 1200×675 | 1.778 | svg | 21,785 | image/svg+xml |
| 4 | www.iwu.edu | logo_card / logo_card | json_ld_logo | 512×71 | 1200×675 | 1.778 | svg | 34,697 | image/svg+xml |
| 5 | www.ualberta.ca | hero / content_img | svg_logo | 1101×430 | 764×430 (cropped 16:9) | 1.777 | webp | 27,850 | image/webp |
| 6 | our.unc.edu | logo_card / logo_card | header_logo | 512×159 | 1200×675 | 1.778 | svg | 45,383 | image/svg+xml |
| 7 | www.lse.ac.uk (PDF-only) | logo_card / logo_card | google_s2 (180px) | 180×180 | 1200×675 | 1.778 | svg | 5,073 | image/svg+xml |
| 8 | www.gist.ac.kr (PDF-only) | monogram / monogram | — | — | 1200×675 | 1.778 | svg | 2,459 | image/svg+xml |
| 9 | cmt3.research.microsoft.com (login/JS) | logo_card / logo_card | header_logo | 200×64 | 1200×675 | 1.778 | svg | 9,780 | image/svg+xml |
| 10 | bit.ly (shortener) | monogram / monogram | — | — | 1200×675 | 1.778 | svg | 2,916 | image/svg+xml |
| 11 | www.ox.ac.uk (dead 404) | logo_card / logo_card | google_s2 (256px) | 256×256 | 1200×675 | 1.778 | svg | 43,398 | image/svg+xml |
| 12 | yournextopportunity.org (listing) | monogram / monogram | — | — | 1200×675 | 1.778 | svg | 2,478 | image/svg+xml |
| 13 | www.gvsu.edu | logo_card / logo_card | svg_logo | 1442×283 | 1200×675 | 1.778 | svg | 17,393 | image/svg+xml |

Summary: `hero: 2`, `logo_card: 8`, `monogram: 3`; stored URL checks `13/13`
passed. Notes: Chevening/LSE/Oxford pages were bot-protected/unreachable, so the
official-domain favicon fallback produced a crisp vector logo card; the PDF-only
GIST call, generic shortener and third-party listing produced deterministic
monogram cards (never a broken image or a third-party logo/flyer). The UAlberta
hero was a genuine 1101×430 page image; its 16:9 crop is 764×430, which exceeds
the 600×315 floor and is never upscaled.

## Live catalogue backfill

The existing live catalogue was backfilled through `scraper/backfill_media.py`
(published rows first, then drafts), then all **103 monogram fallbacks were
upgraded to free themed HD stock photos** with `--upgrade-monograms` and
deduped with `--dedupe-stock`; **0 failures**:

- **499 / 499** opportunities have a re-hosted/stored picture (272 published +
  227 drafts); `needs_media` count is **0** and **no monogram-only cards remain**.
- Final picture sources: `content_img` 122, `og_image` 104, `json_ld` 4 (230
  verified official heroes, status `ready`), `logo_card` 166 (official logo
  cards, status `fallback`), `stock` 103 (free Wikimedia Commons HD photos,
  status `ready`; **103 unique photos**, one per opportunity, each with a
  stored + displayed photographer/licence credit).
- Stock quality guard: photos must be landscape ≥1200×630, allowed free
  licences only (CC0/PD/CC BY/CC BY-SA; NC/ND rejected), colourful (B&W/archival
  and flat images rejected); the first pass identified 18 archival B&W images
  which were replaced with colour photos, leaving **0 low-saturation** stock
  images. Attribution is present on 103/103 stock rows.
- **485 / 485** unique stored picture URLs probed `HTTP 200` with an `image/*`
  MIME type; **0** legacy/unmanaged third-party hotlinks remain.
- The dedicated columns and public bucket are live (`image_source`,
  `image_attribution`, etc. are populated); run
  `20261230000000_opportunity_detail_content.sql` /
  `20261230010000_opportunity_media_pipeline.sql` if you recreate the database
  to get the columns and browser-side admin Storage upload policies.

Visual QA (Playwright): public `/opportunities` cards show uniform 16:9 frames
(`1.778` ratio) with `srcset` loaded and zero broken images/console errors;
each card shows the **host organisation's logo chip beside its name** (initials
fallback when no logo ≥48px is available) and no generic category icon; Admin →
Opportunities → Edit previews the picture + logo in the 16:9 frame and delete →
fallback → upload (1200×675 WebP) → logo removal all worked without errors.
