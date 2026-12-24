#!/usr/bin/env python3
"""One unattended Phase 2 verification with a concise verdict. Intended for the cloud VM.

Linux only for the last two: the database security suite and the P1 workflow both drive PostgREST,
which has no Windows build.

This replaced a shell script. The script was committed with CRLF line endings and died on the VM at
`set -u` before running anything — a Python runner cannot hit that, and matches every other runner
here.

    python edu/tests/run_phase2_verify.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

UNIT_TESTS = [
    "tests/test_edu_access.py", "tests/test_edu_launch.py", "tests/test_edu_verification.py",
    "tests/test_edu_store_identity.py", "tests/test_edu_activity_registry.py",
    "tests/test_edu_assignment_builder.py", "tests/test_edu_feature_gate.py",
]

RUNNERS = [
    ("database security", ["edu/tests/run_edu_db_security.py"]),
    ("P1 workflow", ["edu/tests/run_p1_workflow.py"]),
]


def run(command: list[str], timeout: int) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            [sys.executable, *command], cwd=str(REPO), capture_output=True, text=True,
            timeout=timeout,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


def summarise(output: str) -> str:
    # Each runner phrases its verdict differently; "expectations passed" was missed once, which
    # reported a real pass as "no summary line" and looked exactly like a suite that had skipped.
    for pattern in (r"\d+ of \d+ (?:checks|expectations) passed", r"\d+ passed[^\n]*",
                    r"ALL CHECKS PASSED", r"\d+ FAILURE\(S\)"):
        found = re.findall(pattern, output)
        if found:
            return found[-1].strip()
    return "no summary line"


def main() -> int:
    results: list[tuple[str, bool, str]] = []
    details: dict[str, str] = {}

    code, output = run(["-m", "pytest", *UNIT_TESTS, "-q"], 600)
    results.append(("education unit tests", code == 0, summarise(output)))
    details["education unit tests"] = output

    for label, command in RUNNERS:
        code, output = run(command, 1500)
        results.append((label, code == 0, summarise(output)))
        details[label] = output

    print("\n=== PHASE 2 VERDICT ===")
    failed = 0
    for label, ok, note in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}: {note}")
        if not ok:
            failed += 1
    print(f"  {len(results) - failed} passed, {failed} failed")

    if failed:
        print("\n--- detail for the first failure ---")
        for label, ok, _ in results:
            if not ok:
                print(f"## {label}")
                print("\n".join(details[label].splitlines()[-40:]))
                break
    return failed


if __name__ == "__main__":
    sys.exit(main())
