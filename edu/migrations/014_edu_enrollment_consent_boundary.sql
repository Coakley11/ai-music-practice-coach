-- 014: a teacher may invite a student. A teacher may not enroll one.
--
-- Found by run_dual_role_writes.py on 2026-12-22, which reported three failures:
--
--   [FAIL] they cannot enroll someone else's student into their own studio
--   [FAIL] they cannot set a goal for someone else's student
--   [FAIL] they cannot push a notification to an unrelated person
--
-- Three symptoms, ONE cause. The goal policy checks edu_is_active_teacher_of(student_member_id) and
-- the notification policy checks edu_is_active_teacher_of(member_id); both were working exactly as
-- designed. They let the writes through because the step before them had already forged an ACTIVE
-- enrollment, which made the attacker genuinely "an active teacher of" that student. Fixing the
-- downstream policies would have been fixing the wrong thing.
--
-- The hole was in 002:
--
--   create policy edu_enrollment_insert_teacher ... with check (
--       teacher_member_id = education.edu_my_member_id('teacher'));
--
-- It constrained who the teacher was and said nothing about what the row claimed. A teacher could
-- insert status='active', accepted_at=now() and a consent_id of their choosing -- accepting an
-- invitation on the student's behalf, on behalf of a student who had never been invited. Since
-- edu_is_active_teacher_of gates a teacher's read of a student's evidence, that is read access to
-- another teacher's student, obtained with one INSERT.
--
-- A fourth hole of the same family, found by reading rather than by the runner: the UPDATE policy
-- let EITHER party change the row, and edu_has_full_history_scope reads
-- scope->>'full_practice_history' from it. A teacher could therefore grant themselves a student's
-- full practice history -- which decision D12 reserves to the student's explicit consent -- by
-- updating their own enrollment row. Closed here too, because it is the same mistake: constraining
-- who may write without constraining what they may assert.
--
-- The legitimate invitation flow is unaffected. consume_invitation_SERVICE_PATH runs through
-- as_account("", privileged=True) and does not pass this policy at all, and edu_invite.py's
-- enrollment_row_for() already builds the row with status='invited'. The honest division is:
--
--   teacher inserts  -> 'invited'           (an offer)
--   student updates  -> 'active'            (acceptance; the student's own act)
--   either revokes   -> 'revoked'
--
set search_path = education, pg_temp;

-- ---------------------------------------------------------------------------
-- INSERT: a teacher creates an invitation, never a relationship
-- ---------------------------------------------------------------------------

drop policy if exists edu_enrollment_insert_teacher on education.edu_enrollment;

create policy edu_enrollment_insert_teacher on education.edu_enrollment
    for insert to authenticated
    with check (
        teacher_member_id = education.edu_my_member_id('teacher')
        -- What the row may claim, not merely who is writing it.
        and status = 'invited'
        and accepted_at is null
        and consent_id is null
        -- An invitation cannot arrive pre-loaded with the broadest scope either.
        and coalesce((scope ->> 'full_practice_history')::boolean, false) = false
    );

-- ---------------------------------------------------------------------------
-- UPDATE: only the student may accept, and only the student may widen scope
-- ---------------------------------------------------------------------------

drop policy if exists edu_enrollment_update_party on education.edu_enrollment;

create policy edu_enrollment_update_party on education.edu_enrollment
    for update to authenticated
    using (
        teacher_member_id in (select education.edu_my_member_ids())
        or student_member_id in (select education.edu_my_member_ids())
    )
    with check (
        (
            teacher_member_id in (select education.edu_my_member_ids())
            or student_member_id in (select education.edu_my_member_ids())
        )
        -- Only the student may make an enrollment active. A teacher moving their own invitation to
        -- 'active' is accepting on the student's behalf, which is the INSERT hole by another route.
        and (
            status <> 'active'
            or student_member_id in (select education.edu_my_member_ids())
        )
        -- Only the student may grant the full-practice-history scope (D12).
        and (
            coalesce((scope ->> 'full_practice_history')::boolean, false) = false
            or student_member_id in (select education.edu_my_member_ids())
        )
    );

-- ---------------------------------------------------------------------------
-- Prove both policies are in place and say what they must say
-- ---------------------------------------------------------------------------
--
-- Checked by reading the policy expressions, not by attempting a write: edu_enrollment is under
-- FORCE ROW LEVEL SECURITY, so a probe would run as the owner and tell us nothing about what an
-- authenticated teacher can do. The behavioural proof is run_dual_role_writes.py, which attempts the
-- exact forgery as a real teacher account and then counts the rows.
do $$
declare
    ins text;
    upd text;
begin
    select pg_get_expr(p.polwithcheck, p.polrelid) into ins
    from pg_policy p join pg_class t on t.oid = p.polrelid
    join pg_namespace n on n.oid = t.relnamespace
    where n.nspname = 'education' and t.relname = 'edu_enrollment'
      and p.polname = 'edu_enrollment_insert_teacher';

    select pg_get_expr(p.polwithcheck, p.polrelid) into upd
    from pg_policy p join pg_class t on t.oid = p.polrelid
    join pg_namespace n on n.oid = t.relnamespace
    where n.nspname = 'education' and t.relname = 'edu_enrollment'
      and p.polname = 'edu_enrollment_update_party';

    if ins is null or upd is null then
        raise exception 'migration 014 did not take: an edu_enrollment policy is missing.';
    end if;
    if ins not like '%invited%' then
        raise exception
            'migration 014 did not take: the insert policy still permits any status. It reads: %',
            ins;
    end if;
    if ins not like '%accepted_at%' or ins not like '%consent_id%' then
        raise exception
            'migration 014 is incomplete: the insert policy does not constrain acceptance. '
            'It reads: %', ins;
    end if;
    if upd not like '%full_practice_history%' then
        raise exception
            'migration 014 is incomplete: the update policy does not reserve the '
            'full-practice-history scope to the student. It reads: %', upd;
    end if;
end
$$;
