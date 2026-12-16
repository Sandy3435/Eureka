-- ============================================================================
-- Eureka sprint workspace schema, outcomes loop, and eligibility profile fields
-- Apply before 20261216000100_sprint_workspace_functions.sql.
-- Idempotent. This file contains NO functions/triggers (those live in the
-- companion functions migration).
-- ============================================================================

-- ------------------------------------------------------------ profile fields
alter table public.profiles
  add column if not exists birth_year int,
  add column if not exists gender text default '';

-- Do not silently assume every new signup is a high-school student; they choose
-- their stage during onboarding.
alter table public.profiles alter column education_level set default '';

grant update (birth_year, gender) on public.profiles to authenticated;

-- -------------------------------------------------------------- sprints link
alter table public.sprints
  add column if not exists opportunity_ids jsonb default '[]'::jsonb;

-- Keep drafts private (previously any anon/authenticated user could read them).
drop policy if exists "sessions read all" on public.live_sessions;
drop policy if exists "sessions read published or admin" on public.live_sessions;
create policy "sessions read published or admin" on public.live_sessions
  for select using (published is not false or public.is_admin());

drop policy if exists "sprints read all" on public.sprints;
drop policy if exists "sprints read published or admin" on public.sprints;
create policy "sprints read published or admin" on public.sprints
  for select using (published is not false or public.is_admin());

-- ------------------------------------------------------- sprint enrollments
alter table public.sprint_enrollments
  add column if not exists status text default 'accepted',
  add column if not exists opportunity_id text default '',
  add column if not exists statement text default '',
  add column if not exists outcome text default '',
  add column if not exists outcome_note text default '',
  add column if not exists outcome_shared boolean default false,
  add column if not exists outcome_submitted_at timestamptz,
  add column if not exists followup_sent_at timestamptz,
  add column if not exists updated_at timestamptz default now();

-- Existing rows were immediate enrollments, so 'accepted' stays valid. New
-- applications are inserted with status 'applied'.
update public.sprint_enrollments set status = 'accepted' where status is null;

alter table public.sprint_enrollments drop constraint if exists sprint_enrollments_status_check;
alter table public.sprint_enrollments
  add constraint sprint_enrollments_status_check
  check (status in ('applied', 'accepted', 'declined', 'withdrawn'));

alter table public.sprint_enrollments drop constraint if exists sprint_enrollments_outcome_check;
alter table public.sprint_enrollments
  add constraint sprint_enrollments_outcome_check
  check (outcome in ('', 'selected', 'waitlisted', 'not_selected', 'withdrawn'));

alter table public.sprint_enrollments enable row level security;

drop policy if exists "enrollments own" on public.sprint_enrollments;
drop policy if exists "enrollments read own mentor admin" on public.sprint_enrollments;
drop policy if exists "enrollments read own mentor admin v2" on public.sprint_enrollments;
drop policy if exists "enrollments apply own" on public.sprint_enrollments;
drop policy if exists "enrollments update own or admin" on public.sprint_enrollments;
drop policy if exists "enrollments delete own or admin" on public.sprint_enrollments;

create policy "enrollments read own mentor admin v2" on public.sprint_enrollments
  for select using (
    auth.uid() = user_id
    or public.is_admin()
    or public.is_sprint_mentor(sprint_id)
  );

create policy "enrollments apply own" on public.sprint_enrollments
  for insert with check (
    auth.uid() = user_id
    and status = 'applied'
  );

create policy "enrollments update own or admin" on public.sprint_enrollments
  for update using (auth.uid() = user_id or public.is_admin())
  with check (auth.uid() = user_id or public.is_admin());

create policy "enrollments delete own or admin" on public.sprint_enrollments
  for delete using (auth.uid() = user_id or public.is_admin());

-- ------------------------------------------------------- milestone progress
create table if not exists public.sprint_milestone_progress (
  user_id uuid not null references auth.users(id) on delete cascade,
  sprint_id text not null,
  milestone_id text not null,
  status text not null default 'todo' check (status in ('todo', 'submitted', 'done')),
  deliverable text default '',
  submitted_at timestamptz,
  updated_at timestamptz default now(),
  primary key (user_id, sprint_id, milestone_id)
);

alter table public.sprint_milestone_progress enable row level security;

drop policy if exists "milestone progress read" on public.sprint_milestone_progress;
create policy "milestone progress read" on public.sprint_milestone_progress
  for select using (
    auth.uid() = user_id
    or public.is_admin()
    or public.is_sprint_mentor(sprint_id)
  );

drop policy if exists "milestone progress insert own" on public.sprint_milestone_progress;
create policy "milestone progress insert own" on public.sprint_milestone_progress
  for insert with check (auth.uid() = user_id);

drop policy if exists "milestone progress update own" on public.sprint_milestone_progress;
create policy "milestone progress update own" on public.sprint_milestone_progress
  for update using (auth.uid() = user_id or public.is_admin())
  with check (auth.uid() = user_id or public.is_admin());

drop policy if exists "milestone progress delete own" on public.sprint_milestone_progress;
create policy "milestone progress delete own" on public.sprint_milestone_progress
  for delete using (auth.uid() = user_id or public.is_admin());

-- -------------------------------------------------------- winning samples ---
create table if not exists public.winning_samples (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete set null,
  title text not null,
  opportunity_title text default '',
  field text default '',
  content text not null default '',
  link text default '',
  year int,
  published boolean not null default false,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

alter table public.winning_samples enable row level security;

drop policy if exists "samples read" on public.winning_samples;
create policy "samples read" on public.winning_samples
  for select using (published or auth.uid() = user_id or public.is_admin());

drop policy if exists "samples insert own" on public.winning_samples;
create policy "samples insert own" on public.winning_samples
  for insert with check (auth.uid() = user_id and published = false);

drop policy if exists "samples admin update" on public.winning_samples;
create policy "samples admin update" on public.winning_samples
  for update using (public.is_admin()) with check (public.is_admin());

drop policy if exists "samples delete own or admin" on public.winning_samples;
create policy "samples delete own or admin" on public.winning_samples
  for delete using (auth.uid() = user_id or public.is_admin());
