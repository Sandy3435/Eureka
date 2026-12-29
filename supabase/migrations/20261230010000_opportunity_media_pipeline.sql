-- Eureka opportunity media pipeline (official imagery metadata + storage bucket)
--
-- Adds the visual metadata columns the scraper / backfill CLI persist and
-- creates the public `opportunity-media` Supabase Storage bucket used to
-- re-host optimized opportunity pictures (hero WebP variants + SVG logo/monogram
-- cards + organizer logos).
--
-- Idempotent and additive: safe to rerun in the Supabase SQL editor. The
-- scraper and backfill script also mirror the same payload into
-- `evidence.detail` (camelCase bridge), so the UI works even before this
-- migration is applied.
--
-- Free tier: Supabase Storage includes 1 GB storage + 5 GB egress/month on the
-- free plan; hero variants are capped at 1200px WebP and SVG cards are tiny.

alter table public.opportunities
  add column if not exists image_url text default '',
  add column if not exists image_alt text default '',
  add column if not exists image_source text default '',
  add column if not exists image_attribution text default '',
  add column if not exists image_status text default '',
  add column if not exists image_checked_at text default '',
  add column if not exists image_hash text default '',
  add column if not exists image_width integer,
  add column if not exists image_height integer,
  add column if not exists image_bytes bigint,
  add column if not exists image_format text default '',
  add column if not exists image_variants jsonb default '{}'::jsonb,
  add column if not exists image_original_url text default '',
  add column if not exists organizer_logo_url text default '',
  add column if not exists logo_source text default '';

comment on column public.opportunities.image_source is
  'og_image | json_ld | content_img | logo_card | stock | monogram | official | listing | admin_upload';
comment on column public.opportunities.image_status is
  'ready | fallback | failed | missing | removed';
comment on column public.opportunities.image_variants is
  'Responsive WebP variant URLs keyed by width: {"480": "...", "800": "...", "1200": "..."}';
comment on column public.opportunities.logo_source is
  'svg_logo | apple_touch_icon | manifest_icon | json_ld_logo | header_logo | icon | favicon | google_s2 | duckduckgo | official | listing | admin_upload';
comment on column public.opportunities.image_checked_at is
  'ISO timestamp of the last successful media check/backfill';

create index if not exists opportunities_image_status_idx
  on public.opportunities (image_status)
  where published = true;

-- Public media bucket (created/managed via Storage API as well).
do $$
begin
  if exists (select 1 from information_schema.schemata where schema_name = 'storage') then
    insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
    values (
      'opportunity-media',
      'opportunity-media',
      true,
      10485760,
      array['image/webp', 'image/png', 'image/jpeg', 'image/svg+xml', 'image/gif']
    )
    on conflict (id) do update
      set public = true,
          file_size_limit = excluded.file_size_limit,
          allowed_mime_types = excluded.allowed_mime_types;
  end if;
end
$$;

-- Storage object policies: public read; only admins can upload/replace/delete
-- through the browser client (the service-role scraper bypasses RLS).
do $$
begin
  if not exists (
    select 1 from information_schema.tables
    where table_schema = 'storage' and table_name = 'objects'
  ) then
    return;
  end if;

  execute 'drop policy if exists "opportunity media public read" on storage.objects';
  execute $pol$
    create policy "opportunity media public read" on storage.objects
      for select using (bucket_id = 'opportunity-media')
  $pol$;

  if to_regprocedure('public.is_admin()') is not null then
    execute 'drop policy if exists "opportunity media admin insert" on storage.objects';
    execute $pol$
      create policy "opportunity media admin insert" on storage.objects
        for insert to authenticated
        with check (bucket_id = 'opportunity-media' and public.is_admin())
    $pol$;

    execute 'drop policy if exists "opportunity media admin update" on storage.objects';
    execute $pol$
      create policy "opportunity media admin update" on storage.objects
        for update to authenticated
        using (bucket_id = 'opportunity-media' and public.is_admin())
        with check (bucket_id = 'opportunity-media' and public.is_admin())
    $pol$;

    execute 'drop policy if exists "opportunity media admin delete" on storage.objects';
    execute $pol$
      create policy "opportunity media admin delete" on storage.objects
        for delete to authenticated
        using (bucket_id = 'opportunity-media' and public.is_admin())
    $pol$;
  end if;
end
$$;
