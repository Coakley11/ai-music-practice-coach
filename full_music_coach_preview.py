"""Isolation bootstrap for the REAL Music Practice Coach entrypoint.

No coaching UI, song context or persistence adapters are replaced here.
Launch through start_full_music_coach_preview.py, never against production data.
"""
import os
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
DATA = ROOT / ".preview_data" / "song_coach_full"
if Path(os.environ.get("MUSIC_APP_DATA_DIR", "")).resolve() != DATA.resolve():
    raise RuntimeError("Full-app preview requires its isolated local data directory.")
if subprocess.check_output(["git", "-C", str(ROOT), "branch", "--show-current"], text=True).strip() != "feature/song-aware-idea-development-20261215":
    raise RuntimeError("Full-app preview requires the existing isolated branch.")
from suite_storage_config import get_cloud_config
if get_cloud_config() is not None:
    raise RuntimeError("Full-app preview refused: cloud storage is configured.")
from suite_workspace import DATA_DIR
if DATA_DIR.resolve() != DATA.resolve():
    raise RuntimeError("Full-app preview refused: local storage is not isolated.")

# Execute the actual application, including normal navigation and Creative.
# Its page branches may call st.stop(); finally still renders the isolation badge.
import streamlit as st
try:
    runpy.run_path(str(ROOT / "streamlit_music_practice_app.py"), run_name="__main__")
finally:
    with st.sidebar:
        st.success("FULL APP LOCAL REVIEW - isolated worktree")
        st.caption("feature/song-aware-idea-development-20261215 | Dev d43d672a9f82 | cloud disabled")
        st.caption("Use Songs to select a song, then Creative > Improvisation Intelligence > Song-Aware Coaching.")
        with st.expander("Full-app preview isolation"):
            st.json({"entrypoint": str(ROOT / "streamlit_music_practice_app.py"),
                     "data_directory": str(DATA_DIR), "cloud_configured": get_cloud_config() is not None,
                     "coaching_ui_replaced": False,
                     "coaching_groove": st.session_state.get("song_coach_shared_groove"),
                     "backing_groove": st.session_state.get("backing_groove_style"),
                     "canonical_backing": st.session_state.get("backing_track_state", {})})
