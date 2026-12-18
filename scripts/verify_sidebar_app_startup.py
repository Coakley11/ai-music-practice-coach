"""Full-source AppTest startup in a new process and fresh isolated storage.

Run with explicit MUSIC_APP_DATA_DIR under .preview_data. Never uses the
review workspace, production credentials, or a browser automation channel.
"""
import os,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.environ["MUSIC_APP_DATA_DIR"]).resolve()
assert DATA.is_relative_to(ROOT/".preview_data"/"sidebar_runtime_smoke")
from suite_storage_config import get_cloud_config
from suite_workspace import DATA_DIR
assert get_cloud_config() is None
assert DATA_DIR.resolve()==DATA
from streamlit.testing.v1 import AppTest
at=AppTest.from_file(str(ROOT/"streamlit_music_practice_app.py"),default_timeout=120)
at.run(timeout=120)
if os.environ.get("SIDEBAR_SMOKE_ACTIVE")=="1":
    next(b for b in at.sidebar.button if b.label.endswith("Songs")).click().run(timeout=120)
    picker=next((s for s in at.selectbox if s.key=="matching_song_dropdown"),None)
    if picker is not None:
        picker.set_value("Jazz\x1fAutumn Leaves \u2014 Jazz Standard").run(timeout=120)
    else:
        raise AssertionError("Locate the actual catalog selection widget before claiming active-song startup")
result={"requested_active":os.environ.get("SIDEBAR_SMOKE_ACTIVE"),"data_isolated":True,
        "exceptions":[e.value for e in at.exception],"sidebar_markdown":[m.value for m in at.sidebar.markdown],
        "buttons":[b.label for b in at.sidebar.button],"selectboxes":[{"label":s.label,"value":s.value} for s in at.sidebar.selectbox],
        "warnings":[w.value for w in at.warning],"sidebar_captions":[c.value for c in at.sidebar.caption]}
(DATA/"result.json").write_text(json.dumps(result,indent=2,default=str),encoding="utf-8")
assert not at.exception,result["exceptions"]
assert any("Song Original Key" in m for m in result["sidebar_markdown"]),"App did not reach the real sidebar"
assert any(b in ("+5","\u22125") for b in result["buttons"]),"App did not render canonical tempo controls"
if os.environ.get("SIDEBAR_SMOKE_ACTIVE")=="1":
    assert any("Autumn Leaves" in c for c in result["sidebar_captions"]),"Requested song did not reach the actual sidebar"
print(json.dumps({k:result[k] for k in ("requested_active","data_isolated","exceptions","selectboxes")},default=str))
