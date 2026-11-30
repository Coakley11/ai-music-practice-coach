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


@pytest.mark.parametrize("style", ["Pop groove", "Rock groove", "Jewish groove", "Klezmer groove", "Auto", ""])
def test_other_grooves_are_not_offered(style):
    assert not ch.eligible(style, "4/4", playable=True)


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
    monkeypatch.delenv("MUSIC_HORNS", raising=False)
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
    assert ch.longest_run(tex) <= pol.max_run <= 2  # never two choruses' worth of continuous playing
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
    assert ch.render_setup(("trumpet", "tenor"), cl, n, style="Pop groove") is None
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
    assert ba.TWO_HORNS_BALANCE == 0.42 and ba.TWO_HORN_TRIM == {"trumpet": 1.0, "tenor": 0.9, "trombone": 0.9}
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
    assert '_extra = {"setups": bool(getattr(arrangement, "setups", True))} if _catalog else {}' in src


def _arrangement_tag_fn():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_backing_arrangement_tag")
    ns = {"_BACKING_RENDERER_TAG": "arr_v5", "_backing_strings_on": lambda: True}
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
    assert "+cathorns1" in ch.take_tag(("trumpet", "tenor"))


def test_the_app_passes_horns_only_when_they_play():
    src = APP.read_text(encoding="utf-8")
    assert '**({"horns": _backing_catalog_horns} if _backing_catalog_horns else {}),' in src
    assert '**({"horns": tuple(snap.get("horns"))} if snap.get("horns") else {}),' in src
    assert src.count('_backing_arrangement_tag(bool(snap.get("strings")), snap.get("performance"), '
                     'tuple(snap.get("horns") or ()))') == 2
    assert "_backing_arrangement_tag(performance=_backing_performance, horns=_backing_catalog_horns)" in src
    # The switch is offered on the Backing page for a Catalog song only (not a jam, not a Karaoke Set).
    assert 'if str(card_kind or "") != "song":' in src
    assert "_render_backing_horn_section_toggle(sync_id=" in src


def test_the_choice_lasts_for_one_song_visit():
    s: dict = {}
    assert not ch.choice_on(s, "pk::Jazz\x1fFly Me")
    ch.set_choice(s, "pk::Jazz\x1fFly Me", True)
    assert ch.choice_on(s, "pk::Jazz\x1fFly Me")
    assert not ch.choice_on(s, "pk::Jazz\x1fAll of Me")  # a new song starts with the horns off
    ch.set_choice(s, "pk::Jazz\x1fFly Me", False)
    assert not ch.choice_on(s, "pk::Jazz\x1fFly Me")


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
    assert owner_jam_performance_settings({k: v for k, v in on.items() if k != "improv_style_horns"},
                                          "style_jam")["ensemble"] == ""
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
