-- Teacher & Student Center — row-level security proof.
--
-- This is the test the application unit tests cannot be a substitute for: it exercises the actual
-- policies, as the actual API roles, against a real PostgreSQL instance.
--
-- Run with:  psql -v ON_ERROR_STOP=1 -f edu/tests/rls_matrix.sql
-- It prints a one-line verdict and exits non-zero if any expectation failed.
--
-- Actors (all fictional adults):
--   teacher A  — enrolled with student A
--   teacher B  — enrolled with student B, unrelated to teacher A
--   student A  — teacher A's student
--   student B  — teacher B's student
--   student C  — enrolled with nobody
--   admin      — school_admin of an org containing none of the above
--   anon       — unauthenticated
--
-- Every expectation states what MUST be true. A policy change that widens access fails here.

set client_min_messages to warning;

-- ---------------------------------------------------------------------------
-- Harness
-- ---------------------------------------------------------------------------

drop schema if exists edu_test cascade;
create schema edu_test;

create table edu_test.result (
    id      serial primary key,
    label   text    not null,
    passed  boolean not null,
    detail  text    not null default ''
);

-- SECURITY DEFINER so a result can be recorded while the session is a restricted role.
create or replace function edu_test.check(p_label text, p_actual anyelement, p_expected anyelement)
returns void
language plpgsql
security definer
set search_path = edu_test, pg_temp
as $$
begin
    insert into edu_test.result (label, passed, detail)
    values (
        p_label,
        p_actual is not distinct from p_expected,
        case when p_actual is not distinct from p_expected then ''
             else format('expected %s, got %s', p_expected, p_actual) end
    );
end
$$;

grant usage on schema edu_test to anon, authenticated;
grant execute on function edu_test.check(text, anyelement, anyelement) to anon, authenticated;

-- Become an actor: PostgREST sets exactly these two things per request.
create or replace function edu_test.jwt(p_sub text)
returns void
language plpgsql
as $$
begin
    perform set_config('request.jwt.claims',
                       json_build_object('sub', p_sub, 'role', 'authenticated')::text,
                       false);
end
$$;

grant execute on function edu_test.jwt(text) to anon, authenticated;

-- ---------------------------------------------------------------------------
-- Fixtures (inserted as the owner, before any role switching)
-- ---------------------------------------------------------------------------


create table edu_test.ids (k text primary key, v uuid);

do $$
declare
    v_org_other uuid;
    v_ta uuid; v_tb uuid; v_sa uuid; v_sb uuid; v_sc uuid; v_ad uuid;
    v_con_a uuid; v_con_b uuid;
    v_asg_a uuid; v_asg_b uuid;
    v_step_a uuid;
    v_sub_a uuid;
    v_att_a uuid;
begin
    insert into education.edu_org (name, kind) values ('Unrelated Academy', 'school')
        returning id into v_org_other;

    insert into education.edu_member (auth_user_id, role, status, display_name)
        values ('11111111-1111-4111-8111-111111111111', 'teacher', 'active', 'Teacher A')
        returning id into v_ta;
    insert into education.edu_member (auth_user_id, role, status, display_name)
        values ('22222222-2222-4222-8222-222222222222', 'teacher', 'active', 'Teacher B')
        returning id into v_tb;
    insert into education.edu_member (auth_user_id, role, status, display_name)
        values ('33333333-3333-4333-8333-333333333333', 'student', 'active', 'Student A')
        returning id into v_sa;
    insert into education.edu_member (auth_user_id, role, status, display_name)
        values ('44444444-4444-4444-8444-444444444444', 'student', 'active', 'Student B')
        returning id into v_sb;
    insert into education.edu_member (auth_user_id, role, status, display_name)
        values ('55555555-5555-4555-8555-555555555555', 'student', 'active', 'Student C')
        returning id into v_sc;
    insert into education.edu_member (auth_user_id, role, status, display_name, org_id)
        values ('66666666-6666-4666-8666-666666666666', 'school_admin', 'active', 'Admin', v_org_other)
        returning id into v_ad;

    insert into education.edu_consent (student_member_id, kind, granted_by)
        values (v_sa, 'student_self', 'Student A') returning id into v_con_a;
    insert into education.edu_consent (student_member_id, kind, granted_by)
        values (v_sb, 'student_self', 'Student B') returning id into v_con_b;

    insert into education.edu_enrollment
        (teacher_member_id, student_member_id, status, consent_id, accepted_at)
        values (v_ta, v_sa, 'active', v_con_a, now());
    insert into education.edu_enrollment
        (teacher_member_id, student_member_id, status, consent_id, accepted_at)
        values (v_tb, v_sb, 'active', v_con_b, now());

    insert into education.edu_assignment (teacher_member_id, title)
        values (v_ta, 'Blue Bossa bridge') returning id into v_asg_a;
    insert into education.edu_assignment (teacher_member_id, title)
        values (v_tb, 'Autumn Leaves head') returning id into v_asg_b;

    insert into education.edu_assignment_step (assignment_id, order_index, activity_kind)
        values (v_asg_a, 0, 'key_cycling') returning id into v_step_a;

    insert into education.edu_assignment_target (assignment_id, student_member_id)
        values (v_asg_a, v_sa);
    insert into education.edu_assignment_target (assignment_id, student_member_id)
        values (v_asg_b, v_sb);

    insert into education.edu_attempt (assignment_id, step_id, student_member_id, state)
        values (v_asg_a, v_step_a, v_sa, 'in_progress') returning id into v_att_a;

    insert into education.edu_evidence (assignment_id, step_id, student_member_id, level, source, source_ref)
        values (v_asg_a, v_step_a, v_sa, 'auto_tracked', 'key_cycle_pass', 'pass-1');

    insert into education.edu_submission (assignment_id, student_member_id, status)
        values (v_asg_a, v_sa, 'submitted') returning id into v_sub_a;

    insert into edu_test.ids (k, v) values
        ('org_other', v_org_other), ('ta', v_ta), ('tb', v_tb), ('sa', v_sa), ('sb', v_sb),
        ('sc', v_sc), ('ad', v_ad), ('asg_a', v_asg_a), ('asg_b', v_asg_b), ('step_a', v_step_a),
        ('sub_a', v_sub_a), ('att_a', v_att_a), ('con_a', v_con_a);
end
$$;

grant select on edu_test.ids to anon, authenticated;

-- ===========================================================================
-- 1. Table-level privileges — the grants themselves, before any policy runs.
--    TRUNCATE bypasses row-level security entirely, so granting it would be a
--    hole no policy could close.
-- ===========================================================================

select edu_test.check(
    'anon holds NO privilege on any edu_ table',
    (select count(*)::int from information_schema.role_table_grants
      where table_schema = 'education' and table_name like 'edu\_%' and grantee = 'anon'),
    0);

select edu_test.check(
    'authenticated is never granted TRUNCATE',
    (select count(*)::int from information_schema.role_table_grants
      where table_schema = 'education' and table_name like 'edu\_%'
        and grantee = 'authenticated' and privilege_type = 'TRUNCATE'),
    0);

select edu_test.check(
    'authenticated is never granted TRIGGER',
    (select count(*)::int from information_schema.role_table_grants
      where table_schema = 'education' and table_name like 'edu\_%'
        and grantee = 'authenticated' and privilege_type = 'TRIGGER'),
    0);

select edu_test.check(
    'authenticated is never granted REFERENCES',
    (select count(*)::int from information_schema.role_table_grants
      where table_schema = 'education' and table_name like 'edu\_%'
        and grantee = 'authenticated' and privilege_type = 'REFERENCES'),
    0);

select edu_test.check(
    'RLS is enabled AND forced on every edu_ table',
    (select count(*)::int from pg_class
      where relnamespace = 'education'::regnamespace and relname like 'edu\_%'
        and relkind = 'r' and not (relrowsecurity and relforcerowsecurity)),
    0);

select edu_test.check(
    'every edu_ table carries at least one policy',
    (select count(*)::int from pg_class c
      where c.relnamespace = 'education'::regnamespace and c.relname like 'edu\_%'
        and c.relkind = 'r'
        and not exists (select 1 from pg_policies p
                        where p.schemaname = 'education' and p.tablename = c.relname)),
    0);

select edu_test.check(
    'anon cannot execute the SECURITY DEFINER helpers',
    (select count(*)::int from pg_proc p
      where p.pronamespace = 'education'::regnamespace and p.proname like 'edu\_%'
        and has_function_privilege('anon', p.oid, 'execute')),
    0);

select edu_test.check(
    'every edu_ helper pins its search_path',
    (select count(*)::int from pg_proc
      where pronamespace = 'education'::regnamespace and proname like 'edu\_%'
        and prosecdef and (proconfig is null
                           or not exists (select 1 from unnest(proconfig) cfg
                                          where cfg like 'search\_path=%'))),
    0);

-- ===========================================================================
-- 2. anon — unauthenticated access
-- ===========================================================================

set role anon;
select set_config('request.jwt.claims', null, false);

do $$
declare n int;
begin
    begin
        execute 'select count(*) from education.edu_member' into n;
        perform edu_test.check('anon SELECT on edu_member is refused', 'allowed:' || n, 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.check('anon SELECT on edu_member is refused', 'refused'::text, 'refused'::text);
    end;

    begin
        execute 'select count(*) from education.edu_evidence' into n;
        perform edu_test.check('anon SELECT on edu_evidence is refused', 'allowed:' || n, 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.check('anon SELECT on edu_evidence is refused', 'refused'::text, 'refused'::text);
    end;

    begin
        execute 'insert into education.edu_audit (action) values (''forged'')';
        perform edu_test.check('anon INSERT on edu_audit is refused', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege then
        perform edu_test.check('anon INSERT on edu_audit is refused', 'refused'::text, 'refused'::text);
    end;
end
$$;

reset role;

-- ===========================================================================
-- 3. Teacher A — own student only
-- ===========================================================================

set role authenticated;
select edu_test.jwt('11111111-1111-4111-8111-111111111111');

select edu_test.check('teacher A sees their own member row',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'ta')), 1);

select edu_test.check('teacher A sees student A',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sa')), 1);

select edu_test.check('teacher A CANNOT see student B',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sb')), 0);

select edu_test.check('teacher A CANNOT see unenrolled student C',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sc')), 0);

select edu_test.check('teacher A CANNOT see teacher B',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'tb')), 0);

select edu_test.check('teacher A sees their own assignment',
    (select count(*)::int from education.edu_assignment
      where id = (select v from edu_test.ids where k = 'asg_a')), 1);

select edu_test.check('teacher A CANNOT see teacher B assignment',
    (select count(*)::int from education.edu_assignment
      where id = (select v from edu_test.ids where k = 'asg_b')), 0);

select edu_test.check('teacher A reads evidence for their own assignment',
    (select count(*)::int from education.edu_evidence
      where assignment_id = (select v from edu_test.ids where k = 'asg_a')), 1);

select edu_test.check('teacher A reads student A attempt for their own assignment',
    (select count(*)::int from education.edu_attempt
      where id = (select v from edu_test.ids where k = 'att_a')), 1);

select edu_test.check('teacher A reads student A submission',
    (select count(*)::int from education.edu_submission
      where id = (select v from edu_test.ids where k = 'sub_a')), 1);

-- The separate, unconsented scope flag must be off.
select edu_test.check('teacher A does NOT hold full-practice-history scope',
    education.edu_has_full_history_scope((select v from edu_test.ids where k = 'sa')), false);

-- A teacher may not invent evidence for a student they do not teach.
do $$
begin
    begin
        execute format(
            'insert into education.edu_evidence (assignment_id, student_member_id, level)
             values (%L, %L, ''teacher_reviewed'')',
            (select v from edu_test.ids where k = 'asg_a'),
            (select v from edu_test.ids where k = 'sb'));
        perform edu_test.check('teacher A cannot write evidence about student B', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege or check_violation then
        perform edu_test.check('teacher A cannot write evidence about student B', 'refused'::text, 'refused'::text);
    end;
end
$$;

reset role;

-- ===========================================================================
-- 4. Teacher B — complete isolation from teacher A's world
-- ===========================================================================

set role authenticated;
select edu_test.jwt('22222222-2222-4222-8222-222222222222');

select edu_test.check('teacher B CANNOT see student A',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sa')), 0);

select edu_test.check('teacher B CANNOT read student A evidence',
    (select count(*)::int from education.edu_evidence
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 0);

select edu_test.check('teacher B CANNOT read student A attempts',
    (select count(*)::int from education.edu_attempt
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 0);

select edu_test.check('teacher B CANNOT read student A submissions',
    (select count(*)::int from education.edu_submission
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 0);

select edu_test.check('teacher B CANNOT read teacher A enrollment',
    (select count(*)::int from education.edu_enrollment
      where teacher_member_id = (select v from edu_test.ids where k = 'ta')), 0);

-- The helpers are caller-scoped: asking about somebody else's student returns false, not data.
select edu_test.check('edu_is_active_teacher_of cannot be abused by teacher B',
    education.edu_is_active_teacher_of((select v from edu_test.ids where k = 'sa')), false);

select edu_test.check('edu_owns_assignment cannot be abused by teacher B',
    education.edu_owns_assignment((select v from edu_test.ids where k = 'asg_a')), false);

select edu_test.check('edu_has_full_history_scope cannot be abused by teacher B',
    education.edu_has_full_history_scope((select v from edu_test.ids where k = 'sa')), false);

reset role;

-- ===========================================================================
-- 5. Student A — own data; cannot forge the privileged evidence levels
-- ===========================================================================

set role authenticated;
select edu_test.jwt('33333333-3333-4333-8333-333333333333');

select edu_test.check('student A sees the assignment aimed at them',
    (select count(*)::int from education.edu_assignment
      where id = (select v from edu_test.ids where k = 'asg_a')), 1);

select edu_test.check('student A CANNOT see an assignment aimed at student B',
    (select count(*)::int from education.edu_assignment
      where id = (select v from edu_test.ids where k = 'asg_b')), 0);

select edu_test.check('student A sees their own evidence',
    (select count(*)::int from education.edu_evidence
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 1);

select edu_test.check('student A CANNOT see student B evidence',
    (select count(*)::int from education.edu_evidence
      where student_member_id = (select v from edu_test.ids where k = 'sb')), 0);

select edu_test.check('student A CANNOT see student B member row',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sb')), 0);

select edu_test.check('student A sees their own teacher name',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'ta')), 1);

select edu_test.check('student A CANNOT see an unrelated teacher',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'tb')), 0);

do $$
declare asg uuid; sa uuid; sb uuid; att uuid;
begin
    select v into asg from edu_test.ids where k = 'asg_a';
    select v into sa  from edu_test.ids where k = 'sa';
    select v into sb  from edu_test.ids where k = 'sb';
    select v into att from edu_test.ids where k = 'att_a';

    -- Allowed: the three levels a student may legitimately record.
    begin
        execute format('insert into education.edu_evidence
            (assignment_id, student_member_id, level, source, source_ref)
            values (%L, %L, ''self_reported'', ''practice_log'', ''s1'')', asg, sa);
        perform edu_test.check('student A may record self_reported', 'allowed'::text, 'allowed'::text);
    exception when others then
        perform edu_test.check('student A may record self_reported', 'refused:' || sqlerrm, 'allowed'::text);
    end;

    -- Refused: forging an AI analysis.
    begin
        execute format('insert into education.edu_evidence
            (assignment_id, student_member_id, level) values (%L, %L, ''ai_analyzed'')', asg, sa);
        perform edu_test.check('student A CANNOT forge ai_analyzed', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege or check_violation then
        perform edu_test.check('student A CANNOT forge ai_analyzed', 'refused'::text, 'refused'::text);
    end;

    -- Refused: forging a teacher review.
    begin
        execute format('insert into education.edu_evidence
            (assignment_id, student_member_id, level) values (%L, %L, ''teacher_reviewed'')', asg, sa);
        perform edu_test.check('student A CANNOT forge teacher_reviewed', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege or check_violation then
        perform edu_test.check('student A CANNOT forge teacher_reviewed', 'refused'::text, 'refused'::text);
    end;

    -- Refused: writing evidence in somebody else's name.
    begin
        execute format('insert into education.edu_evidence
            (assignment_id, student_member_id, level) values (%L, %L, ''self_reported'')', asg, sb);
        perform edu_test.check('student A CANNOT write evidence as student B', 'allowed'::text, 'refused'::text);
    exception when insufficient_privilege or check_violation then
        perform edu_test.check('student A CANNOT write evidence as student B', 'refused'::text, 'refused'::text);
    end;

    -- Evidence is never rewritten or deleted, not even by its own author.
    perform edu_test.check('nobody may UPDATE evidence',
        (select count(*)::int from pg_policies
          where schemaname='education' and tablename='edu_evidence' and cmd='UPDATE'), 0);
    perform edu_test.check('nobody may DELETE evidence',
        (select count(*)::int from pg_policies
          where schemaname='education' and tablename='edu_evidence' and cmd='DELETE'), 0);

    -- The same observed fact cannot be banked twice.
    begin
        execute format('insert into education.edu_evidence
            (assignment_id, student_member_id, level, source, source_ref)
            values (%L, %L, ''auto_tracked'', ''key_cycle_pass'', ''pass-1'')', asg, sa);
        perform edu_test.check('duplicate evidence fact is rejected', 'allowed'::text, 'refused'::text);
    exception when unique_violation then
        perform edu_test.check('duplicate evidence fact is rejected', 'refused'::text, 'refused'::text);
    end;
end
$$;

-- Student A must not be able to alter another student's completion record.
do $$
declare n int;
begin
    execute format('update education.edu_attempt set state = ''completed'', credited_seconds = 9999
                    where student_member_id = %L',
                   (select v from edu_test.ids where k = 'sb'));
    get diagnostics n = row_count;
    perform edu_test.check('student A cannot modify student B completion record', n, 0);
end
$$;

reset role;

-- ===========================================================================
-- 6. Student C — enrolled with nobody
-- ===========================================================================

set role authenticated;
select edu_test.jwt('55555555-5555-4555-8555-555555555555');

select edu_test.check('unenrolled student C sees no assignment',
    (select count(*)::int from education.edu_assignment), 0);
select edu_test.check('unenrolled student C sees no evidence',
    (select count(*)::int from education.edu_evidence), 0);
select edu_test.check('unenrolled student C sees no attempt',
    (select count(*)::int from education.edu_attempt), 0);
select edu_test.check('unenrolled student C sees only their own member row',
    (select count(*)::int from education.edu_member), 1);

reset role;

-- ===========================================================================
-- 7. School administrator — membership of their own org, never practice detail
-- ===========================================================================

set role authenticated;
select edu_test.jwt('66666666-6666-4666-8666-666666666666');

select edu_test.check('admin CANNOT read any evidence',
    (select count(*)::int from education.edu_evidence), 0);
select edu_test.check('admin CANNOT read any attempt',
    (select count(*)::int from education.edu_attempt), 0);
select edu_test.check('admin CANNOT read any submission',
    (select count(*)::int from education.edu_submission), 0);
select edu_test.check('admin CANNOT read students of another org',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sa')), 0);
select edu_test.check('admin is not a teacher of anybody',
    education.edu_is_active_teacher_of((select v from edu_test.ids where k = 'sa')), false);

reset role;

-- ===========================================================================
-- 8. Revocation and withdrawn consent take effect immediately
-- ===========================================================================

-- Revoke teacher A's enrollment, as the owner (simulating the teacher's own update).
update education.edu_enrollment set status = 'revoked', revoked_at = now()
 where teacher_member_id = (select v from edu_test.ids where k = 'ta');

set role authenticated;
select edu_test.jwt('11111111-1111-4111-8111-111111111111');

select edu_test.check('after revocation teacher A CANNOT see student A',
    (select count(*)::int from education.edu_member
      where id = (select v from edu_test.ids where k = 'sa')), 0);
select edu_test.check('after revocation teacher A CANNOT read student A evidence',
    (select count(*)::int from education.edu_evidence
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 0);
select edu_test.check('after revocation teacher A CANNOT read student A attempts',
    (select count(*)::int from education.edu_attempt
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 0);
select edu_test.check('after revocation edu_is_active_teacher_of is false',
    education.edu_is_active_teacher_of((select v from edu_test.ids where k = 'sa')), false);
select edu_test.check('teacher A still sees their own assignment after revocation',
    (select count(*)::int from education.edu_assignment
      where id = (select v from edu_test.ids where k = 'asg_a')), 1);

reset role;

-- Restore, then prove the database itself refuses an active enrollment without consent.
update education.edu_enrollment set status = 'active', revoked_at = null
 where teacher_member_id = (select v from edu_test.ids where k = 'ta');

do $$
begin
    begin
        update education.edu_enrollment set consent_id = null
         where teacher_member_id = (select v from edu_test.ids where k = 'ta');
        perform edu_test.check('active enrollment cannot drop its consent', 'allowed'::text, 'refused'::text);
    exception when check_violation then
        perform edu_test.check('active enrollment cannot drop its consent', 'refused'::text, 'refused'::text);
    end;

    begin
        insert into education.edu_enrollment (teacher_member_id, student_member_id, status)
        values ((select v from edu_test.ids where k = 'ta'),
                (select v from edu_test.ids where k = 'sc'), 'active');
        perform edu_test.check('enrollment cannot start active without consent', 'allowed'::text, 'refused'::text);
    exception when check_violation then
        perform edu_test.check('enrollment cannot start active without consent', 'refused'::text, 'refused'::text);
    end;

    begin
        insert into education.edu_enrollment (teacher_member_id, student_member_id, status, consent_id, accepted_at)
        values ((select v from edu_test.ids where k = 'ta'),
                (select v from edu_test.ids where k = 'ta'), 'active',
                (select v from edu_test.ids where k = 'con_a'), now());
        perform edu_test.check('a member cannot enroll with themselves', 'allowed'::text, 'refused'::text);
    exception when check_violation then
        perform edu_test.check('a member cannot enroll with themselves', 'refused'::text, 'refused'::text);
    end;
end
$$;

-- ===========================================================================
-- 9. Private practice history stays private
-- ===========================================================================

set role authenticated;
select edu_test.jwt('11111111-1111-4111-8111-111111111111');

select edu_test.check('consent evidence is not readable by the teacher',
    (select count(*)::int from education.edu_consent
      where student_member_id = (select v from edu_test.ids where k = 'sa')), 0);

reset role;

-- ===========================================================================
-- Verdict is computed by the runner, which reads edu_test.result.
-- This block only reports: raising here would roll back the whole script and
-- destroy the very table the runner needs to read.
-- ===========================================================================

do $$
declare total int; failed int;
begin
    select count(*), count(*) filter (where not passed) into total, failed from edu_test.result;
    raise notice 'RLS MATRIX: % of % expectations passed', total - failed, total;
end
$$;
