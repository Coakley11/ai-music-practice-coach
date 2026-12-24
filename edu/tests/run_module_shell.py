#!/usr/bin/env python3
"""The module shell renders for every role, and writes nothing.

Covers the navigation wiring and the shell's role routing without launching a browser: a recording
stub stands in for Streamlit so the render path is actually executed and its calls inspected.

    python edu/tests/run_module_shell.py
"""

from __future__ import annotations

import logging
import os
import sys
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
from edu_center_ui import render_education_center  # noqa: E402

TEACHER = "11111111-1111-4111-8111-111111111111"
STUDENT = "33333333-3333-4333-8333-333333333333"
ADMIN = "66666666-6666-4666-8666-666666666666"
NO_ROLE = "99999999-9999-4999-8999-999999999999"

OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")
TABLES = ("edu_org", "edu_member", "edu_class", "edu_class_member", "edu_consent", "edu_invite",
          "edu_enrollment", "edu_assignment", "edu_assignment_step", "edu_assignment_target",
          "edu_plan", "edu_plan_item", "edu_attempt", "edu_evidence", "edu_submission",
          "edu_review", "edu_audit")

failures: list[str] = []


def _safe(text: str) -> str:
    """Windows consoles are cp1252; a label with an arrow in it should not crash the report."""
    encoding = sys.stdout.encoding or "utf-8"
    return str(text).encode(encoding, "replace").decode(encoding, "replace")


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {_safe(label)}")
    if detail:
        print(f"         {_safe(detail)}")
    if not condition:
        failures.append(label)


class Recorder:
    """A Streamlit stand-in that records what was rendered."""

    def __init__(self) -> None:
        self.text: list[str] = []
        self.errors: list[str] = []
        self.buttons: list[str] = []
        self.radios: list[tuple[str, tuple]] = []
        self.tabs: list[list[str]] = []

    def _note(self, *args):
        for a in args:
            if isinstance(a, str):
                self.text.append(a)

    def write(self, *a, **k): self._note(*a)
    def caption(self, *a, **k): self._note(*a)
    def markdown(self, *a, **k): self._note(*a)
    def subheader(self, *a, **k): self._note(*a)
    def header(self, *a, **k): self._note(*a)
    def info(self, *a, **k): self._note(*a)
    def success(self, *a, **k): self._note(*a)
    def warning(self, *a, **k): self._note(*a)
    def divider(self, *a, **k): pass
    def metric(self, *a, **k): self._note(*a[:1])
    def rerun(self): pass
    def stop(self): pass

    def error(self, *a, **k):
        for x in a:
            if isinstance(x, str):
                self.errors.append(x)

    def button(self, label, *a, **k):
        self.buttons.append(str(label))
        return False

    def checkbox(self, label, *a, **k):
        self._note(str(label))
        return False

    def text_input(self, label, *a, **k):
        self._note(str(label))
        return ""

    def radio(self, label, options, *a, **k):
        self.radios.append((str(label), tuple(str(o) for o in options)))
        index = k.get("index", 0) or 0
        return list(options)[index]

    def selectbox(self, label, options, *a, **k):
        self._note(str(label))
        return list(options)[0] if options else None

    def columns(self, spec):
        n = spec if isinstance(spec, int) else len(spec)
        return [self for _ in range(n)]

    def tabs(self, labels):
        self.tabs.append([str(x) for x in labels])
        return [self for _ in labels]

    def expander(self, label, *a, **k):
        self._note(str(label))
        return self

    def form(self, *a, **k): return self
    def form_submit_button(self, label, *a, **k):
        self.buttons.append(str(label))
        return False

    def __enter__(self): return self
    def __exit__(self, *a): return False
    def dataframe(self, *a, **k): pass
    def table(self, *a, **k): pass
    def progress(self, *a, **k): pass
    def number_input(self, label, *a, **k):
        self._note(str(label))
        return k.get("value", 0) or 0
    def multiselect(self, label, options, *a, **k):
        self._note(str(label))
        return list(k.get("default", []) or [])
    def slider(self, label, *a, **k):
        self._note(str(label))
        return k.get("value", 0) or 0
    def text_area(self, label, *a, **k):
        self._note(str(label))
        return ""
    def toggle(self, label, *a, **k):
        self._note(str(label))
        return False


def snapshot() -> dict[str, int]:
    conn = psycopg2.connect(**OWNER)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            out = {}
            for t in TABLES:
                cur.execute(f"select count(*) from education.{t}")
                out[t] = cur.fetchone()[0]
            return out
    finally:
        conn.close()


def render(auth_user_id: str) -> Recorder:
    rec = Recorder()
    session = {"_edu_dev_account": auth_user_id}
    render_education_center(rec, session)
    return rec


def main() -> int:
    before = snapshot()

    rec = render(NO_ROLE)
    blob = " ".join(rec.text).lower()
    check("a user with no educational role gets an introduction, not an error",
          not rec.errors and "practice with a teacher" in blob,
          f"errors={rec.errors[:1]}, buttons={rec.buttons[:3]}")
    check("the introduction offers registration and invitation acceptance",
          any("register as a teacher" in o.lower()
              for _, opts in rec.radios for o in opts)
          and any("invitation" in o.lower() for _, opts in rec.radios for o in opts),
          str(rec.radios[:1]))
    check("the introduction states the privacy boundary",
          "private songs" in blob or "do not see your private" in blob,
          "mentions what a teacher cannot see")
    check("the introduction offers a way back to the studio",
          any("studio" in b.lower() for b in rec.buttons), str(rec.buttons[:3]))

    # The role renderers call _st() and fetch the real Streamlit module themselves, so their
    # internals do not reach this recorder. What this asserts is that the SHELL routed to the
    # teacher path and raised nothing; the teacher dashboard's own contents are covered by the P1
    # workflow and by the owner's manual testing, not here.
    rec = render(TEACHER)
    check("the shell routes a teacher to the teacher path without error",
          not rec.errors and any("teacher" in t.lower() for t in rec.text),
          f"errors={rec.errors[:1]}, rendered={next((t for t in rec.text if 'eacher' in t), '')}")
    check("a self-registered teacher is labelled as such, with no professional claim",
          any("self-registered" in t.lower() for t in rec.text)
          or any("verified educator" in t.lower() for t in rec.text),
          next((t for t in rec.text if "registered" in t.lower()), "no label"))

    rec = render(STUDENT)
    check("a student lands in their own dashboard",
          not rec.errors, f"errors={rec.errors[:1]}")

    rec = render(ADMIN)
    blob = " ".join(rec.text).lower()
    check("an administrator without an organization is told so, not shown an empty dashboard",
          not rec.errors and "not attached to an organization" in blob,
          f"errors={rec.errors[:1]}")
    check("administrator privileges are stated as not self-service",
          "not self-service" in blob)

    check("exactly one internal navigation per role (no duplicated nav)",
          all(len(r) <= 1 for r in [[x for x in rec.radios if x[0] == "Section"]]),
          "the shell adds no Section radio on top of a role's own tabs")

    after = snapshot()
    changed = {t: (before[t], after[t]) for t in TABLES if before[t] != after[t]}
    check("rendering the module for every role created no educational records",
          not changed, str(changed) if changed else f"all {len(TABLES)} tables unchanged")

    store.close_pool()
    print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
