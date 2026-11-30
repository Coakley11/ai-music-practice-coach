"""Practice page Practice Melody while a jam / Song-Based Improvisation / Mission owns practice (2026-11-30).

The Practice page's "Generated Practice Melody" composed the global song's chart under the global song's identity
(the previously active Catalog song) even while a Style Jam, Jam Session Generator, SBI or Mission was the practice
context, so it showed another song's melody. With such a source owning practice (the ownership layer's own answer:
a valid Creative Backing context the musician has not released), Practice never resolves the global song's melody: it
says the source's Practice Melody lives on Backing and offers a button that reopens that source on Backing and opens
its Practice Melody there, with the identity and chords Backing computes (creative_melody_source). Catalog / Custom /
Composition songs are unchanged.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import backing_melody_modes as bmm
import practice_melody_library as library
import practice_page_creative_context as ppc
from backing_context import BACKING_CONTEXT_KEY, BackingContext

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")

BASE = {"studio_page": "practice", "active_music_source": "catalog", "active_catalog_pick_key": "pop::perfect"}


def _ctx(source: str, **kw) -> BackingContext:
    base = dict(
        source=source, source_label="", active_song_id="", song_title="", key="C", display_key="C", concert_key="C",
        bpm=120, style="", groove="",
    )
    base.update(kw)
    return BackingContext(**base)


def _jam(**kw):
    d = dict(song_title="Entry Style Jam", style="Jazz Swing", groove="Swing", entry_mode="Style Jam Mode",
             progression=["Cmaj7", "A7", "Dm7", "G7"])
    d.update(kw)  # a test may name its own entry mode / style
    return _ctx("entry_jam", **d)


def _sbi(**kw):
    return _ctx(
        "song_improv", active_song_id="custom::rev-1", song_title="My Progression", key="D", display_key="D",
        concert_key="D", style="Pop", bound_pick_key="custom::rev-1", custom_revision_id="rev-1",
        sbi_material_kind="custom", progression=["D", "G", "A"], **kw,
    )


def _mission(progression=("Eb7",), **kw):
    return _ctx(
        "mission", song_title="Perfect", key="Ab", display_key="Ab", concert_key="Ab", style="Pop",
        mission_id="target_chord_tone", progression=list(progression), **kw,
    )


def _session(ctx=None, **extra) -> dict:
    s = dict(BASE)
    if ctx is not None:
        s[BACKING_CONTEXT_KEY] = ctx.to_dict()
    s.update(extra)
    return s


class _St:
    """Records what the notice draws; ``press`` is the button key that reports a click."""

    def __init__(self, press: str = ""):
        self.press, self.infos, self.captions, self.buttons = press, [], [], []

    def info(self, text, **_kw):
        self.infos.append(str(text))

    def caption(self, text, **_kw):
        self.captions.append(str(text))

    def button(self, label, key=None, **_kw):
        self.buttons.append((label, key))
        return key == self.press


@pytest.fixture
def no_global_melody(monkeypatch):
    """Any lookup of the global song's melody identity or melody fails the test."""
    import practice_melody_session
    import songs.music_source as music_source

    def _boom(*_a, **_kw):
        raise AssertionError("the global song's Practice Melody was resolved for a Creative practice context")

    monkeypatch.setattr(music_source, "resolve_active_song_identity", _boom)
    monkeypatch.setattr(practice_melody_session, "resolve_practice_melody", _boom)


# ---- which context owns the Practice page ---------------------------------------------------------------------------


@pytest.mark.parametrize("make", [_jam, _sbi, _mission])
def test_a_jam_sbi_or_mission_that_owns_practice_is_the_pages_context(make):
    ctx = ppc.practice_page_creative_source(_session(make()))
    assert ctx is not None and ctx.source == make().source


@pytest.mark.parametrize(
    "session",
    [
        _session(),  # no Backing context at all
        _session(_ctx("regular_song", active_song_id="pop::perfect", song_title="Perfect", bound_pick_key="pop::perfect")),
        _session(_ctx("custom_progression", active_song_id="custom::rev-1", custom_revision_id="rev-1")),
        _session(_jam(), _backing_released_specialized_context=True),  # the jam was released for the Catalog song
    ],
    ids=["none", "catalog", "custom", "released-jam"],
)
def test_ordinary_songs_and_released_jams_keep_the_global_songs_practice_melody(session):
    assert ppc.practice_page_creative_source(session) is None


def test_the_ownership_answer_is_the_one_intended_practice_owner_uses():
    from music_source_ownership import intended_practice_owner, intentional_creative_backing_active

    s = _session(_jam())
    assert intentional_creative_backing_active(s) and intended_practice_owner(s) is None
    s["_backing_released_specialized_context"] = True
    assert ppc.practice_page_creative_source(s) is None and not intentional_creative_backing_active(s)


# ---- what the Practice page shows instead ---------------------------------------------------------------------------


def test_the_explanation_names_the_source_its_style_and_key():
    assert ppc.creative_melody_explanation(_jam()) == (
        "Practice Melody for your Style Jam (Jazz Swing in C) lives on Backing, where it plays with the jam's band."
    )
    gen = _jam(entry_mode="Jam Session Generator")
    assert "Jam Session Generator jam (Jazz Swing in C)" in ppc.creative_melody_explanation(gen)
    assert "Song-Based Improvisation on My Progression (in D)" in ppc.creative_melody_explanation(_sbi())
    assert "Mission (Perfect, in Ab)" in ppc.creative_melody_explanation(_mission())


@pytest.mark.parametrize("make", [_jam, _sbi, _mission])
def test_the_notice_never_resolves_the_global_song_and_offers_the_route(make, no_global_melody):
    s = _session(make())
    ctx = ppc.practice_page_creative_source(s)
    st = _St()
    assert ppc.render_creative_practice_melody_notice(st, s, ctx, page_song="Perfect") is False
    assert st.infos == [ppc.creative_melody_explanation(ctx)]
    assert st.buttons == [(ppc.ROUTE_BUTTON_LABEL, ppc.ROUTE_BUTTON_KEY)]
    assert any("Perfect" in c for c in st.captions)
    assert bmm.PRACTICE_OPEN_REQUEST_KEY not in s  # nothing is written until the button is pressed


def test_a_mission_without_a_chord_loop_says_why_and_offers_no_route(no_global_melody):
    s = _session(_mission(progression=()))
    st = _St(press=ppc.ROUTE_BUTTON_KEY)
    assert ppc.render_creative_practice_melody_notice(st, s, ppc.practice_page_creative_source(s)) is False
    assert st.buttons == [] and bmm.ELIGIBILITY_NOTES["mission_no_chords"] in st.captions
    assert bmm.PRACTICE_OPEN_REQUEST_KEY not in s


@pytest.mark.parametrize("make", [_jam, _sbi, _mission])
def test_the_route_reopens_the_same_source_on_backing_and_asks_for_its_practice_melody(make, no_global_melody):
    from backing_source_navigation import (
        BACKING_ENTRY_CLASS_KEY,
        BACKING_ENTRY_SPECIALIZED_HANDOFF,
        explicit_specialized_backing_handoff_pending,
    )

    ctx = make()
    s = _session(ctx, _backing_released_specialized_context=False)
    st = _St(press=ppc.ROUTE_BUTTON_KEY)
    assert ppc.render_creative_practice_melody_notice(st, s, ppc.practice_page_creative_source(s)) is True
    assert s[bmm.PRACTICE_OPEN_REQUEST_KEY] == {"source": ctx.source}
    assert s["_backing_explicit_handoff_source"] == ctx.source
    # An explicit handoff: navigating to Backing reopens this source instead of the global song's regular Backing.
    assert s[BACKING_ENTRY_CLASS_KEY] == BACKING_ENTRY_SPECIALIZED_HANDOFF
    assert explicit_specialized_backing_handoff_pending(s)


def test_the_route_does_nothing_for_an_ordinary_song():
    s = _session()
    assert ppc.route_to_backing_practice_melody(s, _ctx("regular_song")) is False
    assert bmm.PRACTICE_OPEN_REQUEST_KEY not in s and "_backing_explicit_handoff_source" not in s


# ---- Backing spends the request once, with its own identity ---------------------------------------------------------


def test_backing_opens_practice_melody_for_the_requested_source_once():
    s: dict = {}
    bmm.request_practice_melody_open(s, "entry_jam")
    made = []
    ident = "jam::style_jam::abc"
    sections = {"Head": ["Cmaj7", "A7", "Dm7", "G7"]}

    def choose(**kw):  # the real engine, as Backing's own chooser (a library entry for this jam)
        made.append(1)
        return library.resolve(s, identity=ident, title="Entry Style Jam", sections=sections,
                               section_order=list(sections), sections_key="C", key_center="C",
                               level="Intermediate", tempo_bpm=100.0, style="Jazz swing", meter=(4, 4), focus="",
                               instrument="", **kw)

    assert bmm.consume_practice_melody_open_request(s, ctx=_jam(), identity=ident, choose=choose) is True
    assert made == [1] and library.shown_on_backing(s, ident)
    assert bmm.PRACTICE_OPEN_REQUEST_KEY not in s
    assert bmm.consume_practice_melody_open_request(s, ctx=_jam(), identity=ident, choose=choose) is False  # once


@pytest.mark.parametrize("ctx", [None, _ctx("regular_song"), _sbi()], ids=["no-ctx", "catalog", "other-source"])
def test_a_request_for_another_source_is_dropped_without_opening_anything(ctx):
    s: dict = {}
    bmm.request_practice_melody_open(s, "entry_jam")
    assert bmm.consume_practice_melody_open_request(s, ctx=ctx, identity="song::x", choose=lambda **_: object()) is False
    assert bmm.PRACTICE_OPEN_REQUEST_KEY not in s and not library.shown_on_backing(s, "song::x")


def test_without_a_request_backing_opens_nothing():
    s: dict = {}
    assert bmm.consume_practice_melody_open_request(s, ctx=_jam(), identity="jam::x", choose=lambda **_: object()) is False
    assert not library.shown_on_backing(s, "jam::x")


# ---- app wiring -----------------------------------------------------------------------------------------------------


def _practice_melody_block() -> str:
    i = APP.index('_practice_melody_panel_open = bool(\n                    st.session_state.get("practice_melody_panel_open"')
    return APP[i:APP.index('feature_label("practice_melody_uploaded", "My Uploaded Melodies")', i)]


def test_practice_decides_the_context_before_the_panel_and_resolves_no_global_melody_for_it():
    block = _practice_melody_block()
    decide = block.index("_pm_creative_ctx = practice_page_creative_source(st.session_state)")
    expander = block.index('feature_label("practice_melody_generated", "Generated Practice Melody")')
    notice = block.index("if _pm_creative_ctx is not None:")
    ordinary = block.index("elif not _practice_melody_panel_open:")
    global_identity = block.index("_pm_song_identity = resolve_active_song_identity(st.session_state)")
    assert decide < expander < notice < ordinary < global_identity
    creative_branch = block[notice:ordinary]
    assert "render_creative_practice_melody_notice(" in creative_branch
    assert "resolve_active_song_identity" not in creative_branch and "resolve_practice_melody" not in creative_branch
    # The route goes to Backing's Practice Melody (Follow-along anchor), like Practice with Backing does.
    assert "set_pending_anchor(st.session_state, ANCHOR_BACKING_FOLLOW_ALONG)" in creative_branch
    assert 'navigate_studio_page(st.session_state, "backing")' in creative_branch


def test_the_ordinary_song_panel_is_unchanged():
    block = _practice_melody_block()
    ordinary = block[block.index("elif not _practice_melody_panel_open:"):]
    for text in (
        '"Load Generated Practice Melody"',
        '"Hide Generated Practice Melody", key="practice_melody_hide_btn"',
        "song_identity=_pm_song_identity,",
        'key="practice_melody_to_backing"',
        "begin_practice_melody_backing_handoff(",
        "request_melody_mode(st.session_state, MODE_PRACTICE)",
    ):
        assert text in ordinary


def test_backing_consumes_the_request_with_its_own_identity_before_deciding_what_to_show():
    i = APP.index("def _pmb_choose(**_kw):")
    consume = APP.index("_bk_consume_pm_open(", i)
    show = APP.index("_pml.shown_on_backing(st.session_state, _pmb_song_identity)", i)
    assert consume < show
    call = APP[consume:APP.index(")", APP.index("choose=", consume)) + 1]
    assert "ctx=_creative_backing_ctx" in call and "identity=_pmb_song_identity" in call and "choose=_pmb_choose" in call
    guard = APP.rindex("if _bk_melodies_on and _bk_pm_ok:", i, consume)
    assert guard > i
