-- 019: make invitation acceptance work on the PostgreSQL backend, and stop it needing a
--      privileged connection at all.
--
-- THE DEFECT. edu_store.consume_invitation_SERVICE_PATH opened its connection with
-- as_account(privileged=True), which deliberately skips `set local role authenticated`. On the
-- PostgreSQL backend the login role is edu_app, created NOINHERIT and granted MEMBERSHIP of
-- authenticated -- so without the role switch it holds none of authenticated's privileges. Every
-- statement in the one function a student must use ran as a role with no rights on this schema.
--
-- It surfaced twice wearing different clothes, which is why it took three rounds to name:
--
--   * unqualified, `edu_invite` resolved through search_path, and search_path silently skips a
--     schema the role cannot USE -- so the error was `relation "edu_invite" does not exist`, which
--     reads like a missing table;
--   * schema-qualified, the same cause reported itself honestly as `permission denied for schema
--     education`.
--
-- run_p1_workflow.py passes at 70 of 70 because it exercises the token path over PostgREST with a
-- service_role JWT -- a different route. So the only route a real student takes was the only one
-- broken, and only a browser test could have found it.
--
-- WHY NOT JUST GRANT MORE. Granting edu_app the privileges directly would not help: policies are
-- `to authenticated`, so as edu_app the row-level-security would return nothing. Granting BYPASSRLS
-- is refused by the store itself -- _assert_connection_role_is_safe exists precisely to stop the
-- education login role being able to ignore the policies it runs under.
--
-- THE FIX. Two SECURITY DEFINER functions, which is what this schema already does wherever a caller
-- must read something it does not own (edu_my_member_id, edu_is_active_teacher_of). The caller stays
-- `authenticated`, row-level security keeps applying to everything else, and the privileged
-- connection disappears from the store entirely -- the audited surface becomes two narrow functions
-- with fixed search_path instead of a connection that skips the role switch.
--
-- The acceptance function takes NO account parameter. It reads auth.uid(). A function that accepted
-- "who is accepting" from its caller would let any authenticated user redeem an invitation into
-- somebody else's account -- the same unbound assertion migration 014 had to close, in a place where
-- it would be worse.
--
set search_path = education, pg_temp;

-- ---------------------------------------------------------------------------
-- 1. Read one invitation, by the hash of its token
-- ---------------------------------------------------------------------------
-- The token hash IS the capability: without it this returns nothing, and it cannot be used to
-- enumerate invitations. The raw token is never passed to the database.

create or replace function education.edu_invite_for_token(p_token_hash text)
returns table (
    id uuid,
    teacher_member_id uuid,
    token_hash text,
    expires_at timestamptz,
    consumed_at timestamptz,
    revoked_at timestamptz,
    org_id uuid
)
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select i.id, i.teacher_member_id, i.token_hash, i.expires_at, i.consumed_at, i.revoked_at,
           i.org_id
    from education.edu_invite i
    where i.token_hash = p_token_hash
$$;

revoke all on function education.edu_invite_for_token(text) from public;
grant execute on function education.edu_invite_for_token(text) to authenticated;

-- ---------------------------------------------------------------------------
-- 2. Accept it, as whoever is calling
-- ---------------------------------------------------------------------------
-- Re-checks every refusal condition itself. The application checks them too, and that is not
-- redundant: this function is directly executable by any authenticated session, so it must not rely
-- on its caller having asked politely.

create or replace function education.edu_accept_invitation(
    p_invite_id uuid,
    p_display_name text
)
returns jsonb
language plpgsql
security definer
set search_path = education, pg_temp
as $$
declare
    caller uuid := auth.uid();
    inv record;
    student uuid;
begin
    if caller is null then
        return jsonb_build_object('ok', false, 'reason', 'Sign in to accept this invitation.');
    end if;

    select * into inv from education.edu_invite where id = p_invite_id for update;
    if not found then
        return jsonb_build_object('ok', false, 'reason', 'That invitation link is not valid.');
    end if;
    if inv.consumed_at is not null then
        return jsonb_build_object('ok', false, 'reason', 'That invitation has already been used.');
    end if;
    if inv.revoked_at is not null then
        return jsonb_build_object(
            'ok', false,
            'reason', 'That invitation was cancelled by your teacher. Ask them for a new one.');
    end if;
    if inv.expires_at <= now() then
        return jsonb_build_object(
            'ok', false,
            'reason', 'That invitation has expired. Ask your teacher for a new one.');
    end if;

    insert into education.edu_member (auth_user_id, role, status, display_name)
        values (caller, 'student', 'active', coalesce(nullif(btrim(p_display_name), ''), 'Student'))
        on conflict (auth_user_id, role) do update set status = 'active'
        returning id into student;

    -- A teacher cannot be their own student, and the schema says so; report it rather than letting
    -- the CHECK constraint surface as an unhandled error.
    if student = inv.teacher_member_id then
        return jsonb_build_object(
            'ok', false, 'reason', 'You cannot accept your own invitation.');
    end if;

    -- status 'invited', never 'active': consent is a separate, explicit act by the student.
    insert into education.edu_enrollment
        (teacher_member_id, student_member_id, org_id, status, scope)
        values (inv.teacher_member_id, student, inv.org_id, 'invited',
                '{"assignments_only": true, "full_practice_history": false,
                  "recordings": "on_submission"}'::jsonb)
        on conflict do nothing;

    -- Conditional, so a replay consumes nothing rather than twice.
    update education.edu_invite
       set consumed_at = now(), consumed_by_member_id = student
     where id = inv.id and consumed_at is null;

    insert into education.edu_audit (actor_member_id, action, subject_ref)
        values (student, 'invite_consumed', inv.id::text);

    return jsonb_build_object('ok', true, 'student_member_id', student,
                              'teacher_member_id', inv.teacher_member_id);
end
$$;

revoke all on function education.edu_accept_invitation(uuid, text) from public;
grant execute on function education.edu_accept_invitation(uuid, text) to authenticated;

-- ---------------------------------------------------------------------------
-- Prove it took, and prove the account cannot be asserted by the caller
-- ---------------------------------------------------------------------------
do $$
declare
    body text;
    kind text;
begin
    for kind in select unnest(array['edu_invite_for_token', 'edu_accept_invitation'])
    loop
        select prosecdef::text into body
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'education' and p.proname = kind;
        if body is null then
            raise exception 'migration 019 did not take: % is missing.', kind;
        end if;
        if body <> 'true' then
            raise exception
                'migration 019 is wrong: % is not SECURITY DEFINER, so it cannot read the '
                'invitation the invitee is not yet allowed to see.', kind;
        end if;
        if not exists (
            select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where n.nspname = 'education' and p.proname = kind
              and p.proconfig::text like '%search_path=education%'
        ) then
            raise exception
                'migration 019 is unsafe: % is SECURITY DEFINER without a pinned search_path.',
                kind;
        end if;
    end loop;

    select pg_get_functiondef(p.oid) into body
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'education' and p.proname = 'edu_accept_invitation';
    if body not like '%auth.uid()%' then
        raise exception
            'migration 019 is wrong: edu_accept_invitation must take the accepting account from '
            'auth.uid(), never from a parameter -- otherwise any authenticated session could '
            'redeem an invitation into another person''s account.';
    end if;
    if body like '%p_auth_user_id%' then
        raise exception
            'migration 019 is wrong: edu_accept_invitation still accepts an account parameter.';
    end if;
end
$$;
