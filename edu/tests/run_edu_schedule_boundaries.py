#!/usr/bin/env python3
"""Scheduling across week, month, year and leap boundaries, every weekday, and both ways of saying it.

Verification item 2 of the 2026-12-22 request, written after the defect in `schedule_program`:
the schedule's end was computed as the day the LAST OCCURRENCE STARTS, so a session placed on a
later weekday fell past it and the `if due > end: continue` filter dropped it silently. Four weeks of
Monday/Wednesday/Friday produced ten sessions instead of twelve.

The original tests all started from "the Monday after today", which is why this went unnoticed for so
long and then surfaced all at once: in late December that span crosses the year boundary, which is
what finally made the arithmetic visible. A fixed relative start date is a weak test of date code.
Every case here therefore pins an ABSOLUTE start date chosen to sit on a particular boundary, so the
same cases keep testing the same thing whenever they are run.

Two properties are asserted for each case, because a count alone would not have caught the defect in
its milder forms:

  * how many assignments were created, and
  * the exact set of due DATES, compared against dates computed independently here.

Run as:  python edu/tests/run_edu_schedule_boundaries.py
"""

from __future__ import annotations

import logging
import os
import uuid
import sys
from datetime import date, timedelta
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_schedule_boundaries"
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
made: dict[str, list[str]] = {"members": [], "consents": []}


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


def a_student() -> str:
    """Create a fictional adult student enrolled and consented with the fixture teacher.

    Built here rather than borrowed from the shared database: the first version selected any active
    student, which edu_assignment_target's policy rightly refused because the teacher was not that
    student's teacher, and the second version looked for an existing enrollment, which the seeded
    database does not guarantee. A runner that depends on another runner's leftovers is not a test.
    """
    teacher_member = str(owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (TEACHER,))[0][0])
    member = str(owner_sql(
        "insert into education.edu_member (auth_user_id, role, status, display_name) "
        "values (%s,'student','active','Boundary Student') returning id",
        (str(uuid.uuid4()),))[0][0])
    consent = str(uuid.uuid4())
    owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
              "granted_at) values (%s,%s,'student_self','student',now())", (consent, member))
    owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
              "accepted_at, consent_id) values (%s,%s,'active',now(),%s)",
              (teacher_member, member, consent))
    made["members"].append(member)
    made["consents"].append(consent)
    return member


def expected_dates(start: date, count: int, weekdays: list[int], *, weekly: bool = True) -> set[date]:
    """The dates a correct implementation must produce, derived here and not from edu_store.

    N occurrences cover N whole periods, so the last day covered is the day before period N+1
    begins. Computed independently so that a shared mistake in both places cannot pass.
    """
    period = timedelta(days=7) if weekly else timedelta(days=1)
    end = start + period * count - timedelta(days=1)
    out: set[date] = set()
    for occurrence in range(count):
        base = start + period * occurrence
        days = weekdays or [base.weekday()]
        for wd in days:
            due = base + timedelta(days=(wd - base.weekday()) % 7) if weekly else base
            if due <= end:
                out.add(due)
    return out


def due_dates_of(assignment_ids: list[str]) -> set[date]:
    if not assignment_ids:
        return set()
    rows = owner_sql(
        "select due_at::date from education.edu_assignment where id = any(%s::uuid[])",
        (assignment_ids,))
    return {r[0] for r in rows}


CASES = [
    # label,                                   start,              occurrences, weekdays
    ("a plain week from its own Monday",       date(2027, 3, 1),   1,  [0]),
    ("a week that starts mid-week",            date(2027, 3, 3),   1,  [2, 4]),
    ("Monday/Wednesday/Friday for four weeks", date(2027, 3, 1),   4,  [0, 2, 4]),
    ("across a month boundary",                date(2027, 3, 29),  2,  [0, 2, 4]),
    ("across a month boundary with 31 days",   date(2027, 5, 31),  2,  [0, 3]),
    ("across the YEAR boundary",               date(2026, 12, 28), 4,  [0, 2, 4]),
    ("across a leap-year February",            date(2028, 2, 21),  3,  [0, 2, 4]),
    ("across a non-leap February",             date(2027, 2, 22),  3,  [0, 2, 4]),
    ("a weekend-only pattern",                 date(2027, 3, 1),   3,  [5, 6]),
    ("every weekday of the week",              date(2027, 3, 1),   2,  [0, 1, 2, 3, 4, 5, 6]),
    ("a single session late in the week",      date(2027, 3, 1),   1,  [6]),
    ("twelve weeks, a whole term",             date(2027, 3, 1),   12, [0, 2, 4]),
]


def main() -> int:
    student = a_student()

    # One dateless session, so `weekdays` is what places it. Built with the explicit program API
    # rather than save_routine, whose payload is the shape edu_templates produces.
    program_id = store.create_program(
        TEACHER, name="Boundary probe", description="one dateless session", cadence="weekly")
    session_id = store.add_program_session(
        TEACHER, program_id, title="Session", objective="Boundary probe",
        total_minutes=60, order_index=0)
    store.add_program_step(
        TEACHER, session_id, activity_kind="backing_track",
        settings={"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110},
        requirements={"minutes": 60}, order_index=0, minutes=60)

    sessions = store.program_sessions(TEACHER, program_id)
    check("the probe program has exactly one dateless session",
          len(sessions) == 1 and sessions[0]["weekday"] is None,
          f"{len(sessions)} session(s), weekday {sessions[0]['weekday'] if sessions else '?'}")
    if len(sessions) != 1:
        return _report()

    for label, start, count, weekdays in CASES:
        result = store.schedule_program(
            TEACHER, program_id, student_member_ids=[student],
            starts_on=start.isoformat(), occurrences=count, weekdays=weekdays)
        got_ids = result["assignment_ids"]
        want = expected_dates(start, count, weekdays)
        got = due_dates_of(got_ids)

        check(f"{label}: {count} x {len(weekdays)} sessions are all created",
              len(got_ids) == count * len(weekdays),
              f"{len(got_ids)} of {count * len(weekdays)} expected "
              f"(start {start}, weekdays {weekdays})")
        check(f"{label}: every due date is the one a correct schedule would place",
              got == want,
              f"missing {sorted(want - got)}; unexpected {sorted(got - want)}"
              if got != want else f"{len(got)} dates match")
        # The specific shape of the old defect: the last period losing its later days.
        if want:
            check(f"{label}: the final period keeps its later sessions",
                  max(got, default=None) == max(want),
                  f"last date {max(got, default=None)}, expected {max(want)}")
        store.cancel_schedule(TEACHER, result["schedule_id"])

    # --- the two ways of expressing one schedule must agree exactly ---------------------
    #
    # This is the property the defect broke without anyone noticing: an occurrence count and an
    # explicit end date describing the same span produced different schedules, because only the
    # date-based path computed a true end.
    for label, start, count, weekdays in [
        ("four weeks from a Monday",      date(2027, 3, 1),   4, [0, 2, 4]),
        ("three weeks over a year end",   date(2026, 12, 28), 3, [0, 2, 4]),
        ("two weeks over a leap Feb",     date(2028, 2, 21),  2, [0, 2, 4]),
    ]:
        by_count = store.schedule_program(
            TEACHER, program_id, student_member_ids=[student],
            starts_on=start.isoformat(), occurrences=count, weekdays=weekdays)
        last_day = start + timedelta(days=7 * count - 1)
        by_date = store.schedule_program(
            TEACHER, program_id, student_member_ids=[student],
            starts_on=start.isoformat(), ends_on=last_day.isoformat(), weekdays=weekdays)

        check(f"equivalence, {label}: the same number of sessions either way",
              len(by_count["assignment_ids"]) == len(by_date["assignment_ids"]),
              f"{len(by_count['assignment_ids'])} by count, "
              f"{len(by_date['assignment_ids'])} by end date")
        check(f"equivalence, {label}: the same due dates either way",
              due_dates_of(by_count["assignment_ids"]) == due_dates_of(by_date["assignment_ids"]),
              "")
        check(f"equivalence, {label}: both report the same end date",
              by_count["ends_on"] == by_date["ends_on"],
              f"{by_count['ends_on']} by count, {by_date['ends_on']} by end date")
        store.cancel_schedule(TEACHER, by_count["schedule_id"])
        store.cancel_schedule(TEACHER, by_date["schedule_id"])

    # --- a session carrying its own weekday, the other way to place one ------------------
    # A session carrying its own weekday: the other way to place one, used when Monday and Friday
    # should run DIFFERENT routines rather than the same one twice.
    dated = store.create_program(
        TEACHER, name="Different routine per day", description="Monday and Friday differ",
        cadence="weekly")
    mon = store.add_program_session(TEACHER, dated, title="Monday", objective="Keys",
                                    total_minutes=60, weekday=0, order_index=0)
    store.add_program_step(TEACHER, mon, activity_kind="backing_track",
                           settings={"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110},
                           requirements={"minutes": 60}, order_index=0, minutes=60)
    fri = store.add_program_session(TEACHER, dated, title="Friday", objective="Melody",
                                    total_minutes=45, weekday=4, order_index=1)
    store.add_program_step(TEACHER, fri, activity_kind="key_cycling",
                           settings={"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 100,
                                     "bars": 32, "beats_per_bar": 4},
                           requirements={"minutes": 45}, order_index=0, minutes=45)

    for label, start, count in [
        ("per-day sessions over a year end", date(2026, 12, 28), 3),
        ("per-day sessions from a Wednesday", date(2027, 3, 3), 3),
    ]:
        result = store.schedule_program(
            TEACHER, dated, student_member_ids=[student],
            starts_on=start.isoformat(), occurrences=count)
        check(f"{label}: two sessions a week for {count} weeks",
              len(result["assignment_ids"]) == 2 * count,
              f"{len(result['assignment_ids'])} of {2 * count}")
        check(f"{label}: the dates are Mondays and Fridays only",
              {d.weekday() for d in due_dates_of(result["assignment_ids"])} <= {0, 4},
              f"weekdays {sorted({d.weekday() for d in due_dates_of(result['assignment_ids'])})}")
        store.cancel_schedule(TEACHER, result["schedule_id"])

    return _report()


def cleanup() -> None:
    """Remove only what this runner created."""
    if made["members"]:
        owner_sql("delete from education.edu_enrollment where student_member_id = any(%s::uuid[])",
                  (made["members"],))
    if made["consents"]:
        owner_sql("delete from education.edu_consent where id = any(%s::uuid[])",
                  (made["consents"],))
    if made["members"]:
        owner_sql("delete from education.edu_member where id = any(%s::uuid[])",
                  (made["members"],))


def _report() -> int:
    total = len(failures)
    print()
    for f in failures:
        print(f"  FAIL  {f}")
    print(f"\nSCHEDULE BOUNDARIES: {total} FAILURE(S)" if total
          else "\nSCHEDULE BOUNDARIES: ALL CHECKS PASSED")
    return 1 if total else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        try:
            cleanup()
        except Exception as exc:                               # noqa: BLE001
            print(f"  cleanup: {exc}")
    sys.exit(code)
