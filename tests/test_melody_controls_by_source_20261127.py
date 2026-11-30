"""Practice Melody / My Uploaded Melodies are offered by Backing source (user, 2026-11-27).

| Mission Backing | off | off |  Jam Session Generator, Entry & Style Jam | on | off |  Catalog / Custom / Composition | on | on |
Updated 2026-11-30 (user): a Mission with a chord loop offers Practice Melody (written over that loop); a Mission
without any chord keeps both off, with that reason. See tests/test_practice_melody_sources_20261130.py.
Both buttons stay visible; an ineligible one is greyed out and does nothing; nothing saved is deleted or closed.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import backing_melody_modes as bmm

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def _ctx(source: str, entry_mode: str = "", progression: tuple = ()) -> SimpleNamespace:
    return SimpleNamespace(source=source, entry_mode=entry_mode, progression=list(progression))


def test_the_availability_matrix():
    e = bmm.melody_controls_eligibility
    assert e({}, _ctx("mission")) == (False, False, "mission_no_chords")  # no chord loop: nothing to follow
    assert e({}, _ctx("mission", progression=("A7",))) == (True, False, "mission")  # 2026-11-30
    assert e({}, _ctx("entry_jam", "Jam Session Generator")) == (True, False, "jam_session_generator")
    assert e({}, _ctx("entry_jam", "Style Jam Mode")) == (True, False, "style_jam")
    assert e({}, None) == (True, True, "")  # Catalog, Custom, Composition: no creative context
    for src in ("regular_song", "custom_progression", "composition_song"):
        assert e({}, _ctx(src)) == (True, True, "")
    assert e({}, _ctx("song_improv")) == (True, True, "")  # SBI keeps its song's rules


def test_it_is_the_source_not_a_title_that_decides():
    titled = SimpleNamespace(source="regular_song", entry_mode="", title="Mission: ii-V-I", display_title="Jam")
    assert bmm.melody_controls_eligibility({}, titled) == (True, True, "")


def test_without_a_ctx_it_resolves_the_pages_creative_context(monkeypatch):
    import backing_context

    monkeypatch.setattr(backing_context, "active_creative_backing_context", lambda s: _ctx("mission"))
    assert bmm.melody_controls_eligibility({}) == (False, False, "mission_no_chords")
    monkeypatch.setattr(backing_context, "active_creative_backing_context", lambda s: None)
    assert bmm.melody_controls_eligibility({}) == (True, True, "")


class _St:
    def __init__(self):
        self.buttons, self.captions, self.infos = [], [], []

    def columns(self, n):
        return [self] * n

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def button(self, label, key=None, **kw):
        self.buttons.append({"label": label, "key": key, **kw})
        return False

    def caption(self, text):
        self.captions.append(text)

    def info(self, text):
        self.infos.append(text)


def _draw(session, **kw):
    st = _St()
    bmm.render_melody_section_buttons(st, session, identity="song::x", choose=lambda **k: None, practice_open=False, **kw)
    return st, {b["key"]: b for b in st.buttons}


def test_both_buttons_stay_visible_and_the_ineligible_ones_are_disabled_with_a_reason():
    st, b = _draw({}, pm_enabled=False, um_enabled=False, reason="mission_no_chords")
    assert set(b) == {bmm.OPEN_PRACTICE_BUTTON_KEY, bmm.OPEN_UPLOADED_BUTTON_KEY}
    assert b[bmm.OPEN_PRACTICE_BUTTON_KEY]["disabled"] and b[bmm.OPEN_UPLOADED_BUTTON_KEY]["disabled"]
    assert "🌟" in b[bmm.OPEN_PRACTICE_BUTTON_KEY]["label"] and "📤" in b[bmm.OPEN_UPLOADED_BUTTON_KEY]["label"]
    assert st.captions == [bmm.ELIGIBILITY_NOTES["mission_no_chords"]]  # the reason, not a dead button

    st, b = _draw({}, pm_enabled=True, um_enabled=False, reason="jam_session_generator")
    assert not b[bmm.OPEN_PRACTICE_BUTTON_KEY]["disabled"] and b[bmm.OPEN_UPLOADED_BUTTON_KEY]["disabled"]
    assert "generated jam" in st.captions[0]

    st, b = _draw({})  # a song: both on, no note
    assert not b[bmm.OPEN_PRACTICE_BUTTON_KEY]["disabled"] and not b[bmm.OPEN_UPLOADED_BUTTON_KEY]["disabled"]
    assert st.captions == []


def test_a_disabled_uploaded_section_is_not_shown_open_and_its_saved_state_is_kept():
    session = {bmm.UPLOADED_OPEN_KEY: True}
    st, b = _draw(session, pm_enabled=True, um_enabled=False, reason="style_jam")
    assert b[bmm.OPEN_UPLOADED_BUTTON_KEY]["type"] == "secondary"
    assert session[bmm.UPLOADED_OPEN_KEY] is True  # untouched: open again on the song that has them


def test_a_click_from_a_stale_page_does_nothing_on_an_ineligible_source(monkeypatch):
    monkeypatch.setattr(bmm, "melody_controls_eligibility", lambda s, ctx=None: (False, False, "mission"))
    session: dict = {}
    assert bmm._open_practice_melody_if_allowed(session, "song::x", lambda **k: object()) is False
    bmm._open_uploaded_if_allowed(session)
    assert not session.get(bmm.UPLOADED_OPEN_KEY)


def test_the_uploaded_section_is_not_drawn_for_an_ineligible_source(monkeypatch):
    monkeypatch.setattr(bmm, "melody_controls_eligibility", lambda s, ctx=None: (True, False, "style_jam"))
    session = {bmm.UPLOADED_OPEN_KEY: True}
    assert bmm.render_uploaded_references(object(), session) == 0
    assert session[bmm.UPLOADED_OPEN_KEY] is True


def test_the_page_decides_once_from_its_own_context_and_hides_without_writing():
    i = APP.index("_bk_pm_ok, _bk_um_ok, _bk_mel_reason = _bk_melody_eligibility(st.session_state, _creative_backing_ctx)")
    assert i < APP.index("_pmb_melody = _pmb_choose() or _pmb_melody")
    assert ") and _bk_pm_ok:\n            _pmb_melody = _pmb_choose() or _pmb_melody" in APP
    assert "    if not _bk_pm_ok:\n        _pmb_melody = None" in APP
    assert "pm_enabled=_bk_pm_ok, um_enabled=_bk_um_ok, reason=_bk_mel_reason," in APP
