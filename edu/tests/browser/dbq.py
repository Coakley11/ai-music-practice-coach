#!/usr/bin/env python3
"""One scalar out of the education database, for the browser acceptance harness.

Two modes, and the difference is the whole reason this exists:

* ``admin``   - connects as the superuser and sees everything. Ground truth about what the
  application actually wrote, independent of what any page claimed.
* ``account`` - connects through ``edu_store.as_account`` as a specific fictional person, so the
  row-level-security policies apply. This is what "verify the resulting permissions and accessible
  records" means: the answer is what that account can really read, not what an error message said.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

ADMIN_URL = os.environ.get(
    "EDU_DEMO_ADMIN_URL", "postgresql://postgres:postgres@127.0.0.1:54333/edu_local")


def _first(row) -> str:
    if row is None:
        return ""
    if hasattr(row, "values"):
        values = list(row.values())
        return "" if not values else str(values[0])
    return str(row[0])


def main() -> int:
    mode = sys.argv[1]
    if mode == "admin":
        import psycopg2

        with psycopg2.connect(ADMIN_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(sys.argv[2])
                print("VALUE=" + _first(cur.fetchone()))
        return 0

    import edu_store as store

    with store.as_account(sys.argv[2]) as cur:
        cur.execute(sys.argv[3])
        print("VALUE=" + _first(cur.fetchone()))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR={type(exc).__name__}: {exc}")
        sys.exit(1)
