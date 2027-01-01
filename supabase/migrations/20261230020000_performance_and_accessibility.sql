-- Eureka 2026-12-30: query performance indexes for the public catalogue,
-- homepage preview, featured section, admin list and opportunity detail page.
--
-- Additive and idempotent. No table/column is dropped and no existing RLS
-- policy is changed. Apply in the Supabase SQL editor (DDL cannot be applied
-- through the REST service key used by the scraper/frontend).
--
-- Context: the frontend used to download `select('*')` for every opportunity
-- (~3 MB) on every page navigation. The app now projects light list columns,
-- filters published rows at the database level, caches responses and fetches
-- one full row by id for detail pages. These indexes back those queries:
--   * public list:   published filter + created_at desc / deadline_date asc
--   * closing soon:  published + deadline_date asc (partial index)
--   * featured:      published + featured + deadline_date
--   * admin drafts:  published asc / created_at desc
--   * detail page:   primary key lookup on id (already indexed)
--   * saved rows:    saved_opportunities(user_id)

create index if not exists opportunities_published_created_idx
  on public.opportunities (created_at desc)
  where published = true;

create index if not exists opportunities_published_deadline_idx
  on public.opportunities (deadline_date)
  where published = true;

create index if not exists opportunities_featured_deadline_idx
  on public.opportunities (featured, deadline_date)
  where published = true;

create index if not exists opportunities_published_category_idx
  on public.opportunities (lower(category))
  where published = true;

create index if not exists opportunities_admin_order_idx
  on public.opportunities (published, created_at desc);

create index if not exists opportunities_next_recheck_idx
  on public.opportunities (next_recheck_at)
  where published = true;

create index if not exists saved_opportunities_user_idx
  on public.saved_opportunities (user_id);

create index if not exists analytics_events_created_idx
  on public.analytics_events (created_at desc);

-- Keep planner statistics fresh after bulk quality/backfill updates.
analyze public.opportunities;
