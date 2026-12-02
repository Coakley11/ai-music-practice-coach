"""Wrong-music defects found from the 2026-12-01 Karaoke browser round (and identical on dev 06142cd1).

1. "Give me an interval exercise in the song's key" on "Say" (Practice Key B-flat) was written in C major: the scale
   parser's no-tonic fallback won over the coach context's Practice Key.
2. "Give me an E phrygian / F lydian / G mixolydian / B locrian / A blues scale" each came back as a C MAJOR scale from C
   (the single-drill builder did not recognise the mode, or even the tonic). They are now refused honestly, like
   Dorian and the pentatonics already were.
3. After a voice warmup was refused, the chips offered changes to an older piano warmup.
"""

from __future__ import annotations

import re

import pytest

from music_coach_ami import followup_suggestions as fu
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from tests.test_abc_bar_accidentals import read_abc

SAY = {"instrument": "Piano", "level": "Intermediate", "bpm": 82, "display_key": "Bb",
       "active_song": {"title": "Say", "key": "Bb", "default_key": "Bb"},
       "chart_sections": {"Verse": ["Bb", "Gm7", "Ebmaj7", "F"]}, "chart_sections_key": "Bb"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _s(**kw):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", **kw}


def _pcs(resp):
    abc = resp.notation_abc or (resp.notation_abc_sections or [""])[0]
    return {m % 12 for m in read_abc(re.sub(r'"[^"\n]*"', "", abc))}


@pytest.mark.parametrize("q", ["Give me an interval exercise in the song's key", "Give me an interval exercise in the key of this song"])
def test_a_request_with_no_tonic_uses_the_practice_key(q):
    resp = run_coach_submit(q, _s(display_key="Bb", instrument="Piano"), ami_ctx=dict(SAY))[1]
    assert resp is not None and re.search(r"^K:Bb\b", resp.notation_abc, re.M), resp.notation_abc[:120]
    assert _pcs(resp) <= {10, 0, 2, 3, 5, 7, 9}                       # B-flat major notes only


def test_a_minor_practice_key_gives_the_natural_minor():
    ctx = {**SAY, "display_key": "Gm", "active_song": {"title": "X", "key": "Gm"}, "chart_sections_key": "Gm"}
    resp = run_coach_submit("Give me an interval exercise in the song's key", _s(display_key="Gm"), ami_ctx=ctx)[1]
    assert _pcs(resp) <= {7, 9, 10, 0, 2, 3, 5}                       # G natural minor


def test_a_named_key_still_wins():
    resp = run_coach_submit("Give me an interval exercise in D major", _s(display_key="Bb"), ami_ctx=dict(SAY))[1]
    assert _pcs(resp) <= {2, 4, 6, 7, 9, 11, 1}


@pytest.mark.parametrize("q", ["Give me an E phrygian scale", "Give me an F lydian scale", "Give me a G mixolydian scale",
                               "Give me a B locrian scale", "Give me an A blues scale"])
def test_a_mode_this_drill_cannot_spell_is_refused_not_turned_into_c_major(q):
    resp = run_coach_submit(q, _s(), ami_ctx={"instrument": "Flute", "level": "Intermediate"})[1]
    assert resp is None or "C major" not in resp.direct_answer
    assert resp is None or "isn't supported" in resp.direct_answer or not (resp.notation_abc or resp.notation_abc_sections)


def test_ordinary_scales_are_unchanged():
    resp = run_coach_submit("Give me a G minor scale", _s(), ami_ctx={"instrument": "Flute", "level": "Intermediate"})[1]
    assert "G natural minor" in resp.direct_answer and _pcs(resp) == {7, 9, 10, 0, 2, 3, 5}


def test_no_chips_about_an_older_warmup_after_a_refused_voice_warmup():
    s = _s(instrument="Piano", display_key="Bb")
    run_coach_submit("Give me a ten-minute piano warmup", s, ami_ctx=dict(SAY))
    s["instrument"] = "Voice"
    req, resp = run_coach_submit("Give me a warmup for this song", s, ami_ctx={**SAY, "instrument": "Voice"})
    assert resp.diagnostics.get("warmup_failed")
    assert fu.build_suggestions("Give me a warmup for this song", resp, s, fu.song_context_from_request(req)) == []
