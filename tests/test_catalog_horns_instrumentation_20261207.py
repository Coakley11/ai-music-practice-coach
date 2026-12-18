"""A song's Horn section plays the song's instrumentation plan (BE2 batch 2, user 2026-12-07).

"Do not make all horn and woodwind instruments automatically play together. Choose individual instruments and
combinations according to the particular song and section." backing_catalog_horns joins its own plan (which phrases
play: rests, max_run, min_rest, the musician's room, solos) to backing_instrumentation_plan (who plays each section):
a phrase plays only when both agree. Pure note lists, except the one short render test at the end.
"""

from __future__ import annotations

import numpy as np
import pytest

import backing_catalog_horn_lines as hl
import backing_catalog_horns as ch
import backing_instrumentation_plan as ip

ALL = ("trumpet", "tenor", "trombone", "alto", "soprano", "baritone", "clarinet", "flute")
BEAT = 0.5  # 120 BPM


def _events(secs, loops=1):
    cyc = []
    for name, n, chords in secs:
        chords = chords if isinstance(chords, (list, tuple)) else [chords]
        for i in range(n):
            cyc.append({"chord": chords[i % len(chords)], "section": name, "bar_in_section": i, "section_bars": n})
    return cyc * loops, len(cyc)


SONGS = {
    "Jazz swing": ([("A1", 8, ["Dm7", "G7"]), ("A2", 8, ["Dm7", "G7"]), ("B", 8, ["Cmaj7", "A7"]),
                    ("A3", 8, ["Dm7", "G7"])], 2),
    "Funk groove": ([("Intro", 4, "Ebm7"), ("Verse 1", 8, "Ebm7"), ("Chorus", 8, "Ab7"), ("Verse 2", 8, "Ebm7"),
                     ("Chorus", 8, "Ab7"), ("Solo", 8, "Ebm7"), ("Chorus", 8, "Ab7"), ("Outro", 4, "Ebm7")], 1),
    "Ballad": ([("Intro", 4, "C"), ("Verse 1", 8, ["Am", "F"]), ("Chorus 1", 8, ["F", "G7"]), ("Verse 2", 8, "Am"),
                ("Chorus 2", 8, "F"), ("Bridge", 8, "Dm"), ("Final Chorus", 8, "F"), ("Outro", 4, "C")], 1),
    "Bossa nova": ([("Section A", 8, ["Cm7", "Fm7"]), ("Section B", 8, "Ebm7"), ("Head", 16, ["Cm7", "D7"]),
                    ("Solo", 16, "Cm7"), ("Outro", 4, "Cm7")], 1),
    "Blues groove": ([("Chorus 1", 12, ["F7", "Bb7"]), ("Chorus 2", 12, ["F7", "C7"]), ("Solo", 12, "C7"),
                      ("Chorus 3", 12, "F7")], 1),
}
SEEDS = range(1, 9)


def _bars(events):
    import backing_horn_arranger as A

    return [A.ArrBar(index=i, start_sec=i * 4 * BEAT, beat_sec=BEAT, chords=((e["chord"], 0.0, 4.0),),
                     bar_in_section=e["bar_in_section"], section_bars=e["section_bars"]) for i, e in enumerate(events)]


def _arr(style, seed, *, player="", space="", available=ALL):
    secs, loops = SONGS[style]
    cl, n = _events(secs, loops)
    return cl, n, ch.build_arrangement(cl, n, style=style, seed=seed, trombone=style in ch.TROMBONE_STYLES,
                                       space=space, player=player, available=available)


def _playing(arr):
    return [(b, w) for (b, t), (_b, w) in zip(arr.phrases, arr.winds) if t != "rest"]


# --- Who plays ------------------------------------------------------------------------------------------------


def test_sections_use_different_combinations_and_songs_different_bands():
    varied = total = 0
    bands = set()
    for style in SONGS:
        for seed in SEEDS:
            _cl, _n, arr = _arr(style, seed)
            combos = {w for _b, w in _playing(arr)}
            bands.add(frozenset(w for c in combos for w in c))
            if len(_playing(arr)) >= 2:
                total += 1
                varied += len(combos) >= 2
    assert total >= 25 and varied / total >= 0.7, (varied, total)
    assert len(bands) >= 15


def test_never_all_winds_at_once():
    for style in SONGS:
        for seed in SEEDS:
            cl, _n, arr = _arr(style, seed)
            for _b, w in _playing(arr):
                assert 1 <= len(w) <= 3 and set(w) <= set(ALL)
            written = arr.write(_bars(cl), swing=0.6, seed=seed)
            # At no moment do more than three winds sound (a pickup or a fill's landing never piles a fourth on).
            spans = [(x.start_sec, x.start_sec + x.dur_sec, nm) for nm, ns in written.notes.items() for x in ns]
            for t in np.arange(0.0, len(cl) * 4 * BEAT, BEAT / 2):
                assert len({nm for a, e, nm in spans if a <= t < e}) <= 3, (style, seed, t)


def test_a_phrase_plays_only_when_both_plans_agree_and_the_rest_guarantees_hold():
    for style in SONGS:
        for seed in SEEDS:
            secs, loops = SONGS[style]
            cl, n = _events(secs, loops)
            legacy = ch.build_arrangement(cl, n, style=style, seed=seed, trombone=style in ch.TROMBONE_STYLES)
            arr = ch.build_arrangement(cl, n, style=style, seed=seed, trombone=style in ch.TROMBONE_STYLES,
                                       available=ALL)
            _song, by_block = ch.section_winds(cl, n, style=style, seed=seed, available=ALL)
            phrases = ch.phrases_for(cl, n)
            pol = ch.policy(style)
            for ph, (b, t), (_b0, t0), (_b1, w) in zip(phrases, arr.phrases, legacy.phrases, arr.winds):
                sp = by_block[(ph.loop, ph.block)]
                if t != "rest":
                    assert t0 != "rest" and sp.winds and sp.wind_part != ip.REST
                    if ph.group == ch.SOLO:
                        # 2026-12-12: behind a soloist a busy figure is one wind's answer (the section's first).
                        assert set(w) <= set(sp.winds[:3]) and w
                    else:
                        assert set(w) == set(sp.winds[:3])
            textures = [t for _b, t in arr.phrases]
            assert ch.longest_run(textures) <= pol.max_run
            assert ch.rest_share(phrases, textures) >= ch.rest_share(phrases, [t for _b, t in legacy.phrases]) - 1e-9


def test_single_wind_fills_appear_and_are_short_lines_into_the_next_chord():
    soloists = set()
    for style in SONGS:
        for seed in SEEDS:
            cl, _n, arr = _arr(style, seed)
            written = arr.write(_bars(cl), swing=0.6, seed=seed)
            for spec in arr.specs:
                if spec.figure.name != "wind_fill":
                    continue
                (who,) = spec.winds
                soloists.add(who)
                a = (spec.first + max(0, spec.n_bars - 2)) * 4 * BEAT - 0.05
                e = (spec.first + spec.n_bars) * 4 * BEAT + 0.05  # the landing note, if any
                notes = [x for x in written.notes[who] if a <= x.start_sec < e]
                assert 3 <= len(notes) <= 6, (style, seed, spec.first, len(notes))
                # Nothing in the phrase's first half: a fill is the end of a phrase, not a line over it.
                assert not [x for x in written.notes[who]
                            if spec.first * 4 * BEAT - 0.05 <= x.start_sec < (spec.first + spec.n_bars - 2) * 4 * BEAT - 0.05]
    assert len(soloists) >= 4 and soloists & {"flute", "clarinet", "alto", "soprano"} and soloists & {"trumpet", "tenor"}


def test_the_fill_lands_on_the_next_chords_guide_tone_when_the_next_phrase_rests():
    events, _n = _events([("A", 8, ["Dm7", "Dm7", "Dm7", "Dm7", "G7", "G7", "G7", "G7"])])
    bars = _bars(events)
    specs = [hl.PhraseSpec(0, 4, "response", hl.Figure("wind_fill", lead="trumpet", parts=1), winds=("flute",)),
             hl.PhraseSpec(4, 4, "rest", hl.Figure("rest"))]
    for seed in range(6):
        w = hl.write(bars, specs, style="Jazz swing", swing=0.6, seed=seed)
        land = [x for x in w.notes["flute"] if abs(x.start_sec - 4 * 4 * BEAT) < 0.05]
        assert len(land) == 1 and land[0].midi % 12 in set(hl.chord_info("G7").guides)
        assert w.envelope[1][0] == pytest.approx(4 + hl.LAND_BARS)  # the landing keeps the fill's level


def test_countermelodies_are_long_guide_tones_moving_by_step_out_of_the_tunes_register():
    events, _n = _events([("A", 4, ["Dm7", "G7", "Cmaj7", "A7"])])
    for inst in ("flute", "clarinet", "alto", "tenor", "trombone"):
        specs = [hl.PhraseSpec(0, 4, "solo_pad", hl.Figure("counter", lead="trumpet", parts=1), winds=(inst,))]
        w = hl.write(_bars(events), specs, style="Jazz swing", swing=0.6, seed=2)
        ns = w.notes[inst]
        lo, hi, _c = hl.COUNTER_RANGE[inst]
        assert 3 <= len(ns) <= 4
        for x, chord in zip(ns, ["Dm7", "G7", "Cmaj7", "A7"]):
            assert x.midi % 12 in set(hl.chord_info(chord).guides) and lo <= x.midi <= hi
            assert x.dur_sec >= 2 * BEAT - 0.2  # long notes
        steps = [abs(b.midi - a.midi) for a, b in zip(ns, ns[1:])]
        assert max(steps) <= 3


def test_solo_sections_stay_sparse():
    for style in SONGS:
        for seed in SEEDS:
            cl, n, arr = _arr(style, seed)
            phrases = ch.phrases_for(cl, n)
            solo = [(ph, spec) for ph, spec in zip(phrases, arr.specs) if ph.group == ch.SOLO]
            for ph, spec in solo:
                if spec.texture == "rest":
                    continue
                # 2026-12-12 rebalance (owner: backgrounds behind a solo, room for the improviser): at most two winds,
                # backgrounds only -- never a melodic line, an ensemble passage or a feature over the soloist.
                assert 1 <= len(spec.winds) <= 2
                assert spec.figure.name not in ("line", "solo_line", "line_answer", "ensemble", "ending")
            written = arr.write(_bars(cl), swing=0.6, seed=seed)
            for k, (ph, spec) in enumerate(solo):
                if spec.texture == "rest":
                    continue
                # Never two phrases running under the soloist, and a light background in one (two parts at most).
                if k > 0 and solo[k - 1][0].first_bar + len(solo[k - 1][0].bars) == ph.first_bar:
                    assert solo[k - 1][1].texture == "rest"
                a, e = ph.first_bar * 4 * BEAT - 0.05, (ph.first_bar + len(ph.bars)) * 4 * BEAT - 0.05
                assert len([x for ns in written.notes.values() for x in ns if a <= x.start_sec < e]) <= 16


def test_a_tenor_player_gets_room_and_every_wind_stays_possible():
    used_plain, used_tenor = set(), set()
    plays_plain = plays_tenor = 0
    for style in SONGS:
        for seed in range(1, 13):
            _c, _n, plain = _arr(style, seed)
            _c, _n, tenor = _arr(style, seed, player="sax", space=ch.SPACE_HORN)
            plays_plain += len(_playing(plain))
            plays_tenor += len(_playing(tenor))
            used_plain |= {x for _b, w in _playing(plain) for x in w}
            used_tenor |= {x for _b, w in _playing(tenor) for x in w}
    assert plays_tenor < plays_plain
    # 2026-12-07 rebalance: room from level / placement / lighter writing, not silence -- at least ~70 % of a
    # pianist's playing phrases.
    assert plays_tenor >= 0.7 * plays_plain, (plays_tenor, plays_plain)
    assert "tenor" in used_tenor  # never excluded only because its range overlaps the musician's
    assert len(used_tenor) >= 6 and len(used_plain) >= 7


def test_wide_register_duos_play_every_part():
    events, _n = _events([("A", 4, ["Dm7", "G7", "Cmaj7", "A7"])])
    for winds, fig in ((("trumpet", "baritone"), "line"), (("flute", "alto"), "line"),
                       (("trumpet", "trombone", "baritone"), "ensemble"), (("soprano", "tenor"), "stabs")):
        specs = [hl.PhraseSpec(0, 4, "pad", hl.Figure(fig, parts=len(winds)), winds=winds)]
        w = hl.write(_bars(events), specs, style="Jazz swing", swing=0.6, seed=3)
        tops = {nm: len(ns) for nm, ns in w.notes.items()}
        assert set(tops) == set(winds) and min(tops.values()) >= 4, (winds, tops)
        lead = max(x.midi for x in w.notes[hl.by_register(winds)[0]])
        for nm in winds:
            h = hl.bh.horn(nm)
            assert all(h.low <= x.midi <= h.high for x in w.notes[nm])
        assert lead >= max(x.midi for x in w.notes[hl.by_register(winds)[-1]])


def test_without_the_server_list_the_section_is_trumpet_and_tenor_as_before():
    secs, loops = SONGS["Jazz swing"]
    cl, n = _events(secs, loops)
    arr = ch.build_arrangement(cl, n, style="Jazz swing", seed=3, trombone=True)
    assert arr.instrumentation is None and not any(w for _b, w in arr.winds)
    assert set(arr.write(_bars(cl), swing=0.6, seed=3).notes) == {"trumpet", "tenor", "trombone"}


def test_render_setup_plans_over_the_winds_this_server_has(monkeypatch):
    # The phrase planner of the recoverable checkpoint (SONG_ARRANGER off); the song arranger's own availability and
    # stand-ins are tested in test_song_arranger_20261212.
    monkeypatch.setattr(ch, "SONG_ARRANGER", False)
    secs, loops = SONGS["Funk groove"]
    cl, n = _events(secs, loops)
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset({"trumpet", "tenor", "flute"}))
    _plan, arr = ch.render_setup(("trumpet", "tenor", "space=horn", "player=sax"), cl, n, style="Funk groove", seed=5)
    assert arr.instrumentation is not None
    assert {x for _b, w in arr.winds for x in w} <= {"trumpet", "tenor", "flute"}
    written = arr.write(_bars(cl), swing=0.5, seed=5)
    assert set(written.notes) <= {x for _b, w in arr.winds for x in w}  # only the chosen winds get a part


# --- Take identity and the musician ------------------------------------------------------------------------------


def test_the_player_rides_along_and_the_band_is_part_of_the_take(monkeypatch):
    horns = ch.horns_for_take(True, "Jazz swing", "4/4", playable=True, space=ch.SPACE_HORN, player="sax")
    assert horns == ("trumpet", "tenor", "space=horn", "player=sax")
    assert ch.split_space(horns) == (("trumpet", "tenor"), ch.SPACE_HORN) and ch.split_player(horns) == "sax"
    assert ch.horns_for_take(True, "Jazz swing", "4/4", playable=True, player="piano") == ("trumpet", "tenor")
    assert ch.musician_player("Tenor Saxophone") == "sax" and ch.musician_player("Piano") == ""
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset(ALL))
    base = ch.take_tag(("trumpet", "tenor"))
    assert f"+inst{ip.PLAN_VERSION}-" in base and f"+cathorns{ch.CATALOG_HORNS_VERSION}" in base
    assert ch.take_tag(horns) != ch.take_tag(("trumpet", "tenor", "space=horn"))  # another player, another band
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset({"trumpet", "tenor"}))
    assert ch.take_tag(("trumpet", "tenor")) != base  # another server's winds, another band
    assert ch.band_tag("", ALL) == ch.band_tag("", tuple(reversed(ALL)))


def test_the_app_passes_the_musicians_wind_family():
    import pathlib

    app = (pathlib.Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = app.index("def _backing_catalog_horns_for_take(")
    assert 'player=_ch.musician_player(st.session_state.get("instrument"))' in app[i:i + 2600]


# --- One short render (the shared machine's slot must be free) ------------------------------------------------------


@pytest.mark.parametrize("inst", ["flute", "alto"])
def test_a_single_wind_fill_renders(inst):
    import backing_horns as bh

    if not bh.available(inst):
        pytest.skip(f"no {inst} pack on this server")
    events, _n = _events([("A", 2, ["Dm7", "G7"])])
    specs = [hl.PhraseSpec(0, 2, "response", hl.Figure("wind_fill", lead="trumpet", parts=1), winds=(inst,))]
    w = hl.write(_bars(events), specs, style="Jazz swing", swing=0.6, seed=1)
    assert set(w.notes) == {inst} and len(w.notes[inst]) >= 3
    y = bh.render_line(w.notes[inst], 22050, gain=1.0, seconds=2 * 4 * BEAT + 0.5, seed="fill", instrument=inst)
    assert y is not None and np.all(np.isfinite(y)) and float(np.max(np.abs(y))) > 1e-3


@pytest.mark.parametrize("style", list(SONGS))
def test_a_tenor_player_never_loses_every_wind_where_a_pianist_has_them(style):
    """The Bossa / sax case: a song whose band plays for a pianist plays (lighter) for a tenor player too."""
    for seed in range(1, 13):
        _c, _n, plain = _arr(style, seed)
        _c, _n, tenor = _arr(style, seed, player="sax", space=ch.SPACE_HORN)
        if _playing(plain):
            assert _playing(tenor), (style, seed)
