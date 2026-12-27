-- Eureka scraper pipeline v2 (2026-12-26)
--
-- Fixes the production failure modes documented in docs/REVIEW-2026-12-26.md:
--   * durable candidate queue + rejection memory (no re-vetting the same hubs)
--   * verified evidence quotes and explicit application-cycle status
--   * programme-series keys for recurring annual editions
--   * source provenance for every scraped opportunity
--
-- Idempotent: safe to run more than once in the Supabase SQL editor.
-- The scraper degrades gracefully until this migration is applied, but the new
-- fields are omitted from inserts in that mode.

-- ------------------------------------------------ opportunity quality fields
alter table public.opportunities
  add column if not exists organizer text default '',
  add column if not exists cycle_label text default '',
  add column if not exists program_key text default '',
  add column if not exists deadline_status text default 'unknown',
  add column if not exists evidence jsonb default '{}'::jsonb,
  add column if not exists extraction_confidence int,
  add column if not exists verified_at timestamptz,
  add column if not exists last_checked_at timestamptz,
  add column if not exists source_url text default '',
  add column if not exists source_name text default '';

create index if not exists opportunities_program_key_idx
  on public.opportunities (program_key)
  where program_key <> '';

create index if not exists opportunities_deadline_status_idx
  on public.opportunities (deadline_status);

-- ------------------------------------------------ durable candidate queue
create table if not exists public.scrape_candidates (
  id bigserial primary key,
  url text not null,
  canonical_url text not null unique,
  source text not null default 'unknown',
  status text not null default 'queued'
    check (status in ('queued', 'approved', 'rejected', 'duplicate', 'needs_review', 'ignored')),
  reject_stage text not null default '',
  reject_kind text not null default '',
  reject_reason text not null default '',
  title text not null default '',
  attempts int not null default 0,
  discovered_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  last_attempted_at timestamptz,
  next_retry_at timestamptz,
  opportunity_id uuid references public.opportunities(id) on delete set null,
  content_hash text not null default '',
  meta jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists scrape_candidates_status_retry_idx
  on public.scrape_candidates (status, next_retry_at);

create index if not exists scrape_candidates_last_attempted_idx
  on public.scrape_candidates (last_attempted_at desc);

alter table public.scrape_candidates enable row level security;

drop policy if exists "scrape_candidates read admin" on public.scrape_candidates;
create policy "scrape_candidates read admin" on public.scrape_candidates
  for select using (public.is_admin());

revoke all on public.scrape_candidates from anon;

-- Backfill programme keys for existing rows is intentionally left to
-- scraper/backfill_dedup.py (it uses the same normalizer as the scraper and
-- reports conflicts instead of silently overwriting rows).
