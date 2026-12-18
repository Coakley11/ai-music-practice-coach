"""Start the complete app on an exclusive port with isolated data and no cloud."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import psutil

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8771)
    parser.add_argument("--background", action="store_true", help="Keep the isolated preview running after the terminal or agent turn ends.")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Choose a port between 1024 and 65535.")
    if any(c.status == "LISTEN" and c.laddr.port == args.port for c in psutil.net_connections(kind="tcp")):
        parser.error("Port already occupied; no process was changed.")
    root = Path(__file__).resolve().parents[1]
    data = root / ".preview_data" / "song_coach_full"
    data.mkdir(parents=True, exist_ok=True)
    (data / ".gitignore").write_text("*\n", encoding="utf-8")
    if args.background:
        options = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB} if os.name == "nt" else {"start_new_session": True}
        with (data / "background-preview.out.log").open("ab", buffering=0) as out, (data / "background-preview.err.log").open("ab", buffering=0) as err:
            child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--port", str(args.port)],
                cwd=root, stdin=subprocess.DEVNULL, stdout=out, stderr=err, **options)
        print(f"Detached preview launcher PID {child.pid}; http://127.0.0.1:{args.port}")
        raise SystemExit(0)
    secrets = data / "empty-secrets.toml"
    secrets.write_text("# Full-app local review: deliberately no cloud or auth credentials.\n", encoding="utf-8")
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("SUITE_SUPABASE_", "SUPABASE_", "SUITE_USER_", "SUITE_AUTH_")):
            env.pop(name)
    env.update(MUSIC_APP_DATA_DIR=str(data), SUITE_USER_ID="test_user",
               SUITE_AUTH_ENABLED="false", STREAMLIT_SECRETS_FILES=json.dumps([str(secrets)]),
               PYTHONPATH=str(root), MUSIC_LATIN_GROOVES="1")
    raise SystemExit(subprocess.call([sys.executable, "-m", "streamlit", "run",
        str(root / "full_music_coach_preview.py"),
        "--server.address", "127.0.0.1", "--server.port", str(args.port),
        "--server.headless", "true", "--browser.gatherUsageStats", "false",
        "--server.enableStaticServing", "true"], cwd=root, env=env))
