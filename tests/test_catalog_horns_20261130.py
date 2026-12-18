"""A Catalog song's optional Horn section (backing_catalog_horns) and Style Jam's Horn section (2026-11-30).

The Jam Session Generator quintet's recorded trumpet + tenor sax, extended to Catalog songs (a Backing switch) and
Style Jam (a form control). Nothing here renders audio: planning, eligibility, take identity, the default-off call
shape and the Style Jam plumbing.
"""

from __future__ import annotations

import ast
import pathlib

import numpy as np
import pytest

import backing_catalog_horns as ch

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "streamlit_music_practice_app.py"


def _events(secs, loops=1):
    cyc = []
    for name, n, chord in secs:
        for i in range(n):
            cyc.append({"chord": chord, "section": name, "bar_in_section": i, "section_bars": n})
    return cyc * loops, len(cyc)


JAZZ_AABA = [("A1", 8, "Dm7"), ("B1", 8, "G7"), ("A2", 8, "Cmaj7"), ("B2", 8, "A7")]
BLUES_12 = [("Bars 1-4", 4, "F7"), ("Bars 5-8", 4, "Bb7"), ("Bars 9-12", 4, "C7")]
FUNK_SONG = [("Intro", 4, "Ebm7"), ("Main Groove", 8, "Ebm7"), ("Chorus", 4, "Ab7"), ("Solo", 8, "Ebm7"),
             ("Chorus", 4, "Ab7"), ("Outro", 4, "Ebm7")]
BALLAD_SONG = [("Intro", 4, "C"), ("Verse 1", 8, "Am"), ("Chorus 1", 8, "F"), ("Verse 2", 8, "Am"),
               ("Chorus 2", 8, "F"), ("Bridge", 8, "Dm"), ("Final Chorus", 8, "F"), ("Outro", 4, "C")]
BOSSA_SONG = [("Section A", 8, "Cm7"), ("Section B", 8, "Ebm7"), ("Head", 16, "Cm7"), ("Solo", 16, "Cm7"),
              ("Outro", 4, "Cm7")]
CASES = {
    "Jazz swing": (JAZZ_AABA, 2),
    "Blues groove": (BLUES_12, 4),
    "Funk groove": (FUNK_SONG, 1),
    "Ballad": (BALLAD_SONG, 1),
    "Bossa nova": (BOSSA_SONG, 1),
}


def _plan(style, seed=7):
    secs, loops = CASES[style]
    cl, n = _events(secs, loops)
    phrases = ch.phrases_for(cl, n)
    return phrases, ch.plan_textures(phrases, style, seed=seed)


# --- Eligibility -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("style", ["Jazz swing", "Blues groove", "Funk groove", "Ballad", "Bossa nova"])
def test_horn_grooves_in_4_4_are_offered_when_the_horns_can_play(style):
    assert ch.eligible(style, "4/4", playable=True)
    assert not ch.eligible(style, "4/4", playable=False)


@pytest.mark.parametrize("style", ["Jewish hora", "Reggae", "Auto", ""])  # Jewish groove / Klezmer: song arranger
def test_other_grooves_are_not_offered(style):
    assert not ch.eligible(style, "4/4", playable=True)


@pytest.mark.parametrize("style", ["Pop groove", "Rock groove", "Latin jazz", "Samba"])
def test_pop_rock_and_latin_grooves_are_offered_with_their_own_policy(style):
    # 2026-12-12 rebalance (owner): Pop / Rock selective accents and hooks, Latin tasteful rhythmic phrases.
    assert ch.eligible(style, "4/4", playable=True) and ch.policy(style) is not None


@pytest.mark.parametrize("meter", ["3/4", "6/8", "12/8", "5/4"])
def test_only_4_4_is_offered(meter):
    assert not ch.eligible("Jazz swing", meter, playable=True)


def test_a_pop_ballad_is_not_a_horn_song_but_a_jazz_ballad_is():
    assert not ch.eligible("Ballad", "4/4", genre="Pop", playable=True)
    assert not ch.eligible("Ballad", "4/4", genre="Rock", playable=True)
    assert ch.eligible("Ballad", "4/4", genre="Jazz", playable=True)
    # A Pop song the musician moved to a jazz groove: that groove is the musician's choice.
    assert ch.eligible("Jazz swing", "4/4", genre="Pop", playable=True)


def test_horns_need_the_switch_and_both_packs(monkeypatch):
    # BE2 batch 2: MUSIC_HORNS is on by default (backing_sound_defaults); a server turns it off with "0".
    monkeypatch.setenv("MUSIC_HORNS", "0")
    assert not ch.horns_playable()
    assert ch.horns_for_take(True, "Jazz swing", "4/4") == ()  # switch on, horns off on this server
    assert ch.horns_for_take(False, "Jazz swing", "4/4", playable=True) == ()
    assert ch.horns_for_take(True, "Jazz swing", "4/4", playable=True) == ("trumpet", "tenor")


def test_only_the_packs_that_exist_are_used():
    # Audit 2026-11-30: tenor_sax, trumpet and trombone packs exist; there is no alto or baritone sax.
    inst = ROOT / "assets" / "instruments"
    assert ch.HORN_SECTION == ("trumpet", "tenor")
    assert (inst / "trumpet").is_dir() and (inst / "tenor_sax").is_dir()


# --- Planning ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("style", list(CASES))
@pytest.mark.parametrize("seed", [0, 7, 123, 2026])
def test_the_horns_rest_and_never_play_on_and_on(style, seed):
    phrases, tex = _plan(style, seed)
    pol = ch.policy(style)
    assert ch.rest_share(phrases, tex) >= pol.min_rest - 1e-9
    assert ch.longest_run(tex) <= pol.max_run <= 3  # 2026-12-12: runs of up to three phrases, never on and on
    assert tex[0] == "rest"  # the rhythm section sets the song up
    assert any(t != "rest" for t in tex)  # ... and the horns do play


@pytest.mark.parametrize("seed", [0, 7, 123, 2026])
def test_each_style_plays_its_own_kind_of_part(seed):
    allowed = {
        "Jazz swing": {"rest", "solo_pad", "staggered", "pad", "response", "call", "riff"},
        "Blues groove": {"rest", "hits", "call", "riff", "response", "solo_pad"},
        "Funk groove": {"rest", "hits", "riff"},  # tight hits and figures: no held pads
        "Ballad": {"rest", "solo_pad", "staggered", "pad"},  # soft held backgrounds only
        "Bossa nova": {"rest", "solo_pad", "staggered", "pad", "response"},  # restrained: no riffs or shots
    }
    for style, ok in allowed.items():
        _phrases, tex = _plan(style, seed)
        assert set(tex) <= ok, (style, tex)
        assert "soli" not in tex and "feature" not in tex  # never a second lead over the tune


def test_blues_and_funk_use_hits_riffs_and_calls_across_seeds():
    seen = {"Blues groove": set(), "Funk groove": set()}
    for seed in range(12):
        for style in seen:
            seen[style] |= set(_plan(style, seed)[1])
    assert {"hits", "call", "riff"} <= seen["Blues groove"]
    assert {"hits", "riff"} <= seen["Funk groove"]


def test_sections_are_honoured():
    cl, n = _events(FUNK_SONG)
    phrases = ch.phrases_for(cl, n)
    groups = [p.group for p in phrases]
    assert groups == ["intro", "melody", "melody", "chorus", "solo", "solo", "chorus", "outro"]
    for seed in range(10):
        tex = ch.plan_textures(phrases, "Funk groove", seed=seed)
        assert tex[0] == "rest"  # a one-phrase intro is the rhythm section's
        solo = [t for p, t in zip(phrases, tex) if p.group == "solo"]
        assert solo.count("rest") >= 1  # room for the soloist
    arr = ch.build_arrangement(cl, n, style="Funk groove", seed=3)
    solo_bars = [b for b in arr.bars if 16 <= b.index < 24]
    assert {b.role for b in solo_bars} == {"solo_pass"}  # levelled as an answer behind a soloist
    assert all(b.horn_dynamic < 0 for b in solo_bars)  # and played softer


def test_a_short_take_plays_one_sparse_figure():
    cl, n = _events([("A", 4, "Dm7")], 1)
    assert ch.plan_textures(ch.phrases_for(cl, n), "Jazz swing") == ["response"]
    cl, n = _events([("Main", 4, "C7")], 2)
    assert ch.plan_textures(ch.phrases_for(cl, n), "Funk groove") == ["rest", "hits"]


def test_the_plan_is_stable_for_a_song_and_changes_with_the_seed():
    assert _plan("Jazz swing", 5) == _plan("Jazz swing", 5)
    assert any(_plan("Jazz swing", s)[1] != _plan("Jazz swing", 5)[1] for s in range(6, 16))


def test_every_bar_carries_its_phrases_texture():
    cl, n = _events(JAZZ_AABA, 2)
    arr = ch.build_arrangement(cl, n, style="Jazz swing", seed=1)
    assert len(arr.bars) == len(cl)
    planned = dict(arr.phrases)
    starts = sorted(planned)
    for b in arr.bars:
        first = max(s for s in starts if s <= b.index)
        assert b.horn_weights == {planned[first]: 1.0}
    assert arr.catalog_horns and arr.setups is False and arr.extra_lu == 0.0


def test_style_policies_set_ups_and_levels():
    assert ch.policy("Funk groove").setups and ch.policy("Blues groove").setups
    assert not ch.policy("Ballad").setups and not ch.policy("Bossa nova").setups
    assert ch.policy("Ballad").velocity < 0 and ch.policy("Bossa nova").velocity < 0
    # Short shots are set a little under a held phrase's target; the approved tables are not touched.
    assert ch.policy("Funk groove").extra_lu < 0 and ch.policy("Blues groove").extra_lu < 0


def test_render_setup_needs_horns_a_horn_groove_and_playable_packs(monkeypatch):
    cl, n = _events(JAZZ_AABA)
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: False)
    assert ch.render_setup(("trumpet", "tenor"), cl, n, style="Jazz swing") is None
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    assert ch.render_setup((), cl, n, style="Jazz swing") is None
    assert ch.render_setup(("trumpet", "tenor"), cl, n, style="Reggae") is None
    plan, arr = ch.render_setup(("trumpet", "tenor"), cl, n, style="Jazz swing")
    assert plan.plays("horns") and not plan.plays("keys") and plan.horns == ("trumpet", "tenor")
    assert plan.intensity == "Medium"
    assert arr.style == "Jazz swing"


# --- The arranger and the level tables ---------------------------------------------------------------------------


def test_the_arranger_sets_sections_up_unless_told_not_to():
    import inspect

    import backing_horn_arranger as A

    assert inspect.signature(A.arrange).parameters["setups"].default is True
    bars = [A.ArrBar(index=i, start_sec=i * 2.0, beat_sec=0.5, chords=(("C7", 0.0, 4.0),), bar_in_section=i % 4,
                     section_bars=4) for i in range(8)]
    w = {i: {"pad": 1.0} for i in range(8)}
    with_setups = A.arrange(bars, phrase_weights=w, seed=3)
    without = A.arrange(bars, phrase_weights=w, seed=3, setups=False)
    assert with_setups.phrases == without.phrases
    shots = [nt for nt in with_setups.notes["trumpet"] if nt.articulation == "staccato"]
    assert shots and not [nt for nt in without.notes["trumpet"] if nt.articulation == "staccato"]


def test_the_approved_horn_levels_are_unchanged():
    import backing_audio as ba

    assert ba.HORN_TARGET_LU == {
        ("head", "lead"): -6.5, ("head", "answer"): -9.5, ("head", "bed"): -9.5,
        ("solo", "lead"): -11.0, ("solo", "answer"): -12.5, ("solo", "bed"): -14.0,
        ("other", "lead"): -8.5, ("other", "answer"): -11.5, ("other", "bed"): -12.5,
    }
    assert ba.HORN_STYLE_OFFSET_LU == {"Ballad": -3.0, "Bossa nova": -1.5, "Latin jazz": -0.5}
    assert ba.HORN_INTENSITY_OFFSET_LU == {"Light": -1.0, "Medium": 0.0, "Heavy": 1.0}
    assert ba.HORN_CEILING_LU == -5.0
    assert ba.TWO_HORNS_BALANCE == 0.42 and {k: ba.TWO_HORN_TRIM[k] for k in ("trumpet", "tenor", "trombone")} == {
        "trumpet": 1.0, "tenor": 0.9, "trombone": 0.9}
    # A song's Horn section has its own, higher table (2026-12-12 rebalance, owner); the jams keep the one above.
    assert ba.horn_phrase_target_lu("", "riff", style="Funk groove", song=True) == ba.HORN_TARGET_LU_SONG[("other", "lead")]
    assert ba.horn_phrase_target_lu("head", "soli", style="", intensity="Heavy", extra_lu=5.0, song=True) == ba.HORN_CEILING_LU_SONG
    assert all(ba.HORN_TARGET_LU_SONG[k] > ba.HORN_TARGET_LU[k] for k in ba.HORN_TARGET_LU)
    # Without the song-only offset every target is what it was; with it, still never over the ceiling.
    assert ba.horn_phrase_target_lu("", "riff", style="Funk groove") == -8.5
    assert ba.horn_phrase_target_lu("head", "soli", style="Ballad") == -9.5
    assert ba.horn_phrase_target_lu("", "hits", style="Funk groove", extra_lu=-1.5) == -10.0
    assert ba.horn_phrase_target_lu("head", "soli", style="", intensity="Heavy", extra_lu=5.0) == ba.HORN_CEILING_LU
    assert ba.horn_phrase_target_lu("", "rest", extra_lu=-1.5) is None


# --- Off = exactly as before -------------------------------------------------------------------------------------


def test_off_calls_the_renderer_exactly_as_before(monkeypatch):
    import backing_audio as ba

    calls = []

    def fake(chords, **kw):
        calls.append(kw)
        return np.zeros(64), 44100

    monkeypatch.setattr(ba, "synthesize_chords_to_numpy", fake)
    ba.generate_backing_track(["C7"], bpm=120, style="Jazz swing")
    ba.generate_backing_track(["C7"], bpm=120, style="Jazz swing", horns=())
    ba.generate_backing_track(["C7"], bpm=120, style="Jazz swing", horns=None)
    assert all("horns" not in kw for kw in calls)
    ba.generate_backing_track(["C7"], bpm=120, style="Jazz swing", horns=["trumpet", "tenor"])
    assert calls[-1]["horns"] == ("trumpet", "tenor")


def test_the_horn_stage_is_untouched_without_horns():
    import backing_audio as ba

    assert ba._horn_background(None, [], 2.0, 0.5, 4, 44100, 100, 0.1) is None
    src = (ROOT / "backing_audio.py").read_text(encoding="utf-8")
    # The song path only runs with horns and no jam plan; the jam path passes its own plan and arrangement plan.
    assert "_horn_plan, _horn_arr = plan, arr_plan\n    if horns and plan is None and pulses_per_bar == 4:" in src
    # 2026-11-30 revision: a song's horns write their own phrases (backing_catalog_horn_lines); the jam path calls the
    # quintet's arranger exactly as before 25a98a47 (no setups argument: its default).
    assert '_catalog = bool(getattr(arrangement, "catalog_horns", False)) and hasattr(arrangement, "write")' in src
    assert ("arr = _arr.arrange(bars, top=top, bottom=bottom, intensity=plan.intensity, mood=plan.mood, level=plan.level,\n"
            "                           phrase_weights=weights, phrase_dynamics=(dynamics if arrangement is not None else None),\n"
            "                           swing=swing_at, seed=_seed)") in src


def _arrangement_tag_fn():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_backing_arrangement_tag")
    ns = {"_BACKING_RENDERER_TAG": "arr_v5", "_backing_strings_on": lambda: True, "_backing_instruments_spec": lambda: ""}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(APP), "exec"), ns)
    return ns["_backing_arrangement_tag"]


def test_the_take_tag_is_unchanged_off_and_changes_on():
    from backing_audio import drum_renderer_tag
    from backing_bass_voice import bass_renderer_tag
    from backing_loudness import loudness_renderer_tag
    from backing_pianist import piano_renderer_tag
    from backing_rock_guitar import guitar_renderer_tag

    tag = _arrangement_tag_fn()
    before = ("arr_v5" + drum_renderer_tag() + piano_renderer_tag() + bass_renderer_tag() + guitar_renderer_tag()
              + loudness_renderer_tag() + "+strings")
    assert tag(True) == before
    assert tag(True, None, ()) == before
    on = tag(True, None, ("trumpet", "tenor"))
    assert on != before and on.startswith(before) and on.endswith(ch.take_tag(("trumpet", "tenor")))
    assert ch.take_tag(()) == "" and ch.take_tag(("tenor",)) == ""
    # Backing instruments (2026-12-12): every instrument on Auto adds nothing; a customised band is its own take.
    import backing_instruments as _bi

    assert tag(True, None, (), "") == before
    assert tag(True, None, (), "off:alto") == before + _bi.tag("off:alto") != before
    # Version 2 (2026-11-30): the phrases are written as horn-section phrases; a take made before is not replayed.
    # Version 3 (BE2 batch 2, 2026-12-07): who plays each section comes from the song's instrumentation plan.
    # Version 4 (2026-12-12): the owner's rebalance (denser policies, the wind player's room, Latin / Pop / Rock).
    assert ch.CATALOG_HORNS_VERSION == 4
    assert f"+cathorns{ch.CATALOG_HORNS_VERSION}" in ch.take_tag(("trumpet", "tenor"))


def test_the_app_passes_horns_only_when_they_play():
    src = APP.read_text(encoding="utf-8")
    assert '**({"horns": _backing_catalog_horns} if _backing_catalog_horns else {}),' in src
    assert '**({"horns": tuple(snap.get("horns"))} if snap.get("horns") else {}),' in src
    assert src.count('_backing_arrangement_tag(bool(snap.get("strings")), snap.get("performance"), '
                     'tuple(snap.get("horns") or ()), str(snap.get("instruments") or ""))') == 2
    assert "_backing_arrangement_tag(performance=_backing_performance, horns=_backing_catalog_horns)" in src
    # BE2 batch 2: offered for every song source (Catalog, Custom, Composition); not a jam, not a Karaoke Set.
    assert 'if str(card_kind or "") not in ("song", "custom", "composition"):' in src
    # 2026-12-12: the per-song Backing instruments block replaced the Horn section switch (its winds rows).
    assert "_render_backing_instruments_block(song_title=" in src


def test_the_choice_lasts_for_one_song_visit():
    # BE2 batch 2 (user 2026-12-07): on by default; switching it off lasts for this song visit.
    s: dict = {}
    assert ch.DEFAULT_ON and ch.choice_on(s, "pk::Jazz\x1fFly Me")
    ch.set_choice(s, "pk::Jazz\x1fFly Me", False)
    assert not ch.choice_on(s, "pk::Jazz\x1fFly Me")
    assert ch.choice_on(s, "pk::Jazz\x1fAll of Me")  # a new song starts with the horns on
    ch.set_choice(s, "pk::Jazz\x1fFly Me", True)
    assert ch.choice_on(s, "pk::Jazz\x1fFly Me")


# --- Style Jam ---------------------------------------------------------------------------------------------------


def test_style_jam_has_a_horn_section_control_and_the_generator_form_is_unchanged():
    from jam_control_ownership import CONTROL_KEYS, _control_options
    from jam_generation_form import FORM_KEYS

    assert FORM_KEYS["style_jam"]["horns"] == "improv_style_form_horns"
    assert CONTROL_KEYS["style_jam"]["horns"] == "improv_style_horns"
    assert FORM_KEYS["jam_session_generator"] == {
        "style": "improv_jam_form_style", "key": "improv_jam_form_key", "level": "improv_jam_form_difficulty",
        "bpm": "improv_jam_form_bpm", "mood": "improv_jam_form_mood", "intensity": "improv_jam_form_intensity",
        "ensemble": "improv_jam_form_ensemble",
    }
    assert "horns" not in CONTROL_KEYS["jam_session_generator"]
    assert _control_options()["horns"] == ("Off", "On")


def test_style_jam_horn_choice_maps_to_the_quintet(monkeypatch):
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    assert ch.style_jam_ensemble("On", "Jazz Swing") == "Jazz quintet"
    assert ch.style_jam_ensemble("On") == "Jazz quintet"
    assert ch.style_jam_ensemble("Off", "Jazz Swing") == ""
    assert ch.style_jam_ensemble("On", "Pop") == "" and ch.style_jam_ensemble("On", "Rock") == ""
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: False)
    assert ch.style_jam_ensemble("On", "Jazz Swing") == ""
    assert ch.style_jam_choice_for_ensemble("Jazz quintet") == "On"
    assert ch.style_jam_choice_for_ensemble("") == "Off" and ch.style_jam_choice_for_ensemble("Jazz trio") == "Off"


def test_style_jam_horn_styles_play_horn_grooves():
    from songs.playback_defaults import normalize_groove_label

    for style in ch.STYLE_JAM_HORN_STYLES:
        assert normalize_groove_label(style) in ch.HORN_STYLES, style


def _live(owner_flag: str, **kw) -> dict:
    s = {owner_flag: True}
    s.update(kw)
    return s


def test_style_jams_horn_section_reaches_its_performance_settings(monkeypatch):
    from generated_workflow_artifact import owner_jam_performance_settings

    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    on = _live("_improv_style_key_mounted_this_run", improv_style_horns="On", improv_groove="Medium",
               improv_difficulty="Intermediate")
    off = dict(on, improv_style_horns="Off")
    assert owner_jam_performance_settings(on, "style_jam")["ensemble"] == "Jazz quintet"
    assert owner_jam_performance_settings(off, "style_jam")["ensemble"] == ""
    # BE2 batch 2: no choice made yet = the default On.
    assert owner_jam_performance_settings({k: v for k, v in on.items() if k != "improv_style_horns"},
                                          "style_jam")["ensemble"] == "Jazz quintet"
    # The Generator is unchanged: its own Ensemble control, never Style Jam's horns.
    gen = _live("_improv_jam_key_mounted_this_run", improv_ensemble="Jazz trio", improv_style_horns="On")
    assert owner_jam_performance_settings(gen, "jam_session_generator")["ensemble"] == "Jazz trio"


def test_a_jams_record_may_name_only_its_own_kind_of_band():
    from generated_workflow_artifact import _owner_ensemble

    assert _owner_ensemble("jam_session_generator", "Rock trio") == "Rock trio"
    assert _owner_ensemble("style_jam", "Jazz quintet") == "Jazz quintet"
    assert _owner_ensemble("style_jam", "Rock trio") == ""
    assert _owner_ensemble("style_jam", "") == ""


def test_style_jam_record_values_carry_the_horn_choice():
    from types import SimpleNamespace

    from jam_control_ownership import GENERATOR, STYLE_JAM, record_control_values

    blob = SimpleNamespace(style="Jazz Swing", mood="Mellow", play_level="Intermediate", play_intensity="Medium",
                           groove="", ensemble="Jazz quintet", tempo_bpm=120)
    assert record_control_values(blob, STYLE_JAM)["horns"] == "On"
    assert record_control_values(SimpleNamespace(**{**blob.__dict__, "ensemble": ""}), STYLE_JAM)["horns"] == "Off"
    gen = record_control_values(SimpleNamespace(**{**blob.__dict__, "ensemble": "Jazz trio"}), GENERATOR)
    assert "horns" not in gen and gen["ensemble"] == "Jazz trio"


def test_the_quintet_plan_for_a_style_jam_plays_the_approved_horns(monkeypatch):
    import backing_performance_plan as bpp

    monkeypatch.setattr(bpp, "_horns_playable", lambda names=("tenor",): True)
    plan = bpp.resolve_performance_plan(style="Jazz swing", mood="Mellow", intensity="Medium",
                                        level="Intermediate", ensemble="Jazz quintet")
    assert plan.plays("horns") and plan.horns == ("trumpet", "tenor")
    plain = bpp.resolve_performance_plan(style="Jazz swing", mood="Mellow", intensity="Medium",
                                         level="Intermediate", ensemble="")
    assert not plain.plays("horns") and plain.tag() != plan.tag()


def test_generate_adopts_style_jams_horn_choice(monkeypatch):
    from jam_generation_form import FORM_KEYS
    from music_workflow_pending_generated_progression import (
        STYLE_JAM_GENERATED_SETTINGS_KEY,
        consume_pending_generated_progression,
    )

    sj = FORM_KEYS["style_jam"]
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)

    def press(style: str, horns: str) -> dict:
        s = {
            "improv_entry_mode": "Style Jam Mode", sj["style"]: style, sj["key"]: "Bb", sj["level"]: "Intermediate",
            sj["mood"]: "Mellow", sj["bpm"]: 132, sj["intensity"]: "Medium", sj["horns"]: horns,
        }
        from improvisation_intelligence_ui import _queue_style_jam_generation_intent

        _queue_style_jam_generation_intent(s)
        consume_pending_generated_progression(s)
        return s

    s = press("Jazz Swing", "On")
    assert s[STYLE_JAM_GENERATED_SETTINGS_KEY]["horns"] == "On" and s["improv_style_horns"] == "On"
    s = press("Pop", "On")  # a style without a horn section: generated without one
    assert s[STYLE_JAM_GENERATED_SETTINGS_KEY]["horns"] == "Off" and s["improv_style_horns"] == "Off"
    s = press("Jazz Swing", "Off")
    assert s[STYLE_JAM_GENERATED_SETTINGS_KEY]["horns"] == "Off"


# --- What the phrases that play play (2026-11-30 revision: backing_catalog_horn_lines) -------------------------------
#
# Listening review: "the horns play isolated notes and disappear". The same phrases play and rest as before (and keep
# their level class); what they play is now horn-section writing. Pure note lists: nothing renders.

import backing_catalog_horn_lines as hl  # noqa: E402

BPM_BEAT = 0.5  # 120 BPM
FIG_STYLES = list(CASES)


def _bars(events):
    import backing_horn_arranger as A

    return [A.ArrBar(index=i, start_sec=i * 4 * BPM_BEAT, beat_sec=BPM_BEAT, chords=((e["chord"], 0.0, 4.0),),
                     bar_in_section=e["bar_in_section"], section_bars=e["section_bars"]) for i, e in enumerate(events)]


def _written(style, seed=7, trombone=True):
    s, lp = CASES[style]
    cl, n = _events(s, lp)
    arr = ch.build_arrangement(cl, n, style=style, seed=seed, trombone=trombone)
    swing = 0.5 if style in ("Bossa nova", "Funk groove") else 0.62
    return cl, arr, arr.write(_bars(cl), swing=swing, seed=seed)


def _in_bars(notes, first, n_bars):
    a, e = first * 4 * BPM_BEAT - 0.05, (first + n_bars) * 4 * BPM_BEAT - 0.05
    return [x for ns in notes.values() for x in ns if a <= x.start_sec < e]


@pytest.mark.parametrize("style", FIG_STYLES)
@pytest.mark.parametrize("seed", [0, 7, 123, 2026])
def test_every_phrase_that_plays_plays_a_phrase_not_a_note(style, seed):
    _cl, arr, w = _written(style, seed)
    spec = {s.first: s for s in arr.specs}
    played = 0
    for (first, tex), (_f, count) in zip(w.phrases, w.counts):
        if tex == "rest":
            assert count == 0
            continue
        played += 1
        notes = _in_bars(w.notes, first, spec[first].n_bars)
        assert len(notes) >= 4, (style, seed, first, spec[first].figure)
        assert len({x.midi for x in notes}) >= 3, (style, seed, first, spec[first].figure)  # a line, not one pitch
    assert played


@pytest.mark.parametrize("style", FIG_STYLES)
def test_rests_are_left_alone_and_the_same_phrases_play_as_before(style):
    _cl, arr, w = _written(style, 11)
    textures = [t for _b, t in arr.phrases]
    assert [f.name == "rest" for _b, f in arr.figures] == [t == "rest" for t in textures]
    # The plan's rest / play choices are seeded as in version 1: the horns are not more present than before.
    assert ch.PLAN_VERSION == 1
    assert any(t == "rest" for t in textures)
    spec = {s.first: s for s in arr.specs}
    playing = [(s.first, s.first + s.n_bars) for s in arr.specs if s.texture != "rest"]
    for x in (x for ns in w.notes.values() for x in ns):
        bar = (x.start_sec + 0.05) / (4 * BPM_BEAT)
        inside = any(a <= bar < e for a, e in playing)
        # Outside a playing phrase only a pickup: the last beats before a phrase that starts with one.
        pickup = any(spec[a].figure.pickup and a - 0.5 - 1e-6 <= bar < a for a, _e in playing)
        assert inside or pickup, (style, bar)


def _strong_ok(x, events, beat=BPM_BEAT):
    """A note on a beat or held a beat or more is a chord tone / safe tension of its chord (an anticipation on the
    last off-beat of a bar may take the next bar's chord)."""
    bar_sec = 4 * beat
    bi = int((x.start_sec + 0.05) // bar_sec)
    pos = (x.start_sec - bi * bar_sec) / beat
    on_beat = abs(pos - round(pos)) < 0.06
    if not (on_beat or x.dur_sec >= 0.7 * beat) or bi >= len(events):
        return True
    chords = [events[bi]["chord"]] + ([events[bi + 1]["chord"]] if pos > 3.4 and bi + 1 < len(events) else [])
    return any(x.midi % 12 in hl.chord_info(c).strong for c in chords)


@pytest.mark.parametrize("style", FIG_STYLES)
@pytest.mark.parametrize("seed", [0, 7, 123])
def test_notes_on_the_beat_are_chord_tones_and_passing_notes_pass(style, seed):
    cl, arr, w = _written(style, seed)
    playing = [(s.first, s.first + s.n_bars) for s in arr.specs if s.texture != "rest"]
    for h, ns in w.notes.items():
        for x in ns:
            bar = (x.start_sec + 0.05) / (4 * BPM_BEAT)
            if not any(a <= bar < e for a, e in playing):
                continue  # a pickup: approach notes stepping into the phrase
            assert _strong_ok(x, cl), (style, seed, h, round(bar, 2), x.midi)


def test_chord_tones_and_scales():
    c7 = hl.chord_info("C7")
    assert {0, 4, 7, 10} <= c7.strong and set(c7.guides) == {4, 10} and 5 in c7.scale and 11 not in c7.scale
    m7b5 = hl.chord_info("Dm7b5")
    assert {2, 5, 8, 0} <= m7b5.strong and 9 not in m7b5.scale  # locrian: Ab, not A
    alt = hl.chord_info("G7#5")
    assert 3 in alt.strong and 2 not in alt.scale  # the written #5; the natural 5th is not a passing note
    assert hl.chord_info("") is None


@pytest.mark.parametrize("style", FIG_STYLES)
def test_the_parts_are_harmonised_below_the_lead(style):
    pairs, good = 0, 0
    for seed in (0, 7, 123, 2026):
        _cl, _arr, w = _written(style, seed)
        for up, lo in (("trumpet", "tenor"), ("tenor", "trombone")):
            for x in w.notes.get(lo, ()):
                for u in w.notes.get(up, ()):
                    if abs(u.start_sec - x.start_sec) < 0.03:
                        d = u.midi - x.midi
                        pairs += 1
                        assert d >= 3 and d != 13, (style, seed, up, lo, u.midi, x.midi)  # under it, never a 2nd / b9
                        good += d in (3, 4, 5, 6, 7, 8, 9, 15, 16)
    assert pairs >= 8 and good / pairs >= 0.8, (style, pairs, good)


@pytest.mark.parametrize("style", FIG_STYLES)
def test_registers(style):
    lo_hi = {"trumpet": (59, 79), "tenor": (48, 74), "trombone": (44, 65)}
    for seed in (0, 7, 123):
        _cl, _arr, w = _written(style, seed)
        for h, ns in w.notes.items():
            for x in ns:
                assert lo_hi[h][0] <= x.midi <= lo_hi[h][1], (style, h, x.midi)
        if style in hl.SOFT_STYLES:
            assert all(x.midi <= 76 for x in w.notes.get("trumpet", ()))  # the trumpet's warm middle


def test_pickups_lead_into_a_new_section_after_a_rest():
    seen = 0
    for style in ("Jazz swing", "Blues groove", "Funk groove", "Bossa nova"):
        phrases = ch.phrases_for(*_events(*CASES[style]))
        by_first = {p.first_bar: (k, p) for k, p in enumerate(phrases)}
        for seed in range(8):
            _cl, arr, w = _written(style, seed)
            textures = [t for _b, t in arr.phrases]
            for (first, fig), (env, _t) in zip(arr.figures, w.envelope):
                if not fig.pickup:
                    continue
                k, ph = by_first[first]
                assert ph.first_in_block and textures[k - 1] == "rest", (style, seed, first)
                t0 = first * 4 * BPM_BEAT
                before = [x for ns in w.notes.values() for x in ns if t0 - 2 * BPM_BEAT - 0.05 <= x.start_sec < t0 - 0.05]
                assert before, (style, seed, first)  # notes in the last beats of the bar before it
                assert first - 0.5 < env < first  # levelled with the phrase it leads into
                seen += 1
    assert seen
    for seed in range(8):  # a Ballad never: its pads swell in
        assert not any(f.pickup for _b, f in _written("Ballad", seed)[1].figures)


def test_a_riff_moves_with_the_changes():
    import backing_horn_arranger as A

    events = [{"chord": c, "section": "Chorus", "bar_in_section": i, "section_bars": 4}
              for i, c in enumerate(["F7", "F7", "Bb7", "F7"])]
    bars = [A.ArrBar(index=i, start_sec=i * 2.0, beat_sec=0.5, chords=((e["chord"], 0.0, 4.0),), bar_in_section=i,
                     section_bars=4) for i, e in enumerate(events)]
    spec = hl.PhraseSpec(first=0, n_bars=4, texture="riff", figure=hl.Figure("riff", parts=2))
    w = hl.write(bars, [spec], style="Blues groove", swing=0.62, seed=3)
    tr = w.notes["trumpet"]

    def in_bar(b):
        return [x for x in tr if b * 2.0 - 0.05 <= x.start_sec < (b + 1) * 2.0 - 0.05]

    one, three = in_bar(0), in_bar(2)
    assert len(one) == len(three) >= 3  # the same riff again two bars later ...
    assert [round(x.start_sec, 1) for x in one] == [round(x.start_sec - 4.0, 1) for x in three]  # ... same rhythm
    assert [x.midi for x in one] != [x.midi for x in three]  # ... re-voiced for Bb7
    assert all(_strong_ok(x, events) for x in one + three)
    assert in_bar(3) and not in_bar(1)  # developed in its last bar, space in between
    assert w.notes["tenor"] and all(_strong_ok(x, events) for x in w.notes["tenor"])


def test_revoice_keeps_the_shape_and_takes_the_new_chords_tones():
    cell = ((0, .5), (0.5, .5), (1, 1), (2.5, .5), (3, 1))
    f7 = hl.line(cell, lambda pb: "F7", 62, 79, 70, "up", span=3.0)
    bb7 = hl.revoice(f7, cell, lambda pb: "F7", lambda pb: "Bb7", f7[0], 62, 79)
    assert None not in bb7 and bb7 != f7
    for (o, ln), p in zip(cell, bb7):
        if hl.is_strong(o, ln):
            assert p % 12 in hl.chord_info("Bb7").strong
    # The contour (up / down between notes) is kept, within a step or two.
    assert sum((b - a > 0) == (d - c > 0) for a, b, c, d in zip(f7, f7[1:], bb7, bb7[1:])) >= len(cell) - 2


def test_each_style_has_its_own_vocabulary():
    names = {s: set() for s in FIG_STYLES}
    for style in FIG_STYLES:
        for seed in range(12):
            names[style] |= {f.name for _b, f in _written(style, seed)[1].figures}
    assert names["Ballad"] <= {"rest", "moving_pad"}
    assert names["Funk groove"] <= {"rest", "stabs", "riff"}  # tight figures, no lines or pads
    assert names["Bossa nova"] <= {"rest", "line", "solo_line", "line_answer", "answer", "answer_solo", "ending"}
    assert {"line", "answer"} <= names["Bossa nova"]
    assert {"stabs", "riff", "call_response"} <= names["Blues groove"]
    assert "stabs" not in names["Jazz swing"] and {"line", "ending"} <= names["Jazz swing"]


def test_under_a_solo_the_horns_only_answer():
    for style in FIG_STYLES:
        phrases = ch.phrases_for(*_events(*CASES[style]))
        for seed in range(10):
            arr = _written(style, seed)[1]
            for ph, (_b, fig) in zip(phrases, arr.figures):
                if ph.group == ch.SOLO:
                    assert fig.name in ("rest", "answer_solo", "trade", "stabs", "moving_pad"), (style, seed, fig)
                    assert fig.parts <= 2 and not fig.pickup


def test_the_horns_take_no_more_bars_than_the_plan_allows():
    # The share of bars with horn notes (a pickup's bar counted) stays within the style's play share: the plan's
    # rests are where they were.
    for style in FIG_STYLES:
        pol = ch.policy(style)
        for seed in (0, 7, 123, 2026):
            cl, arr, w = _written(style, seed)
            bar_sec = 4 * BPM_BEAT
            used = {int((x.start_sec + 0.05) // bar_sec) for ns in w.notes.values() for x in ns}
            pickups = sum(1 for _b, f in arr.figures if f.pickup)
            assert len(used) <= (1 - pol.min_rest) * len(cl) + pickups + 1e-9, (style, seed, len(used), len(cl))


def test_the_trombone_plays_a_third_part_only_where_it_belongs():
    for style in FIG_STYLES:
        for seed in range(6):
            _cl, arr, w = _written(style, seed, trombone=True)
            if style not in ch.TROMBONE_STYLES:
                assert "trombone" not in w.notes and not arr.trombone
                assert all(f.parts < 3 for _b, f in arr.figures)
                continue
            three = [(s.first, s.n_bars) for s in arr.specs if s.figure.parts == 3]
            for x in w.notes.get("trombone", []):
                bar = (x.start_sec + 0.05) / (4 * BPM_BEAT)
                assert any(a - 0.5 <= bar < a + n for a, n in three), (style, seed, bar)  # ensemble / harmonised only
                assert hl.TROMBONE_RANGE[0] <= x.midi <= hl.TROMBONE_RANGE[1]
            _cl, arr2, w2 = _written(style, seed, trombone=False)
            assert "trombone" not in w2.notes and all(f.parts < 3 for _b, f in arr2.figures)
            assert [f.name for _b, f in arr2.figures] == [f.name for _b, f in arr.figures]  # same figures, two parts


def test_the_trombone_needs_its_pack(monkeypatch):
    # The phrase planner of the recoverable checkpoint (SONG_ARRANGER off); the song arranger seats its band itself.
    monkeypatch.setattr(ch, "SONG_ARRANGER", False)
    cl, n = _events(JAZZ_AABA)
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: tuple(names) != (ch.TROMBONE,))
    _plan, arr = ch.render_setup(("trumpet", "tenor"), cl, n, style="Jazz swing")
    assert not arr.trombone and f"+cathorns{ch.CATALOG_HORNS_VERSION}+" in ch.take_tag(("trumpet", "tenor"))
    monkeypatch.setattr(ch, "horns_playable", lambda names=ch.HORN_SECTION: True)
    _plan, arr = ch.render_setup(("trumpet", "tenor"), cl, n, style="Jazz swing")
    assert arr.trombone and f"+cathorns{ch.CATALOG_HORNS_VERSION}tb+" in ch.take_tag(("trumpet", "tenor"))
    _plan, arr = ch.render_setup(("trumpet", "tenor"), *_events(BOSSA_SONG), style="Bossa nova")
    assert not arr.trombone  # a Bossa keeps two horns


def test_the_trombone_pack_covers_the_third_parts_register():
    import json

    import backing_horns as bh

    m = json.loads((bh.horn("trombone").pack / "manifest.json").read_text(encoding="utf-8"))
    keys = [z["key"] for z in m["zones"]]
    stac = [z["key"] for z in m["articulations"]["staccato"]]
    lo, hi, _c = hl.TROMBONE_RANGE
    assert bh.horn("trombone").low <= lo and hi <= bh.horn("trombone").high
    for midi in range(lo, hi + 1):  # every note of the part within two semitones of a recording, both articulations
        assert min(abs(k - midi) for k in keys) <= 2 and min(abs(k - midi) for k in stac) <= 2
    assert {len(z["layers"]) for z in m["zones"]} == {2}  # two dynamics


def test_the_envelope_starts_a_phrase_with_its_pickup_and_keeps_the_level_classes():
    src = (ROOT / "backing_audio.py").read_text(encoding="utf-8")
    assert "_role_bar = int(first) if first == int(first) else int(first) + 1" in src
    _cl, _arr, w = _written("Blues groove", 3)
    assert all(isinstance(b, int) for b, _t in w.phrases)  # what the stats report: the plan's own bars
    assert [t for _b, t in w.envelope] == [t for _b, t in w.phrases]  # the same level classes, phrase by phrase


def test_the_written_horns_are_deterministic():
    a = _written("Jazz swing", 5)[2]
    b = _written("Jazz swing", 5)[2]
    assert a.notes == b.notes and a.figures == b.figures


def test_the_jam_session_generators_horns_are_unchanged():
    """The Generator's quintet (backing_horn_arranger.arrange) writes exactly what it wrote before this revision."""
    import hashlib

    import backing_horn_arranger as A

    chords = ["Dm7", "G7", "Cmaj7", "A7", "Dm7", "G7", "Em7b5", "A7", "Fmaj7", "Fm6", "Em7", "A7", "Dm7", "G7", "C6",
              "Dm7 G7"]
    bars = [A.ArrBar(index=i, start_sec=i * 2.4, beat_sec=0.6, chords=((c, 0.0, 4.0),), bar_in_section=i % 8,
                     section_bars=8) for i, c in enumerate(chords)]

    def digest(arr):
        return hashlib.sha256(repr(
            [(k, [(round(n.start_sec, 6), round(n.dur_sec, 6), n.midi, round(n.velocity, 6), n.articulation,
                   round(n.swell, 3)) for n in v]) for k, v in sorted(arr.notes.items())] + [arr.phrases]
        ).encode()).hexdigest()[:16]

    plain = A.arrange(bars, intensity="Medium", mood="Mellow", swing=0.62, seed=11)
    weights = {i: ({"pad": 1.0} if i < 8 else {"call": 1.0, "riff": 1.0}) for i in range(16)}
    planned = A.arrange(bars, intensity="Heavy", swing=0.62, seed=5, phrase_weights=weights,
                        phrase_dynamics={0: -0.05, 4: 0.0, 8: 0.03, 12: 0.0})
    # Digests taken at checkpoint/horns-e620e97e (this revision does not change the arranger).
    assert (digest(plain), digest(planned)) == ("4cfa94167d435df9", "4f9e711f34efdb6c")
