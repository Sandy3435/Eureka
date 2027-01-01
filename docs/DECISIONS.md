# Eureka decision log

Short architecture/product decisions made during the 2026-12-07/08 review. Keep
this file updated when a decision changes; link the relevant PR/commit when one
exists.

## D-001 — Supabase is the source of truth when configured

**Decision:** In production, opportunities, sprints, live sessions, saved items,
bookings, and notifications come from Supabase. Demo seeds are only used when
Supabase is not configured (or as an offline fallback).

**Exception:** Courses and services keep the evergreen starter catalogue merged
in so the Resource Hub and Services are not blank on a fresh project. As soon as
real rows exist, they are shown alongside the starter items; edited seeds are
tracked through the id map so they do not appear twice.

**Why:** fictional opportunities with old deadlines and fictional dated sprints
damaged trust; blank course/service pages also looked broken.

## D-002 — Roles are server-owned; access codes are hashed

**Decision:** Signup always creates `student`. `profiles.role` is never writable
by browser clients. Admin promotion goes through `admin_set_role` (admin-only),
and users redeem codes through `redeem_access_code`. Codes are SHA-256 hashes in
`public.access_codes`; plaintext codes are never committed or bundled.

**Why:** the old client sent `role` in signup metadata and accepted public
`EUREKA-ADMIN-2026` / `EUREKA-MENTOR-2026` strings. That was instant privilege
escalation.

## D-003 — RLS boundaries

**Decision:**
- Public/unauthenticated can read published opportunities, courses, services and
  their info sessions.
- Drafts are admin-only.
- A user reads/updates only their own profile and progress.
- Mentors read only their own bookings/sprints and the enrollments they mentor;
  they do not get blanket access to student profiles.
- Admins can read everything and write catalogue/admin tables.
- `scrape_runs` and `sourcing` are admin-only.

**Why:** the anon key is public; the database must enforce access, not the React
router.

## D-004 — Sprint capacity is atomic; counts are aggregate

**Decision:** `sprint_enrollments` inserts take an advisory lock and check
capacity in a trigger. Students see their own enrollment rows; counts come from
`public.sprint_enrollment_counts()` rather than exposing every student id.

**Why:** client-only capacity checks can be raced, and enrollment rows are
personal data.

## D-005 — Cross-user notifications are trigger-owned

**Decision:** browsers may write their own notifications or admins may write
any; booking and reply notifications are created by database triggers.

**Why:** prevents notification spam/impersonation from a browser session.

## D-006 — Deadlines have a machine-readable source

**Decision:** `deadline_date` (ISO `YYYY-MM-DD`) is the source for countdowns and
expiry checks. The human `deadline` string is display copy. The admin form edits
both, and the client recomputes `days_left` on read.

**Why:** the old `days_left` was frozen at insert time and became wrong daily.

## D-007 — Scraper treats web content as hostile

**Decision:** all fetches reject non-HTTP(S), non-80/443, private, loopback,
link-local, reserved, multicast and metadata targets, including after redirects.
AI prompts delimit page text and explicitly mark it untrusted.

**Why:** the scraper follows links from arbitrary pages; this closes SSRF and
reduces prompt-injection risk.

## D-008 — Vercel uses SPA rewrites; auth has password recovery

**Decision:** `vercel.json` rewrites app routes to `index.html`, so direct links
such as `/login`, `/opportunities/:id` and `/reset-password` work. The login page
offers a Supabase password-reset email, and `/reset-password` updates the
password.

**Why:** direct `/login` returned Vercel 404, and there was no recovery path for
locked-out users.

## D-009 — Brand and storage keys are Eureka-only

**Decision:** package name, docs, SQL aliases and localStorage keys use Eureka.
`src/lib/legacyStorage.ts` copies old `gsp_*` keys to `eureka_*` once so existing
demo data survives.

**Why:** remove the old GSP identity without breaking local sessions.

## D-010 — CI gates both stacks

**Decision:** CI runs Python tests and a frontend `npm ci`, `npm run lint`,
`npm run build`.

**Why:** a broken frontend could previously merge because only pytest ran.

## D-011 — Student-facing visual system applies to admin/mentor too

**Decision:** admin and mentor surfaces use the same hairline cards, 8–12px
radii, 40px inputs and no card shadows as the student surfaces.

**Why:** the product should feel like one application, not two design systems.

## D-012 — A production build must not silently become a demo

**Decision:** if `import.meta.env.PROD` is true and Supabase variables are
missing, the app renders a configuration screen instead of the login form.
`VITE_ALLOW_MOCK_MODE=true` is an explicit opt-in for an offline demo.

**Why:** a new Vercel project was deployed without env vars and showed “No
account found with that email” for every real Supabase account. Misconfiguration
must look like misconfiguration, not like a password problem.

## D-013 — Navigation is a persistent grouped sidebar

**Decision:** desktop and tablet (≥768px) use one always-expanded 264px sidebar
with a brand row, a top destination, an “Explore” group and a footer
(notifications, account, sign out). It never expands or collapses on hover.
Phones (<768px) keep the drawer, which uses the same structure with 44px rows, a
focus trap, scroll lock and Escape to close. Home, detail and catalogue grids
move to `lg`, and the detail rail and Home two-column agenda start at `xl`, so
the wider sidebar never squeezes them.

**Why:** the hover-expanding rail animated its width while `justify` switched
instantly, so icons snapped to the centre and labels clipped on every hover and
click — the glitch users reported. A permanent panel removes the moving target
and gives the app a stable navigation hierarchy. Search lives on the catalogue
page, not in the nav.

## D-014 — Empty env vars count as missing

**Decision:** Supabase URL/key fall back unless the value is truthy
(`url || placeholder`). An env var that exists but is empty is treated as
unconfigured.

**Why:** `??` treats `VITE_SUPABASE_URL=""` as present and `createClient`
throws, blanking the whole app. Vercel projects often define keys with empty
values; that must behave like a missing configuration screen, not a crash.

## D-015 — A public landing sits in front of login

**Decision:** signed-out visitors get a marketing page at `/`; the app shell and
its routes only render for authenticated users. `/login`, `/signup` and
`/reset-password` are public; any other guest URL falls back to `/`. The landing
uses a clear white base, a three-panel photographic hero, one pastel gradient
statement band with tilted photo tiles, and a black footer with white text.
Photography is licensed stock (credits in `public/landing/CREDITS.md`).

**Why:** the product previously opened on a login form, with no explanation of
what Eureka is. The landing explains the offer before asking for an account, and
the white base plus one colour band keeps the marketing surface distinct from the
quieter in-app system without inventing a second design language.

## D-016 — Eligibility-first matching for African students

**Decision:** Eureka is primarily for low-income African students. US-admissions
concepts (first-gen, URM, FAFSA/CSS Profile, SAT/ACT, US states, GPA gates) are
removed from profiles, matching, admin forms, seeds and scraper prompts.
Matching returns an eligibility verdict (Eligible / Check eligibility / Not
eligible) with reasons, never a misleading percentage. Unknown eligibility is a
first-class state: missing data is never treated as open to everyone. Profile
uses canonical country pickers (African countries first) plus optional birth
year and gender.

**Why:** the previous score displayed high "matches" for incomplete profiles and
missing eligibility data, and the product language assumed a US audience.

## D-017 — The sprint workspace is the guidance core

**Decision:** Sprints are application-based cohorts. Admins group opportunities
into a sprint and define editable milestones (default: eligibility check, essay
deliverable, documents & submission, outcome received). Students apply choosing
a target opportunity; admins accept/decline up to capacity. Accepted students
work in a workspace with deliverables, live sessions and mentors. A sprint stays
active until the student reports their outcome; a daily job follows up about two
weeks after the sprint ends. Selected students can share their essay as an
unpublished sample; admins review before publishing it in the Resource Hub.

**Why:** guidance needs a shared loop from application to outcome, and outcomes
plus winning samples are how Eureka learns what works.

## D-018 — Auto-publish requires verified evidence, not a confident model

**Decision:** scraped rows auto-publish only when all of these hold: a specific
future fixed deadline (`deadline_status = fixed`), stated countries and study
levels, `full_ride` backed by evidence covering tuition/fees + travel +
accommodation + living costs, verbatim quotes for deadline/eligibility/funding/
application that match the fetched page, a live application link linked from the
official source page, and a `match` score above the threshold. Rolling rows with
a verified open quote, ambiguous multi-cycle pages and evidence-poor rows are
rejected or stored as drafts.

**Why:** live rows showed a 2026 scholarship published as "Open now" months after
its stated deadline, blog links used as application URLs, contradictory
`Global + [country]` eligibility, and full-ride labels that only covered tuition.
A confident extraction is not verification.

## D-019 — Rejection memory and resumable queue in Postgres

**Decision:** every discovered URL is recorded in `scrape_candidates` with its
outcome and next retry time. Rejected directory hubs are remembered (30 days),
closed cycles 14 days, pay-to-play/not-real 90 days, transient errors 1 day;
unfinished candidates stay `queued` and are resumed next run. The scraper still
works without the table (compatibility mode) but the table is required for
production. Official `sources.txt` pages bypass the cooldown so new info sessions
and editions are still checked every rotation.

**Why:** 47 of 49 runs hit the 900 s cap and discarded up to 70–80 discovered
candidates; the same hubs were re-discovered and re-vetted every run. Rejection
memory is cheaper and more valuable than a bigger LLM budget for noisy leads.

## D-020 — Programmes are series, not one row per edition

**Decision:** opportunities carry `program_key` (organizer + distinctive title
tokens with years/cycles/generic words removed). Dedup checks `program_key` in
memory and DB, while organizer-conflict protection keeps same-named fellowships
from different organizations apart. Ambiguous multi-cycle clusters ("varies by
partner conference/course") are rejected as `AMBIGUOUS_CYCLE`.

**Why:** recurring annual programmes must be linked/refreshed as one series
instead of being duplicated as new opportunities or skipped as duplicates; and a
cluster of partner-specific cycles is not one actionable opportunity.

## D-021 — Glow Up Channel teardown informs distribution, not the trust model

**Decision:** borrow UP's operational mechanics — structured taxonomy, public
indexable pages, playlists, seeded urgency/diversity ranking, proximity and
engagement instrumentation, capped promoted inventory — but keep Eureka's
eligibility-first verdicts (Eligible / Check eligibility / Not eligible with
reasons, unknown never treated as open) and Eureka's application-to-outcome loop
as the differentiator. Never display "match percentages" for unknown eligibility
or allow promoted listings to outrank ineligible ones.

**Why:** UP proves the supply/ranking/distribution playbook works at scale; its
`100% match` labels and stale "applications open" page show what not to copy.
See `docs/GLOWUP-TEARDOWN.md` and `docs/REVIEW-2026-12-26.md`.

## D-022 — Owner decisions, 2026-12-27 (build wave 2 constraints)

**Decisions:**
- **Wedge:** catalogue-first discovery with guidance conversion (sprints are the high-intent
  layer, not a gate); focus first on low-income African undergraduates and recent graduates.
  Opportunities include conferences/events; **no jobs vertical yet**.
- **Resources:** stay **free-tier for now**; maximise quota-free discovery/extraction and
  determinism before adding any paid infrastructure.
- **Review is automated, not a human bottleneck:** verified, currently-open rows publish
  automatically at `match >= 75` (fixed future deadline OR rolling with verified currently-open
  evidence). Drafts exist only for incomplete/unverified/ambiguous rows and are sorted first in
  Admin for optional review. A `full_ride` claim still requires all four coverage types.
- **Rolling policy:** rolling rows with verified open evidence **may publish**, are rechecked
  weekly by `scraper/recheck.py`, and are auto-unpublished if the open evidence disappears or
  the link dies.
- **Public discovery:** `/opportunities` and `/opportunities/:id` are public and indexable;
  eligibility checking, saving, apply links and guidance require an account. A dynamic
  `/sitemap.xml` (Vercel function) lists published opportunities.
- **Monetisation direction:** free sprints will exist alongside paid sprints; organisations
  (like UP) can post opportunities free subject to automated vetting; revenue will also come
  from advertising/promoted placement, which must never bypass eligibility or verification.
- **Playlists:** later. **Location-specific local-language support:** add later.
- **Metrics:** track all of views, saves, apply clicks, searches and outcomes from day one
  (`analytics_events` migration + client `trackEvent`).

**Why:** increases verified supply without adding a human review bottleneck while keeping the
trust gates strict on what gets published; public pages create an acquisition surface before
login; analytics closes the ranking/impact loop.

## D-023 — Public discovery page with admin-curated Featured opportunities (2026-12-29)

**Decision:** rebuild the signed-out `/opportunities` page as a Leaders of Today-inspired
discovery surface adapted to Eureka's design system, without gating browsing behind login.

- **Featured:** `public.opportunities.featured` boolean (migration
  `20261229000000_featured_opportunities.sql`) is the single source of truth. Admins
  star/unstar any opportunity and filter to Featured in Admin → Opportunities; the public
  page hides the Featured section when nothing is featured. Ten verified, currently-open
  opportunities were marked featured in production on 2026-12-29 (MIT Climate & Energy
  Prize, RIKEN CBS Summer Program, Law AI Summer Fellowship, Mastercard Foundation
  Scholars Program at UGHE, TechLeaders Exchange, Royal Society Africa Prize, Global Peace
  Summit London, Ruth First Scholarship, Global Youth Convention Berlin, OIST Research
  Internship).
- **Automatic collections:** Closing soon = published open rows with 0–10 days left
  inclusive, sorted soonest; Recently added = open rows newest `created_at` first; expired
  and unpublished rows are excluded everywhere.
- **All opportunities:** capped at 200 rows; default order interleaves newest and oldest;
  20 rows per page with numbered/Previous/Next pagination and a sign-in prompt at the end.
- **Search and filters:** URL-backed keyword search (multi-token AND) plus multi-select
  Category (originally 7; superseded by D-025 to 10 categories: Award, Workshop and Volunteer added), Funding (fully = `full_ride` or explicit non-negated full-funding wording;
  partial = other support signals; none = no support), Who it's for (high school,
  undergraduate, graduate, early-career, youth 35 & under, women & girls), Deadline windows
  (1 week / 1 month / 3 months / 6 months) and Sort by (default, newest, oldest, closing
  soonest, closing latest). OR within a facet, AND across facets. Any active criteria
  replaces the curated sections with one results grid; clearing restores the default layout.
- **Auth gate:** public browsing, search and detail viewing stay open. Apply now (desktop
  aside + sticky mobile bar) and card bookmarks open `AuthPromptModal` with Create free
  account / Log in instead, linking to `/signup` and `/login`.
- **Design:** implemented with Eureka tokens — Poppins scale, `#f7f8fa` surface, white
  hairline cards with 12px radii and no card shadows, single `#0061EF` accent/tint, amber
  deadline pressure, green Checked state, 200ms motion. Layout inspiration:
  leadersoftoday.com.

**Why:** gives signed-out visitors a fast, editorial way to discover verified opportunities,
gives admins explicit control over Featured picks without a second database, and keeps
filtering/sorting/pagination deterministic and unit-tested (`tests/discovery.test.mjs`,
24 tests).

## D-024 — Shared public navbar, homepage order and compact footer (2026-12-30)

**Decision:** use one `PublicHeader` and one `PublicFooter` across the marketing homepage
and public discovery pages instead of separate implementations.

- Navbar items are exactly `Home`, `Opportunities`, `How It Works`, `FAQ`.
- Homepage section order is Hero → statement band → Live Catalog → How It Works → FAQ.
  The hero and animated statement band content/design stay unchanged.
- Navbar scroll treatment (flat sticky at top → rounded floating pill with shadow) is
  shared across the homepage and `/opportunities`; scroll-spy underlines Home at the hero,
  none at Live Catalog, How It Works/FAQ at those sections, and Opportunities on the
  dedicated Opportunities page.
- Homepage section links smooth-scroll in place; cross-page hash links scroll after
  navigation; route changes reset scroll to top.
- The footer is compact and two-sided: left = Eureka brand, existing tagline, visible
  non-routing `WORK WITH US` button; right = contact email, TikTok/Instagram links/icons,
  copyright, Privacy Policy, Terms of Use. The `WORK WITH US` button intentionally has no
  route until that feature ships.
- Live Catalog cards reuse the shared `OpportunityCard` at a larger marquee size to match
  the dedicated Opportunities page.

**Why:** removes the two divergent navbar experiences, keeps homepage navigation
predictable, and reduces footer height without deleting existing contact/social/legal info.

## D-025 — Category taxonomy and concise opportunity titles (2026-12-30)

**Decision:**
- Canonical public categories are: Scholarship, Fellowship, Grant, Internship, **Award**
  (singular; legacy `Awards` URLs/values normalise to Award), Competition, Conference,
  Workshop, Exchange, Volunteer.
- The plain-language category definitions supplied by the owner are maintained in
  `src/lib/discovery.ts` and the scraper vetting prompt/skill to guide classification of
  future opportunities. They are not rendered as paragraph text inside the public filter
  UI.
- Opportunity titles lead with their funding value label (`Fully Funded` or ISO-currency
  amount) and are shortened deterministically: target **6–7 words**, hard cap **10
  words**. The rule lives in `scraper/quality.py`, the frontend mirror
  `src/lib/valueTitle.ts`, and the AI vetting prompt/skill.
- Backfilled 52+ existing titles; all 503 rows are ≤10 words.

**Why:** gives users a consistent vocabulary for filtering, guides future scraping
classification without cluttering the filters, and keeps cards scannable without losing
the value-first title convention.

## D-026 — Strict media recovery for SPAs + host-domain fallback (2026-12-30)

**Decision:** extend the strict real-source media pipeline rather than reintroducing
stock/search images or monogram cover cards:

- Static extraction first (`og:image`, Twitter, JSON-LD, content `<img>`, highest-res
  `<picture>/srcset`, CSS background).
- Whenever static extraction finds no valid large photo or detects an SPA shell
  (`#root`, `#__next`, `#app`, `<app-root>`, Vite `/assets/index-*.js`), render with
  Playwright, scroll once for lazy images, wait for `img.complete`, and extract rendered
  images/backgrounds/meta.
- Before falling back, find the organiser's real domain/page via aggregator source links,
  curated organiser hints, or TinyFish web search; inspect/render host homepage + `/about`;
  for bot-protected WordPress sites use the official WP featured-media/media-library
  endpoint and Jetpack CDN mirror. Common application portals (Workday, SharePoint,
  Qualtrics, JotForm, Submittable, Typeform, Smapply, Oracle Cloud, SuccessFactors, etc.)
  are never treated as official domains.
- When no verified real photo exists, use the clean `logo_card` fallback and mark manual
  review. Remove overlapping category-tab text by reserving bottom padding in fallback
  cards (`OpportunityImage`).

**Result (2026-12-30):** 276 empty/monogram cards → **0**; DB has **407 real source
photos** and **96 logo-card fallbacks** (57 published / 39 drafts). The 96 fallbacks are
intentional placeholders for listings with no verified real official photo; a later pass
can retry them with the expanded portal blocklist + host search.

**Why:** fixes the root cause (plain HTTP cannot see JS-rendered SPA images) while keeping
the strict no-wrong-image policy and proving every recovered source in the verification
table (`docs/MEDIA_PIPELINE.md`).

## D-027 — Eligibility/accessibility and scholarship funding adequacy gates (2026-12-30)

**Decision:** every scraped opportunity is screened against Eureka's target audience (students and
young professionals, ideally 13–30, across countries/institutions/socioeconomic backgrounds)
using the official eligibility/FAQ/application text — not just title/short listing text.

- **Exclude institution-restricted opportunities**: exclusively enrolled students/staff/alumni/
  members of one named institution or organisation, or internal university-only competitions.
  University-hosted opportunities open to external applicants from multiple universities/countries
  remain eligible; "students at any accredited university" is not restricted.
- **Exclude Scholarships with inadequate financial coverage**: modest partial awards (small
  tuition discounts/percent waivers, fixed token amounts toward expensive degrees, stipend-only)
  that leave low-income students responsible for most real programme costs. Keep full-ride,
  full-tuition (even if flights/visa are self-funded), full tuition plus accommodation/stipend/
  insurance/travel, and most-major-expense scholarships. No arbitrary funding threshold — judge
  actual coverage relative to what the student must pay. This gate applies to `Scholarship` only;
  fellowships, internships, grants, conferences, competitions, exchanges, awards, workshops and
  volunteer roles are evaluated on accessibility/relevance/value instead.
- **Unclear eligibility holds as draft**: decision values are `suitable`, `restricted_acceptable`,
  `excluded`, `unclear`; excluded rows reject (`INELIGIBLE_RESTRICTED`/`INSUFFICIENT_FUNDING`) and
  unclear rows never auto-publish as broadly accessible.
- Extract detailed eligibility criteria (nationality/residence/region, age, education level,
  field/GPA, current enrolment, professional/research experience, international acceptance,
  membership/programme requirements, other limits) into `eligibility.notes` plus structured
  `institutionalRestrictions`, `internationalAccepted`, `experienceRequirements`; persist the
  screening result in `evidence.eligibility_screen` and `evidence.funding_assessment`.

**Why:** the catalogue had university-only competitions/scholarships, small partial tuition
discounts (e.g. 10% reductions, £7,500 waivers) and staff/research-only roles presented as
accessible opportunities, plus many published rows with no detail content.

## D-028 — Deep official-source extraction and complete-sentence detail content (2026-12-30)

**Decision:** after the official application link is verified, follow up to four relevant official
pages linked from the opportunity (FAQ, eligibility, how-to-apply/application form, dates,
benefits/funding, programme/about), consolidate them with source provenance, and run a focused
extraction pass. Detail standards:

- About: informative 90–160 words (organiser, purpose, what participation involves) — no filler.
- What You Get: up to 8 detailed explanatory sentences explaining concrete benefits (tuition,
  accommodation, flights/travel, meals, stipend, insurance, mentorship, training, networking,
  certificates, access) — not short labels; never invented.
- What You'll Do: up to 8 complete sentences covering application requirements (`Application: `
  prefix) and after-selection activities (`After selection: ` prefix); fall back to application
  requirements when programme activities are absent so the section is not blank.
- Key Dates: all verified dates from official sources chronological (opening, deadline, info
  sessions, interviews/assessments, shortlisting, results, programme start/end, event dates,
  submission milestones) with `approximate` flag for tentative/expected/mid-month dates.
- Who Can Apply: detailed eligibility requirements including new structured screening fields.
- Notes: up to 8 complete sentences of useful supplementary info — contact email sentence (also
  extracted from application forms), application form instructions, extra requirements, funding
  conditions/what participant must cover, attendance/location requirements, FAQ clarifications.
- Clean every displayed item: remove headings/truncated fragments ("Note: upcoming info",
  dangling words, ellipses), deduplicate, keep complete grammatical sentences; omit unrecoverable
  fragments rather than showing broken text.
- Implemented in `scraper/deep_extract.py`, `scraper/enrichment.py`, `scraper/ai_vetter.py`,
  `scraper/pipeline.py`, skill `.opencode/skills/scholarship-vetter/SKILL.md`, frontend
  `src/lib/opportunityDetail.ts` + `OpportunityDetailView.tsx`, and `scraper/backfill_quality.py`.

**Why:** About was capped at 70 words (only 8/281 published rows had it), benefits were short
fragments, activities ignored application requirements, key dates showed only the deadline, notes
lacked contact/form info and fragments leaked into the UI.

## D-029 — Performance: light projected queries, caching, single-row detail and index-backed lists (2026-12-30)

**Decision:** stop loading `select('*')` for every opportunity on every page navigation.

- `store.ts`: shared in-memory query cache + short TTL (published 60s, admin 30s, detail 60s) with
  in-flight dedupe; invalidation on mutations; light list projection (only card/filter/matching
  columns, no evidence/instructions/detail bodies); published filter at DB level; detail page uses
  `getOpportunityById` (one row, full columns) + independent similar-list/info-session loads;
  marketing homepage preview uses `getCataloguePreview(20)` with `.limit(20)`; admin list uses
  cached projected query and loads the full row via `getOpportunityById` before editing or
  toggling publish/featured so full fields/evidence are never overwritten; deferred trimmed
  localStorage snapshot; opportunities page renders 40 at a time with Show more.
- Auth/platform: one coalesced AuthContext refresh, single profile read via
  `getCurrentUserWithProfile`, ignore duplicate INITIAL_SESSION/TOKEN_REFRESHED events, explicit
  column lists and 30s throttle/TTL for `hydratePlatformStore`, `listUsers` explicit columns + cache.
- DB: `supabase/migrations/20261230020000_performance_and_accessibility.sql` adds additive partial
  indexes for published/created, published/deadline, featured/deadline, category, admin order,
  next_recheck, saved_opportunities(user_id), analytics_events(created_at).
- Backfill/scraping remains in separate offline scripts/GitHub workflows, never in user requests;
  backfill runs with bounded concurrency and no runtime effect once complete.

**Why:** live measurement showed the old public load downloaded ~3.2 MB / 503 rows (all drafts +
evidence + instructions) taking ~4.7 s per navigation; opening one opportunity fetched the whole
table; admin reload fetched all tables eagerly and rehydrated 12 tables after every edit; auth
fetched the profile twice per event.

## D-030 — Existing catalogue audit/reprocess is reversible and preservation-safe (2026-12-30)

**Decision:** `scraper/backfill_quality.py` audits all existing rows and reprocesses shallow ones
with official-source deep extraction. Excluded/violating rows are unpublished (`published=false`)
with reasons stored in evidence — never deleted — so saved opportunities, sprints, analytics and
foreign keys keep working. AI classification runs before any unpublish decision when enabled so
heuristic false positives (e.g. a large $100k award) are corrected from the full official page.
Unclear existing rows are flagged in evidence for admin review rather than bulk-deleted.

## D-031 — Two-tier auto-publish flags, cancellation checks and draft visibility (2026-12-30)

**Decision:** replace the old strict draft gate with explicit hard/soft flags stored in
`evidence.review` (no schema migration needed):

- **Hard flags (1 holds Draft):** `upfront_payment_required` (genuine pay-to-apply traps only;
  excludes standard university admission/tuition fees, refundable/optional deposits and
  post-selection registration fees), `broken_or_missing_website` (404/410, unreachable after
  retry, parked/suspicious/shortener/no official page), `possible_cancellation` (explicit
  canceled/cancelled/postponed/suspended or "no longer accepting applications" on the official
  page or an accessible linked announcement/social snippet).
- **Soft flags (hold only at 3+):** `no_track_record` (established universities, governments,
  UN/EU bodies and known foundations never trigger it), `no_social_media` (only after verified
  homepage/footer/contact check; failed scrapes do not count), `unaffiliated_org`.
- **0 hard + 0-2 soft → live** (1-2 soft stored as `soft_flags` metadata); held rows store exact
  `draft_reasons` + one-line explanation; past deadlines set `status=expired`; retained
  eligibility/funding exclusions remain policy gates; unsupported legacy `full_ride=true` is
  corrected to `false` on publish.
- `site_checks.py` implements retried website health, social verification and cancellation
  snippets; ingestion pipeline, `should_publish_final`, daily recheck and
  `reevaluate_drafts.py` share the exact same rules. Recheck flags active-row cancellations as
  Draft/`flagged_canceled` with snippet + source URL.
- Admin Drafts view shows trigger badges, one-line explanation, cancellation snippet/source,
  one-click Publish/Archive and Bulk Publish Selected.

**Why:** 274 drafts were stuck (only 16 hard-flag holds + 34 deliberate policy exclusions were
justified); 224 clean rows were auto-published after dry-run, leaving 50 drafts. Old
`no_social_media`/`no_track_record` heuristics false-positived on JS/failed scrapes and
established institutions, and a social-only cancellation could slip past website-only checks.
See [`DRAFT_REVIEW_2026-12-30.md`](DRAFT_REVIEW_2026-12-30.md).
