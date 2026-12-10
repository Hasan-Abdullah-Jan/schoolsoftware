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
