"""Migrations 013-016 on a fresh database AND on an existing one holding historical records.

Verification items 2, 5, 6 and 7 of the 2026-12-22 request.

The fresh case is the easy one and was already implied by the bootstrap. The case that actually
carries risk is the upgrade: a database that already holds evidence banked under the two-level
model, where three activities wrote ``auto_tracked`` rows with no ``credited_seconds``. Migration
013 must widen the constraint and the policy **without rewriting one byte of that history**, and the
reader must go on classifying those rows the way they were meant when they were written.

Two databases are built in one cluster:

* ``edu_013_fresh``   -- 000..013 applied in order, as a new deployment would.
* ``edu_013_upgrade`` -- 000..012 applied, historical evidence seeded, THEN 013 applied.

Run as:  python edu/tests/run_edu_013_upgrade.py [workdir]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))

import run_edu_db_security as H  # noqa: E402  (binaries, cluster, roles, jwt)

import edu_minutes  # noqa: E402

# Taken from the bootstrap's own list rather than retyped: three of the names I first wrote by hand
# were wrong (003-005), and a wrong name here would silently skip a migration and test the wrong
# schema.
sys.path.insert(0, str(REPO / "edu" / "demo"))
from bootstrap_local_db import MIGRATIONS as ALL_MIGRATIONS  # noqa: E402

MIGRATION_013 = "013_edu_confirmed_untimed_level.sql"
#: The migrations under test. Everything before them is "the existing database".
NEW_MIGRATIONS = (
    MIGRATION_013,
    "014_edu_enrollment_consent_boundary.sql",
    "015_edu_member_status_guard.sql",
    "016_edu_enrollment_scope_transition.sql",
    "017_edu_relationship_lifecycle.sql",
    "018_edu_minor_enrollment_gate.sql",
    "019_edu_invitation_acceptance.sql",
)
assert ALL_MIGRATIONS[-len(NEW_MIGRATIONS):] == NEW_MIGRATIONS, ALL_MIGRATIONS
MIGRATIONS_TO_012 = ALL_MIGRATIONS[:-len(NEW_MIGRATIONS)]
assert len(MIGRATIONS_TO_012) == 13, MIGRATIONS_TO_012

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, actual, expected) -> None:
    ok = actual == expected
    RESULTS.append((label, ok, "" if ok else f"expected {expected!r}, got {actual!r}"))


def note(label: str, text: str) -> None:
    """A finding that is reported, not asserted. Used for the read-only historical audit."""
    RESULTS.append((f"[note] {label}: {text}", True, ""))


# --- fixtures ------------------------------------------------------------------------------
#
# Two schools, so cross-school isolation has something to cross. Fictional adults only.

SEED = """
insert into education.edu_org (id, name) values
    ('a0000000-0000-4000-8000-000000000001', 'Fictional School One'),
    ('a0000000-0000-4000-8000-000000000002', 'Fictional School Two');

insert into education.edu_member (id, auth_user_id, org_id, role, display_name, status) values
    ('b0000000-0000-4000-8000-000000000011', '11111111-1111-4111-8111-111111111111',
     'a0000000-0000-4000-8000-000000000001', 'teacher', 'Teacher One', 'active'),
    ('b0000000-0000-4000-8000-000000000012', '22222222-2222-4222-8222-222222222222',
     'a0000000-0000-4000-8000-000000000001', 'student', 'Student A', 'active'),
    ('b0000000-0000-4000-8000-000000000013', '33333333-3333-4333-8333-333333333333',
     'a0000000-0000-4000-8000-000000000001', 'student', 'Student B', 'active'),
    ('b0000000-0000-4000-8000-000000000021', '44444444-4444-4444-8444-444444444444',
     'a0000000-0000-4000-8000-000000000002', 'teacher', 'Teacher Two', 'active'),
    ('b0000000-0000-4000-8000-000000000022', '55555555-5555-4555-8555-555555555555',
     'a0000000-0000-4000-8000-000000000002', 'student', 'Student C', 'active'),
    ('b0000000-0000-4000-8000-000000000031', '66666666-6666-4666-8666-666666666666',
     'a0000000-0000-4000-8000-000000000001', 'school_admin', 'Admin One', 'active');

-- edu_enrollment.scope is jsonb, and an active enrollment needs a consent row: the
-- edu_enrollment_active_needs_consent CHECK constraint enforces that independently of any policy.
-- An earlier version of this seed wrote the bare token 'assignments_only' into scope and supplied no
-- consent, so nothing was created and sixteen downstream checks failed for one reason.
insert into education.edu_consent (id, student_member_id, kind, granted_by, granted_at) values
    ('f0000000-0000-4000-8000-000000000012', 'b0000000-0000-4000-8000-000000000012',
     'student_self', 'student', now()),
    ('f0000000-0000-4000-8000-000000000013', 'b0000000-0000-4000-8000-000000000013',
     'student_self', 'student', now()),
    ('f0000000-0000-4000-8000-000000000022', 'b0000000-0000-4000-8000-000000000022',
     'student_self', 'student', now());

insert into education.edu_enrollment
    (teacher_member_id, student_member_id, org_id, status, accepted_at, consent_id, scope) values
    ('b0000000-0000-4000-8000-000000000011', 'b0000000-0000-4000-8000-000000000012',
     'a0000000-0000-4000-8000-000000000001', 'active', now(),
     'f0000000-0000-4000-8000-000000000012',
     '{"assignments_only": true, "full_practice_history": false}'::jsonb),
    ('b0000000-0000-4000-8000-000000000011', 'b0000000-0000-4000-8000-000000000013',
     'a0000000-0000-4000-8000-000000000001', 'active', now(),
     'f0000000-0000-4000-8000-000000000013',
     '{"assignments_only": true, "full_practice_history": false}'::jsonb),
    ('b0000000-0000-4000-8000-000000000021', 'b0000000-0000-4000-8000-000000000022',
     'a0000000-0000-4000-8000-000000000002', 'active', now(),
     'f0000000-0000-4000-8000-000000000022',
     '{"assignments_only": true, "full_practice_history": false}'::jsonb);

insert into education.edu_assignment
    (id, teacher_member_id, title, total_minutes, archived_at) values
    ('c0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000011',
     'Historical homework', 90, null),
    ('c0000000-0000-4000-8000-000000000002', 'b0000000-0000-4000-8000-000000000021',
     'Other school homework', 60, null);

insert into education.edu_assignment_step
    (id, assignment_id, order_index, activity_kind, settings, requirements) values
    ('d0000000-0000-4000-8000-000000000001', 'c0000000-0000-4000-8000-000000000001', 0,
     'composition', '{}'::jsonb, '{}'::jsonb),
    ('d0000000-0000-4000-8000-000000000002', 'c0000000-0000-4000-8000-000000000001', 1,
     'backing_track', '{}'::jsonb, '{}'::jsonb);

insert into education.edu_assignment_target (assignment_id, student_member_id) values
    ('c0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000012'),
    ('c0000000-0000-4000-8000-000000000002', 'b0000000-0000-4000-8000-000000000022');
"""

#: Evidence as the two-level model wrote it. The first row is the shape this whole migration is
#: about: an engagement confirmation stored as auto_tracked, with no credited_seconds.
HISTORICAL_EVIDENCE = """
insert into education.edu_evidence
    (id, assignment_id, step_id, student_member_id, level, source, source_ref, metrics) values
    ('e0000000-0000-4000-8000-000000000001', 'c0000000-0000-4000-8000-000000000001',
     'd0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000012',
     'auto_tracked', 'composition_saved', 'hist-1',
     '{"carries_duration": false, "signal": "composition_saved"}'::jsonb),
    ('e0000000-0000-4000-8000-000000000002', 'c0000000-0000-4000-8000-000000000001',
     'd0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000012',
     'auto_tracked', 'song_coaching_used', 'hist-2',
     '{"carries_duration": false, "signal": "song_coaching_used"}'::jsonb),
    ('e0000000-0000-4000-8000-000000000003', 'c0000000-0000-4000-8000-000000000001',
     'd0000000-0000-4000-8000-000000000002', 'b0000000-0000-4000-8000-000000000012',
     'auto_tracked', 'audio_pass_finished', 'hist-3',
     '{"credited_seconds": 1200, "signal": "audio_pass_finished"}'::jsonb),
    ('e0000000-0000-4000-8000-000000000004', 'c0000000-0000-4000-8000-000000000001',
     null, 'b0000000-0000-4000-8000-000000000012',
     'self_reported', 'practice_log', 'hist-4', '{"minutes": 25}'::jsonb),
    ('e0000000-0000-4000-8000-000000000005', 'c0000000-0000-4000-8000-000000000002',
     null, 'b0000000-0000-4000-8000-000000000022',
     'auto_tracked', 'mission_started', 'hist-5',
     '{"carries_duration": false, "signal": "mission_started"}'::jsonb);
"""

SNAPSHOT_SQL = """
select id::text, level, source, source_ref, metrics::text
from education.edu_evidence order by id
"""

CONSTRAINT_SQL = """
select pg_get_constraintdef(c.oid)
from pg_constraint c
join pg_class t on t.oid = c.conrelid
join pg_namespace n on n.oid = t.relnamespace
where n.nspname = 'education' and t.relname = 'edu_evidence'
  and c.contype = 'c' and c.conname = 'edu_evidence_level_check'
"""

POLICY_SQL = """
select pg_get_expr(p.polwithcheck, p.polrelid)
from pg_policy p
join pg_class t on t.oid = p.polrelid
join pg_namespace n on n.oid = t.relnamespace
where n.nspname = 'education' and t.relname = 'edu_evidence'
  and p.polname = 'edu_evidence_insert_student'
"""


def apply_all(cluster, db: str, names) -> str:
    for name in names:
        err = cluster.run_file(REPO / "edu" / "migrations" / name, db=db)
        if err:
            return f"{name}: {err}"
    return ""


def constraint_checks(cluster, db: str, prefix: str) -> None:
    got = cluster.query(CONSTRAINT_SQL, db=db)
    definition = got[0][0] if got else ""
    check(f"{prefix}: level constraint exists", bool(definition), True)
    check(f"{prefix}: constraint admits confirmed_untimed",
          "confirmed_untimed" in definition, True)
    # Widened, not swapped: the levels only a teacher or an analysis run may produce must still be
    # accepted by the column, since the policy -- not the constraint -- is what withholds them.
    for level in ("auto_tracked", "self_reported", "recording_submitted",
                  "ai_analyzed", "teacher_reviewed"):
        check(f"{prefix}: constraint still admits {level}", level in definition, True)

    got = cluster.query(POLICY_SQL, db=db)
    policy = got[0][0] if got else ""
    check(f"{prefix}: student insert policy exists", bool(policy), True)
    check(f"{prefix}: policy admits confirmed_untimed", "confirmed_untimed" in policy, True)
    for level in ("ai_analyzed", "teacher_reviewed"):
        check(f"{prefix}: policy still withholds {level}", level not in policy, True)


def main() -> int:
    H.WORK.mkdir(parents=True, exist_ok=True)
    print(f"workdir {H.WORK}  pg:{H.PGPORT}")
    pg, _ = H.fetch_binaries()
    H.ensure_psycopg()
    cluster = H.Cluster(pg)
    try:
        cluster.start()

        # ---------------------------------------------------------------- item 2a: fresh
        err = cluster.run_sql("create database edu_013_fresh", db="postgres")
        check("fresh: database created", err, "")
        err = apply_all(cluster, "edu_013_fresh", ALL_MIGRATIONS)
        check("fresh: every migration applies cleanly", err, "")
        if not err:
            constraint_checks(cluster, "edu_013_fresh", "fresh")

        # ------------------------------------------------- item 2b: upgrade with history
        err = cluster.run_sql("create database edu_013_upgrade", db="postgres")
        check("upgrade: database created", err, "")
        err = apply_all(cluster, "edu_013_upgrade", MIGRATIONS_TO_012)
        check("upgrade: 000..012 apply cleanly", err, "")

        if err:
            return _report()

        err = cluster.run_sql(SEED, db="edu_013_upgrade")
        check("upgrade: fixtures seeded", err, "")
        err = cluster.run_sql(HISTORICAL_EVIDENCE, db="edu_013_upgrade")
        check("upgrade: historical evidence seeded under the two-level model", err, "")

        before = cluster.query(SNAPSHOT_SQL, db="edu_013_upgrade")
        check("upgrade: five historical rows present before 013", len(before), 5)

        # The migration under test, against a populated database.
        err = apply_all(cluster, "edu_013_upgrade", NEW_MIGRATIONS)
        check("upgrade: 013-016 apply to a database holding history", err, "")

        after = cluster.query(SNAPSHOT_SQL, db="edu_013_upgrade")
        check("upgrade: no historical row was added or removed", len(after), len(before))
        check("upgrade: no historical row was rewritten", after, before)
        if after != before:
            changed = [(b, a) for b, a in zip(before, after) if b != a]
            note("rows that changed", json.dumps(changed)[:400])

        constraint_checks(cluster, "edu_013_upgrade", "upgrade")

        # 013 must be idempotent enough to survive a re-run, because a partially applied ledger is
        # the realistic failure mode -- and its own DO block raises if it finds nothing to replace.
        err = apply_all(cluster, "edu_013_upgrade", NEW_MIGRATIONS)
        check("upgrade: 013-016 can be applied twice without error", err, "")

        # 014 and 015 each assert their own effect in a DO block, so a clean re-apply above already
        # proves the policies and the guard are in place. Checked again here against the catalogue,
        # because a migration that verified itself and then had its work undone by a later one would
        # otherwise go unnoticed.
        _policy_and_guard_checks(cluster, "edu_013_upgrade", "upgrade")
        _policy_and_guard_checks(cluster, "edu_013_fresh", "fresh")

        # ------------------------------------------- item 2c: the new level actually works
        err = cluster.run_sql(
            "insert into education.edu_evidence "
            "(assignment_id, step_id, student_member_id, level, source, source_ref, metrics) "
            "values ('c0000000-0000-4000-8000-000000000001', "
            "'d0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000012', "
            "'confirmed_untimed', 'composition_saved', 'new-1', "
            "'{\"carries_duration\": false}'::jsonb)",
            db="edu_013_upgrade")
        check("upgrade: a confirmed_untimed row can be written after 013", err, "")

        err = cluster.run_sql(
            "insert into education.edu_evidence "
            "(assignment_id, student_member_id, level, source, source_ref) "
            "values ('c0000000-0000-4000-8000-000000000001', "
            "'b0000000-0000-4000-8000-000000000012', 'invented_level', 'x', 'y')",
            db="edu_013_upgrade")
        check("upgrade: an invented level is still refused", bool(err), True)

        # ---------------------------------- item 5: measured and confirmed stay distinguishable
        rows = [
            {"level": lvl, "source": src, "metrics": json.loads(met)}
            for _id, lvl, src, _ref, met in after
            if _id.startswith("e0000000-0000-4000-8000-00000000000")
        ]
        mine = [r for r in rows if r["source"] != "mission_started"]   # school one's student A
        measured = sum(edu_minutes.row_minutes(r) for r in mine
                       if not edu_minutes.is_engagement(r))
        confirmations = [r for r in mine if edu_minutes.is_engagement(r)]
        # 1200 s measured + 25 min self-reported; the two confirmations add nothing.
        check("item 5: historical confirmations contribute no minutes", len(confirmations), 2)
        check("item 5: measured + reported minutes are unchanged by them", round(measured), 45)
        check("item 5: confirmations are still counted as confirmations",
              sum(edu_minutes._confirmation_counts(mine).values()), 2)
        for level in ("auto_tracked", "confirmed_untimed", "self_reported"):
            check(f"item 5: {level} has distinct presentation wording",
                  _distinct_wording(level), True)

        # --------------------------------- item 6: read-only audit of historical classification
        audit = cluster.query(
            "select count(*) from education.edu_evidence "
            "where level = 'auto_tracked' "
            "and coalesce((metrics->>'carries_duration')::boolean, true) = false",
            db="edu_013_upgrade")
        legacy_count = audit[0][0] if audit else -1
        note("historical rows that would be confirmed_untimed if written today",
             f"{legacy_count} of {len(after)} -- NOT modified, by instruction")
        check("item 6: the audit query runs and finds the known legacy rows", legacy_count, 3)
        # Those rows must still read as confirmations, which is what makes leaving them alone safe.
        legacy_rows = [r for r in rows if r["metrics"].get("carries_duration") is False]
        check("item 6: every legacy row still classifies as engagement",
              all(edu_minutes.is_engagement(r) for r in legacy_rows), True)
        check("item 6: every legacy row still contributes zero minutes",
              sum(edu_minutes.row_minutes(r) for r in legacy_rows), 0.0)
        # Compared by HISTORICAL id, not by taking the first five rows. A confirmed_untimed
        # row was written earlier in this run to prove the new level works, and its generated
        # uuid sorts ahead of the seeded e0000000-... ids, so "the first five" quietly
        # included it and excluded hist-5.
        historical_ids = {row[0] for row in before}
        now_rows = [r for r in cluster.query(SNAPSHOT_SQL, db="edu_013_upgrade")
                    if r[0] in historical_ids]
        check("item 6: nothing was modified by this audit", now_rows, before)

        # ------------------------- item 7: cross-student and cross-school isolation, in-database
        _isolation_checks(cluster, "edu_013_upgrade")

    finally:
        try:
            cluster.stop()
        except Exception:                                      # noqa: BLE001
            pass
    return _report()


def _policy_and_guard_checks(cluster, db: str, prefix: str) -> None:
    """What 014 and 015 must leave behind, read from the catalogue rather than trusted."""
    ins = cluster.query(
        "select pg_get_expr(p.polwithcheck, p.polrelid) from pg_policy p "
        "join pg_class t on t.oid = p.polrelid join pg_namespace n on n.oid = t.relnamespace "
        "where n.nspname = 'education' and t.relname = 'edu_enrollment' "
        "and p.polname = 'edu_enrollment_insert_teacher'", db=db)
    ins_text = ins[0][0] if ins else ""
    check(f"{prefix} 014: a teacher may only insert an invitation",
          "invited" in ins_text and "accepted_at" in ins_text and "consent_id" in ins_text, True)

    upd = cluster.query(
        "select pg_get_expr(p.polwithcheck, p.polrelid) from pg_policy p "
        "join pg_class t on t.oid = p.polrelid join pg_namespace n on n.oid = t.relnamespace "
        "where n.nspname = 'education' and t.relname = 'edu_enrollment' "
        "and p.polname = 'edu_enrollment_update_party'", db=db)
    upd_text = upd[0][0] if upd else ""
    # 016 moved the scope rule OUT of this policy on purpose: as a WITH CHECK it blocked a teacher
    # from revoking a full-history enrollment, because WITH CHECK only ever sees the new row.
    check(f"{prefix} 014/016: only the student may activate", "active" in upd_text, True)
    check(f"{prefix} 016: the scope rule is no longer a value check in the policy",
          "full_practice_history" not in upd_text, True)

    scope_guard = cluster.query(
        "select count(*) from pg_trigger t join pg_class c on c.oid = t.tgrelid "
        "join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'education' and c.relname = 'edu_enrollment' "
        "and t.tgname = 'edu_enrollment_guard_scope_trg' and not t.tgisinternal", db=db)[0][0]
    check(f"{prefix} 016: the scope transition guard is attached", scope_guard, 1)

    body = cluster.query(
        "select pg_get_functiondef(p.oid) from pg_proc p "
        "join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname = 'education' "
        "and p.proname = 'edu_member_guard_privileged_columns'", db=db)
    guard = body[0][0] if body else ""
    for col in ("status", "role", "org_id", "verification_status"):
        check(f"{prefix} 015: the member guard covers {col}",
              f"new.{col} is distinct from old.{col}" in guard, True)

    attached = cluster.query(
        "select count(*) from pg_trigger t join pg_class c on c.oid = t.tgrelid "
        "join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'education' and c.relname = 'edu_member' "
        "and t.tgname = 'edu_member_guard_privileged_columns_trg' and not t.tgisinternal",
        db=db)[0][0]
    check(f"{prefix} 015: the member guard is attached", attached, 1)


def _distinct_wording(level: str) -> bool:
    """The three duration-relevant levels must not share a label anywhere a teacher reads one."""
    import edu_center_ui
    import edu_verification

    presentation = edu_center_ui.LEVEL_PRESENTATION
    if level not in presentation:
        return False
    labels = {k: v["label"] for k, v in presentation.items()}
    if len(set(labels.values())) != len(labels):
        return False
    return edu_verification.activity_label(level) != "No performance assessment"


def _isolation_checks(cluster, db: str) -> None:
    """Policies evaluated as each account, and the identity itself verified before any claim.

    Two traps here, both of which would make every check below pass while testing nothing:

    * The harness connection is **autocommit**, so ``SET LOCAL ROLE`` merely warns and does nothing.
      The queries would then run as ``postgres``, which holds BYPASSRLS, and "student A sees only
      their own evidence" would be answered by a superuser reading the whole table. The proven
      pattern from rls_matrix.sql is a plain ``set role`` with a session-scoped ``set_config``.
    * A JWT claim that failed to apply leaves ``edu_my_member_id()`` null, which makes most policies
      return zero rows -- so every isolation assertion would pass for the wrong reason.

    So the identity is asserted first, per account: current_user must really be ``authenticated``
    and the claim must really resolve to the expected member. Only then is a row count evidence of
    anything. Row counts, not error codes: a policy that filters to zero rows returns success.
    """
    cluster.run_sql("grant anon, authenticated, service_role to postgres", db=db)

    def _preamble(auth_uuid: str) -> str:
        return ("set role authenticated; "
                "select set_config('request.jwt.claims', "
                f"'{{\"sub\":\"{auth_uuid}\"}}', false); ")

    def as_user(auth_uuid: str, sql: str) -> list[tuple]:
        return cluster.query(_preamble(auth_uuid) + sql, db=db)

    def verify_identity(label: str, auth_uuid: str, expected_member: str) -> None:
        # edu_my_member_ids() returns SETOF uuid, so it is aggregated in a subquery rather than
        # cast in the select list, which would yield one row per member id (or fail outright).
        got = as_user(auth_uuid,
                      "select current_user::text, "
                      "coalesce((select string_agg(m::text, ',') "
                      "          from education.edu_my_member_ids() m), '')")
        current_user = got[-1][0] if got else ""
        member_ids = got[-1][1] if got else ""
        check(f"item 7 PRECONDITION: {label} really runs as authenticated, not the owner",
              current_user, "authenticated")
        check(f"item 7 PRECONDITION: {label}'s JWT claim resolves to their own member row",
              expected_member in str(member_ids), True)

    student_a = "22222222-2222-4222-8222-222222222222"
    student_c = "55555555-5555-4555-8555-555555555555"
    teacher_1 = "11111111-1111-4111-8111-111111111111"
    teacher_2 = "44444444-4444-4444-8444-444444444444"
    admin_1 = "66666666-6666-4666-8666-666666666666"

    verify_identity("student A", student_a, "b0000000-0000-4000-8000-000000000012")
    verify_identity("student C", student_c, "b0000000-0000-4000-8000-000000000022")
    verify_identity("teacher One", teacher_1, "b0000000-0000-4000-8000-000000000011")
    verify_identity("teacher Two", teacher_2, "b0000000-0000-4000-8000-000000000021")
    verify_identity("the school administrator", admin_1, "b0000000-0000-4000-8000-000000000031")

    count = "select count(*) from education.edu_evidence"
    own = "select count(*) from education.edu_evidence where student_member_id = "

    # Four seeded rows plus the one confirmed_untimed row written earlier to prove the new level.
    # The earlier expectation of six was written while the seed was broken and every count was zero,
    # so nothing contradicted it.
    a_sees = as_user(student_a, count)[-1][0]
    check("item 7: student A sees only their own evidence", a_sees, 5)
    a_sees_c = as_user(student_a, own + "'b0000000-0000-4000-8000-000000000022'")[-1][0]
    check("item 7: student A sees none of student C's evidence (cross-school)", a_sees_c, 0)
    a_sees_b = as_user(student_a, own + "'b0000000-0000-4000-8000-000000000013'")[-1][0]
    check("item 7: student A sees none of student B's evidence (same school)", a_sees_b, 0)

    c_sees_a = as_user(student_c, own + "'b0000000-0000-4000-8000-000000000012'")[-1][0]
    check("item 7: student C sees none of student A's evidence (cross-school)", c_sees_a, 0)

    t1_sees_a = as_user(teacher_1, own + "'b0000000-0000-4000-8000-000000000012'")[-1][0]
    check("item 7: teacher One sees their own student's evidence", t1_sees_a, 5)
    t2_sees_a = as_user(teacher_2, own + "'b0000000-0000-4000-8000-000000000012'")[-1][0]
    check("item 7: teacher Two sees nothing of another school's student", t2_sees_a, 0)
    t1_sees_c = as_user(teacher_1, own + "'b0000000-0000-4000-8000-000000000022'")[-1][0]
    check("item 7: teacher One sees nothing of the other school's student", t1_sees_c, 0)

    admin_sees = as_user(admin_1, count)[-1][0]
    check("item 7: the school administrator sees no evidence at all (D4)", admin_sees, 0)

    # The new level must not be a way around any of that.
    forged = cluster.run_sql(
        _preamble(student_a) +
        "insert into education.edu_evidence "
        "(assignment_id, student_member_id, level, source, source_ref) values "
        "('c0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000013', "
        "'confirmed_untimed', 'composition_saved', 'forge-1')",
        db=db)
    check("item 7: student A cannot write a confirmation against student B", bool(forged), True)

    forged = cluster.run_sql(
        _preamble(student_a) +
        "insert into education.edu_evidence "
        "(assignment_id, student_member_id, level, source, source_ref) values "
        "('c0000000-0000-4000-8000-000000000002', 'b0000000-0000-4000-8000-000000000012', "
        "'confirmed_untimed', 'composition_saved', 'forge-2')",
        db=db)
    check("item 7: student A cannot attach a confirmation to another school's assignment",
          bool(forged), True)

    # The refusals above are asserted on the error, so now assert on the STATE, per the standing
    # instruction not to rely on error messages or status codes alone. If any forge had landed
    # despite returning an error, these counts would have moved.
    owner_counts = cluster.query(
        "select "
        " (select count(*) from education.edu_evidence "
        "   where student_member_id = 'b0000000-0000-4000-8000-000000000013'), "
        " (select count(*) from education.edu_evidence "
        "   where assignment_id = 'c0000000-0000-4000-8000-000000000002'), "
        " (select count(*) from education.edu_evidence "
        "   where source_ref like 'forge-%')",
        db=db)[0]
    check("item 7 STATE: student B still has no evidence rows at all", owner_counts[0], 0)
    check("item 7 STATE: the other school's assignment still has exactly its own row",
          owner_counts[1], 1)
    check("item 7 STATE: not one forged row exists anywhere", owner_counts[2], 0)

    for level in ("ai_analyzed", "teacher_reviewed"):
        forged = cluster.run_sql(
            _preamble(student_a) +
            "insert into education.edu_evidence "
            "(assignment_id, student_member_id, level, source, source_ref) values "
            "('c0000000-0000-4000-8000-000000000001', 'b0000000-0000-4000-8000-000000000012', "
            f"'{level}', 'x', 'forge-{level}')",
            db=db)
        check(f"item 7: student A still cannot forge {level}", bool(forged), True)

    after_forges = cluster.query(
        "select count(*) from education.edu_evidence "
        "where level in ('ai_analyzed', 'teacher_reviewed')", db=db)[0][0]
    check("item 7 STATE: no teacher-only or analysis-only row exists after the attempts",
          after_forges, 0)


def _report() -> int:
    failed = [(label, detail) for label, ok, detail in RESULTS if not ok]
    notes = [label for label, ok, _ in RESULTS if ok and label.startswith("[note]")]
    print()
    for label in notes:
        print(f"  {label}")
    for label, detail in failed:
        print(f"  FAIL  {label}  {detail}")
    total = len([r for r in RESULTS if not r[0].startswith("[note]")])
    passed = total - len(failed)
    print(f"\nEDU 013 UPGRADE: {passed} of {total} expectations passed")
    print("VERDICT: " + ("PASS" if not failed and total else f"FAIL ({len(failed)} failed)"))
    return 0 if (not failed and total) else 1


if __name__ == "__main__":
    sys.exit(main())
