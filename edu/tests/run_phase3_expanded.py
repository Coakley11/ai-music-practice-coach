#!/usr/bin/env python3
"""The expanded Phase 3 brief, against the real database and the real policies.

Covers what pure-Python tests cannot: that the new tables are actually reachable by the people who
should reach them and nobody else, that a saved template is storable and re-openable, that a
recurring Monday/Wednesday/Friday schedule generates what it should, that personalising a program
for one student leaves the other students' assignments exactly as issued, that notifications
deduplicate, that curriculum goals are teacher-written and student-readable, and that the
dashboard's minutes come out of the database the way edu_minutes computes them.

    python edu/tests/run_phase3_expanded.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_phase3_test"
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

import edu_minutes as minutes  # noqa: E402
import edu_routine_generator as gen  # noqa: E402
import edu_store as store  # noqa: E402
import edu_templates as templates  # noqa: E402

TEACHER = "11111111-1111-4111-8111-111111111111"
OTHER_TEACHER = "22222222-2222-4222-8222-222222222222"
STUDENT = "33333333-3333-4333-8333-333333333333"
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []
made: dict[str, list[str]] = {"programs": [], "members": [], "consents": [], "goals": []}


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


def member_of(auth_user_id: str, role: str) -> str:
    rows = owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = %s",
        (auth_user_id, role))
    return str(rows[0][0]) if rows else ""


def make_students(n: int) -> list[str]:
    teacher_member = member_of(TEACHER, "teacher")
    members = []
    for i in range(n):
        row = owner_sql(
            "insert into education.edu_member (auth_user_id, role, status, display_name) "
            "values (%s,'student','active',%s) returning id",
            (str(uuid.uuid4()), f"P3 Student {i + 1:02d}"))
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
    # ======================================================================================
    # 1. Save a generated routine as a template, and reopen it
    # ======================================================================================
    routine = gen.generate(total_minutes=90, level="intermediate", genre="Jazz",
                           instrument="Alto Saxophone", focuses=("improvisation", "harmony"))
    payload = templates.routine_to_program_payload(
        routine, is_template=True, source_template="intermediate_jazz")
    template_id = store.save_routine(TEACHER, payload)
    made["programs"].append(template_id)

    saved = store.teacher_programs(TEACHER, templates_only=True)
    mine = [p for p in saved if str(p["id"]) == template_id]
    check("a generated routine saves as a reusable template",
          len(mine) == 1 and mine[0]["is_template"] is True,
          f"{len(saved)} templates visible, source={mine[0]['source_template'] if mine else '-'}")

    check("a saved template remembers how it was generated",
          bool(mine) and mine[0]["level"] == "intermediate"
          and mine[0]["instrument"] == "Alto Saxophone" and mine[0]["genre"] == "Jazz",
          f"level/instrument/genre = {mine[0]['level'] if mine else '-'}/"
          f"{mine[0]['instrument'] if mine else '-'}/{mine[0]['genre'] if mine else '-'}")

    sessions = store.program_sessions(TEACHER, template_id)
    steps = sessions[0]["steps"] if sessions else []
    check("every generated step stores its own duration",
          len(steps) == len(routine.steps)
          and sum(int(s["minutes"]) for s in steps) == 90,
          f"{len(steps)} steps summing to {sum(int(s['minutes']) for s in steps)} minutes")

    reopened = templates.routine_from_steps(
        sessions[0]["title"], steps, total_minutes=90, level="intermediate")
    check("a stored template reopens as the same editable routine",
          reopened.allocated_minutes == 90
          and [s.activity_kind for s in reopened.steps] == [s.activity_kind for s in routine.steps],
          f"{reopened.allocated_minutes} minutes, {len(reopened.steps)} steps")

    # A template is still private to its owner.
    check("another teacher cannot see this teacher's template",
          not [p for p in store.teacher_programs(OTHER_TEACHER) if str(p["id"]) == template_id])

    # ======================================================================================
    # 2. The owner's Monday / Wednesday / Friday schedule
    # ======================================================================================
    students = make_students(4)
    program_id = store.save_routine(TEACHER, templates.routine_to_program_payload(
        templates.get("intermediate_jazz").instantiate(total_minutes=90)))
    made["programs"].append(program_id)

    next_monday = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    scheduled = store.schedule_program(
        TEACHER, program_id, student_member_ids=students,
        starts_on=next_monday.isoformat(), occurrences=2, weekdays=[0, 2, 4])

    check("the same routine on Monday, Wednesday and Friday for two weeks is six assignments",
          len(scheduled["assignment_ids"]) == 6,
          f"{len(scheduled['assignment_ids'])} assignments for 1 session x 3 days x 2 weeks")

    due_days = owner_sql(
        "select distinct extract(dow from due_at at time zone 'UTC')::int "
        "from education.edu_assignment where id = any(%s::uuid[]) order by 1",
        (scheduled["assignment_ids"],))
    # Postgres dow: Sunday 0 .. Saturday 6, so Monday/Wednesday/Friday are 1/3/5.
    check("they land on the requested weekdays",
          sorted(int(r[0]) for r in due_days) == [1, 3, 5],
          f"dow values {sorted(int(r[0]) for r in due_days)}")

    targets = owner_sql(
        "select count(*) from education.edu_assignment_target "
        "where assignment_id = any(%s::uuid[])", (scheduled["assignment_ids"],))[0][0]
    check("every student is targeted on every day", targets == 24,
          f"{targets} targets for 4 students x 6 assignments")

    check("the scheduling run is persisted so a later edit can find it",
          len(store.program_schedules(TEACHER, program_id)) == 1
          and str(store.program_schedules(TEACHER, program_id)[0]["id"])
              == scheduled["schedule_id"])

    # A date range produces the same thing as an occurrence count.
    ranged = store.schedule_program(
        TEACHER, program_id, student_member_ids=students[:1],
        starts_on=next_monday.isoformat(),
        ends_on=(next_monday + timedelta(days=13)).isoformat(), weekdays=[0, 2, 4])
    check("an end date produces the same span as an occurrence count",
          len(ranged["assignment_ids"]) == 6,
          f"{len(ranged['assignment_ids'])} assignments between two dates")
    store.cancel_schedule(TEACHER, ranged["schedule_id"])

    # ======================================================================================
    # 3. Personalising for one student must not disturb the others
    # ======================================================================================
    before = {
        s: owner_sql(
            "select count(*) from education.edu_assignment_target t "
            "join education.edu_assignment a on a.id = t.assignment_id "
            "where t.student_member_id = %s and a.id = any(%s::uuid[])",
            (s, scheduled["assignment_ids"]))[0][0]
        for s in students
    }
    personal = store.personalise_program_for_student(
        TEACHER, program_id, student_member_id=students[0],
        starts_on=next_monday.isoformat(), occurrences=2, weekdays=[0, 2, 4])
    made["programs"].append(personal["program_id"])

    after = {
        s: owner_sql(
            "select count(*) from education.edu_assignment_target t "
            "join education.edu_assignment a on a.id = t.assignment_id "
            "where t.student_member_id = %s and a.id = any(%s::uuid[])",
            (s, scheduled["assignment_ids"]))[0][0]
        for s in students
    }
    check("personalising removes only that student from the shared program's future work",
          after[students[0]] == 0 and all(after[s] == before[s] for s in students[1:]),
          f"before {list(before.values())} -> after {list(after.values())}")

    # Detail spelled out: this check carried none, so when it failed the verdict said only
    # that it failed and three runs went by without anyone able to see which of the two
    # columns was wrong.
    marking = owner_sql(
        "select personalised_for, cloned_from from education.edu_program where id = %s",
        (personal["program_id"],))[0]
    # Compared as STRINGS on both sides. The diagnostic showed identical values failing:
    #   got ("09bfc911-...", "9dba21c2-...")  expected (UUID("09bfc911-..."), UUID("9dba..."))
    # This cursor returns uuid columns as text, so the assertion was comparing types rather
    # than values and had nothing to say about the product. It was right to wait for the
    # detail rather than change edu_store on a guess.
    marking = tuple(str(v) for v in marking)
    want_marking = (str(students[0]), str(program_id))
    check("the personalised copy is marked as belonging to that student",
          marking == want_marking,
          f"personalised_for/cloned_from = {marking}, expected {want_marking}")

    check("the personalised student still has their own schedule",
          len(personal["schedule"]["assignment_ids"]) == 6,
          f"{len(personal['schedule']['assignment_ids'])} personal assignments")

    # ======================================================================================
    # 4. Lesson mode is not homework
    # ======================================================================================
    lesson_id = store.create_assignment(
        TEACHER, title="Thursday lesson — worked on the bridge", total_minutes=45,
        due_at=f"{date.today().isoformat()}T23:59:59+00:00",
        steps=[{"activity_kind": "song_aware_coaching", "settings": {"song": "Blue Bossa"},
                "requirements": {"minutes": 45}, "minutes": 45}],
        student_member_ids=[students[1]], scope="lesson")
    check("a lesson assignment is stored with lesson scope",
          owner_sql("select scope from education.edu_assignment where id = %s",
                    (lesson_id,))[0][0] == "lesson")

    homework_minutes = store.assigned_minutes_by_day(
        TEACHER, student_member_id=students[1], scope="homework")
    lesson_minutes = store.assigned_minutes_by_day(
        TEACHER, student_member_id=students[1], scope="lesson")
    check("lesson time is excluded from the homework target",
          sum(lesson_minutes.values()) == 45
          and date.today() not in homework_minutes or
          homework_minutes.get(date.today(), 0) == 0,
          f"homework {sum(homework_minutes.values())} / lesson {sum(lesson_minutes.values())}")

    # ======================================================================================
    # 5. Evidence rows feed the rollups, with scope carried through
    # ======================================================================================
    first_assignment = scheduled["assignment_ids"][0]
    step_row = owner_sql(
        "select id from education.edu_assignment_step where assignment_id = %s order by order_index",
        (first_assignment,))[0][0]
    student_member = students[1]
    attempt = owner_sql(
        "insert into education.edu_attempt (assignment_id, step_id, student_member_id, state) "
        "values (%s,%s,%s,'in_progress') returning id",
        (first_assignment, step_row, student_member))[0][0]
    owner_sql(
        "insert into education.edu_evidence (assignment_id, step_id, student_member_id, attempt_id, "
        "level, source, source_ref, metrics) "
        "values (%s,%s,%s,%s,'auto_tracked','audio_pass_finished','p3-pass-1',%s)",
        (first_assignment, step_row, student_member, attempt,
         json.dumps({"credited_seconds": 1200})))
    owner_sql(
        "insert into education.edu_evidence (assignment_id, step_id, student_member_id, "
        "level, source, source_ref, metrics) "
        "values (%s,%s,%s,'self_reported','practice_log','p3-report-1',%s)",
        (first_assignment, step_row, student_member, json.dumps({"minutes": 20})))

    rows = store.evidence_rows_for_period(TEACHER, student_member_id=student_member)
    check("the teacher reads evidence for their own assignment", len(rows) >= 2,
          f"{len(rows)} rows")
    check("the assignment's scope travels with the evidence row",
          all("scope" in r for r in rows))
    # The dashboard drill-down reads both of these off the evidence row; without them the status
    # line would silently always read "Complete".
    check("the completion rule and assignment title travel with it too",
          all("completion_rule" in r and "assignment_title" in r for r in rows),
          f"keys: {sorted(rows[0]) if rows else '-'}")

    result = minutes.reconcile(rows)
    check("20 measured minutes plus 20 reported for the same step is credited as 20, not 40",
          result.measured == 20 and result.reported == 20 and result.credited == 20,
          f"measured {result.measured}, reported {result.reported}, "
          f"credited {result.credited}, overlap removed {result.overlap_removed}")

    # ======================================================================================
    # 6. Notifications
    # ======================================================================================
    teacher_member = member_of(TEACHER, "teacher")
    key = f"completed:{first_assignment}:{student_member}"
    first = store.notify(TEACHER, member_id=teacher_member, kind="assignment_completed",
                         assignment_id=first_assignment, about_member_id=student_member,
                         body="P3 Student 02 completed Monday's routine", dedupe_key=key)
    again = store.notify(TEACHER, member_id=teacher_member, kind="assignment_completed",
                         assignment_id=first_assignment, about_member_id=student_member,
                         body="P3 Student 02 completed Monday's routine", dedupe_key=key)
    check("a keyed notification queues once and a replayed rerun does not queue it twice",
          first is True and again is False, f"first={first}, replay={again}")

    # The defect 011 fixes: 009's blanket index let a member receive exactly one assignment-less
    # notification ever, so a schedule changed twice would be told once and never again.
    one = store.notify(TEACHER, member_id=teacher_member, kind="schedule_changed",
                       body="P3 Student rescheduled to Tuesday")
    two = store.notify(TEACHER, member_id=teacher_member, kind="schedule_changed",
                       body="P3 Student rescheduled again to Thursday")
    check("an unkeyed notification repeats, because a second change is a second piece of news",
          one is True and two is True, f"first={one}, second={two}")

    unread = store.unread_notification_count(TEACHER, role="teacher")
    check("the teacher sees it as unread", unread >= 1, f"{unread} unread")

    notifications = store.my_notifications(TEACHER, role="teacher", unread_only=True)
    store.mark_notification_read(TEACHER, str(notifications[0]["id"]))
    check("dismissing it clears the unread count",
          store.unread_notification_count(TEACHER, role="teacher") == unread - 1)

    check("a student cannot read a notification addressed to the teacher",
          not [n for n in store.my_notifications(STUDENT, role="student")
               if str(n["member_id"]) == teacher_member])

    # ======================================================================================
    # 7. Curriculum goals
    # ======================================================================================
    goal_id = store.create_goal(
        TEACHER, student_member_id=student_member,
        title="Improvise through Autumn Leaves in all twelve keys",
        skill_area="improvisation", target_level="advanced")
    made["goals"].append(goal_id)
    check("a teacher sets a long-term goal for an enrolled student",
          len(store.goals_for_student(TEACHER, student_member)) == 1)

    student_auth = owner_sql("select auth_user_id from education.edu_member where id = %s",
                             (student_member,))[0][0]
    student_view = store.goals_for_student(str(student_auth))
    check("the student can read their own goal", len(student_view) == 1,
          f"{len(student_view)} goals visible to the student")

    # The student must not be able to declare it achieved; it is the teacher's judgment.
    try:
        store.set_goal_status(str(student_auth), goal_id, status="achieved",
                              evidence_note="I think I did it")
        student_closed = True
    except Exception:
        student_closed = False
    status_now = owner_sql("select status from education.edu_curriculum_goal where id = %s",
                           (goal_id,))[0][0]
    check("a student cannot mark their own goal achieved",
          not student_closed and status_now == "active",
          f"attempt raised={not student_closed}, status still {status_now!r}")

    # Achieving one requires saying what showed it.
    try:
        store.set_goal_status(TEACHER, goal_id, status="achieved", evidence_note="")
        empty_accepted = True
    except Exception:
        empty_accepted = False
    check("achieving a goal with no stated basis is refused", not empty_accepted)

    store.set_goal_status(TEACHER, goal_id, status="achieved",
                          evidence_note="Played all twelve in the 14 Dec lesson")
    row = owner_sql("select status, achieved_at, evidence_note "
                    "from education.edu_curriculum_goal where id = %s", (goal_id,))[0]
    check("the teacher closes it with its basis recorded",
          row[0] == "achieved" and row[1] is not None and "14 Dec" in row[2])

    check("another teacher cannot see this teacher's goal",
          not store.goals_for_student(OTHER_TEACHER, student_member))

    # ======================================================================================
    # 8. Recording submissions: a pointer and a consent, never audio, never automatic
    # ======================================================================================
    student_auth_2 = str(owner_sql(
        "select auth_user_id from education.edu_member where id = %s", (students[2],))[0][0])
    # students[2] is already targeted by the schedule above. Re-inserting would have DUPLICATED the
    # target row -- there was no uniqueness on (assignment, student) until migration 011, and
    # assigned_minutes_by_day joins targets, so a duplicate silently doubled the assigned minutes.
    already = owner_sql(
        "select count(*) from education.edu_assignment_target "
        "where assignment_id = %s and student_member_id = %s",
        (first_assignment, students[2]))[0][0]
    check("a student is targeted exactly once per assignment", already == 1,
          f"{already} target rows")

    share_id = store.share_recording(
        student_auth_2, assignment_id=first_assignment,
        recording_ref="media://workspace-x/recordings/take-1.wav",
        teacher_member_id=teacher_member, filename="take-1.wav", duration_seconds=96,
        note="Second take, still rushing the bridge")
    check("a student submits one of their own recordings", bool(share_id))

    stored = owner_sql(
        "select count(*) from education.edu_evidence where assignment_id = %s "
        "and student_member_id = %s and level = 'recording_submitted'",
        (first_assignment, students[2]))[0][0]
    check("submitting produces recording_submitted evidence, not automatic completion",
          stored == 1, f"{stored} recording_submitted rows")

    submitted = store.recording_shares_for_teacher(TEACHER, assignment_id=first_assignment)
    check("the teacher sees the submission as metadata", len(submitted) == 1,
          f"{len(submitted)} submissions")
    check("the teacher is never handed the pointer to the audio",
          bool(submitted) and "recording_ref" not in submitted[0],
          f"keys: {sorted(submitted[0]) if submitted else '-'}")
    check("the teacher is told plainly that playback is not available",
          bool(submitted) and "has not been approved" in submitted[0]["playback"])

    check("another teacher sees nothing",
          not store.recording_shares_for_teacher(OTHER_TEACHER))

    # A replayed submit must not stack rows.
    again = store.share_recording(
        student_auth_2, assignment_id=first_assignment,
        recording_ref="media://workspace-x/recordings/take-1.wav",
        teacher_member_id=teacher_member, filename="take-1.wav", duration_seconds=96)
    total = owner_sql(
        "select count(*) from education.edu_recording_share where assignment_id = %s "
        "and student_member_id = %s", (first_assignment, students[2]))[0][0]
    check("re-submitting the same recording updates rather than duplicating",
          again == share_id and total == 1, f"{total} share rows")

    # A student cannot submit someone else's recording as their own, and a teacher cannot submit
    # on a student's behalf -- consent has to come from the student.
    try:
        store.share_recording(
            TEACHER, assignment_id=first_assignment, recording_ref="media://forged.wav",
            teacher_member_id=teacher_member)
        teacher_submitted = True
    except Exception:
        teacher_submitted = False
    check("a teacher cannot submit a recording in a student's name", not teacher_submitted)

    store.revoke_recording_share(student_auth_2, share_id)
    check("the student can withdraw it, and the teacher stops seeing it",
          not store.recording_shares_for_teacher(TEACHER, assignment_id=first_assignment))
    still_mine = store.my_recording_shares(student_auth_2, assignment_id=first_assignment)
    check("the student still sees their own withdrawn submission",
          len(still_mine) == 1 and still_mine[0]["revoked_at"] is not None)

    try:
        owner_sql("insert into education.edu_assignment_target (assignment_id, student_member_id) "
                  "values (%s,%s)", (first_assignment, students[2]))
        duplicated = True
    except Exception:
        duplicated = False
    check("the database now refuses a duplicate target rather than doubling the minutes",
          not duplicated)

    # ======================================================================================
    # 9. RLS is on and forced for every new table
    # ======================================================================================
    for table in ("edu_program_schedule", "edu_notification", "edu_curriculum_goal",
                  "edu_recording_share"):
        row = owner_sql(
            "select relrowsecurity, relforcerowsecurity from pg_class "
            "where oid = %s::regclass", (f"education.{table}",))[0]
        check(f"RLS enabled and forced on {table}", row[0] is True and row[1] is True,
              f"enabled={row[0]}, forced={row[1]}")
        anon = owner_sql(
            "select count(*) from information_schema.role_table_grants "
            "where table_schema = 'education' and table_name = %s and grantee = 'anon'",
            (table,))[0][0]
        check(f"anon has no grant on {table}", anon == 0, f"{anon} grants")

    return 1 if failures else 0


def cleanup() -> None:
    owner_sql("delete from education.edu_recording_share "
              "where recording_ref like 'media://%%'")
    if made["goals"]:
        owner_sql("delete from education.edu_curriculum_goal where id = any(%s::uuid[])",
                  (made["goals"],))
    owner_sql("delete from education.edu_notification where body like 'P3 Student%%'")
    programs = [p for p in made["programs"] if p]
    if programs:
        assignments = [str(r[0]) for r in owner_sql(
            "select a.id from education.edu_assignment a "
            "join education.edu_program_session s on s.id = a.program_session_id "
            "where s.program_id = any(%s::uuid[])", (programs,))]
        if assignments:
            for table in ("edu_evidence", "edu_attempt", "edu_assignment_target",
                          "edu_assignment_step"):
                owner_sql(f"delete from education.{table} where assignment_id = any(%s::uuid[])",
                          (assignments,))
            owner_sql("delete from education.edu_assignment where id = any(%s::uuid[])",
                      (assignments,))
        owner_sql("delete from education.edu_program_schedule where program_id = any(%s::uuid[])",
                  (programs,))
        owner_sql("delete from education.edu_program where id = any(%s::uuid[])", (programs,))
    # The hand-made lesson assignment has no program session, so it is cleaned by title.
    lessons = [str(r[0]) for r in owner_sql(
        "select id from education.edu_assignment where title like 'Thursday lesson%%'")]
    if lessons:
        for table in ("edu_evidence", "edu_attempt", "edu_assignment_target",
                      "edu_assignment_step"):
            owner_sql(f"delete from education.{table} where assignment_id = any(%s::uuid[])",
                      (lessons,))
        owner_sql("delete from education.edu_assignment where id = any(%s::uuid[])", (lessons,))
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
