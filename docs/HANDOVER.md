# Eureka Scraper — Handover & Operations Guide

**Last updated:** 2026-12-30 (accessibility/funding screening + deep official-source extraction + complete detail content + performance caching/projections + existing-catalogue audit)
**Repository:** [Sandy3435/Eureka](https://github.com/Sandy3435/Eureka.git) — branch `main` — last reviewed 2026-12-30 (HEAD `4e53e6e`)
**Supabase project:** `pvdinipmblqwlihnhlnz`
**Owner:** Eureka team
**Status:** production scraper, running twice daily; high-confidence opportunities auto-publish, the rest queue as drafts

> This is a living document. Update it in the same PR as any scraper change
> (see “Keeping this document current” at the end).
>
> **2026-12-30 draft auto-publish update (latest):** replaced the strict draft gate with the
> two-tier hard/soft flag rule (`quality.assess_publication_flags`): hard flags
> (`upfront_payment_required`, `broken_or_missing_website`, `possible_cancellation`) hold a row
> alone; soft flags (`no_track_record`, `no_social_media`, `unaffiliated_org`) hold only at 3+;
> clean rows auto-publish and 1-2 soft flags are stored as metadata. Added retried website /
> homepage+footer+contact social / cancellation-snippet checks (`scraper/site_checks.py`),
> draft/active re-evaluation (`scraper/reevaluate_drafts.py`), expired status instead of deleting
> drafts, and Admin trigger badges + one-line explanations + Publish/Archive + Bulk Publish
> Selected. Backlog result: **247 published / 274 drafts → 471 published / 50 drafts
> (0 expired)**; remaining drafts are 16 hard-flag holds + 34 eligibility/funding policy
> exclusions. Full report: [`DRAFT_REVIEW_2026-12-30.md`](DRAFT_REVIEW_2026-12-30.md).
>
> **2026-12-30 quality/performance update:** added institution/accessibility
> screening (`quality.screen_eligibility`), scholarship funding-adequacy screening
> (`quality.assess_funding`), deep official-source extraction over FAQ/programme/
> application pages (`scraper/deep_extract.py`), complete-sentence/long-form detail
> rules (`enrichment.py`: About 90–160 words, 8-item caps, application + after-selection
> activities, all key dates with approximate flags, contact/FAQ notes), existing-catalogue
> audit/reprocess (`scraper/backfill_quality.py`, reversible unpublish), and frontend/API
> performance fixes (light projected cached queries, single-row detail fetch, homepage
> `.limit(20)` preview, admin full-row-before-edit, coalesced auth, non-blocking trimmed
> localStorage snapshot, additive indexes migration `20261230020000`). Full report and
> verification matrix: [`docs/QUALITY_AND_PERFORMANCE_2026-12-30.md`](QUALITY_AND_PERFORMANCE_2026-12-30.md).
> Vetting rules/guardrails updated in `.opencode/skills/scholarship-vetter/SKILL.md`.
> Tests: 153 Python + 50 Node; build/lint pass.
>
> **2026-12-30 media update:** completed the strict media recovery and public-site
> polish wave. **276 blank/monogram cards → 0**; the database now has **407
> real source photos** and **96 logo-card fallbacks** (intentional when no
> verified real official photo exists; 57 published / 39 drafts). Playwright
> SPA detection/rendering, lazy-image scrolling, host-homepage + `/about`
> fallback, aggregator-link discovery, web-search host discovery, and
> WordPress media/API + Jetpack CDN fallback are live in `scraper/media.py` /
> `scraper/browser.py`. Opportunity titles now target **6–7 words, hard cap 10
> words** across scraper, frontend mirror, AI prompt and DB (0 titles over 10).
> The public site now has a shared homepage/Opportunities navbar with
> scroll-spy, homepage order **Hero → Statement band → Live Catalog → How It
> Works → FAQ**, a compact two-sided footer with non-routing `WORK WITH US`,
> and the canonical category list **Scholarship, Fellowship, Grant, Internship,
> Award, Competition, Conference, Workshop, Exchange, Volunteer**. Fallback
> cards reserve bottom padding so the category tab never overlaps organizer
> text. Full details and verification table are in
> [`docs/MEDIA_PIPELINE.md`](MEDIA_PIPELINE.md) and the 2026-12-30 section at
> the end of this document.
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

**Publishing policy (updated 2026-12-30):** review is **automated, not a human bottleneck**.
A row auto-publishes immediately when it has **0 hard flags and fewer than 3 soft flags**, the
deadline has not passed, and no eligibility/funding policy exclusion applies.
- **Hard flags (1 is enough to hold Draft):** `upfront_payment_required` (genuine pay-to-apply
  trap; standard university admission/tuition, refundable/optional deposits and post-selection
  registration fees excluded), `broken_or_missing_website` (404/410, unreachable after retry,
  parked/scammy/shortener/no official page), `possible_cancellation` (explicit
  canceled/cancelled/postponed/suspended / "no longer accepting applications" on the official page
  or accessible linked social/announcement snippet).
- **Soft flags (hold only when 3+ fire together):** `no_track_record` (never triggers for
  established universities, governments, UN/EU bodies or known foundations),
  `no_social_media` (only after homepage/footer/contact verification succeeds — failed scrapes do
  not count), `unaffiliated_org`.
- 1-2 soft flags are stored in `evidence.review.soft_flags` as metadata and do **not** hold a row.
- Anything held stores exact `draft_reasons` + a one-line explanation in `evidence.review`;
  passed deadlines set `status = expired` (never delete stale drafts). A credible cancellation
  signal moves an active row to Draft with `flagged_canceled=true`, matched snippet and source URL.
- Eligibility/funding exclusions and unclear screening remain policy gates; unverified legacy
  `full_ride` claims are corrected to `false` on publish instead of blocking.
- `AUTO_PUBLISH=0` disables autopublish. The daily `recheck.py` checks active rows for cancellations
  and expiry. Admin shows trigger badges, explanations, cancellation snippet/source, Publish /
  Archive actions and Bulk Publish Selected.

**Why the public site can look empty even when the scraper ran:** public pages only
read `published = true` rows (`getPublishedOpportunities`). Drafts are visible only
in **Admin → Opportunities**, where they carry a “Draft” chip and a publish toggle.
Before auto-publish, every scraped row was a draft, so a successful run could be
invisible on the public site.

---

## 2. Current snapshot

| Item | Value |
|---|---|
| Opportunities in DB | **521** (471 published, 50 drafts, 0 expired/archived) — after 2026-12-30 two-tier draft re-evaluation (224 drafts auto-published; 50 remain: 13 upfront-payment traps + 3 dead websites + 34 eligibility/funding policy exclusions) |
| Cover media | **407 real source photos** (293 `content_img`, 107 `og_image`, 5 `json_ld`, 2 `admin_upload`) + **96 logo-card fallbacks** (57 published / 39 drafts); **0 empty/monogram cards** |
| Titles | **0 over 10 words**; 6–7 word target enforced by `quality.py` / `valueTitle.ts` / vetting prompt |
| Duplicate titles / links | Re-run `backfill_dedup.py` after new imports; previous verified 0 / 0 |
| `dedup_key` backfill | Complete for existing rows; re-run after new imports |
| `scrape_runs` history | Check latest row in Supabase; split discover/vet/audit workflows run hourly / 3-hourly |
| Admin sourcing radar | 0 rows (empty) |
| Courses / services / sprints / live sessions | **0 / 0 / 0 / 0** in the DB; courses and services still show evergreen starter catalogue |
| Tests | **162 Python passing** (`python -m pytest -q`) + **50 Node passing** (`node --test tests/*.test.mjs`) + frontend build/lint in CI |
| Code size | `scraper/media.py` ~5.8k lines; `scraper/main.py` ~3k lines; `scraper/browser.py` ~460 lines |
| Lists | 164 queries — 14 RSS feeds — 40 watched sources — 6 sitemaps |
| Schedule | Hourly discover/vet, 3-hourly audit via `.github/workflows/`; manual all-in-one fallback |
| Publishing | Two-tier auto-publish: 0 hard flags + <3 soft flags = live; 1 hard or 3+ soft or policy exclusion = draft with `evidence.review` reasons; past deadline = expired; daily recheck checks cancellations |
| Media fallbacks left | 96 `logo_card` rows — next targeted pass can retry blocked application-portal hosts with the expanded blocklist; see Backlog |
| Quota state | TinyFish resets 00:00 UTC; search is also used by media host-discovery fallback; media run 2026-12-30 used 5 concurrent workers (~47 min) |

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
1. Start-of-run cleanup (expired sessions; past-deadline opportunities marked `expired`, never deleted).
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
| `scraper/quality.py` | Pure gates: evidence quotes, cycle/deadline status, ambiguous multi-cycle rejection, funding coverage, eligibility/accessibility screening (`screen_eligibility`), scholarship funding adequacy (`assess_funding`), programme-series keys, candidate cooldowns |
| `scraper/deep_extract.py` | Deep official-source pass: selects/fetches FAQ/eligibility/apply/programme pages with provenance, merges text, extracts form/page emails, focused LLM detail+screening extraction, complete-sentence cleaning hooks |
| `scraper/backfill_quality.py` | Existing-catalogue audit/reprocess: reversible unpublish of violating rows, deep AI detail backfill, screening evidence; `--dry-run`, `--local-only`, `--published-only`, `--details`, `--force-details` |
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
| `scraper/browser.py` | Shared Playwright renderer: text-only context for vetting + images/CSS media context with lazy-image scroll and srcset extraction |
| `scraper/media.py` | Strict real-source media resolver: SPA detection, Playwright fallback, host-homepage + /about fallback, aggregator-link discovery, web-search host discovery, WordPress media API/Jetpack CDN mirror, logo-card fallback |
| `scraper/backfill_media.py` | Full/partial media backfill; writes media columns + evidence.detail bridge |
| `scraper/quality.py` / `backfill_titles.py` | Value-led titles + deterministic 6–7 word target / 10-word hard cap; title backfill |
| `src/components/PublicHeader.tsx` / `PublicFooter.tsx` | Shared public navbar (Home / Opportunities / How It Works / FAQ; scroll-spy; rounded sticky scroll treatment) and compact two-sided footer |
| `src/components/OpportunityImage.tsx` | Shared card/detail media with responsive WebP + padded logo/monogram fallback |
| `src/lib/discovery.ts` / `opportunityDetail.ts` / `valueTitle.ts` | Public category taxonomy (Award, Workshop, Volunteer), card/detail helpers and client title shortener |
| `docs/MEDIA_PIPELINE.md` | Media pipeline specification, fallback order and 2026-12-30 verification proof |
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

# Deep official-source extraction (FAQ/programme/application pages)
DEEP_EXTRACT_ENABLED=1
DEEP_EXTRACT_PAGES=4           # max official sub-pages + official application link
DEEP_EXTRACT_AI=1
DEEP_EXTRACT_TIMEOUT_S=45
DEEP_PAGE_CHARS=14000
DEEP_COMBINED_CHARS=36000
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
| 22 | Blank monogram / SPA cards | Many React/Vite/Next sites returned empty static shells; rows inserted without media fields showed blue monogram cards | **P0 (fixed 2026-12-30)** | SPA-shell detection + Playwright render with lazy scroll; `backfill_media.py` now resolves; remaining 96 are intentional `logo_card` fallbacks (no verified real photo) |
| 23 | Title names too long | Cards/titles exceeded 10 words | **P2 (fixed 2026-12-30)** | Deterministic shortener in `quality.py` + `valueTitle.ts` + prompt; DB titles backfilled (0 over 10) |
| 24 | Application portals mistaken for official domains | Workday/SharePoint/Qualtrics/JotForm rows fell to logo card | **P1 (fixed 2026-12-30)** | Expanded portal blocklist + aggregator source-link discovery + TinyFish search; re-run media backfill for any new portals |
| 25 | Fallback card category tab overlap | Blue bottom-left tab covered organizer text on fallback cards | **P2 (fixed 2026-12-30)** | `OpportunityImage` fallback card reserves bottom padding; verified 12px gap |
| 21 | No `updated_at` / change detection | Can’t tell if an opportunity changed | **P2** | Add `last_seen_at`, update on re-vet |
| 26 | No accessibility/funding screening | Institution-only competitions/scholarships, senior/staff-only roles and modest partial scholarships were published | **P0 (fixed 2026-12-30)** | `quality.screen_eligibility` + `quality.assess_funding` in `audit_opportunity`, pipeline + `should_publish_final`; unclear holds as draft; `backfill_quality.py` audited existing rows |
| 27 | Shallow single-page extraction | Only candidate page fetched; About ≤70 words; short benefit labels; no FAQ/application-form info; key dates only deadline; fragments leaked | **P0 (fixed 2026-12-30)** | `deep_extract.py` follows official FAQ/programme/apply pages (up to 4), provenance + email extraction, deep LLM detail pass; enrichment limits 160 words / 8 items / fragment filter / approximate dates / contact note; backfilled existing published rows |
| 28 | `select('*')` all rows on every navigation | ~3.2 MB/503 rows, ~4.7 s per page; detail page downloaded whole table | **P0 (fixed 2026-12-30)** | Light 35-column list projection + published-only DB filter + 60s cache/inflight dedupe; `getOpportunityById` single row (0.3s, 7.9 KB); homepage `.limit(20)` preview; admin full row before edit/toggle; deferred trimmed localStorage snapshot |
| 29 | Admin/auth eager redundant queries | Admin refetched all tables + 12-table hydration after every edit; auth read profile twice and fired duplicate refreshes | **P1 (fixed 2026-12-30)** | Projected cached admin list + per-resource invalidation; coalesced AuthContext refresh + single profile read; platform hydration TTL/columns; listUsers projection/cache |
| 30 | Backfill/toggling from projected rows could wipe full fields | Saving a projected opportunity would overwrite `evidence`/`instructions`/`required_documents` | **P0 (fixed 2026-12-30)** | Admin edit/publish/featured always loads full row via `getOpportunityById` before save; projections exclude heavy fields only from list surfaces |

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
| 2026-12-30 | Quality/accessibility + deep extraction + performance: `screen_eligibility` (exclude institution-only/membership-only/staff-only; keep externally accessible university-hosted; unclear→draft), `assess_funding` (Scholarship full/full_tuition/most eligible; modest partial excluded; non-Scholarship unaffected), deep official FAQ/programme/application extraction (`deep_extract.py`), detail standards (About 90–160 words, 8 detailed benefits, Application/After-selection activities, all key dates chronological with approximate flags, notes + contact email sentence, fragment cleanup), `backfill_quality.py` audit/reprocess (reversible unpublish, AI-before-unpublish), frontend light projection/cache/single-row detail/preview/admin/auth performance, detail layout polish, additive index migration `20261230020000`, SKILL.md/prompt/docs guardrails. See [`QUALITY_AND_PERFORMANCE_2026-12-30.md`](QUALITY_AND_PERFORMANCE_2026-12-30.md). |
| 2026-12-30 | Strict media recovery + public-site polish: SPA-shell detection + Playwright lazy-scroll render + highest-res `<picture>/srcset` + rendered CSS backgrounds; official-link discovery from aggregator pages, curated organiser hints + TinyFish web-search host discovery; host homepage + `/about` render fallback; WordPress featured-media/media-library API + Jetpack `i0.wp.com` CDN mirror; expanded blocked application-portal hosts. Full backfill: **276 monogram/missing cards → 0**, DB now **407 real source photos** + **96 logo-card fallbacks** (57 published/39 drafts). Fallback card bottom padding fix (12px clearance). Titles: 6–7 word target / 10-word hard cap across scraper `quality.py`, `src/lib/valueTitle.ts`, AI prompt/skill; backfilled 52+ titles, 0 over 10 remain. Public site: shared navbar (`Home, Opportunities, How It Works, FAQ`) with scroll-spy + rounded scroll state across homepage and Opportunities page; homepage order Hero → Statement band → Live Catalog → How It Works → FAQ; Live Catalog cards reuse shared `OpportunityCard` at larger size; compact two-sided footer (Work With Us placeholder left; contact/socials/legal right); categories now Award (legacy Awards alias), Workshop, Volunteer with definitions used for AI classification (not filter prose). Tests: 125 Python + 49 Node; build passes. |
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

---

## 2026-12-30 media + public-site update (handover summary)

### Media pipeline root cause fixed

- 276 rows had empty image fields; the UI rendered the blue monogram fallback. Many
  official sites (e.g. `aiscafrica.org`) are React/Vite SPAs whose static HTML is an
  empty shell, so plain HTTP fetches saw no images.
- `scraper/browser.py` now detects SPA shells, renders with Playwright (headless
  Chromium), scrolls once for lazy images, waits for `img.complete`, and picks the
  highest-resolution `<picture>/<source>/srcset` variant plus computed CSS
  `background-image` URLs and JS-injected meta images.
- `scraper/media.py` discovers the real organiser page from aggregator source links,
  curated hints, or TinyFish web search; falls back to host homepage + `/about`
  rendered pages; uses WordPress featured-media/media-library + Jetpack CDN mirror
  for bot-protected WP sites; and blocks common application portals (Workday,
  SharePoint, Qualtrics, JotForm, Smartsheet, SuccessFactors, Oracle Cloud, etc.).
- Target 6 verification: Africa AiPreneur, AT Spark Africa, UnLtd, UNESCO-UNEVOC,
  Trust for Sustainable Living and EJS Center/Amujae all now have real stored WebP
  images (original 1024–2560px → final 1200×675 or native-capped width).
- Full remaining run (270 rows, 5 workers, ~47 min): **0 failed**, **179 real photos**,
  **91 logo-card fallbacks**; combined with target 6: **276 monogram → 0**,
  **185 now real source photos**, **91 logo-card fallbacks**. Whole DB: 407 real
  photos / 96 logo-card fallbacks / 0 missing image URLs.

### Fallback card UI fix

`src/components/OpportunityImage.tsx` card fallback now has `pb-8 pt-1`; a
browser-injected image failure on the Opportunities grid measured **12px** between
the organizer text and the bottom-left category tab (no overlap).

### Titles

`quality.shorten_title` + `src/lib/valueTitle.ts` `shortenTitle` enforce a soft
6–7 word target and hard 10-word cap on funding-value-led titles (parentheticals,
dash/colon subtitles, trailing years/ordinals and secondary clauses trimmed at clean
boundaries; no dangling pre/ conjunctions). Prompt/skill updated; 52 titles
backfilled; all 503 rows now ≤10 words.

### Public site

- Shared `PublicHeader` on `/` and `/opportunities`: `Home`, `Opportunities`,
  `How It Works`, `FAQ`; scroll-spy underlines (Home at hero, none at Live Catalog,
  How It Works/FAQ at their sections, Opportunities on the dedicated page); smooth
  in-page scroll + cross-page hash scroll; same rounded floating scroll treatment.
- Homepage order: Hero → statement band → Live Catalog → How It Works → FAQ.
- Live Catalog uses shared `OpportunityCard` with larger sizes; category tab sits
  cleanly; footer is a compact left/right layout with brand/tagline/Work With Us on
  left and contact/social/legal on right.
- Categories: Scholarship, Fellowship, Grant, Internship, Award, Competition,
  Conference, Workshop, Exchange, Volunteer; legacy `Awards` URLs/values map to
  `Award`; definitions guide AI classification, not filter prose.

### Commands / refresh

```bash
python -m pytest -q                        # 125 passed
node --test tests/*.test.mjs               # 50 passed
npm run build && npm run lint
python scraper/backfill_titles.py --dry-run
python scraper/backfill_titles.py
python scraper/backfill_media.py --dry-run --limit 10
python scraper/backfill_media.py --force --ids <id1>,<id2>
```

Remaining known gap: **96 logo-card fallbacks** (57 published / 39 drafts) where no
verified real official photo passed quality/vision checks (many are behind
application portals or only expose logos/flyers). Next cleanup pass should target
those 96 with the expanded portal blocklist + `_search_official_context`.

### Guardrails — do not repeat these mistakes

- Never insert/import opportunities with empty media fields; the UI will show a
  monogram tile. Run the media resolver or `backfill_media.py` and verify with
  `repair_media.py --verify` / the DB source counts.
- Never use static `requests` alone to judge a JS site's media; trigger Playwright
  on SPA shells or when no valid large photo is found.
- Never add stock/Pexels/Wikimedia/web-search images as a cover fallback; the
  approved fallback is `logo_card` with `manual_review:no_verified_photo`.
- Never let form/application portals (Workday, SharePoint, Qualtrics, JotForm,
  Submittable, Typeform, Smapply, Oracle Cloud, SuccessFactors, eRecruit, etc.)
  become the official host; update both host blocklists and resolve the real
  organiser site from the source link / hints / search.
- Never import the aggregator's own images; use aggregator pages only to find the
  official outbound page.
- Never remove the `pb-8` bottom clearance in `OpportunityImage` fallback cards
  (category tab overlap).
- Keep title limits in sync across `quality.py`, `valueTitle.ts`, and the vetting
  skill/prompt: 6–7 words preferred, hard cap 10.
- Keep the public homepage order (Hero → Statement band → Live Catalog → How It
  Works → FAQ), shared navbar item order (Home, Opportunities, How It Works, FAQ),
  shared navbar scroll treatment/scroll-spy, compact two-sided footer, and the
  10-category taxonomy (`Award` singular; legacy `Awards` normalises to it).
- Run `python -m pytest -q` (153), `node --test tests/*.test.mjs` (50), and
  `npm run build` before pushing; update this handover in the same commit as any
  pipeline or public-site rule change.

### Quality/accessibility/performance guardrails (2026-12-30)

- **Never publish institution-restricted opportunities** (exclusively current students/staff/
  alumni/members of one named university/college/organisation, internal university competitions,
  partner-institution-only programmes). University-hosted opportunities open to external
  applicants remain eligible — don't confuse hosting with restricting: requiring admission/holding
  an offer/being placed on that university's programme is a normal admission requirement, NOT an
  institution restriction. Ignore sub-benefit restrictions (e.g. financial aid limited to US
  citizens). Inspect the eligibility/FAQ/application text, not the title alone — the first
  backfill pass over-excluded 20 such university scholarships and had to restore them.
- **Never misclassify funding**: full PhD studentships/scholarships with international-student caps
  are full funding; "partial or full"/"up to 100%"/"50% or 100%" offers include a full option;
  generic "partially funded" wording with full tuition and self-funded flights stays eligible.
  Fixed-amount fee waivers/discounts (e.g. £7,500 waiver, 10–15% reduction) are modest partial
  awards and excluded for Scholarships. Validate against the official wording before unpublishing.
- **Never publish modest partial Scholarships** (small tuition discounts/percent waivers, fixed
  token amounts toward expensive degrees, stipend-only) that leave low-income students unable to
  afford the programme. Full tuition (even if flights are self-funded), full rides and
  most-major-expense scholarships stay eligible. Apply this gate to Scholarships only — not
  fellowships, internships, grants, conferences, competitions, exchanges, awards, workshops or
  volunteering.
- **Never treat unclear eligibility as broadly accessible**: keep it as a draft and record the
  missing criteria in `evidence.eligibility_screen` / `eligibility.notes`.
- **Never rely on one listing paragraph**: follow official FAQ/programme/application pages
  (`DEEP_EXTRACT_PAGES`, default 4), consolidate with source provenance (`evidence.sources`),
  preserve the official application link and never invent benefits/dates/costs/emails.
- **Never display broken fragments** ("Note: upcoming info", headings, ellipses, dangling words)
  or short benefit labels. Keep limit/schema/prompt/skill/frontend/docs in sync: About 90–160
  words, 8 benefits/activities/notes, `Application:`/`After selection:` activity prefixes,
  approximate key-date flag, contact-email sentence in Notes.
- **Never use `select('*')` for catalogue lists** or load the whole table to open one
  opportunity. Use the light projected cached queries, `getOpportunityById`, published filter at
  DB level, homepage `.limit(20)` preview, and coalesced auth/hydration. Never save an admin
  edit/publish/featured toggle from a projected list row — load the full row first.
- **Never bulk-delete violating existing rows**: `backfill_quality.py --apply` sets
  `published=false` with reasons in evidence so saved opportunities/sprints/foreign keys survive.
  Preview with `--dry-run` first; keep AI classification before unpublish when AI is enabled.
- Apply `supabase/migrations/20261230020000_performance_and_accessibility.sql` in Supabase SQL
  editor (additive indexes; REST service key cannot run DDL).
- Full investigation, verification matrix, results and remaining weaknesses:
  [`docs/QUALITY_AND_PERFORMANCE_2026-12-30.md`](QUALITY_AND_PERFORMANCE_2026-12-30.md).
