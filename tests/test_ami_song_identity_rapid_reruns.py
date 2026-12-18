"""Song identity across rapid reruns (Stage C2 follow-up, 2026-12-02).

In one Key Cycling browser run the active song switched to the default song ("Say") between two quick reruns - written by the
app's shared state restoration, not by AMI (cause not confirmed; see the Stage D report). Whatever writes a wrong song, the AMI side
must fail safe: the passage loop and the exercise hand-off are dropped for the other song and NOT silently resurrected when the
identity flips back, Backing draws no AMI notation for a song it was not built for, and the stored AMI exercise keeps its own song
(never relabelled), so a revision asked under the wrong song is refused in words.
"""

from __future__ import annotations

import pytest

import ami_backing_exercise as abe
import backing_bar_range as bbr
from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

RECORDA = "pk::Jazz\x1fRecorda Me — Joe Henderson"
SAY = "pk::Pop\x1fSay — John Mayer"
HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
CTX = {"level": "Advanced", "bpm": 112, "display_key": "Am", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
       "chart_sections": {"Head": HEAD}, "chart_sections_key": "Am", "instrument": "Saxophone"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


class FakeSt:
    def __init__(self, session):
        self.session_state = session
        self.drawn: list[str] = []
        self.said: list[str] = []

    def markdown(self, text, **_kw):
        self.said.append(text)

    info = markdown

    def expander(self, *_a, **_kw):          # the exercise is a panel that can be closed (2026-12-10)
        from contextlib import nullcontext

        return nullcontext()

    def button(self, *_a, **_kw):
        return False


def _handed_over():
    s = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Saxophone",
         "selected_transposing_instrument": "Alto saxophone (Eb)"}
    run_coach_submit("Give me a lick over the ii-V-I in bar 12", s, ami_ctx=CTX)
    ex = cs.current_version(s)["exercise"]
    abe.begin_handoff(s, exercise=ex, song_identity=RECORDA, tempo_bpm=112)
    return s, ex


def _rerun(s, identity):
    """What one Backing render does with the AMI state: consume the hand-off, decide the bar range, draw (or not)."""
    rng = bbr.active(s, song_identity=identity, selected_section_names=["Head"])
    st = FakeSt(s)
    shown = abe.render_on_backing(st, song_identity=identity, follow_timeline=None,
                                  render_abc_fn=lambda abc, **kw: st.drawn.append(abc))
    return rng, shown, st


def test_a_wrong_song_between_reruns_drops_the_passage_and_never_resurrects_it():
    s, ex = _handed_over()
    seen = []
    for identity in (RECORDA, RECORDA, SAY, RECORDA, RECORDA):
        rng, shown, st = _rerun(s, identity)
        seen.append((identity is RECORDA, bool(rng), shown, len(st.drawn)))
    assert seen == [(True, True, True, 1), (True, True, True, 1),          # the passage plays and is drawn for its own song
                    (False, False, False, 0),                              # the wrong song: nothing of AMI's is used or drawn
                    (True, False, False, 0), (True, False, False, 0)]      # back again: not silently resurrected - hand over again
    assert bbr.RANGE_KEY not in s and abe.ACTIVE_KEY not in s and abe.PENDING_KEY not in s


def test_the_exercise_keeps_its_own_song_and_a_revision_under_the_wrong_song_is_refused():
    s, ex = _handed_over()
    _rerun(s, SAY)
    kept = cs.current_version(s)["exercise"]
    assert kept["id"] == ex["id"] and kept["context"]["song_title"] == "Recorda Me"
    assert kept["provenance"]["passage"]["first_bar"] == 12
    other = {**CTX, "active_song": {"title": "Say", "key": "Bb", "default_key": "Bb"}}
    r = run_coach_submit("Make it harder", s, ami_ctx=other)[1]
    assert "built for **Recorda Me**" in r.direct_answer
    assert cs.current_version(s)["exercise"]["id"] == ex["id"]


def test_the_wrong_song_never_gets_the_passage_take():
    s, _ex = _handed_over()
    assert bbr.scope_signature(["Head"], bbr.active(s, song_identity=RECORDA, selected_section_names=["Head"])) == ("Head", ("bars", 12, 13))
    assert bbr.scope_signature(["Head"], bbr.active(s, song_identity=SAY, selected_section_names=["Head"])) == ("Head",)
