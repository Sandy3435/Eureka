-- ============================================================================
-- EUREKA — ONE-TIME APPLY BUNDLE (2026-12-27)
--
-- Paste this ENTIRE file into Supabase Dashboard -> SQL Editor -> New query -> Run.
-- It is idempotent and combines, in order:
--   1. supabase/migrations/20261226000000_scraper_pipeline_v2.sql
--   2. supabase/migrations/20261227000000_automation_analytics.sql
--
-- Prerequisites (already applied in this project): schema.sql, fix_rls.sql,
-- v1_schema.sql, security_hardening.sql (public.is_admin() must exist).
--
-- After running this:
--   python scraper/backfill_dedup.py
--   python scraper/audit_catalog.py
-- ============================================================================

-- ============================================================================
-- 1) SCRAPER PIPELINE V2
-- ============================================================================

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

-- ============================================================================
-- 2) AUTOMATION SCHEDULE + ANALYTICS
-- ============================================================================

alter table public.opportunities
  add column if not exists next_recheck_at timestamptz;

create index if not exists opportunities_next_recheck_idx
  on public.opportunities (next_recheck_at)
  where published is true;

create table if not exists public.analytics_events (
  id bigserial primary key,
  event_name text not null check (char_length(event_name) between 1 and 64),
  user_id uuid default auth.uid() references auth.users(id) on delete set null,
  anon_id text not null default '',
  entity_type text not null default '',
  entity_id text not null default '',
  source text not null default '',
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists analytics_events_name_time_idx
  on public.analytics_events (event_name, created_at desc);

create index if not exists analytics_events_entity_idx
  on public.analytics_events (entity_type, entity_id, created_at desc);

create index if not exists analytics_events_user_idx
  on public.analytics_events (user_id, created_at desc)
  where user_id is not null;

alter table public.analytics_events enable row level security;

drop policy if exists "analytics insert public" on public.analytics_events;
create policy "analytics insert public" on public.analytics_events
  for insert to anon, authenticated
  with check (
    char_length(event_name) between 1 and 64
    and char_length(anon_id) <= 64
    and char_length(entity_type) <= 40
    and char_length(entity_id) <= 128
    and char_length(source) <= 64
    and pg_column_size(metadata) <= 4096
    and (user_id is null or user_id = auth.uid())
  );

drop policy if exists "analytics read admin" on public.analytics_events;
create policy "analytics read admin" on public.analytics_events
  for select to authenticated
  using (public.is_admin());

revoke all on public.analytics_events from anon;
grant insert on public.analytics_events to anon, authenticated;
grant select on public.analytics_events to authenticated;
grant usage, select on sequence public.analytics_events_id_seq to anon, authenticated;

create or replace view public.analytics_daily
with (security_invoker = true) as
select
  date_trunc('day', created_at) as day,
  event_name,
  entity_type,
  count(*) as events,
  count(distinct coalesce(user_id::text, nullif(anon_id, ''))) as people
from public.analytics_events
group by 1, 2, 3;

revoke all on public.analytics_daily from anon;
grant select on public.analytics_daily to authenticated;
