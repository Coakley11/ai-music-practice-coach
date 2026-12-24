#!/usr/bin/env python3
"""Opening the Teacher & Student Center must write nothing.

Decision D3: discoverability must not grant permissions, and visiting the onboarding page must be
read-only. The case that matters most is the one that did not exist under the old role-gated
design — a signed-in user who holds **no** educational role at all, who can now reach the module.

This exercises every read the module performs when it opens, for five identities including that
one, and asserts that the row count of all 17 education tables is unchanged. It also asserts the
no-role identity gets empty results rather than an exception, because the decision says those users
see an introduction, not an error.

Needs the local cluster from ``edu/demo/bootstrap_local_db.py``.

    python edu/tests/run_read_only_entry.py
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

# edu_store imports streamlit; outside `streamlit run` it logs a ScriptRunContext warning per call,
# which buries the verdict.
logging.getLogger("streamlit").setLevel(logging.ERROR)

REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

os.environ.setdefault("EDU_DB_URL", "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local")
os.environ.setdefault("EDU_DB_SCHEMA", "education")
os.environ.setdefault("EDU_FEATURE_ENABLED", "1")
os.environ.setdefault("EDU_DEV_IDENTITY", "1")
os.environ.setdefault("EDU_INVITE_PEPPER", "local-testing-pepper")

import edu_store as store  # noqa: E402

TEACHER_A = "11111111-1111-4111-8111-111111111111"
STUDENT_A = "33333333-3333-4333-8333-333333333333"
ADMIN = "66666666-6666-4666-8666-666666666666"
# Signed in, real account, no educational role of any kind — the onboarding case.
NO_ROLE = "99999999-9999-4999-8999-999999999999"
# Not a member of anything and not even seeded; a stranger arriving at the module.
STRANGER = "88888888-8888-4888-8888-888888888888"

TABLES = (
    "edu_org", "edu_member", "edu_class", "edu_class_member", "edu_consent", "edu_invite",
    "edu_enrollment", "edu_assignment", "edu_assignment_step", "edu_assignment_target",
    "edu_plan", "edu_plan_item", "edu_attempt", "edu_evidence", "edu_submission",
    "edu_review", "edu_audit",
)


def snapshot() -> dict[str, int]:
    """Row counts read with the owner's privileges, so RLS cannot hide a row that was written."""
    import psycopg2

    conn = psycopg2.connect(
        host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local"
    )
    conn.autocommit = True
    counts = {}
    try:
        with conn.cursor() as cur:
            for table in TABLES:
                cur.execute(f"select count(*) from education.{table}")
                counts[table] = cur.fetchone()[0]
    finally:
        conn.close()
    return counts


def open_the_module(auth_user_id: str) -> tuple[dict, list[str]]:
    """Every read the Center performs while deciding what to show and rendering the landing view."""
    results: dict = {}
    errors: list[str] = []

    def attempt(label, fn):
        try:
            results[label] = fn()
        except Exception as exc:  # noqa: BLE001 - the point is to report, not to raise
            errors.append(f"{label}: {type(exc).__name__}: {exc}")

    # Role discovery — this is what chooses onboarding vs dashboard vs role switcher.
    attempt("my_members", lambda: store.my_members(auth_user_id))
    attempt("teacher_member_id", lambda: store.member_id_for(auth_user_id, "teacher"))
    attempt("student_member_id", lambda: store.member_id_for(auth_user_id, "student"))
    # Teacher landing.
    attempt("teacher_students", lambda: store.teacher_students(auth_user_id))
    attempt("teacher_pending_invites", lambda: store.teacher_pending_invites(auth_user_id))
    attempt("teacher_assignments", lambda: store.teacher_assignments(auth_user_id))
    attempt("submissions_for_teacher", lambda: store.submissions_for_teacher(auth_user_id))
    # Student landing.
    attempt("student_assignments", lambda: store.student_assignments(auth_user_id))
    attempt("my_feedback", lambda: store.my_feedback(auth_user_id))
    return results, errors


def main() -> int:
    identities = [
        ("Teacher A", TEACHER_A), ("Student A", STUDENT_A), ("Administrator", ADMIN),
        ("No educational role", NO_ROLE), ("Stranger", STRANGER),
    ]

    before = snapshot()
    print(f"before: {sum(before.values())} rows across {len(TABLES)} tables")

    failures = 0
    for label, auth_user_id in identities:
        results, errors = open_the_module(auth_user_id)
        rows = sum(len(v) for v in results.values() if isinstance(v, list))
        if errors:
            failures += 1
            print(f"[FAIL] {label}: opening the module raised")
            for e in errors:
                print(f"         - {e}")
        else:
            print(f"[PASS] {label}: all {len(results)} entry reads succeeded, {rows} rows visible")

        if label in ("No educational role", "Stranger"):
            members = results.get("my_members")
            if members:
                failures += 1
                print(f"[FAIL] {label}: has {len(members)} member row(s); expected none")
            elif rows:
                failures += 1
                print(f"[FAIL] {label}: {rows} rows visible; a user with no role must see nothing")
            else:
                print(f"[PASS] {label}: no roles and no data -> the onboarding page is what renders")

    after = snapshot()
    changed = {t: (before[t], after[t]) for t in TABLES if before[t] != after[t]}
    if changed:
        failures += 1
        print("[FAIL] opening the module CHANGED the database:")
        for table, (b, a) in changed.items():
            print(f"         - education.{table}: {b} -> {a}")
    else:
        print(f"[PASS] no educational records created: all {len(TABLES)} tables unchanged")

    print(f"\n{'ALL CHECKS PASSED' if not failures else str(failures) + ' FAILURE(S)'}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
