#!/usr/bin/env python3
"""D13: an adult may self-register as a teacher, and that must grant nothing.

The decision allows self-registration without the owner's approval, on conditions: it must not grant
access to another person's data, create enrollments, or bypass student consent; a self-registered
teacher must be distinguishable from a verified educator; and school administrator privileges must
require separately authorized organizational membership.

Those conditions are enforced by the database, not by the application, so they are asserted here
against the real policies. The test cleans up the rows it creates.

    python edu/tests/run_self_registration_d13.py
"""

from __future__ import annotations

import json
import sys
import uuid

import psycopg2
import psycopg2.extras

APP_URL = "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")
TEACHER_A = "11111111-1111-4111-8111-111111111111"

NEWCOMER = str(uuid.uuid4())
OTHER_PERSON = str(uuid.uuid4())

failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if detail:
        print(f"         {detail}")
    if not condition:
        failures.append(label)


def as_account(conn, auth_user_id: str):
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("set local search_path = education, public")
    cur.execute("set local role authenticated")
    cur.execute("select set_config('request.jwt.claims', %s, true)",
                (json.dumps({"sub": auth_user_id, "role": "authenticated"}),))
    return cur


def attempt(conn, auth_user_id: str, sql: str, params: tuple) -> str | None:
    """Run a statement as an account. Returns None on success, or the refusal."""
    try:
        cur = as_account(conn, auth_user_id)
        cur.execute(sql, params)
        conn.commit()
        return None
    except Exception as exc:
        conn.rollback()
        return f"{type(exc).__name__}: {str(exc).splitlines()[0]}"


INSERT = (
    "insert into education.edu_member "
    "(auth_user_id, role, status, display_name, verification_status, org_id) "
    "values (%s, %s, %s, %s, %s, %s)"
)


def main() -> int:
    conn = psycopg2.connect(APP_URL)
    conn.autocommit = False
    owner = psycopg2.connect(**OWNER)
    owner.autocommit = True
    try:
        # 1. The permitted case.
        refusal = attempt(conn, NEWCOMER, INSERT,
                          (NEWCOMER, "teacher", "active", "Self-registered Teacher",
                           "self_registered", None))
        check("an adult may self-register as a teacher", refusal is None, refusal or "inserted")

        # 2. Not into an organization.
        org_id = str(uuid.uuid4())
        refusal = attempt(conn, OTHER_PERSON, INSERT,
                          (OTHER_PERSON, "teacher", "active", "Org Joiner", "self_registered",
                           org_id))
        check("self-registration cannot join an organization", refusal is not None,
              refusal or "ACCEPTED - administrator privileges would be self-grantable")

        # 3. Not as a verified educator.
        refusal = attempt(conn, OTHER_PERSON, INSERT,
                          (OTHER_PERSON, "teacher", "active", "Claims Credentials",
                           "verified_educator", None))
        check("self-registration cannot claim verified-educator status", refusal is not None,
              refusal or "ACCEPTED - an unverified professional claim would be possible")

        # 4. Not as a school administrator.
        refusal = attempt(conn, OTHER_PERSON, INSERT,
                          (OTHER_PERSON, "school_admin", "active", "Self-made Admin",
                           "self_registered", None))
        check("self-registration cannot create a school administrator", refusal is not None,
              refusal or "ACCEPTED")

        # 5. Not on somebody else's behalf.
        refusal = attempt(conn, NEWCOMER, INSERT,
                          (OTHER_PERSON, "teacher", "active", "Impersonated", "self_registered",
                           None))
        check("one account cannot register a row for another", refusal is not None,
              refusal or "ACCEPTED - impersonation would be possible")

        # 6. No promotion after the fact.
        for column, value, label in (
            ("verification_status", "verified_educator", "verification status"),
            ("role", "school_admin", "role"),
        ):
            refusal = attempt(
                conn, NEWCOMER,
                f"update education.edu_member set {column} = %s where auth_user_id = %s",
                (value, NEWCOMER),
            )
            check(f"a member cannot promote their own {label}", refusal is not None,
                  refusal or "ACCEPTED")

        refusal = attempt(
            conn, NEWCOMER,
            "update education.edu_member set org_id = %s where auth_user_id = %s",
            (org_id, NEWCOMER),
        )
        check("a member cannot attach themselves to an organization", refusal is not None,
              refusal or "ACCEPTED")

        # 7. Registration grants nothing.
        cur = as_account(conn, NEWCOMER)
        cur.execute("select display_name, verification_status from education.edu_member")
        visible = cur.fetchall()
        cur.execute("select count(*) as n from education.edu_enrollment")
        enrollments = cur.fetchone()["n"]
        cur.execute("select count(*) as n from education.edu_evidence")
        evidence = cur.fetchone()["n"]
        conn.commit()
        check("a self-registered teacher sees only themselves",
              len(visible) == 1 and visible[0]["display_name"] == "Self-registered Teacher",
              f"sees {[v['display_name'] for v in visible]}")
        check("self-registration creates no enrollment", enrollments == 0,
              f"{enrollments} enrollment(s) visible")
        check("a self-registered teacher sees no evidence", evidence == 0,
              f"{evidence} evidence row(s) visible")
        check("their status is recorded as self-registered, not verified",
              visible and visible[0]["verification_status"] == "self_registered",
              visible[0]["verification_status"] if visible else "no row")

        # 8. And an existing teacher is unaffected by the newcomer.
        cur = as_account(conn, TEACHER_A)
        cur.execute("select count(*) as n from education.edu_member")
        teacher_a_sees = cur.fetchone()["n"]
        conn.commit()
        check("the newcomer is invisible to an unrelated teacher", teacher_a_sees == 1,
              f"Teacher A sees {teacher_a_sees} member row(s)")
    finally:
        with owner.cursor() as cur:
            cur.execute(
                "delete from education.edu_member where auth_user_id = any(%s::uuid[])",
                ([NEWCOMER, OTHER_PERSON],),
            )
            removed = cur.rowcount
        owner.close()
        conn.close()
        print(f"\ncleaned up {removed} test member row(s)")

    print(f"{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
