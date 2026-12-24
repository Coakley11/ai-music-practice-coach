"""Assignment practice context: launching into the real tools, coming back, and what counts.

Three jobs, and the third is the one that has to stay honest.

**Launching.** The Center lives inside Music Practice Coach now, so an assigned activity opens by
in-app navigation rather than a URL round trip. The same parameters an emailed link would carry are
applied through the app's own deep-link path (``edu_launch.build_launch_params``), so the settings a
student gets from a button and from a link cannot drift apart. The in-app path never serialises an
identity or a workspace, because there is no URL to put one in.

**Coming back.** While an assignment context is active the student sees a "Return to Assignment"
control wherever they are. The context survives moving between activities, so progress is not lost
by visiting the Songs page on the way.

**What counts.** The context is started by an explicit press and ended by an explicit press. Nothing
is attributed to an assignment because a student happened to be practising:

* a completion signal is credited only when an assignment context is active AND the signal's
  activity matches the step's activity;
* only activities whose registry entry names a real completion signal can produce automatic
  evidence at all;
* the same signal replayed -- a rerun, a repeated callback, a refresh -- is refused by a unique
  index on (assignment, student, level, source, source_ref), and the store reports that it was
  already banked rather than counting it twice;
* interrupted playback produces no signal, because the signal is emitted when the audio reaches the
  end of a pass and not before;
* credited time comes from the arrangement -- bars x beats / tempo -- never from wall clock, so idle
  time cannot become practice time;
* the settings actually in force are recorded next to the ones the teacher assigned, as
  information, never as a pass or a fail.

And the thing none of this establishes: a finished pass means the accompaniment played through. It
is not evidence that the student played their instrument, and says nothing about how it sounded.
"""

from __future__ import annotations

from typing import Any

CONTEXT_KEY = "_edu_active_assignment"
PENDING_LAUNCH_KEY = "_edu_pending_launch"

#: Settings whose assigned-vs-used comparison is reported. Taken from the registry per activity.
_USED_SETTING_SOURCES: dict[str, tuple[str, ...]] = {
    "key": ("suite_display_key", "display_key", "practice_key"),
    "tempo_bpm": ("suite_bpm", "bpm"),
    "section": ("suite_section_focus", "section_focus"),
    "feel": ("suite_groove", "groove"),
    "instrument": ("suite_instrument", "instrument"),
}


def _melody_loaded_on_backing(session_state: Any) -> bool:
    """Is a Practice Melody actually loaded on the Backing page right now?

    The one guard the registry currently names. A finished backing pass happens whether the student
    is playing a plain backing track or working a melody handed over to that page, so crediting a
    Practice Melody step needs this to be true at the moment the signal fires.
    """
    try:
        from practice_melody_backing import BACKING_MELODY_KEY
    except Exception:
        return False
    try:
        return bool(session_state.get(BACKING_MELODY_KEY))
    except Exception:
        return False


#: Guard name -> the predicate that evaluates it. Keys must match
#: ``edu_activity_registry.KNOWN_SIGNAL_GUARDS`` exactly; a test asserts they do, so a guard can
#: never be declared and then silently never checked.
SIGNAL_GUARDS = {
    "melody_loaded_on_backing": _melody_loaded_on_backing,
}

#: Why a guard refusing is not a failure: it means the signal came from a different route, and that
#: practice is student-reported rather than uncounted.
GUARD_REFUSED_REASONS = {
    "melody_loaded_on_backing":
        "a pass finished but no Practice Melody was loaded on the Backing page, so this was "
        "backing-track practice rather than melody practice; report melody practice instead",
}


def active_assignment(session_state: Any) -> dict | None:
    """The assignment context, or None when the student is practising for themselves."""
    context = session_state.get(CONTEXT_KEY)
    return dict(context) if isinstance(context, dict) and context.get("assignment_id") else None


def begin_assignment_practice(
    session_state: Any,
    *,
    assignment_id: str,
    step_id: str,
    activity_kind: str,
    attempt_id: str = "",
    assigned_settings: dict | None = None,
    title: str = "",
) -> dict:
    """Start assignment practice. Only ever called from an explicit press on a step."""
    context = {
        "assignment_id": str(assignment_id),
        "step_id": str(step_id),
        "activity_kind": str(activity_kind),
        "attempt_id": str(attempt_id or ""),
        "assigned_settings": dict(assigned_settings or {}),
        "title": str(title or ""),
    }
    session_state[CONTEXT_KEY] = context
    return context


def end_assignment_practice(session_state: Any) -> None:
    """Stop attributing practice to an assignment. The student's own practice resumes being theirs."""
    session_state.pop(CONTEXT_KEY, None)
    session_state.pop(PENDING_LAUNCH_KEY, None)
    session_state.pop(AUTH_USER_KEY, None)


AUTH_USER_KEY = "_edu_auth_user_id"


def launch_assignment_step(
    st: Any,
    session_state: Any,
    *,
    assignment_id: str,
    step_id: str,
    activity_kind: str,
    settings: dict | None = None,
    student_workspace_id: str,
    attempt_id: str = "",
    title: str = "",
    auth_user_id: str = "",
) -> dict[str, str]:
    """Open the assigned activity in the real tools, with the teacher's settings applied.

    Returns the parameters applied, so a caller can assert what was handed over. Raises
    ``edu_launch.LaunchRefused`` rather than guessing if the workspace is not the student's own.
    """
    from edu_launch import FORBIDDEN_PARAMS, activity_page, build_launch_params

    params = build_launch_params(
        activity_kind=activity_kind,
        settings=dict(settings or {}),
        student_workspace_id=student_workspace_id,
        assignment_id=assignment_id,
        step_id=step_id,
    )
    leaked = set(params) & set(FORBIDDEN_PARAMS)
    if leaked:  # pragma: no cover - build_launch_params strips these; belt and braces
        raise ValueError(f"launch parameters must never carry {sorted(leaked)}")

    if auth_user_id:
        # The completion hook in backing_key_cycle reads this. It is the student's OWN verified id,
        # and `edu_store.resolve_identity` re-checks it against the signed-in session on every call,
        # so a tampered session value is refused rather than trusted.
        session_state[AUTH_USER_KEY] = str(auth_user_id)

    begin_assignment_practice(
        session_state,
        assignment_id=assignment_id,
        step_id=step_id,
        activity_kind=activity_kind,
        attempt_id=attempt_id,
        assigned_settings=dict(settings or {}),
        title=title,
    )

    page = activity_page(activity_kind)
    if page:
        session_state["studio_page"] = page
    session_state[PENDING_LAUNCH_KEY] = dict(params)

    # Apply through the app's own deep-link path, so prescribed settings take effect exactly as
    # they would from a link. Query parameters are the app's existing entry point for this.
    try:
        st.query_params.clear()
        for name, value in params.items():
            st.query_params[name] = value
    except Exception:
        # An older Streamlit, or a stub in tests: the context and the page are still set, so the
        # student lands in the right tool even if the settings need re-applying.
        pass
    return dict(params)


def used_settings_from_session(session_state: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    """What is actually in force right now, for the settings an activity reports on."""
    out: dict[str, Any] = {}
    for field in fields:
        for source in _USED_SETTING_SOURCES.get(field, ()):  # first match wins
            if session_state.get(source) not in (None, ""):
                out[field] = session_state.get(source)
                break
    return out


def settings_activity(assigned: dict, used: dict, fields: tuple[str, ...]) -> dict:
    """Assigned beside actually-used, for "Assignment Settings & Activity".

    Informational only. Nothing here marks an assignment failed, and nothing here contributes to
    credited time: a student may have an excellent reason to slow a passage down.
    """
    rows = {}
    for field in fields:
        if field not in assigned and field not in used:
            continue
        a = assigned.get(field)
        u = used.get(field)
        rows[field] = {
            "assigned": a,
            "used": u,
            "same": (a is None or u is None) or (str(a).strip().lower() == str(u).strip().lower()),
        }
    return rows


def record_pass_if_assigned(
    session_state: Any,
    auth_user_id: str,
    *,
    pass_signature: str,
    bars: int = 0,
    beats_per_bar: int = 4,
    tempo_bpm: int = 0,
    activity_kind: str = "",
    metrics: dict | None = None,
) -> dict:
    """Credit one completed pass, but only if it genuinely belongs to an assignment.

    Returns a small report: whether it was banked, and why not when it was not. Never raises for the
    ordinary "this was independent practice" case, because that is not an error -- it is the normal
    state of a student playing for themselves.
    """
    import edu_activity_registry as registry

    report: dict[str, Any] = {"banked": False, "reason": "", "credited_seconds": 0}

    context = active_assignment(session_state)
    if context is None:
        report["reason"] = "independent practice: no assignment context is active"
        return report

    if not str(pass_signature or "").strip():
        report["reason"] = "no pass signature: nothing to deduplicate against, so nothing is banked"
        return report

    step_kind = str(context.get("activity_kind") or "")
    if activity_kind and activity_kind != step_kind:
        report["reason"] = (
            f"signal came from {activity_kind!r} but the assigned step is {step_kind!r}"
        )
        return report

    activity = registry.BY_KEY.get(step_kind)
    if activity is None:
        report["reason"] = f"unknown activity {step_kind!r}"
        return report
    if activity.completion_signal is None:
        report["reason"] = (
            f"{activity.label} emits no completion signal; its practice is student-reported"
        )
        return report

    if activity.signal_guard:
        predicate = SIGNAL_GUARDS.get(activity.signal_guard)
        if predicate is None:
            report["reason"] = (
                f"{activity.label} names signal guard {activity.signal_guard!r}, which nothing "
                "evaluates; nothing is banked on an unchecked condition"
            )
            return report
        if not predicate(session_state):
            report["reason"] = GUARD_REFUSED_REASONS.get(
                activity.signal_guard,
                f"the condition {activity.signal_guard!r} did not hold when the signal fired")
            report["guard_refused"] = activity.signal_guard
            return report

    attempt_id = str(context.get("attempt_id") or "")
    if not attempt_id:
        report["reason"] = "no attempt open for this step"
        return report

    seconds = 0
    if bars and tempo_bpm:
        from edu_verification import CompletedPass

        seconds = int(round(CompletedPass(
            bars=int(bars), beats_per_bar=int(beats_per_bar or 4), bpm=int(tempo_bpm)
        ).seconds))

    assigned = dict(context.get("assigned_settings") or {})
    used = used_settings_from_session(session_state, activity.settings_activity_fields)
    comparison = settings_activity(assigned, used, activity.settings_activity_fields)

    payload = dict(metrics or {})
    payload.update({
        "pass_signature": str(pass_signature),
        "bars": int(bars or 0),
        "beats_per_bar": int(beats_per_bar or 0),
        "tempo_bpm": int(tempo_bpm or 0),
        "credited_seconds": seconds,
        "settings_activity": comparison,
        # Stated in the record itself, so a later reader of the raw data cannot mistake it.
        "means": "accompaniment audio reached the end of a pass; not instrumental performance",
    })

    import edu_store as store

    banked = store.record_automatic_evidence(
        auth_user_id,
        assignment_id=str(context["assignment_id"]),
        step_id=str(context["step_id"]),
        attempt_id=attempt_id,
        source=str(activity.completion_signal),
        source_ref=str(pass_signature),
        metrics=payload,
        credited_seconds_delta=seconds,
    )
    report["banked"] = bool(banked)
    report["credited_seconds"] = seconds if banked else 0
    report["settings_activity"] = comparison
    if not banked:
        report["reason"] = "this pass was already recorded; a replay is not a second pass"
    return report


def record_engagement_if_assigned(
    session_state: Any,
    auth_user_id: str,
    *,
    signal: str,
    event_ref: str,
    metrics: dict | None = None,
) -> dict:
    """Bank an ENGAGEMENT signal: the student genuinely used the tool, with no duration attached.

    The difference from ``record_pass_if_assigned`` is the whole reason this exists separately. A
    completed audio pass carries a length, so it can credit minutes. An engagement signal -- the
    coach built a plan, a composition was saved, a mission was started -- carries none, and
    ``credited_seconds`` is deliberately absent from what this writes. A dashboard that turned one of
    these into minutes would be inventing time.

    The same three protections as the pass path apply, for the same reasons: nothing is banked
    outside an active assignment context, the signal's activity must match the assigned step, and
    ``event_ref`` is the deduplication key so a rerun or a replayed callback banks once.
    """
    import edu_activity_registry as registry

    report: dict[str, Any] = {"banked": False, "reason": "", "signal": str(signal)}

    context = active_assignment(session_state)
    if context is None:
        report["reason"] = "independent practice: no assignment context is active"
        return report

    declared = registry.SIGNALS.get(str(signal))
    if declared is None:
        report["reason"] = f"{signal!r} is not a signal the application declares"
        return report
    if declared.credits_minutes:
        report["reason"] = (
            f"{signal!r} carries a duration and belongs on the completion path, not here"
        )
        return report

    if not str(event_ref or "").strip():
        report["reason"] = "no event reference: nothing to deduplicate against, so nothing is banked"
        return report

    step_kind = str(context.get("activity_kind") or "")
    activity = registry.BY_KEY.get(step_kind)
    if activity is None:
        report["reason"] = f"unknown activity {step_kind!r}"
        return report
    if signal not in activity.engagement_signals:
        report["reason"] = (
            f"{activity.label} does not declare {signal!r}; the signal came from a different tool"
        )
        return report

    attempt_id = str(context.get("attempt_id") or "")
    if not attempt_id:
        report["reason"] = "no attempt open for this step"
        return report

    assigned = dict(context.get("assigned_settings") or {})
    used = used_settings_from_session(session_state, activity.settings_activity_fields)

    payload = dict(metrics or {})
    payload.update({
        "event_ref": str(event_ref),
        "signal": str(signal),
        "settings_activity": settings_activity(assigned, used, activity.settings_activity_fields),
        # No credited_seconds. Its absence is the point, and is stated so a later reader of the raw
        # row cannot mistake silence for zero-that-should-have-been-filled-in.
        "carries_duration": False,
        "means": declared.means,
    })
    if declared.is_start_only:
        payload["start_only"] = True

    import edu_store as store

    banked = store.record_automatic_evidence(
        auth_user_id,
        assignment_id=str(context["assignment_id"]),
        step_id=str(context["step_id"]),
        attempt_id=attempt_id,
        source=str(signal),
        source_ref=str(event_ref),
        metrics=payload,
        credited_seconds_delta=0,
    )
    report["banked"] = bool(banked)
    if not banked:
        report["reason"] = "this event was already recorded; a replay is not a second use"
    return report
