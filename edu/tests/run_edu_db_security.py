#!/usr/bin/env python3
"""Education database security QA: throwaway Postgres + PostgREST, the edu_ schema, fictional adults.

Why this exists: application unit tests cannot prove row-level security, and the owner requires the
real database tests before P1. This reproduces how Supabase exposes tables — the anon /
authenticated / service_role roles, PostgREST in front of them, and HS256 JWTs — with no Supabase
project, no Docker, no root and no cost. Everything lives under one temporary directory and is
removed at the end.

The user-space binary approach is borrowed, with thanks, from the Songs Catalog isolation session's
``scripts/qa_db/run_db_isolation_qa.py``. This is a separate copy with its own workdir, its own
ports, its own database and its own accounts, exactly as that session asked: it never touches theirs.

Honest limits, stated because they matter:
  * Supabase Auth (GoTrue) is NOT reproduced. The JWTs here are minted by the test, so this proves
    what the policies do with a given claim set, not that Supabase issues those claims correctly.
  * Supabase's platform adds its own grants and extensions; a real project is still the final check
    (docs/EDU_P0_SETUP_CHECKLIST.md section 7).

Run:
    python edu/tests/run_edu_db_security.py [workdir]
Environment:
    EDU_PGPORT   (default 54331)   EDU_RESTPORT (default 33331)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/edu_db_security").resolve()
PGPORT = int(os.environ.get("EDU_PGPORT", "54331"))
def _free_port(preferred: int) -> int:
    """A leftover process from an earlier job can hold the preferred port; fall back to a free one."""
    import socket

    for candidate in (preferred, 0):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", candidate))
                return sock.getsockname()[1]
            except OSError:
                continue
    return preferred


RESTPORT = _free_port(int(os.environ.get("EDU_RESTPORT", "33331")))
DBNAME = "edu_security_qa"
JWT_SECRET = "edu-qa-only-not-a-production-secret-0123456789abcdef"

# Fictional adults. These UUIDs must match edu/tests/rls_matrix.sql.
ACTORS = {
    "teacher_a": "11111111-1111-4111-8111-111111111111",
    "teacher_b": "22222222-2222-4222-8222-222222222222",
    "student_a": "33333333-3333-4333-8333-333333333333",
    "student_b": "44444444-4444-4444-8444-444444444444",
    "student_c": "55555555-5555-4555-8555-555555555555",
    "admin": "66666666-6666-4666-8666-666666666666",
}

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, actual, expected) -> None:
    ok = actual == expected
    RESULTS.append((label, ok, "" if ok else f"expected {expected!r}, got {actual!r}"))


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=180) as response:  # noqa: S310 - pinned official hosts
        return response.read()


def fetch_binaries() -> tuple[Path, Path]:
    """Postgres from Maven Central (zonky embedded builds) and the static PostgREST release."""
    pg_dir, rest_dir = WORK / "pg", WORK / "postgrest"
    if not (pg_dir / "bin" / "initdb").exists():
        base = ("https://repo1.maven.org/maven2/io/zonky/test/postgres/"
                "embedded-postgres-binaries-linux-amd64")
        meta = _get(f"{base}/maven-metadata.xml").decode()
        versions = re.findall(r"<version>([^<]+)</version>", meta)
        ver = [v for v in versions if v.startswith("16.")][-1]
        jar = _get(f"{base}/{ver}/embedded-postgres-binaries-linux-amd64-{ver}.jar")
        import zipfile

        with zipfile.ZipFile(io.BytesIO(jar)) as z:
            inner = [n for n in z.namelist() if n.endswith(".txz") or n.endswith(".tar.xz")][0]
            data = z.read(inner)
        pg_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as t:
            t.extractall(pg_dir, filter="tar")
    if not (rest_dir / "postgrest").exists():
        rest_dir.mkdir(parents=True, exist_ok=True)
        blob = _get(
            "https://github.com/PostgREST/postgrest/releases/download/v16.8/"
            "postgrest-v16.8-linux-static-x86-64.tar.xz"
        )
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:xz") as t:
            t.extractall(rest_dir, filter="tar")
        (rest_dir / "postgrest").chmod(0o755)
    return pg_dir, rest_dir / "postgrest"


def sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ensure_psycopg():
    """The embedded Postgres build has no psql, so SQL goes through psycopg2 in a private venv."""
    try:
        import psycopg2  # noqa: F401

        return
    except Exception:  # noqa: BLE001
        # Not just ImportError. A psycopg2 built for the wrong architecture imports as a package
        # and then fails reaching its C extension, and anything it left behind would shadow the
        # working copy this function is about to install.
        for name in [n for n in list(sys.modules) if n == "psycopg2" or n.startswith("psycopg2.")]:
            del sys.modules[name]
    venv = WORK / "venv"
    sh([sys.executable, "-m", "venv", str(venv)])
    pip = venv / "bin" / "pip"
    r = sh([str(pip), "install", "-q", "psycopg2-binary"])
    if r.returncode != 0:
        raise RuntimeError("pip psycopg2-binary: " + (r.stderr or r.stdout)[-300:])
    for site in venv.glob("lib/python*/site-packages"):
        sys.path.insert(0, str(site))
    import psycopg2  # noqa: F401


class Cluster:
    def __init__(self, pg: Path):
        self.pg = pg
        self.data = WORK / "pgdata"
        self.sock = WORK / "sock"
        self.notices: list[str] = []

    def start(self) -> None:
        self.sock.mkdir(parents=True, exist_ok=True)
        r = sh([str(self.pg / "bin" / "initdb"), "-D", str(self.data), "-U", "postgres",
                "--auth=trust", "-E", "UTF8"])
        if not (self.data / "PG_VERSION").exists():
            raise RuntimeError("initdb failed: " + r.stderr[:400])
        r = sh([str(self.pg / "bin" / "pg_ctl"), "-D", str(self.data), "-w",
                "-l", str(WORK / "postgres.log"),
                "-o", f"-p {PGPORT} -k {self.sock} -c listen_addresses=127.0.0.1", "start"])
        if r.returncode != 0:
            raise RuntimeError("pg_ctl start failed: " + (r.stderr or r.stdout)[:400])

    def stop(self) -> None:
        sh([str(self.pg / "bin" / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "stop"])

    def connect(self, db: str = DBNAME):
        """A plain autocommit connection.

        Deliberately NOT used as a context manager: psycopg2's `with conn` opens a transaction
        block, and CREATE DATABASE cannot run inside one.
        """
        import psycopg2

        conn = psycopg2.connect(host=str(self.sock), port=PGPORT, user="postgres", dbname=db)
        conn.autocommit = True
        return conn

    def run_sql(self, sql: str, *, db: str = DBNAME) -> str:
        """Execute SQL; returns "" on success or the error text on failure.

        Notices are collected because the matrix and the probe report their tallies through one.
        """
        conn = None
        try:
            conn = self.connect(db)
            cur = conn.cursor()
            cur.execute(sql)
            self.notices = list(conn.notices)
            cur.close()
            return ""
        except Exception as exc:  # noqa: BLE001
            return str(exc)
        finally:
            if conn is not None:
                conn.close()

    def run_file(self, path: Path, *, db: str = DBNAME) -> str:
        return self.run_sql(path.read_text(encoding="utf-8"), db=db)

    def query(self, sql: str, *, db: str = DBNAME) -> list[tuple]:
        conn = self.connect(db)
        try:
            cur = conn.cursor()
            cur.execute(sql)
            out = cur.fetchall()
            cur.close()
            return out
        finally:
            conn.close()


def jwt(sub: str, role: str = "authenticated") -> str:
    """Minimal HS256 token, shaped like the one Supabase would issue."""
    def seg(obj) -> bytes:
        return base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode()).rstrip(b"=")

    head = seg({"alg": "HS256", "typ": "JWT"})
    body = seg({"sub": sub, "role": role, "exp": int(time.time()) + 3600})
    signing = head + b"." + body
    sig = base64.urlsafe_b64encode(
        hmac.new(JWT_SECRET.encode(), signing, hashlib.sha256).digest()
    ).rstrip(b"=")
    return (signing + b"." + sig).decode()


def start_postgrest(binary: Path) -> subprocess.Popen:
    conf = WORK / "postgrest.conf"
    conf.write_text(
        f'db-uri = "postgres://postgres@127.0.0.1:{PGPORT}/{DBNAME}"\n'
        'db-schemas = "education"\n'
        'db-anon-role = "anon"\n'
        f'jwt-secret = "{JWT_SECRET}"\n'
        f"server-port = {RESTPORT}\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen([str(binary), str(conf)],
                            stdout=open(WORK / "postgrest.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{RESTPORT}/", timeout=2).read()
            return proc
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("postgrest exited: " + (WORK / "postgrest.log").read_text()[:400])
            time.sleep(0.5)
    log = ""
    try:
        log = (WORK / "postgrest.log").read_text(encoding="utf-8", errors="replace")[-1200:]
    except Exception:
        pass
    raise RuntimeError("postgrest did not become ready; log tail:\n" + log)


def rest(path: str, token: str | None = None, method: str = "GET", body: dict | None = None):
    """Returns (status, parsed-json-or-text). A refusal is a status, not an exception."""
    url = f"http://127.0.0.1:{RESTPORT}/{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode()
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, raw
    except urllib.error.HTTPError as e:  # noqa: PERF203
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw
    except Exception as e:
        return 0, str(e)


def rows(result) -> int:
    return len(result) if isinstance(result, list) else -1


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)

    print(f"workdir {WORK}  pg:{PGPORT}  rest:{RESTPORT}")
    pg, postgrest_bin = fetch_binaries()
    ensure_psycopg()
    cluster = Cluster(pg)
    proc = None
    try:
        cluster.start()
        err = cluster.run_sql(f"create database {DBNAME}", db="postgres")
        if err:
            print("CREATE DATABASE FAILED: " + err[:500])
            return 1

        for name in ("000_supabase_compat.sql", "001_edu_core.sql", "002_edu_rls.sql"):
            err = cluster.run_file(REPO / "edu" / "migrations" / name)
            if err:
                print(f"MIGRATION FAILED {name}:\n{err[:1500]}")
                return 1
        print("migrations applied")

        # --- SQL-layer policy matrix (also seeds the fictional accounts) ---
        err = cluster.run_file(REPO / "edu" / "tests" / "rls_matrix.sql")
        check("SQL policy matrix script runs without error", err, "")
        if err:
            # The script is one statement to the server, so an error rolls all of it back: there are
            # then no fixtures, and every later expectation would fail for that reason rather than
            # for a policy reason. Reporting those as policy failures would be misleading.
            print("--- SQL matrix error ---\n" + err[:2000])
            print("\nREST and coexistence checks NOT EVALUATED: the SQL matrix left no fixtures.")
            raise SystemExit(_report())
        else:
            for notice in cluster.notices:
                if "RLS MATRIX" in notice:
                    print(notice.strip())
            # Fold every SQL-layer expectation into this run's results.
            for label, passed, detail in cluster.query(
                "select label, passed, detail from edu_test.result order by id"
            ):
                RESULTS.append((f"SQL: {label}", bool(passed), detail or ""))

        # --- Coexistence: can education data share the Suite project with service_role? ---
        err = cluster.run_file(REPO / "edu" / "tests" / "coexistence_probe.sql")
        check("coexistence probe runs without error", err, "")
        if err:
            print("--- coexistence probe error ---\n" + err[:1500])
        else:
            for notice in cluster.notices:
                if "COEXISTENCE PROBE" in notice:
                    print(notice.strip())
            for label, passed, detail in cluster.query(
                "select label, passed, detail from edu_test.coex order by id"
            ):
                RESULTS.append((f"COEX: {label}", bool(passed), detail or ""))

        # PostgREST needs the API roles to be grantable from its connection role.
        cluster.run_sql("grant anon, authenticated, service_role to postgres")

        # --- REST-layer: direct API access, which is what a real attacker reaches ---
        proc = start_postgrest(postgrest_bin)
        print("postgrest ready")

        # anon, with no token at all
        for table in ("edu_member", "edu_evidence", "edu_assignment", "edu_attempt",
                      "edu_submission", "edu_enrollment", "edu_consent"):
            status, payload = rest(f"{table}?select=id")
            check(f"REST anon cannot read {table}", rows(payload) <= 0, True)

        status, _ = rest("edu_audit", method="POST", body={"action": "forged-by-anon"})
        check("REST anon cannot insert into edu_audit", status >= 400, True)

        # A token signed with the wrong secret must be rejected outright.
        bad = jwt(ACTORS["teacher_a"])[:-6] + "aaaaaa"
        status, _ = rest("edu_member?select=id", token=bad)
        check("REST rejects a tampered JWT signature", status >= 400, True)

        # service_role must not be reachable by asking for it in the claim.
        status, payload = rest("edu_evidence?select=id", token=jwt(ACTORS["student_a"], "service_role"))
        check("REST refuses a self-claimed service_role token", status >= 400 or rows(payload) <= 0, True)

        ta, tb = jwt(ACTORS["teacher_a"]), jwt(ACTORS["teacher_b"])
        sa, sb, sc = (jwt(ACTORS["student_a"]), jwt(ACTORS["student_b"]), jwt(ACTORS["student_c"]))
        admin = jwt(ACTORS["admin"])

        status, payload = rest("edu_evidence?select=id,student_member_id", token=ta)
        check("REST teacher A sees evidence for their own assignment", rows(payload) >= 1, True)

        status, payload = rest("edu_evidence?select=id", token=tb)
        check("REST teacher B sees no evidence of teacher A's students", rows(payload), 0)

        # Teacher B legitimately sees two member rows: their own, and their own student B.
        # What must NOT appear is anyone of teacher A's, asserted separately above and below.
        status, payload = rest("edu_member?select=id", token=tb)
        check("REST teacher B sees themselves and their own student only", rows(payload), 2)
        visible = {m.get("id") for m in payload} if isinstance(payload, list) else set()
        sa_ids = {r[0] for r in cluster.query(
            "select id::text from education.edu_member where display_name = 'Student A'")}
        check("REST teacher B's visible members exclude student A", bool(visible & sa_ids), False)

        status, payload = rest("edu_attempt?select=id", token=sb)
        check("REST student B sees no attempt of student A", rows(payload), 0)

        status, payload = rest("edu_assignment?select=id", token=sc)
        check("REST unenrolled student C sees no assignment", rows(payload), 0)

        status, payload = rest("edu_evidence?select=id", token=admin)
        check("REST admin sees no evidence at all", rows(payload), 0)

        status, payload = rest("edu_submission?select=id", token=admin)
        check("REST admin sees no submission at all", rows(payload), 0)

        # Forging the privileged evidence levels over the API.
        assignment_id = None
        status, payload = rest("edu_assignment?select=id", token=sa)
        if isinstance(payload, list) and payload:
            assignment_id = payload[0].get("id")
        check("REST student A can see their assignment id", bool(assignment_id), True)

        if assignment_id:
            member_id = None
            status, payload = rest("edu_member?select=id,role", token=sa)
            if isinstance(payload, list):
                member_id = next((m["id"] for m in payload if m.get("role") == "student"), None)
            for level in ("ai_analyzed", "teacher_reviewed"):
                status, _ = rest(
                    "edu_evidence", token=sa, method="POST",
                    body={"assignment_id": assignment_id, "student_member_id": member_id,
                          "level": level},
                )
                check(f"REST student A cannot forge {level}", status >= 400, True)

            status, _ = rest(
                "edu_evidence", token=sa, method="POST",
                body={"assignment_id": assignment_id, "student_member_id": member_id,
                      "level": "self_reported", "source": "practice_log", "source_ref": "rest-1"},
            )
            check("REST student A may record self_reported", status < 400, True)

        # Evidence must not be rewritable or deletable over the API by anyone.
        # A PostgREST write that policy filters to zero rows returns success, so the status code
        # proves nothing: assert the stored data is unchanged instead.
        before = cluster.query(
            "select count(*) from education.edu_evidence where level = 'auto_tracked'")[0][0]

        rest("edu_evidence?level=eq.auto_tracked", token=sa, method="PATCH",
             body={"level": "teacher_reviewed"})
        after = cluster.query(
            "select count(*) from education.edu_evidence where level = 'auto_tracked'")[0][0]
        check("REST PATCH cannot promote evidence to a higher level", after, before)
        check("REST PATCH created no teacher_reviewed row", cluster.query(
            "select count(*) from education.edu_evidence where level = 'teacher_reviewed'")[0][0], 0)

        rest("edu_evidence?level=eq.auto_tracked", token=ta, method="DELETE")
        check("REST DELETE removed no evidence", cluster.query(
            "select count(*) from education.edu_evidence where level = 'auto_tracked'")[0][0], before)

        # The private consent record is not teacher-readable.
        status, payload = rest("edu_consent?select=id,evidence", token=ta)
        check("REST teacher cannot read consent records", rows(payload), 0)

    except Exception as exc:  # noqa: BLE001
        RESULTS.append((f"harness error: {exc}", False, ""))
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
        try:
            cluster.stop()
        except Exception:
            pass

    return _report()


def _report() -> int:
    failed = [(label, detail) for label, ok, detail in RESULTS if not ok]
    print()
    for label, detail in failed:
        print(f"  FAIL  {label}  {detail}")
    total = len(RESULTS)
    print(f"\nEDU DB SECURITY: {total - len(failed)} of {total} expectations passed")
    print("VERDICT: " + ("PASS" if not failed and total else f"FAIL ({len(failed)} failed)"))
    return 0 if (not failed and total) else 1


if __name__ == "__main__":
    sys.exit(main())
