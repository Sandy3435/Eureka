-- ============================================================================
-- Eureka security hardening (apply after schema.sql / fix_rls.sql / v1_schema.sql)
--
-- Run once in the Supabase SQL editor. Idempotent: safe to re-run.
--
-- This migration fixes privilege escalation and over-broad RLS:
--   * signup metadata can no longer choose an admin/mentor role
--   * users can no longer update their own `profiles.role`
--   * access codes are stored as SHA-256 hashes in a private table, never in git
--   * drafts are no longer readable by non-admins
--   * mentors can no longer read every student profile
--   * sprint enrollment is capacity-checked atomically and no longer leaks ids
--   * booking/reply notifications are created by database triggers, not browsers
-- ============================================================================

-- ---------------------------------------------------------------- roles -----
-- Ensure student / mentor / admin is the only role set, without duplicating the
-- constraint on repeated runs.
do $$
declare
  c record;
begin
  for c in
    select conname from pg_constraint
    where conrelid = 'public.profiles'::regclass
      and contype = 'c'
      and pg_get_constraintdef(oid) like '%role%'
  loop
    execute format('alter table public.profiles drop constraint %I', c.conname);
  end loop;
end $$;

alter table public.profiles
  add constraint profiles_role_check
  check (role in ('student', 'mentor', 'admin'));

-- -------------------------------------------------------- signup trigger ----
-- NEVER trust raw_user_meta_data->>'role'. It is controlled by the browser and
-- was previously copied straight into profiles.role (instant self-admin).
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  insert into public.profiles (id, email, name, role)
  values (
    new.id,
    new.email,
    coalesce(new.raw_user_meta_data->>'name', ''),
    'student'
  )
  on conflict (id) do update
    set email = excluded.email,
        name = coalesce(nullif(excluded.name, ''), profiles.name);
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ------------------------------------------------------ helper functions ----
create or replace function public.is_admin()
returns boolean
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.profiles
    where id = auth.uid() and role = 'admin'
  );
$$;

create or replace function public.is_mentor()
returns boolean
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.profiles
    where id = auth.uid() and role in ('mentor', 'admin')
  );
$$;

create or replace function public.is_sprint_mentor(sid text)
returns boolean
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select exists (
    select 1 from public.sprints s
    where s.id = sid and (s.mentor_ids ? auth.uid()::text)
  );
$$;

-- Aggregate enrollment counts without exposing every student's user id.
create or replace function public.sprint_enrollment_counts()
returns table (sprint_id text, enrolled int)
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select e.sprint_id, count(*)::int
  from public.sprint_enrollments e
  group by e.sprint_id;
$$;

revoke all on function public.sprint_enrollment_counts() from public, anon;
grant execute on function public.sprint_enrollment_counts() to authenticated;

-- ------------------------------------------------------- profiles access ----
-- Recreate the core profile policies so this migration also repairs a database
-- that only ran part of the setup (a missing insert policy made new signups
-- fail with "new row violates row-level security policy for table profiles").
drop policy if exists "profiles read own" on public.profiles;
create policy "profiles read own" on public.profiles
  for select using (auth.uid() = id);

drop policy if exists "profiles read all admin" on public.profiles;
create policy "profiles read all admin" on public.profiles
  for select using (public.is_admin());

drop policy if exists "profiles insert own" on public.profiles;
create policy "profiles insert own" on public.profiles
  for insert with check (auth.uid() = id and role = 'student');

drop policy if exists "profiles update own" on public.profiles;
create policy "profiles update own" on public.profiles
  for update using (auth.uid() = id) with check (auth.uid() = id);

drop policy if exists "profiles update admin" on public.profiles;
create policy "profiles update admin" on public.profiles
  for update using (public.is_admin()) with check (public.is_admin());

-- Remove orphan profiles left behind when an auth user was deleted on a
-- deployment whose FK was missing ON DELETE CASCADE, then restore the cascade.
delete from public.profiles p
where not exists (select 1 from auth.users u where u.id = p.id);

alter table public.profiles drop constraint if exists profiles_id_fkey;
alter table public.profiles
  add constraint profiles_id_fkey
  foreign key (id) references auth.users(id) on delete cascade;

-- Backfill profiles for accounts created while the signup trigger/policy was
-- missing. Role is always student; promote real admins afterwards.
insert into public.profiles (id, email, name, role)
select
  u.id,
  u.email,
  coalesce(u.raw_user_meta_data->>'name', u.email),
  'student'
from auth.users u
where not exists (select 1 from public.profiles p where p.id = u.id)
on conflict (id) do nothing;

-- Users may edit their own profile fields, but not `role`, `email` or anything
-- that drives authorization. Column grants are enforced in addition to RLS.
revoke update on public.profiles from anon, authenticated;
do $$
declare
  editable text;
begin
  select string_agg(quote_ident(column_name), ', ')
  into editable
  from information_schema.columns
  where table_schema = 'public'
    and table_name = 'profiles'
    and column_name in (
      'name', 'first_name', 'last_name', 'bio', 'gpa', 'sat', 'act',
      'intended_major', 'graduation_year', 'first_gen', 'low_income', 'urm',
      'interests', 'target_schools', 'location', 'avatar_url', 'updated_at',
      'schools', 'activities', 'country_of_origin', 'country_of_residence',
      'nationality', 'education_level'
    );
  if editable is not null then
    execute 'grant update (' || editable || ') on public.profiles to authenticated';
  end if;
end $$;

revoke delete on public.profiles from anon, authenticated;

-- Mentors previously could read every profile (GPA, income flags, etc.).
-- The mentor dashboard only needs booking/enrollment rows, so remove the
-- blanket policy. Admins still see all profiles through is_admin().
drop policy if exists "profiles read all mentor" on public.profiles;

-- ------------------------------------------------------ content visibility --
-- Drafts are admin-only. The public catalogue reads published rows; the admin
-- dashboard still sees drafts because is_admin() is true for admins.
drop policy if exists "opps read all" on public.opportunities;
drop policy if exists "opps read published or admin" on public.opportunities;
create policy "opps read published or admin" on public.opportunities
  for select using (published is not false or public.is_admin());

drop policy if exists "courses read all" on public.courses;
drop policy if exists "courses read published or admin" on public.courses;
create policy "courses read published or admin" on public.courses
  for select using (published is not false or public.is_admin());

drop policy if exists "services read all" on public.services;
drop policy if exists "services read published or admin" on public.services;
create policy "services read published or admin" on public.services
  for select using (published is not false or public.is_admin());

-- ------------------------------------------------------ sprint enrollment ---
-- Only the student, the sprint's mentors, and admins may read enrollment rows.
drop policy if exists "enrollments read all" on public.sprint_enrollments;
drop policy if exists "enrollments read own mentor admin" on public.sprint_enrollments;
create policy "enrollments read own mentor admin" on public.sprint_enrollments
  for select using (
    auth.uid() = user_id
    or public.is_admin()
    or public.is_sprint_mentor(sprint_id)
  );

-- Enforce capacity atomically. Without the advisory lock two concurrent joins
-- can both pass the count check and overfill a cohort.
create or replace function public.enforce_sprint_capacity()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  cap int;
  is_open boolean;
  taken int;
begin
  perform pg_advisory_xact_lock(hashtext(new.sprint_id));

  select capacity, published into cap, is_open
  from public.sprints where id = new.sprint_id;

  if not found then
    raise exception 'sprint not found';
  end if;
  if is_open is false then
    raise exception 'sprint is not open';
  end if;
  if cap is not null and cap > 0 then
    select count(*) into taken
    from public.sprint_enrollments
    where sprint_id = new.sprint_id;
    if taken >= cap then
      raise exception 'sprint is full';
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists enforce_sprint_capacity on public.sprint_enrollments;
create trigger enforce_sprint_capacity
  before insert on public.sprint_enrollments
  for each row execute function public.enforce_sprint_capacity();

-- ------------------------------------------------------------- access codes --
-- Hashes only. No plaintext code is stored in git, the client bundle or this
-- table. Create codes from the SQL editor (as the service/postgres role):
--
--   insert into public.access_codes (code_hash, role, label)
--   values (
--     encode(sha256(convert_to(upper(trim('REPLACE-WITH-A-LONG-RANDOM-CODE')), 'UTF8')), 'hex'),
--     'admin',
--     'Owner bootstrap'
--   );
--
-- Share the plaintext code privately, then discard it.
create table if not exists public.access_codes (
  code_hash text primary key,
  role text not null check (role in ('mentor', 'admin')),
  label text default '',
  active boolean not null default true,
  uses int not null default 0,
  last_used_at timestamptz,
  created_at timestamptz default now()
);

alter table public.access_codes enable row level security;
revoke all on public.access_codes from anon, authenticated;

create table if not exists public.access_code_attempts (
  id bigserial primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  attempted_at timestamptz not null default now()
);

alter table public.access_code_attempts enable row level security;
revoke all on public.access_code_attempts from anon, authenticated;
create index if not exists access_code_attempts_user_time_idx
  on public.access_code_attempts (user_id, attempted_at desc);

create or replace function public.redeem_access_code(code text)
returns json
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  uid uuid := auth.uid();
  clean text := upper(trim(coalesce(code, '')));
  code_hash_value text;
  next_role text;
  recent int;
begin
  if uid is null then
    return json_build_object('ok', false, 'error', 'Not authenticated');
  end if;

  -- Simple per-user brute-force brake: 10 attempts per 15 minutes.
  delete from public.access_code_attempts
  where user_id = uid and attempted_at < now() - interval '1 day';

  select count(*) into recent
  from public.access_code_attempts
  where user_id = uid and attempted_at > now() - interval '15 minutes';

  if recent >= 10 then
    return json_build_object('ok', false, 'error', 'Too many attempts. Try again later.');
  end if;

  insert into public.access_code_attempts (user_id) values (uid);

  if clean = '' then
    return json_build_object('ok', false, 'error', 'Enter an access code.');
  end if;

  code_hash_value := encode(sha256(convert_to(clean, 'UTF8')), 'hex');

  select role into next_role
  from public.access_codes
  where code_hash = code_hash_value and active;

  if next_role is null then
    return json_build_object('ok', false, 'error', 'Invalid access code.');
  end if;

  update public.profiles
  set role = next_role, updated_at = now()
  where id = uid;

  if not found then
    return json_build_object('ok', false, 'error', 'Profile not found. Contact support.');
  end if;

  update public.access_codes
  set uses = uses + 1, last_used_at = now()
  where code_hash = code_hash_value;

  delete from public.access_code_attempts where user_id = uid;

  return json_build_object('ok', true, 'role', next_role);
end;
$$;

revoke all on function public.redeem_access_code(text) from public, anon;
grant execute on function public.redeem_access_code(text) to authenticated;

-- Backwards-compatible alias for older clients.
create or replace function public.redeem_admin_code(code text)
returns json
language sql
security definer
set search_path = public, pg_temp
as $$
  select public.redeem_access_code(code);
$$;

revoke all on function public.redeem_admin_code(text) from public, anon;
grant execute on function public.redeem_admin_code(text) to authenticated;

-- Admin-only role management so the browser never updates profiles.role.
create or replace function public.admin_set_role(target_user_id uuid, new_role text)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  admins int;
begin
  new_role := lower(trim(coalesce(new_role, '')));

  if not public.is_admin() then
    return jsonb_build_object('ok', false, 'error', 'Admin access required');
  end if;

  if new_role not in ('student', 'mentor', 'admin') then
    return jsonb_build_object('ok', false, 'error', 'Invalid role');
  end if;

  if target_user_id = auth.uid() and new_role <> 'admin' then
    select count(*) into admins from public.profiles where role = 'admin';
    if admins <= 1 then
      return jsonb_build_object('ok', false, 'error', 'Cannot remove the last admin');
    end if;
  end if;

  update public.profiles
  set role = new_role, updated_at = now()
  where id = target_user_id;

  if not found then
    return jsonb_build_object('ok', false, 'error', 'User not found');
  end if;

  return jsonb_build_object('ok', true, 'role', new_role);
end;
$$;

revoke all on function public.admin_set_role(uuid, text) from public, anon;
grant execute on function public.admin_set_role(uuid, text) to authenticated;

-- ------------------------------------------------------------- notifications --
-- A browser may write its own notifications or an admin may write any; it may
-- no longer insert arbitrary rows into another user's inbox.
drop policy if exists "notifications insert authenticated" on public.notifications;
drop policy if exists "notifications insert own or admin" on public.notifications;
create policy "notifications insert own or admin" on public.notifications
  for insert with check (auth.uid() = user_id or public.is_admin());

create or replace function public.notify_booking_created()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  insert into public.notifications (id, user_id, type, title, body, link)
  values (
    'notif_' || gen_random_uuid()::text,
    new.student_id,
    'booking',
    'Service request submitted',
    new.service_title || ' — ' || coalesce(new.date, '') || ' at ' || coalesce(new.time, ''),
    '/services'
  );

  if new.mentor_id is not null then
    insert into public.notifications (id, user_id, type, title, body, link)
    values (
      'notif_' || gen_random_uuid()::text,
      new.mentor_id,
      'booking',
      'New service request',
      coalesce(nullif(new.student_name, ''), 'A student') || ' requested ' || new.service_title,
      '/mentor'
    );
  end if;

  return new;
end;
$$;

drop trigger if exists notify_booking_created on public.service_bookings;
create trigger notify_booking_created
  after insert on public.service_bookings
  for each row execute function public.notify_booking_created();

create or replace function public.notify_reply_created()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  insert into public.notifications (id, user_id, type, title, body, link)
  select
    'notif_' || gen_random_uuid()::text,
    p.author_id,
    'community',
    'New reply to your question',
    coalesce(nullif(new.author_name, ''), 'Someone') || ' replied to “' || p.title || '”',
    '/notifications'
  from public.posts p
  where p.id = new.post_id
    and p.author_id is not null
    and p.author_id <> new.author_id;

  return new;
end;
$$;

drop trigger if exists notify_reply_created on public.post_replies;
create trigger notify_reply_created
  after insert on public.post_replies
  for each row execute function public.notify_reply_created();

-- ------------------------------------------------------- booking updates ----
-- Students may create and read their bookings, but only the assigned mentor or
-- an admin may change the status/mentor.
drop policy if exists "bookings update involved" on public.service_bookings;
drop policy if exists "bookings update mentor or admin" on public.service_bookings;
create policy "bookings update mentor or admin" on public.service_bookings
  for update using (auth.uid() = mentor_id or public.is_admin())
  with check (auth.uid() = mentor_id or public.is_admin());

create or replace function public.protect_booking_update()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  if auth.uid() is not null and not public.is_admin() then
    -- A mentor can move the status, but cannot rewrite who booked what/when.
    new.student_id := old.student_id;
    new.student_name := old.student_name;
    new.service_id := old.service_id;
    new.service_title := old.service_title;
    new.mentor_id := old.mentor_id;
    new.mentor_name := old.mentor_name;
    new.date := old.date;
    new.time := old.time;
    new.created_at := old.created_at;
  end if;
  return new;
end;
$$;

drop trigger if exists protect_booking_update on public.service_bookings;
create trigger protect_booking_update
  before update on public.service_bookings
  for each row execute function public.protect_booking_update();

-- --------------------------------------------------- community author safety --
-- The Community UI is removed, but the tables remain. Force author identity from
-- the profile and stop non-admins editing votes/pins/reply counts directly.
create or replace function public.force_post_author()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  p_name text;
  p_role text;
begin
  if tg_op = 'INSERT' then
    if auth.uid() is not null then
      select coalesce(nullif(trim(name), ''), 'Student'), coalesce(role, 'student')
      into p_name, p_role
      from public.profiles where id = auth.uid();
      new.author_id := auth.uid();
      new.author_name := coalesce(p_name, 'Student');
      new.author_role := coalesce(p_role, 'student');
      if not public.is_admin() then
        new.badge := null;
        new.pinned := false;
      end if;
    end if;
  elsif auth.uid() is not null and not public.is_admin() then
    new.author_id := old.author_id;
    new.author_name := old.author_name;
    new.author_role := old.author_role;
    new.badge := old.badge;
    new.pinned := old.pinned;
    new.votes := old.votes;
    new.replies := old.replies;
  end if;
  return new;
end;
$$;

drop trigger if exists force_post_author on public.posts;
create trigger force_post_author
  before insert or update on public.posts
  for each row execute function public.force_post_author();

create or replace function public.force_reply_author()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  p_name text;
  p_role text;
begin
  if auth.uid() is not null then
    select coalesce(nullif(trim(name), ''), 'Student'), coalesce(role, 'student')
    into p_name, p_role
    from public.profiles where id = auth.uid();
    new.author_id := coalesce(new.author_id, auth.uid());
    if new.author_id = auth.uid() then
      new.author_name := coalesce(p_name, 'Student');
      new.author_role := coalesce(p_role, 'student');
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists force_reply_author on public.post_replies;
create trigger force_reply_author
  before insert on public.post_replies
  for each row execute function public.force_reply_author();

-- ------------------------------------------------------------ verification --
-- Existing admins created before this migration should be audited manually:
--   select id, email, name, created_at from public.profiles where role = 'admin';
-- Create at least one hashed code before removing old plaintext codes:
--   select count(*) from public.access_codes where active;
