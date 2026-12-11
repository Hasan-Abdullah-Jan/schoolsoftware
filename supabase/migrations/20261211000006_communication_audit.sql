-- ============================================================================
-- 0006 · Communication, audit and sync infrastructure
-- Announcements (+ read receipts), per-user notifications, an append-only
-- audit log, offline-sync idempotency and a login-attempt throttle.
-- ============================================================================

create table public.announcements (
  id         uuid primary key default gen_random_uuid(),
  campus_id  uuid references public.campuses (id) on delete cascade,      -- null = whole school
  title      text not null check (length(title) between 3 and 200),
  body       text not null default '' check (length(body) <= 5000),
  audience   text not null default 'all' check (audience in ('all', 'staff', 'students', 'section')),
  section_id uuid references public.sections (id) on delete cascade,
  pinned     boolean not null default false,
  urgent     boolean not null default false,
  author_id  uuid references public.profiles (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check ((audience = 'section') = (section_id is not null))
);
create index announcements_created on public.announcements (created_at desc);
create index announcements_section on public.announcements (section_id);

create table public.announcement_reads (
  announcement_id uuid not null references public.announcements (id) on delete cascade,
  user_id         uuid not null references public.profiles (id) on delete cascade,
  read_at         timestamptz not null default now(),
  primary key (announcement_id, user_id)
);
create index announcement_reads_user on public.announcement_reads (user_id);

-- Personal in-app notifications (approval result, results published, fee due…).
create table public.notifications (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references public.profiles (id) on delete cascade,
  kind       text not null default 'info' check (kind in ('info', 'success', 'warning', 'action')),
  title      text not null check (length(title) between 1 and 200),
  body       text not null default '' check (length(body) <= 2000),
  link       text not null default '' check (link = '' or link like '#/%'),          -- in-app links only
  read_at    timestamptz,
  created_at timestamptz not null default now()
);
create index notifications_user_unread on public.notifications (user_id, created_at desc) where read_at is null;
create index notifications_user on public.notifications (user_id, created_at desc);

-- Who changed what, when. Append-only: updates and deletes are refused
-- even for the table owner (the trigger below), so history can't be rewritten.
create table public.audit_logs (
  id          uuid primary key default gen_random_uuid(),
  occurred_at timestamptz not null default now(),
  actor_id    uuid references public.profiles (id) on delete set null,
  action      text not null check (length(action) between 1 and 40),
  entity      text not null check (length(entity) between 1 and 40),
  entity_id   text,
  summary     text not null default '' check (length(summary) <= 400),
  ip          inet,
  user_agent  text not null default '' check (length(user_agent) <= 200)
);
create index audit_logs_occurred on public.audit_logs (occurred_at desc);
create index audit_logs_entity on public.audit_logs (entity, entity_id);
create index audit_logs_actor on public.audit_logs (actor_id);

create or replace function private.audit_logs_append_only()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  raise exception 'audit_logs is append-only' using errcode = '42501';
end;
$$;
create trigger audit_logs_no_update before update or delete on public.audit_logs
  for each row execute function private.audit_logs_append_only();
create trigger audit_logs_no_truncate before truncate on public.audit_logs
  for each statement execute function private.audit_logs_append_only();

-- Offline sync (Phase 7): every queued operation carries a client-generated UUID.
-- Replaying the same operation finds its row here and returns the stored result
-- instead of writing twice.
create table public.sync_operations (
  op_id       uuid primary key,
  user_id     uuid not null references public.profiles (id) on delete cascade,
  kind        text not null check (length(kind) between 1 and 40),
  status      text not null check (status in ('applied', 'conflict', 'rejected')),
  result      jsonb not null default '{}'::jsonb,
  received_at timestamptz not null default now()
);
create index sync_operations_user on public.sync_operations (user_id, received_at desc);

-- Failed sign-in attempts for the server-side username login (Phase 3).
-- Stored in the database so the limit holds across every Vercel instance.
create table public.login_attempts (
  id           uuid primary key default gen_random_uuid(),
  key          text not null check (length(key) between 1 and 200),     -- 'u:<username>' or 'ip:<address>'
  attempted_at timestamptz not null default now()
);
create index login_attempts_key_time on public.login_attempts (key, attempted_at desc);

select private.lock_down(t) from unnest(array[
  'public.announcements', 'public.announcement_reads', 'public.notifications', 'public.audit_logs',
  'public.sync_operations', 'public.login_attempts']::regclass[]) t;
select private.track_updates('public.announcements');
revoke all on function private.audit_logs_append_only() from public;
