"""The pianist changes harmony where the chart does (user, 2026-11-14, Option B).

Measured on dev f3d33016 with the recorded pianist: the new chord's tones started early on 6 of 113 changes, with
no push marked in the chart. Five were the phrase-end figure landing on the next chord half a beat before its bar
(the user's F-Dm-Bb-C at 135 BPM: C -> F, the F 223 ms early). One was a pushed chord the pianist chose on its own
(Rock, E -> D, 252 ms). The bass and the Lead Sheet stayed on the written change, so the piano was heard ahead.

Now a figure lands on the change itself, a pushed chord comes only from the chart (a split bar whose chord is
marked ``p``, which the bass and the Lead Sheet also play early), and the comping keeps its off-beat hits, space
and figures.
"""
from __future__ import annotations

import pytest

import backing_audio as ba
import backing_pianist as pn

STYLES = ["Jazz swing", "Blues groove", "Pop groove", "Rock groove", "Funk groove", "Ballad", "Bossa nova", "Soul"]
CHARTS = {
    "user": ["F", "Dm", "Bb", "C"],
    "pop": ["C", "Am", "F", "G"],
    "jazz": ["Dm7", "G7", "Cmaj7", "A7"],
    "blues": ["F7", "Bb7", "F7", "C7"],
    "rock": ["E", "D", "A", "E"],
    "loop": ["Am7", "D7", "Gmaj7", "Cmaj7", "F#m7b5", "B7", "Em7", "Em7"],
}


def _h(chord, style):
    return pn.harmony_of(chord, ba.chord_notes, ba.bass_note, colour=pn.HANDS.get(style, pn._FALLBACK).colour)


def _play(style, chart, seed, loops=6, role="verse"):
    p = pn.start(style, seed, has_guitar=False, level="Intermediate", chord_notes=ba.chord_notes, bass_note=ba.bass_note)
    form = chart * loops
    out = []
    for i, c in enumerate(form):
        nxt = form[i + 1] if i + 1 < len(form) else None
        hits = p.bar([(0.0, 4.0, c)], nxt, role=role, quiet=False, bar_in_section=i % len(chart),
                     section_bars=len(chart), section_end=i % len(chart) == len(chart) - 1, bar_index=i, pulses_per_bar=4)
        out.append((c, nxt, hits))
    return out


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("chart", sorted(CHARTS))
def test_nothing_before_the_bar_line_plays_the_next_chord(style, chart) -> None:
    """Every chord the comping plays inside a bar is that bar's chord; no hit is a self-chosen push."""
    for seed in ("a", "b", "c", "d"):
        for role in ("verse", "chorus"):
            for c, _nxt, hits in _play(style, CHARTS[chart], seed, role=role):
                h = _h(c, style)
                allowed = set(h.allowed) | {h.bass}
                for x in hits:
                    assert not x.push, (style, c, x)
                    if x.kind != "figure":
                        assert {n % 12 for n in x.notes} <= allowed, (style, chart, c, x)


@pytest.mark.parametrize("style", ["Jazz swing", "Blues groove", "Pop groove", "Ballad", "Rock groove", "Soul"])
def test_a_figure_lands_on_the_next_chords_first_beat(style) -> None:
    seen = 0
    for seed in range(24):
        for c, nxt, hits in _play(style, CHARTS["loop"], f"s{seed}"):
            fig = [x for x in hits if x.kind == "figure"]
            if not fig or nxt is None:
                continue
            seen += 1
            landing = fig[-1]
            assert landing.beat == pytest.approx(4.0), (style, c, nxt, fig)  # the next bar's beat 1
            assert landing.notes[0] % 12 in set(_h(nxt, style).written)
            assert not landing.passing
            assert all(x.beat < 4.0 - 1e-6 for x in fig[:-1])
    assert seen > 5, style


def test_the_off_beat_hits_stay_on_the_sounding_chord() -> None:
    """The ideas' off-beat cells still play: the syncopation is kept, only the chord it carries changed."""
    late = 0
    for seed in range(12):
        for c, _nxt, hits in _play("Jazz swing", CHARTS["jazz"], f"j{seed}"):
            for x in hits:
                if x.kind == "chord" and x.beat >= 3.5:
                    late += 1
                    assert {n % 12 for n in x.notes} <= set(_h(c, "Jazz swing").allowed) | {_h(c, "Jazz swing").bass}
    assert late > 5


@pytest.mark.parametrize("style", ["Pop groove", "Jazz swing", "Blues groove", "Rock groove"])
def test_a_charted_push_still_moves_early(style) -> None:
    """``Bb:3.5|C:0.5p``: the renderer hands the pianist C from beat 3, an 8th early, as the bass and Lead Sheet."""
    c_tones = {n % 12 for n in ba.chord_notes("C")}
    for seed in range(10):
        p = pn.start(style, f"p{seed}", has_guitar=False, level="Intermediate", chord_notes=ba.chord_notes, bass_note=ba.bass_note)
        segs = ba._sounding_segments("Bb:3.5|C:0.5p", 4)
        assert segs[-1][0] == pytest.approx(3.0) and segs[-1][2] == "C"
        hits = p.bar(segs, "F", role="verse", quiet=False, bar_in_section=1, section_bars=4, section_end=False,
                     bar_index=1, pulses_per_bar=4)
        assert any(abs(x.beat - 3.0) < 0.26 and x.kind != "figure" and {n % 12 for n in x.notes} & c_tones for x in hits), (style, hits)


def test_the_users_take_rendered_changes_on_each_bar_line(monkeypatch) -> None:
    """F-Dm-Bb-C, 135 BPM, Pop: no piano note starts the incoming chord's own tones ahead of its bar line."""
    monkeypatch.setenv("MUSIC_PIANO_V2", "varied")
    notes = []
    real = pn._kv.add_piano_note

    def spy(bus, sr, t, d, midi, *a, **k):
        notes.append((float(t), int(round(midi))))
        return real(bus, sr, t, d, midi, *a, **k)

    monkeypatch.setattr(pn._kv, "add_piano_note", spy)
    chart = CHARTS["user"]
    events = [{"chord": c, "section": "Verse", "bar_in_section": i, "section_bars": 4} for i, c in enumerate(chart)]
    for seed_loops in (3, 4):
        notes.clear()
        ba.synthesize_chords_to_numpy(events, bpm=135, loops=seed_loops, sr=22050, style="Pop groove", level="Intermediate")
        assert notes
        bar = 4 * 60.0 / 135
        form = chart * seed_loops
        for k in range(1, len(form)):
            a, b = form[k - 1], form[k]
            early = ({n % 12 for n in ba.chord_notes(b)} - set(_h(a, "Pop groove").allowed)) - {_h(a, "Pop groove").bass}
            T = k * bar
            ahead = [(round((t - T) * 1000), m) for t, m in notes if T - 0.75 * bar / 4 <= t < T - 0.02 and m % 12 in early]
            assert not ahead, (a, b, ahead)
