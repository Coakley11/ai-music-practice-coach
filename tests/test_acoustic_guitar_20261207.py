"""BE2 (2026-12-07): the recorded steel-string, nylon-string and archtop guitars (backing_acoustic_guitar).

Every test that needs a pack skips while that pack is not built (tools/prepare_guitar_packs.py); with no pack present
the only check is that nothing changes (no plan choice, no take identity). Kept fast: a few bars, no full take.
"""

from __future__ import annotations

import numpy as np
import pytest

import backing_acoustic_guitar as ag

INSTRUMENTS = tuple(ag.PACKS)
PULSE = 0.6  # 100 BPM
# (chord symbol, sounding notes) -- spelled directly, so the test does not depend on the chart parser.
CHORDS = {
    "C": (48, 52, 55), "G": (43, 47, 50), "Am": (45, 48, 52), "F": (41, 45, 48), "E": (40, 44, 47),
    "Bb": (46, 50, 53), "F#m7": (42, 45, 49, 52), "Dm7": (50, 53, 57, 60), "G7": (43, 47, 50, 53),
    "Cmaj7": (48, 52, 55, 59), "Ebmaj7": (51, 55, 58, 62), "B7": (47, 51, 54, 57),
}


def _need(instrument):
    if not ag.pack_present(instrument):
        pytest.skip(f"{ag.PACKS[instrument]} pack not built")


def _bar(chord="C", *, beats=4):
    return [(0.0, float(beats), chord, CHORDS[chord])]


def _strokes(notes):
    by: dict[int, list] = {}
    for n in notes:
        by.setdefault(n.stroke, []).append(n)
    return [sorted(v, key=lambda n: n.t) for _k, v in sorted(by.items(), key=lambda kv: min(n.t for n in kv[1]))]


def test_absent_packs_change_nothing():
    """No pack: the planner is offered nothing new and no take's identity changes."""
    absent = [i for i in INSTRUMENTS if not ag.pack_present(i)]
    if not absent:
        pytest.skip("every guitar pack is built")
    assert not set(absent) & set(ag.available_instruments())
    for i in absent:
        assert not ag.plays(i) and ag.start_part(i, 44100, 44100, "s") is None
    if len(absent) == len(INSTRUMENTS):
        assert ag.renderer_tag() == ""


@pytest.mark.parametrize("instrument", ("acoustic_steel", "acoustic_nylon"))
def test_strum_spread_and_direction(instrument):
    _need(instrument)
    for chord in ("C", "G", "E", "F#m7"):
        for role in ("verse", "chorus"):
            notes = ag.bar_notes(instrument, "strum", _bar(chord), pulse=PULSE, seed="song", bar_index=3, role=role)
            strokes = _strokes(notes)
            assert strokes and {n.role for n in notes} == {"strum"}
            for st in strokes:
                if len(st) >= 3:
                    spread_ms = (st[-1].t - st[0].t) * 1000.0
                    assert 8.0 - 0.5 <= spread_ms <= 25.0 + 0.5, (chord, role, spread_ms)
                strings = [n.string for n in st]  # in time order: a downstroke low E -> high e, an upstroke back
                assert strings == (sorted(strings, reverse=True) if st[0].up else sorted(strings))
                assert len(set(strings)) == len(strings) and len({n.up for n in st}) == 1
            ups = [st for st in strokes if st[0].up]
            downs = [st for st in strokes if not st[0].up]
            assert downs and all(abs(st[0].beat - round(st[0].beat)) < 1e-6 for st in downs)  # down on the beat
            assert all(abs(st[0].beat % 1.0 - 0.5) < 1e-6 for st in ups)  # up on the "and"
            # The hand alternates: two strokes an 8th apart never go the same way.
            for a, b in zip(strokes, strokes[1:]):
                if abs((b[0].beat - a[0].beat) - 0.5) < 1e-6:
                    assert a[0].up != b[0].up
            # Upstrokes are lighter and catch only the thin strings.
            if ups:
                assert max(len(st) for st in ups) <= 3
                assert np.mean([n.velocity for st in ups for n in st]) < np.mean([n.velocity for st in downs for n in st])
            # The strong beats lean.
            strong = [st[0].velocity for st in downs if st[0].beat in (0.0, 2.0)]
            weak = [st[0].velocity for st in downs if st[0].beat in (1.0, 3.0)]
            assert strong and (not weak or min(strong) > max(weak))


@pytest.mark.parametrize("instrument", ("acoustic_steel", "acoustic_nylon"))
def test_fingerpick_bass_on_the_beats(instrument):
    _need(instrument)
    for chord in ("C", "Am", "G7", "Dm7"):
        notes = ag.bar_notes(instrument, "fingerpick", _bar(chord), pulse=PULSE, seed="song", bar_index=0, role="verse")
        thumbs = [n for n in notes if n.role == "thumb"]
        fingers = [n for n in notes if n.role == "finger"]
        assert thumbs and fingers
        assert all(abs(n.beat - round(n.beat)) < 1e-6 for n in thumbs)  # the thumb keeps the beat
        assert any(abs(n.beat) < 1e-6 for n in thumbs)
        if instrument == "acoustic_steel":
            assert sorted({n.beat for n in thumbs}) == [0.0, 1.0, 2.0, 3.0]  # Travis: an alternating bass on every beat
        assert min(n.midi for n in thumbs) <= min(n.midi for n in fingers)  # the thumb has the bass
        # Let ring: picked notes are held well beyond the 8th that plays them.
        assert np.median([n.held for n in notes]) > 0.5 * PULSE
    # 3/4: the thumb on the downbeat, the fingers on the 8ths after it.
    notes = ag.bar_notes(instrument, "fingerpick", _bar("C", beats=3), pulse=PULSE, beats_per_bar=3, seed="s", bar_index=1)
    assert [n.beat for n in notes if n.role == "thumb"] == [0.0]


def test_archtop_comp_is_short_shells():
    _need("archtop_guitar")
    seen_two_four = seen_quarters = False
    for chord in ("Dm7", "G7", "Cmaj7", "B7", "Ebmaj7"):
        for role, rep in (("verse", 0), ("chorus", 0), ("solo", 0), ("verse", 1)):
            notes = ag.bar_notes("archtop_guitar", "comp", _bar(chord), pulse=PULSE, seed="jazz", bar_index=5, role=role,
                                 repeat_index=rep, swing=0.62, next_chord=("G7", CHORDS["G7"]), has_dead=True, has_release=True)
            comp = [n for n in notes if n.role == "comp"]
            assert comp
            assert max(n.held for n in comp) <= 0.6 * PULSE + 1e-9  # damped, short
            for st in _strokes(comp):
                assert 2 <= len(st) <= 4  # a shell: 3-4 notes (two on a bare chord)
            beats = sorted({n.beat for n in comp if n.beat < 3.5})
            seen_quarters |= beats == [0.0, 1.0, 2.0, 3.0]
            seen_two_four |= beats == [1.0, 3.0]
            assert all(n.midi == 0 for n in notes if n.role in ("dead", "release"))
    assert seen_quarters and seen_two_four


def test_nylon_bossa_comp():
    _need("acoustic_nylon")
    notes = ag.bar_notes("acoustic_nylon", "comp", _bar("Dm7"), pulse=0.45, seed="bossa", bar_index=0, role="chorus")
    thumbs = [n for n in notes if n.role == "thumb"]
    assert [n.beat for n in thumbs] == [0.0, 2.0]
    assert all(n.held <= 0.55 * 0.45 + 1e-9 for n in notes if n.role == "comp")


@pytest.mark.parametrize("instrument", INSTRUMENTS)
def test_every_note_is_in_the_packs_range(instrument):
    _need(instrument)
    low, high = ag.pack_range(instrument)
    for texture in ("strum", "fingerpick", "arpeggio", "clean_arpeggio", "comp", "chug"):
        for chord in CHORDS:
            for bpb in (3, 4):
                notes = ag.bar_notes(instrument, texture, _bar(chord, beats=bpb), pulse=PULSE, beats_per_bar=bpb,
                                     seed="r", bar_index=2, role="verse")
                pitched = [n.midi for n in notes if n.role not in ("dead", "release")]
                assert all(low <= m <= high for m in pitched), (instrument, texture, chord, pitched)
                assert all(m <= ag.TOP_NOTE[instrument] for m in pitched)


@pytest.mark.parametrize("instrument", INSTRUMENTS)
def test_deterministic(instrument):
    _need(instrument)
    texture = "comp" if instrument == "archtop_guitar" else "strum"
    a = ag.bar_notes(instrument, texture, _bar("G7"), pulse=PULSE, seed="x", bar_index=7, role="chorus")
    b = ag.bar_notes(instrument, texture, _bar("G7"), pulse=PULSE, seed="x", bar_index=7, role="chorus")
    assert a == b
    c = ag.bar_notes(instrument, texture, _bar("G7"), pulse=PULSE, seed="y", bar_index=7, role="chorus")
    assert c != a or instrument == "archtop_guitar"  # another song plays it its own way (the archtop's grid is fixed)

    def render():
        part = ag.AcousticPart(instrument, 44100 * 6, 44100, "x")
        for bar in range(2):
            ag.add_bar(part, texture=texture, role="verse", repeat_index=0, segments=_bar(("C", "G7")[bar]),
                       next_chord=None, bar_start=bar * 4 * PULSE, pulse=PULSE, beats_per_bar=4, bar_index=bar)
        return part.finish()

    x, y = render(), render()
    assert np.array_equal(x, y) and np.isfinite(x).all() and float(np.abs(x).max()) > 1e-4
