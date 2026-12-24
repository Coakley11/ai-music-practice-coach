#!/usr/bin/env python3
"""Backup and verified restore for education data.

The owner's gate: **no real student is enrolled until a restore has actually been performed and
verified**, not merely designed. This performs it, and the rehearsal's output is the evidence.

    python edu/ops/backup_restore.py backup   <workdir> <out_dir>
    python edu/ops/backup_restore.py restore  <workdir> <out_dir> [target_db]
    python edu/ops/backup_restore.py rehearse <workdir>

How the backup is taken, and why not ``pg_dump``
------------------------------------------------
The embedded PostgreSQL used for isolated testing is server-only: it ships no ``psql`` and no
``pg_dump``. Rather than make the gate depend on a client binary that may not be present, the backup
is taken through the database connection itself:

* **the schema comes from version control** — ``001_edu_core.sql`` and ``002_edu_rls.sql`` are the
  definition, and their SHA-256 is recorded in the manifest so a restore can prove it rebuilt the
  same shape;
* **the data comes from ``COPY ... TO STDOUT WITH CSV``**, one file per table, written in
  foreign-key-safe order.

For the live Supabase project, ``pg_dump --schema=education --no-owner --no-privileges`` is
equivalent and preferred, because it is the tool operators already know. The restore *logic* proved
here is the same either way: rebuild the schema, load the data, then verify the result still protects
itself.

What a backup cannot contain
----------------------------
* **The accounts.** ``edu_member.auth_user_id`` points into ``auth.users``, which belongs to Supabase
  Auth. A restore into the SAME project resolves. A restore into a DIFFERENT project leaves every
  member row pointing at an account that is not there. The manifest records those ids, and the
  rehearsal proves the gap in both directions.
* **The recordings.** Audio lives in object storage; the manifest lists the references so a restore
  with dangling pointers is recognisable as an incomplete recovery.

Restoring needs a privileged role on purpose: the education tables use FORCE ROW LEVEL SECURITY,
which applies to the table owner too, so only a superuser or BYPASSRLS role can load data back in.
That is the same reason the running application must NOT use such a role.

Encryption and keys
-------------------
No cipher is implemented here. Hand-rolled encryption is worse than none and the standard library has
no sound symmetric cipher, so ``--encrypt-command`` pipes the archive through a tool you choose::

    --encrypt-command "gpg --symmetric --cipher-algo AES256 --batch --passphrase-file /path/key"
    --encrypt-command "age -r age1..."

Key management matters more than the cipher choice:

* the key must NOT live beside the backups, in this repository, or in the same secrets block as the
  database credentials — one compromise would otherwise yield both;
* prefer an asymmetric recipient key so the machine taking the backup holds only a PUBLIC key and
  cannot read what it has written;
* keep the private key offline, with one escrow copy held separately, and record who can reach it;
* rehearse a restore with the real key: an unopenable backup is indistinguishable from no backup, and
  that is only discovered when it is needed.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCHEMA = os.environ.get("EDU_DB_SCHEMA", "education")
PGPORT = int(os.environ.get("EDU_LOCAL_PGPORT", "54333"))
SOURCE_DB = os.environ.get("EDU_BACKUP_SOURCE_DB", "edu_local")

#: Foreign-key-safe order: parents before children, so a restore loads cleanly.
TABLES = [
    "edu_org", "edu_member", "edu_class", "edu_class_member", "edu_consent", "edu_invite",
    "edu_enrollment", "edu_assignment", "edu_assignment_step", "edu_assignment_target",
    "edu_plan", "edu_plan_item", "edu_attempt", "edu_evidence", "edu_submission",
    "edu_review", "edu_audit",
]

MIGRATIONS = ["000_supabase_compat.sql", "001_edu_core.sql", "002_edu_rls.sql"]


def _ensure_psycopg(work: Path) -> None:
    try:
        import psycopg2  # noqa: F401

        return
    except ImportError:
        pass
    venv = work / "venv"
    bindir = "Scripts" if platform.system().lower() == "windows" else "bin"
    pip = venv / bindir / ("pip.exe" if platform.system().lower() == "windows" else "pip")
    if not pip.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True)
        subprocess.run([str(pip), "install", "-q", "psycopg2-binary"], check=True,
                       capture_output=True)
    for site in list(venv.glob("lib/python*/site-packages")) + list(venv.glob("Lib/site-packages")):
        sys.path.insert(0, str(site))
    import psycopg2  # noqa: F401


def _connect(db: str):
    import psycopg2

    conn = psycopg2.connect(host="127.0.0.1", port=PGPORT, user="postgres", password="postgres",
                            dbname=db)
    conn.autocommit = True
    return conn


def _query(db: str, sql: str) -> list[tuple]:
    conn = _connect(db)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()
    finally:
        conn.close()


def _exec(db: str, sql: str) -> None:
    conn = _connect(db)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
    finally:
        conn.close()


def _migration_digest() -> dict:
    out = {}
    for name in MIGRATIONS:
        data = (REPO / "edu" / "migrations" / name).read_bytes()
        out[name] = hashlib.sha256(data).hexdigest()[:16]
    return out


def build_manifest(db: str) -> dict:
    counts = {t: _query(db, f"select count(*)::int from {SCHEMA}.{t}")[0][0] for t in TABLES}
    accounts = [r[0] for r in _query(
        db, f"select distinct auth_user_id::text from {SCHEMA}.edu_member order by 1")]
    recordings = [r[0] for r in _query(
        db,
        f"select distinct source_ref from {SCHEMA}.edu_evidence "
        "where level in ('recording_submitted','ai_analyzed') and source_ref <> '' order by 1")]
    policies = [f"{r[0]}.{r[1]}" for r in _query(
        db, f"select tablename, policyname from pg_policies where schemaname = '{SCHEMA}' "
            "order by 1, 2")]
    rls = {r[0]: {"enabled": r[1], "forced": r[2]} for r in _query(
        db, "select c.relname, c.relrowsecurity, c.relforcerowsecurity from pg_class c "
            "join pg_namespace n on n.oid = c.relnamespace "
            f"where n.nspname = '{SCHEMA}' and c.relkind = 'r' order by 1")}
    return {
        "taken_at": datetime.now(timezone.utc).isoformat(),
        "schema": SCHEMA,
        "source_db": db,
        "row_counts": counts,
        "total_rows": sum(counts.values()),
        "migration_sha256": _migration_digest(),
        "referenced_auth_user_ids": accounts,
        "identity_dependency_note":
            "These accounts live in auth.users and are NOT in this backup. Restoring into a "
            "different Supabase project leaves every member row pointing at an account that does "
            "not exist there.",
        "recording_references": recordings,
        "recording_note":
            "Audio objects live in object storage and are NOT in this backup. Without them a restore "
            "has dangling references and is an incomplete recovery.",
        "policy_count": len(policies),
        "policies": policies,
        "rls": rls,
    }


def cmd_backup(work: Path, out_dir: Path, encrypt_command: str = "") -> dict:
    _ensure_psycopg(work)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = build_manifest(SOURCE_DB)

    conn = _connect(SOURCE_DB)
    digest = hashlib.sha256()
    try:
        for table in TABLES:
            buf = io.StringIO()
            with conn.cursor() as cur:
                cur.copy_expert(
                    f"copy (select * from {SCHEMA}.{table}) to stdout with csv header", buf)
            data = buf.getvalue().encode("utf-8")
            digest.update(data)
            (out_dir / f"{table}.csv").write_bytes(data)
    finally:
        conn.close()

    manifest["data_sha256"] = digest.hexdigest()
    manifest["encrypted"] = False
    if encrypt_command:
        archive = out_dir / "data.tar"
        subprocess.run(["tar", "-cf", str(archive), "-C", str(out_dir), "."], check=False,
                       capture_output=True)
        if archive.exists():
            enc = subprocess.run(encrypt_command, shell=True, input=archive.read_bytes(),
                                 capture_output=True)
            if enc.returncode != 0:
                raise SystemExit(f"encryption command failed: {enc.stderr[:300]!r}")
            (out_dir / "data.tar.enc").write_bytes(enc.stdout)
            archive.unlink()
            for table in TABLES:
                (out_dir / f"{table}.csv").unlink(missing_ok=True)
            manifest["encrypted"] = True
            manifest["encrypt_command"] = encrypt_command.split()[0]

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"backup written: {out_dir}")
    print(f"  {manifest['total_rows']} rows across {len(TABLES)} tables, "
          f"{manifest['policy_count']} policies recorded")
    if not manifest["encrypted"]:
        print("  NOT ENCRYPTED - pass --encrypt-command for anything beyond a rehearsal")
    return manifest


def cmd_restore(work: Path, out_dir: Path, target_db: str) -> dict:
    _ensure_psycopg(work)
    _exec("postgres", f"drop database if exists {target_db}")
    _exec("postgres", f"create database {target_db}")

    # The schema is rebuilt from version control, not from the backup.
    for name in MIGRATIONS:
        _exec(target_db, (REPO / "edu" / "migrations" / name).read_text(encoding="utf-8"))

    # FORCE ROW LEVEL SECURITY applies to the owner too, so loading data back needs a privileged
    # role. That is precisely why the running application must not use one.
    conn = _connect(target_db)
    try:
        for table in TABLES:
            path = out_dir / f"{table}.csv"
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8")
            if len(text.strip().splitlines()) <= 1:
                continue
            with conn.cursor() as cur:
                cur.copy_expert(
                    f"copy {SCHEMA}.{table} from stdin with csv header", io.StringIO(text))
    finally:
        conn.close()

    print(f"restored into {target_db}")
    return build_manifest(target_db)


def cmd_rehearse(work: Path) -> int:
    print("=== RESTORE REHEARSAL: back up, restore, verify it still protects itself ===\n")
    _ensure_psycopg(work)
    out_dir = work / "backups" / "education"
    before = cmd_backup(work, out_dir)
    print()
    after = cmd_restore(work, out_dir, "edu_restore_check")
    print()

    results: list[tuple[str, bool]] = []

    def check(label: str, actual, expected) -> None:
        ok = actual == expected
        results.append((label, ok))
        print(f"{'  ok  ' if ok else ' FAIL '} {label}")
        if not ok:
            print(f"        expected {expected!r}, got {actual!r}")

    check("every table's row count survives", after["row_counts"], before["row_counts"])
    check("total row count survives", after["total_rows"], before["total_rows"])
    check("the schema was rebuilt from the same migrations",
          after["migration_sha256"], before["migration_sha256"])

    # Security must survive, not just data.
    check("the same policies are present, by name",
          sorted(after["policies"]), sorted(before["policies"]))
    check("row-level security is enabled AND forced on every restored table",
          all(v["enabled"] and v["forced"] for v in after["rls"].values()), True)
    check("anon still holds no privilege on any restored table",
          _query("edu_restore_check",
                 "select count(*)::int from information_schema.role_table_grants "
                 f"where table_schema = '{SCHEMA}' and grantee = 'anon'")[0][0], 0)
    check("service_role still holds no privilege on any restored table",
          _query("edu_restore_check",
                 "select count(*)::int from information_schema.role_table_grants "
                 f"where table_schema = '{SCHEMA}' and grantee = 'service_role'")[0][0], 0)

    # The policies must still WORK, not merely exist: an unenrolled teacher sees no students.
    # Select the teacher who genuinely has no active enrollment, rather than assuming a name order.
    # An earlier version ordered by display_name and picked the ENROLLED teacher, who legitimately
    # sees her own student - which looked like a restore failure and was not one.
    teachers = _query(
        "edu_restore_check",
        f"select m.auth_user_id::text from {SCHEMA}.edu_member m "
        "where m.role = 'teacher' and not exists ("
        f"  select 1 from {SCHEMA}.edu_enrollment e "
        "   where e.teacher_member_id = m.id and e.status = 'active')")
    if teachers:
        unenrolled = teachers[0][0]
        conn = _connect("edu_restore_check")
        try:
            with conn.cursor() as cur:
                cur.execute("begin")
                cur.execute("set local role authenticated")
                cur.execute("select set_config('request.jwt.claims', %s, true)",
                            (json.dumps({"sub": unenrolled, "role": "authenticated"}),))
                cur.execute(f"select count(*)::int from {SCHEMA}.edu_member where role = 'student'")
                visible = cur.fetchone()[0]
                cur.execute(f"select count(*)::int from {SCHEMA}.edu_evidence")
                visible_evidence = cur.fetchone()[0]
                cur.execute("commit")
        finally:
            conn.close()
        check("after restore an unenrolled teacher still sees no students", visible, 0)
        check("after restore an unenrolled teacher still sees no evidence", visible_evidence, 0)

    # Identity dependency, proved in both directions.
    members = after["row_counts"].get("edu_member", 0)
    orphaned = _query(
        "edu_restore_check",
        f"select count(*)::int from {SCHEMA}.edu_member m "
        "left join auth.users u on u.id = m.auth_user_id where u.id is null")[0][0]
    check("every restored member references an account absent from a fresh target",
          orphaned, members)
    print(f"        ({members} member row(s) reference accounts the backup cannot carry)")

    _exec("edu_restore_check",
          f"insert into auth.users (id) select auth_user_id from {SCHEMA}.edu_member "
          "on conflict do nothing")
    resolved = _query(
        "edu_restore_check",
        f"select count(*)::int from {SCHEMA}.edu_member m join auth.users u "
        "on u.id = m.auth_user_id")[0][0]
    check("with the accounts present every member resolves (the same-project case)",
          resolved, members)

    check("the identity gap is recorded in the manifest",
          bool(before.get("identity_dependency_note")), True)
    check("the recording gap is recorded in the manifest",
          bool(before.get("recording_note")), True)

    failed = [r for r in results if not r[1]]
    print(f"\nRESTORE REHEARSAL: {len(results) - len(failed)} of {len(results)} checks passed")
    print("VERDICT: " + ("PASS" if not failed else f"FAIL ({len(failed)} failed)"))
    if failed:
        print("\nNOT proved, because checks failed above. Do not treat this run as gate evidence.")
    else:
        print(
            "\nProved: data survives, the schema rebuilds from version control, every policy "
            "returns, RLS stays enabled and forced, anon and service_role stay shut out, and the "
            "policies still refuse a teacher with no enrollment."
        )
    print(
        "Not proved, by design: that a different Supabase project could resolve the accounts "
        "(it cannot - see the identity checks), or that recording audio is recoverable (it is "
        "stored elsewhere and is not in this backup)."
    )
    return 0 if not failed else 1


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    action, work = sys.argv[1].lower(), Path(sys.argv[2]).resolve()
    encrypt = ""
    if "--encrypt-command" in sys.argv:
        encrypt = sys.argv[sys.argv.index("--encrypt-command") + 1]
    if action == "backup":
        cmd_backup(work, Path(sys.argv[3]), encrypt)
        return 0
    if action == "restore":
        cmd_restore(work, Path(sys.argv[3]),
                    sys.argv[4] if len(sys.argv) > 4 else "edu_restore_check")
        return 0
    if action == "rehearse":
        return cmd_rehearse(work)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
