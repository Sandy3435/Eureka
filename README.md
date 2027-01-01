# Eureka

A mobile-first college-admissions platform for students, mentors, and administrators. Eureka helps students discover and track scholarships, fly-in programs, and summer research opportunities, complete structured learning pathways, join accountability sprints, book mentor services, and keep up with live info sessions.

## Stack

- **React 19 + TypeScript + Vite**
- **Tailwind CSS v4** (design tokens in `src/index.css`)
- **React Router v7**
- **Supabase** (Auth + PostgREST) with a localStorage fallback for demos

## Brand

- Primary: Eureka blue `#0061EF`, with black and white neutrals.
- Font: Poppins.
- Logo: a lightbulb mark + "Eureka" wordmark (`src/components/Logo.tsx`, `public/eureka-logo.png`).

## Getting started

```bash
npm install
npm run dev
```

Create a `.env` file (copy `.env.example` if present) with your Supabase project keys:

```env
VITE_SUPABASE_URL=https://your-project.supabase.co
VITE_SUPABASE_ANON_KEY=your-anon-key
```

If these are absent locally the app runs in mock mode using `localStorage`.

### Deploying to Vercel

Set **both** variables in the Vercel project (Settings → Environment Variables,
Production **and** Preview):

```env
VITE_SUPABASE_URL=https://your-project.supabase.co
VITE_SUPABASE_ANON_KEY=your-anon-key
```

Vite bakes them in at build time, so **redeploy after changing them**. A
production build with no Supabase now shows a clear setup screen instead of
starting a demo. That old silent fallback was why a real login could report “No
account found with that email.” For an intentional offline demo only, set
`VITE_ALLOW_MOCK_MODE=true`.

## Database setup

Run these in the Supabase SQL editor, in order:

1. `supabase/schema.sql` — base tables and RLS.
2. `supabase/fix_rls.sql` — profiles policies, signup backfill, access-code plumbing.
3. `supabase/v1_schema.sql` — Version 1.0 columns, platform tables, and policies.
4. `supabase/migrations/20261207000000_security_hardening.sql` — role protection, hashed access codes, scoped RLS, sprint capacity, notification triggers.
5. `supabase/migrations/20261216000000_sprint_workspace.sql` — sprint applications/selection schema, milestones & deliverables tables, outcomes, winning samples, profile age/gender fields, RLS policies.
6. Run each function file (one small query each, in order):
   - `supabase/migrations/20261216000100_fn_enrollment_counts.sql`
   - `supabase/migrations/20261216000110_fn_sprint_capacity.sql`
   - `supabase/migrations/20261216000120_fn_protect_enrollment.sql`
   - `supabase/migrations/20261216000130_fn_sprint_notify.sql`
   - `supabase/migrations/20261216000140_fn_booking_notify.sql`
   - `supabase/migrations/20261216000150_fn_outcome_followups.sql`
7. `supabase/migrations/20261216000200_sprint_direct_join.sql` — allows direct sprint joining while application approval is disabled.
8. `supabase/migrations/20261226000000_scraper_pipeline_v2.sql` — durable candidate queue/rejection memory, programme-series keys, deadline status, verbatim evidence and source provenance on opportunities.
9. `supabase/migrations/20261227000000_automation_analytics.sql` — `next_recheck_at` recheck scheduling and public `analytics_events` (view/save/apply/search) for automated review and ranking.
10. `supabase/migrations/20261229000000_featured_opportunities.sql` — adds `featured` boolean to opportunities for admin-selected featured status (partial index, no new RLS policy).
11. `supabase/migrations/20261230000000_opportunity_detail_content.sql` — adds structured detail columns (`about`, `benefits`, `activities`, `key_dates`, `notes`, `contact_email`) and official media fields (`image_url`, `image_alt`, `image_source`, `organizer_logo_url`) used by the redesigned opportunity detail page. Until this migration runs, the scraper and backfill scripts store the same payload in `evidence.detail`. After applying it, run `python scraper/backfill_detail.py` (official images + deterministic detail) and optionally `python scraper/backfill_ai_detail.py` (LLM-extracted activities, key dates and notes).
12. `supabase/migrations/20261230010000_opportunity_media_pipeline.sql` — adds visual metadata columns (`image_attribution`, `image_status`, `image_checked_at`, `image_hash`, `image_width`, `image_height`, `image_bytes`, `image_format`, `image_variants`, `image_original_url`, `logo_source`) and creates the public `opportunity-media` Storage bucket with admin-write policies. The scraper and `scraper/backfill_media.py` also mirror the payload into `evidence.detail`, so the app works before this migration is applied. See [`docs/MEDIA_PIPELINE.md`](docs/MEDIA_PIPELINE.md).
13. `supabase/migrations/20261230020000_performance_and_accessibility.sql` — additive indexes backing the light published-list projection, homepage preview, closing-soon/featured sections, admin ordering, saved items and recheck schedule. Apply after the data/quality backfill; no table or RLS change.

After applying migrations, audit/reprocess existing opportunities with the upgraded accessibility, funding and deep-extraction rules:

```bash
python scraper/backfill_quality.py --dry-run --local-only   # offline audit preview (no writes/network)
python scraper/backfill_quality.py --dry-run --limit 20     # fetch official pages + preview screening
python scraper/backfill_quality.py --apply --published-only --details --concurrency 6
```

`backfill_quality.py` never deletes rows: excluded/violating opportunities are unpublished (`published = false`) so saved opportunities/sprints/foreign keys remain intact, and every decision is recorded under `evidence.eligibility_screen` / `evidence.funding_assessment`.

The first three are idempotent. The security migration is also idempotent and is **required**: it closes the old self-admin path and replaces plaintext access codes. The sprint workspace schema and function files are required for the guided sprint flow.

Then apply the scraper migrations if you run the scraper:

```bash
# supabase/migrations/20261201000000_opportunity_dedup_key.sql
# supabase/migrations/20261201010000_scrape_runs.sql
# supabase/migrations/20261226000000_scraper_pipeline_v2.sql   # required for queue/evidence gates
# supabase/migrations/20261227000000_automation_analytics.sql  # recheck schedule + analytics events
python scraper/backfill_dedup.py     # fills dedup_key + program_key and reports series duplicates
python scraper/audit_catalog.py      # read-only catalogue quality audit

# Opportunity pictures: strict real-source pipeline (official page/Playwright -> host homepage -> logo card)
python scraper/backfill_media.py --dry-run --limit 10                 # preview, uploads/writes nothing
python scraper/backfill_media.py --published-only --concurrency 6     # backfill published rows
python scraper/backfill_media.py --concurrency 6                      # also drafts (admin dashboard)
python scraper/repair_media.py --verify                               # verify stored media provenance
python scraper/verify_media.py tests/media_e2e_urls.txt --upload      # real-URL E2E report

# Titles: funding-value prefix + 6-7 word target, hard cap 10 words
python scraper/backfill_titles.py --dry-run
python scraper/backfill_titles.py
```

Automation: `.github/workflows/scrape.yml` runs discovery/vetting twice daily and `.github/workflows/recheck.yml` runs `python scraper/recheck.py` daily (deadline expiry, dead-link takedown, rolling-cycle weekly re-verification).

Until `20261226000000_scraper_pipeline_v2.sql` is applied, the scraper still runs in compatibility mode but loses the durable queue, rejection memory and evidence columns.

## Roles & access codes

| Role | How to obtain |
| --- | --- |
| Student | Default on sign-up |
| Mentor | Promoted by an admin, or redeems a privately issued mentor code |
| Admin | Promoted by an admin, or redeems a privately issued admin code |

Access codes are **never committed to the repository or printed in the app**. They are stored as SHA-256 hashes in `public.access_codes`; create one privately in the Supabase SQL editor using the snippet in the security migration, share the plaintext once, and let the user redeem it on their profile. Role is the source of truth on `profiles.role` and drives navigation, route guards, and database RLS.

The old `EUREKA-ADMIN-2026` / `EUREKA-MENTOR-2026` codes have been retired. After applying the security migration, only hashed codes in `access_codes` work.

## Feature map

- **Public landing** — signed-out visitors get a marketing page at `/` with this order: white photographic hero → statement band → live catalogue → How It Works → FAQ → compact footer. The shared navbar (`Home`, `Opportunities`, `How It Works`, `FAQ`) is reused on `/opportunities` with a rounded floating scroll state and scroll-spy underlines. The footer is a compact two-sided layout (brand, tagline and non-routing `WORK WITH US` button on the left; contact, TikTok/Instagram, copyright and legal links on the right).
- **Public discovery** — `/opportunities` is a signed-out discovery page with a search bar (rotating placeholder suggestions, keyword search), multi-select Category / Funding / Who it's for / Deadline filters, a Sort by control, removable active-filter chips, and curated sections: **Featured opportunities** (admin-selected), **Closing soon** (open rows with 0–10 days left), **Recently added** (newest first) and **All opportunities** (capped at 200, balanced newest/oldest default order, 20 per page with numbered pagination and a sign-in prompt). Searching or filtering replaces the curated sections with a unified paginated results view; clearing restores the layout. `/opportunities/:id` is publicly viewable and indexable: the shared detail experience has an organiser header with official/fallback media, key indicators (type, funding, location, deadline, age), an informative About section (up to 160 words, full-width with an At-a-glance aside) / What you get (detailed benefit explanations, up to 8) / What you’ll do (application requirements and after-selection activities, labelled) / Key dates (all official dates chronologically, with confirmed vs approximate markers) / Who can apply? (detailed eligibility, institutional restrictions, international acceptance) / Notes (contact email sentence, form instructions, funding conditions, FAQ clarifications), More like this recommendations, a subtle disclaimer and an application-mentorship CTA. Detail pages fetch one full opportunity row by id; catalogue pages use a light projected, cached published-only query. **Apply now** goes straight to the official application page; **Share** copies the public Eureka URL; **Save** prompts signed-out visitors to sign in/register, remembers the intent and completes the save after auth. **Back** preserves the directory’s filters and page. Every card and detail hero uses the sourced opportunity image with a consistent branded fallback. A Vercel function serves a dynamic `/sitemap.xml` of published opportunities, with `robots.txt` allowing discovery pages.
- **Two-tier automated review & recheck** - rows auto-publish when they have 0 hard flags and fewer than 3 soft flags (and pass eligibility/funding screening). Hard flags: upfront_payment_required, broken_or_missing_website, possible_cancellation; soft flags: no_track_record, no_social_media, unaffiliated_org (3+ hold a row; 1-2 stored as soft_flags metadata). Held rows store exact draft_reasons + one-line explanation in evidence.review; past deadlines become expired. site_checks.py checks website health, verified homepage/footer/contact social links and official/linked-social cancellation snippets; reevaluate_drafts.py dry-runs/applies the backlog; daily recheck.py checks active rows for cancellations/expiry. Admin shows trigger badges, explanations, Publish/Archive and Bulk Publish Selected. See docs/DRAFT_REVIEW_2026-12-30.md.
- **Analytics** — `analytics_events` + `src/lib/analytics.ts` record views, searches, saves, outbound apply clicks and public discovery prompts for ranking and impact reporting.
- **Onboarding & Profile** — guided setup after signup (stage, country of residence/origin/nationality, field, interests, optional birth year and gender), plus academic institutions, activities (CSV import), schools, and a private mentor/admin access code.
- **Opportunities** — signed-in catalogue with URL-persisted search and filters (so the detail Back button returns to the same view), **eligibility-first filtering** (Eligible / Check eligibility / Not eligible with reasons — no misleading match percentages), saving into the Saved section, and the shared detail page above with eligibility verdict, info sessions and mentorship sprint links. Expired rows are hidden; countdowns are computed from the machine-readable deadline.
- **Resource Hub** — courses with modules and lessons, downloadable resources, a standalone resource library, and **Winning samples** shared by selected sprint students (reviewed by admins before publishing).
- **Sprints** — cohort workspace: admin groups opportunities into a sprint, sets a sprint picture, defines editable milestones (defaults: eligibility check, essay deliverable, documents & submission, outcome received), and adds **sprint master classes** (name, date, optional speaker, picture and join link — private to the sprint, separate from general Live Sessions). Students join a sprint and get a workspace with milestone deliverables, sprint master classes, and an outcome report that completes the sprint. The sprint stays live until the outcome is received; a daily follow-up job asks students "Have you heard back?" about two weeks after the sprint ends.
- **Services** — mentor service catalogue with booking requests; mentors can confirm/complete/cancel from the mentor dashboard; status and assignment changes notify both sides server-side.
- **Mentor dashboard** — assigned sprints, bookings with actions, and specialisation tracks.
- **Opportunity pictures** - every scraper opportunity and backfilled row gets a verified 16:9 picture under a strict real-source policy: (1) the official opportunity page (static og:image / twitter:image / JSON-LD / hero <img> / highest-res <picture> srcset / CSS background), automatically rendered with Playwright when static HTML has no valid photo or is an SPA shell (with lazy-image scroll and computed CSS background extraction); (2) the host organisation's official homepage and /about (with official-link discovery from aggregator pages, curated organiser hints, web-search discovery, and WordPress featured-media/media-library + Jetpack CDN fallback); (3) a clean Eureka logo-card fallback with the verified host logo or 2-letter monogram badge - never stock, random photos, flyers or unrelated buildings. Every candidate is filtered for dimensions, MIME, graphic/unsafe metadata, relevance and vision checks, stored as 480/800/1200w WebP variants. As of 2026-12-30: **0 empty monogram cards**, **407 real source photos**, **96 logo-card fallbacks** across 503 rows. The fallback card reserves bottom padding so the category tab never overlaps organizer text. In Admin -> Opportunities -> Edit admins can upload/replace, paste a URL, or delete the picture or logo. See [`docs/MEDIA_PIPELINE.md`](docs/MEDIA_PIPELINE.md).
- **Categories & titles** - public Categories filters use the canonical taxonomy: Scholarship, Fellowship, Grant, Internship, Award (legacy "Awards" normalises to Award), Competition, Conference, Workshop, Exchange, Volunteer. Category definitions are maintained in `src/lib/discovery.ts` and the scraper AI vetting prompt to guide future classification. Opportunity titles lead with the funding value and are kept concise: **6-7 words preferred, never more than 10 words** (enforced in scraper `quality.py`, frontend `valueTitle.ts`, and the vetting prompt).
- **Admin dashboard** — CRUD for opportunities (including pictures/logo, publish state and admin-selected **Featured** star/toggle/filter), sourcing URLs, courses, sprints, live sessions, mentors, services, bookings, and students.
- **Notifications** — opportunity, sprint, booking, and system updates with internal-link navigation.

## Security notes

- Signup always creates a **student**; the role cannot be chosen from browser metadata.
- `profiles.role` is not directly updatable by authenticated users. Promotions go through `admin_set_role` (admin-only) or `redeem_access_code` (hashed code).
- Draft opportunities, courses, and services are readable only by admins. Public pages see published rows only.
- Mentors no longer have blanket read access to every student profile.
- Sprint enrollment is capacity-locked; booking/reply notifications are written by database triggers, not by other users' browsers.
- Only `http(s)` links from the database are rendered as clickable links.
- The scraper refuses private/loopback/link-local URLs and validates every redirect (SSRF guard), and treats fetched page text as untrusted data in AI prompts.
- Scraped rows auto-publish when the two-tier rule passes (0 hard flags, <3 soft flags, deadline not passed, no eligibility/funding exclusion). Held rows are drafts with `evidence.review.draft_reasons`; past-deadline rows are `expired`; cancellations move active rows to draft/`flagged_canceled` with snippet + source URL. See [`docs/DRAFT_REVIEW_2026-12-30.md`](docs/DRAFT_REVIEW_2026-12-30.md).

## Scripts

```bash
npm run dev      # start the dev server
npm run build    # typecheck + production build
npm run lint     # oxlint
npm run preview  # preview the production build
node --test tests/*.test.mjs         # discovery, detail, recommendations and value-title unit tests
python scraper/backfill_quality.py --dry-run --local-only  # audit existing rows without writes
python scripts/measure_performance.py                       # live before/after query measurements
```

## Repository notes

- Source: [Sandy3435/Eureka](https://github.com/Sandy3435/Eureka.git) (branch `main`).
- Scraper operations live in [`docs/HANDOVER.md`](docs/HANDOVER.md).
- Design rules live in [`docs/DESIGN.md`](docs/DESIGN.md).
- The 2026-12-07 platform review and fix log lives in [`docs/AUDIT-2026-12-07.md`](docs/AUDIT-2026-12-07.md).
- The 2026-12-26 Glow Up Channel teardown lives in [`docs/GLOWUP-TEARDOWN.md`](docs/GLOWUP-TEARDOWN.md).
- The 2026-12-26 review, scraper verdict, fix log and owner decision questions live in [`docs/REVIEW-2026-12-26.md`](docs/REVIEW-2026-12-26.md).
- The 2026-12-30 accessibility/funding screening, deep official-source extraction, detail-page depth and performance investigation/verification live in [`docs/QUALITY_AND_PERFORMANCE_2026-12-30.md`](docs/QUALITY_AND_PERFORMANCE_2026-12-30.md).
- Architecture/product decisions are tracked in [`docs/DECISIONS.md`](docs/DECISIONS.md).
