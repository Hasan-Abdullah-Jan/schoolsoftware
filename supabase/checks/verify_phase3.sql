-- Phase 3 verification — READ-ONLY. Run in the Supabase SQL Editor after apply_phase3_accounts.sql.
-- Every row should say PASS (row 6 is information only).
with checks as (
  select 1 as n, 'sign-up trigger is installed on auth.users' as check_name,
         exists (select 1 from pg_trigger where tgname = 'on_auth_user_created' and tgrelid = 'auth.users'::regclass) as ok, '' as detail
  union all
  select 2, 'server role app_backend exists', exists (select 1 from pg_roles where rolname = 'app_backend'), ''
  union all
  select 3, 'browser roles cannot run any account function',
         not exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
                     where n.nspname = 'private' and (has_function_privilege('anon', p.oid, 'EXECUTE')
                                                      or has_function_privilege('authenticated', p.oid, 'EXECUTE'))), ''
  union all
  select 4, 'the one-time admin bootstrap is NOT callable by the server role',
         not has_function_privilege('app_backend', 'private.bootstrap_super_admin(text)', 'EXECUTE'), ''
  union all
  select 5, 'server role has no direct table access (only checked functions)',
         not exists (select 1 from information_schema.role_table_grants where grantee = 'app_backend'), ''
  union all
  select 6, 'INFO: super admins / pending requests', true,
         (select count(*) from public.user_roles where role = 'super_admin') || ' super admin(s), '
         || (select count(*) from public.registration_requests where status = 'pending') || ' pending request(s)'
  union all
  select 7, 'server role can sign in (password set)',
         (select rolcanlogin from pg_roles where rolname = 'app_backend'), 'run step 2 of the guide if this FAILS'
)
select n as "#", case when ok then 'PASS' else 'FAIL' end as result, check_name, detail from checks order by n;
