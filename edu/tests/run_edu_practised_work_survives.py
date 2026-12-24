#!/usr/bin/env python3
"""A student's practised work must survive a teacher cancelling or personalising a schedule.

Authorized as a narrowly scoped verification addition on 2026-12-22, for two corrections already
made:

  * ``cancel_schedule`` archived every assignment due in the future, whether or not the student had
    already worked on it. Found by the worked example.
  * ``detach_student_from_future`` removed a student from every future assignment of a program, with
    the same gap. Found by reading, immediately after the first.

Both now exclude assignments that already hold evidence from that student. The four conditions the
owner asked to see, for each function:

  1. future assignments WITHOUT evidence are detached or archived as before;
  2. future assignments WITH that student's practice remain accessible TO THE STUDENT;
  3. the evidence itself is unchanged;
  4. other students' assignments are unaffected.

Condition 2 is checked through the student's own account, not the teacher's. That is the claim that
matters -- "the row still exists" is not the same as "the student can still see their session" -- and
the defect was precisely that the session vanished from the person who had done the work.

Run as:  python edu/tests/run_edu_practised_work_survives.py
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

APP_NAME = "edu_practised_work"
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

TEACHER = "11111111-1111-4111-8111-111111111111"
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []
made: dict[str, list[str]] = {"members": [], "consents": [], "programs": []}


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


def teacher_member() -> str:
    return str(owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (TEACHER,))[0][0])


def make_student(label: str) -> tuple[str, str]:
    """Returns (member_id, auth_user_id) for a fictional adult, enrolled and consented."""
    auth = str(uuid.uuid4())
    member = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active',%s) returning id", (auth, label))[0][0])
    consent = str(uuid.uuid4())
    owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
              "granted_at) values (%s,%s,'student_self','student',now())", (consent, member))
    owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
              "accepted_at, consent_id) values (%s,%s,'active',now(),%s)",
              (teacher_member(), member, consent))
    made["members"].append(member)
    made["consents"].append(consent)
    return member, auth


def build_program(name: str) -> str:
    program_id = store.create_program(
        TEACHER, name=name, description="three weekly sessions", cadence="weekly")
    made["programs"].append(program_id)
    session_id = store.add_program_session(
        TEACHER, program_id, title="Session", objective="Practise", total_minutes=60,
        order_index=0)
    store.add_program_step(
        TEACHER, session_id, activity_kind="backing_track",
        settings={"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110},
        requirements={"minutes": 60}, order_index=0, minutes=60)
    return program_id


def bank_practice(assignment_id: str, student_member: str) -> str:
    """One measured pass against a FUTURE assignment -- the case both defects mishandled."""
    step = owner_sql(
        "select id from education.edu_assignment_step where assignment_id = %s order by order_index "
        "limit 1", (assignment_id,))[0][0]
    ref = f"survives-{uuid.uuid4().hex[:8]}"
    owner_sql(
        "insert into education.edu_evidence (assignment_id, step_id, student_member_id, level, "
        "source, source_ref, metrics) "
        "values (%s,%s,%s,'auto_tracked','audio_pass_finished',%s,%s)",
        (assignment_id, str(step), student_member, ref,
         json.dumps({"credited_seconds": 1800, "means": "accompaniment reached the end of a pass"})))
    return ref


def student_sees(auth_user_id: str, assignment_id: str) -> bool:
    """Through the STUDENT's own account and the real query their day view uses."""
    due = owner_sql("select due_at::date from education.edu_assignment where id = %s",
                    (assignment_id,))[0][0]
    seen = store.student_day_assignments(auth_user_id, day=due.isoformat())
    return any(str(a["id"]) == str(assignment_id) for a in seen)


def main() -> int:
    practised_student, practised_auth = make_student("Practised Student")
    other_student, other_auth = make_student("Untouched Student")
    monday = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)

    # =====================================================================================
    # detach_student_from_future -- the personalisation half
    # =====================================================================================
    program_id = build_program("Shared program, personalised")
    result = store.schedule_program(
        TEACHER, program_id, student_member_ids=[practised_student, other_student],
        starts_on=monday.isoformat(), occurrences=3)
    ids = result["assignment_ids"]
    check("three future assignments were scheduled for two students", len(ids) == 3,
          f"{len(ids)} assignments")
    if len(ids) != 3:
        return _report()

    practised_assignment, *untouched_assignments = ids
    ref = bank_practice(practised_assignment, practised_student)

    check("PRECONDITION: the student can see the session they practised",
          student_sees(practised_auth, practised_assignment), "")

    detached = store.detach_student_from_future(TEACHER, program_id, practised_student)

    # (1) the ones with no evidence are detached as before
    check("detach: assignments with no practice ARE detached",
          detached == len(untouched_assignments),
          f"{detached} detached, {len(untouched_assignments)} expected")
    for assignment_id in untouched_assignments:
        targets = owner_sql(
            "select count(*) from education.edu_assignment_target where assignment_id = %s "
            "and student_member_id = %s", (assignment_id, practised_student))[0][0]
        check(f"detach: no longer targeted by the unpractised assignment {assignment_id[:8]}",
              targets == 0, f"{targets} target rows")

    # (2) the practised one stays visible to the student
    kept = owner_sql(
        "select count(*) from education.edu_assignment_target where assignment_id = %s "
        "and student_member_id = %s", (practised_assignment, practised_student))[0][0]
    check("detach: the practised assignment is still targeted at that student", kept == 1,
          f"{kept} target rows")
    check("detach: and the student can still SEE it in their own day view",
          student_sees(practised_auth, practised_assignment),
          "this is the claim that matters -- a surviving row the student cannot see is no use")

    # (3) the evidence is unchanged
    evidence = owner_sql(
        "select level, source, metrics from education.edu_evidence where source_ref = %s", (ref,))
    check("detach: the evidence row is unchanged", len(evidence) == 1
          and evidence[0][0] == "auto_tracked" and evidence[0][2]["credited_seconds"] == 1800,
          f"{evidence}")

    # (4) the other student is untouched
    others = owner_sql(
        "select count(*) from education.edu_assignment_target where assignment_id = any(%s::uuid[]) "
        "and student_member_id = %s", (ids, other_student))[0][0]
    check("detach: the other student keeps every one of their assignments", others == 3,
          f"{others} of 3 target rows")
    check("detach: and can still see the one the first student practised",
          student_sees(other_auth, practised_assignment), "")

    # =====================================================================================
    # cancel_schedule -- the same four conditions
    # =====================================================================================
    program2 = build_program("Shared program, cancelled")
    result2 = store.schedule_program(
        TEACHER, program2, student_member_ids=[practised_student, other_student],
        starts_on=monday.isoformat(), occurrences=3)
    ids2 = result2["assignment_ids"]
    practised2, *unpractised2 = ids2
    ref2 = bank_practice(practised2, practised_student)

    archived = store.cancel_schedule(TEACHER, result2["schedule_id"])

    # (1) unpractised future assignments are archived as before
    check("cancel: assignments with no practice ARE archived",
          archived == len(unpractised2), f"{archived} archived, {len(unpractised2)} expected")
    for assignment_id in unpractised2:
        stamp = owner_sql("select archived_at from education.edu_assignment where id = %s",
                          (assignment_id,))[0][0]
        check(f"cancel: unpractised assignment {assignment_id[:8]} is archived",
              stamp is not None, f"archived_at={stamp}")

    # (2) the practised one is not
    stamp = owner_sql("select archived_at from education.edu_assignment where id = %s",
                      (practised2,))[0][0]
    check("cancel: the practised assignment is NOT archived", stamp is None,
          f"archived_at={stamp}")
    check("cancel: and the student can still see it", student_sees(practised_auth, practised2), "")

    # (3) evidence unchanged
    evidence2 = owner_sql(
        "select level, metrics from education.edu_evidence where source_ref = %s", (ref2,))
    check("cancel: the evidence row is unchanged", len(evidence2) == 1
          and evidence2[0][1]["credited_seconds"] == 1800, f"{evidence2}")

    # (4) the other student: their copies of the archived ones go, the practised one stays
    #     (the assignment is shared, so sparing it spares it for everybody -- which is correct:
    #      archiving is per-assignment, not per-student, and the alternative would be to withdraw
    #      a session from one student and not another on the same row)
    still_live = owner_sql(
        "select count(*) from education.edu_assignment where id = any(%s::uuid[]) "
        "and archived_at is null", (ids2,))[0][0]
    check("cancel: exactly the practised assignment survives for the shared cohort",
          still_live == 1, f"{still_live} live assignment(s) of {len(ids2)}")
    check("cancel: the other student can still see the surviving session",
          student_sees(other_auth, practised2), "")

    # And nothing anywhere was deleted.
    total = owner_sql(
        "select count(*) from education.edu_assignment where id = any(%s::uuid[])",
        (ids + ids2,))[0][0]
    check("neither function deleted an assignment", total == len(ids) + len(ids2),
          f"{total} of {len(ids) + len(ids2)} still on record")

    return _report()


def cleanup() -> None:
    """Remove only what this runner created."""
    try:
        if made["programs"]:
            owner_sql("delete from education.edu_evidence where student_member_id = any(%s::uuid[])",
                      (made["members"],))
            owner_sql(
                "delete from education.edu_assignment a using education.edu_program_schedule s "
                "where a.schedule_id = s.id and s.program_id = any(%s::uuid[])",
                (made["programs"],))
            owner_sql("delete from education.edu_program_schedule where program_id = any(%s::uuid[])",
                      (made["programs"],))
            owner_sql("delete from education.edu_program where id = any(%s::uuid[])",
                      (made["programs"],))
        if made["members"]:
            owner_sql("delete from education.edu_enrollment "
                      "where student_member_id = any(%s::uuid[])", (made["members"],))
        if made["consents"]:
            owner_sql("delete from education.edu_consent where id = any(%s::uuid[])",
                      (made["consents"],))
        if made["members"]:
            owner_sql("delete from education.edu_member where id = any(%s::uuid[])",
                      (made["members"],))
    finally:
        store.close_pool()


def _report() -> int:
    print()
    for f in failures:
        print(f"  FAIL  {f}")
    print(f"\nPRACTISED WORK SURVIVES: {len(failures)} FAILURE(S)" if failures
          else "\nPRACTISED WORK SURVIVES: ALL CHECKS PASSED")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        try:
            cleanup()
        except Exception as exc:                               # noqa: BLE001
            print(f"  cleanup: {exc}")
    sys.exit(code)
