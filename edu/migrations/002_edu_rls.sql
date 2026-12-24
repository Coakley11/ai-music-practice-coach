-- Teacher & Student Center — P0 row-level security.
--
-- NOT APPLIED ANYWHERE. Isolated education project only.
--
-- Why this file is the centre of the whole project: in the existing suite the application connects
-- with the Supabase SERVICE ROLE key, and suite_access_policy.py says so plainly — "the Supabase
-- service key bypasses row-level security, so the application is the only gate". That was tolerable
-- while every workspace had exactly one occupant. Education data is the first case where one account
-- reads another's, so here the DATABASE is the gate and the application is the second line only.
--
-- Rules encoded below:
--   * anon gets nothing, anywhere.
--   * A student reads only their own rows and the assignments aimed at them.
--   * A teacher reads student data ONLY through an edu_enrollment row with status='active', and only
--     for their own assignments.
--   * A school admin reads membership and aggregates, never practice detail.
--   * Revocation takes effect on the next statement, by policy, not by an application check.
--
-- Recursion note: a policy on edu_member that itself selects from edu_member recurses infinitely in
-- Postgres. Every helper below is SECURITY DEFINER with a pinned search_path so policies can ask
-- "who am I?" without re-entering the policy being evaluated.

begin;

-- ---------------------------------------------------------------------------
-- Identity helpers (SECURITY DEFINER — they bypass RLS on purpose, and only to
-- answer questions about the CALLER, never to return another account's data)
-- ---------------------------------------------------------------------------

create or replace function education.edu_my_member_ids()
returns setof uuid
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select id from education.edu_member
    where auth_user_id = auth.uid() and status = 'active'
$$;

create or replace function education.edu_my_member_id(p_role text)
returns uuid
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select id from education.edu_member
    where auth_user_id = auth.uid() and status = 'active' and role = p_role
    limit 1
$$;

create or replace function education.edu_my_org_id()
returns uuid
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select org_id from education.edu_member
    where auth_user_id = auth.uid() and status = 'active' and role = 'school_admin'
      and org_id is not null
    limit 1
$$;

-- Is the caller an actively enrolled teacher of this student?
create or replace function education.edu_is_active_teacher_of(p_student uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1
        from education.edu_enrollment e
        where e.student_member_id = p_student
          and e.status = 'active'
          and e.teacher_member_id = education.edu_my_member_id('teacher')
    )
$$;

-- Does the caller own this assignment (as its teacher)?
create or replace function education.edu_owns_assignment(p_assignment uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1 from education.edu_assignment a
        where a.id = p_assignment
          and a.teacher_member_id = education.edu_my_member_id('teacher')
    )
$$;

-- Is this assignment aimed at the calling student, directly or through a class they are in?
create or replace function education.edu_assignment_targets_me(p_assignment uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1
        from education.edu_assignment_target t
        where t.assignment_id = p_assignment
          and (
                t.student_member_id = education.edu_my_member_id('student')
             or t.class_id in (
                    select cm.class_id from education.edu_class_member cm
                    where cm.student_member_id = education.edu_my_member_id('student')
                )
          )
    )
$$;

-- Does the caller hold the separate, consented scope flag for this student's full practice history?
-- Default scope is assignments_only; this returns false unless the flag was explicitly granted.
create or replace function education.edu_has_full_history_scope(p_student uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1 from education.edu_enrollment e
        where e.student_member_id = p_student
          and e.status = 'active'
          and e.teacher_member_id = education.edu_my_member_id('teacher')
          and coalesce((e.scope ->> 'full_practice_history')::boolean, false) is true
    )
$$;

revoke all on function education.edu_my_member_ids()                from public, anon;
revoke all on function education.edu_my_member_id(text)             from public, anon;
revoke all on function education.edu_my_org_id()                    from public, anon;
revoke all on function education.edu_is_active_teacher_of(uuid)     from public, anon;
revoke all on function education.edu_owns_assignment(uuid)          from public, anon;
revoke all on function education.edu_assignment_targets_me(uuid)    from public, anon;
revoke all on function education.edu_has_full_history_scope(uuid)   from public, anon;

grant execute on function education.edu_my_member_ids()              to authenticated;
grant execute on function education.edu_my_member_id(text)           to authenticated;
grant execute on function education.edu_my_org_id()                  to authenticated;
grant execute on function education.edu_is_active_teacher_of(uuid)   to authenticated;
grant execute on function education.edu_owns_assignment(uuid)        to authenticated;
grant execute on function education.edu_assignment_targets_me(uuid)  to authenticated;
grant execute on function education.edu_has_full_history_scope(uuid) to authenticated;

-- ---------------------------------------------------------------------------
-- Enable RLS and strip anon everywhere, before a single policy is written
-- ---------------------------------------------------------------------------

do $$
declare t text;
begin
    foreach t in array array[
        'edu_org', 'edu_member', 'edu_class', 'edu_class_member', 'edu_consent', 'edu_invite',
        'edu_enrollment', 'edu_assignment', 'edu_assignment_step', 'edu_assignment_target',
        'edu_plan', 'edu_plan_item', 'edu_attempt', 'edu_evidence', 'edu_submission',
        'edu_review', 'edu_audit'
    ]
    loop
        execute format('alter table education.%I enable row level security', t);
        execute format('alter table education.%I force row level security', t);
        execute format('revoke all on education.%I from anon', t);
        execute format('grant select, insert, update, delete on education.%I to authenticated', t);
    end loop;
end
$$;

-- ---------------------------------------------------------------------------
-- edu_member
-- ---------------------------------------------------------------------------

create policy edu_member_select_self on education.edu_member
    for select to authenticated
    using (auth_user_id = auth.uid());

create policy edu_member_select_enrolled_students on education.edu_member
    for select to authenticated
    using (role = 'student' and education.edu_is_active_teacher_of(id));

-- A student may see that their teacher exists (name only; this table holds no practice data).
create policy edu_member_select_my_teacher on education.edu_member
    for select to authenticated
    using (
        role = 'teacher'
        and exists (
            select 1 from education.edu_enrollment e
            where e.teacher_member_id = education.edu_member.id
              and e.status in ('invited', 'active')
              and e.student_member_id = education.edu_my_member_id('student')
        )
    );

create policy edu_member_select_org_admin on education.edu_member
    for select to authenticated
    using (org_id is not null and org_id = education.edu_my_org_id());

create policy edu_member_update_self on education.edu_member
    for update to authenticated
    using (auth_user_id = auth.uid())
    with check (auth_user_id = auth.uid());

-- ---------------------------------------------------------------------------
-- edu_enrollment — the permission primitive
-- ---------------------------------------------------------------------------

create policy edu_enrollment_select_party on education.edu_enrollment
    for select to authenticated
    using (
        teacher_member_id in (select education.edu_my_member_ids())
        or student_member_id in (select education.edu_my_member_ids())
    );

create policy edu_enrollment_insert_teacher on education.edu_enrollment
    for insert to authenticated
    with check (teacher_member_id = education.edu_my_member_id('teacher'));

-- Either party may change it: the student accepts or withdraws, the teacher revokes.
create policy edu_enrollment_update_party on education.edu_enrollment
    for update to authenticated
    using (
        teacher_member_id in (select education.edu_my_member_ids())
        or student_member_id in (select education.edu_my_member_ids())
    )
    with check (
        teacher_member_id in (select education.edu_my_member_ids())
        or student_member_id in (select education.edu_my_member_ids())
    );

-- ---------------------------------------------------------------------------
-- edu_consent — a student reads and writes their own; the teacher never reads the evidence
-- ---------------------------------------------------------------------------

create policy edu_consent_select_self on education.edu_consent
    for select to authenticated
    using (student_member_id in (select education.edu_my_member_ids()));

create policy edu_consent_insert_self on education.edu_consent
    for insert to authenticated
    with check (student_member_id = education.edu_my_member_id('student'));

-- ---------------------------------------------------------------------------
-- edu_invite — only its author reads it; consumption happens server-side (service key, audited),
-- because matching a token hash requires reading a row the invitee may not yet see.
-- ---------------------------------------------------------------------------

create policy edu_invite_select_author on education.edu_invite
    for select to authenticated
    using (teacher_member_id = education.edu_my_member_id('teacher'));

create policy edu_invite_insert_author on education.edu_invite
    for insert to authenticated
    with check (teacher_member_id = education.edu_my_member_id('teacher'));

create policy edu_invite_update_author on education.edu_invite
    for update to authenticated
    using (teacher_member_id = education.edu_my_member_id('teacher'))
    with check (teacher_member_id = education.edu_my_member_id('teacher'));

-- ---------------------------------------------------------------------------
-- edu_class / edu_class_member — a student sees classes they are in; never the roster's work
-- ---------------------------------------------------------------------------

create policy edu_class_all_teacher on education.edu_class
    for all to authenticated
    using (teacher_member_id = education.edu_my_member_id('teacher'))
    with check (teacher_member_id = education.edu_my_member_id('teacher'));

create policy edu_class_select_member on education.edu_class
    for select to authenticated
    using (
        id in (
            select cm.class_id from education.edu_class_member cm
            where cm.student_member_id = education.edu_my_member_id('student')
        )
    );

create policy edu_class_member_all_teacher on education.edu_class_member
    for all to authenticated
    using (
        class_id in (
            select c.id from education.edu_class c
            where c.teacher_member_id = education.edu_my_member_id('teacher')
        )
    )
    with check (
        class_id in (
            select c.id from education.edu_class c
            where c.teacher_member_id = education.edu_my_member_id('teacher')
        )
        and education.edu_is_active_teacher_of(student_member_id)
    );

create policy edu_class_member_select_self on education.edu_class_member
    for select to authenticated
    using (student_member_id in (select education.edu_my_member_ids()));

-- ---------------------------------------------------------------------------
-- edu_assignment / steps / targets
-- ---------------------------------------------------------------------------

create policy edu_assignment_all_teacher on education.edu_assignment
    for all to authenticated
    using (teacher_member_id = education.edu_my_member_id('teacher'))
    with check (teacher_member_id = education.edu_my_member_id('teacher'));

create policy edu_assignment_select_targeted on education.edu_assignment
    for select to authenticated
    using (education.edu_assignment_targets_me(id));

create policy edu_step_all_teacher on education.edu_assignment_step
    for all to authenticated
    using (education.edu_owns_assignment(assignment_id))
    with check (education.edu_owns_assignment(assignment_id));

create policy edu_step_select_targeted on education.edu_assignment_step
    for select to authenticated
    using (education.edu_assignment_targets_me(assignment_id));

create policy edu_target_all_teacher on education.edu_assignment_target
    for all to authenticated
    using (education.edu_owns_assignment(assignment_id))
    with check (
        education.edu_owns_assignment(assignment_id)
        and (
            student_member_id is null
            or education.edu_is_active_teacher_of(student_member_id)
        )
    );

-- A student sees only the target row that names them — never the rest of the class list.
create policy edu_target_select_self on education.edu_assignment_target
    for select to authenticated
    using (student_member_id in (select education.edu_my_member_ids()));

-- ---------------------------------------------------------------------------
-- edu_plan / edu_plan_item (created, unused in P0/P1)
-- ---------------------------------------------------------------------------

create policy edu_plan_all_teacher on education.edu_plan
    for all to authenticated
    using (teacher_member_id = education.edu_my_member_id('teacher'))
    with check (teacher_member_id = education.edu_my_member_id('teacher'));

create policy edu_plan_select_student on education.edu_plan
    for select to authenticated
    using (student_member_id in (select education.edu_my_member_ids()));

create policy edu_plan_item_all_teacher on education.edu_plan_item
    for all to authenticated
    using (
        plan_id in (
            select p.id from education.edu_plan p
            where p.teacher_member_id = education.edu_my_member_id('teacher')
        )
    )
    with check (
        plan_id in (
            select p.id from education.edu_plan p
            where p.teacher_member_id = education.edu_my_member_id('teacher')
        )
    );

-- ---------------------------------------------------------------------------
-- edu_attempt — the student owns it; the teacher reads it only for their own assignment
-- ---------------------------------------------------------------------------

create policy edu_attempt_all_student on education.edu_attempt
    for all to authenticated
    using (student_member_id in (select education.edu_my_member_ids()))
    with check (
        student_member_id = education.edu_my_member_id('student')
        and education.edu_assignment_targets_me(assignment_id)
    );

create policy edu_attempt_select_teacher on education.edu_attempt
    for select to authenticated
    using (
        education.edu_owns_assignment(assignment_id)
        and education.edu_is_active_teacher_of(student_member_id)
    );

-- ---------------------------------------------------------------------------
-- edu_evidence — append-only for the student; teacher-readable only for their own assignment.
-- No UPDATE and no DELETE policy exists for anyone: evidence is never rewritten or quietly removed,
-- which is what keeps the five verification levels meaningful.
-- ---------------------------------------------------------------------------

create policy edu_evidence_select_student on education.edu_evidence
    for select to authenticated
    using (student_member_id in (select education.edu_my_member_ids()));

create policy edu_evidence_insert_student on education.edu_evidence
    for insert to authenticated
    with check (
        student_member_id = education.edu_my_member_id('student')
        and education.edu_assignment_targets_me(assignment_id)
        -- A student may record what they did and what the app saw. They may NOT mint the three
        -- levels that require a teacher or an analysis run.
        and level in ('auto_tracked', 'self_reported', 'recording_submitted')
    );

create policy edu_evidence_select_teacher on education.edu_evidence
    for select to authenticated
    using (
        education.edu_owns_assignment(assignment_id)
        and education.edu_is_active_teacher_of(student_member_id)
    );

create policy edu_evidence_insert_teacher on education.edu_evidence
    for insert to authenticated
    with check (
        education.edu_owns_assignment(assignment_id)
        and education.edu_is_active_teacher_of(student_member_id)
        and level = 'teacher_reviewed'
    );

-- ---------------------------------------------------------------------------
-- edu_submission / edu_review
-- ---------------------------------------------------------------------------

create policy edu_submission_all_student on education.edu_submission
    for all to authenticated
    using (student_member_id in (select education.edu_my_member_ids()))
    with check (
        student_member_id = education.edu_my_member_id('student')
        and education.edu_assignment_targets_me(assignment_id)
    );

create policy edu_submission_select_teacher on education.edu_submission
    for select to authenticated
    using (
        education.edu_owns_assignment(assignment_id)
        and education.edu_is_active_teacher_of(student_member_id)
    );

create policy edu_submission_update_teacher on education.edu_submission
    for update to authenticated
    using (
        education.edu_owns_assignment(assignment_id)
        and education.edu_is_active_teacher_of(student_member_id)
    )
    with check (
        education.edu_owns_assignment(assignment_id)
        and education.edu_is_active_teacher_of(student_member_id)
    );

create policy edu_review_all_teacher on education.edu_review
    for all to authenticated
    using (teacher_member_id = education.edu_my_member_id('teacher'))
    with check (
        teacher_member_id = education.edu_my_member_id('teacher')
        and exists (
            select 1 from education.edu_submission s
            where s.id = submission_id
              and education.edu_owns_assignment(s.assignment_id)
              and education.edu_is_active_teacher_of(s.student_member_id)
        )
    );

create policy edu_review_select_student on education.edu_review
    for select to authenticated
    using (
        submission_id in (
            select s.id from education.edu_submission s
            where s.student_member_id in (select education.edu_my_member_ids())
        )
    );

-- ---------------------------------------------------------------------------
-- edu_audit — append-only. Nobody updates or deletes; a member reads their own trail.
-- ---------------------------------------------------------------------------

create policy edu_audit_insert_self on education.edu_audit
    for insert to authenticated
    with check (actor_member_id in (select education.edu_my_member_ids()));

create policy edu_audit_select_self on education.edu_audit
    for select to authenticated
    using (actor_member_id in (select education.edu_my_member_ids()));

-- ---------------------------------------------------------------------------
-- edu_org — read-only to its own members; created and changed server-side only.
-- ---------------------------------------------------------------------------

create policy edu_org_select_member on education.edu_org
    for select to authenticated
    using (
        id in (
            select m.org_id from education.edu_member m
            where m.auth_user_id = auth.uid() and m.org_id is not null
        )
    );

commit;

-- Verification to run immediately after, in the isolated project's SQL editor:
--   select relname, relrowsecurity, relforcerowsecurity from pg_class
--    where relnamespace = 'education'::regnamespace and relname like 'edu\_%';
--   -- every row must show true, true
--   select tablename, policyname, cmd, roles from pg_policies
--    where schemaname = 'education' and tablename like 'edu\_%' order by tablename, policyname;
--   select grantee, table_name, privilege_type from information_schema.role_table_grants
--    where table_schema = 'education' and table_name like 'edu\_%' and grantee = 'anon';
--   -- must return ZERO rows
