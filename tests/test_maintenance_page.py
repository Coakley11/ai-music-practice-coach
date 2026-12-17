"""The maintenance page shows only its notice and touches no app module or stored file."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CODE = """
import pathlib, sys
from streamlit.testing.v1 import AppTest
root = pathlib.Path(sys.argv[1])
def files(): return {str(p.relative_to(root)): p.stat().st_mtime_ns for p in (root / "data").rglob("*") if p.is_file()}
before = files()
for query in ({}, {"suite_workspace": "guest"}, {"dev": "1"}):
    at = AppTest.from_file(str(root / "streamlit_music_practice_app.py"), default_timeout=60)
    for k, v in query.items(): at.query_params[k] = v
    at.run(); at.run()
    assert not at.exception, at.exception
    assert [i.value for i in at.info] == ["The app is closed for maintenance. Please check back later."]
    assert not (at.button or at.selectbox or at.text_input or at.radio or at.checkbox)
loaded = [m for m in ("suite_workspace", "suite_user_persistence", "music_persistent_state", "suite_auth") if m in sys.modules]
assert not loaded, loaded
assert files() == before
print("OK")
"""


def test_only_the_notice_is_shown_and_nothing_is_read_or_written():
    out = subprocess.run([sys.executable, "-c", CODE, str(ROOT)], capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert out.returncode == 0 and "OK" in out.stdout, out.stderr[-1500:]
