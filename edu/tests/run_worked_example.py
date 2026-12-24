#!/usr/bin/env python3
"""The owner's complete worked example, end to end, against the real database.

    Intermediate alto saxophone student, jazz repertoire, improvisation and harmony objectives,
    an automatically generated 90-minute routine, customised by the teacher before assignment,
    recurring Monday / Wednesday / Friday, practised by the student, reflected on the teacher's
    dashboard, with history preserved, and the same program given to several students.

Each stage asserts what the next one depends on, so a failure names the stage rather than leaving a
dashboard looking wrong for an unknown reason.

It also times the machine side of "create and assign a useful routine in about a minute". Read that
number for what it is: a lower bound on the automated part, not a measurement of a teacher at a
keyboard. The human half needs a browser and a person, and is recorded as outstanding.

    python edu/tests/run_worked_example.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_worked_example"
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

import edu_activity_registry as registry  # noqa: E402
import edu_builder_state as builder  # noqa: E402
import edu_minutes as minutes_mod  # noqa: E402
import edu_selection as sel  # noqa: E402
import edu_store as store  # noqa: E402

TEACHER = "11111111-1111-4111-8111-111111111111"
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


def make_students(n: int, label: str) -> list[str]:
    teacher_member = str(owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (TEACHER,))[0][0])
    members = []
    for i in range(n):
        auth = str(uuid.uuid4())
        member = str(owner_sql(
            "insert into education.edu_member (auth_user_id, role, status, display_name) "
            "values (%s,'student','active',%s) returning id",
            (auth, f"{label} {i + 1:02d}"))[0][0])
        consent = str(uuid.uuid4())
        owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
                  "granted_at) values (%s,%s,'student_self','student',now())", (consent, member))
        owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, "
                  "status, accepted_at, consent_id) values (%s,%s,'active',now(),%s)",
                  (teacher_member, member, consent))
        made["members"].append(member)
        made["consents"].append(consent)
        members.append((member, auth))
    return members


def main() -> int:
    teacher_member = str(owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (TEACHER,))[0][0])

    # =================================================================================
    # Stage 1 -- generate the routine the owner described
    # =================================================================================
    started = time.monotonic()
    draft = builder.RoutineDraft.generated(
        total_minutes=90, level="intermediate", instrument="Alto Saxophone", genre="Jazz",
        focuses=("improvisation", "harmony"),
    )
    generated_in = time.monotonic() - started

    check("a 90-minute intermediate jazz routine generates and balances exactly",
          draft.allocated_minutes == 90 and draft.balanced,
          f"{draft.allocated_minutes} minutes across {len(draft.steps)} activities "
          f"in {generated_in * 1000:.0f} ms")

    check("it is assignable with no further editing", draft.ready, "; ".join(draft.problems()))

    kinds = {s.activity_kind: s.minutes for s in draft.steps}
    warmup = kinds.get("warmup_scales", 0)
    check("both stated objectives shifted the emphasis",
          kinds.get("motif_improvisation", 0) > warmup
          and kinds.get("key_cycling", 0) > warmup,
          f"improvisation {kinds.get('motif_improvisation')} / harmony "
          f"{kinds.get('key_cycling')} / warmup {warmup} minutes")

    for step in draft.steps:
        if "instrument" in registry.get(step.activity_kind).setting_fields:
            spec = sel.from_json("instrument", step.settings["instrument"])
            if spec.values != ("Alto Saxophone",):
                check("the instrument reaches every step that takes one", False,
                      f"{step.activity_kind} has {spec.values}")
                break
    else:
        check("the instrument reaches every step that takes one", True)

    coaching = next((s for s in draft.steps if s.activity_kind == "song_aware_coaching"), None)
    if coaching is not None:
        song_spec = sel.from_json("song", coaching.settings["song"])
        matches = sel.resolve_options(song_spec)
        check("repertoire is prescribed from the real catalog by genre and chart level",
              song_spec.mode == sel.FILTER and bool(matches),
              f"{len(matches)} jazz songs with an Intermediate chart")

    check("the teacher is told how much of it can actually be measured",
          "can be measured by the application" in draft.evidence_note(),
          draft.evidence_note())

    # =================================================================================
    # Stage 2 -- the teacher customises it before assigning
    # =================================================================================
    customise_started = time.monotonic()
    cycling_index = next(i for i, s in enumerate(draft.steps)
                         if s.activity_kind == "key_cycling")
    draft.set_minutes(cycling_index, draft.steps[cycling_index].minutes + 10)
    draft.pin("key_cycling")
    draft.set_setting(cycling_index, "required_keys", sel.all_twelve_keys())
    draft.set_setting(cycling_index, "tempo_bpm", sel.in_range("tempo_bpm", 100, 140))
    draft.set_objective(cycling_index, "All twelve, no stopping at the hard ones")

    coaching_index = next(i for i, s in enumerate(draft.steps)
                          if s.activity_kind == "song_aware_coaching")
    draft.set_setting(coaching_index, "song", sel.any_of(
        "song", ["Autumn Leaves", "Blue Bossa", "All of Me"], choose=1))

    check("stretching one activity unbalances the routine and says so",
          not draft.balanced and "over" in draft.balance_note(), draft.balance_note())
    draft.rebalance()
    check("rebalancing restores exactly 90 minutes and respects the pin",
          draft.balanced and draft.steps[cycling_index].minutes
          == kinds.get("key_cycling", 0) + 10,
          f"{draft.allocated_minutes} minutes, key cycling at "
          f"{draft.steps[cycling_index].minutes}")
    customised_in = time.monotonic() - customise_started

    check("the teacher's twelve keys survived the rebalance",
          set(sel.from_json("required_keys",
                            draft.steps[cycling_index].settings["required_keys"]).values)
          == set(sel.ALL_KEYS))

    # =================================================================================
    # Stage 3 -- assign it to several students, Monday / Wednesday / Friday
    # =================================================================================
    students = make_students(5, "Worked Example Student")
    student_ids = [m for m, _ in students]

    assign_started = time.monotonic()
    payload = draft.to_payload(is_template=False)
    payload["session"]["completion_rule"] = draft.completion_rule(
        require_recording=False, require_teacher_review=True)
    program_id = store.save_routine(TEACHER, payload, is_template=False)
    made["programs"].append(program_id)

    monday = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    result = store.schedule_program(
        TEACHER, program_id, student_member_ids=student_ids,
        starts_on=monday.isoformat(), occurrences=4, weekdays=[0, 2, 4])
    assigned_in = time.monotonic() - assign_started

    check("four weeks of Monday, Wednesday and Friday is twelve sessions",
          len(result["assignment_ids"]) == 12,
          f"{len(result['assignment_ids'])} assignments")

    targets = owner_sql(
        "select count(*) from education.edu_assignment_target "
        "where assignment_id = any(%s::uuid[])", (result["assignment_ids"],))[0][0]
    check("every one of the five students gets every session, from one program",
          targets == 60, f"{targets} targets for 5 students x 12 sessions")

    dows = sorted({int(r[0]) for r in owner_sql(
        "select distinct extract(dow from due_at at time zone 'UTC')::int "
        "from education.edu_assignment where id = any(%s::uuid[])",
        (result["assignment_ids"],))})
    check("they fall on Monday, Wednesday and Friday", dows == [1, 3, 5],
          f"postgres dow {dows} (Sunday is 0)")

    weekly = len([d for d in dows]) * 90
    check("the week adds up to 270 minutes as the owner's example does", weekly == 270,
          f"{weekly} minutes a week")

    total_machine = generated_in + customised_in + assigned_in
    print(f"\n         TIMING: generated in {generated_in * 1000:.0f} ms, customised in "
          f"{customised_in * 1000:.0f} ms, saved and scheduled in {assigned_in:.2f} s "
          f"-- {total_machine:.2f} s of machine time in total.")
    print("         This is a LOWER BOUND on the automated part only. It is not a measurement of "
          "a teacher at a keyboard;\n         that needs a browser and a person, and is recorded as "
          "outstanding.")
    check("the machine side of create-and-assign is a small fraction of a minute",
          total_machine < 20, f"{total_machine:.2f} s")

    # =================================================================================
    # Stage 4 -- the student sees today's work and practises it
    # =================================================================================
    first_student, first_auth = students[0]
    first_assignment = str(owner_sql(
        "select id from education.edu_assignment where id = any(%s::uuid[]) order by due_at limit 1",
        (result["assignment_ids"],))[0][0])
    due_day = str(owner_sql("select (due_at at time zone 'UTC')::date from education.edu_assignment "
                            "where id = %s", (first_assignment,))[0][0])

    today_rows = store.student_day_assignments(first_auth, day=due_day)
    check("the student sees that day's routine in their own account",
          len(today_rows) == 1 and str(today_rows[0]["id"]) == first_assignment,
          f"{len(today_rows)} assignments on {due_day}")

    steps = today_rows[0]["steps"] if today_rows else []
    check("with every activity, its duration and its settings",
          len(steps) == len(draft.steps)
          and all(int(s["minutes"]) > 0 for s in steps)
          and all(s["settings"] for s in steps),
          f"{len(steps)} steps, {sum(int(s['minutes']) for s in steps)} minutes")

    check("and knows which teacher it came from",
          str(today_rows[0].get("teacher_member_id") or "") == teacher_member)

    # Practise the Key Cycling step: a measured pass, then a report of work away from the app.
    cycling_step = next((s for s in steps if s["activity_kind"] == "key_cycling"), None)
    check("the generated routine really contains the key cycling step", cycling_step is not None)
    if cycling_step is None:
        return 1

    attempt = store.start_or_resume_attempt(
        first_auth, first_assignment, str(cycling_step["id"]))
    check("starting it opens an attempt", bool(attempt.get("id")))

    # One finished pass, credited from the arrangement rather than a clock.
    # observed_at is set to the DAY THE WORK IS DUE, not left to default to now().
    #
    # Stage 5 asks for the week containing due_day, which is the Monday after today, so a row
    # banked at now() falls OUTSIDE the window being queried and the dashboard honestly
    # reports zero. That is what seven of this runner's failures were: the fixture practised
    # on the wrong day, not the product failing to record. A student practising an assignment
    # practises it on the day it is set.
    owner_sql(
        "insert into education.edu_evidence (assignment_id, step_id, student_member_id, attempt_id, "
        "level, source, source_ref, observed_at, metrics) "
        "values (%s,%s,%s,%s,'auto_tracked','audio_pass_finished','we-pass-1',"
        "%s::date + time '10:00', %s)",
        (first_assignment, str(cycling_step["id"]), first_student, str(attempt["id"]), due_day,
         json.dumps({"credited_seconds": 1800, "bars": 32, "beats_per_bar": 4, "tempo_bpm": 120,
                     "means": "accompaniment audio reached the end of a pass; not instrumental "
                              "performance"})))

    store.record_self_report(
        first_auth, assignment_id=first_assignment, step_id=None, minutes=40,
        note="Worked the head away from the computer")
    # Called through the real function -- that is the path under test -- and then dated into
    # the assignment's week. record_self_report deliberately has no backdating parameter: a
    # student logs practice when they log it, and giving the product a way to write evidence
    # at an arbitrary past time to satisfy a fixture would be the wrong trade entirely.
    owner_sql(
        "update education.edu_evidence set observed_at = %s::date + time '20:00' "
        "where assignment_id = %s and student_member_id = %s and level = 'self_reported'",
        (due_day, first_assignment, first_student))

    # And an engagement signal: the coach built a plan. Real, but carrying no duration.
    coaching_step = next((s for s in steps if s["activity_kind"] == "song_aware_coaching"), None)
    if coaching_step is not None:
        owner_sql(
            "insert into education.edu_evidence (assignment_id, step_id, student_member_id, level, "
            "source, source_ref, observed_at, metrics) "
            "values (%s,%s,%s,'confirmed_untimed','song_coaching_used','we-coach-1',"
            "%s::date + time '11:00', %s)",
            (first_assignment, str(coaching_step["id"]), first_student, due_day,
             json.dumps({"signal": "song_coaching_used", "carries_duration": False,
                         "means": "the coach built a practice plan for this song"})))

    # =================================================================================
    # Stage 5 -- the teacher's dashboard reflects it, with the levels kept apart
    # =================================================================================
    week_start, week_end = minutes_mod.week_bounds(date.fromisoformat(due_day))
    rows = store.evidence_rows_for_period(
        TEACHER, student_member_id=first_student,
        since=f"{week_start.isoformat()}T00:00:00+00:00",
        until=f"{(week_end + timedelta(days=1)).isoformat()}T00:00:00+00:00")
    assigned = store.assigned_minutes_by_day(
        TEACHER, student_member_id=first_student,
        since=f"{week_start.isoformat()}T00:00:00+00:00",
        until=f"{(week_end + timedelta(days=1)).isoformat()}T00:00:00+00:00")
    week = minutes_mod.period_rollup(week_start, week_end, rows, assigned_by_day=assigned)

    check("the teacher's dashboard shows the practice without the student retyping it",
          week.measured_minutes == 30, f"{week.measured_minutes} measured minutes")

    check("the self-reported 40 minutes is reconciled against the 30 already measured",
          week.credited_minutes == 40 and week.reported_minutes == 10,
          f"credited {week.credited_minutes}, of which {week.reported_minutes} came from the "
          f"report after removing the overlap")

    breakdown = week.breakdown()
    check("measured and reported are stated separately, each with what it means",
          "not evidence that the student played" in breakdown["measured_means"]
          and "did not observe it" in breakdown["reported_means"])

    check("the engagement signal is counted as a confirmation, not as minutes",
          week.confirmations.get("song_coaching_used") == 1,
          f"confirmations {week.confirmations}, measured {week.measured_minutes} min")

    day = next(d for d in week.days if d.day.isoformat() == due_day)
    check("the assigned 270 for the week and 90 for the day are both right",
          day.assigned_minutes == 90 and week.assigned_minutes == 270,
          f"{day.assigned_minutes} that day, {week.assigned_minutes} that week")

    check("reaching no duration target is reported as remaining, not as failure",
          not day.duration_target_met and day.remaining_minutes == 50, day.summary())

    rule = next((dict(r.get("completion_rule") or {}) for r in rows if r.get("completion_rule")), {})
    state = minutes_mod.requirement_state(rule, rows, duration_met=day.duration_target_met)
    check("the required review is outstanding independently of the minutes",
          "teacher review" in state.outstanding, state.summary())

    # Per-activity drill-down.
    rollups = minutes_mod.activity_rollups(
        store.assignment_steps(TEACHER, first_assignment),
        [r for r in rows if str(r.get("assignment_id")) == first_assignment])
    cycling_rollup = next(r for r in rollups if r.activity_kind == "key_cycling")
    check("the teacher can see the individual activity, not only the day's total",
          cycling_rollup.credited_minutes == 30
          and cycling_rollup.assigned_minutes == draft.steps[cycling_index].minutes,
          f"key cycling {cycling_rollup.credited_minutes} of "
          f"{cycling_rollup.assigned_minutes} minutes")

    # =================================================================================
    # Stage 6 -- history survives a change to future work
    # =================================================================================
    before_rows = len(store.evidence_rows_for_period(TEACHER, student_member_id=first_student))
    archived = store.cancel_schedule(TEACHER, result["schedule_id"])
    after_rows = len(store.evidence_rows_for_period(TEACHER, student_member_id=first_student))

    check("withdrawing future sessions archives rather than deletes them",
          archived > 0, f"{archived} future assignments archived")
    check("and the practice already recorded is untouched",
          after_rows == before_rows, f"{before_rows} rows before, {after_rows} after")

    past_still_there = owner_sql(
        "select archived_at from education.edu_assignment where id = %s",
        (first_assignment,))[0][0]
    check("the session the student already practised is not withdrawn from under them",
          past_still_there is None or due_day <= date.today().isoformat(),
          f"archived_at={past_still_there}")

    # =================================================================================
    # Stage 7 -- the same program for a second group, built once
    # =================================================================================
    more = make_students(3, "Second Group Student")
    second = store.schedule_program(
        TEACHER, program_id, student_member_ids=[m for m, _ in more],
        starts_on=(monday + timedelta(days=28)).isoformat(), occurrences=2, weekdays=[0, 2, 4])
    check("the same program serves a second group with no rebuilding",
          len(second["assignment_ids"]) == 6,
          f"{len(second['assignment_ids'])} further sessions from the same program")

    programs = [p for p in store.teacher_programs(TEACHER) if str(p["id"]) == program_id]
    check("and there is still exactly one program behind all of it", len(programs) == 1)

    return 1 if failures else 0


def cleanup() -> None:
    programs = [p for p in made["programs"] if p]
    if programs:
        assignments = [str(r[0]) for r in owner_sql(
            "select a.id from education.edu_assignment a "
            "join education.edu_program_session s on s.id = a.program_session_id "
            "where s.program_id = any(%s::uuid[])", (programs,))]
        if assignments:
            for table in ("edu_recording_share", "edu_evidence", "edu_attempt",
                          "edu_assignment_target", "edu_assignment_step"):
                owner_sql(f"delete from education.{table} where assignment_id = any(%s::uuid[])",
                          (assignments,))
            owner_sql("delete from education.edu_submission where assignment_id = any(%s::uuid[])",
                      (assignments,))
            owner_sql("delete from education.edu_notification where assignment_id = any(%s::uuid[])",
                      (assignments,))
            owner_sql("delete from education.edu_assignment where id = any(%s::uuid[])",
                      (assignments,))
        owner_sql("delete from education.edu_program_schedule where program_id = any(%s::uuid[])",
                  (programs,))
        owner_sql("delete from education.edu_program where id = any(%s::uuid[])", (programs,))
    if made["members"]:
        owner_sql("delete from education.edu_notification where member_id = any(%s::uuid[]) "
                  "or about_member_id = any(%s::uuid[])", (made["members"], made["members"]))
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
