-- Automated recheck scheduling + product analytics (2026-12-27)
--
-- Supports the owner decisions:
--   * no mandatory human review gate (verified rows publish automatically)
--   * rolling rows may publish with verified open evidence and are rechecked weekly
--   * link/deadline rechecks are scheduled via opportunities.next_recheck_at
--   * view / save / apply-click / search events feed ranking and partner reporting
--
-- Idempotent. Requires public.is_admin() (security migration earlier).

alter table public.opportunities
  add column if not exists next_recheck_at timestamptz;

create index if not exists opportunities_next_recheck_idx
  on public.opportunities (next_recheck_at)
  where published is true;

-- ------------------------------------------------------------ analytics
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

-- Anyone (including signed-out visitors) may append one event; no one can read
-- another user's events through the API. Admins can read aggregates/rows.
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

-- Optional convenience view for the admin dashboard (security_invoker keeps RLS).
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
