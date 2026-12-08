"""AMI M2 revision (owner 2026-12-07): the key in "transpose this to C minor" is read in the frame the player sees (Written Key Charts:
the written key; Shape Key Charts: the guitar shape key with the capo kept; otherwise concert; "concert" / "Practice Key" always
concert), and Practice with Backing makes the exercise's SOUNDING key the session Practice Key - never back to an unrelated key.
Independent checks: expected keys are hand-computed from the instruments' published transpositions (tenor sounds a major ninth below
written, alto a major sixth below) and the capo fret arithmetic."""

from __future__ import annotations

import pytest

import ami_backing_exercise as abe
from music_coach_ami import conversation_state as cs
from music_coach_ami import key_request_frame as krf
from tests.test_ami_m2_section_head_and_title import HEAD_CTX
from tests.test_ami_song_improv_editable import _ask, _no_live_api, _session  # noqa: F401

LETTER = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _pc(name):
    return (LETTER[name[0]] + name.count("#") - name.count("b")) % 12


def _sess(kind="tenor", written=True, **extra):
    s = _session(kind)
    s.update(practice_key="Am", display_key="Am", show_chart_in_instrument_key=written, **extra)
    return s


def _ex(s):
    return cs.current_version(s)["exercise"]


def _improv(s, ctx=HEAD_CTX):
    r = _ask(s, "Create a four-bar improvisation over the Head", ctx)
    assert r.diagnostics.get("song_improv_exercise") is True, r.direct_answer[:200]
    return _ex(s)


# --------------------------------------------------------------------------------------------------------- the frame alone
@pytest.mark.parametrize("kind, written, q, frame, concert", [
    ("tenor", True, "Transpose this exercise to C minor", "written", "Bb"),        # C written on tenor sounds Bb
    ("alto", True, "Transpose this exercise to C minor", "written", "Eb"),         # C written on alto sounds Eb
    ("tenor", False, "Transpose this exercise to C minor", "concert", "C"),        # concert chart view
    ("tenor", True, "Transpose this exercise to C minor Practice Key", "concert", "C"),
    ("tenor", True, "Transpose it to concert C minor", "concert", "C"),
    ("alto", False, "Transpose it to written C minor", "written", "Eb"),           # 'written' names its frame outright
])
def test_the_frame_follows_the_chart_view_unless_named(kind, written, q, frame, concert):
    f = krf.frame_for(q, _sess(kind, written))
    assert f.frame == frame
    assert f.concert_pc(_pc("C")) == _pc(concert)


def test_piano_is_always_concert():
    s = {"instrument": "Piano", "display_key": "Am", "show_chart_in_instrument_key": True}
    f = krf.frame_for("Transpose it to C minor", s)
    assert f.frame == "concert" and f.concert_pc(0) == 0


@pytest.mark.parametrize("shape_key, live, asked, concert", [
    ("C", "Eb", "A", "C"),     # capo 3 (C shape sounding Eb): an A-shape key sounds C
    ("G", "A", "E", "F#"),     # capo 2: E shape sounds F#
    ("D", "D", "C", "C"),      # capo 0: shape = concert
])
def test_a_guitar_shape_key_sounds_up_by_the_capo(shape_key, live, asked, concert):
    s = {"instrument": "Guitar", "guitar_capo_enabled": True, "guitar_capo_shape_key": shape_key, "display_key": live,
         "practice_key": live}
    f = krf.frame_for(f"Transpose this exercise to {asked}", s)
    assert f.frame == "shape" and f.capo_fret == (_pc(live) - _pc(shape_key)) % 12
    assert f.concert_pc(_pc(asked)) == _pc(concert)
    assert krf.frame_for(f"Transpose this exercise to concert {asked}", s).frame == "concert"
    assert krf.frame_for(f"Transpose this exercise to {asked}", {**s, "guitar_capo_enabled": False}).frame == "concert"


# ------------------------------------------------------------------------------------------------------ the exercise itself
def test_tenor_written_c_minor_sounds_b_flat_minor_and_says_both_keys():
    s = _sess("tenor", True)
    _improv(s)
    r = _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    ex = _ex(s)
    p = ex["provenance"]
    assert p["practice_concert_key"] == "Bbm" and p["written_tonic"] == "C"
    assert p["key_request"]["frame"] == "written" and p["key_request"]["instrument"].startswith("Tenor")
    for c, w in zip(p["concert_events"], p["written_events"]):                    # written = concert + a major ninth
        if c["spelled"] and not str(c["duration"]).startswith("rest"):
            assert (_pc(w["spelled"]) - _pc(c["spelled"])) % 12 == 2
    text = "\n".join(r.practice_steps)
    assert "**C minor** written for Tenor Saxophone" in text and "Practice Key with Backing: **B♭ minor**" in text


def test_tenor_c_minor_practice_key_means_concert_c_minor_written_d_minor():
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor Practice Key", HEAD_CTX)
    p = _ex(s)["provenance"]
    assert p["practice_concert_key"] == "Cm" and p["written_tonic"] == "D"


def test_alto_written_c_minor_sounds_e_flat_minor():
    s = _sess("alto", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    p = _ex(s)["provenance"]
    assert p["practice_concert_key"] == "Ebm" and p["written_tonic"] == "C"


def test_already_in_that_key_names_the_mode_and_the_frame():
    """Cloud browser run 12-08 (390 px): "it is already in C" for a C minor line read as C major."""
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)                          # written C minor = concert B flat minor
    r = _ask(s, "Transpose this exercise to concert B flat minor", HEAD_CTX)
    assert "already sounds in Bb minor (concert)" in r.direct_answer or "already sounds in B♭ minor (concert)" in r.direct_answer
    s.update(instrument="Piano", show_chart_in_instrument_key=False)                  # same key, new instrument: still a version
    r = _ask(s, "Transpose this exercise to B flat minor for piano", {**HEAD_CTX, "instrument": "Piano"})
    assert _ex(s)["context"]["notation_instrument"] == "Piano" and "already" not in r.direct_answer


def test_switching_tenor_to_piano_keeps_the_sounding_key_and_the_tenor_version():
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    tenor = _ex(s)
    s.update(instrument="Piano", show_chart_in_instrument_key=False)
    r = _ask(s, "Transpose this exercise to B♭ minor for piano", {**HEAD_CTX, "instrument": "Piano"})
    piano = _ex(s)
    assert piano["provenance"]["practice_concert_key"] == "Bbm" and int(piano["provenance"]["offset"]) == 0
    assert piano["context"]["notation_instrument"] == "Piano" and "for Piano" in piano["provenance"]["title"]
    assert piano["provenance"]["concert_events"] == tenor["provenance"]["concert_events"]          # the sounding line is canonical
    assert "Tenor Saxophone version stays in the history" in "\n".join(r.practice_steps)
    _ask(s, "Undo", {**HEAD_CTX, "instrument": "Piano"})
    assert _ex(s) == tenor                                                                         # the tenor version, exactly
    _ask(s, "Redo", {**HEAD_CTX, "instrument": "Piano"})
    assert _ex(s) == piano


# ----------------------------------------------------------------------------------------------------------------- Backing
def test_practice_with_backing_sets_the_practice_key_to_the_exercise_sounding_key(monkeypatch):
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr(abe, "live_practice_key", lambda session: "Am")
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    out = abe.adopt_exercise_key(s, _ex(s))
    assert calls == [] and out == {"from": "Am", "to": "Bbm", "changed": True, "queued": True}   # never mid-run (widget exists)
    res = abe.apply_queued_practice_key(s)                                         # the next run, before any key control
    assert calls == ["Bbm"] and res["changed"] is True and res["to"] == "Bbm" and abe.PK_QUEUE_KEY not in s
    assert abe.apply_queued_practice_key(s) is None and calls == ["Bbm"]            # applied once


def test_no_practice_key_write_when_the_exercise_is_already_in_it(monkeypatch):
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr(abe, "live_practice_key", lambda session: "A#m")                # enharmonic of Bbm
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    assert abe.adopt_exercise_key(s, _ex(s))["changed"] is False and calls == []


def test_backing_shows_the_written_line_or_the_concert_line_at_the_same_sounding_key():
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    ex = _ex(s)
    written = abe.project(ex, "Bbm")
    concert = abe.project(ex, "Bbm", concert_view=True)
    assert written["semitones"] == 0 and concert["semitones"] == 0 and concert["concert_key"] == "Bbm"
    assert "K:Cm" in written["abc"] and "K:Bbm" in concert["abc"]
    assert concert["written_events"] == ex["provenance"]["concert_events"]                  # the page shows what sounds
    assert written["written_events"] == ex["provenance"]["written_events"]
    assert abe.written_view_on(s) is True and abe.written_view_on({**s, "show_chart_in_instrument_key": False}) is False
    assert abe.written_view_on({"instrument": "Piano"}) is True


def test_key_cycling_still_moves_the_exercise_from_its_own_key():
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    ex = _ex(s)
    moved = abe.project(ex, "Cm")                                                            # Key Cycling's next key
    assert moved["semitones"] == 2 and "K:Dm" in moved["abc"]
    assert abe.exercise_concert_key(ex) == "Bbm" and abe.same_key("A#m", "Bbm") and not abe.same_key("Am", "C")


# ------------------------------------------------------------------------------------------------- an adapted imported lick
@pytest.mark.parametrize("q, written, concert", [("Transpose it to C minor", True, "Ebm"),          # alto written C = concert Eb
                                                 ("Transpose it to concert C minor", True, "Cm"),
                                                 ("Transpose it to C minor", False, "Cm")])
def test_an_adapted_imported_lick_reads_the_key_in_the_same_frame(q, written, concert):
    from tests.test_ami_imported_e3_adapt import FLUTE, accepted, ask

    s, _ = accepted(session={**FLUTE, "instrument": "Saxophone", "selected_transposing_instrument": "Alto saxophone (Eb)",
                             "show_chart_in_instrument_key": written, "display_key": "Am", "practice_key": "Am"})
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    r = ask(s, q)
    ex = _ex(s)
    assert abe.exercise_concert_key(ex) == concert, r.direct_answer[:200]
    steps = "\n".join(r.practice_steps)
    if written and "concert" not in q:
        assert "**C minor** written for Alto Saxophone" in steps and "**E♭ minor** (concert)" in steps, steps[:400]
    else:
        assert "Practice Key with Backing: **C minor** (concert)" in steps, steps[:400]
    assert "sets the Practice Key to" in "\n".join(r.practice_steps)


# ------------------------------------------------------------------- 12-07 refinements: the card follows the chart view
def test_the_card_follows_written_and_concert_charts_without_a_new_version():
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    ex = _ex(s)
    data = {"practice_with_backing": {"exercise_id": ex["id"]}}
    versions = cs.history(s)["versions"]
    assert abe.card_view(data, s) is None                                         # Written Key Charts on: the stored C minor staff
    s["show_chart_in_instrument_key"] = False
    view = abe.card_view(data, s)
    abc = view["sections"][0]
    assert "K:Bbm" in abc and "concert pitch, B♭ minor" in abc and "Written in" not in abc
    assert "B♭ minor" in view["caption"]
    chords = set(__import__("re").findall(r'"\^?([A-G][^"]*)"', abc))
    concert_chords = {e["chord"] for e in ex["provenance"]["concert_events"] if e.get("chord")}
    assert chords and chords <= concert_chords | {c.lstrip("^") for c in concert_chords}, (chords, concert_chords)
    assert cs.history(s)["versions"] == versions and _ex(s) == ex                 # a display only
    s.update(instrument="Piano")
    assert abe.card_view(data, s) is None or "K:Bbm" in abe.card_view(data, s)["sections"][0]


# ----------------------------------------------------------- 12-07 refinements: an explicit Practice Key command
@pytest.mark.parametrize("q, token", [("Set the Practice Key to C minor now", "Cm"), ("Change my practice key to B-flat minor", "Bbm"),
                                      ("Make E flat my Practice Key", "Eb"), ("set practice key to F#", "F#"),
                                      ("Transpose this exercise to C minor Practice Key", ""), ("What is my Practice Key?", "")])
def test_only_an_explicit_command_names_a_practice_key(q, token):
    from music_coach_ami import practice_key_command as pkc

    assert pkc.parse(q) == token


def test_set_the_practice_key_now_commits_through_backing_and_transposing_does_not(monkeypatch):
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor Practice Key", HEAD_CTX)
    assert calls == []                                                             # a transposition never touches the session key
    r = _ask(s, "Set the Practice Key to C minor now", HEAD_CTX)
    assert calls == [] and s[abe.PK_QUEUE_KEY]["token"] == "Cm"                      # queued; committed as the answer appears
    abe.apply_queued_practice_key(s)
    assert calls == ["Cm"] and r.diagnostics["practice_key_changed"] is True
    assert r.direct_answer.startswith("**Practice Key set to C minor**")
    assert "reads **D minor** written" in "\n".join(r.practice_steps)               # tenor: concert C minor reads D minor


def test_practice_with_backing_key_waits_until_backing_has_taken_the_handoff(monkeypatch):
    """Browser run 12-07: committed in the same run as the hand-off, the song's rebuild on Backing put Am back (staff drawn in Bm, a
    B minor summary line). The key is now committed on the run after Backing consumed the hand-off - with Backing's own write only:
    replaying the key controls' callback switched the song (browser run 12-07, a Backing defect), so it is never called."""
    calls, follow = [], []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr("creative_key_sync.on_sidebar_practice_concert_key_change", lambda: follow.append(1))
    monkeypatch.setattr(abe, "_song_identity", lambda session: "song-a")
    s = {abe.PENDING_KEY: {"song_identity": "song-a"}}
    abe.queue_practice_key(s, "Bbm", reason="practice_with_backing")
    assert abe.apply_queued_practice_key(s) is None and calls == []                    # hand-off not yet taken: wait
    s[abe.ACTIVE_KEY] = s.pop(abe.PENDING_KEY)                                        # Backing consumed it
    res = abe.apply_queued_practice_key(s)
    assert calls == ["Bbm"] and follow == [] and res["changed"] is True
    assert s[abe.ACTIVE_KEY]["practice_key"]["to"] == "Bbm"                            # the Backing badge reads it


def test_a_handoff_backing_never_takes_does_not_hold_the_key_forever(monkeypatch):
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr(abe, "_song_identity", lambda session: "song-a")
    s = {abe.PENDING_KEY: {"song_identity": "song-a"}}
    abe.queue_practice_key(s, "Bbm", reason="practice_with_backing")
    for _ in range(abe._PK_MAX_DEFERRALS):
        assert abe.apply_queued_practice_key(s) is None
    assert abe.apply_queued_practice_key(s)["changed"] is True and calls == ["Bbm"]


def test_an_explicit_key_command_does_not_wait_for_a_handoff(monkeypatch):
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr(abe, "_song_identity", lambda session: "song-a")
    s = {abe.PENDING_KEY: {"song_identity": "song-a"}}
    abe.queue_practice_key(s, "Cm", reason="ami_command")
    assert abe.apply_queued_practice_key(s)["changed"] is True and calls == ["Cm"]


def test_a_key_of_the_other_mode_is_refused_like_the_songs_own_key_control(monkeypatch):
    """Browser run 12-07: "Set the Practice Key to C minor now" on Say (B flat major) ended as C while the answer said C minor. The
    song's key control offers only keys of its mode, so AMI refuses the other mode instead of claiming it."""
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr(abe, "live_practice_key", lambda session: "Bb")
    s = _sess("tenor", True)
    s.update(display_key="Bb", concert_key="Bb")                                     # the key on the song's control: major
    r = _ask(s, "Set the Practice Key to C minor now", HEAD_CTX)
    assert r.diagnostics["practice_key_changed"] is False and "major key" in r.diagnostics["practice_key_refused"]
    assert "stays **B♭ major**" in r.direct_answer and abe.PK_QUEUE_KEY not in s
    assert "C major" in "\n".join(r.practice_steps)
    monkeypatch.setattr(abe, "exercise_concert_key", lambda exd: "Cm")
    out = abe.adopt_exercise_key(s, {})                                               # Practice with Backing: same refusal
    assert out["changed"] is False and "major key" in out["refused"] and abe.PK_QUEUE_KEY not in s
    abe.queue_practice_key(s, "Cm", reason="ami_command")                             # queued, then the song's mode is major
    assert "major key" in abe.apply_queued_practice_key(s)["refused"] and calls == []
    assert abe.practice_key_mode_refusal(s, "Eb") == ""                               # same mode: allowed
    assert abe.practice_key_mode_refusal({}, "Cm") == ""                              # no key on the control: no false refusal


def test_fixed_key_refuses_every_ami_practice_key_change(monkeypatch):
    """Backing 12-07: with Fixed Key on, the key controls' callback puts the old key back - AMI must say so, never claim a change."""
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    monkeypatch.setattr(abe, "practice_key_locked", lambda session: True)
    monkeypatch.setattr(abe, "live_practice_key", lambda session: "Am")
    s = _sess("tenor", True)
    _improv(s)
    _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    out = abe.adopt_exercise_key(s, _ex(s))                                          # Practice with Backing
    assert out["changed"] is False and out["refused"] == abe.FIXED_KEY_REFUSAL and abe.PK_QUEUE_KEY not in s
    r = _ask(s, "Set the Practice Key to C minor now", HEAD_CTX)                       # the explicit command
    assert r.diagnostics["practice_key_changed"] is False and "Fixed Key is on" in r.direct_answer
    abe.queue_practice_key(s, "Cm", reason="ami_command")                             # queued before Fixed Key was turned on
    assert abe.apply_queued_practice_key(s)["refused"] == abe.FIXED_KEY_REFUSAL and calls == []


def test_a_queued_key_is_dropped_when_the_song_changed(monkeypatch):
    calls = []
    monkeypatch.setattr("backing_practice_key_control.commit_backing_practice_key", lambda session, token: calls.append(token) or token)
    ident = iter(["song-a", "song-b"])
    monkeypatch.setattr(abe, "_song_identity", lambda session: next(ident))
    s = {}
    abe.queue_practice_key(s, "Cm", reason="ami_command")
    res = abe.apply_queued_practice_key(s)
    assert calls == [] and res["changed"] is False and "song changed" in res["dropped"]


class _ProxySession(__import__("collections").abc.MutableMapping):
    """Like Streamlit's SessionStateProxy: a MutableMapping that is NOT a dict (browser run 12-07: a dict-only check read it as empty,
    took the default saxophone - alto - for a tenor exercise, and the transposition failed)."""

    def __init__(self, data):
        self._d = dict(data)

    def __getitem__(self, k):
        return self._d[k]

    def __setitem__(self, k, v):
        self._d[k] = v

    def __delitem__(self, k):
        del self._d[k]

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)


@pytest.mark.parametrize("kind, concert, written", [("tenor", "Bbm", "C"), ("alto", "Ebm", "C")])
def test_a_streamlit_like_session_keeps_the_selected_saxophone(kind, concert, written):
    s = _ProxySession(_sess(kind, True))
    _improv(s)
    r = _ask(s, "Transpose this exercise to C minor", HEAD_CTX)
    p = _ex(s)["provenance"]
    assert not r.diagnostics.get("exercise_revision_failed"), r.diagnostics.get("exercise_revision_failure_reason")
    assert p["practice_concert_key"] == concert and p["written_tonic"] == written
    assert "stays in the history" not in "\n".join(r.practice_steps)              # no phantom instrument switch


@pytest.mark.parametrize("q, tonic, mode", [("Transpose this exercise to concert B flat minor", "Bb", "minor"),
                                            ("Transpose it to concert D minor", "D", "minor"),
                                            ("Transpose it to written D minor", "D", "minor"),
                                            ("Transpose this exercise to sounding A minor", "A", "minor"),
                                            ("Transpose it to E-flat major", "Eb", "major"),
                                            ("Transpose it to concert C minor", "C", "minor")])
def test_a_frame_word_before_the_key_is_not_read_as_the_key(q, tonic, mode):
    """Unit test 12-08: "to concert B flat minor" was read as "to C" (the c of "concert") - hidden while every test said C minor."""
    from music_coach_ami import imported_ops as ops

    assert ops.parse(q) == {"kind": "key", "tonic": tonic, "mode": mode}
