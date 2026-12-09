"""The rhythm section plays the song's instrumentation plan, section by section (BE2 batch 2, user 2026-12-07).

"The arrangement develops naturally through the whole song: different piano voicings and comping rhythms ... tasteful
variation when a verse or chorus repeats ... accompaniment changes during improvisation sections -- lighter ... varied
drums (fills, transitions, dynamics) and bass patterns ... never interfere with the musician's playing." And it must
sound intentional, not random: the same song always plays the same way.

Pure tests (plans, the pianist's note lists, horn note lists) first; the renders at the end (``-k "not render"``
skips them; they need the shared machine's test slot).
"""
from __future__ import annotations

import time

import numpy as np
import pytest

import backing_audio as ba
import backing_catalog_horns as ch
import backing_instrumentation_plan as ip
import backing_pianist as pn
import backing_section_accompaniment as sacc
import backing_section_arrangement as sa

ALL = ("trumpet", "tenor", "trombone", "alto", "soprano", "baritone", "clarinet", "flute")


def _events(secs, loops=1):
    cyc = []
    for name, n, chords in secs:
        chords = chords if isinstance(chords, (list, tuple)) else [chords]
        for i in range(n):
            cyc.append({"chord": chords[i % len(chords)], "section": name, "bar_in_section": i, "section_bars": n})
    return cyc * loops, len(cyc)


V, C = ["C", "Am", "F", "G"], ["F", "G", "C", "Am"]
FORMS = {
    # (style, sections, loops)
    "pop": ("Pop groove", [("Intro", 4, "C"), ("Verse 1", 8, V), ("Chorus", 8, C), ("Verse 2", 8, V), ("Chorus", 8, C),
                           ("Solo", 8, V), ("Chorus", 8, C), ("Outro", 4, "C")], 1),
    "jazz": ("Jazz swing", [("A1", 8, ["Dm7", "G7", "Cmaj7", "A7"]), ("A2", 8, ["Dm7", "G7", "Cmaj7", "Cmaj7"]),
                            ("B", 8, ["Gm7", "C7", "Fmaj7", "Fmaj7"]), ("A3", 8, ["Dm7", "G7", "Cmaj7", "Cmaj7"])], 2),
    "blues": ("Blues groove", [("Chorus 1", 12, ["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "F7", "C7", "Bb7", "F7", "C7"]),
                               ("Chorus 2", 12, ["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "F7", "C7", "Bb7", "F7", "C7"]),
                               ("Solo", 12, ["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "F7", "C7", "Bb7", "F7", "C7"]),
                               ("Chorus 3", 12, ["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "F7", "C7", "Bb7", "F7", "C7"])], 1),
    "funk": ("Funk groove", [("Intro", 4, "Ebm7"), ("Verse 1", 8, ["Ebm7", "Ab7"]), ("Chorus", 8, ["Ab7", "Db7"]),
                             ("Verse 2", 8, ["Ebm7", "Ab7"]), ("Chorus", 8, ["Ab7", "Db7"]), ("Solo", 8, "Ebm7"),
                             ("Chorus", 8, ["Ab7", "Db7"]), ("Outro", 4, "Ebm7")], 1),
    "bossa": ("Bossa nova", [("Intro", 4, "Cm7"), ("Verse", 8, ["Cm7", "Fm7", "D7", "G7"]), ("Chorus", 8, ["Ebmaj7", "Abmaj7"]),
                             ("Verse", 8, ["Cm7", "Fm7", "D7", "G7"]), ("Chorus", 8, ["Ebmaj7", "Abmaj7"]),
                             ("Solo", 8, ["Cm7", "Fm7"]), ("Outro", 4, "Cm7")], 1),
    "ballad": ("Ballad", [("Intro", 4, "C"), ("Verse 1", 8, ["Am", "F", "C", "G"]), ("Chorus 1", 8, ["F", "G7", "C", "Am"]),
                          ("Verse 2", 8, ["Am", "F", "C", "G"]), ("Chorus 2", 8, ["F", "G7", "C", "Am"]),
                          ("Bridge", 8, ["Dm", "Em", "F", "G"]), ("Final Chorus", 8, ["F", "G7", "C", "Am"]),
                          ("Outro", 4, "C")], 1),
}


def _take(form, *, seed=4321, horns=(), extra=()):
    style, secs, loops = FORMS[form]
    cl, n = _events(secs, loops)
    inst = ch.take_instrumentation(horns, cl, n, style=style, seed=seed, extra_available=extra)
    bars = sacc.build(inst[0], cl, n, style=style, upright=style == "Jazz swing")
    return style, cl, n, inst, bars


def _play_piano(style, cl, bars, seed=4321):
    """The pianist through the take as the renderer calls it; per bar: (bar's SectionBar, hits, idea, phrase_left)."""
    p = pn.start(style, seed, has_guitar=False, level="Intermediate", chord_notes=ba.chord_notes, bass_note=ba.bass_note)
    out = []
    for i, (e, b) in enumerate(zip(cl, bars)):
        nxt = cl[i + 1]["chord"] if i + 1 < len(cl) else None
        hits = p.bar([(0.0, 4.0, e["chord"])], nxt, role=sa.section_role(e["section"]), quiet=False,
                     bar_in_section=e["bar_in_section"], section_bars=e["section_bars"],
                     section_end=e["bar_in_section"] == e["section_bars"] - 1, bar_index=i, pulses_per_bar=4,
                     comp=b.piano)
        out.append((b, hits, p.idea, p.phrase_left))
    return out


def _blocks(bars):
    """[(role, repeat_index, [bar indexes])] in take order."""
    out = []
    for i, b in enumerate(bars):
        if b.block_bar == 0 or not out:
            out.append((b.role, b.repeat_index, []))
        out[-1][2].append(i)
    return out


# --- The switch and the take's identity ----------------------------------------------------------------------------


def test_on_by_default_and_zero_turns_it_off(monkeypatch):
    from backing_sound_defaults import BASE_DEFAULTS, EXPERIMENTAL_SWITCHES

    monkeypatch.delenv(sacc.SWITCH, raising=False)
    # Batch 2A (2026-12-08): on by default for the guitars and winds only; "1" is the full accompaniment (2B).
    assert BASE_DEFAULTS[sacc.SWITCH] == "instruments" and sacc.SWITCH not in EXPERIMENTAL_SWITCHES
    acoustic = sacc._acoustic_tag()
    assert sacc.enabled() and not sacc.rhythm_enabled() and sacc.mode() == "instruments"
    assert sacc.renderer_tag() == f"+secarr{sacc.VERSION}.{ip.PLAN_VERSION}i" + acoustic
    assert sacc.renderer_tag() in ba.drum_renderer_tag()
    monkeypatch.setenv(sacc.SWITCH, "1")
    assert sacc.enabled() and sacc.rhythm_enabled() and sacc.mode() == "full"
    assert sacc.renderer_tag() == f"+secarr{sacc.VERSION}.{ip.PLAN_VERSION}" + acoustic
    for off in ("0", "off", "false"):
        monkeypatch.setenv(sacc.SWITCH, off)
        assert not sacc.enabled() and sacc.renderer_tag() == ""
        assert "+secarr" not in ba.drum_renderer_tag()


def test_the_developer_line_lists_the_switch(monkeypatch):
    import backing_sound_status as S

    monkeypatch.delenv(sacc.SWITCH, raising=False)
    assert "SECTION_ARRANGEMENT=instruments (default)" in S.switches_line()
    monkeypatch.setenv(sacc.SWITCH, "0")
    assert "SECTION_ARRANGEMENT=0 (server)" in S.switches_line()


def test_the_plan_tag_names_the_arrangement():
    _s, _cl, _n, inst, _b = _take("pop")
    tag = sacc.take_plan_tag(inst[0])
    assert tag.startswith(f"+secarr{sacc.VERSION}+inst{ip.PLAN_VERSION}:")
    _s, _cl, _n, other, _b = _take("pop", seed=99)
    assert sacc.take_plan_tag(other[0]).startswith("+secarr") and sacc.take_plan_tag(None) == ""


@pytest.mark.parametrize("form", list(FORMS))
def test_the_same_song_always_plays_the_same_way(form):
    a = _take(form)
    b = _take(form)
    assert a[3][0] == b[3][0] and a[4] == b[4]
    pa = [(x.beat, x.notes, x.velocity) for _b, hits, _i, _l in _play_piano(a[0], a[1], a[4]) for x in hits]
    pb = [(x.beat, x.notes, x.velocity) for _b, hits, _i, _l in _play_piano(b[0], b[1], b[4]) for x in hits]
    assert pa == pb


# --- Piano -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("form", ["pop", "funk", "ballad", "bossa"])
def test_piano_comping_changes_between_verse_and_chorus_and_a_repeat_varies_its_structure(form):
    style, cl, _n, _inst, bars = _take(form)
    played = _play_piano(style, cl, bars)
    blocks = _blocks(bars)
    verse = next(b for b in blocks if b[0] == sa.VERSE and b[1] == 0)
    ch1 = next(b for b in blocks if b[0] == sa.CHORUS and b[1] == 0)
    ch2 = next(b for b in blocks if b[0] == sa.CHORUS and b[1] == 1)
    vp, cp = bars[verse[2][0]].piano, bars[ch1[2][0]].piano
    assert vp != cp and cp.density > vp.density and cp.full and not vp.full  # fuller, another colour and register
    if form == "pop":
        onsets = lambda blk: sum(len(played[i][1]) for i in blk[2]) / len(blk[2])  # noqa: E731
        assert onsets(ch1) > onsets(verse)  # a chorus plays more than its verse
    # The repeat: the same first phrase (idea and length), but not the same bars.
    assert played[ch1[2][0]][2] == played[ch2[2][0]][2] and played[ch1[2][0]][3] == played[ch2[2][0]][3]
    notes = lambda blk: [(x.beat, x.notes) for i in blk[2] for x in played[i][1]]  # noqa: E731
    assert notes(ch1) != notes(ch2)


@pytest.mark.parametrize("form", ["pop", "blues", "funk", "bossa"])
def test_under_a_solo_the_piano_plays_less_and_stays_under_the_soloist(form):
    style, cl, _n, _inst, bars = _take(form)
    played = _play_piano(style, cl, bars)
    solo = [i for i, b in enumerate(bars) if b.role == sa.SOLO]
    heads = [i for i, b in enumerate(bars) if b.role in (sa.VERSE, sa.CHORUS, ip.NEUTRAL, sacc.HEAD)]
    assert solo and heads
    count = lambda idx: sum(len(x.notes) for i in idx for x in played[i][1]) / len(idx)  # noqa: E731
    onsets = lambda idx: sum(len(played[i][1]) for i in idx) / len(idx)  # noqa: E731
    assert onsets(solo) < onsets(heads) and count(solo) < count(heads), form
    for i in solo:
        assert bars[i].piano.light and bars[i].piano.keep_ceiling
        for x in played[i][1]:
            assert x.kind != "figure"  # no fills over the soloist
            assert max(x.notes) <= pn.REGISTERS.get(style, pn._DEFAULT_REGISTER)[1] + 12


def test_without_a_plan_the_pianist_plays_exactly_as_before():
    """comp=None is today's pianist: the same notes as a pianist never given the argument."""
    style, cl, _n, _inst, _bars = _take("pop")
    a = pn.start(style, 7, has_guitar=False, level="Intermediate", chord_notes=ba.chord_notes, bass_note=ba.bass_note)
    b = pn.start(style, 7, has_guitar=False, level="Intermediate", chord_notes=ba.chord_notes, bass_note=ba.bass_note)
    for i, e in enumerate(cl):
        kw = dict(role=sa.section_role(e["section"]), quiet=False, bar_in_section=e["bar_in_section"],
                  section_bars=e["section_bars"], section_end=e["bar_in_section"] == e["section_bars"] - 1,
                  bar_index=i, pulses_per_bar=4)
        nxt = cl[i + 1]["chord"] if i + 1 < len(cl) else None
        assert a.bar([(0.0, 4.0, e["chord"])], nxt, **kw) == b.bar([(0.0, 4.0, e["chord"])], nxt, comp=None, **kw)


# --- Drums -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("form", list(FORMS))
def test_a_fill_leads_into_every_new_section_and_the_take_ends_clean(form):
    _style, _cl, _n, inst, bars = _take(form)
    blocks = _blocks(bars)
    for (role, _rep, idx), nxt in zip(blocks, blocks[1:] + [None]):
        last = bars[idx[-1]]
        if nxt is None:
            assert last.fill == "ending"
        elif nxt[0] != role:
            assert last.fill in ("small", "medium", "big"), (form, role, nxt[0])
        for i in idx[:-1]:
            assert bars[i].fill == ""


def test_fills_and_drum_textures_vary_by_section():
    _style, _cl, _n, _inst, bars = _take("pop")
    assert len({b.fill for b in bars if b.fill and b.fill != "ending"}) >= 2  # not the same fill every time
    base = {i: sa.bar_texture("Pop groove", p) for i, p in enumerate(sa.build_plan(_cl, _n))}
    adj = {i: sacc.adjust_texture(base[i], b) for i, b in enumerate(bars)}
    blocks = _blocks(bars)
    ch2 = next(b for b in blocks if b[0] == sa.CHORUS and b[1] == 1)
    ch1 = next(b for b in blocks if b[0] == sa.CHORUS and b[1] == 0)
    assert any(adj[i].open_hat_and4 for i in ch2[2]) and not any(adj[i].open_hat_and4 for i in ch1[2])
    solo = [i for i, b in enumerate(bars) if b.role == sa.SOLO]
    assert all(adj[i].ghosts is False for i in solo)
    for i in adj:  # the plan's touches never move the section's loudness (that stays the texture's)
        if base[i] is not None:
            assert adj[i].intensity == base[i].intensity


def test_the_songs_arc_spans_the_whole_take():
    _style, _cl, _n, _inst, bars = _take("pop")
    dyn = {}
    for b in bars:
        dyn.setdefault((b.role, b.repeat_index), []).append(b.dynamic)
    mean = {k: sum(v) / len(v) for k, v in dyn.items()}
    assert mean[(sa.INTRO, 0)] < mean[(sa.VERSE, 0)] < mean[(sa.CHORUS, 0)] < mean[(sa.CHORUS, 2)]
    assert mean[(sa.SOLO, 0)] < mean[(sa.CHORUS, 1)]
    assert all(0.85 <= b.dynamic <= 1.12 for b in bars)  # a few percent: the textures carry the energy


# --- Bass --------------------------------------------------------------------------------------------------------


def test_the_bass_develops_through_the_song():
    _style, _cl, _n, _inst, bars = _take("pop")
    grid = {"bass_beats": [0.0, 1.0, 2.0, 3.0]}
    v1 = next(b for b in bars if b.role == sa.VERSE and b.repeat_index == 0)
    ch2 = [b for b in bars if b.role == sa.CHORUS and b.repeat_index == 1]
    assert sacc.adjust_grid(grid, v1, 4)["bass_beats"] == [0.0, 1.0, 2.0]  # the first verse: a little thinner
    assert any(1.5 in sacc.adjust_grid(grid, b, 4)["bass_beats"] for b in ch2)  # a repeated chorus: a pushed note
    assert sacc.adjust_grid(grid, ch2[0], 3) is grid  # other meters keep their grid
    # Jazz: the tune's first section in two, the walk after it.
    _style, _cl, _n, _inst, jazz = _take("jazz")
    assert {b.bass for b in jazz if b.repeat_index == 0 and b.role == sacc.HEAD} == {"half"}
    assert all(b.bass == "" for b in jazz if b.repeat_index >= 1)
    tex = sacc.adjust_texture(None, jazz[0])
    assert tex is not None and tex.bass == "half"
    # Funk / Bossa write their own lines: the plan moves their density.
    for form in ("funk", "bossa"):
        _style, _cl, _n, _inst, fb = _take(form)
        dens = {b.role: b.bass_density for b in fb}
        assert dens[sa.CHORUS] > dens[sa.SOLO] and dens[sa.CHORUS] > 1.0


# --- Guitar ------------------------------------------------------------------------------------------------------


def test_the_rock_guitar_plays_each_sections_part():
    style = "Rock groove"
    cl, n = _events([("Intro", 4, "E5"), ("Verse 1", 8, ["E5", "G5"]), ("Chorus", 8, ["A5", "B5"]),
                     ("Verse 2", 8, ["E5", "G5"]), ("Chorus", 8, ["A5", "B5"]), ("Bridge", 8, ["C5", "D5"]),
                     ("Solo", 8, "E5"), ("Chorus", 8, ["A5", "B5"]), ("Outro", 4, "E5")])
    inst = ch.take_instrumentation((), cl, n, style=style, seed=11, extra_available=("electric_guitar",))
    assert inst[0].band_guitar == ip.ELECTRIC
    bars = sacc.build(inst[0], cl, n, style=style)
    parts = {(b.role, b.repeat_index): (b.guitar_part, b.guitar_level) for b in bars}
    assert parts[(sa.INTRO, 0)][0] == "arena" and parts[(sa.BRIDGE, 0)][0] == "arena"  # clean picking
    assert parts[(sa.CHORUS, 0)][0] == "chug" and parts[(sa.CHORUS, 1)][0] != "chug"  # a repeat changes its part
    assert parts[(sa.SOLO, 0)] == ("chug", 0.8)  # palm-muted, under the soloist
    assert parts[(sa.CHORUS, 2)][0] == "chug" and parts[(sa.CHORUS, 2)][1] > parts[(sa.VERSE, 0)][1]
    import backing_rock_guitar as rg

    assert {p for p, _l in parts.values() if p} <= set(rg.PARTS)
    # Without the guitar the winds' plan is the same (the guitar only picks the guitar's texture).
    plain = ch.take_instrumentation((), cl, n, style=style, seed=11)
    assert [(s.winds, s.wind_part) for s in plain[0].sections] == [(s.winds, s.wind_part) for s in inst[0].sections]


@pytest.mark.parametrize("texture", ["strum", "fingerpick", "arpeggio", "clean_arpeggio", "comp", "chug", "rest", "?"])
def test_every_guitar_texture_has_a_pattern_for_the_coming_packs(texture):
    for inst in ("acoustic_steel", "acoustic_nylon", "archtop_guitar", "electric_guitar"):
        p = sacc.guitar_texture_params(texture, inst)
        assert set(p) == {"pattern", "subdivision", "strings", "accents", "ring", "density"}
        assert 0.0 <= p["density"] <= 1.0


# --- The Horn section plays the same plan; the musician's room -----------------------------------------------------


@pytest.mark.parametrize("form", ["jazz", "funk", "ballad", "bossa", "blues"])
@pytest.mark.parametrize("horns", [("trumpet", "tenor"), ("trumpet", "tenor", "space=horn", "player=sax")])
def test_the_horn_section_reuses_the_takes_plan_with_an_identical_result(form, horns, monkeypatch):
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset(ALL))
    style, secs, loops = FORMS[form]
    cl, n = _events(secs, loops)
    inst = ch.take_instrumentation(horns, cl, n, style=style, seed=77)
    _p1, own = ch.render_setup(horns, cl, n, style=style, seed=77)
    _p2, shared = ch.render_setup(horns, cl, n, style=style, seed=77, instrumentation=inst)
    assert own.phrases == shared.phrases and own.winds == shared.winds and own.specs == shared.specs
    assert own.instrumentation == shared.instrumentation


def test_a_tenor_players_room_rides_into_the_takes_plan(monkeypatch):
    monkeypatch.setattr(ch, "available_winds", lambda: frozenset(ALL))
    style, secs, loops = FORMS["funk"]
    cl, n = _events(secs, loops)
    tenor = ch.take_instrumentation(("trumpet", "tenor", "space=horn", "player=sax"), cl, n, style=style, seed=5)
    plain = ch.take_instrumentation(("trumpet", "tenor"), cl, n, style=style, seed=5)
    for t, p in zip(tenor[0].sections, plain[0].sections):
        assert t.level_db < p.level_db  # quieter winds for a horn player
        if t.role in (sa.VERSE, sa.PRE) and t.winds:
            assert t.wind_part in (ip.FILL, ip.PAD, ip.RESPONSE)  # answers / pads, no line over the tune


def test_under_a_solo_the_winds_play_fewer_notes_than_in_the_heads():
    import backing_horn_arranger as A

    style, secs, loops = FORMS["funk"]
    cl, n = _events(secs, loops)
    bars_ = [A.ArrBar(index=i, start_sec=i * 2.0, beat_sec=0.5, chords=((e["chord"], 0.0, 4.0),),
                      bar_in_section=e["bar_in_section"], section_bars=e["section_bars"]) for i, e in enumerate(cl)]
    solo_n = head_n = 0
    solo_bars = sum(1 for e in cl if sa.section_role(e["section"]) == sa.SOLO)
    head_bars = sum(1 for e in cl if sa.section_role(e["section"]) in (sa.VERSE, sa.CHORUS))
    for seed in range(1, 9):
        arr = ch.build_arrangement(cl, n, style=style, seed=seed, trombone=True, available=ALL)
        notes = [x for ns in arr.write(bars_, swing=0.0, seed=seed).notes.values() for x in ns]
        for x in notes:
            role = sa.section_role(cl[min(len(cl) - 1, int(x.start_sec // 2.0))]["section"])
            solo_n += role == sa.SOLO
            head_n += role in (sa.VERSE, sa.CHORUS)
    assert solo_n / solo_bars < head_n / head_bars


# --- Renders (the shared machine's test slot must be free; skip with -k "not render") ------------------------------


def _render(form, bars=8, **env):
    style, secs, _loops = FORMS[form]
    cl, _n = _events(secs, 1)
    return ba.synthesize_chords_to_numpy(cl[:bars] if bars else cl, bpm=120, loops=1, sr=22050, style=style,
                                         song_title=f"secarr {form}", song_artist="test")[0]


@pytest.mark.parametrize("form", ["pop", "jazz"])
def test_render_switch_off_never_touches_the_plan_and_renders_as_before(form, monkeypatch):
    """With "0" the renderer reads no plan and passes no parameter: the same bytes as a render whose section module
    would fail if it were touched (so the bar is the pre-batch-2 bar)."""
    monkeypatch.setenv(sacc.SWITCH, "0")
    a = _render(form)

    def boom(*_a, **_k):
        raise AssertionError("the section plan was read with the switch off")

    monkeypatch.setattr(sacc, "build", boom)
    monkeypatch.setattr(sacc, "adjust_texture", boom)
    monkeypatch.setattr(sacc, "adjust_grid", boom)
    b = _render(form)
    assert a.tobytes() == b.tobytes()


@pytest.mark.parametrize("form", ["pop", "funk"])
def test_render_on_is_finite_different_and_its_cost_is_small(form, monkeypatch):
    monkeypatch.setenv(sacc.SWITCH, "0")
    t0 = time.perf_counter()
    off = _render(form)
    t_off = time.perf_counter() - t0
    monkeypatch.setenv(sacc.SWITCH, "1")
    t0 = time.perf_counter()
    on = _render(form)
    t_on = time.perf_counter() - t0
    assert np.all(np.isfinite(on)) and on.shape == off.shape and np.max(np.abs(on)) > 0.01
    assert on.tobytes() != off.tobytes()
    print(f"\n{form}: section arrangement render {t_on:.2f} s vs off {t_off:.2f} s ({100 * (t_on / t_off - 1):+.0f} %)")
    assert t_on < t_off * 1.5 + 1.0


# --- Batch 2A (2026-12-08): "instruments" plays the plan's guitars and winds only --------------------------------


@pytest.mark.parametrize("form", ["pop", "jazz", "blues"])
def test_instruments_mode_leaves_the_rhythm_section_exactly_as_off(form, monkeypatch):
    """With the plan's guitar and winds silenced, "instruments" renders the same bytes as "0": the piano comping, drum
    textures and fills, bass development and dynamic arc are untouched. Full mode ("1") is not (the test can tell)."""
    monkeypatch.setenv("MUSIC_ACOUSTIC_GUITARS", "0")
    monkeypatch.setenv("MUSIC_HORNS", "0")
    monkeypatch.setenv(sacc.SWITCH, "0")
    off = _render(form, bars=0)
    monkeypatch.setenv(sacc.SWITCH, "instruments")
    instruments = _render(form, bars=0)
    assert instruments.tobytes() == off.tobytes()
    monkeypatch.setenv(sacc.SWITCH, "1")
    full = _render(form, bars=0)
    assert full.shape == off.shape and not np.array_equal(full, off)


def test_instruments_mode_plays_the_plans_guitar(monkeypatch):
    monkeypatch.setenv(sacc.SWITCH, "instruments")
    monkeypatch.setenv("MUSIC_HORNS", "0")
    if not ba._ag.plays("acoustic_steel"):
        pytest.skip("the acoustic guitar pack is not on this machine")
    _render("pop", bars=0)
    assert ba.LAST_MIX_STATS.get("acoustic_guitar") == "acoustic_steel"
