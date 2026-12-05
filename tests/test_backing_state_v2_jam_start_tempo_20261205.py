"""Backing state v2: a newly generated jam opens at ITS OWN generated tempo (user Cloud test, 2026-12-05).

A Jazz quintet Bossa Nova jam generated at 125 BPM opened on Backing at 100 ("Generated ... 125 BPM" but the BPM
control and "Practising now" said 100). The previous source's live play session still held a sealed tempo override,
and the activation (a) skipped the new jam's transport entirely because "a play session blocks the canonical seed" and
(b) kept the "live Current" tempo - without asking whose play session it was. Only the SAME jam (its launch id) may
keep a tempo chosen for it.
"""
from __future__ import annotations

import inspect

import backing_context as bc
import backing_play_session as bps
import backing_track_state as bts


def _jam(gid: str = "genB", bpm: int = 125):
    fields = set(bc.BackingContext.__dataclass_fields__)
    base = dict(source="entry_jam", source_label="Jam", active_song_id="", song_title="Jazz quintet", key="C#",
                display_key="C#", concert_key="C#", bpm=bpm, groove="Bossa nova", style="Bossa Nova", meter="4/4",
                entry_mode="Jam Session Generator", generation_id=gid)
    return bc.BackingContext(**{k: v for k, v in base.items() if k in fields})


def _session(owner: str, bpm: int = 100) -> dict:
    return {
        "backing_track_bpm": bpm, "bpm": bpm,
        bps.BACKING_PLAY_SESSION_KEY: {"launch_id": "L0", "source_identity": "x", "defaults": {"bpm": 135},
                                       "overrides": {"bpm": bpm}, bps.PLAY_SESSION_OWNER_FIELD: owner},
        bts.BACKING_STATE_KEY: {"backing_track_bpm": bpm, "backing_groove_style": "Bossa nova",
                                bts.BACKING_STATE_OWNER_FIELD: owner},
    }


def test_a_new_jam_never_keeps_another_sources_live_tempo():
    s = _session("custom:two-five-one")
    bc.apply_backing_context_to_session(s, _jam(), widget_safe=False)
    assert s["backing_track_bpm"] == 125  # the Cloud test showed 100
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 125


def test_a_new_jam_never_keeps_a_previous_jams_live_tempo():
    s = _session("entry_jam:genA")
    bc.apply_backing_context_to_session(s, _jam("genB"), widget_safe=False)
    assert s["backing_track_bpm"] == 125


def test_the_same_jam_reopened_keeps_the_tempo_chosen_for_it():
    s = _session("entry_jam:genB")
    bc.apply_backing_context_to_session(s, _jam("genB"), widget_safe=False)
    assert s["backing_track_bpm"] == 100


def test_open_backing_from_creative_treats_a_new_launch_id_as_new_transport():
    src = inspect.getsource(bc.open_backing_from_creative)
    i = src.index("skip_transport = bool(")
    assert "generation_id" in src[i:i + 1400]
