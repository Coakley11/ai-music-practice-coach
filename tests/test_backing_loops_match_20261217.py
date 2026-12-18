"""The loop count a Play renders equals the loop count the page selected (Tenor Madness, 2026-12-17)."""
import logging

import streamlit as st

import backing_wav_runtime_cache as cache


def test_matching_counts_are_silent(monkeypatch, caplog):
    monkeypatch.setattr(st, "session_state", {"backing_track_loops": 10})
    with caplog.at_level(logging.WARNING):
        assert cache.note_loops_mismatch(10, "Tenor Madness") is False
    assert "[backing_loops]" not in caplog.text


def test_a_different_count_is_reported(monkeypatch, caplog):
    monkeypatch.setattr(st, "session_state", {"backing_track_loops": 10})
    with caplog.at_level(logging.WARNING):
        assert cache.note_loops_mismatch(2, "Tenor Madness") is True
    assert "MISMATCH rendered=2 selected=10 title=Tenor Madness" in caplog.text


def test_nothing_selected_is_not_a_mismatch(monkeypatch):
    monkeypatch.setattr(st, "session_state", {})
    assert cache.note_loops_mismatch(2, "x") is False


def test_render_call_checks_only_a_musicians_play(monkeypatch):
    seen = []
    monkeypatch.setattr(cache, "note_loops_mismatch", lambda *a: seen.append(a))
    kw = dict(bpm=100, loops=10, style="Pop groove", song_title="T")
    cache.render_call(lambda *a, **k: b"", "sig", (["C"],), kw)
    cache.render_call(lambda *a, **k: b"", "sig2", (["C"],), kw, prefetch=True)
    assert seen == [(10, "T")]
