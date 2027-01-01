-- Eureka catalogue audit fixes (2026-12-31)
--
-- Adds explicit publication status + draft_reason columns, hardens the unique
-- canonical-URL dedup index, and adds/verifies indexes used by the public list,
-- detail lookup, admin dashboard and expiration cleanup.
--
-- Idempotent: safe to rerun in the Supabase SQL editor.

-- 1) Explicit status + draft_reason (kept in sync with the existing `published`
--    boolean for backwards compatibility).
alter table public.opportunities
  add column if not exists status text default 'draft',
  add column if not exists draft_reason text default '';

update public.opportunities
set status = case
      when published is true then 'published'
      when coalesce(evidence->'review'->>'status', '') in ('expired', 'archived')
        then evidence->'review'->>'status'
      else 'draft'
    end,
    draft_reason = case
      when published is true then ''
      when coalesce(evidence->'review'->>'explanation', '') <> ''
        then evidence->'review'->>'explanation'
      when jsonb_typeof(evidence->'review'->'draft_reasons') = 'array'
        then array_to_string(
          array(select jsonb_array_elements_text(evidence->'review'->'draft_reasons')),
          ','
        )
      else coalesce(draft_reason, '')
    end
where status is null or status = '' or status = 'draft';

-- 2) Canonical official URL uniqueness (dedup_key is written by the scraper and
--    cleanup scripts using url_utils.canonicalize_url: strips utm_*, fragments,
--    trailing slashes, protocol/www and sorts remaining query params).
alter table public.opportunities
  add column if not exists dedup_key text;

create unique index if not exists opportunities_dedup_key_uidx
  on public.opportunities (dedup_key)
  where dedup_key is not null and dedup_key <> '';

-- 3) Lookup/performance indexes.
create index if not exists opportunities_status_idx
  on public.opportunities (status);

create index if not exists opportunities_published_deadline_idx
  on public.opportunities (deadline_date)
  where published = true;

create index if not exists opportunities_status_deadline_idx
  on public.opportunities (status, deadline_date);

create index if not exists opportunities_created_at_idx
  on public.opportunities (created_at desc);

create index if not exists opportunities_published_created_idx
  on public.opportunities (created_at desc)
  where published = true;

create index if not exists opportunities_admin_order_idx
  on public.opportunities (published, created_at desc);

create index if not exists opportunities_deadline_date_idx
  on public.opportunities (deadline_date);

-- Trigram index for admin search over title + organizer (case-insensitive).
create extension if not exists pg_trgm;
create index if not exists opportunities_title_trgm_idx
  on public.opportunities using gin (title gin_trgm_ops);
create index if not exists opportunities_organizer_trgm_idx
  on public.opportunities using gin (organizer gin_trgm_ops);

analyze public.opportunities;
