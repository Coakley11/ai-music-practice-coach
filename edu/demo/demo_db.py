#!/usr/bin/env python3
"""A tiny psql stand-in for the local demonstration database.

The embedded PostgreSQL build the bootstrap downloads is **server-only** — it ships `initdb`,
`postgres` and `pg_ctl` but no `psql`. Anything in the testing guide that needs ad-hoc SQL uses this
instead.

    python edu/demo/demo_db.py status                 # what is in the database
    python edu/demo/demo_db.py revoke                 # revoke every active enrolment
    python edu/demo/demo_db.py restore                # put them back
    python edu/demo/demo_db.py sql "select ..."       # anything else

Loopback only, and it refuses any other host, so it cannot be pointed at a real project by mistake.
"""

from __future__ import annotations

import os
import sys

URL = os.environ.get(
    "EDU_DEMO_ADMIN_URL", "postgresql://postgres:postgres@127.0.0.1:54333/edu_local"
)

STATUS_QUERIES = (
    ("tables", "select count(*) from pg_tables where schemaname = 'education'"),
    ("policies", "select count(*) from pg_policies where schemaname = 'education'"),
    ("RLS enabled", "select count(*) from pg_tables where schemaname = 'education' and rowsecurity"),
    (
        "RLS forced",
        "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'education' and c.relforcerowsecurity",
    ),
    ("members", "select count(*) from education.edu_member"),
    ("active enrolments", "select count(*) from education.edu_enrollment where status = 'active'"),
    ("revoked enrolments", "select count(*) from education.edu_enrollment where status = 'revoked'"),
    ("assignments", "select count(*) from education.edu_assignment"),
    ("evidence rows", "select count(*) from education.edu_evidence"),
)


def _connect():
    try:
        import psycopg2
    except ImportError:
        raise SystemExit(
            "psycopg2 is not installed for this interpreter.\n"
            f"  {sys.executable} -m pip install psycopg2-binary"
        ) from None
    if "@127.0.0.1" not in URL and "@localhost" not in URL:
        raise SystemExit("refusing to connect: this tool is for the local demo database only")
    conn = psycopg2.connect(URL)
    conn.autocommit = True
    return conn


def main() -> int:
    action = (sys.argv[1] if len(sys.argv) > 1 else "status").lower()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            if action == "status":
                for label, query in STATUS_QUERIES:
                    cur.execute(query)
                    print(f"  {label:<20} {cur.fetchone()[0]}")
            elif action == "revoke":
                cur.execute(
                    "update education.edu_enrollment set status = 'revoked' where status = 'active'"
                )
                print(f"  {cur.rowcount} enrolment(s) revoked")
            elif action == "restore":
                cur.execute(
                    "update education.edu_enrollment set status = 'active' "
                    "where status = 'revoked' and accepted_at is not null and consent_id is not null"
                )
                print(f"  {cur.rowcount} enrolment(s) restored")
                print("  (only those that were accepted AND consented; the CHECK constraint")
                print("   refuses to make an unconsented enrolment active, which is the point)")
            elif action == "sql":
                if len(sys.argv) < 3:
                    raise SystemExit('usage: demo_db.py sql "select ..."')
                cur.execute(sys.argv[2])
                if cur.description:
                    print("  " + " | ".join(c.name for c in cur.description))
                    for row in cur.fetchall():
                        print("  " + " | ".join(str(v) for v in row))
                else:
                    print(f"  {cur.rowcount} row(s) affected")
            else:
                raise SystemExit(__doc__)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
