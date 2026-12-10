-- GENERATED FILE — do not edit. Rebuild with: python scripts/build_supabase_bundle.py
-- Applies ONLY 20261212000008_auth_accounts.sql in one transaction, for a project that already has the earlier migrations.
-- If anything fails, nothing is changed.

begin;

-- ============================================================================
-- 0008 · Accounts: sign-up → pending profile → admin approval
--
-- Security rules enforced here (not in the browser):
--  * Signing up (email or Google) only ever creates a PENDING profile with NO role.
--    Anything the client puts in sign-up metadata about roles/status is ignored.
--  * Only an ACTIVE super_admin/principal can approve, reject, suspend, reactivate
--    or change roles — through the functions below — and never for themselves.
--  * Principals can't create, change or suspend super admins or principals.
--  * The last active super admin can't be removed or suspended.
--  * private.bootstrap_super_admin() works exactly once and only for the database
--    owner (SQL Editor) — never through the API.
--  * Functions are callable only by the server role `app_backend`, never by the
--    browser roles (anon / authenticated).
-- ============================================================================

-- Server-side login role used by the FastAPI backend (Vercel). Created WITHOUT a
-- password: you enable it once with `alter role app_backend login password '…'`
-- in the SQL Editor (see docs) — the password is never stored in Git.
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'app_backend') then
    create role app_backend nologin noinherit;
  end if;
end $$;
grant usage on schema private to app_backend;

-- Admission no. / employee no. used to link an approved account to its school record.
alter table public.profiles add column person_ref text not null default '' check (length(person_ref) <= 40);
alter table public.profiles add column status_note text not null default '' check (length(status_note) <= 300);

-- ── helpers ────────────────────────────────────────────────────────────────
create or replace function private.has_role(p_user uuid, p_roles public.app_role[])
returns boolean language sql stable security definer set search_path = ''
as $$ select exists (select 1 from public.user_roles where user_id = p_user and role = any (p_roles)) $$;

create or replace function private.audit(p_actor uuid, p_action text, p_entity text, p_entity_id text, p_summary text)
returns void language sql security definer set search_path = ''
as $$ insert into public.audit_logs (actor_id, action, entity, entity_id, summary)
      values (p_actor, p_action, p_entity, p_entity_id, left(coalesce(p_summary, ''), 400)) $$;

create or replace function private.notify(p_user uuid, p_kind text, p_title text, p_body text, p_link text default '')
returns void language sql security definer set search_path = ''
as $$ insert into public.notifications (user_id, kind, title, body, link) values (p_user, p_kind, p_title, p_body, p_link) $$;

-- The signed-in, ACTIVE administrator making this call (from the verified JWT).
create or replace function private.require_admin()
returns uuid language plpgsql stable security definer set search_path = ''
as $$
declare uid uuid := auth.uid();
begin
  if uid is null then
    raise exception 'Not signed in' using errcode = '42501';
  end if;
  if not exists (select 1 from public.profiles where id = uid and status = 'active')
     or not private.has_role(uid, array['super_admin', 'principal']::public.app_role[]) then
    raise exception 'Only an active administrator can do this' using errcode = '42501';
  end if;
  return uid;
end;
$$;

create or replace function private.clean_username(p text)
returns text language sql immutable set search_path = ''
as $$ select case when lower(trim(coalesce(p, ''))) ~ '^[a-z0-9][a-z0-9._-]{2,29}$' then lower(trim(p)) else '' end $$;

-- ── sign-up trigger ────────────────────────────────────────────────────────
-- Runs inside Supabase Auth's transaction when any new user is created
-- (email sign-up, Google, or dashboard). Creates the pending profile and, when the
-- sign-up form supplied the details, the registration request.
create or replace function private.handle_new_user()
returns trigger language plpgsql security definer set search_path = ''
as $$
declare
  meta      jsonb := coalesce(new.raw_user_meta_data, '{}'::jsonb);
  full_name text  := left(trim(coalesce(meta ->> 'full_name', meta ->> 'name', '')), 120);
  wanted    text  := private.clean_username(meta ->> 'username');
  base      text;
  candidate text;
  n         int   := 0;
  req_role  text  := meta ->> 'requested_role';
begin
  base := coalesce(nullif(wanted, ''),
                   nullif(regexp_replace(lower(split_part(coalesce(new.email, ''), '@', 1)), '[^a-z0-9._-]', '', 'g'), ''),
                   'user');
  if base !~ '^[a-z0-9]' then base := 'u' || base; end if;
  base := left(base, 24);
  if length(base) < 3 then base := base || 'usr'; end if;
  candidate := base;
  loop
    begin
      insert into public.profiles (id, username, full_name) values (new.id, candidate, full_name);
      exit;
    exception when unique_violation then
      n := n + 1;
      if n > 200 then raise; end if;
      candidate := base || (floor(random() * 9000) + 1000)::int::text;
    end;
  end loop;

  -- Only 'student' and 'teacher' may be REQUESTED; the admin decides the real role.
  if req_role in ('student', 'teacher') and length(full_name) >= 2 then
    insert into public.registration_requests (user_id, requested_role, full_name, admission_no, employee_no, message)
    values (new.id, req_role, full_name,
            left(trim(coalesce(meta ->> 'admission_no', '')), 30),
            left(trim(coalesce(meta ->> 'employee_no', '')), 30),
            left(trim(coalesce(meta ->> 'message', '')), 500));
  end if;
  return new;
end;
$$;

create trigger on_auth_user_created after insert on auth.users
  for each row execute function private.handle_new_user();

-- ── the signed-in user's own account ───────────────────────────────────────
create or replace function private.account_me()
returns jsonb language plpgsql stable security definer set search_path = ''
as $$
declare uid uuid := auth.uid(); out jsonb;
begin
  if uid is null then raise exception 'Not signed in' using errcode = '42501'; end if;
  select jsonb_build_object(
           'id', p.id, 'username', p.username, 'full_name', p.full_name, 'status', p.status,
           'status_note', p.status_note, 'person_ref', p.person_ref, 'campus_id', p.campus_id,
           'email', u.email,
           'roles', coalesce((select jsonb_agg(r.role order by r.role) from public.user_roles r where r.user_id = p.id), '[]'::jsonb),
           'request', (select jsonb_build_object('id', q.id, 'requested_role', q.requested_role, 'full_name', q.full_name,
                                                 'admission_no', q.admission_no, 'employee_no', q.employee_no,
                                                 'status', q.status, 'decision_note', q.decision_note,
                                                 'created_at', q.created_at)
                       from public.registration_requests q where q.user_id = p.id
                       order by q.created_at desc limit 1))
    into out
  from public.profiles p join auth.users u on u.id = p.id
  where p.id = uid;
  return out;   -- null when no profile exists
end;
$$;

-- For Google users (or anyone rejected who wants to re-apply): submit the school details.
create or replace function private.submit_registration(p_role text, p_full_name text, p_admission_no text,
                                                       p_employee_no text, p_message text, p_username text default null)
returns jsonb language plpgsql security definer set search_path = ''
as $$
declare uid uuid := auth.uid(); st text; uname text := private.clean_username(p_username);
begin
  if uid is null then raise exception 'Not signed in' using errcode = '42501'; end if;
  select status into st from public.profiles where id = uid for update;
  if st is null then raise exception 'Account profile not found' using errcode = 'P0002'; end if;
  if st = 'active' then raise exception 'Your account is already approved' using errcode = '22023'; end if;
  if st = 'suspended' then raise exception 'This account is suspended. Contact the school office.' using errcode = '42501'; end if;
  if p_role not in ('student', 'teacher') then raise exception 'Choose student or teacher' using errcode = '22023'; end if;
  if length(trim(coalesce(p_full_name, ''))) < 2 then raise exception 'Enter your full name' using errcode = '22023'; end if;
  if exists (select 1 from public.registration_requests where user_id = uid and status = 'pending') then
    raise exception 'You already have a request waiting for approval' using errcode = '23505';
  end if;
  if p_username is not null and p_username <> '' then
    if uname = '' then raise exception 'Username must be 3–30 letters, numbers, dots, dashes or underscores' using errcode = '22023'; end if;
    update public.profiles set username = uname where id = uid;   -- unique index rejects a taken name
  end if;
  update public.profiles set status = 'pending', full_name = left(trim(p_full_name), 120) where id = uid;
  insert into public.registration_requests (user_id, requested_role, full_name, admission_no, employee_no, message)
  values (uid, p_role, left(trim(p_full_name), 120), left(trim(coalesce(p_admission_no, '')), 30),
          left(trim(coalesce(p_employee_no, '')), 30), left(trim(coalesce(p_message, '')), 500));
  perform private.audit(uid, 'request', 'registration', uid::text, 'Registration submitted as ' || p_role);
  return private.account_me();
end;
$$;

create or replace function private.username_available(p_username text)
returns boolean language sql stable security definer set search_path = ''
as $$ select private.clean_username(p_username) <> ''
         and not exists (select 1 from public.profiles where lower(username) = lower(trim(p_username))) $$;

-- Server-side username → email lookup for username login. Never exposed to browsers:
-- only app_backend may execute it, and the API never returns the email.
create or replace function private.email_for_username(p_username text)
returns text language sql stable security definer set search_path = ''
as $$ select u.email from public.profiles p join auth.users u on u.id = p.id
      where lower(p.username) = lower(trim(p_username)) $$;

-- ── login throttle (shared by every server instance) ───────────────────────
create or replace function private.login_blocked(p_keys text[], p_limit int default 8, p_minutes int default 15)
returns boolean language sql stable security definer set search_path = ''
as $$ select exists (select 1 from public.login_attempts where key = any (p_keys)
                     and attempted_at > now() - make_interval(mins => p_minutes)
                     group by key having count(*) >= p_limit) $$;

create or replace function private.login_failed(p_keys text[])
returns void language sql security definer set search_path = ''
as $$
  delete from public.login_attempts where attempted_at < now() - interval '1 day';
  insert into public.login_attempts (key) select unnest(p_keys);
$$;

create or replace function private.login_succeeded(p_key text)
returns void language sql security definer set search_path = ''
as $$ delete from public.login_attempts where key = p_key $$;

-- ── administration ─────────────────────────────────────────────────────────
create or replace function private.admin_list_registrations(p_status text default 'pending')
returns jsonb language plpgsql stable security definer set search_path = ''
as $$
begin
  perform private.require_admin();
  return coalesce((
    select jsonb_agg(jsonb_build_object(
             'id', q.id, 'user_id', q.user_id, 'requested_role', q.requested_role, 'full_name', q.full_name,
             'admission_no', q.admission_no, 'employee_no', q.employee_no, 'message', q.message, 'status', q.status,
             'decision_note', q.decision_note, 'created_at', q.created_at, 'reviewed_at', q.reviewed_at,
             'username', p.username, 'email', u.email, 'email_confirmed', u.email_confirmed_at is not null,
             'provider', coalesce(u.raw_app_meta_data ->> 'provider', 'email'))
             order by q.created_at desc)
    from public.registration_requests q
    join public.profiles p on p.id = q.user_id
    join auth.users u on u.id = q.user_id
    where p_status = 'all' or q.status = p_status), '[]'::jsonb);
end;
$$;

create or replace function private.admin_list_accounts(p_query text default '', p_status text default 'all')
returns jsonb language plpgsql stable security definer set search_path = ''
as $$
begin
  perform private.require_admin();
  return coalesce((
    select jsonb_agg(jsonb_build_object(
             'id', p.id, 'username', p.username, 'full_name', p.full_name, 'status', p.status,
             'status_note', p.status_note, 'person_ref', p.person_ref, 'campus_id', p.campus_id, 'email', u.email,
             'roles', coalesce((select jsonb_agg(r.role order by r.role) from public.user_roles r where r.user_id = p.id), '[]'::jsonb),
             'last_sign_in_at', u.last_sign_in_at, 'created_at', p.created_at,
             'provider', coalesce(u.raw_app_meta_data ->> 'provider', 'email'))
             order by p.status, p.full_name)
    from public.profiles p join auth.users u on u.id = p.id
    where (p_status = 'all' or p.status = p_status)
      and (coalesce(p_query, '') = '' or p.username ilike '%' || p_query || '%' or p.full_name ilike '%' || p_query || '%'
           or u.email ilike '%' || p_query || '%' or p.person_ref ilike '%' || p_query || '%')), '[]'::jsonb);
end;
$$;

-- Shared guard for any change an admin makes to another account.
create or replace function private.check_can_manage(p_actor uuid, p_target uuid, p_new_roles public.app_role[])
returns void language plpgsql stable security definer set search_path = ''
as $$
declare actor_super boolean := private.has_role(p_actor, array['super_admin']::public.app_role[]);
begin
  if p_actor = p_target then
    raise exception 'You can''t change your own account or permissions' using errcode = '42501';
  end if;
  if not actor_super then
    if private.has_role(p_target, array['super_admin', 'principal']::public.app_role[]) then
      raise exception 'Only a super admin can manage principal or super admin accounts' using errcode = '42501';
    end if;
    if p_new_roles && array['super_admin', 'principal']::public.app_role[] then
      raise exception 'Only a super admin can grant the principal or super admin role' using errcode = '42501';
    end if;
  end if;
  if 'parent' = any (coalesce(p_new_roles, '{}')) then
    raise exception 'The parent portal is not available yet' using errcode = '22023';
  end if;
end;
$$;

create or replace function private.approve_registration(p_request uuid, p_role public.app_role, p_person_ref text default '',
                                                        p_campus uuid default null, p_note text default '')
returns jsonb language plpgsql security definer set search_path = ''
as $$
declare actor uuid := private.require_admin(); r public.registration_requests%rowtype;
begin
  select * into r from public.registration_requests where id = p_request for update;
  if not found then raise exception 'Request not found' using errcode = 'P0002'; end if;
  if r.status <> 'pending' then raise exception 'This request was already %', r.status using errcode = '22023'; end if;
  perform private.check_can_manage(actor, r.user_id, array[p_role]);
  if p_role = 'student' and length(trim(coalesce(p_person_ref, ''))) = 0 then
    raise exception 'Enter the student''s admission number to link the account' using errcode = '22023';
  end if;
  update public.registration_requests
     set status = 'approved', reviewed_by = actor, reviewed_at = now(), decision_note = left(coalesce(p_note, ''), 300)
   where id = r.id;
  update public.profiles
     set status = 'active', approved_by = actor, approved_at = now(), status_note = '',
         person_ref = left(trim(coalesce(p_person_ref, '')), 40), campus_id = p_campus
   where id = r.user_id;
  delete from public.user_roles where user_id = r.user_id;
  insert into public.user_roles (user_id, role, granted_by) values (r.user_id, p_role, actor);
  perform private.notify(r.user_id, 'success', 'Your account is approved',
                         'You can now use the school portal as ' || p_role || '.', '#/');
  perform private.audit(actor, 'approve', 'account', r.user_id::text,
                        'Approved ' || r.full_name || ' as ' || p_role || coalesce(' · ' || nullif(p_person_ref, ''), ''));
  return jsonb_build_object('ok', true);
end;
$$;

create or replace function private.reject_registration(p_request uuid, p_note text)
returns jsonb language plpgsql security definer set search_path = ''
as $$
declare actor uuid := private.require_admin(); r public.registration_requests%rowtype;
begin
  if length(trim(coalesce(p_note, ''))) < 3 then raise exception 'Give a short reason' using errcode = '22023'; end if;
  select * into r from public.registration_requests where id = p_request for update;
  if not found then raise exception 'Request not found' using errcode = 'P0002'; end if;
  if r.status <> 'pending' then raise exception 'This request was already %', r.status using errcode = '22023'; end if;
  perform private.check_can_manage(actor, r.user_id, '{}');
  update public.registration_requests
     set status = 'rejected', reviewed_by = actor, reviewed_at = now(), decision_note = left(p_note, 300) where id = r.id;
  update public.profiles set status = 'rejected', status_note = left(p_note, 300) where id = r.user_id and status = 'pending';
  perform private.notify(r.user_id, 'warning', 'Registration not approved', p_note, '');
  perform private.audit(actor, 'reject', 'account', r.user_id::text, 'Rejected ' || r.full_name || ': ' || p_note);
  return jsonb_build_object('ok', true);
end;
$$;

create or replace function private.set_account_status(p_user uuid, p_status text, p_note text default '')
returns jsonb language plpgsql security definer set search_path = ''
as $$
declare actor uuid := private.require_admin(); cur text;
begin
  if p_status not in ('active', 'suspended') then raise exception 'Status must be active or suspended' using errcode = '22023'; end if;
  perform private.check_can_manage(actor, p_user, '{}');
  select status into cur from public.profiles where id = p_user for update;
  if cur is null then raise exception 'Account not found' using errcode = 'P0002'; end if;
  if p_status = 'active' and not exists (select 1 from public.user_roles where user_id = p_user) then
    raise exception 'This account has no role yet — approve its registration instead' using errcode = '22023';
  end if;
  if p_status = 'suspended' and private.has_role(p_user, array['super_admin']::public.app_role[])
     and (select count(*) from public.user_roles r join public.profiles p on p.id = r.user_id
          where r.role = 'super_admin' and p.status = 'active' and p.id <> p_user) = 0 then
    raise exception 'You can''t suspend the last active super admin' using errcode = '42501';
  end if;
  update public.profiles set status = p_status, status_note = left(coalesce(p_note, ''), 300) where id = p_user;
  perform private.notify(p_user, case when p_status = 'active' then 'success' else 'warning' end,
                         case when p_status = 'active' then 'Your account was reactivated' else 'Your account was suspended' end,
                         coalesce(p_note, ''), '');
  perform private.audit(actor, case when p_status = 'active' then 'reactivate' else 'suspend' end, 'account', p_user::text, p_note);
  return jsonb_build_object('ok', true);
end;
$$;

create or replace function private.set_account_roles(p_user uuid, p_roles public.app_role[], p_person_ref text default null,
                                                     p_campus uuid default null)
returns jsonb language plpgsql security definer set search_path = ''
as $$
declare actor uuid := private.require_admin();
begin
  if coalesce(array_length(p_roles, 1), 0) = 0 then raise exception 'Choose at least one role' using errcode = '22023'; end if;
  perform private.check_can_manage(actor, p_user, p_roles);
  if not exists (select 1 from public.profiles where id = p_user and status = 'active') then
    raise exception 'Approve or reactivate the account first' using errcode = '22023';
  end if;
  if private.has_role(p_user, array['super_admin']::public.app_role[]) and not ('super_admin' = any (p_roles))
     and (select count(*) from public.user_roles r join public.profiles p on p.id = r.user_id
          where r.role = 'super_admin' and p.status = 'active' and p.id <> p_user) = 0 then
    raise exception 'You can''t remove the last active super admin' using errcode = '42501';
  end if;
  delete from public.user_roles where user_id = p_user;
  insert into public.user_roles (user_id, role, granted_by) select p_user, unnest(p_roles), actor;
  update public.profiles
     set person_ref = coalesce(left(trim(p_person_ref), 40), person_ref), campus_id = p_campus
   where id = p_user;
  perform private.audit(actor, 'roles', 'account', p_user::text, 'Roles set to ' || array_to_string(p_roles, ', '));
  return jsonb_build_object('ok', true);
end;
$$;

-- ── first super admin (one time, database owner only) ──────────────────────
create or replace function private.bootstrap_super_admin(p_email text)
returns text language plpgsql security definer set search_path = ''
as $$
declare uid uuid; confirmed timestamptz; uname text;
begin
  if exists (select 1 from public.user_roles where role = 'super_admin') then
    raise exception 'A super admin already exists. Use the app''s User management instead.' using errcode = '42501';
  end if;
  select id, email_confirmed_at into uid, confirmed from auth.users where lower(email) = lower(trim(p_email));
  if uid is null then
    raise exception 'No Supabase Auth user with email % — create it first under Authentication → Users', p_email using errcode = 'P0002';
  end if;
  if confirmed is null then
    raise exception 'That user''s email is not confirmed yet (tick "Auto confirm" or confirm the email first)' using errcode = '22023';
  end if;
  if not exists (select 1 from public.profiles where id = uid) then
    uname := private.clean_username(split_part(p_email, '@', 1));
    insert into public.profiles (id, username, full_name)
    values (uid, coalesce(nullif(uname, ''), 'admin') || case when exists (select 1 from public.profiles
              where lower(username) = coalesce(nullif(uname, ''), 'admin')) then (floor(random() * 9000) + 1000)::int::text else '' end,
            split_part(p_email, '@', 1));
  end if;
  update public.profiles set status = 'active', approved_at = now(), status_note = '' where id = uid;
  insert into public.user_roles (user_id, role) values (uid, 'super_admin') on conflict do nothing;
  update public.registration_requests set status = 'approved', reviewed_at = now(), decision_note = 'Bootstrap super admin'
   where user_id = uid and status = 'pending';
  perform private.audit(uid, 'bootstrap', 'account', uid::text, 'First super admin created for ' || p_email);
  return 'Super admin ready: ' || p_email;
end;
$$;

-- ── who may call what ──────────────────────────────────────────────────────
revoke all on all functions in schema private from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on all functions in schema private from anon, authenticated';
  end if;
end $$;
grant execute on function
  private.account_me(), private.submit_registration(text, text, text, text, text, text), private.username_available(text),
  private.email_for_username(text), private.login_blocked(text[], int, int), private.login_failed(text[]),
  private.login_succeeded(text), private.admin_list_registrations(text), private.admin_list_accounts(text, text),
  private.approve_registration(uuid, public.app_role, text, uuid, text), private.reject_registration(uuid, text),
  private.set_account_status(uuid, text, text), private.set_account_roles(uuid, public.app_role[], text, uuid)
to app_backend;
-- (No grant on the auth schema is needed: these SECURITY DEFINER functions run with the
--  owner's rights, so app_backend itself never touches auth.users directly.)
-- private.bootstrap_super_admin is deliberately NOT granted to anyone.

commit;
