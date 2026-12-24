#!/usr/bin/env python3
"""The relationship lifecycle through the application's own functions.

`run_edu_relationship_lifecycle.py` checks the policies and triggers directly, as the API roles.
This one goes through `edu_store`, which is how the interface reaches them, so a function that names
a column wrong or moves a row it should have refused is caught here rather than in a browser.

Needs the local embedded database from `edu/demo/bootstrap_local_db.py`.

Run as:  python edu/tests/run_edu_relationship_store.py
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import uuid
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_relationship_store"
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

TEACHER_A = "11111111-1111-4111-8111-111111111111"
TEACHER_B = "22222222-2222-4222-8222-222222222222"
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []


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


def member_of(auth: str, role: str) -> str:
    rows = owner_sql("select id from education.edu_member where auth_user_id = %s and role = %s",
                     (auth, role))
    return str(rows[0][0]) if rows else ""


def new_student(label: str, *, consented: bool, teacher_auth: str = TEACHER_A) -> dict:
    """A fictional adult, optionally already enrolled and consented with the given teacher."""
    auth = str(uuid.uuid4())
    member = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active',%s) returning id", (auth, label))[0][0])
    teacher = member_of(teacher_auth, "teacher")
    consent = None
    if consented:
        consent = str(owner_sql(
            "insert into education.edu_consent (student_member_id, kind, granted_by, granted_at) "
            "values (%s,'student_self','student',now()) returning id", (member,))[0][0])
        enrollment = str(owner_sql(
            "insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
            "accepted_at, consent_id) values (%s,%s,'active',now(),%s) returning id",
            (teacher, member, consent))[0][0])
    else:
        enrollment = str(owner_sql(
            "insert into education.edu_enrollment (teacher_member_id, student_member_id, status) "
            "values (%s,%s,'invited') returning id", (teacher, member))[0][0])
    return {"auth": auth, "member": member, "enrollment": enrollment, "consent": consent,
            "teacher": teacher}


def enrollment_state(enrollment_id: str) -> tuple[str, str]:
    rows = owner_sql("select status, ended_by from education.edu_enrollment where id = %s",
                     (enrollment_id,))
    return (str(rows[0][0]), str(rows[0][1])) if rows else ("", "")


def give_evidence(student: dict) -> str:
    assignment = str(owner_sql(
        "insert into education.edu_assignment (teacher_member_id, title, total_minutes) "
        "values (%s,'Lifecycle homework',60) returning id", (student["teacher"],))[0][0])
    owner_sql("insert into education.edu_assignment_target (assignment_id, student_member_id) "
              "values (%s,%s)", (assignment, student["member"]))
    owner_sql(
        "insert into education.edu_evidence (assignment_id, student_member_id, level, source, "
        "source_ref, metrics) values (%s,%s,'auto_tracked','audio_pass_finished',%s,"
        "'{\"credited_seconds\": 600}'::jsonb)",
        (assignment, student["member"], f"rs-{uuid.uuid4()}"))
    return assignment


def teacher_can_read(student: dict, teacher_auth: str = TEACHER_A) -> int:
    with store.as_account(teacher_auth) as cur:
        cur.execute("select count(*) as n from edu_evidence where student_member_id = %s",
                    (student["member"],))
        row = cur.fetchone()
    return int(row["n"] if hasattr(row, "keys") else row[0])


def main() -> int:
    # --- invitation cancellation ------------------------------------------------------
    created = store.create_invite(TEACHER_A, email="cancel.me@example.invalid", ttl_hours=72)
    check("an invitation starts out listed as open",
          any(str(i["id"]) == created["invite_id"]
              for i in store.teacher_pending_invites(TEACHER_A)))

    check("another teacher cannot cancel it",
          store.cancel_invitation(TEACHER_B, created["invite_id"]) is False)
    check("and it is still open afterwards",
          any(str(i["id"]) == created["invite_id"]
              for i in store.teacher_pending_invites(TEACHER_A)))

    check("the teacher who sent it can cancel it",
          store.cancel_invitation(TEACHER_A, created["invite_id"]) is True)
    check("a cancelled invitation is no longer listed as open",
          all(str(i["id"]) != created["invite_id"]
              for i in store.teacher_pending_invites(TEACHER_A)))
    check("cancelling twice reports nothing further to do",
          store.cancel_invitation(TEACHER_A, created["invite_id"]) is False)

    redeemer = str(uuid.uuid4())
    outcome = store.consume_invitation_SERVICE_PATH(
        created["raw_token"], accepting_auth_user_id=redeemer, display_name="Too Late")
    check("a cancelled invitation can no longer be redeemed", outcome.get("ok") is False,
          f"reason: {outcome.get('reason')}")
    check("and the refusal says it was cancelled rather than used",
          "cancelled" in str(outcome.get("reason", "")).lower(),
          f"reason: {outcome.get('reason')}")

    # --- acceptance needs no elevated connection (migration 019) -----------------------
    # Asserted as a property of the connection, not as a comment: the login role genuinely cannot
    # reach this schema on its own, and acceptance works anyway. That is what "no elevation" means.
    check("the education login role is NOINHERIT",
          str(owner_sql("select rolinherit from pg_roles where rolname = 'edu_app'")[0][0])
          == "False")
    check("and holds no USAGE on the education schema of its own",
          str(owner_sql("select has_schema_privilege('edu_app', 'education', 'USAGE')")[0][0])
          == "False")

    invite = store.create_invite(TEACHER_A, email="real.student@example.invalid", ttl_hours=72)
    student_auth = str(uuid.uuid4())
    accepted = store.consume_invitation_SERVICE_PATH(
        invite["raw_token"], accepting_auth_user_id=student_auth, display_name="Real Student")
    check("an authenticated student can accept a valid invitation", accepted.get("ok") is True,
          f"outcome: {accepted}")
    check("acceptance creates their membership",
          int(owner_sql("select count(*) from education.edu_member where auth_user_id = %s "
                        "and role = 'student'", (student_auth,))[0][0]) == 1)
    check("acceptance creates an INVITED enrollment, never an active one",
          str(owner_sql("select e.status from education.edu_enrollment e join education.edu_member m "
                        "on m.id = e.student_member_id where m.auth_user_id = %s",
                        (student_auth,))[0][0]) == "invited")
    check("and the student's name is the one they gave",
          str(owner_sql("select display_name from education.edu_member where auth_user_id = %s "
                        "and role = 'student'", (student_auth,))[0][0]) == "Real Student")

    # --- concurrent redemption of ONE invitation (migration 019) ------------------------
    # The dangerous case is two different people racing for the same link, not one person
    # double-clicking: a lost update would enrol both against a single-use invitation.
    race_invite = store.create_invite(TEACHER_A, email="race@example.invalid", ttl_hours=72)
    racers = [str(uuid.uuid4()), str(uuid.uuid4())]
    outcomes: dict[str, dict] = {}
    barrier = threading.Barrier(len(racers))

    def redeem(account: str) -> None:
        try:
            barrier.wait(timeout=20)
        except Exception:                                         # noqa: BLE001
            pass
        try:
            outcomes[account] = store.consume_invitation_SERVICE_PATH(
                race_invite["raw_token"], accepting_auth_user_id=account,
                display_name=f"Racer {account[:8]}")
        except Exception as exc:                                  # noqa: BLE001
            outcomes[account] = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}

    threads = [threading.Thread(target=redeem, args=(a,)) for a in racers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    succeeded = [a for a, o in outcomes.items() if o.get("ok")]
    check("exactly one of two concurrent redemptions succeeds", len(succeeded) == 1,
          f"outcomes: {outcomes}")
    # auth_user_id is uuid, and psycopg2 adapts a list of str to text[]; without the cast
    # PostgreSQL raises "operator does not exist: uuid = text" and the remaining
    # database-level assertions never run.
    enrolled = int(owner_sql(
        "select count(*) from education.edu_enrollment e join education.edu_member m "
        "on m.id = e.student_member_id where m.auth_user_id = any(%s::uuid[])",
        (racers,))[0][0])
    check("and exactly one enrollment exists across both racers", enrolled == 1,
          f"enrollments: {enrolled}")
    members = int(owner_sql(
        "select count(*) from education.edu_member "
        "where auth_user_id = any(%s::uuid[]) and role = 'student'",
        (racers,))[0][0])
    check("and the loser gets no student membership either", members == 1,
          f"member rows: {members}")
    active = int(owner_sql(
        "select count(*) from education.edu_enrollment e join education.edu_member m "
        "on m.id = e.student_member_id "
        "where m.auth_user_id = any(%s::uuid[]) and e.status = 'active'",
        (racers,))[0][0])
    check("and neither racer is active without consent", active == 0,
          f"active enrollments: {active}")
    consumed_by = owner_sql(
        "select m.auth_user_id from education.edu_invite i join education.edu_member m "
        "on m.id = i.consumed_by_member_id where i.id = %s", (race_invite["invite_id"],))
    check("the invitation records the one account that actually consumed it",
          bool(consumed_by) and str(consumed_by[0][0]) in succeeded,
          f"consumed_by={consumed_by}, succeeded={succeeded}")

    # --- rejection and withdrawal -----------------------------------------------------
    pending = new_student("Declines Invitation", consented=False)
    check("a student can decline a pending invitation",
          store.reject_invitation(pending["auth"], pending["enrollment"]) is True)
    status, ended_by = enrollment_state(pending["enrollment"])
    check("declining ends the relationship", status == "revoked", f"status={status}")
    check("declining is recorded as the student's act", ended_by == "student",
          f"ended_by={ended_by}")

    active = new_student("Leaves Teacher", consented=True)
    give_evidence(active)
    check("PRECONDITION: the teacher can read this student's evidence",
          teacher_can_read(active) == 1)
    check("reject does not double as a way out of a live relationship",
          store.reject_invitation(active["auth"], active["enrollment"]) is False)
    check("and the live relationship is untouched by that attempt",
          enrollment_state(active["enrollment"])[0] == "active")

    check("a student can leave a teacher they had accepted",
          store.leave_teacher(active["auth"], active["enrollment"]) is True)
    status, ended_by = enrollment_state(active["enrollment"])
    check("leaving ends the relationship", status == "revoked", f"status={status}")
    check("leaving is recorded as the student's act", ended_by == "student",
          f"ended_by={ended_by}")
    check("leaving stops the teacher reading the student's practice",
          teacher_can_read(active) == 0)
    kept = owner_sql("select count(*) from education.edu_evidence where student_member_id = %s",
                     (active["member"],))
    check("the student's own records survive leaving", int(kept[0][0]) == 1,
          f"rows={kept[0][0]}")

    # --- termination by the teacher ---------------------------------------------------
    ended = new_student("Teacher Ends It", consented=True)
    check("a teacher can end a relationship",
          store.end_enrollment(TEACHER_A, ended["enrollment"], reason="moved away") is True)
    status, ended_by = enrollment_state(ended["enrollment"])
    check("termination ends the relationship", status == "revoked", f"status={status}")
    check("termination is recorded as the teacher's act, not the student's",
          ended_by == "teacher", f"ended_by={ended_by}")
    reason = owner_sql("select end_reason from education.edu_enrollment where id = %s",
                       (ended["enrollment"],))
    check("the stated reason is kept", str(reason[0][0]) == "moved away")
    check("a teacher cannot end another teacher's relationship",
          store.end_enrollment(TEACHER_B, new_student("Not Yours", consented=True)["enrollment"])
          is False)

    # --- consent withdrawal -----------------------------------------------------------
    consented = new_student("Withdraws Consent", consented=True)
    give_evidence(consented)
    check("PRECONDITION: the teacher can read this student's evidence",
          teacher_can_read(consented) == 1)
    result = store.revoke_consent(consented["auth"])
    check("withdrawing consent reports what it withdrew",
          result.get("consents", 0) >= 1 and result.get("enrollments", 0) >= 1, str(result))
    check("withdrawing consent stops the teacher reading the practice",
          teacher_can_read(consented) == 0)
    check("withdrawing consent ends the relationship",
          enrollment_state(consented["enrollment"])[0] == "revoked")
    check("the student keeps their own records",
          int(owner_sql("select count(*) from education.edu_evidence where student_member_id = %s",
                        (consented["member"],))[0][0]) == 1)
    check("there is nothing left to withdraw a second time",
          store.revoke_consent(consented["auth"]).get("consents") == 0)

    # --- consent reports what it actually did -----------------------------------------
    pending_consent = new_student("Consents Properly", consented=False)
    check("consenting to a pending invitation activates it",
          store.record_consent_and_activate(pending_consent["auth"], granted_by="student") is True)
    check("and the enrollment is active",
          enrollment_state(pending_consent["enrollment"])[0] == "active")
    check("consenting again reports that there was nothing pending",
          store.record_consent_and_activate(pending_consent["auth"], granted_by="student") is False,
          "returning True here would claim an acceptance the database did not make")

    # --- the minor gate, through the application's own function -------------------------
    minor_auth = str(uuid.uuid4())
    minor = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name, is_minor) "
        "values (%s,'student','active','Minor Student',true) returning id", (minor_auth,))[0][0])
    minor_enrollment = str(owner_sql(
        "insert into education.edu_enrollment (teacher_member_id, student_member_id, status) "
        "values (%s,%s,'invited') returning id",
        (member_of(TEACHER_A, "teacher"), minor))[0][0])
    refused = False
    try:
        store.record_consent_and_activate(minor_auth, granted_by="student")
    except Exception as exc:                                      # noqa: BLE001
        refused = "minor" in str(exc).lower() or "D13" in str(exc)
    check("a minor cannot be activated through the application either", refused,
          "migration 018 must refuse this, and the refusal must name why")
    check("and the minor's enrollment is still inactive",
          enrollment_state(minor_enrollment)[0] == "invited")

    # --- what the student can now see about their relationships ------------------------
    viewer = new_student("Reads Relationships", consented=True)
    rows = store.my_relationships(viewer["auth"])
    mine = [r for r in rows if str(r.get("id")) == viewer["enrollment"]]
    check("a student can see the relationship they are in", len(mine) == 1, f"rows={len(rows)}")
    if mine:
        row = mine[0]
        check("it is reported from the student's own side", row.get("i_am") == "student",
              f"i_am={row.get('i_am')}")
        check("it names the teacher", bool(row.get("counterparty")),
              f"counterparty={row.get('counterparty')!r}")
        check("a live consent reads as live", row.get("consent_live") is True)
        store.revoke_consent(viewer["auth"])
        after = [r for r in store.my_relationships(viewer["auth"])
                 if str(r.get("id")) == viewer["enrollment"]]
        # Separate "the row changed" from "the function or a policy hid it": compare what
        # my_relationships returns against what the owner can see in the table.
        all_back = store.my_relationships(viewer["auth"])
        truth = owner_sql(
            "select e.status, e.ended_by, c.revoked_at, m.status as member_status "
            "  from education.edu_enrollment e "
            "  join education.edu_member m on m.id = e.student_member_id "
            "  left join education.edu_consent c on c.id = e.consent_id "
            " where e.id = %s", (viewer["enrollment"],))
        detail = (f"rows_back={len(after)} all_rows={len(all_back)} "
                  f"returned={[(str(r.get('id'))[:8], r.get('status'), r.get('consent_live')) for r in all_back]} "
                  f"wanted={viewer['enrollment'][:8]} db_truth={truth}"
                  + (f" status={after[0].get('status')!r}"
                     f" consent_revoked_at={after[0].get('consent_revoked_at')!r}"
                     f" consent_live={after[0].get('consent_live')!r}" if after else ""))
        check("after withdrawal it no longer reads as live",
              bool(after) and after[0].get("consent_live") is False, detail)
        # The student must keep sight of the relationship they ended...
        check("the student can still see that the relationship ended",
              bool(after) and after[0].get("status") == "revoked",
              f"status={after[0].get('status')!r}" if after else "no row returned")
        # ...while the teacher's own details stop being readable. That is the access loss,
        # and it must not be undone to restore visibility.
        check("but the teacher's details are no longer shared with them",
              bool(after) and after[0].get("counterparty_known") is False
              and not after[0].get("counterparty"),
              f"counterparty={after[0].get('counterparty')!r} "
              f"known={after[0].get('counterparty_known')!r}" if after else "no row")
        check("and the ended relationship cannot be read as an active enrollment",
              bool(after) and after[0].get("status") != "active"
              and after[0].get("consent_live") is not True)

    print()
    if failures:
        print(f"RELATIONSHIP STORE: {len(failures)} FAILURE(S)")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("RELATIONSHIP STORE: ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
