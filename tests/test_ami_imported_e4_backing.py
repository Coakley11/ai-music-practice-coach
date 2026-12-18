"""Stage E4: an imported lick ADAPTED to the active song goes to Backing exactly - its passage looped, Key Cycling moving the line and
its chords together from the original - and nothing stale or for another song gets there.

Fixture ii_v_i_lick_c_major.musicxml adapted to Recorda Me's ii-V-I in bars 8-9 (Cm7|F7 -> Bbmaj7):
    Eb4 G4 Bb4 D5 | C5 A4 F4 Eb4 || D4 (q) F4 E4 F4 (h)       (concert; a flute reads it as it sounds)
"""

from __future__ import annotations

from pathlib import Path

import pytest

import ami_backing_exercise as abe
import backing_bar_range as bbr
from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import musicxml_import as mx
from music_coach_ami import scale_pattern_harmony as sph
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_coach_ami.scale_engine import abc_pitch_classes

FIX = Path(__file__).parent / "fixtures" / "musicxml"
HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
CTX = {"level": "Intermediate", "bpm": 96, "display_key": "Am", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
       "chart_sections": {"Head": HEAD}, "chart_sections_key": "Am", "instrument": "Flute"}
RECORDA = "pk::Jazz\x1fRecorda Me — Joe Henderson"
KEYS = ["Am", "Bbm", "Bm", "Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m"]


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def adapted(session=None, q="Adapt this lick to the ii–V–I in the current song"):
    s = dict(session or {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Flute"})
    sc = mx.parse_musicxml((FIX / "ii_v_i_lick_c_major.musicxml").read_bytes()).score
    exd = ei.build_exercise(sc, source={"document_id": "lick", "filename": "lick.musicxml", "song_title": "Recorda Me",
                                        "title": "ii-V-I lick"}, session=s, corrected=False)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    r = run_coach_submit(q, s, ami_ctx=CTX)[1]
    return s, exd, cs.current_version(s)["exercise"], r


class FakeSt:
    def __init__(self, session):
        self.session_state, self.drawn, self.said = session, [], []

    def markdown(self, text, **_kw):
        self.said.append(text)

    info = markdown

    def expander(self, *_a, **_kw):          # the exercise is a panel that can be closed (2026-12-10)
        from contextlib import nullcontext

        return nullcontext()

    def button(self, *_a, **_kw):
        return False


def test_only_an_adapted_import_is_offered_and_it_belongs_to_the_song_it_was_adapted_to():
    s, raw, ex, r = adapted()
    assert not abe.practice_target(raw) and abe.practice_target(ex)
    assert r.diagnostics["generated_exercise"]["id"] == ex["id"]                  # the card's button carries this exact version
    assert abe.eligibility(ex, active_song_title="Recorda Me") == (True, "")
    ok, why = abe.eligibility(ex, active_song_title="Blue Bossa")
    assert not ok and "built for **Recorda Me**" in why
    ok, why = abe.eligibility(raw, active_song_title="Recorda Me")
    assert not ok and "adapted to the song" in why


def test_the_handoff_loops_exactly_the_passage_and_backing_draws_the_stored_notation():
    s, _raw, ex, _r = adapted()
    s.update({"display_key": "Am", "concert_key": "Am"})                          # Backing sounds the song's Practice Key
    abe.begin_handoff(s, exercise=ex, song_identity=RECORDA, tempo_bpm=96)
    assert (s[bbr.RANGE_KEY]["section"], s[bbr.RANGE_KEY]["first_bar"], s[bbr.RANGE_KEY]["last_bar"]) == ("Head", 8, 9)
    st = FakeSt(s)
    assert abe.render_on_backing(st, song_identity=RECORDA, follow_timeline=None,
                                 render_abc_fn=lambda abc, **kw: st.drawn.append(abc))
    assert st.drawn[0] == abe.project(ex, "Am")["abc"] and "looping **bars 8–9 of Head**" in st.said[0]
    assert '"Cm7"E2G2 B2d2 "F7"c2A2 F2E2 | "Bbmaj7"D4 F2=E2 F8 |]' in st.drawn[0]
    st2 = FakeSt(s)
    assert not abe.render_on_backing(st2, song_identity="pk::Pop\x1fSay — John Mayer", follow_timeline=None,
                                     render_abc_fn=lambda abc, **kw: st2.drawn.append(abc))
    assert st2.drawn == []                                                         # the wrong song: nothing drawn ...
    assert bbr.active(s, song_identity="pk::Pop\x1fSay — John Mayer", selected_section_names=["Head"]) is None
    assert bbr.RANGE_KEY not in s                                                  # ... and Backing's passage loop dropped


@pytest.mark.parametrize("key", KEYS)
def test_key_cycling_moves_the_line_and_its_chords_together_from_the_original(key):
    _s, _raw, ex, _r = adapted()
    base = abe.project(ex, "Am")
    view = abe.project(ex, key)
    a, b = abc_pitch_classes(base["abc"]), abc_pitch_classes(view["abc"])
    assert len(a) == len(b) and {(y - x) % 12 for x, y in zip(a, b)} == {view["semitones"] % 12}
    root = lambda c: sph.pc_of(sph._split_chord(c)[0])
    assert [(root(y) - root(x)) % 12 for x, y in zip(base["chords_concert"], view["chords_concert"])] == [view["semitones"] % 12] * 3
    assert all(60 <= (sph.midi_of(r["spelled"], int(r["octave"]))) <= 96 for r in view["written_events"] if r["spelled"])
    # still fits: every note on a beat is a chord tone of the (moved) chord sounding there
    rows = [r for r in view["written_events"] if r["spelled"]]
    for r in rows:
        if float(r["beat"]).is_integer():
            assert sph.pc_of(r["spelled"]) in sph.chord_tone_roles(r["chord"]), (key, r)


def test_the_measure_follow_uses_exact_lengths():
    _s, _raw, ex, _r = adapted()
    view = abe.project(ex, "Am")
    entries = abe.measure_sync_entries(view["written_events"], section="Head", meter="4/4", first_bar=8)
    assert [e["bar_in_section"] for e in entries] == [8, 9]
    assert entries[1]["note_offsets"] == [[0.0, 0.25], [0.25, 0.125], [0.375, 0.125], [0.5, 0.5]]   # D q, F e, E e, F h


def test_for_the_alto_the_backing_view_is_written_for_the_horn():
    s = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Saxophone",
         "selected_transposing_instrument": "Alto saxophone (Eb)"}
    s, _raw, ex, _r = adapted(s)
    run_coach_submit("Make it suitable for alto saxophone", s, ami_ctx=CTX)
    ex = cs.current_version(s)["exercise"]
    assert abe.practice_target(ex)
    view = abe.project(ex, "Bbm")                                                 # concert Bb minor: the passage a half step up
    # Recorda Me up a half step: the ii-V-I is C#m7|F#7 -> Bmaj7 concert; the alto reads it a major 6th up - G# major would need
    # eight sharps, so the page is its twin, Ab major (Bbm7 Eb7 Abmaj7 as the alto reads them)
    assert "K:Ab" in view["abc"] and view["chords_written"] == ["Bbm7", "Eb7", "Abmaj7"]
    assert view["chords_concert"] == ["C#m7", "F#7", "Bmaj7"]                         # what the backing plays
    assert all(58 <= sph.midi_of(r["spelled"], int(r["octave"])) <= 89 for r in view["written_events"] if r["spelled"])
