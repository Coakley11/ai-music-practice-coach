"""Practice Melody for every Creative Backing source, and its chord highlighting (user, 2026-11-30).

Custom Song-Based Improvisation composed the previously active CATALOG song's chords under that song's identity
(Custom SBI deliberately leaves the Catalog song globally active), so the melody's section names never matched the
backing timeline and nothing was highlighted. Every Creative source -- Style Jam / Jam Session Generator, SBI over a
Catalog / Custom / Composition song, and song-backed Missions -- is now its own melody source: the section dict Backing
builds its chord events from, the Practice concert key, the chart's display key and its own identity. Missions with a
chord loop offer Practice Melody; the staff's chord symbols light with the sounding note (note_offsets).
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import backing_melody_modes as bmm
import chord_subdivisions
import practice_melody_library as library
from practice_melody_backing import (
    begin_practice_melody_backing_handoff,
    consume_pending_practice_melody_handoff,
)
from practice_melody_source import creative_melody_source, jam_melody_source
from practice_melody_sync import build_melody_measure_sync_data, resolve_melody_measure_timing

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")

CATALOG = {"Verse": ["Em", "C", "G", "D"], "Chorus": ["C", "G", "D", "Em"]}  # the globally active Catalog song
CUSTOM_D = {"Groove A": ["D", "Bm:2|G:2", "Em7", "A7"], "Groove B": ["G", "A", "D", "D"]}  # the Custom progression


def _musical(sections=None, practice="D", display="D", audio="", card=None):
    return SimpleNamespace(
        practice_concert_key=practice,
        chart_display_key=display,
        concert_sections=dict(sections or {}),
        card_concert_sections=dict(card if card is not None else (sections or {})),
        progression_key_audio=audio or practice,
    )


def _sbi(kind="custom", **kw):
    base = dict(
        source="song_improv", entry_mode="Song-Based Improvisation", concert_key="D", key="D", chart_display_key="D",
        song_title="My Progression", style="Pop", difficulty="", progression=[c for chs in CUSTOM_D.values() for c in chs],
        section=None, progression_label="My Progression", sbi_material_kind=kind,
        bound_pick_key="custom::rev-1" if kind == "custom" else f"{kind}::pick-1",
        active_song_id="custom::rev-1" if kind == "custom" else f"{kind}::pick-1",
        custom_revision_id="rev-1" if kind == "custom" else None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _mission(progression=("A7",), **kw):
    base = dict(
        source="mission", entry_mode=None, concert_key="D", key="D", chart_display_key="D", song_title="Perfect",
        style="", difficulty="", progression=list(progression), section="Verse · A7", progression_label="Verse · A7",
        mission_id="target_chord_tone", bound_pick_key="catalog::perfect", active_song_id="catalog::perfect",
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _resolve(src, session=None, *, key_center="", instrument="", written_offset=0):
    return library.resolve(
        {} if session is None else session,
        identity=src.identity, title=src.title, sections=src.sections,
        section_order=list(src.section_order or src.sections), sections_key=src.concert_key,
        key_center=key_center or src.display_key, level=src.level or "Intermediate", tempo_bpm=100.0,
        style=src.style or "Pop", meter=(4, 4), focus="", instrument=instrument, written_offset=written_offset,
    )


def _follow_timeline(sections, order=None, *, loops=1, bpm=120.0, beats=4.0):
    """What build_chord_event_timeline makes of chord_events_for_selected_sections(sections): one row per (sub-)chord
    with the 1-based bar_in_section and a per-pass absolute_bar."""
    events = []
    for name in order or list(sections):
        for idx, chord in enumerate(sections[name]):
            events.append({"chord": chord, "section": name, "bar_in_section": idx})
    beat = 60.0 / bpm
    rows = []
    for bar_idx, ev in enumerate(events * loops):
        cursor = 0.0
        for sub in chord_subdivisions.parse_subdivisions(ev["chord"], beats_per_bar=beats):
            start = bar_idx * beats * beat + cursor * beat
            rows.append({
                "section": ev["section"], "bar_in_section": ev["bar_in_section"] + 1, "absolute_bar": bar_idx + 1,
                "start_time": start, "end_time": start + float(sub.weight) * beat, "chord": sub.chord,
            })
            cursor += float(sub.weight)
    return rows


# ---- the resolver: each source's own chords, keys and identity ----------------------------------------------------


def test_a_jam_is_resolved_exactly_as_before():
    ctx = SimpleNamespace(
        source="entry_jam", entry_mode="Style Jam Mode", concert_key="C", key="C", style="Pop", ensemble="",
        difficulty="Beginner", progression=["C", "F"],
        sealed_jam_snapshot={"section_map": {"Verse (Pop)": ["C", "F"]}, "practice_tonic": "C", "practice_mode": "major"},
    )
    musical = _musical(practice="C", display="C")
    assert creative_melody_source(ctx, musical, backing_sections=CATALOG) == jam_melody_source(ctx, musical)


@pytest.mark.parametrize("source", ["regular_song", "custom_progression", "composition_song", ""])
def test_a_songs_own_backing_is_not_a_creative_source(source):
    assert creative_melody_source(SimpleNamespace(source=source), _musical(CUSTOM_D)) is None
    assert creative_melody_source(None, _musical(CUSTOM_D)) is None


def test_custom_sbi_composes_the_custom_progression_never_the_catalog_song():
    session = {"sections": CATALOG, "song": "Perfect", "active_song_identity": "pk::Pop::Perfect"}
    src = creative_melody_source(
        _sbi("custom"), _musical(CUSTOM_D), session=session, backing_sections=CUSTOM_D, backing_sections_key="D",
    )
    assert src.sections == CUSTOM_D and src.concert_key == "D" and src.kind == "sbi"
    assert src.identity == "sbi::custom::rev-1" and "Perfect" not in src.identity
    assert not set(src.sections) & set(CATALOG)
    melody = _resolve(src)
    assert [s.section_id for s in melody.sections] == list(CUSTOM_D)
    assert [c for s in melody.sections for c in s.chords] == [c for chs in CUSTOM_D.values() for c in chs]
    assert melody.song_title == "My Progression"


@pytest.mark.parametrize("kind", ["catalog", "custom", "composition"])
def test_each_sbi_kind_has_its_own_namespaced_identity(kind):
    src = creative_melody_source(_sbi(kind), _musical(CUSTOM_D), backing_sections=CUSTOM_D, backing_sections_key="D")
    assert src.identity.startswith(f"sbi::{kind}::")
    assert src.identity == creative_melody_source(_sbi(kind), _musical(CUSTOM_D)).identity  # stable over fallbacks


def test_key_cycling_backing_dict_comes_back_in_the_practice_key_with_the_same_names_and_bars():
    sounding_f = {"Groove A": ["F", "Dm:2|Bb:2", "Gm7", "C7"], "Groove B": ["Bb", "C", "F", "F"]}
    src = creative_melody_source(
        _sbi("custom"), _musical(CUSTOM_D, audio="F"), backing_sections=sounding_f, backing_sections_key="F",
    )
    assert src.sections == CUSTOM_D and src.concert_key == "D"
    assert src.identity == creative_melody_source(_sbi("custom"), _musical(CUSTOM_D)).identity


def test_the_backing_dict_outranks_every_other_source_of_chords():
    played = {"Bridge": ["G", "A"]}
    src = creative_melody_source(_sbi("catalog"), _musical(CUSTOM_D), backing_sections=played, backing_sections_key="D")
    assert src.sections == played


def test_fallbacks_card_sections_then_live_sections_then_progression():
    assert creative_melody_source(_sbi(), _musical(CUSTOM_D)).sections == CUSTOM_D
    live_f = {"Groove A": ["F", "Bb"]}
    src = creative_melody_source(_sbi(), _musical(live_f, audio="F", card={}))
    assert src.sections == {"Groove A": ["D", "G"]}  # the live (cycling) sections, back in the Practice Key
    only_prog = creative_melody_source(_sbi(progression=["D", "G"], section=None), _musical({}, card={}))
    assert only_prog.sections == {"My Progression": ["D", "G"]}


def test_sections_follow_the_backing_order():
    src = creative_melody_source(_sbi(), _musical(CUSTOM_D), section_names=["Groove B", "Missing"])
    assert src.section_order == ("Groove B", "Groove A")


def test_display_key_is_the_charts_written_key():
    src = creative_melody_source(_sbi(), _musical(CUSTOM_D, display="E"))  # a B-flat instrument's chart: concert D, written E
    melody = _resolve(src)
    assert src.display_key == "E" and melody.key_center == "E"
    assert [c for s in melody.sections for c in s.chords][:2] == ["E", "C#m:2|A:2"]


# ---- Missions ------------------------------------------------------------------------------------------------------


def test_a_song_backed_mission_composes_over_its_own_chord_loop():
    src = creative_melody_source(_mission(("A7",)), _musical({"Verse · A7": ["A7"]}))
    assert src.kind == "mission" and src.sections == {"Verse · A7": ["A7"]}
    assert src.identity.startswith("mission::target_chord_tone::catalog::perfect::")
    assert "A7" in src.note and "loop" in src.note
    melody = _resolve(src)
    assert melody is not None and [s.chords for s in melody.sections] == [("A7",)]


def test_a_mission_span_and_another_chord_are_other_melodies_a_key_change_is_not():
    one = creative_melody_source(_mission(("A7",)), None)
    span = creative_melody_source(_mission(("Em7", "A7", "D")), None)
    other = creative_melody_source(_mission(("G",)), None)
    in_e = creative_melody_source(_mission(("B7",), concert_key="E", key="E"), None)
    assert len({one.identity, span.identity, other.identity}) == 3
    assert one.identity == in_e.identity


def test_mission_eligibility_follows_its_chord_loop():
    e = bmm.melody_controls_eligibility
    assert e({}, _mission(("A7",))) == (True, False, "mission")
    assert e({}, _mission(())) == (False, False, "mission_no_chords")
    assert e({}, _mission(("N.C.",))) == (False, False, "mission_no_chords")
    assert e({}, _sbi()) == (True, True, "")  # SBI keeps its song's rules
    assert e({}, SimpleNamespace(source="entry_jam", entry_mode="Style Jam Mode")) == (True, False, "style_jam")


def test_mission_buttons_explain_what_is_off_and_why():
    class _St:
        def __init__(self):
            self.buttons, self.captions = [], []

        def columns(self, n):
            return [self] * n

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def button(self, label, key=None, **kw):
            self.buttons.append({"key": key, **kw})

        def caption(self, text):
            self.captions.append(text)

        def info(self, text):
            pass

    st = _St()
    bmm.render_melody_section_buttons(st, {}, identity="mission::x", choose=None, practice_open=False,
                                      pm_enabled=True, um_enabled=False, reason="mission")
    b = {x["key"]: x for x in st.buttons}
    assert not b[bmm.OPEN_PRACTICE_BUTTON_KEY]["disabled"] and b[bmm.OPEN_UPLOADED_BUTTON_KEY]["disabled"]
    assert "Mission Backing" in st.captions[0] and "Uploaded" in st.captions[0]
    st = _St()
    bmm.render_melody_section_buttons(st, {}, identity="mission::x", choose=None, practice_open=False,
                                      pm_enabled=False, um_enabled=False, reason="mission_no_chords")
    assert "no chord loop" in st.captions[0]


# ---- identity isolation ------------------------------------------------------------------------------------------


def test_a_catalog_melody_is_never_offered_for_a_jam_sbi_or_mission():
    session: dict = {}
    catalog_id = "pk::Pop::Perfect"
    song = library.resolve(
        session, identity=catalog_id, title="Perfect", sections=CATALOG, section_order=list(CATALOG),
        sections_key="G", key_center="G", level="Intermediate", tempo_bpm=96.0, style="Pop",
    )
    library.show_on_backing(session, catalog_id)
    begin_practice_melody_backing_handoff(session, melody=song, song_identity=catalog_id)
    jam_ctx = SimpleNamespace(source="entry_jam", entry_mode="Jam Session Generator", concert_key="G", key="G",
                              style="Pop", ensemble="", difficulty="", progression=["G", "C"], sealed_jam_snapshot={})
    for src in (
        creative_melody_source(_sbi("catalog", bound_pick_key="catalog::perfect"), _musical(CATALOG, "G", "G")),
        creative_melody_source(_sbi("custom"), _musical(CUSTOM_D)),
        creative_melody_source(_mission(("D",)), None),
        creative_melody_source(jam_ctx, _musical(practice="G", display="G")),
    ):
        assert src.identity != catalog_id
        assert not library.shown_on_backing(session, src.identity)
        assert library.kept_melodies(session, src.identity) == []
    # The Practice -> Backing handoff made for the Catalog song is dropped on a Creative source.
    sbi = creative_melody_source(_sbi("custom"), _musical(CUSTOM_D))
    assert consume_pending_practice_melody_handoff(session, current_song_identity=sbi.identity, current_key_center="D") is None
    own = _resolve(sbi, session)
    assert own.song_id == sbi.identity and [s.section_id for s in own.sections] == list(CUSTOM_D)


def test_the_page_resolves_every_creative_source_from_the_dict_backing_plays():
    assert "jam_melody_source(_creative_backing_ctx" not in APP
    assert "_pmb_src = creative_melody_source(" in APP
    assert "backing_sections=_pmb_played," in APP
    capture = APP.index("_pmb_backing_sections = dict(sections_for_backing or {})")
    assert APP.index("Karaoke isolation: sections_for_backing starts as the karaoke") < capture
    assert capture < APP.index("performed_sections, _hri_annotations = _humanized_backing_sections")
    # A Creative source that could not be read shows no melody -- never the global song's.
    assert '_pmb_song_identity = ""  # a Creative source that could not be read' in APP


# ---- highlighting: the join and the chord symbol ------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["sbi", "jam", "mission"])
def test_measure_sync_joins_the_backing_timeline_for_every_source(kind):
    if kind == "sbi":
        src = creative_melody_source(_sbi("custom"), _musical(CUSTOM_D), backing_sections=CUSTOM_D, backing_sections_key="D")
        played = CUSTOM_D
    elif kind == "mission":
        played = {"Verse · A7": ["A7"]}
        src = creative_melody_source(_mission(("A7",)), _musical(played), backing_sections=played, backing_sections_key="D")
    else:
        played = {"Verse (Pop)": ["C", "Am", "F", "G"]}
        ctx = SimpleNamespace(
            source="entry_jam", entry_mode="Style Jam Mode", concert_key="C", key="C", style="Pop", ensemble="",
            difficulty="", progression=["C", "Am", "F", "G"],
            sealed_jam_snapshot={"section_map": played, "practice_tonic": "C", "practice_mode": "major"},
        )
        src = creative_melody_source(ctx, _musical(practice="C", display="C"))
    melody = _resolve(src)
    entries = build_melody_measure_sync_data(list(melody.sections))
    timing = resolve_melody_measure_timing(entries, _follow_timeline(played, loops=2))
    bars = sum(len(v) for v in played.values())
    assert len(timing) == 2 * bars  # every bar of both passes is lit
    # ... and a Catalog song's names would have joined nothing (the old Custom SBI defect).
    assert resolve_melody_measure_timing(entries, _follow_timeline(CATALOG)) == []


def test_note_offsets_follow_the_notes_and_the_two_chords_of_a_bar():
    src = creative_melody_source(_sbi("custom"), _musical(CUSTOM_D))
    melody = _resolve(src)
    entries = build_melody_measure_sync_data(list(melody.sections))
    for section in melody.sections:
        for m in range(section.measures):
            entry = next(e for e in entries if e["section"] == section.section_id and e["bar_in_section"] == m + 1)
            notes = [ev for ev in section.events if ev.measure == m and not ev.is_rest]
            offsets = entry["note_offsets"]
            assert len(offsets) == entry["note_end_index"] - entry["note_start_index"] == len(notes)
            assert [o[0] for o in offsets] == sorted(o[0] for o in offsets)
            assert all(0.0 <= o[0] < 1.0 and o[1] > 0 for o in offsets)
            for (offset, _length), ev in zip(offsets, notes):
                assert offset == pytest.approx(ev.beat / section.beats_per_measure, abs=1e-4)
    # Groove A bar 2 is "Bm:2|G:2": a note from beat 2 on sounds over G, before it over Bm.
    groove_a = melody.section_by_id("Groove A")
    bar2 = next(e for e in entries if e["section"] == "Groove A" and e["bar_in_section"] == 2)
    for (offset, _l), ev in zip(bar2["note_offsets"], [e for e in groove_a.events if e.measure == 1 and not e.is_rest]):
        assert ev.chord == ("G" if offset >= 0.5 else "Bm")


def test_offsets_ride_along_into_every_pass_of_a_repeat():
    src = creative_melody_source(_sbi("custom"), _musical(CUSTOM_D))
    melody = _resolve(src)
    entries = build_melody_measure_sync_data(list(melody.sections))
    timing = resolve_melody_measure_timing(entries, _follow_timeline(CUSTOM_D, loops=2))
    by_key: dict[str, list] = {}
    for row in timing:
        by_key.setdefault(row["key"], []).append(row)
    split = by_key["Groove A:2"]
    assert len(split) == 2 and split[0]["start"] < split[1]["start"]
    assert split[0]["notes"] == split[1]["notes"] and split[0]["note_start"] == split[1]["note_start"]
    # The split bar's two timeline rows are one measure window: the notes' fractions are of the whole bar.
    assert split[0]["end"] - split[0]["start"] == pytest.approx(2.0)  # 4 beats at 120 BPM
