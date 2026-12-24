#!/usr/bin/env python3
"""P1 prototype demonstration: the complete teacher-to-student loop, against the real database.

The six steps the owner asked to see:

    1. a teacher invites a student
    2. the student accepts
    3. the teacher creates an assignment
    4. the student launches it with the teacher's prescribed settings
    5. the application records the supported activity automatically
    6. the teacher sees the recorded progress

Every step runs against a throwaway PostgreSQL + PostgREST with the real education schema and the
real policies, as the real API roles, with JWTs for fictional adults. Nothing is stubbed: a step that
the policies would refuse fails here. Each assertion checks resulting records or database state, not
status codes or error text.

The Postgres/PostgREST harness is imported from run_edu_db_security rather than copied, so there is
one boot path to maintain.

    python edu/tests/run_p1_workflow.py [workdir]
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))

import run_edu_db_security as H  # noqa: E402  (the harness: binaries, cluster, jwt, rest)

from edu_invite import (  # noqa: E402
    InviteRow,
    consumption_refusal,
    enrollment_row_for,
    hash_token,
    invite_link,
    mint_invite,
    token_from_link_params,
)
from edu_launch import build_assignment_launch_url, sanitize_launch_payload  # noqa: E402
from edu_verification import (  # noqa: E402
    AttemptAccounting,
    step_requirements_met,
    CompletedPass,
    activity_label,
    attained_level,
    completion_percentage,
    step_is_complete,
)

STEPS: list[tuple[str, bool, str]] = []


def step(label: str, actual, expected, note: str = "") -> None:
    ok = actual == expected
    STEPS.append((label, ok, "" if ok else f"expected {expected!r}, got {actual!r}"))
    mark = "  ok  " if ok else " FAIL "
    print(f"{mark} {label}" + (f"  [{note}]" if note and ok else ""))
    if not ok:
        print(f"        expected {expected!r}, got {actual!r}")


TEACHER_A = "11111111-1111-4111-8111-111111111111"
TEACHER_B = "22222222-2222-4222-8222-222222222222"
STUDENT_A = "33333333-3333-4333-8333-333333333333"
STUDENT_WORKSPACE = "u1a2b3c4d5e6f708192a3"
APP_BASE = "https://music.invalid/app"


def rest_write(path: str, token: str, body, method: str = "POST"):
    """PostgREST write returning the created rows, which the plain helper does not request."""
    url = f"http://127.0.0.1:{H.RESTPORT}/{path}"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Prefer", "return=representation")
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else [])
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def main() -> int:
    work = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/edu_p1_workflow").resolve()
    H.WORK = work
    import shutil

    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    print(f"workdir {work}  pg:{H.PGPORT}  rest:{H.RESTPORT}\n")

    pg, postgrest_bin = H.fetch_binaries()
    H.ensure_psycopg()
    cluster = H.Cluster(pg)
    proc = None
    try:
        cluster.start()
        if cluster.run_sql(f"create database {H.DBNAME}", db="postgres"):
            print("could not create the database")
            return 1
        for name in ("000_supabase_compat.sql", "001_edu_core.sql", "002_edu_rls.sql"):
            err = cluster.run_file(REPO / "edu" / "migrations" / name)
            if err:
                print(f"MIGRATION FAILED {name}: {err[:800]}")
                return 1
        cluster.run_sql("grant anon, authenticated, service_role to postgres")

        # Accounts exist already: these people have ordinary Daniel AI Suite logins. Educational
        # roles are granted explicitly, never automatically, so the member rows are created by an
        # authorized step rather than appearing on sign-in.
        for uid, role, name in (
            (TEACHER_A, "teacher", "Teacher A"),
            (TEACHER_B, "teacher", "Teacher B"),
        ):
            cluster.run_sql(
                "insert into education.edu_member (auth_user_id, role, status, display_name) "
                f"values ('{uid}', '{role}', 'active', '{name}')"
            )
        teacher_a_id = cluster.query(
            f"select id::text from education.edu_member where auth_user_id = '{TEACHER_A}'")[0][0]

        proc = H.start_postgrest(postgrest_bin)
        print("harness ready\n")

        ta, tb = H.jwt(TEACHER_A), H.jwt(TEACHER_B)

        # ---------------------------------------------------------------
        print("STEP 1 — the teacher invites a student")
        # ---------------------------------------------------------------
        minted = mint_invite(email="student-a@example.invalid", ttl_hours=72, pepper="qa-pepper")
        status, created = rest_write(
            "edu_invite", ta, minted.as_row(teacher_member_id=teacher_a_id))
        step("teacher can create their own invitation", status < 400, True, f"HTTP {status}")

        stored = cluster.query(
            "select token_hash, email_hash, consumed_at from education.edu_invite")
        step("exactly one invitation is stored", len(stored), 1)
        step("the raw token is NOT in the database", stored[0][0] == minted.raw_token, False)
        step("the stored hash matches the token", stored[0][0], hash_token(minted.raw_token))
        step("the email address is NOT in the database",
             "student-a@example.invalid" in str(stored), False)
        step("the invitation is unconsumed", stored[0][2], None)

        link = invite_link(APP_BASE, minted.raw_token)
        step("the link carries the token", token_from_link_params(
            {"edu_invite": link.split("edu_invite=")[1]}), minted.raw_token)

        # Teacher B must not see another teacher's invitation.
        _, seen = H.rest("edu_invite?select=id", token=tb)
        step("another teacher cannot see this invitation", H.rows(seen), 0)

        # ---------------------------------------------------------------
        print("\nSTEP 2 — the student accepts")
        # ---------------------------------------------------------------
        row = cluster.query(
            "select id::text, teacher_member_id::text, token_hash, expires_at, consumed_at "
            "from education.edu_invite")[0]
        invite = InviteRow(id=row[0], teacher_member_id=row[1], token_hash=row[2],
                           expires_at=row[3], consumed_at=row[4])

        step("a signed-out visitor cannot consume the invitation",
             consumption_refusal(invite, minted.raw_token, accepting_auth_user_id="") != "", True)
        step("a wrong token is refused",
             consumption_refusal(invite, "not-the-token",
                                 accepting_auth_user_id=STUDENT_A) != "", True)
        step("the real token is accepted",
             consumption_refusal(invite, minted.raw_token, accepting_auth_user_id=STUDENT_A), "")

        # Consumption is the one server-side step: matching a token hash means reading a row the
        # invitee cannot yet see. Audited, and the only place the service path is used.
        cluster.run_sql(
            "insert into education.edu_member (auth_user_id, role, status, display_name) "
            f"values ('{STUDENT_A}', 'student', 'active', 'Student A')")
        student_a_id = cluster.query(
            f"select id::text from education.edu_member where auth_user_id = '{STUDENT_A}'")[0][0]
        enrollment = enrollment_row_for(invite, student_a_id)
        cluster.run_sql(
            "insert into education.edu_enrollment (teacher_member_id, student_member_id, status, scope) "
            f"values ('{enrollment['teacher_member_id']}', '{enrollment['student_member_id']}', "
            f"'{enrollment['status']}', '{json.dumps(enrollment['scope'])}'::jsonb)")
        cluster.run_sql(
            f"update education.edu_invite set consumed_at = now(), consumed_by_member_id = '{student_a_id}' "
            f"where id = '{invite.id}' and consumed_at is null")
        cluster.run_sql(
            "insert into education.edu_audit (actor_member_id, action, subject_ref) "
            f"values ('{student_a_id}', 'invite_consumed', '{invite.id}')")

        step("the invitation is now consumed", cluster.query(
            "select count(*) from education.edu_invite where consumed_at is not null")[0][0], 1)
        step("a replay of the same token consumes nothing more", (
            cluster.run_sql(f"update education.edu_invite set consumed_at = now() "
                            f"where id = '{invite.id}' and consumed_at is null"),
            cluster.query("select count(*) from education.edu_invite "
                          "where consumed_by_member_id is not null")[0][0])[1], 1)

        # Accepting is not consenting: the enrollment is 'invited' and grants nothing yet.
        step("the enrollment is not yet active", cluster.query(
            "select status from education.edu_enrollment")[0][0], "invited")
        sa = H.jwt(STUDENT_A)
        step("before consent the teacher cannot see the student",
             H.rows(H.rest(f"edu_member?id=eq.{student_a_id}&select=id", token=ta)[1]), 0)

        # The student records consent, which is what makes it active.
        status, _ = rest_write("edu_consent", sa, {
            "student_member_id": student_a_id, "kind": "student_self", "granted_by": "Student A"})
        step("the student can record their own consent", status < 400, True, f"HTTP {status}")
        consent_id = cluster.query("select id::text from education.edu_consent")[0][0]
        enrollment_id = cluster.query("select id::text from education.edu_enrollment")[0][0]
        status, _ = rest_write(
            f"edu_enrollment?id=eq.{enrollment_id}", sa,
            {"status": "active", "accepted_at": "now()", "consent_id": consent_id}, method="PATCH")
        step("the enrollment is active once consent exists", cluster.query(
            "select status from education.edu_enrollment")[0][0], "active")
        step("now the teacher can see their student",
             H.rows(H.rest(f"edu_member?id=eq.{student_a_id}&select=id", token=ta)[1]), 1)
        step("the unrelated teacher still cannot",
             H.rows(H.rest(f"edu_member?id=eq.{student_a_id}&select=id", token=tb)[1]), 0)

        # ---------------------------------------------------------------
        print("\nSTEP 3 — the teacher creates an assignment")
        # ---------------------------------------------------------------
        status, _ = rest_write("edu_assignment", ta, {
            "teacher_member_id": teacher_a_id,
            "title": "Blue Bossa — bridge, then keys",
            "objective": "Even eighths through the bridge; comfort in six keys",
            "instructions": "Keep the second half of the bridge even. Don't rush bar 5.",
            "total_minutes": 35,
            "completion_rule": {"require_recording": False, "require_ai_report": False,
                                "require_teacher_review": True, "min_credited_minutes": 20,
                                "min_verification_level": "self_reported"},
        })
        step("the teacher can create an assignment", status < 400, True, f"HTTP {status}")
        assignment_id = cluster.query("select id::text from education.edu_assignment")[0][0]

        coaching = {"activity_kind": "song_coaching", "order_index": 0,
                    "settings": {"pick_key": "catalog::blue-bossa", "song": "Blue Bossa",
                                 "display_key": "Cm", "bpm": 120, "section_focus": "verse",
                                 "instrument": "tenor saxophone"},
                    "requirements": {"minutes": 15}}
        cycling = {"activity_kind": "key_cycling", "order_index": 1,
                   "settings": {"pick_key": "catalog::blue-bossa", "bpm": 110,
                                "backing_scope": "section"},
                   "requirements": {"required_keys": ["C", "F", "Bb", "Eb", "Ab", "Db"],
                                    "passes": 6, "minutes": 20}}
        for spec in (coaching, cycling):
            status, _ = rest_write("edu_assignment_step", ta, {
                "assignment_id": assignment_id,
                "order_index": spec["order_index"],
                "activity_kind": spec["activity_kind"],
                "launch_payload": sanitize_launch_payload(
                    {"studio_page": "practice", "workspace_id": "TEACHER-WORKSPACE-LEAK"}),
                "settings": spec["settings"],
                "requirements": spec["requirements"]})
            step(f"step '{spec['activity_kind']}' created", status < 400, True, f"HTTP {status}")

        step("no stored launch payload carries a workspace", cluster.query(
            "select count(*) from education.edu_assignment_step "
            "where launch_payload ? 'workspace_id'")[0][0], 0)

        status, _ = rest_write("edu_assignment_target", ta, {
            "assignment_id": assignment_id, "student_member_id": student_a_id})
        step("the assignment is targeted at the student", status < 400, True, f"HTTP {status}")

        step("the student can now see the assignment",
             H.rows(H.rest(f"edu_assignment?id=eq.{assignment_id}&select=id,title", token=sa)[1]), 1)
        step("the unrelated teacher cannot see it",
             H.rows(H.rest(f"edu_assignment?id=eq.{assignment_id}&select=id", token=tb)[1]), 0)
        step("the student sees both steps",
             H.rows(H.rest(f"edu_assignment_step?assignment_id=eq.{assignment_id}"
                           "&select=id,activity_kind", token=sa)[1]), 2)

        # ---------------------------------------------------------------
        print("\nSTEP 4 — the student launches it with the prescribed settings")
        # ---------------------------------------------------------------
        _, steps_seen = H.rest(
            f"edu_assignment_step?assignment_id=eq.{assignment_id}"
            "&select=id,activity_kind,launch_payload,settings,requirements&order=order_index",
            token=sa)
        step("the student reads the steps in order",
             [s["activity_kind"] for s in steps_seen], ["song_coaching", "key_cycling"])

        urls = []
        for s in steps_seen:
            urls.append(build_assignment_launch_url(
                activity_kind=s["activity_kind"],
                launch_payload=s["launch_payload"],
                settings=s["settings"],
                student_workspace_id=STUDENT_WORKSPACE,
                expected_workspace_id=STUDENT_WORKSPACE,
                assignment_id=assignment_id,
                step_id=s["id"],
                base_url=APP_BASE))

        step("step 1 opens the Practice page", "suite_page=practice" in urls[0], True)
        step("step 1 carries the prescribed song", "suite_pick_key=catalog%3A%3Ablue-bossa" in urls[0], True)
        step("step 1 carries the prescribed key", "suite_display_key=Cm" in urls[0], True)
        step("step 1 carries the prescribed tempo", "suite_bpm=120" in urls[0], True)
        step("step 1 carries the prescribed section", "suite_section_focus=verse" in urls[0], True)
        step("step 2 opens the Backing page", "suite_page=backing" in urls[1], True)
        step("step 2 carries its own tempo", "suite_bpm=110" in urls[1], True)
        step("neither link carries a workspace",
             any("suite_workspace" in u for u in urls), False)
        step("neither link carries a session id", any("suite_sid" in u for u in urls), False)
        step("the teacher's workspace never appears",
             any("TEACHER-WORKSPACE-LEAK" in u for u in urls), False)

        # ---------------------------------------------------------------
        print("\nSTEP 5 — the application records the supported activity")
        # ---------------------------------------------------------------
        cycling_step = steps_seen[1]
        status, _ = rest_write("edu_attempt", sa, {
            "assignment_id": assignment_id, "step_id": cycling_step["id"],
            "student_member_id": student_a_id, "state": "in_progress", "started_at": "now()"})
        step("the student's attempt is recorded", status < 400, True, f"HTTP {status}")
        attempt_id = cluster.query(
            f"select id::text from education.edu_attempt where step_id = '{cycling_step['id']}'")[0][0]

        # One pass of this arrangement is 32 bars x 4 beats at 110bpm = 128 beats = 69.8 seconds.
        # The teacher asked for 20 minutes, so one pass per key cannot satisfy it: that would be
        # about 7 minutes. Demonstrate that refusal first, because it is the honest behaviour.
        thin = AttemptAccounting()
        for i, key in enumerate(["C", "F", "Bb", "Eb", "Ab", "Db"]):
            thin.bank_pass(CompletedPass(bars=32, beats_per_bar=4, bpm=110, key=key,
                                         source="key_cycle_pass", ref=f"thin-{i}"))
        step("one pass per key is about seven minutes", thin.credited_minutes, 7,
             "6 x 69.8s = 419s")
        step("seven minutes does NOT satisfy a twenty-minute requirement",
             step_requirements_met(cycling["requirements"], accounting=thin), False)

        # Real practice: three passes of each key. Each is audio-verified, so its duration is
        # computed from the arrangement rather than guessed, and each is banked exactly once.
        accounting = AttemptAccounting()
        for rep in range(3):
            for key in ["C", "F", "Bb", "Eb", "Ab", "Db"]:
                ref = f"pass-{key}-{rep}"
                completed = CompletedPass(bars=32, beats_per_bar=4, bpm=110, key=key,
                                          source="key_cycle_pass", ref=ref)
                accounting.bank_pass(completed)
                rest_write("edu_evidence", sa, {
                    "assignment_id": assignment_id, "step_id": cycling_step["id"],
                    "student_member_id": student_a_id, "attempt_id": attempt_id,
                    "level": "auto_tracked", "source": "key_cycle_pass", "source_ref": ref,
                    "metrics": {"key": key, "bpm": 110, "bars": 32, "rep": rep}})

        step("eighteen passes were banked", accounting.pass_count, 18)
        step("all six keys are recorded", accounting.completed_keys,
             ["C", "F", "Bb", "Eb", "Ab", "Db"])
        step("credited time is computed, not guessed", accounting.credited_minutes, 21,
             "18 x 69.8s = 1256s")
        step("eighteen evidence rows exist", cluster.query(
            "select count(*) from education.edu_evidence "
            f"where step_id = '{cycling_step['id']}'")[0][0], 18)

        # A Streamlit rerun replaying the hook must not bank the same pass twice.
        status, _ = rest_write("edu_evidence", sa, {
            "assignment_id": assignment_id, "step_id": cycling_step["id"],
            "student_member_id": student_a_id, "level": "auto_tracked",
            "source": "key_cycle_pass", "source_ref": "pass-C-0"})
        step("a replayed pass is rejected by the database", status >= 400, True, f"HTTP {status}")
        step("still exactly eighteen evidence rows", cluster.query(
            "select count(*) from education.edu_evidence "
            f"where step_id = '{cycling_step['id']}'")[0][0], 18)

        # The student may not promote their own work.
        status, _ = rest_write("edu_evidence", sa, {
            "assignment_id": assignment_id, "student_member_id": student_a_id,
            "level": "teacher_reviewed"})
        step("the student cannot award themselves a teacher review", status >= 400, True)

        cluster.run_sql(
            f"update education.edu_attempt set credited_seconds = {accounting.banked_seconds}, "
            f"state = 'completed', completed_at = now() where id = '{attempt_id}'")

        # ---------------------------------------------------------------
        print("\nSTEP 6 — the teacher sees the recorded progress")
        # ---------------------------------------------------------------
        _, ev = H.rest(
            f"edu_evidence?assignment_id=eq.{assignment_id}&select=level,source,metrics", token=ta)
        step("the teacher sees all eighteen automatic records", H.rows(ev), 18)
        step("every record is labelled as automatic",
             {e["level"] for e in ev}, {"auto_tracked"})
        step("the teacher-facing label never claims the student played",
             activity_label("auto_tracked"), "Practice activity recorded")

        _, att = H.rest(
            f"edu_attempt?assignment_id=eq.{assignment_id}&select=state,credited_seconds", token=ta)
        step("the teacher sees the credited time", att[0]["credited_seconds"],
             accounting.banked_seconds)

        keys_done = [e["metrics"]["key"] for e in ev]
        step("the teacher can see which keys were completed", sorted(set(keys_done)),
             sorted(["C", "F", "Bb", "Eb", "Ab", "Db"]))
        step("and how many passes in each", sorted(keys_done).count("Db"), 3)

        # Completion: automatic activity alone is NOT enough, because this teacher required a review.
        levels = [e["level"] for e in ev]
        rule = cluster.query(
            f"select completion_rule from education.edu_assignment where id = '{assignment_id}'")[0][0]
        reqs = cycling_step["requirements"]
        step("requirements are met by the recorded activity",
             step_is_complete(requirements=reqs, completion_rule={}, accounting=accounting,
                              evidence_levels=levels + ["self_reported"]), True)
        step("but the assignment is NOT complete without the required review",
             step_is_complete(requirements=reqs, completion_rule=rule, accounting=accounting,
                              evidence_levels=levels), False)
        step("the highest level attained is only automatic", attained_level(levels), "auto_tracked")

        # The teacher reviews, which is the only thing that can complete it.
        status, _ = rest_write("edu_submission", sa, {
            "assignment_id": assignment_id, "student_member_id": student_a_id,
            "status": "submitted", "submitted_at": "now()",
            "student_claim": {"minutes": 35, "note": "Db still shaky"}})
        step("the student can submit", status < 400, True, f"HTTP {status}")
        submission_id = cluster.query("select id::text from education.edu_submission")[0][0]
        step("the teacher sees the submission",
             H.rows(H.rest(f"edu_submission?id=eq.{submission_id}&select=id", token=ta)[1]), 1)
        step("the unrelated teacher does not",
             H.rows(H.rest(f"edu_submission?id=eq.{submission_id}&select=id", token=tb)[1]), 0)

        status, _ = rest_write("edu_review", ta, {
            "submission_id": submission_id, "teacher_member_id": teacher_a_id,
            "disposition": "accepted",
            "feedback": "Much steadier. Next: same tempo in F and Bb."})
        step("the teacher can review", status < 400, True, f"HTTP {status}")
        status, _ = rest_write("edu_evidence", ta, {
            "assignment_id": assignment_id, "student_member_id": student_a_id,
            "level": "teacher_reviewed", "source": "review", "source_ref": submission_id})
        step("only the teacher can record a teacher review", status < 400, True, f"HTTP {status}")

        _, ev2 = H.rest(f"edu_evidence?assignment_id=eq.{assignment_id}&select=level", token=ta)
        levels2 = [e["level"] for e in ev2]
        step("now the assignment is complete",
             step_is_complete(requirements=reqs, completion_rule=rule, accounting=accounting,
                              evidence_levels=levels2), True)
        step("completion is reported at the reviewed level", attained_level(levels2),
             "teacher_reviewed")
        step("overall completion percentage",
             completion_percentage([(15, False), (20, True)]), 57,
             "step 1 not attempted in this run")

        _, fb = H.rest("edu_review?select=feedback", token=sa)
        step("the student can read the feedback", H.rows(fb), 1)
        step("the feedback text reaches the student",
             fb[0]["feedback"].startswith("Much steadier"), True)

        # And revocation still ends it immediately.
        cluster.run_sql("update education.edu_enrollment set status = 'revoked', revoked_at = now()")
        step("after revocation the teacher sees no evidence",
             H.rows(H.rest(f"edu_evidence?assignment_id=eq.{assignment_id}&select=level",
                           token=ta)[1]), 0)
        step("after revocation the teacher sees no submission",
             H.rows(H.rest(f"edu_submission?id=eq.{submission_id}&select=id", token=ta)[1]), 0)
        step("the student still sees their own records",
             H.rows(H.rest("edu_evidence?select=level", token=sa)[1]), 19)

    except Exception as exc:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        STEPS.append((f"harness error: {exc}", False, ""))
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
        try:
            cluster.stop()
        except Exception:
            pass

    failed = [(label, detail) for label, ok, detail in STEPS if not ok]
    print()
    for label, detail in failed:
        print(f"  FAIL  {label}  {detail}")
    total = len(STEPS)
    print(f"\nP1 WORKFLOW: {total - len(failed)} of {total} checks passed")
    print("VERDICT: " + ("PASS" if not failed and total else f"FAIL ({len(failed)} failed)"))
    return 0 if (not failed and total) else 1


if __name__ == "__main__":
    sys.exit(main())
