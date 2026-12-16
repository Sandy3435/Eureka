-- 5/6: booking status / mentor assignment notifications
create or replace function public.notify_booking_updated()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  if new.status is distinct from old.status then
    insert into public.notifications (id, user_id, type, title, body, link)
    values (
      'notif_' || gen_random_uuid()::text,
      new.student_id,
      'booking',
      'Booking status updated',
      coalesce(new.service_title, 'Your service request') || ' is now ' || coalesce(new.status, 'updated') || '.',
      '/services'
    );
  end if;

  if new.mentor_id is distinct from old.mentor_id and new.mentor_id is not null then
    insert into public.notifications (id, user_id, type, title, body, link)
    values (
      'notif_' || gen_random_uuid()::text,
      new.mentor_id,
      'booking',
      'New service request assigned',
      coalesce(nullif(new.student_name, ''), 'A student') || ' - ' || coalesce(new.service_title, 'service') || ' on ' || coalesce(new.date, '') || ' at ' || coalesce(new.time, ''),
      '/mentor'
    );
  end if;
  return new;
end;
$$;

drop trigger if exists notify_booking_updated on public.service_bookings;
create trigger notify_booking_updated
  after update on public.service_bookings
  for each row execute function public.notify_booking_updated();
