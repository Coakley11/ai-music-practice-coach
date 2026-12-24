#!/usr/bin/env python3
"""One unattended Phase 3 verification with a concise verdict. Intended for the cloud VM.

Brings the local embedded database up first, then runs every runner that needs it, then the two
PostgREST suites (Linux only -- PostgREST has no Windows build). Prints one verdict block at the
end; nothing here needs watching while it runs.

    python edu/tests/run_phase3_verify.py
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

UNIT_TESTS = [
    "tests/test_edu_access.py", "tests/test_edu_launch.py", "tests/test_edu_verification.py",
    "tests/test_edu_store_identity.py", "tests/test_edu_activity_registry.py",
    "tests/test_edu_assignment_builder.py", "tests/test_edu_feature_gate.py",
    "tests/test_edu_selection.py", "tests/test_edu_routine_generator.py",
    "tests/test_edu_templates.py", "tests/test_edu_minutes.py",
    "tests/test_edu_builder_state.py", "tests/test_edu_program_ui.py",
    "tests/test_edu_engagement_cannot_become_minutes.py",
    "tests/test_edu_dashboards_distinguish_evidence.py",
]

#: Existing regression that must keep passing: the six shared application files the Center touches.
REGRESSION_TESTS = [
    "tests/test_home_destinations.py", "tests/test_home_page_registration.py",
    "tests/test_music_feature_icons.py", "tests/test_home_sidebar_policy.py",
]

#: Runners needing the local embedded PostgreSQL on 54333.
LOCAL_DB_RUNNERS = [
    ("schema verification", "edu/tests/run_schema_verification.py"),
    ("read-only entry", "edu/tests/run_read_only_entry.py"),
    ("pooled identity isolation", "edu/tests/run_pooled_identity_isolation.py"),
    ("pool behaviour", "edu/tests/run_pool_behaviour.py"),
    ("pool concurrency", "edu/tests/run_pool_concurrency.py"),
    ("self-registration D13", "edu/tests/run_self_registration_d13.py"),
    ("module shell", "edu/tests/run_module_shell.py"),
    ("launch and tracking", "edu/tests/run_launch_and_tracking.py"),
    ("integrated workflow", "edu/tests/run_integrated_workflow.py"),
    ("programs and scheduling", "edu/tests/run_programs_and_scheduling.py"),
    ("phase 3 expanded", "edu/tests/run_phase3_expanded.py"),
    ("dual-role writes", "edu/tests/run_dual_role_writes.py"),
    ("the owner's worked example", "edu/tests/run_worked_example.py"),
    ("schedule boundaries", "edu/tests/run_edu_schedule_boundaries.py"),
    ("practised work survives", "edu/tests/run_edu_practised_work_survives.py"),
    ("relationship store functions", "edu/tests/run_edu_relationship_store.py"),
    ("teacher progress dashboard", "edu/tests/run_edu_progress_dashboard.py"),
]

#: Self-contained suites: each builds its OWN PostgreSQL cluster (and PostgREST where it
#: needs one) from binaries it fetches itself, so none of them depends on the bootstrap
#: database on 54333 and none should be skipped when that fails to start. Linux only,
#: because the embedded-postgres and PostgREST builds fetched here are Linux builds.
POSTGREST_RUNNERS = [
    ("database security", "edu/tests/run_edu_db_security.py"),
    ("P1 workflow", "edu/tests/run_p1_workflow.py"),
    ("migrations 013-016 fresh + upgrade", "edu/tests/run_edu_migration_upgrade.py"),
    ("revocation, suspension and scope", "edu/tests/run_edu_revocation_and_status.py"),
    ("relationship lifecycle", "edu/tests/run_edu_relationship_lifecycle.py"),
]


#: Set once the bootstrap reports where it unpacked psycopg2, and handed to every runner after it.
EXTRA_PYTHONPATH: list[str] = []


def run(command: list[str], timeout: int) -> tuple[int, str]:
    env = dict(os.environ)
    if EXTRA_PYTHONPATH:
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            [*EXTRA_PYTHONPATH, existing] if existing else EXTRA_PYTHONPATH)
    try:
        proc = subprocess.run(
            [sys.executable, *command], cwd=str(REPO), capture_output=True, text=True,
            timeout=timeout, env=env,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


#: Lines that are never evidence of anything. Streamlit emits one per widget call when a module is
#: imported outside `streamlit run`, which is how every runner imports the UI -- hundreds of them
#: per run. The verdict for edu-phase3e reported "10 FAILURE(S)" for the worked example and then
#: showed 45 lines of this instead of the failures, which made the verdict unactionable.
NOISE = (
    "missing ScriptRunContext",
    "Session state does not function when running a script without",
    "to view a Streamlit app on a browser",
)


def _failure_detail(output: str, *, tail: int = 40) -> str:
    """The lines worth reading: every explicit failure, then the tail of what is left.

    Explicit failures are printed in full and first, because a runner that reports twenty of them
    would otherwise push its own summary out of a fixed-size tail.
    """
    lines = [ln for ln in output.splitlines() if not any(n in ln for n in NOISE)]
    # A failure and the indented detail printed under it are ONE finding. Splitting them --
    # which the first version of this did -- puts the explanation in a tail that then gets
    # truncated, so the verdict names a failing check and never says what the values were.
    flagged: list[str] = []
    rest: list[str] = []
    carry = False
    for ln in lines:
        if "[FAIL]" in ln or ln.startswith("  FAIL"):
            flagged.append(ln)
            carry = True
        elif carry and (ln.startswith("    ") or ln.startswith("\t")):
            flagged.append(ln)
        else:
            carry = False
            rest.append(ln)
    parts = []
    if flagged:
        parts.append("\n".join(flagged))
        parts.append("  ---")
    parts.append("\n".join(rest[-tail:]))
    return "\n".join(parts)


def summarise(output: str) -> str:
    r"""The one line that stands for a whole suite, chosen worst-news-first.

    The failure patterns come first on purpose. pytest ends with "5 failed, 448 passed in 20.23s",
    and a bare ``\d+ passed`` cannot match "5 failed" -- so it matched "448 passed in 20.23s" and
    the verdict read "448 passed" against a suite with five failures in it. A summary that drops
    the bad half of the news is worse than no summary.
    """
    for pattern in (r"\d+ failed[^\n]*", r"\d+ error(?:s|ed)?[^\n]*",
                    r"\d+ of \d+ (?:checks|expectations) passed", r"\d+ passed[^\n]*",
                    r"ALL CHECKS PASSED", r"\d+ FAILURE\(S\)"):
        found = re.findall(pattern, output)
        if found:
            return found[-1].strip()
    return "no summary line"


def main() -> int:
    results: list[tuple[str, bool, str]] = []
    details: dict[str, str] = {}

    def record(label: str, code: int, output: str) -> None:
        summary = summarise(output)
        # Last line of defence against a reassuring verdict for a failed run: if the process
        # exited non-zero but the chosen line mentions no failure, say so rather than printing a
        # count of passes next to the word FAIL and leaving the reader to reconcile them.
        if code != 0 and not any(w in summary.lower() for w in ("fail", "error", "skip", "timed out")):
            summary = f"{summary} (exit {code}: see detail)"
        results.append((label, code == 0, summary))
        details[label] = output

    code, output = run(["-m", "pytest", *UNIT_TESTS, "-q"], 900)
    record("education unit tests", code, output)

    code, output = run(["-m", "pytest", *REGRESSION_TESTS, "-q"], 900)
    record("shared-file regression", code, output)

    # Bring the local database up. If it will not come up, say so once and skip the runners that
    # need it rather than reporting twelve indistinguishable failures.
    #
    # The workspace path is required -- without it the bootstrap prints its usage and exits 2,
    # which is how the first run of this file reported twelve skips and no reason.
    workspace = os.environ.get("EDU_LOCAL_WORKSPACE") or str(
        Path(tempfile.gettempdir()) / "edu-local-verify")
    code, output = run(["edu/demo/bootstrap_local_db.py", workspace], 1200)
    record("local database bootstrap", code, output)
    database_up = code == 0

    # The VM's interpreter has no pip, so the bootstrap unpacks a psycopg2 wheel instead and says
    # where. Without passing that on, every database runner after this would import-error -- which
    # is exactly how the first two cloud runs reported twelve skips.
    for line in output.splitlines():
        if line.strip().startswith("PSYCOPG_SITE="):
            EXTRA_PYTHONPATH.append(line.split("=", 1)[1].strip())
    # Deliberately NOT falling back to <workspace>/site just because the directory exists.
    # A wheel can unpack cleanly and still be unusable -- a psycopg2 built for the wrong
    # architecture leaves a perfectly good pure-Python package whose C extension is missing.
    # Putting that on PYTHONPATH broke two suites that had been passing, because it shadowed
    # the working psycopg2 with one that imports as a package and dies on first use. The
    # PSYCOPG_SITE line above is printed by the bootstrap only after it has imported the
    # module, so it is the only claim worth acting on.

    for label, script in LOCAL_DB_RUNNERS:
        if not database_up:
            results.append((label, False, "skipped: the local database did not start"))
            continue
        code, output = run([script], 1500)
        record(label, code, output)

    if sys.platform.startswith("linux"):
        for label, script in POSTGREST_RUNNERS:
            code, output = run([script], 2400)
            record(label, code, output)
    else:
        for label, _ in POSTGREST_RUNNERS:
            results.append((label, True, "skipped: PostgREST has no Windows build"))

    # Leave no cluster running on a shared VM.
    if database_up:
        run(["edu/demo/bootstrap_local_db.py", workspace, "stop"], 300)

    print("\n=== PHASE 3 VERDICT ===")
    failed = 0
    for label, ok, note in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {note}")
        if not ok:
            failed += 1
    print(f"  {len(results) - failed} passed, {failed} failed")

    if failed:
        print("\n--- detail for each failure ---")
        for label, ok, _ in results:
            if not ok and label in details:
                print(f"\n## {label}")
                print(_failure_detail(details[label]))
    return failed


if __name__ == "__main__":
    sys.exit(main())
