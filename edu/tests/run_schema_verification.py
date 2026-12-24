"""Prove the bootstrap's schema check refuses a partially initialized database.

Needs the local cluster from ``edu/demo/bootstrap_local_db.py`` to be running. It builds its own
throwaway database (``edu_verify_probe``), damages it seven different ways, and asserts the check
reports each one — then drops it. It never touches ``edu_local``.

    python edu/tests/run_schema_verification.py

Why this exists: the first version of the skip logic accepted any database where the education
schema existed, which would have treated an interrupted build as ready. Detecting the schema is not
evidence that the policies inside it are there.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "demo"))
sys.argv = ["x"]
import bootstrap_local_db as b
import psycopg2

PROBE = "edu_verify_probe"

def admin(db="postgres"):
    c = psycopg2.connect(host="127.0.0.1", port=54333, user="postgres", password="postgres", dbname=db)
    c.autocommit = True
    return c

def fresh():
    c = admin()
    cur = c.cursor()
    cur.execute(f"drop database if exists {PROBE} with (force)")
    cur.execute(f"create database {PROBE}")
    c.close()

def apply(names):
    c = admin(PROBE)
    cur = c.cursor()
    for n in names:
        cur.execute(b._migration_path(n).read_text(encoding="utf-8"))
    c.close()

def check(label, expect_pass):
    c = admin(PROBE)
    problems = b.verify_schema(c)
    c.close()
    ok = (not problems) if expect_pass else bool(problems)
    print(f"[{'PASS' if ok else 'FAIL'}] {label}")
    print(f"       verdict: {'complete' if not problems else str(len(problems)) + ' problem(s)'}")
    for p in problems[:4]:
        print(f"         - {p}")
    if len(problems) > 4:
        print(f"         ... and {len(problems) - 4} more")
    return ok

results = []

# 1. Tables but no policies — the exact "partially initialized" case.
fresh(); apply(["000_supabase_compat.sql", "001_edu_core.sql"])
results.append(check("tables created, 002 never ran -> must REFUSE", expect_pass=False))

# 2. Fully built -> must accept.
fresh(); apply(b.MIGRATIONS)
results.append(check("all three migrations applied -> must ACCEPT", expect_pass=True))

# 3. One policy dropped.
c = admin(PROBE); c.cursor().execute("drop policy edu_member_select_self on education.edu_member"); c.close()
results.append(check("one policy dropped -> must REFUSE", expect_pass=False))

# 4. RLS turned off on one table.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); c.cursor().execute("alter table education.edu_evidence no force row level security"); c.close()
results.append(check("FORCE RLS removed from one table -> must REFUSE", expect_pass=False))

# 5. A dangerous extra grant.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); c.cursor().execute("grant truncate on education.edu_evidence to authenticated"); c.close()
results.append(check("TRUNCATE granted to authenticated -> must REFUSE", expect_pass=False))

# 6. search_path pin removed from a SECURITY DEFINER helper.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); c.cursor().execute("alter function education.edu_my_member_ids() reset search_path"); c.close()
results.append(check("search_path pin removed -> must REFUSE", expect_pass=False))

# 7. Migration file changed after the ledger was recorded.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); b.record_migration_ledger(c); c.close()
c = admin(PROBE)
c.cursor().execute("update edu_bootstrap.migration_ledger set sha256 = repeat('0', 64) where migration = '002_edu_rls.sql'")
c.close()
results.append(check("migration file changed since build -> must REFUSE", expect_pass=False))

# 8. A policy keeps its name but its USING clause is rewritten. Every name check passes.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); b.record_migration_ledger(c); c.close()
c = admin(PROBE)
c.cursor().execute("""
    alter policy edu_member_select_self on education.edu_member using (true)
""")
c.close()
results.append(check("policy rewritten, name unchanged -> must REFUSE", expect_pass=False))

# 9. A SECURITY DEFINER function body is replaced, name and signature unchanged.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); b.record_migration_ledger(c); c.close()
c = admin(PROBE)
c.cursor().execute("""
    create or replace function education.edu_is_active_teacher_of(p_student uuid)
    returns boolean language sql stable security definer
    set search_path = education, pg_temp
    as $$ select true $$
""")
c.close()
results.append(check("function body replaced -> must REFUSE", expect_pass=False))

# 10. A table handed to an API role. FORCE RLS exists because owners are otherwise exempt.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); b.record_migration_ledger(c); c.close()
c = admin(PROBE); c.cursor().execute("alter table education.edu_evidence owner to authenticated"); c.close()
results.append(check("table owned by an API role -> must REFUSE", expect_pass=False))

# 11. An effective privilege granted through role membership rather than directly, which
#     information_schema's grantee column would not attribute to anon.
fresh(); apply(b.MIGRATIONS)
c = admin(PROBE); b.record_migration_ledger(c); c.close()
c = admin(PROBE); c.cursor().execute("grant authenticated to anon"); c.close()
results.append(check("anon made a member of authenticated -> must REFUSE", expect_pass=False))
c = admin(PROBE); c.cursor().execute("revoke authenticated from anon"); c.close()

c = admin(); c.cursor().execute(f"drop database if exists {PROBE} with (force)"); c.close()
print(f"\n{sum(results)}/{len(results)} checks behaved correctly")
sys.exit(0 if all(results) else 1)
