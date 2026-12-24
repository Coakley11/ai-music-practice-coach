"""Teacher Center and Student Center — the rendered interface.

The presentation rule this module exists to enforce, stated once here and applied everywhere below:

    Recorded activity, student reports, submitted recordings, AI analysis and teacher approval are
    five different things. They are never summed into one number, never share a column, and never
    borrow each other's words. "Complete", "approved" and anything resembling "mastered" appear only
    against a teacher's own disposition.

So a teacher reading a dashboard can always tell, without clicking, whether a figure came from the
application watching, from the student saying so, or from the teacher listening.

These render functions take the signed-in account's auth user id and go through ``edu_store``, which
scopes every query to that account with row-level security in force. A page cannot ask for another
student's rows.
"""

from __future__ import annotations

import re

from typing import Any

import edu_store as store
from edu_verification import (
    VERIFICATION_LEVELS,
    activity_label,
    attained_level,
    completion_percentage,
    step_is_complete,
)

#: How each level is shown. The icon is a signifier, never a judgement.
LEVEL_PRESENTATION: dict[str, dict[str, str]] = {
    "confirmed_untimed": {
        "icon": "👁️",
        "label": "Tool use confirmed, duration not measured",
        "meaning": "The app saw the student use this tool. It cannot say for how long, so the "
                   "minutes beside it are the student's own figure, not a measurement.",
    },
    "auto_tracked": {
        "icon": "📊",
        "label": "Practice activity recorded",
        "meaning": "The app observed this activity with these settings. It does not show that the "
                   "student played their instrument.",
    },
    "self_reported": {
        "icon": "✍️",
        "label": "Student reported",
        "meaning": "The student logged this themselves. Not independently verified.",
    },
    "recording_submitted": {
        "icon": "🎙️",
        "label": "Recording submitted",
        "meaning": "A take exists. Its quality is not judged by this label.",
    },
    "ai_analyzed": {
        "icon": "🤖",
        "label": "AI analysis of submitted take",
        "meaning": "An analysis ran on a real recording. Not a teacher's assessment.",
    },
    "teacher_reviewed": {
        "icon": "✅",
        "label": "Teacher reviewed",
        "meaning": "You listened and judged this yourself.",
    },
}

NO_ASSESSMENT = "No performance assessment"


def _st():
    import streamlit as st

    return st


def _minutes(seconds: Any) -> int:
    try:
        return int(seconds or 0) // 60
    except (TypeError, ValueError):
        return 0


def render_evidence_ladder(levels: list[str], *, compact: bool = False) -> None:
    """Every level, always all of them, so an absence is visible rather than implied."""
    st = _st()
    present = {str(level or "").strip().lower() for level in levels}
    cols = st.columns(5)
    for col, level in zip(cols, VERIFICATION_LEVELS):
        info = LEVEL_PRESENTATION[level]
        have = level in present
        with col:
            if have:
                st.markdown(f"**{info['icon']} {info['label']}**")
            else:
                st.markdown(
                    f"<span style='color:#9ca3af'>{info['icon']} {info['label']} — none</span>",
                    unsafe_allow_html=True,
                )
            if not compact:
                st.caption(info["meaning"] if have else "—")


def render_verification_key() -> None:
    st = _st()
    with st.expander("What these five labels mean", expanded=False):
        st.markdown(
            "The application can show that its tools ran with particular settings, and that audio "
            "completed particular passes. **It cannot show that a student played their instrument, "
            "played in time, or played the right notes** — except where a recording was submitted "
            "and analysed, or where you listened yourself."
        )
        for level in VERIFICATION_LEVELS:
            info = LEVEL_PRESENTATION[level]
            st.markdown(f"- {info['icon']} **{info['label']}** — {info['meaning']}")


# ---------------------------------------------------------------------------
# Teacher Center
# ---------------------------------------------------------------------------

def render_teacher_center(auth_user_id: str, *, app_base_url: str = "") -> None:
    st = _st()
    st.header("Teacher Center")

    teacher_id = store.member_id_for(auth_user_id, "teacher")
    if not teacher_id:
        st.warning("This account is not registered as a teacher.")
        return

    render_verification_key()

    import edu_program_ui

    edu_program_ui.render_notifications(auth_user_id, role="teacher")

    tabs = st.tabs(["Students", "Practice programs", "Assignments", "Review queue", "Progress",
                    "Development"])

    # --- Students -------------------------------------------------------
    with tabs[0]:
        students = store.teacher_students(auth_user_id)
        if students:
            st.dataframe(
                [
                    {
                        "Student": s["display_name"],
                        "Relationship": s["enrollment_status"],
                        "Accepted": s["accepted_at"].strftime("%Y-%m-%d") if s["accepted_at"] else "—",
                    }
                    for s in students
                ],
                hide_index=True,
                use_container_width=True,
            )
            st.caption(
                "You can only see accounts that accepted your invitation and recorded consent. "
                "Their private practice, compositions and recordings stay private."
            )
        else:
            st.info("No students yet. Invite one below.")

        st.subheader("Invite a student")
        with st.form("edu_invite_form"):
            email = st.text_input("Their email address", placeholder="student@example.com")
            days = st.slider("Invitation valid for (days)", 1, 30, 7)
            if st.form_submit_button("Create invitation"):
                try:
                    created = store.create_invite(
                        auth_user_id, email=email, ttl_hours=days * 24
                    )
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))
                else:
                    from edu_invite import invite_link

                    link = invite_link(app_base_url or "", created["raw_token"])
                    st.success("Invitation created. Send this link to the student.")
                    st.code(link or created["raw_token"], language=None)
                    st.caption(
                        "This link is shown once and is single use. The token itself is not stored "
                        "in the database — only a hash — so it cannot be recovered later."
                    )

        pending = store.teacher_pending_invites(auth_user_id)
        if pending:
            st.caption(f"{len(pending)} invitation(s) still open and unused.")
            for invite in pending:
                row = st.columns([3, 1])
                sent = invite.get("created_at")
                expires = invite.get("expires_at")
                row[0].caption(
                    f"Sent {sent.strftime('%Y-%m-%d') if sent else '—'} · "
                    f"expires {expires.strftime('%Y-%m-%d') if expires else '—'}"
                )
                if row[1].button("Cancel", key=f"edu_cancel_invite_{invite['id']}"):
                    if store.cancel_invitation(auth_user_id, str(invite["id"])):
                        st.success("Invitation cancelled. The link no longer works.")
                        st.rerun()
                    else:
                        st.warning("That invitation has already been used or cancelled.")

        st.divider()
        render_relationships(auth_user_id, "teacher")

    # --- Practice programs ----------------------------------------------
    with tabs[1]:
        edu_program_ui.render_program_builder(auth_user_id, teacher_id)
        st.divider()
        edu_program_ui.render_saved_programs(auth_user_id)

    # --- Assignments ----------------------------------------------------
    with tabs[2]:
        _render_assignment_builder(auth_user_id, teacher_id)
        st.divider()
        st.subheader("Your assignments")
        for assignment in store.teacher_assignments(auth_user_id):
            with st.container(border=True):
                st.markdown(f"**{assignment['title']}**")
                if assignment["objective"]:
                    st.caption(assignment["objective"])
                rule = assignment["completion_rule"] or {}
                requires = [
                    label
                    for flag, label in (
                        ("require_recording", "a recording"),
                        ("require_ai_report", "an AI report"),
                        ("require_teacher_review", "your review"),
                    )
                    if rule.get(flag)
                ]
                st.caption(
                    "Counts as complete when: "
                    + (", ".join(requires) if requires else "the student reports it")
                    + (f" · at least {rule['min_credited_minutes']} app-measured minutes"
                       if rule.get("min_credited_minutes") else "")
                )

    # --- Review queue ---------------------------------------------------
    with tabs[3]:
        edu_program_ui.render_teacher_submissions(auth_user_id)
        submissions = store.submissions_for_teacher(auth_user_id)
        if not submissions:
            st.info("Nothing waiting for review.")
        for sub in submissions:
            with st.container(border=True):
                st.markdown(f"**{sub['display_name']} — {sub['title']}**")
                evidence = store.progress_for_assignment(auth_user_id, str(sub["assignment_id"]))
                mine = [e for e in evidence if str(e["student_member_id"]) == str(sub["student_member_id"])]
                render_evidence_ladder([e["level"] for e in mine], compact=True)
                claim = sub["student_claim"] or {}
                if claim:
                    st.caption(f"Student reports: {claim.get('minutes', '—')} min · {claim.get('note', '')}")
                st.caption(
                    "App-measured and student-reported figures are shown separately above. "
                    "Where they disagree, both are shown; the system does not adjudicate."
                )
                with st.form(f"review_{sub['id']}"):
                    disposition = st.radio(
                        "Your disposition",
                        ["accepted", "needs_work", "incomplete", "excused"],
                        horizontal=True,
                        key=f"disp_{sub['id']}",
                    )
                    feedback = st.text_area("Feedback for the student", key=f"fb_{sub['id']}")
                    if st.form_submit_button("Record review"):
                        store.review_submission(
                            auth_user_id, str(sub["id"]), disposition=disposition, feedback=feedback
                        )
                        st.success("Review recorded.")
                        st.rerun()

    # --- Progress -------------------------------------------------------
    with tabs[4]:
        _render_panel("The progress summary", edu_program_ui.render_progress_dashboard,
                      auth_user_id)
        st.divider()
        st.markdown("**By assignment**")
        assignments = store.teacher_assignments(auth_user_id)
        if not assignments:
            st.info("No assignments yet.")
        else:
            _render_assignment_progress(auth_user_id, assignments)

    # --- Development -----------------------------------------------------
    with tabs[5]:
        _render_panel("The development plan", edu_program_ui.render_curriculum,
                      auth_user_id)


def _student_workspace_id() -> str:
    """The signed-in student's own workspace, as the rest of the suite resolves it.

    Without this, launch_assignment_step refuses with "no student workspace resolved"
    and "Start practising" fails for every student in the integrated application: the
    demo app passed a workspace and this entry point did not (found 2026-12-24 by the
    browser acceptance run).

    Deliberately NOT studio_history_cloud.active_workspace_id, whose failure path
    returns the suite default "daniel": attributing a student's launch to somebody
    else's workspace is worse than refusing. On any failure this returns "" and the
    launch refuses as before, rather than guessing.
    """
    try:
        from suite_workspace import get_active_workspace_id, normalize_workspace_id

        return str(normalize_workspace_id(get_active_workspace_id(_st())) or "")
    except Exception:  # noqa: BLE001 - refuse rather than guess
        return ""


def _render_panel(label: str, render, *args) -> None:
    """Render one teacher-centre panel in isolation.

    A panel that fails reports its own failure and leaves every other tab usable; it does
    not take the whole Teacher & Student Center down with it. The error is shown, never
    swallowed, and no educational record is written or removed on this path.
    """
    st = _st()
    try:
        render(*args)
    except Exception as exc:  # noqa: BLE001 - deliberate panel-level containment
        st.error(
            f"{label} could not be shown. The rest of this page still works and nothing "
            f"has been changed. Please report this. Details: {exc}"
        )


def _render_assignment_progress(auth_user_id: str, assignments: list[dict]) -> None:
    """Per-assignment evidence, kept out of render_teacher_center so an early exit here cannot
    skip a later tab -- which is what a bare `return` inside a tab body used to do."""
    st = _st()
    choice = st.selectbox(
        "Assignment", assignments, format_func=lambda a: a["title"], key="edu_progress_pick"
    )
    if not choice:
        return
    assignment_id = str(choice["id"])
    evidence = store.progress_for_assignment(auth_user_id, assignment_id)
    attempts = store.attempts_for_assignment(auth_user_id, assignment_id)
    if not evidence and not attempts:
        st.info("No recorded activity yet for this assignment.")
        return

    by_student: dict[str, dict] = {}
    for row in evidence:
        entry = by_student.setdefault(
            row["display_name"], {"levels": [], "keys": [], "app_seconds": 0}
        )
        entry["levels"].append(row["level"])
        metrics = row["metrics"] or {}
        if metrics.get("key"):
            entry["keys"].append(metrics["key"])
    for row in attempts:
        entry = by_student.setdefault(
            row["display_name"], {"levels": [], "keys": [], "app_seconds": 0}
        )
        entry["app_seconds"] += int(row["credited_seconds"] or 0)

    rule = choice["completion_rule"] or {}
    for name, entry in by_student.items():
        with st.container(border=True):
            st.markdown(f"**{name}**")
            left, right = st.columns(2)
            left.metric("App-measured active time", f"{_minutes(entry['app_seconds'])} min")
            reported = sum(
                int((row["metrics"] or {}).get("minutes") or 0)
                for row in evidence
                if row["display_name"] == name and row["level"] == "self_reported"
            )
            right.metric("Student reported", f"{reported} min")
            st.caption(
                "Two different kinds of evidence. They are not added together, because they do "
                "not measure the same thing."
            )
            if entry["keys"]:
                st.caption("Keys completed: " + ", ".join(dict.fromkeys(entry["keys"])))
            render_evidence_ladder(entry["levels"])
            attained = attained_level(entry["levels"])
            if rule.get("require_teacher_review") and attained != "teacher_reviewed":
                st.info("Not complete: your review is required before this counts.")
            elif attained:
                st.caption(f"Highest level reached: {LEVEL_PRESENTATION[attained]['label']}")
            if "recording_submitted" not in entry["levels"]:
                st.caption(f"🎙️ {NO_ASSESSMENT} — no recording was submitted.")


# Which prescribed settings a teacher fills in, and how. Driven entirely by the registry: an
# activity lists the fields it accepts and exactly those appear. Adding a tenth activity adds no
# code here.
_SETTING_WIDGETS: dict[str, dict[str, Any]] = {
    "song": {"label": "Song", "kind": "text", "default": "Blue Bossa"},
    "section": {"label": "Section", "kind": "text", "default": "verse"},
    "key": {"label": "Key", "kind": "text", "default": "Cm"},
    "tempo_bpm": {"label": "Tempo (bpm)", "kind": "int", "default": 120, "min": 40, "max": 260},
    "feel": {"label": "Feel / groove", "kind": "text", "default": ""},
    "instrument": {"label": "Instrument", "kind": "text", "default": ""},
    "bars": {"label": "Bars per pass", "kind": "int", "default": 32, "min": 1, "max": 512},
    "beats_per_bar": {"label": "Beats per bar", "kind": "int", "default": 4, "min": 1, "max": 16},
    "required_keys": {"label": "Required keys (comma separated)", "kind": "list",
                      "default": "C, F, Bb, Eb, Ab, Db"},
    "exercise": {"label": "Exercise", "kind": "text", "default": ""},
    "scale_type": {"label": "Scale or arpeggio", "kind": "text", "default": ""},
    "melody_mode": {"label": "Melody mode", "kind": "text", "default": ""},
    "mission": {"label": "Mission", "kind": "text", "default": ""},
    "take_count": {"label": "Takes to layer", "kind": "int", "default": 2, "min": 1, "max": 32},
}

_REQUIREMENT_WIDGETS: dict[str, dict[str, Any]] = {
    "minutes": {"label": "Required minutes", "default": 15, "min": 0, "max": 180},
    "passes": {"label": "Completed passes required", "default": 6, "min": 0, "max": 200},
    "repetitions": {"label": "Repetitions required", "default": 5, "min": 0, "max": 500},
    "takes": {"label": "Takes required", "default": 1, "min": 0, "max": 50},
    "submissions": {"label": "Submissions required", "default": 1, "min": 0, "max": 20},
}


def _evidence_note(activity: Any) -> str:
    """What this activity's completion evidence actually means. Said plainly, to the teacher.

    The owner's standing requirement: completed audio playback must not be described as verified
    instrumental performance. So the automatic case says what it really observed — that the
    accompaniment reached the end of a pass — and nothing about how the student played.
    """
    if activity.completion_signal is None:
        return (
            "**Student-reported.** This tool emits no completion signal, so the app cannot tell "
            "whether the student practised. What you will see is what the student says they did."
        )
    if activity.signal_guard:
        # A guarded signal covers one route, not the whole activity. Saying "automatically
        # tracked" without that qualification would overstate what was measured.
        return f"**Automatically tracked, with a limit.** {activity.signal_scope}"
    return (
        "**Automatically tracked.** The app records a pass when the accompaniment audio reaches "
        "the end of a pass. That is evidence the student *ran* the exercise through — it is not "
        "evidence that they played their instrument, and it says nothing about how it sounded."
    )


def _render_step_fields(st: Any, activity: Any, index: int) -> tuple[dict, dict]:
    """Render exactly the settings and requirements this activity declares."""
    settings: dict[str, Any] = {}
    requirements: dict[str, Any] = {}

    fields = [f for f in activity.setting_fields if f in _SETTING_WIDGETS]
    for row_start in range(0, len(fields), 3):
        row = fields[row_start:row_start + 3]
        cols = st.columns(len(row))
        for col, field in zip(cols, row):
            spec = _SETTING_WIDGETS[field]
            widget_key = f"edu_s{index}_{field}"
            if spec["kind"] == "int":
                settings[field] = int(col.number_input(
                    spec["label"], spec["min"], spec["max"], spec["default"], key=widget_key
                ))
            else:
                raw = col.text_input(spec["label"], value=spec["default"], key=widget_key)
                if spec["kind"] == "list":
                    settings[field] = [x.strip() for x in str(raw).split(",") if x.strip()]
                elif str(raw).strip():
                    settings[field] = str(raw).strip()

    req_fields = [f for f in activity.requirement_fields if f in _REQUIREMENT_WIDGETS]
    if req_fields:
        cols = st.columns(len(req_fields))
        for col, field in zip(cols, req_fields):
            spec = _REQUIREMENT_WIDGETS[field]
            requirements[field] = int(col.number_input(
                spec["label"], spec["min"], spec["max"], spec["default"],
                key=f"edu_r{index}_{field}"
            ))
    if "required_keys" in activity.requirement_fields and settings.get("required_keys"):
        requirements["required_keys"] = settings["required_keys"]
    return settings, requirements


def _render_assignment_builder(auth_user_id: str, teacher_id: str) -> None:
    import edu_activity_registry as registry

    st = _st()
    st.subheader("Create an assignment")
    students = store.teacher_students(auth_user_id)
    active = [s for s in students if s["enrollment_status"] == "active"]
    if not active:
        st.info("Invite a student and wait for them to accept before assigning work.")
        return

    choices = registry.choices()
    labels = [label for _, label in choices]
    step_count = st.number_input("How many steps?", 1, 6, 2, key="edu_step_count")

    # The activity pickers sit OUTSIDE the form, because the fields shown depend on the choice and
    # a form does not re-run until it is submitted.
    chosen: list[Any] = []
    for index in range(int(step_count)):
        default = min(index, len(labels) - 1)
        picked_label = st.selectbox(
            f"Step {index + 1} activity", labels, index=default, key=f"edu_kind{index}"
        )
        activity = registry.get(choices[labels.index(picked_label)][0])
        chosen.append(activity)
        st.caption(_evidence_note(activity))
        if activity.note:
            st.caption(activity.note)

    with st.form("edu_assignment_form"):
        title = st.text_input("Title", placeholder="Blue Bossa — bridge, slow")
        objective = st.text_input("Musical objective", placeholder="Even eighths through the bridge")
        instructions = st.text_area("Instructions for the student")
        picked_students = st.multiselect(
            "Assign to", active, format_func=lambda s: s["display_name"], default=active
        )

        steps: list[dict] = []
        total_minutes = 0
        for index, activity in enumerate(chosen):
            st.markdown(f"**Step {index + 1} — {activity.label}**")
            settings, requirements = _render_step_fields(st, activity, index)
            total_minutes += int(requirements.get("minutes") or 0)
            steps.append({
                "activity_kind": activity.key,
                "settings": settings,
                "requirements": requirements,
            })

        st.markdown("**Counts as complete when**")
        need_review = st.checkbox("My review is required", value=True, key="edu_need_review")
        need_recording = st.checkbox("A recording is required", value=False, key="edu_need_rec")
        need_ai = st.checkbox("An AI coaching report is required", value=False, key="edu_need_ai")
        st.caption(
            "Automatic tracking alone never marks an assignment complete unless you choose that."
        )

        if st.form_submit_button("Create and assign"):
            try:
                store.create_assignment(
                    auth_user_id,
                    title=title or "Untitled assignment",
                    objective=objective,
                    instructions=instructions,
                    total_minutes=total_minutes,
                    completion_rule={
                        "require_recording": bool(need_recording),
                        "require_ai_report": bool(need_ai),
                        "require_teacher_review": bool(need_review),
                        "min_credited_minutes": 0,
                        "min_verification_level": "self_reported",
                    },
                    steps=steps,
                    student_member_ids=[str(s["id"]) for s in picked_students],
                )
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
            else:
                st.success("Assignment created and sent to the student(s).")
                st.rerun()


# ---------------------------------------------------------------------------
# Student Center
# ---------------------------------------------------------------------------

def render_student_center(auth_user_id: str, *, app_base_url: str = "",
                          student_workspace_id: str = "") -> None:
    st = _st()
    st.header("My Assignments")

    student_id = store.member_id_for(auth_user_id, "student")
    if not student_id:
        st.warning("This account is not registered as a student.")
        return

    # Consent gate: until the student grants it, nothing is shared with the teacher.
    members = store.my_members(auth_user_id)
    _render_consent_panel(auth_user_id, members)

    render_verification_key()

    import edu_program_ui

    student_tabs = st.tabs(["Today", "All my assignments", "My teachers"])

    with student_tabs[0]:
        edu_program_ui.render_student_today(
            auth_user_id, app_base_url=app_base_url,
            student_workspace_id=student_workspace_id)

    with student_tabs[1]:
        _render_all_student_assignments(
            auth_user_id, app_base_url=app_base_url,
            student_workspace_id=student_workspace_id)

    with student_tabs[2]:
        render_relationships(auth_user_id, "student")


def _render_all_student_assignments(auth_user_id: str, *, app_base_url: str = "",
                                    student_workspace_id: str = "") -> None:
    st = _st()
    assignments = store.student_assignments(auth_user_id)
    if not assignments:
        st.info("Nothing assigned yet.")
    for assignment in assignments:
        _render_student_assignment(
            auth_user_id, assignment, app_base_url=app_base_url,
            student_workspace_id=student_workspace_id,
        )

    feedback = store.my_feedback(auth_user_id)
    if feedback:
        st.subheader("Teacher feedback")
        for item in feedback:
            with st.container(border=True):
                st.markdown(f"**{item['title']}** — {item['disposition'].replace('_', ' ')}")
                if item["feedback"]:
                    st.write(item["feedback"])


def _render_consent_panel(auth_user_id: str, members: list[dict]) -> None:
    st = _st()
    import edu_store

    with edu_store.as_account(auth_user_id) as cur:
        cur.execute(
            "select e.id, e.status, m.display_name from edu_enrollment e "
            "join edu_member m on m.id = e.teacher_member_id"
        )
        enrollments = [dict(r) for r in cur.fetchall()]

    pending = [e for e in enrollments if e["status"] == "invited"]
    if not pending:
        return
    for enrollment in pending:
        with st.container(border=True):
            st.warning(
                f"**{enrollment['display_name']}** has invited you as their student. "
                "Until you agree, they can see nothing about your practice."
            )
            st.markdown(
                "If you agree, your teacher will be able to see: **the work they assign you**, "
                "how much of it the app recorded, what you report, and anything you submit.\n\n"
                "They will **not** be able to see: your own practice outside their assignments, "
                "your private songs and compositions, your recordings unless you submit them, or "
                "your practice-log reflections."
            )
            if st.button("I agree — accept this teacher", key=f"consent_{enrollment['id']}"):
                # The result is checked, and the call is guarded. Two reasons, both found by
                # verification rather than by reading: the function reports whether an invitation
                # was actually activated, and saying "Accepted." when nothing was is the same
                # defect as the invitation page's. And since migration 018 the database refuses to
                # activate an enrollment for an account flagged as a minor, which arrives here as
                # an exception -- a safeguarding refusal must read as a clear message, not as a
                # stack trace.
                try:
                    accepted = store.record_consent_and_activate(
                        auth_user_id, granted_by="student")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"This teacher could not be accepted: {exc}")
                else:
                    if accepted:
                        st.success("Accepted.")
                        st.rerun()
                    else:
                        st.warning(
                            "There was no pending invitation to accept. It may already have been "
                            "accepted, or your teacher may have withdrawn it."
                        )


def _render_student_assignment(auth_user_id: str, assignment: dict, *, app_base_url: str,
                               student_workspace_id: str) -> None:
    st = _st()
    from edu_launch import build_assignment_launch_url

    assignment_id = str(assignment["id"])
    steps = store.assignment_steps(auth_user_id, assignment_id)
    evidence = store.my_evidence(auth_user_id, assignment_id)
    levels = [e["level"] for e in evidence]
    rule = assignment["completion_rule"] or {}

    step_results: list[tuple[int, bool]] = []
    for s in steps:
        reqs = s["requirements"] or {}
        step_results.append((int(reqs.get("minutes") or 0), False))
    pct = completion_percentage(step_results)

    with st.container(border=True):
        header = f"**{assignment['title']}**"
        if assignment["due_at"]:
            header += f" · due {assignment['due_at'].strftime('%b %d')}"
        st.markdown(header)
        if assignment["objective"]:
            st.caption(assignment["objective"])
        if assignment["instructions"]:
            st.info(assignment["instructions"])

        for s in steps:
            reqs = s["requirements"] or {}
            settings = s["settings"] or {}
            with st.container(border=True):
                bits = [f"**Step {s['order_index'] + 1}** · {s['activity_kind'].replace('_', ' ')}"]
                detail = " · ".join(
                    str(v) for v in (
                        settings.get("song"), settings.get("display_key"),
                        f"{settings['bpm']} bpm" if settings.get("bpm") else None,
                        settings.get("section_focus"),
                    ) if v
                )
                if detail:
                    bits.append(detail)
                if reqs.get("minutes"):
                    bits.append(f"{reqs['minutes']} min")
                st.markdown(" · ".join(bits))

                required_keys = reqs.get("required_keys") or []
                if required_keys:
                    done = {
                        (e["metrics"] or {}).get("key")
                        for e in evidence
                        if str(e.get("source")) == "key_cycle_pass"
                    }
                    marks = " ".join(
                        f"{k} {'✓' if k in done else '·'}" for k in required_keys
                    )
                    st.caption(f"Keys: {marks}")

                # In-app launch. The Center is part of the application now, so an assigned
                # activity opens by navigating this same session into the tool — which is also why
                # it cannot carry an identity or a workspace: there is no URL to put one in.
                from edu_launch import activity_page, is_launchable

                launchable = bool(is_launchable(s["activity_kind"]))
                cols = st.columns([2, 3, 2])
                if launchable:
                    if cols[0].button("▶ Start practising", use_container_width=True,
                                      key=f"edu_launch_{s['id']}"):
                        try:
                            attempt = store.start_or_resume_attempt(
                                auth_user_id, assignment_id, str(s["id"])
                            )
                            from edu_tracking import launch_assignment_step

                            launch_assignment_step(
                                st, st.session_state,
                                assignment_id=assignment_id,
                                step_id=str(s["id"]),
                                activity_kind=str(s["activity_kind"]),
                                settings=settings,
                                student_workspace_id=student_workspace_id,
                                attempt_id=str(attempt.get("id") or ""),
                                title=str(s.get("title") or assignment.get("title") or ""),
                                auth_user_id=auth_user_id,
                            )
                        except Exception as exc:  # noqa: BLE001
                            st.error(f"Could not open that activity: {exc}")
                        else:
                            st.rerun()
                    page = activity_page(s["activity_kind"]) or "the studio"
                    cols[1].caption(
                        f"Opens the {page} page with your teacher's settings applied. "
                        "You can come back here at any time."
                    )
                else:
                    cols[0].button("▶ Start practising", disabled=True, use_container_width=True,
                                   key=f"dis_{s['id']}")
                    cols[1].caption("This activity kind cannot be launched yet.")

                if app_base_url:
                    # An out-of-app link as well, for a teacher to send. Still workspace-free.
                    try:
                        url = build_assignment_launch_url(
                            activity_kind=s["activity_kind"],
                            launch_payload=s["launch_payload"],
                            settings=settings,
                            student_workspace_id=student_workspace_id,
                            assignment_id=assignment_id,
                            step_id=str(s["id"]),
                            base_url=app_base_url,
                        )
                    except Exception:
                        url = ""
                    if url:
                        cols[2].link_button("Open in a new tab", url, use_container_width=True)

                _render_practice_simulator(auth_user_id, assignment_id, s)

        st.caption(f"Progress: {pct}% of the required minutes")
        render_evidence_ladder(levels)

        requires = [
            label for flag, label in (
                ("require_recording", "a recording"),
                ("require_ai_report", "an AI coaching report"),
                ("require_teacher_review", "your teacher's review"),
            ) if rule.get(flag)
        ]
        if requires:
            st.caption("Still needs: " + ", ".join(requires))

        with st.form(f"submit_{assignment_id}"):
            minutes = st.number_input("Minutes you practised", 0, 300, 0,
                                     key=f"min_{assignment_id}")
            note = st.text_input("Anything to tell your teacher", key=f"note_{assignment_id}")
            left, right = st.columns(2)
            if left.form_submit_button("Log my practice"):
                store.record_self_report(
                    auth_user_id, assignment_id=assignment_id, step_id=None,
                    minutes=int(minutes), note=note,
                )
                st.success("Logged. Shown to your teacher as a student report.")
                st.rerun()
            if right.form_submit_button("Submit for review"):
                store.submit_assignment(
                    auth_user_id, assignment_id, {"minutes": int(minutes), "note": note}
                )
                st.success("Submitted.")
                st.rerun()


def _render_practice_simulator(auth_user_id: str, assignment_id: str, step: dict) -> None:
    """Stands in for the application's own event hooks.

    In the real app, Key Cycling already counts completed passes and advances only on a genuine
    `audio_ended` signal (``backing_key_cycle.note_backing_pass_finished``). Wiring that to an
    assignment is Phase 2 work. This panel emits the same facts the hook would emit, so the recording
    and reporting path can be exercised end to end without audio. It is labelled as a stand-in
    because it is one: pressing it is not playing an instrument, and nothing here claims otherwise.
    """
    st = _st()
    reqs = step["requirements"] or {}
    required_keys = reqs.get("required_keys") or []
    if step["activity_kind"] != "key_cycling" or not required_keys:
        return

    with st.expander("Simulate a practice run (stands in for the app's own event hooks)"):
        st.caption(
            "The real app records a completed Key Cycling pass only when audio reaches the end of "
            "the pass. This button emits that same fact so the loop can be tested without audio. "
            "It is not evidence that anyone played."
        )
        attempt = store.start_or_resume_attempt(auth_user_id, assignment_id, str(step["id"]))
        done = {
            (e["metrics"] or {}).get("key")
            for e in store.my_evidence(auth_user_id, assignment_id)
            if e.get("source") == "key_cycle_pass"
        }
        remaining = [k for k in required_keys if k not in done]
        st.caption(f"{len(done)} of {len(required_keys)} passes recorded.")
        if not remaining:
            st.success("All required keys have a completed pass recorded.")
            return
        bpm = int((step["settings"] or {}).get("bpm") or 120)
        if st.button(f"Record a completed pass in {remaining[0]}", key=f"sim_{step['id']}"):
            from edu_verification import CompletedPass

            completed = CompletedPass(bars=32, beats_per_bar=4, bpm=bpm, key=remaining[0],
                                      source="key_cycle_pass",
                                      ref=f"{step['id']}-{remaining[0]}")
            banked = store.record_automatic_evidence(
                auth_user_id,
                assignment_id=assignment_id,
                step_id=str(step["id"]),
                attempt_id=str(attempt["id"]),
                source="key_cycle_pass",
                # The label stays 'key_cycle_pass' because that is what it is; the signal that
                # authorises the measured level is the transport's completed pass.
                signal="audio_pass_finished",
                source_ref=completed.ref,
                metrics={"key": remaining[0], "bpm": bpm, "bars": 32},
                credited_seconds_delta=int(completed.seconds),
            )
            if banked:
                st.success(
                    f"Recorded a completed pass in {remaining[0]} "
                    f"({int(completed.seconds)}s of credited time, computed from the arrangement)."
                )
            else:
                st.info("That pass was already recorded; it is not counted twice.")
            st.rerun()


__all__ = [
    "LEVEL_PRESENTATION",
    "NO_ASSESSMENT",
    "render_evidence_ladder",
    "render_student_center",
    "render_teacher_center",
    "render_verification_key",
]


# ---------------------------------------------------------------------------
# The module shell: what the "Teacher & Student Center" navigation entry opens.
#
# Decisions this implements:
#   D2  the entry is visible to everyone once the feature is on, and a user with no educational
#       role gets an introduction, not an error and not an empty dashboard
#   D3  role-based entry, a switcher for several roles, and discoverability that grants nothing
#   D10 a dedicated module with its OWN internal navigation and a convenient way back to the studio
#   D13 adult teacher self-registration, distinguished from a verified educator
# ---------------------------------------------------------------------------

_ROLE_KEY = "_edu_center_role"

_ROLE_LABELS = {
    "teacher": "Teacher",
    "student": "Student",
    "school_admin": "School administration",
}


# `suite_auth.resolve_auth_external_id` returns this session's temporary VISITOR workspace id when
# sign-in is not enabled. That is right for the Suite's local single-user mode and wrong here: a
# visitor id is anonymous and per-browser, so keying educational records to one would attach a
# student's practice to something nobody owns and nobody can prove. It is refused outright.
_VISITOR_ID = re.compile(r"^visitor_[0-9a-f]{32}$")


def _verified_identity(session_state: Any) -> str:
    """The signed-in account, from the VERIFIED session — never from the page, never a visitor.

    Returns "" when there is no verified account, which the caller must treat as "sign in", not as
    an error. In isolated development with real sign-in off, the fictional-account switcher
    supplies the account instead, and only because ``edu_store.dev_identity_allowed()`` says so —
    that opt-in is refused whenever real sign-in is enabled, so this is not an impersonation route
    on a deployment.
    """
    try:
        from suite_auth import is_auth_enabled, is_authenticated, resolve_auth_external_id

        if is_auth_enabled():
            if not is_authenticated(session_state):
                return ""
            verified = str(resolve_auth_external_id(session_state) or "").strip()
            if verified and not _VISITOR_ID.match(verified):
                return verified
            return ""
    except Exception:
        # Auth unavailable is not a licence to invent an identity.
        return ""

    # Sign-in is not enabled: there is no verified account to be had.
    try:
        from edu_store import dev_identity_allowed

        if not dev_identity_allowed():
            return ""
    except Exception:
        return ""
    candidate = str(session_state.get("_edu_dev_account") or "").strip()
    return "" if _VISITOR_ID.match(candidate) else candidate


def _return_to_studio(st: Any, session_state: Any) -> None:
    """The way back. D10 asks for it to be convenient, so it sits at the top of every area."""
    if st.button("← Back to my music studio", key="edu_back_to_studio"):
        session_state["studio_page"] = "practice"
        st.rerun()


def render_education_center(st_module: Any = None, session_state: Any = None) -> None:
    """Entry point for the Teacher & Student Center page."""
    st = st_module if st_module is not None else _st()
    session_state = session_state if session_state is not None else st.session_state

    import edu_store as store

    if not store.feature_enabled():
        st.info("The Teacher & Student Center is not enabled on this deployment.")
        return

    auth_user_id = _verified_identity(session_state)
    if not auth_user_id:
        st.info(
            "Sign in to use the Teacher & Student Center. Educational records belong to a verified "
            "account, so they are never attached to an anonymous session."
        )
        return

    try:
        members = [m for m in store.my_members(auth_user_id) if m.get("status") == "active"]
    except Exception as exc:  # noqa: BLE001
        st.error("The Teacher & Student Center could not reach its database.")
        st.caption(f"{type(exc).__name__}: {exc}")
        return

    if not members:
        _render_introduction(st, session_state, auth_user_id)
        return

    roles = [str(m["role"]) for m in members]
    current = str(session_state.get(_ROLE_KEY) or "")
    if current not in roles:
        current = roles[0]
        session_state[_ROLE_KEY] = current

    _return_to_studio(st, session_state)

    if len(roles) > 1:
        # D3: several authorized roles, switchable. The list comes from the database, never a page
        # parameter, so switching cannot grant anything.
        labels = [_ROLE_LABELS.get(r, r.title()) for r in roles]
        picked = st.radio("I am here as", labels, index=roles.index(current),
                          horizontal=True, key="edu_role_switcher")
        chosen = roles[labels.index(picked)]
        if chosen != current:
            session_state[_ROLE_KEY] = chosen
            st.rerun()
        current = chosen

    member = next(m for m in members if str(m["role"]) == current)
    if current == "teacher":
        status = str(member.get("verification_status") or "self_registered")
        st.caption(f"{store.verification_label(status)} · {member.get('display_name') or ''}")
        if status == "self_registered":
            st.caption(
                "Self-registered means this account has not been checked against any teaching "
                "credential. Students see that too."
            )

    st.divider()

    # D10 asks for the module's own internal navigation. Each role renderer provides exactly one —
    # the teacher and student centers already carry their own tabs, so the shell deliberately adds
    # no second layer on top of them. Two rows of navigation for the same content is worse than one.
    if current == "teacher":
        render_teacher_center(auth_user_id)
    elif current == "student":
        render_student_center(auth_user_id,
                              student_workspace_id=_student_workspace_id())
    else:
        _render_school_admin(st, auth_user_id, member)


def _render_introduction(st: Any, session_state: Any, auth_user_id: str) -> None:
    """What someone with no educational role sees. Read-only until they choose to act.

    Opening this page writes nothing — no member row, no organization, no enrollment. Arriving is
    not joining, and `edu/tests/run_read_only_entry.py` asserts it.
    """
    import edu_store as store

    _return_to_studio(st, session_state)
    st.subheader("Practice with a teacher — or teach")
    st.write(
        "The Teacher & Student Center connects practice in this app to real teaching. A teacher "
        "can set assignments that open your actual practice tools with the settings they chose, "
        "and see what the app genuinely measured."
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**If you have a teacher**")
        st.write(
            "Your teacher sends you an invitation. Accepting it is a separate, explicit step, and "
            "nothing is shared until you agree to it."
        )
        st.caption(
            "A teacher sees the practice attached to the work they assigned. They do not see your "
            "private songs, your compositions, your recordings or your other practice."
        )
    with right:
        st.markdown("**If you teach**")
        st.write(
            "Register as a teacher and invite your students. Registering grants nothing on its "
            "own: you see a student's practice only after that student accepts and consents."
        )
        st.caption(
            "Self-registration does not make any professional claim about you, and school "
            "administration requires separately authorized membership of an organization."
        )

    st.divider()
    choice = st.radio(
        "What would you like to do?",
        ("Nothing yet — just looking", "Accept a teacher's invitation", "Register as a teacher"),
        key="edu_intro_choice",
    )

    if choice == "Accept a teacher's invitation":
        st.text_input("Invitation link or code", key="edu_intro_token")
        display = st.text_input("The name your teacher will see", key="edu_intro_student_name")
        if st.button("Accept invitation", key="edu_intro_accept"):
            token = str(session_state.get("edu_intro_token") or "").strip()
            if not token or not str(display or "").strip():
                st.warning("Both the invitation code and a name are needed.")
            else:
                try:
                    # Deliberately NOT creating the member row first.
                    # consume_invitation_SERVICE_PATH creates it itself, with
                    # `on conflict (auth_user_id, role) do update`, so registering beforehand was
                    # redundant -- and worse than redundant: it ran BEFORE the token was validated,
                    # so a wrong or expired code left an educational member row behind on an
                    # account that had joined nothing. Arriving is not joining, and neither is
                    # mistyping a code.
                    # consume_invitation_SERVICE_PATH REPORTS refusals, it does not raise them:
                    # an expired, cancelled, already-used or simply wrong token comes back as
                    # {"ok": False, "reason": ...}. Discarding that -- which this did -- told the
                    # student "Invitation accepted" and then showed them a dashboard with no
                    # teacher in it, which is the worst of both: a claim the database never made,
                    # and no way to find out what went wrong.
                    outcome = store.consume_invitation_SERVICE_PATH(
                        token, accepting_auth_user_id=auth_user_id,
                        display_name=str(display).strip(),
                    )
                    if not outcome.get("ok"):
                        st.error(outcome.get("reason")
                                 or "That invitation could not be accepted.")
                    else:
                        st.success(
                            "Invitation accepted. Consent is the next step, in your dashboard.")
                        st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"That invitation could not be accepted: {exc}")

    elif choice == "Register as a teacher":
        display = st.text_input("The name your students will see", key="edu_intro_teacher_name")
        st.caption(
            "By registering you confirm you are an adult. Enrolling anyone under 18 is not "
            "available yet — the safeguarding and parental-consent requirements are not built."
        )
        confirmed = st.checkbox("I am an adult", key="edu_intro_adult")
        if st.button("Register as a teacher", key="edu_intro_register",
                     disabled=not confirmed):
            try:
                store.register_self(auth_user_id, role="teacher",
                                    display_name=str(display or "").strip())
                st.success("You are registered as a self-registered teacher.")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Registration failed: {exc}")


def _render_school_admin(st: Any, auth_user_id: str, member: dict) -> None:
    """School administration. Participation, never practice detail (decision D4/D11)."""
    import edu_store as store

    if not member.get("org_id"):
        st.info(
            "This administrator account is not attached to an organization yet. Administrator "
            "privileges require separately authorized organizational membership, which is not "
            "self-service."
        )
        return
    st.caption(
        "Administrators see participation — who is enrolled, how many assignments are running. "
        "They do not see a teacher's or a student's personal practice, recordings or compositions."
    )
    try:
        with store.as_account(auth_user_id) as cur:
            cur.execute("select count(*) as n from edu_member where org_id = %s",
                        (member["org_id"],))
            people = cur.fetchone()["n"]
            cur.execute("select count(*) as n from edu_evidence")
            evidence = cur.fetchone()["n"]
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not load the organization: {exc}")
        return
    tabs = st.tabs(["Organization overview", "Teachers", "Classes"])
    with tabs[0]:
        col1, col2 = st.columns(2)
        col1.metric("People in this organization", people)
        col2.metric("Practice records visible to you", evidence)
        if evidence == 0:
            st.caption(
                "Zero is correct, and is the privacy rule working: practice detail belongs to the "
                "student and their teacher."
            )
    with tabs[1]:
        st.caption("Teacher membership management arrives with institutional administration.")
    with tabs[2]:
        st.caption("Classes and student groups arrive with institutional administration.")


def render_assignment_banner(st_module: Any = None, session_state: Any = None) -> bool:
    """"Return to Assignment" — shown on any studio page while assignment practice is active.

    Returns True when it drew something. Draws nothing at all when no assignment context is open,
    which is the normal state: a student practising for themselves should see no trace of this.
    """
    st = st_module if st_module is not None else _st()
    session_state = session_state if session_state is not None else st.session_state

    try:
        from edu_tracking import active_assignment, end_assignment_practice
    except Exception:
        return False

    context = active_assignment(session_state)
    if context is None:
        return False

    label = str(context.get("title") or "your assignment")
    left, middle, right = st.columns([5, 2, 2])
    with left:
        st.caption(f"🎓 Practising for an assignment — **{label}**")
    with middle:
        if st.button("Return to Assignment", key="edu_return_to_assignment"):
            session_state["studio_page"] = "education"
            session_state[_ROLE_KEY] = "student"
            st.rerun()
    with right:
        if st.button("Practise on my own", key="edu_end_assignment_practice",
                     help="Stops attributing this practice to the assignment. Your assignment "
                          "progress is kept."):
            end_assignment_practice(session_state)
            st.rerun()
    return True


def render_settings_activity(comparison: dict, *, st_module: Any = None) -> None:
    """Assignment Settings & Activity: assigned beside actually used.

    Informational. No red, no cross, no failure — a student may have a good reason to slow a
    passage down, and this panel exists so a teacher can ask, not so the app can judge.
    """
    st = st_module if st_module is not None else _st()
    if not comparison:
        return
    st.caption("**Assignment Settings & Activity** — what was assigned, and what was used.")
    for field, row in comparison.items():
        assigned = row.get("assigned")
        used = row.get("used")
        pretty = field.replace("_", " ")
        if row.get("same"):
            st.caption(f"· {pretty}: {assigned if assigned is not None else used}")
        else:
            st.caption(f"· {pretty}: assigned **{assigned}**, used **{used}**")
    if any(not row.get("same") for row in comparison.values()):
        st.caption(
            "A difference is not a failure. If it matters, ask the student about it — and they can "
            "explain it themselves."
        )


# --- relationship management (outstanding product requirement 7) ---------------------------

#: What each scope flag actually means to the person reading it. Written as what the other party
#: CAN see, because "assignments_only: true" tells a student nothing.
_SCOPE_PLAIN = {
    "assignments_only": "the work they assign you, and what the app recorded against it",
    "full_practice_history": "your whole practice history, including practice they did not assign",
    "recordings": "recordings, but only ones you choose to submit",
}


def _counterparty_label(row: dict) -> str:
    """Who the relationship is with, or an honest statement that we may no longer say.

    Once a student withdraws consent the teacher's member row stops being readable, so
    the name is absent by design. Saying "Unnamed" would suggest a missing record; the
    record is intact and the details are simply no longer shared.
    """
    name = str(row.get("counterparty") or "").strip()
    if name:
        return name
    if row.get("counterparty_known") is False:
        return "Details no longer shared"
    return "Unnamed"


def _relationship_state(row: dict) -> tuple[str, str]:
    """A label and a plain sentence for one relationship, from the reader's side."""
    status = str(row.get("status") or "")
    if status == "invited":
        return "Invitation pending", "Nothing is shared yet."
    if status == "active" and row.get("consent_live"):
        return "Active", "They can see the work they assign you, and nothing else."
    if status == "active":
        return "Consent withdrawn", "The relationship row is still open but grants nothing."
    ended_by = str(row.get("ended_by") or "")
    who = {"student": "the student", "teacher": "the teacher",
           "school_admin": "a school administrator", "service": "the system"}.get(ended_by, "")
    return "Ended", f"Ended by {who}." if who else "Ended."


def render_relationships(auth_user_id: str, role: str) -> None:
    """Who someone's teachers or students are, what each can see, and how to end it.

    Before this existed a relationship was legible only by reading the database, and a student who
    had granted consent had no way to withdraw it. Both halves of that are the point of this panel:
    it states the access in plain words rather than repeating the scope flags, and every action it
    offers is one the policies independently permit -- the interface is not the control.
    """
    st = _st()
    try:
        rows = store.my_relationships(auth_user_id)
    except Exception as exc:  # noqa: BLE001
        st.error("Your relationships could not be read.")
        st.caption(f"{type(exc).__name__}: {exc}")
        return

    mine = [r for r in rows if r.get("i_am") == role]
    if not mine:
        st.caption("No teachers yet." if role == "student" else "No students yet.")
        return

    st.subheader("My teachers" if role == "student" else "My students")
    live = [r for r in mine if r.get("status") != "revoked"]
    ended = [r for r in mine if r.get("status") == "revoked"]

    for row in live:
        label, sentence = _relationship_state(row)
        with st.container(border=True):
            head = st.columns([3, 1])
            head[0].markdown(f"**{_counterparty_label(row)}** · {label}")
            if role == "student":
                head[1].caption(store.verification_label(
                    str(row.get("teacher_verification") or "self_registered")))
            st.caption(sentence)

            scope = row.get("scope") or {}
            if row.get("status") == "active":
                can_see = [_SCOPE_PLAIN["assignments_only"]]
                if scope.get("full_practice_history"):
                    can_see.append(_SCOPE_PLAIN["full_practice_history"])
                if str(scope.get("recordings")) == "on_submission":
                    can_see.append(_SCOPE_PLAIN["recordings"])
                st.caption("They can see: " + "; ".join(can_see) + ".")
                st.caption(
                    "They cannot see: your own practice outside their assignments, your private "
                    "songs and compositions, or any recording you have not submitted."
                )

            actions = st.columns(3)
            if role == "student":
                if row.get("status") == "invited":
                    if actions[0].button("Decline", key=f"edu_reject_{row['id']}"):
                        if store.reject_invitation(auth_user_id, str(row["id"])):
                            st.success("Declined. They were never given access.")
                            st.rerun()
                        else:
                            st.warning("That invitation is no longer pending.")
                else:
                    if actions[0].button("Leave this teacher", key=f"edu_leave_{row['id']}"):
                        if store.leave_teacher(auth_user_id, str(row["id"])):
                            st.success(
                                "Ended. They can no longer see your practice. Your own records "
                                "are unchanged and stay with you."
                            )
                            st.rerun()
                        else:
                            st.warning("That relationship has already ended.")
            else:
                if actions[0].button("End this relationship", key=f"edu_end_{row['id']}"):
                    if store.end_enrollment(auth_user_id, str(row["id"])):
                        st.success("Ended. You can no longer see this student's practice.")
                        st.rerun()
                    else:
                        st.warning("That relationship has already ended.")

    if role == "student" and any(r.get("consent_live") for r in live):
        st.divider()
        with st.expander("Withdraw my consent"):
            st.warning(
                "Withdrawing consent ends **every** teaching relationship on this account at once, "
                "not one of them. It cannot be undone -- agreeing again later records a new "
                "consent rather than reinstating this one."
            )
            st.caption(
                "Your own practice records, songs, compositions and recordings are not deleted and "
                "do not leave your account. What ends is your teachers' access to them."
            )
            if st.button("Withdraw consent from all my teachers", key="edu_revoke_consent"):
                outcome = store.revoke_consent(auth_user_id)
                if outcome.get("consents"):
                    st.success(
                        f"Consent withdrawn. {outcome.get('enrollments', 0)} relationship(s) ended."
                    )
                    st.rerun()
                else:
                    st.warning("There was no live consent to withdraw.")

    if ended:
        with st.expander(f"Ended relationships ({len(ended)})"):
            for row in ended:
                _, sentence = _relationship_state(row)
                when = row.get("revoked_at")
                st.caption(
                    f"{_counterparty_label(row)} — {sentence}"
                    + (f" {when.strftime('%Y-%m-%d')}" if when else "")
                    + (f" Reason: {row['end_reason']}" if row.get("end_reason") else "")
                )
