#!/usr/bin/env python3
"""The pooled store: does it reuse connections, survive reruns, and still isolate identities?

Transport B's whole feasibility argument rests on connection economy. Before the pool, every
operation opened its own connection and the Center performs nine reads just to decide what to show.
This measures the real thing through ``edu_store``:

  * a page load's worth of reads uses a bounded number of backends, not one per read
  * repeated "reruns" reuse the same backends instead of accumulating
  * identity still cannot bleed between borrows
  * an error inside a borrow returns a usable connection, not an aborted one

    python edu/tests/run_pool_behaviour.py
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
os.environ.setdefault("EDU_DB_POOL_MAX", "4")

import edu_store as store  # noqa: E402

TEACHER_A = "11111111-1111-4111-8111-111111111111"
TEACHER_B = "22222222-2222-4222-8222-222222222222"

failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if detail:
        print(f"         {detail}")
    if not condition:
        failures.append(label)


def backend_pid(auth_user_id: str) -> int:
    with store.as_account(auth_user_id) as cur:
        cur.execute("select pg_backend_pid() as pid")
        return cur.fetchone()["pid"]


def page_load(auth_user_id: str) -> tuple[list[int], int]:
    """The nine reads the Center performs when it opens, and the backends they used."""
    pids: list[int] = []
    for fn in (
        lambda: store.my_members(auth_user_id),
        lambda: store.member_id_for(auth_user_id, "teacher"),
        lambda: store.member_id_for(auth_user_id, "student"),
        lambda: store.teacher_students(auth_user_id),
        lambda: store.teacher_pending_invites(auth_user_id),
        lambda: store.teacher_assignments(auth_user_id),
        lambda: store.submissions_for_teacher(auth_user_id),
        lambda: store.student_assignments(auth_user_id),
        lambda: store.my_feedback(auth_user_id),
    ):
        fn()
        pids.append(backend_pid(auth_user_id))
    return pids, len(set(pids))


def main() -> int:
    store.close_pool()

    pids, distinct = page_load(TEACHER_A)
    check("a page load's reads share a small number of backends",
          distinct <= int(os.environ["EDU_DB_POOL_MAX"]),
          f"{len(pids)} reads used {distinct} backend(s), pool max is {os.environ['EDU_DB_POOL_MAX']}")

    # Ten "reruns" — Streamlit re-executes the script but does not re-import the module, so the
    # module-level pool must still be the same one.
    seen: set[int] = set()
    for _ in range(10):
        _, _ = page_load(TEACHER_A)
        seen.add(backend_pid(TEACHER_A))
    check("ten reruns do not accumulate connections",
          len(seen) <= int(os.environ["EDU_DB_POOL_MAX"]),
          f"{len(seen)} distinct backend(s) across 10 reruns")

    # Identity isolation through the pool, alternating tenants.
    bleed = []
    for index in range(20):
        uid, expect = ((TEACHER_A, "Harper") if index % 2 == 0 else (TEACHER_B, "Oyelaran"))
        names = [m["display_name"] for m in store.my_members(uid)]
        if not names or not all(expect in n for n in names):
            bleed.append(f"turn {index}: expected {expect}, saw {names}")
    check("20 alternating tenants through the pool: no bleed",
          not bleed, "\n         ".join(bleed) if bleed else "every borrow saw only its own row")

    # An error inside a borrow must not poison the connection for the next caller.
    try:
        with store.as_account(TEACHER_A) as cur:
            cur.execute("select 1 from education.no_such_table")
    except Exception as exc:
        kind = type(exc).__name__
    else:
        kind = "no error raised"
    still_works = [m["display_name"] for m in store.my_members(TEACHER_A)]
    check("a failed borrow returns a usable connection",
          bool(still_works), f"after {kind}, the next read returned {still_works}")

    store.close_pool()
    check("close_pool releases everything", store._POOL is None)

    print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
