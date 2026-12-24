#!/usr/bin/env python3
"""Practice programs: built once, scheduled, assigned to many students, edited safely.

The requirement driving this: a teacher with 30 students must not recreate the same practice
program 30 times. Asserted here against the real database and the real policies, by actually
scheduling a two-session weekly program to 30 students over three weeks and counting what got
written.

Also covered: daily and weekly cadences, per-day scheduling, copying a week forward, cloning for an
individual student, editing future occurrences without touching history, and the fact that a
student never sees a program -- only the assignments generated from it.

    python edu/tests/run_programs_and_scheduling.py
"""

from __future__ import annotations

import logging
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_programs_test"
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
STUDENT = "33333333-3333-4333-8333-333333333333"
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []
made: dict[str, list[str]] = {"programs": [], "members": [], "consents": []}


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


def make_class_of(n: int) -> list[str]:
    """n fictional students, enrolled and consented, created with owner privileges."""
    teacher_member = owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (TEACHER,))[0][0]
    members = []
    for i in range(n):
        auth = str(uuid.uuid4())
        row = owner_sql(
            "insert into education.edu_member (auth_user_id, role, status, display_name) "
            "values (%s,'student','active',%s) returning id",
            (auth, f"Class Student {i + 1:02d}"))
        member = str(row[0][0])
        consent = str(uuid.uuid4())
        owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
                  "granted_at) values (%s,%s,'student_self','student',now())", (consent, member))
        owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, "
                  "status, accepted_at, consent_id) values (%s,%s,'active',now(),%s)",
                  (teacher_member, member, consent))
        made["members"].append(member)
        made["consents"].append(consent)
        members.append(member)
    return members


def main() -> int:
    # --- build the program ONCE ----------------------------------------------------
    program_id = store.create_program(
        TEACHER, name="Winter term — bossa fundamentals",
        description="Two sessions a week", cadence="weekly")
    made["programs"].append(program_id)

    tuesday = store.add_program_session(
        TEACHER, program_id, title="Tuesday — keys", objective="Even eighths in every key",
        total_minutes=21, weekday=1, order_index=0)
    store.add_program_step(TEACHER, tuesday, activity_kind="key_cycling",
                           settings={"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110,
                                     "bars": 32, "beats_per_bar": 4},
                           requirements={"required_keys": ["C", "F", "Bb"], "passes": 3,
                                         "minutes": 21}, order_index=0)
    friday = store.add_program_session(
        TEACHER, program_id, title="Friday — melody and coaching",
        objective="Phrase the head", total_minutes=25, weekday=4, order_index=1)
    store.add_program_step(TEACHER, friday, activity_kind="practice_melody",
                           settings={"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 100},
                           requirements={"minutes": 10}, order_index=0)
    store.add_program_step(TEACHER, friday, activity_kind="song_aware_coaching",
                           settings={"song": "Blue Bossa", "key": "Cm"},
                           requirements={"minutes": 15}, order_index=1)

    sessions = store.program_sessions(TEACHER, program_id)
    check("a program is built once, with sessions and steps",
          len(sessions) == 2 and [len(s["steps"]) for s in sessions] == [1, 2],
          f"{len(sessions)} sessions, steps {[len(s['steps']) for s in sessions]}")

    # --- schedule it to 30 students over 3 weeks -------------------------------------
    class_members = make_class_of(30)
    monday = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    # schedule_program returns a dict, not a list: {schedule_id, assignment_ids, ...}.
    # Treating it as a list made len() count five DICT KEYS and report "5 assignments", and
    # handed a dict to psycopg2 on the next query. This runner predates the change of return
    # type and was the only caller left behind -- the UI, edu_store and the newer runners all
    # read ["assignment_ids"] already. Unpacked once here so every later use stays valid.
    scheduled = store.schedule_program(
        TEACHER, program_id, student_member_ids=class_members,
        starts_on=monday.isoformat(), occurrences=3)
    created = scheduled["assignment_ids"]

    check("scheduling creates one assignment per session per week, not one per student",
          len(created) == 6,
          f"{len(created)} assignments for 2 sessions x 3 weeks x 30 students")

    targets = owner_sql(
        "select count(*) from education.edu_assignment_target where assignment_id = any(%s::uuid[])",
        (created,))[0][0]
    check("every student is targeted by every occurrence", targets == 180,
          f"{targets} targets (6 assignments x 30 students)")

    steps_written = owner_sql(
        "select count(*) from education.edu_assignment_step where assignment_id = any(%s::uuid[])",
        (created,))[0][0]
    check("the steps came from the program, not from retyping", steps_written == 9,
          f"{steps_written} steps (3 per week x 3 weeks)")

    # --- the days are right ------------------------------------------------------------
    due_days = sorted({d.weekday() for (d,) in owner_sql(
        "select due_at::date from education.edu_assignment where id = any(%s::uuid[])", (created,))})
    check("sessions land on the weekdays the program asked for", due_days == [1, 4],
          f"weekdays {due_days} (Tuesday=1, Friday=4)")

    weeks = sorted({d.isocalendar()[1] for (d,) in owner_sql(
        "select due_at::date from education.edu_assignment where id = any(%s::uuid[])", (created,))})
    check("three distinct weeks were scheduled", len(weeks) == 3, f"weeks {weeks}")

    # --- a student sees the work, never the program ---------------------------------------
    student_member = class_members[0]
    student_auth = owner_sql(
        "select auth_user_id from education.edu_member where id = %s", (student_member,))[0][0]
    visible = store.student_assignments(str(student_auth))
    check("a student sees the generated assignments", len(visible) == 6,
          f"{len(visible)} assignment(s)")
    with store.as_account(str(student_auth)) as cur:
        cur.execute("select count(*) as n from edu_program")
        programs_visible = cur.fetchone()["n"]
    check("a student cannot see the program itself", programs_visible == 0,
          f"{programs_visible} program(s) visible to a student")

    # --- copy a week forward ------------------------------------------------------------
    later_result = store.schedule_program(
        TEACHER, program_id, student_member_ids=class_members,
        starts_on=(monday + timedelta(days=28)).isoformat(), occurrences=1)
    later = later_result["assignment_ids"]
    check("a later week is scheduled by re-running the same program", len(later) == 2,
          f"{len(later)} further assignment(s)")

    # --- individualise without rebuilding ---------------------------------------------
    clone_id = store.clone_program(TEACHER, program_id, name="Winter term — slower variant")
    made["programs"].append(clone_id)
    cloned = store.program_sessions(TEACHER, clone_id)
    check("cloning a program copies its sessions and steps",
          len(cloned) == 2 and [len(s["steps"]) for s in cloned] == [1, 2],
          f"{len(cloned)} sessions, steps {[len(s['steps']) for s in cloned]}")
    check("the clone is a separate program", clone_id != program_id)

    # --- editing the future must not touch history --------------------------------------
    past_result = store.schedule_program(
        TEACHER, program_id, student_member_ids=[student_member],
        starts_on=(monday - timedelta(days=28)).isoformat(), occurrences=1)
    past = past_result["assignment_ids"]
    owner_sql("update education.edu_assignment set due_at = now() - interval '7 days' "
              "where id = any(%s::uuid[])", (past,))
    future_before = store.program_assignments(TEACHER, program_id, only_future=True)
    archived = store.archive_future_program_assignments(TEACHER, program_id)
    still_live_past = owner_sql(
        "select count(*) from education.edu_assignment "
        "where id = any(%s::uuid[]) and archived_at is null", (past,))[0][0]
    check("archiving future occurrences leaves history alone",
          archived == len(future_before) and still_live_past == len(past),
          f"archived {archived} future, {still_live_past}/{len(past)} past untouched")

    all_for_program = store.program_assignments(TEACHER, program_id)
    check("the historical record is still readable after an edit",
          len(all_for_program) >= len(past), f"{len(all_for_program)} assignment(s) on record")

    # --- reporting keeps the levels apart -------------------------------------------
    first_assignment = created[0]
    step = store.assignment_steps(str(student_auth), first_assignment)[0]
    attempt = store.start_or_resume_attempt(str(student_auth), first_assignment, str(step["id"]))
    store.record_automatic_evidence(
        str(student_auth), assignment_id=first_assignment, step_id=str(step["id"]),
        attempt_id=str(attempt["id"]), source="audio_pass_finished",
        source_ref="audio_ended::report-1",
        metrics={"credited_seconds": 70}, credited_seconds_delta=70)
    store.record_self_report(
        str(student_auth), assignment_id=first_assignment, step_id=str(step["id"]),
        minutes=25, note="felt better today")

    summary = store.progress_summary(TEACHER, student_member, days=90)
    levels = summary["evidence_by_level"]
    check("a report separates automatic from self-reported evidence",
          levels.get("auto_tracked") == 1 and levels.get("self_reported") == 1,
          str(levels))
    check("app-measured time is reported on its own, not added to self-reported minutes",
          summary["app_measured_seconds"] == 70
          and "not added together" in summary["note"],
          f"{summary['app_measured_seconds']}s app-measured, 25 min self-reported, kept apart")
    check("no recording, AI or teacher-review evidence is invented",
          not {"recording_submitted", "ai_analyzed", "teacher_reviewed"} & set(levels),
          f"levels present: {sorted(levels)}")

    report = store.class_report(TEACHER, days=90)
    check("a class report covers every active student once",
          len(report) == len(class_members)
          and len({r["student_member_id"] for r in report}) == len(report),
          f"{len(report)} row(s) for {len(class_members)} students")

    unauthorized = store.progress_summary(
        "22222222-2222-4222-8222-222222222222", student_member, days=90)
    check("an unauthorized teacher gets an empty report, not another teacher's student",
          not unauthorized["evidence_by_level"] and unauthorized["app_measured_seconds"] == 0,
          str(unauthorized["evidence_by_level"]))

    # --- another teacher's program is invisible --------------------------------------
    other = store.teacher_programs("22222222-2222-4222-8222-222222222222")
    check("another teacher sees none of these programs", not other,
          f"{len(other)} program(s) visible to Teacher B")

    return 0 if not failures else 1


def cleanup() -> None:
    programs = made["programs"]
    if programs:
        rows = owner_sql(
            "select a.id from education.edu_assignment a "
            "join education.edu_program_session s on s.id = a.program_session_id "
            "where s.program_id = any(%s::uuid[])", (programs,))
        assignments = [str(r[0]) for r in rows]
        if assignments:
            for table in ("edu_evidence", "edu_attempt", "edu_assignment_target",
                          "edu_assignment_step"):
                owner_sql(f"delete from education.{table} where assignment_id = any(%s::uuid[])",
                          (assignments,))
            owner_sql("delete from education.edu_assignment where id = any(%s::uuid[])",
                      (assignments,))
        owner_sql("delete from education.edu_program where id = any(%s::uuid[])", (programs,))
    if made["members"]:
        owner_sql("delete from education.edu_enrollment where student_member_id = any(%s::uuid[])",
                  (made["members"],))
    if made["consents"]:
        owner_sql("delete from education.edu_consent where id = any(%s::uuid[])",
                  (made["consents"],))
    if made["members"]:
        owner_sql("delete from education.edu_member where id = any(%s::uuid[])", (made["members"],))
    store.close_pool()


if __name__ == "__main__":
    try:
        code = main()
    finally:
        cleanup()
        print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    sys.exit(code)
