-- Can education data share the Daniel AI Suite project with service-role access?
--
-- The question that decides it: Supabase's service_role has BYPASSRLS, so no policy protects
-- education rows from the suite's service key — and every suite app shares that same secrets block.
--
-- The claim under test: BYPASSRLS bypasses POLICIES, not PRIVILEGES. A role with no privilege on a
-- schema cannot reach its tables, policies or no policies. Supabase grants its defaults on `public`
-- specifically, including ALTER DEFAULT PRIVILEGES so future tables inherit them; a schema we create
-- and never grant falls outside all of that.
--
-- So this probe reproduces Supabase's real default grants, demonstrates the risk in `public`, then
-- shows the same role shut out of `education` — including when it tries to let itself back in, and
-- including tables created AFTER those defaults were set.
--
-- Every assertion checks resulting permissions, accessible records or database state. Where a refusal
-- can arrive as a warning rather than an error (a non-owner GRANT does exactly that), the error
-- channel is ignored and the privilege itself is asserted afterwards.
--
-- Run after 000/001/002 and after rls_matrix.sql, which creates edu_test and the fixtures.

set client_min_messages to warning;

create schema if not exists edu_test;

create table if not exists edu_test.coex (
    id     serial primary key,
    label  text    not null,
    passed boolean not null,
    detail text    not null default ''
);

create or replace function edu_test.coex_check(p_label text, p_actual anyelement, p_expected anyelement)
returns void
language plpgsql
security definer
set search_path = edu_test, pg_temp
as $$
begin
    insert into edu_test.coex (label, passed, detail)
    values (p_label, p_actual is not distinct from p_expected,
            case when p_actual is not distinct from p_expected then ''
                 else format('expected %s, got %s', p_expected, p_actual) end);
end
$$;

grant execute on function edu_test.coex_check(text, anyelement, anyelement) to service_role, authenticated;
grant usage on schema edu_test to service_role, authenticated;
grant select, insert on edu_test.coex to service_role;
grant usage, select on sequence edu_test.coex_id_seq to service_role;

-- ---------------------------------------------------------------------------
-- 1. Reproduce what Supabase actually does to the public schema.
-- ---------------------------------------------------------------------------

grant usage on schema public to service_role, anon, authenticated;
grant all privileges on all tables in schema public to service_role;
grant all privileges on all sequences in schema public to service_role;
alter default privileges in schema public grant all on tables to service_role;
alter default privileges in schema public grant all on sequences to service_role;

-- A table in `public` with forced RLS and a policy that permits nobody.
create table if not exists public.risk_demo (id serial primary key, secret text not null);
insert into public.risk_demo (secret) values ('a row no policy allows anyone to read');
alter table public.risk_demo enable row level security;
alter table public.risk_demo force row level security;
grant select, insert, update, delete on public.risk_demo to service_role;
-- A serial column needs the SEQUENCE too, or the INSERT fails on the sequence rather than the
-- table and the demonstration proves the wrong thing.
grant usage, select on sequence public.risk_demo_id_seq to service_role;
drop policy if exists risk_demo_nobody on public.risk_demo;
create policy risk_demo_nobody on public.risk_demo for select to authenticated using (false);

-- ---------------------------------------------------------------------------
-- 2. THE RISK, demonstrated: in `public`, service_role reads straight through
--    forced RLS and a deny-all policy.
-- ---------------------------------------------------------------------------

set role service_role;

do $$
declare n int;
begin
    begin
        execute 'select count(*) from public.risk_demo' into n;
        perform edu_test.coex_check(
            'RISK: service_role reads a public table through forced RLS and a deny-all policy',
            n > 0, true);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'RISK: service_role reads a public table through forced RLS and a deny-all policy',
            false, true);
    end;

    begin
        execute 'insert into public.risk_demo (secret) values (''written by service_role'')';
        perform edu_test.coex_check(
            'RISK: service_role also WRITES through forced RLS in public', true, true);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'RISK: service_role also WRITES through forced RLS in public', false, true);
    end;
end
$$;

-- ---------------------------------------------------------------------------
-- 3. THE MITIGATION: same role, same database, the education schema.
--    Still running as service_role.
-- ---------------------------------------------------------------------------

do $$
declare n int;
begin
    begin
        execute 'select count(*) from education.edu_member' into n;
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot read education.edu_member',
            'read ' || n || ' rows', 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot read education.edu_member', 'refused'::text, 'refused'::text);
    end;

    begin
        execute 'select count(*) from education.edu_evidence' into n;
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot read education.edu_evidence',
            'read ' || n || ' rows', 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot read education.edu_evidence', 'refused'::text, 'refused'::text);
    end;

    begin
        execute 'insert into education.edu_audit (action) values (''service-role-write'')';
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot write education.edu_audit', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot write education.edu_audit', 'refused'::text, 'refused'::text);
    end;

    -- Try to let itself back in. A non-owner GRANT raises a WARNING, not an error, and succeeds
    -- while granting nothing, so the privilege is asserted in section 4 instead.
    begin
        execute 'grant select on education.edu_member to service_role';
    exception when others then
        null;
    end;

    -- Try to remove the protection itself.
    begin
        execute 'alter table education.edu_member no force row level security';
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot clear forced RLS on an education table',
            'allowed'::text, 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot clear forced RLS on an education table',
            'refused'::text, 'refused'::text);
    end;

    begin
        execute 'drop policy edu_member_select_self on education.edu_member';
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot drop an education policy', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.coex_check(
            'MITIGATION: service_role cannot drop an education policy', 'refused'::text, 'refused'::text);
    end;
end
$$;

reset role;

-- ---------------------------------------------------------------------------
-- 4. State assertions, made as the owner: service_role cannot even resolve a
--    name in a schema it has no USAGE on, which is itself the point.
-- ---------------------------------------------------------------------------

select edu_test.coex_check(
    'service_role has no USAGE on the education schema',
    has_schema_privilege('service_role', 'education', 'usage'), false);

select edu_test.coex_check(
    'anon has no USAGE on the education schema',
    has_schema_privilege('anon', 'education', 'usage'), false);

select edu_test.coex_check(
    'service_role still has no SELECT on education.edu_member after trying to grant itself one',
    has_table_privilege('service_role', 'education.edu_member', 'select'), false);

select edu_test.coex_check(
    'forced RLS on education.edu_member survived the attempt to clear it',
    (select relforcerowsecurity from pg_class where oid = 'education.edu_member'::regclass), true);

select edu_test.coex_check(
    'the education policy survived the attempt to drop it',
    (select count(*)::int from pg_policies
      where schemaname = 'education' and tablename = 'edu_member'
        and policyname = 'edu_member_select_self'), 1);

select edu_test.coex_check(
    'service_role holds no privilege of any kind on any education table',
    (select count(*)::int from information_schema.role_table_grants
      where table_schema = 'education' and grantee = 'service_role'), 0);

select edu_test.coex_check(
    'service_role holds no privilege on any education SEQUENCE either',
    (select count(*)::int from information_schema.role_usage_grants
      where object_schema = 'education' and grantee = 'service_role'), 0);

select edu_test.coex_check(
    'no default privileges are configured for the education schema',
    (select count(*)::int from pg_default_acl d
      join pg_namespace n on n.oid = d.defaclnamespace
      where n.nspname = 'education'), 0);

-- ---------------------------------------------------------------------------
-- 5. FUTURE TABLES must not inherit access. Supabase's ALTER DEFAULT PRIVILEGES
--    covers `public`; a table created in `education` afterwards must stay out of reach.
-- ---------------------------------------------------------------------------

create table if not exists education.future_table_probe (id serial primary key, note text);

select edu_test.coex_check(
    'a table created in education AFTER the public defaults were set grants service_role nothing',
    has_table_privilege('service_role', 'education.future_table_probe', 'select'), false);

select edu_test.coex_check(
    'the same future table grants anon nothing',
    has_table_privilege('anon', 'education.future_table_probe', 'select'), false);

-- By contrast, a table created in public afterwards DOES inherit: the reason education is not there.
create table if not exists public.future_public_probe (id serial primary key, note text);

select edu_test.coex_check(
    'CONTRAST: a table created in public afterwards DOES inherit service_role access',
    has_table_privilege('service_role', 'public.future_public_probe', 'select'), true);

-- ---------------------------------------------------------------------------
-- 6. The schema must still work for the people it is for.
-- ---------------------------------------------------------------------------

set role authenticated;
select edu_test.jwt('33333333-3333-4333-8333-333333333333');

select edu_test.coex_check(
    'the student still reads their own education.edu_member row',
    (select count(*)::int from education.edu_member
      where auth_user_id = '33333333-3333-4333-8333-333333333333'), 1);

select edu_test.coex_check(
    'the student still cannot read another account in education.edu_member',
    (select count(*)::int from education.edu_member
      where auth_user_id = '44444444-4444-4444-8444-444444444444'), 0);

reset role;

-- ---------------------------------------------------------------------------
-- 7. Portability: no dependency on suite or platform tables, or lifting the
--    schema into its own project later becomes surgery.
-- ---------------------------------------------------------------------------

select edu_test.coex_check(
    'no education table has a foreign key out of the education schema',
    (select count(*)::int
       from pg_constraint c
       join pg_class t  on t.oid = c.conrelid
       join pg_class f  on f.oid = c.confrelid
       join pg_namespace tn on tn.oid = t.relnamespace
       join pg_namespace fn on fn.oid = f.relnamespace
      where c.contype = 'f' and tn.nspname = 'education' and fn.nspname <> 'education'), 0);

do $$
declare total int; failed int;
begin
    select count(*), count(*) filter (where not passed) into total, failed from edu_test.coex;
    raise notice 'COEXISTENCE PROBE: % of % expectations passed', total - failed, total;
end
$$;
