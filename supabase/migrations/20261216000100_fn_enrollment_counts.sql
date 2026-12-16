-- 1/5: enrollment counts RPC
create or replace function public.sprint_enrollment_counts()
returns table (sprint_id text, enrolled int)
language sql
security definer
stable
set search_path = public, pg_temp
as $$
  select e.sprint_id, count(*)::int
  from public.sprint_enrollments e
  where e.status = 'accepted'
  group by e.sprint_id;
$$;

revoke all on function public.sprint_enrollment_counts() from public, anon;
grant execute on function public.sprint_enrollment_counts() to authenticated;
