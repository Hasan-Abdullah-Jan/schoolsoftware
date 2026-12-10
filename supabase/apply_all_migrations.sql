-- GENERATED FILE — do not edit. Rebuild with: python scripts/build_supabase_bundle.py
-- Applies every migration in supabase/migrations/ in order, inside ONE transaction.
-- For a NEW, EMPTY Supabase project only. If anything fails, nothing is changed.

begin;

-- >>> 20261211000001_foundation.sql
-- ============================================================================
-- 0001 · Foundation
-- Private helper schema, shared trigger functions and the role enum.
-- Safe to run on a brand-new, empty Supabase project. Creates no data.
-- ============================================================================

-- Helpers live in a schema that the Supabase Data API does NOT expose,
-- so nobody can call them through the public REST endpoint.
create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to postgres;

-- Roles a user can hold inside the school. Authority comes from user_roles,
-- never from anything the browser sends.
create type public.app_role as enum ('super_admin', 'principal', 'accountant', 'teacher', 'student', 'parent');

-- Keeps updated_at honest on every UPDATE.
create or replace function private.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

-- Lock a table down the moment it is created:
--   * Row Level Security ON  → with no policies, nobody but the owner / service role sees a row
--   * revoke every privilege from the public API roles (anon, authenticated)
-- Phase 5 adds narrowly scoped grants + policies table by table.
create or replace function private.lock_down(tbl regclass)
returns void
language plpgsql
set search_path = ''
as $$
begin
  execute format('alter table %s enable row level security', tbl);
  execute format('revoke all on table %s from public', tbl);
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute format('revoke all on table %s from anon', tbl);
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute format('revoke all on table %s from authenticated', tbl);
  end if;
end;
$$;

-- Attach the updated_at trigger to a table.
create or replace function private.track_updates(tbl regclass)
returns void
language plpgsql
set search_path = ''
as $$
begin
  execute format(
    'create trigger set_updated_at before update on %s for each row execute function private.set_updated_at()', tbl);
end;
$$;

revoke all on all functions in schema private from public;

-- >>> 20261211000002_school_structure.sql
-- ============================================================================
-- 0002 · School structure
-- Settings, campuses, academic years, classes, sections, subjects, periods.
-- ============================================================================

-- One row per Supabase project (decision D2: one school per project).
create table public.school_settings (
  id               uuid primary key default gen_random_uuid(),
  singleton        boolean not null default true unique check (singleton),
  name             text not null default 'School' check (length(name) between 2 and 150),
  tagline          text not null default '',
  address          text not null default '',
  phone            text not null default '',
  email            text not null default '',
  logo_path        text,                                   -- Supabase Storage path
  currency         text not null default 'Rs',
  bank_name        text not null default '',
  bank_title       text not null default '',
  bank_account     text not null default '',
  bank_iban        text not null default '',
  challan_note     text not null default '',
  fee_due_day      integer not null default 10 check (fee_due_day between 1 and 28),
  late_fee         integer not null default 0 check (late_fee >= 0),
  sibling_discount integer not null default 0 check (sibling_discount between 0 and 100),
  pass_percent     integer not null default 33 check (pass_percent between 1 and 100),
  attendance_alert integer not null default 75 check (attendance_alert between 1 and 100),
  working_days     smallint[] not null default '{0,1,2,3,4,5}',      -- 0 = Monday
  grade_scale      jsonb not null default '[
    {"min":80,"grade":"A1","remark":"Outstanding"},{"min":70,"grade":"A","remark":"Excellent"},
    {"min":60,"grade":"B","remark":"Very good"},{"min":50,"grade":"C","remark":"Good"},
    {"min":40,"grade":"D","remark":"Fair"},{"min":33,"grade":"E","remark":"Satisfactory"},
    {"min":0,"grade":"F","remark":"Needs improvement"}]'::jsonb,
  opening_cash     bigint not null default 0,
  opening_bank     bigint not null default 0,
  opening_date     date,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

create table public.campuses (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 2 and 100),
  code       text not null unique check (code ~ '^[A-Z0-9_-]{1,12}$'),
  address    text not null default '',
  phone      text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Academic years never overlap, and exactly one can be "current".
-- Every enrollment, assignment, exam and timetable row points at a year,
-- so moving to a new year never rewrites last year's records.
create table public.academic_years (
  id         uuid primary key default gen_random_uuid(),
  name       text not null unique check (name ~ '^\d{4}-\d{2}$'),        -- 2026-27
  start_date date not null,
  end_date   date not null,
  is_current boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (end_date > start_date),
  constraint academic_years_no_overlap exclude using gist (daterange(start_date, end_date, '[]') with &&)
);
create unique index academic_years_one_current on public.academic_years (is_current) where is_current;

create table public.classes (
  id          uuid primary key default gen_random_uuid(),
  campus_id   uuid not null references public.campuses (id) on delete restrict,
  name        text not null check (length(name) between 1 and 60),
  level       integer not null default 0,                    -- ordering and promotion (level + 1)
  tuition_fee integer not null default 0 check (tuition_fee >= 0),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  unique (campus_id, name)
);
create index classes_campus_level on public.classes (campus_id, level);

create table public.sections (
  id         uuid primary key default gen_random_uuid(),
  class_id   uuid not null references public.classes (id) on delete restrict,
  name       text not null check (name ~ '^[A-Z0-9 -]{1,20}$'),
  room       text not null default '',
  capacity   integer not null default 35 check (capacity between 1 and 200),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (class_id, name)
);
create index sections_class on public.sections (class_id);

create table public.subjects (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 1 and 60),
  code       text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index subjects_name_unique on public.subjects (lower(name));

-- Which subjects a class studies and how many periods a week (feeds the timetable generator).
create table public.class_subjects (
  class_id         uuid not null references public.classes (id) on delete cascade,
  subject_id       uuid not null references public.subjects (id) on delete restrict,
  periods_per_week integer not null default 5 check (periods_per_week between 0 and 12),
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  primary key (class_id, subject_id)
);
create index class_subjects_subject on public.class_subjects (subject_id);

create table public.periods (
  id         uuid primary key default gen_random_uuid(),
  number     integer not null unique check (number between 1 and 20),
  label      text not null default '',
  starts_at  time not null,
  ends_at    time not null,
  is_break   boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (ends_at > starts_at)
);

select private.lock_down(t) from unnest(array[
  'public.school_settings', 'public.campuses', 'public.academic_years', 'public.classes',
  'public.sections', 'public.subjects', 'public.class_subjects', 'public.periods']::regclass[]) t;
select private.track_updates(t) from unnest(array[
  'public.school_settings', 'public.campuses', 'public.academic_years', 'public.classes',
  'public.sections', 'public.subjects', 'public.class_subjects', 'public.periods']::regclass[]) t;

-- >>> 20261211000003_people.sql
-- ============================================================================
-- 0003 · People and accounts
-- Staff (with a `teachers` view), guardians, students, and the login side:
-- profiles, user_roles, registration_requests.
-- A person is stored once; accounts only LINK to people.
-- ============================================================================

-- All employees in one table (decision D3): teachers, accountant, principal, support staff.
create table public.staff (
  id            uuid primary key default gen_random_uuid(),
  campus_id     uuid references public.campuses (id) on delete set null,
  employee_no   text not null unique check (length(employee_no) between 1 and 20),
  name          text not null check (length(name) between 2 and 120),
  designation   text not null default 'Teacher',
  is_teaching   boolean not null default true,
  gender        text not null default '' check (gender in ('', 'Male', 'Female')),
  phone         text not null default '',
  email         text not null default '',
  cnic          text not null default '',
  qualification text not null default '',
  address       text not null default '',
  join_date     date,
  salary        integer not null default 0 check (salary >= 0),
  allowances    integer not null default 0 check (allowances >= 0),
  status        text not null default 'active' check (status in ('active', 'left')),
  left_on       date,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  check (status = 'active' or left_on is not null)
);
create index staff_campus on public.staff (campus_id);
create index staff_status on public.staff (status);

-- The required `teachers` table, as a view over staff so nobody is stored twice.
-- security_invoker = true: the caller's own permissions (and RLS) apply.
create view public.teachers with (security_invoker = true) as
  select id, campus_id, employee_no, name, designation, gender, phone, email, qualification, join_date, status,
         created_at, updated_at
  from public.staff
  where is_teaching;

-- Homeroom teacher of a section (needs staff, so added here).
alter table public.sections add column class_teacher_id uuid references public.staff (id) on delete set null;
create index sections_class_teacher on public.sections (class_teacher_id);

create table public.guardians (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 1 and 120),
  relation   text not null default 'Father',
  phone      text not null default '',
  alt_phone  text not null default '',
  cnic       text not null default '',
  email      text not null default '',
  occupation text not null default '',
  address    text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index guardians_phone on public.guardians (phone) where phone <> '';
create index guardians_cnic on public.guardians (cnic) where cnic <> '';

create table public.students (
  id                     uuid primary key default gen_random_uuid(),
  admission_no           text not null unique check (length(admission_no) between 1 and 30),
  name                   text not null check (length(name) between 2 and 120),
  father_name            text not null default '',
  mother_name            text not null default '',
  gender                 text not null default '' check (gender in ('', 'Male', 'Female')),
  dob                    date,
  b_form                 text not null default '',
  phone                  text not null default '',
  address                text not null default '',
  photo_path             text,                         -- Supabase Storage path
  blood_group            text not null default '' check (blood_group in ('', 'A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-')),
  medical_notes          text not null default '',     -- restricted column (see Phase 5)
  religion               text not null default 'Islam',
  nationality            text not null default 'Pakistani',
  place_of_birth         text not null default '',
  emergency_name         text not null default '',
  emergency_phone        text not null default '',
  admission_date         date not null default current_date,
  admission_class        text not null default '',
  previous_school        text not null default '',
  previous_class         text not null default '',
  leaving_certificate_no text not null default '',
  guardian_id            uuid references public.guardians (id) on delete set null,
  concession             integer not null default 0 check (concession >= 0),
  concession_reason      text not null default '',
  tuition_override       integer check (tuition_override >= 0),
  transport_fee          integer not null default 0 check (transport_fee >= 0),
  transport_route        text not null default '',
  status                 text not null default 'active' check (status in ('active', 'withdrawn', 'graduated')),
  left_on                date,
  left_reason            text not null default '',
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now(),
  check (status = 'active' or left_on is not null)
);
create index students_guardian on public.students (guardian_id);
create index students_status on public.students (status);
create index students_name on public.students (lower(name));
create index students_b_form on public.students (b_form) where b_form <> '';

-- ── Accounts ───────────────────────────────────────────────────────────────
-- One profile per Supabase Auth user. `status` is the approval gate:
-- only 'active' users ever see school data. Only privileged server-side
-- functions (Phase 3/4) may change status, links or roles.
create table public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  username    text not null check (username ~ '^[a-z0-9][a-z0-9._-]{2,29}$'),
  full_name   text not null default '' check (length(full_name) <= 120),
  status      text not null default 'pending' check (status in ('pending', 'active', 'rejected', 'suspended')),
  campus_id   uuid references public.campuses (id) on delete set null,   -- null = all campuses
  student_id  uuid unique references public.students (id) on delete set null,
  staff_id    uuid unique references public.staff (id) on delete set null,
  guardian_id uuid references public.guardians (id) on delete set null, -- future parent role
  approved_by uuid references public.profiles (id) on delete set null,
  approved_at timestamptz,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  check (student_id is null or staff_id is null)                        -- one person per account
);
-- Case-insensitive uniqueness; a unique index is race-proof (two sign-ups can't both win).
create unique index profiles_username_unique on public.profiles (lower(username));
create index profiles_status on public.profiles (status);

create table public.user_roles (
  user_id    uuid not null references public.profiles (id) on delete cascade,
  role       public.app_role not null,
  granted_by uuid references public.profiles (id) on delete set null,
  granted_at timestamptz not null default now(),
  primary key (user_id, role)
);
create index user_roles_role on public.user_roles (role);

create table public.registration_requests (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null references public.profiles (id) on delete cascade,
  requested_role text not null check (requested_role in ('student', 'teacher', 'parent')),
  full_name      text not null check (length(full_name) between 2 and 120),
  admission_no   text not null default '',
  employee_no    text not null default '',
  message        text not null default '' check (length(message) <= 500),
  status         text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  reviewed_by    uuid references public.profiles (id) on delete set null,
  reviewed_at    timestamptz,
  decision_note  text not null default '',
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  check (status = 'pending' or reviewed_at is not null)
);
-- A user can have at most one open request.
create unique index registration_one_pending on public.registration_requests (user_id) where status = 'pending';
create index registration_status on public.registration_requests (status, created_at);

-- ── Records about students ─────────────────────────────────────────────────
create table public.student_notes (
  id         uuid primary key default gen_random_uuid(),
  student_id uuid not null references public.students (id) on delete cascade,
  kind       text not null default 'note' check (kind in ('achievement', 'concern', 'discipline', 'note')),
  body       text not null check (length(body) between 2 and 2000),
  noted_on   date not null default current_date,
  author_id  uuid references public.profiles (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index student_notes_student on public.student_notes (student_id, noted_on desc);

-- Files live in Supabase Storage; this table is the index (exactly one owner).
create table public.documents (
  id           uuid primary key default gen_random_uuid(),
  student_id   uuid references public.students (id) on delete cascade,
  staff_id     uuid references public.staff (id) on delete cascade,
  title        text not null check (length(title) between 1 and 150),
  file_name    text not null,
  storage_path text not null unique,
  size_bytes   integer not null default 0 check (size_bytes between 0 and 10485760),
  uploaded_by  uuid references public.profiles (id) on delete set null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  check ((student_id is not null)::int + (staff_id is not null)::int = 1)
);
create index documents_student on public.documents (student_id);
create index documents_staff on public.documents (staff_id);

-- Admissions pipeline (inquiry → test → offered → enrolled | declined).
create table public.applications (
  id              uuid primary key default gen_random_uuid(),
  campus_id       uuid references public.campuses (id) on delete set null,
  class_id        uuid references public.classes (id) on delete set null,
  name            text not null check (length(name) between 2 and 120),
  father_name     text not null default '',
  phone           text not null default '',
  gender          text not null default '' check (gender in ('', 'Male', 'Female')),
  dob             date,
  previous_school text not null default '',
  source          text not null default 'Walk-in',
  stage           text not null default 'inquiry' check (stage in ('inquiry', 'test', 'offered', 'enrolled', 'declined')),
  test_date       date,
  test_score      integer check (test_score between 0 and 100),
  follow_up       date,
  notes           text not null default '',
  student_id      uuid references public.students (id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  check (stage <> 'enrolled' or student_id is not null)
);
create index applications_stage on public.applications (stage, follow_up);

select private.lock_down(t) from unnest(array[
  'public.staff', 'public.guardians', 'public.students', 'public.profiles', 'public.user_roles',
  'public.registration_requests', 'public.student_notes', 'public.documents', 'public.applications']::regclass[]) t;
select private.track_updates(t) from unnest(array[
  'public.staff', 'public.guardians', 'public.students', 'public.profiles',
  'public.registration_requests', 'public.student_notes', 'public.documents', 'public.applications']::regclass[]) t;
revoke all on public.teachers from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'anon') then revoke all on public.teachers from anon, authenticated; end if;
end $$;

-- >>> 20261211000004_academics.sql
-- ============================================================================
-- 0004 · Academics and daily operations
-- Enrollments (history per academic year), teacher assignments, timetable,
-- attendance, leave, calendar, assignments + submissions, exams and marks.
-- ============================================================================

-- One row per student per academic year. Promotion INSERTS a new row for the
-- next year; last year's row (and everything linked to it) is never rewritten.
create table public.student_enrollments (
  id               uuid primary key default gen_random_uuid(),
  student_id       uuid not null references public.students (id) on delete cascade,
  academic_year_id uuid not null references public.academic_years (id) on delete restrict,
  section_id       uuid not null references public.sections (id) on delete restrict,
  roll_no          integer check (roll_no > 0),
  outcome          text not null default '' check (outcome in ('', 'promoted', 'repeated', 'graduated', 'left')),
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  unique (student_id, academic_year_id)
);
create index enrollments_section_year on public.student_enrollments (section_id, academic_year_id);
create index enrollments_year on public.student_enrollments (academic_year_id);
create unique index enrollments_roll_unique on public.student_enrollments (academic_year_id, section_id, roll_no)
  where roll_no is not null;

-- Teacher X teaches subject Y to section Z in year N.
create table public.teacher_assignments (
  id               uuid primary key default gen_random_uuid(),
  academic_year_id uuid not null references public.academic_years (id) on delete restrict,
  section_id       uuid not null references public.sections (id) on delete cascade,
  subject_id       uuid not null references public.subjects (id) on delete restrict,
  staff_id         uuid not null references public.staff (id) on delete restrict,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  unique (academic_year_id, section_id, subject_id)
);
create index teacher_assignments_staff on public.teacher_assignments (staff_id, academic_year_id);
create index teacher_assignments_subject on public.teacher_assignments (subject_id);

-- The database itself refuses to double-book a section or a teacher.
create table public.timetable (
  id               uuid primary key default gen_random_uuid(),
  academic_year_id uuid not null references public.academic_years (id) on delete restrict,
  section_id       uuid not null references public.sections (id) on delete cascade,
  day_of_week      smallint not null check (day_of_week between 0 and 6),      -- 0 = Monday
  period_number    integer not null references public.periods (number) on update cascade on delete restrict,
  subject_id       uuid not null references public.subjects (id) on delete restrict,
  staff_id         uuid references public.staff (id) on delete set null,
  room             text not null default '',
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  unique (academic_year_id, section_id, day_of_week, period_number)
);
create unique index timetable_no_teacher_clash on public.timetable (academic_year_id, staff_id, day_of_week, period_number)
  where staff_id is not null;
create index timetable_subject on public.timetable (subject_id);

-- section_id is a snapshot of where the student sat THAT day, so moving a
-- student to another section later never rewrites old attendance.
create table public.attendance (
  id           uuid primary key default gen_random_uuid(),
  student_id   uuid not null references public.students (id) on delete cascade,
  section_id   uuid not null references public.sections (id) on delete restrict,
  attended_on  date not null,
  status       char(1) not null check (status in ('P', 'A', 'L', 'E', 'H')),  -- present, absent, late, excused, half-day
  note         text not null default '' check (length(note) <= 120),
  marked_by    uuid references public.profiles (id) on delete set null,
  client_op_id uuid unique,                                                   -- offline sync idempotency (Phase 7)
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  unique (student_id, attended_on)
);
create index attendance_section_date on public.attendance (section_id, attended_on);
create index attendance_date on public.attendance (attended_on);

create table public.staff_attendance (
  id          uuid primary key default gen_random_uuid(),
  staff_id    uuid not null references public.staff (id) on delete cascade,
  attended_on date not null,
  status      char(1) not null check (status in ('P', 'A', 'L', 'E', 'H')),
  check_in    time,
  check_out   time,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  unique (staff_id, attended_on),
  check (check_out is null or check_in is null or check_out >= check_in)
);
create index staff_attendance_date on public.staff_attendance (attended_on);

create table public.leave_requests (
  id           uuid primary key default gen_random_uuid(),
  student_id   uuid references public.students (id) on delete cascade,
  staff_id     uuid references public.staff (id) on delete cascade,
  from_date    date not null,
  to_date      date not null,
  reason       text not null check (length(reason) between 3 and 300),
  status       text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  requested_by uuid references public.profiles (id) on delete set null,
  reviewed_by  uuid references public.profiles (id) on delete set null,
  reviewed_at  timestamptz,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  check ((student_id is not null)::int + (staff_id is not null)::int = 1),
  check (to_date >= from_date and to_date - from_date <= 60)
);
create index leave_student on public.leave_requests (student_id, from_date);
create index leave_staff on public.leave_requests (staff_id, from_date);
create index leave_status on public.leave_requests (status);

create table public.events (
  id         uuid primary key default gen_random_uuid(),
  campus_id  uuid references public.campuses (id) on delete cascade,     -- null = whole school
  title      text not null check (length(title) between 2 and 150),
  kind       text not null default 'event' check (kind in ('holiday', 'exam', 'event', 'meeting')),
  start_date date not null,
  end_date   date not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (end_date >= start_date)
);
create index events_dates on public.events (start_date, end_date);

-- Homework / assignments set by teachers.
create table public.assignments (
  id               uuid primary key default gen_random_uuid(),
  academic_year_id uuid not null references public.academic_years (id) on delete restrict,
  section_id       uuid not null references public.sections (id) on delete cascade,
  subject_id       uuid not null references public.subjects (id) on delete restrict,
  staff_id         uuid references public.staff (id) on delete set null,
  title            text not null check (length(title) between 2 and 200),
  details          text not null default '',
  attachment_path  text,
  assigned_on      date not null default current_date,
  due_on           date not null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  check (due_on >= assigned_on)
);
create index assignments_section_due on public.assignments (section_id, due_on);
create index assignments_staff on public.assignments (staff_id);
create index assignments_subject on public.assignments (subject_id);

-- A student's submission and/or the teacher's check of it.
create table public.assignment_submissions (
  id              uuid primary key default gen_random_uuid(),
  assignment_id   uuid not null references public.assignments (id) on delete cascade,
  student_id      uuid not null references public.students (id) on delete cascade,
  status          text not null default 'submitted' check (status in ('submitted', 'done', 'late', 'missing')),
  body            text not null default '' check (length(body) <= 5000),
  attachment_path text,
  submitted_at    timestamptz,
  checked_by      uuid references public.profiles (id) on delete set null,
  checked_at      timestamptz,
  remark          text not null default '' check (length(remark) <= 200),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  unique (assignment_id, student_id)
);
create index submissions_student on public.assignment_submissions (student_id);

create table public.exams (
  id               uuid primary key default gen_random_uuid(),
  academic_year_id uuid not null references public.academic_years (id) on delete restrict,
  name             text not null check (length(name) between 2 and 100),
  kind             text not null default 'term' check (kind in ('test', 'term', 'final')),
  start_date       date,
  weight           integer not null default 100 check (weight between 0 and 100),
  published        boolean not null default false,
  published_at     timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  check (not published or published_at is not null)
);
create index exams_year on public.exams (academic_year_id, start_date);

-- Total marks and paper date for a subject, per class, per exam (also the date sheet).
create table public.exam_subjects (
  id         uuid primary key default gen_random_uuid(),
  exam_id    uuid not null references public.exams (id) on delete cascade,
  class_id   uuid not null references public.classes (id) on delete cascade,
  subject_id uuid not null references public.subjects (id) on delete restrict,
  max_marks  integer not null default 100 check (max_marks between 1 and 1000),
  paper_date date,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (exam_id, class_id, subject_id)
);
create index exam_subjects_subject on public.exam_subjects (subject_id);

create table public.marks (
  id         uuid primary key default gen_random_uuid(),
  exam_id    uuid not null references public.exams (id) on delete cascade,
  student_id uuid not null references public.students (id) on delete cascade,
  subject_id uuid not null references public.subjects (id) on delete restrict,
  obtained   integer check (obtained >= 0),          -- null + not absent = not entered yet
  absent     boolean not null default false,
  entered_by uuid references public.profiles (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (exam_id, student_id, subject_id),
  check (not (absent and obtained is not null))
);
create index marks_student on public.marks (student_id);
create index marks_subject on public.marks (subject_id);

-- Marks can never exceed the subject's total for the student's class that year,
-- and can't be changed once results are published.
create or replace function private.check_mark()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_max integer;
  v_published boolean;
begin
  select es.max_marks, e.published into v_max, v_published
  from public.exams e
  join public.student_enrollments en on en.student_id = new.student_id and en.academic_year_id = e.academic_year_id
  join public.sections s on s.id = en.section_id
  join public.exam_subjects es on es.exam_id = e.id and es.class_id = s.class_id and es.subject_id = new.subject_id
  where e.id = new.exam_id;
  if v_max is null then
    raise exception 'This subject is not part of the exam for the student''s class' using errcode = '23514';
  end if;
  if v_published then
    raise exception 'Results are published; unpublish before changing marks' using errcode = '23514';
  end if;
  if new.obtained is not null and new.obtained > v_max then
    raise exception 'Marks (%) are above the total (%)', new.obtained, v_max using errcode = '23514';
  end if;
  return new;
end;
$$;
create trigger check_mark before insert or update on public.marks for each row execute function private.check_mark();

create table public.exam_remarks (
  id         uuid primary key default gen_random_uuid(),
  exam_id    uuid not null references public.exams (id) on delete cascade,
  student_id uuid not null references public.students (id) on delete cascade,
  remark     text not null default '' check (length(remark) <= 300),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (exam_id, student_id)
);

select private.lock_down(t) from unnest(array[
  'public.student_enrollments', 'public.teacher_assignments', 'public.timetable', 'public.attendance',
  'public.staff_attendance', 'public.leave_requests', 'public.events', 'public.assignments',
  'public.assignment_submissions', 'public.exams', 'public.exam_subjects', 'public.marks',
  'public.exam_remarks']::regclass[]) t;
select private.track_updates(t) from unnest(array[
  'public.student_enrollments', 'public.teacher_assignments', 'public.timetable', 'public.attendance',
  'public.staff_attendance', 'public.leave_requests', 'public.events', 'public.assignments',
  'public.assignment_submissions', 'public.exams', 'public.exam_subjects', 'public.marks',
  'public.exam_remarks']::regclass[]) t;
revoke all on function private.check_mark() from public;

-- >>> 20261211000005_finance.sql
-- ============================================================================
-- 0005 · Finance
-- Fee plan, vouchers (invoices), payments, expenses, other income, payroll,
-- cash book transfers, certificates and race-safe document numbering.
-- Money is whole rupees (integer). Nothing financial is ever deleted:
-- payments are voided, vouchers are cancelled.
-- ============================================================================

-- Race-safe running numbers: INV-000123, RCT-000045, SLC-0007, admission nos.
-- private.next_number() locks the counter row, so two cashiers can never get
-- the same receipt number.
create table public.document_counters (
  name       text primary key check (name ~ '^[A-Z0-9_-]{1,20}$'),
  last_value bigint not null default 0 check (last_value >= 0),
  updated_at timestamptz not null default now()
);

create or replace function private.next_number(p_name text, p_width integer default 6)
returns text
language plpgsql
set search_path = ''
as $$
declare
  v bigint;
begin
  insert into public.document_counters (name, last_value) values (p_name, 1)
  on conflict (name) do update set last_value = public.document_counters.last_value + 1, updated_at = now()
  returning last_value into v;
  return p_name || '-' || lpad(v::text, p_width, '0');
end;
$$;
revoke all on function private.next_number(text, integer) from public;

create table public.fee_heads (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 2 and 80),
  amount     integer not null check (amount > 0),
  frequency  text not null default 'monthly' check (frequency in ('monthly', 'once')),
  class_id   uuid references public.classes (id) on delete cascade,     -- null = all classes
  campus_id  uuid references public.campuses (id) on delete cascade,
  is_active  boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index fee_heads_class on public.fee_heads (class_id);

-- One voucher per student per month (period) is enforced by a unique index;
-- one-off vouchers (period null) are unrestricted. section_id is a snapshot.
create table public.invoices (
  id         uuid primary key default gen_random_uuid(),
  number     text not null unique,
  student_id uuid not null references public.students (id) on delete restrict,
  section_id uuid references public.sections (id) on delete set null,
  period     text check (period ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  title      text not null check (length(title) between 2 and 120),
  issue_date date not null default current_date,
  due_date   date not null,
  total      integer not null default 0 check (total >= 0),
  paid       integer not null default 0 check (paid >= 0),
  cancelled  boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (paid <= total),
  check (not cancelled or paid = 0)
);
create unique index invoices_one_per_month on public.invoices (student_id, period) where period is not null;
create index invoices_student on public.invoices (student_id, due_date);
create index invoices_period on public.invoices (period);
create index invoices_section on public.invoices (section_id);
create index invoices_open on public.invoices (due_date) where not cancelled and paid < total;

create table public.invoice_lines (
  id         uuid primary key default gen_random_uuid(),
  invoice_id uuid not null references public.invoices (id) on delete cascade,
  label      text not null check (length(label) between 1 and 100),
  amount     integer not null,                                         -- negative = discount
  created_at timestamptz not null default now()
);
create index invoice_lines_invoice on public.invoice_lines (invoice_id);

-- One receipt can cover several vouchers (one row per voucher, same receipt_no).
create table public.payments (
  id           uuid primary key default gen_random_uuid(),
  receipt_no   text not null,
  invoice_id   uuid not null references public.invoices (id) on delete restrict,
  student_id   uuid not null references public.students (id) on delete restrict,
  amount       integer not null check (amount > 0),
  method       text not null default 'Cash' check (method in ('Cash', 'Bank', 'JazzCash', 'Easypaisa', 'Raast', 'Cheque', 'Card')),
  reference    text not null default '' check (length(reference) <= 80),
  received_on  date not null default current_date,
  received_by  uuid references public.profiles (id) on delete set null,
  voided       boolean not null default false,
  void_reason  text not null default '',
  voided_by    uuid references public.profiles (id) on delete set null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  unique (receipt_no, invoice_id),
  check (not voided or length(void_reason) >= 3)
);
create index payments_receipt on public.payments (receipt_no);
create index payments_student on public.payments (student_id);
create index payments_invoice on public.payments (invoice_id);
create index payments_received_on on public.payments (received_on) where not voided;

create table public.account_heads (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 2 and 80),
  kind       text not null check (kind in ('expense', 'income')),
  is_active  boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index account_heads_unique on public.account_heads (kind, lower(name));

create table public.payslips (
  id             uuid primary key default gen_random_uuid(),
  staff_id       uuid not null references public.staff (id) on delete restrict,
  period         text not null check (period ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  basic          integer not null default 0 check (basic >= 0),
  allowances     integer not null default 0 check (allowances >= 0),
  absent_days    numeric(4, 1) not null default 0 check (absent_days >= 0),
  deductions     integer not null default 0 check (deductions >= 0),
  deduction_note text not null default '',
  net            integer not null default 0 check (net >= 0),
  paid_on        date,
  method         text not null default '',
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (staff_id, period)
);

create table public.expenses (
  id          uuid primary key default gen_random_uuid(),
  campus_id   uuid references public.campuses (id) on delete set null,
  head_id     uuid not null references public.account_heads (id) on delete restrict,
  spent_on    date not null default current_date,
  description text not null default '' check (length(description) <= 200),
  vendor      text not null default '',
  amount      integer not null check (amount > 0),
  method      text not null default 'Cash',
  payslip_id  uuid unique references public.payslips (id) on delete restrict,   -- salary payments link back
  recorded_by uuid references public.profiles (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index expenses_spent_on on public.expenses (spent_on);
create index expenses_head on public.expenses (head_id);

create table public.other_income (
  id            uuid primary key default gen_random_uuid(),
  campus_id     uuid references public.campuses (id) on delete set null,
  head_id       uuid not null references public.account_heads (id) on delete restrict,
  received_on   date not null default current_date,
  description   text not null default '' check (length(description) <= 200),
  received_from text not null default '',
  amount        integer not null check (amount > 0),
  method        text not null default 'Cash',
  recorded_by   uuid references public.profiles (id) on delete set null,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index other_income_received_on on public.other_income (received_on);

-- Cash deposited into / withdrawn from the bank (moves money; not income or expense).
create table public.cash_transfers (
  id          uuid primary key default gen_random_uuid(),
  campus_id   uuid references public.campuses (id) on delete set null,
  moved_on    date not null default current_date,
  kind        text not null default 'deposit' check (kind in ('deposit', 'withdrawal')),
  amount      integer not null check (amount > 0),
  note        text not null default '',
  recorded_by uuid references public.profiles (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index cash_transfers_moved_on on public.cash_transfers (moved_on);

create table public.certificates (
  id         uuid primary key default gen_random_uuid(),
  number     text not null unique,
  student_id uuid not null references public.students (id) on delete restrict,
  kind       text not null check (kind in ('leaving', 'character', 'bonafide')),
  issued_on  date not null default current_date,
  details    jsonb not null default '{}'::jsonb,
  issued_by  uuid references public.profiles (id) on delete set null,
  created_at timestamptz not null default now()
);
create index certificates_student on public.certificates (student_id);

select private.lock_down(t) from unnest(array[
  'public.document_counters', 'public.fee_heads', 'public.invoices', 'public.invoice_lines', 'public.payments',
  'public.account_heads', 'public.payslips', 'public.expenses', 'public.other_income', 'public.cash_transfers',
  'public.certificates']::regclass[]) t;
select private.track_updates(t) from unnest(array[
  'public.document_counters', 'public.fee_heads', 'public.invoices', 'public.payments', 'public.account_heads',
  'public.payslips', 'public.expenses', 'public.other_income', 'public.cash_transfers']::regclass[]) t;

-- >>> 20261211000006_communication_audit.sql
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

-- >>> 20261211000007_security_baseline.sql
-- ============================================================================
-- 0007 · Security baseline (deny by default)
--
-- Supabase exposes the `public` schema through its Data API, and by default
-- grants the browser roles (anon, authenticated) full access to new tables.
-- Until Phase 5 adds precise policies, NOTHING in the school database is
-- reachable with the publishable key:
--   * RLS is enabled on every table (re-checked here)
--   * every privilege is revoked from anon / authenticated
--   * default privileges are changed so FUTURE tables start locked too
-- The server-side `service_role` is unaffected (it never reaches the browser).
-- ============================================================================

do $$
declare
  t record;
  has_api_roles boolean := exists (select 1 from pg_roles where rolname = 'anon')
                       and exists (select 1 from pg_roles where rolname = 'authenticated');
begin
  for t in select c.oid::regclass as tbl
           from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where n.nspname = 'public' and c.relkind = 'r'
  loop
    execute format('alter table %s enable row level security', t.tbl);
    execute format('revoke all on table %s from public', t.tbl);
    if has_api_roles then
      execute format('revoke all on table %s from anon, authenticated', t.tbl);
    end if;
  end loop;

  if has_api_roles then
    execute 'revoke all on all sequences in schema public from anon, authenticated';
    execute 'revoke all on public.teachers from anon, authenticated';
    -- New objects created later by the migration owner start locked as well.
    execute 'alter default privileges in schema public revoke all on tables from anon, authenticated';
    execute 'alter default privileges in schema public revoke all on sequences from anon, authenticated';
    execute 'alter default privileges in schema public revoke all on functions from anon, authenticated';
    execute 'revoke all on schema private from anon, authenticated';
  end if;
end $$;

-- Functions in `private` must never be callable by browser roles.
revoke all on all functions in schema private from public;

comment on schema private is 'Internal helpers. Not exposed through the Data API; not callable by anon/authenticated.';

commit;
