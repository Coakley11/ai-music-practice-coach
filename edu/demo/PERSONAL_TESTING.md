# Personal testing — Teacher & Student Center (P1)

Written for Daniel. About 10 minutes to set up, then you can run the whole teacher-to-student loop
yourself with fictional accounts.

**What this is:** the real education schema, the real row-level-security policies (the ones verified
at 113/113) and the real interface, against a private PostgreSQL on your own machine.
**What this is not:** it touches no Supabase project, creates no live data, costs nothing, and
contains no real student. The practice activity is simulated and labelled as such everywhere it
appears.

---

## 1. Set up (once)

Open PowerShell in the worktree:

```powershell
cd C:\tmp\edu-p0-20261221
python edu\demo\bootstrap_local_db.py C:\tmp\edu-local
```

It downloads a private PostgreSQL 16 (no installer, no admin rights), creates the database, applies
the three migrations, makes a **least-privilege** login role, and seeds six fictional adult accounts.
It finishes by printing the environment variables to set.

**Memory note:** PostgreSQL idle is about 40 MB and Streamlit about 200 MB, so this is well inside
the laptop's floor. You do not need the music app running.

## 2. Launch

**No workarounds are needed any more.** This whole block is one paste, verified end to end on
2026-12-22: Streamlit answered its health check and served the page with no errors in the log.

```powershell
cd C:\tmp\edu-p0-20261221
python edu\demo\bootstrap_local_db.py C:\tmp\edu-local

$env:EDU_DB_URL = "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"
$env:EDU_DB_SCHEMA = "education"
$env:EDU_FEATURE_ENABLED = "1"
$env:EDU_DEV_IDENTITY = "1"
$env:EDU_INVITE_PEPPER = "local-testing-pepper"

& "C:\Users\danie\AppData\Local\Programs\Python\Python313\python.exe" -m streamlit run edu\demo\edu_center_app.py --server.address 127.0.0.1
```

Then open <http://localhost:8501>.

Three things about that block:

- **Running the bootstrap again is safe and quick.** If the cluster is already up it leaves it
  alone; if the schema is already there it verifies it rather than re-applying the migrations. It
  should print `schema verified: 17 tables, RLS enabled and forced on all 17, 40 policies, ...`.
  If it refuses and lists problems, the database is **not** sound — and it will **not** touch
  anything. Nothing is reset or deleted automatically; look with `python edu\demo\demo_db.py status`
  and decide, because rebuilding destroys whatever is in there.
- **Ctrl+C in that window is now safe.** The server runs in its own process group and no longer
  receives it.
- **Launch as `<interpreter> -m streamlit`, never a bare `streamlit`.** A bare `streamlit` is
  whichever one PATH finds first, which need not be the interpreter holding the database driver.
  The bootstrap prints the exact line for your machine; paste that one if it ever differs from the
  path above.
- **`--server.address 127.0.0.1` is not optional.** Streamlit's default is every interface —
  measured: without it the demo listened on `0.0.0.0` *and* `[::]`. The database was always
  loopback-only, but the app was not, and this app's account switcher lets whoever opens it become
  any fictional teacher or student. The app now refuses to render without a loopback address, but
  the flag is what stops it listening in the first place.

The four flags matter:

| | |
|---|---|
| `EDU_FEATURE_ENABLED` | off by default; the Center does not exist without it |
| `EDU_DEV_IDENTITY` | lets the sidebar switch fictional accounts. **Ignored when real sign-in is on** — on a real deployment the store refuses a page-supplied account outright |
| `EDU_DB_URL` | points at `edu_app`, which is **not** superuser and **not** BYPASSRLS. The store refuses to start as anything stronger, because a stronger role would read through the policies it is supposed to obey |
| `EDU_INVITE_PEPPER` | without it, an email hash is a convenience key rather than a protection |

## 3. The walkthrough

### a. Invite a student — as **Ms. Harper (Teacher A)**

Teacher Center → **Students** → "Invite a student". Any address, e.g. `alex@example.invalid`.

A link appears **once**. Copy the token out of it.

*Worth checking:* switch to **Mr. Oyelaran (Teacher B)** and look at Students. He cannot see Harper's
invitation or her students — not because the page hides them, but because the database returns
nothing.

### b. Accept — as **Alex Rivera (Student A)**

Alex already has a member row in the seed, so for the demo the acceptance appears as a **consent
panel** at the top of the Student Center rather than a link redemption. (The token path itself is
exercised end to end by `edu/tests/run_p1_workflow.py`; the UI shortcut keeps the walkthrough short.)

Read the panel before clicking. It states exactly what the teacher will and will not be able to see.
Click **"I agree — accept this teacher"**.

*Worth checking:* before you accept, switch to Teacher A — Alex is not in her Students list. After you
accept, he is. **Consent is what grants the access, not the invitation.**

### c. Create an assignment — as **Teacher A**

Assignments → "Create an assignment". The defaults build the two-step example:

1. Song-Aware Coaching — Blue Bossa, Cm, 120 bpm, verse, 15 min
2. Key Cycling — C, F, B♭, E♭, A♭, D♭ at 110 bpm, 20 min

Leave **"My review is required"** ticked. Create and assign.

### d. Do the work — as **Alex Rivera**

Each step shows a **▶ Start practising** button. Hover it: the URL carries the song, key, tempo and
section the teacher set, and **no workspace parameter** — it opens in Alex's own workspace, never the
teacher's. (It points at a placeholder host; wiring it to the live app is Phase 2.)

Open **"Simulate a practice run"** on the Key Cycling step. This stands in for the app's own event
hooks and is labelled that way. Press it repeatedly: each press records one completed pass in the
next required key.

*Worth checking:* press it enough times to cover all six keys, then press once more for a key already
done — it says the pass was already recorded and **does not count it twice**. That is the database's
unique index refusing a replay, not the UI being polite.

Note the credited time: **69 seconds per pass**, computed from 32 bars × 4 beats at 110 bpm, not
guessed. Six passes is about 7 minutes — which is *why* the 20-minute requirement is not yet met.

Then **"Log my practice"** with some minutes, and **"Submit for review"**.

### e. See the progress — as **Teacher A**

**Progress** tab → pick the assignment. You should see:

- **App-measured active time** and **Student reported** as two separate figures, captioned that they
  are not added together because they do not measure the same thing
- which keys have a completed pass
- the five-level ladder with the levels you have *not* reached shown greyed out, so an absence is
  visible rather than implied
- **"🎙️ No performance assessment — no recording was submitted"**, stated outright
- **"Not complete: your review is required before this counts"**

That last line is the behaviour to confirm: the student did the work, the app recorded it, and it is
still **not complete**, because you asked to review it. Automatic activity never approves anything.

### f. Give feedback — as **Teacher A**

**Review queue** → choose a disposition and write feedback → "Record review". Switch back to Alex: the
feedback is there, and the assignment now reads as complete at the **Teacher reviewed** level.

### g. Two more things worth trying

**Revocation.** In PowerShell, with the app still open:

```powershell
python edu\demo\demo_db.py revoke
```

Reload the Teacher Center: Alex's progress is gone immediately. Reload the Student Center: Alex still
has all his own records. Revocation ends the teacher's view, not the student's history.

**The administrator.** Switch to **Dana Reed**. The page reports how many evidence rows are visible to
an administrator: **0**. Administrators get participation, never practice detail.

## 4. Resetting and stopping

```powershell
python edu\demo\bootstrap_local_db.py C:\tmp\edu-local stop     # stop
python edu\demo\bootstrap_local_db.py C:\tmp\edu-local reset    # wipe and start fresh
```

---

## 5. What is deliberately not real yet

Worth knowing before you judge it:

| | |
|---|---|
| **Practice activity is simulated** | The button stands in for the app's event hooks. The real Key Cycling already counts audio-verified passes; connecting that to assignments is Phase 2, priority 1. Pressing a button is not playing an instrument and the panel says so |
| **Launch links point at a placeholder host** | They carry the correct, complete settings. Pointing them at the live app is Phase 2 |
| **Sign-in is the demo switcher** | Real deployments use the existing Suite Supabase Auth, and then the switcher cannot exist — the store refuses a page-supplied account |
| **Invitation redemption is shortened in the UI** | The full token path (hashing, expiry, single use, replay refusal) is exercised by `edu/tests/run_p1_workflow.py`, which passes 70 of 70 |
| **No recordings, no AI analysis** | Those two levels show as absent, which is accurate |
| **No classes, plans, or reporting rollups** | Phase 2 and later |

## 6. Two Windows problems, found and fixed

Both of these bit you on 2026-12-22 and both are now corrected in
`edu/demo/bootstrap_local_db.py`. Recorded here because the evidence is worth keeping.

### The bootstrap appeared to hang

**What you saw:** the script printed its progress and then stopped, apparently forever, with no
error.

**What was actually happening:** the database had already started and was serving. The script was
stuck. `pg_ctl start` was run with `capture_output=True`, which hands the child a *pipe*. The
PostgreSQL postmaster inherits the write end of that pipe and holds it open for its entire
lifetime, so the parent's read never reaches end-of-file. The bootstrap would have waited exactly
as long as the database ran.

A `timeout=` does not rescue it. Python kills `pg_ctl`, then goes straight back to waiting on the
pipe the *server* still holds. Measured directly: with a 45-second timeout set, the call had still
not returned after two minutes, while a separate connection confirmed the server was accepting
queries.

**The fix:** collect output through a temporary file instead of a pipe. A file has no reader to
wait for EOF.

### Ctrl+C silently damaged the database

**What you saw, probably without noticing:** nothing at the time.

**What the log recorded** — twice:

```
background worker "logical replication launcher" (PID 25968) was terminated by exception 0xC000013A
LOG:  terminating any other active server processes
LOG:  all server processes terminated; reinitializing
```

`0xC000013A` is `STATUS_CONTROL_C_EXIT`. The server was started as a child of the bootstrap inside
your console's process group, so pressing Ctrl+C to escape the apparent hang sent `CTRL_C_EVENT` to
the database as well. A background worker died, the postmaster treated that as a crash, shut every
other process down and went into recovery. Each cycle left a `postmaster.pid` claiming the server
was "ready" when nothing was listening, which makes the next start look like a corrupted data
directory.

So the two faults compounded: the first made you press Ctrl+C, and the second punished you for it.

**The fix:** start the server with `CREATE_NEW_PROCESS_GROUP`, which disables Ctrl+C delivery for
it and its children, and clear a `postmaster.pid` whose process is demonstrably gone.

**Verified, not assumed.** In an isolated console: stop the cluster, start it with the fixed script,
send a real `CTRL_C_EVENT` to every process sharing that console, then re-check. The server was
still accepting connections, with **no new `0xC000013A` and no new crash-recovery cycle**.

Your data came through all of this intact: 17 tables, RLS enabled and forced on all 17, all 40
policies present, 6 seeded accounts.

### Two smaller faults found while fixing those

**psycopg2 was installed where the app could not see it.** The bootstrap used to create a private
venv, install the driver there, and patch `sys.path` for *itself*. The bootstrap then succeeded and
the app failed, because Streamlit runs under your own interpreter, which still had no driver. It
now installs into the interpreter that will serve the pages, and the demo app checks for the driver
up front and names the exact command instead of failing later inside `edu_store`. The
`C:\tmp\edu-local\venv` folder is no longer used and can be deleted.

**Re-running the bootstrap crashed.** `002_edu_rls.sql` creates policies with plain
`CREATE POLICY`, so a second run died on `policy "edu_member_select_self" already exists` — and
re-running is the obvious thing to do after an interrupted first attempt. The bootstrap now skips
the migrations when the schema is already there. The migration files were deliberately *not*
rewritten to be re-runnable: they are the exact artefact the 113/113 security verification ran
against, and making the file that grants the access more convenient is not worth the risk.

---

## 7. Looking at the database directly

The embedded PostgreSQL build is **server-only** — it has no `psql`. Use the small stand-in instead:

```powershell
python edu\demo\demo_db.py status                # tables, policies, RLS, row counts
python edu\demo\demo_db.py revoke                # revoke every active enrolment
python edu\demo\demo_db.py restore               # put them back
python edu\demo\demo_db.py sql "select ..."      # anything else
```

`status` is the quickest way to confirm the schema is sound: it should report 17 tables, 40
policies, and RLS enabled **and** forced on all 17.

---

## 8. Checking it yourself

Three runners, each printing a short verdict:

```powershell
python edu\demo\demo_db.py status            # tables, policies, RLS, row counts
python edu\tests\run_schema_verification.py  # damages a throwaway DB 11 ways, expects 11/11 caught
python edu\tests\run_read_only_entry.py      # opening the module must create no records
```

The second builds and drops its own database (`edu_verify_probe`) and never touches `edu_local`.
The third reads with owner privileges, so a row written behind RLS would still show up.

---

## 9. If something goes wrong

| Symptom | Cause |
|---|---|
| "EDU_DB_URL is not set" | The environment variables are per-terminal; paste them again in the window running Streamlit |
| "is SUPERUSER or BYPASSRLS" | `EDU_DB_URL` points at `postgres` instead of `edu_app`. That refusal is deliberate |
| "EDU_DEV_IDENTITY is not set" | The switcher needs it, and it is ignored if real sign-in is on |
| Port 54333 in use | `set EDU_LOCAL_PGPORT` to something else and re-run the bootstrap |
| Download blocked | The bootstrap fetches from Maven Central; a proxy or offline machine will stop it |
| "no psycopg2" / "psycopg2 is required for the postgres backend" | Streamlit is running under a different interpreter from the one the bootstrap installed into. Launch with `<interpreter> -m streamlit run ...`, using the line the bootstrap prints |
| "could not open log file ... Permission denied" | A server is already running and holding the log. The bootstrap now detects this and leaves it alone; if you see it, the database is fine |
| Bootstrap seems to hang | Should no longer happen. If it does, check whether the port answers before killing anything — and **do not press Ctrl+C**; use the `stop` action from another window |

Anything that looks like the interface claiming a student played when it only knows the app was
running is worth telling me about — that is the one thing this design is most meant to get right.
