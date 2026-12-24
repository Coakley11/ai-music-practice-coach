-- Supabase compatibility shim — FOR LOCAL / VM TESTING ONLY.
--
-- Supabase provides all of this natively. Do NOT run this file against a Supabase project: it would
-- try to redefine platform objects. It exists so the education policies in 002_edu_rls.sql can be
-- proved on a plain PostgreSQL 16 instance, which is where they are actually tested, because
-- row-level security, SECURITY DEFINER, GRANT/REVOKE and the TRUNCATE/TRIGGER privileges are all
-- plain PostgreSQL features and need no Supabase stack to verify.
--
-- What it recreates, matching Supabase's own definitions:
--   * the three API roles (anon, authenticated, service_role);
--   * the auth schema and auth.uid(), which reads the 'sub' claim out of the request's JWT claims
--     GUC exactly as Supabase's does.
--
-- Honest limit: proving the policies here proves the POLICIES. It does not prove that Supabase's
-- PostgREST layer exposes them identically — role switching and the API surface still need a real
-- project. See docs/EDU_P0_SETUP_CHECKLIST.md §7.

begin;

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'anon') then
        create role anon nologin noinherit;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'authenticated') then
        create role authenticated nologin noinherit;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'service_role') then
        create role service_role nologin noinherit bypassrls;
    end if;
end
$$;

create schema if not exists auth;

grant usage on schema auth to anon, authenticated, service_role;
grant usage on schema public to anon, authenticated, service_role;

-- Supabase's definition: the 'sub' claim of the verified JWT, or NULL when there is none.
create or replace function auth.uid()
returns uuid
language sql
stable
as $$
    select nullif(
        current_setting('request.jwt.claims', true)::json ->> 'sub',
        ''
    )::uuid
$$;

-- Supabase's own auth.users, reduced to the one column the education schema depends on. It exists
-- here so a restore rehearsal can MEASURE the identity gap: edu_member.auth_user_id points into this
-- table, a schema-only dump cannot carry it, and a restore into a different project therefore leaves
-- every member row referencing an account that is not there. Counting those rows proves the
-- dependency instead of asserting it in prose.
create table if not exists auth.users (id uuid primary key);

create or replace function auth.role()
returns text
language sql
stable
as $$
    select nullif(
        current_setting('request.jwt.claims', true)::json ->> 'role',
        ''
    )::text
$$;

commit;
