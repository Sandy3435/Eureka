-- 2/5: sprint capacity enforcement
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
  if new.status is distinct from 'accepted' then
    if tg_op = 'INSERT' then
      if not exists (
        select 1 from public.sprints where id = new.sprint_id and published is not false
      ) then
        raise exception 'sprint is not open';
      end if;
    end if;
    return new;
  end if;

  perform pg_advisory_xact_lock(hashtext(new.sprint_id));

  if not exists (select 1 from public.sprints where id = new.sprint_id) then
    raise exception 'sprint not found';
  end if;

  cap := (select capacity from public.sprints where id = new.sprint_id);
  is_open := (select published from public.sprints where id = new.sprint_id);

  if is_open is false then
    raise exception 'sprint is not open';
  end if;
  if cap is not null and cap > 0 then
    taken := (
      select count(*)
      from public.sprint_enrollments
      where sprint_id = new.sprint_id
        and status = 'accepted'
        and user_id <> new.user_id
    );
    if taken >= cap then
      raise exception 'sprint is full';
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists enforce_sprint_capacity on public.sprint_enrollments;
create trigger enforce_sprint_capacity
  before insert or update of status on public.sprint_enrollments
  for each row execute function public.enforce_sprint_capacity();
