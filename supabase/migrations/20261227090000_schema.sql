-- Core schema. The API is the only writer; browsers and phones never write tables directly.
create schema if not exists extensions;
create extension if not exists postgis with schema extensions;

-- Helpers live in a schema the Data API does not expose.
create schema if not exists app;
revoke all on schema app from public;

create table public.departments (
  id uuid primary key default gen_random_uuid(),
  department_name text not null unique check (length(department_name) between 1 and 120),
  area text,
  contact_information text,
  created_at timestamptz not null default now()
);

create table public.users (
  id uuid primary key references auth.users on delete cascade,
  name text not null default '' check (length(name) <= 120),
  email text,
  role text not null default 'monitoring_user' check (role in
    ('super_admin', 'municipal_authority', 'department_officer', 'monitoring_user')),
  department_id uuid references public.departments on delete set null,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);
create index users_department_idx on public.users (department_id);
create index users_role_idx on public.users (role) where role <> 'monitoring_user';

create table public.monitoring_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users on delete cascade,
  source_type text not null check (source_type in ('smartphone', 'vehicle')),
  device_identifier text not null check (length(device_identifier) between 1 and 200),
  session_status text not null default 'active' check (session_status in ('active', 'ended')),
  started_at timestamptz not null default now(),
  ended_at timestamptz,
  frames_processed int not null default 0,
  -- Open tracks between frames, so any API process can handle the next frame.
  tracker_state jsonb not null default '[]',
  last_frame_hash text,
  check (ended_at is null or ended_at >= started_at)
);
create index sessions_user_idx on public.monitoring_sessions (user_id, started_at desc);

create sequence public.complaint_number_seq;
create function app.next_complaint_number() returns text
language sql volatile set search_path = '' as $$
  select 'PTH-' || to_char(now() at time zone 'utc', 'YYYY') || '-'
    || case when n < 1000000 then lpad(n::text, 6, '0') else n::text end
  from (select nextval('public.complaint_number_seq') as n) s
$$;

create table public.complaints (
  id uuid primary key default gen_random_uuid(),
  complaint_number text not null unique default app.next_complaint_number(),
  latitude double precision not null check (latitude between -90 and 90),
  longitude double precision not null check (longitude between -180 and 180),
  geog extensions.geography(Point, 4326) not null
    generated always as (extensions.st_setsrid(extensions.st_makepoint(longitude, latitude), 4326)::extensions.geography) stored,
  gps_accuracy double precision not null check (gps_accuracy >= 0),
  -- All null when the lookup failed. Never filled with a guess.
  address text, road_name text, landmark text, area text, city text,
  geocode_status text not null default 'pending' check (geocode_status in ('pending', 'done', 'failed', 'disabled')),
  severity text not null check (severity in ('low', 'medium', 'high')),
  severity_score double precision not null check (severity_score between 0 and 1),
  severity_reasons jsonb not null default '[]',
  severity_source text not null default 'estimated' check (severity_source in ('estimated', 'manual')),
  confidence double precision not null check (confidence between 0 and 1),
  image_url text not null,
  annotated_image_url text not null,
  image_hash text,
  source_type text not null check (source_type in ('smartphone', 'vehicle')),
  status text not null default 'pending' check (status in
    ('pending', 'verified', 'assigned', 'in_progress', 'resolved', 'rejected', 'reopened')),
  assigned_department_id uuid references public.departments on delete set null,
  detection_count int not null default 1 check (detection_count > 0),
  reopen_count int not null default 0,
  first_detected_at timestamptz not null,
  last_detected_at timestamptz not null,
  resolution_image_url text,
  resolved_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (last_detected_at >= first_detected_at),
  check ((status = 'resolved') = (resolved_at is not null))
);
create index complaints_geog_idx on public.complaints using gist (geog);
create index complaints_status_created_idx on public.complaints (status, created_at desc);
create index complaints_created_idx on public.complaints (created_at desc, id);
create index complaints_department_idx on public.complaints (assigned_department_id, created_at desc);
create index complaints_severity_idx on public.complaints (severity, created_at desc);

create table public.detections (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.monitoring_sessions on delete cascade,
  client_frame_id uuid not null,
  box_index int not null,
  track_id uuid not null,
  complaint_id uuid references public.complaints on delete set null,
  model_version text not null,
  confidence double precision not null check (confidence between 0 and 1),
  -- [x1, y1, x2, y2] as fractions of the frame
  bounding_box jsonb not null check (jsonb_typeof(bounding_box) = 'array' and jsonb_array_length(bounding_box) = 4),
  latitude double precision not null check (latitude between -90 and 90),
  longitude double precision not null check (longitude between -180 and 180),
  gps_accuracy double precision not null check (gps_accuracy >= 0),
  gps_fixed_at timestamptz not null,
  image_url text not null,
  image_hash text,
  detected_at timestamptz not null,
  created_at timestamptz not null default now(),
  unique (session_id, client_frame_id, box_index)
);
create index detections_complaint_idx on public.detections (complaint_id, detected_at desc);
create index detections_track_idx on public.detections (track_id);
create index detections_unconfirmed_idx on public.detections (created_at) where complaint_id is null;

-- One row per frame the API accepted: a retried upload gets the first answer back.
create table public.processed_frames (
  session_id uuid not null references public.monitoring_sessions on delete cascade,
  client_frame_id uuid not null,
  result jsonb not null,
  created_at timestamptz not null default now(),
  primary key (session_id, client_frame_id)
);
create index processed_frames_created_idx on public.processed_frames (created_at);

create table public.complaint_history (
  id bigint generated always as identity primary key,
  complaint_id uuid not null references public.complaints on delete cascade,
  event_type text not null default 'status' check (event_type in ('status', 'severity', 'assignment', 'remark')),
  previous_status text,
  new_status text,
  remarks text check (length(remarks) <= 2000),
  updated_by uuid references public.users on delete set null, -- null = the system
  created_at timestamptz not null default now()
);
create index history_complaint_idx on public.complaint_history (complaint_id, created_at);

create table public.repair_verifications (
  id uuid primary key default gen_random_uuid(),
  complaint_id uuid not null references public.complaints on delete cascade,
  uploaded_image_url text not null,
  -- The machine never says "repaired": the best it can say is "not visible, please check".
  verification_result text not null check (verification_result in
    ('pothole_visible', 'not_visible', 'inconclusive')),
  confidence double precision check (confidence between 0 and 1),
  details jsonb not null default '{}',
  uploaded_by uuid references public.users on delete set null,
  review_decision text check (review_decision in ('confirmed_repaired', 'not_repaired')),
  reviewer_id uuid references public.users on delete set null,
  reviewed_at timestamptz,
  remarks text check (length(remarks) <= 2000),
  created_at timestamptz not null default now(),
  check ((review_decision is null) = (reviewed_at is null))
);
create index verifications_complaint_idx on public.repair_verifications (complaint_id, created_at desc);

create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users on delete cascade,
  complaint_id uuid references public.complaints on delete cascade,
  notification_type text not null check (notification_type in
    ('new_complaint', 'high_severity', 'assigned', 'resolved', 'verification_failed', 'reopened')),
  message text not null,
  is_read boolean not null default false,
  created_at timestamptz not null default now()
);
create index notifications_user_idx on public.notifications (user_id, created_at desc);
create index notifications_unread_idx on public.notifications (user_id) where not is_read;

create table public.audit_log (
  id bigint generated always as identity primary key,
  actor_id uuid,
  action text not null,
  target_type text not null,
  target_id text,
  details jsonb not null default '{}',
  request_id text,
  created_at timestamptz not null default now()
);
create index audit_created_idx on public.audit_log (created_at desc);

create table public.geocode_cache (
  cell text primary key, -- latitude,longitude rounded to 4 places (about 11 m)
  result jsonb not null,
  created_at timestamptz not null default now()
);

-- Fixed-window counters shared by every API process.
create table public.rate_limits (
  bucket text not null,
  window_start timestamptz not null,
  hits int not null default 1,
  primary key (bucket, window_start)
);

create function app.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin new.updated_at := now(); return new; end $$;
create trigger complaints_touch before update on public.complaints
  for each row execute function app.touch_updated_at();

-- History and audit rows are append-only, even for the API.
create function app.refuse_change() returns trigger
language plpgsql set search_path = '' as $$
begin raise exception '% is append-only', tg_table_name using errcode = '42501'; end $$;
create trigger audit_append_only before update or delete on public.audit_log
  for each row execute function app.refuse_change();
create trigger history_no_edit before update of complaint_id, event_type, previous_status, new_status, remarks, created_at
  on public.complaint_history for each row execute function app.refuse_change();

-- Every sign-up becomes a monitoring user. The role is never read from sign-up data,
-- because the person signing up controls it.
create function app.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.users (id, name, email)
  values (new.id, left(coalesce(new.raw_user_meta_data ->> 'name', ''), 120), new.email)
  on conflict (id) do nothing;
  return new;
end $$;
revoke all on function app.handle_new_user() from public;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function app.handle_new_user();
