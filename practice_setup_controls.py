"""Compact Instrument / Level / Focus controls synced with global sidebar session keys."""

from __future__ import annotations

from typing import Any, Callable

from music_feature_icons import feature_label
from practice_ui_labels import level_label

DEFAULT_INSTRUMENT_OPTIONS: list[str] = [
    "Piano",
    "Guitar",
    "Bass",
    "Saxophone",
    "Flute",
    "Trumpet",
    "Clarinet",
    "Voice",
    "Other",
]

LEVEL_OPTIONS: list[str] = ["Beginner", "Intermediate", "Advanced"]

FOCUS_OPTIONS_BY_INSTRUMENT: dict[str, list[str]] = {
    "Guitar": [
        "Strumming",
        "Rhythm Guitar",
        "Chord Transitions",
        "Barre Chords",
        "Fingerstyle",
        "Triads",
        "Double Stops",
        "Lead Guitar",
        "Soloing",
        "Chord Accuracy",
        "Articulation",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Piano": [
        "Voicings",
        "Left-Hand Patterns",
        "Comping",
        "Voice Leading",
        "Inversions",
        "Reharmonization",
        "Chord Accuracy",
        "Articulation",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Bass": [
        "Groove",
        "Pocket",
        "Root Motion",
        "Walking Bass",
        "Syncopation",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Saxophone": [
        "Tone",
        "Intonation",
        "Scales",
        "Articulation",
        "Bebop Phrasing",
        "Breath Support",
        "Guide Tones",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Flute": [
        "Tone",
        "Intonation",
        "Scales",
        "Articulation",
        "Breath Support",
        "Guide Tones",
        "Phrasing",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Trumpet": [
        "Tone",
        "Intonation",
        "Endurance",
        "Articulation",
        "Range",
        "Jazz Phrasing",
        "Guide Tones",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Clarinet": [
        "Tone",
        "Intonation",
        "Scales",
        "Articulation",
        "Breath Support",
        "Guide Tones",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    "Voice": [
        "Breath Control",
        "Phrasing",
        "Pitch Accuracy",
        "Emotional Delivery",
        "Harmony Singing",
        "Vibrato",
        "Articulation",
        "Pentatonics",
        "Dynamics",
        "Ear Training",
    ],
    # Drums (owner 2026-12-13): rhythm first -- a drummer is never asked about Melody by default.
    "Drums": [
        "Rhythm",
        "Groove",
        "Timing",
        "Dynamics",
        "Coordination",
        "Technique",
        "Fills",
        "Pocket",
        "Syncopation",
        "Consistency",
        "Musical Interaction",
    ],
    "Violin": [
        "Intonation",
        "Tone",
        "Bowing",
        "Phrasing",
        "Articulation",
        "Vibrato",
        "Scales",
        "Dynamics",
        "Ear Training",
    ],
}

# Shared coaching focuses that make no sense for an unpitched instrument.
_UNPITCHED_SKIP_FOCUSES: frozenset[str] = frozenset({
    "Melody", "Harmony", "Pentatonics", "Tone", "Intonation", "Ear Training", "Guide Tones", "Scales", "Pitch Accuracy",
})


def focus_family(instrument: str) -> str:
    """The Practice Focus list an instrument name uses ("Tenor saxophone (Bb)" -> "Saxophone",
    "Bb Trumpet" -> "Trumpet", "Drum kit" -> "Drums"); "" when none fits."""
    name = str(instrument or "").strip()
    if name in FOCUS_OPTIONS_BY_INSTRUMENT:
        return name
    low = name.lower()
    if not low:
        return ""
    if "sax" in low:
        return "Saxophone"
    if "clarinet" in low:
        return "Clarinet"
    if "trumpet" in low or "cornet" in low or "flugel" in low:
        return "Trumpet"
    if "flute" in low or "piccolo" in low:
        return "Flute"
    if "drum" in low or "percussion" in low:
        return "Drums"
    if "violin" in low or "viola" in low or "fiddle" in low:
        return "Violin"
    if "voice" in low or "vocal" in low or "singer" in low:
        return "Voice"
    if "piano" in low or "keyboard" in low or "keys" in low:
        return "Piano"
    if "guitar" in low:
        return "Guitar"
    if "bass" in low:
        return "Bass"
    return ""

GLOBAL_CONTROL_TRACE_KEY = "_global_control_widget_trace"


DRUM_FOCUS_OPTIONS: tuple[str, ...] = (
    "Rhythm",
    "Groove",
    "Dynamics",
    "Coordination",
    "Fills",
    "Consistency",
    "Musical Interaction",
)


def _is_drum_instrument(name: str) -> bool:
    low = str(name or "").strip().lower()
    return any(w in low for w in ("drum", "percussion", "cajon", "conga", "bongo"))


def focus_options_for_instrument(instrument: str) -> list[str]:
    family = focus_family(instrument)
    if family:
        # Canonical display names (Tenor saxophone (Bb), Bb Trumpet, Drums...) share their family's list.
        opts = list(FOCUS_OPTIONS_BY_INSTRUMENT[family])
    else:
        opts = [
            "Melody",
            "Harmony",
            "Rhythm",
            "Pentatonics",
            "Dynamics",
            "Improvisation",
            "Technique",
            "Ear Training",
        ]
    try:
        from practice_focus_policy import append_shared_coaching_focuses

        out = append_shared_coaching_focuses(opts)
        if family == "Drums":
            out = [o for o in out if o not in _UNPITCHED_SKIP_FOCUSES]
        return out
    except ImportError:
        return opts


def instrument_options_for_upload(
    base_options: list[str] | None = None,
) -> list[str]:
    """Instrument list for Upload Single + Multitrack evaluation selectors.

    Expands family ``Saxophone`` into the four canonical display names used by
    Practice Log / Tone / AMI. Does not invent a parallel taxonomy.
    """
    try:
        from instrument_transposition import saxophone_display_names
    except ImportError:
        saxophone_display_names = lambda: (  # type: ignore[assignment,misc]
            "Soprano Saxophone",
            "Alto Saxophone",
            "Tenor Saxophone",
            "Baritone Saxophone",
        )

    out: list[str] = []
    seen: set[str] = set()
    for raw in base_options or DEFAULT_INSTRUMENT_OPTIONS:
        name = str(raw or "").strip()
        if not name:
            continue
        if name == "Saxophone":
            for sax in saxophone_display_names():
                if sax not in seen:
                    seen.add(sax)
                    out.append(sax)
            continue
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _widget_value_for_global(
    session_state: dict,
    widget_key: str,
    global_key: str,
    options: list[str],
) -> str:
    """Pre-fill a prefixed widget from globals without mutating global keys.

    Global keys are owned by the sidebar widgets (``key=instrument`` etc.).
    Writing globals after those widgets render causes Streamlit snapback.

    If the authoritative global is already set, never replace it with
    ``options[0]`` (Piano). Page-local widgets are projections only.
    """
    if not options:
        return str(session_state.get(global_key) or "")
    value = str(session_state.get(global_key) or "").strip()
    if not value:
        # Empty global only — seed widget from default option; do not invent ownership.
        value = options[0]
        session_state[widget_key] = value
        return value
    if value in options:
        session_state[widget_key] = value
        return value
    # Global is set but not in this page's option list — keep global; show first
    # listed option in the widget without writing options[0] back to globals.
    session_state[widget_key] = options[0]
    return value


def record_global_control_widget_trace(
    session_state: dict,
    *,
    control_name: str,
    widget_key: str,
    attempted_value: str,
    source: str,
) -> None:
    """Temporary diagnostics for page-local global control widgets."""
    try:
        from practice_setup_globals import record_global_control_change

        record_global_control_change(session_state, control_name, source)
    except ImportError:
        pass
    trace = {
        "control_name": control_name,
        "widget_key": widget_key,
        "attempted_value": str(attempted_value or "").strip(),
        "source": str(source or "").strip() or "unknown",
    }
    session_state[GLOBAL_CONTROL_TRACE_KEY] = trace
    session_state[f"_global_control_last_{control_name}"] = trace


def snapshot_global_control_values(session_state: dict) -> None:
    """Record post-prepare session/canonical values for ?dev=1 trace."""
    trace = dict(session_state.get(GLOBAL_CONTROL_TRACE_KEY) or {})
    if not trace:
        return
    canonical = {}
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict):
        canonical = {
            "instrument": str(meta.get("instrument") or ""),
            "level": str(meta.get("level") or ""),
            "focus": str(meta.get("focus") or ""),
            "display_key": str(meta.get("display_key") or ""),
        }
    trace["value_after_rerun"] = {
        "instrument": str(session_state.get("instrument") or ""),
        "level": str(session_state.get("level") or ""),
        "focus": str(session_state.get("focus") or ""),
        "display_key": str(session_state.get("display_key") or ""),
    }
    trace["active_song_state"] = canonical
    trace["overwrite_source"] = str(
        session_state.get("global_control_overwrite_source") or ""
    ).strip() or None
    session_state[GLOBAL_CONTROL_TRACE_KEY] = trace


def _commit_quick_control_globals(
    session_state: dict,
    *,
    instrument_widget_key: str | None = None,
    level_widget_key: str | None = None,
    focus_widget_key: str | None = None,
    source: str,
    st_module: Any | None = None,
) -> None:
    """Push prefixed widget values to canonical globals + active song blob."""
    from practice_setup_globals import commit_widget_state_to_globals

    commit_widget_state_to_globals(
        session_state,
        instrument_widget_key=instrument_widget_key,
        level_widget_key=level_widget_key,
        focus_widget_key=focus_widget_key,
    )
    try:
        from practice_setup_globals import record_global_control_change

        for field, wkey in (
            ("instrument", instrument_widget_key),
            ("level", level_widget_key),
            ("focus", focus_widget_key),
        ):
            if wkey and session_state.get(wkey) is not None:
                record_global_control_change(session_state, field, source)
    except ImportError:
        pass
    try:
        from active_song_state import mark_active_song_local_edit

        mark_active_song_local_edit(session_state)
    except ImportError:
        pass
    if st_module is not None:
        try:
            from music_persistent_state import flush_active_song_edits_and_save

            flush_active_song_edits_and_save(st_module, reason="song_edit")
            return
        except Exception:
            pass
    try:
        from active_song_state import flush_active_song_edits

        flush_active_song_edits(session_state, reason="song_edit")
    except ImportError:
        pass


def render_setup_quick_controls(
    st_module: Any,
    *,
    session_state: dict,
    key_prefix: str,
    instrument_options: list[str] | None = None,
    on_instrument_change: Callable[[], None] | None = None,
    label: str = "Quick setup",
    show_sync_caption: bool = True,
) -> tuple[str, str, str]:
    """
    Compact Instrument / Level / Focus row.

    Widget keys are prefixed; values commit to global ``instrument`` / ``level`` /
    ``focus`` via on_change (same keys as the sidebar).
    """
    instruments = instrument_options or DEFAULT_INSTRUMENT_OPTIONS
    ik = f"{key_prefix}::qc_instrument"
    lk = f"{key_prefix}::qc_level"
    fk = f"{key_prefix}::qc_focus"

    instrument = _widget_value_for_global(session_state, ik, "instrument", instruments)
    level = _widget_value_for_global(session_state, lk, "level", LEVEL_OPTIONS)
    focus_opts = focus_options_for_instrument(
        str(session_state.get("instrument") or instrument)
    )
    focus = _widget_value_for_global(session_state, fk, "focus", focus_opts)

    source_prefix = key_prefix

    def _apply_instrument() -> None:
        attempted = str(session_state.get(ik) or "")
        record_global_control_widget_trace(
            session_state,
            control_name="instrument",
            widget_key=ik,
            attempted_value=attempted,
            source=f"{source_prefix}:instrument_on_change",
        )
        _commit_quick_control_globals(
            session_state,
            instrument_widget_key=ik,
            level_widget_key=lk,
            focus_widget_key=fk,
            source=f"{source_prefix}:instrument_on_change",
            st_module=st_module,
        )
        new_inst = str(session_state.get("instrument") or "")
        try:
            from instrument_transposition import request_transposing_instrument_sync

            request_transposing_instrument_sync(session_state, new_inst)
        except ImportError:
            pass
        session_state[fk] = str(session_state.get("focus") or "")
        if on_instrument_change:
            on_instrument_change()

    def _apply_level() -> None:
        attempted = str(session_state.get(lk) or "")
        record_global_control_widget_trace(
            session_state,
            control_name="level",
            widget_key=lk,
            attempted_value=attempted,
            source=f"{source_prefix}:level_on_change",
        )
        _commit_quick_control_globals(
            session_state,
            level_widget_key=lk,
            source=f"{source_prefix}:level_on_change",
            st_module=st_module,
        )

    def _apply_focus() -> None:
        attempted = str(session_state.get(fk) or "")
        record_global_control_widget_trace(
            session_state,
            control_name="focus",
            widget_key=fk,
            attempted_value=attempted,
            source=f"{source_prefix}:focus_on_change",
        )
        _commit_quick_control_globals(
            session_state,
            focus_widget_key=fk,
            source=f"{source_prefix}:focus_on_change",
            st_module=st_module,
        )

    st_module.markdown(
        '<div class="setup-quick-row">',
        unsafe_allow_html=True,
    )
    if label:
        st_module.caption(label)
    # Keyed row so phone CSS can keep Instrument/Level/Focus multi-col
    # (Streamlit otherwise stacks st.columns under ~640px).
    with st_module.container(key=f"{key_prefix}_qc_row"):
        c1, c2, c3 = st_module.columns(3)
        with c1:
            from music_feature_icons import instrument_option_label

            st_module.selectbox(
                "Instrument",
                instruments,
                key=ik,
                format_func=instrument_option_label,
                on_change=_apply_instrument,
                label_visibility="visible",
            )
        with c2:
            st_module.selectbox(
                "Level",
                LEVEL_OPTIONS,
                key=lk,
                format_func=level_label,
                on_change=_apply_level,
            )
        with c3:
            st_module.selectbox(
                feature_label("practice_focus", "Focus"),
                focus_options_for_instrument(str(session_state.get("instrument") or instrument)),
                key=fk,
                on_change=_apply_focus,
            )
    st_module.markdown("</div>", unsafe_allow_html=True)
    if show_sync_caption:
        st_module.caption(
            "Synced with the sidebar — changes apply across Practice, Backing Track, and Creative Lab."
        )

    return (
        str(session_state.get("instrument", instrument)),
        str(session_state.get("level", level)),
        str(session_state.get("focus", focus)),
    )
