"""The teacher-facing practice program builder, the schedule panel and the dashboards.

Thin on purpose. Every decision this interface makes lives in a tested module -- the draft's
operations in ``edu_builder_state``, allocation in ``edu_routine_generator``, prescribed settings in
``edu_selection``, totals in ``edu_minutes`` -- so what is here is widgets and wording. That split is
deliberate: the interface is the one part no automated test has exercised in a browser yet, so as
little judgment as possible is allowed to live in it.

The target the owner set: a complete customised 90-minute routine in about a minute. Three doors to
the same editor make that possible -- pick a template, generate one, or build it by hand -- and all
three produce the same editable draft, so nothing is a dead end.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import edu_activity_registry as registry
import edu_builder_state as builder
import edu_minutes as minutes_mod
import edu_routine_generator as gen
import edu_selection as sel
import edu_store as store
import edu_templates as templates

DRAFT_KEY = "_edu_routine_draft"
PLAN_KEY = "_edu_weekly_plan"


def _st() -> Any:
    import streamlit as st
    return st


# --- settings: one control per prescribed field, at the width the teacher wants ----------------

#: Which selection modes each field can honestly offer. A tempo has no genre; a song has no range.
_FIELD_MODES: dict[str, tuple[str, ...]] = {
    "song": ("exact", "all_of", "any_of", "filter", "any"),
    "key": ("exact", "any_of", "any"),
    "required_keys": ("all_of", "any_of", "all_twelve"),
    "tempo_bpm": ("exact", "range", "any"),
    "section": ("exact", "any_of", "any"),
    "feel": ("exact", "any_of", "any"),
    "instrument": ("exact",),
    "mission": ("exact", "any_of", "any"),
    "exercise": ("exact", "any"),
    "scale_type": ("exact", "any"),
    "melody_mode": ("exact", "any"),
    "bars": ("exact",),
    "beats_per_bar": ("exact",),
    "take_count": ("exact",),
}

_MODE_LABELS: dict[str, str] = {
    "exact": "Exactly this",
    "all_of": "All of these (required)",
    "any_of": "Student chooses from a list",
    "filter": "Student chooses by genre / chart level",
    "range": "Within a range",
    "any": "Student's choice",
    "all_twelve": "All 12 keys",
}

_STRENGTH_LABELS: dict[str, str] = {
    sel.REQUIRED: "Required",
    sel.RECOMMENDED: "Recommended",
    sel.STUDENT_CHOICE: "Student's choice",
}

_SPEC_MODE_TO_UI: dict[str, str] = {
    sel.EXACT: "exact", sel.ALL_OF: "all_of", sel.ANY_OF: "any_of",
    sel.FILTER: "filter", sel.RANGE: "range", sel.ANY: "any",
}


def _field_label(field_name: str) -> str:
    return field_name.replace("_", " ").capitalize()


def _current_ui_mode(spec: sel.SelectionSpec | None, field_name: str,
                     modes: tuple[str, ...]) -> str:
    if spec is None:
        return modes[0]
    if (spec.mode == sel.ALL_OF and field_name == "required_keys"
            and set(spec.values) == set(sel.ALL_KEYS)):
        mode = "all_twelve"
    else:
        mode = _SPEC_MODE_TO_UI.get(spec.mode, "exact")
    return mode if mode in modes else modes[0]


def _with_strength(spec: sel.SelectionSpec, strength: str) -> sel.SelectionSpec:
    return sel.SelectionSpec(
        field_name=spec.field_name, mode=spec.mode, values=spec.values, filters=spec.filters,
        low=spec.low, high=spec.high, choose_count=spec.choose_count, strength=strength,
        note=spec.note)


def _render_setting_control(st: Any, draft: builder.RoutineDraft, index: int,
                            field_name: str, key_prefix: str) -> None:
    """One prescribed setting, with the teacher choosing how much latitude it carries."""
    step = draft.steps[index]
    current = step.settings.get(field_name)
    try:
        spec = sel.from_json(field_name, current) if current is not None else None
    except sel.SpecError:
        spec = None

    modes = _FIELD_MODES.get(field_name, ("exact",))
    current_mode = _current_ui_mode(spec, field_name, modes)

    cols = st.columns([2, 3])
    mode = cols[0].selectbox(
        _field_label(field_name),
        list(modes),
        index=list(modes).index(current_mode),
        format_func=lambda m: _MODE_LABELS.get(m, m),
        key=f"{key_prefix}_{field_name}_mode",
    )

    with cols[1]:
        new_spec = _render_mode_body(st, spec, field_name, mode, key_prefix)
        if new_spec is None:
            draft.clear_setting(index, field_name)
            return

    # Strength: what a difference would mean. Not offered where the mode already decides it.
    if mode not in ("any", "filter", "any_of"):
        strengths = [sel.REQUIRED, sel.RECOMMENDED]
        strength = st.radio(
            "If the student does something else", strengths, horizontal=True,
            index=strengths.index(new_spec.strength) if new_spec.strength in strengths else 0,
            format_func=lambda s: _STRENGTH_LABELS[s],
            key=f"{key_prefix}_{field_name}_strength",
            label_visibility="collapsed")
        new_spec = _with_strength(new_spec, strength)

    st.caption(f"{sel.describe(new_spec)} - {sel.strength_note(new_spec)}")
    draft.set_setting(index, field_name, new_spec)


def _render_mode_body(st: Any, spec: sel.SelectionSpec | None, field_name: str, mode: str,
                      key_prefix: str) -> sel.SelectionSpec | None:
    """The control for one mode. None means 'leave this setting unset'."""
    if mode == "exact":
        if field_name in ("tempo_bpm", "bars", "beats_per_bar", "take_count"):
            start = 120
            if spec is not None and spec.values and str(spec.values[0]).isdigit():
                start = int(spec.values[0])
            value = st.number_input("Value", 1, 400, start, key=f"{key_prefix}_{field_name}_num")
            return sel.exact(field_name, int(value))
        if field_name == "song":
            options = list(sel.catalog_songs())
            if not options:
                st.caption("No catalog available.")
                return None
            index = (options.index(spec.values[0])
                     if spec is not None and spec.values and spec.values[0] in options else 0)
            chosen = st.selectbox("Song", options, index=index,
                                  key=f"{key_prefix}_{field_name}_song")
            return sel.exact(field_name, chosen)
        if field_name == "key":
            options = list(sel.ALL_KEYS)
            index = (options.index(spec.values[0])
                     if spec is not None and spec.values and spec.values[0] in options else 0)
            chosen = st.selectbox("Key", options, index=index,
                                  key=f"{key_prefix}_{field_name}_key")
            return sel.exact(field_name, chosen)
        text = st.text_input(
            "Value", value=(spec.values[0] if spec is not None and spec.values else ""),
            key=f"{key_prefix}_{field_name}_text")
        if not str(text).strip():
            return None
        return sel.exact(field_name, str(text).strip())

    if mode in ("all_of", "any_of"):
        if field_name == "song":
            options = list(sel.catalog_songs())
        elif field_name in ("key", "required_keys"):
            options = list(sel.ALL_KEYS)
        else:
            options = list(spec.values) if spec is not None else []
        default = [v for v in (spec.values if spec is not None else ()) if v in options]
        picked = st.multiselect("Choices", options, default=default,
                                key=f"{key_prefix}_{field_name}_multi")
        if not picked:
            st.caption("Pick at least one, or the setting is left to the student.")
            return None
        if mode == "all_of":
            return sel.all_of(field_name, picked)
        default_count = min(int(spec.choose_count) if spec is not None else 1, len(picked))
        how_many = st.number_input(
            "How many must they choose?", 1, max(1, len(picked)), max(1, default_count),
            key=f"{key_prefix}_{field_name}_count")
        return sel.any_of(field_name, picked, choose=int(how_many))

    if mode == "filter":
        genres = ["(any genre)"] + list(sel.catalog_genres())
        genre = st.selectbox("Genre", genres, key=f"{key_prefix}_{field_name}_genre")
        levels = ["(any chart)"] + list(sel.CHART_LEVELS)
        level = st.selectbox(
            "Chart level", levels, key=f"{key_prefix}_{field_name}_chart",
            help="The catalog carries chart arrangements at these three complexities. It has no "
                 "song difficulty rating, so this means 'has a chart at that level', not 'is a "
                 "song of that level'.")
        built = sel.by_filter(
            field_name,
            genre="" if genre.startswith("(") else genre,
            chart_level="" if level.startswith("(") else level)
        matches = sel.resolve_options(built)
        if matches:
            st.caption(f"{len(matches)} songs match.")
        else:
            st.warning("No catalog song matches that combination, so the student would have "
                       "nothing to choose from.")
        return built

    if mode == "range":
        low_default = int(spec.low) if spec is not None and spec.low is not None else 100
        high_default = int(spec.high) if spec is not None and spec.high is not None else 120
        low, high = st.slider("Range", 30, 320, (low_default, high_default),
                              key=f"{key_prefix}_{field_name}_range")
        return sel.in_range(field_name, int(low), int(high))

    if mode == "all_twelve":
        st.caption("Every key, in the cycle.")
        return sel.all_twelve_keys()

    note = st.text_input(
        "Note for the student (optional)", value=(spec.note if spec is not None else ""),
        key=f"{key_prefix}_{field_name}_note")
    return sel.student_choice(field_name, note=str(note or ""))


# --- the draft editor ---------------------------------------------------------------------

def evidence_caption(activity: Any) -> str:
    """What this activity's evidence will actually be. Said before the teacher assigns it.

    Three genuinely different cases, and collapsing any two would overstate one of them.
    """
    if not activity.all_signals:
        return ("Student-reported. This tool emits no signal at all, so what you see is what the "
                "student says they did.")
    if not activity.measures_duration:
        # It can confirm the tool was used; it cannot say for how long.
        return f"Confirmed, but not timed: {activity.signal_scope}"
    if activity.signal_guard:
        return f"Automatically measured, with a limit: {activity.signal_scope}"
    return ("Automatically measured: the application records a pass when the accompaniment audio "
            "reaches the end of one. That is evidence the exercise ran through - not evidence the "
            "student played their instrument, and nothing about how it sounded.")


def render_draft_editor(draft: builder.RoutineDraft, *, key_prefix: str = "edu_draft") -> None:
    """The routine, editable. Total duration updates as the teacher changes anything."""
    st = _st()

    head = st.columns([3, 1, 1])
    draft.routine.title = head[0].text_input(
        "Routine name", value=draft.routine.title, key=f"{key_prefix}_title")
    new_total = head[1].number_input(
        "Session length (minutes)", 5, 600, draft.total_minutes, step=5,
        key=f"{key_prefix}_total")
    if int(new_total) != draft.total_minutes:
        draft.set_total_minutes(int(new_total))
    level = head[2].selectbox(
        "Level", list(gen.LEVELS), index=list(gen.LEVELS).index(draft.routine.level),
        format_func=str.capitalize, key=f"{key_prefix}_level")
    if level != draft.routine.level:
        draft.set_level(level)

    # The running total, always derived from the steps rather than tracked separately.
    status = st.columns([3, 1])
    if draft.balanced:
        status[0].success(draft.balance_note())
    else:
        status[0].warning(draft.balance_note())
    if status[1].button("Rebalance", key=f"{key_prefix}_rebalance",
                        help="Adjust the unpinned activities back to the session length.",
                        disabled=not draft.steps):
        try:
            draft.rebalance()
            st.rerun()
        except builder.BuilderError as exc:
            st.error(str(exc))

    st.caption(draft.evidence_note())

    for index, step in enumerate(list(draft.steps)):
        activity = registry.get(step.activity_kind)
        with st.expander(f"{index + 1}. {activity.label} - {step.minutes} min", expanded=False):
            row = st.columns([3, 2, 1, 1, 1])

            keys = [k for k, _ in registry.choices()]
            replacement = row[0].selectbox(
                "Activity", keys, index=keys.index(step.activity_kind),
                format_func=lambda k: registry.get(k).label,
                key=f"{key_prefix}_{index}_kind")
            if replacement != step.activity_kind:
                draft.replace_activity(index, replacement)
                st.rerun()

            new_minutes = row[1].number_input(
                "Minutes", 1, 600, int(step.minutes), step=5,
                key=f"{key_prefix}_{index}_minutes")
            if int(new_minutes) != int(step.minutes):
                draft.set_minutes(index, int(new_minutes))
                st.rerun()

            pinned = row[2].checkbox(
                "Pin", value=step.activity_kind in draft.pinned,
                key=f"{key_prefix}_{index}_pin",
                help="Keep these minutes when rebalancing.")
            draft.pin(step.activity_kind, pinned)

            if row[3].button("Up", key=f"{key_prefix}_{index}_up", disabled=index == 0):
                draft.move_activity(index, -1)
                st.rerun()
            if row[4].button("Down", key=f"{key_prefix}_{index}_down",
                             disabled=index == len(draft.steps) - 1):
                draft.move_activity(index, 1)
                st.rerun()

            st.caption(evidence_caption(activity))

            for field_name in activity.setting_fields:
                _render_setting_control(st, draft, index, field_name, f"{key_prefix}_{index}")

            req_fields = [f for f in activity.requirement_fields
                          if f not in ("minutes", "required_keys")]
            if req_fields:
                req_cols = st.columns(len(req_fields))
                for col, field_name in zip(req_cols, req_fields):
                    value = col.number_input(
                        f"{_field_label(field_name)} required", 0, 500,
                        int(step.requirements.get(field_name) or 0),
                        key=f"{key_prefix}_{index}_req_{field_name}")
                    draft.set_requirement(index, field_name, int(value) or None)

            draft.set_objective(index, st.text_input(
                "Learning objective", value=step.objective,
                key=f"{key_prefix}_{index}_objective"))
            draft.set_instructions(index, st.text_area(
                "Instructions for the student", value=step.instructions, height=70,
                key=f"{key_prefix}_{index}_instructions"))

            if st.button("Remove this activity", key=f"{key_prefix}_{index}_remove"):
                draft.remove_activity(index)
                st.rerun()

    add = st.columns([3, 1, 1])
    keys = [k for k, _ in registry.choices()]
    to_add = add[0].selectbox(
        "Add an activity", keys, format_func=lambda k: registry.get(k).label,
        key=f"{key_prefix}_add_kind")
    add_minutes = add[1].number_input(
        "Minutes", 1, 600, 10, step=5, key=f"{key_prefix}_add_minutes")
    if add[2].button("Add", key=f"{key_prefix}_add"):
        draft.add_activity(to_add, minutes=int(add_minutes))
        st.rerun()

    if st.button("Sort into musical order", key=f"{key_prefix}_sort", disabled=not draft.steps):
        draft.sort_musically()
        st.rerun()

    problems = draft.problems()
    if problems:
        st.warning("Before assigning:\n\n" + "\n".join(f"- {p}" for p in problems))


# --- the three doors into the editor ------------------------------------------------------

def render_program_builder(auth_user_id: str, teacher_id: str) -> None:
    st = _st()
    st.subheader("Practice program builder")
    st.caption("Pick a template, generate a routine, or build one by hand. All three give you the "
               "same editable draft - nothing is assigned until you say so.")

    session = st.session_state
    source = st.radio("Start from", ["A template", "Generate one", "Build by hand"],
                      horizontal=True, key="edu_builder_source")

    if source == "A template":
        cols = st.columns([3, 1, 1, 1])
        keys = list(templates.keys())
        chosen = cols[0].selectbox(
            "Template", keys, format_func=lambda k: templates.get(k).name,
            key="edu_template_key")
        length = cols[1].number_input(
            "Minutes", 10, 600, templates.get(chosen).suggested_minutes, step=5,
            key="edu_template_minutes")
        level = cols[2].selectbox(
            "Level", list(gen.LEVELS), index=list(gen.LEVELS).index(templates.get(chosen).level),
            format_func=str.capitalize, key="edu_template_level")
        instrument = cols[3].text_input("Instrument", key="edu_template_instrument")
        st.caption(templates.describe(chosen))
        if st.button("Open this template", key="edu_template_open"):
            try:
                session[DRAFT_KEY] = builder.RoutineDraft.from_template(
                    chosen, total_minutes=int(length), level=level, instrument=instrument)
                st.rerun()
            except gen.GenerationError as exc:
                st.error(str(exc))

    elif source == "Generate one":
        cols = st.columns(4)
        length = cols[0].number_input("Session minutes", 10, 600, 90, step=5,
                                      key="edu_gen_minutes")
        level = cols[1].selectbox("Level", list(gen.LEVELS), index=1,
                                  format_func=str.capitalize, key="edu_gen_level")
        instrument = cols[2].text_input("Instrument", key="edu_gen_instrument")
        genres = ["(any)"] + list(sel.catalog_genres())
        genre = cols[3].selectbox("Genre", genres, key="edu_gen_genre")
        focuses = st.multiselect(
            "Focus", list(gen.FOCUSES), default=["balanced"],
            format_func=lambda f: gen.FOCUS_LABELS.get(f, f), key="edu_gen_focus")
        exclude = st.multiselect(
            "Leave out", [k for k, _ in registry.choices()],
            format_func=lambda k: registry.get(k).label, key="edu_gen_exclude")
        if st.button("Generate a draft", key="edu_gen_go"):
            try:
                session[DRAFT_KEY] = builder.RoutineDraft.generated(
                    total_minutes=int(length), level=level, instrument=instrument,
                    genre="" if genre.startswith("(") else genre,
                    focuses=tuple(focuses or ("balanced",)), exclude=tuple(exclude))
                st.rerun()
            except gen.GenerationError as exc:
                st.error(str(exc))
        st.caption("Generated routines are rule-based drafts for you to approve and change. They "
                   "cost nothing to produce and never assign themselves.")

    else:
        cols = st.columns([3, 1])
        name = cols[0].text_input("Routine name", value="New practice routine",
                                  key="edu_manual_name")
        length = cols[1].number_input("Minutes", 10, 600, 60, step=5, key="edu_manual_minutes")
        if st.button("Start an empty routine", key="edu_manual_go"):
            session[DRAFT_KEY] = builder.RoutineDraft.empty(title=name, total_minutes=int(length))
            st.rerun()

    draft = session.get(DRAFT_KEY)
    if draft is None:
        return

    st.divider()
    render_draft_editor(draft)
    st.divider()
    _render_save_and_schedule(auth_user_id, draft)


def _render_save_and_schedule(auth_user_id: str, draft: builder.RoutineDraft) -> None:
    st = _st()
    st.subheader("Save or assign")

    save_cols = st.columns(2)
    if save_cols[0].button("Save as a reusable template", key="edu_save_template",
                           disabled=not draft.ready):
        try:
            program_id = store.save_routine(
                auth_user_id, draft.to_payload(is_template=True), is_template=True)
            st.success(f"Saved as a template you can reuse for any student. ({program_id[:8]})")
        except Exception as exc:                        # noqa: BLE001
            st.error(str(exc))

    students = [s for s in store.teacher_students(auth_user_id)
                if s.get("enrollment_status") == "active"]
    if not students:
        st.info("Invite a student and wait for them to accept before assigning work.")
        return

    names = _student_name_map(st, students)

    with st.form("edu_schedule_form"):
        st.markdown("**Assign this routine**")
        picked = st.multiselect("Students", list(names), format_func=lambda sid: names[sid],
                                key="edu_schedule_students")
        cols = st.columns(3)
        days = cols[0].multiselect(
            "Practice days", list(range(7)), default=[0, 2, 4],
            format_func=lambda d: builder.WEEKDAY_NAMES[d], key="edu_schedule_days")
        start = cols[1].date_input(
            "Starting",
            value=date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7),
            key="edu_schedule_start")
        weeks = cols[2].number_input("For how many weeks?", 1, 52, 4, key="edu_schedule_weeks")

        rule_cols = st.columns(3)
        require_recording = rule_cols[0].checkbox("Require a recording",
                                                  key="edu_schedule_recording")
        require_review = rule_cols[1].checkbox("Require my review", value=True,
                                               key="edu_schedule_review")
        lesson = rule_cols[2].checkbox(
            "This is lesson work, not homework", key="edu_schedule_lesson",
            help="Recorded, and kept out of the homework totals, so a lesson is not counted twice.")

        if days and picked:
            per_week = len(days) * draft.allocated_minutes
            st.caption(
                f"{len(picked)} student(s) - {len(days)} day(s) a week - "
                f"{draft.allocated_minutes} minutes each - {per_week} minutes a week - "
                f"{int(weeks)} weeks")

        submitted = st.form_submit_button("Assign", disabled=not draft.ready)

    if not submitted:
        return
    if not picked:
        st.error("Choose at least one student.")
        return
    if not days:
        st.error("Choose at least one practice day.")
        return
    try:
        payload = draft.to_payload(is_template=False)
        payload["session"]["completion_rule"] = draft.completion_rule(
            require_recording=require_recording, require_teacher_review=require_review)
        program_id = store.save_routine(auth_user_id, payload, is_template=False)
        result = store.schedule_program(
            auth_user_id, program_id, student_member_ids=list(picked),
            starts_on=start.isoformat(), occurrences=int(weeks), weekdays=sorted(days),
            scope="lesson" if lesson else "homework")
        for student_id in picked:
            store.notify(
                auth_user_id, member_id=student_id, kind="assignment_assigned",
                body=f"{draft.routine.title}: {len(result['assignment_ids'])} sessions scheduled",
                dedupe_key=f"schedule:{result['schedule_id']}")
        st.success(
            f"Assigned. {len(result['assignment_ids'])} sessions created for {len(picked)} "
            f"student(s), {result['starts_on']} to {result['ends_on']}. Built once.")
    except Exception as exc:                            # noqa: BLE001
        st.error(str(exc))


# --- saved programs and templates ------------------------------------------------------

def render_saved_programs(auth_user_id: str) -> None:
    st = _st()
    st.subheader("Saved programs and templates")
    programs = store.teacher_programs(auth_user_id)
    if not programs:
        st.caption("Nothing saved yet. Anything you build can be saved and reused.")
        return
    for program in programs:
        kind = "Template" if program.get("is_template") else "Program"
        personal = " - personalised" if program.get("personalised_for") else ""
        with st.expander(f"{kind}: {program['name']}{personal}"):
            if program.get("description"):
                st.caption(program["description"])
            meta = " - ".join(x for x in (program.get("level") or "", program.get("genre") or "",
                                          program.get("instrument") or "") if x)
            if meta:
                st.caption(meta)
            sessions = store.program_sessions(auth_user_id, str(program["id"]))
            for session in sessions:
                total = sum(int(s.get("minutes") or 0) for s in session["steps"])
                day = (builder.WEEKDAY_NAMES[int(session["weekday"])]
                       if session.get("weekday") is not None else "any day")
                st.markdown(f"**{session['title']}** - {day}, {total} minutes")
                for step in session["steps"]:
                    try:
                        label = registry.get(step["activity_kind"]).label
                    except ValueError:
                        label = str(step["activity_kind"])
                    described = ", ".join(
                        sel.describe(sel.from_json(name, value))
                        for name, value in sorted((step.get("settings") or {}).items())
                        if value is not None)
                    line = f"- {step.get('minutes') or 0} min - {label}"
                    st.caption(line + (f" - {described}" if described else ""))
            if st.button("Open a copy in the builder", key=f"edu_open_{program['id']}"):
                if sessions:
                    routine = templates.routine_from_steps(
                        str(program["name"]), sessions[0]["steps"],
                        level=str(program.get("level") or gen.INTERMEDIATE),
                        instrument=str(program.get("instrument") or ""),
                        genre=str(program.get("genre") or ""),
                        objective=str(program.get("description") or ""))
                    st.session_state[DRAFT_KEY] = builder.RoutineDraft(
                        routine=routine,
                        source_template=str(program.get("source_template") or ""))
                    st.rerun()
            for schedule in store.program_schedules(auth_user_id, str(program["id"])):
                state = "cancelled" if schedule.get("cancelled_at") else "active"
                days = ", ".join(builder.WEEKDAY_NAMES[int(d)]
                                 for d in (schedule.get("weekdays") or []))
                st.caption(f"Scheduled {schedule['starts_on']} to {schedule['ends_on']}"
                           + (f" on {days}" if days else "") + f" - {state}")


def _student_name_map(st, students: list[dict]) -> dict:
    """Map student member id -> label for a selectbox.

    A row with no identifier at all cannot be selected or queried, so it is left out of
    the picker and the teacher is told how many were left out - the page never silently
    under-reports. Rows that DO have an id are always kept, so legitimate student
    progress is never discarded. Accepts either key name for the same id.
    """
    names: dict = {}
    unusable = 0
    for s in students:
        sid = s.get("student_member_id") or s.get("id")
        if not sid:
            unusable += 1
            continue
        sid = str(sid)
        names[sid] = s.get("display_name") or sid[:8]
    if unusable:
        st.warning(
            f"{unusable} student record(s) could not be shown here because they carry no "
            "identifier. Nothing has been deleted. Please report this."
        )
    return names


# --- the teacher's progress dashboard -------------------------------------------------------

def render_progress_dashboard(auth_user_id: str) -> None:
    """Assigned against recorded, per day and per week, with the levels kept apart."""
    st = _st()
    st.subheader("Student progress")
    st.caption("Measured and student-reported practice are shown separately and never added "
               "blind. Where both cover the same activity on the same day, the overlap is counted "
               "once.")

    students = [s for s in store.teacher_students(auth_user_id)
                if s.get("enrollment_status") == "active"]
    if not students:
        st.info("No active students yet.")
        return

    names = _student_name_map(st, students)
    chosen = st.selectbox("Student", list(names), format_func=lambda sid: names[sid],
                          key="edu_progress_student")
    reference = st.date_input("Week of", value=date.today(), key="edu_progress_week")

    start, end = minutes_mod.week_bounds(reference)
    since = f"{start.isoformat()}T00:00:00+00:00"
    until = f"{(end + timedelta(days=1)).isoformat()}T00:00:00+00:00"
    rows = store.evidence_rows_for_period(
        auth_user_id, student_member_id=chosen, since=since, until=until)
    assigned = store.assigned_minutes_by_day(
        auth_user_id, student_member_id=chosen, since=since, until=until)

    week = minutes_mod.period_rollup(start, end, rows, assigned_by_day=assigned)

    st.markdown(f"**Week of {start.isoformat()} - {week.summary()}**")

    breakdown = week.breakdown()
    cols = st.columns(4)
    cols[0].metric("Assigned", f"{week.assigned_minutes} min")
    cols[1].metric("Measured", f"{breakdown['measured_minutes']} min")
    cols[2].metric("Self-reported", f"{breakdown['reported_minutes']} min")
    cols[3].metric("Credited", f"{week.credited_minutes} min")
    st.caption(f"Measured: {breakdown['measured_means']}")
    st.caption(f"Self-reported: {breakdown['reported_means']}")
    st.caption(f"Credited: {breakdown['credited_method']}")
    if week.lesson_minutes:
        st.caption(f"Lesson time this week: {week.lesson_minutes} minutes. "
                   f"{breakdown['lesson_note']}")

    confirmations = week.confirmations
    if confirmations:
        st.markdown("**Confirmed by the application, with no duration attached**")
        for signal, count in sorted(confirmations.items()):
            st.caption(f"{minutes_mod.describe_confirmation(signal)} - {count}x")
        st.caption("These are things the application saw the student do. They are not minutes, "
                   "and they are not a judgment of the playing.")

    by_day_rows: dict[Any, list[dict]] = {}
    for row in rows:
        observed = str(row.get("observed_at") or "")[:10]
        by_day_rows.setdefault(observed, []).append(row)

    for day in week.days:
        if not day.assigned_minutes and not day.credited_minutes:
            continue
        label = builder.WEEKDAY_NAMES[day.day.weekday()]
        with st.expander(f"{label} - {day.summary()}"):
            detail = day.reconciliation.as_dict()
            st.caption(
                f"Measured {detail['measured_minutes']} min - "
                f"reported {detail['reported_minutes']} min "
                f"(counted {detail['reported_counted_minutes']}, "
                f"overlap removed {detail['overlap_removed_minutes']})")
            if day.events:
                st.caption(" - ".join(
                    f"{minutes_mod.LEVEL_LABELS.get(level, level)}: {count}"
                    for level, count in sorted(day.events.items())))
            for signal, count in sorted(day.confirmations.items()):
                st.caption(f"{minutes_mod.describe_confirmation(signal)} - {count}x")

            _render_day_activities(auth_user_id, chosen,
                                   by_day_rows.get(day.day.isoformat(), []), day)


def _render_day_activities(auth_user_id: str, student_member_id: str,
                           day_rows: list[dict], day: Any) -> None:
    """The individual activities behind a day's total.

    "The teacher should be able to examine the individual activities rather than seeing only a
    total number of minutes." Requirement state is shown beside the duration and never folded into
    it: reaching 90 of 90 minutes does not satisfy a review that was asked for.
    """
    st = _st()
    if not day_rows:
        st.caption("No recorded activity on this day.")
        return

    assignment_ids = sorted({str(r.get("assignment_id") or "") for r in day_rows if r.get("assignment_id")})
    for assignment_id in assignment_ids:
        rows_here = [r for r in day_rows if str(r.get("assignment_id")) == assignment_id]
        title = next((str(r.get("assignment_title") or "") for r in rows_here), "")
        st.markdown(f"**{title or assignment_id[:8]}**")
        try:
            steps = store.assignment_steps(auth_user_id, assignment_id)
        except Exception:                               # noqa: BLE001
            steps = []
        for rollup in minutes_mod.activity_rollups(steps, rows_here):
            bits = [f"{rollup.label}: {rollup.credited_minutes} min"]
            if rollup.assigned_minutes:
                bits.append(f"of {rollup.assigned_minutes} assigned")
            detail = rollup.reconciliation
            if detail.measured and detail.reported:
                bits.append(f"(measured {detail.measured}, reported {detail.reported_counted})")
            st.caption(" ".join(bits))
            for comparison in rollup.settings_activity:
                for field_name, pair in sorted(comparison.items()):
                    if isinstance(pair, dict) and "assigned" in pair:
                        st.caption(
                            f"    {field_name}: asked {pair.get('assigned')}, "
                            f"used {pair.get('used')}")

        try:
            rule = next((dict(r.get("completion_rule") or {}) for r in rows_here
                         if r.get("completion_rule")), {})
        except Exception:                               # noqa: BLE001
            rule = {}
        state = minutes_mod.requirement_state(
            rule, rows_here, duration_met=day.duration_target_met)
        st.caption(f"Status: {state.summary()}")


# --- notifications ---------------------------------------------------------------------

def render_notifications(auth_user_id: str, *, role: str) -> None:
    st = _st()
    try:
        items = store.my_notifications(auth_user_id, role=role, limit=25)
    except Exception:                                   # noqa: BLE001
        return
    if not items:
        return
    unread = [n for n in items if not n.get("read_at")]
    title = f"Notifications ({len(unread)} unread)" if unread else "Notifications"
    with st.expander(title):
        for item in items:
            mark = "*" if not item.get("read_at") else " "
            st.caption(f"{mark} {item.get('body') or item.get('kind')}")
        if unread and st.button("Mark all as read", key=f"edu_notif_read_{role}"):
            store.mark_all_notifications_read(auth_user_id, role=role)
            st.rerun()


# --- curriculum goals ---------------------------------------------------------------------

def render_curriculum(auth_user_id: str) -> None:
    st = _st()
    st.subheader("Long-term development")
    st.caption("Goals are your professional judgment, not a calculation. Practice minutes do not "
               "close a goal - you do, and the basis you give is recorded with it.")

    students = [s for s in store.teacher_students(auth_user_id)
                if s.get("enrollment_status") == "active"]
    if not students:
        st.info("No active students yet.")
        return
    names = _student_name_map(st, students)
    chosen = st.selectbox("Student", list(names), format_func=lambda sid: names[sid],
                          key="edu_goal_student")

    for goal in store.goals_for_student(auth_user_id, chosen, include_closed=True):
        st.markdown(f"**{goal['title']}** - {goal['status']}")
        if goal.get("detail"):
            st.caption(goal["detail"])
        if goal.get("evidence_note"):
            st.caption(f"Basis: {goal['evidence_note']}")
        if str(goal["status"]) == "active":
            with st.form(f"edu_goal_close_{goal['id']}"):
                note = st.text_input("What showed this was met?")
                if st.form_submit_button("Mark achieved"):
                    try:
                        store.set_goal_status(auth_user_id, str(goal["id"]),
                                              status="achieved", evidence_note=note)
                        st.rerun()
                    except Exception as exc:            # noqa: BLE001
                        st.error(str(exc))

    with st.form("edu_goal_new"):
        st.markdown("**Set a new goal**")
        title = st.text_input("Goal")
        detail = st.text_area("Detail", height=70)
        cols = st.columns(2)
        skill = cols[0].text_input("Skill area")
        level = cols[1].selectbox(
            "Target level", ["", *gen.LEVELS],
            format_func=lambda v: v.capitalize() if v else "(none)")
        if st.form_submit_button("Add goal") and title.strip():
            try:
                store.create_goal(auth_user_id, student_member_id=chosen, title=title,
                                  detail=detail, skill_area=skill, target_level=level)
                st.rerun()
            except Exception as exc:                    # noqa: BLE001
                st.error(str(exc))


# --- the student's day -----------------------------------------------------------------

def _step_summary(step: dict) -> str:
    """What the student is being asked to do, in one line."""
    try:
        label = registry.get(str(step.get("activity_kind") or "")).label
    except ValueError:
        label = str(step.get("activity_kind") or "Activity")
    described = [
        sel.describe(sel.from_json(name, value))
        for name, value in sorted((step.get("settings") or {}).items())
        if value is not None
    ]
    minutes = int(step.get("minutes") or (step.get("requirements") or {}).get("minutes") or 0)
    head = f"{label} - {minutes} min" if minutes else label
    return head + (" - " + "; ".join(described) if described else "")


def render_student_today(auth_user_id: str, *, app_base_url: str = "",
                         student_workspace_id: str = "") -> None:
    """Today's assigned routine, what is left, and what is coming.

    The student's own account reads this, so they only ever see work actually assigned to them.
    Their personal practice log is untouched and unread by any of it.
    """
    import edu_launch
    import edu_tracking

    st = _st()
    session = st.session_state
    today = date.today()

    render_notifications(auth_user_id, role="student")

    assignments = store.student_day_assignments(auth_user_id, day=today.isoformat())
    st.subheader(f"Today - {today.isoformat()}")

    if not assignments:
        st.info("Nothing is assigned for today.")
    else:
        assigned_total = sum(int(a.get("total_minutes") or 0) for a in assignments)
        rows = store.evidence_rows_for_period(
            auth_user_id,
            since=f"{today.isoformat()}T00:00:00+00:00",
            until=f"{(today + timedelta(days=1)).isoformat()}T00:00:00+00:00")
        day = minutes_mod.day_rollup(today, rows, assigned_minutes=assigned_total)
        st.markdown(f"**{day.summary()}**")
        detail = day.reconciliation.as_dict()
        st.caption(f"Measured by the app: {detail['measured_minutes']} min - "
                   f"reported by you: {detail['reported_minutes']} min")

    for assignment in assignments:
        with st.container(border=True):
            st.markdown(f"### {assignment['title']}")
            if assignment.get("objective"):
                st.caption(f"Objective: {assignment['objective']}")
            if assignment.get("instructions"):
                st.info(assignment["instructions"])

            steps = assignment.get("steps") or []
            for step in steps:
                st.markdown(f"**{_step_summary(step)}**")
                if step.get("objective"):
                    st.caption(step["objective"])
                if step.get("instructions"):
                    st.caption(step["instructions"])
                try:
                    activity = registry.get(str(step["activity_kind"]))
                except ValueError:
                    activity = None
                if activity is not None:
                    st.caption(evidence_caption(activity))
                launchable = bool(edu_launch.is_launchable(str(step["activity_kind"])))
                if st.button("Start this activity", disabled=not launchable,
                             key=f"edu_start_{assignment['id']}_{step['id']}"):
                    try:
                        attempt = store.start_or_resume_attempt(
                            auth_user_id, str(assignment["id"]), str(step["id"]))
                        edu_tracking.launch_assignment_step(
                            st, session,
                            assignment_id=str(assignment["id"]),
                            step_id=str(step["id"]),
                            activity_kind=str(step["activity_kind"]),
                            settings=dict(step.get("settings") or {}),
                            student_workspace_id=student_workspace_id,
                            attempt_id=str(attempt.get("id") or ""),
                            title=str(assignment.get("title") or ""),
                            auth_user_id=auth_user_id,
                        )
                        st.rerun()
                    except Exception as exc:            # noqa: BLE001
                        st.error(f"Could not open that activity: {exc}")
                if not launchable:
                    st.caption("This activity cannot be opened directly yet; practise it in the "
                               "studio and report the time.")

            teacher_member_id = str(assignment.get("teacher_member_id") or "")
            if teacher_member_id:
                render_recording_submission(
                    auth_user_id, assignment_id=str(assignment["id"]),
                    teacher_member_id=teacher_member_id)

            footer = st.columns(2)
            if footer[0].button("Practise on my own instead",
                                key=f"edu_independent_{assignment['id']}",
                                help="Clears the assignment, so what you do next is your own "
                                     "practice and is not attributed to this work."):
                edu_tracking.end_assignment_practice(session)
                st.rerun()
            with footer[1].popover("Report practice I did away from the app"):
                st.caption("For practice the application could not measure - away from the "
                           "computer, or on a tool that emits no completion signal. If the app "
                           "already measured some of this, only the extra is added.")
                reported = st.number_input(
                    "Minutes", 1, 600, 15, key=f"edu_report_min_{assignment['id']}")
                note = st.text_input("What did you work on?",
                                     key=f"edu_report_note_{assignment['id']}")
                if st.button("Record it", key=f"edu_report_go_{assignment['id']}"):
                    try:
                        store.record_self_report(
                            auth_user_id, assignment_id=str(assignment["id"]), step_id=None,
                            minutes=int(reported), note=note)
                        st.success("Recorded as student-reported practice.")
                        st.rerun()
                    except Exception as exc:            # noqa: BLE001
                        st.error(str(exc))

    _render_week_ahead(auth_user_id, today)


def _render_week_ahead(auth_user_id: str, today: date) -> None:
    st = _st()
    upcoming = store.student_day_assignments(auth_user_id)
    future = [a for a in upcoming if a.get("due_at") and str(a["due_at"])[:10] > today.isoformat()]
    if not future:
        return
    st.subheader("Coming up")
    for assignment in sorted(future, key=lambda a: str(a["due_at"]))[:10]:
        due = str(assignment["due_at"])[:10]
        total = int(assignment.get("total_minutes") or 0)
        st.caption(f"{due} - {assignment['title']}" + (f" - {total} min" if total else ""))


# --- recording submissions -------------------------------------------------------------
#
# A submission is a pointer plus the student's deliberate act, never audio. See
# edu/migrations/010_edu_recording_shares.sql. The interface therefore offers submission only when
# the application actually knows about a recording of the student's own -- there is deliberately no
# free-text box for a reference, because a student typing an arbitrary pointer would be submitting
# something nobody can verify is theirs.

RECORDING_CONTEXT_KEY = "_activity_recording_context"


def _available_recording(session_state: Any) -> dict[str, Any]:
    """The student's most recent recording in this session, if the application captured one."""
    context = session_state.get(RECORDING_CONTEXT_KEY)
    if not isinstance(context, dict):
        return {}
    recording_id = str(context.get("recording_id") or "")
    if not recording_id:
        return {}
    return {
        "recording_id": recording_id,
        "filename": str(context.get("filename") or ""),
        "song": str(context.get("song") or ""),
    }


def render_recording_submission(auth_user_id: str, *, assignment_id: str,
                                teacher_member_id: str, step_id: str | None = None) -> None:
    st = _st()
    recording = _available_recording(st.session_state)

    existing = [s for s in store.my_recording_shares(auth_user_id, assignment_id=assignment_id)
                if not s.get("revoked_at")]
    for share in existing:
        cols = st.columns([4, 1])
        cols[0].caption(
            f"Submitted: {share.get('filename') or 'recording'}"
            + (f" - {share['student_note']}" if share.get("student_note") else ""))
        if cols[1].button("Withdraw", key=f"edu_unshare_{share['id']}"):
            try:
                store.revoke_recording_share(auth_user_id, str(share["id"]))
                st.rerun()
            except Exception as exc:                    # noqa: BLE001
                st.error(str(exc))

    if not recording:
        st.caption("To submit a recording, record or upload one in the Recording studio first. "
                   "Nothing is shared automatically - your recordings stay yours until you submit "
                   "one here.")
        return

    with st.popover("Submit a recording to your teacher"):
        st.caption(
            f"This submits **{recording['filename'] or recording['recording_id'][:8]}** to this "
            "assignment only. The file stays in your own storage; your teacher sees that a take "
            "exists, how long it is, and what you say about it. A recording shows a take exists - "
            "it is not an assessment of how it sounded. You can withdraw it at any time.")
        note = st.text_input("Anything you want your teacher to know?",
                             key=f"edu_share_note_{assignment_id}")
        if st.button("Submit this recording", key=f"edu_share_go_{assignment_id}"):
            try:
                store.share_recording(
                    auth_user_id, assignment_id=assignment_id,
                    recording_ref=recording["recording_id"],
                    teacher_member_id=teacher_member_id, step_id=step_id,
                    filename=recording["filename"], note=note)
                st.success("Submitted.")
                st.rerun()
            except Exception as exc:                    # noqa: BLE001
                st.error(str(exc))


def render_teacher_submissions(auth_user_id: str) -> None:
    st = _st()
    try:
        shares = store.recording_shares_for_teacher(auth_user_id)
    except Exception:                                   # noqa: BLE001
        return
    if not shares:
        return
    st.markdown("**Recordings students have submitted**")
    for share in shares:
        with st.container(border=True):
            length = share.get("duration_seconds")
            head = f"{share.get('display_name') or 'Student'} - {share.get('title') or ''}"
            st.markdown(f"**{head}**")
            line = share.get("filename") or "recording"
            if length:
                line += f" - {int(length) // 60}m {int(length) % 60}s"
            st.caption(line)
            if share.get("student_note"):
                st.caption(f"Student's note: {share['student_note']}")
            st.caption(share.get("playback") or store.PLAYBACK_NOT_AVAILABLE)
            st.caption("A submitted recording shows a take exists. Judging how it sounded is your "
                       "review, which is a separate record.")
