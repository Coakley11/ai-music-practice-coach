"""Music AMI voice input: spoken words become editable question text - tidied visibly, applied once, never submitted."""

from __future__ import annotations

from pathlib import Path

import pytest

import ami_voice_input as vi

TITLES = ("Recorda Me", "Blue Bossa", "All the Things You Are", "Don't Know Why", "Take Five", "Autumn Leaves")


@pytest.mark.parametrize("heard, written", [
    ("Transpose it to B flat major", "Transpose it to Bb major"),
    ("transpose it to b flat major", "transpose it to Bb major"),
    ("give me a C sharp minor arpeggio", "give me a C# minor arpeggio"),
    ("an E-flat blues scale", "an Eb blues scale"),
    ("show me the A flat and D flat chords", "show me the Ab and Db chords"),
    ("play a flat note here", "play a flat note here"),                     # the article "a" is not A-flat
    ("what is a two five one in Recorda Me", "what is a ii-V-I in Recorda Me"),
    ("what is a 2 5 1", "what is a ii-V-I"),
    ("practice the 251", "practice the ii-V-I"),
    ("one six two five in F", "I-vi-ii-V in F"),
    ("start at bar 251", "start at bar 251"),                               # a bar number is not a progression
    ("what notes are in D minor seven flat five", "what notes are in Dm7b5"),
    ("B half diminished", "Bm7b5"),
    ("C diminished seventh", "C diminished seventh"),                       # AMI refuses this honestly but misreads "Cdim7"
    ("B flat major seventh arpeggio", "Bbmaj7 arpeggio"),
    ("A minor 7 to D 7", "Am7 to D7"),
    ("G seven", "G7"),
    ("C7 flat 9", "C7b9"),
    ("G 7 bars of swing", "G 7 bars of swing"),
    ("the C major scale", "the C major scale"),
    ("How do I use a diminished seventh chord in all the things you are", "How do I use a diminished seventh chord in all the things you are"),
])
def test_musical_words(heard, written):
    assert vi.normalize(heard, TITLES)[0] == written


def test_song_titles_only_fix_splitting_and_punctuation():
    assert vi.normalize("a lick for record a me", TITLES)[0] == "a lick for Recorda Me"
    assert vi.normalize("dont know why chords", TITLES)[0] == "Don't Know Why chords"
    assert vi.normalize("blue bossa in C", TITLES)[0] == "blue bossa in C"          # heard right: left as heard
    assert vi.normalize("take five minutes", TITLES)[0] == "take five minutes"


def test_every_rewrite_is_listed():
    text, changes = vi.normalize("what is a two five one in record a me in B flat", TITLES)
    assert text == "what is a ii-V-I in Recorda Me in Bb"
    assert ("two five one", "ii-V-I") in changes and ("record a me", "Recorda Me") in changes and ("B flat", "Bb") in changes
    assert vi.normalize("what is a tritone", TITLES) == ("what is a tritone", [])


def test_typed_text_is_kept_and_speech_appended():
    assert vi.merge("", "what is a tritone") == "What is a tritone"
    assert vi.merge("In Blue Bossa,", "what is the ii-V-I") == "In Blue Bossa, what is the ii-V-I"
    assert vi.merge("typed", "") == "typed"


def test_a_transcript_is_applied_once_and_only_to_its_own_box():
    ss: dict = {"q1": "In Blue Bossa,"}
    val = {"id": "t-1", "text": "show me the B flat major seventh arpeggio", "context": "q1"}
    assert vi.apply_transcript(ss, val, question_key="q1", surface="main") is True
    assert ss["q1"] == "In Blue Bossa, show me the Bbmaj7 arpeggio"
    for _ in range(3):                                                   # reruns hand the same value back
        assert vi.apply_transcript(ss, dict(val), question_key="q1", surface="main") is False
    assert ss["q1"] == "In Blue Bossa, show me the Bbmaj7 arpeggio"
    stale = {"id": "t-2", "text": "this was for the old box", "context": "q0"}
    assert vi.apply_transcript(ss, stale, question_key="q1", surface="main") is False
    assert ss["q1"] == "In Blue Bossa, show me the Bbmaj7 arpeggio" and "q0" not in ss
    assert not vi.apply_transcript(ss, {"id": "", "text": "x", "context": "q1"}, question_key="q1", surface="main")
    assert not vi.apply_transcript(ss, None, question_key="q1", surface="main")


def test_undo_restores_exactly_and_never_eats_later_typing():
    ss: dict = {"q1": "typed"}
    vi.apply_transcript(ss, {"id": "a", "text": "and spoken", "context": "q1"}, question_key="q1", surface="main")
    vi._undo(ss, "main")
    assert ss["q1"] == "typed"
    vi.apply_transcript(ss, {"id": "b", "text": "and spoken", "context": "q1"}, question_key="q1", surface="main")
    ss["q1"] = "typed and spoken, then edited by hand"
    vi._undo(ss, "main")
    assert ss["q1"] == "typed and spoken, then edited by hand"


def test_the_id_memory_is_bounded():
    ss: dict = {}
    for i in range(200):
        vi.apply_transcript(ss, {"id": f"t{i}", "text": "x", "context": "q"}, question_key="q", surface="main")
    assert len(ss[vi.APPLIED_KEY]) == vi._MAX_IDS


def test_kill_switch(monkeypatch):
    monkeypatch.setenv("MUSIC_AMI_VOICE", "0")
    assert not vi.voice_enabled()
    monkeypatch.delenv("MUSIC_AMI_VOICE")
    assert vi.voice_enabled()


def test_the_component_sends_text_only_and_never_submits():
    html = (Path(vi.__file__).resolve().parent / "ami_voice_input_component" / "index.html").read_text(encoding="utf-8")
    assert "getUserMedia" not in html and "MediaRecorder" not in html and "fetch(" not in html and "XMLHttpRequest" not in html
    assert html.count("streamlit:setComponentValue") == 1
    # states the musician asked for (acceptance test 2026-12-02): ready / recording + Finish speaking / processing / added
    for label in ("Speak a question", "Finish speaking", "Processing speech…", "Speech added — review and send."):
        assert label in html
    assert ">Stop<" not in html and '"Stop"' not in html
    for msg in ("not-allowed", "audio-capture", "network", "no-speech", "isn't available in this browser"):
        assert msg in html


def test_tidied_accidentals_reach_the_right_answer(monkeypatch, tmp_path):
    """Spoken "B flat" / "C sharp" are written as Bb / C#, which AMI reads correctly (written out, it falls back to the song's key)."""
    import suite_auth
    import suite_workspace
    from music_coach_ami.claude_client import AnthropicTransport
    from music_coach_ami.pipeline import run_coach_submit

    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))
    monkeypatch.setattr(suite_workspace, "DATA_DIR", tmp_path)
    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: False)
    ctx = {"level": "Intermediate", "bpm": 96, "display_key": "Am", "instrument": "Saxophone",
           "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"}}
    for heard, concert in (("Give me a B flat major scale", "Concert key Bb"), ("Give me a C sharp minor arpeggio", "Concert key C#m")):
        written, _ = vi.normalize(heard, TITLES)
        s = {"_suite_auth_user_id": "u", suite_workspace.SESSION_KEY: "voice", "instrument": "Saxophone"}
        r = run_coach_submit(written, s, ami_ctx=ctx)[1]
        assert concert in r.direct_answer, (written, r.direct_answer[:200])


def test_catalog_titles_include_real_songs():
    titles = vi.catalog_titles()
    assert "Recorda Me" in titles and "Blue Bossa" in titles


def test_after_speech_the_question_is_shown_once_with_an_undo_arrow():
    """The transcript lives only in the editable box; above it there is just "↩️ Undo voice text" (no "Heard: ..." copy)."""
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st

        import ami_voice_input as vi

        ss = st.session_state
        if not ss.get("_seeded"):
            ss["_seeded"] = True
            ss["qk"] = "In Blue Bossa,"
            vi.apply_transcript(ss, {"id": "t1", "text": "show me the B flat major seventh arpeggio", "context": "qk"},
                                question_key="qk", surface="page")
        vi.render_voice_input(st, ss, question_key="qk", surface="page", page_suffix="p")
        st.text_area("Question", key="qk")

    at = AppTest.from_function(app).run(timeout=60)
    assert not at.exception
    assert at.text_area[0].value == "In Blue Bossa, show me the Bbmaj7 arpeggio"
    shown = [c.value for c in at.caption] + [m.value for m in at.markdown]
    assert not any("arpeggio" in v or "Heard" in v for v in shown), shown
    assert [b.label for b in at.button] == ["↩️ Undo voice text"]
    at.button[0].click().run(timeout=60)
    assert at.text_area[0].value == "In Blue Bossa,"
    assert not at.button                                                 # nothing left to undo


def test_the_control_renders_in_a_real_streamlit_run_above_the_box():
    """A component takes no callback ``args=`` (it would be sent to the browser as JSON and fail); found in the first browser run."""
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st

        import ami_voice_input as vi

        vi.render_voice_input(st, st.session_state, question_key="qk", surface="page", page_suffix="p")
        st.text_area("Question", key="qk")
        st.write("error=" + str(st.session_state.get("_ami_voice_render_error")))

    at = AppTest.from_function(app).run(timeout=60)
    assert not at.exception
    assert [m.value for m in at.markdown] == ["error=None"]
    assert [e.proto.component_name for e in at.get("component_instance")] == ["ami_voice_input.ami_voice_input"]
