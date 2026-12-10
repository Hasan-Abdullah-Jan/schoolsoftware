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
