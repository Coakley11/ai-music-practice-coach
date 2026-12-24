-- 015: a member may not change their own status.
--
-- Found by the policy audit the owner asked for after 014 (item 4: "review all education
-- authorization policies for similar vulnerabilities involving user-controlled status, role,
-- ownership, consent and scope fields"). It is the same mistake as 014, in a different table: a
-- policy that says who may write and nothing about what they may assert.
--
-- The audit established that authorization in this schema depends on exactly four columns --
-- status, role, scope and org_id -- because those are what the SECURITY DEFINER helpers read.
-- `status = 'active'` is the condition in almost every one of them: edu_my_member_ids,
-- edu_my_member_id, edu_is_my_member, edu_is_active_teacher_of, edu_is_my_teacher,
-- edu_is_my_teacher_member, edu_owns_program and edu_has_full_history_scope.
--
-- edu_member_update_self (002) permits any column where auth_user_id = auth.uid():
--
--   using (auth_user_id = auth.uid()) with check (auth_user_id = auth.uid())
--
-- and the 003 trigger guards verification_status, org_id and role -- but NOT status. RLS cannot
-- restrict columns, which is why the other three are in a trigger; status was simply missed.
--
-- edu_member.status allows ('pending', 'active', 'suspended'). So:
--
--   * a SUSPENDED member could set themselves back to 'active' and restore every permission that
--     suspension was meant to remove;
--   * a PENDING member could activate themselves before anyone approved them.
--
-- No application path writes this column as `authenticated` today -- the only writer is
-- consume_invitation_SERVICE_PATH, which runs privileged and is audited -- so nothing legitimate
-- breaks, and there is no exploit in the current product because nothing suspends anyone yet. It is
-- closed now rather than later precisely because of that: the hole costs one line today, and
-- whoever adds a suspension feature would otherwise be shipping a privilege-restoration bug without
-- touching any of this code.
--
set search_path = education, pg_temp;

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
        -- Added by 015. Every authorization helper in this schema tests status = 'active', so a
        -- member who can write their own status can grant themselves membership or undo their own
        -- suspension.
        if new.status is distinct from old.status then
            raise exception 'status is not self-editable: activation and suspension are not '
                            'self-service';
        end if;
    end if;
    return new;
end
$$;

-- The trigger itself is unchanged by this migration (003 created it, and CREATE OR REPLACE above
-- re-points it at the new body), but it is re-asserted so that applying 015 to a database where 003
-- was somehow skipped still ends with the guard attached rather than silently without it.
drop trigger if exists edu_member_guard_privileged_columns_trg on education.edu_member;
create trigger edu_member_guard_privileged_columns_trg
    before update on education.edu_member
    for each row execute function education.edu_member_guard_privileged_columns();

-- ---------------------------------------------------------------------------
-- Prove the guard covers all four authorization columns and is actually attached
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

    if body is null then
        raise exception 'migration 015 did not take: the guard function is missing.';
    end if;

    foreach col in array array['status', 'role', 'org_id', 'verification_status']
    loop
        if body not like '%new.' || col || ' is distinct from old.' || col || '%' then
            raise exception
                'migration 015 is incomplete: the guard does not compare %. Authorization in this '
                'schema reads status, role, scope and org_id, so each must be guarded.', col;
        end if;
    end loop;

    select count(*) into attached
    from pg_trigger t join pg_class c on c.oid = t.tgrelid
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'education' and c.relname = 'edu_member'
      and t.tgname = 'edu_member_guard_privileged_columns_trg'
      and not t.tgisinternal;

    if attached <> 1 then
        raise exception
            'migration 015 did not take: the guard is not attached to edu_member (found % triggers).',
            attached;
    end if;
end
$$;
