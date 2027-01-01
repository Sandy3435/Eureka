# Eureka opportunity scraper (scaled pipeline)

Discovers, vets and inserts scholarship/fellowship/internship/competition
opportunities into Supabase. High-confidence rows are auto-published after the
verification gates pass; everything else lands as a draft for admin review.
Opportunities and info sessions still map 1:1 to the existing `opportunities`
and `info_sessions` schemas and follow `.opencode/skills/scholarship-vetter/SKILL.md`.

> Operations, architecture and the runbook live in
> [`docs/HANDOVER.md`](../docs/HANDOVER.md).

## Pipeline

```
discover (cheap HTTP/API/RSS/sitemap) -> dedup -> scrape_candidates queue
vet      (queue -> async fetch -> dedup -> batch LLM 5-10/call -> gates -> Supabase)
audit    (separate Groq second-brain batch pass -> publish drafts that still pass)
```

Discovery and vetting are separate modes, so cheap ingestion never waits on LLM
rate limits. Source state (`last_checked_at`, `etag`, `last_modified`,
`next_check_at`, cursor, metrics) replaces the old 12-hour rotation slot.

### Adapters (`scraper/adapters/`)

Each platform declares its best ingestion method in `scraper/platforms.json`;
legacy `feeds.txt`, `sitemaps.txt` and `sources.txt` are merged automatically
(hosts already covered by a WordPress platform are skipped to avoid duplicates).

| Adapter | What it does | Cost / request pattern |
|---|---|---|
| `wordpress` | `GET /wp-json/wp/v2/posts?per_page=100&_fields=...`, paginates, resolves category slugs, extracts the official application link embedded in post content | one JSON request per 50–100 posts (no HTML scraping) |
| `json_api` | Public JSON/XHR endpoint (`GET` or `POST` JSON body) with pagination + field mappings; also supports `next_data` (`__NEXT_DATA__`) and `jsonld` | Yoma: `POST https://api.yoma.world/api/v3/opportunity/search` `{pageNumber,pageSize:100,publishedStates}` -> 100 structured items/request |
| `sitemap` | Parses `sitemap_index.xml` + `post-sitemap*.xml` with `lastmod` filtering and funding-slug scoring | conditional GET; 304 skips work |
| `rss` | Feedparser on conditional GET, resolves embedded official links without extra fetches | one request per feed |
| `html` | Listing/watch pages; optional `needs_js` Playwright fallback (shared browser context, blocks images/fonts/CSS/analytics) | last resort |

WordPress-based aggregators configured in `platforms.json`: Opportunity Desk,
Opportunities for Africans, Scholars4Dev, AfterSchoolAfrica, OYAOP,
ScholarshipRoar, Opportunities Corners, GreatYOP, Opportunities for Youth,
Opportunities Circle, Global South Opportunities. Yoma uses its public search
API. Add a new platform with a config block — see the disabled template
`api:example-next-data-platform` (supports `next_data` / `jsonld` / `json`).

### AI layer (`scraper/ai_vetter.py`)

* **Decoupled throttles:** Gemini and Groq have separate rate limiters
  (`GEMINI_THROTTLE_SECONDS`, `GROQ_THROTTLE_SECONDS`).
* **Per-model cooldowns:** a 429/503 cools only that model down
  (`COOLDOWN_BASE_SECONDS=60`, exponential, capped at `COOLDOWN_MAX_SECONDS`);
  models are never permanently deleted from the chain and a provider is never
  disabled for the whole run. Invalid/retired model IDs cool down for an hour.
* **Batching:** `VET_BATCH_SIZE=5` (up to 10) pre-filtered pages per LLM call
  returning a JSON array; a batch that fails validation falls back to
  single-item extraction. Both providers receive the compact prompt
  (`COMPACT_SKILL`, synced with `SKILL.md`), not the full 4k-token file.
* **Smart text:** `content.prepare_page_text` strips HTML/nav boilerplate and
  keeps deadline / eligibility / fee / funding / apply paragraphs within the
  character budget instead of a naive `[:3000]` slice. WordPress/API adapters
  supply already-clean article text in the queue, so many batches skip page
  fetches entirely (`pages_from_stored`).
* **Deadline math:** `days_left` is always computed in Python from
  `deadline_date`; the model is told not to output it.
* **Two-tier auto-publish rule (2026-12-30):** fresh vetting runs website health
  (retry), homepage/footer/contact social verification and cancellation checks
  (`site_checks.py`), then `quality.assess_publication_flags`:
  - **Hard flags (1 holds Draft):** `upfront_payment_required`,
    `broken_or_missing_website`, `possible_cancellation`.
  - **Soft flags (3+ hold Draft; 1-2 stored as `soft_flags` metadata only):**
    `no_track_record`, `no_social_media`, `unaffiliated_org`.
  - **0 hard + 0-2 soft → auto-publish live**; anything held stores exact
    `draft_reasons` + one-line explanation in `evidence.review`; past deadline →
    `expired` (never delete stale drafts).
  Clean rows publish immediately (batch audit no longer force-drafts them);
  `AUDIT_MODE=hot/off` remain optional. Eligibility/funding policy exclusions still
  hold; unverified legacy `full_ride` claims are corrected to `false` on publish.
  Admin shows trigger badges, explanations, cancellation snippet/source, Publish /
  Archive and Bulk Publish Selected.
* **Re-evaluate existing drafts:** dry-run then apply with
  `python scraper/reevaluate_drafts.py --dry-run` and
  `python scraper/reevaluate_drafts.py --apply`. Optional active-row cancellation
  sweep: `python scraper/reevaluate_drafts.py --scope published --cancellation-only --dry-run`.
  Daily `recheck.py` also checks active rows for cancellations and expiry.

### Accessibility screening, funding adequacy and deep official extraction (2026-12-30)

* **Eligibility/accessibility screening** (`quality.screen_eligibility`): parses eligibility/FAQ/application text (not just the title) for nationality/country/region, education level, age, gender, fields, GPA, current enrolment, professional/research experience, international acceptance, programme/organisation membership and other limits. It distinguishes `suitable` (broad international/African pool), `restricted_acceptable` (specific but acceptable restrictions), `excluded` (exclusively enrolled students/staff/alumni/members of one named institution/organisation, internal university-only competitions, or staff/postdoc-only roles) and `unclear`. Excluded rows are rejected with `INELIGIBLE_RESTRICTED`; unclear eligibility stays a **draft** for review (never auto-published as broadly accessible). University-hosted opportunities open to external applicants remain eligible.
* **Scholarship funding adequacy** (`quality.assess_funding`): classifies `funding_level` (`full` / `full_tuition` / `most` / `partial` / `none` / `unclear`). For `Scholarship` only, modest partial awards (small tuition discounts/percent waivers, fixed token amounts toward expensive degrees, stipend-only support) are rejected with `INSUFFICIENT_FUNDING`. Full-ride, full-tuition even without flights, full tuition plus extra benefits, and scholarships covering most major expenses remain eligible. Non-Scholarship categories (fellowships, internships, grants, conferences, competitions, exchanges, awards, workshops, volunteer) are not excluded by this funding gate.
* **Deep official-source pass** (`scraper/deep_extract.py`): after the official application link is confirmed, follows up to `DEEP_EXTRACT_PAGES` (default 4) relevant official sub-pages linked from the opportunity (FAQ, eligibility, how-to-apply/application, dates, benefits/funding, programme/about) with Playwright fallback for thin JS pages. It merges the text with source markers, extracts contact emails from forms/pages, records provenance in `evidence.sources`, re-verifies evidence and screening against all official sources, and runs a focused extraction pass (`DETAIL_SYSTEM_PROMPT`) for About (90–160 words), detailed benefit sentences (max 8), activities distinguishing `Application:` requirements from `After selection:` activities (max 8), all key dates chronologically with `approximate` flags, supplementary notes/contact sentence (max 8) and screening fields. Nothing is invented; failures fall back to the candidate page.
* **Complete-sentence cleaning** (`enrichment.py`): drops headings/truncated fragments (`Note: upcoming info`, dangling conjunctions, ellipses, colon endings), deduplicates items, preserves approximate key dates, adds the official contact email sentence to Notes, and raises detail limits to about 160 words / 8 benefits / 8 activities / 8 notes / 12 dates.
* **Existing catalogue audit/reprocess** (`scraper/backfill_quality.py`): audits all existing rows, unpublishes (never deletes) institution-restricted/insufficient-funding rows with reasons saved in `evidence.eligibility_screen` and `evidence.funding_assessment`, and optionally reprocesses shallow existing records through the deep official-source extractor. When AI is enabled it classifies funding/eligibility from the full official text **before** any unpublish decision.

### Dedup before fetch and before LLM

* Canonical URL (tracking params/fragments/trailing slash normalised)
* Native external ID (WordPress post ID, Yoma ID, RSS guid)
* Normalised title + strict fuzzy title match with organizer-conflict protection
* Programme-series key (`quality.normalize_program_key`)

Discovery dedups before full pages are fetched; vetting dedups again after
fetch and after extraction (`db_index` + fresh `db_has_duplicate` check +
unique `dedup_key`/`program_key`). Most WordPress/Yoma candidates already carry
structured text so no extra page fetch is needed.

## Commands

```bash
pip install -r scraper/requirements.txt
python -m playwright install chromium   # only needed for needs_js/fallback sites

# Full split pipeline (discover + vet)
python scraper/main.py --mode all --limit 100 --max-seconds 1800

# Run stages independently (recommended for scheduled jobs)
python scraper/main.py --mode discover --max-seconds 420
python scraper/main.py --mode vet --limit 150 --max-seconds 1800
python scraper/main.py --mode audit --limit 200 --max-seconds 900
python scraper/main.py --mode audit --reconsider-drafts --limit 500 --max-seconds 900

# Filter one platform while testing
python scraper/main.py --mode discover --source yoma --no-search --dry-run
python scraper/main.py --mode all --source wp:opportunitydesk --no-search --limit 5 --dry-run

# Audit/reprocess the existing catalogue with accessibility/funding gates + deep extraction
python scraper/backfill_quality.py --dry-run --local-only --published-only
python scraper/backfill_quality.py --dry-run --limit 5 --details --force-details
python scraper/backfill_quality.py --apply --published-only --details --concurrency 6
python scraper/backfill_quality.py --apply --ids <id1>,<id2> --details --force-details
```

Useful flags: `--dry-run`, `--source <substring>` (repeatable), `--no-search`,
`--force-sources`, `--ignore-queue`, `--platforms-file`, `--discover-only`,
`--vet-only`, `--audit-only`.

## Dry-run verification (no production writes)

`--dry-run` reads existing rows for dedup and runs the full fetch/AI/gate logic,
but writes **nothing**: no cleanup, no `scrape_candidates` upserts/marks, no
`opportunities`/`info_sessions` inserts, no `scrape_runs`, no source-state
updates, no alerts.

```bash
# 1) Discovery only: cheap, no AI keys needed
python scraper/main.py --mode discover --dry-run --no-search --force-sources --max-seconds 120

# 2) End-to-end discovery + batched AI vet on one source
python scraper/main.py --mode all --dry-run --source wp:opportunitydesk --no-search --limit 5 --ignore-queue --max-seconds 180

# 3) Vet existing queue only
python scraper/main.py --mode vet --dry-run --limit 20 --max-seconds 300
```

Every run ends with a human summary and machine-readable lines:

```
RUN_STATUS {"status":"ok","mode":"all","dry_run":true,"discovered":150,"deduped":14,
 "enqueued":136,"vetted":5,"approved":3,"rejected":2,"published":0,"drafts":3,
 "elapsed_s":22.02,"stop_reason":"target_reached",
 "rejected_by_stage":{"WRONG_LEVEL":2},"per_source":{...}}
SOURCE_METRICS {"wp:opportunitydesk":{"fetched":200,"new_after_dedup":136,
 "deduped":14,"approved":3,"rejected":2,"errors":0}}
```

Key throughput fields: `discovered`, `deduped`, `vetted`, `approved`,
`rejected`, `elapsed_s`, plus per-source `fetched`, `new_after_dedup`,
`approved`, `rejected`, `errors`. `vetted = approved + rejected` (excluding
pre-vet dedup/hub/error skips, which have their own counters).

## Database setup

Apply the existing scraper migrations in order, then the scaling migration:

```sql
-- supabase/migrations/20261207000000_security_hardening.sql
-- supabase/migrations/20261201000000_opportunity_dedup_key.sql
-- supabase/migrations/20261201010000_scrape_runs.sql
-- supabase/migrations/20261226000000_scraper_pipeline_v2.sql
-- supabase/migrations/20261227000000_automation_analytics.sql
-- supabase/migrations/20261228000000_scraper_scaling.sql   <-- new: queue columns + scraper_sources state
```

The new migration only extends `scrape_candidates` and adds `scraper_sources`;
it does **not** change `opportunities` or `info_sessions`. Without it the
scraper still runs in compatibility mode using the original v2 columns and a
local JSON state file (`scraper/.state/sources.json`, gitignored).

```bash
python scraper/backfill_dedup.py     # fills dedup_key + program_key, reports dupes
python scraper/audit_catalog.py      # read-only quality audit of live catalogue
```

## Opportunity pictures (`scraper/media.py`)

Every newly inserted opportunity automatically gets its picture before insert
(non-fatal, bounded by `MEDIA_TIMEOUT_S`, default 30s). The pipeline is strict
real-source only: no paid APIs, no stock photos and no web-search images.

1. **Official opportunity page** - static `og:image` / `twitter:image` / JSON-LD
   `image` / visible hero `<img>` / highest-resolution `<picture>/<source>/srcset`
   / CSS background banners. Junk (pixels, icons, placeholders, third-party flyer
   hosts, listing sites), tiny images (<600x315), extreme ratios (outside 1.1-2.6),
   text-heavy graphics, flyers, announcement cards and duplicate site-wide
   defaults are rejected. Reality-checked via Pillow and smart-cropped to 16:9;
   stored as 480/800/1200w WebP (never upscaled).
2. **Playwright SPA/JS fallback** - whenever static HTML has no valid large image
   or looks like an SPA shell (`#root`, `#__next`, `#app`, Vite `/assets/index-*.js`),
   headless Chromium renders the page, waits for network/idle, scrolls once to
   trigger lazy images, waits for `img.complete`, then extracts rendered
   `<img>/picture/srcset`, computed CSS `background-image` URLs and JS-injected
   meta images.
3. **Host organisation fallback** - if the specific opportunity URL still yields
   nothing, the resolver finds the real organiser site from aggregator source
   links, curated organiser hints, or TinyFish web search; then inspects the
   root homepage and renders homepage + `/about` with Playwright. Blocked
   WordPress sites fall back to the official WP featured-media/media-library
   endpoint; downloads use the official Jetpack `i0.wp.com` CDN mirror when the
   origin drops connections.
4. **Logo card fallback** - no stock/web-search fallback. Store
   `image_source: "logo_card"` with the verified host icon/logo (or a clean
   2-letter monogram badge) on a Eureka-branded 1200x675 SVG canvas and log
   `manual_review:no_verified_photo`.
5. **Strict logo extraction** - exact browser-tab/site icon from the host
   organisation's official domain; never a form portal (Workday, SharePoint,
   Qualtrics, JotForm, Submittable, Typeform, Smapply, Oracle Cloud, etc.),
   aggregator, social network, or the wrong logo.

Tier labels persisted in `evidence.detail.mediaTier`: `opportunity_og`,
`opportunity_hero`, `host_homepage`, `logo_card`.

### 2026-12-30 status

- Empty monogram/missing-image cards: **276 → 0**.
- DB after full backfill: **503 rows**, **407 real source photos**, **96 logo-card
  fallbacks** (57 published / 39 drafts), **0 missing image URLs**.
- Verification targets fixed first: Africa AiPreneur (host homepage), AT Spark
  Africa (official page), UnLtd (host homepage), UNESCO-UNEVOC (official page),
  Trust for Sustainable Living (official page), EJS Center/Amujae (WP media API
  + official CDN fallback).

```bash
python scraper/backfill_media.py --dry-run --limit 10             # preview only
python scraper/backfill_media.py --concurrency 5                  # backfill missing/legacy rows
python scraper/backfill_media.py --force --ids id1,id2            # reprocess specific rows
python scraper/repair_media.py --dry-run-list                     # audit stored media provenance
python scraper/repair_media.py --verify --report docs/media-verification-2026-12-30.json
python scraper/verify_media.py tests/media_e2e_urls.txt --upload  # real-URL E2E report
```

`backfill_media.py` skips rows with a verified managed picture, admin uploads
and rows an admin deleted (`image_status='removed'`); legacy hotlinks
(`official`/`listing`/unverified external URLs) are upgraded by default.
Apply `supabase/migrations/20261230010000_opportunity_media_pipeline.sql` for
the dedicated columns + bucket RLS admin upload policies (the pipeline also
creates the public bucket on demand with the service key).

## Opportunity titles

`quality.format_value_led_title` leads each title with its known funding value
(`Fully Funded` or an ISO-currency amount such as `Up to 10,000 USD`) and then
applies a deterministic shortener: **6-7 words preferred, never more than 10
words**. It drops long parenthetical expansions/subtitles, trailing years/cycle
ordinals and secondary clauses at clean boundaries, and never leaves dangling
connectors. The same rule lives in the frontend mirror
(`src/lib/valueTitle.ts`) and the vetting prompt; apply to existing rows with:

```bash
python scraper/backfill_titles.py --dry-run
python scraper/backfill_titles.py
```

## Scheduling (`.github/workflows/`)

* `discover.yml` — hourly at `:05` (`--mode discover --max-seconds 420`)
* `vet.yml` — hourly at `:25` (`--mode vet --limit 150 --max-seconds 1800`)
* `audit.yml` — every 3 hours at `:40` (`--mode audit --limit 200 --max-seconds 900`)
* `scrape.yml` — manual all-in-one fallback (`--mode all --limit 100`)
* `recheck.yml` — daily expiry/link/rolling recheck (unchanged)
* `followups.yml` — daily sprint follow-ups (unchanged)

## Environment variables

```
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
GEMINI_API_KEY=
GROQ_API_KEY=
TINYFISH_API_KEY=
CONTEXT_API_KEY=

GEMINI_MODEL=gemini-3.5-flash-lite       # verified 2026-12: 3.5-flash-lite / 3.1-flash-lite / 3.8-flash
GROQ_MODEL=qwen/qwen3.8-27b              # fallback chain: openai/gpt-oss-120b, openai/gpt-oss-20b

VET_BATCH_SIZE=5                         # 5-10 pages per LLM call
VET_BATCH_ITEM_CHARS=3500
VET_SINGLE_ITEM_CHARS=9000
GROQ_BATCH_SIZE=2
GROQ_ITEM_CHARS=2200
AUDIT_BATCH_SIZE=3
AUDIT_ITEM_CHARS=2600
AUDIT_MODE=batch                         # batch | hot | off
DEEP_EXTRACT_ENABLED=1                   # follow official FAQ/programme/application pages
DEEP_EXTRACT_PAGES=4                     # max official sub-pages + application link
DEEP_EXTRACT_AI=1                        # focused LLM extraction from consolidated official text
DEEP_EXTRACT_TIMEOUT_S=45
DEEP_PAGE_CHARS=14000
DEEP_COMBINED_CHARS=36000
GEMINI_THROTTLE_SECONDS=6
GROQ_THROTTLE_SECONDS=8
COOLDOWN_BASE_SECONDS=60
COOLDOWN_MAX_SECONDS=900

MAX_RUN_SECONDS=900
DISCOVERY_MAX_SECONDS=300
VET_MAX_SECONDS=900
MAX_NEW_CANDIDATES=1500
MAX_SOURCES_PER_RUN=80
MAX_QUERIES_PER_RUN=60
MAX_SITEMAPS_PER_RUN=20
MAX_SITEMAP_URLS=200
MAX_FEED_ENTRIES=100
MAX_WP_ITEMS_PER_SOURCE=200
MAX_API_ITEMS_PER_SOURCE=300
MAX_QUEUE_LOAD=600
VET_CANDIDATE_CAP=                               # default max(300, limit*4)
DOMAIN_CONCURRENCY=3
DOMAIN_MIN_DELAY=0.35
ENABLE_MANAGED_FALLBACK=1                 # Jina/TinyFish/Context/Playwright fallback in vet
LOCAL_FETCH=1
AUTO_PUBLISH=1
AUTO_PUBLISH_MIN_MATCH=75
ALERT_WEBHOOK_URL=

# Media pipeline (defaults work with SUPABASE_* above; stock/web-search is retired)
MEDIA_ENABLED=1
MEDIA_BUCKET=opportunity-media
MEDIA_TIMEOUT_S=30
MEDIA_HEADLESS=1                           # allow Playwright SPA/host render fallback
MEDIA_VISION=1                             # Gemini vision relevance check when GEMINI_API_KEY is set
# MEDIA_LOCAL_DIR=public/opportunity-media
# MEDIA_PUBLIC_BASE=/opportunity-media
# MEDIA_VISION_CACHE=scraper/.state/media_vision_cache.json
```

Media host discovery also uses `TINYFISH_API_KEY` when available (web search for
the organiser's real domain, and managed fetch for bot-protected WordPress/WP
JSON fallbacks). Do not add `MEDIA_STOCK`, Pexels/Wikimedia stock, or
web-search image providers back into the cover pipeline: the fallback is a
verified `logo_card`, never stock imagery.

## Guardrails — do not repeat these mistakes

- Never approve institution-restricted opportunities (exclusively current students/staff/alumni/members of one specific university/college/organisation, internal university competitions). University-hosted opportunities open to external applicants remain eligible — do not confuse hosting with restricting.
- Never approve modest partial Scholarships (small tuition discounts/percent waivers, fixed token amounts toward expensive degrees, stipend-only) that leave low-income students unable to afford the programme. Full tuition even without flights, full rides and most-major-expense coverage stay eligible. Apply this gate to Scholarships only.
- Never auto-publish unclear eligibility as broadly accessible — hold as draft with the missing criteria noted; never use vague "students and young professionals can apply" when the organiser states specifics.
- Never rely on one listing paragraph: follow official programme/FAQ/application pages, consolidate without duplication, keep the official application link and record source provenance; never treat aggregator listings as authoritative or invent benefits/dates/costs/emails.
- Never display broken fragments ("Note: upcoming info", headings, dangling conjunctions, trailing ellipses). Complete from source or omit.
- Keep the vetting rules/schema/limits in sync across `quality.py`, `enrichment.py`, `deep_extract.py`, `ai_vetter.py`, `.opencode/skills/scholarship-vetter/SKILL.md`, `src/lib/opportunityDetail.ts` and docs (About 90–160 words, 8-item caps, activities prefixes, approximate key dates, notes contact sentence).
- Never run bulk `backfill_quality.py --apply` without first previewing (`--dry-run`) and ensuring AI classification runs before unpublish decisions; when AI is disabled, only clear deterministic exclusions are applied. Never delete rows — set `published = false` and keep saved items/sprints/foreign keys intact.

## Fetch safety

Every HTTP hop is checked before it leaves the runner: only `http(s)`, only
ports 80/443, only public IPs (loopback/RFC1918/link-local/metadata/private
hostnames rejected, including redirects). `robots.txt` is honoured with a
per-origin cache. Async discovery uses per-domain concurrency limits and
jittered delays; Playwright is reused via one shared context with images,
fonts, stylesheets and analytics blocked.

## Tests

```bash
pip install -r scraper/requirements-dev.txt
python -m pytest -q
```

CI runs the offline suite on every push (`.github/workflows/tests.yml`).
