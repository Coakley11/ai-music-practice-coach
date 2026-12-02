"""The groove a jam card names is the groove of the audio (user, 2026-11-27: "I select Rock, it sounds like Ballad",
"it sounds like Rock but says Ballad")."""

from __future__ import annotations

from pathlib import Path

from backing_jam_card import groove_heard_on_card

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def _sig(groove: str) -> tuple:
    return ("Jam", "C", "Intermediate", groove, 120, "4/4", 2, (), "", False, "", 16, 16, 0, "d", "+tag")


def test_playing_names_the_installed_takes_groove_and_what_is_being_prepared():
    s = {"_last_backing_signature": _sig("Ballad")}
    assert groove_heard_on_card(s, resolved_groove="Rock groove", playing=True) == ("Ballad", "Rock groove")
    s["_last_backing_signature"] = _sig("Rock groove")
    assert groove_heard_on_card(s, resolved_groove="Rock groove", playing=True) == ("Rock groove", "")


def test_not_playing_names_what_the_next_play_generates_never_the_widget_alone():
    s = {"_last_backing_signature": _sig("Ballad"), "backing_groove_style": "Ballad"}
    assert groove_heard_on_card(s, resolved_groove="Rock groove", playing=False) == ("Rock groove", "")
    assert groove_heard_on_card({}, resolved_groove="Funk groove", playing=True) == ("Funk groove", "")


def test_the_card_takes_its_groove_from_the_renderers_resolution():
    i = APP.index("groove_heard_on_card as _jam_heard_groove")
    seg = APP[i:i + 1600]
    assert "resolved_groove=str(resolved_groove or \"\")" in seg
    assert 'groove=str(_jam_groove_shown or _jam_now.get("live_groove")' in seg
    assert APP.index("resolved_groove = infer_groove_style(song_data, groove_style)") < i
    # the signature the helper reads carries the groove in that slot
    j = APP.index("        return (\n            song,\n            _audio_signature_key,\n            level,\n            resolved_groove,")
    assert j > 0


def test_a_jam_never_infers_its_groove_from_the_active_catalog_song():
    i = APP.index("resolved_groove = infer_groove_style(song_data, groove_style)")
    guard = APP[i - 2400:i]
    # 2026-11-30: the guard covers every non-Catalog source (jams included), resolving "Auto" from the source itself.
    assert 'str(getattr(_auto_src_ctx, "source", "") or "") not in ("", "regular_song")' in guard
    assert 'str(groove_style or "").strip() in ("", "Auto")' in guard
    assert "source_owned_default_groove(" in guard


def test_signature_groove_slot_matches_the_helper():
    import backing_jam_card

    assert backing_jam_card._SIGNATURE_GROOVE_INDEX == 3
