-- 3/5: protect sprint enrollment fields from student edits
create or replace function public.protect_sprint_enrollment_update()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  if auth.uid() is not null and not public.is_admin() then
    new.user_id := old.user_id;
    new.sprint_id := old.sprint_id;
    new.status := old.status;
    new.opportunity_id := old.opportunity_id;
    new.statement := old.statement;
    new.created_at := old.created_at;
    new.followup_sent_at := old.followup_sent_at;
    if new.outcome is distinct from old.outcome and coalesce(new.outcome, '') <> '' then
      new.outcome_submitted_at := now();
    end if;
    new.updated_at := now();
  end if;
  return new;
end;
$$;

drop trigger if exists protect_sprint_enrollment_update on public.sprint_enrollments;
create trigger protect_sprint_enrollment_update
  before update on public.sprint_enrollments
  for each row execute function public.protect_sprint_enrollment_update();
