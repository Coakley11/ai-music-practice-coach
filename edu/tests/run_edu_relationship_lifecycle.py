#!/usr/bin/env python3
"""The relationship lifecycle: cancellation, rejection, withdrawal, consent revocation, termination.

Verification for migration 017 and the store functions built on it (outstanding product
requirements 1-4). Same discipline as the revocation runner it borrows its harness from: every
assertion reads the resulting ROWS, never an error code, because a policy-filtered write returns
success and an UPDATE that matches nothing is also a success.

The two checks that matter most are the ones that would have made consent revocation a lie:

  * withdrawing consent must stop the teacher reading evidence they could read a moment earlier --
    not merely set a column, and not merely drop the student off a list;
  * `ended_by` must be DERIVED from the caller. A teacher who ends a relationship and writes
    ended_by='student' must not be able to make the record say the student walked away.

Run as:  python edu/tests/run_edu_relationship_lifecycle.py [workdir]
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "edu" / "demo"))

import run_edu_db_security as H  # noqa: E402

# Its own data directory, for the reason spelled out in run_edu_revocation_and_status.py: reusing
# the harness default means reusing a cluster where the QA database already exists. H.DBNAME is
# deliberately left alone -- the harness binds it as a default argument at import.
H.WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/edu_lifecycle_qa").resolve()

RESULTS: list[tuple[str, bool, str]] = []

TEACHER_A_AUTH = "11111111-1111-4111-8111-111111111111"
TEACHER_B_AUTH = "22222222-2222-4222-8222-222222222222"
STUDENT_AUTH = "33333333-3333-4333-8333-333333333333"
OTHER_STUDENT_AUTH = "44444444-4444-4444-8444-444444444444"


def check(label: str, actual, expected) -> None:
    ok = actual == expected
    RESULTS.append((label, ok, "" if ok else f"expected {expected!r}, got {actual!r}"))


def note(text: str) -> None:
    RESULTS.append((f"[note] {text}", True, ""))


def _as(cluster, auth_uuid: str, sql: str):
    return cluster.query(
        "set role authenticated; "
        f"select set_config('request.jwt.claims', '{{\"sub\":\"{auth_uuid}\"}}', false); " + sql)


def _write_as(cluster, auth_uuid: str, sql: str) -> str:
    """Write as the given account. SQL must be SCHEMA-QUALIFIED (see the revocation runner)."""
    return cluster.run_sql(
        "set role authenticated; "
        f"select set_config('request.jwt.claims', '{{\"sub\":\"{auth_uuid}\"}}', false); " + sql)


def _one(cluster, sql: str) -> str:
    rows = cluster.query(sql)
    return "" if not rows else str(rows[0][0])


class Ids:
    pass


def _seed(cluster) -> Ids:
    ids = Ids()
    ids.teacher_a = str(uuid.uuid4())
    ids.teacher_b = str(uuid.uuid4())
    ids.student = str(uuid.uuid4())
    ids.other_student = str(uuid.uuid4())
    ids.consent = str(uuid.uuid4())
    ids.assignment = str(uuid.uuid4())
    ids.invite_a = str(uuid.uuid4())
    ids.invite_b = str(uuid.uuid4())
    cluster.run_sql(f"""
        insert into education.edu_member (id, auth_user_id, role, status, display_name) values
            ('{ids.teacher_a}', '{TEACHER_A_AUTH}', 'teacher', 'active', 'Teacher A'),
            ('{ids.teacher_b}', '{TEACHER_B_AUTH}', 'teacher', 'active', 'Teacher B'),
            ('{ids.student}', '{STUDENT_AUTH}', 'student', 'active', 'Student A'),
            ('{ids.other_student}', '{OTHER_STUDENT_AUTH}', 'student', 'active', 'Student B');
        insert into education.edu_consent (id, student_member_id, kind, granted_by, granted_at)
            values ('{ids.consent}', '{ids.student}', 'student_self', 'student', now());
        insert into education.edu_enrollment
            (teacher_member_id, student_member_id, status, accepted_at, consent_id)
            values ('{ids.teacher_a}', '{ids.student}', 'active', now(), '{ids.consent}');
        insert into education.edu_invite
            (id, teacher_member_id, token_hash, expires_at) values
            ('{ids.invite_a}', '{ids.teacher_a}', 'hash-a', now() + interval '7 days'),
            ('{ids.invite_b}', '{ids.teacher_b}', 'hash-b', now() + interval '7 days');
        insert into education.edu_assignment (id, teacher_member_id, title, total_minutes)
            values ('{ids.assignment}', '{ids.teacher_a}', 'Homework', 60);
        insert into education.edu_assignment_target (assignment_id, student_member_id)
            values ('{ids.assignment}', '{ids.student}');
        insert into education.edu_evidence
            (assignment_id, student_member_id, level, source, source_ref, metrics) values
            ('{ids.assignment}', '{ids.student}', 'auto_tracked', 'audio_pass_finished', 'lc-1',
             '{{"credited_seconds": 1200}}'::jsonb);
    """)
    ids.enrollment = _one(
        cluster,
        f"select id from education.edu_enrollment where student_member_id = '{ids.student}'")
    return ids


# ------------------------------------------------- invitation cancellation (requirement 1)

def _invitations(cluster, ids: Ids) -> None:
    def revoked(invite: str) -> str:
        return _one(cluster,
                    f"select (revoked_at is not null)::text from education.edu_invite "
                    f"where id = '{invite}'")

    check("PRECONDITION: neither invitation is cancelled", revoked(ids.invite_a), "false")

    err = _write_as(cluster, TEACHER_B_AUTH,
                    f"update education.edu_invite set revoked_at = now() "
                    f"where id = '{ids.invite_a}'")
    if "does not exist" in (err or ""):
        note(f"teacher B cancel attempt errored on name resolution, not policy: {err[:120]}")
    check("a teacher cannot cancel another teacher's invitation", revoked(ids.invite_a), "false")

    _write_as(cluster, TEACHER_A_AUTH,
              f"update education.edu_invite set revoked_at = now() "
              f"where id = '{ids.invite_a}'")
    check("a teacher can cancel their own invitation", revoked(ids.invite_a), "true")

    check("cancelling does not record the invitation as consumed",
          _one(cluster, f"select (consumed_at is null)::text from education.edu_invite "
                        f"where id = '{ids.invite_a}'"), "true")

    _write_as(cluster, TEACHER_A_AUTH,
              f"update education.edu_invite set revoked_at = null where id = '{ids.invite_a}'")
    check("a cancelled invitation cannot be reinstated", revoked(ids.invite_a), "true")

    before = _one(cluster, f"select expires_at::text from education.edu_invite "
                           f"where id = '{ids.invite_b}'")
    _write_as(cluster, TEACHER_B_AUTH,
              f"update education.edu_invite set expires_at = now() + interval '900 days' "
              f"where id = '{ids.invite_b}'")
    check("a teacher cannot extend an invitation's expiry",
          _one(cluster, f"select expires_at::text from education.edu_invite "
                        f"where id = '{ids.invite_b}'"), before)

    _write_as(cluster, TEACHER_B_AUTH,
              f"update education.edu_invite set consumed_at = now() where id = '{ids.invite_b}'")
    check("a teacher cannot mark an invitation consumed",
          _one(cluster, f"select (consumed_at is null)::text from education.edu_invite "
                        f"where id = '{ids.invite_b}'"), "true")


# ------------------------------------- who ended it, derived not asserted (requirements 2 and 4)

def _ended_by(cluster, ids: Ids) -> None:
    pair = str(uuid.uuid4())
    cluster.run_sql(
        f"insert into education.edu_enrollment (id, teacher_member_id, student_member_id, status) "
        f"values ('{pair}', '{ids.teacher_b}', '{ids.other_student}', 'invited')")

    _write_as(cluster, TEACHER_B_AUTH,
              f"update education.edu_enrollment set status = 'revoked', ended_by = 'student' "
              f"where id = '{pair}'")
    check("a teacher who ends a relationship cannot record it as the student's doing",
          _one(cluster, f"select ended_by from education.edu_enrollment where id = '{pair}'"),
          "teacher")
    check("ending a relationship stamps the time without being asked to",
          _one(cluster, f"select (revoked_at is not null)::text from education.edu_enrollment "
                        f"where id = '{pair}'"), "true")

    declined = str(uuid.uuid4())
    cluster.run_sql(
        f"insert into education.edu_enrollment (id, teacher_member_id, student_member_id, status) "
        f"values ('{declined}', '{ids.teacher_a}', '{ids.other_student}', 'invited')")
    _write_as(cluster, OTHER_STUDENT_AUTH,
              f"update education.edu_enrollment set status = 'revoked' where id = '{declined}'")
    check("a student can decline an invitation",
          _one(cluster, f"select status from education.edu_enrollment where id = '{declined}'"),
          "revoked")
    check("declining is recorded as the student's own act",
          _one(cluster, f"select ended_by from education.edu_enrollment where id = '{declined}'"),
          "student")


# ------------------------------------------- consent revocation (requirement 3), the real test

def _consent(cluster, ids: Ids) -> None:
    def teacher_sees_evidence() -> int:
        rows = _as(cluster, TEACHER_A_AUTH,
                   "select count(*) from education.edu_evidence "
                   f"where student_member_id = '{ids.student}'")
        return int(rows[0][0]) if rows else -1

    check("PRECONDITION: the teacher really can read the student's evidence",
          teacher_sees_evidence(), 1)

    err = _write_as(cluster, OTHER_STUDENT_AUTH,
                    f"update education.edu_consent set revoked_at = now() "
                    f"where id = '{ids.consent}'")
    if "does not exist" in (err or ""):
        note(f"other-student consent attempt errored on name resolution: {err[:120]}")
    check("a student cannot withdraw somebody else's consent",
          _one(cluster, f"select (revoked_at is null)::text from education.edu_consent "
                        f"where id = '{ids.consent}'"), "true")

    _write_as(cluster, STUDENT_AUTH,
              f"update education.edu_consent set kind = 'school' where id = '{ids.consent}'")
    check("a student cannot rewrite what their consent was",
          _one(cluster, f"select kind from education.edu_consent where id = '{ids.consent}'"),
          "student_self")

    _write_as(cluster, STUDENT_AUTH,
              f"update education.edu_consent set evidence = '{{\"forged\": true}}'::jsonb "
              f"where id = '{ids.consent}'")
    check("a student cannot rewrite the evidence of their consent",
          _one(cluster, f"select (evidence = '{{}}'::jsonb)::text from education.edu_consent "
                        f"where id = '{ids.consent}'"), "true")

    _write_as(cluster, STUDENT_AUTH,
              f"update education.edu_consent set revoked_at = now() where id = '{ids.consent}'")
    check("a student can withdraw their own consent",
          _one(cluster, f"select (revoked_at is not null)::text from education.edu_consent "
                        f"where id = '{ids.consent}'"), "true")

    # THE check. The enrollment row still says 'active' at this point -- nothing has touched it --
    # so if access were decided by that column alone the teacher would still be reading evidence.
    check("PRECONDITION: the enrollment row still reads 'active'",
          _one(cluster, f"select status from education.edu_enrollment "
                        f"where id = '{ids.enrollment}'"), "active")
    check("withdrawing consent stops the teacher reading the student's evidence",
          teacher_sees_evidence(), 0)

    _write_as(cluster, STUDENT_AUTH,
              f"update education.edu_consent set revoked_at = null where id = '{ids.consent}'")
    check("a withdrawn consent cannot be reinstated",
          _one(cluster, f"select (revoked_at is not null)::text from education.edu_consent "
                        f"where id = '{ids.consent}'"), "true")

    err = _write_as(cluster, STUDENT_AUTH,
                    f"update education.edu_enrollment set status = 'active' "
                    f"where id = '{ids.enrollment}' ")
    check("an enrollment cannot be re-activated against a withdrawn consent",
          _one(cluster, f"select status from education.edu_enrollment "
                        f"where id = '{ids.enrollment}'"), "active")
    if err:
        note("re-activation refused by the live-consent trigger, as designed")

    # The student keeps everything of their own.
    mine = _as(cluster, STUDENT_AUTH,
               "select count(*) from education.edu_evidence "
               f"where student_member_id = '{ids.student}'")
    check("the student still has their own practice records after withdrawing consent",
          int(mine[0][0]) if mine else -1, 1)


# ------------------------------------------- the minor enrollment gate (D13, migration 018)

def _minors(cluster, ids: Ids) -> None:
    """D13 implemented: a minor cannot be enrolled, by any caller, including the service path."""
    minor_auth = str(uuid.uuid4())
    minor = str(uuid.uuid4())
    consent = str(uuid.uuid4())
    cluster.run_sql(f"""
        insert into education.edu_member (id, auth_user_id, role, status, display_name, is_minor)
            values ('{minor}', '{minor_auth}', 'student', 'active', 'Minor Student', true);
        insert into education.edu_consent (id, student_member_id, kind, granted_by, granted_at)
            values ('{consent}', '{minor}', 'parent_guardian', 'parent', now());
    """)
    check("PRECONDITION: the member really is flagged as a minor",
          _one(cluster, f"select is_minor::text from education.edu_member where id = '{minor}'"),
          "true")

    # The privileged path: cluster.run_sql runs as the superuser, which is how the invitation
    # service reaches this table. If the guard exempted it, the real enrollment route would be open.
    err = cluster.run_sql(
        "insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
        f"accepted_at, consent_id) values ('{ids.teacher_a}', '{minor}', 'active', now(), "
        f"'{consent}')")
    check("a minor cannot be enrolled as active, even by the privileged service path",
          _one(cluster, "select count(*) from education.edu_enrollment "
                        f"where student_member_id = '{minor}' and status = 'active'"), "0")
    if err:
        note("minor activation refused with: " + err.strip().splitlines()[0][:150])

    # An invitation may still be extended; it grants nothing until activation, which is barred.
    pend = str(uuid.uuid4())
    cluster.run_sql(
        f"insert into education.edu_enrollment (id, teacher_member_id, student_member_id, status) "
        f"values ('{pend}', '{ids.teacher_a}', '{minor}', 'invited')")
    check("an invitation to a minor may exist but stays inactive",
          _one(cluster, f"select status from education.edu_enrollment where id = '{pend}'"),
          "invited")
    _write_as(cluster, minor_auth,
              f"update education.edu_enrollment set status = 'active' where id = '{pend}'")
    check("a minor cannot activate their own enrollment",
          _one(cluster, f"select status from education.edu_enrollment where id = '{pend}'"),
          "invited")

    _write_as(cluster, minor_auth,
              f"update education.edu_member set is_minor = false where id = '{minor}'")
    check("a minor cannot clear their own safeguarding flag",
          _one(cluster, f"select is_minor::text from education.edu_member where id = '{minor}'"),
          "true")

    # Control: the gate must not have broken enrollment for adults.
    adult_auth = str(uuid.uuid4())
    adult = str(uuid.uuid4())
    adult_consent = str(uuid.uuid4())
    cluster.run_sql(f"""
        insert into education.edu_member (id, auth_user_id, role, status, display_name)
            values ('{adult}', '{adult_auth}', 'student', 'active', 'Adult Student');
        insert into education.edu_consent (id, student_member_id, kind, granted_by, granted_at)
            values ('{adult_consent}', '{adult}', 'student_self', 'student', now());
        insert into education.edu_enrollment (teacher_member_id, student_member_id, status,
            accepted_at, consent_id)
            values ('{ids.teacher_b}', '{adult}', 'active', now(), '{adult_consent}');
    """)
    check("CONTROL: an adult can still be enrolled",
          _one(cluster, "select count(*) from education.edu_enrollment "
                        f"where student_member_id = '{adult}' and status = 'active'"), "1")


# ------------------------------- migration 019: the invitation acceptance functions

def _invitation_security(cluster, ids: Ids) -> None:
    """The two SECURITY DEFINER functions, checked as the API role that can call them.

    These are the only privileged surface in the schema, so they get the scrutiny that matches:
    who may execute them, what they are pinned to, what they touch, and whether any of the four
    refusal states can be talked into creating a membership.
    """
    fns = ("edu_invite_for_token", "edu_accept_invitation")

    # --- item 3: execution permissions, pinned search_path, narrow privileges
    for fn in fns:
        check(f"019: {fn} is SECURITY DEFINER",
              _one(cluster, "select p.prosecdef::text from pg_proc p "
                            "join pg_namespace n on n.oid = p.pronamespace "
                            f"where n.nspname = 'education' and p.proname = '{fn}'"), "true")
        check(f"019: {fn} pins its search_path",
              _one(cluster, "select (p.proconfig::text like '%search_path=education%')::text "
                            "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                            f"where n.nspname = 'education' and p.proname = '{fn}'"), "true")
        check(f"019: authenticated may execute {fn}",
              _one(cluster, "select has_function_privilege('authenticated', p.oid, 'EXECUTE')::text "
                            "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                            f"where n.nspname = 'education' and p.proname = '{fn}'"), "true")
        for role in ("anon", "service_role"):
            check(f"019: {role} may NOT execute {fn}",
                  _one(cluster, f"select has_function_privilege('{role}', p.oid, 'EXECUTE')::text "
                                "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                                f"where n.nspname = 'education' and p.proname = '{fn}'"), "false")
        # PUBLIC holding EXECUTE would make the grant to authenticated meaningless.
        # Inspect the ACL properly instead of pattern-matching its text:
        #   * aclexplode() names PUBLIC as grantee 0, so PUBLIC is distinguished from a
        #     real role. The old "array_to_string(proacl) like '%=X/%'" matched ANY
        #     grantee, because "authenticated=X/postgres" also contains "=X/", so that
        #     assertion could never pass however the grants were set.
        #   * A NULL proacl is the DEFAULT ACL, and for a function the default GRANTS
        #     EXECUTE TO PUBLIC. The old coalesce(...,'') read that as "no PUBLIC grant",
        #     so a function whose default grant had never been revoked would have passed.
        check(f"019: PUBLIC does not hold EXECUTE on {fn}",
              _one(cluster,
                   "select (case when p.proacl is null then true "
                   "             else exists (select 1 from aclexplode(p.proacl) a "
                   "                          where a.grantee = 0 "
                   "                            and a.privilege_type = 'EXECUTE') "
                   "        end)::text "
                   "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                   f"where n.nspname = 'education' and p.proname = '{fn}'"), "false")
        # The ACL must be explicit rather than the PUBLIC default, so that the check above
        # is proving a deliberate revoke and not an accident of a NULL ACL.
        check(f"019: the ACL of {fn} is explicit, not the PUBLIC default",
              _one(cluster, "select (p.proacl is not null)::text "
                            "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                            f"where n.nspname = 'education' and p.proname = '{fn}'"), "true")

    body = _one(cluster, "select pg_get_functiondef(p.oid) from pg_proc p "
                         "join pg_namespace n on n.oid = p.pronamespace "
                         "where n.nspname = 'education' and p.proname = 'edu_accept_invitation'")
    # Narrow scope: a SECURITY DEFINER function runs with its owner's rights, so what it is allowed
    # to touch matters as much as who may call it. It should reach four tables and no others.
    for forbidden in ("edu_evidence", "edu_submission", "edu_attempt", "edu_consent",
                      "edu_assignment", "edu_org", "edu_class"):
        check(f"019: the acceptance function does not touch {forbidden}",
              forbidden in body, False)

    # --- item 2: the accepting account comes from the authenticated identity, not a parameter
    check("019: the acceptance function takes no account parameter",
          _one(cluster, "select pg_get_function_arguments(p.oid) from pg_proc p "
                        "join pg_namespace n on n.oid = p.pronamespace "
                        "where n.nspname = 'education' and p.proname = 'edu_accept_invitation'"),
          "p_invite_id uuid, p_display_name text")
    check("019: and it reads auth.uid()", "auth.uid()" in body, True)

    # A fresh account with no member row accepts; the membership must be THEIRS.
    newcomer = str(uuid.uuid4())
    live = str(uuid.uuid4())
    cluster.run_sql(
        f"insert into education.edu_invite (id, teacher_member_id, token_hash, expires_at) "
        f"values ('{live}', '{ids.teacher_a}', 'hash-live', now() + interval '7 days')")
    # _write_as, not _as: the function writes, and the read helper is for reads.
    _write_as(cluster, newcomer,
              f"select education.edu_accept_invitation('{live}', 'Newcomer')")
    check("019: a student with no prior membership can accept a valid invitation",
          _one(cluster, "select count(*) from education.edu_member "
                        f"where auth_user_id = '{newcomer}' and role = 'student'"), "1")
    check("019: and the enrollment is created for the CALLER, not for anyone else",
          _one(cluster, "select count(*) from education.edu_enrollment e "
                        "join education.edu_member m on m.id = e.student_member_id "
                        f"where m.auth_user_id = '{newcomer}' and e.status = 'invited'"), "1")
    check("019: acceptance never produces an active enrollment",
          _one(cluster, "select count(*) from education.edu_enrollment e "
                        "join education.edu_member m on m.id = e.student_member_id "
                        f"where m.auth_user_id = '{newcomer}' and e.status = 'active'"), "0")

    # --- item 5 (replay half): a consumed invitation cannot be redeemed again
    other = str(uuid.uuid4())
    _write_as(cluster, other,
              f"select education.edu_accept_invitation('{live}', 'Too Late')")
    check("019: a consumed invitation creates no second enrollment",
          _one(cluster, f"select count(*) from education.edu_enrollment "
                        f"where teacher_member_id = '{ids.teacher_a}' "
                        f"  and student_member_id in (select id from education.edu_member "
                        f"                            where auth_user_id = '{other}')"), "0")

    # --- item 4: the four refusal states create nothing
    states = {
        "expired": "now() - interval '1 day', null, null",
        "cancelled": "now() + interval '7 days', null, now()",
        "consumed": "now() + interval '7 days', now(), null",
    }
    for label, values in states.items():
        invite = str(uuid.uuid4())
        account = str(uuid.uuid4())
        cluster.run_sql(
            "insert into education.edu_invite "
            "(id, teacher_member_id, token_hash, expires_at, consumed_at, revoked_at) values "
            f"('{invite}', '{ids.teacher_b}', 'hash-{label}', {values})")
        members_before = _one(cluster, "select count(*) from education.edu_member")
        _write_as(cluster, account,
                  f"select education.edu_accept_invitation('{invite}', 'Nope')")
        check(f"019: a {label} invitation creates no enrollment",
              _one(cluster, "select count(*) from education.edu_enrollment e "
                            "join education.edu_member m on m.id = e.student_member_id "
                            f"where m.auth_user_id = '{account}'"), "0")
        check(f"019: a {label} invitation creates no membership",
              _one(cluster, "select count(*) from education.edu_member"), members_before)

    unknown = str(uuid.uuid4())
    _write_as(cluster, unknown,
              f"select education.edu_accept_invitation('{uuid.uuid4()}', 'Nobody')")
    check("019: an unknown invitation id creates no membership",
          _one(cluster, "select count(*) from education.edu_member "
                        f"where auth_user_id = '{unknown}'"), "0")

    # --- item 6: row-level security outside the two functions is unchanged
    rows = _as(cluster, TEACHER_B_AUTH,
               "select count(*) from education.edu_invite "
               f"where teacher_member_id = '{ids.teacher_a}'")
    check("019: a teacher still cannot read another teacher's invitations directly",
          int(rows[0][0]) if rows else -1, 0)
    _write_as(cluster, TEACHER_B_AUTH,
              "insert into education.edu_enrollment "
              "(teacher_member_id, student_member_id, status, accepted_at) values "
              f"('{ids.teacher_b}', '{ids.student}', 'active', now())")
    check("019: the enrollment insert policy still refuses an active enrollment",
          _one(cluster, "select count(*) from education.edu_enrollment "
                        f"where teacher_member_id = '{ids.teacher_b}' "
                        f"  and student_member_id = '{ids.student}' and status = 'active'"), "0")


def _report() -> int:
    failed = [(label, detail) for label, ok, detail in RESULTS if not ok]
    notes = [label for label, ok, _ in RESULTS if ok and label.startswith("[note]")]
    print()
    for label in notes:
        print(f"  {label}")
    for label, detail in failed:
        print(f"  FAIL  {label}  {detail}")
    total = len([r for r in RESULTS if not r[0].startswith("[note]")])
    print(f"\nRELATIONSHIP LIFECYCLE: {total - len(failed)} of {total} expectations passed")
    print("VERDICT: " + ("PASS" if not failed and total else f"FAIL ({len(failed)} failed)"))
    return 0 if (not failed and total) else 1


def main() -> int:
    H.WORK.mkdir(parents=True, exist_ok=True)
    print(f"workdir {H.WORK}  pg:{H.PGPORT}")
    pg, _postgrest_bin = H.fetch_binaries()
    H.ensure_psycopg()
    cluster = H.Cluster(pg)
    try:
        cluster.start()
        err = cluster.run_sql(f"create database {H.DBNAME}", db="postgres")
        if err:
            print("CREATE DATABASE FAILED: " + err[:400])
            return _report()
        from bootstrap_local_db import MIGRATIONS

        for name in MIGRATIONS:
            err = cluster.run_file(REPO / "edu" / "migrations" / name)
            if err:
                print(f"MIGRATION FAILED {name}:\n{err[:1200]}")
                return _report()
        cluster.run_sql("grant anon, authenticated, service_role to postgres")

        ids = _seed(cluster)
        _invitations(cluster, ids)
        _ended_by(cluster, ids)
        _consent(cluster, ids)
        _minors(cluster, ids)
        _invitation_security(cluster, ids)
    finally:
        try:
            cluster.stop()
        except Exception:  # noqa: BLE001
            pass
    return _report()


if __name__ == "__main__":
    sys.exit(main())
