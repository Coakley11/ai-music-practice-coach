"""Backing's developer evidence traces are OFF unless MUSIC_BACKING_DEBUG_TRACES=1 (performance, 2026-12-05).

They used to append a JSONL snapshot to scripts/evidence-creative-backing/ on every Backing rerun in the live app."""
from pathlib import Path

import backing_play_session as bps
from backing_debug_traces import backing_debug_traces_enabled


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("MUSIC_BACKING_DEBUG_TRACES", raising=False)
    assert backing_debug_traces_enabled() is False
    monkeypatch.setenv("MUSIC_BACKING_DEBUG_TRACES", "1")
    assert backing_debug_traces_enabled() is True


def test_bpm_traces_write_nothing_when_off(monkeypatch, tmp_path):
    monkeypatch.delenv("MUSIC_BACKING_DEBUG_TRACES", raising=False)
    monkeypatch.chdir(tmp_path)
    s = {"backing_track_bpm": 120, "backing_track_bpm::x": 120}
    bps.trace_backing_bpm(s, phase="test")
    bps.trace_bpm_write(s, fn="t", field="bpm", old=1, new=2, source="test")
    assert not (tmp_path / "scripts").exists()


def test_bpm_traces_still_work_when_on(monkeypatch, tmp_path):
    monkeypatch.setenv("MUSIC_BACKING_DEBUG_TRACES", "1")
    monkeypatch.chdir(tmp_path)
    bps.trace_backing_bpm({"backing_track_bpm": 120}, phase="test")
    assert (tmp_path / "scripts" / "evidence-creative-backing" / "bpm-live-trace.jsonl").exists()
