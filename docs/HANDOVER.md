# Eureka Scraper — Handover & Operations Guide

**Last updated:** 2026-12-10 (owner actions complete; landing statement band)
**Repository:** [Sandy3435/Eureka](https://github.com/Sandy3435/Eureka.git) · branch `main` · last reviewed 2026-12-10
**Supabase project:** `pvdinipmblqwlihnhlnz`
**Owner:** Eureka team
**Status:** production scraper, running twice daily; high-confidence opportunities auto-publish, the rest queue as drafts

> This is a living document. Update it in the same PR as any scraper change
> (see “Keeping this document current” at the end).
>
> **2026-12-26 update:** the pipeline now has a durable candidate queue/rejection
> memory, verbatim evidence gates, explicit deadline/cycle status, programme-series
> keys, deterministic hub unpacking and stronger official-link checks. Apply
> `supabase/migrations/20261226000000_scraper_pipeline_v2.sql` before relying on
> them. The detailed gap analysis and remaining v3 work are in
> [`REVIEW-2026-12-26.md`](REVIEW-2026-12-26.md).

---

## 1. What this system does

Discovers scholarship / fellowship / internship / conference opportunities for
African and international students, vets them with an LLM, validates the data,
deduplicates, and inserts them into Supabase. A priority score (`match`, 35–99)
ranks fully-funded Global/African opportunities highest.

**Publishing policy (updated 2026-12-27):** review is **automated, not a human bottleneck**. Rows are auto-published when they are open to African/global applicants (`match >= AUTO_PUBLISH_MIN_MATCH`, default **75**), have stated countries and study levels, a live official application link, and either:
- a **fixed future deadline** with verified verbatim quotes for deadline, eligibility, funding and application; or
- a **rolling** cycle with a verified verbatim quote that applications are currently open (rechecked weekly by `recheck.py`).

A `full_ride` claim must also be substantiated by evidence covering tuition/fees + travel + accommodation + living costs. Everything else is saved as a draft.
`AUTO_PUBLISH=0` disables autopublish; `AUTO_PUBLISH_MIN_MATCH` tunes the priority floor. Drafts are always sorted to the top of Admin → Opportunities for optional spot-checks. `AUTO_PUBLISH`/`AUTO_PUBLISH_MIN_MATCH` are read from the environment by `main.py`.

**Why the public site can look empty even when the scraper ran:** public pages only
read `published = true` rows (`getPublishedOpportunities`). Drafts are visible only
in **Admin → Opportunities**, where they carry a “Draft” chip and a publish toggle.
Before auto-publish, every scraped row was a draft, so a successful run could be
invisible on the public site.

---

## 2. Current snapshot

| Item | Value |
|---|---|
| Opportunities in DB | **75** (40 published, 35 drafts, 28 fully funded) |
| Duplicate titles / links | **0 / 0** (last verified 2026-12-02) |
| `dedup_key` backfill | 40/40 then; re-run `backfill_dedup.py` after new imports |
| `scrape_runs` history | Last: 2026-12-07 18:02 UTC · `timeout` (`time_limit`) · **added 0** · vetted 53 · 874 s |
| Admin sourcing radar | 0 rows (empty) |
| Courses / services / sprints / live sessions | **0 / 0 / 0 / 0** in the DB; courses and services still show the evergreen starter catalogue |
| Tests | **20 passing** (`python -m pytest -q`) + frontend build/lint in CI |
| Code size | `scraper/main.py` ~2,900 lines · `scraper/webfetch.py` ~520 lines |
| Lists | 164 queries · 14 RSS feeds · 40 watched sources · 6 sitemaps |
| Schedule | 06:00 and 14:00 UTC, `--limit 25`, 900 s wall-clock cap |
| Publishing | Auto-publish verified open rows at `match >= 75` (fixed future deadline or rolling with verified open quote; weekly recheck for rolling); rest stay drafts (drafts first in Admin) |
| Quota state | TinyFish resets 00:00 UTC; the 00:50 run consumed part of today's allowance |

---

## 3. Architecture

```
                 ┌──────────────────────────────────────────────┐
 discovery       │ sources.txt (first) → admin radar (first)     │
                 │ → queries.txt (TinyFish Search/ddgs)          │
                 │ → feeds.txt (RSS) → sitemaps.txt              │
                 └───────────────────────┬──────────────────────┘
                                         ▼
 fetch waterfall  1 PDF → pypdf
                  2 local requests → trafilatura → BeautifulSoup (<250 chars)
                  3 Jina Reader (3 s pause)
                  4 TinyFish Fetch → Context.dev
                  5 Playwright
                                         ▼
 vet              Gemini (3-stage funnel + today's UTC date)
                  → Groq independent audit (or fallback vetter)
                                         ▼
 validate         Pydantic schema · deadline normalisation · link
                  liveness · country/education normalisation
                                         ▼
 dedup            canonical URL (`dedup_key`) + rapidfuzz title matching
                  (in memory + fresh DB check)
                                         ▼
 insert           automated review: publish verified open rows (fixed future
                  deadline or rolling with verified open quote) at match >= 75;
                  otherwise save as a draft (drafts first in Admin)
                                         ▼
 report           `scrape_runs` row · RUN_STATUS line · optional webhook ·
                  GitHub issue if nothing was added or the AI is down
```

### Processing order
1. Start-of-run cleanup (expired sessions, expired opportunities, stale drafts).
2. `sources.txt` URLs are queued **before** search/feeds.
3. The **admin sourcing radar runs before any vetting**.
4. Vet queue is ordered **official (sources.txt) first**.
5. Discovery (queries → feeds → sitemaps) fills the rest of the queue.

> Note: discovery still executes before the vet loop in wall-clock time (~30–60 s);
> it only *feeds* the queue. Sources/radar have priority, never starvation.

---

## 4. Providers and limits

| Provider | Role | Limit / failure | Behaviour |
|---|---|---|---|
| Local `requests` + `trafilatura` + BS4 | Primary fetch | none | fast (~0.5–2 s), quota-free |
| `pypdf` | PDF text extraction | none | blank/scanned PDFs return `pdf_no_text` and are skipped |
| Jina Reader (`r.jina.ai`) | Free fallback renderer | fair-use, no SLA | used after a 3 s pause when local fails/thin |
| TinyFish Search | Query → URLs | generous free search quota | falls back to DuckDuckGo (`ddgs`) |
| TinyFish Fetch | Managed renderer | **~150 fetches/day** (observed; 429 resets 00:00 UTC) | marked exhausted → Context.dev → Playwright |
| Context.dev | Second managed renderer | 2 concurrent; free credits | 429 retried; **402 disables it for the run** |
| Gemini `gemini-3.5-flash-lite` | Primary vetter/extractor | free tier; intermittent 503 | startup probe picks a live model; fallbacks `3.1-flash-lite`, `3.8-flash` |
| Groq `qwen/qwen3.8-27b` | Independent audit + fallback vetter | **7k input tokens/min** | honours `Retry-After`; compact prompt keeps calls ~1.5k tokens |
| Playwright (local Chromium) | Last-resort renderer | none (CPU) | used when managed quota is spent |
| Supabase | Persistence | project limits | service-role key; RLS on tables |
| GitHub Actions | Scheduling, secrets, logs | 2,000 min/month | 30-min job timeout |

`FETCH_BUDGET_PER_RUN=60` caps managed fetches per run so the daily TinyFish
allowance is spread across runs. `LOCAL_FETCH=0` disables direct fetching.

---

## 5. Key files

| Path | Responsibility |
|---|---|
| `scraper/main.py` | Discovery, fetch waterfall, AI vetting, validation, dedup, insert, cleanup, run report |
| `scraper/quality.py` | Pure gates: evidence quotes, cycle/deadline status, ambiguous multi-cycle rejection, funding coverage, programme-series keys, candidate cooldowns |
| `scraper/webfetch.py` | Local fetch, robots.txt, politeness, trafilatura/BS4 extraction, PDF, Jina Reader, link check/soft-404 inspection |
| `scraper/queries.txt` | Search queries (rotated) |
| `scraper/feeds.txt` | Working RSS feeds (dead ones removed 2026-12-01) |
| `scraper/sources.txt` | Watched official/aggregator pages (8 per run, rotated) |
| `scraper/sitemaps.txt` | Official sitemaps for recent funding pages |
| `scraper/backfill_dedup.py` | Fill `opportunities.dedup_key` + `program_key` and report duplicate URLs/series |
| `scraper/audit_catalog.py` | Read-only catalogue audit (expired, undated, ambiguous cycle, link, full-ride, eligibility issues) |
| `scraper/requirements.txt` / `requirements-dev.txt` | Runtime / test dependencies |
| `.opencode/skills/scholarship-vetter/SKILL.md` | Vetting rules, date gate, schema, education levels |
| `.github/workflows/scrape.yml` | Twice-daily run, secrets, log summary |
| `.github/workflows/tests.yml` | Pytest on push/PR |
| `supabase/migrations/*` | Security hardening, `dedup_key`, `scrape_runs`, pipeline v2 candidate queue/evidence/programme keys |
| `src/pages/LandingPage.tsx` | Public marketing page at `/` for signed-out visitors (hero, pastel statement band, catalogue preview, FAQ, black footer) |
| `src/components/LandingTileField.tsx` | Statement-band tile field: sixteen animated SVG illustrations, tile composition, orange ornaments |
| `src/App.tsx` | Public/auth/app routing split; production configuration screen |
| `public/landing/` | Landing photography (WebP) and `CREDITS.md` |
| `docs/DESIGN.md` | In-app design system + public landing spec |
| `docs/DECISIONS.md` | Architecture/product decision log |
| `tests/` | Offline unit tests (URLs, titles, schema, extraction, sitemaps) |

---

## 6. Configuration

```
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
GEMINI_API_KEY=
GROQ_API_KEY=
TINYFISH_API_KEY=
CONTEXT_API_KEY=

# optional
GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_MODEL=qwen/qwen3.8-27b
FETCH_BUDGET_PER_RUN=60
LOCAL_FETCH=1
AUTO_PUBLISH=1                 # 0 = every scrape goes to the draft queue
AUTO_PUBLISH_MIN_MATCH=75      # minimum priority for auto-publish (verified open fixed/rolling rows)
ALERT_WEBHOOK_URL=            # Slack/Discord webhook for empty/timeout/error runs
```

Local commands:

```bash
python -m py_compile scraper/main.py            # syntax only
python -m pytest -q                             # offline tests
python scraper/main.py --limit 5 --max-seconds 420
python scraper/backfill_dedup.py                # after the dedup migration
```

**Quota etiquette:** do not run `main.py` just to test changes — use
`py_compile` + `pytest`. Do not run it while a GitHub workflow may be running.

---

## 7. Database

Relevant tables:

- `opportunities` — `published` (auto-publish policy above), `match` priority, `dedup_key`.
- `info_sessions` — linked to an opportunity; expired rows deleted each run.
- `sourcing` — admin-supplied URLs; `last_checked` timestamp.
- `profiles` — used to generate search queries.
- `scrape_runs` — one row per run: counts, rejections by stage, duration, status.

Applied migrations:

- `20261207000000_security_hardening.sql` — role protection, hashed access codes,
  scoped RLS, sprint capacity, notification triggers. **Required for the current
  app build.**
- `20261226000000_scraper_pipeline_v2.sql` — pipeline v2: `scrape_candidates`
  queue/rejection memory + `organizer`, `cycle_label`, `program_key`,
  `deadline_status`, `evidence`, `extraction_confidence`, `verified_at`,
  `last_checked_at`, `source_url`, `source_name` on opportunities. **Required for
  durable queue/evidence gates; scraper falls back to compatibility mode without it.**
- `20261201000000_opportunity_dedup_key.sql` — `dedup_key` column, unique index,
  `pg_trgm` title index, deadline index.
- `20261201010000_scrape_runs.sql` — run history + admin-only RLS read policy.

Backfill after the dedup migration: `python scraper/backfill_dedup.py`
(done: 31/31 at the time; re-run it after new imports so `dedup_key` stays
complete).

---

## 8. Strengths

1. **Free-first fetching**: local + trafilatura + BeautifulSoup handles most pages
   in 0.5–2 s with zero quota; Jina is the free second line; managed renderers are
   reserved for hard sites.
2. **Bounded runtime**: every network call has a hard deadline (scrape 75 s,
   vet 120 s, fetch 20–40 s), plus a 900 s run cap — no more multi-hour hangs.
3. **Quota-aware**: TinyFish daily vs Context concurrency/credits are handled
   separately; the run degrades to Jina/Playwright instead of silently adding 0.
4. **Two-model vetting**: Gemini extracts, Groq independently audits; both have
   circuit breakers and cheap prompts (Groq stays inside its 7k TPM).
5. **Strict freshness**: today's UTC date is injected into prompts, a deterministic
   `deadline_date < today` gate backs it up, and cleanup removes expired sessions
   and drafts.
6. **DB-level dedup**: canonical URL key + unique index; fuzzy title matching
   (`rapidfuzz`) catches reworded duplicates; concurrent runs can’t double-insert.
7. **Data quality**: Pydantic schema validation, country/education normalisation,
   application-link liveness check, aggregator-link guard, priority scoring.
8. **Observability**: `scrape_runs` history, a machine-readable `RUN_STATUS` line,
   optional webhook alerting, GitHub step summary, and an automatic **GitHub issue**
   when a run adds nothing or the AI stack is down.
9. **Tested core**: 20 offline tests covering canonicalisation, fuzzy duplicates,
   schema coercion, HTML/PDF helpers, sitemap parsing, robots/block heuristics.
10. **Sitemap discovery**: recent, funding-looking official pages discovered
    without any quota.
11. **Self-publishing**: high-confidence, fully-funded, still-open opportunities go
    live without daily admin action; weaker/partial ones stay in the draft queue.

---

## 9. Known pitfalls and fixes

| # | Pitfall | Symptom | Severity | Potential fix |
|---|---|---|---|---|
| 1 | Free-tier ceilings (TinyFish 150/day, Context 402, Gemini 503, Groq 7k TPM) | Runs add 0 when all providers are down | **P0** | Keep Jina/local first; add a paid or self-hosted fallback; reduce cadence to 1×/day if needed |
| 2 | **GitHub schedule delays** — `on: schedule` is not punctual | 06:00 UTC run may appear hours late or be skipped; gaps look like “scraper didn’t run” | **P0** | Trigger `workflow_dispatch` from an external cron (cron-job.org / Cloudflare Worker) with a GitHub token; or add a second schedule |
| 3 | Discovery precision — listicles/directories dominate | 70–80% `RULE_0` rejects | **P0** | Prefer official bulk sources (grants.gov XML, Erasmus+, sitemaps); score results before fetching; add per-source adapters |
| 4 | `application_link` can be a generic admission page or soft-404 | `BAD_LINK` misses; poor UX | **P1** | Reject `/apply`, `/admissions` when no funding slug; content-check title vs opportunity; prefer scholarship path |
| 5 | Rolling/undated deadlines never expire | Stale rows stay published | **P1** | Periodic re-verification job for rows with `deadline_date IS NULL` |
| 6 | `match` is computed only at insert | Existing rows keep stale priority | **P2** | Batch SQL/Python re-prioritisation after rule changes |
| 7 | `main.py` is monolithic (~2.9k lines) | Regressions are easy; hard to test | **P1** | Split into `sources/` adapters + fixtures (Open RFPs pattern) |
| 8 | DB dedup is URL-based only | Reworded duplicates across domains | **P1** | Add `title_key`/MinHash or embedding dedup; trigram query in DB |
| 9 | Multilingual duplicates (FR/EN pages) | Same programme twice | **P2** | Normalise language suffixes in canonical URL |
| 10 | `sources.txt` rotation is slow | 8/40 per run → ~5 runs per cycle | **P2** | Raise to 12–15 or split official vs aggregator rotation |
| 11 | Admin radar has no UI and 0 rows | Feature unused | **P2** | Add admin “sourcing” page/table actions |
| 12 | `scrape_runs` not surfaced in admin | Observability only in DB | **P2** | Add a run-history panel to the admin dashboard |
| 13 | Info sessions rarely captured | Few `info_sessions` rows | **P2** | Dedicated extraction pass on known webinar pages |
| 14 | robots.txt blocks some official pages | Those opportunities skipped | **P2** | Keep for compliance; optionally request permission or use official APIs |
| 15 | Scanned/image PDFs have no text layer | Skipped by design | **P2** | Optional OCR (Tesseract) if a critical source is PDF-only |
| 16 | Jina Reader is third-party/fair-use | Throttling or outages | **P1** | Treat as best-effort; fall back to managed; add retry/backoff |
| 17 | Soft 404s pass the link check | Bad links inserted | **P1** | Compare page title/content; follow final URL; check for “not found” text |
| 18 | No run lock | Manual + scheduled overlap | **P2** | GitHub concurrency group or a DB advisory lock |
| 19 | API keys were printed in an earlier session | Key exposure risk | **P0** | **Rotate `GEMINI_API_KEY` and `GROQ_API_KEY`** (still outstanding) |
| 20 | Sitemap discovery can be noisy | Wasted vet calls | **P2** | Already filtered to recent/funding; tune per-site caps |
| 21 | No `updated_at` / change detection | Can’t tell if an opportunity changed | **P2** | Add `last_seen_at`, update on re-vet |

---

## 10. Runbook

**The public site shows nothing new, but the scraper ran.**
1. Public pages only read `published = true`. Check **Admin → Opportunities** for
   drafts; the tab is not the default (`overview` is).
2. Rows below the auto-publish bar (`match < 75` or missing/unverified evidence) stay drafts and are sorted first in Admin. Publish from the admin toggle, or lower `AUTO_PUBLISH_MIN_MATCH`.
3. To publish verified fixed-deadline drafts retroactively, run:

```sql
update public.opportunities
set published = true
where published = false
  and deadline_status = 'fixed'
  and match >= 75
  and deadline_date >= current_date;
```

**A scheduled run did not appear.**
1. Check Actions → “Scrape Opportunities”. GitHub’s `on: schedule` is often delayed
   (seen at 14:51, 16:08 and 17:57 instead of 14:00) and can occasionally skip a
   slot. This is GitHub, not the scraper.
2. Use **Run workflow** (`workflow_dispatch`) to trigger it manually.
3. For punctuality, trigger `workflow_dispatch` from an external cron
   (cron-job.org / Cloudflare Worker) with a fine-grained GitHub token that has
   Actions: write on this repository.
4. Confirm the run actually produced rows via `scrape_runs` or the issue alert.

**A run added 0.**
1. Check the latest `scrape_runs` row: `status`, `stop_reason`, `rejected_by_stage`.
2. `SCRAPE` dominates → network/quota. Look for `[tinyfish] 429`, `[context] 402`,
   Jina errors. Wait for 00:00 UTC or rely on local/Jina.
3. `RULE_0` dominates → discovery noise; tune queries/sitemaps/sources.
4. `SCHEMA` dominates → model output changed; check `validate_opportunity` errors.
5. `time_limit` → lower `--limit` or raise `--max-seconds`.

**Gemini 503 / Groq 429.**
The probe promotes a live Gemini model; Groq honours `Retry-After`. If both are
down, the run stops early (`ai_unavailable`) and records `status=error`.

**Duplicates.**
`DuplicateOpportunity` means the unique `dedup_key` index rejected an insert
(concurrent run). Check `backfill_dedup.py` output for existing duplicate URLs.

**Bad/ dead application link.**
Rejected as `BAD_LINK` or re-pointed automatically. Improve
`resolve_official`/`_official_score` if it happens often.

**Run appears stuck.**
Hard deadlines cap scrape (75 s), vet (120 s) and the whole run (900 s). Inspect
per-page `scraped in Xs` logs; a repeatedly slow domain can be added to
`BLOCKED_DOMAINS`.

**Rolling back.**
Migrations are additive; `git revert <sha>` is safe. The scraper tolerates a
missing `dedup_key`/`scrape_runs` table (it logs and continues).

---

## 11. Backlog (next)

| Priority | Item | Effort |
|---|---|---|
| P0 | Rotate exposed Gemini/Groq keys | S |
| P1 | Per-source adapters + saved HTML fixtures (regression safety) | L |
| P1 | Official-source discovery (grants.gov XML, Erasmus+, more sitemaps) | M |
| P1 | Link-quality heuristics + soft-404 detection | S |
| P1 | Re-verify rolling/undated deadlines | S |
| P2 | Admin run-history + sourcing UI | M |
| P2 | Batch re-prioritise existing rows | S |
| P2 | Multilingual duplicate normalisation | S |

---

## 11a. 2026-12-07 platform review (security & consistency)

A full product/design/engineering review was run on 2026-12-07. Full findings and
fixes are in [`docs/AUDIT-2026-12-07.md`](AUDIT-2026-12-07.md). The scraper-facing
highlights:

- **Critical auth fix:** signup no longer trusts `raw_user_meta_data.role`; new
  accounts are always students. `profiles.role` is no longer directly writable by
  authenticated users. Admins promote through `admin_set_role`; users redeem
  hashed codes through `redeem_access_code`.
- **Public codes retired:** the old `EUREKA-ADMIN-2026` / `EUREKA-MENTOR-2026`
  strings (and the GSP aliases) are gone from code and SQL. Codes now live as
  SHA-256 hashes in `public.access_codes`. Apply
  `supabase/migrations/20261207000000_security_hardening.sql`.
- **Draft privacy:** draft opportunities/courses/services are admin-only at the
  database level (the client already filtered them).
- **Sprint integrity:** capacity is enforced atomically; aggregate counts come
  from a security-definer RPC instead of exposing every enrollment row.
- **Notification integrity:** booking/reply notifications are created by
  triggers, so a browser cannot write into another user's inbox.
- **Demo data isolation:** when Supabase is configured, fictional seed
  opportunities, sprints and live sessions are no longer mixed into production
  results. Evergreen course/service starter content still merges so those
  catalogues are never blank.
- **Deadline accuracy:** countdowns are recomputed from `deadline_date`; expired
  published rows are hidden even between scraper runs.
- **SSRF guard:** all scraper fetches (including redirects) reject loopback,
  private, link-local and metadata targets; page text is marked untrusted in
  prompts.
- **Brand cleanup:** `gsp_*` localStorage keys, package name, docs and SQL aliases
  were migrated to Eureka.

**Owner actions (completed 2026-12-10):** the exposed Gemini/Groq keys were
rotated, the security migration was applied, a hashed admin code exists, existing
admin rows were audited, any pasted service-role key was rotated, and the GitHub
repository description/homepage were updated. The repository is now
<https://github.com/Sandy3435/Eureka.git>.

## 12. Change log

| Date | Change |
|---|---|
| 2026-12-29 | Public discovery upgrade: `/opportunities` rebuilt as a signed-out discovery page (rotating-placeholder search, multi-select Category/Funding/Who it's for/Deadline/Sort filters, removable chips, Featured / Closing soon (≤10 days) / Recently added / All sections, 20-per-page numbered pagination, 200-row All cap with balanced newest/oldest default order, unified filtered results view); `Apply now` and bookmarks open an auth prompt modal; landing Opportunities/Browse all route here. Added `20261229000000_featured_opportunities.sql` (`opportunities.featured`), admin star toggle/form toggle/Featured filter, 10 verified open opportunities marked featured in production, 24 discovery unit tests (`node --test tests/discovery.test.mjs`), and a full restyle to Eureka tokens (Poppins scale, `#f7f8fa` surface, hairline cards/12px radii/no card shadows, single blue accent). |
| 2026-12-27 | Owner decisions applied: automated review publishes verified open rows at `match >= 75` (fixed future deadline or verified rolling quote; rolling rechecked weekly); `scraper/recheck.py` + daily workflow for expiry/dead links/rolling; new `20261227000000_automation_analytics.sql` (`next_recheck_at`, `analytics_events`); public `/opportunities` + `/opportunities/:id` pages, dynamic `/sitemap.xml` + `robots.txt`; draft-first Admin ordering; analytics instrumentation; RSS entry links used during discovery to avoid extra HTML fetches. |
| 2026-12-26 | Pipeline v2: durable `scrape_candidates` queue + rejection memory (apply `20261226000000_scraper_pipeline_v2.sql`); verbatim evidence verification and `deadline_status` cycle gate reject multi-cycle clusters/stale rolling rows before insert; `program_key` series dedup; deterministic aggregator/roundup unpacking; expanded aggregator blocklist; source-page support check + redirect/soft-404 `inspect_url`; `backfill_dedup.py` and `audit_catalog.py`; 7 clearly unsafe live rows unpublished (tests now 37). |
| 2026-12-14 | Landing “How It Works” rebuilt as five compact blue step cards in one row; previews show icon badge, step number and title, while hover/tap/focus expands the card, turns it white and reveals the description. Mobile stacks vertically; card state is pointer-driven so clicks do not cause a pre-expansion jump. |
| 2026-12-14 | Landing motion fix: hero photo drift, statement chip float, icon micro-motions and the catalogue marquee now run unconditionally, so devices with reduced-motion enabled still show them (hover/focus still pauses the marquee). |
| 2026-12-15 | Landing mobile adaptation: mobile menu drawer, stacked hero with readable type, statement chips in a 2-column grid, tap-to-expand How It Works cards, single-column FAQ/footer, larger mobile marquee cards and touch-sized controls. |
| 2026-12-14 | Landing hero images replaced with Pexels photography of Black students/leaders collaborating, speaking on stage, and winning a competition; credits updated. |
| 2026-12-14 | Landing footer rebuilt larger in the reference layout but scaled to Eureka’s Poppins type ramp and 1200px content width: oversized logo and tagline, spacious Contact and Socials columns, then copyright and legal links; tagline is “Guided pathways to winning applications.”, contact column carries the email, socials column links TikTok and Instagram, the bottom bar reads “© 2026 Eureka. All rights reserved.” with placeholder Privacy Policy and Terms of Use links. |
| 2026-12-14 | Landing FAQ rewritten with the seven Eureka questions; intro line removed, heading changed to “Frequently Asked Questions”, with the statement-band hand-drawn line under the word “Questions”. |
| 2026-12-14 | Live catalogue intro line removed; catalogue rebuilt as a continuous marquee of up to 20 published opportunities, pausing on hover/focus and scrolling horizontally under reduced motion. |
| 2026-12-14 | Brand blue changed to `#0061EF` across tokens, landing gradients/accents, theme colour and the logo asset. |
| 2026-12-14 | Statement chips reduced to six (three per side): scholarships, fellowships, internships | mentorship, guidance, personalised. |
| 2026-12-14 | Landing cleanup: removed the “How it works” three-step section and its links; restored the original blue-and-orange line icons inside the floating chips; shifted the statement gradient to a blue-dominant field. |
| 2026-12-14 | Landing statement band adapted from the Middle reference: eucalyptus/periwinkle/blush gradient, hand-drawn underline and doodles, and floating labelled chips with sticker-scale icons; “Why Eureka” renamed “How Eureka Works”. |
| 2026-12-14 | Statement band simplified: removed the orange gradient glow, floating orange ornaments, eyebrow pill and support line; tiles sized between the original and half-size states; hero and tile float animations restored to visible travel. |
| 2026-12-14 | Landing responsive pass: sections keep their desktop composition at all widths (two-column hero, flanking statement tiles, fixed grid columns) and scale fluidly with `clamp()` instead of stacking or displacing content. |
| 2026-12-10 | Statement band redesigned: solid blue field with a masked dot grid, blue eyebrow pill, two-tone headline, support line; tiles recomposed into tighter overlapping clusters. Hand-drawn sketch variant reverted. |
| 2026-12-10 | Owner actions complete: API and service-role keys rotated, security migration applied, hashed admin code issued, admin rows audited, GitHub description/homepage updated; repo moved to `Sandy3435/Eureka` |
| 2026-12-10 | Statement band reduced to eight animated illustration tiles (four per side, one blue card per side) in the compact reference layout; short 500px band, orange doodles, blue/cream gradient; moved directly under the hero |
| 2026-12-09 | Public landing page at `/` for signed-out visitors: white base, photographic hero, pastel statement band with tilted photo tiles, live catalogue preview, FAQ and black footer; public/auth routing split; photography credits added |
| 2026-12-08 | Persistent grouped sidebar replaces the hover-expanding rail; catalogue search is URL-backed (`?q=`) and lives on the page, not the nav; drawer gains focus trap, scroll lock and Escape; detail/Home splits move to `xl`; empty Supabase env vars no longer crash `createClient` |
| 2026-12-08 | Vercel SPA rewrites, password-reset flow, production config guard (missing Supabase env vars now show a setup screen), decision log |
| 2026-12-07 | Security hardening: role escalation, hashed access codes, scoped RLS, sprint capacity, notification triggers, SSRF guard, demo-data isolation, brand cleanup |
| 2026-12-02 | Auto-publish fully-funded, `match >= 85`, still-open opportunities; weaker rows stay drafts |
| 2026-12-02 | `RUN_STATUS` line + GitHub issue alert when a run adds 0 or the AI is down |
| 2026-12-02 | Published 12 high-confidence drafts that were queued but never reviewed |
| 2026-12-01 | Free-first waterfall: PDF → local/trafilatura → BeautifulSoup (<250 chars) → Jina (3 s) → TinyFish/Context → Playwright |
| 2026-12-01 | Strict date gate (prompt + deterministic), educationLevels standardisation, sources/radar first |
| 2026-12-01 | Sitemap discovery (recent-only, old-year/noise filters) |
| 2026-12-01 | `scrape_runs` history, optional webhook alerts, GitHub step summary |
| 2026-12-01 | DB dedup: `dedup_key` unique index, pg_trgm, rapidfuzz; backfill done |
| 2026-12-01 | Pydantic validation, link health check, country aliases |
| 2026-12-01 | Hard wall-clock deadlines (fixed 825 s stall), fetch cache, quota-aware failover |
| 2026-12-01 | Local-first fetching + robots.txt/politeness + dead feed cleanup |
| 2026-12-01 | 17 offline tests + CI test workflow (now 20 tests + frontend build) |

---

## 13. Keeping this document current

Update this file in the **same commit/PR** as any scraper change:

- [ ] Bump “Last updated” and HEAD sha.
- [ ] Refresh “Current snapshot” numbers (DB counts, tests, quota state).
- [ ] Add a row to the change log.
- [ ] Move fixed pitfalls out of §9 (or mark them fixed).
- [ ] Update the provider table if limits/fallbacks change.
- [ ] Update the runbook if a new failure mode appears.

Quick refresh commands:

```bash
git log -1 --format="HEAD %h %s (%ad)" --date=iso
python -m pytest -q
python -c "import os; from dotenv import load_dotenv; load_dotenv('.env'); \
from supabase import create_client; c=create_client(os.getenv('SUPABASE_URL'), os.getenv('SUPABASE_SERVICE_ROLE_KEY')); \
r=c.table('opportunities').select('published').execute().data; \
print(len(r), sum(1 for x in r if x['published']), sum(1 for x in r if not x['published']))"
```

---

## Scaling upgrade (2026-12-28)

The scraper now runs as split stages instead of one twice-daily monolithic run:

* `scraper/pipeline.py` — `--mode discover|vet|audit|all`, `--dry-run`, per-source metrics.
* `scraper/adapters/` + `scraper/platforms.json` — per-platform adapters:
  WordPress REST (`/wp-json/wp/v2/posts`, 50–100 structured posts/request),
  public JSON API (Yoma `POST https://api.yoma.world/api/v3/opportunity/search`),
  sitemap `lastmod` harvesting, RSS, generic HTML/JS fallback.
* `scraper/http_client.py` — async `httpx` + `curl_cffi` TLS fallback, per-domain
  concurrency/jitter, conditional `If-None-Match`/`If-Modified-Since` (304).
* `scraper/source_state.py` — persistent `last_checked_at`/`etag`/`last_modified`
  /`next_check_at`/cursor per source in `scraper_sources` (or local
  `scraper/.state/sources.json` before migration).
* `scraper/queue_store.py` — dedup-before-fetch durable queue with stored clean
  article text, external ID and normalized title columns (migration
  `20261228000000_scraper_scaling.sql`; does not alter `opportunities` or
  `info_sessions`).
* `scraper/ai_vetter.py` — separate Gemini/Groq throttles, per-model exponential
  cooldown (no permanent model deletion/provider shutdown), batched vetting
  5–10 pages/call with single fallback, compact prompt for both providers,
  opportunity-aware smart truncation, Python-computed `days_left`, and Groq
  audit moved to a separate batch pass (`--mode audit`, `AUDIT_MODE=batch`).
* `scraper/content.py` — fast selectolax/lxml extraction and signal-preserving
  truncation.
* `scraper/browser.py` — shared Playwright context blocking images/fonts/CSS/
  analytics, used only for `needs_js`/fallback pages.
* Backlog fix: callers of `quality.audit_opportunity` now unpack the returned
  `{"opp", "gate"}` dict correctly (`pipeline.py`, `recheck.py`).
* Workflows: hourly `discover.yml`, hourly `vet.yml`, 3-hourly `audit.yml`;
  `scrape.yml` kept as manual all-in-one fallback.

Dry-run verification (writes nothing):

```bash
python scraper/main.py --mode discover --dry-run --no-search --force-sources --max-seconds 120
python scraper/main.py --mode all --dry-run --source wp:opportunitydesk --no-search --limit 5 --ignore-queue
```

See `scraper/README.md` for all flags, adapter config, env vars and `RUN_STATUS` fields.
