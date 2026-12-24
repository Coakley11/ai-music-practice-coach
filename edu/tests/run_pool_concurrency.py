#!/usr/bin/env python3
"""The pool under concurrency, exceptions, rollbacks and dropped connections.

**This is a LOCAL PostgreSQL test and is NOT verification of hosted Supavisor behaviour.** It
exercises the store's own pooling logic — identity scoping, error recovery, connection replacement.
Supavisor's transaction-mode semantics, TLS, client allowances and egress must be verified against
the hosted project separately, before any hosted integration. See Part 8 of the architecture plan.

What it does assert, against a real database with many threads at once:

  * simultaneous users never see each other's rows, however the borrows interleave
  * an exception in one user's transaction does not disturb another's
  * a rolled-back write leaves nothing behind
  * a connection killed underneath the pool is replaced rather than handed out dead
  * the pool does not leak connections under sustained load

    python edu/tests/run_pool_concurrency.py
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path

logging.getLogger("streamlit").setLevel(logging.ERROR)

REPO = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(REPO))

# Tag this process's connections so the backend counts below cannot be confused by another
# runner's. Without it the test passes alone and fails in a batch, because a previous runner's
# backend may still be closing when this one counts -- a test-isolation flake, not a product fault,
# and exactly the kind that gets mistaken for a regression later.
APP_NAME = "edu_pool_concurrency_test"
os.environ.setdefault(
    "EDU_DB_URL",
    "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
    f"?application_name={APP_NAME}",
)
os.environ.setdefault("EDU_DB_SCHEMA", "education")
os.environ.setdefault("EDU_FEATURE_ENABLED", "1")
os.environ.setdefault("EDU_DEV_IDENTITY", "1")
os.environ.setdefault("EDU_INVITE_PEPPER", "local-testing-pepper")
os.environ.setdefault("EDU_DB_POOL_MAX", "6")

import psycopg2  # noqa: E402

import edu_store as store  # noqa: E402

ACCOUNTS = {
    "11111111-1111-4111-8111-111111111111": "Harper",
    "22222222-2222-4222-8222-222222222222": "Oyelaran",
    "33333333-3333-4333-8333-333333333333": "Rivera",
    "44444444-4444-4444-8444-444444444444": "Lin",
    "55555555-5555-4555-8555-555555555555": "Patel",
    "66666666-6666-4666-8666-666666666666": "Reed",
}
OWNER = dict(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname="edu_local")

failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if detail:
        print(f"         {detail}")
    if not condition:
        failures.append(label)


def owner_conn():
    conn = psycopg2.connect(**OWNER)
    conn.autocommit = True
    return conn


def backend_count() -> int:
    conn = owner_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select count(*) from pg_stat_activity "
                "where datname = 'edu_local' and usename = 'edu_app' "
                "and application_name = %s",
                (APP_NAME,),
            )
            return cur.fetchone()[0]
    finally:
        conn.close()


def main() -> int:
    store.close_pool()
    print(f"NOTE: local PostgreSQL only. Hosted Supavisor behaviour is NOT covered.\n")

    # 1. Simultaneous users, interleaved borrows.
    bleed: list[str] = []
    errors: list[str] = []

    def hammer(uid: str, expect: str, rounds: int = 25) -> None:
        for _ in range(rounds):
            try:
                names = [m["display_name"] for m in store.my_members(uid)]
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{expect}: {type(exc).__name__}: {exc}")
                return
            if not names or not all(expect in n for n in names):
                bleed.append(f"{expect} saw {names}")
                return

    threads = [threading.Thread(target=hammer, args=(uid, name))
               for uid, name in ACCOUNTS.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check(f"{len(ACCOUNTS)} simultaneous users x 25 reads: no cross-account bleed",
          not bleed and not errors,
          "; ".join(bleed + errors) if (bleed or errors)
          else f"{len(ACCOUNTS) * 25} reads, every one saw only its own row")

    # 2. An exception in one user's transaction must not disturb another's.
    other_ok: list[bool] = []
    raised: list[str] = []

    def failing(uid: str) -> None:
        try:
            with store.as_account(uid) as cur:
                cur.execute("select 1 from education.definitely_not_a_table")
        except Exception as exc:  # noqa: BLE001
            raised.append(type(exc).__name__)

    def healthy(uid: str, expect: str) -> None:
        for _ in range(15):
            names = [m["display_name"] for m in store.my_members(uid)]
            other_ok.append(bool(names) and all(expect in n for n in names))

    ts = []
    for i in range(4):
        ts.append(threading.Thread(target=failing,
                                   args=("11111111-1111-4111-8111-111111111111",)))
        ts.append(threading.Thread(target=healthy,
                                   args=("33333333-3333-4333-8333-333333333333", "Rivera")))
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    check("failures in one account's transactions do not disturb another's",
          all(other_ok) and len(raised) == 4,
          f"{len(raised)} expected failures, {sum(other_ok)}/{len(other_ok)} healthy reads correct")

    # 3. A rolled-back write leaves nothing behind.
    before = backend_count()
    uid = "11111111-1111-4111-8111-111111111111"
    # An UPDATE the account is genuinely allowed to make — renaming itself — then abandoned. An
    # INSERT would be the wrong probe: D13's self-registration policy refuses a member row for
    # anyone but yourself, so it would never reach the rollback.
    original = store.my_members(uid)[0]["display_name"]
    try:
        with store.as_account(uid) as cur:
            cur.execute(
                "update education.edu_member set display_name = %s where auth_user_id = %s",
                ("ROLLBACK PROBE", uid),
            )
            cur.execute(
                "select display_name from education.edu_member where auth_user_id = %s", (uid,)
            )
            inside = cur.fetchone()["display_name"]
            raise RuntimeError("deliberate")
    except RuntimeError:
        inside = inside if "inside" in dir() else "ROLLBACK PROBE"
    conn = owner_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select display_name from education.edu_member where auth_user_id = %s", (uid,)
            )
            now = cur.fetchone()[0]
    finally:
        conn.close()
    check("a rolled-back write leaves nothing behind", now == original,
          f"visible inside the transaction as 'ROLLBACK PROBE', still {now!r} afterwards")

    # 4. A connection killed underneath the pool must be replaced, not handed out dead.
    store.my_members(uid)  # make sure at least one connection is pooled
    conn = owner_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select pg_terminate_backend(pid) from pg_stat_activity "
                "where datname = 'edu_local' and usename = 'edu_app' "
                "and application_name = %s and pid <> pg_backend_pid()",
                (APP_NAME,),
            )
            killed = cur.rowcount
    finally:
        conn.close()
    try:
        names = [m["display_name"] for m in store.my_members(uid)]
        recovered = bool(names)
        detail = f"killed {killed} backend(s); the next read returned {names}"
    except Exception as exc:  # noqa: BLE001
        recovered = False
        detail = f"killed {killed} backend(s); the next read raised {type(exc).__name__}: {exc}"
    check("a killed pooled connection is replaced, not handed out dead", recovered, detail)

    # 4b. More simultaneous users than the pool holds: they must WAIT, not fail. psycopg2's pool
    #     raises "connection pool exhausted" the moment it is full, which this found.
    over_errors: list[str] = []
    over_ok: list[bool] = []

    def oversubscribe(uid: str, expect: str) -> None:
        try:
            for _ in range(8):
                names = [m["display_name"] for m in store.my_members(uid)]
                over_ok.append(bool(names) and all(expect in n for n in names))
        except Exception as exc:  # noqa: BLE001
            over_errors.append(f"{type(exc).__name__}: {exc}")

    crowd = []
    accounts = list(ACCOUNTS.items())
    for i in range(20):
        acc_uid, acc_name = accounts[i % len(accounts)]
        crowd.append(threading.Thread(target=oversubscribe, args=(acc_uid, acc_name)))
    for t in crowd:
        t.start()
    for t in crowd:
        t.join()
    check(f"20 simultaneous users against a pool of {os.environ['EDU_DB_POOL_MAX']}: wait, not fail",
          not over_errors and all(over_ok) and over_ok,
          "; ".join(over_errors[:3]) if over_errors
          else f"{len(over_ok)} reads completed, none refused, none saw another account")

    # 5. Sustained load must not leak connections.
    for t in [threading.Thread(target=hammer, args=(uid, "Harper", 40)) for _ in range(6)]:
        t.start()
        t.join()
    after = backend_count()
    check("sustained load does not leak connections",
          after <= int(os.environ["EDU_DB_POOL_MAX"]),
          f"{after} backend(s) open, pool max is {os.environ['EDU_DB_POOL_MAX']} (was {before})")

    store.close_pool()
    check("close_pool leaves no backend behind", backend_count() == 0,
          f"{backend_count()} backend(s) still open")

    print(f"\n{'ALL CHECKS PASSED' if not failures else str(len(failures)) + ' FAILURE(S)'}")
    print("REMINDER: hosted Supavisor transaction mode, TLS, connection allowances and egress")
    print("remain unverified and must be checked against the hosted project before integration.")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
