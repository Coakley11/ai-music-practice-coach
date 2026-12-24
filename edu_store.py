"""The one access layer for education data. Every read and write goes through here.

Two things this module exists to guarantee:

1. **The UI can never bypass row-level security.** Every operation runs inside a transaction that
   first does ``set local role authenticated`` and sets ``request.jwt.claims`` to the signed-in
   account — exactly what PostgREST does per request. So the same policies that were proved in
   ``edu/tests/`` apply to every page render. A page cannot ask for another student's rows, because
   the database will not return them.

2. **The hosting destination is configuration, not code.** The owner's portability requirement:
   moving from the shared Daniel AI Suite project to a dedicated one must not mean rewriting the
   application. Page code calls the functions here; where the data lives is settings.

   * ``EDU_DB_BACKEND=postgres`` — a direct connection, role-scoped per call. Used for isolated
     development and personal testing, including on a local PostgreSQL.
   * ``EDU_DB_BACKEND=postgrest`` — Supabase's Data API with the anon key and the user's own JWT.
     For the shared project later. Not implemented here: live integration is not authorized.

Settings: ``EDU_DB_URL``, ``EDU_DB_SCHEMA`` (default ``education``), ``EDU_DB_BACKEND``,
``EDU_FEATURE_ENABLED`` (default off), ``EDU_INVITE_PEPPER``.

The service path — consuming an invitation — is the single operation that needs privileged access,
because matching a token hash means reading a row the invitee cannot yet see. It is one function,
named so it is obvious in a diff, and it writes an audit row every time.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Any, Iterator

SCHEMA = os.environ.get("EDU_DB_SCHEMA", "education")
BACKEND = os.environ.get("EDU_DB_BACKEND", "postgres")


class EduStoreError(RuntimeError):
    pass


def feature_enabled() -> bool:
    """The Teacher & Student Center is invisible unless a deployment switches it on."""
    return str(os.environ.get("EDU_FEATURE_ENABLED", "")).strip().lower() in ("1", "true", "yes", "on")


def _db_url() -> str:
    url = str(os.environ.get("EDU_DB_URL", "")).strip()
    if not url:
        raise EduStoreError("EDU_DB_URL is not set; the education store has no database.")
    return url


# ---------------------------------------------------------------------------
# Connection pooling.
#
# Without a pool this module opened a connection per operation, and the Center performs nine reads
# just to decide what to show — nine TCP and TLS handshakes per page load, against a shared-pooler
# allowance of 200 clients. A pool is therefore a hosting requirement, not an optimisation.
#
# The pool lives at module scope on purpose. Streamlit re-executes the script on every interaction
# but does not re-import modules, so a module-level pool survives reruns without any Streamlit
# dependency in this file.
#
# Transaction-mode safety: `as_account` sets the role and the claims with `set local` inside an
# explicit transaction, so they are scoped to that transaction and cannot be seen by whoever
# borrows the connection next. Proved, not assumed, by
# edu/tests/run_pooled_identity_isolation.py. psycopg2 is also the right driver for Supabase's
# shared pooler in transaction mode, which does not support server-side prepared statements —
# psycopg2 interpolates parameters client-side and issues none.
# ---------------------------------------------------------------------------

_POOL: Any = None
_POOL_GATE: Any = None
POOL_MIN = int(os.environ.get("EDU_DB_POOL_MIN", "1"))
POOL_MAX = int(os.environ.get("EDU_DB_POOL_MAX", "8"))
# How long a request waits for a free connection before giving up. psycopg2's ThreadedConnectionPool
# raises "connection pool exhausted" the instant it is full rather than waiting, which under
# Streamlit means a user gets a hard error while another user finishes a 20ms read. Borrowers are
# therefore gated to the pool size and wait their turn.
POOL_WAIT_SECONDS = float(os.environ.get("EDU_DB_POOL_TIMEOUT", "10"))


def _require_psycopg():
    try:
        import psycopg2
        import psycopg2.extras  # noqa: F401
    except ImportError as exc:  # pragma: no cover
        raise EduStoreError("psycopg2 is required for the postgres backend") from exc
    return psycopg2


def _require_postgres_backend() -> None:
    if BACKEND != "postgres":
        raise EduStoreError(
            f"EDU_DB_BACKEND={BACKEND!r} is not implemented. Live Supabase integration is not "
            "authorized yet; use the isolated postgres backend."
        )


def _pool():
    global _POOL, _POOL_GATE
    if _POOL is None:
        import threading

        _require_postgres_backend()
        psycopg2 = _require_psycopg()
        from psycopg2 import pool as _pg_pool

        _POOL = _pg_pool.ThreadedConnectionPool(POOL_MIN, POOL_MAX, dsn=_db_url())
        _POOL_GATE = threading.Semaphore(POOL_MAX)
        del psycopg2
    return _POOL


@contextmanager
def _pool_slot() -> Iterator[None]:
    """Wait for a free slot rather than failing the moment the pool is full."""
    _pool()
    gate = _POOL_GATE
    if gate is None or not gate.acquire(timeout=POOL_WAIT_SECONDS):
        raise EduStoreError(
            f"no education database connection became free within {POOL_WAIT_SECONDS:g}s "
            f"(pool size {POOL_MAX}). Raise EDU_DB_POOL_MAX, or EDU_DB_POOL_TIMEOUT, if this "
            "happens under normal use."
        )
    try:
        yield
    finally:
        gate.release()


def close_pool() -> None:
    """Release every pooled connection. For tests and for an orderly shutdown."""
    global _POOL, _POOL_GATE
    if _POOL is not None:
        try:
            _POOL.closeall()
        finally:
            _POOL = None
            _POOL_GATE = None


@contextmanager
def _pooled_connection() -> Iterator[Any]:
    """Borrow a connection, and never hand a broken one back to the pool."""
    pool = _pool()
    conn = pool.getconn()
    broken = False
    try:
        yield conn
    except Exception:
        broken = getattr(conn, "closed", 0) != 0
        raise
    finally:
        pool.putconn(conn, close=broken)


def _connect():
    """An unpooled connection. Only for callers that must own one outright."""
    _require_postgres_backend()
    psycopg2 = _require_psycopg()
    return psycopg2.connect(_db_url())


# ---------------------------------------------------------------------------
# Identity. The claims this module sets decide what the database will return, so where the
# account id comes from is the whole security model of the connection.
#
# THE RULE: the account id must come from a VERIFIED session — the Supabase Auth session that
# suite_auth established after checking the JWT. It must never come from a query parameter, a form
# field, a hidden input, a cookie this app wrote, or any other page-supplied value. A caller that
# passes an id has to prove it matches the verified session, and is refused if it does not.
#
# The identity-override path exists only for isolated development with fictional accounts. It
# requires an explicit server-side opt-in AND real sign-in being off, so a production deployment
# cannot reach it even by mistake.
# ---------------------------------------------------------------------------

DEV_IDENTITY_ENV = "EDU_DEV_IDENTITY"


def _real_auth_enabled() -> bool:
    try:
        from suite_auth import is_auth_enabled

        return bool(is_auth_enabled())
    except Exception:
        return False


def dev_identity_allowed() -> bool:
    """Fictional-account switching: server opt-in, and never alongside real sign-in."""
    opted_in = str(os.environ.get(DEV_IDENTITY_ENV, "")).strip().lower() in ("1", "true", "yes", "on")
    return opted_in and not _real_auth_enabled()


def verified_auth_user_id() -> str:
    """The signed-in account, read from the verified Supabase Auth session only.

    Returns "" when nobody is verifiably signed in. Deliberately reads no query parameter.
    """
    try:
        import streamlit as st
        from suite_auth import AUTH_USER_ID_KEY

        raw = st.session_state.get(AUTH_USER_ID_KEY)
    except Exception:
        return ""
    from edu_access import normalize_auth_user_id

    return normalize_auth_user_id(raw)


def resolve_identity(requested: str = "") -> str:
    """The account to act as, after checking the caller is entitled to ask for it.

    * No argument: the verified session's account.
    * An argument equal to the verified account: allowed (pages pass it around for convenience).
    * An argument different from the verified account: REFUSED. This is the impersonation path and
      it is closed whatever the page thinks it wants.
    * An argument with no verified session at all: allowed only under the dev-identity opt-in, for
      fictional accounts in isolated development.
    """
    from edu_access import normalize_auth_user_id

    asked = normalize_auth_user_id(requested)
    verified = verified_auth_user_id()

    if verified:
        if not asked or asked == verified:
            return verified
        raise EduStoreError(
            "Refusing to act as a different account than the verified session. "
            "Education claims must come from the signed-in session, never from page input."
        )
    if asked and dev_identity_allowed():
        return asked
    if asked and not dev_identity_allowed():
        raise EduStoreError(
            "No verified sign-in session. An account id supplied by the page is not accepted "
            f"unless {DEV_IDENTITY_ENV} is set for isolated development."
        )
    raise EduStoreError("Sign in to use the Teacher & Student Center.")


_ROLE_CHECKED: dict[str, bool] = {}


def _assert_connection_role_is_safe(cur) -> None:
    """The login role must not be able to ignore the policies it is being asked to run under.

    A connection made as a SUPERUSER or a BYPASSRLS role would read straight through every policy,
    making the role switch cosmetic. Checked once per process, and the store refuses to run rather
    than quietly operating without protection.
    """
    if _ROLE_CHECKED.get("ok"):
        return
    cur.execute(
        "select rolsuper, rolbypassrls, current_user::text as who from pg_roles "
        "where rolname = current_user"
    )
    row = cur.fetchone()
    if row is None:
        raise EduStoreError("cannot determine the database login role")
    info = dict(row)
    if info.get("rolsuper") or info.get("rolbypassrls"):
        raise EduStoreError(
            f"the education database login role ({info.get('who')}) is SUPERUSER or BYPASSRLS, "
            "so row-level security would not apply to it. Configure EDU_DB_URL with a dedicated "
            "least-privilege role that is a member of `authenticated` and nothing more."
        )
    _ROLE_CHECKED["ok"] = True


@contextmanager
def as_account(auth_user_id: str = "", *, privileged: bool = False) -> Iterator[Any]:
    """A cursor scoped to one account, with row-level security in force.

    The account is resolved through :func:`resolve_identity`, so a page cannot ask to be somebody
    else. ``privileged=True`` skips the role switch and is ONLY for the audited invite-consumption
    path; it is a keyword, never a default, so it cannot be enabled by accident.
    """
    import psycopg2
    import psycopg2.extras

    uid = "" if privileged else resolve_identity(auth_user_id)

    def _begin(conn):
        """Open the scoped transaction. Every statement here can hit a dead pooled connection."""
        conn.autocommit = False
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        _assert_connection_role_is_safe(cur)
        cur.execute(f"set local search_path = {SCHEMA}, public")
        # NOTE: the privileged path does not rely on this search_path. Its statements are
        # schema-qualified, because a SET LOCAL that does not apply reports "relation edu_invite
        # does not exist" -- which reads like a missing table and cost three verification rounds
        # to recognise as a missing search_path.
        if not privileged:
            # Exactly what PostgREST does per request. `set local` means the role and the claims are
            # scoped to this transaction and cannot leak into another request on a pooled connection.
            cur.execute("set local role authenticated")
            cur.execute(
                "select set_config('request.jwt.claims', %s, true)",
                (json.dumps({"sub": uid, "role": "authenticated"}),),
            )
        return cur

    # A pooled connection can be dead before we ever use it: the server restarted, an idle
    # connection was reaped, or — the case that matters for hosted Supavisor — the pooler dropped
    # it. The pool hands such a connection out without noticing, so the first statement fails.
    # Retry the setup ONCE on a fresh connection. Only the setup is retried: once the caller's
    # block has begun, re-running it is not ours to decide.
    pool = _pool()
    conn = None
    cur = None
    last_error: Exception | None = None
    slot = _pool_slot()
    slot.__enter__()
    for _ in range(2):
        candidate = pool.getconn()
        try:
            cur = _begin(candidate)
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as exc:
            pool.putconn(candidate, close=True)
            last_error = exc
            continue
        except Exception:
            pool.putconn(candidate, close=getattr(candidate, "closed", 0) != 0)
            slot.__exit__(None, None, None)
            raise
        conn = candidate
        break
    if conn is None or cur is None:
        slot.__exit__(None, None, None)
        raise EduStoreError(
            "could not open a usable database connection after discarding a dead pooled one"
        ) from last_error

    broken = False
    try:
        yield cur
        conn.commit()
    except Exception:
        # Roll back before the connection goes back to the pool: an aborted transaction handed
        # back as-is would fail for whoever borrows it next. If the connection itself died, the
        # rollback cannot work and the connection must not be reused.
        try:
            conn.rollback()
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            broken = True
        raise
    finally:
        try:
            cur.close()
        except Exception:
            broken = True
        pool.putconn(conn, close=broken or getattr(conn, "closed", 0) != 0)
        slot.__exit__(None, None, None)


def _rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


# ---------------------------------------------------------------------------
# Who am I
# ---------------------------------------------------------------------------

def my_members(auth_user_id: str) -> list[dict]:
    """Educational roles are explicitly authorized, never implied by having a Suite account."""
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, role, status, display_name, org_id, is_minor, verification_status "
            "from edu_member where auth_user_id = %s order by role",
            (auth_user_id,),
        )
        return _rows(cur)


SELF_REGISTRABLE_ROLES = ("teacher", "student")


def register_self(auth_user_id: str, *, role: str, display_name: str) -> dict:
    """Create the caller's OWN member row. Grants nothing by itself (decision D13).

    An adult may register as a teacher without the owner's approval, because a teacher with no
    consented student can see nothing — the consent gate is what grants visibility, not the role.
    What this must never do is grant access to another person's data, create an enrollment, join an
    organization, or claim verified-educator standing. None of that is enforced here: the database
    policy's WITH CHECK refuses it, and a guard trigger refuses promotion afterwards. This function
    simply cannot express the forbidden cases.

    School administrator is deliberately absent from SELF_REGISTRABLE_ROLES: those privileges
    require separately authorized organizational membership.
    """
    if role not in SELF_REGISTRABLE_ROLES:
        raise EduStoreError(
            f"{role!r} cannot be self-registered. School administrator privileges require "
            "separately authorized organizational membership."
        )
    name = str(display_name or "").strip()
    if not name:
        raise EduStoreError("a display name is required")
    existing = [m for m in my_members(auth_user_id) if m["role"] == role]
    if existing:
        raise EduStoreError(f"this account already has a {role} role")

    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_member "
            "(auth_user_id, role, status, display_name, verification_status, org_id) "
            "values (%s, %s, 'active', %s, 'self_registered', null) "
            "returning id, role, status, display_name, verification_status",
            (auth_user_id, role, name),
        )
        row = dict(cur.fetchone())
    return row


def verification_label(status: str) -> str:
    """How a verification status is described to a person. Never implies a credential we have not
    checked, because we have not checked any."""
    return {
        "self_registered": "Self-registered teacher",
        "verified_educator": "Verified educator",
    }.get(str(status or ""), "Self-registered teacher")


def member_id_for(auth_user_id: str, role: str) -> str:
    for m in my_members(auth_user_id):
        if m["role"] == role and m["status"] == "active":
            return str(m["id"])
    return ""


# ---------------------------------------------------------------------------
# Teacher side
# ---------------------------------------------------------------------------

def teacher_students(auth_user_id: str) -> list[dict]:
    """Only accounts reachable through an active enrollment; the database decides, not this query.

    Each row carries the student's member id under BOTH names: "id", as the column is
    selected, and "student_member_id", the name the program/progress UI uses for the same
    value. They are deliberately the same id, as a string, because callers build selectbox
    keys and short labels from it. Returning only "id" crashed the teacher progress
    dashboard with KeyError: 'student_member_id' for every teacher who had an active
    student (found 2026-12-24 by the browser acceptance run).
    """
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select m.id, m.display_name, e.status as enrollment_status, e.accepted_at "
            "from edu_member m "
            "join edu_enrollment e on e.student_member_id = m.id "
            "where m.role = 'student' order by m.display_name"
        )
        rows = _rows(cur)
    for row in rows:
        if row.get("id") is not None:
            row["student_member_id"] = str(row["id"])
    return rows


def teacher_pending_invites(auth_user_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, expires_at, consumed_at, created_at from edu_invite "
            "where consumed_at is null and revoked_at is null order by created_at desc"
        )
        return _rows(cur)


def create_invite(auth_user_id: str, *, email: str, ttl_hours: int = 168) -> dict:
    """Mint an invitation. The raw token is returned once, for the link, and never stored."""
    from edu_invite import mint_invite

    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        raise EduStoreError("You are not registered as a teacher.")
    minted = mint_invite(
        email=email, ttl_hours=ttl_hours, pepper=os.environ.get("EDU_INVITE_PEPPER", "")
    )
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_invite (teacher_member_id, token_hash, email_hash, expires_at) "
            "values (%s, %s, %s, %s) returning id",
            (teacher_id, minted.token_hash, minted.email_hash, minted.expires_at),
        )
        invite_id = str(_rows(cur)[0]["id"])
    return {"invite_id": invite_id, "raw_token": minted.raw_token, "expires_at": minted.expires_at}


def create_assignment(
    auth_user_id: str,
    *,
    title: str,
    objective: str = "",
    instructions: str = "",
    total_minutes: int | None = None,
    due_at: str | None = None,
    completion_rule: dict | None = None,
    steps: list[dict] | None = None,
    student_member_ids: list[str] | None = None,
    scope: str = "homework",
    schedule_id: str | None = None,
    program_session_id: str | None = None,
) -> str:
    from edu_launch import sanitize_launch_payload

    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        raise EduStoreError("You are not registered as a teacher.")
    rule = completion_rule or {
        "require_recording": False,
        "require_ai_report": False,
        "require_teacher_review": True,
        "min_credited_minutes": 0,
        "min_verification_level": "self_reported",
    }
    if scope not in ("homework", "lesson"):
        raise EduStoreError("scope must be 'homework' or 'lesson'")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_assignment (teacher_member_id, title, objective, instructions, "
            "total_minutes, due_at, completion_rule, scope, schedule_id, program_session_id) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
            (teacher_id, title, objective, instructions, total_minutes, due_at, json.dumps(rule),
             scope, schedule_id, program_session_id),
        )
        assignment_id = str(_rows(cur)[0]["id"])
        for index, spec in enumerate(steps or []):
            cur.execute(
                "insert into edu_assignment_step (assignment_id, order_index, activity_kind, "
                "launch_payload, settings, requirements, minutes, objective, instructions) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    assignment_id,
                    index,
                    spec.get("activity_kind", "song_practice"),
                    json.dumps(sanitize_launch_payload(spec.get("launch_payload") or {})),
                    json.dumps(spec.get("settings") or {}),
                    json.dumps(spec.get("requirements") or {}),
                    int(spec.get("minutes") or 0),
                    str(spec.get("objective") or ""),
                    str(spec.get("instructions") or ""),
                ),
            )
        for student_id in student_member_ids or []:
            cur.execute(
                "insert into edu_assignment_target (assignment_id, student_member_id) values (%s,%s)",
                (assignment_id, student_id),
            )
    return assignment_id


def teacher_assignments(auth_user_id: str) -> list[dict]:
    """Assignments this person authored AS A TEACHER — explicitly, for the same reason."""
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        return []
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, title, objective, instructions, total_minutes, due_at, completion_rule, "
            "created_at from edu_assignment where archived_at is null "
            "and teacher_member_id = %s order by created_at desc",
            (teacher_id,),
        )
        return _rows(cur)


def progress_for_assignment(auth_user_id: str, assignment_id: str) -> list[dict]:
    """What the teacher may see: published evidence tied to their own assignment. Never the
    student's practice blob, private notes, compositions or unrelated recordings."""
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select e.student_member_id, m.display_name, e.level, e.source, e.metrics, e.observed_at "
            "from edu_evidence e join edu_member m on m.id = e.student_member_id "
            "where e.assignment_id = %s order by e.observed_at",
            (assignment_id,),
        )
        return _rows(cur)


def attempts_for_assignment(auth_user_id: str, assignment_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select a.student_member_id, m.display_name, a.step_id, a.state, a.credited_seconds, "
            "a.last_active_at, a.completed_at from edu_attempt a "
            "join edu_member m on m.id = a.student_member_id "
            "where a.assignment_id = %s",
            (assignment_id,),
        )
        return _rows(cur)


def submissions_for_teacher(auth_user_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select s.id, s.assignment_id, s.student_member_id, m.display_name, s.status, "
            "s.submitted_at, s.student_claim, a.title "
            "from edu_submission s join edu_member m on m.id = s.student_member_id "
            "join edu_assignment a on a.id = s.assignment_id "
            "where s.status = 'submitted' order by s.submitted_at"
        )
        return _rows(cur)


def review_submission(auth_user_id: str, submission_id: str, *, disposition: str, feedback: str) -> None:
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        raise EduStoreError("You are not registered as a teacher.")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_review (submission_id, teacher_member_id, disposition, feedback) "
            "values (%s,%s,%s,%s)",
            (submission_id, teacher_id, disposition, feedback),
        )
        cur.execute(
            "select assignment_id, student_member_id from edu_submission where id = %s",
            (submission_id,),
        )
        found = _rows(cur)
        if found:
            cur.execute(
                "insert into edu_evidence (assignment_id, student_member_id, level, source, "
                "source_ref) values (%s,%s,'teacher_reviewed','review',%s) on conflict do nothing",
                (found[0]["assignment_id"], found[0]["student_member_id"], submission_id),
            )
            cur.execute(
                "update edu_submission set status = %s where id = %s",
                ("accepted" if disposition == "accepted" else "returned", submission_id),
            )


# ---------------------------------------------------------------------------
# Student side
# ---------------------------------------------------------------------------

def student_assignments(auth_user_id: str) -> list[dict]:
    """Assignments addressed to this person AS A STUDENT.

    The filter is explicit rather than left to row-level security, and that is the point. Policies
    are evaluated per *person* and OR'd together, so a teacher who is also somebody's student can
    see their own authored assignments through the teacher policy. Relying on RLS alone therefore
    listed a dual-role user's own assignments on their student dashboard. RLS still applies
    underneath; this states which role is asking.
    """
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        return []
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select a.id, a.title, a.objective, a.instructions, a.total_minutes, a.due_at, "
            "a.completion_rule from edu_assignment a "
            "join edu_assignment_target t on t.assignment_id = a.id "
            "where a.archived_at is null and t.student_member_id = %s "
            "order by a.due_at nulls last, a.created_at",
            (student_id,),
        )
        return _rows(cur)


def assignment_steps(auth_user_id: str, assignment_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, order_index, activity_kind, launch_payload, settings, requirements, "
            "minutes, objective, instructions "
            "from edu_assignment_step where assignment_id = %s order by order_index",
            (assignment_id,),
        )
        return _rows(cur)


def my_evidence(auth_user_id: str, assignment_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select level, source, source_ref, metrics, observed_at from edu_evidence "
            "where assignment_id = %s order by observed_at",
            (assignment_id,),
        )
        return _rows(cur)


def my_feedback(auth_user_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select r.disposition, r.feedback, r.created_at, a.title "
            "from edu_review r join edu_submission s on s.id = r.submission_id "
            "join edu_assignment a on a.id = s.assignment_id order by r.created_at desc"
        )
        return _rows(cur)


def start_or_resume_attempt(auth_user_id: str, assignment_id: str, step_id: str) -> dict:
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        raise EduStoreError("You are not registered as a student.")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_attempt (assignment_id, step_id, student_member_id, state, "
            "started_at, last_active_at) values (%s,%s,%s,'in_progress',now(),now()) "
            "on conflict (assignment_id, step_id, student_member_id) do update "
            "set state = case when edu_attempt.state = 'completed' then 'completed' "
            "else 'in_progress' end, last_active_at = now() "
            "returning id, state, credited_seconds, resume_state",
            (assignment_id, step_id, student_id),
        )
        return _rows(cur)[0]


def record_automatic_evidence(
    auth_user_id: str,
    *,
    assignment_id: str,
    step_id: str,
    attempt_id: str,
    source: str,
    source_ref: str,
    metrics: dict,
    credited_seconds_delta: int = 0,
    signal: str = "",
) -> bool:
    """One observed fact. Returns False when it was already banked (a replayed rerun).

    The level comes from the signal, not from the caller. A signal that carries a duration banks
    ``auto_tracked``; one that only says the tool was used banks ``confirmed_untimed``. This path can
    never create the levels that require a teacher or an analysis run, and the policies refuse them
    even if it tried.
    """
    import edu_activity_registry as registry

    # ``source`` is a human-readable label for where the row came from -- 'key_cycle_pass',
    # 'practice_log' -- and ``signal`` is the application signal that authorises the level.
    # They are NOT the same thing, and an earlier version of this function treated them as one:
    # it looked the level up by ``source``, so the Center's key-cycling path, which labels its
    # rows 'key_cycle_pass', started raising instead of banking. Callers that already pass a
    # signal name as ``source`` keep working, because that is what the fallback reads.
    declared = registry.SIGNALS.get(str(signal or source))
    if declared is None:
        raise EduStoreError(
            f"{signal or source!r} is not a signal the application declares. Pass the signal "
            f"name in `signal` -- `source` is only a label. Known: {sorted(registry.SIGNALS)}"
        )
    level = registry.AUTO_TRACKED if declared.credits_minutes else registry.CONFIRMED_UNTIMED
    if level == registry.CONFIRMED_UNTIMED and credited_seconds_delta:
        # The caller asked to bank minutes against a signal that measures nothing. Refusing here is
        # the point: it is the single write path, so this cannot be got wrong one call site at a time.
        raise EduStoreError(
            f"{source!r} carries no duration, so it cannot credit "
            f"{credited_seconds_delta} seconds of practice."
        )

    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        raise EduStoreError("You are not registered as a student.")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_evidence (assignment_id, step_id, student_member_id, attempt_id, "
            "level, source, source_ref, metrics) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing returning id",
            (assignment_id, step_id, student_id, attempt_id, level, source, source_ref,
             json.dumps(metrics)),
        )
        inserted = bool(_rows(cur))
        if inserted and credited_seconds_delta:
            cur.execute(
                "update edu_attempt set credited_seconds = credited_seconds + %s, "
                "last_active_at = now() where id = %s",
                (int(credited_seconds_delta), attempt_id),
            )
        return inserted


def record_self_report(
    auth_user_id: str, *, assignment_id: str, step_id: str | None, minutes: int, note: str = ""
) -> None:
    student_id = member_id_for(auth_user_id, "student")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_evidence (assignment_id, step_id, student_member_id, level, source, "
            "source_ref, metrics) values (%s,%s,%s,'self_reported','practice_log',%s,%s)",
            (assignment_id, step_id, student_id, f"manual-{minutes}-{note[:16]}",
             json.dumps({"minutes": minutes, "note": note})),
        )


def pause_attempt(auth_user_id: str, attempt_id: str, resume_state: dict) -> None:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_attempt set state = 'paused', resume_state = %s, last_active_at = now() "
            "where id = %s",
            (json.dumps(resume_state), attempt_id),
        )


def submit_assignment(auth_user_id: str, assignment_id: str, claim: dict) -> str:
    student_id = member_id_for(auth_user_id, "student")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_submission (assignment_id, student_member_id, status, submitted_at, "
            "student_claim) values (%s,%s,'submitted',now(),%s) "
            "on conflict (assignment_id, student_member_id) do update "
            "set status = 'submitted', submitted_at = now(), student_claim = excluded.student_claim "
            "returning id",
            (assignment_id, student_id, json.dumps(claim)),
        )
        submission_id = str(_rows(cur)[0]["id"])
        cur.execute(
            "select teacher_member_id, title from edu_assignment where id = %s", (assignment_id,))
        row = cur.fetchone()
    if row is not None:
        # "The teacher should not need to manually ask every student how much of their homework
        # they completed." Keyed on the submission, so a rerun does not queue it again.
        try:
            notify(auth_user_id, member_id=str(row["teacher_member_id"]), kind="review_needed",
                   assignment_id=assignment_id, about_member_id=student_id,
                   body=f"A student submitted {row['title']} for review",
                   dedupe_key=f"submission:{submission_id}")
        except Exception:                               # noqa: BLE001 - news must not block the act
            pass
    return submission_id


# ---------------------------------------------------------------------------
# The ONE privileged operation
# ---------------------------------------------------------------------------

def consume_invitation_SERVICE_PATH(raw_token: str, *, accepting_auth_user_id: str,
                                    display_name: str = "") -> dict:
    """Consume an invitation. Runs as the ACCEPTING STUDENT; the privileged work is in the database.

    The name is kept for its callers, but it no longer opens a privileged connection, and that is a
    correction rather than a refactor. The privileged branch of :func:`as_account` skips the role
    switch, so on the PostgreSQL backend every statement here ran as the NOINHERIT login role, which
    holds none of ``authenticated``'s privileges -- invitation acceptance, the one action every
    student must perform, could not work at all. It surfaced as "relation edu_invite does not exist"
    unqualified and "permission denied for schema education" qualified, which is the same cause
    twice. ``run_p1_workflow`` never showed it because it reaches the token path over PostgREST with
    a service_role JWT, so the only route a real student takes was the only broken one.

    Migration 019 moves the two privileged steps into SECURITY DEFINER functions with a pinned
    search_path -- which is what this schema already does wherever a caller must read something it
    does not own. The caller stays ``authenticated`` and row-level security keeps applying to
    everything else; ``edu_accept_invitation`` takes the accepting account from ``auth.uid()`` and
    not from a parameter, so no caller can redeem an invitation into somebody else's account.

    The refusal decision stays here, in :func:`edu_invite.consumption_refusal`, because that is the
    tested single source of those messages. The database re-checks each condition independently,
    since the function is directly executable by any authenticated session.
    """
    from edu_invite import InviteRow, consumption_refusal, hash_token

    uid = str(accepting_auth_user_id or "").strip()
    if not uid:
        return {"ok": False, "reason": "Sign in to accept this invitation."}

    with as_account(uid) as cur:
        cur.execute(
            f"select id, teacher_member_id, token_hash, expires_at, consumed_at, revoked_at, "
            f"       org_id "
            f"from {SCHEMA}.edu_invite_for_token(%s)",
            (hash_token(raw_token),),
        )
        found = _rows(cur)
        row = None
        if found:
            r = found[0]
            row = InviteRow(id=str(r["id"]), teacher_member_id=str(r["teacher_member_id"]),
                            token_hash=r["token_hash"], expires_at=r["expires_at"],
                            consumed_at=r["consumed_at"],
                            revoked_at=r["revoked_at"],
                            org_id=str(r["org_id"]) if r["org_id"] else None)
        refusal = consumption_refusal(row, raw_token, accepting_auth_user_id=uid)
        if refusal:
            return {"ok": False, "reason": refusal}

        cur.execute(
            f"select {SCHEMA}.edu_accept_invitation(%s, %s) as result",
            (row.id, display_name or ""),
        )
        outcome = dict(_rows(cur)[0].get("result") or {})

    if not outcome.get("ok"):
        return {"ok": False,
                "reason": str(outcome.get("reason")
                              or "That invitation could not be accepted.")}
    return {"ok": True,
            "student_member_id": str(outcome.get("student_member_id") or ""),
            "teacher_member_id": str(outcome.get("teacher_member_id") or "")}


def record_consent_and_activate(auth_user_id: str, *, kind: str = "student_self",
                                granted_by: str = "") -> bool:
    """The student's own act. Until this happens the teacher can see nothing."""
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        return False
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_consent (student_member_id, kind, granted_by) values (%s,%s,%s) "
            "returning id",
            (student_id, kind, granted_by or "student"),
        )
        consent_id = str(_rows(cur)[0]["id"])
        cur.execute(
            "update edu_enrollment set status = 'active', accepted_at = now(), consent_id = %s "
            "where student_member_id = %s and status = 'invited'",
            (consent_id, student_id),
        )
        # Report whether anything was actually activated. Returning True unconditionally let the
        # consent panel say "Accepted." when no invitation was pending -- for instance when the
        # same consent had already been given in another tab -- which is a claim the database did
        # not make. The consent record itself is kept either way: it is a true statement that the
        # student agreed, and it is what a later enrollment hangs from.
        activated = int(cur.rowcount or 0)
    return activated > 0



# ---------------------------------------------------------------------------
# Relationship lifecycle (outstanding product requirements 1-4)
# ---------------------------------------------------------------------------
# Every function here writes through `as_account`, so the row-level-security policies decide what
# is permitted and these functions cannot widen it. They narrow it: each one names the status it
# is willing to move FROM, so a request to reject an invitation cannot quietly terminate a live
# relationship instead, and a stale page cannot replay an action against a row that has since moved
# on. Who ended a relationship is stamped by a database trigger from the caller's own membership
# (migration 017) rather than passed in, because a caller-supplied actor is exactly the kind of
# unbound assertion that migration 014 had to close.


def cancel_invitation(auth_user_id: str, invite_id: str) -> bool:
    """A teacher withdraws an invitation they sent, before anyone has redeemed it.

    Cancelling is not consuming: `consumed_at` stays null, so the audit trail does not claim that
    somebody redeemed a link nobody ever used.
    """
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_invite set revoked_at = now() "
            "where id = %s and consumed_at is null and revoked_at is null "
            "returning id",
            (invite_id,),
        )
        return bool(_rows(cur))


def reject_invitation(auth_user_id: str, enrollment_id: str, *, reason: str = "") -> bool:
    """A student declines an invitation. It ends before it ever granted anything."""
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        return False
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_enrollment set status = 'revoked', end_reason = %s "
            "where id = %s and student_member_id = %s and status = 'invited' "
            "returning id",
            (reason, enrollment_id, student_id),
        )
        return bool(_rows(cur))


def leave_teacher(auth_user_id: str, enrollment_id: str, *, reason: str = "") -> bool:
    """A student ends a relationship they had accepted.

    Their own practice records are untouched: ending a relationship withdraws the teacher's view of
    the work they assigned, it does not delete the student's history.
    """
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        return False
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_enrollment set status = 'revoked', end_reason = %s "
            "where id = %s and student_member_id = %s and status in ('invited', 'active') "
            "returning id",
            (reason, enrollment_id, student_id),
        )
        return bool(_rows(cur))


def end_enrollment(auth_user_id: str, enrollment_id: str, *, reason: str = "") -> bool:
    """A teacher ends the relationship from their side, or withdraws an unaccepted invitation."""
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        return False
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_enrollment set status = 'revoked', end_reason = %s "
            "where id = %s and teacher_member_id = %s and status in ('invited', 'active') "
            "returning id",
            (reason, enrollment_id, teacher_id),
        )
        return bool(_rows(cur))


def revoke_consent(auth_user_id: str, *, reason: str = "") -> dict:
    """The student withdraws consent, and every relationship resting on it ends with it.

    Both halves happen in one transaction on purpose. Withdrawing consent while leaving an active
    enrollment behind would tell a student they had revoked access that in fact still worked --
    which is why migration 017 also taught `edu_is_active_teacher_of` to require a live consent and
    refuses an active enrollment whose consent has been withdrawn. This function is the first of
    those three layers, not the only one.
    """
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        return {"consents": 0, "enrollments": 0}
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_consent set revoked_at = now() "
            "where student_member_id = %s and revoked_at is null returning id",
            (student_id,),
        )
        consent_ids = [str(row["id"]) for row in _rows(cur)]
        if not consent_ids:
            return {"consents": 0, "enrollments": 0}
        cur.execute(
            "update edu_enrollment set status = 'revoked', end_reason = %s "
            "where student_member_id = %s and status in ('invited', 'active') returning id",
            (reason or "consent withdrawn", student_id),
        )
        ended = len(_rows(cur))
    return {"consents": len(consent_ids), "enrollments": ended}


def my_relationships(auth_user_id: str) -> list[dict]:
    """Every educational relationship this account is party to, from either side.

    This is what outstanding item 7 needs: a student could previously see who their teachers were
    only by reading the database. The scope is reported as what it is rather than summarised, so a
    student is not told "limited access" when the row says otherwise.
    """
    member_ids = [str(m["id"]) for m in my_members(auth_user_id)]
    if not member_ids:
        return []
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select e.id, e.status, e.scope, e.invited_at, e.accepted_at, e.revoked_at, "
            "       e.ended_by, e.end_reason, e.teacher_member_id, e.student_member_id, "
            "       t.display_name as teacher_name, s.display_name as student_name, "
            "       t.verification_status as teacher_verification, "
            "       c.revoked_at as consent_revoked_at "
            "  from edu_enrollment e "
            # LEFT, not inner: edu_member_select_my_teacher lets a student read their
            # teacher's row only while the enrollment is invited/active, so after the
            # student withdraws consent that row is correctly unreadable. An inner join
            # then dropped the whole relationship and the student lost sight of the
            # withdrawal they had just made (12-24). The remedy is to stop insisting on a
            # row we are no longer entitled to, NOT to widen the policy: the counterparty
            # simply comes back unknown, which is the access loss working as designed.
            "  left join edu_member t on t.id = e.teacher_member_id "
            "  left join edu_member s on s.id = e.student_member_id "
            "  left join edu_consent c on c.id = e.consent_id "
            # ::uuid[] is required: member_ids is a list of str, which psycopg2 adapts to
            # text[], and PostgreSQL has no uuid = text operator. Without it this function
            # raised UndefinedFunction for every account that had a member row.
            " where e.teacher_member_id = any(%s::uuid[]) "
            "    or e.student_member_id = any(%s::uuid[]) "
            " order by e.invited_at desc",
            (member_ids, member_ids),
        )
        rows = [dict(row) for row in _rows(cur)]
    mine = set(member_ids)
    for row in rows:
        row["i_am"] = "student" if str(row["student_member_id"]) in mine else "teacher"
        name = (row["teacher_name"] if row["i_am"] == "student" else row["student_name"])
        # False when the counterparty's member row is no longer readable to this account.
        # The relationship still shows; the other person's details do not.
        row["counterparty_known"] = bool(name)
        row["counterparty"] = name or ""
        row["consent_live"] = row["status"] == "active" and row["consent_revoked_at"] is None
    return rows


__all__ = [
    "EduStoreError",
    "as_account",
    "assignment_steps",
    "attempts_for_assignment",
    "consume_invitation_SERVICE_PATH",
    "create_assignment",
    "create_invite",
    "feature_enabled",
    "member_id_for",
    "my_evidence",
    "my_feedback",
    "my_members",
    "pause_attempt",
    "progress_for_assignment",
    "record_automatic_evidence",
    "cancel_invitation",
    "end_enrollment",
    "leave_teacher",
    "my_relationships",
    "reject_invitation",
    "revoke_consent",
    "record_consent_and_activate",
    "record_self_report",
    "review_submission",
    "start_or_resume_attempt",
    "student_assignments",
    "submit_assignment",
    "submissions_for_teacher",
    "teacher_assignments",
    "teacher_pending_invites",
    "teacher_students",
]


# ---------------------------------------------------------------------------
# Practice programs (Phase 3)
#
# The efficiency rule this exists for: a teacher with 30 students must not build the same program 30
# times. A program is built once; scheduling it generates ordinary assignments, and an assignment
# already targets many students, so 30 students is one assignment per session with 30 targets.
# Every Phase 2 guarantee therefore applies to scheduled work unchanged.
# ---------------------------------------------------------------------------

def create_program(auth_user_id: str, *, name: str, description: str = "",
                   cadence: str = "weekly", is_template: bool = False,
                   source_template: str = "", level: str = "", focus: str = "",
                   instrument: str = "", genre: str = "",
                   personalised_for: str | None = None,
                   cloned_from: str | None = None) -> str:
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        raise EduStoreError("You are not registered as a teacher.")
    if cadence not in ("daily", "weekly"):
        raise EduStoreError("cadence must be 'daily' or 'weekly'")
    if not str(name or "").strip():
        raise EduStoreError("a program needs a name")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_program (teacher_member_id, name, description, cadence, is_template, "
            "source_template, level, focus, instrument, genre, personalised_for, cloned_from) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
            (teacher_id, str(name).strip(), str(description or ""), cadence, bool(is_template),
             str(source_template or ""), str(level or ""), str(focus or ""),
             str(instrument or ""), str(genre or ""), personalised_for, cloned_from),
        )
        return str(cur.fetchone()["id"])


def add_program_session(auth_user_id: str, program_id: str, *, title: str, objective: str = "",
                        instructions: str = "", total_minutes: int | None = None,
                        completion_rule: dict | None = None, weekday: int | None = None,
                        day_offset: int | None = None, order_index: int = 0) -> str:
    rule = completion_rule or {
        "require_recording": False, "require_ai_report": False, "require_teacher_review": True,
        "min_credited_minutes": 0, "min_verification_level": "self_reported",
    }
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_program_session (program_id, order_index, title, objective, "
            "instructions, total_minutes, completion_rule, weekday, day_offset) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id",
            (program_id, int(order_index), str(title).strip(), str(objective or ""),
             str(instructions or ""), total_minutes, json.dumps(rule), weekday, day_offset),
        )
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that program is not yours")
        return str(row["id"])


def add_program_step(auth_user_id: str, session_id: str, *, activity_kind: str,
                     settings: dict | None = None, requirements: dict | None = None,
                     order_index: int = 0, minutes: int = 0, objective: str = "",
                     instructions: str = "") -> str:
    from edu_launch import sanitize_launch_payload

    clean = sanitize_launch_payload(dict(settings or {}))
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_program_step (session_id, order_index, activity_kind, settings, "
            "requirements, minutes, objective, instructions) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s) returning id",
            (session_id, int(order_index), str(activity_kind), json.dumps(clean),
             json.dumps(dict(requirements or {})), int(minutes or 0), str(objective or ""),
             str(instructions or "")),
        )
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that program session is not yours")
        return str(row["id"])


def teacher_programs(auth_user_id: str, *, templates_only: bool = False,
                     include_templates: bool = True,
                     include_personalised: bool = True) -> list[dict]:
    """A teacher's programs. A saved template is a program with ``is_template`` set, so the same
    editor, scheduler and history serve both with no special cases."""
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        return []
    clauses = []
    if templates_only:
        clauses.append("and is_template")
    elif not include_templates:
        clauses.append("and not is_template")
    if not include_personalised:
        clauses.append("and personalised_for is null")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, name, description, cadence, created_at, is_template, source_template, "
            "level, focus, instrument, genre, personalised_for, cloned_from from edu_program "
            "where teacher_member_id = %s and archived_at is null "
            + " ".join(clauses) +
            " order by created_at desc",
            (teacher_id,),
        )
        return _rows(cur)


def program_sessions(auth_user_id: str, program_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, order_index, title, objective, instructions, total_minutes, "
            "completion_rule, weekday, day_offset from edu_program_session "
            "where program_id = %s order by order_index",
            (program_id,),
        )
        sessions = _rows(cur)
        for session in sessions:
            cur.execute(
                "select id, order_index, activity_kind, settings, requirements, minutes, "
                "objective, instructions "
                "from edu_program_step where session_id = %s order by order_index",
                (session["id"],),
            )
            session["steps"] = _rows(cur)
        return sessions


def clone_program(auth_user_id: str, program_id: str, *, name: str,
                  is_template: bool | None = None,
                  personalised_for: str | None = None) -> str:
    """Copy a program -- to make a template out of it, or an individual variant of it.

    This is how "individual adjustments without unintentionally changing assignments already issued
    to other students" is satisfied: the shared program is never edited for one student; it is
    cloned, and only the clone changes.
    """
    source = program_sessions(auth_user_id, program_id)
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select cadence, description, is_template, source_template, level, focus, instrument, "
            "genre from edu_program where id = %s", (program_id,))
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that program is not yours")
        cadence, description = row["cadence"], row["description"]
    new_id = create_program(
        auth_user_id, name=name, description=description, cadence=cadence,
        is_template=bool(row["is_template"] if is_template is None else is_template),
        source_template=row["source_template"], level=row["level"], focus=row["focus"],
        instrument=row["instrument"], genre=row["genre"],
        personalised_for=personalised_for, cloned_from=program_id,
    )
    for session in source:
        session_id = add_program_session(
            auth_user_id, new_id, title=session["title"], objective=session["objective"],
            instructions=session["instructions"], total_minutes=session["total_minutes"],
            completion_rule=session["completion_rule"], weekday=session["weekday"],
            day_offset=session["day_offset"], order_index=session["order_index"],
        )
        for step in session["steps"]:
            add_program_step(
                auth_user_id, session_id, activity_kind=step["activity_kind"],
                settings=step["settings"], requirements=step["requirements"],
                order_index=step["order_index"], minutes=step.get("minutes") or 0,
                objective=step.get("objective") or "",
                instructions=step.get("instructions") or "",
            )
    return new_id


def schedule_program(auth_user_id: str, program_id: str, *, student_member_ids: list[str],
                     starts_on: str, ends_on: str | None = None, occurrences: int = 1,
                     weekdays: list[int] | None = None, scope: str = "homework") -> dict:
    """Generate assignments from a program, for however many students, over a date range.

    One assignment per session per occurrence, each targeting every student given. Thirty students
    is thirty rows in edu_assignment_target, not thirty assignments -- which is what keeps a teacher
    from rebuilding the same program per student, and makes "copy last week" a re-run with a later
    start date.

    Two ways to place a session on a day, which is what gives the owner's Monday/Wednesday/Friday
    example both of its forms:

      * a session with its own ``weekday`` falls on that day -- use several sessions when Monday,
        Wednesday and Friday should each have a DIFFERENT routine;
      * ``weekdays`` repeats every dateless session on each listed day -- use it when the SAME
        routine runs on all three.

    The run itself is persisted in ``edu_program_schedule``, so a later edit can find exactly what
    it generated and history stays legible.
    """
    from datetime import date, timedelta

    if not student_member_ids:
        raise EduStoreError("no students given")
    sessions = program_sessions(auth_user_id, program_id)
    if not sessions:
        raise EduStoreError("that program has no sessions yet")

    with as_account(auth_user_id) as cur:
        cur.execute("select cadence from edu_program where id = %s", (program_id,))
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that program is not yours")
        cadence = str(row["cadence"])

    start = date.fromisoformat(str(starts_on))
    period = timedelta(days=7) if cadence == "weekly" else timedelta(days=1)

    if ends_on:
        end = date.fromisoformat(str(ends_on))
        if end < start:
            raise EduStoreError("a schedule cannot end before it starts")
        span = (end - start).days
        count = span // period.days + 1
    else:
        count = max(1, int(occurrences))
        # The last day the schedule COVERS, not the day the last occurrence starts.
        #
        # This was `start + period * (count - 1)`, i.e. the final occurrence's own start
        # date. Sessions placed on a later weekday legitimately fall after that date, and
        # the `if due > end: continue` filter below then dropped them without a word. Four
        # weeks of Monday/Wednesday/Friday produced ten sessions instead of twelve: the
        # last week kept its Monday and silently lost its Wednesday and Friday.
        #
        # A weekly schedule of N occurrences covers N whole weeks, so the last day it
        # covers is the day before week N+1 begins. That also makes the two ways of saying
        # the same thing agree: occurrences=2 from a Monday now ends on the same date as
        # passing ends_on 13 days out, which is what the equivalence test asserts.
        end = start + period * count - timedelta(days=1)

    wanted_days = sorted({int(d) for d in (weekdays or [])})
    for day in wanted_days:
        if not 0 <= day <= 6:
            raise EduStoreError("a weekday must be 0 (Monday) to 6 (Sunday)")

    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_program_schedule (program_id, starts_on, ends_on, weekdays) "
            "values (%s,%s,%s,%s) returning id",
            (program_id, start.isoformat(), end.isoformat(), wanted_days),
        )
        schedule_row = cur.fetchone()
        if schedule_row is None:
            raise EduStoreError("that program is not yours")
        schedule_id = str(schedule_row["id"])

    created: list[str] = []
    for occurrence in range(count):
        base = start + period * occurrence
        for session in sessions:
            if cadence == "weekly" and session["weekday"] is not None:
                due_dates = [base + timedelta(days=(int(session["weekday"]) - base.weekday()) % 7)]
            elif session["day_offset"] is not None:
                due_dates = [base + timedelta(days=int(session["day_offset"]))]
            elif wanted_days and cadence == "weekly":
                due_dates = [base + timedelta(days=(day - base.weekday()) % 7)
                             for day in wanted_days]
            else:
                due_dates = [base]
            steps = [
                {"activity_kind": s["activity_kind"], "settings": s["settings"],
                 "requirements": s["requirements"], "minutes": s.get("minutes") or 0,
                 "objective": s.get("objective") or "",
                 "instructions": s.get("instructions") or ""}
                for s in session["steps"]
            ]
            for due in due_dates:
                if due > end:
                    continue
                created.append(create_assignment(
                    auth_user_id,
                    title=session["title"],
                    objective=session["objective"],
                    instructions=session["instructions"],
                    total_minutes=session["total_minutes"],
                    due_at=f"{due.isoformat()}T23:59:59+00:00",
                    completion_rule=session["completion_rule"],
                    steps=steps,
                    student_member_ids=list(student_member_ids),
                    scope=scope,
                    schedule_id=schedule_id,
                    program_session_id=str(session["id"]),
                ))

    return {"schedule_id": schedule_id, "assignment_ids": created,
            "occurrences": count, "starts_on": start.isoformat(), "ends_on": end.isoformat()}


def program_assignments(auth_user_id: str, program_id: str, *,
                        only_future: bool = False) -> list[dict]:
    """Assignments generated from a program. ``only_future`` is what makes editing safe.

    Editing a program must never rewrite what a student has already done, so the edit path works on
    assignments whose due date has not passed and leaves the rest as the historical record.
    """
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        return []
    clause = "and a.due_at > now()" if only_future else ""
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select a.id, a.title, a.due_at, a.archived_at, s.id as session_id, s.order_index "
            "from edu_assignment a "
            "join edu_program_session s on s.id = a.program_session_id "
            f"where s.program_id = %s and a.teacher_member_id = %s {clause} "
            "order by a.due_at",
            (program_id, teacher_id),
        )
        return _rows(cur)


def archive_future_program_assignments(auth_user_id: str, program_id: str) -> int:
    """Withdraw future occurrences so a changed program can be rescheduled.

    Archives rather than deletes: a student may already have practised against a future assignment,
    and their evidence is theirs. Past occurrences are never touched.
    """
    future = program_assignments(auth_user_id, program_id, only_future=True)
    if not future:
        return 0
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_assignment set archived_at = now() "
            "where id = any(%s::uuid[]) and archived_at is null",
            ([str(a["id"]) for a in future],),
        )
        return cur.rowcount


# ---------------------------------------------------------------------------
# Reporting and history (Phase 3)
#
# Every figure here is reported with the level that produced it. The levels are never summed
# into one number, because they do not measure the same thing: app-measured time, a student's own
# report, a submitted recording, an analysis and a teacher's judgement are different kinds of claim.
# ---------------------------------------------------------------------------

def student_history(auth_user_id: str, student_member_id: str = "", *,
                    days: int = 90) -> list[dict]:
    """Assignment-linked practice over a window, newest first.

    A teacher may pass a student they are authorized for; a student passes nothing and gets their
    own. Row-level security decides either way — if the caller is not entitled to that student, the
    result is empty rather than an error.
    """
    with as_account(auth_user_id) as cur:
        clause = "and e.student_member_id = %s" if student_member_id else ""
        params: tuple = (int(days),) if not student_member_id else (int(days), student_member_id)
        cur.execute(
            "select e.observed_at::date as day, e.level, e.source, a.title, "
            "       e.student_member_id, e.metrics "
            "from edu_evidence e join edu_assignment a on a.id = e.assignment_id "
            f"where e.observed_at > now() - make_interval(days => %s) {clause} "
            "order by e.observed_at desc",
            params,
        )
        return _rows(cur)


def progress_summary(auth_user_id: str, student_member_id: str, *, days: int = 90) -> dict:
    """One student's progress, kept separated by what actually produced each figure."""
    rows = student_history(auth_user_id, student_member_id, days=days)
    by_level: dict[str, int] = {}
    credited = 0
    days_practised: set = set()
    for row in rows:
        level = str(row["level"])
        by_level[level] = by_level.get(level, 0) + 1
        metrics = row.get("metrics") or {}
        if isinstance(metrics, dict):
            credited += int(metrics.get("credited_seconds") or 0)
        days_practised.add(row["day"])
    return {
        "evidence_by_level": by_level,
        "app_measured_seconds": credited,
        "days_with_activity": len(days_practised),
        "window_days": int(days),
        # Stated so a reader cannot add these together by mistake.
        "note": (
            "app-measured time and student-reported time are not added together; a recording and a "
            "teacher review are judgements, not durations"
        ),
    }


def class_report(auth_user_id: str, *, days: int = 30) -> list[dict]:
    """Every authorized student, with the same separation. For a teacher with a class to review."""
    students = teacher_students(auth_user_id)
    report = []
    for student in students:
        if student.get("enrollment_status") != "active":
            continue
        summary = progress_summary(auth_user_id, str(student["id"]), days=days)
        report.append({
            "student_member_id": str(student["id"]),
            "display_name": student.get("display_name"),
            **summary,
        })
    return report


# ---------------------------------------------------------------------------
# Phase 3 expanded: saving routines, personalising, schedules, notifications,
# curriculum goals, and the rollup feeders
# ---------------------------------------------------------------------------

def save_routine(auth_user_id: str, payload: dict, *, weekday: int | None = None,
                 day_offset: int | None = None, is_template: bool | None = None,
                 personalised_for: str | None = None) -> str:
    """Store a generated or hand-built routine as a program (or a template).

    ``payload`` is what ``edu_templates.routine_to_program_payload`` produces, so generating a
    routine, opening a template and saving one all travel the same shape.
    """
    program_id = create_program(
        auth_user_id,
        name=str(payload.get("name") or "Practice program"),
        description=str(payload.get("description") or ""),
        cadence=str(payload.get("cadence") or "weekly"),
        is_template=bool(payload.get("is_template") if is_template is None else is_template),
        source_template=str(payload.get("source_template") or ""),
        level=str(payload.get("level") or ""),
        focus=str(payload.get("focus") or ""),
        instrument=str(payload.get("instrument") or ""),
        genre=str(payload.get("genre") or ""),
        personalised_for=personalised_for,
    )
    session = dict(payload.get("session") or {})
    session_id = add_program_session(
        auth_user_id, program_id,
        title=str(session.get("title") or payload.get("name") or "Practice session"),
        objective=str(session.get("objective") or ""),
        instructions=str(session.get("instructions") or ""),
        total_minutes=session.get("total_minutes"),
        completion_rule=session.get("completion_rule"),
        weekday=weekday, day_offset=day_offset,
    )
    for index, step in enumerate(payload.get("steps") or []):
        add_program_step(
            auth_user_id, session_id,
            activity_kind=str(step.get("activity_kind") or ""),
            settings=dict(step.get("settings") or {}),
            requirements=dict(step.get("requirements") or {}),
            order_index=index,
            minutes=int(step.get("minutes") or 0),
            objective=str(step.get("objective") or ""),
            instructions=str(step.get("instructions") or ""),
        )
    return program_id


def add_routine_session(auth_user_id: str, program_id: str, payload: dict, *,
                        weekday: int | None = None, day_offset: int | None = None,
                        order_index: int | None = None) -> str:
    """Add another day's routine to an existing program -- a different Monday from Wednesday."""
    if order_index is None:
        order_index = len(program_sessions(auth_user_id, program_id))
    session = dict(payload.get("session") or {})
    session_id = add_program_session(
        auth_user_id, program_id,
        title=str(session.get("title") or payload.get("name") or "Practice session"),
        objective=str(session.get("objective") or ""),
        instructions=str(session.get("instructions") or ""),
        total_minutes=session.get("total_minutes"),
        completion_rule=session.get("completion_rule"),
        weekday=weekday, day_offset=day_offset, order_index=int(order_index),
    )
    for index, step in enumerate(payload.get("steps") or []):
        add_program_step(
            auth_user_id, session_id,
            activity_kind=str(step.get("activity_kind") or ""),
            settings=dict(step.get("settings") or {}),
            requirements=dict(step.get("requirements") or {}),
            order_index=index,
            minutes=int(step.get("minutes") or 0),
            objective=str(step.get("objective") or ""),
            instructions=str(step.get("instructions") or ""),
        )
    return session_id


def program_schedules(auth_user_id: str, program_id: str) -> list[dict]:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, starts_on, ends_on, weekdays, created_at, cancelled_at "
            "from edu_program_schedule where program_id = %s order by starts_on desc",
            (program_id,),
        )
        return _rows(cur)


def cancel_schedule(auth_user_id: str, schedule_id: str) -> int:
    """Withdraw a scheduling run's FUTURE assignments. Past ones are the historical record.

    Archives rather than deletes, for the same reason as everywhere else: a student may already
    have practised against a future assignment, and their evidence is theirs.
    """
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        raise EduStoreError("You are not registered as a teacher.")
    with as_account(auth_user_id) as cur:
        cur.execute(
            # Future-dated AND not yet worked on. The due date alone is not enough: a student
            # can practise an assignment days before it is due, and withdrawing it then takes
            # finished work off their screen. This function's own note already said "a
            # student may already have practised against a future assignment, and their
            # evidence is theirs" -- the evidence survived archiving, but the assignment it
            # belonged to did not, so the student saw their completed session disappear.
            "update edu_assignment set archived_at = now() where schedule_id = %s "
            "and teacher_member_id = %s and archived_at is null and due_at > now() "
            "and not exists (select 1 from edu_evidence e "
            "                where e.assignment_id = edu_assignment.id)",
            (schedule_id, teacher_id),
        )
        archived = cur.rowcount
        cur.execute(
            "update edu_program_schedule set cancelled_at = now() where id = %s",
            (schedule_id,),
        )
        return archived


def detach_student_from_future(auth_user_id: str, program_id: str,
                               student_member_id: str) -> int:
    """Remove one student from a shared program's future assignments, leaving everyone else's
    exactly as issued. The first half of personalising a program for one student."""
    future = program_assignments(auth_user_id, program_id, only_future=True)
    if not future:
        return 0
    with as_account(auth_user_id) as cur:
        cur.execute(
            # Not from an assignment this student has already practised. Same defect as the
            # one the worked example caught in cancel_schedule: the evidence row survives
            # either way, but removing the target takes the session out of the student's own
            # day view, so finished work vanishes from the person who did it.
            "delete from edu_assignment_target where student_member_id = %s "
            "and assignment_id = any(%s::uuid[]) "
            "and not exists (select 1 from edu_evidence e "
            "                where e.assignment_id = edu_assignment_target.assignment_id "
            "                  and e.student_member_id = %s)",
            (student_member_id, [str(a["id"]) for a in future], student_member_id),
        )
        return cur.rowcount


def personalise_program_for_student(auth_user_id: str, program_id: str, *,
                                    student_member_id: str, name: str = "",
                                    starts_on: str = "", ends_on: str | None = None,
                                    occurrences: int = 1,
                                    weekdays: list[int] | None = None) -> dict:
    """Give one student their own variant of a shared program.

    The owner's requirement is that an individual adjustment must not disturb assignments already
    issued to other students, so nothing about the shared program is edited. Instead: clone it,
    take this student out of the shared program's future occurrences, and schedule the clone for
    them alone. The other students' assignments are never touched, and the student's own past work
    stays attached to the assignments it was done against.
    """
    with as_account(auth_user_id) as cur:
        cur.execute("select name from edu_program where id = %s", (program_id,))
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that program is not yours")
        base_name = str(row["name"])
    clone_id = clone_program(
        auth_user_id, program_id,
        name=(name or f"{base_name} (personalised)"),
        is_template=False, personalised_for=student_member_id,
    )
    detached = detach_student_from_future(auth_user_id, program_id, student_member_id)
    scheduled: dict = {}
    if starts_on:
        scheduled = schedule_program(
            auth_user_id, clone_id, student_member_ids=[student_member_id],
            starts_on=starts_on, ends_on=ends_on, occurrences=occurrences, weekdays=weekdays,
        )
    return {"program_id": clone_id, "detached_targets": detached, "schedule": scheduled}


# --- notifications -----------------------------------------------------------------------

def notify(auth_user_id: str, *, member_id: str, kind: str, body: str,
           assignment_id: str | None = None, about_member_id: str | None = None,
           dedupe_key: str = "") -> bool:
    """Queue one in-app notification. False when an identical one was already queued.

    ``dedupe_key`` names what the fact IS, and only a non-empty key deduplicates -- the same pattern
    ``edu_evidence`` uses for a replayed pass. Pass one where a Streamlit rerun could raise the same
    fact twice, so a teacher does not see the same completion six times. Leave it empty where a
    repeat is a genuinely new event: a schedule changed twice is two pieces of news, and 009's
    blanket index would have allowed only the first for the rest of that member's life.
    """
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_notification (member_id, kind, assignment_id, about_member_id, body, "
            "dedupe_key) values (%s,%s,%s,%s,%s,%s) on conflict do nothing returning id",
            (member_id, kind, assignment_id, about_member_id, str(body or ""),
             str(dedupe_key or "")),
        )
        return bool(_rows(cur))


def my_notifications(auth_user_id: str, *, role: str = "", unread_only: bool = False,
                     limit: int = 50) -> list[dict]:
    member_id = member_id_for(auth_user_id, role) if role else ""
    clauses = []
    params: list = []
    if member_id:
        clauses.append("and member_id = %s")
        params.append(member_id)
    if unread_only:
        clauses.append("and read_at is null")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, member_id, kind, assignment_id, about_member_id, body, dedupe_key, "
            "created_at, read_at "
            "from edu_notification where true " + " ".join(clauses) +
            " order by created_at desc limit %s",
            (*params, int(limit)),
        )
        return _rows(cur)


def unread_notification_count(auth_user_id: str, *, role: str = "") -> int:
    return len(my_notifications(auth_user_id, role=role, unread_only=True, limit=500))


def mark_notification_read(auth_user_id: str, notification_id: str) -> None:
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_notification set read_at = now() where id = %s and read_at is null",
            (notification_id,),
        )


def mark_all_notifications_read(auth_user_id: str, *, role: str = "") -> int:
    member_id = member_id_for(auth_user_id, role) if role else ""
    with as_account(auth_user_id) as cur:
        if member_id:
            cur.execute(
                "update edu_notification set read_at = now() "
                "where member_id = %s and read_at is null", (member_id,))
        else:
            cur.execute("update edu_notification set read_at = now() where read_at is null")
        return cur.rowcount


# --- long-term curriculum and skill development ---------------------------------------------

def create_goal(auth_user_id: str, *, student_member_id: str, title: str, detail: str = "",
                skill_area: str = "", target_level: str = "") -> str:
    """A long-term development goal a teacher sets for a student.

    Deliberately not derived from minutes: whether a student has developed a skill is a teacher's
    judgment, and ``evidence_note`` records what the teacher accepted as showing it.
    """
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        raise EduStoreError("You are not registered as a teacher.")
    if target_level not in ("", "beginner", "intermediate", "advanced"):
        raise EduStoreError("target_level must be beginner, intermediate, advanced, or blank")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_curriculum_goal (teacher_member_id, student_member_id, title, detail, "
            "skill_area, target_level) values (%s,%s,%s,%s,%s,%s) returning id",
            (teacher_id, student_member_id, str(title).strip(), str(detail or ""),
             str(skill_area or ""), str(target_level or "")),
        )
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that student is not enrolled with you")
        return str(row["id"])


def goals_for_student(auth_user_id: str, student_member_id: str = "", *,
                      include_closed: bool = False) -> list[dict]:
    clauses = []
    params: list = []
    if student_member_id:
        clauses.append("and student_member_id = %s")
        params.append(student_member_id)
    if not include_closed:
        clauses.append("and status in ('active', 'paused')")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, teacher_member_id, student_member_id, title, detail, skill_area, "
            "target_level, status, evidence_note, opened_at, achieved_at "
            "from edu_curriculum_goal where true " + " ".join(clauses) +
            " order by opened_at desc",
            tuple(params),
        )
        return _rows(cur)


def set_goal_status(auth_user_id: str, goal_id: str, *, status: str,
                    evidence_note: str = "") -> None:
    """Only a teacher may close a goal, and achieving one requires saying what showed it."""
    if status not in ("active", "achieved", "paused", "dropped"):
        raise EduStoreError("unknown goal status")
    if status == "achieved" and not str(evidence_note or "").strip():
        raise EduStoreError(
            "say what showed the goal was met; an achieved goal with no basis is not a record")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_curriculum_goal set status = %s, evidence_note = %s, "
            "achieved_at = case when %s = 'achieved' then now() else null end where id = %s",
            (status, str(evidence_note or ""), status, goal_id),
        )
        if not cur.rowcount:
            raise EduStoreError("that goal is not yours to change")


# --- feeders for the rollups in edu_minutes ----------------------------------------------------

def evidence_rows_for_period(auth_user_id: str, *, student_member_id: str = "",
                             since: str = "", until: str = "") -> list[dict]:
    """Evidence rows shaped for ``edu_minutes``. RLS decides what this can actually see.

    ``scope`` comes from the assignment, so lesson activity can be told from homework without the
    evidence row having to carry it.
    """
    clauses = []
    params: list = []
    if student_member_id:
        clauses.append("and e.student_member_id = %s")
        params.append(student_member_id)
    if since:
        clauses.append("and e.observed_at >= %s")
        params.append(since)
    if until:
        clauses.append("and e.observed_at < %s")
        params.append(until)
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select e.id, e.assignment_id, e.step_id, e.student_member_id, e.level, e.source, "
            "e.source_ref, e.observed_at, e.metrics, a.scope, a.title as assignment_title, "
            "a.completion_rule "
            "from edu_evidence e join edu_assignment a on a.id = e.assignment_id "
            "where true " + " ".join(clauses) + " order by e.observed_at",
            tuple(params),
        )
        return _rows(cur)


def assigned_minutes_by_day(auth_user_id: str, *, student_member_id: str = "",
                            since: str = "", until: str = "",
                            scope: str = "homework") -> dict:
    """Assigned minutes per due date, for the 'assigned' side of the dashboard.

    Counts an assignment's own ``total_minutes`` when it has one, falling back to the sum of its
    steps' minutes, so a routine built step by step still has a daily target.
    """
    clauses = []
    params: list = []
    if student_member_id:
        clauses.append("and t.student_member_id = %s")
        params.append(student_member_id)
    if since:
        clauses.append("and a.due_at >= %s")
        params.append(since)
    if until:
        clauses.append("and a.due_at < %s")
        params.append(until)
    if scope:
        clauses.append("and a.scope = %s")
        params.append(scope)
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select (a.due_at at time zone 'UTC')::date as day, "
            "sum(coalesce(a.total_minutes, step_minutes.total, 0)) as minutes "
            "from edu_assignment a "
            "join edu_assignment_target t on t.assignment_id = a.id "
            "left join lateral (select sum(minutes) as total from edu_assignment_step s "
            "                   where s.assignment_id = a.id) step_minutes on true "
            "where a.archived_at is null and a.due_at is not null " + " ".join(clauses) +
            " group by 1 order by 1",
            tuple(params),
        )
        return {row["day"]: int(row["minutes"] or 0) for row in _rows(cur)}


def student_day_assignments(auth_user_id: str, *, day: str = "",
                            scope: str = "homework") -> list[dict]:
    """What a student is asked to practise on one day, with its steps.

    This is the student's "today" view. It reads through the student's own account, so a student
    only ever sees assignments actually targeted at them.
    """
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        return []
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select a.id, a.title, a.objective, a.instructions, a.total_minutes, a.due_at, "
            "a.completion_rule, a.scope, a.program_session_id, a.teacher_member_id "
            "from edu_assignment a join edu_assignment_target t on t.assignment_id = a.id "
            "where t.student_member_id = %s and a.archived_at is null and a.scope = %s "
            "and (%s = '' or (a.due_at at time zone 'UTC')::date = %s::date) "
            "order by a.due_at",
            (student_id, scope, day, day or None),
        )
        assignments = _rows(cur)
        for assignment in assignments:
            cur.execute(
                "select id, order_index, activity_kind, settings, requirements, launch_payload, "
                "minutes, objective, instructions from edu_assignment_step "
                "where assignment_id = %s order by order_index",
                (assignment["id"],),
            )
            assignment["steps"] = _rows(cur)
        return assignments


# ---------------------------------------------------------------------------
# Recording submissions: a pointer and the student's deliberate act, never audio
# ---------------------------------------------------------------------------
#
# See edu/migrations/010_edu_recording_shares.sql for why this stores no bytes. The short version:
# media_storage.py already holds the student's recordings and already meters egress, so the
# educational system keeps a reference and a consent. Fetching the object is NOT implemented -- it
# needs a grant that is a live Supabase change, and this organisation has an open egress concern.

#: What a teacher can and cannot do with a submission today. Shown wherever one appears, so nobody
#: has to infer it from a missing button.
PLAYBACK_NOT_AVAILABLE = (
    "The recording stays in the student's own storage. Playing it from here needs a storage grant "
    "that has not been approved yet, so for now you can see that a take exists and what the "
    "student said about it."
)


def share_recording(auth_user_id: str, *, assignment_id: str, recording_ref: str,
                    teacher_member_id: str, step_id: str | None = None,
                    filename: str = "", duration_seconds: int | None = None,
                    note: str = "") -> str:
    """The student submits one of their own recordings to one assignment.

    Only the student can call this for themselves -- the policy checks it, not just this function.
    Nothing is copied: ``recording_ref`` points at a recording the student already has.
    """
    student_id = member_id_for(auth_user_id, "student")
    if not student_id:
        raise EduStoreError("You are not registered as a student.")
    if not str(recording_ref or "").strip():
        raise EduStoreError("a submission needs a recording to point at")
    with as_account(auth_user_id) as cur:
        cur.execute(
            "insert into edu_recording_share (student_member_id, teacher_member_id, "
            "assignment_id, step_id, recording_ref, filename, duration_seconds, student_note) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s) "
            "on conflict (assignment_id, student_member_id, recording_ref) do update "
            "set revoked_at = null, student_note = excluded.student_note, shared_at = now() "
            "returning id",
            (student_id, teacher_member_id, assignment_id, step_id,
             str(recording_ref).strip(), str(filename or ""), duration_seconds,
             str(note or "")),
        )
        row = cur.fetchone()
        if row is None:
            raise EduStoreError("that assignment is not yours to submit against")
        share_id = str(row["id"])
        # The evidence level a submission produces. It says a take exists -- not that it was good.
        cur.execute(
            "insert into edu_evidence (assignment_id, step_id, student_member_id, level, source, "
            "source_ref, metrics) "
            "values (%s,%s,%s,'recording_submitted','recording_share',%s,%s) "
            "on conflict do nothing",
            (assignment_id, step_id, student_id, share_id,
             json.dumps({"filename": str(filename or ""),
                         "duration_seconds": duration_seconds,
                         "means": "a recording exists and the student chose to share it; it is "
                                  "not an assessment of how it sounded"})),
        )
    try:
        notify(auth_user_id, member_id=teacher_member_id, kind="recording_submitted",
               assignment_id=assignment_id, about_member_id=student_id,
               body="A student submitted a recording",
               dedupe_key=f"recording:{share_id}")
    except Exception:                                   # noqa: BLE001 - news must not block the act
        pass
    return share_id


def revoke_recording_share(auth_user_id: str, share_id: str) -> None:
    """The student withdraws a submission. Consent that cannot be taken back is not consent."""
    with as_account(auth_user_id) as cur:
        cur.execute(
            "update edu_recording_share set revoked_at = now() "
            "where id = %s and revoked_at is null", (share_id,))
        if not cur.rowcount:
            raise EduStoreError("that submission is not yours to withdraw")


def my_recording_shares(auth_user_id: str, *, assignment_id: str = "") -> list[dict]:
    clauses = []
    params: list = []
    if assignment_id:
        clauses.append("and assignment_id = %s")
        params.append(assignment_id)
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select id, assignment_id, step_id, recording_ref, filename, duration_seconds, "
            "student_note, shared_at, revoked_at from edu_recording_share where true "
            + " ".join(clauses) + " order by shared_at desc",
            tuple(params),
        )
        return _rows(cur)


def recording_shares_for_teacher(auth_user_id: str, *, assignment_id: str = "") -> list[dict]:
    """Submissions shared with this teacher. Metadata only -- there is no audio here to return."""
    teacher_id = member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        return []
    clauses = []
    params: list = [teacher_id]
    if assignment_id:
        clauses.append("and s.assignment_id = %s")
        params.append(assignment_id)
    with as_account(auth_user_id) as cur:
        cur.execute(
            "select s.id, s.assignment_id, s.step_id, s.student_member_id, m.display_name, "
            "s.filename, s.duration_seconds, s.student_note, s.shared_at, a.title "
            "from edu_recording_share s "
            "join edu_member m on m.id = s.student_member_id "
            "join edu_assignment a on a.id = s.assignment_id "
            "where s.teacher_member_id = %s and s.revoked_at is null "
            + " ".join(clauses) + " order by s.shared_at desc",
            tuple(params),
        )
        rows = _rows(cur)
    # recording_ref is deliberately not selected: a teacher has no use for a pointer they cannot
    # fetch, and not returning it keeps the reference out of any teacher-facing surface.
    for row in rows:
        row["playback"] = PLAYBACK_NOT_AVAILABLE
    return rows
