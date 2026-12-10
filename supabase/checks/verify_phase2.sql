-- Phase 2 verification — READ-ONLY. Safe to run any time in the Supabase SQL Editor.
-- Every row should say PASS. Copy the result table back to the developer.

with expected(t) as (values
  ('school_settings'), ('profiles'), ('user_roles'), ('registration_requests'), ('students'), ('teachers'),
  ('classes'), ('sections'), ('subjects'), ('teacher_assignments'), ('student_enrollments'), ('attendance'),
  ('timetable'), ('exams'), ('marks'), ('assignments'), ('assignment_submissions'), ('announcements'),
  ('notifications'), ('audit_logs'), ('campuses'), ('academic_years'), ('staff'), ('guardians'), ('invoices'),
  ('payments'), ('expenses'), ('payslips'), ('certificates'), ('sync_operations'), ('login_attempts')
),
checks as (
  select 1 as n, 'all expected tables/views exist' as check_name,
         (select count(*) from expected e
          where not exists (select 1 from information_schema.tables i
                            where i.table_schema = 'public' and i.table_name = e.t)) = 0 as ok,
         (select coalesce(string_agg(e.t, ', '), 'none missing') from expected e
          where not exists (select 1 from information_schema.tables i
                            where i.table_schema = 'public' and i.table_name = e.t)) as detail
  union all
  select 2, 'row level security is ON for every table',
         not exists (select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace
                     where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity),
         (select coalesce(string_agg(c.relname, ', '), 'all tables protected') from pg_class c
          join pg_namespace n on n.oid = c.relnamespace
          where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity)
  union all
  select 3, 'browser roles (anon, authenticated) have NO table privileges',
         not exists (select 1 from information_schema.role_table_grants
                     where table_schema = 'public' and grantee in ('anon', 'authenticated', 'PUBLIC')),
         (select coalesce(string_agg(distinct table_name, ', '), 'none') from information_schema.role_table_grants
          where table_schema = 'public' and grantee in ('anon', 'authenticated', 'PUBLIC'))
  union all
  select 4, 'internal helper functions are not callable by browser roles',
         not has_schema_privilege('anon', 'private', 'USAGE') and not has_schema_privilege('authenticated', 'private', 'USAGE'),
         'schema private'
  union all
  select 5, 'audit log is append-only (trigger present)',
         exists (select 1 from pg_trigger where tgname = 'audit_logs_no_update'), 'audit_logs_no_update'
  union all
  select 6, 'teacher double-booking is blocked by the database',
         exists (select 1 from pg_indexes where indexname = 'timetable_no_teacher_clash'), 'timetable_no_teacher_clash'
  union all
  select 7, 'one fee voucher per student per month',
         exists (select 1 from pg_indexes where indexname = 'invoices_one_per_month'), 'invoices_one_per_month'
  union all
  select 8, 'database is still empty (no school data yet)',
         (select count(*) from public.students) = 0 and (select count(*) from public.profiles) = 0,
         'students + profiles rows'
)
select n as "#", case when ok then 'PASS' else 'FAIL' end as result, check_name, detail
from checks order by n;
