"""AMI follow-up suggestions: three next questions after an answer, and a click submits the exact text as the next turn.

What is pinned here:

* The musical logic: key walks (diatonic, chromatic, circle of fourths / fifths), chart-aware chord continuation, one
  suggestion per direction (modify / explore / continue), no repeats of what was already asked, fewer than three
  rather than invented filler.
* Capability: EVERY suggestion generated for a realistic conversation, on six instruments, is submitted through the
  real pipeline from a copy of the session, and must come back as a routed, non-refused answer. A template that AMI
  cannot execute fails this test - that is the "only suggest what AMI can do" guarantee.
* Staleness and ownership: suggestions that depended on the song / instrument / working exercise are withheld once
  those change; the click queue is single-use, ignores a second click, and refuses a queue from another account.
* The real click-to-submit path in Streamlit (AppTest): the Practice-page entry pops the queued suggestion and sends
  it through ``_execute_coach_question_submit``; the next answer is about that exact question and carries new chips.
"""

from __future__ import annotations

import copy
import re

import pytest

from music_coach_ami import conversation_state as conv
from music_coach_ami import followup_suggestions as fu
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


BLUE_BOSSA = {"instrument": "Alto Saxophone", "level": "Intermediate", "focus": "Improvisation",
              "active_song": {"title": "Blue Bossa", "key": "Cm", "default_key": "Cm"},
              "chart_sections": {"A": ["Cm7", "Fm7", "Dm7b5", "G7"]}, "chart_sections_key": "Cm", "bpm": 96, "practice_key_hint": "Cm", "display_key": "Cm"}
# A refusal, a clarifying question or a no-op is NOT an executed suggestion.
_REFUSAL = re.compile(r"can't|couldn't|cannot|no exercise from this conversation|nothing to undo|no generated exercise|isn't supported|"
                      r"No exercise changed|Which exercise number|Already at those settings|revision is unavailable|"
                      r"(?:warmup|exercise) is unchanged|already stored|already applied", re.I)


def _session(ctx):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": ctx.get("practice_key_hint", "C"),
            "instrument": ctx["instrument"], "level": ctx["level"]}


def _ask(session, q, ctx):
    req, resp = run_coach_submit(q, session, ami_ctx=dict(ctx))
    return resp, fu.build_suggestions(q, resp, session, fu.song_context_from_request(req))


def _executes(resp) -> bool:
    if resp is None:
        return False
    diag = resp.diagnostics or {}
    if any(str(k).endswith("_failed") and diag.get(k) for k in diag):
        return False
    return not _REFUSAL.search(resp.direct_answer or "")


def _texts(sugg):
    return [s["text"] for s in sugg]


# ---------------------------------------------------------------- key walks


@pytest.mark.parametrize("qs, expected, pattern", [
    (["Give me a C major scale", "Give me a D major scale", "Give me an E major scale"], "F", "diatonic"),
    (["Give me a G major scale", "Give me an A major scale", "Give me a B major scale"], "C", "diatonic"),
    (["Give me an F major scale", "Give me a G major scale", "Give me an A major scale"], "Bb", "diatonic"),
    (["Give me a C major scale", "Give me a Db major scale", "Give me a D major scale"], "Eb", "chromatic"),
    (["Give me a C major scale", "Give me an F major scale", "Give me a Bb major scale"], "Eb", "circle of fourths"),
    (["Give me a C major scale", "Give me a G major scale", "Give me a D major scale"], "A", "circle of fifths"),
    (["Give me a C major scale", "Give me an F major scale"], "Bb", "circle of fourths"),
    (["Give me ascending sixths in G major", "Give me ascending sixths in C major"], "F", "circle of fourths"),
])
def test_key_walks_are_recognised(qs, expected, pattern):
    seq = fu.detect_key_sequence(qs)
    assert seq is not None and seq["next_name"] == expected and seq["pattern"] == pattern


@pytest.mark.parametrize("qs", [
    ["Give me a C major scale"],                                            # one key is not a walk
    ["Give me a C major scale", "Give me a G minor scale"],                 # different quality
    ["Give me a C major scale", "Give me a D major arpeggio"],              # different exercise
    ["Give me a C major scale", "Explain the notes in this exercise", "Give me a D major scale"],  # interrupted
    ["Give me a C major scale", "Give me an E major scale", "Give me an A major scale"],            # no single rule
])
def test_no_walk_is_invented(qs):
    assert fu.detect_key_sequence(qs) is None


def test_the_walk_drives_the_continue_suggestion_and_other_walks_are_not_assumed():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    for q in ("Give me a C major scale", "Give me a D major scale"):
        _ask(s, q, ctx)
    _, sugg = _ask(s, "Give me an E major scale", ctx)
    assert "Give me an F major scale" in _texts(sugg)          # up the C major scale, not F# (whole tone)
    s = _session(ctx)
    for q in ("Give me a C major scale", "Give me an F major scale"):
        _ask(s, q, ctx)
    _, sugg = _ask(s, "Give me a Bb major scale", ctx)
    assert "Give me an Eb major scale" in _texts(sugg)          # circle of fourths
    s = _session(ctx)
    for q in ("Give me a C major scale", "Give me a Db major scale"):
        _ask(s, q, ctx)
    _, sugg = _ask(s, "Give me a D major scale", ctx)
    assert "Give me an Eb major scale" in _texts(sugg)          # chromatic


# ---------------------------------------------------------------- shape of the suggestions


@pytest.mark.parametrize("q", [
    "Give me an A major scale", "Give me ascending sixths in G major", "Give me a four-note jazz lick",
    "Give me a guide tone line over Cm7", "Give me a ten-minute saxophone warmup",
])
def test_three_distinct_directions_short_and_not_already_asked(q):
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _, sugg = _ask(s, q, ctx)
    assert len(sugg) == 3
    assert [x["kind"] for x in sugg] == ["modify", "explore", "continue"]
    assert len({fu._norm(x["text"]) for x in sugg}) == 3
    assert all(len(x["text"]) <= fu.MAX_CHARS for x in sugg)
    assert fu._norm(q) not in {fu._norm(x["text"]) for x in sugg}


def test_suggestions_follow_the_conversation_instead_of_going_stale():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _, first = _ask(s, "Give me ascending sixths in G major", ctx)
    assert "Make the sixths descending" in _texts(first)
    _, second = _ask(s, "Make the sixths descending", ctx)
    assert "Make the sixths descending" not in _texts(second)
    assert "Make the sixths ascending" in _texts(second)
    assert "Give me descending sixths in A major" in _texts(second)   # the next key keeps the direction just chosen
    _, other = _ask(s, "Give me a four-note jazz lick", ctx)          # an unrelated topic replaces them
    assert not set(_texts(other)) & set(_texts(second))


def test_chart_aware_continuation_names_the_next_chord_of_the_real_chart():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _, sugg = _ask(s, "Give me a guide tone line over Cm7", ctx)
    assert "Give me a guide tone line over Fm7" in _texts(sugg)
    _, sugg = _ask(s, "Give me a guide tone line over Dm7b5", ctx)
    assert "Give me a guide tone line over G7" in _texts(sugg)
    s = _session(ctx)
    _, sugg = _ask(s, "Give me a guide tone line over G7", ctx)      # wraps around the form
    assert "Give me a guide tone line over Cm7" in _texts(sugg)
    _, sugg = _ask(s, "Give me a guide tone line over Cm7", ctx)
    assert "Give me a guide tone line over Fm7" in _texts(sugg)       # a chord already practised is not re-offered


def test_a_chord_outside_the_chart_gets_no_invented_continuation():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _, sugg = _ask(s, "Give me a guide tone line over A7", ctx)
    assert not any(" over " in t for t in _texts(sugg))


def test_no_song_means_no_song_suggestions_and_fewer_is_fine():
    ctx = {"instrument": "Alto Saxophone", "level": "Intermediate", "focus": "Technique", "bpm": 96}
    s = _session(ctx)
    resp, sugg = _ask(s, "What is a ii-V-I?", ctx)
    assert resp is not None
    # A concept answer now offers other concept questions (2026-12-01 finishing pass), never song chips without a song.
    assert all(not c["needs"] and not re.search(r"song|over |changes|section", c["text"], re.I) for c in sugg), sugg


def test_an_unrouted_answer_gets_no_suggestions():
    assert fu.build_suggestions("Explain the Dorian mode", None, {}, {}) == []


# ---------------------------------------------------------------- capability: every suggestion executes


_SETUPS = [
    ("Give me a C major scale",),
    ("Give me an A major scale", "Use sixteenth notes"),
    ("Give me a C major scale", "Give me a D major scale", "Give me an E major scale"),
    ("Give me a G minor scale",),
    ("Give me a C major arpeggio",),
    ("Give me ascending sixths in G major",),
    ("Give me ascending sixths in G major", "Make the sixths descending"),
    ("Give me a four-note jazz lick",),
    ("Give me a four-note jazz lick", "Take it through all twelve keys"),
    ("Give me a guide tone line over Cm7",),
    ("Give me a ten-minute warmup",),
    ("Give me a five-minute beginner warmup",),
    ("Give me an advanced improvisation exercise for Blue Bossa",),
    ("What is a ii-V-I?",),
    ("Give me guide tones through the changes",),
    ("Give me an advanced alto sax arpeggio permutation over Blue Bossa.",),
    ("Give me an advanced bebop improvisation exercise for Blue Bossa",),
    ("Give me a ten-minute alto sax jazz improvisation warmup over Blue Bossa.",),
    ("Give me an exercise for this song",),
]
_INSTRUMENTS = ["Alto Saxophone", "Tenor Saxophone", "Flute", "Clarinet", "Trumpet", "Bass"]


@pytest.mark.parametrize("instrument", _INSTRUMENTS)
def test_every_generated_suggestion_is_executed_by_ami(instrument):
    ctx = {**BLUE_BOSSA, "instrument": instrument}
    broken = []
    offered = 0
    for setup in _SETUPS:
        s = _session(ctx)
        resp = sugg = None
        for q in setup:
            resp, sugg = _ask(s, q, ctx)
        if not _executes(resp):
            continue   # the setup itself was refused for this instrument: there is nothing to follow up
        for sug in sugg:
            offered += 1
            trial = copy.deepcopy(s)
            r = run_coach_submit(sug["text"], trial, ami_ctx=dict(ctx))[1]
            if not _executes(r):
                broken.append((setup[-1], sug["text"], (r.direct_answer[:90] if r is not None else "<legacy fallback>")))
    assert offered >= 15, offered
    assert not broken, broken


def test_two_rounds_of_clicking_keep_the_conversation_going():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _, sugg = _ask(s, "Give me ascending sixths in G major", ctx)
    for _round in range(3):
        pick = sugg[0]["text"]
        before = len(conv.history(s)["turns"])
        resp, sugg = _ask(s, pick, ctx)
        assert _executes(resp)
        turns = conv.history(s)["turns"]
        assert len(turns) == before + 1 and turns[-1]["q"] == pick   # exactly one new user turn, the exact text
        assert sugg


# ---------------------------------------------------------------- staleness, queue, ownership


def _insight_for(session, q, ctx):
    req, resp = run_coach_submit(q, session, ami_ctx=dict(ctx))
    insight = {"insight_id": "abc123"}
    fu.attach_to_insight(insight, question=q, response=resp, session=session, ami_ctx=fu.song_context_from_request(req))
    return insight


def test_song_change_withholds_every_suggestion_about_the_old_songs_exercise():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    card = _insight_for(s, "Give me a guide tone line over Cm7", ctx)
    assert {"Give me a guide tone line over Fm7", "Make it harder"} <= set(_texts(fu.usable_suggestions(card, s)))
    s["active_catalog_pick_key"] = "catalog::autumn-leaves"
    left = _texts(fu.usable_suggestions(card, s))
    assert "Give me a guide tone line over Fm7" not in left
    # The exercise was built for Blue Bossa, so revising it after the switch is refused (stale_song_response):
    # "Make it harder" would have been a dead chip (browser 2026-12-01, Say -> Blue Bossa).
    assert "Make it harder" not in left
    autumn = {**ctx, "active_song": {"title": "Autumn Leaves", "key": "Gm", "default_key": "Gm"}}
    _, refused = run_coach_submit("Make it harder", copy.deepcopy(s), ami_ctx=autumn)
    assert "built for **Blue Bossa**" in refused.direct_answer


def test_instrument_change_withholds_everything_instrument_specific():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    card = _insight_for(s, "Give me an A major scale", ctx)
    assert len(fu.usable_suggestions(card, s)) == 3
    s["instrument"] = "Flute"
    assert fu.usable_suggestions(card, s) == []


def test_a_replaced_working_exercise_withholds_modify_suggestions():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    card = _insight_for(s, "Give me ascending sixths in G major", ctx)
    run_coach_submit("Give me a four-note jazz lick", s, ami_ctx=dict(ctx))
    left = fu.usable_suggestions(card, s)
    assert all("working" not in x["needs"] for x in left)
    assert "Make the sixths descending" not in _texts(left)


def test_the_queue_is_single_use_and_ignores_a_second_click():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    assert fu.queue_question(s, "Make it slower", "card1") is True
    assert fu.queue_question(s, "Use sixteenth notes", "card1") is False      # double click on the same card
    assert fu.pop_queued_question(s) == "Make it slower"
    assert fu.pop_queued_question(s) == ""                                    # a rerun cannot send it again
    assert fu.queue_question(s, "Use sixteenth notes", "card1") is False      # that card's choice is spent
    assert fu.queue_question(s, "Use sixteenth notes", "card2") is True       # the next answer's chips work


def test_a_queue_from_another_account_or_workspace_is_never_sent():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    fu.queue_question(s, "Make it slower", "card1")
    s["_suite_active_workspace_id"] = "w2"
    assert fu.pop_queued_question(s) == ""
    s2 = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    fu.queue_question(s2, "Make it slower", "card1")
    from music_coach_ami.session_scope import ensure_owner

    s2["_suite_auth_user_id"] = "someone-else"
    ensure_owner(s2)                                   # what every submit does first
    assert fu.QUEUE_KEY not in s2 and fu.CLICKED_KEY not in s2


# ---------------------------------------------------------------- the real Streamlit click path


def _page_script():
    import streamlit as st

    from applied_math_return_insight import SESSION_PENDING_KEY, render_applied_math_insight_panel
    from suite_analytical_question import render_music_coach_page_entry

    ctx = st.session_state["_test_ctx"]
    render_music_coach_page_entry(st, source_page="practice", session_state=st.session_state,
                                  context_extra_builder=lambda: dict(ctx), source_state_builder=lambda: {})
    card = st.session_state.get(SESSION_PENDING_KEY)
    if isinstance(card, dict):
        render_applied_math_insight_panel(st, source_app="music", insight=card)


@pytest.fixture
def no_store(monkeypatch):
    """Keep insight storage in memory: nothing written to data/ or the cloud."""
    import applied_math_return_insight as ari

    monkeypatch.setattr(ari, "store_applied_math_insight", lambda insight, **kw: str(insight.get("insight_id") or ""))
    import suite_analytical_question as saq

    monkeypatch.setattr(saq, "_recent_duplicate_send", lambda *a, **k: False)


def test_clicking_a_chip_submits_that_exact_question_through_the_page_entry(no_store):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_page_script, default_timeout=120)
    at.session_state["_suite_auth_user_id"] = "u1"
    at.session_state["_suite_active_workspace_id"] = "w1"
    at.session_state["instrument"] = "Alto Saxophone"
    at.session_state["level"] = "Intermediate"
    at.session_state["_test_ctx"] = dict(BLUE_BOSSA)
    at.run()
    box = next(t for t in at.text_area if t.label == "Question")
    box.input("Give me ascending sixths in G major")
    next(b for b in at.button if "Ask the Music Coach" in str(b.label)).click()
    at.run()
    card = at.session_state["_ami_pending_insight"]
    assert card["question"] == "Give me ascending sixths in G major"
    chips = [b for b in at.button if str(b.key or "").startswith("ami_fu_")]
    assert [c.label for c in chips] == _texts(card["followup_suggestions"]) and len(chips) == 3

    def turns():
        return list(at.session_state["_ami_conv_state"]["turns"])

    turns_before = len(turns())
    chips[0].click()
    at.run()
    nxt = at.session_state["_ami_pending_insight"]
    assert nxt["question"] == chips[0].label                       # submitted as the next AMI question, verbatim
    assert nxt["insight_id"] != card["insight_id"]
    after = turns()
    assert len(after) == turns_before + 1 and after[-1]["q"] == chips[0].label   # one user turn, not two
    new_chips = [b for b in at.button if str(b.key or "").startswith("ami_fu_")]
    assert new_chips and all(not c.disabled for c in new_chips)
    assert [c.label for c in new_chips] != [c.label for c in chips]

    new_chips[1].click()                                           # a second round from the new answer
    at.run()
    assert at.session_state["_ami_pending_insight"]["question"] == new_chips[1].label
    assert not at.exception


def test_warmup_suggestions_target_one_exercise_and_change_only_that_one():
    from music_coach_ami import warmup_plan as wp

    ctx = {**BLUE_BOSSA, "focus": "Technique"}
    s = _session(ctx)
    _, sugg = _ask(s, "Give me a ten-minute saxophone warmup", ctx)
    texts = _texts(sugg)
    modify = next(t for t in texts if re.fullmatch(r"Make exercise \d+ harder", t))
    assert any(re.fullmatch(r"What does exercise \d+ develop\?", t) for t in texts)
    n = int(re.search(r"\d+", modify).group(0))
    before = [(i["uid"], i["abc"], i["bpm"]) for i in wp.current(s)["items"]]
    resp, _ = _ask(s, modify, ctx)
    after = [(i["uid"], i["abc"], i["bpm"]) for i in wp.current(s)["items"]]
    assert _executes(resp)
    assert [i + 1 for i, (a, b) in enumerate(zip(before, after)) if a != b] == [n]


def test_an_alto_to_tenor_switch_counts_as_an_instrument_change():
    alto = {"instrument": "Saxophone", "selected_transposing_instrument": "Alto saxophone (Eb)"}
    tenor = {"instrument": "Saxophone", "selected_transposing_instrument": "Tenor saxophone (Bb)"}
    assert fu.context_signature(alto)["instrument"] != fu.context_signature(tenor)["instrument"]
    card = {"insight_id": "x", fu.FOLLOWUPS_KEY: [{"text": "Use sixteenth notes", "kind": "modify", "needs": ["working"]},
                                                  {"text": "Give me an F major scale", "kind": "continue", "needs": ["instrument"]}],
            fu.SIGNATURE_KEY: fu.context_signature(alto)}
    assert len(fu.usable_suggestions(card, alto)) == 2
    assert fu.usable_suggestions(card, tenor) == []


# ---------------------------------------------------------------- a second tap on a phone must not lose the question


def test_an_interrupted_send_is_retried_and_the_answer_then_clears_the_queue():
    """390 px browser QA 2026-12-01: a second tap interrupted the run after AMI answered but before staging, and the
    already-popped question was lost. The queue now survives until the card shows the answer."""
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    old_card = {"insight_id": "card1-abcdef", "question": "Give me an A major scale"}
    assert fu.queue_question(s, "Use sixteenth notes", "card1-abcdef")
    assert fu.next_queued_question(s, old_card) == "Use sixteenth notes"          # attempt 1 ... interrupted before staging
    assert fu.queue_question(s, "Use sixteenth notes", "card1-abcdef") is False   # the second tap is still ignored
    assert fu.next_queued_question(s, old_card) == "Use sixteenth notes"          # attempt 2 - the last one
    assert fu.QUEUE_KEY not in s and fu.next_queued_question(s, old_card) == ""   # never a third send


def test_once_the_answer_is_on_the_card_the_question_is_not_sent_again():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    fu.queue_question(s, "Use sixteenth notes", "card1-abcdef")
    assert fu.next_queued_question(s, {"insight_id": "card1-abcdef", "question": "Give me an A major scale"}) == "Use sixteenth notes"
    answered = {"insight_id": "card2-123456", "question": "Use sixteenth notes"}
    assert fu.next_queued_question(s, answered) == "" and fu.QUEUE_KEY not in s


def test_the_retrying_queue_still_refuses_another_owner():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    fu.queue_question(s, "Use sixteenth notes", "card1")
    s["_suite_active_workspace_id"] = "w2"
    assert fu.next_queued_question(s, {}) == "" and fu.QUEUE_KEY not in s


def test_a_retry_after_ami_already_answered_replays_the_answer_and_never_applies_the_change_twice():
    """Browser 390 px 2026-12-01: the interrupted first attempt HAD applied the change (versions 1 -> 2). A retry must
    show that answer again, not run "Make it slower" a second time."""
    from music_coach_ami import warmup_plan as wp
    from music_coach_ami.pipeline import cached_result

    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _ask(s, "Give me a C major scale", ctx)
    bpm0 = wp.current(s)["spec"]["bpm"]
    card = {"insight_id": "card1-abcdef", "question": "Give me a C major scale"}
    assert fu.queue_question(s, "Make it slower", card["insight_id"])
    q, replay = fu.next_queued_send(s, card)
    assert (q, replay) == ("Make it slower", False)
    run_coach_submit(q, s, ami_ctx=dict(ctx))                      # AMI answers ... and the run is interrupted here
    bpm1 = wp.current(s)["spec"]["bpm"]
    assert bpm1 < bpm0
    q, replay = fu.next_queued_send(s, card)                       # the next run: the card still shows the old answer
    assert (q, replay) == ("Make it slower", True)
    again = cached_result(s, q)
    assert again is not None and f"♩ = {bpm1}" in again.direct_answer
    assert wp.current(s)["spec"]["bpm"] == bpm1                    # applied once, not twice


def test_a_retry_whose_first_attempt_never_reached_ami_sends_it_for_real():
    ctx = dict(BLUE_BOSSA)
    s = _session(ctx)
    _ask(s, "Give me a C major scale", ctx)
    card = {"insight_id": "card1-abcdef", "question": "Give me a C major scale"}
    fu.queue_question(s, "Make it slower", card["insight_id"])
    assert fu.next_queued_send(s, card) == ("Make it slower", False)   # interrupted BEFORE AMI ran
    assert fu.next_queued_send(s, card) == ("Make it slower", False)   # so the retry really sends it
