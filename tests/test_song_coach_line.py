"""A developed phrase is developed (2026-12-17): it uses the whole idea, changes it bar by bar, keeps it recognisable,
comes home - and it is not the same rhythm moved from chord to chord. Numbers support listening; they do not replace it."""
from collections import Counter

import pytest

from practice_melody_model import MelodyEvent
from song_coach_harmony import HOLDABLE, chord_facts, note_use
from song_coach_line import bass_line, develop_line, source_cells
from song_coach_line_fit import fit_bass, fit_line

IDEA = tuple(MelodyEvent(m, b, d, False, "C", p) for m, b, d, p in (
    (0, 0, .5, 62), (0, .5, .5, 65), (0, 1, 1, 64), (0, 2, 1, 62), (1, 0, 1.5, 67), (1, 1.5, .5, 69), (1, 2, 2, 65)))
CHORDS = ["Cm7", "F7", "Bbmaj7", "Ebmaj7", "Am7b5", "D7", "Gm", "Gm"]
GROOVES = ("Jazz swing", "Bossa nova", "Funk groove", "Ballad", "Pop groove", "Blues groove")


def rhythm(events, bar):
    return tuple((round(e.beat, 3), round(e.duration_beats, 3)) for e in events if e.measure == bar and not e.is_rest)


def line(level="Intermediate", groove="Jazz swing", instrument="Flute", bars=8, beats=4.0, **kw):
    return develop_line(IDEA, bars=bars, beats=beats, role=kw.pop("role", "statement"), level=level, groove=groove, anchor=67,
                        instrument=instrument, ordinal=kw.pop("ordinal", 0), seed=3, **kw)[0]


@pytest.mark.parametrize("groove", GROOVES)
@pytest.mark.parametrize("level", ["Intermediate", "Advanced"])
def test_bars_are_complete_and_no_rhythm_dominates(groove, level):
    ev = line(level, groove, bars=16)
    for bar in range(16):
        rows = [e for e in ev if e.measure == bar]
        assert sum(e.duration_beats for e in rows) == pytest.approx(4), (groove, bar)
        assert [e.beat for e in rows] == sorted(e.beat for e in rows)
    shapes = Counter(rhythm(ev, b) for b in range(16))
    assert len(shapes) >= 5, (groove, level, shapes)
    assert max(shapes.values()) <= (6 if "Pop" in groove else 5), "only a pop hook may come back more often"
    assert all(not (rhythm(ev, b) == rhythm(ev, b + 1) == rhythm(ev, b + 2)) for b in range(14))


def test_the_opening_is_the_players_idea_and_it_returns():
    ev = line("Advanced", bars=16)
    assert rhythm(ev, 0) == ((0, .5), (.5, .5), (1, 1), (2, 1))
    assert [e.midi - 67 for e in ev if e.measure == 0 and not e.is_rest] == [0, 3, 2, 0]
    assert rhythm(line("Advanced", role="return", ordinal=1), 0) == rhythm(ev, 0)


def test_every_bar_of_a_longer_idea_is_used():
    assert len(source_cells(IDEA, 4)) == 2
    second = {1.5}
    ev = line("Intermediate", bars=8)
    assert any(second & {d for _b, d in rhythm(ev, b)} for b in range(2, 8)), "the second bar's long-short figure appears"


def test_levels_differ_in_more_than_speed():
    mid, high = line("Intermediate", bars=16), line("Advanced", bars=16)
    assert [rhythm(mid, b) for b in range(16)] != [rhythm(high, b) for b in range(16)]

    def reach(ev):
        p = [e.midi for e in ev if not e.is_rest]
        return max(p) - min(p)
    assert reach(high) >= reach(mid)


def test_phrases_breathe_and_end():
    for instrument in ("Flute", "Tenor saxophone (Bb)", "Voice"):
        ev = line("Advanced", instrument=instrument, bars=16)
        for end in (7, 15):
            last = [e for e in ev if e.measure == end][-1]
            assert last.is_rest and last.duration_beats >= .5, (instrument, end)


def test_grooves_place_the_notes_differently():
    rows = {g: tuple(rhythm(line("Intermediate", g), b) for b in range(8)) for g in GROOVES}
    assert len(set(rows.values())) == len(GROOVES)
    both = [tuple(rhythm(line("Intermediate", g), b) for b in range(8)) for g in ("Bossa nova", "Samba")]
    assert both[0] != both[1]
    assert all(d <= .5 for b in (1, 2) for _o, d in rhythm(line("Intermediate", "Funk groove"), b))


def test_six_eight_and_three_four():
    for beats, compound in ((6.0, True), (3.0, False)):
        idea = tuple(MelodyEvent(0, b, 1, False, "C", p) for b, p in ((0, 62), (1, 65), (2, 64)))
        ev, _ = develop_line(idea, bars=8, beats=beats, role="statement", level="Intermediate", groove="Ballad", anchor=67,
                             instrument="Flute", ordinal=0, compound=compound)
        for bar in range(8):
            assert sum(e.duration_beats for e in ev if e.measure == bar) == pytest.approx(beats)


@pytest.mark.parametrize("groove", GROOVES)
def test_fitted_notes_sound_right_and_keep_the_shape(groove):
    ev = fit_line(line("Advanced", groove), CHORDS, meter="4/4", key="Gm", window=(60, 84), level="Advanced")
    live = [e for e in ev if not e.is_rest]
    for i, e in enumerate(ev):
        if e.is_rest:
            continue
        facts = chord_facts(e.chord)
        if e.tone_role == "passing":
            before, after = ev[i - 1], ev[i + 1]
            assert e.duration_beats <= .5 and e.beat % 1 and not before.is_rest and not after.is_rest
            assert (e.midi - before.midi) * (after.midi - e.midi) > 0
        else:
            assert note_use(facts, e.midi % 12, key="Gm").category in HOLDABLE
        assert 60 <= e.midi <= 84
    same = sum(a.midi == b.midi for a, b in zip(live, live[1:]))
    assert same <= .2 * len(live), "a moving idea does not turn into repeated notes"
    downbeats = [e for e in live if e.beat == 0]
    # Real soloists play a chord tone on about half of their strong notes; the rest are colours that can be held.
    assert sum(e.midi % 12 in {t.pc for t in chord_facts(e.chord).stable} for e in downbeats) >= .5 * len(downbeats)


@pytest.mark.parametrize("groove", GROOVES)
@pytest.mark.parametrize("level", ["Intermediate", "Advanced"])
def test_a_bass_part_states_the_harmony(groove, level):
    raw, words = bass_line(IDEA, bars=8, beats=4, level=level, groove=groove, anchor=40)
    ev = fit_bass(raw, CHORDS, meter="4/4", key="Gm", window=(28, 48), anchor=40)
    first = None
    for bar, chord in enumerate(CHORDS):
        e = next(x for x in ev if x.measure == bar and not x.is_rest)
        if chord != first:
            assert e.beat == 0 and e.midi % 12 == chord_facts(chord).root_pc, (groove, chord)
        first = chord
    pitches = [e.midi for e in ev if not e.is_rest]
    assert max(pitches) - min(pitches) >= 7 and words
    assert max(abs(a - b) for a, b in zip(pitches, pitches[1:])) <= 14


def test_same_choices_same_music_and_the_idea_is_untouched():
    copy = tuple(IDEA)
    assert line("Advanced") == line("Advanced")
    assert IDEA == copy
