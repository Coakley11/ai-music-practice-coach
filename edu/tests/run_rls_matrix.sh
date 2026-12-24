#!/usr/bin/env bash
# Prove the education row-level security policies against a real PostgreSQL instance.
#
# Unattended: prints a single-line verdict at the end and exits non-zero on any failure.
#
# It uses a cluster it creates in its OWN temporary directory, on a non-default port, and stops and
# removes it at the end. It touches no existing cluster, no existing database and no Supabase
# project. Nothing persists except the apt package, if one had to be installed.
#
#   bash edu/tests/run_rls_matrix.sh            # use an existing postgres if present
#   EDU_PG_ALLOW_INSTALL=1 bash .../run_rls_matrix.sh   # permit apt-get install when absent
#
# Why plain PostgreSQL and not Supabase: row-level security, SECURITY DEFINER, GRANT/REVOKE and the
# TRUNCATE/TRIGGER privileges are PostgreSQL features. 000_supabase_compat.sql recreates the three
# API roles and auth.uid() exactly as Supabase defines them, so the policies can be proved here at no
# cost. This does NOT prove Supabase's PostgREST layer behaves identically; that still needs a real
# project (see docs/EDU_P0_SETUP_CHECKLIST.md section 7).

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
PORT="${EDU_PG_PORT:-54329}"
WORK="$(mktemp -d -t edu-rls-XXXXXX)"
PGDATA="$WORK/pgdata"
LOG="$WORK/postgres.log"
VERDICT="UNKNOWN"
RC=1

cleanup() {
    if [ -d "$PGDATA" ]; then
        "$PGBIN/pg_ctl" -D "$PGDATA" -m immediate stop >/dev/null 2>&1 || true
    fi
    rm -rf "$WORK" 2>/dev/null || true
    echo "RLS MATRIX VERDICT: $VERDICT"
    exit "$RC"
}
trap cleanup EXIT

# --- locate or install PostgreSQL --------------------------------------------------

PGBIN=""
for candidate in "$(command -v initdb 2>/dev/null)" /usr/lib/postgresql/*/bin/initdb; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
        PGBIN="$(dirname "$candidate")"
        break
    fi
done

if [ -z "$PGBIN" ]; then
    if [ "${EDU_PG_ALLOW_INSTALL:-0}" = "1" ]; then
        echo "postgres not found; installing (approved via EDU_PG_ALLOW_INSTALL=1)"
        sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq >/dev/null 2>&1
        sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq postgresql >/dev/null 2>&1
        # The packaged cluster starts on 5432; stop it so nothing of ours shares a port with others.
        sudo systemctl stop postgresql >/dev/null 2>&1 || true
        sudo systemctl disable postgresql >/dev/null 2>&1 || true
        for candidate in /usr/lib/postgresql/*/bin/initdb; do
            [ -x "$candidate" ] && PGBIN="$(dirname "$candidate")" && break
        done
    fi
fi

if [ -z "$PGBIN" ]; then
    VERDICT="SKIPPED - no PostgreSQL available (set EDU_PG_ALLOW_INSTALL=1 to install)"
    RC=2
    exit 0
fi

echo "using postgres at $PGBIN"

# --- private cluster, our own port, trust auth on loopback only ----------------------

mkdir -p "$PGDATA"
chmod 700 "$PGDATA"
"$PGBIN/initdb" -D "$PGDATA" -U postgres --auth-local=trust --auth-host=trust -E UTF8 >/dev/null 2>&1 || {
    VERDICT="FAILED - initdb error"; RC=1; exit 0; }

"$PGBIN/pg_ctl" -D "$PGDATA" -o "-p $PORT -c listen_addresses=localhost -k $WORK" -l "$LOG" -w start >/dev/null 2>&1 || {
    echo "--- postgres log ---"; tail -20 "$LOG" 2>/dev/null
    VERDICT="FAILED - cluster would not start"; RC=1; exit 0; }

export PGHOST="$WORK" PGPORT="$PORT" PGUSER=postgres PGDATABASE=postgres
PSQL="$PGBIN/psql -v ON_ERROR_STOP=1 -q"

run_sql() {
    local label="$1" file="$2"
    if ! $PSQL -f "$file" > "$WORK/$label.out" 2> "$WORK/$label.err"; then
        echo "--- $label failed ---"
        tail -25 "$WORK/$label.err"
        return 1
    fi
    return 0
}

$PSQL -c "create database edu_rls_test" >/dev/null 2>&1
export PGDATABASE=edu_rls_test

run_sql compat "$REPO/edu/migrations/000_supabase_compat.sql" || { VERDICT="FAILED - compat shim"; RC=1; exit 0; }
run_sql core   "$REPO/edu/migrations/001_edu_core.sql"        || { VERDICT="FAILED - 001_edu_core"; RC=1; exit 0; }
run_sql rls    "$REPO/edu/migrations/002_edu_rls.sql"         || { VERDICT="FAILED - 002_edu_rls"; RC=1; exit 0; }

echo "migrations applied; running the policy matrix"

if $PSQL -f "$REPO/edu/tests/rls_matrix.sql" > "$WORK/matrix.out" 2> "$WORK/matrix.err"; then
    SUMMARY="$(grep -o 'RLS MATRIX: .*' "$WORK/matrix.err" | tail -1)"
    VERDICT="PASS - ${SUMMARY:-all expectations passed}"
    RC=0
else
    echo "--- failing expectations ---"
    cat "$WORK/matrix.out" 2>/dev/null | head -40
    tail -15 "$WORK/matrix.err" 2>/dev/null
    SUMMARY="$(grep -o 'RLS MATRIX FAILED: .*' "$WORK/matrix.err" | tail -1)"
    VERDICT="FAIL - ${SUMMARY:-see output above}"
    RC=1
fi

exit 0
