"""Specialized coach solvers — one module per intent family (vertical slice)."""

from __future__ import annotations

import re
from typing import Callable

from music_coach_ami.app_knowledge import (
    FEATURES,
    context_completeness,
    feature_by_question,
    recommend_feature_for_goal,
)
from music_coach_ami.feature_comparison import (
    compose_ambiguous_record_yourself_answer,
    is_ambiguous_single_audio_recording_question,
    practice_log_intent_in_question,
    resolve_recording_navigation_feature,
    try_comparison_response,
)
from music_coach_ami.types import CoachContext, CoachIntent, CoachRequest, CoachResponse

SolverFn = Callable[[CoachRequest], CoachResponse | None]


def _minutes(req: CoachRequest) -> int:
    if req.constraints.requested_duration_minutes:
        return req.constraints.requested_duration_minutes
    if req.context.available_practice_minutes:
        return max(15, min(90, int(req.context.available_practice_minutes)))
    return 30


def _allocate(total: int, weights: dict[str, float]) -> dict[str, int]:
    if not weights:
        return {}
    norm = sum(max(0.0, float(v)) for v in weights.values()) or 1.0
    raw = {k: total * max(0.0, float(v)) / norm for k, v in weights.items()}
    rounded = {k: int(v) for k, v in raw.items()}
    remainder = total - sum(rounded.values())
    keys = list(raw.keys())
    i = 0
    while remainder > 0 and keys:
        rounded[keys[i % len(keys)]] += 1
        remainder -= 1
        i += 1
    return rounded


def _coach_instrument(req: CoachRequest) -> str:
    from music_coach_ami.request_resolution import display_coach_instrument

    return display_coach_instrument(req.context.instrument or req.entities.instrument)


def solve_practice_plan(req: CoachRequest) -> CoachResponse:
    from music_coach_ami.practice_plan_knowledge import compose_personalized_practice_plan

    payload = compose_personalized_practice_plan(req)
    return CoachResponse(
        intent=CoachIntent.PRACTICE_PLAN,
        direct_answer=str(payload.get("direct_answer") or ""),
        practice_steps=list(payload.get("practice_steps") or []),
        what_to_listen_for=list(payload.get("what_to_listen_for") or []),
        recommendation=str(payload.get("recommendation") or ""),
        progression_criteria=list(payload.get("progression_criteria") or []),
        source_solver="PracticePlanSolver",
        confidence=0.88,
        diagnostics=dict(payload.get("diagnostics") or {}),
    )


def _practice_key_when_no_tonic(spec, req: CoachRequest):
    """A scale / interval request that names no tonic uses the Practice Key, not C.

    Browser QA 2026-12-01: on "Say" (Practice Key B-flat), "Give me an interval exercise in the song's key" was written in
    C major - the parser's fallback - although the coach context held B-flat. A minor Practice Key gives the natural minor
    unless the question named its own scale type.
    """
    if getattr(spec, "tonic_provenance", "") != "default":
        return spec
    key = str(getattr(req.context, "current_practice_key", "") or "").strip()
    if not key:
        return spec
    try:
        import dataclasses

        from music_coach_ami import warmup_engine as we

        tonic, mode = we.split_key(key)
        named_type = re.search(r"\b(?:major|minor|dorian|mixolydian|lydian|locrian|phrygian|pentatonic|blues)\b",
                               str(req.raw_question or req.normalized_question or ""), re.I)
        scale_type = "natural minor" if (mode == "natural minor" and not named_type and spec.scale_type == "major") else spec.scale_type
        return dataclasses.replace(spec, tonic=tonic, preferred_spelling=tonic, scale_type=scale_type, tonic_provenance="practice_key")
    except Exception:
        return spec


def _concert_pitch_note(req: CoachRequest, spec: object) -> str:
    """The "Show me ... scale" notation is written at CONCERT pitch. A transposing player must be told so: a tenor read
    K:D for "Show me the D major scale" and would have sounded C major (the "Give me ..." drill writes the part)."""
    try:
        from instrument_transposition import is_transposing_instrument, written_key_for_instrument
        from practice_setup_globals import get_active_instrument_display_name

        extra = req.context.extra if isinstance(req.context.extra, dict) else {}
        session = extra.get("session_ref")
        instrument = str(req.entities.instrument or req.context.instrument or "").strip()
        if not instrument or not is_transposing_instrument(instrument):
            return ""
        tonic = str(spec.tonic or "").strip()
        written = str(written_key_for_instrument(tonic, instrument, session if session is not None else {}) or "").strip()
        if not written or written == tonic:
            return ""
        display = str(get_active_instrument_display_name(session) or instrument) if session is not None else instrument
        ask = (f" Ask “Give me a {tonic} {spec.scale_type} scale” for your written part."
               if spec.scale_type in ("major", "natural minor") else "")
        return (f"\n\n_Shown at **concert pitch**. On your **{display}** this scale is written from **{written}**.{ask}_")
    except Exception:
        return ""


def solve_scale_practice(req: CoachRequest) -> CoachResponse:
    from music_coach_ami.musical_idea_knowledge import (
        compose_musical_idea_suggestion,
        is_musical_idea_content_request,
    )
    from music_coach_ami.scale_engine import (
        _interval_pattern_title,
        format_scale_request_summary,
        generate_scale_practice,
        parse_scale_practice_question,
        spec_to_dev_dict,
    )

    low = req.normalized_question.lower()

    if is_musical_idea_content_request(req.normalized_question, low):
        # Lick / pattern / phrase vertical slice shares MusicalIdeaRequest architecture.
        payload = compose_musical_idea_suggestion(req)
        return CoachResponse(
            intent=CoachIntent.SCALE_PRACTICE,
            direct_answer=str(payload.get("direct_answer") or ""),
            practice_steps=list(payload.get("practice_steps") or []),
            what_to_listen_for=list(payload.get("what_to_listen_for") or []),
            suggested_next_action=str(payload.get("suggested_next_action") or ""),
            notation_abc=str(payload.get("notation_abc") or ""),
            notation_abc_sections=list(payload.get("notation_abc_sections") or []),
            source_solver="ScalePracticeSolver(musical_idea)",
            confidence=0.88,
            diagnostics=dict(payload.get("diagnostics") or {}),
        )

    if "what scales should i practice" in low:
        return CoachResponse(
            intent=CoachIntent.SCALE_PRACTICE,
            direct_answer="**Scale practice priorities for today**",
            practice_steps=[
                "Pick **one major and one minor** key you use in repertoire (or your current song's key).",
                "Run each **one octave straight**, then **in thirds** at 60–72 BPM.",
                "Add **fourths or sixths** only after thirds are clean three times.",
                "Log which keys felt unstable in Practice Log.",
            ],
            suggested_next_action='Ask: "Show me Eb major in thirds" for notation you can read at the stand.',
            source_solver="ScalePracticeSolver",
            confidence=0.82,
        )

    spec = parse_scale_practice_question(
        req.raw_question or req.normalized_question,
        instrument=req.entities.instrument,
    )
    spec = _practice_key_when_no_tonic(spec, req)
    from music_coach_ami.exercise_patterns import apply_exercise_profile, exercise_profile_to_dev_dict
    from music_coach_ami.request_resolution import (
        display_coach_instrument,
        resolve_focus_for_request,
        resolve_level_for_request,
    )

    instrument = (req.entities.instrument or "").strip()
    inst_extra = req.context.extra.get("instrument_provenance") if isinstance(req.context.extra, dict) else {}
    level, level_prov = resolve_level_for_request(
        question_level=req.entities.requested_level,
        question_level_explicit=req.entities.requested_level_explicit,
        context_level=req.context.level,
        difficulty_requested=spec.requested_difficulty,
    )
    focus, focus_prov = resolve_focus_for_request(
        question_focus=req.entities.practice_focus,
        question_focus_explicit=req.entities.practice_focus_explicit,
        context_focus=req.context.practice_focus,
        skill_topic=req.entities.skill_topic,
    )
    profile = apply_exercise_profile(
        spec,
        level=level,
        practice_focus=focus,
        instrument=instrument,
        level_provenance=level_prov,
        focus_provenance=focus_prov,
        instrument_provenance="question_entity" if instrument else "empty",
    )
    from music_coach_ami.scale_engine import ScaleNotationUnverified

    try:
        result = generate_scale_practice(spec)
    except ScaleNotationUnverified:
        # Never show notation that does not decode to the scale asked for (or needs a theoretical key signature).
        from music_coach_ami.scale_engine import _scale_type_label

        name = f"{spec.preferred_spelling or spec.tonic} {_scale_type_label(spec.scale_type)}"
        enh = {"C#": "Db", "Db": "C#", "D#": "Eb", "Eb": "D#", "F#": "Gb", "Gb": "F#", "G#": "Ab", "Ab": "G#",
               "A#": "Bb", "Bb": "A#", "Cb": "B", "B": "Cb", "Fb": "E", "E#": "F"}.get(spec.tonic)
        hint = (f" Ask for **{enh} {_scale_type_label(spec.scale_type)}** instead — the same pitches spelled without a "
                f"theoretical key signature.") if enh else ""
        return CoachResponse(
            intent=CoachIntent.SCALE_PRACTICE,
            direct_answer=f"I can't notate **{name}** reliably, so I haven't shown it.{hint}",
            source_solver="ScalePracticeSolver",
            confidence=0.9,
            diagnostics={"scale_notation_unverified": True, "exercise_followup_failed": True},
        )

    straight = len(spec.interval_patterns) == 1 and spec.interval_patterns[0] in (
        "straight",
        "scale",
        "unison",
    )
    pattern = spec.interval_patterns[0] if len(spec.interval_patterns) == 1 else ""
    if straight:
        heading = f"## {result.display_label}"
    else:
        interval_title = _interval_pattern_title(pattern) if pattern else "Diatonic intervals"
        heading = f"## {result.display_label} — {interval_title.lower()}"
    heading += _concert_pitch_note(req, spec)

    steps: list[str] = list(format_scale_request_summary(spec))
    if straight:
        steps.append(f"**Scale:** {result.scale_reference or result.written_sequence}")
        if result.scale_reference_descending:
            steps.append(f"**Descending scale:** {result.scale_reference_descending}")
    else:
        steps.append(f"**Scale:** {result.scale_reference or result.written_sequence}")
        if result.interval_pairs_display or result.interval_pairs_display_descending:
            short = pattern.rstrip("s").capitalize() + "s" if pattern else "Intervals"
            if spec.direction == "both":
                if result.interval_pairs_display:
                    steps.append(f"**Ascending {short} pattern:** {result.interval_pairs_display}")
                if result.interval_pairs_display_descending:
                    steps.append(
                        f"**Descending {short} pattern:** {result.interval_pairs_display_descending}"
                    )
            elif spec.direction == "descending":
                line = result.interval_pairs_display_descending or result.interval_pairs_display
                steps.append(f"**Descending {short} pattern:** {line}")
            elif result.interval_pairs_display:
                steps.append(f"**Ascending {short} pattern:** {result.interval_pairs_display}")
    steps.append("**Practice**")
    steps.extend(result.practice_guidance)
    steps.append("**Listen for**")
    steps.extend(result.what_to_listen_for)

    return CoachResponse(
        intent=CoachIntent.SCALE_PRACTICE,
        direct_answer=heading,
        explanation="",
        practice_steps=steps,
        what_to_listen_for=[],
        notation_abc=result.abc,
        notation_abc_sections=list(result.notation_sections or ([result.abc] if result.abc else [])),
        source_solver="ScalePracticeSolver",
        confidence=0.9,
        diagnostics={
            "tonic": result.tonic,
            "tonic_provenance": spec.tonic_provenance,
            "preferred_spelling": spec.preferred_spelling or result.display_label.split()[0],
            "scale_type": result.scale_type,
            "abc_key": result.abc_key,
            "reference_key": result.reference_key,
            "key_signature_hint": result.key_signature_hint,
            "notation_abc_present": bool(result.abc),
            "patterns": list(spec.interval_patterns),
            "octaves": spec.octave_count,
            "direction": spec.direction,
            "practice_sequence": result.practice_sequence,
            "scale_practice_spec": spec_to_dev_dict(spec, result),
            "exercise_profile": exercise_profile_to_dev_dict(profile),
            "instrument_used": instrument,
            "instrument_display": display_coach_instrument(instrument),
            "instrument_provenance": inst_extra,
        },
    )


def solve_technique_problem(req: CoachRequest) -> CoachResponse:
    from music_coach_instrument_voice import instrument_family

    instrument = _coach_instrument(req)
    fam = instrument_family(instrument if instrument != "your instrument" else "")
    topic = req.entities.skill_topic or "tone"
    low = req.normalized_question.lower()

    if topic == "tone" or "airy" in low or "tone" in low:
        direct = (
            f"On **{instrument}**, an airy tone often means the airstream and embouchure are not "
            "focusing the column of air — not that you need to blow harder."
        )
        steps = [
            "Play **one comfortable mid-register note** for **8 seconds** (4 counts in, hold, 4 out).",
            "Repeat on **5 different notes** in the same register — same dynamic, same articulation.",
            "Keep the pitch stable: if pitch wavers, reduce air speed slightly and reset embouchure.",
            "Record one pass — you should hear a **clear core** (not only air noise).",
        ]
        listen = [
            "Stable pitch without wavering",
            "Even volume from start to end of the note",
            "A centered ‘core’ to the sound, not just breath noise",
        ]
        progress = [
            "Move to the next note or add 2 seconds only when **4 of 5** attempts pass the listen checklist.",
        ]
    elif topic == "articulation" or "articulation" in low:
        direct = f"Clean articulation on **{instrument}** starts with **slow, identical** attacks."
        steps = [
            "Choose one scale or 5-note pattern at **60–72 BPM**.",
            "Tongue or attack each note with the **same syllable** (e.g. ‘ta’) — no accents yet.",
            "Increase tempo by **4 BPM** only when every note speaks at the same instant.",
        ]
        listen = ["Instant response — no late or double attacks", "Even volume across notes"]
        progress = ["At target tempo, add one musical phrase from your active song."]
    else:
        direct = f"For **{instrument}**, isolate the problem at **slow tempo** before adding repertoire."
        steps = [
            "Identify the smallest motion (finger, breath, or slide) that fails.",
            "Loop **4–8 beats** at 50–70% performance tempo.",
            "Add tempo in **5 BPM** steps when the loop is clean 3 times in a row.",
        ]
        listen = ["Relaxed body — no extra tension at the break point"]
        progress = ["Connect the fixed fragment back into the full phrase."]

    if fam == "keyboard":
        steps[0] = "Play **one hand at a time** — " + steps[0].lower() if steps else steps

    return CoachResponse(
        intent=CoachIntent.TECHNIQUE_PROBLEM,
        direct_answer=direct,
        practice_steps=steps,
        what_to_listen_for=listen,
        progression_criteria=progress,
        source_solver="TechniqueCoachSolver",
        confidence=0.86,
    )


def _when_tail(when_to_use: str) -> str:
    text = str(when_to_use or "").strip()
    if text.lower().startswith("when "):
        return text[5:].strip()
    return text


def _comparison_coach_response(req: CoachRequest, *, intent: CoachIntent) -> CoachResponse | None:
    low = req.normalized_question.lower()
    cmp = try_comparison_response(low)
    if not cmp:
        return None
    solver = "FeatureExplanationSolver" if intent == CoachIntent.FEATURE_EXPLANATION else "CreativeHelpSolver"
    return CoachResponse(
        intent=intent,
        direct_answer=cmp["body"],
        suggested_next_action=cmp.get("suggested_next_action", ""),
        source_solver=solver,
        confidence=0.92,
        diagnostics={
            "comparison": cmp.get("pair_key") or f"{cmp['feature_a']}_vs_{cmp['feature_b']}",
            "app_knowledge_consulted": f"{cmp['feature_a']},{cmp['feature_b']}",
        },
    )


def solve_app_navigation(req: CoachRequest) -> CoachResponse:
    low = req.normalized_question.lower()
    if is_ambiguous_single_audio_recording_question(low) or (
        re.search(r"\bwhere\b", low)
        and "record" in low
        and "myself" in low
        and not resolve_recording_navigation_feature(low)
    ):
        return CoachResponse(
            intent=CoachIntent.APP_NAVIGATION,
            direct_answer=compose_ambiguous_record_yourself_answer(),
            suggested_next_action=(
                "Start with **Upload & Analysis** for one take; use **Multitrack** when you need layers."
            ),
            source_solver="AppNavigationSolver",
            confidence=0.9,
            diagnostics={
                "feature_id": "upload_analysis,multitrack",
                "app_knowledge_consulted": "upload_analysis,multitrack",
                "context_completeness": context_completeness(req.context),
            },
        )
    fid = (
        resolve_recording_navigation_feature(low)
        or req.entities.feature_id
        or feature_by_question(low)
    )
    if not fid and practice_log_intent_in_question(low):
        fid = "practice_log"
    if not fid:
        fid = "practice"
    feat = FEATURES.get(fid) or FEATURES["practice"]
    then_steps = list(feat.usage_steps)
    steps = [
        f"**Use:** {feat.display_name}",
        f"**Go to:** {feat.navigation_path or feat.display_name}",
        "**Then:**",
    ]
    for idx, step in enumerate(then_steps, start=1):
        steps.append(f"{idx}. {step.lstrip('0123456789. ')}")
    when = _when_tail(feat.when_to_use).rstrip(".")
    return CoachResponse(
        intent=CoachIntent.APP_NAVIGATION,
        direct_answer=feat.purpose,
        app_navigation_steps=steps,
        suggested_next_action=f"Use **{feat.display_name}** when {when.lower()}.",
        source_solver="AppNavigationSolver",
        confidence=0.9,
        diagnostics={
            "feature_id": feat.feature_id,
            "app_knowledge_consulted": feat.feature_id,
            "context_completeness": context_completeness(req.context),
        },
    )


def solve_feature_explanation(req: CoachRequest) -> CoachResponse:
    low = req.normalized_question.lower()
    cmp_resp = _comparison_coach_response(req, intent=CoachIntent.FEATURE_EXPLANATION)
    if cmp_resp:
        return cmp_resp
    fid = req.entities.feature_id or feature_by_question(low)
    if not fid:
        if "backing" in low:
            fid = "backing"
        elif "practice log" in low:
            fid = "practice_log"
        elif "upload" in low or "analyze" in low:
            fid = "upload_analysis"
        elif "multitrack" in low or "overdub" in low:
            fid = "multitrack"
        elif "harmony map" in low:
            fid = "harmony_map"
        else:
            fid = "backing"
    feat = FEATURES.get(fid, FEATURES["backing"])
    how = re.search(r"\bhow do i (?:use|work with)\b", low) or (
        "how do i" in low and fid == "multitrack"
    )
    return CoachResponse(
        intent=CoachIntent.FEATURE_EXPLANATION,
        direct_answer=f"**{feat.display_name}** — {feat.purpose}",
        explanation=f"**When to use it:** {feat.when_to_use}",
        app_navigation_steps=list(feat.usage_steps) if how or "how do i" in low else [],
        suggested_next_action=f"Try **{feat.display_name}** on your current song or practice goal.",
        source_solver="FeatureExplanationSolver",
        confidence=0.88,
        diagnostics={"feature_id": feat.feature_id, "app_knowledge_consulted": feat.feature_id},
    )


def solve_creative_feature_help(req: CoachRequest) -> CoachResponse:
    low = req.normalized_question.lower()
    cmp_resp = _comparison_coach_response(req, intent=CoachIntent.CREATIVE_FEATURE_HELP)
    if cmp_resp:
        return cmp_resp
    fid = req.entities.feature_id or "creative"
    if "mission" in low:
        fid = "missions"
    elif "jam session generator" in low:
        fid = "jam_session_generator"
    elif "style jam" in low:
        fid = "style_jam"
    elif "live coach" in low:
        fid = "live_coach"
    elif "harmony map" in low:
        fid = "harmony_map"
    elif "motif" in low:
        fid = "motif"
    feat = FEATURES.get(fid, FEATURES["creative"])
    return CoachResponse(
        intent=CoachIntent.CREATIVE_FEATURE_HELP,
        direct_answer=f"**{feat.display_name}** — {feat.purpose}",
        explanation=f"Musicians use it when {feat.when_to_use.lower()}",
        app_navigation_steps=list(feat.usage_steps),
        source_solver="CreativeHelpSolver",
        confidence=0.87,
        diagnostics={"feature_id": feat.feature_id},
    )


def solve_app_feature_recommendation(req: CoachRequest) -> CoachResponse:
    low = req.normalized_question.lower()
    if "what part of the app" in low and any(p in low for p in ("scale", "chord", "theory")):
        steps = [
            "**Music Coach:** theory questions, scale exercises with notation, and coaching explanations "
            f"({FEATURES['music_coach'].navigation_path}).",
            "**Harmony Map:** visually explore chord relationships in your current practice key "
            f"({FEATURES['harmony_map'].navigation_path}).",
            "**Try:** Ask Music Coach e.g. “Show me B♭ major in thirds.”",
        ]
        return CoachResponse(
            intent=CoachIntent.APP_FEATURE_RECOMMENDATION,
            direct_answer=(
                "**Best fit:** Music Coach for scale exercises and theory; "
                "**Harmony Map** for visual chord relationships."
            ),
            practice_steps=steps,
            suggested_next_action="Open **Practice** for Music Coach, or **Creative → Harmony Map** for chords.",
            source_solver="FeatureRecommendationSolver",
            confidence=0.9,
            diagnostics={
                "selected_features": ["music_coach", "harmony_map"],
                "app_knowledge_consulted": "music_coach,harmony_map",
                "context_completeness": context_completeness(req.context),
            },
        )
    fid, why = recommend_feature_for_goal(low)
    feat = FEATURES.get(fid, FEATURES["practice"])
    return CoachResponse(
        intent=CoachIntent.APP_FEATURE_RECOMMENDATION,
        direct_answer=f"**Best fit:** {feat.display_name}",
        recommendation=why,
        app_navigation_steps=[
            f"**Go to:** {feat.navigation_path or feat.display_name}",
            *feat.usage_steps[:2],
        ],
        suggested_next_action=f"Open **{feat.display_name}** from the studio sidebar.",
        source_solver="FeatureRecommendationSolver",
        confidence=0.84,
        diagnostics={
            "feature_id": fid,
            "app_knowledge_consulted": fid,
            "context_completeness": context_completeness(req.context),
        },
    )


def _improv_beat_hint(_ctx: CoachContext) -> str:
    return "chord tones on **strong beats**"


def _improv_instrument_focus_lines(ctx: CoachContext) -> list[str]:
    from music_coach_instrument_voice import instrument_family

    fam = instrument_family(ctx.instrument)
    focus = str(ctx.practice_focus or "").lower()
    lines: list[str] = []
    if fam == "wind" and "tone" in focus:
        lines.append("Keep phrases **short and slurred**; prioritize tone before adding notes.")
    elif fam == "wind" and "artic" in focus:
        lines.append("Use **simple rhythms** with clear tonguing on each motif entry.")
    elif fam == "keyboard" and any(x in focus for x in ("harmony", "chord")):
        lines.append("Outline **guide tones** (3rd/7th) in the left hand while motifs stay sparse in the right.")
    elif fam == "guitar" and "rhythm" in focus:
        lines.append("Practice **motif rhythm** with one pitch first, then add notes from the progression.")
    return lines


def solve_improvisation_coaching(req: CoachRequest) -> CoachResponse:
    level = (req.context.level or "Intermediate").lower()
    completeness = context_completeness(req.context)
    song = str(req.context.active_song_title or "").strip()
    section = str(req.context.active_section or "").strip()
    chord = req.context.current_chord or "the current chord"
    prog = str(req.context.progression_summary or "").strip()
    practice_key = str(req.context.current_practice_key or "").strip()
    orig_key = str(req.context.song_original_key or "").strip()
    mission = str(req.context.active_mission or "").strip()
    bpm = req.context.tempo_bpm
    beat_hint = _improv_beat_hint(req.context)
    beginner = "begin" in level or "beginner" in level or "what is improvisation" in req.normalized_question.lower()

    key_note = ""
    if practice_key and orig_key and practice_key != orig_key:
        key_note = f" Practice in **{practice_key}** (your current concert key), not only the song's written key."

    if "what is improvisation" in req.normalized_question.lower():
        direct = (
            "**Improvisation** is composing in real time: you choose notes and rhythms that fit the "
            "harmony and style while you hear them."
        )
        steps = [
            "Start with **rhythm only** (one pitch) over a backing loop.",
            f"Add **{beat_hint}**.",
            "Turn a 3-note idea into a **motif** and repeat it with small changes.",
        ]
    elif completeness == "none" and ("this song" in req.normalized_question.lower() or "current" in req.normalized_question.lower()):
        direct = "Choose the **active song and section** you want to work on first, then loop that harmony."
        steps = [
            "Open **Practice** or the song picker and set your active song.",
            "Select the **section** (verse, chorus, etc.) you want to improvise over.",
            "Open **Backing Track Studio** and loop that section at a comfortable tempo.",
            f"Restrict the first pass to **{beat_hint}**, then develop one **motif**.",
        ]
    elif completeness in ("exact", "partial") and song:
        ctx_line = f"**{song}**"
        if section:
            ctx_line += f" — **{section}**"
        if prog:
            ctx_line += f" ({prog})"
        if bpm:
            ctx_line += f" at **{bpm} BPM**"
        if mission:
            ctx_line += f" · Mission: **{mission}**"
        direct = f"**Goal:** Develop improvisation over {ctx_line}.{key_note}"
        steps = [
            "Loop the section slowly in **Backing Track Studio** on the **actual song progression**.",
            f"Pass 1: **{beat_hint}** only.",
            "Pass 2: one **4-note motif** — repeat, then change rhythm.",
            "Pass 3: add **approach notes** on weak beats only.",
        ]
        steps.extend(_improv_instrument_focus_lines(req.context))
    elif beginner or "start improvis" in req.normalized_question.lower():
        direct = "Start small: **fewer notes, clearer rhythm**, and repeat one idea."
        steps = [
            f"Over **{chord}**, play roots and 3rds on **strong beats**.",
            "Use a **4-note motif**; repeat it twice, then change one note.",
            "Leave **space** — improv is also when you don't play.",
        ]
    elif "less random" in req.normalized_question.lower():
        direct = "Randomness usually means too many notes and no repeating idea."
        steps = [
            "Pick **one motif** (3–5 notes) and repeat it every 2 bars.",
            "Use **guide tones** (3rd and 7th) on chord changes.",
            "Plan **rests** on weak beats — call and response with yourself.",
        ]
    else:
        direct = f"Use the active harmony (**{chord}** when available) to target chord tones and motif development."
        steps = [
            "Map **guide tones** through the progression.",
            "Add **approach notes** only on weak beats.",
            "Develop a motif with **rhythmic displacement** (same notes, new rhythm).",
        ]

    listen = [
        "Chord changes feel like arrivals on strong beats",
        "You can hum your motif when you stop playing",
    ]
    backing = FEATURES["backing"]
    missions = FEATURES["missions"]
    upload = FEATURES["upload_analysis"]
    jam = FEATURES["jam_session_generator"]
    app_steps = [
        f"**Use in the app:** **{backing.display_name}** — {backing.purpose.split('.')[0]}.",
        f"**{missions.display_name}** — only when the mission keeps this song/section progression.",
        f"**{upload.display_name}** — feedback on a recorded take; **Live Coach** for live targets.",
        f"**Not for this goal:** **{jam.display_name}** — {jam.when_not_to_use.split('—')[0].strip()}.",
    ]
    next_action = (
        f"Open **Backing Track Studio**, scope to **{section or 'your section'}**, "
        "and loop at ~75% tempo before adding notes."
        if song
        else "Set your active song, then open **Backing Track Studio** to loop the section."
    )
    return CoachResponse(
        intent=CoachIntent.IMPROVISATION_COACHING,
        direct_answer=direct,
        practice_steps=steps + app_steps,
        what_to_listen_for=listen,
        suggested_next_action=next_action,
        source_solver="ImprovisationCoachSolver",
        confidence=0.83,
        diagnostics={
            "context_completeness": completeness,
            "active_song_title": song,
            "active_section": section,
            "progression_summary": prog,
            "current_practice_key": practice_key,
            "app_knowledge_consulted": "backing,missions,upload_analysis,jam_session_generator",
        },
    )


def _repertoire_query_mode(question: str) -> str:
    low = str(question or "").lower()
    if re.search(r"\bwhat song should i practice\b", low) and "kind of" not in low:
        if any(p in low for p in ("improv", "improvisation")):
            return "goal_improv_singular"
        return "daily_song"
    if any(
        p in low
        for p in (
            "similar to",
            "like my current",
            "like this song",
            "songs like",
            "similar to my current",
        )
    ):
        return "similar"
    if any(
        p in low
        for p in (
            "improve improvisation",
            "improve improv",
            "learning improvisation",
            "to work on improv",
            "practice to improve improvisation",
        )
    ):
        return "goal_improv"
    return "broad"


def _record_improv_catalog_fields(r: dict) -> tuple[str, str]:
    ext = r.get("extensions") if isinstance(r.get("extensions"), dict) else {}
    ha = r.get("harmonic_analysis") if isinstance(r.get("harmonic_analysis"), dict) else {}
    if not ha and isinstance(ext.get("harmonic_analysis"), dict):
        ha = ext["harmonic_analysis"]
    ps = str(ha.get("progression_summary") or "").strip()
    key = str(ha.get("concert_key") or r.get("key") or "").strip()
    if ps:
        return ps, key
    title = str(r.get("title") or "")
    artist = str(r.get("artist") or "")
    if title == "Say" and artist == "John Mayer":
        return "Main loop **G–C–Em–D** with bridge **Am–C–D** — clear pop changes for motif practice", "G"
    notes = str(ext.get("arrangement_notes") or "").strip()
    if len(notes) >= 40:
        snippet = notes.replace("**", "").strip()
        if len(snippet) > 200:
            snippet = snippet[:197] + "..."
        return snippet, key or str(r.get("key") or "")
    return "", key


def _catalog_improv_development_song() -> dict[str, str] | None:
    try:
        from song_catalog.catalog import load_song_catalog

        cached = load_song_catalog()
        records = cached[3] if isinstance(cached, tuple) and len(cached) >= 4 else []
    except (ImportError, IndexError, TypeError, ValueError):
        return None
    preferred = ("Say", "John Mayer")
    title, artist = preferred
    for r in records:
        if str(r.get("title") or "") == title and str(r.get("artist") or "") == artist:
            ps, key = _record_improv_catalog_fields(r)
            if ps:
                return {"title": title, "artist": artist, "reason": ps, "key": key}
    for r in records:
        ps, key = _record_improv_catalog_fields(r)
        if not ps or len(ps) < 12:
            continue
        t = str(r.get("title") or "").strip()
        a = str(r.get("artist") or "").strip()
        if t and a:
            return {"title": t, "artist": a, "reason": ps, "key": key}
    return None


def _catalog_practice_song_pick() -> dict[str, str] | None:
    """Pick a defensible catalog song from metadata — no hard-coded favorite."""
    try:
        from song_catalog.catalog import load_song_catalog

        cached = load_song_catalog()
        records = cached[3] if isinstance(cached, tuple) and len(cached) >= 4 else []
    except (ImportError, IndexError, TypeError, ValueError):
        return None
    best: dict[str, str] | None = None
    best_score = -1
    for r in records:
        ps, key = _record_improv_catalog_fields(r)
        if not ps or len(ps) < 12:
            continue
        t = str(r.get("title") or "").strip()
        a = str(r.get("artist") or "").strip()
        if not t or not a:
            continue
        score = min(len(ps), 220)
        if key:
            score += 5
        if score > best_score:
            best_score = score
            best = {"title": t, "artist": a, "reason": ps, "key": key}
    return best


def _solve_daily_song_recommendation(req: CoachRequest) -> CoachResponse:
    from music_coach_ami.practice_history_context import snapshot_from_coach_context

    history = snapshot_from_coach_context(req.context)
    active = str(req.context.active_song_title or "").strip()
    next_step = history.unresolved_next_step
    history_song = str(history.last_song or "").strip()

    if next_step and history_song:
        sec = str(history.last_section or "").strip()
        if sec and sec.lower() in next_step.lower():
            reason = f"**Why:** Your recent practice note says the **{sec}** of **{history_song}** still needs focused work."
        elif "bridge" in next_step.lower() and sec:
            reason = f"**Why:** Your recent practice note says the **{sec}** of **{history_song}** still needs focused work."
        else:
            reason = f"**Why:** Your last practice note on **{history_song}** said: _{next_step}_."
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer=f"**Best choice today:** keep working on **{history_song}**.",
            practice_steps=[
                reason,
                f"**Practice it:** Reopen **{history_song}** in **Song Selection** and continue where your last session left off.",
                "**Next:** Set a short section loop in **Backing** or **Practice** and log the session when you finish.",
            ],
            suggested_next_action=f"Open **{history_song}** and continue the section or note you flagged last time.",
            source_solver="RepertoireSolver(daily_continue)",
            confidence=0.86,
            diagnostics={
                "repertoire_mode": "daily_song",
                "selection_reason": "practice_log_continuation",
                "selected_song": history_song,
                "active_song_overridden": bool(active and active != history_song),
                "history_signals_used": list(history.signals_used),
            },
        )

    if active:
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer=f"**Best choice today:** continue with **{active}**.",
            practice_steps=[
                f"**Why:** It is already your active song, so you can go straight into focused work.",
                f"**Practice it:** Choose one section of **{active}** and loop it in **Practice** or **Backing**.",
            ],
            suggested_next_action=f"Stay on **{active}** and pick the section that needs the most work today.",
            source_solver="RepertoireSolver(daily_active_song)",
            confidence=0.84,
            diagnostics={
                "repertoire_mode": "daily_song",
                "selection_reason": "active_song",
                "selected_song": active,
            },
        )

    pick = _catalog_practice_song_pick()
    if pick:
        title_line = f"**{pick['title']}** — {pick['artist']}"
        key_note = f" (concert key **{pick['key']}**)" if pick.get("key") else ""
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer=f"**Best choice today:** {title_line}",
            practice_steps=[
                f"**Why:** {pick['reason']}{key_note} — a clear chart you can work on section by section.",
                f"**Practice it:** Open **{pick['title']}** in the song picker and choose one section to focus on today.",
            ],
            suggested_next_action=f"Open **{pick['title']}** and set it as your active song.",
            source_solver="RepertoireSolver(daily_catalog)",
            confidence=0.82,
            diagnostics={
                "repertoire_mode": "daily_song",
                "selection_reason": "catalog_metadata",
                "selected_song": pick["title"],
            },
        )

    return CoachResponse(
        intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
        direct_answer="**Best choice today:** pick a song from your library that matches what you want to improve.",
        practice_steps=[
            "**Why:** Without recent practice history, choose a song you can practice in focused sections today.",
            "**Practice it:** Open the **song picker**, select a chart you know, and work one section at a time.",
        ],
        suggested_next_action="Open **Song Selection** and choose a song you want to move forward today.",
        source_solver="RepertoireSolver(daily_fallback)",
        confidence=0.78,
        diagnostics={"repertoire_mode": "daily_song", "selection_reason": "insufficient_context"},
    )


def solve_repertoire_recommendation(req: CoachRequest) -> CoachResponse | None:
    mode = _repertoire_query_mode(req.raw_question or req.normalized_question)
    instrument = _coach_instrument(req)
    song = req.context.active_song_title or "your active song"

    if mode == "daily_song":
        return _solve_daily_song_recommendation(req)

    if mode == "broad":
        steps = [
            "**Comfort piece** — a song you can play slowly in time; focus on **phrasing and tone**.",
            "**Development piece** — harmony that supports your current skill (e.g. clear changes for improv study).",
            "**Stretch piece** — slightly harder range, rhythm, or technique; keep tempo conservative.",
        ]
        if req.context.active_song_title:
            steps.append(
                f"Keep **{req.context.active_song_title}** as one anchor; add the other roles from your song list."
            )
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer="**Goal:** Balance repertoire by practice role, not only by similarity.",
            practice_steps=steps,
            suggested_next_action="Open the **song picker** and tag one comfort, one development, and one stretch tune.",
            source_solver="RepertoireSolver(broad)",
            confidence=0.86,
            diagnostics={
                "repertoire_mode": "broad",
                "context_completeness": context_completeness(req.context),
            },
        )

    if mode == "goal_improv_singular":
        pick = _catalog_improv_development_song()
        if pick:
            title_line = f"**{pick['title']}** — {pick['artist']}"
            reason = pick["reason"]
            key_note = f" (concert key **{pick['key']}**)" if pick.get("key") else ""
            return CoachResponse(
                intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
                direct_answer=f"**Best choice:** {title_line}",
                practice_steps=[
                    f"**Why:** {reason}{key_note} — clear sections to outline with chord tones.",
                    "**Practice it:** Loop the verse or chorus in **Backing**; improvise one **4-note motif** per section.",
                    "**Alternative:** Any trusted tune in your library with a repeating **I–V–vi–IV** or **ii–V** loop.",
                ],
                suggested_next_action=f"Open **{pick['title']}** in the song picker and set a short **Mission** on one section.",
                source_solver="RepertoireSolver(goal_improv_singular)",
                confidence=0.85,
                diagnostics={"repertoire_mode": "goal_improv_singular", "catalog_pick": pick["title"]},
            )
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer="**Best choice:** A tune in your library with **clear, repeating chord changes**.",
            practice_steps=[
                "**Why:** Improvisation grows fastest when you can outline **chord tones on strong beats** over a loop you know.",
                "**Practice it:** Pick one section, loop it in **Backing**, and restrict the first pass to roots and 3rds.",
            ],
            suggested_next_action="Open the **song picker** and choose a chart whose progression summary shows repeating changes.",
            source_solver="RepertoireSolver(goal_improv_singular_fallback)",
            confidence=0.8,
            diagnostics={"repertoire_mode": "goal_improv_singular", "catalog_pick": None},
        )

    if mode == "goal_improv":
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer=f"**Goal:** Pick repertoire that builds improvisation on **{instrument}**.",
            practice_steps=[
                "**Development piece:** choose a tune with clear **ii–V–I** or modal loops you can outline with chord tones.",
                "**Comfort piece:** same song at slow tempo — repeat one **motif** until it feels natural.",
                "**Stretch piece:** a tune with faster harmonic rhythm; improvise only on **strong beats** first.",
            ],
            suggested_next_action="Open **Creative → Missions** on a development tune after you can loop it in **Backing**.",
            source_solver="RepertoireSolver(goal_improv)",
            confidence=0.84,
            diagnostics={"repertoire_mode": "goal_improv"},
        )

    try:
        from music_ami_instant_solver import _similar_songs_answer

        legacy_ctx = {
            "coach_page": req.context.coach_page,
            "instrument": instrument,
            "level": req.context.level,
            "active_song": {"title": song},
            "title": song,
        }
        q = req.raw_question
        if "my current song" in (q or "").lower() and song:
            q = f"What songs are similar to {song}?"
        result = _similar_songs_answer(q or req.normalized_question, legacy_ctx)
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer=result.short_answer,
            source_solver="RepertoireSolver(similar_catalog)",
            confidence=0.8,
            diagnostics={"repertoire_mode": "similar", "model": result.model_name},
        )
    except ImportError:
        return CoachResponse(
            intent=CoachIntent.REPERTOIRE_RECOMMENDATION,
            direct_answer=(
                "Build a balanced repertoire: one **comfortable** song for tone/phrasing, "
                "one **harmony-rich** song for improvisation, and one **stretch** piece for technique."
            ),
            practice_steps=[
                "Pick a song you can already play slowly in time — focus on **musical phrasing**.",
                "Add a tune with clear **ii–V–I** or modal harmony for improv study.",
                "Keep one piece **slightly above** your performance tempo as a growth target.",
            ],
            suggested_next_action="Open the **song picker** and tag one song in each category.",
            source_solver="RepertoireSolver(fallback)",
            confidence=0.78,
            diagnostics={"repertoire_mode": mode, "context_completeness": context_completeness(req.context)},
        )


def solve_theory_explanation(req: CoachRequest) -> CoachResponse | None:
    # Every theory question used to get the same generic paragraph ("I = home, IV = lift ..."), whatever was asked.
    # Answer the concepts with a verified explanation, and say plainly when there is none instead of guessing.
    from music_coach_ami.theory_concepts import explain, unknown_topic_response

    answered = explain(req.raw_question or req.normalized_question)
    return answered if answered is not None else unknown_topic_response()


def solve_song_coaching(req: CoachRequest) -> CoachResponse:
    from music_coach_ami.bass_line_knowledge import compose_bass_line_suggestion, is_bass_line_content_request

    low = req.normalized_question.lower()
    if is_bass_line_content_request(req.normalized_question, low):
        payload = compose_bass_line_suggestion(req)
        return CoachResponse(
            intent=CoachIntent.SONG_COACHING,
            direct_answer=str(payload.get("direct_answer") or ""),
            practice_steps=list(payload.get("practice_steps") or []),
            what_to_listen_for=list(payload.get("what_to_listen_for") or []),
            suggested_next_action=str(payload.get("suggested_next_action") or ""),
            notation_abc=str(payload.get("notation_abc") or ""),
            notation_abc_sections=list(payload.get("notation_abc_sections") or []),
            source_solver="SongCoachSolver(bass_line)",
            confidence=0.88,
            diagnostics=dict(payload.get("diagnostics") or {}),
        )

    from music_coach_ami.musical_idea_knowledge import (
        format_section_display_label,
        resolve_practice_section_target,
        _chart_sections_from_request,
    )

    song = req.context.active_song_title or "your active song"
    target = resolve_practice_section_target(
        req.raw_question or req.normalized_question,
        chart_sections=_chart_sections_from_request(req),
        active_section=str(req.context.active_section or ""),
    )
    if target.get("ambiguous"):
        # Several numbered sections match and their chords differ: ask instead of silently choosing one.
        return CoachResponse(
            intent=CoachIntent.SONG_COACHING,
            direct_answer=f"For **{song}**: " + str(target.get("message") or ""),
            practice_steps=[],
            suggested_next_action="Ask again naming the exact section, for example "
            + _join_or([f"**{format_section_display_label(c) or c}**" for c in list(target.get("candidates") or [])[:3]])
            + ".",
            source_solver="SongCoachSolver",
            confidence=0.8,
            diagnostics={
                "resolved_section": "",
                "section_resolution": target,
                "section_source": str(target.get("source") or ""),
                "fallback_reason": "section_ambiguous",
            },
        )
    raw_section = str(target.get("section") or "").strip()
    section_display = format_section_display_label(raw_section) or raw_section
    explicit = bool(target.get("explicit") or target.get("source") == "explicit_question")
    if explicit and section_display:
        section = section_display
        direct = (
            f"For **{song}**, practice **{section}** as the target for this question. "
            f"You can connect it to another section later, but keep this pass on **{section}**."
        )
        loop_line = f"Loop **4–8 bars** of **{section}** with a metronome or Backing."
        next_line = (
            f"When **{section}** is clean 3× in a row, you can chain it to the next section."
        )
        if target.get("resolution_note"):
            direct += " " + str(target["resolution_note"])
    else:
        section = section_display or "the first section that feels shaky"
        direct = f"For **{song}**, prioritize **{section}** first — it becomes the anchor for the rest."
        loop_line = "Loop **4–8 bars** of that section with a metronome or Backing."
        next_line = "When clean 3× in a row, add the **next section** for a 2-section chain."
    bpm = req.context.tempo_bpm
    tempo_line = (
        f"Start at **{max(40, int(bpm * 0.75))} BPM** (~75% of {bpm}) if transitions stumble."
        if bpm
        else "Start **15–25% below** your target tempo until the section is clean."
    )
    return CoachResponse(
        intent=CoachIntent.SONG_COACHING,
        direct_answer=direct,
        practice_steps=[
            loop_line,
            tempo_line,
            next_line,
        ],
        suggested_next_action=f"Set Backing scope to **{section}** and log the session in Practice Log.",
        source_solver="SongCoachSolver",
        confidence=0.8,
        diagnostics={
            "resolved_section": raw_section or section_display,
            "section_resolution": target,
            "section_source": str(target.get("source") or ""),
        },
    )


def _join_or(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


def solve_song_editing_workflow(req: CoachRequest) -> CoachResponse:
    from music_coach_ami.song_editing_knowledge import (
        classify_song_editing_question,
        compose_song_editing_answer,
        song_editing_diagnostics,
    )

    classification = classify_song_editing_question(req.normalized_question, req.context)
    payload = compose_song_editing_answer(
        classification,
        req.context,
        question=req.normalized_question,
    )
    diag = song_editing_diagnostics(classification, req.context)
    return CoachResponse(
        intent=CoachIntent.SONG_EDITING_WORKFLOW,
        direct_answer=payload["direct_answer"],
        app_navigation_steps=list(payload.get("app_navigation_steps") or []),
        suggested_next_action=str(payload.get("suggested_next_action") or ""),
        source_solver="SongEditingWorkflowSolver",
        confidence=0.9,
        diagnostics=diag,
    )


SOLVER_REGISTRY: dict[CoachIntent, SolverFn] = {
    CoachIntent.PRACTICE_PLAN: solve_practice_plan,
    CoachIntent.TECHNIQUE_PROBLEM: solve_technique_problem,
    CoachIntent.APP_NAVIGATION: solve_app_navigation,
    CoachIntent.FEATURE_EXPLANATION: solve_feature_explanation,
    CoachIntent.CREATIVE_FEATURE_HELP: solve_creative_feature_help,
    CoachIntent.APP_FEATURE_RECOMMENDATION: solve_app_feature_recommendation,
    CoachIntent.IMPROVISATION_COACHING: solve_improvisation_coaching,
    CoachIntent.REPERTOIRE_RECOMMENDATION: solve_repertoire_recommendation,
    CoachIntent.THEORY_EXPLANATION: solve_theory_explanation,
    CoachIntent.SCALE_PRACTICE: solve_scale_practice,
    CoachIntent.SONG_COACHING: solve_song_coaching,
    CoachIntent.SONG_EDITING_WORKFLOW: solve_song_editing_workflow,
}
