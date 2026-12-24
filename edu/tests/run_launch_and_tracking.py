#!/usr/bin/env python3
"""Launch, return, and what actually counts as evidence.

The full assigned-practice loop against the real database and the real policies:

  * launching carries the teacher's song, key, tempo, section, instrument and feel
  * a launch never carries a workspace or a capability token
  * a completed pass is credited only inside an assignment context
  * the same pass replayed -- rerun, repeated callback, refresh -- is banked once
  * independent practice is never attributed to an assignment
  * a signal from the wrong activity is refused
  * an activity with no completion signal cannot produce automatic evidence
  * credited time comes from the arrangement, not from wall clock
  * assigned settings and the settings actually used are recorded side by side
  * assignment context survives moving between activities
  * revoking enrollment ends the teacher's view immediately

    python edu/tests/run_launch_and_tracking.py
"""

from __future__ import annotations

import logging
import os
import sys
import uuid
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

os.environ.setdefault("EDU_DB_URL", "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local")
os.environ.setdefault("EDU_DB_SCHEMA", "education")
os.environ.setdefault("EDU_FEATURE_ENABLED", "1")
os.environ.setdefault("EDU_DEV_IDENTITY", "1")
os.environ.setdefault("EDU_INVITE_PEPPER", "local-testing-pepper")

import psycopg2  # noqa: E402

import edu_store as store  # noqa: E402
import edu_tracking as tracking  # noqa: E402
from edu_launch import FORBIDDEN_PARAMS  # noqa: E402

TEACHER = "11111111-1111-4111-8111-111111111111"
STUDENT = "33333333-3333-4333-8333-333333333333"
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []
created: dict[str, str] = {}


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
    """Enough Streamlit for the launcher: query params and nothing else."""

    class _QP(dict):
        def clear(self): super().clear()

    def __init__(self) -> None:
        self.query_params = FakeSt._QP()


def setup_enrollment() -> tuple[str, str]:
    """A consented enrollment, created with owner privileges so the test is about tracking."""
    consent_id = str(uuid.uuid4())
    teacher_member = owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'teacher'",
        (TEACHER,))[0][0]
    student_member = owner_sql(
        "select id from education.edu_member where auth_user_id = %s and role = 'student'",
        (STUDENT,))[0][0]
    owner_sql(
        "insert into education.edu_consent (id, student_member_id, kind, granted_by, granted_at) "
        "values (%s, %s, 'student_self', 'student', now()) on conflict do nothing",
        (consent_id, student_member))
    owner_sql(
        "insert into education.edu_enrollment "
        "(teacher_member_id, student_member_id, status, accepted_at, consent_id) "
        "values (%s, %s, 'active', now(), %s) "
        "on conflict do nothing",
        (teacher_member, student_member, consent_id))
    return str(teacher_member), str(student_member)


def main() -> int:
    teacher_member, student_member = setup_enrollment()

    assignment_id = store.create_assignment(
        TEACHER,
        title="Blue Bossa — key cycling",
        objective="Even eighths in every key",
        total_minutes=21,
        completion_rule={"require_recording": False, "require_ai_report": False,
                         "require_teacher_review": True, "min_credited_minutes": 0,
                         "min_verification_level": "self_reported"},
        steps=[
            {"activity_kind": "key_cycling",
             "settings": {"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110,
                          "section": "head", "instrument": "Tenor Sax", "feel": "Bossa",
                          "bars": 32, "beats_per_bar": 4},
             "requirements": {"required_keys": ["C", "F", "Bb"], "passes": 3, "minutes": 21}},
            {"activity_kind": "song_aware_coaching",
             "settings": {"song": "Blue Bossa", "key": "Cm", "tempo_bpm": 110},
             "requirements": {"minutes": 15}},
        ],
        student_member_ids=[student_member],
    )
    created["assignment"] = assignment_id

    steps = store.assignment_steps(STUDENT, assignment_id)
    cycling = next(s for s in steps if s["activity_kind"] == "key_cycling")
    coaching = next(s for s in steps if s["activity_kind"] == "song_aware_coaching")
    attempt = store.start_or_resume_attempt(STUDENT, assignment_id, str(cycling["id"]))

    # --- launching -----------------------------------------------------------------
    st = FakeSt()
    session: dict = {}
    params = tracking.launch_assignment_step(
        st, session,
        assignment_id=assignment_id, step_id=str(cycling["id"]), activity_kind="key_cycling",
        settings=dict(cycling["settings"]), student_workspace_id="u0123456789abcdef0123",
        attempt_id=str(attempt["id"]), title="Blue Bossa — key cycling", auth_user_id=STUDENT,
    )
    check("the launch carries the teacher's settings",
          params.get("suite_song") == "Blue Bossa"
          and params.get("suite_display_key") == "Cm"
          and params.get("suite_bpm") == "110"
          and params.get("suite_section_focus") == "head"
          and params.get("suite_instrument") == "Tenor Sax",
          ", ".join(f"{k}={v}" for k, v in sorted(params.items()) if k.startswith("suite_")))
    check("the launch carries no workspace and no capability token",
          not (set(params) & set(FORBIDDEN_PARAMS)), f"params={sorted(params)}")
    check("the launch opens the right studio page",
          session.get("studio_page") == "backing", str(session.get("studio_page")))
    check("an assignment context is now active",
          tracking.active_assignment(session) is not None)

    # --- what counts ---------------------------------------------------------------
    session["suite_display_key"] = "Cm"
    session["suite_bpm"] = 110
    first = tracking.record_pass_if_assigned(
        session, STUDENT, pass_signature="audio_ended::pass-1",
        bars=32, beats_per_bar=4, tempo_bpm=110, activity_kind="key_cycling")
    check("a completed pass inside an assignment is credited",
          first["banked"], f"credited {first['credited_seconds']}s")
    check("credited time comes from the arrangement, not the clock",
          first["credited_seconds"] == 70,
          "32 bars x 4 beats at 110bpm = 69.8s, rounded to 70 — no wall clock involved")

    replay = tracking.record_pass_if_assigned(
        session, STUDENT, pass_signature="audio_ended::pass-1",
        bars=32, beats_per_bar=4, tempo_bpm=110, activity_kind="key_cycling")
    check("the same pass replayed is banked once",
          not replay["banked"] and "already recorded" in replay["reason"], replay["reason"])

    wrong = tracking.record_pass_if_assigned(
        session, STUDENT, pass_signature="audio_ended::pass-2",
        bars=32, tempo_bpm=110, activity_kind="practice_melody")
    check("a signal from a different activity is refused",
          not wrong["banked"] and "but the assigned step is" in wrong["reason"], wrong["reason"])

    nosig = tracking.record_pass_if_assigned(
        session, STUDENT, pass_signature="",
        bars=32, tempo_bpm=110, activity_kind="key_cycling")
    check("a pass with no signature is not banked (nothing to deduplicate against)",
          not nosig["banked"], nosig["reason"])

    # --- settings activity ----------------------------------------------------------
    session["suite_bpm"] = 88  # the student slowed it down
    slower = tracking.record_pass_if_assigned(
        session, STUDENT, pass_signature="audio_ended::pass-3",
        bars=32, beats_per_bar=4, tempo_bpm=88, activity_kind="key_cycling")
    comparison = slower.get("settings_activity") or {}
    check("assigned and actually-used settings are recorded side by side",
          comparison.get("tempo_bpm", {}).get("assigned") == 110
          and str(comparison.get("tempo_bpm", {}).get("used")) == "88"
          and comparison["tempo_bpm"]["same"] is False,
          str(comparison.get("tempo_bpm")))
    check("a differing setting is still credited, not failed",
          slower["banked"], "informational, never graded")

    # --- independent practice --------------------------------------------------------
    tracking.end_assignment_practice(session)
    independent = tracking.record_pass_if_assigned(
        session, STUDENT, pass_signature="audio_ended::pass-own",
        bars=32, tempo_bpm=110, activity_kind="key_cycling")
    check("practice outside an assignment is not attributed to one",
          not independent["banked"] and "independent practice" in independent["reason"],
          independent["reason"])
    rows = owner_sql(
        "select count(*) from education.edu_evidence where source_ref = 'audio_ended::pass-own'")
    check("and nothing was written for it", rows[0][0] == 0, f"{rows[0][0]} row(s)")

    # --- an activity with no signal ---------------------------------------------------
    coaching_attempt = store.start_or_resume_attempt(STUDENT, assignment_id, str(coaching["id"]))
    session2: dict = {}
    tracking.begin_assignment_practice(
        session2, assignment_id=assignment_id, step_id=str(coaching["id"]),
        activity_kind="song_aware_coaching", attempt_id=str(coaching_attempt["id"]))
    refused = tracking.record_pass_if_assigned(
        session2, STUDENT, pass_signature="audio_ended::coach-1",
        bars=32, tempo_bpm=110, activity_kind="song_aware_coaching")
    check("an activity with no completion signal cannot produce automatic evidence",
          not refused["banked"] and "student-reported" in refused["reason"].lower(),
          refused["reason"])

    # --- context survives moving between activities ------------------------------------
    session3: dict = {}
    tracking.launch_assignment_step(
        FakeSt(), session3, assignment_id=assignment_id, step_id=str(cycling["id"]),
        activity_kind="key_cycling", settings=dict(cycling["settings"]),
        student_workspace_id="u0123456789abcdef0123", attempt_id=str(attempt["id"]),
        auth_user_id=STUDENT)
    session3["studio_page"] = "picker"      # wandered off to browse songs
    session3["studio_page"] = "backing"     # and came back
    check("the assignment context survives moving between activities",
          tracking.active_assignment(session3) is not None
          and tracking.active_assignment(session3)["step_id"] == str(cycling["id"]))

    # --- the teacher's view, and revocation ---------------------------------------------
    progress = store.progress_for_assignment(TEACHER, assignment_id)
    check("the teacher sees the banked passes", len(progress) >= 2,
          f"{len(progress)} evidence row(s)")
    levels = {str(p["level"]) for p in progress}
    check("every automatic row is auto_tracked and nothing higher",
          levels == {"auto_tracked"}, str(levels))

    owner_sql("update education.edu_enrollment set status = 'revoked', revoked_at = now() "
              "where student_member_id = %s", (student_member,))
    after = store.progress_for_assignment(TEACHER, assignment_id)
    check("revoking enrollment ends the teacher's view immediately", len(after) == 0,
          f"{len(after)} row(s) still visible")
    still_mine = store.my_evidence(STUDENT, assignment_id)
    check("the student keeps their own records after revocation", len(still_mine) >= 2,
          f"{len(still_mine)} row(s)")

    return 0 if not failures else 1


def cleanup() -> None:
    assignment = created.get("assignment")
    if assignment:
        owner_sql("delete from education.edu_evidence where assignment_id = %s", (assignment,))
        owner_sql("delete from education.edu_attempt where assignment_id = %s", (assignment,))
        owner_sql("delete from education.edu_assignment_target where assignment_id = %s",
                  (assignment,))
        owner_sql("delete from education.edu_assignment_step where assignment_id = %s",
                  (assignment,))
        owner_sql("delete from education.edu_assignment where id = %s", (assignment,))
    owner_sql("delete from education.edu_enrollment where consent_id is not null")
    owner_sql("delete from education.edu_consent where kind = 'student_self'")
    store.close_pool()


if __name__ == "__main__":
    try:
        code = main()
    finally:
        cleanup()
        print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    sys.exit(code)
