"""The catalog's fast bebop tempos play as written (user 2026-12-09).

Catalog Claude measured Donna Lee (card 226 BPM) rendering at 180: the Backing tempo control clamped to 180 while the
card showed the song's own tempo. The renderer has no such limit; the control range is now 20-240."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from song_catalog.catalog import curated_song_records
from songs.bpm_state import BACKING_BPM_MAX, normalize_backing_bpm
from songs.playback_defaults import default_bpm_for_song_data, resolve_backing_bpm_for_slider

FAST = {"Donna Lee": 226, "Blues for Alice": 200, "Au Privave": 184}


@pytest.fixture(scope="module")
def songs():
    return {r["title"]: r for r in curated_song_records() if r["title"] in FAST}


@pytest.mark.parametrize("title, bpm", sorted(FAST.items()))
def test_the_song_tempo_reaches_the_backing_slider_unclamped(songs, title, bpm):
    rec = songs[title]
    assert default_bpm_for_song_data(rec) == bpm  # what the card shows
    st = SimpleNamespace(session_state={})
    got = resolve_backing_bpm_for_slider(st, sync_id=f"pk::{title}", default_bpm=bpm, song_just_reset=True)
    assert got == bpm  # what the take renders at


def test_the_range_covers_every_catalog_tempo():
    over = [(r["title"], default_bpm_for_song_data(r)) for r in curated_song_records()
            if default_bpm_for_song_data(r) > BACKING_BPM_MAX]
    assert over == []
    assert normalize_backing_bpm(241) == BACKING_BPM_MAX == 240
