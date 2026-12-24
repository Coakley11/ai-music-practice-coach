-- 003: what D13 and the activity registry need. Additive only.
--
-- Three things:
--   1. verification_status on a member, so a self-registered teacher is never presented as a
--      credentialed one (D13).
--   2. settings_activity and student_notes on an attempt, for "Assignment Settings & Activity" -
--      informational, never graded.
--   3. A self-registration INSERT policy whose WITH CHECK makes the D13 restrictions structural:
--      you may create your own member row, but not one that joins an organization, claims verified
--      status, or makes you an administrator.
--
-- Nothing here relaxes an existing policy. The guard trigger is deliberately SECURITY INVOKER so
-- that current_user is the caller rather than the function owner; a definer function would report
-- its owner and the guard would never fire.

alter table education.edu_member
    add column if not exists verification_status text not null default 'self_registered';

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'edu_member_verification_status_known'
    ) then
        alter table education.edu_member
            add constraint edu_member_verification_status_known
            check (verification_status in ('self_registered', 'verified_educator'));
    end if;
end
$$;

alter table education.edu_attempt
    add column if not exists settings_activity jsonb not null default '{}'::jsonb;

alter table education.edu_attempt
    add column if not exists student_notes text;

-- Self-registration. The WITH CHECK is the enforcement, not the application.
drop policy if exists edu_member_insert_self_registration on education.edu_member;
create policy edu_member_insert_self_registration on education.edu_member
    for insert to authenticated
    with check (
        auth_user_id = auth.uid()
        and org_id is null
        and verification_status = 'self_registered'
        and role in ('teacher', 'student')
        and status = 'active'
    );

-- A member may not promote themselves after the fact. RLS cannot restrict columns, so this is a
-- trigger; column-level grants would have meant replacing the table-level UPDATE grant that the
-- verified baseline asserts.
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
    end if;
    return new;
end
$$;

drop trigger if exists edu_member_guard_privileged_columns_trg on education.edu_member;
create trigger edu_member_guard_privileged_columns_trg
    before update on education.edu_member
    for each row execute function education.edu_member_guard_privileged_columns();
