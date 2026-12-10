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
