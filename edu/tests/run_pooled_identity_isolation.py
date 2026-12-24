#!/usr/bin/env python3
"""Does an identity leak between transactions on a REUSED physical connection?

This is the security gate for transport B. The Supabase shared pooler in transaction mode hands the
same physical connection to different users' transactions in turn, so if `set local role` or the JWT
claims survived a transaction, one user's next query would run as somebody else. Pooling is only
safe if they do not.

Asserted here against the actual database, on ONE connection reused across many transactions:

  * claims set for teacher A do not survive into the next transaction
  * a transaction that sets nothing sees NO rows -- not the previous occupant's rows
  * a rolled-back transaction leaves no residue
  * alternating identities on one connection each see only their own row
  * the login role is restored after every transaction

    python edu/tests/run_pooled_identity_isolation.py
"""

from __future__ import annotations

import json
import sys

import psycopg2
import psycopg2.extras

APP_URL = "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
TEACHER_A = "11111111-1111-4111-8111-111111111111"
TEACHER_B = "22222222-2222-4222-8222-222222222222"
STUDENT_A = "33333333-3333-4333-8333-333333333333"


def become(cur, auth_user_id: str) -> None:
    """Exactly what edu_store.as_account does, and what PostgREST does per request."""
    cur.execute("set local search_path = education, public")
    cur.execute("set local role authenticated")
    cur.execute(
        "select set_config('request.jwt.claims', %s, true)",
        (json.dumps({"sub": auth_user_id, "role": "authenticated"}),),
    )


def visible_members(cur):
    """Names this transaction can read, or None if the schema is refused outright.

    Refusal is the stronger outcome and the one a bare pooled connection gets: `edu_app` is
    NOINHERIT, so without SET ROLE it holds none of `authenticated`'s privileges and cannot even
    resolve the schema name.
    """
    try:
        cur.execute("select display_name from education.edu_member order by display_name")
    except psycopg2.errors.InsufficientPrivilege:
        return None
    return [r["display_name"] for r in cur.fetchall()]


def context(cur) -> tuple[str, str]:
    cur.execute(
        "select current_user::text as who, "
        "coalesce(current_setting('request.jwt.claims', true), '') as claims"
    )
    row = cur.fetchone()
    return row["who"], row["claims"]


def main() -> int:
    failures: list[str] = []

    def check(label: str, condition: bool, detail: str = "") -> None:
        print(f"[{'PASS' if condition else 'FAIL'}] {label}")
        if detail:
            print(f"         {detail}")
        if not condition:
            failures.append(label)

    conn = psycopg2.connect(APP_URL)
    conn.autocommit = False
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Transaction 1 — teacher A.
        become(cur, TEACHER_A)
        who_a, claims_a = context(cur)
        seen_a = visible_members(cur)
        conn.commit()
        check("transaction 1: A runs as `authenticated` with A's claims",
              who_a == "authenticated" and TEACHER_A in claims_a,
              f"current_user={who_a}, sees {seen_a}")

        # Transaction 2 — SAME connection, nothing set. The pooler's next tenant.
        who_bare, claims_bare = context(cur)
        seen_bare = visible_members(cur)
        conn.rollback()  # the refusal aborts the transaction; clear it before continuing
        check("transaction 2: the role is back to the login role",
              who_bare == "edu_app", f"current_user={who_bare}")
        check("transaction 2: A's claims did NOT survive the commit",
              TEACHER_A not in claims_bare, f"claims={claims_bare or 'empty'}")
        check("transaction 2: a tenant that sets nothing is REFUSED the schema",
              seen_bare is None,
              "permission denied for schema education -- stronger than returning zero rows"
              if seen_bare is None else f"sees {seen_bare}")

        # Transaction 3 — teacher B on the same connection.
        become(cur, TEACHER_B)
        seen_b = visible_members(cur)
        conn.commit()
        check("transaction 3: B sees only B, never A",
              seen_b and all("Oyelaran" in n for n in seen_b), f"sees {seen_b}")

        # Transaction 4 — a rollback must leave no residue.
        become(cur, STUDENT_A)
        seen_s = visible_members(cur)
        conn.rollback()
        who_after, claims_after = context(cur)
        conn.commit()
        check("transaction 4: a student sees only themselves",
              seen_s and all("Rivera" in n for n in seen_s), f"sees {seen_s}")
        check("transaction 4: rollback leaves no role or claim residue",
              who_after == "edu_app" and STUDENT_A not in claims_after,
              f"current_user={who_after}, claims={claims_after or 'empty'}")

        # Many alternating tenants on the one connection, as a pooler would.
        bleed = []
        for index in range(12):
            uid, expect = ((TEACHER_A, "Harper") if index % 2 == 0 else (TEACHER_B, "Oyelaran"))
            become(cur, uid)
            seen = visible_members(cur)
            conn.commit()
            if not seen or not all(expect in n for n in seen):
                bleed.append(f"turn {index}: expected {expect}, saw {seen}")
        check("12 alternating tenants on one connection: no bleed",
              not bleed, "\n         ".join(bleed) if bleed else "every turn saw only its own row")

        # The connection must never have been able to ignore policies in the first place.
        cur.execute(
            "select rolsuper, rolbypassrls from pg_roles where rolname = current_user"
        )
        role = cur.fetchone()
        conn.commit()
        check("the pooled login role is neither SUPERUSER nor BYPASSRLS",
              not role["rolsuper"] and not role["rolbypassrls"],
              f"rolsuper={role['rolsuper']}, rolbypassrls={role['rolbypassrls']}")
    finally:
        conn.close()

    print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
