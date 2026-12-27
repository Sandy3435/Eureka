-- Eureka scraper scaling (2026-12-28)
--
-- Adds:
--   * structured candidate queue columns (external id / normalized title /
--     stored clean text / published date / platform / score) so discovery and
--     vetting are decoupled and dedup happens before fetching or LLM calls;
--   * persistent per-source state (last_checked_at, etag, last_modified,
--     next_check_at, cursor, metrics) replacing the 12-hour rotation clock.
--
-- Does NOT alter public.opportunities or public.info_sessions schemas.
-- Idempotent: safe to run more than once in the Supabase SQL editor.

-- ------------------------------------------------ candidate queue extensions
alter table public.scrape_candidates
  add column if not exists external_id text not null default '',
  add column if not exists normalized_title text not null default '',
  add column if not exists published_at timestamptz,
  add column if not exists content_text text not null default '',
  add column if not exists source_platform text not null default '',
  add column if not exists score int not null default 0;

create index if not exists scrape_candidates_external_id_idx
  on public.scrape_candidates (source_platform, external_id)
  where external_id <> '';

create index if not exists scrape_candidates_normalized_title_idx
  on public.scrape_candidates (normalized_title)
  where normalized_title <> '';

create index if not exists scrape_candidates_source_status_idx
  on public.scrape_candidates (source, status, last_seen_at desc);

-- ------------------------------------------------ persistent source state
create table if not exists public.scraper_sources (
  url text primary key,
  method text not null default '',
  etag text not null default '',
  last_modified text not null default '',
  last_checked_at timestamptz,
  next_check_at timestamptz,
  last_status text not null default '',
  last_error text not null default '',
  cursor jsonb not null default '{}'::jsonb,
  metrics jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists scraper_sources_next_check_idx
  on public.scraper_sources (next_check_at);

alter table public.scraper_sources enable row level security;

drop policy if exists "scraper_sources read admin" on public.scraper_sources;
create policy "scraper_sources read admin" on public.scraper_sources
  for select using (public.is_admin());

revoke all on public.scraper_sources from anon;
grant select on public.scraper_sources to authenticated;
