-- 016: fix a regression introduced by 014, and put the scope rule where it can be expressed.
--
-- 014 added this to edu_enrollment_update_party's WITH CHECK, to stop a teacher granting themselves
-- a student's full practice history:
--
--   and (coalesce((scope ->> 'full_practice_history')::boolean, false) = false
--        or student_member_id in (select education.edu_my_member_ids()))
--
-- That is a rule about a VALUE, and the thing it needs to say is a rule about a TRANSITION. A RLS
-- WITH CHECK only ever sees the NEW row, so the clause does not ask "is this teacher turning the
-- flag on?" -- it asks "is the flag on?". Once a student had legitimately granted full history, the
-- flag stayed on, and so EVERY subsequent teacher update to that row was refused, including the one
-- that matters most: revoking the enrollment. A teacher could not end a relationship with a student
-- who had trusted them with more access. The stricter policy was strictly worse.
--
-- Found by walking the legitimate lifecycle (invite, accept, reject, withdraw, revoke consent,
-- terminate) against 014 rather than by a test, which is the honest reason to walk it.
--
-- A transition needs OLD and NEW, so it needs a trigger -- the same reason 003 guards
-- edu_member.role in a trigger and notes "RLS cannot restrict columns". The status half of 014's
-- clause stays in the policy, because that genuinely is a value rule: a teacher may never write
-- status = 'active', whatever the row said before.
--
set search_path = education, pg_temp;

-- ---------------------------------------------------------------------------
-- The policy: keep the status rule, drop the scope rule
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
        -- Only the student may make an enrollment active. A value rule, correctly expressed here:
        -- a teacher may not write 'active' regardless of what the row held before, so revoking
        -- (-> 'revoked') and cancelling an invitation stay open to both parties.
        and (
            status <> 'active'
            or student_member_id in (select education.edu_my_member_ids())
        )
    );

-- ---------------------------------------------------------------------------
-- The trigger: only the student may TURN ON the full-history scope (D12)
-- ---------------------------------------------------------------------------

create or replace function education.edu_enrollment_guard_scope()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
begin
    if current_user = 'authenticated'
       and coalesce((new.scope ->> 'full_practice_history')::boolean, false)
       and not coalesce((old.scope ->> 'full_practice_history')::boolean, false)
       and not exists (
           select 1 from education.edu_my_member_ids() m where m = new.student_member_id
       )
    then
        raise exception 'full_practice_history may only be granted by the student (decision D12)';
    end if;
    return new;
end
$$;

drop trigger if exists edu_enrollment_guard_scope_trg on education.edu_enrollment;
create trigger edu_enrollment_guard_scope_trg
    before update on education.edu_enrollment
    for each row execute function education.edu_enrollment_guard_scope();

-- ---------------------------------------------------------------------------
-- Prove the regression is gone and the rule survived the move
-- ---------------------------------------------------------------------------
do $$
declare
    upd text;
    body text;
    attached int;
begin
    select pg_get_expr(p.polwithcheck, p.polrelid) into upd
    from pg_policy p join pg_class t on t.oid = p.polrelid
    join pg_namespace n on n.oid = t.relnamespace
    where n.nspname = 'education' and t.relname = 'edu_enrollment'
      and p.polname = 'edu_enrollment_update_party';

    if upd is null then
        raise exception 'migration 016 did not take: the update policy is missing.';
    end if;
    -- The regression: if this clause is still in the policy, a teacher cannot revoke a
    -- full-history enrollment.
    if upd like '%full_practice_history%' then
        raise exception
            'migration 016 did not take: the scope clause is still in the UPDATE policy, which '
            'blocks a teacher from revoking a full-history enrollment. It reads: %', upd;
    end if;
    if upd not like '%active%' then
        raise exception
            'migration 016 went too far: the policy no longer reserves activation to the student. '
            'It reads: %', upd;
    end if;

    select pg_get_functiondef(p.oid) into body
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'education' and p.proname = 'edu_enrollment_guard_scope';
    if body is null or body not like '%full_practice_history%' then
        raise exception
            'migration 016 is incomplete: the scope rule was removed from the policy but the '
            'trigger that replaces it is missing.';
    end if;

    select count(*) into attached
    from pg_trigger t join pg_class c on c.oid = t.tgrelid
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'education' and c.relname = 'edu_enrollment'
      and t.tgname = 'edu_enrollment_guard_scope_trg' and not t.tgisinternal;
    if attached <> 1 then
        raise exception
            'migration 016 did not take: the scope guard is not attached (found % triggers).',
            attached;
    end if;
end
$$;
