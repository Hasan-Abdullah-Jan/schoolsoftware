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
