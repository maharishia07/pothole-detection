-- Row Level Security, storage and realtime.
-- Browsers may only READ, and only what their role allows. Every write goes through the API,
-- which connects with its own database login.

create function app.user_role() returns text
language sql stable security definer set search_path = '' as $$
  select role from public.users where id = (select auth.uid()) and is_active
$$;
create function app.user_department() returns uuid
language sql stable security definer set search_path = '' as $$
  select department_id from public.users where id = (select auth.uid()) and is_active
$$;
revoke all on function app.user_role(), app.user_department() from public;
grant usage on schema app to authenticated;
grant execute on function app.user_role(), app.user_department() to authenticated;

do $$
declare t text;
begin
  foreach t in array array['departments', 'users', 'monitoring_sessions', 'complaints', 'detections',
    'processed_frames', 'complaint_history', 'repair_verifications', 'notifications', 'audit_log',
    'geocode_cache', 'rate_limits'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
  end loop;
end $$;
revoke all on sequence public.complaint_number_seq from anon, authenticated;

grant select on public.departments, public.users, public.monitoring_sessions, public.complaints,
  public.complaint_history, public.repair_verifications, public.notifications to authenticated;

create policy departments_staff_read on public.departments for select to authenticated
  using ((select app.user_role()) in ('super_admin', 'municipal_authority', 'department_officer'));

create policy users_read on public.users for select to authenticated
  using (id = (select auth.uid()) or (select app.user_role()) = 'super_admin');

create policy sessions_read on public.monitoring_sessions for select to authenticated
  using (user_id = (select auth.uid()) or (select app.user_role()) in ('super_admin', 'municipal_authority'));

-- Officers see only their own department's complaints. Monitoring users see none here.
create policy complaints_read on public.complaints for select to authenticated
  using ((select app.user_role()) in ('super_admin', 'municipal_authority')
    or ((select app.user_role()) = 'department_officer'
        and assigned_department_id = (select app.user_department())));

-- These follow the complaint: the subquery is itself filtered by complaints_read.
create policy history_read on public.complaint_history for select to authenticated
  using (exists (select 1 from public.complaints c where c.id = complaint_id));
create policy verifications_read on public.repair_verifications for select to authenticated
  using (exists (select 1 from public.complaints c where c.id = complaint_id));

create policy notifications_read on public.notifications for select to authenticated
  using (user_id = (select auth.uid()));

-- Evidence photos are private. There is no storage policy at all, so only the API (secret key)
-- can read or write them; it hands out short-lived signed links.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('evidence', 'evidence', false, 8388608, array['image/jpeg'])
on conflict (id) do nothing;

alter publication supabase_realtime add table public.complaints, public.notifications;
