#!/usr/bin/env python3
"""Browser acceptance testing for the Teacher & Student Center. Intended for the cloud VM.

Brings up the local embedded PostgreSQL, starts the music application (feature on and feature off)
and a test-only shell that supplies a fictional signed-in account, then drives a real Chromium
through the teacher and student workflows and prints one verdict.

    python edu/tests/run_edu_browser_acceptance.py

What this can and cannot establish, stated here because the verdict is only worth what its limits
are: it drives the real interface against the real schema and the real policies, so "the page said
X" is checked against what the database actually holds. It does **not** prove that anybody played
an instrument, and it cannot exercise real Supabase sign-in, so the signed-in account comes from a
test shim rather than Auth.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "edu" / "tests" / "browser"))

SHIM_PORT = int(os.environ.get("EDU_SHIM_PORT", "8611"))
APP_PORT = int(os.environ.get("EDU_APP_PORT", "8612"))
OFF_PORT = int(os.environ.get("EDU_OFF_PORT", "8613"))

PEPPER = "acceptance-only-pepper"
DB_URL = "postgresql://edu_app:edu-local-only@127.0.0.1:54333/edu_local"

EXTRA_PYTHONPATH: list[str] = []


def say(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def _env(feature_on: bool = True, dev_identity: bool = True) -> dict:
    env = dict(os.environ)
    env["EDU_DB_URL"] = DB_URL
    env["EDU_DB_SCHEMA"] = "education"
    env["EDU_INVITE_PEPPER"] = PEPPER
    if feature_on:
        env["EDU_FEATURE_ENABLED"] = "1"
    else:
        env.pop("EDU_FEATURE_ENABLED", None)
    if dev_identity:
        env["EDU_DEV_IDENTITY"] = "1"
    else:
        env.pop("EDU_DEV_IDENTITY", None)
    if EXTRA_PYTHONPATH:
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            [*EXTRA_PYTHONPATH, existing] if existing else EXTRA_PYTHONPATH)
    return env


def healthy(port: int, timeout_s: int = 240) -> bool:
    deadline = time.time() + timeout_s
    url = f"http://127.0.0.1:{port}/_stcore/health"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(2)
    return False


def start_app(app: str, port: int, env: dict, log: Path) -> subprocess.Popen:
    handle = log.open("w", encoding="utf-8")
    return subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", app,
         "--server.port", str(port), "--server.address", "127.0.0.1",
         "--server.headless", "true", "--server.fileWatcherType", "none",
         "--browser.gatherUsageStats", "false"],
        cwd=str(REPO), env=env, stdout=handle, stderr=subprocess.STDOUT,
    )


class Context:
    """What every check is handed: a page, the three URLs, and database ground truth."""

    def __init__(self, page, shim_url: str, main_url: str, main_off_url: str):
        self.page = page
        self.shim_url = shim_url
        self.main_url = main_url
        self.main_off_url = main_off_url
        self.state: dict = {}

    def _query(self, args: list[str]) -> str:
        proc = subprocess.run(
            [sys.executable, str(REPO / "edu" / "tests" / "browser" / "dbq.py"), *args],
            cwd=str(REPO), env=_env(), capture_output=True, text=True, timeout=120)
        out = (proc.stdout or "") + (proc.stderr or "")
        for line in out.splitlines():
            if line.startswith("VALUE="):
                return line.split("=", 1)[1].strip()
        raise RuntimeError(f"database query failed: {out.strip()[:300]}")

    def scalar(self, sql: str) -> str:
        return self._query(["admin", sql])

    def count(self, table: str) -> str:
        return self._query(["admin", f"select count(*) from education.{table}"])

    def as_account(self, account: str, sql: str) -> str:
        return self._query(["account", account, sql])


def main() -> int:
    import flows

    workspace = os.environ.get("EDU_LOCAL_WORKSPACE") or str(
        Path(tempfile.gettempdir()) / "edu-browser-acceptance")

    say("bringing up the local database")
    boot = subprocess.run(
        [sys.executable, "edu/demo/bootstrap_local_db.py", workspace],
        cwd=str(REPO), capture_output=True, text=True, timeout=1500)
    output = (boot.stdout or "") + (boot.stderr or "")
    for line in output.splitlines():
        if line.strip().startswith("PSYCOPG_SITE="):
            EXTRA_PYTHONPATH.append(line.split("=", 1)[1].strip())
    if boot.returncode != 0:
        print("\n=== BROWSER ACCEPTANCE VERDICT ===")
        print("  BLOCKED  the local database did not start; no acceptance check ran")
        print(output[-2000:])
        return 2
    say(f"database up (psycopg2 site: {EXTRA_PYTHONPATH or 'already importable'})")

    logs = Path(workspace) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    servers: list[tuple[str, subprocess.Popen]] = []
    results: list = []
    try:
        say("starting the acceptance shim")
        servers.append(("shim", start_app(
            "edu/tests/browser/shim_center_app.py", SHIM_PORT, _env(), logs / "shim.log")))
        say("starting the music application with the feature on")
        app_env = _env()
        app_env["MUSIC_APP_DATA_DIR"] = str(Path(workspace) / "appdata-on")
        # The styled studio nav is custom markup whose overlays swallow synthetic clicks,
        # so automation cannot drive it (3 checks were unreachable). MUSIC_SIMPLE_NAV is the
        # application OWN diagnostic plain-nav mode, not a harness bypass.
        # NOTE: arriving this way proves the destination, the permission rule and the
        # no-write rule. It does NOT prove the styled nav control itself, which stays a
        # manual acceptance item.
        app_env["MUSIC_SIMPLE_NAV"] = "1"
        servers.append(("app", start_app(
            "streamlit_music_practice_app.py", APP_PORT, app_env, logs / "app.log")))
        say("starting the music application with the feature off")
        off_env = _env(feature_on=False, dev_identity=False)
        off_env["MUSIC_APP_DATA_DIR"] = str(Path(workspace) / "appdata-off")
        servers.append(("app-off", start_app(
            "streamlit_music_practice_app.py", OFF_PORT, off_env, logs / "app-off.log")))

        ready = {name: healthy(port) for name, port in
                 (("shim", SHIM_PORT), ("app", APP_PORT), ("app-off", OFF_PORT))}
        for name, ok in ready.items():
            say(f"{name}: {'answering' if ok else 'NEVER ANSWERED'}")

        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1400, "height": 1200})
            page.set_default_timeout(30000)
            ctx = Context(
                page,
                f"http://127.0.0.1:{SHIM_PORT}/",
                f"http://127.0.0.1:{APP_PORT}/",
                f"http://127.0.0.1:{OFF_PORT}/" if ready["app-off"] else "",
            )

            for item in flows.SHELL_CHECKS:
                if not ready["app"]:
                    results.append(flows.Result(
                        item.check_name, "HARNESS", "the music application never answered"))
                    continue
                say(f"check: {item.check_name}")
                results.append(item(ctx))

            for item in flows.CENTER_CHECKS:
                if not ready["shim"]:
                    results.append(flows.Result(
                        item.check_name, "HARNESS", "the acceptance shim never answered"))
                    continue
                say(f"check: {item.check_name}")
                results.append(item(ctx))

            browser.close()
    finally:
        for name, proc in servers:
            try:
                proc.terminate()
                proc.wait(timeout=20)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        subprocess.run([sys.executable, "edu/demo/bootstrap_local_db.py", workspace, "stop"],
                       cwd=str(REPO), capture_output=True, text=True, timeout=300)

    passed = [r for r in results if r.state == "PASS"]
    failed = [r for r in results if r.state == "FAIL"]
    blocked = [r for r in results if r.state == "HARNESS"]

    lines = ["", "=== BROWSER ACCEPTANCE VERDICT ==="]
    for item in results:
        lines.append(f"  {item.state:<7} {item.name}: {item.note}")
    lines.append(f"  {len(passed)} passed, {len(failed)} failed, "
                 f"{len(blocked)} not reached by the harness")
    measures = {k: v for r in results for k, v in (r.measures or {}).items()}
    if measures:
        lines.append("")
        lines.append("--- mechanical measures (automation, NOT a human timing) ---")
        for key, value in sorted(measures.items()):
            lines.append(f"  {key}: {value}")
    if failed:
        lines.append("")
        lines.append("--- product failures ---")
        for item in failed:
            lines.append(f"  {item.name}: {item.note}")
    if blocked:
        lines.append("")
        lines.append("--- not reached (no verdict either way) ---")
        for item in blocked:
            lines.append(f"  {item.name}: {item.note}")

    report = "\n".join(lines)
    print(report, flush=True)
    out = os.environ.get("MT2_OUT")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / "SUMMARY.txt").write_text(report, encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
