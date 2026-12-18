"""Execute the whole production script, beyond HTTP health and isolated widgets."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
import pytest

ROOT=Path(__file__).resolve().parents[1]

@pytest.mark.parametrize("active",[False,True],ids=["fresh-workspace","select-autumn-leaves"])
def test_complete_app_sidebar_startup_in_isolated_process(active):
    data=ROOT/".preview_data"/"sidebar_runtime_smoke"/("pytest-"+uuid.uuid4().hex)
    data.mkdir(parents=True)
    secrets=data/"empty-secrets.toml"
    secrets.write_text("# Isolated full-source regression. No cloud credentials.\n")
    env=os.environ.copy()
    for name in list(env):
        if name.startswith(("SUITE_SUPABASE_","SUPABASE_","SUITE_USER_","SUITE_AUTH_")):
            env.pop(name)
    env.update(MUSIC_APP_DATA_DIR=str(data),SUITE_USER_ID="test_user",SUITE_AUTH_ENABLED="false",
        STREAMLIT_SECRETS_FILES=json.dumps([str(secrets)]),PYTHONPATH=str(ROOT),
        MUSIC_LATIN_GROOVES="1",SIDEBAR_SMOKE_ACTIVE="1" if active else "0")
    result=subprocess.run([sys.executable,"scripts/verify_sidebar_app_startup.py"],cwd=ROOT,
        env=env,capture_output=True,text=True,timeout=180)
    (data/"process.log").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    assert result.returncode==0,"Full application failed; see "+str(data/"process.log")+"\n"+result.stderr[-2000:]
    report=json.loads((data/"result.json").read_text(encoding="utf-8"))
    assert not report["exceptions"]
    assert report["data_isolated"]
    assert any("Song Original Key" in m for m in report["sidebar_markdown"])
    assert "+5" in report["buttons"] and "\u22125" in report["buttons"]
    if active:
        assert any("Autumn Leaves" in c for c in report["sidebar_captions"])
        assert any(s["value"]=="Bm" for s in report["selectboxes"] if "Concert Key" in s["label"])
