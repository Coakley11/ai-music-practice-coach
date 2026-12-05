"""Stage routed Music Coach answers into the existing AMI insight UI."""

from __future__ import annotations

from typing import Any

from music_coach_ami.types import CoachRequest, CoachResponse


def stage_routed_music_coach_insight(
    st: Any,
    session_state: dict[str, Any],
    *,
    question: str,
    source_page: str,
    coach_req: CoachRequest,
    coach_resp: CoachResponse,
    diagnostics: dict[str, Any],
    question_id: str = "",
    source_state: dict[str, Any] | None = None,
) -> str:
    """Persist pending insight for main-panel card; returns insight_id."""
    from applied_math_return_insight import (
        SESSION_PENDING_KEY,
        build_return_insight_payload,
        stage_pending_insight,
        store_applied_math_insight,
    )
    from music_ami_instant_solver import MusicSolverResult, MusicSolverRoute

    markdown = coach_resp.composed_markdown()
    problem_type = coach_resp.intent.value
    solver_name = str(coach_resp.source_solver or "MusicCoachAMI")

    route = MusicSolverRoute(
        problem_type=problem_type,
        model_name=solver_name,
        model_rationale=f"Routed coach intent `{coach_resp.intent.value}`.",
    )
    result = MusicSolverResult(
        short_answer=markdown,
        math_idea="",
        problem_type=problem_type,
        model_name=solver_name,
        variables=str(coach_resp.diagnostics),
        assumptions=[],
        confidence_pct=int(min(95, max(60, coach_resp.confidence * 100))),
        computed=dict(coach_resp.diagnostics),
    )
    payload = build_return_insight_payload(
        question=question,
        source_app="music",
        source_page=source_page,
        question_id=question_id,
        route=route,
        result=result,
        context={"coach_page": coach_req.context.coach_page},
    )
    insight = payload.to_dict()
    insight["canonical_instant"] = True
    insight["coach_submit_diagnostics"] = dict(diagnostics)
    if "note_name_rows" in coach_resp.diagnostics:
        import copy
        insight["note_name_rows"] = copy.deepcopy(coach_resp.diagnostics["note_name_rows"])
    insight["model_name"] = solver_name
    # Solver / router names stay in diagnostics only — not musician-facing copy.
    insight["method"] = ""
    insight["assumptions"] = []
    if getattr(coach_resp, "notation_abc", None):
        insight["notation_abc"] = str(coach_resp.notation_abc or "")
    sections = getattr(coach_resp, "notation_abc_sections", None) or []
    if sections:
        insight["notation_abc_sections"] = [str(s) for s in sections if str(s).strip()]
    elif insight.get("notation_abc"):
        insight["notation_abc_sections"] = [str(insight["notation_abc"])]
    tabs=(getattr(coach_resp,"diagnostics",None) or {}).get("bass_tab_sections")
    if tabs:insight["bass_tab_sections"]=tabs
    fingerings=(getattr(coach_resp,"diagnostics",None) or {}).get("fingering_instruction")
    if fingerings:insight["fingering_instruction"]=fingerings
    nav = (getattr(coach_resp, "diagnostics", None) or {}).get("warmup_nav")
    if isinstance(nav, dict) and nav.get("count"):
        insight["warmup_nav"] = nav   # the card's "Next exercise" / "Whole warmup" buttons (a view change, never a new warmup)
    action = (getattr(coach_resp, "diagnostics", None) or {}).get("open_in_missions")
    if isinstance(action, dict) and (isinstance(action.get("example"), dict) or isinstance(action.get("motif"), dict)):
        insight["open_in_missions"] = action  # the card's "Open in Missions" button (exact example, not regenerated)
    _ex = (getattr(coach_resp, "diagnostics", None) or {}).get("generated_exercise")
    try:
        from ami_backing_exercise import practice_target as _practice_target
    except ImportError:
        _practice_target = lambda e: isinstance(e, dict) and e.get("engine_detail") == "song_improvisation"
    if isinstance(_ex, dict) and _ex.get("id") and _practice_target(_ex):
        # Stage C: the card's "Practice with Backing" button (re-checked against the stored version and the active song on click)
        insight["practice_with_backing"] = {"exercise_id": str(_ex["id"]), "song_title": str((_ex.get("context") or {}).get("song_title") or ""),
                                            "section": str((_ex.get("provenance") or {}).get("section") or "")}
    try:  # Stage F: an imported melody (or a version of it) on this card can be saved exactly as shown
        from music_coach_ami import conversation_state as _cs
        from music_coach_ami.exercise_imported import is_imported as _is_imported

        _ver = _cs.current_version(session_state)
        _vex = (_ver or {}).get("exercise") or {}
        _shown = str((getattr(coach_resp, "diagnostics", None) or {}).get("generated_exercise_id") or "")
        try:
            from music_coach_ami.exercise_song_improv import is_song_improv as _is_generated
        except ImportError:
            _is_generated = lambda e: False   # noqa: E731
        if (_is_imported(_vex) or _is_generated(_vex)) and _vex.get("id") and _shown == str(_vex["id"]):
            insight["save_exercise"] = {"exercise_id": str(_vex["id"])}
    except Exception:
        pass
    try:  # up to three next questions, each an exact phrase AMI executes (deterministic, no model call)
        from music_coach_ami.followup_suggestions import attach_to_insight, song_context_from_request

        attach_to_insight(insight, question=question, response=coach_resp, session=session_state,
                          ami_ctx=song_context_from_request(coach_req))
    except Exception:
        insight.pop("followup_suggestions", None)

    iid = store_applied_math_insight(
        insight,
        source_state=source_state,
        st=st,
    )
    if not iid:
        iid = str(insight.get("insight_id") or "").strip()
    try:
        if getattr(st, "session_state", None) is not session_state:
            st.session_state = session_state
    except Exception:
        pass
    stage_pending_insight(st, insight, return_context=source_state)
    session_state[SESSION_PENDING_KEY] = insight
    session_state["_ami_insight_return_preserve"] = True
    session_state["_ami_music_instant_canonical"] = {
        "insight_id": iid,
        "question_id": question_id,
        "result_path": diagnostics.get("result_path"),
    }
    session_state["_ami_submit_render_insight_this_run"] = True
    session_state["_ami_last_submit_source_page"] = source_page
    session_state["_ami_force_insight_render"] = True
    return iid
