#!/usr/bin/env python3
"""Dual-role isolation for WRITES and for direct requests.

Reads were proved in Phase 2. This closes the other half the owner asked for: a person holding both
a teacher and a student role must not be able to write across that boundary, and not by going
around the application either.

Every check here issues SQL **directly** on a connection carrying that person's own JWT claims and
the `authenticated` role -- exactly what a crafted request would reach -- rather than calling the
store's helpers. A store helper that happens to filter correctly proves nothing about the policies
underneath it; that is the whole point of testing at this level.

    python edu/tests/run_dual_role_writes.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_dualrole_test"
os.environ.setdefault(
    "EDU_DB_URL",
    "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
    f"?application_name={APP_NAME}",
)
os.environ.setdefault("EDU_DB_SCHEMA", "education")
os.environ.setdefault("EDU_FEATURE_ENABLED", "1")
os.environ.setdefault("EDU_DEV_IDENTITY", "1")
os.environ.setdefault("EDU_INVITE_PEPPER", "local-testing-pepper")

import psycopg2  # noqa: E402

import edu_store as store  # noqa: E402

OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")
OTHER_TEACHER = "22222222-2222-4222-8222-222222222222"

failures: list[str] = []
made: dict[str, list[str]] = {"members": [], "consents": [], "assignments": []}


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if detail:
        print(f"         {detail}")
    if not condition:
        failures.append(label)


def owner_sql(sql: str, params: tuple = ()) -> list:
    conn = psycopg2.connect(**OWNER)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []
    finally:
        conn.close()


def direct(auth_user_id: str, sql: str, params: tuple = ()) -> tuple[bool, str, list]:
    """Issue SQL directly as this person, with their claims and the authenticated role.

    Returns (succeeded, error text, rows). A refusal may surface as an error OR as zero rows
    written -- RLS mostly does the latter -- so both are inspected and the caller asserts on the
    resulting database state rather than on the message.
    """
    try:
        with store.as_account(auth_user_id) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.description else []
            return True, "", list(rows)
    except Exception as exc:                      # noqa: BLE001 - the message is the evidence
        return False, f"{type(exc).__name__}: {exc}", []


def main() -> int:
    # --- a person with BOTH roles -----------------------------------------------------
    dual_auth = str(uuid.uuid4())
    teacher_member = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'teacher','active','Dual Role Person') returning id", (dual_auth,))[0][0])
    student_member = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active','Dual Role Person') returning id", (dual_auth,))[0][0])
    made["members"] += [teacher_member, student_member]

    check("one person really does hold two roles",
          teacher_member != student_member,
          f"teacher {teacher_member[:8]} / student {student_member[:8]}")

    # Another teacher's student, for cross-tenant attempts.
    other_teacher_member = str(owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (OTHER_TEACHER,))[0][0])
    victim = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active','Someone Elses Student') returning id",
        (str(uuid.uuid4()),))[0][0])
    victim_consent = str(uuid.uuid4())
    owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
              "granted_at) values (%s,%s,'student_self','student',now())",
              (victim_consent, victim))
    owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
              "accepted_at, consent_id) values (%s,%s,'active',now(),%s)",
              (other_teacher_member, victim, victim_consent))
    made["members"].append(victim)
    made["consents"].append(victim_consent)

    # The dual-role person's own student is enrolled with their teacher role.
    own_student = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active','Their Own Student') returning id",
        (str(uuid.uuid4()),))[0][0])
    own_consent = str(uuid.uuid4())
    owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
              "granted_at) values (%s,%s,'student_self','student',now())", (own_consent, own_student))
    owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
              "accepted_at, consent_id) values (%s,%s,'active',now(),%s)",
              (teacher_member, own_student, own_consent))
    made["members"].append(own_student)
    made["consents"].append(own_consent)

    # A student with NO enrollment at all. The invitation-boundary checks below need a clean
    # slate: own_student already has an active enrollment created above, so reusing them would
    # collide with that row and report a failure that says nothing about the policy.
    unenrolled = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active','Nobody''s Student Yet') returning id",
        (str(uuid.uuid4()),))[0][0])
    made["members"].append(unenrolled)

    due = (date.today() + timedelta(days=3)).isoformat()

    # ==================================================================================
    # 1. Writing an assignment: as their teacher role yes, as their student role no
    # ==================================================================================
    ok, err, rows = direct(
        dual_auth,
        "insert into edu_assignment (teacher_member_id, title, due_at) "
        "values (%s,%s,%s) returning id",
        (teacher_member, "Dual role own assignment", f"{due}T23:59:59+00:00"))
    legitimate = str(rows[0]["id"]) if ok and rows else ""
    if legitimate:
        made["assignments"].append(legitimate)
    check("their teacher role can author an assignment", bool(legitimate), err or "written")

    ok, err, rows = direct(
        dual_auth,
        "insert into edu_assignment (teacher_member_id, title, due_at) "
        "values (%s,%s,%s) returning id",
        (student_member, "Authored as a student", f"{due}T23:59:59+00:00"))
    written = owner_sql(
        "select count(*) from education.edu_assignment where teacher_member_id = %s",
        (student_member,))[0][0]
    check("their student role cannot author an assignment",
          not ok and written == 0,
          f"refused={not ok}; rows now attributed to the student member: {written}")

    ok, err, rows = direct(
        dual_auth,
        "insert into edu_assignment (teacher_member_id, title, due_at) "
        "values (%s,%s,%s) returning id",
        (other_teacher_member, "Authored as another teacher", f"{due}T23:59:59+00:00"))
    written = owner_sql(
        "select count(*) from education.edu_assignment where title = 'Authored as another teacher'",
    )[0][0]
    check("they cannot author an assignment as a different teacher",
          not ok and written == 0, f"refused={not ok}; rows written: {written}")

    # ==================================================================================
    # 2. Targeting: only their own enrolled students
    # ==================================================================================
    ok, err, _ = direct(
        dual_auth,
        "insert into edu_assignment_target (assignment_id, student_member_id) values (%s,%s)",
        (legitimate, own_student))
    check("they can target their own enrolled student", ok, err or "targeted")

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_assignment_target (assignment_id, student_member_id) values (%s,%s)",
        (legitimate, victim))
    written = owner_sql(
        "select count(*) from education.edu_assignment_target where assignment_id = %s "
        "and student_member_id = %s", (legitimate, victim))[0][0]
    check("they cannot target someone else's student",
          written == 0, f"refused={not ok}; targets written: {written}")

    # ==================================================================================
    # 3. Evidence: only about themselves, only for work assigned to them
    # ==================================================================================
    other_assignment = str(owner_sql(
        "insert into education.edu_assignment (teacher_member_id, title, due_at) "
        "values (%s,%s,%s) returning id",
        (other_teacher_member, "Another teachers assignment", f"{due}T23:59:59+00:00"))[0][0])
    made["assignments"].append(other_assignment)
    owner_sql("insert into education.edu_assignment_target (assignment_id, student_member_id) "
              "values (%s,%s)", (other_assignment, victim))

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_evidence (assignment_id, student_member_id, level, source, source_ref, "
        "metrics) values (%s,%s,'self_reported','practice_log','forged-1',%s)",
        (other_assignment, student_member, json.dumps({"minutes": 60})))
    written = owner_sql(
        "select count(*) from education.edu_evidence where source_ref = 'forged-1'")[0][0]
    check("they cannot report practice against an assignment that is not theirs",
          written == 0, f"refused={not ok}; evidence rows written: {written}")

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_evidence (assignment_id, student_member_id, level, source, source_ref, "
        "metrics) values (%s,%s,'self_reported','practice_log','forged-2',%s)",
        (other_assignment, victim, json.dumps({"minutes": 60})))
    written = owner_sql(
        "select count(*) from education.edu_evidence where source_ref = 'forged-2'")[0][0]
    check("they cannot write evidence in another student's name",
          written == 0, f"refused={not ok}; evidence rows written: {written}")

    # The level that matters most: a student must not be able to say a teacher reviewed them.
    owner_sql("insert into education.edu_assignment_target (assignment_id, student_member_id) "
              "values (%s,%s)", (legitimate, student_member))
    ok, err, _ = direct(
        dual_auth,
        "insert into edu_evidence (assignment_id, student_member_id, level, source, source_ref, "
        "metrics) values (%s,%s,'teacher_reviewed','self','forged-3',%s)",
        (legitimate, student_member, json.dumps({})))
    written = owner_sql(
        "select count(*) from education.edu_evidence where source_ref = 'forged-3'")[0][0]
    check("they cannot publish a teacher-reviewed verdict about themselves",
          written == 0, f"refused={not ok}; evidence rows written: {written}")

    # ...nor an automatically measured fact, which only the application's hook may produce.
    ok, err, _ = direct(
        dual_auth,
        "insert into edu_evidence (assignment_id, student_member_id, level, source, source_ref, "
        "metrics) values (%s,%s,'ai_analyzed','self','forged-4',%s)",
        (legitimate, student_member, json.dumps({"verdict": "excellent"})))
    written = owner_sql(
        "select count(*) from education.edu_evidence where source_ref = 'forged-4'")[0][0]
    check("they cannot publish an AI assessment about themselves",
          written == 0, f"refused={not ok}; evidence rows written: {written}")

    # ==================================================================================
    # 4. Membership and privilege
    # ==================================================================================
    ok, err, _ = direct(
        dual_auth, "update edu_member set role = 'school_admin' where id = %s", (teacher_member,))
    role_now = owner_sql("select role from education.edu_member where id = %s",
                         (teacher_member,))[0][0]
    check("they cannot promote themselves to school administrator",
          role_now == "teacher", f"refused={not ok}; role is now {role_now!r}")

    ok, err, _ = direct(
        dual_auth,
        "update edu_member set verification_status = 'verified_educator' where id = %s",
        (teacher_member,))
    status_now = owner_sql(
        "select verification_status from education.edu_member where id = %s",
        (teacher_member,))[0][0]
    check("they cannot mark themselves a verified educator",
          status_now == "self_registered",
          f"refused={not ok}; verification is now {status_now!r}")

    ok, err, _ = direct(
        dual_auth, "update edu_member set display_name = 'Renamed by someone else' where id = %s",
        (victim,))
    name_now = owner_sql("select display_name from education.edu_member where id = %s",
                         (victim,))[0][0]
    check("they cannot rename another person",
          name_now == "Someone Elses Student",
          f"refused={not ok}; name is now {name_now!r}")

    # ==================================================================================
    # 5. Enrollment and consent cannot be manufactured
    # ==================================================================================
    ok, err, _ = direct(
        dual_auth,
        "insert into edu_enrollment (teacher_member_id, student_member_id, status, accepted_at, "
        "consent_id) values (%s,%s,'active',now(),%s)",
        (teacher_member, victim, victim_consent))
    written = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s", (teacher_member, victim))[0][0]
    check("they cannot enroll someone else's student into their own studio",
          written == 0, f"refused={not ok}; enrollments written: {written}")

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_consent (student_member_id, kind, granted_by) "
        "values (%s,'student_self','forged')", (victim,))
    written = owner_sql(
        "select count(*) from education.edu_consent where student_member_id = %s "
        "and granted_by = 'forged'", (victim,))[0][0]
    check("they cannot grant consent on another student's behalf",
          written == 0, f"refused={not ok}; consents written: {written}")

    # --- the legitimate lifecycle must survive the new restrictions (item 3) --------------
    #
    # 014 restricted what a teacher may write. These check it did not restrict too much. The
    # revocation case below is the one that caught a regression in 014 itself: the scope rule was
    # a WITH CHECK, which only sees the NEW row, so once a student had granted full history every
    # later teacher update to that row was refused -- including ending the relationship. 016 moved
    # it to a trigger that compares old and new.
    lifecycle = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active','Lifecycle Student') returning id",
        (str(uuid.uuid4()),))[0][0])
    made["members"].append(lifecycle)
    # An active enrollment needs a consent row: the schema enforces it independently of any
    # policy, via the edu_enrollment_active_needs_consent CHECK constraint. That constraint
    # caught this fixture, which is a second layer under the 014 boundary and worth noting.
    lifecycle_consent = str(uuid.uuid4())
    owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
              "granted_at) values (%s,%s,'student_self','student',now())",
              (lifecycle_consent, lifecycle))
    made["consents"].append(lifecycle_consent)
    owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, "
              "status, accepted_at, consent_id, scope) values (%s,%s,'active',now(),%s,"
              "'{\"full_practice_history\": true}'::jsonb)",
              (teacher_member, lifecycle, lifecycle_consent))

    ok, err, _ = direct(
        dual_auth,
        "update edu_enrollment set status = 'revoked' "
        "where teacher_member_id = %s and student_member_id = %s",
        (teacher_member, lifecycle))
    revoked = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s and status = 'revoked'",
        (teacher_member, lifecycle))[0][0]
    check("a teacher can still revoke a full-history enrollment",
          revoked == 1, f"refused={not ok}; revoked rows: {revoked} "
                        f"({err[:80] if err else ''})")

    # ... and the rule it replaced still holds: the teacher cannot turn the flag ON.
    owner_sql("update education.edu_enrollment set status = 'active', accepted_at = now(), "
              "consent_id = %s, scope = '{}'::jsonb "
              "where teacher_member_id = %s and student_member_id = %s",
              (lifecycle_consent, teacher_member, lifecycle))
    ok, err, _ = direct(
        dual_auth,
        "update edu_enrollment set scope = '{\"full_practice_history\": true}'::jsonb "
        "where teacher_member_id = %s and student_member_id = %s",
        (teacher_member, lifecycle))
    widened = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s "
        "and coalesce((scope ->> 'full_practice_history')::boolean, false) is true",
        (teacher_member, lifecycle))[0][0]
    check("a teacher still cannot turn on full practice history",
          widened == 0, f"refused={not ok}; full-history grants: {widened}")

    # A teacher may cancel an invitation they made (invited -> revoked).
    owner_sql("update education.edu_enrollment set status = 'invited' "
              "where teacher_member_id = %s and student_member_id = %s",
              (teacher_member, lifecycle))
    ok, err, _ = direct(
        dual_auth,
        "update edu_enrollment set status = 'revoked' "
        "where teacher_member_id = %s and student_member_id = %s",
        (teacher_member, lifecycle))
    cancelled = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s and status = 'revoked'",
        (teacher_member, lifecycle))[0][0]
    check("a teacher can cancel an invitation they created",
          cancelled == 1, f"refused={not ok}; cancelled: {cancelled}")

    # --- self-editable status: suspension must not be self-service (migration 015) --------
    #
    # edu_member.status allows (pending, active, suspended) and almost every authorization helper
    # tests status = 'active'. 002's self-update policy permits any column and 003's trigger
    # guarded verification_status, org_id and role but not status, so a suspended member could
    # have undone their own suspension.
    owner_sql("update education.edu_member set status = 'suspended' where id = %s",
              (teacher_member,))
    ok, err, _ = direct(
        dual_auth, "update edu_member set status = 'active' where id = %s", (teacher_member,))
    now_status = str(owner_sql(
        "select status from education.edu_member where id = %s", (teacher_member,))[0][0])
    check("a suspended member cannot reactivate themselves",
          now_status == "suspended", f"refused={not ok}; status is now {now_status!r}")
    owner_sql("update education.edu_member set status = 'active' where id = %s",
              (teacher_member,))

    # --- the same mistake by another route: widening scope on an enrollment you own ------
    #
    # edu_has_full_history_scope reads scope->>'full_practice_history' from the enrollment row,
    # and 002 let EITHER party update that row. A teacher could therefore grant themselves a
    # student's full practice history, which D12 reserves to the student's explicit consent.
    # Found by reading 002 rather than by this runner, so it is pinned here now.
    ok, err, _ = direct(
        dual_auth,
        "insert into edu_enrollment (teacher_member_id, student_member_id, status) "
        "values (%s,%s,'invited')", (teacher_member, unenrolled))
    invited = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s and status = 'invited'",
        (teacher_member, unenrolled))[0][0]
    check("a teacher may still create an invitation", invited >= 1,
          f"refused={not ok}; invitations: {invited} ({err[:60] if err else ''})")

    ok, err, _ = direct(
        dual_auth,
        "update edu_enrollment set status = 'active', accepted_at = now() "
        "where teacher_member_id = %s and student_member_id = %s",
        (teacher_member, unenrolled))
    activated = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s and status = 'active'",
        (teacher_member, unenrolled))[0][0]
    check("they cannot accept their own invitation on the student's behalf",
          activated == 0, f"refused={not ok}; active enrollments: {activated}")

    ok, err, _ = direct(
        dual_auth,
        "update edu_enrollment set scope = '{\"full_practice_history\": true}'::jsonb "
        "where teacher_member_id = %s and student_member_id = %s",
        (teacher_member, unenrolled))
    widened = owner_sql(
        "select count(*) from education.edu_enrollment where teacher_member_id = %s "
        "and student_member_id = %s "
        "and coalesce((scope ->> 'full_practice_history')::boolean, false) is true",
        (teacher_member, unenrolled))[0][0]
    check("they cannot grant themselves a student's full practice history",
          widened == 0, f"refused={not ok}; full-history grants: {widened}")

    # ==================================================================================
    # 6. The Phase 3 tables obey the same boundary
    # ==================================================================================
    ok, err, rows = direct(
        dual_auth,
        "insert into edu_program (teacher_member_id, name) values (%s,%s) returning id",
        (teacher_member, "Dual role program"))
    own_program = str(rows[0]["id"]) if ok and rows else ""
    check("their teacher role can create a program", bool(own_program), err or "created")

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_program (teacher_member_id, name) values (%s,%s)",
        (other_teacher_member, "Program under another teacher"))
    written = owner_sql(
        "select count(*) from education.edu_program where name = 'Program under another teacher'"
    )[0][0]
    check("they cannot create a program owned by another teacher",
          written == 0, f"refused={not ok}; programs written: {written}")

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_curriculum_goal (teacher_member_id, student_member_id, title) "
        "values (%s,%s,%s)", (teacher_member, victim, "Goal for someone elses student"))
    written = owner_sql(
        "select count(*) from education.edu_curriculum_goal where title = "
        "'Goal for someone elses student'")[0][0]
    check("they cannot set a goal for someone else's student",
          written == 0, f"refused={not ok}; goals written: {written}")

    ok, err, _ = direct(
        dual_auth,
        "insert into edu_notification (member_id, kind, body) "
        "values (%s,'feedback_received',%s)", (victim, "Forged notification"))
    written = owner_sql(
        "select count(*) from education.edu_notification where body = 'Forged notification'")[0][0]
    check("they cannot push a notification to an unrelated person",
          written == 0, f"refused={not ok}; notifications written: {written}")

    # The vector 012 closes: 009 let anyone address a notification to ANY member id in any
    # organisation, as long as the row was "about" the sender. A student raising real news about
    # themselves must reach their own teacher and nobody else's.
    ok, err, _ = direct(
        dual_auth,
        "insert into edu_notification (member_id, kind, about_member_id, body) "
        "values (%s,'recording_submitted',%s,%s)",
        (other_teacher_member, student_member, "Forged cross-tenant news"))
    written = owner_sql(
        "select count(*) from education.edu_notification "
        "where body = 'Forged cross-tenant news'")[0][0]
    check("a note about themselves cannot be addressed to someone else's teacher",
          written == 0, f"refused={not ok}; notifications written: {written}")

    if own_program:
        owner_sql("delete from education.edu_program where id = %s", (own_program,))

    # ==================================================================================
    # 7. The structural guarantee: the schema is not reachable without a role at all
    # ==================================================================================
    conn = psycopg2.connect(
        "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
        "?application_name=edu_dualrole_noclaims")
    try:
        with conn.cursor() as cur:
            cur.execute("begin")
            try:
                cur.execute("select count(*) from education.edu_assignment")
                reachable = True
                note = "the login role read the table directly"
            except Exception as exc:               # noqa: BLE001
                reachable = False
                note = f"{type(exc).__name__}: {str(exc).strip().splitlines()[0]}"
        conn.rollback()
    finally:
        conn.close()
    check("a transaction that sets no role is refused the schema outright",
          not reachable, note)

    return 1 if failures else 0


def cleanup() -> None:
    owner_sql("delete from education.edu_notification where body like 'Forged%%'")
    owner_sql("delete from education.edu_curriculum_goal where title like 'Goal for someone%%'")
    owner_sql("delete from education.edu_program where name like 'Dual role program%%' "
              "or name like 'Program under another teacher%%'")
    titles = ("Dual role own assignment", "Authored as a student", "Authored as another teacher",
              "Another teachers assignment")
    rows = owner_sql("select id from education.edu_assignment where title = any(%s)", (list(titles),))
    assignments = [str(r[0]) for r in rows]
    if assignments:
        for table in ("edu_evidence", "edu_attempt", "edu_assignment_target",
                      "edu_assignment_step"):
            owner_sql(f"delete from education.{table} where assignment_id = any(%s::uuid[])",
                      (assignments,))
        owner_sql("delete from education.edu_assignment where id = any(%s::uuid[])", (assignments,))
    if made["members"]:
        owner_sql("delete from education.edu_enrollment where student_member_id = any(%s::uuid[]) "
                  "or teacher_member_id = any(%s::uuid[])", (made["members"], made["members"]))
    if made["consents"]:
        owner_sql("delete from education.edu_consent where id = any(%s::uuid[])",
                  (made["consents"],))
    if made["members"]:
        owner_sql("delete from education.edu_consent where student_member_id = any(%s::uuid[])",
                  (made["members"],))
        owner_sql("delete from education.edu_member where id = any(%s::uuid[])", (made["members"],))
    store.close_pool()


if __name__ == "__main__":
    try:
        code = main()
    finally:
        cleanup()
        print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    sys.exit(code)
