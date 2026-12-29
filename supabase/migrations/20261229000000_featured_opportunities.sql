-- Eureka featured opportunities (2026-12-29)
--
-- Stores the admin-selected "featured" status on existing opportunity records so
-- admins can curate which published opportunities are highlighted to students.
--
-- No new RLS policy is needed: existing policies already allow public SELECT of
-- published rows and admin writes on public.opportunities.
--
-- Idempotent: safe to rerun in the Supabase SQL editor.

alter table public.opportunities
  add column if not exists featured boolean not null default false;

create index if not exists opportunities_featured_idx
  on public.opportunities (featured)
  where featured = true;
