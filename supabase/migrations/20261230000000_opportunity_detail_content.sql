-- Eureka opportunity detail content + official media (2026-12-30)
--
-- Stores the structured detail content and official page media used by the
-- opportunity detail redesign. Existing rows are backfilled by
-- scraper/backfill_detail.py; the scraper also bridges these fields into
-- evidence.detail until this migration is applied.
--
-- No new RLS policy is needed: existing policies already allow public SELECT of
-- published rows and admin writes on public.opportunities.
--
-- Idempotent: safe to rerun in the Supabase SQL editor.

alter table public.opportunities
  add column if not exists about text default '',
  add column if not exists benefits text[] default '{}'::text[],
  add column if not exists activities text[] default '{}'::text[],
  add column if not exists key_dates jsonb default '[]'::jsonb,
  add column if not exists notes text[] default '{}'::text[],
  add column if not exists contact_email text default '',
  add column if not exists image_url text default '',
  add column if not exists image_alt text default '',
  add column if not exists image_source text default '',
  add column if not exists organizer_logo_url text default '';
