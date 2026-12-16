-- 4/5: sprint application decision notifications
create or replace function public.notify_sprint_decision()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  sprint_title text;
  notif_title text;
  notif_body text;
begin
  if new.status is distinct from old.status and new.status in ('accepted', 'declined') then
    sprint_title := (select title from public.sprints where id = new.sprint_id);
    notif_title := case when new.status = 'accepted' then 'You are in: ' || coalesce(sprint_title, 'sprint') else 'Sprint application update' end;
    notif_body := case when new.status = 'accepted' then 'Your application was accepted. Open the sprint workspace to start your milestones.' else 'Your application for ' || coalesce(sprint_title, 'this sprint') || ' was not accepted this round.' end;
    insert into public.notifications (id, user_id, type, title, body, link)
    values ('notif_' || gen_random_uuid()::text, new.user_id, 'sprint', notif_title, notif_body, '/sprints/' || new.sprint_id);
  end if;
  return new;
end;
$$;

drop trigger if exists notify_sprint_decision on public.sprint_enrollments;
create trigger notify_sprint_decision
  after update on public.sprint_enrollments
  for each row execute function public.notify_sprint_decision();
