#!/usr/bin/env python3
"""The teacher's progress dashboard, and the store contract it depends on.

Regression cover for the defect the 12-24 browser acceptance run found: the teacher page
raised `KeyError: 'student_member_id'` in `render_progress_dashboard`, because
`edu_store.teacher_students` returns the student's member id under the name `id` while the
program/progress UI asks for `student_member_id`. Every teacher with at least one active
student hit it, and it took the whole Teacher & Student Center down with it.

Covers: the store contract, the students and names actually shown, the empty state, more
than one student, containment of a malformed row, the measured / self-reported / reviewed
distinction, and that none of this widens what a teacher may see.

Needs the local embedded database from `edu/demo/bootstrap_local_db.py`.

Run as:  python edu/tests/run_edu_progress_dashboard.py
"""

from __future__ import annotations

import io
import logging
import os
import sys
import uuid
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)
REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

APP_NAME = "edu_progress_dashboard"
os.environ.setdefault(
    "EDU_DB_URL",
    "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
    f"?application_name={APP_NAME}",
)
os.environ.setdefault("EDU_DB_SCHEMA", "education")
os.environ.setdefault("EDU_FEATURE_ENABLED", "1")
os.environ.setdefault("EDU_DEV_IDENTITY", "1")
os.environ.setdefault("EDU_INVITE_PEPPER", "local-testing-pepper")

import edu_store as store      # noqa: E402
import edu_program_ui          # noqa: E402
import edu_center_ui           # noqa: E402

TEACHER = str(uuid.uuid4())
TEACHER_OTHER = str(uuid.uuid4())
STUDENT_1 = str(uuid.uuid4())
STUDENT_2 = str(uuid.uuid4())

failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if detail:
        print(f"         {detail}")
    if not condition:
        failures.append(label)


# --- a minimal Streamlit stand-in: records what the panel would show ----------------------

class FakeSt:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.captions: list[str] = []
        self.markdowns: list[str] = []
        self.selectbox_options: list = []

    # things the dashboard calls
    def subheader(self, *a, **k) -> None: pass
    def caption(self, text="", *a, **k) -> None: self.captions.append(str(text))
    def markdown(self, text="", *a, **k) -> None: self.markdowns.append(str(text))
    def info(self, text="", *a, **k) -> None: self.infos.append(str(text))
    def warning(self, text="", *a, **k) -> None: self.warnings.append(str(text))
    def error(self, text="", *a, **k) -> None: self.errors.append(str(text))
    def divider(self, *a, **k) -> None: pass

    def selectbox(self, label, options, *a, **k):
        self.selectbox_options = list(options)
        return self.selectbox_options[0] if self.selectbox_options else None

    def date_input(self, label, value=None, *a, **k):
        return value

    def columns(self, n):
        return [self for _ in range(n)]

    def metric(self, *a, **k) -> None: pass

    def expander(self, *a, **k):
        return _Null()


class _Null:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __getattr__(self, _):
        return lambda *a, **k: None


def students_to_active(teacher_auth: str, student_auths: list[str], names: list[str]) -> None:
    """Build real active enrollments through the product's own path, so every trigger applies."""
    store.register_self(teacher_auth, role="teacher", display_name=f"T {teacher_auth[:8]}")
    for auth, name in zip(student_auths, names):
        invite = store.create_invite(teacher_auth, email=f"{auth[:8]}@example.invalid", ttl_hours=72)
        outcome = store.consume_invitation_SERVICE_PATH(
            invite["raw_token"], accepting_auth_user_id=auth, display_name=name)
        if not outcome.get("ok"):
            raise SystemExit(f"setup failed for {name}: {outcome}")
        store.record_consent_and_activate(auth, kind="student_self", granted_by=name)


def main() -> int:
    # --- 1. the store contract that the defect broke -------------------------------------
    students_to_active(TEACHER, [STUDENT_1, STUDENT_2], ["Avery Student", "Blake Student"])
    rows = [r for r in store.teacher_students(TEACHER)
            if r.get("enrollment_status") == "active"]
    check("the teacher sees both active students", len(rows) == 2, f"rows: {len(rows)}")
    check("every row carries student_member_id",
          all("student_member_id" in r for r in rows),
          f"keys: {sorted(rows[0].keys()) if rows else '[]'}")
    check("student_member_id is a string, as the UI slices and keys on it",
          all(isinstance(r.get("student_member_id"), str) for r in rows))
    check("student_member_id is the same id as the row's own id",
          all(str(r["id"]) == r["student_member_id"] for r in rows))

    # --- 2. the dashboard renders for a teacher who has students -------------------------
    fake = FakeSt()
    edu_program_ui._st = lambda: fake                      # noqa: SLF001 - test seam
    edu_program_ui.render_progress_dashboard(TEACHER)
    check("the dashboard renders without raising for a teacher with students",
          not fake.errors, f"errors: {fake.errors}")
    check("and it offers both students in the picker",
          len(fake.selectbox_options) == 2, f"options: {fake.selectbox_options}")
    check("and it warns about nothing, because every row is usable",
          not fake.warnings, f"warnings: {fake.warnings}")

    # --- 3. the levels of evidence stay apart --------------------------------------------
    shown = " ".join(fake.captions + fake.markdowns).lower()
    check("measured and student-reported practice are described separately",
          "measured" in shown and ("self-reported" in shown or "student-reported" in shown),
          f"captions: {fake.captions[:3]}")
    check("and the page says they are never added blind",
          "never added blind" in shown or "counted" in shown)

    # --- 4. the empty state ---------------------------------------------------------------
    store.register_self(TEACHER_OTHER, role="teacher", display_name="T empty")
    empty = FakeSt()
    edu_program_ui._st = lambda: empty                     # noqa: SLF001
    edu_program_ui.render_progress_dashboard(TEACHER_OTHER)
    check("a teacher with no students gets an empty state, not an error",
          bool(empty.infos) and not empty.errors, f"infos: {empty.infos}, errors: {empty.errors}")

    # --- 5. a teacher sees only their own students ----------------------------------------
    other_rows = store.teacher_students(TEACHER_OTHER)
    mine = {r["student_member_id"] for r in rows}
    theirs = {str(r.get("student_member_id") or r.get("id")) for r in other_rows}
    check("another teacher's dashboard shows none of these students",
          not (mine & theirs), f"overlap: {mine & theirs}")

    # --- 6. a malformed row cannot take the panel down -------------------------------------
    broken = FakeSt()
    good = dict(rows[0])
    bad = {"display_name": "No Identity", "enrollment_status": "active"}   # no id at all
    edu_program_ui._st = lambda: broken                    # noqa: SLF001
    names = edu_program_ui._student_name_map(broken, [good, bad])          # noqa: SLF001
    check("a row with no identifier is left out of the picker", len(names) == 1,
          f"names: {names}")
    check("the usable student is still shown, not discarded with it",
          good["student_member_id"] in names)
    check("and the teacher is told a record could not be shown",
          any("could not be shown" in w for w in broken.warnings),
          f"warnings: {broken.warnings}")
    check("the notice says nothing was deleted",
          any("nothing has been deleted" in w.lower() for w in broken.warnings))

    # --- 7. a failing panel is contained, and says so --------------------------------------
    import edu_center_ui
    held = FakeSt()
    edu_center_ui._st = lambda: held                    # noqa: SLF001 - test seam

    def explode(_auth):
        raise KeyError("student_member_id")

    edu_center_ui._render_panel("The progress summary", explode, TEACHER)   # noqa: SLF001
    check("a panel that raises reports its own failure instead of propagating",
          bool(held.errors), f"errors: {held.errors}")
    check("and the message tells the teacher the rest of the page still works",
          any("rest of this page still works" in e for e in held.errors))
    check("and the message does not claim anything was changed",
          any("nothing" in e.lower() and "changed" in e.lower() for e in held.errors))

    # --- 8. the student launch path has a workspace to launch with -------------------
    # The integrated entry point used to call render_student_center with no workspace, so
    # launch_assignment_step refused with "no student workspace resolved" and
    # "Start practising" failed for every student. The demo app passed one; the real one
    # did not (12-24).
    ws = edu_center_ui._student_workspace_id()                  # noqa: SLF001
    check("the student workspace resolver returns a string", isinstance(ws, str),
          f"got {type(ws).__name__}")
    # Not a value assertion: "daniel" can be a legitimately resolved workspace. What must
    # hold is that the resolver does not go through the helper whose failure path RETURNS
    # that default, because borrowing someone else's workspace is worse than refusing.
    resolver = io.open("edu_center_ui.py", encoding="utf-8").read()
    block = resolver.split("def _student_workspace_id")[1].split("\ndef ")[0]
    # Strip the docstring: it NAMES the helper it deliberately avoids, and matching prose
    # instead of code made this check fail on its own documentation (12-24).
    parts = block.split('"""')
    block = parts[0] + "".join(parts[2:]) if len(parts) >= 3 else block
    check("the resolver asks suite_workspace directly",
          "get_active_workspace_id" in block and "normalize_workspace_id" in block)
    check("and not the helper that falls back to the suite default workspace",
          "studio_history_cloud" not in block,
          "its failure path returns 'daniel'; education must return '' and refuse")
    src = " ".join(io.open("edu_center_ui.py", encoding="utf-8").read().split())
    check("the student center is given a workspace by the integrated entry point",
          "render_student_center(auth_user_id, student_workspace_id=" in src,
          "without it launch_assignment_step refuses to build a URL")

    print()
    if failures:
        print(f"PROGRESS DASHBOARD: {len(failures)} failed")
        for f in failures:
            print(f"  - {f}")
        print(f"VERDICT: FAIL ({len(failures)} failed)")
        return 1
    print("PROGRESS DASHBOARD: all checks passed")
    print("VERDICT: ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
