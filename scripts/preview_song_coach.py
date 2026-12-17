"""Developer-only focused renderer harness. NOT the complete application preview.

For musical review use scripts/start_full_music_coach_preview.py, which runs the
real app and its normal Creative page. This harness remains for focused tests.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from song_catalog.catalog import curated_song_records
from song_coach_context import build_song_coach_context
from song_coach_idea import capture_idea
from song_coach_state import SONG_COACH_STATE_KEY, reconcile
import song_coach_development_ui as ui
import song_coach_development as engine


def preview_identity():
    import hashlib
    import os
    import subprocess
    root = Path(__file__).resolve().parents[1]
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()
    modules = {"coaching_ui": Path(ui.__file__).resolve(), "development_engine": Path(engine.__file__).resolve()}
    if any(path.parent != root for path in modules.values()):
        raise RuntimeError("Preview refused: coaching imports did not come from this isolated worktree.")
    files = sorted(root.glob("song_coach*.py")) + [Path(__file__).resolve()]
    digest = hashlib.sha256()
    for file in files:
        digest.update(file.name.encode())
        digest.update(file.read_bytes())
    return {"branch": git("branch", "--show-current"), "baseline_commit": git("rev-parse", "HEAD"),
            "generation_version": engine.VERSION, "source_fingerprint": digest.hexdigest()[:16],
            "worktree": str(root), "entrypoint": str(Path(__file__).resolve()), "process_id": os.getpid(),
            "module_paths": {name: str(path) for name, path in modules.items()},
            "persistence": "Preview session only; production commit/cloud save adapter disabled",
            "dev_verification": "GitHub dev verified at d43d672a9f82f956b502de78d87ca7c5cb204a6c on 2026-12-15"}

st.set_page_config(page_title="Song-Aware musical review", layout="wide")
st.title("Song-Aware Coaching - isolated musical review")
identity = preview_identity()
if identity["branch"] != "feature/song-aware-idea-development-20261215":
    st.error("Preview refused: this is not the isolated Song-Aware development branch.")
    st.stop()
st.success(f"Live isolated worktree | {identity['generation_version']} | source {identity['source_fingerprint']}")
st.caption(f"Branch: {identity['branch']} | Dev baseline: {identity['baseline_commit'][:12]}")
with st.expander("Verify this preview's application version"):
    st.json(identity)
st.caption("Local preview. Choices and examples stay in this browser session; no cloud save, song activation, deployment or production Backing settings are changed.")
st.info("You are already on Song-Aware Coaching. Choose Review song, Review instrument, Review groove and Starting idea. Click Use this starting idea, then Turn the idea into music. The generated notation, teaching steps and playback controls appear below.")
records = curated_song_records()
titles = list(dict.fromkeys(r["title"] for r in records))
title = st.selectbox("Review song", titles, index=titles.index("Autumn Leaves"))
record = next(r for r in records if r["title"] == title)
instrument = st.selectbox("Review instrument", ["Piano", "Flute", "Tenor Sax", "Bass Guitar"])
groove = st.selectbox("Review groove", ["Jazz swing", "Bossa nova", "Ballad", "Blues groove", "Funk groove", "Pop groove"])
bpm = st.slider("Song tempo", 40, 220, 100)
st.session_state["instrument"] = instrument
ctx = build_song_coach_context(identity="custom|preview|" + title, source_kind="custom",
    concert_sections=record["sections"], concert_key=record["key"], record=record,
    section_order=record.get("section_order"), meter="4/4", bpm=bpm, instrument=instrument)
st.caption("This comparison preview uses 4/4 explicitly. Notation is concert pitch; the production interface retains its chart/transposition controls.")
source = st.selectbox("Starting idea", ["Rise and return", "Repeated pulse", "Falling answer"])
sources = {"Rise and return": [62, 65, 64, 62], "Repeated pulse": [62, 62, 65, 62], "Falling answer": [69, 67, 64, 62]}
if st.button("Use this starting idea"):
    from dataclasses import replace
    idea = capture_idea("motif", {"midi": sources[source], "rhythm_events": [
        {"on": 0, "dur": 1, "n": 0}, {"on": 1, "dur": .5, "n": 1},
        {"on": 1.5, "dur": .5, "n": 2}, {"on": 2, "dur": 1, "n": 3},
        {"on": 3, "dur": 1, "rest": True}]}, title=source, key="Dm", instrument=instrument)
    rec = reconcile(st.session_state, ctx, level="Intermediate", focus="motif_development")
    st.session_state[SONG_COACH_STATE_KEY] = replace(rec.state, idea=idea.to_dict(), development={}).to_dict()
def session_only(session, state, *, interaction):
    session[SONG_COACH_STATE_KEY] = state.to_dict()
# This isolated Streamlit process never invokes the production save adapter.
ui.commit = session_only
rec = reconcile(st.session_state, ctx, level="Intermediate", focus="motif_development")
ui.render_development(st, st.session_state, ctx, rec, groove)
