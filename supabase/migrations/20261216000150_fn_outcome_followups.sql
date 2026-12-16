-- 6/6: outcome follow-up notification generator
create or replace function public.sprint_outcome_followups()
returns int
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  r record;
  sent int := 0;
  due_date date;
  opp_title text;
begin
  for r in
    select e.user_id, e.sprint_id, e.opportunity_id, e.created_at, s.data, s.title
    from public.sprint_enrollments e
    join public.sprints s on s.id = e.sprint_id
    where e.status = 'accepted'
      and coalesce(e.outcome, '') = ''
      and e.followup_sent_at is null
  loop
    if (r.data->>'endDate') ~ '^\d{4}-\d{2}-\d{2}$' then
      due_date := (r.data->>'endDate')::date + 14;
    elsif (r.data->>'startDate') ~ '^\d{4}-\d{2}-\d{2}$' then
      due_date := (r.data->>'startDate')::date + 28;
    else
      due_date := r.created_at::date + 21;
    end if;

    if due_date <= current_date then
      opp_title := null;
      if coalesce(r.opportunity_id, '') <> '' then
        opp_title := (
          select title
          from public.opportunities
          where id::text = r.opportunity_id
          limit 1
        );
      end if;
      insert into public.notifications (id, user_id, type, title, body, link)
      values (
        'notif_' || gen_random_uuid()::text,
        r.user_id,
        'sprint',
        'Have you heard back?',
        'Did you hear back from ' || coalesce(opp_title, r.title, 'your opportunity') || '? Share your outcome so we can see what works and improve Eureka.',
        '/sprints/' || r.sprint_id
      );
      update public.sprint_enrollments
      set followup_sent_at = now()
      where user_id = r.user_id and sprint_id = r.sprint_id;
      sent := sent + 1;
    end if;
  end loop;
  return sent;
end;
$$;

revoke all on function public.sprint_outcome_followups() from public, anon;
grant execute on function public.sprint_outcome_followups() to authenticated, service_role;
