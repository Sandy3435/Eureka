-- Run history for the scraper so silent failures become visible.
--
-- Apply in the Supabase SQL editor. The scraper degrades gracefully if this table
-- is missing (it just logs a warning).

create table if not exists public.scrape_runs (
  id uuid primary key default gen_random_uuid(),
  started_at timestamptz not null,
  finished_at timestamptz not null default now(),
  duration_seconds int,
  target int,
  discovered int default 0,
  vetted int default 0,
  added int default 0,
  sessions_added int default 0,
  rejected int default 0,
  rejected_by_stage jsonb default '{}'::jsonb,
  gemini_model text default '',
  fetch_mode text default '',
  stop_reason text default '',
  status text default 'ok' check (status in ('ok', 'empty', 'timeout', 'error')),
  notes text default ''
);

create index if not exists scrape_runs_started_idx
  on public.scrape_runs (started_at desc);

alter table public.scrape_runs enable row level security;

drop policy if exists "scrape_runs read admin" on public.scrape_runs;
create policy "scrape_runs read admin" on public.scrape_runs
  for select using (public.is_admin());
