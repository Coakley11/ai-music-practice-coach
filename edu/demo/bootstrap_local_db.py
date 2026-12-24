#!/usr/bin/env python3
"""Stand up a local PostgreSQL for personal testing of the Teacher & Student Center.

Creates a private PostgreSQL 16 under a folder you choose, applies the education migrations, makes a
**least-privilege** login role for the app, and seeds fictional adult accounts. It touches no
Supabase project, needs no Docker and no administrator rights, and costs nothing.

    python edu/demo/bootstrap_local_db.py C:/tmp/edu-local        # set up and start
    python edu/demo/bootstrap_local_db.py C:/tmp/edu-local stop   # stop it
    python edu/demo/bootstrap_local_db.py C:/tmp/edu-local reset   # delete and start over

It prints the two environment variables the demo app needs. Nothing in here is production: the
password is fixed and local-only, and the cluster listens on 127.0.0.1 alone.

Why a real PostgreSQL rather than a mock: the whole point of the education layer is that the
database enforces access. A mock would let the interface look right while proving nothing. With this,
the same policies verified at 113/113 are the ones your clicks run against.
"""

from __future__ import annotations

import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

WINDOWS = platform.system().lower() == "windows"
EXE = ".exe" if WINDOWS else ""

# Windows: start the server in its own process group so a Ctrl+C in this console is NOT delivered
# to it. Without this the console sends CTRL_C_EVENT to every process in the group, the postmaster's
# background workers die with STATUS_CONTROL_C_EXIT (0xC000013A), and the postmaster treats that as
# a crash and reinitialises. See edu/demo/PERSONAL_TESTING.md, "Two Windows problems".
_NEW_GROUP = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {}

PGPORT = int(os.environ.get("EDU_LOCAL_PGPORT", "54333"))
DBNAME = "edu_local"
APP_ROLE = "edu_app"
APP_PASSWORD = "edu-local-only"  # local loopback only; not a secret worth protecting
REPO = Path(__file__).resolve().parents[2]

FICTIONAL = [
    ("11111111-1111-4111-8111-111111111111", "teacher", "Ms. Harper (Teacher A)"),
    ("22222222-2222-4222-8222-222222222222", "teacher", "Mr. Oyelaran (Teacher B)"),
    ("33333333-3333-4333-8333-333333333333", "student", "Alex Rivera (Student A)"),
    ("44444444-4444-4444-8444-444444444444", "student", "Jamie Lin (Student B)"),
    ("55555555-5555-4555-8555-555555555555", "student", "Sam Patel (Student C)"),
    ("66666666-6666-4666-8666-666666666666", "school_admin", "Dana Reed (Administrator)"),
]


def _get(url: str) -> bytes:
    print(f"  downloading {url.rsplit('/', 1)[-1]} ...")
    with urllib.request.urlopen(url, timeout=300) as r:  # noqa: S310 - pinned official host
        return r.read()


def _platform_slug() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = "amd64" if machine in ("amd64", "x86_64") else ("arm64v8" if "arm" in machine or "aarch64" in machine else "amd64")
    if system == "windows":
        return f"windows-{arch}"
    if system == "darwin":
        return f"darwin-{arch}"
    return f"linux-{arch}"


def fetch_postgres(work: Path) -> Path:
    """PostgreSQL binaries from Maven Central (the zonky embedded builds). No installer, no admin."""
    pg_dir = work / "pg"
    if (pg_dir / "bin" / f"initdb{EXE}").exists():
        return pg_dir
    slug = _platform_slug()
    base = f"https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-{slug}"
    meta = _get(f"{base}/maven-metadata.xml").decode()
    versions = [v for v in re.findall(r"<version>([^<]+)</version>", meta) if v.startswith("16.")]
    if not versions:
        raise SystemExit(f"no PostgreSQL 16 build for {slug}")
    jar = _get(f"{base}/{versions[-1]}/embedded-postgres-binaries-{slug}-{versions[-1]}.jar")
    pg_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(jar)) as z:
        inner = [n for n in z.namelist() if n.endswith((".txz", ".tar.xz"))][0]
        data = z.read(inner)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as t:
        t.extractall(pg_dir, filter="tar")
    print(f"  PostgreSQL {versions[-1]} unpacked")
    return pg_dir


def unpack_psycopg_wheel(work: Path) -> Path | None:
    """Download the psycopg2-binary wheel matching this interpreter and unpack it.

    Returns the directory to put on the import path, or None when no matching wheel exists -- which
    is the honest answer for a platform PyPI has no prebuilt library for, rather than a confusing
    import error later.
    """
    site = work / "site"

    def usable(where: Path) -> bool:
        """A psycopg2 directory is only real if the compiled extension came with it."""
        pkg = where / "psycopg2"
        if not pkg.exists():
            return False
        return any(pkg.glob("_psycopg*.so")) or any(pkg.glob("_psycopg*.pyd"))

    if usable(site):
        return site
    if (site / "psycopg2").exists():
        # A previous attempt left a wheel for the wrong architecture here. Keeping it would
        # mean returning a directory whose import succeeds and whose first query does not.
        print("  discarding an unpacked psycopg2 with no compiled extension")
        shutil.rmtree(site, ignore_errors=True)
    tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    # The architecture matters as much as the OS. An earlier version of this filtered on
    # "manylinux" alone, which also matches the riscv64, aarch64, s390x and ppc64le wheels -- and
    # duly downloaded a riscv64 build onto an x86_64 VM, where it unpacked happily and then failed
    # to import. Requiring the machine string is what makes the match real.
    machine = platform.machine().lower()
    if sys.platform.startswith("linux"):
        plat, arch = "manylinux", {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    elif sys.platform == "darwin":
        plat, arch = "macosx", {"amd64": "x86_64"}.get(machine, machine)
    elif WINDOWS:
        plat, arch = "win", {"amd64": "amd64", "x86_64": "amd64"}.get(machine, machine)
    else:
        return None
    try:
        index = json.loads(_get("https://pypi.org/pypi/psycopg2-binary/json").decode())
    except Exception as exc:                            # noqa: BLE001
        print(f"  could not reach PyPI for a psycopg2 wheel: {exc}")
        return None

    def version_key(text: str) -> tuple:
        parts = []
        for piece in str(text).split("."):
            digits = "".join(ch for ch in piece if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        return tuple(parts)

    candidates: list[tuple[tuple, str, str]] = []
    for version, release in index.get("releases", {}).items():
        for file_info in release:
            name = str(file_info.get("filename") or "")
            if not name.endswith(".whl") or file_info.get("yanked"):
                continue
            if tag not in name or plat not in name or arch not in name:
                continue
            candidates.append((version_key(version), name, str(file_info.get("url") or "")))
    if not candidates:
        print(f"  PyPI has no psycopg2-binary wheel for {tag} on {plat}/{arch}")
        return None

    # Newest version wins, chosen explicitly rather than by whatever order the index happened to
    # arrive in.
    candidates.sort()
    _, chosen_name, chosen_url = candidates[-1]
    print(f"  fetching {chosen_name} ...")
    site.mkdir(parents=True, exist_ok=True)
    data = _get(chosen_url)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(site)
    return site


def ensure_psycopg(work: Path) -> None:
    """Make psycopg2 importable by **this** interpreter — the one that will also run Streamlit.

    An earlier version installed it into a private venv and patched ``sys.path`` for the bootstrap
    process only. That made the bootstrap succeed and then the app fail: Streamlit runs under the
    user's own interpreter, which still had no psycopg2, so ``edu_store`` raised
    "psycopg2 is required for the postgres backend" at the first query. The database must be reached
    by the interpreter that serves the pages, so that is the one to install into.
    """
    try:
        import psycopg2  # noqa: F401

        return
    except ImportError:
        pass

    print(f"  installing psycopg2-binary into {sys.executable} ...")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "psycopg2-binary"],
                       capture_output=True, text=True)
    if r.returncode == 0:
        try:
            import psycopg2  # noqa: F401

            print("  psycopg2 is importable by this interpreter, so Streamlit will find it too")
            return
        except ImportError:
            pass

    # No pip, or pip could not build it. Fetch the wheel directly, the same way this script
    # already fetches PostgreSQL from Maven and the security suite fetches PostgREST: a wheel is a
    # zip, and psycopg2-binary ships a prebuilt library, so unpacking one onto the import path is
    # enough. This is what makes the whole local-database suite runnable on a machine whose
    # interpreter has no pip at all -- the cloud VM, for instance, where every database-backed
    # runner was being skipped for exactly this reason.
    site = unpack_psycopg_wheel(work)
    if site is not None:
        sys.path.insert(0, str(site))
        try:
            import psycopg2  # noqa: F401

            print(f"  psycopg2 unpacked into {site}")
            print(f"  PSYCOPG_SITE={site}")
            return
        except ImportError:
            pass

    stale = work / "venv"
    hint = ""
    if stale.exists():
        hint = (
            f"\n  A private venv exists at {stale}. Earlier versions of this script created one and\n"
            f"  then patched sys.path for themselves only, which is exactly the failure above —\n"
            "  Streamlit never sees it. You can delete that folder; it is not used any more.\n"
        )
    raise SystemExit(
        "could not install psycopg2 into the interpreter that will run Streamlit.\n\n"
        f"  interpreter: {sys.executable}\n"
        f"  pip said:    {(r.stderr or r.stdout).strip()[-400:] or 'nothing'}\n"
        f"{hint}\n"
        "Install it yourself and run this again:\n\n"
        f"  {sys.executable} -m pip install psycopg2-binary\n"
    )


def launch_interpreter_note() -> str:
    """Warn if the interpreter now holding psycopg2 is not one that can run Streamlit."""
    import importlib.util

    if importlib.util.find_spec("streamlit") is None:
        return (
            f"\nNOTE: {sys.executable} has psycopg2 but NOT streamlit. Install streamlit into this\n"
            "same interpreter, or the app will start under a different one that cannot reach the\n"
            f"database:\n  {sys.executable} -m pip install streamlit\n"
        )
    return ""


def _run_detached(cmd: list[str]) -> subprocess.CompletedProcess:
    """Run a command whose child may outlive it, collecting output through a FILE, not a pipe.

    This is the fix for the Windows hang. ``capture_output=True`` gives the child a pipe, the
    postmaster inherits the write end, and it holds that handle open for its entire lifetime — so
    the parent's read never reaches EOF and ``subprocess.run`` blocks for as long as the database
    runs. ``timeout=`` does not rescue it either: Python kills ``pg_ctl``, then goes back to waiting
    on the pipe the *server* still holds. A temporary file has no such wait.
    """
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as sink:
        proc = subprocess.run(cmd, stdout=sink, stderr=subprocess.STDOUT, **_NEW_GROUP)
        sink.seek(0)
        output = sink.read()
    return subprocess.CompletedProcess(cmd, proc.returncode, output, "")


def pg_ctl(pg: Path, data: Path, *args: str) -> subprocess.CompletedProcess:
    return _run_detached([str(pg / "bin" / f"pg_ctl{EXE}"), "-D", str(data), *args])


def server_responding() -> bool:
    """Is something already accepting connections on our port?"""
    import socket

    sock = socket.socket()
    sock.settimeout(2)
    try:
        sock.connect(("127.0.0.1", PGPORT))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def clear_stale_pidfile(data: Path) -> None:
    """Remove a postmaster.pid left behind by a server that was killed rather than stopped.

    A Ctrl+C-killed cluster leaves the file claiming the server is "ready" when nothing is
    listening, which makes the next start look like a corrupted data directory.
    """
    pidfile = data / "postmaster.pid"
    if not pidfile.exists():
        return
    try:
        pid = int(pidfile.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip())
    except (OSError, ValueError, IndexError):
        return
    if WINDOWS:
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                capture_output=True, text=True)
        alive = str(pid) in (listed.stdout or "")
    else:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            alive = False
    if not alive:
        pidfile.unlink(missing_ok=True)
        print(f"  cleared a stale postmaster.pid (process {pid} is gone)")


def start_cluster(pg: Path, work: Path) -> None:
    data = work / "pgdata"
    if not (data / "PG_VERSION").exists():
        print("  initialising the cluster ...")
        pwfile = work / "pw.txt"
        pwfile.write_text("postgres", encoding="utf-8")
        r = _run_detached(
            [str(pg / "bin" / f"initdb{EXE}"), "-D", str(data), "-U", "postgres",
             f"--pwfile={pwfile}", "-E", "UTF8", "--auth-host=md5", "--auth-local=trust"]
        )
        pwfile.unlink(missing_ok=True)
        if not (data / "PG_VERSION").exists():
            raise SystemExit("initdb failed:\n" + (r.stderr or r.stdout)[-800:])
    if server_responding():
        print(f"  PostgreSQL already listening on 127.0.0.1:{PGPORT}; leaving it alone")
        return
    clear_stale_pidfile(data)
    r = pg_ctl(pg, data, "-o", f"-p {PGPORT} -c listen_addresses=127.0.0.1",
               "-l", str(work / "postgres.log"), "-w", "start")
    if r.returncode != 0 and server_responding():
        # pg_ctl can fail while the server is perfectly healthy: on Windows a second start says
        # "another server might be running" and then cannot open the log file, because the running
        # postmaster holds it. Whether the port answers is the fact that matters.
        print(f"  PostgreSQL is serving on 127.0.0.1:{PGPORT} (pg_ctl: {r.stdout.strip()[:80]})")
        return
    if r.returncode != 0 and "already running" not in (r.stdout + r.stderr):
        log = (work / "postgres.log").read_text(errors="replace")[-800:] if (work / "postgres.log").exists() else ""
        raise SystemExit("could not start PostgreSQL:\n" + (r.stderr or r.stdout) + "\n" + log)
    print(f"  PostgreSQL listening on 127.0.0.1:{PGPORT}")


def connect(dbname: str = "postgres", user: str = "postgres"):
    import psycopg2

    conn = psycopg2.connect(host="127.0.0.1", port=PGPORT, user=user, password="postgres",
                            dbname=dbname)
    conn.autocommit = True
    return conn


def run_sql(sql: str, *, dbname: str = DBNAME) -> None:
    conn = connect(dbname)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
    finally:
        conn.close()


MIGRATIONS = (
    "000_supabase_compat.sql",
    "001_edu_core.sql",
    "002_edu_rls.sql",
    "003_edu_activity_and_verification.sql",
    "004_edu_activity_kinds.sql",
    "005_edu_member_multi_role.sql",
    "006_edu_programs.sql",
    "007_edu_program_insert_policy.sql",
    "008_edu_program_returning.sql",
    "009_edu_phase3_expanded.sql",
    "010_edu_recording_shares.sql",
    "011_edu_dedupe_fixes.sql",
    "012_edu_notification_sender_scope.sql",
    "013_edu_confirmed_untimed_level.sql",
    "014_edu_enrollment_consent_boundary.sql",
    "015_edu_member_status_guard.sql",
    "016_edu_enrollment_scope_transition.sql",
    "017_edu_relationship_lifecycle.sql",
    "018_edu_minor_enrollment_gate.sql",
    "019_edu_invitation_acceptance.sql",
)

# What `authenticated` is granted in 002, and nothing more. TRUNCATE in particular bypasses RLS
# entirely, so it would be a hole no policy could close.
EXPECTED_AUTHENTICATED_PRIVILEGES = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})

API_ROLES = ("anon", "authenticated", "service_role")

ALL_TABLE_PRIVILEGES = (
    "SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER",
)

# What each API role must be able to do, effectively, on every education table — and by omission,
# everything it must not. anon and service_role appear with empty sets deliberately: that is the
# containment the whole hosting decision rests on.
EFFECTIVE_PRIVILEGES: dict[str, frozenset[str]] = {
    "anon": frozenset(),
    "service_role": frozenset(),
    "authenticated": EXPECTED_AUTHENTICATED_PRIVILEGES,
}

VERIFIED_SUMMARY = ""


def catalog_fingerprint(conn) -> dict[str, str]:
    """Hash the *definitions* currently in the catalog: policy expressions, function bodies, owners.

    Recorded when the database is built and compared afterwards. This is what catches a policy that
    keeps its name while its USING clause is rewritten — a change every name-based check passes.
    """
    import hashlib

    aspects: dict[str, str] = {}
    with conn.cursor() as cur:
        cur.execute(
            "select tablename, policyname, cmd, permissive, "
            "       coalesce(array_to_string(roles, ','), ''), "
            "       coalesce(qual, ''), coalesce(with_check, '') "
            "from pg_policies where schemaname = 'education' "
            "order by tablename, policyname"
        )
        aspects["policy definitions"] = hashlib.sha256(
            "\n".join("\x1f".join(str(v) for v in row) for row in cur.fetchall()).encode("utf-8")
        ).hexdigest()

        cur.execute(
            "select p.proname, p.prosecdef, coalesce(array_to_string(p.proconfig, ','), ''), "
            "       pg_get_function_identity_arguments(p.oid), p.prosrc "
            "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
            "where n.nspname = 'education' order by p.proname, p.oid"
        )
        aspects["function definitions"] = hashlib.sha256(
            "\n".join("\x1f".join(str(v) for v in row) for row in cur.fetchall()).encode("utf-8")
        ).hexdigest()

        cur.execute(
            "select c.relname, c.relkind, c.relowner::regrole::text, "
            "       c.relrowsecurity, c.relforcerowsecurity "
            "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'education' and c.relkind in ('r', 'S') order by c.relname"
        )
        aspects["ownership and RLS flags"] = hashlib.sha256(
            "\n".join("\x1f".join(str(v) for v in row) for row in cur.fetchall()).encode("utf-8")
        ).hexdigest()
    return aspects


def _migration_path(name: str) -> Path:
    return REPO / "edu" / "migrations" / name


def expected_inventory() -> tuple[set[str], set[tuple[str, str]], dict[str, dict[str, bool]]]:
    """What a COMPLETE education schema contains, read from the migrations themselves.

    Derived rather than hard-coded, so the check cannot drift away from the SQL it is checking.
    """
    # Read every migration, so a new one is covered without touching this function.
    combined = "\n".join(
        _migration_path(name).read_text(encoding="utf-8") for name in MIGRATIONS
    )
    tables = {
        m.lower()
        for m in re.findall(r"create table if not exists education\.([a-z0-9_]+)", combined, re.I)
    }
    policies = {
        (table.lower(), name.lower())
        for name, table in re.findall(
            r"create policy ([a-z0-9_]+)\s+on education\.([a-z0-9_]+)", combined, re.I
        )
    }
    # Per function, what the SQL itself declares. A blanket "all must be SECURITY DEFINER" was
    # wrong: the policy helpers must be definer to break policy recursion, while the trigger guard
    # must be INVOKER or current_user would report the function's owner and the guard would never
    # fire. Reading the declaration keeps the check faithful to intent.
    functions: dict[str, dict[str, bool]] = {}
    for match in re.finditer(
        r"create or replace function education\.([a-z0-9_]+)(.*?)\sas\s*\$\$", combined,
        re.I | re.S,
    ):
        header = match.group(2).lower()
        functions[match.group(1).lower()] = {
            "definer": "security definer" in header,
            "pinned": "set search_path" in header,
        }
    return tables, policies, functions


def migration_fingerprint() -> dict[str, str]:
    import hashlib

    return {
        name: hashlib.sha256(_migration_path(name).read_bytes()).hexdigest()
        for name in MIGRATIONS
    }


def pending_migrations() -> list[str]:
    """Migrations the ledger has not recorded for this database, in order.

    A database built before the ledger existed had its migrations adopted on the first run that
    created the ledger, so "not recorded" means genuinely not applied, not merely unknown.
    """
    conn = connect(DBNAME)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select 1 from information_schema.tables "
                "where table_schema = 'edu_bootstrap' and table_name = 'migration_ledger'"
            )
            if not cur.fetchone():
                return []
            cur.execute("select migration from edu_bootstrap.migration_ledger")
            recorded = {r[0] for r in cur.fetchall()}
    finally:
        conn.close()
    return [name for name in MIGRATIONS if name not in recorded]


def verify_schema(conn) -> list[str]:
    """Return every reason the schema is not a complete, correctly secured education schema.

    An empty list is the only thing that permits skipping the migrations. This checks structure
    *and* security configuration, because a database with all 17 tables and none of the policies
    would otherwise look finished.
    """
    global VERIFIED_SUMMARY
    tables, policies, functions = expected_inventory()
    problems: list[str] = []

    with conn.cursor() as cur:
        # 1. Exactly the expected tables — missing ones and unexpected extras both matter.
        cur.execute("select tablename from pg_tables where schemaname = 'education'")
        actual_tables = {r[0].lower() for r in cur.fetchall()}
        for name in sorted(tables - actual_tables):
            problems.append(f"table education.{name} is missing")
        for name in sorted(actual_tables - tables):
            problems.append(f"unexpected table education.{name} (not created by the migrations)")

        # 2. RLS enabled AND forced. Forced matters because it applies to the table owner too.
        cur.execute(
            "select c.relname, c.relrowsecurity, c.relforcerowsecurity "
            "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'education' and c.relkind = 'r'"
        )
        for name, enabled, forced in cur.fetchall():
            if name.lower() not in tables:
                continue
            if not enabled:
                problems.append(f"row-level security is NOT enabled on education.{name}")
            if not forced:
                problems.append(f"row-level security is NOT forced on education.{name}")

        # 3. Every policy, by name, on the table it belongs to.
        cur.execute("select tablename, policyname from pg_policies where schemaname = 'education'")
        actual_policies = {(t.lower(), p.lower()) for t, p in cur.fetchall()}
        for table, name in sorted(policies - actual_policies):
            problems.append(f"policy {name} on education.{table} is missing")
        for table, name in sorted(actual_policies - policies):
            problems.append(f"unexpected policy {name} on education.{table}")

        # 4. The SECURITY DEFINER helpers, with a pinned search_path. Without the pin they are a
        #    privilege-escalation path rather than a way out of policy recursion.
        cur.execute(
            "select p.proname, p.prosecdef, coalesce(array_to_string(p.proconfig, ','), '') "
            "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
            "where n.nspname = 'education'"
        )
        seen_functions: dict[str, tuple[bool, str]] = {}
        for name, secdef, config in cur.fetchall():
            seen_functions[name.lower()] = (secdef, config)
        for name in sorted(functions):
            if name not in seen_functions:
                problems.append(f"function education.{name} is missing")
                continue
            secdef, config = seen_functions[name]
            declared = functions[name]
            if declared["definer"] and not secdef:
                problems.append(f"function education.{name} should be SECURITY DEFINER but is not")
            if not declared["definer"] and secdef:
                problems.append(
                    f"function education.{name} is SECURITY DEFINER but the migration does not "
                    "declare it so — it would run as its owner"
                )
            if declared["pinned"] and "search_path" not in config:
                problems.append(f"function education.{name} has no pinned search_path")

        # 5. anon must hold nothing at all.
        cur.execute(
            "select table_name, privilege_type from information_schema.role_table_grants "
            "where table_schema = 'education' and grantee = 'anon'"
        )
        for table, privilege in cur.fetchall():
            problems.append(f"anon holds {privilege} on education.{table}")

        # 6. authenticated must hold exactly the four DML privileges — no TRUNCATE, no TRIGGER,
        #    no REFERENCES.
        cur.execute(
            "select table_name, privilege_type from information_schema.role_table_grants "
            "where table_schema = 'education' and grantee = 'authenticated'"
        )
        granted: dict[str, set[str]] = {}
        for table, privilege in cur.fetchall():
            granted.setdefault(table.lower(), set()).add(privilege.upper())
        for name in sorted(tables):
            held = granted.get(name, set())
            for extra in sorted(held - EXPECTED_AUTHENTICATED_PRIVILEGES):
                problems.append(
                    f"authenticated holds {extra} on education.{name} — TRUNCATE and TRIGGER "
                    "bypass or subvert RLS"
                )
            for absent in sorted(EXPECTED_AUTHENTICATED_PRIVILEGES - held):
                problems.append(f"authenticated is missing {absent} on education.{name}")

        # 7. No API role may touch an education sequence. A sequence grant was enough to make an
        #    insert succeed in the earlier risk demonstration.
        cur.execute(
            "select sequence_name from information_schema.sequences "
            "where sequence_schema = 'education'"
        )
        for (sequence,) in cur.fetchall():
            for role in ("anon", "service_role"):
                cur.execute(
                    "select has_sequence_privilege(%s, %s, 'usage') "
                    "or has_sequence_privilege(%s, %s, 'select') "
                    "or has_sequence_privilege(%s, %s, 'update')",
                    (role, f"education.{sequence}", role, f"education.{sequence}",
                     role, f"education.{sequence}"),
                )
                if cur.fetchone()[0]:
                    problems.append(f"{role} holds a privilege on sequence education.{sequence}")

        # 8. Ownership. A table owned by an API role would let that role alter or drop it, and
        #    FORCE row level security exists precisely because the owner is otherwise exempt.
        cur.execute("select nspowner::regrole::text from pg_namespace where nspname = 'education'")
        row = cur.fetchone()
        schema_owner = row[0] if row else None
        cur.execute(
            "select c.relname, c.relowner::regrole::text from pg_class c "
            "join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'education' and c.relkind in ('r', 'S')"
        )
        for name, owner in cur.fetchall():
            if owner in API_ROLES:
                problems.append(f"education.{name} is OWNED by the API role {owner}")
            elif schema_owner and owner != schema_owner:
                problems.append(
                    f"education.{name} is owned by {owner}, not the schema owner {schema_owner}"
                )
        cur.execute(
            "select p.proname, p.proowner::regrole::text from pg_proc p "
            "join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'education'"
        )
        for name, owner in cur.fetchall():
            if owner in API_ROLES:
                # A SECURITY DEFINER function runs as its owner, so this would be total.
                problems.append(f"function education.{name} is OWNED by the API role {owner}")

        # 9. EFFECTIVE permissions, asked of the database directly. information_schema grants show
        #    what was granted; has_table_privilege answers what the role can actually do. These are
        #    the security-critical assertions, so they are checked explicitly every run rather than
        #    only as part of a fingerprint.
        #
        #    Note the limit, which the test suite caught: the API roles are NOINHERIT, so
        #    has_table_privilege does NOT report privileges reachable by SET ROLE. Membership is
        #    therefore checked separately below — PostgREST assumes a role from the JWT, so
        #    membership is a live escalation path, not a theoretical one.
        for role, allowed in EFFECTIVE_PRIVILEGES.items():
            cur.execute("select 1 from pg_roles where rolname = %s", (role,))
            if not cur.fetchone():
                continue
            for table in sorted(tables & actual_tables):
                for privilege in ALL_TABLE_PRIVILEGES:
                    cur.execute(
                        "select has_table_privilege(%s, %s, %s)",
                        (role, f"education.{table}", privilege),
                    )
                    held = bool(cur.fetchone()[0])
                    if held and privilege not in allowed:
                        problems.append(
                            f"effective permissions: {role} can {privilege} education.{table}"
                        )
                    elif not held and privilege in allowed:
                        problems.append(
                            f"effective permissions: {role} cannot {privilege} education.{table}"
                        )

        # 9b. Role membership. A NOINHERIT role that is a MEMBER of another can still SET ROLE to
        #     it and hold everything that role holds, and no privilege check above would show it.
        #     None of the three API roles should be a member of anything.
        cur.execute(
            "select member.rolname, grantee.rolname from pg_auth_members m "
            "join pg_roles member on member.oid = m.member "
            "join pg_roles grantee on grantee.oid = m.roleid "
            "where member.rolname = any(%s)",
            (list(API_ROLES),),
        )
        for member, granted_role in cur.fetchall():
            problems.append(
                f"role membership: {member} is a member of {granted_role} and could SET ROLE to it"
            )

        # 10. Definitions, not just names. Policy expressions and function bodies are compared
        #     against a baseline recorded when the database was built, because the expression text
        #     cannot be reliably re-derived from the migration SQL. A renamed-but-rewritten policy
        #     passes every name check and still changes who can read what.
        baseline_compared = False
        cur.execute(
            "select 1 from information_schema.tables "
            "where table_schema = 'edu_bootstrap' and table_name = 'schema_baseline'"
        )
        if cur.fetchone():
            baseline_compared = True
            cur.execute("select aspect, sha256 from edu_bootstrap.schema_baseline")
            recorded_aspects = dict(cur.fetchall())
            for aspect, digest in catalog_fingerprint(conn).items():
                if aspect not in recorded_aspects:
                    problems.append(f"{aspect} were not recorded in the baseline")
                elif recorded_aspects[aspect] != digest:
                    problems.append(
                        f"{aspect} have CHANGED since this database was built "
                        f"(baseline {recorded_aspects[aspect][:12]}, now {digest[:12]})"
                    )

        # 11. Migration provenance: were these exact files the ones applied?
        cur.execute(
            "select 1 from information_schema.tables "
            "where table_schema = 'edu_bootstrap' and table_name = 'migration_ledger'"
        )
        if cur.fetchone():
            cur.execute("select migration, sha256 from edu_bootstrap.migration_ledger")
            recorded = dict(cur.fetchall())
            current = migration_fingerprint()
            for name, digest in current.items():
                if name not in recorded:
                    problems.append(f"migration {name} is not recorded as applied")
                elif recorded[name] != digest:
                    problems.append(
                        f"migration {name} has CHANGED since this database was built "
                        f"(recorded {recorded[name][:12]}, now {digest[:12]})"
                    )

        if not problems:
            VERIFIED_SUMMARY = (
                f"{len(tables)} tables, RLS enabled and forced on all {len(tables)}, "
                f"{len(policies)} policies, "
                f"{sum(1 for f in functions.values() if f['definer'])} pinned SECURITY DEFINER helpers, "
                "ownership sound, effective permissions correct for anon / authenticated / "
                "service_role"
                + (", definitions unchanged" if baseline_compared
                   else ", definition baseline recorded for the first time")
            )
    return problems


def record_migration_ledger(conn, *, refresh_baseline: bool = False) -> None:
    """Record which migration files built this database, so later drift is detectable.

    Kept in its own `edu_bootstrap` schema on purpose: a ledger table inside `education` would make
    the schema's inventory 18 tables, and "RLS enabled and forced on all 17" is a verified property
    worth not disturbing for bookkeeping.
    """
    with conn.cursor() as cur:
        cur.execute("create schema if not exists edu_bootstrap")
        cur.execute(
            "create table if not exists edu_bootstrap.migration_ledger ("
            "  migration text primary key,"
            "  sha256 text not null,"
            "  recorded_at timestamptz not null default now())"
        )
        cur.execute(
            "create table if not exists edu_bootstrap.schema_baseline ("
            "  aspect text primary key,"
            "  sha256 text not null,"
            "  recorded_at timestamptz not null default now())"
        )
        cur.execute("select count(*) from edu_bootstrap.migration_ledger")
        was_empty = cur.fetchone()[0] == 0
        for name, digest in migration_fingerprint().items():
            cur.execute(
                "insert into edu_bootstrap.migration_ledger (migration, sha256) values (%s, %s) "
                "on conflict (migration) do nothing",
                (name, digest),
            )
    for aspect, digest in catalog_fingerprint(conn).items():
        with conn.cursor() as cur:
            if refresh_baseline:
                # A migration was applied deliberately this run, so the definitions are *expected*
                # to differ. The baseline's job is detecting drift between runs, not validating a
                # migration; the structural checks are what validate that.
                cur.execute(
                    "insert into edu_bootstrap.schema_baseline (aspect, sha256) values (%s, %s) "
                    "on conflict (aspect) do update set sha256 = excluded.sha256, "
                    "recorded_at = now()",
                    (aspect, digest),
                )
            else:
                cur.execute(
                    "insert into edu_bootstrap.schema_baseline (aspect, sha256) values (%s, %s) "
                    "on conflict (aspect) do nothing",
                    (aspect, digest),
                )
    if was_empty:
        print("  recorded migration fingerprints and a definition baseline (policies, functions,")
        print("  ownership); later changes to any of them will be reported")


def setup_database() -> None:
    conn = connect("postgres")
    try:
        with conn.cursor() as cur:
            cur.execute("select 1 from pg_database where datname = %s", (DBNAME,))
            if not cur.fetchone():
                cur.execute(f"create database {DBNAME}")
                print(f"  database {DBNAME} created")
    finally:
        conn.close()

    # Only migrate a fresh database. 002_edu_rls.sql creates policies with plain CREATE POLICY, so a
    # second run fails on "policy ... already exists" — and re-running is the natural reaction to an
    # interrupted first attempt. The migrations are deliberately NOT made re-runnable here: they are
    # the artefact the 113/113 security verification was run against, and a convenience rewrite of
    # the file that grants the access is not worth the risk.
    #
    # Skipping is only safe if the schema is provably COMPLETE. "The education schema exists" is not
    # evidence of that: an interrupted or partly-applied build has a schema too, and treating it as
    # ready would hand out a connection string to a database whose policies are missing. So the skip
    # is gated on a full structural verification instead — see verify_schema().
    conn = connect(DBNAME)
    try:
        with conn.cursor() as cur:
            cur.execute("select 1 from pg_namespace where nspname = 'education'")
            schema_present = cur.fetchone() is not None
    finally:
        conn.close()

    applied: list[str] = []
    if not schema_present:
        for name in MIGRATIONS:
            run_sql(_migration_path(name).read_text(encoding="utf-8"))
            print(f"  applied {name}")
            applied.append(name)
    else:
        # An existing database: apply only migrations the ledger has not recorded. 000-002 create
        # their objects with plain CREATE POLICY and are not re-runnable, but they are already
        # recorded on any database this script built, so they are never re-applied. Later
        # migrations are written to be additive and idempotent.
        for name in pending_migrations():
            run_sql(_migration_path(name).read_text(encoding="utf-8"))
            print(f"  applied pending migration {name}")
            applied.append(name)

    conn = connect(DBNAME)
    try:
        if applied:
            # Record first in this case: the definitions legitimately changed, and the structural
            # checks below are what actually validate the migration.
            record_migration_ledger(conn, refresh_baseline=True)
        problems = verify_schema(conn)
        if problems:
            # Report and stop. NOTHING is reset, dropped or repaired automatically: destroying a
            # database is the owner's call, and a verification failure is exactly the moment when
            # the contents might matter most. The commands below are offered, not run.
            raise SystemExit(
                ("the education schema did NOT verify — refusing to treat it as ready:\n\n  - "
                 + "\n  - ".join(problems))
                + "\n\nNothing has been changed, reset or deleted. A partly-built database must not"
                  " be used for testing — the interface would look right while the policies that"
                  " enforce the isolation are missing — but recovery is destructive and needs your"
                  " decision.\n\n"
                  "To look before deciding:\n"
                  "  python edu/demo/demo_db.py status\n\n"
                  "To rebuild from scratch — THIS DESTROYS THE DATABASE, including any practice\n"
                  "records in it — only if you want that:\n"
                  "  python edu/demo/bootstrap_local_db.py <folder> reset\n"
                  "  python edu/demo/bootstrap_local_db.py <folder>\n"
            )
        print(f"  schema verified: {VERIFIED_SUMMARY}")
        record_migration_ledger(conn, refresh_baseline=bool(applied))
    finally:
        conn.close()

    # The application's own login: NOT superuser, NOT bypassrls, and a member of `authenticated`
    # and nothing else. edu_store refuses to run as anything stronger, because a stronger role
    # would read through the very policies it is meant to be constrained by.
    run_sql(
        f"""
        do $$
        begin
            if not exists (select 1 from pg_roles where rolname = '{APP_ROLE}') then
                create role {APP_ROLE} login password '{APP_PASSWORD}' noinherit;
            end if;
        end $$;
        grant authenticated to {APP_ROLE};
        grant usage on schema education to authenticated;
        grant usage on schema public to {APP_ROLE};
        """
    )
    print(f"  least-privilege login role {APP_ROLE} ready")

    existing = 0
    conn = connect(DBNAME)
    try:
        with conn.cursor() as cur:
            cur.execute("select count(*) from education.edu_member")
            existing = cur.fetchone()[0]
    finally:
        conn.close()
    if existing == 0:
        values = ", ".join(
            f"('{uid}', '{role}', 'active', '{name.replace(chr(39), chr(39) * 2)}')"
            for uid, role, name in FICTIONAL
        )
        run_sql(
            "insert into education.edu_member (auth_user_id, role, status, display_name) "
            f"values {values}"
        )
        print(f"  seeded {len(FICTIONAL)} fictional adult accounts")
    else:
        print(f"  {existing} accounts already present; leaving them alone")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    work = Path(sys.argv[1]).resolve()
    action = (sys.argv[2] if len(sys.argv) > 2 else "start").lower()

    if action == "reset":
        pg = work / "pg"
        if (work / "pgdata").exists() and pg.exists():
            pg_ctl(pg, work / "pgdata", "-m", "immediate", "stop")
        shutil.rmtree(work / "pgdata", ignore_errors=True)
        print("cluster deleted; run again without 'reset' to rebuild")
        return 0

    work.mkdir(parents=True, exist_ok=True)
    print(f"workspace {work}")
    pg = fetch_postgres(work)

    if action == "stop":
        r = pg_ctl(pg, work / "pgdata", "-m", "fast", "stop")
        print(r.stdout.strip() or r.stderr.strip() or "stopped")
        return 0

    ensure_psycopg(work)
    start_cluster(pg, work)
    setup_database()

    url = f"postgresql://{APP_ROLE}:{APP_PASSWORD}@127.0.0.1:{PGPORT}/{DBNAME}"
    print("\n" + "=" * 72)
    print("Local education database is ready.\n")
    print("Set these, then launch the demo app:\n")
    # Launch via `<this interpreter> -m streamlit`, not a bare `streamlit`: a bare `streamlit` is
    # whichever one is first on PATH, which need not be the interpreter psycopg2 was installed into.
    launch = (
        f'  & "{sys.executable}" -m streamlit run edu/demo/edu_center_app.py'
        ' --server.address 127.0.0.1'
    )
    if WINDOWS:
        print(f'  $env:EDU_DB_URL = "{url}"')
        print('  $env:EDU_DB_SCHEMA = "education"')
        print('  $env:EDU_FEATURE_ENABLED = "1"')
        print('  $env:EDU_DEV_IDENTITY = "1"')
        print('  $env:EDU_INVITE_PEPPER = "local-testing-pepper"')
        print("\n" + launch)
    else:
        print(f'  export EDU_DB_URL="{url}"')
        print('  export EDU_DB_SCHEMA=education EDU_FEATURE_ENABLED=1 EDU_DEV_IDENTITY=1')
        print('  export EDU_INVITE_PEPPER=local-testing-pepper')
        print(f"\n  {sys.executable} -m streamlit run edu/demo/edu_center_app.py"
              " --server.address 127.0.0.1")
    print(launch_interpreter_note(), end="")
    if WINDOWS:
        print("\nCtrl+C in this window is safe now: the server runs in its own process group.")
    print("--server.address 127.0.0.1 is required: Streamlit otherwise listens on every interface,")
    print("and the demo's account switcher would be reachable from the local network.")
    print("\nStop it later with:")
    print(f"  python edu/demo/bootstrap_local_db.py {work} stop")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
