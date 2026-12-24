#!/usr/bin/env python3
"""Teacher-to-student workflows inside the app, with several users at once.

Covers what the single-user launch test does not:

  * a person who is BOTH a teacher and a student holds two roles and can switch between them,
    without either role seeing the other's data
  * three students practising simultaneously never have a pass attributed to the wrong one
  * assignment progress survives a rerun (the context and the banked evidence both)
  * revoking one student's enrollment does not touch another's

    python edu/tests/run_integrated_workflow.py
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

APP_NAME = "edu_integrated_workflow_test"
os.environ.setdefault(
    "EDU_DB_URL",
    "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
    f"?application_name={APP_NAME}",
)
os.environ.setdefault("EDU_DB_SCHEMA", "education")
os.environ.setdefault("EDU_FEATURE_ENABLED", "1")
os.environ.setdefault("EDU_DEV_IDENTITY", "1")
os.environ.setdefault("EDU_INVITE_PEPPER", "local-testing-pepper")
os.environ.setdefault("EDU_DB_POOL_MAX", "8")

import psycopg2  # noqa: E402

import edu_store as store  # noqa: E402
import edu_tracking as tracking  # noqa: E402

TEACHER = "11111111-1111-4111-8111-111111111111"
STUDENTS = {
    "33333333-3333-4333-8333-333333333333": "Rivera",
    "44444444-4444-4444-8444-444444444444": "Lin",
    "55555555-5555-4555-8555-555555555555": "Patel",
}
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []
made: dict[str, list[str]] = {"assignments": [], "consents": []}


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


class FakeSt:
    class _QP(dict):
        def clear(self): super().clear()

    def __init__(self) -> None:
        self.query_params = FakeSt._QP()


def member_of(auth_user_id: str, role: str) -> str:
    rows = owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = %s",
        (auth_user_id, role))
    return str(rows[0][0]) if rows else ""


def enroll(student_auth: str) -> str:
    consent_id = str(uuid.uuid4())
    student_member = member_of(student_auth, "student")
    owner_sql("insert into education.edu_consent (id, student_member_id, kind, granted_by, "
              "granted_at) values (%s,%s,'student_self','student',now())",
              (consent_id, student_member))
    owner_sql("insert into education.edu_enrollment (teacher_member_id, student_member_id, status, "
              "accepted_at, consent_id) values (%s,%s,'active',now(),%s) on conflict do nothing",
              (member_of(TEACHER, "teacher"), student_member, consent_id))
    made["consents"].append(consent_id)
    return student_member


def assign_to(student_member: str, title: str) -> tuple[str, dict]:
    assignment_id = store.create_assignment(
        TEACHER, title=title, total_minutes=7,
        completion_rule={"require_recording": False, "require_ai_report": False,
                         "require_teacher_review": True, "min_credited_minutes": 0,
                         "min_verification_level": "self_reported"},
        steps=[{"activity_kind": "key_cycling",
                "settings": {"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110,
                             "bars": 32, "beats_per_bar": 4},
                "requirements": {"required_keys": ["C", "F"], "passes": 2, "minutes": 7}}],
        student_member_ids=[student_member],
    )
    made["assignments"].append(assignment_id)
    step = store.assignment_steps(TEACHER, assignment_id)[0]
    return assignment_id, step


def main() -> int:
    # --- a person with two roles -------------------------------------------------------
    had_student_role = bool(member_of(TEACHER, "student"))
    if not had_student_role:
        store.register_self(TEACHER, role="student", display_name="Ms. Harper (also learning)")
    roles = sorted(m["role"] for m in store.my_members(TEACHER))
    check("a person can hold both a teacher and a student role",
          roles == ["student", "teacher"], str(roles))

    own_student_member = member_of(TEACHER, "student")
    other_student = enroll("33333333-3333-4333-8333-333333333333")
    other_assignment, other_step = assign_to(other_student, "Rivera — cycling")

    as_student = store.student_assignments(TEACHER)
    check("their student role does not see the assignments they set as a teacher",
          all(str(a["id"]) != other_assignment for a in as_student),
          f"{len(as_student)} assignment(s) visible to their student role")
    as_teacher = store.teacher_assignments(TEACHER)
    check("their teacher role still sees what they assigned",
          any(str(a["id"]) == other_assignment for a in as_teacher),
          f"{len(as_teacher)} assignment(s) visible to their teacher role")

    # --- three students practising at the same time --------------------------------------
    work: dict[str, tuple[str, dict]] = {}
    for auth in STUDENTS:
        member = enroll(auth)
        work[auth] = assign_to(member, f"{STUDENTS[auth]} — cycling")

    results: dict[str, list] = {a: [] for a in STUDENTS}
    errors: list[str] = []

    def practise(auth: str) -> None:
        try:
            assignment_id, step = work[auth]
            attempt = store.start_or_resume_attempt(auth, assignment_id, str(step["id"]))
            session: dict = {}
            tracking.launch_assignment_step(
                FakeSt(), session, assignment_id=assignment_id, step_id=str(step["id"]),
                activity_kind="key_cycling", settings=dict(step["settings"]),
                student_workspace_id="u0123456789abcdef0123",
                attempt_id=str(attempt["id"]), auth_user_id=auth)
            for n in range(4):
                results[auth].append(tracking.record_pass_if_assigned(
                    session, auth, pass_signature=f"audio_ended::{auth[:8]}-{n}",
                    bars=32, beats_per_bar=4, tempo_bpm=110, activity_kind="key_cycling"))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{STUDENTS[auth]}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=practise, args=(a,)) for a in STUDENTS]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check("three students practised simultaneously without error",
          not errors, "; ".join(errors) or "12 passes across 3 students")
    check("every simultaneous pass was banked",
          all(r["banked"] for rs in results.values() for r in rs),
          f"{sum(1 for rs in results.values() for r in rs if r['banked'])}/12 banked")

    # Each student's evidence must belong only to their own assignment.
    misattributed = []
    for auth in STUDENTS:
        assignment_id, _ = work[auth]
        rows = owner_sql(
            "select e.source_ref from education.edu_evidence e where e.assignment_id = %s",
            (assignment_id,))
        for (ref,) in rows:
            if not str(ref).startswith(f"audio_ended::{auth[:8]}"):
                misattributed.append(f"{STUDENTS[auth]}'s assignment holds {ref}")
    check("no pass was attributed to the wrong student", not misattributed,
          "; ".join(misattributed) or "each assignment holds only its own student's passes")

    # --- progress survives a rerun ----------------------------------------------------
    auth = "44444444-4444-4444-8444-444444444444"
    assignment_id, step = work[auth]
    before = len(store.my_evidence(auth, assignment_id))
    store.close_pool()  # a rerun: new pool, same database
    after = len(store.my_evidence(auth, assignment_id))
    check("banked progress survives a rerun", before == after and after >= 4,
          f"{before} before, {after} after")

    # --- revocation is per student -----------------------------------------------------
    revoked_member = member_of("55555555-5555-4555-8555-555555555555", "student")
    owner_sql("update education.edu_enrollment set status='revoked', revoked_at=now() "
              "where student_member_id = %s", (revoked_member,))
    gone = store.progress_for_assignment(TEACHER, work["55555555-5555-4555-8555-555555555555"][0])
    kept = store.progress_for_assignment(TEACHER, work[auth][0])
    check("revoking one student hides only that student", not gone and len(kept) >= 4,
          f"revoked student: {len(gone)} rows, other student: {len(kept)} rows")

    return 0 if not failures else 1


def cleanup() -> None:
    for assignment in made["assignments"]:
        for table in ("edu_evidence", "edu_attempt", "edu_assignment_target",
                      "edu_assignment_step"):
            owner_sql(f"delete from education.{table} where assignment_id = %s", (assignment,))
        owner_sql("delete from education.edu_assignment where id = %s", (assignment,))
    owner_sql("delete from education.edu_enrollment where consent_id = any(%s::uuid[])",
              (made["consents"],))
    owner_sql("delete from education.edu_consent where id = any(%s::uuid[])", (made["consents"],))
    owner_sql("delete from education.edu_member where display_name = %s",
              ("Ms. Harper (also learning)",))
    store.close_pool()


if __name__ == "__main__":
    try:
        code = main()
    finally:
        cleanup()
        print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    sys.exit(code)
