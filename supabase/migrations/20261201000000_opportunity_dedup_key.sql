-- Dedup hardening for public.opportunities.
--
-- Run this once in the Supabase SQL editor (or `supabase db push`). It is safe to
-- run more than once.
--
-- The scraper also works without this migration (it falls back to in-memory
-- dedup), but with it duplicates are prevented at the database level even when two
-- scraper runs overlap.
--
-- After running this, run `python scraper/backfill_dedup.py` to fill dedup_key for
-- existing rows (the Python canonicalizer is the source of truth).

-- 1) Canonical application URL used as the duplicate key.
alter table public.opportunities
    add column if not exists dedup_key text;

-- 2) One row per canonical application URL. NULL keys are allowed (rows created
--    before the migration/backfill).
create unique index if not exists opportunities_dedup_key_uidx
    on public.opportunities (dedup_key)
    where dedup_key is not null;

-- 3) Fast fuzzy title lookups (second-pass dedup + admin search).
create extension if not exists pg_trgm;
create index if not exists opportunities_title_trgm_idx
    on public.opportunities using gin (title gin_trgm_ops);

-- 4) Deadline scans (cleanup publishes/unpublishes by deadline).
create index if not exists opportunities_deadline_date_idx
    on public.opportunities (deadline_date);

-- Check for pre-existing duplicate URLs before trusting the unique index:
--   select dedup_key, count(*) from public.opportunities
--   where dedup_key is not null group by 1 having count(*) > 1;
