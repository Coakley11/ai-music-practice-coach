-- 018: make "minor enrollment remains disabled" a mechanism rather than a sentence.
--
-- Decision D13 says minor-related enrollment stays disabled, and the plan's §9 gate says parental
-- consent must be recorded BEFORE enrollment for any account flagged is_minor. Reading the code for
-- the Phase 4 minors requirements found that neither was implemented anywhere:
--
--   * edu_member.is_minor has existed since migration 001. It is selected into a dataclass and
--     never consulted. No policy, trigger, function or interface reads it to decide anything.
--   * edu_consent.kind accepts 'parent_guardian'. Nothing in the application has ever written it;
--     record_consent_and_activate writes 'student_self' unconditionally.
--   * is_minor was not in the privileged-column guard (003, extended by 015), so a member could
--     clear their own flag -- which would have made any check built on it bypassable in one UPDATE.
--
-- So minor enrollment was "disabled" only in the sense that nobody had created one. A fourteen
-- year old accepting an invitation today would be enrolled as an adult, silently, and the product
-- would have no idea. That is the one failure in this schema that cannot be fixed after the fact,
-- because by the time it is noticed a minor's practice data is already being read by somebody.
--
-- This migration fails closed: activation is REFUSED for a member flagged as a minor, with no path
-- to override it from the application. That is D13 implemented literally. When safeguarding and
-- parental consent are designed and approved, a later migration can relax this to "refused unless
-- the referenced consent is kind = 'parent_guardian'" -- the exception message names that
-- deliberately, so whoever hits it learns what is missing instead of only that they are blocked.
--
set search_path = education, pg_temp;

-- ---------------------------------------------------------------------------
-- 1. A minor's flag is not self-editable
-- ---------------------------------------------------------------------------
-- Extends the guard 003 created and 015 widened. Without this, every rule below is one UPDATE away
-- from being irrelevant.

create or replace function education.edu_member_guard_privileged_columns()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
begin
    if current_user = 'authenticated' then
        if new.verification_status is distinct from old.verification_status then
            raise exception 'verification_status is not self-editable';
        end if;
        if new.org_id is distinct from old.org_id then
            raise exception 'org_id is not self-editable: administrator privileges require '
                            'separately authorized organizational membership';
        end if;
        if new.role is distinct from old.role then
            raise exception 'role is not self-editable';
        end if;
        if new.status is distinct from old.status then
            raise exception 'status is not self-editable: activation and suspension are not '
                            'self-service';
        end if;
        -- Added by 018. A safeguarding flag that its subject can clear is not a safeguard.
        if new.is_minor is distinct from old.is_minor then
            raise exception 'is_minor is not self-editable: it is a safeguarding flag, not a '
                            'profile preference';
        end if;
    end if;
    return new;
end
$$;

drop trigger if exists edu_member_guard_privileged_columns_trg on education.edu_member;
create trigger edu_member_guard_privileged_columns_trg
    before update on education.edu_member
    for each row execute function education.edu_member_guard_privileged_columns();

-- ---------------------------------------------------------------------------
-- 2. An enrollment cannot become active for a minor
-- ---------------------------------------------------------------------------
-- Deliberately applies to EVERY caller, including the privileged service path. The invitation
-- service runs as a privileged account by design, so a guard that exempted it would leave the
-- actual enrollment route open -- which is the route a real minor would arrive through.

create or replace function education.edu_enrollment_guard_minor()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
declare
    minor boolean;
begin
    if new.status <> 'active' then
        return new;
    end if;
    select m.is_minor into minor
    from education.edu_member m
    where m.id = new.student_member_id;
    if coalesce(minor, false) then
        raise exception
            'enrollment of a minor is disabled (decision D13). Parental or guardian consent, '
            'safeguarding and data-retention requirements are not implemented: an enrollment for '
            'this student cannot be activated. See edu/planning/MINORS_REQUIREMENTS.md.';
    end if;
    return new;
end
$$;

drop trigger if exists edu_enrollment_guard_minor_trg on education.edu_enrollment;
create trigger edu_enrollment_guard_minor_trg
    before insert or update on education.edu_enrollment
    for each row execute function education.edu_enrollment_guard_minor();

-- ---------------------------------------------------------------------------
-- Prove it took
-- ---------------------------------------------------------------------------
do $$
declare
    body text;
    attached int;
    col text;
begin
    select pg_get_functiondef(p.oid) into body
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'education' and p.proname = 'edu_member_guard_privileged_columns';
    for col in select unnest(array['verification_status', 'org_id', 'role', 'status', 'is_minor'])
    loop
        if body is null or body not like '%' || col || ' is distinct from old.' || col || '%' then
            raise exception
                'migration 018 did not take: the member guard does not compare %. It reads: %',
                col, body;
        end if;
    end loop;

    select pg_get_functiondef(p.oid) into body
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'education' and p.proname = 'edu_enrollment_guard_minor';
    if body is null or body not like '%is_minor%' then
        raise exception 'migration 018 did not take: the minor enrollment guard is missing.';
    end if;
    -- A guard that exempts the service path would leave the real enrollment route open.
    if body like '%current_user%' then
        raise exception
            'migration 018 is wrong: the minor guard is conditional on the caller. Enrollment of a '
            'minor must be refused for every caller, the privileged invitation service included.';
    end if;

    for col in select unnest(array['edu_member_guard_privileged_columns_trg',
                                   'edu_enrollment_guard_minor_trg'])
    loop
        select count(*) into attached
        from pg_trigger t where t.tgname = col and not t.tgisinternal;
        if attached < 1 then
            raise exception 'migration 018 did not take: trigger % is not attached.', col;
        end if;
    end loop;
end
$$;
