#!/usr/bin/env python3
"""Suspension, full-history scope, and what revoking an enrollment actually takes away.

Verification items 3, 4 and 5 of the 2026-12-22 request. Run against the real schema, the real
policies, as the real API roles -- over PostgREST as well as over SQL, because item 3 asks about
"any student-writable path" and a policy is only as good as its weakest entry point.

Each assertion reads resulting ROWS, never an error code. A PostgREST write that policy filters to
zero rows returns 2xx, and an UPDATE that matches nothing is a success; so "it returned an error" and
"nothing changed" are different claims, and only the second one is checked here.

Item 5 is the one worth stating plainly: revoking an enrollment must remove the teacher's access to
evidence they could previously read. That is the whole point of revocation, and nothing was asserting
it -- the suite checked that a revoked student disappears from a LIST, which a filtered query would
also do while the underlying row stayed readable.

Run as:  python edu/tests/run_edu_revocation_and_status.py [workdir]
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "edu" / "demo"))

import run_edu_db_security as H  # noqa: E402  (binaries, cluster, roles, jwt, rest)

# This runner builds its own cluster through the shared harness, so it must not reuse the harness's
# default WORKDIR: run_edu_db_security uses /tmp/edu_db_security, and reusing it means reusing that
# cluster's data directory, where edu_security_qa already exists. CREATE DATABASE then fails and not
# one check runs -- which is exactly what happened on the first attempt.
#
# Only the workdir is overridden, deliberately. H.DBNAME is left alone because the harness binds it
# as a DEFAULT ARGUMENT (`def run_sql(self, sql, *, db: str = DBNAME)`), evaluated at import, so
# reassigning H.DBNAME here would change the create-database call and nothing else -- every later
# query would quietly go to the old name. A separate data directory already gives this runner its own
# cluster, so the name does not need to differ.
H.WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/edu_revocation_qa").resolve()

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, actual, expected) -> None:
    ok = actual == expected
    RESULTS.append((label, ok, "" if ok else f"expected {expected!r}, got {actual!r}"))


TEACHER_AUTH = "11111111-1111-4111-8111-111111111111"
STUDENT_AUTH = "22222222-2222-4222-8222-222222222222"


def main() -> int:
    H.WORK.mkdir(parents=True, exist_ok=True)
    print(f"workdir {H.WORK}  pg:{H.PGPORT}  rest:{H.RESTPORT}")
    pg, postgrest_bin = H.fetch_binaries()
    H.ensure_psycopg()
    cluster = H.Cluster(pg)
    proc = None
    try:
        cluster.start()
        err = cluster.run_sql(f"create database {H.DBNAME}", db="postgres")
        if err:
            print("CREATE DATABASE FAILED: " + err[:400])
            return _report()
        from bootstrap_local_db import MIGRATIONS  # noqa: E402
        for name in MIGRATIONS:
            err = cluster.run_file(REPO / "edu" / "migrations" / name)
            if err:
                print(f"MIGRATION FAILED {name}:\n{err[:1200]}")
                return _report()
        cluster.run_sql("grant anon, authenticated, service_role to postgres")

        teacher, student = _seed(cluster)
        proc = H.start_postgrest(postgrest_bin)

        _item3_suspension(cluster, teacher)
        _item4_scope(cluster, teacher, student)
        _item5_revocation(cluster, teacher, student)
    finally:
        if proc is not None:
            try:
                proc.terminate()
            except Exception:                                  # noqa: BLE001
                pass
        try:
            cluster.stop()
        except Exception:                                      # noqa: BLE001
            pass
    return _report()


def _seed(cluster) -> tuple[str, str]:
    teacher = str(uuid.uuid4())
    student = str(uuid.uuid4())
    consent = str(uuid.uuid4())
    assignment = str(uuid.uuid4())
    cluster.run_sql(f"""
        insert into education.edu_member (id, auth_user_id, role, status, display_name) values
            ('{teacher}', '{TEACHER_AUTH}', 'teacher', 'active', 'Teacher One'),
            ('{student}', '{STUDENT_AUTH}', 'student', 'active', 'Student A');
        insert into education.edu_consent (id, student_member_id, kind, granted_by, granted_at)
            values ('{consent}', '{student}', 'student_self', 'student', now());
        insert into education.edu_enrollment
            (teacher_member_id, student_member_id, status, accepted_at, consent_id)
            values ('{teacher}', '{student}', 'active', now(), '{consent}');
        insert into education.edu_assignment (id, teacher_member_id, title, total_minutes)
            values ('{assignment}', '{teacher}', 'Homework', 60);
        insert into education.edu_assignment_target (assignment_id, student_member_id)
            values ('{assignment}', '{student}');
        insert into education.edu_evidence
            (assignment_id, student_member_id, level, source, source_ref, metrics) values
            ('{assignment}', '{student}', 'auto_tracked', 'audio_pass_finished', 'ev-1',
             '{{"credited_seconds": 1200}}'::jsonb),
            ('{assignment}', '{student}', 'self_reported', 'practice_log', 'ev-2',
             '{{"minutes": 25}}'::jsonb);
    """)
    return teacher, student


def _as(cluster, auth_uuid: str, sql: str):
    return cluster.query(
        "set role authenticated; "
        f"select set_config('request.jwt.claims', '{{\"sub\":\"{auth_uuid}\"}}', false); " + sql)


def _write_as(cluster, auth_uuid: str, sql: str) -> str:
    """Write as the given account. SQL must be SCHEMA-QUALIFIED.

    The `authenticated` role's search_path does not include `education`, so an unqualified table name
    fails with "relation does not exist" -- which looks exactly like a policy refusal if the error
    text is not read. Three checks here reported that before the error note was added.
    """
    return cluster.run_sql(
        "set role authenticated; "
        f"select set_config('request.jwt.claims', '{{\"sub\":\"{auth_uuid}\"}}', false); " + sql)


# ---------------------------------------------------------------- item 3: suspension

def _item3_suspension(cluster, teacher: str) -> None:
    """A suspended member must not be able to reactivate themselves by ANY writable path."""
    cluster.run_sql(
        f"update education.edu_member set status = 'suspended' where id = '{teacher}'")

    def status() -> str:
        return str(cluster.query(
            f"select status from education.edu_member where id = '{teacher}'")[0][0])

    check("item 3 PRECONDITION: the member really is suspended", status(), "suspended")

    # (a) direct SQL as the authenticated role
    _write_as(cluster, TEACHER_AUTH,
              f"update education.edu_member set status = 'active' where id = '{teacher}'")
    check("item 3: SQL -- a suspended member cannot set their own status to active",
          status(), "suspended")

    # (b) the same write with every other column changed too, in case the guard only fires when
    #     status is the ONLY change
    _write_as(cluster, TEACHER_AUTH,
              "update education.edu_member set status = 'active', display_name = 'Renamed' "
              f"where id = '{teacher}'")
    check("item 3: SQL -- not even alongside a legitimate column change", status(), "suspended")

    # (c) over PostgREST, the path a browser actually uses
    token = H.jwt(TEACHER_AUTH)
    H.rest(f"edu_member?id=eq.{teacher}", token=token, method="PATCH",
           body={"status": "active"})
    check("item 3: REST -- PATCH cannot reactivate a suspended member", status(), "suspended")

    H.rest("edu_member", token=token, method="POST",
           body={"auth_user_id": TEACHER_AUTH, "role": "teacher", "status": "active",
                 "display_name": "Second row"})
    second = cluster.query(
        f"select count(*) from education.edu_member where auth_user_id = '{TEACHER_AUTH}' "
        "and role = 'teacher'")[0][0]
    check("item 3: REST -- cannot sidestep suspension by inserting a second active member row",
          second, 1)

    # (d) and while suspended, the helpers really do withhold membership
    visible = _as(cluster, TEACHER_AUTH,
                  "select count(*) from education.edu_assignment")[-1][0]
    check("item 3: a suspended member sees none of their own assignments", visible, 0)

    cluster.run_sql(
        f"update education.edu_member set status = 'active', display_name = 'Teacher One' "
        f"where id = '{teacher}'")
    check("item 3 TEARDOWN: reactivated by the owner for the checks that follow",
          status(), "active")


# ------------------------------------------------------- item 4: the full-history scope

def _item4_scope(cluster, teacher: str, student: str) -> None:
    def full_history() -> bool:
        return bool(cluster.query(
            "select coalesce((scope ->> 'full_practice_history')::boolean, false) "
            f"from education.edu_enrollment where teacher_member_id = '{teacher}' "
            f"and student_member_id = '{student}'")[0][0])

    check("item 4 PRECONDITION: full history is not granted to begin with", full_history(), False)

    _write_as(cluster, TEACHER_AUTH,
              "update education.edu_enrollment set scope = '{\"full_practice_history\": true}'::jsonb "
              f"where teacher_member_id = '{teacher}'")
    check("item 4: a teacher cannot grant themselves full practice history", full_history(), False)

    token = H.jwt(TEACHER_AUTH)
    H.rest(f"edu_enrollment?teacher_member_id=eq.{teacher}", token=token, method="PATCH",
           body={"scope": {"full_practice_history": True}})
    check("item 4: REST -- nor over the API", full_history(), False)

    # The student may grant it. If this fails, the guard is too tight and D12's consent is
    # unexpressable, which would be a worse outcome than the hole it closes.
    err = _write_as(cluster, STUDENT_AUTH,
                    "update education.edu_enrollment set scope = '{\"full_practice_history\": true}'::jsonb "
                    f"where student_member_id = '{student}'")
    check("item 4: the student CAN grant it (D12 consent must remain expressable)",
          full_history(), True)
    if not full_history():
        RESULTS.append((f"[note] student grant error: {err[:160]}", True, ""))

    # ... and now the regression that migration 016 exists for: with the flag on, a teacher must
    # still be able to end the relationship. As a WITH CHECK this was refused, because the clause
    # saw only the new row and could not tell granting from revoking.
    _write_as(cluster, TEACHER_AUTH,
              "update education.edu_enrollment set status = 'revoked' "
              f"where teacher_member_id = '{teacher}' and student_member_id = '{student}'")
    revoked = cluster.query(
        f"select status from education.edu_enrollment where teacher_member_id = '{teacher}' "
        f"and student_member_id = '{student}'")[0][0]
    check("item 4: a teacher can revoke an enrollment AFTER the student granted full history",
          str(revoked), "revoked")
    check("item 4: revoking did not quietly clear the student's grant", full_history(), True)


# ------------------------------------------- item 5: what revocation actually takes away

def _item5_revocation(cluster, teacher: str, student: str) -> None:
    """Revocation must remove READ access to evidence, not merely hide a student from a list."""
    cluster.run_sql(
        "update education.edu_enrollment set status = 'active' "
        f"where teacher_member_id = '{teacher}' and student_member_id = '{student}'")

    before = _as(cluster, TEACHER_AUTH,
                 "select count(*) from education.edu_evidence "
                 f"where student_member_id = '{student}'")[-1][0]
    check("item 5 PRECONDITION: an active teacher can read their student's evidence", before, 2)

    cluster.run_sql(
        "update education.edu_enrollment set status = 'revoked' "
        f"where teacher_member_id = '{teacher}' and student_member_id = '{student}'")

    after = _as(cluster, TEACHER_AUTH,
                "select count(*) from education.edu_evidence "
                f"where student_member_id = '{student}'")[-1][0]
    check("item 5: after revocation the teacher can read none of it", after, 0)

    token = H.jwt(TEACHER_AUTH)
    _status, payload = H.rest(f"edu_evidence?student_member_id=eq.{student}", token=token)
    check("item 5: REST -- and the API returns nothing either", H.rows(payload), 0)

    for table, column in (("edu_attempt", "student_member_id"),
                          ("edu_submission", "student_member_id")):
        seen = _as(cluster, TEACHER_AUTH,
                   f"select count(*) from education.{table} where {column} = '{student}'")[-1][0]
        check(f"item 5: nor anything in {table}", seen, 0)

    # The student keeps their own record. Revocation ends a teacher's access, not the student's
    # history -- which is the same principle as not rewriting evidence in migration 013.
    own = _as(cluster, STUDENT_AUTH,
              "select count(*) from education.edu_evidence "
              f"where student_member_id = '{student}'")[-1][0]
    check("item 5: the student still has their own evidence afterwards", own, 2)

    # And the row itself is untouched: access was withdrawn, nothing was deleted.
    total = cluster.query(
        f"select count(*) from education.edu_evidence where student_member_id = '{student}'")[0][0]
    check("item 5: revocation deleted no evidence", total, 2)


def _report() -> int:
    failed = [(label, detail) for label, ok, detail in RESULTS if not ok]
    notes = [label for label, ok, _ in RESULTS if ok and label.startswith("[note]")]
    print()
    for label in notes:
        print(f"  {label}")
    for label, detail in failed:
        print(f"  FAIL  {label}  {detail}")
    total = len([r for r in RESULTS if not r[0].startswith("[note]")])
    print(f"\nREVOCATION AND STATUS: {total - len(failed)} of {total} expectations passed")
    print("VERDICT: " + ("PASS" if not failed and total else f"FAIL ({len(failed)} failed)"))
    return 0 if (not failed and total) else 1


if __name__ == "__main__":
    sys.exit(main())
