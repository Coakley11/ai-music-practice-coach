"""End-to-end coach pipeline: route → solve → compose."""

from __future__ import annotations

from typing import Any

from music_coach_ami.router import route_question
from music_coach_ami.solvers import SOLVER_REGISTRY
from music_coach_ami.types import CoachIntent, CoachRequest, CoachResponse

_PIPELINE_INTENTS = frozenset(SOLVER_REGISTRY.keys())
UNSTRUCTURED_KEY = "_ami_conv_last_unstructured"   # conversation state: purged with the rest on an account / workspace change


def run_coach_submit(question, session_state=None, *, ami_ctx=None):
    from music_coach_ami.session_scope import ensure_owner
    from music_coach_ami import note_name_display
    ensure_owner(session_state)
    display = note_name_display.handle(question, session_state)
    if display is not None:
        return route_question(question, session_state, ami_ctx=ami_ctx), display
    from music_coach_ami import practice_key_command   # "Set the Practice Key to C minor now" (owner 2026-12-07)

    pk = practice_key_command.handle(question, session_state)
    if pk is not None:
        _remember_last_result(session_state, question, pk)
        return route_question(question, session_state, ami_ctx=ami_ctx), pk
    req, response = _run_coach_submit(question, session_state, ami_ctx=ami_ctx)
    note_name_display.remember(response, session_state)
    _remember_last_result(session_state, question, response)
    return req, response


LAST_RESULT_KEY = "_ami_conv_last_result"   # conversation state: purged with the rest on an account / workspace change


def _remember_last_result(session_state: Any, question: str, response: CoachResponse | None) -> None:
    """The last answer, as plain data, so an interrupted run can SHOW it again without applying the change twice."""
    if response is None or session_state is None:
        return
    try:
        from dataclasses import asdict

        session_state[LAST_RESULT_KEY] = {"q": str(question), "resp": asdict(response)}
    except Exception:
        pass


def cached_result(session_state: Any, question: str) -> CoachResponse | None:
    """The cached answer to exactly ``question`` (the last one AMI computed), or None."""
    try:
        held = session_state.get(LAST_RESULT_KEY) if session_state is not None else None
        if isinstance(held, dict) and held.get("q") == str(question) and isinstance(held.get("resp"), dict):
            return CoachResponse(**held["resp"])
    except Exception:
        return None
    return None


def _run_coach_submit(
    question: str,
    session_state: dict[str, Any] | None = None,
    *,
    ami_ctx: dict[str, Any] | None = None,
) -> tuple[CoachRequest, CoachResponse | None]:
    """Route + solve; returns (request, response) where response is None → legacy Command Center path."""
    from music_coach_ami import conversation_state as _conv
    from music_coach_ami.exercise_revision import handle_revision
    from music_coach_ami.session_scope import ensure_owner

    ensure_owner(session_state)   # state remembered for another account / workspace is dropped before anything reads it
    from music_coach_ami import warmup_plan as _warmup
    from music_coach_ami.exercise_revision import stale_song_response

    from music_coach_ami.practice_key_answer import handle as practice_key_request
    key_facts = practice_key_request(question, session_state, ami_ctx)   # "what key am I practicing in?" - read-only facts
    if key_facts is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, key_facts.direct_answer)
        return req, key_facts

    # "What is a ii-V-I?" / "Explain the Dorian mode": a concept question is answered from verified theory, never by the
    # generic theory paragraph or the Command Center, and never changes the exercise on screen.
    from music_coach_ami.theory_concepts import explain as explain_concept

    concept = explain_concept(question, session_state, ami_ctx)
    if concept is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, concept.direct_answer)
        return req, concept

    # "Make this improvisation harder" / "Use more sixteenth notes" / "Explain the harmony" / "Undo" right after a song
    # improvisation line: that line is not stored, so say so - instead of no answer, "no exercise", or a change applied
    # to an OLDER stored exercise the musician is no longer looking at.
    from music_coach_ami.exercise_revision import band_tempo_command, unstructured_followup

    # AMI M3 (owner 2026-12-13): on Backing with an AMI exercise shown, "slow it down / set it to 120 BPM / slow the band down by 10"
    # change the band's tempo through Backing's own helper (None when that helper is not available, or it is not a band command).
    band = band_tempo_command(question, session_state)
    if band is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, band.direct_answer)
        return req, band

    line_reply = unstructured_followup(question, session_state)
    if line_reply is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, line_reply.direct_answer)
        return req, line_reply

    # "Give me an exercise using my uploaded melody / over this recording": AMI cannot read either, so say so FIRST - the
    # melody generator otherwise wrote a new melody and silently ignored the upload (browser 2026-12-01).
    from music_coach_ami.song_exercise_menu import handle as _song_menu, names_mission, names_unreadable_source

    # ... and "a motif for the current Mission" with no Mission open (the lick engine would otherwise build one anyway).
    if names_unreadable_source(question) or names_mission(question):
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        honest = _song_menu(question, req)
        if honest is not None:
            _conv.record_turn(session_state, question, honest.direct_answer)
            return req, honest

    # A warmup / song exercise built for another song must not capture this request (jazz, sax and scale revisions are
    # answered by handlers that run before warmup_plan.handle, so the guard sits here, ahead of all of them).
    if _warmup.is_active(session_state):
        stale = _warmup.stale_song_plan(question, session_state, ami_ctx)
        if isinstance(stale, CoachResponse):
            req = route_question(question, session_state, ami_ctx=ami_ctx)
            _conv.record_turn(session_state, question, stale.direct_answer)
            return req, stale

    from music_coach_ami.chord_tone_exercise import detect as _cte_detect

    # AMI M3 (owner 2026-12-13): "an exercise using the roots and fifths of every chord over the bridge" is a chord-tone exercise
    # over the chart - none of the instrument / warm-up handlers below may claim it.
    _cte_req = _cte_detect(question) is not None
    from music_coach_ami.flute_fingering_instructor import handle as flute_fingering_request
    flute_fingering = None if _cte_req else flute_fingering_request(question, session_state, ami_ctx)
    if flute_fingering is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, flute_fingering.direct_answer)
        return req, flute_fingering

    from music_coach_ami.clarinet_fingering_instructor import handle as clarinet_fingering_request
    clarinet_fingering = None if _cte_req else clarinet_fingering_request(question, session_state, ami_ctx)
    if clarinet_fingering is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, clarinet_fingering.direct_answer)
        return req, clarinet_fingering

    from music_coach_ami.sax_specialized_requests import handle as specialized_request
    specialized = None if _cte_req else specialized_request(question, session_state, ami_ctx)
    if specialized is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, specialized.direct_answer)
        return req, specialized

    from music_coach_ami.trumpet_fingering_instructor import handle as trumpet_fingering_request
    trumpet_fingering = None if _cte_req else trumpet_fingering_request(question, session_state, ami_ctx)
    if trumpet_fingering is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, trumpet_fingering.direct_answer)
        return req, trumpet_fingering

    from music_coach_ami.fingering_instructor import handle as fingering_request
    fingering = None if _cte_req else fingering_request(question, session_state, ami_ctx)
    if fingering is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, fingering.direct_answer)
        return req, fingering

    from music_coach_ami import flexible_single
    single = None if _cte_req else flexible_single.handle(question, session_state, ami_ctx)
    if single is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, single.direct_answer)
        return req, single

    # AMI M3: an exercise and a warm-up are different requests ("a guide tone exercise over the bridge" is not a warm-up plan).
    warm = None if _cte_req else _warmup.handle(question, session_state, ami_ctx)
    if warm is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, warm.direct_answer)
        return req, warm

    revised, rewrite = stale_song_response(question, session_state, ami_ctx), ""
    if revised is None:
        revised, rewrite = handle_revision(question, session_state, ami_ctx)
    if revised is not None:
        req = route_question(question, session_state, ami_ctx=ami_ctx)
        _conv.record_turn(session_state, question, revised.direct_answer, exercise_id=str(revised.diagnostics.get("generated_exercise_id") or ""))
        return req, revised
    if rewrite:
        question = rewrite   # bare "add accents" → "accent the downbeats", disclosed in the answer below
    ami_ctx = _with_working_tempo(question, session_state, ami_ctx)
    req, response = _run_coach_submit_routed(question, session_state, ami_ctx, rewritten=bool(rewrite))
    if response is None:   # nothing answered "Give me an exercise for this song": offer the song exercises AMI can build
        try:
            from music_coach_ami.song_exercise_menu import handle as song_menu

            response = song_menu(question, req)
        except Exception:
            response = None
    if rewrite and response is not None and response.diagnostics.get("generated_exercise_id"):
        response.direct_answer = (
            "_You didn't say which notes to accent, so I accented the downbeats — say “accent the guide tones” (or another group) to change that._"
            + chr(10) * 2 + response.direct_answer
        )
    _remember(question, session_state, response)
    return req, response


def _with_working_tempo(question: str, session_state: Any, ami_ctx: dict[str, Any] | None) -> dict[str, Any] | None:
    """A follow-up on the working exercise keeps its tempo instead of falling back to the page's BPM."""
    try:
        from music_coach_ami import conversation_state as _conv
        from music_coach_ami.exercise_followup import parse_followup

        tempo = _conv.working_tempo(session_state)
        if tempo and parse_followup(question) is not None:
            return {**(ami_ctx or {}), "bpm": tempo}
    except Exception:
        pass
    return ami_ctx


def _remember(question: str, session_state: Any, response: CoachResponse | None) -> None:
    """Record the turn, and any structured exercise it produced as a new version of the working exercise."""
    try:
        from music_coach_ami import conversation_state as _conv

        if response is None:
            _conv.record_turn(session_state, question, "(answered by the general coach)")
            return
        diag = response.diagnostics or {}
        ex = diag.get("generated_exercise")
        ex_id = ""
        if isinstance(ex, dict) and ex.get("id") and diag.get("last_exercise_stored") and not diag.get("exercise_followup_failed"):
            from music_coach_ami import warmup_plan as _warmup

            _warmup.deactivate(session_state)   # a new exercise is what the conversation is about now, so "undo that" belongs to it
            ex_id = str(ex["id"])
            tempo = _conv.tempo_of_abc(response.notation_abc) or int(ex.get("tempo_bpm") or 0) or _conv.DEFAULT_BPM
            ex["tempo_bpm"] = tempo   # the structured exercise carries the tempo its notation was rendered at
            _conv.push_version(
                session_state, ex, tempo_bpm=tempo, abc=response.notation_abc, sections=list(response.notation_abc_sections or []),
                label=question, action=diag.get("open_in_missions") if isinstance(diag.get("open_in_missions"), dict) else None,
            )
        # A free improvisation / phrase line is shown but not stored as an editable exercise. Remember that it was the last
        # answer, so a follow-up is told the truth instead of "there's no exercise from this conversation".
        if diag.get("musical_object") and not ex_id and (response.notation_abc or response.notation_abc_sections):
            chords = diag.get("harmonic_timeline_concert") if diag.get("harmony_source") == "song" else None
            session_state[UNSTRUCTURED_KEY] = {
                "q": str(question)[:240], "object": str(diag.get("musical_object")),
                "section": str(diag.get("display_song_section") or "")[:60],
                "chords": [str(c)[:12] for c in chords][:16] if isinstance(chords, list) else [],
            }
        else:
            session_state.pop(UNSTRUCTURED_KEY, None)
        _conv.record_turn(session_state, question, response.direct_answer, exercise_id=ex_id)
    except Exception:
        pass


def _run_coach_submit_routed(
    question: str, session_state: dict[str, Any] | None, ami_ctx: dict[str, Any] | None, *, rewritten: bool = False,
) -> tuple[CoachRequest, CoachResponse | None]:
    req = route_question(question, session_state, ami_ctx=ami_ctx)
    if req.intent not in _PIPELINE_INTENTS or req.intent == CoachIntent.FALLBACK:
        return req, None
    solver = SOLVER_REGISTRY.get(req.intent)
    if solver is None:
        return req, None
    response = solver(req)
    if response is None:
        return req, None
    try:
        from music_coach_ami.song_grounding import attach_song_grounding

        response = attach_song_grounding(req, response)
    except Exception:
        pass
    response.diagnostics = {
        **response.diagnostics,
        "router_confidence": req.confidence,
        "entities": {
            "instrument": req.entities.instrument,
            "skill_topic": req.entities.skill_topic,
            "feature_id": req.entities.feature_id,
        },
        "constraints": {
            "requested_duration_minutes": req.constraints.requested_duration_minutes,
            "tone_focus": req.constraints.tone_focus,
            "improvisation_focus": req.constraints.improvisation_focus,
        },
        "context_coach_page": req.context.coach_page,
        "legacy_intent_hint": req.legacy_intent_hint,
    }
    try:
        from music_coach_ami.claude_enrichment import maybe_enrich_song_coaching

        response = maybe_enrich_song_coaching(req, response, {} if session_state is None else session_state)
    except Exception:
        pass
    return req, response


def run_coach_pipeline(
    question: str,
    session_state: dict[str, Any] | None = None,
    *,
    ami_ctx: dict[str, Any] | None = None,
) -> CoachResponse | None:
    """Run router + specialized solver; returns None to fall back to legacy instant solver."""
    _, response = run_coach_submit(question, session_state, ami_ctx=ami_ctx)
    return response


def coach_response_to_legacy_route(response: CoachResponse) -> tuple[str, str]:
    """Map CoachResponse to (problem_type, model_name) for Applied Math insight staging."""
    return response.intent.value, response.source_solver or "MusicCoachAMI"
