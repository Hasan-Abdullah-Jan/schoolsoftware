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
