"""AMI phase 2, Stage D: MusicXML import -> review -> AMI.

Fixtures (tests/fixtures/musicxml) were written by hand with known content; every expectation below is stated from the music, not
from what the parser printed:
* c_major_steps_4_4.musicxml   C D E F (quarters) | G (half), quarter rest, C5 (quarter)       - C major, 4/4
* bb_pickup_ties_3_4.musicxml   pickup F4 | Bb4 dotted quarter, C5 eighth, D5 quarter tied | D5 eighth, 16th rest, Eb5 16th,
                                E-natural5 quarter, F5 quarter | Bb4 half                          - Bb major, 3/4, chords Bb and F7
* alto_fsharp_minor_6_8.(musicxml|mxl)  F#4 dotted quarter, G#4 A4 B4 eighths | E#4 quarter, F#4 eighth, eighth rest, C#5 quarter
                                - F# minor, 6/8, alto sax part (transpose chromatic -9 / diatonic -5), one staccato
"""

from __future__ import annotations

import io
import json
import zipfile
from fractions import Fraction
from pathlib import Path

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import musicxml_import as mx
from music_coach_ami.claude_client import AnthropicTransport

FIX = Path(__file__).parent / "fixtures" / "musicxml"


def read(name: str) -> bytes:
    return (FIX / name).read_bytes()


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def notes(sc):
    return [("rest" if n.rest else f"{n.name}{n.octave}", n.duration, n.tie_start, n.tie_stop) for n in sc.notes]


F = Fraction


# ------------------------------------------------------------------------------------------------------------- reading
def test_c_major_steps_exactly():
    r = mx.parse_musicxml(read("c_major_steps_4_4.musicxml"))
    assert r.usable and r.warnings == [] and r.container == "musicxml"
    sc = r.score
    assert (sc.title, sc.part_name, sc.key_label, sc.meter, sc.clef, sc.sounding_shift) == ("C Major Steps", "Flute", "C", "4/4", "treble", 0)
    assert notes(sc) == [("C4", F(1), False, False), ("D4", F(1), False, False), ("E4", F(1), False, False), ("F4", F(1), False, False),
                         ("G4", F(2), False, False), ("rest", F(1), False, False), ("C5", F(1), False, False)]
    assert [(m.filled, m.pickup) for m in sc.measures] == [(F(4), False), (F(4), False)]
    assert mx.to_abc(sc).endswith("K:C clef=treble\nC4 D4 E4 F4 | G8 z4 c4 |]")


def test_pickup_tie_dotted_sixteenth_rest_natural_and_chord_symbols():
    r = mx.parse_musicxml(read("bb_pickup_ties_3_4.musicxml"))
    assert r.usable, r.blocking
    sc = r.score
    assert (sc.key_label, sc.meter, sc.composer) == ("Bb", "3/4", "Fixture")
    assert notes(sc) == [("F4", F(1), False, False), ("Bb4", F(3, 2), False, False), ("C5", F(1, 2), False, False),
                         ("D5", F(1), True, False), ("D5", F(1, 2), False, True), ("rest", F(1, 4), False, False),
                         ("Eb5", F(1, 4), False, False), ("E5", F(1), False, False), ("F5", F(1), False, False), ("Bb4", F(2), False, False)]
    assert [(m.label, m.filled, m.pickup) for m in sc.measures] == [("0", F(1), True), ("1", F(3), False), ("2", F(3), False),
                                                                    ("3", F(2), False)]
    assert [w["code"] for w in r.warnings] == ["short_last_bar"]                      # the last bar balances the pickup: said, not hidden
    assert [(h["measure"], h["beat"], h["text"]) for h in sc.harmonies] == [(1, F(0), "Bb"), (2, F(0), "F7")]
    abc = mx.to_abc(sc)
    # E natural against the Bb key signature is marked; the tie crosses the bar line; the 16th rest is kept
    assert abc.endswith('K:Bb clef=treble\nF4 | "Bb"B6 c2 d4- | "F7"d2 ze =e4 f4 | B8 |]')
    heard = [(n["name"], n["duration"]) for n in mx.sounding_notes(sc)]
    assert heard[3] == ("D", F(3, 2))                                                 # tied D5 heard once, a dotted quarter long


@pytest.mark.parametrize("name", ["alto_fsharp_minor_6_8.musicxml", "alto_fsharp_minor_6_8.mxl"])
def test_alto_part_in_f_sharp_minor_6_8_from_xml_and_mxl(name):
    r = mx.parse_musicxml(read(name))
    assert r.usable and r.container == ("mxl" if name.endswith(".mxl") else "musicxml")
    sc = r.score
    assert (sc.key_label, sc.meter, sc.transpose_chromatic, sc.transpose_diatonic) == ("F#m", "6/8", -9, -5)
    assert notes(sc) == [("F#4", F(3, 2), False, False), ("G#4", F(1, 2), False, False), ("A4", F(1, 2), False, False),
                         ("B4", F(1, 2), False, False), ("E#4", F(1), False, False), ("F#4", F(1, 2), False, False),
                         ("rest", F(1, 2), False, False), ("C#5", F(1), False, False)]
    assert [w["code"] for w in r.warnings] == ["markings_not_imported"] and "1 articulations" in r.warnings[0]["message"]
    assert mx.to_abc(sc).endswith("K:F#m clef=treble\nF6 G2A2B2 | ^E4F2 z2c4 |]")    # E# marked; beamed in dotted-quarter beats
    assert mx.transposition_text(sc) == "Written for a transposing instrument: it sounds a major 6th lower than written."
    assert ei.concert_key_of(sc) == "Am"


def test_the_drawn_pitches_are_the_files_pitches():
    from music_coach_ami.scale_engine import abc_pitch_classes

    for name in ("c_major_steps_4_4.musicxml", "bb_pickup_ties_3_4.musicxml", "alto_fsharp_minor_6_8.mxl"):
        sc = mx.parse_musicxml(read(name)).score
        want = [n.midi % 12 for n in sc.notes if not n.rest]
        assert abc_pitch_classes(mx.to_abc(sc)) == want, name


# ------------------------------------------------------------------------------------------------- unsupported / blocked
def score(measures: str, *, attrs: str = "<divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time>",
          parts: str = "", partlist: str = "") -> bytes:
    return (f'<?xml version="1.0"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Lead</part-name></score-part>'
            f'{partlist}</part-list><part id="P1"><measure number="1"><attributes>{attrs}</attributes>{measures}</part>{parts}'
            f'</score-partwise>').encode()


def n(step="C", octave=4, dur=1, extra="", voice=1, alter=""):
    a = f"<alter>{alter}</alter>" if alter != "" else ""
    return f"<note>{extra}<pitch><step>{step}</step>{a}<octave>{octave}</octave></pitch><duration>{dur}</duration><voice>{voice}</voice></note>"


FOUR = n() * 4 + "</measure>"


@pytest.mark.parametrize(("body", "code"), [
    (n() + n("E", extra="<chord/>") + n() * 3 + "</measure>", "chords"),
    (n() * 4 + "<backup><duration>4</duration></backup>" + n("G", voice=2, dur=4) + "</measure>", "multiple_voices"),
    (n(extra="<grace/>", dur=0) + FOUR, "grace_notes"),
    (n() * 4 + '</measure><measure number="2"><attributes><key><fifths>2</fifths></key></attributes>' + FOUR, "key_change"),
    (n() * 4 + '</measure><measure number="2"><attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>'
     + n() * 3 + "</measure>", "time_change"),
    (n() * 5 + "</measure>", "overfull_0"),
    (n() * 4 + '</measure><measure number="2">' + n() * 2 + '</measure><measure number="3">' + FOUR, "underfull_1"),
    (n(extra='<tie type="start"/>') + n("D") + n() * 2 + "</measure>", "broken_tie"),
])
def test_what_cannot_be_used_yet_blocks_and_says_why(body, code):
    r = mx.parse_musicxml(score(body))
    assert r.ok and not r.usable
    assert code in [b["code"] for b in r.blocking], r.blocking
    assert all(b["message"] for b in r.blocking)


def test_triplets_are_blocked_not_mistimed():
    trip = "".join(f"<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice><type>eighth</type>"
                   f"<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification></note>"
                   for _ in range(3))
    r = mx.parse_musicxml(score(trip + n() * 3 + "</measure>", attrs="<divisions>3</divisions><time><beats>4</beats><beat-type>4</beat-type></time>"))
    assert "tuplets" in [b["code"] for b in r.blocking]


def test_other_parts_lyrics_and_markings_are_listed_not_silently_dropped():
    lyric = n(extra="").replace("</note>", "<lyric><text>la</text></lyric></note>")
    body = lyric + n() * 3 + '<direction><direction-type><dynamics><f/></dynamics></direction-type></direction></measure>'
    r = mx.parse_musicxml(score(body, partlist='<score-part id="P2"><part-name>Bass</part-name></score-part>',
                                parts='<part id="P2"><measure number="1">' + FOUR + "</part>"))
    assert r.usable
    msgs = {w["code"]: w["message"] for w in r.warnings}
    assert "Bass" in msgs["other_parts"] and "only the first (Lead)" in msgs["other_parts"]
    assert "1 lyrics" in msgs["markings_not_imported"] and "1 dynamics" in msgs["markings_not_imported"]


# ------------------------------------------------------------------------------------------------------------- safety
@pytest.mark.parametrize(("data", "code"), [
    (b'<?xml version="1.0"?><!DOCTYPE lol [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]><score-partwise>&b;</score-partwise>', "unsafe_xml"),
    (b'<?xml version="1.0"?><!DOCTYPE s [<!ENTITY x SYSTEM "file:///etc/passwd">]><score-partwise><work><work-title>&x;</work-title></work></score-partwise>',
     "unsafe_xml"),
    (b'<?xml version="1.0"?><!DOCTYPE score-partwise [<!ELEMENT a ANY>]><score-partwise/>', "unsafe_xml"),
    (b"<score-partwise><part-list></part-list><part id='P1'><measure", "invalid_xml"),
    (b"<?xml version='1.0'?><notes>not a score</notes>", "not_musicxml"),
    (b"<?xml version='1.0'?><score-timewise version='4.0'></score-timewise>", "unsupported_layout"),
    (b"", "empty"),
    (b"%PDF-1.4 not xml", "not_musicxml"),
])
def test_unsafe_or_unreadable_files_are_refused(data, code):
    r = mx.parse_musicxml(data)
    assert (r.ok, r.error) == (False, code), r.message


def test_size_limits():
    big = b"<?xml version='1.0'?><score-partwise>" + b" " * (mx.MAX_FILE_BYTES + 1) + b"</score-partwise>"
    assert mx.parse_musicxml(big).error == "too_large"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:              # a zip bomb: tiny compressed, 13 MB inflated
        z.writestr("score.musicxml", b"<score-partwise>" + b"\n" * (13 * 1024 * 1024))
    assert len(buf.getvalue()) < mx.MAX_FILE_BYTES
    assert mx.parse_musicxml(buf.getvalue()).error == "too_large"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a.musicxml", read("c_major_steps_4_4.musicxml"))
        for i in range(mx.MAX_ZIP_MEMBERS):
            z.writestr(f"junk/{i}.txt", b"x")
    assert mx.parse_musicxml(buf.getvalue()).error == "unsafe_mxl"


def test_the_mxl_rootfile_comes_from_its_container():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="real/score.xml"/></rootfiles></container>')
        z.writestr("decoy.xml", score(n("B") * 4 + "</measure>"))
        z.writestr("real/score.xml", read("c_major_steps_4_4.musicxml"))
    r = mx.parse_musicxml(buf.getvalue())
    assert r.usable and r.score.title == "C Major Steps"


# ------------------------------------------------------------------------------------------------------- upload storage
def test_upload_validation_keeps_the_original_and_its_type(tmp_path, monkeypatch):
    import media_storage

    for name, mime, ext in (("c_major_steps_4_4.musicxml", mx.MUSICXML_MIME, ".musicxml"), ("alto_fsharp_minor_6_8.mxl", mx.MXL_MIME, ".mxl")):
        raw, got, err = media_storage.validate_document_bytes(read(name))
        assert (got, err) == (mime, "") and raw == read(name)
        assert media_storage.song_document_relpath("doc1", mime).endswith(ext)
    assert media_storage.song_document_relpath("doc1", "application/pdf").endswith(".pdf")          # PDFs and photos unchanged
    raw, got, err = media_storage.validate_document_bytes(b'<?xml version="1.0"?><!DOCTYPE s [<!ENTITY x "y">]><score-partwise/>')
    assert raw is None and err == "musicxml_unsafe_xml"


# ------------------------------------------------------------------------------------------------- review corrections
def test_corrections_change_exactly_what_the_musician_changed():
    import song_document_musicxml as ui

    sc = mx.parse_musicxml(read("c_major_steps_4_4.musicxml")).score
    table = ui._note_rows(sc)
    assert [(r["Bar"], r["Beat"], r["Pitch"], r["Length"]) for r in table][:2] == [("1", 1.0, "C4", "quarter"), ("1", 2.0, "D4", "quarter")]
    table[2]["Pitch"] = "Eb4"                                     # E4 -> Eb4
    table[4]["Length"] = "dotted quarter"                         # G4 half -> dotted quarter ...
    table[5]["Length"] = "eighth"                                 # ... rest quarter -> eighth (bar 2 still 4 beats)
    table[5]["Pitch"] = "rest"
    table[6]["Length"] = "half"                                   # C5 quarter -> half: bar 2 now 1.5 + 0.5 + 2 = 4
    fixed, changes = ui.apply_corrections(sc, table, key_label="F", meter="4/4")
    assert changes == ["Note 3 (bar 1): E4 → Eb4", "Note 5 (bar 2): length half → dotted quarter", "Note 6 (bar 2): length quarter → eighth",
                       "Note 7 (bar 2): length quarter → half", "Key signature: C → F"]
    assert [(f"{n.name}{n.octave}" if not n.rest else "rest", n.beat, n.duration) for n in fixed.notes[4:]] == [
        ("G4", F(0), F(3, 2)), ("rest", F(3, 2), F(1, 2)), ("C5", F(2), F(2))]
    assert fixed.key_label == "F" and sc.key_label == "C"           # the original read is untouched
    warnings, blocking = ui.recheck(fixed, [])
    assert blocking == []
    table[6]["Length"] = "whole"                                    # now bar 2 is overfull: blocked again, said in words
    fixed2, _ = ui.apply_corrections(sc, table, key_label="C", meter="4/4")
    assert [b["code"] for b in ui.recheck(fixed2, [])[1]] == ["overfull_1"]
    with pytest.raises(ValueError):
        ui.apply_corrections(sc, [dict(r, Pitch="H9") if i == 0 else r for i, r in enumerate(table)], key_label="C", meter="4/4")
    assert ui.parse_pitch("F#4") == ("F", 1, 4) and ui.parse_pitch("Bb3") == ("B", -1, 3) and ui.parse_pitch("rest") is None


# ------------------------------------------------------------------------------------------------------------ AMI
def _session(**kw):
    return {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", **kw}


SOURCE = {"document_id": "doc-alto", "filename": "alto_fsharp_minor_6_8.mxl", "sha256": "abc", "title": "Alto line", "song_title": "Recorda Me"}
HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
RM = {"level": "Intermediate", "bpm": 96, "display_key": "Am", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
      "chart_sections": {"Head": HEAD}, "chart_sections_key": "Am"}


def _alto_ex(session):
    sc = mx.parse_musicxml(read("alto_fsharp_minor_6_8.mxl")).score
    return ei.build_exercise(sc, source=SOURCE, session=session, corrected=False, warnings=[])


def test_the_exercise_is_the_files_melody_with_its_context():
    s = _session(instrument="Saxophone", selected_transposing_instrument="Alto saxophone (Eb)")
    exd = _alto_ex(s)
    assert exd["engine"] == ei.ENGINE and exd["intent"]["vocabulary"] == "imported_melody"
    assert (exd["context"]["concert_key"], exd["context"]["written_key"], exd["context"]["transposition_semitones"]) == ("Am", "F#m", 9)
    assert exd["notes"] == ["F#", "G#", "A", "B", "E#", "F#", "C#"]          # as heard (rests out), spelled as the file spells them
    assert exd["midi"] == [57, 59, 60, 62, 56, 57, 64]                         # concert: written minus a major 6th
    assert ei.render(exd) == exd["provenance"]["abc"] and exd["provenance"]["document_id"] == "doc-alto"
    assert "reads like your Alto Saxophone" in ei.instrument_note(ei.score_of(exd), ei.player_context(s))


def test_selecting_never_replaces_and_accepting_adds_a_version_that_undo_reverses():
    from music_coach_ami.pipeline import run_coach_submit

    s = _session(instrument="Saxophone", selected_transposing_instrument="Alto saxophone (Eb)")
    run_coach_submit("Give me a lick over the ii-V-I in bar 12", s, ami_ctx={**RM, "instrument": "Saxophone"})
    before = cs.current_version(s)["exercise"]["id"]                       # an existing, stored AMI exercise
    exd = _alto_ex(s)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd), label="Imported")
    assert cs.current_version(s)["exercise"]["id"] == exd["id"]
    r = run_coach_submit("Explain the intervals in this imported melody", s, ami_ctx={**RM, "instrument": "Saxophone"})[1]
    text = r.direct_answer + "\n" + "\n".join(r.practice_steps)
    for line in ("F#4 → G#4: major 2nd up", "G#4 → A4: minor 2nd up", "B4 → E#4: diminished 5th down",
                 "E#4 → F#4: minor 2nd up", "F#4 → C#5: perfect 5th up (after a rest)"):
        assert line in text, text
    assert "I didn't write them" in text and r.notation_abc == ei.render(exd)
    # Stage E made transposition supported; a change that is still not available is refused in words and leaves it as it is
    r2 = run_coach_submit("Reharmonize it with tritone substitutions", s, ami_ctx={**RM, "instrument": "Saxophone"})[1]
    assert "isn't available yet" in r2.direct_answer and cs.current_version(s)["exercise"]["id"] == exd["id"]
    run_coach_submit("Undo", s, ami_ctx={**RM, "instrument": "Saxophone"})
    assert cs.current_version(s)["exercise"]["id"] == before


def test_notes_range_and_rhythm_questions():
    from music_coach_ami.pipeline import run_coach_submit

    s = _session(instrument="Trumpet")
    sc = mx.parse_musicxml(read("bb_pickup_ties_3_4.musicxml")).score
    exd = ei.build_exercise(sc, source={**SOURCE, "song_title": "Recorda Me"}, session=s, corrected=False, warnings=[])
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    r = run_coach_submit("What notes are in this melody?", s, ami_ctx={**RM, "instrument": "Trumpet"})[1]
    steps = "\n".join(r.practice_steps)
    assert "Pickup: F4 quarter" in steps and "Bar 1: Bb4 dotted quarter, C5 eighth, D5 quarter (tied →)" in steps
    assert "Bar 2: D5 eighth, rest 16th, Eb5 16th, E5 quarter, F5 quarter" in steps
    r = run_coach_submit("What is the range of this melody?", s, ami_ctx={**RM, "instrument": "Trumpet"})[1]
    assert "**Range:** F4 to F5 (octave)." in "\n".join(r.practice_steps)
    r = run_coach_submit("Explain the rhythm of this melody", s, ami_ctx={**RM, "instrument": "Trumpet"})[1]
    assert "shortest note a 16th, longest a half; 1 rest, 1 tie" in "\n".join(r.practice_steps)


def test_an_imported_melody_for_another_song_is_not_reused():
    from music_coach_ami.pipeline import run_coach_submit

    s = _session(instrument="Saxophone", selected_transposing_instrument="Alto saxophone (Eb)")
    exd = _alto_ex(s)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    other = {**RM, "active_song": {"title": "Blue Bossa", "key": "Cm", "default_key": "Cm"}, "instrument": "Saxophone"}
    r = run_coach_submit("Transpose it up a step", s, ami_ctx=other)[1]
    assert "built for **Recorda Me**" in r.direct_answer


@pytest.mark.parametrize(("a", "b", "want"), [
    (("C", 4, 60), ("Eb", 4, 63), ("minor 3rd", "up")), (("F#", 4, 66), ("E#", 4, 65), ("minor 2nd", "down")),
    (("B", 4, 71), ("E#", 4, 65), ("diminished 5th", "down")), (("C", 4, 60), ("C", 5, 72), ("octave", "up")),
    (("C", 4, 60), ("D", 5, 74), ("major 9th", "up")), (("Eb", 5, 75), ("E", 5, 76), ("augmented unison", "up")),
    (("G", 4, 67), ("G", 4, 67), ("repeated note", "")), (("A", 3, 57), ("G#", 4, 68), ("major 7th", "up")),
])
def test_interval_names_follow_the_spelling(a, b, want):
    mk = lambda t: {"name": t[0], "octave": t[1], "midi": t[2]}
    assert ei.interval_name(mk(a), mk(b)) == want
