# Eureka scraper

Discovers, vets and inserts scholarship/fellowship/internship opportunities into
Supabase. High-confidence, fully-funded, still-open opportunities are
auto-published; everything else is saved as a draft for admin review.

> Operations, architecture, pitfalls and the runbook live in
> [`docs/HANDOVER.md`](../docs/HANDOVER.md). Update it with any scraper change.

```bash
python scraper/main.py --limit 25          # target 25 new opportunities
python scraper/main.py --limit 5 --max-seconds 420
```

## Pipeline

```
discovery ──► fetch ──► vet ──► validate ──► dedup ──► insert (auto-publish or draft)
```

1. **Discovery**
   * `queries.txt` — search queries (TinyFish Search, DuckDuckGo fallback)
   * `feeds.txt` — RSS feeds
   * `sitemaps.txt` — official sitemaps; only funding/application-looking slugs are queued, newest first
   * `sources.txt` — watched official/aggregator pages (rotated, 8 per run)
   * user profiles → generated queries
2. **Fetch** — a free-first waterfall:
   1. PDF → `pypdf` text extraction (blank/scanned PDFs are skipped)
   2. local `requests` + `trafilatura` (BeautifulSoup `<main>`/`<body>` fallback
      when trafilatura returns under 250 chars, so short announcements survive)
   3. `Jina Reader` after a 3s pause (free)
   4. TinyFish / Context.dev (small daily quotas; saved for tough sites)
   5. Playwright (local browser)
3. **Vet** — Gemini extracts and applies the 3-stage funnel in
   `.opencode/skills/scholarship-vetter/SKILL.md`; Groq independently audits
   approvals and is the fallback vetter.
4. **Validate** — Pydantic schema, deadline normalisation, application-link
   liveness check, country/education normalisation.
5. **Dedup** — canonical URL key (`dedup_key`) + fuzzy title matching, checked in
   memory and against the database.
6. **Insert** — auto-publish when fully funded, `match >= AUTO_PUBLISH_MIN_MATCH`
   (default 85), still open, and eligibility is stated (countries + study level);
   otherwise `published = false` for admin review. Unknown eligibility is stored
   empty — never defaulted to Global / All Levels. `match` stores the priority
   score (fully-funded + Global/African highest).
7. **Report** — one `scrape_runs` row per run; optional webhook alert when a run
   adds nothing, times out, or the AI is unavailable.

## Outcome follow-ups

`python scraper/followups.py` calls the `sprint_outcome_followups()` SQL function to
notify accepted sprint students who have not reported an outcome (scheduled daily
by `.github/workflows/followups.yml`).

## Providers and limits

| Provider | Role | Free-tier limit | Failure behaviour |
|---|---|---|---|
| Local fetch (`requests` + `trafilatura`) | Primary page fetch | none | Jina Reader, then managed fetchers |
| Jina Reader (`r.jina.ai`) | Free fallback renderer | fair-use | managed fetchers |
| TinyFish Search | Query → URLs | generous / day | DuckDuckGo fallback |
| TinyFish Fetch | Managed page render | ~150 fetches/day (`429`, resets 00:00 UTC) | marked exhausted → Context.dev → Playwright |
| Context.dev | Second managed fetcher (markdown + links) | 2 concurrent, free credits (`402` when spent) | 429 retried; 402 disables → Playwright |
| Gemini (`gemini-3.5-flash-lite`) | Primary vetter/extractor | free tier, intermittent 503 | probe picks a live model; Groq fallback |
| Groq (`qwen/qwen3.8-27b`) | Second-opinion auditor + fallback | 7k tokens/min | honours `Retry-After` |
| Playwright (local Chromium) | Last-resort rendering | none (CPU) | page rejected if it fails |
| Supabase | Storage (`opportunities`, `info_sessions`, `sourcing`) | project limits | insert failure rejects the row |

`FETCH_BUDGET_PER_RUN` (default 60) caps managed fetches per run so the daily
allowance is spread across scheduled runs.

## Environment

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
LOCAL_FETCH=1          # set 0 to disable direct fetching
AUTO_PUBLISH=1         # 0 = keep every scrape as a draft
AUTO_PUBLISH_MIN_MATCH=85
ALERT_WEBHOOK_URL=     # optional Slack/Discord webhook for empty/timeout runs
```

## Database setup

Apply the scraper migrations in the Supabase SQL editor, then backfill existing rows.
The platform security migration should already be applied (see the root README):

```bash
# in Supabase SQL editor
#   supabase/migrations/20261207000000_security_hardening.sql
#   supabase/migrations/20261201000000_opportunity_dedup_key.sql
#   supabase/migrations/20261201010000_scrape_runs.sql

python scraper/backfill_dedup.py
```

Without the migrations the scraper still runs; it falls back to in-memory dedup
and skips the run-history insert.

## Tests

```bash
pip install -r scraper/requirements-dev.txt
python -m pytest -q
```

Pure functions (URL canonicalisation, title similarity, schema validation, HTML
extraction, robots/block heuristics) are covered offline. CI runs them on every
push (`.github/workflows/tests.yml`).

## Scheduling

`.github/workflows/scrape.yml` runs twice daily (06:00 and 14:00 UTC) with
`--limit 25` and a 900-second (15-minute) wall-clock cap inside a 30-minute job.

## Fetch safety

The scraper follows links from untrusted pages, so every fetch is checked before
it leaves the runner: only `http(s)`, only ports 80/443, and only public IPs.
Loopback, RFC1918, link-local, cloud metadata hosts and private hostnames are
rejected, including after redirects. Fetched page text is delimited and marked as
untrusted in every AI prompt to reduce prompt-injection risk.
