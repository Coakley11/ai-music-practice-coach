"""Backing state v2, stage 1: every generated jam is its own immutable instance (user, 2026-12-04).

Cloud acceptance of cdbc30a2 failed: a Bossa Nova jam changed to Jazz swing played Bossa nova. Causes pinned in the
traces: a Feel change rewrote the jam's Backing context (style + a re-minted jam_id), so (1) the settings owner,
derived from the style, flipped, and (2) the context signature, which hashed jam_id, changed - the jam looked new and
its play session was expired onto the PREVIOUS jam's defaults; two Bossa Nova jams also shared one owner.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import backing_context as bc
import backing_track_state as bts
from music_workflow_generated_session import JAM_GENERATION_ID_KEY, mint_jam_generation_id
from music_workflow_state_store import WorkflowStateBlob


# --- the jam's workflow record carries its generation id (persisted with it) ----------------------------------------
def test_the_workflow_record_round_trips_its_generation_id():
    blob = WorkflowStateBlob(workflow_owner="style_jam", workflow_session_id="Bossa Nova", generation_id="g1")
    again = WorkflowStateBlob.from_dict(blob.to_dict())
    assert again.generation_id == "g1"


def test_a_legacy_workflow_record_loads_without_one():
    raw = WorkflowStateBlob(workflow_owner="style_jam", workflow_session_id="Blues").to_dict()
    raw.pop("generation_id", None)  # saved before the field existed
    assert WorkflowStateBlob.from_dict(raw).generation_id == ""


def test_every_generate_press_mints_a_new_id():
    s: dict = {}
    a, b = mint_jam_generation_id(s), mint_jam_generation_id(s)
    assert a and b and a != b
    assert s[JAM_GENERATION_ID_KEY] == b


# --- the Backing context: identity and signature ----------------------------------------------------------------------
def _jam_ctx(**kw):
    base = dict(source="entry_jam", source_label="", active_song_id="generated::Jam Session Generator::x",
                song_title="Jam", key="C#", display_key="C#", concert_key="C#", bpm=125, style="Bossa Nova",
                groove="Bossa nova", entry_mode="Jam Session Generator", jam_id="j1", mood="Dark", difficulty="Advanced")
    base.update(kw)
    return bc.BackingContext(**base)


def test_the_context_round_trips_its_generation_id():
    ctx = _jam_ctx(generation_id="g1")
    assert bc.BackingContext.from_dict(ctx.to_dict()).generation_id == "g1"


def test_a_rebuilt_context_of_the_same_jam_keeps_its_signature():
    """The rebuild re-mints jam_id (a Feel change did that) - it must not look like a new jam."""
    a = _jam_ctx(generation_id="g1", jam_id="j1")
    b = _jam_ctx(generation_id="g1", jam_id="j2", style="Jazz swing", groove="Jazz swing")
    assert bc.compute_source_signature(a) == bc.compute_source_signature(b)


def test_two_generated_jams_have_different_signatures_even_when_alike():
    a = _jam_ctx(generation_id="g1")
    b = _jam_ctx(generation_id="g2")
    assert bc.compute_source_signature(a) != bc.compute_source_signature(b)


def test_a_legacy_context_keeps_its_previous_signature_rule():
    assert bc.compute_source_signature(_jam_ctx(jam_id="j1")) != bc.compute_source_signature(_jam_ctx(jam_id="j2"))


# --- the settings owner ----------------------------------------------------------------------------------------------
@pytest.fixture
def ctx_now(monkeypatch):
    holder = {"ctx": None}
    monkeypatch.setattr(bc, "get_backing_context", lambda s: holder["ctx"])
    return holder


def test_the_owner_is_the_jam_instance(ctx_now):
    ctx_now["ctx"] = _jam_ctx(generation_id="g1")
    assert bts._entry_jam_owner({}) == "entry_jam:g1"


def test_a_feel_change_never_changes_the_owner(ctx_now):
    ctx = _jam_ctx(generation_id="g1")
    ctx_now["ctx"] = ctx
    before = bts._entry_jam_owner({})
    ctx.style = ctx.groove = "Jazz swing"  # what the Feel capture writes into the context
    assert bts._entry_jam_owner({}) == before


def test_two_bossa_nova_jams_are_two_owners(ctx_now):
    ctx_now["ctx"] = _jam_ctx(generation_id="g1", bpm=135)
    first = bts._entry_jam_owner({})
    ctx_now["ctx"] = _jam_ctx(generation_id="g2", bpm=125)
    assert bts._entry_jam_owner({}) != first


def test_a_legacy_jam_has_one_owner_per_jam_kind(ctx_now):
    ctx_now["ctx"] = _jam_ctx(style="Bossa Nova")
    a = bts._entry_jam_owner({})
    ctx_now["ctx"] = _jam_ctx(style="Jazz swing", groove="Jazz swing")
    assert bts._entry_jam_owner({}) == a == "entry_jam:Jam Session Generator:legacy"


# --- the real generate -> open-in-Backing path (harness drives the production functions) -----------------------------
def _generate_style_jam(session: dict, style: str, bpm: int) -> None:
    from music_workflow_generated_session import commit_style_jam_generation

    sections = {f"{style} · A": ["Cmaj7", "Am7", "Dm7", "G7"]}
    session["improv_intelligence_tab"] = "Entry & Jam"
    session["improv_entry_mode"] = "Style Jam Mode"
    session["improv_style"] = style
    session["improv_style_key"] = "C"
    session["improv_style_bpm"] = bpm
    session["improv_generated_sections"] = dict(sections)
    assert commit_style_jam_generation(session, key_center="C", style=style, section_map=sections,
                                       mood="Bright", groove="Light", tempo_bpm=bpm, new_session=True)


def test_each_generated_jam_reaches_backing_with_its_own_identity():
    from creative_lifecycle_harness_support import open_backing_entry_jam_production

    session: dict = {}
    _generate_style_jam(session, "Bossa Nova", 135)
    first = open_backing_entry_jam_production(session)
    assert first is not None and first.generation_id
    assert first.generation_id == session[JAM_GENERATION_ID_KEY]
    again = open_backing_entry_jam_production(session)  # reopening the same jam
    assert again.generation_id == first.generation_id
    _generate_style_jam(session, "Bossa Nova", 125)  # a NEW jam of the same style
    second = open_backing_entry_jam_production(session)
    assert second.generation_id and second.generation_id != first.generation_id
