-- Allow direct sprint joining for now (no application approval gate).
-- The capacity trigger still enforces accepted-seat limits atomically.
drop policy if exists "enrollments apply own" on public.sprint_enrollments;
drop policy if exists "enrollments join own" on public.sprint_enrollments;
create policy "enrollments join own" on public.sprint_enrollments
  for insert with check (
    auth.uid() = user_id
    and status in ('applied', 'accepted')
  );
