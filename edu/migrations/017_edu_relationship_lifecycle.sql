-- 017: make the relationship lifecycle expressible, and make consent revocation actually cut access.
--
-- Outstanding product requirements 1-4 asked for invitation cancellation and rejection, student
-- withdrawal, consent revocation and enrollment termination. Walking those against the schema found
-- that two of them were not merely unbuilt -- the database could not express them at all:
--
--   * There is no UPDATE policy on edu_consent. 002 gave a student select and insert on their own
--     consent and nothing else, so a student could grant consent and then had no way, at any layer,
--     to withdraw it. edu_consent.revoked_at has existed since 001 and nothing could ever set it.
--
--   * edu_is_active_teacher_of() asks only whether an enrollment row says 'active'. It never looks
--     at the consent that enrollment hangs from. So even once revoked_at could be set, setting it
--     would have changed nothing: every teacher read would have carried on working. A consent
--     withdrawal that does not withdraw access is worse than none, because it tells the student
--     they are protected when they are not.
--
-- Both are closed here, with the access check tightened FIRST in the file so that no window exists
-- where revocation is writable but not yet effective.
--
-- Cancellation, rejection, withdrawal and termination all land on status = 'revoked', which 002
-- already allows both parties to write and 016 deliberately kept open. What was missing is WHICH
-- party ended it: 'revoked' alone cannot distinguish a student declining an invitation from a
-- teacher withdrawing it, and the two mean different things to everybody involved. That is recorded
-- here -- and *derived* from the caller rather than accepted from the writer, because 014's lesson
-- was that a policy which constrains who may write while letting them assert what they like is the
-- shape of this schema's one real vulnerability.
--
set search_path = education, pg_temp;

-- ---------------------------------------------------------------------------
-- 1. A revoked consent ends the teacher's access, everywhere
-- ---------------------------------------------------------------------------
-- Deliberately fail-closed: an active enrollment whose consent has been withdrawn, or which somehow
-- has no consent at all, now reads as no relationship rather than as a live one.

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
        join education.edu_consent c on c.id = e.consent_id
        where e.student_member_id = p_student
          and e.status = 'active'
          and e.teacher_member_id = education.edu_my_member_id('teacher')
          and c.revoked_at is null
    )
$$;

-- ---------------------------------------------------------------------------
-- 2. A student may withdraw their own consent -- and may do nothing else to it
-- ---------------------------------------------------------------------------

drop policy if exists edu_consent_update_self on education.edu_consent;

create policy edu_consent_update_self on education.edu_consent
    for update to authenticated
    using (student_member_id in (select education.edu_my_member_ids()))
    with check (student_member_id in (select education.edu_my_member_ids()));

-- RLS cannot restrict columns, so the policy above would otherwise let a student rewrite the
-- evidence of their own consent, or move it to another member. A transition rule needs OLD and NEW.
create or replace function education.edu_consent_guard_revocation()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
begin
    if current_user <> 'authenticated' then
        return new;
    end if;
    if new.student_member_id is distinct from old.student_member_id
       or new.kind is distinct from old.kind
       or new.granted_by is distinct from old.granted_by
       or new.evidence is distinct from old.evidence
       or new.granted_at is distinct from old.granted_at
    then
        raise exception
            'only revoked_at may be changed on a consent record; the grant itself is a historical '
            'fact and is not editable';
    end if;
    -- Withdrawal is one-way. Re-consenting is a new consent record, so that the history shows both
    -- the withdrawal and the fresh grant rather than overwriting the first with the second.
    if old.revoked_at is not null and new.revoked_at is distinct from old.revoked_at then
        raise exception 'a withdrawn consent cannot be reinstated; record a new consent instead';
    end if;
    return new;
end
$$;

drop trigger if exists edu_consent_guard_revocation_trg on education.edu_consent;
create trigger edu_consent_guard_revocation_trg
    before update on education.edu_consent
    for each row execute function education.edu_consent_guard_revocation();

-- ---------------------------------------------------------------------------
-- 3. Who ended the relationship, derived and not asserted
-- ---------------------------------------------------------------------------

alter table education.edu_enrollment
    add column if not exists ended_by text not null default '';
alter table education.edu_enrollment
    add column if not exists end_reason text not null default '';

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'edu_enrollment_ended_by_known'
          and conrelid = 'education.edu_enrollment'::regclass
    ) then
        alter table education.edu_enrollment
            add constraint edu_enrollment_ended_by_known
            check (ended_by in ('', 'student', 'teacher', 'school_admin', 'service'));
    end if;
end
$$;

create or replace function education.edu_enrollment_stamp_end()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
declare
    actor text := '';
begin
    if new.status = 'revoked' and old.status <> 'revoked' then
        if current_user <> 'authenticated' then
            actor := 'service';
        elsif exists (select 1 from education.edu_my_member_ids() m
                      where m = new.student_member_id) then
            actor := 'student';
        elsif exists (select 1 from education.edu_my_member_ids() m
                      where m = new.teacher_member_id) then
            actor := 'teacher';
        else
            actor := 'service';
        end if;
        new.ended_by := actor;
        if new.revoked_at is null then
            new.revoked_at := now();
        end if;
    elsif new.status <> 'revoked' then
        -- Leaving a relationship must clear the record of it having ended, or a later reading of
        -- the row would describe a live relationship as terminated.
        new.ended_by := '';
        new.end_reason := '';
        new.revoked_at := null;
    else
        -- Already revoked: the party that ended it is a historical fact.
        new.ended_by := old.ended_by;
    end if;
    return new;
end
$$;

drop trigger if exists edu_enrollment_stamp_end_trg on education.edu_enrollment;
create trigger edu_enrollment_stamp_end_trg
    before update on education.edu_enrollment
    for each row execute function education.edu_enrollment_stamp_end();

-- ---------------------------------------------------------------------------
-- 4. An active enrollment may never hang from a withdrawn consent
-- ---------------------------------------------------------------------------
-- edu_enrollment_active_needs_consent (001) requires consent_id to be present. It cannot require
-- the consent to be live, because a CHECK constraint cannot read another table. The access check in
-- section 1 already makes a stale row grant nothing; this refuses to let the stale row exist.

create or replace function education.edu_enrollment_requires_live_consent()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
begin
    if new.status = 'active' and not exists (
        select 1 from education.edu_consent c
        where c.id = new.consent_id and c.revoked_at is null
    ) then
        raise exception
            'an enrollment cannot be active without a consent that has not been withdrawn';
    end if;
    return new;
end
$$;

drop trigger if exists edu_enrollment_live_consent_trg on education.edu_enrollment;
create trigger edu_enrollment_live_consent_trg
    before insert or update on education.edu_enrollment
    for each row execute function education.edu_enrollment_requires_live_consent();

-- ---------------------------------------------------------------------------
-- 5. A teacher may cancel an invitation they have sent
-- ---------------------------------------------------------------------------
-- Cancelling is not consuming. Marking a cancelled invitation as consumed would record that
-- somebody redeemed it, which is false and would make the audit trail lie.

alter table education.edu_invite
    add column if not exists revoked_at timestamptz;

-- NO new policy here, and that is the correction. The first version of this migration added
-- edu_invite_update_teacher with `consumed_at is null` in its WITH CHECK, intending to stop a
-- teacher marking their own invitation as redeemed. It did nothing: 002 already has
-- edu_invite_update_author, FOR UPDATE, which permits the owning teacher any update at all, and
-- **RLS policies are OR'd** -- a second permissive policy widens, it cannot restrict. Verification
-- caught it: the teacher set consumed_at and the row changed.
--
-- This is migration 014's lesson arriving somewhere new. There the gap was a policy that bound who
-- may write without binding what they may assert; here it is a policy that cannot bind anything
-- because an existing one already permits it. In a schema with permissive policies, a restriction
-- belongs in a trigger -- or the existing policy has to be replaced, which would mean re-asserting
-- 002's rule and is not worth the duplication for a column-level rule.
--
-- The trigger below is therefore the control, and it is written to cover every column a teacher
-- must not touch, not only the one that prompted it.
drop policy if exists edu_invite_update_teacher on education.edu_invite;

create or replace function education.edu_invite_guard_cancel()
returns trigger
language plpgsql
set search_path = education, pg_temp
as $$
begin
    if current_user <> 'authenticated' then
        return new;
    end if;
    if new.token_hash is distinct from old.token_hash
       or new.teacher_member_id is distinct from old.teacher_member_id
       or new.expires_at is distinct from old.expires_at
       or new.email_hash is distinct from old.email_hash
       or new.org_id is distinct from old.org_id
       -- Added after verification found a teacher could mark their own invitation redeemed.
       -- Consumption is recorded by the privileged invitation service when a student actually
       -- accepts; a teacher writing it would make the audit trail state that somebody redeemed a
       -- link nobody used.
       or new.consumed_at is distinct from old.consumed_at
       or new.consumed_by_member_id is distinct from old.consumed_by_member_id
    then
        raise exception 'only revoked_at may be changed on an invitation';
    end if;
    if old.revoked_at is not null and new.revoked_at is distinct from old.revoked_at then
        raise exception 'a cancelled invitation cannot be reinstated; send a new one';
    end if;
    return new;
end
$$;

drop trigger if exists edu_invite_guard_cancel_trg on education.edu_invite;
create trigger edu_invite_guard_cancel_trg
    before update on education.edu_invite
    for each row execute function education.edu_invite_guard_cancel();

-- ---------------------------------------------------------------------------
-- Prove every part of this migration took
-- ---------------------------------------------------------------------------
do $$
declare
    body text;
    found int;
    col text;
begin
    select pg_get_functiondef(p.oid) into body
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'education' and p.proname = 'edu_is_active_teacher_of';
    if body is null or body not like '%revoked_at is null%' then
        raise exception
            'migration 017 did not take: edu_is_active_teacher_of still grants access without '
            'checking whether the consent was withdrawn. It reads: %', body;
    end if;

    select count(*) into found from pg_policy p join pg_class t on t.oid = p.polrelid
    join pg_namespace n on n.oid = t.relnamespace
    where n.nspname = 'education' and t.relname = 'edu_consent'
      and p.polname = 'edu_consent_update_self';
    if found <> 1 then
        raise exception 'migration 017 did not take: a student still cannot withdraw consent.';
    end if;

    -- The invite control is the trigger, not a policy: see the note above. Assert that it covers
    -- every column a teacher must not write, because the column that prompted this was missing.
    select pg_get_functiondef(p.oid) into body
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'education' and p.proname = 'edu_invite_guard_cancel';
    if body is null then
        raise exception 'migration 017 did not take: the invitation guard is missing.';
    end if;
    for col in select unnest(array['token_hash', 'teacher_member_id', 'expires_at', 'email_hash',
                                   'org_id', 'consumed_at', 'consumed_by_member_id'])
    loop
        if body not like '%' || col || ' is distinct from old.' || col || '%' then
            raise exception
                'migration 017 is incomplete: the invitation guard does not protect %. A teacher '
                'could write it, because 002''s edu_invite_update_author already permits the '
                'owning teacher any update and policies are OR''d.', col;
        end if;
    end loop;

    for body in
        select unnest(array['edu_consent_guard_revocation_trg', 'edu_enrollment_stamp_end_trg',
                            'edu_enrollment_live_consent_trg', 'edu_invite_guard_cancel_trg'])
    loop
        select count(*) into found
        from pg_trigger t where t.tgname = body and not t.tgisinternal;
        if found < 1 then
            raise exception 'migration 017 did not take: trigger % is not attached.', body;
        end if;
    end loop;

    if not exists (
        select 1 from information_schema.columns
        where table_schema = 'education' and table_name = 'edu_enrollment'
          and column_name = 'ended_by'
    ) then
        raise exception 'migration 017 did not take: edu_enrollment.ended_by is missing.';
    end if;
    if not exists (
        select 1 from information_schema.columns
        where table_schema = 'education' and table_name = 'edu_invite'
          and column_name = 'revoked_at'
    ) then
        raise exception 'migration 017 did not take: edu_invite.revoked_at is missing.';
    end if;
end
$$;
