"""Streamlit UI — Improvisation Intelligence (Creative Lab)."""

from __future__ import annotations

from music_feature_icons import page_feature_label

from music_feature_icons import action_label

import html
import logging
import re
from dataclasses import dataclass, replace
from typing import Any, Callable, Sequence

from app_ui import nav_icon_button_label
from music_feature_icons import feature_label
from practice_ui_labels import level_label

II_SELECTED_CHORD = "ii_selected_chord"
II_SELECTED_SECTION = "ii_selected_section"
II_SELECTED_CHORD_INDEX = "ii_selected_chord_index"
II_SELECTED_CHORD_LABEL = "ii_selected_chord_label"

_LEGACY_CHORD_TILE_KEY = re.compile(r"^improv_(live|motif)_s\d+_c\d+$")

import streamlit.components.v1 as components

from improvisation_intelligence import (
    DIFFICULTY_LEVELS,
    GROOVE_INTENSITY,
    MOOD_OPTIONS,
    STYLE_JAM_STYLES,
    ChordCoachInsight,
    ImprovSessionContext,
    ai_feedback_preview_lines,
    build_scale_suggestion,
    chord_coach_insight,
    coaching_reference_key,
    format_scale_line,
    flatten_sections,
    generate_jam_session,
    generate_style_progression,
    is_style_jam_section_map,
    level_coaching_summary,
)
from creative_key_sync import (
    CREATIVE_MAJOR_KEY_OPTIONS,
    creative_complete_concert_key_options,
    creative_major_shape_key_options,
    render_creative_progression_block,
)
from improvisation_harmony import (
    HARMONY_MAP_CHIP_CSS,
    analyze_chord_for_harmony_map,
    deduped_section_chords,
)
from improvisation_missions import (
    IMPROV_MISSION_BACKING_HANDOFF,
    MISSION_EXAMPLE_KEY,
    MISSION_NEW_NONCE_KEY,
    MISSION_NEW_IDEA_DIAG_KEY,
    MISSION_EXAMPLE_GEN_DIAG_KEY,
    MISSION_EXAMPLE_FRESH_RUN_KEY,
    MISSIONS_GENERATE_CONTEXT_KEY,
    MISSIONS_LAST_EXAMPLE_CALLBACK_KEY,
    MISSION_PRACTICE_LICK_KEY,
    MissionExample,
    PRACTICE_MISSIONS,
    apply_mission_motif_transform,
    generate_mission_example,
    _practice_steps,
    load_mission_example,
    mission_example_fingerprint,
    mission_example_for_display,
    motif_material_fingerprint,
    mission_practice_lick_payload,
    queue_mission_practice_lick_handoff,
    rebuild_mission_outputs,
    store_mission_example,
    store_mission_practice_lick_for_backing,
    instrument_family,
    wind_phrasing_lines,
)
from motif_engine import (
    build_motif_guitar_tab,
    build_motif_notation_abc,
    build_phrase_pattern,
    generate_mission_phrase,
    generate_musical_phrase,
    next_pattern_seed,
    stable_pattern_seed,
    rebuild_phrase_pattern,
    transform_motif,
)
from improvisation_motif import (
    cycle_motif_rhythm,
    is_seed_motif,
    flatten_section_map,
    global_chord_index,
    resolve_improv_chords,
    resolve_improv_section_rows,
    resolve_improv_sections,
    section_and_chord_at_global_index,
)
from harmonic_span_analyzer import (
    SCOPE_LENGTHS,
    SCOPE_SINGLE,
    SCOPE_SPAN2,
    SCOPE_SPAN3,
    analyze_harmonic_spans,
    best_fitting_key,
    find_span,
    span_display_label,
)

MOTIF_TARGET_SCOPE_WIDGET_KEY = "improv_motif_target_scope"
MOTIF_TARGET_SCOPE_STATE_KEY = "_improv_motif_target_scope_choice"
MOTIF_SPAN_SELECTION_STATE_KEY = "_improv_motif_span_selection"
SPAN_MOTIF_STATE_KEY = "improv_span_motif"
SPAN_MOTIF_ABC_KEY = "improv_span_motif_abc"
SPAN_SONG_STYLE_STATE_KEY = "improv_span_song_style"
SPAN_RECOMMENDED_SUFFIX = " · ★ Recommended"
MISSION_SPAN_SELECTION_STATE_KEY_NAME = "_improv_mission_span_selection"  # mission_span_ui.MISSION_SPAN_SELECTION_STATE_KEY
MISSION_AMI_SPAN_PICK_KEY_NAME = "_improv_mission_ami_span_pick"  # mission_span_ui.MISSION_AMI_SPAN_PICK_KEY
_MOTIF_TARGET_SCOPES = (SCOPE_SINGLE, SCOPE_SPAN2, SCOPE_SPAN3)
_MOTIF_TARGET_SCOPE_LABELS = {SCOPE_SINGLE: "Single chord", SCOPE_SPAN2: "2 chords", SCOPE_SPAN3: "3 chords"}

MOTIF_OUTPUT_NONE = "none"
MOTIF_OUTPUT_NOTATION = "notation"
MOTIF_OUTPUT_TAB = "tab"
PENDING_MOTIF_CHANGE_RHYTHM = "_pending_motif_change_rhythm"
PENDING_MOTIF_GENERATE = "_pending_motif_generate"


def on_motif_generate_chord() -> None:
    """Queue Generate so the click lands even if the if-pressed block is skipped."""
    import streamlit as st

    st.session_state[PENDING_MOTIF_GENERATE] = True


def apply_pending_motif_generate(
    session_state: dict,
    *,
    gen_chord: str,
    motif_key: str,
    level: str,
) -> bool:
    """Apply a queued Generate click into improv_motif. Returns True if generated."""
    if not session_state.get(PENDING_MOTIF_GENERATE):
        return False
    session_state.pop(PENDING_MOTIF_GENERATE, False)
    motif = generate_musical_phrase(
        gen_chord,
        key_center=motif_key,
        level=level,
        kind="creative",
        session_state=session_state,
    )
    if isinstance(motif, dict):
        motif["chord"] = gen_chord
    session_state["improv_motif"] = motif
    _clear_motif_outputs(session_state)
    _persist_motif_artifact(session_state, interaction="motif_generate_chord")
    return bool(isinstance(motif, dict) and motif)


def on_motif_change_rhythm() -> None:
    """Queue a rhythm transform before Streamlit remounts the motif widgets."""
    import streamlit as st

    st.session_state[PENDING_MOTIF_CHANGE_RHYTHM] = True


def apply_pending_motif_change_rhythm(
    session_state: dict,
    *,
    key_center: str,
    bpm: int,
    level: str = "",
    instrument: str = "",
) -> bool:
    """Apply queued Change Rhythm once to the live motif. Returns True if applied."""
    if not session_state.get(PENDING_MOTIF_CHANGE_RHYTHM):
        return False
    motif = session_state.get("improv_motif")
    if not isinstance(motif, dict):
        return False
    session_state.pop(PENDING_MOTIF_CHANGE_RHYTHM, False)
    updated = cycle_motif_rhythm(motif, level=level or None)
    session_state["improv_motif"] = updated
    session_state["improv_motif_output_mode"] = MOTIF_OUTPUT_NOTATION
    _refresh_motif_output_after_transform(
        session_state,
        key_center=key_center,
        bpm=bpm,
        instrument=instrument,
    )
    _persist_motif_artifact(session_state, interaction="motif_pattern_change_rhythm")
    return True


def _overlay_pending_practice_key(session_state: dict, token: str) -> str:
    try:
        from music_workflow_pending_song_practice_key_edit import (
            overlay_concert_token_with_pending_practice_key,
        )

        return overlay_concert_token_with_pending_practice_key(session_state, token) or token
    except ImportError:
        return token


_SBI_CATALOG_SURFACES = {
    "Phrase / Motif",
    "Motif",
    "Live Coach",
    "Song-Aware Coaching",
    "Harmony Map",
    "Harmony",
    "Deep Harmony",
    "Missions",
    "Entry & Jam",
}


def _sbi_active_canonical_practice_key(session_state: dict, fallback: str = "") -> str:
    """Practice Key for Catalog SBI: saved for this pick, else song original."""
    from sbi_active_catalog_practice_key import sbi_active_canonical_practice_key

    return sbi_active_canonical_practice_key(session_state, fallback)


def _reclaim_sbi_active_catalog_keys(
    session_state: dict,
    token: str,
    *,
    st_like: Any | None = None,
    stamp_visit_source: bool = True,
) -> str:
    """Align concert/visit with Catalog SBI canonical Practice Key.

    Never writes mounted ``display_key``. After-widget discovery queues a
    pick-scoped pending restore for the next pre-widget run.
    """
    from sbi_active_catalog_practice_key import reclaim_sbi_active_catalog_keys

    return reclaim_sbi_active_catalog_keys(
        session_state,
        token,
        st_like=st_like,
        stamp_visit_source=stamp_visit_source,
    )


def _authoritative_practice_chart_key(session_state: dict, fallback: str) -> str:
    try:
        from source_session_state import (
            get_sbi_preview_source,
            resolve_sbi_custom_practice_key,
            sbi_active_should_follow_global_custom,
        )

        entry = str(session_state.get("improv_entry_mode") or "").strip()
        tab = str(
            session_state.get("improv_intelligence_tab")
            or session_state.get("creative_improv_intelligence_tab")
            or ""
        ).strip()
        # Missions owns Practice Key from the underlying song — never SBI Active
        # catalog fallback (custom:: pick must not collapse to Original).
        try:
            from mission_owner_contract import missions_surface_owns
            from creative_key_sync import canonical_mission_practice_key

            if tab == "Missions" or missions_surface_owns(session_state):
                mission_tok = str(canonical_mission_practice_key(session_state) or "").strip()
                if mission_tok:
                    session_state["_creative_visit_practice_key"] = mission_tok
                    session_state["_creative_visit_source"] = "missions"
                    return mission_tok
        except ImportError:
            if tab == "Missions":
                live_mission = str(
                    session_state.get("display_key")
                    or session_state.get("concert_key")
                    or fallback
                    or ""
                ).strip()
                if live_mission:
                    return live_mission
        jam_ui = tab in {"Entry & Jam", ""} and entry in {
            "Jam Session Generator",
            "Style Jam Mode",
        }
        if jam_ui and entry == "Jam Session Generator":
            jam = str(session_state.get("improv_jam_key") or "").strip()
            if jam:
                return jam
        if jam_ui and entry == "Style Jam Mode":
            style_key = str(session_state.get("improv_style_key") or "").strip()
            if style_key:
                return style_key
        src_preview = ""
        try:
            src_preview = str(get_sbi_preview_source(session_state) or "").strip()
        except Exception:
            src_preview = ""
        # Stored/default "Active song" follows Global Active Custom unless a
        # genuine nested leave-Custom currently holds SBI authority. Do not treat
        # leftover radio/persist Active (from a prior Catalog visit) as leave —
        # that path used the Catalog-only resolver and returned stale Shape Bm.
        follow_ga_custom = False
        try:
            follow_ga_custom = bool(sbi_active_should_follow_global_custom(session_state))
        except Exception:
            follow_ga_custom = False
        try:
            if src_preview == "Active song" and follow_ga_custom:
                src_preview = "Custom progression"
        except Exception:
            pass
        # Missions is listed in catalog surfaces for Motif/Harmony reclaim, but
        # Mission Practice Key must not use sbi_active_canonical (custom→Original).
        _sbi_surfaces_for_active = _SBI_CATALOG_SURFACES - {"Missions"}
        if (
            not follow_ga_custom
            and (
                (
                    (entry == "Song-Based Improvisation" or tab in _sbi_surfaces_for_active)
                    and src_preview in {"", "Active song"}
                    and entry not in {"Style Jam Mode", "Jam Session Generator"}
                    and tab != "Missions"
                )
                or (
                    tab in _sbi_surfaces_for_active
                    and src_preview == "Active song"
                )
            )
        ):
            token = _sbi_active_canonical_practice_key(session_state, fallback)
            if token:
                return token
        if entry not in {"Style Jam Mode", "Jam Session Generator"}:
            # Reuse the same "Active song" -> "Custom progression" normalization
            # applied above, rather than re-reading the raw unnormalized source.
            src = src_preview
            visit = str(session_state.get("_creative_visit_practice_key") or "").strip()
            visit_src = str(session_state.get("_creative_visit_source") or "").strip()
            catalog_visit = visit_src in {"missions", "sbi_active"}
            custom_is_ga = False
            try:
                from songs.music_source import custom_progression_is_active

                custom_is_ga = bool(custom_progression_is_active(session_state))
            except ImportError:
                custom_is_ga = False
            # Leftover SBI Custom preview must not steal Motif/Harmony after returning
            # to the globally active Catalog song (Perfect). Snapshot existence is not ownership.
            leftover_custom = False
            try:
                from practice_focus_creative import leftover_custom_must_not_own_creative

                leftover_custom = leftover_custom_must_not_own_creative(session_state)
            except ImportError:
                leftover_custom = False
            if (
                src == "Custom progression"
                and tab in {
                    "Phrase / Motif",
                    "Motif",
                    "Entry & Jam",
                    "Live Coach",
                    "Song-Aware Coaching",
                    "Harmony Map",
                    "Harmony",
                    "Deep Harmony",
                }
                and not leftover_custom
            ):
                custom_pk = str(resolve_sbi_custom_practice_key(session_state) or "").strip()
                if custom_pk:
                    session_state["_creative_visit_practice_key"] = custom_pk
                    session_state["_creative_visit_source"] = "sbi_custom"
                    return custom_pk
            # Same-source Creative navigation keeps the visit key. Missions itself
            # must still reclaim leftover generated keys from the song blob.
            if (
                visit
                and visit_src == "missions"
                and tab not in {"Missions"}
            ):
                return visit
            if not visit_src and visit and tab in {
                "Phrase / Motif",
                "Motif",
                "Harmony Map",
                "Harmony",
            }:
                session_state["_creative_visit_source"] = "missions"
                return visit
            if tab == "Missions":
                live_now = str(
                    session_state.get("concert_key") or session_state.get("display_key") or ""
                ).strip()
                if live_now:
                    session_state["_creative_visit_practice_key"] = live_now
                    session_state["_creative_visit_source"] = "missions"
            if (src != "Custom progression" or catalog_visit or not custom_is_ga) and tab in {
                "Phrase / Motif",
                "Motif",
                "Harmony Map",
                "Harmony",
                "Missions",
            }:
                try:
                    from songs.practice_key_state import (
                        get_practice_concert_key,
                        resolve_practice_source_pick,
                    )

                    pick = str(resolve_practice_source_pick(session_state) or "").strip()
                    saved = ""
                    if pick:
                        # Catalog and custom:: sticky both qualify on Missions.
                        saved = str(get_practice_concert_key(session_state, pick) or "").strip()
                    if saved:
                        visit_now = str(session_state.get("_creative_visit_practice_key") or "").strip()
                        visit_src_now = str(session_state.get("_creative_visit_source") or "").strip()
                        if visit_now and visit_src_now in {"missions", "sbi_active"}:
                            return visit_now
                        session_state["_creative_visit_practice_key"] = saved
                        session_state["_creative_visit_source"] = (
                            "missions" if tab == "Missions" else "sbi_active"
                        )
                        return saved
                except ImportError:
                    pass
    except ImportError:
        pass
    try:
        from creative_key_sync import user_sidebar_display_key_authoritative
        from music_workflow_pending_song_practice_key_edit import (
            overlay_destination_practice_key,
            peek_pending_song_practice_key_edit,
            pending_selected_practice_key_token,
        )
        from workflow_key_identity import normalize_user_practice_key_selection, resolve_song_practice_key_identity

        pending = ""
        raw_pending = peek_pending_song_practice_key_edit(session_state)
        if isinstance(raw_pending, dict):
            pending = str(raw_pending.get("selected_key_token") or "").strip()
        user_auth = user_sidebar_display_key_authoritative(session_state)
        if pending or user_auth:
            token = ""
            if user_auth:
                try:
                    import time as _time

                    commit = str(session_state.get("_pk_user_commit_token") or "").strip()
                    committed_at = float(session_state.get("_pk_user_commit_at") or 0.0)
                    if commit and committed_at and (_time.time() - committed_at) < 5.0:
                        token = commit
                except (TypeError, ValueError):
                    pass
            if not token:
                token = pending or str(pending_selected_practice_key_token(session_state) or "").strip()
            if not token:
                token = str(overlay_destination_practice_key(session_state) or "").strip()
            if not token and user_auth:
                token = str(
                    session_state.get("display_key")
                    or session_state.get("concert_key")
                    or session_state.get("_pending_display_key")
                    or ""
                ).strip()
            if token:
                ident = resolve_song_practice_key_identity(session_state)
                default_mode = str(ident.practice_mode if ident else "minor").strip().lower()
                if default_mode not in {"major", "minor"}:
                    default_mode = "minor"
                try:
                    from source_session_state import custom_sbi_owns_sidebar_practice_key, get_custom_session
                    from music_theory import split_key_center

                    if custom_sbi_owns_sidebar_practice_key(session_state):
                        custom = get_custom_session(session_state) or {}
                        home = str(custom.get("original_key") or "").strip()
                        if home:
                            _, home_mode = split_key_center(home)
                            if home_mode in {"major", "minor"}:
                                default_mode = home_mode
                except ImportError:
                    pass
                _t, _m, token = normalize_user_practice_key_selection(token, default_mode=default_mode)
                return token
    except ImportError:
        pass
    try:
        from music_workflow_song_practice import resolve_song_practice_key_token, song_practice_blob

        if song_practice_blob(session_state) is not None:
            pre_blob = str(resolve_song_practice_key_token(session_state) or "").strip()
            if pre_blob:
                live = str(
                    session_state.get("display_key") or session_state.get("concert_key") or ""
                ).strip()
                overlaid = _overlay_pending_practice_key(session_state, pre_blob)
                if overlaid != live or (live and pre_blob != live):
                    return overlaid
    except ImportError:
        pass
    try:
        from workflow_key_identity import resolve_practice_key_identity_for_ui

        ident = resolve_practice_key_identity_for_ui(session_state)
        if ident is not None:
            return _overlay_pending_practice_key(session_state, ident.practice_key_token)
    except ImportError:
        pass
    try:
        from creative_key_sync import entry_jam_practice_key_authority_active, resolve_creative_tab_practice_key_token

        if entry_jam_practice_key_authority_active(session_state):
            jam_tok = resolve_creative_tab_practice_key_token(session_state)
            if jam_tok:
                return jam_tok
    except ImportError:
        pass
    try:
        from music_workflow_song_practice import resolve_song_practice_key_token

        tok = resolve_song_practice_key_token(session_state)
        if tok:
            return _overlay_pending_practice_key(session_state, tok)
    except ImportError:
        pass
    try:
        from musical_context_authority import resolve_authoritative_practice_key
        from music_theory import key_center_token

        pk = resolve_authoritative_practice_key(session_state)
        return _overlay_pending_practice_key(
            session_state,
            key_center_token(pk.practice_tonic, pk.practice_mode),
        )
    except ImportError:
        return _overlay_pending_practice_key(
            session_state,
            str(session_state.get("display_key") or fallback or "C"),
        )


def _authoritative_concert_sections(
    session_state: dict,
    fallback: dict[str, list[str]],
) -> dict[str, list[str]]:
    try:
        from improvisation_motif import concert_song_sections_from_session

        concert = concert_song_sections_from_session(session_state)
        if concert:
            return concert
    except ImportError:
        pass
    return fallback if isinstance(fallback, dict) else {}


def _parent_practice_key_label(improv_ctx: ImprovSessionContext) -> str:
    return str(improv_ctx.display_key or improv_ctx.key_center or "C")


def _target_focus_chord(session_state: dict, chords: list[str]) -> str:
    if not chords:
        return ""
    cur, _idx = _selected_chord(session_state, chords)
    return str(cur or "")


def _coherent_improv_key_pair(session_state: dict, improv_ctx: ImprovSessionContext) -> tuple[str, str]:
    """Return (concert_practice_key, musician_facing_chart_key)."""
    fallback = str(improv_ctx.key_center or improv_ctx.display_key or "C")
    concert = _authoritative_practice_chart_key(session_state, fallback)
    try:
        from effective_practice_context import musician_facing_chart_key

        chart = musician_facing_chart_key(session_state, concert)
    except ImportError:
        chart = str(improv_ctx.display_key or concert)
    return concert, chart


def _player_facing_chord(session_state: dict, chord: str, *, concert_key: str) -> str:
    """Concert chord → Written/Shape display symbol. Empty in stays empty out."""
    src = str(chord or "").strip()
    if not src:
        return ""
    try:
        from effective_practice_context import musician_facing_chart_key, musician_facing_chord

        chart = musician_facing_chart_key(session_state, concert_key)
        return musician_facing_chord(src, concert_key=concert_key, chart_key=chart)
    except ImportError:
        return src


def _motif_notation_reference_key(improv_ctx: ImprovSessionContext, chord: str = "") -> str:
    if chord:
        try:
            from harmonic_spelling import harmonic_reference_for_chord

            return harmonic_reference_for_chord(
                chord,
                song_display_key=improv_ctx.display_key,
                song_key_center=improv_ctx.key_center,
            )
        except ImportError:
            pass
    return coaching_reference_key(
        key_center=improv_ctx.key_center,
        display_key=improv_ctx.display_key,
    )


_MOTIF_PITCH_PRESERVING_TRANSFORMS = frozenset(
    {"sequence_up", "sequence_down", "invert", "change_rhythm", "build_pattern"}
)


def _motif_display_text(motif: dict[str, Any]) -> str:
    """Prefer live notes[] — display string can lag after transforms.

    Bar lines mark the phrase's real measures when its rhythm is known. Pattern
    expansions without a known rhythm group each motif cell with a visual divider;
    pitches stay the same as ``notes[]``.
    """
    from phrase_measure_format import format_phrase_notes_by_measure, phrase_measure_groups

    notes = [str(n) for n in motif.get("notes") or []]
    if notes and phrase_measure_groups(motif, notes):
        return format_phrase_notes_by_measure(motif, notes)
    cells = motif.get("cells")
    if isinstance(cells, list) and len(cells) > 1:
        grouped = " | ".join(
            " – ".join(str(n) for n in cell) for cell in cells if cell
        )
        if grouped:
            return grouped
    notes = list(motif.get("notes") or [])
    if notes:
        return " – ".join(str(n) for n in notes)
    return str(motif.get("display") or "")


def _motif_theory_chord(chord: str) -> str:
    src = str(chord or "").strip()
    if not src:
        return ""
    try:
        from music_theory import normalize_chord_for_theory

        return str(normalize_chord_for_theory(src) or src).strip()
    except ImportError:
        return src


def _motif_needs_chord_retarget(
    session_state: dict,
    motif: dict[str, Any],
    *,
    gen_chord: str,
    concert_key: str,
    selected_concert_chord: str,
) -> bool:
    """True only when the stored motif targets a different harmonic chord than the selection."""
    if not gen_chord or not isinstance(motif, dict):
        return False
    if str(motif.get("last_transform") or "") in _MOTIF_PITCH_PRESERVING_TRANSFORMS:
        return False
    stored_chord = str(motif.get("chord") or "").strip()
    if not stored_chord:
        return True
    if stored_chord == gen_chord:
        return False
    stored_facing = (
        _player_facing_chord(session_state, stored_chord, concert_key=concert_key) if stored_chord else ""
    ) or stored_chord
    if stored_facing == gen_chord:
        return False
    sel = str(selected_concert_chord or "").strip()
    if sel:
        sel_facing = _player_facing_chord(session_state, sel, concert_key=concert_key) or sel
        stored_theory = _motif_theory_chord(stored_chord)
        if stored_theory and stored_theory == _motif_theory_chord(sel):
            return False
        if stored_theory and stored_theory == _motif_theory_chord(sel_facing):
            return False
        if stored_theory and stored_theory == _motif_theory_chord(gen_chord):
            return False
    return stored_facing != gen_chord and stored_chord != gen_chord


def _touch_creative_workspace(session_state: dict) -> None:
    try:
        from creative_workspace_persistence import mark_creative_workspace_dirty

        mark_creative_workspace_dirty(session_state)
    except ImportError:
        pass

from creative_mode_nav import render_creative_mode_nav
from studio_page_state import (
    CREATIVE_TOOL_ICONS,
    IMPROV_ENTRY_MODES,
    IMPROV_SONG_SOURCES,
    IMPROV_TAB_NAMES,
    apply_improv_song_source,
    creative_song_source_display_label,
    creative_tool_display_label,
    creative_tool_heading_markdown,
    flush_pending_improv_song_source,
    init_improvisation_state,
    resolve_improv_song_preview,
    resolve_improv_song_source,
    ensure_improv_entry_mode_restored,
    ensure_improv_intelligence_tab_restored,
    ensure_creative_widgets_from_backing_context,
)
from songs.picker_session import mark_improv_tab_user_touched
import jam_card_art as jam_art

# Bump when Missions tab layout/flow changes (visible in ?dev=1 route marker).
MISSIONS_UI_BUILD_ID = "phase2a-live-only-mix-v3"

# Read-only dispatch shadow (not a Streamlit widget key).
IMPROV_INTELLIGENCE_TAB_FOR_RENDER_KEY = "_improv_intelligence_tab_for_render"


def _improv_dev_mode(session_state: dict, st_module: Any | None = None) -> bool:
    try:
        from suite_workspace import is_developer_mode_enabled

        return bool(is_developer_mode_enabled(st=st_module))
    except ImportError:
        return bool(session_state.get("_dev_mode") or session_state.get("dev_mode"))


def _deploy_commit_short() -> str:
    try:
        from suite_deploy_marker import resolve_git_commit_short

        return str(resolve_git_commit_short() or "unknown")
    except ImportError:
        return "unknown"


def _render_missions_route_dev_marker(
    st_module: Any,
    session_state: dict,
    *,
    renderer: str,
    branch: str,
    extra: dict[str, Any] | None = None,
) -> None:
    if not _improv_dev_mode(session_state, st_module):
        return
    lab = str(session_state.get("creative_lab_analysis_mode") or "")
    tab = str(session_state.get("improv_intelligence_tab") or "")
    bits = extra or {}
    st_module.markdown(
        f"<p style='font-size:0.78rem;color:#7c3aed;margin:0 0 0.35rem 0;'>"
        f"<strong>DEV Missions route</strong> · renderer <code>{html.escape(renderer)}</code> · "
        f"module <code>improvisation_intelligence_ui</code> · "
        f"UI version <code>{html.escape(MISSIONS_UI_BUILD_ID)}</code> · "
        f"deploy <code>{html.escape(_deploy_commit_short())}</code> · "
        f"branch <code>{html.escape(branch)}</code> · "
        f"lab <code>{html.escape(lab)}</code> · tab <code>{html.escape(tab)}</code>"
        f"{(' · ' + html.escape(str(bits))) if bits else ''}"
        f"</p>",
        unsafe_allow_html=True,
    )


def _normalize_improv_tab_for_render(radio_value: Any) -> str:
    """Map radio return value to a valid tab name — read-only, no session writes."""
    tab = str(radio_value or IMPROV_TAB_NAMES[0]).strip()
    if tab in IMPROV_TAB_NAMES:
        return tab
    return IMPROV_TAB_NAMES[0]


def _consume_generated_progression_after_click(
    session_state: dict[str, Any],
    *,
    owner: str,
    st: Any | None = None,
) -> None:
    from music_workflow_pending_generated_progression import (
        consume_pending_generated_progression,
        peek_pending_generated_progression,
        queue_generated_progression_intent,
    )

    # The press's own request (queued by the button's on_click, with the form as shown) is normally consumed
    # before the widgets, in this same run. Nothing pending means it was: queueing a fresh one here generated the
    # jam a SECOND time, from session keys instead of the form, and replaced the first (user, 2026-11-27).
    if peek_pending_generated_progression(session_state) is None:
        return
    consume_pending_generated_progression(session_state, st=st)


def _queue_style_jam_generation_intent(session_state: dict[str, Any]) -> None:
    from music_workflow_pending_generated_progression import (
        queue_generated_progression_intent,
        snapshot_generation_form,
    )

    queue_generated_progression_intent(
        session_state, owner="style_jam", form=snapshot_generation_form(session_state, "style_jam")
    )


def _queue_jam_session_generation_intent(session_state: dict[str, Any]) -> None:
    from music_workflow_pending_generated_progression import queue_generated_progression_intent

    try:
        from guitar_capo import isolate_jam_from_catalog_guitar_shape

        isolate_jam_from_catalog_guitar_shape(session_state)
    except Exception:
        pass
    session_state["improv_entry_mode"] = "Jam Session Generator"
    jam = session_state.get("improv_jam_session")
    jam_key = str((jam or {}).get("key") if isinstance(jam, dict) else "") or ""
    pending = str(session_state.get("_pending_improv_jam_key") or "").strip()
    from music_workflow_pending_generated_progression import snapshot_generation_form

    form = snapshot_generation_form(session_state, "jam_session_generator")
    if not pending and not jam_key and not form.get("key"):
        session_state["_pending_improv_jam_key"] = "C"
    queue_generated_progression_intent(session_state, owner="jam_session_generator", form=form)


def _render_composition_melody_in_creative(st: Any, session_state: dict, practice_key: str) -> None:
    """Composed Melody expander in the Creative SBI view for Composition sources."""
    try:
        from composition_session_state import get_active_document
        from composition_songs_bridge import (
            composition_home_key,
            composition_section_lyrics_alignment,
            composition_section_melody_events,
        )
    except ImportError:
        return
    doc = get_active_document(session_state)
    if not doc:
        return
    melody_by_sec = composition_section_melody_events(doc)
    if not melody_by_sec:
        return
    alignment_by_sec = composition_section_lyrics_alignment(doc)
    original_key = composition_home_key(doc)
    instrument = str(session_state.get("instrument") or "")
    with st.expander(feature_label("composition_melody_creative", "Composed Melody"), expanded=False):
        try:
            from composition_melody_notation import build_section_score_model
            from composition_melody_projection import clef_for_instrument, project_melody_events

            clef = clef_for_instrument(instrument)
            for sec_label, events in melody_by_sec.items():
                if not events:
                    continue
                alignment = alignment_by_sec.get(sec_label)
                from instrument_transposition import chart_in_instrument_key, is_transposing_instrument

                _written = bool(is_transposing_instrument(instrument) and chart_in_instrument_key(session_state))
                projected, _key_shift, _inst_shift = project_melody_events(
                    events,
                    original_key=original_key,
                    practice_key=practice_key or original_key,
                    instrument=instrument,
                    session_state=session_state,
                    written=_written,
                )
                display_key = practice_key or original_key or "C"
                if _written and _inst_shift:
                    from instrument_transposition import written_key_for_instrument

                    display_key = written_key_for_instrument(display_key, instrument, session_state) or display_key
                # Chord symbols above the measures, in the same key the notes are shown in
                # (Practice Key, or the instrument's written key when charts are written).
                try:
                    from composition_songs_bridge import composition_playback_sections

                    _chords = list((composition_playback_sections(doc, display_key) or {}).get(sec_label) or [])
                except Exception:
                    _chords = []
                _gl = (doc.get("global") if isinstance(doc.get("global"), dict) else {}) or {}
                score = build_section_score_model(
                    events=projected,
                    chords=_chords,
                    key=display_key,
                    meter=str(_gl.get("time_signature") or "4/4"),
                    bpm=int(_gl.get("bpm") or session_state.get("bpm") or 120),
                    lyrics_alignment=alignment,
                    clef=clef,
                    title="",  # the section label above is the heading; no generic "Melody" title
                )
                abc_str = score.get("abc") or ""
                if abc_str:
                    st.markdown(f"**{sec_label}**")
                    # Render with the shared abcjs score component. (This used to import the whole
                    # app module and call render_abc(..., key=...), which has no ``key`` parameter:
                    # the TypeError fell through to raw ABC text, and the import re-ran the app and
                    # drew its brand emblem full-size inside the expander.)
                    try:
                        import streamlit.components.v1 as _components
                        from composition_melody_notation import render_abc_html

                        _components.html(render_abc_html(abc_str, height=240), height=240, scrolling=True)
                    except Exception:
                        st.caption("The score could not be drawn here; open Practice or Backing for the notation.")
        except Exception:
            st.caption("Melody notation is available in Practice and Backing views.")


def render_improvisation_intelligence_lab(
    st: Any,
    *,
    ctx: dict[str, Any],
    session_state: dict,
    chart_key: str,
    sections: dict[str, list[str]],
    song_data: dict,
    bpm: int,
    genre: str,
    is_custom: bool,
    on_open_backing: Callable[[], None] | None = None,
    on_open_practice: Callable[[], None] | None = None,
    on_open_analysis: Callable[[], None] | None = None,
    on_song_source_change: Callable[[str], None] | None = None,
    apply_style_to_playback: Callable[[], None] | None = None,
    on_go_song_selection: Callable[[], None] | None = None,
    on_go_custom_progression: Callable[[], None] | None = None,
) -> None:
    """Full Improvisation Intelligence workspace under Creative Lab."""
    from music_dev_route_baseline import render_route_baseline_caption, route_perf_begin, route_perf_end

    route_perf_begin(session_state, "creative.improv_intelligence", st_module=st)
    try:
        # MC3.1: Creative-only responsive layout (2-up button rows on phones, wrapping span card).
        from creative_responsive_css import creative_responsive_css

        st.markdown(creative_responsive_css(), unsafe_allow_html=True)
    except Exception:
        pass
    try:
        from music_route_gates import resolve_route_context

        resolve_route_context(session_state)
    except ImportError:
        pass
    from studio_page_persistence import ensure_creative_improv_initialized

    ensure_creative_improv_initialized(session_state, is_custom_active=is_custom)
    try:
        from music_workflow_activation import bootstrap_active_workflow_if_needed

        bootstrap_active_workflow_if_needed(session_state)
    except ImportError:
        pass
    flush_pending_improv_song_source(session_state)
    from creative_key_sync import flush_pending_creative_major_keys

    flush_pending_creative_major_keys(session_state)
    try:
        from sbi_active_catalog_practice_key import persist_sbi_active_sidebar_commit_before_render

        persist_sbi_active_sidebar_commit_before_render(session_state)
    except ImportError:
        pass
    try:
        from session_widget_safe import apply_pending_widget_hydrates

        apply_pending_widget_hydrates(session_state)
    except ImportError:
        pass
    try:
        from music_workflow_song_practice import maybe_rerun_owner_practice_key_hydrate

        maybe_rerun_owner_practice_key_hydrate(st, session_state)
    except ImportError:
        pass
    try:
        from sbi_active_catalog_practice_key import maybe_rerun_sbi_active_catalog_key_restore

        maybe_rerun_sbi_active_catalog_key_restore(st, session_state)
    except ImportError:
        pass
    ensure_creative_widgets_from_backing_context(session_state)
    ensure_improv_intelligence_tab_restored(session_state)
    _creative_tab = str(session_state.get("improv_intelligence_tab") or "Entry & Jam")
    if _improv_dev_mode(session_state, st) and _creative_tab in ("Entry & Jam", "Missions", "Metrics & AI"):
        try:
            from backing_musical_state import (
                render_backing_key_state_diagnostics,
                resolve_current_backing_musical_state,
            )

            _creative_musical = resolve_current_backing_musical_state(session_state)
            render_backing_key_state_diagnostics(st, session_state, _creative_musical)
        except Exception:
            pass

    instrument = str(ctx.get("instrument") or "Guitar")
    level = str(ctx.get("level") or "Intermediate")
    _sel = session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}
    _pick = str(session_state.get("active_catalog_pick_key") or "").strip()
    _sel_pk = str((_sel or {}).get("pick_key") or "").strip()
    if _sel and _pick and _sel_pk == _pick:
        song_title = str((_sel or {}).get("title") or session_state.get("song") or ctx.get("song") or "Song")
        artist = str((_sel or {}).get("artist") or ctx.get("artist") or "")
    else:
        song_title = str(session_state.get("song") or (_sel or {}).get("title") or ctx.get("song") or "Song")
        artist = str(ctx.get("artist") or (_sel or {}).get("artist") or "")
    # Custom Global Active: header must show Trial (etc.), not leftover selected_song Say.
    try:
        from songs.music_source import custom_progression_is_active
        from custom_progression_lab import CPL_ACTIVE_KEY

        if custom_progression_is_active(session_state):
            _cpl = session_state.get(CPL_ACTIVE_KEY)
            if isinstance(_cpl, dict):
                _custom_title = str(_cpl.get("name") or _cpl.get("title") or "").strip()
                if _custom_title:
                    song_title = _custom_title
                _custom_artist = str(_cpl.get("artist") or "").strip()
                _sel_is_catalog = bool(_sel_pk and not _sel_pk.startswith("custom::"))
                if _custom_artist:
                    artist = _custom_artist
                elif _sel_is_catalog:
                    # Drop leftover catalog artist (Say / Perfect) when CPL has none.
                    artist = str(session_state.get("artist") or "").strip()
    except ImportError:
        pass

    try:
        from app_ui import (
            inject_creative_studio_styles,
            render_creative_studio_panel_header,
        )
    except Exception:
        inject_creative_studio_styles = lambda _st: None  # type: ignore
        render_creative_studio_panel_header = lambda *_a, **_k: None  # type: ignore

    inject_creative_studio_styles(st)

    try:
        from sbi_active_catalog_practice_key import persist_sbi_active_sidebar_commit_before_render

        persist_sbi_active_sidebar_commit_before_render(session_state)
    except ImportError:
        pass
    concert_key = _authoritative_practice_chart_key(session_state, chart_key)
    try:
        from effective_practice_context import musician_facing_chart_key

        display_chart = musician_facing_chart_key(session_state, concert_key)
    except ImportError:
        display_chart = concert_key
    sections = _authoritative_concert_sections(session_state, sections)

    _section_order = list(song_data.get("section_order") or ctx.get("section_order") or list(sections.keys()))
    improv_ctx = ImprovSessionContext(
        song_title=song_title,
        artist=artist,
        key_center=concert_key,
        display_key=display_chart,
        instrument=instrument,
        level=level,
        focus=str(ctx.get("focus") or "Improvisation"),
        sections=sections,
        bpm=bpm,
        style_label=genre,
        progression_flat=flatten_sections(sections, section_names=_section_order or None),
        section_order=_section_order,
    )
    session_state[SPAN_SONG_STYLE_STATE_KEY] = _span_song_style(song_data, genre=genre, bpm=bpm, is_custom=is_custom)

    with st.container(key="creative_studio_panel", border=False):
        st.markdown('<div class="ui-creative-studio-shell">', unsafe_allow_html=True)
        try:
            render_creative_studio_panel_header(
                st,
                instrument=instrument,
                level=level,
                song_title=song_title,
            )
        except Exception:
            pass

        st.markdown('<div class="ui-creative-mode-segment">', unsafe_allow_html=True)
        try:
            from studio_nav_history import enforce_pending_creative_history_dest

            enforce_pending_creative_history_dest(session_state)
        except ImportError:
            pass
        def _on_improv_tab_change() -> None:
            prev_tab = str(session_state.get("creative_improv_intelligence_tab") or "").strip()
            prev_mode = str(session_state.get("improv_entry_mode") or "").strip()
            prev_dest = str(session_state.get("_history_live_creative_dest") or "").strip()
            mark_improv_tab_user_touched(session_state)
            try:
                from music_active_context import mark_intent as _ctx_intent

                _ctx_intent(session_state, "workflow_selected")
            except Exception:
                pass
            try:
                from studio_nav_history import record_creative_workspace_change

                record_creative_workspace_change(
                    session_state,
                    previous_tab=prev_tab,
                    previous_entry_mode=prev_mode,
                    previous_destination=prev_dest,
                )
            except ImportError:
                pass
            try:
                from music_workflow_creative_nav import sync_workflow_for_creative_tab

                sync_workflow_for_creative_tab(
                    session_state,
                    str(session_state.get("improv_intelligence_tab") or "").strip(),
                )
            except ImportError:
                pass
            # Explicit Entry & Jam / non-Mission tab outranks sealed Mission page owner (H5).
            tab_now = str(session_state.get("improv_intelligence_tab") or "").strip()
            session_state[IMPROV_INTELLIGENCE_TAB_FOR_RENDER_KEY] = tab_now
            if tab_now in {
                "Phrase / Motif",
                "Live Coach",
                "Song-Aware Coaching",
                "Harmony Map",
                "Deep Harmony",
                "Missions",
                "Metrics & AI",
            }:
                try:
                    from songs.music_source import SOURCE_CATALOG

                    session_state["_creative_visit_source"] = "sbi_active"
                    if str(session_state.get("active_music_source") or "").strip() == SOURCE_CATALOG:
                        session_state["_creative_visit_source"] = "catalog"
                except Exception:
                    session_state["_creative_visit_source"] = "catalog"
                # Jam may own Focus only while Entry & Jam is the live tool.
                if str(session_state.get("improv_entry_mode") or "").strip() in {
                    "Style Jam Mode",
                    "Jam Session Generator",
                }:
                    session_state["_pending_improv_entry_mode"] = "Song-Based Improvisation"
                    session_state["improv_entry_mode"] = "Song-Based Improvisation"
            if tab_now and tab_now != "Missions":
                try:
                    from backing_source_navigation import release_mission_creative_page_ownership

                    release_mission_creative_page_ownership(
                        session_state,
                        reason="creative_tab_leave_missions",
                        force_entry_jam_tab=(tab_now == "Entry & Jam"),
                    )
                except ImportError:
                    session_state.pop("improv_mission_backing_handoff", None)
                    session_state["_backing_released_specialized_context"] = True
            try:
                from studio_nav_history import sync_live_creative_history_dest

                sync_live_creative_history_dest(session_state)
            except ImportError:
                pass

        try:
            from widget_callback_diagnostics import log_widget_callback_registration

            log_widget_callback_registration(
                widget_key="improv_intelligence_tab",
                callback=_on_improv_tab_change,
            )
        except ImportError:
            pass

        active_tab = render_creative_mode_nav(
            st,
            session_state,
            options=list(IMPROV_TAB_NAMES),
            key="improv_intelligence_tab",
            format_func=creative_tool_display_label,
            on_change=_on_improv_tab_change,
        )
        _wf_tab_status = "skipped"
        try:
            from music_workflow_creative_nav import sync_workflow_for_creative_tab

            _wf_tab_status = sync_workflow_for_creative_tab(session_state, str(active_tab or "").strip())
        except ImportError:
            pass
        if _wf_tab_status == "queued":
            try:
                from music_app_rerun import request_app_rerun
                from music_workflow_creative_nav import (
                    creative_tab_workflow_rerun_fingerprint,
                    should_request_creative_tab_workflow_rerun,
                )

                if should_request_creative_tab_workflow_rerun(session_state, str(active_tab or "")):
                    fp = creative_tab_workflow_rerun_fingerprint(session_state, str(active_tab or ""))
                    request_app_rerun(
                        st,
                        session_state,
                        reason="creative_tab_workflow_queued",
                        stage="page_dispatch_creative_tab",
                        fingerprint=fp,
                    )
            except ImportError:
                st.rerun()
        try:
            from music_workflow_activation import activation_user_notice

            notice = activation_user_notice(session_state)
            if notice:
                st.warning(notice)
        except ImportError:
            pass
        st.markdown("</div>", unsafe_allow_html=True)

        try:
            from studio_nav_history import sync_live_creative_history_dest

            sync_live_creative_history_dest(session_state)
            session_state["_history_prev_entry_mode"] = str(
                session_state.get("improv_entry_mode") or ""
            ).strip()
        except ImportError:
            pass

        tab_for_render = _normalize_improv_tab_for_render(active_tab)
        session_state[IMPROV_INTELLIGENCE_TAB_FOR_RENDER_KEY] = tab_for_render

        if tab_for_render == "Entry & Jam":
            _tab_entry_modes(
                st,
                session_state=session_state,
                improv_ctx=improv_ctx,
                is_custom=is_custom,
                on_open_backing=on_open_backing,
                on_open_practice=on_open_practice,
                on_song_source_change=on_song_source_change,
                apply_style_to_playback=apply_style_to_playback,
                on_go_song_selection=on_go_song_selection,
                on_go_custom_progression=on_go_custom_progression,
            )
        elif tab_for_render == "Live Coach":
            _tab_live_coach(st, session_state=session_state, improv_ctx=improv_ctx)
        elif tab_for_render == "Phrase / Motif":
            _tab_motif(
                st,
                session_state=session_state,
                improv_ctx=improv_ctx,
                level=level,
                instrument=instrument,
                bpm=bpm,
            )
        elif tab_for_render == "Missions":
            _tab_missions(
                st,
                session_state=session_state,
                improv_ctx=improv_ctx,
                bpm=bpm,
                on_open_backing=on_open_backing,
                on_open_practice=on_open_practice,
                on_open_analysis=on_open_analysis,
            )
        elif tab_for_render == "Song-Aware Coaching":
            from song_coach_ui import render_song_aware_coaching_tab

            render_song_aware_coaching_tab(st, session_state=session_state, improv_ctx=improv_ctx)
        elif tab_for_render == "Harmony Map":
            _tab_harmony_map(st, session_state=session_state, improv_ctx=improv_ctx)
        elif tab_for_render == "Deep Harmony":
            _tab_deep_harmony(
                st,
                session_state=session_state,
                improv_ctx=improv_ctx,
                song_data=song_data,
                genre=genre,
            )
        elif tab_for_render == "Metrics & AI":
            _tab_metrics_ai(
                st,
                session_state=session_state,
                improv_ctx=improv_ctx,
                on_open_analysis=on_open_analysis,
            )

        route_perf_end(session_state, "creative.improv_intelligence", st_module=st)
        render_route_baseline_caption(st, session_state, route_id="creative.improv_intelligence")
        st.markdown("</div>", unsafe_allow_html=True)


def _tab_entry_modes(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    is_custom: bool,
    on_open_backing: Callable[[], None] | None,
    on_open_practice: Callable[[], None] | None,
    on_song_source_change: Callable[[str], None] | None,
    apply_style_to_playback: Callable[[], None] | None,
    on_go_song_selection: Callable[[], None] | None = None,
    on_go_custom_progression: Callable[[], None] | None = None,
) -> None:
    try:
        from app_ui import render_creative_song_context_card
    except Exception:
        render_creative_song_context_card = None  # type: ignore

    st.markdown(
        '<p class="ui-creative-section-label">Improvisation entry mode</p>',
        unsafe_allow_html=True,
    )
    _render_creative_practice_focus_caption(st, session_state)
    st.markdown('<div class="ui-creative-entry-segment">', unsafe_allow_html=True)

    def _on_entry_mode_change() -> None:
        prev_tab = str(
            session_state.get("improv_intelligence_tab")
            or session_state.get("creative_improv_intelligence_tab")
            or "Entry & Jam"
        ).strip()
        prev_dest = str(session_state.get("_history_live_creative_dest") or "").strip()
        prev_mode = str(session_state.get("_history_prev_entry_mode") or "").strip()
        if not prev_mode:
            if prev_dest.endswith("::SBI"):
                prev_mode = "Song-Based Improvisation"
            elif "Entry Mode" in prev_dest:
                prev_mode = "Jam Session Generator"
        try:
            from studio_nav_history import record_creative_workspace_change

            record_creative_workspace_change(
                session_state,
                previous_tab=prev_tab or "Entry & Jam",
                previous_entry_mode=prev_mode,
                previous_destination=prev_dest,
            )
        except ImportError:
            pass
        try:
            from creative_tab_tool_persistence import handle_user_creative_selector_change

            handle_user_creative_selector_change(session_state, "improv_entry_mode")
        except ImportError:
            mark_improv_tab_user_touched(session_state)
            try:
                from creative_session_state import sync_creative_session_before_persist

                sync_creative_session_before_persist(session_state)
            except ImportError:
                pass
        else:
            try:
                from creative_session_state import sync_creative_session_before_persist

                sync_creative_session_before_persist(session_state)
            except ImportError:
                pass
        try:
            from music_workflow_pending_activation import queue_workflow_activation_for_entry_mode

            queue_workflow_activation_for_entry_mode(session_state)
        except ImportError:
            pass
        if str(session_state.get("improv_entry_mode") or "").strip() == "Song-Based Improvisation":
            from creative_sbi_navigation import apply_song_based_entry

            apply_song_based_entry(session_state)  # release Mission ownership + Song-Based entry defaults
        try:
            from studio_nav_history import sync_live_creative_history_dest

            session_state["_history_prev_entry_mode"] = str(
                session_state.get("improv_entry_mode") or ""
            ).strip()
            sync_live_creative_history_dest(session_state)
        except ImportError:
            pass

    ensure_improv_entry_mode_restored(session_state)
    try:
        from creative_return_trace import snapshot_improv_selector_render_state, trace_improv_selector_restore

        trace_improv_selector_restore(
            session_state,
            "BEFORE_IMPROV_ENTRY_MODE_RADIO",
            before=snapshot_improv_selector_render_state(session_state),
        )
    except ImportError:
        pass
    # Selectable buttons like Entry & Jam / Phrase-Motif / Missions; same key, labels, icons
    # (three purple notes, saxophone, dice) and on_change as the radio it replaces.
    from segmented_selector import render_segmented_selector

    entry = render_segmented_selector(
        st,
        session_state,
        label="Improvisation entry mode",
        options=list(IMPROV_ENTRY_MODES),
        key="improv_entry_mode",
        format_func=creative_tool_display_label,
        on_change=_on_entry_mode_change,
    )
    try:
        from creative_return_trace import snapshot_improv_selector_render_state, trace_improv_selector_restore

        trace_improv_selector_restore(
            session_state,
            "AFTER_IMPROV_ENTRY_MODE_RADIO",
            after=snapshot_improv_selector_render_state(session_state),
            returned=str(entry or ""),
        )
    except ImportError:
        pass
    st.markdown("</div>", unsafe_allow_html=True)

    if entry == "Song-Based Improvisation":
        try:
            from song_improv_scope_authority import ensure_song_improv_scope_on_entry_mode

            ensure_song_improv_scope_on_entry_mode(session_state)
        except ImportError:
            pass
        def _sync_song_source() -> None:
            live = str(session_state.get("improv_song_source") or "Active song").strip() or "Active song"
            leftover_lag = False
            try:
                from source_session_state import (
                    SBI_FOLLOW_ACTIVE_AFTER_EXPLICIT_CATALOG_KEY,
                    SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY,
                    note_explicit_sbi_source_selection,
                    stamp_sbi_active_leave_intent,
                    _sbi_source_click_trace,
                )

                last = str(session_state.get("_last_improv_song_source") or "").strip()
                session_state["_sbi_radio_on_change_this_run"] = live
                leftover_lag = (
                    bool(session_state.get(SBI_FOLLOW_ACTIVE_AFTER_EXPLICIT_CATALOG_KEY))
                    and live in {"Custom progression", "Composition"}
                    and not session_state.get(SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY)
                    and last != "Active song"
                )
                # on_change only fires on a user click. Remount leftovers never
                # invoke this callback, so leftover_lag must not skip owner switch.
                if live in {"Custom progression", "Composition"}:
                    note_explicit_sbi_source_selection(session_state, live)
                elif live == "Active song":
                    try:
                        from sbi_gc_lifecycle_trace import emit_sbi_gc

                        emit_sbi_gc(session_state, "radio_on_change:active:before_stamp")
                    except Exception:
                        pass
                    stamp_sbi_active_leave_intent(session_state)
                    try:
                        from sbi_gc_lifecycle_trace import emit_sbi_gc

                        emit_sbi_gc(session_state, "radio_on_change:active:after_stamp")
                    except Exception:
                        pass
                _sbi_source_click_trace(
                    session_state,
                    "radio_on_change",
                    clicked=live,
                    leftover_lag=leftover_lag,
                    intent=live == "Active song",
                )
            except ImportError:
                leftover_lag = False
                if live in {"Custom progression", "Composition"}:
                    session_state["_pending_improv_song_source"] = live
                    session_state.pop("_sbi_follow_active_after_explicit_catalog", None)
                elif live == "Active song":
                    session_state["_sbi_radio_on_change_this_run"] = live
                    session_state["_sbi_active_leave_intent"] = True
                    session_state["_pending_improv_song_source"] = live
            if on_song_source_change:
                on_song_source_change(live)
            if live == "Active song":
                try:
                    from music_persistent_state import force_save_music_state

                    force_save_music_state(st, reason="sbi_active_leave")
                except Exception:
                    session_state["_sbi_active_leave_force_save"] = True
                if not session_state.get("_sbi_active_leave_restore_rerun"):
                    session_state["_sbi_active_leave_restore_rerun"] = True
                    st.rerun()

        st.markdown('<p class="ui-creative-section-label">Song source</p>', unsafe_allow_html=True)
        with st.container(key="creative_song_source_panel", border=False):
            st.markdown('<div class="ui-creative-source-panel">', unsafe_allow_html=True)
            # The global owner decides which Creative-local sources may be
            # previewed, and the seed must hold improv_song_source to one of
            # them before the radio instantiates.
            _source_options = list(IMPROV_SONG_SOURCES)
            try:
                from source_session_state import (
                    creative_source_options_for_global_owner,
                    seed_creative_song_source_before_render,
                )

                seed_creative_song_source_before_render(session_state)
                _allowed = list(creative_source_options_for_global_owner(session_state))
                if _allowed:
                    _source_options = _allowed
            except ImportError:
                try:
                    from source_session_state import seed_sbi_custom_radio_before_render

                    seed_sbi_custom_radio_before_render(session_state)
                except ImportError:
                    pass
            source = st.radio(
                "Song source",
                _source_options,
                horizontal=True,
                key="improv_song_source",
                format_func=creative_song_source_display_label,
                on_change=_sync_song_source,
                label_visibility="collapsed",
            )
            if (
                bool(session_state.get("_restore_sbi_custom_source"))
                and str(source or "") == "Active song"
                and not session_state.get("_sbi_custom_radio_restore_rerun")
            ):
                genuine_active = False
                try:
                    from source_session_state import genuine_sbi_active_leave

                    genuine_active = genuine_sbi_active_leave(session_state)
                except ImportError:
                    genuine_active = (
                        str(session_state.get("_sbi_radio_on_change_this_run") or "").strip()
                        == "Active song"
                    )
                if genuine_active:
                    session_state.pop("_restore_sbi_custom_source", None)
                    if not session_state.get("_sbi_active_leave_restore_rerun"):
                        session_state["_sbi_active_leave_restore_rerun"] = True
                        st.rerun()
                else:
                    session_state["_sbi_custom_radio_restore_rerun"] = True
                    try:
                        session_state.pop("improv_song_source", None)
                        session_state["improv_song_source"] = "Custom progression"
                    except Exception:
                        pass
                    st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        # Keep persisted SBI preview aligned with the live radio. DOM clicks can
        # commit improv_song_source without on_change, leaving sbi_preview_source
        # on Custom while Active is selected — Trial title + Shape chords.
        try:
            from source_session_state import (
                SBI_FOLLOW_ACTIVE_AFTER_EXPLICIT_CATALOG_KEY,
                SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY,
                apply_sbi_radio_live_against_restore_stamp,
                clear_sbi_custom_sidebar_overlay_if_needed,
                clear_sbi_follow_active_after_explicit_catalog,
                get_sbi_preview_source,
                set_sbi_preview_source,
                _sbi_source_click_trace,
            )

            live_src = str(source or "Active song").strip() or "Active song"
            last_src = str(session_state.get("_last_improv_song_source") or "").strip()
            leftover_a = (
                bool(session_state.get(SBI_FOLLOW_ACTIVE_AFTER_EXPLICIT_CATALOG_KEY))
                and not session_state.get("_restore_sbi_custom_source")
                and not session_state.get(SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY)
                and last_src != "Active song"
                and live_src in {"Custom progression", "Composition"}
                and str(session_state.get("_explicit_sbi_source_click") or "").strip()
                not in {"Custom progression", "Composition"}
            )
            preview_src = get_sbi_preview_source(session_state)
            pending_custom = str(
                session_state.get("PENDING_IMPROV_SONG_SOURCE")
                or session_state.get("_pending_improv_song_source")
                or ""
            ).strip() == "Custom progression"
            restore_custom = bool(session_state.get("_restore_sbi_custom_source"))
            hydrated = bool(session_state.get("_sbi_song_source_hydrated"))
            won = live_src
            if leftover_a:
                _sbi_source_click_trace(
                    session_state,
                    "after_sbi_source_radio",
                    live_src=live_src,
                    leftover_lag=True,
                )
            else:
                won = apply_sbi_radio_live_against_restore_stamp(session_state, live_src)
            if leftover_a:
                pass
            elif won != live_src:
                try:
                    from session_widget_safe import safe_session_assign

                    safe_session_assign(
                        session_state,
                        "improv_song_source",
                        won,
                        widget_safe=True,
                    )
                except ImportError:
                    session_state["improv_song_source"] = won
                source = won
                live_src = won
            elif live_src != "Composition" and preview_src == "Composition" and not hydrated:
                try:
                    from session_widget_safe import safe_session_assign

                    safe_session_assign(
                        session_state,
                        "improv_song_source",
                        "Composition",
                        widget_safe=True,
                    )
                except ImportError:
                    session_state["improv_song_source"] = "Composition"
                source = "Composition"
                live_src = "Composition"
            genuine_custom_from_active = (
                live_src == "Custom progression"
                and (
                    last_src == "Active song"
                    or bool(session_state.get(SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY))
                )
            )
            persisted_active = False
            try:
                from source_session_state import (
                    genuine_sbi_custom_click,
                    stored_sbi_preview_source,
                )

                stored_now = stored_sbi_preview_source(session_state) or preview_src
                persisted_active = (
                    stored_now == "Active song"
                    and last_src == "Active song"
                    and not restore_custom
                    and not genuine_sbi_custom_click(session_state)
                )
            except ImportError:
                persisted_active = (
                    preview_src == "Active song"
                    and not restore_custom
                    and str(session_state.get("_explicit_sbi_source_click") or "").strip()
                    not in {"Custom progression", "Composition"}
                )
            if leftover_a and not genuine_custom_from_active:
                pass
            elif persisted_active and live_src in {"Custom progression", "Composition"}:
                session_state[SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY] = True
                session_state["_sbi_preview_write_via"] = "after_sbi_source_radio_keep_active"
                set_sbi_preview_source(session_state, "Active song")
                try:
                    from session_widget_safe import safe_session_assign

                    safe_session_assign(
                        session_state,
                        "improv_song_source",
                        "Active song",
                        widget_safe=True,
                    )
                except ImportError:
                    session_state["improv_song_source"] = "Active song"
                source = "Active song"
                live_src = "Active song"
            elif live_src in {"Custom progression", "Composition"}:
                clear_sbi_follow_active_after_explicit_catalog(session_state)
                session_state[SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY] = True
                _sbi_source_click_trace(
                    session_state,
                    "after_sbi_source_radio",
                    live_src=live_src,
                    restore_custom=bool(session_state.get("_restore_sbi_custom_source")),
                )
                set_sbi_preview_source(session_state, live_src)
            elif live_src == "Active song":
                stored_preview = ""
                try:
                    from source_session_state import stored_sbi_preview_source

                    stored_preview = stored_sbi_preview_source(session_state)
                except ImportError:
                    stored_preview = str(session_state.get("sbi_preview_source") or "").strip()
                seen_already = bool(session_state.get(SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY))
                genuine_active_click = False
                try:
                    from source_session_state import genuine_sbi_active_leave

                    genuine_active_click = genuine_sbi_active_leave(session_state)
                except ImportError:
                    genuine_active_click = (
                        str(session_state.get("_sbi_radio_on_change_this_run") or "").strip()
                        == "Active song"
                    )
                if stored_preview in {"Custom progression", "Composition"} and not genuine_active_click:
                    # Remounted Active default, including after a Custom PK rerun
                    # where widget-seen is already True. Do not be the first write
                    # that changes a persisted Custom/Composition preview to Active.
                    session_state["_sbi_preview_write_via"] = "after_sbi_source_radio_remount_keep"
                    set_sbi_preview_source(session_state, stored_preview)
                    try:
                        from session_widget_safe import safe_session_assign

                        safe_session_assign(
                            session_state,
                            "improv_song_source",
                            stored_preview,
                            widget_safe=True,
                        )
                    except ImportError:
                        session_state["improv_song_source"] = stored_preview
                    source = stored_preview
                    live_src = stored_preview
                else:
                    session_state.pop("_explicit_sbi_source_click", None)
                    session_state[SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY] = True
                    _sbi_source_click_trace(
                        session_state,
                        "after_sbi_source_radio",
                        live_src=live_src,
                        restore_custom=bool(session_state.get("_restore_sbi_custom_source")),
                    )
                    session_state["_sbi_preview_write_via"] = "after_sbi_source_radio_active"
                    set_sbi_preview_source(session_state, live_src)
                    try:
                        from source_session_state import (
                            clear_restore_sbi_custom_source,
                            consume_sbi_active_leave_intent,
                            restore_sbi_active_catalog_identity_before_widgets,
                        )

                        clear_restore_sbi_custom_source(session_state)
                        restore_sbi_active_catalog_identity_before_widgets(session_state)
                        try:
                            from music_persistent_state import force_save_music_state

                            force_save_music_state(st, reason="sbi_active_leave")
                        except Exception:
                            session_state["_sbi_active_leave_force_save"] = True
                        consume_sbi_active_leave_intent(session_state)
                        session_state.pop("_sbi_active_leave_force_save", None)
                    except ImportError:
                        session_state.pop("_restore_sbi_custom_source", None)
                        session_state.pop("_sbi_active_leave_intent", None)
                        session_state.pop("_sbi_active_leave_restore_rerun", None)
                    clear_sbi_custom_sidebar_overlay_if_needed(session_state)
            else:
                _sbi_source_click_trace(
                    session_state,
                    "after_sbi_source_radio",
                    live_src=live_src,
                    restore_custom=bool(session_state.get("_restore_sbi_custom_source")),
                )
                set_sbi_preview_source(session_state, live_src)
                if live_src == "Composition":
                    session_state.pop("_restore_sbi_custom_source", None)
        except ImportError:
            session_state["_sbi_preview_write_via"] = "after_sbi_source_radio_import_fallback"
            try:
                from source_session_state import set_sbi_preview_source as _set_preview

                _set_preview(session_state, str(source or "Active song"))
            except ImportError:
                session_state["sbi_preview_source"] = str(source or "Active song")
        session_state.pop("_sbi_radio_on_change_this_run", None)

        song_preview = resolve_improv_song_preview(session_state)
        try:
            from sbi_gc_lifecycle_trace import emit_sbi_gc

            emit_sbi_gc(
                session_state,
                "sbi_card:preview",
                preview_source=str(song_preview.get("source") or source or ""),
                preview_title=str(song_preview.get("title") or ""),
                preview_orig=str(song_preview.get("original_key") or ""),
                preview_dk=str(song_preview.get("display_key") or ""),
                preview_pick=str(song_preview.get("pick_key") or ""),
                radio_source=str(source or ""),
            )
        except Exception:
            pass
        preview_sections = dict(song_preview.get("sections") or {})
        if source == "Custom progression":
            pass  # preview_sections already from custom_session bucket
        elif source == "Composition":
            # The Composition's own progression at its own Practice Key -- never
            # the Active song's or Custom's material.
            preview_sections = (
                dict(song_preview.get("sections") or {})
                if song_preview.get("available")
                else {}
            )
        elif source == "Active song":
            try:
                from sbi_active_catalog_practice_key import persist_sbi_active_sidebar_commit_before_render

                persist_sbi_active_sidebar_commit_before_render(session_state)
            except ImportError:
                pass
            _reclaim_sbi_active_catalog_keys(
                session_state,
                _sbi_active_canonical_practice_key(
                    session_state,
                    str(song_preview.get("display_key") or improv_ctx.display_key or "C"),
                ),
            )
            try:
                from sbi_active_catalog_practice_key import maybe_rerun_sbi_active_catalog_key_restore

                maybe_rerun_sbi_active_catalog_key_restore(st, session_state)
            except ImportError:
                pass
            preview_sections = _authoritative_concert_sections(
                session_state,
                preview_sections or improv_ctx.sections,
            )
            if not preview_sections and not is_custom:
                preview_sections = improv_ctx.sections
        elif not preview_sections:
            preview_sections = improv_ctx.sections

        if source == "Active song":
            flat_preview = [c for chs in preview_sections.values() for c in chs if str(c).strip()]
            chord_count = len(flat_preview) if flat_preview else len(improv_ctx.progression_flat)
            fallback = str(song_preview.get("display_key") or improv_ctx.display_key or "C")
            practice_key = _authoritative_practice_chart_key(session_state, fallback)
            try:
                from sbi_active_catalog_practice_key import (
                    collect_sbi_active_render_trace,
                    emit_sbi_active_render_trace_html,
                )

                _sbi_trace = collect_sbi_active_render_trace(
                    session_state,
                    fallback=fallback,
                    card_key=practice_key,
                    caption_key=practice_key,
                )
                emit_sbi_active_render_trace_html(st, _sbi_trace)
            except ImportError:
                pass
            if render_creative_song_context_card:
                try:
                    from sbi_gc_lifecycle_trace import emit_sbi_gc

                    emit_sbi_gc(
                        session_state,
                        "sbi_card:active_render",
                        card_title=str(song_preview.get("title") or improv_ctx.song_title),
                        card_dk=str(practice_key or ""),
                        preview_orig=str(song_preview.get("original_key") or ""),
                        preview_dk=str(song_preview.get("display_key") or ""),
                    )
                except Exception:
                    pass
                render_creative_song_context_card(
                    st,
                    title=str(song_preview.get("title") or improv_ctx.song_title),
                    artist=str(song_preview.get("artist") or improv_ctx.artist),
                    display_key=practice_key,
                    chord_count=chord_count,
                    source_label="Active song · Song Selection",
                )
            st.markdown(
                '<p class="ui-creative-progression-preview">Uses the song selected in '
                "<strong>Song Selection</strong> (global studio source).</p>",
                unsafe_allow_html=True,
            )
            if on_go_song_selection:
                _nav1, _nav2, _ = st.columns([1.1, 1.1, 2.8])
                with _nav1:
                    st.markdown('<div class="ui-creative-quick-actions">', unsafe_allow_html=True)
                    if st.button("🎼 Songs", key="improv_go_picker", type="secondary"):
                        on_go_song_selection()
                    st.markdown("</div>", unsafe_allow_html=True)
        elif source == "Composition" and song_preview.get("available"):
            flat_comp = [c for chs in preview_sections.values() for c in chs if str(c).strip()]
            if render_creative_song_context_card:
                render_creative_song_context_card(
                    st,
                    title=str(song_preview.get("title") or "Composition"),
                    artist=str(song_preview.get("artist") or "Composition"),
                    display_key=str(
                        song_preview.get("display_key") or song_preview.get("original_key") or ""
                    ),
                    chord_count=len(flat_comp),
                    source_label="Composition",
                )
            try:
                from source_session_state import global_music_source_owner

                _comp_is_global = global_music_source_owner(session_state) == "composition"
            except Exception:
                _comp_is_global = False
            if not _comp_is_global:
                st.markdown(
                    '<p class="ui-creative-progression-preview">Preview only — your active song '
                    "stays unchanged until you make your composition active on the Songs page.</p>",
                    unsafe_allow_html=True,
                )
        elif source == "Composition":
            try:
                from source_session_state import COMPOSITION_SBI_UNAVAILABLE_MESSAGE

                unavailable_msg = str(
                    song_preview.get("unavailable_reason") or COMPOSITION_SBI_UNAVAILABLE_MESSAGE
                )
            except ImportError:
                unavailable_msg = "Composition is not available as an SBI source yet."
            if render_creative_song_context_card:
                render_creative_song_context_card(
                    st,
                    title=str(song_preview.get("title") or "No composition source yet"),
                    artist="",
                    display_key="",
                    chord_count=0,
                    source_label="Composition",
                )
            st.info(unavailable_msg)
        else:
            custom_sections = song_preview.get("sections") or {}
            flat_custom = [c for chs in custom_sections.values() for c in chs if str(c).strip()]
            if render_creative_song_context_card:
                render_creative_song_context_card(
                    st,
                    title=str(song_preview.get("title") or "Custom Progression"),
                    artist=str(song_preview.get("artist") or "Custom"),
                    display_key=str(song_preview.get("display_key") or "C"),
                    chord_count=len(flat_custom),
                    source_label="Custom progression",
                    variant="custom",
                )
            if not is_custom and source == "Custom progression":
                st.markdown(
                    '<p class="ui-creative-progression-preview">Preview only — your catalog active song '
                    "stays unchanged until you make your custom song active on the Songs page.</p>",
                    unsafe_allow_html=True,
                )
            if on_go_custom_progression:
                _nav1, _ = st.columns([1.2, 3.8])
                with _nav1:
                    st.markdown('<div class="ui-creative-quick-actions">', unsafe_allow_html=True)
                    # Not a bare "Custom" label — that collided with top-level Custom nav.
                    if st.button(feature_label("custom", "Open Custom Lab"), key="improv_go_custom", type="secondary"):
                        on_go_custom_progression()
                    st.markdown("</div>", unsafe_allow_html=True)

        if preview_sections:
            if source in {"Custom progression", "Composition"}:
                practice_key = str(
                    song_preview.get("display_key") or song_preview.get("original_key") or "C"
                ).strip() or "C"
            else:
                fallback = str(song_preview.get("display_key") or improv_ctx.display_key or "C")
                practice_key = _authoritative_practice_chart_key(session_state, fallback)
                try:
                    from sbi_active_catalog_practice_key import collect_sbi_active_render_trace

                    collect_sbi_active_render_trace(
                        session_state,
                        fallback=fallback,
                        card_key=str((session_state.get("_sbi_card_render_trace") or {}).get("card_key") or ""),
                        caption_key=practice_key,
                    )
                except ImportError:
                    pass
            render_creative_progression_block(
                st,
                session_state,
                preview_sections,
                concert_key=practice_key,
            )

        if source == "Composition" and song_preview.get("available"):
            _render_composition_melody_in_creative(st, session_state, practice_key)

        # SBI Active / Custom / Composition: Backing Jam only. Never Send to Practice.
        _render_open_practice_backing_row(
            st,
            on_open_backing=on_open_backing,
            on_open_practice=None,
            workflow="sbi",
        )

    elif entry == "Style Jam Mode":
        try:
            from music_workflow_pending_generated_key_edit import (
                PENDING_GENERATED_KEY_EDIT_LAST_DIAG_KEY,
                PENDING_GENERATED_KEY_EDIT_USER_MESSAGE_KEY,
            )

            _gen_key_msg = str(session_state.get(PENDING_GENERATED_KEY_EDIT_USER_MESSAGE_KEY) or "").strip()
            if _gen_key_msg:
                st.warning(_gen_key_msg)
            _diag = session_state.get(PENDING_GENERATED_KEY_EDIT_LAST_DIAG_KEY)
            if isinstance(_diag, dict) and _diag.get("failed_predicate"):
                st.caption(f"Key change diagnostic: {_diag.get('failed_predicate')}")
        except ImportError:
            pass
        try:
            # Drawn again after another mode: start from Style Jam's own record, never a first option.
            from jam_control_ownership import seed_jam_controls_before_mount

            seed_jam_controls_before_mount(session_state, "style_jam")
        except ImportError:
            pass
        # The form is the NEXT jam (user, 2026-11-28 "Freeze all"): its controls have their own keys, starting from
        # the existing jam's settings; the jam keeps its own until Generate makes a new one.
        from jam_generation_form import FORM_KEYS as _FORM_KEYS, on_generation_form_change, seed_generation_form

        seed_generation_form(session_state, "style_jam")
        _sjf = _FORM_KEYS["style_jam"]
        # The Style Jam card (jam_card_art): a light-blue identity around the same widgets.
        _style_jam_card = st.container(key=jam_art.STYLE_JAM_CARD)
        with _style_jam_card:
            st.markdown(jam_art.jam_cards_css(), unsafe_allow_html=True)
            st.markdown(
                jam_art.hero_html(
                    "style_jam",
                    kicker="Backing band builder",
                    title=creative_tool_display_label("Style Jam Mode"),
                    line=(
                        "Pick a style, key and feel. The band plays you a fresh progression "
                        "to improvise over, ready to open in Backing."
                    ),
                    chips=(
                        # Only a value the Style control can show (a Song-Based "Song Default" seed is not one).
                        ("Style", jam_art.shown_option(session_state.get(_sjf["style"]), STYLE_JAM_STYLES)),
                        ("Tempo", f"{session_state.get(_sjf['bpm'], 110)} BPM"),
                    ),
                ),
                unsafe_allow_html=True,
            )
            _render_creative_practice_focus_caption(st, session_state)
            st.markdown(jam_art.step_html(1, "Set up the band's sound"), unsafe_allow_html=True)
        with _style_jam_card, st.container(key="improv_style_jam_controls"):
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown(jam_art.group_label_html("\U0001F3BC", "Style & key"), unsafe_allow_html=True)
                st.selectbox(
                    "Style",
                    list(STYLE_JAM_STYLES),
                    key=_sjf["style"],
                    persist_state="session",
                    on_change=on_generation_form_change,
                )
                try:
                    from creative_key_sync import seed_style_concert_widget_before_mount

                    seed_style_concert_widget_before_mount(session_state)  # a never-keyed jam shows the key it plays in
                except ImportError:
                    pass
                seed_generation_form(session_state, "style_jam")
                try:
                    from music_theory import display_key_label

                    _style_key_opts = creative_complete_concert_key_options(
                        session_state,
                        selected=str(session_state.get(_sjf["key"]) or session_state.get("improv_style_key") or "C"),
                    )
                except Exception:
                    _style_key_opts = list(CREATIVE_MAJOR_KEY_OPTIONS)
                    display_key_label = lambda k: k  # type: ignore
                st.selectbox(
                    "Concert Key",
                    _style_key_opts,
                    key=_sjf["key"],
                    persist_state="session",
                    format_func=display_key_label,
                    on_change=on_generation_form_change,
                )
                try:
                    from jam_control_ownership import note_controls_mounted

                    note_controls_mounted(session_state, "style_jam")
                except ImportError:
                    session_state["_improv_style_key_mounted_this_run"] = True
            with c2:
                st.markdown(jam_art.group_label_html("\U0001F39A\ufe0f", "Feel"), unsafe_allow_html=True)
                st.selectbox(
                    "Difficulty",
                    list(DIFFICULTY_LEVELS),
                    key=_sjf["level"],
                    persist_state="session",
                    format_func=level_label,
                    on_change=on_generation_form_change,
                )
                st.selectbox(
                    "Mood",
                    list(MOOD_OPTIONS),
                    key=_sjf["mood"],
                    persist_state="session",
                    on_change=on_generation_form_change,
                )
            with c3:
                st.markdown(jam_art.group_label_html("\U0001F941", "Groove"), unsafe_allow_html=True)
                st.slider(
                    "Tempo (BPM)",
                    60,
                    200,
                    key=_sjf["bpm"],
                    persist_state="session",
                    step=1,
                    on_change=on_generation_form_change,
                )
                st.selectbox(
                    "Groove intensity",
                    list(GROOVE_INTENSITY),
                    key=_sjf["intensity"],
                    persist_state="session",
                    on_change=on_generation_form_change,
                )
                _render_style_jam_horn_section(st, session_state, _sjf)

        with _style_jam_card:
            st.markdown(jam_art.step_html(2, "Describe it (optional) and generate"), unsafe_allow_html=True)
        with _style_jam_card, st.container(key=jam_art.STYLE_JAM_ACTIONS):
            _sj_prompt_col, _sj_gen_col = st.columns([3, 1.3], vertical_alignment="bottom")
            with _sj_prompt_col:
                prompt = st.text_input(
                    "Describe your jam (optional)",
                    placeholder="e.g. medium jazz-funk progression in D minor",
                    key="improv_style_prompt",
                )
            with _sj_gen_col:
                _style_jam_gen_clicked = st.button(
                    "Generate progression",
                    type="primary",
                    key="improv_gen_style",
                    on_click=_queue_style_jam_generation_intent,
                    args=(session_state,),
                )
        if _style_jam_gen_clicked:
            _consume_generated_progression_after_click(
                session_state, owner="style_jam", st=st
            )
            st.rerun()

        gen = session_state.get("improv_generated_sections")
        if gen and not is_style_jam_section_map(gen):
            # Another source's chords in Style Jam's slot (saved before the Composition-song restore fix) are not
            # this Style Jam's generated jam: not shown under its heading, not opened in Backing. Left as stored.
            gen = None
        if gen:
            from music_workflow_pending_generated_progression import STYLE_JAM_GENERATED_SETTINGS_KEY as _SJG

            _sj_gen = session_state.get(_SJG) if isinstance(session_state.get(_SJG), dict) else {}
            _style_label = str(_sj_gen.get("style") or session_state.get("improv_style") or "Style jam")
            _key_token = str(_sj_gen.get("key") or session_state.get("improv_style_key") or "C")
            try:
                from music_theory import display_key_label

                _key_label = display_key_label(_key_token)
            except ImportError:
                _key_label = _key_token
            # What was generated: Style Jam's own sections only (never the active song's chords).
            _style_summary = jam_art.style_jam_summary(
                gen,
                style=_style_label,
                key_label=_key_label,
                mood=str(_sj_gen.get("mood") if _sj_gen else (session_state.get("improv_mood") or "")),
                difficulty=str(_sj_gen.get("level") if _sj_gen else (session_state.get("improv_difficulty") or "")),
                groove=str(_sj_gen.get("intensity") if _sj_gen else (session_state.get("improv_groove") or "")),
                bpm=int((_sj_gen.get("bpm") if _sj_gen else None) or session_state.get("improv_style_bpm", 110)),
            )
            _sj_changed = jam_art.settings_changed_note(_sj_gen, session_state, "style_jam")
            with _style_jam_card, st.container(key=jam_art.STYLE_JAM_RESULT):
                st.markdown(
                    jam_art.result_head_html(
                        kicker="Your generated progression",
                        title=_style_summary["title"],
                        line=_style_summary["line"],
                        sections=gen,
                    ),
                    unsafe_allow_html=True,
                )
                if _sj_changed:
                    st.caption(_sj_changed)
                # One progression per section, in the chords the musician plays (concert / written / guitar
                # shapes); the key once, above the sections (jam_notation, user 2026-11-28).
                from jam_notation import concert_reference_html, jam_notation, key_summary_html

                _nota = jam_notation(session_state, gen)
                st.markdown(key_summary_html(_nota), unsafe_allow_html=True)
                for _sec_i, (sec, chs) in enumerate(gen.items()):
                    with st.container(key=f"{jam_art.STYLE_JAM_SECTION_PREFIX}{_sec_i}"):
                        st.markdown(
                            jam_art.section_head_html(sec, _nota["main"].get(sec, chs), _sec_i, label=_nota["label"],
                                                      reference_html=concert_reference_html(_nota, sec)),
                            unsafe_allow_html=True,
                        )
                if apply_style_to_playback:
                    apply_style_to_playback()
                _render_open_practice_backing_row(
                    st,
                    on_open_backing=on_open_backing,
                    on_open_practice=on_open_practice,
                    workflow="jam",
                )

    else:
        try:
            from music_workflow_pending_generated_key_edit import (
                PENDING_GENERATED_KEY_EDIT_LAST_DIAG_KEY,
                PENDING_GENERATED_KEY_EDIT_USER_MESSAGE_KEY,
            )

            _gen_key_msg = str(session_state.get(PENDING_GENERATED_KEY_EDIT_USER_MESSAGE_KEY) or "").strip()
            if _gen_key_msg:
                st.warning(_gen_key_msg)
            _diag = session_state.get(PENDING_GENERATED_KEY_EDIT_LAST_DIAG_KEY)
            if isinstance(_diag, dict) and _diag.get("failed_predicate"):
                st.caption(f"Key change diagnostic: {_diag.get('failed_predicate')}")
        except ImportError:
            pass
        from jam_control_ownership import jam_ensembles, seed_jam_controls_before_mount

        # Drawn again after another mode: start from the Generator's own record, never a first option.
        seed_jam_controls_before_mount(session_state, "jam_session_generator")
        # The form is the NEXT jam (user, 2026-11-28 "Freeze all"); see the Style Jam form above.
        from jam_generation_form import FORM_KEYS as _FORM_KEYS, on_generation_form_change, seed_generation_form

        seed_generation_form(session_state, "jam_session_generator")
        _jgf = _FORM_KEYS["jam_session_generator"]
        # The Generator card (jam_card_art): a dark-blue, band-first identity around the same widgets.
        _jam_gen_card = st.container(key=jam_art.GENERATOR_CARD)
        with _jam_gen_card:
            st.markdown(jam_art.jam_cards_css(), unsafe_allow_html=True)
            st.markdown(
                jam_art.hero_html(
                    "jam_generator",
                    kicker="Full-band jam session",
                    title=creative_tool_display_label("Jam Session Generator"),
                    line=(
                        "Choose who is on stage, set the music, and generate a whole jam: "
                        "song form, chords and a band ready to play it in Backing."
                    ),
                    chips=(
                        ("Band", str(session_state.get(_jgf["ensemble"]) or "")),
                        ("Groove", jam_art.shown_option(session_state.get(_jgf["style"]), STYLE_JAM_STYLES)),
                    ),
                ),
                unsafe_allow_html=True,
            )
            _render_creative_practice_focus_caption(st, session_state)
            st.markdown(jam_art.step_html(1, "Choose your band"), unsafe_allow_html=True)
        with _jam_gen_card, st.container(key=jam_art.GENERATOR_BAND):
            _band_pick_col, _band_lineup_col = st.columns([1, 1.6])
            with _band_pick_col:
                ensemble = st.selectbox(
                    "Ensemble",
                    list(jam_ensembles()),
                    key=_jgf["ensemble"],
                    persist_state="session",
                    # The next jam's band: the existing jam keeps the band it was generated with.
                    on_change=on_generation_form_change,
                )
            with _band_lineup_col:
                st.markdown(
                    jam_art.lineup_html(str(ensemble or ""), str(session_state.get(_jgf["style"]) or "")),
                    unsafe_allow_html=True,
                )
        with _jam_gen_card:
            st.markdown(jam_art.step_html(2, "Musical settings"), unsafe_allow_html=True)
        with _jam_gen_card, st.container(key="improv_jam_gen_controls"):
            e1, e2 = st.columns(2)
            with e1:
                style = st.selectbox(
                    "Groove style",
                    list(STYLE_JAM_STYLES),
                    key=_jgf["style"],
                    persist_state="session",
                    on_change=on_generation_form_change,
                )
                # The Generator's own Difficulty (it used to borrow Style Jam's hidden one).
                st.selectbox(
                    "Difficulty",
                    list(DIFFICULTY_LEVELS),
                    key=_jgf["level"],
                    persist_state="session",
                    format_func=level_label,
                    on_change=on_generation_form_change,
                )
            with e2:
                try:
                    from creative_key_sync import (
                        creative_complete_concert_key_options,
                        seed_jam_concert_widget_before_mount,
                    )
                    from music_theory import display_key_label

                    seed_jam_concert_widget_before_mount(session_state)
                    seed_generation_form(session_state, "jam_session_generator")
                    _jam_key_opts = creative_complete_concert_key_options(
                        session_state,
                        selected=str(session_state.get(_jgf["key"]) or session_state.get("improv_jam_key") or "C"),
                    )
                except ImportError:
                    _jam_key_opts = list(CREATIVE_MAJOR_KEY_OPTIONS)
                    display_key_label = lambda k: k  # type: ignore
                key_c = st.selectbox(
                    "Concert Key",
                    _jam_key_opts,
                    key=_jgf["key"],
                    persist_state="session",
                    format_func=display_key_label,
                    on_change=on_generation_form_change,
                )
                try:
                    from jam_control_ownership import note_controls_mounted

                    note_controls_mounted(session_state, "jam_session_generator")
                except ImportError:
                    session_state["_improv_jam_key_mounted_this_run"] = True
                tempo = st.slider(
                    "Tempo",
                    70,
                    180,
                    key=_jgf["bpm"],
                    persist_state="session",
                    step=1,
                    on_change=on_generation_form_change,
                )
            # Same creation order as before (Atmosphere, then Groove intensity), on a row of their own.
            e3, e4 = st.columns(2)
            with e3:
                st.selectbox(
                    "Atmosphere",
                    list(MOOD_OPTIONS),
                    key=_jgf["mood"],
                    persist_state="session",
                    on_change=on_generation_form_change,
                )
            with e4:
                st.selectbox(
                    "Groove intensity",
                    list(GROOVE_INTENSITY),
                    key=_jgf["intensity"],
                    persist_state="session",
                    on_change=on_generation_form_change,
                )

        with _jam_gen_card:
            st.markdown(jam_art.step_html(3, "Generate"), unsafe_allow_html=True)
        with _jam_gen_card, st.container(key=jam_art.GENERATOR_ACTIONS):
            _jam_gen_clicked = st.button(
                "Generate jam session",
                type="primary",
                key="improv_gen_jam",
                on_click=_queue_jam_session_generation_intent,
                args=(session_state,),
            )
            if session_state.get("improv_jam_session"):
                st.caption("Generate again for a new take with the same band and settings.")
        if _jam_gen_clicked:
            _consume_generated_progression_after_click(
                session_state, owner="jam_session_generator", st=st
            )
            st.rerun()

        jam = session_state.get("improv_jam_session")
        if jam:
            # What was generated: the Generator's own jam record only (never the active song's chords).
            try:
                from music_theory import display_key_label as _jam_key_label
            except ImportError:
                _jam_key_label = str  # type: ignore[assignment]
            _jam_sections = jam.get("sections") or {}
            try:
                from jam_generation_form import generated_configuration

                _jam_view = {**jam, "original_key": generated_configuration(session_state, "jam_session_generator").get("key", "")}
            except Exception:
                _jam_view = dict(jam)
            _jam_summary = jam_art.generator_summary(_jam_view, key_label=_jam_key_label)
            _jam_changed = jam_art.settings_changed_note(_jam_view, session_state, "jam_session_generator")
            with _jam_gen_card, st.container(key=jam_art.GENERATOR_RESULT):
                st.markdown(
                    jam_art.result_head_html(
                        kicker="Your generated jam",
                        title=_jam_summary["title"],
                        line=_jam_summary["line"],
                        sections=_jam_sections,
                    ),
                    unsafe_allow_html=True,
                )
                if _jam_changed:
                    st.caption(_jam_changed)
                if str(jam.get("ensemble") or "").strip():
                    st.markdown(
                        jam_art.lineup_html(str(jam.get("ensemble")), str(jam.get("style") or session_state.get("improv_jam_style") or "")),
                        unsafe_allow_html=True,
                    )
                # One progression per section, in the chords the musician plays; the key once (jam_notation).
                from jam_notation import concert_reference_html, jam_notation, key_summary_html

                _nota = jam_notation(session_state, _jam_sections)
                st.markdown(key_summary_html(_nota), unsafe_allow_html=True)
                for _sec_i, (sec, chs) in enumerate(_jam_sections.items()):
                    with st.container(key=f"{jam_art.GENERATOR_SECTION_PREFIX}{_sec_i}"):
                        st.markdown(
                            jam_art.section_head_html(sec, _nota["main"].get(sec, chs), _sec_i, label=_nota["label"],
                                                      reference_html=concert_reference_html(_nota, sec)),
                            unsafe_allow_html=True,
                        )
                _render_open_practice_backing_row(
                    st,
                    on_open_backing=on_open_backing,
                    on_open_practice=on_open_practice,
                    workflow="jam",
                )


def _render_open_practice_backing_row(
    st: Any,
    *,
    on_open_backing: Callable[[], None] | None,
    on_open_practice: Callable[[], None] | None,
    workflow: str = "song",
) -> None:
    """SBI and Jam offer Backing Jam only. Ordinary Practice-page routing is unchanged."""
    st.markdown("---")
    backing_label = feature_label("backing", "Open in Backing Studio")
    if workflow in {"jam", "sbi"} or not on_open_practice:
        if on_open_backing:
            jam_key = "improv_to_backing_jam" if workflow == "jam" else "improv_to_backing"
            # on_click only — do not also invoke in the True branch (double handoff
            # + st.rerun inside callback is a no-op and races the second hydrate).
            st.button(
                backing_label,
                key=jam_key,
                type="primary",
                use_container_width=True,
                on_click=on_open_backing,
            )
        return

    c1, c2 = st.columns([2, 1])
    with c1:
        if on_open_backing:
            st.button(
                backing_label,
                key="improv_to_backing",
                type="primary",
                use_container_width=True,
                on_click=on_open_backing,
            )
    with c2:
        if on_open_practice:
            st.button(
                feature_label("practice", "Send to Practice Page"),
                key="improv_to_practice",
                use_container_width=True,
                on_click=on_open_practice,
            )


def _fill_mission_focus_slot(
    slot: Any,
    session_state: dict,
    *,
    level: str,
    instrument: str,
    focus: str,
    mission: str = "",
    scope: str = "",
    chord: str = "",
    chords: Sequence[str] = (),
    relationship: str = "",
) -> None:
    """Missions Practice Focus helper: head (focus · song) + guidance for this Mission and harmony."""
    try:
        from mission_focus_guidance import focus_guidance
        from practice_focus_creative import format_creative_practice_focus_caption

        head = format_creative_practice_focus_caption(session_state, with_emphasis=False)
        guide = ""
        if mission or chord or chords:
            guide = focus_guidance(
                focus=str(focus or session_state.get("focus") or ""),
                level=str(level or session_state.get("level") or "Intermediate"),
                instrument=str(instrument or session_state.get("instrument") or ""),
                style=str(session_state.get(SPAN_SONG_STYLE_STATE_KEY) or "default"),
                mission=mission,
                scope=scope or "single",
                chord=chord,
                chords=list(chords),
                relationship=relationship,
            )
        slot.caption(f"{head} — {guide}" if guide else head)
    except Exception:
        pass


def _render_style_jam_horn_section(st: Any, session_state: dict, form_keys: dict) -> None:
    """Style Jam's Horn section (the next jam's, like the rest of the form): Off, or On for the Jazz quintet's
    recorded trumpet and tenor sax over the style's band. Shown only for a style that takes horns, while both horns
    can play on this server (backing_catalog_horns)."""
    key = form_keys.get("horns")
    if not key:
        return
    try:
        import backing_catalog_horns as _ch
        from jam_generation_form import on_generation_form_change
    except ImportError:
        return
    style = str(session_state.get(form_keys.get("style", "")) or "")
    if style not in _ch.STYLE_JAM_HORN_STYLES or not _ch.horns_playable():
        return
    if session_state.get(key) not in _ch.STYLE_JAM_HORN_CHOICES:
        session_state[key] = _ch.STYLE_JAM_HORN_DEFAULT  # BE2 batch 2: On unless the musician turns it off
    st.selectbox(
        "Horn section",
        list(_ch.STYLE_JAM_HORN_CHOICES),
        key=key,
        persist_state="session",
        format_func=lambda v: f"On: {_ch.HORN_SECTION_LABEL.lower()}" if v == "On" else "Off",
        on_change=on_generation_form_change,
        help="Adds a recorded trumpet and tenor sax to the band. They play short backgrounds, riffs and answers "
        "and rest between phrases. Used by the next Generate.",
    )


def _render_creative_practice_focus_caption(st: Any, session_state: dict) -> None:
    """Show global Practice Focus bound to the current Creative source."""
    try:
        from practice_focus_creative import format_creative_practice_focus_caption

        st.caption(format_creative_practice_focus_caption(session_state))
    except Exception:
        pass


def _tab_live_coach(st: Any, *, session_state: dict, improv_ctx: ImprovSessionContext) -> None:
    try:
        from song_creative_focus import hydrate_creative_pages_from_song_focus

        hydrate_creative_pages_from_song_focus(session_state, tab="Live Coach")
    except ImportError:
        pass
    st.markdown(creative_tool_heading_markdown("Live Coach"))
    from practice_setup_controls import (
        DEFAULT_INSTRUMENT_OPTIONS,
        render_setup_quick_controls,
    )

    live_inst, live_level, live_focus = render_setup_quick_controls(
        st,
        session_state=session_state,
        key_prefix="improv_live_coach",
        instrument_options=DEFAULT_INSTRUMENT_OPTIONS,
        label="Instrument · level · focus",
        show_sync_caption=False,
    )
    summary = level_coaching_summary(live_level)
    st.caption(
        f"**{level_label(live_level)}** · focus **{live_focus}** — {summary['focus']} · {summary['harmony']}"
    )
    _render_creative_practice_focus_caption(st, session_state)
    try:
        from practice_focus_creative import format_focus_surface_guidance

        _live_guide = str(format_focus_surface_guidance(session_state, "live_coach") or "").strip()
        if _live_guide:
            st.info(_live_guide)
    except Exception:
        pass
    try:
        from instrument_transposition import is_transposing_instrument

        if is_transposing_instrument(live_inst):
            st.caption(
                f"Chord tones and scales follow your chart in **{improv_ctx.display_key}** "
                f"(written key for {live_inst})."
            )
    except ImportError:
        pass

    section_map = resolve_improv_sections(session_state, improv_ctx)
    try:
        from creative_mission_config_persistence import IMPROV_MISSION_SECTION_MAP_SESSION_KEY

        session_state[IMPROV_MISSION_SECTION_MAP_SESSION_KEY] = section_map
    except ImportError:
        session_state["_improv_mission_section_map"] = section_map
    chords = flatten_section_map(section_map)
    if not chords:
        st.warning(
            "No chords in the active chart — pick a song on **Song Selection**, "
            "open **Custom progression**, or generate a style jam in **Entry & Jam**."
        )
        return
    session_state["improv_mission_chord_options"] = list(chords)

    _ensure_chord_selection(session_state, chords, section_map)
    cur, idx = _selected_chord(session_state, chords, section_map)
    concert_key, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    parent_key = chart_key or _parent_practice_key_label(improv_ctx)
    shown_cur = _player_facing_chord(session_state, cur, concert_key=concert_key)
    bound_ctx = replace(improv_ctx, key_center=concert_key, display_key=chart_key)
    analysis_ref = _motif_notation_reference_key(bound_ctx, shown_cur or cur)
    _render_section_chord_map(
        st,
        section_map,
        session_state,
        key_prefix="improv_live",
        source_id=_improv_source_id(session_state, improv_ctx),
        key_center=concert_key,
    )

    nxt = chords[idx + 1] if idx + 1 < len(chords) else ""
    shown_nxt = _player_facing_chord(session_state, nxt, concert_key=concert_key)
    insight = chord_coach_insight(
        shown_cur or cur,
        key_center=parent_key,
        next_chord=shown_nxt,
        instrument=live_inst,
        level=live_level,
    )
    _render_chord_coach_card(st, insight, reference_key=analysis_ref)

    st.markdown("##### Instrument-adaptive coaching")
    for line in insight.instrument_tips:
        st.markdown(f"- {line}")

    if session_state.get("_last_backing_timeline"):
        st.caption("Tip: play your backing track and tap each chord as it passes.")


def _render_chord_coach_card(
    st: Any, insight: ChordCoachInsight, *, reference_key: str = "C"
) -> None:
    st.markdown(
        f'<div class="ui-card soft" style="border-left:4px solid #22c55e;">'
        f'<p class="ui-card-title">Current chord: {html.escape(insight.chord)}</p></div>',
        unsafe_allow_html=True,
    )
    with st.container(key="improv_live_coach_insight_row"):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Suggested scales**")
            suggestions = insight.scale_suggestions or [
                build_scale_suggestion(label, reference_key=reference_key)
                for label in insight.scales
            ]
            for suggestion in suggestions:
                st.markdown(format_scale_line(suggestion, insight.chord_tones))
            st.markdown("**Chord tones**")
            st.markdown("`" + " · ".join(insight.chord_tones) + "`")
        with c2:
            st.markdown("**Tensions / extensions**")
            for t in insight.tensions:
                st.markdown(f"- {t}")
            st.markdown("**Avoid**")
            for a in insight.avoid_notes:
                st.markdown(f"- {a}")
    st.markdown("**Target notes:** " + ", ".join(insight.target_notes))
    st.info(insight.motif_idea)
    if insight.resolve_hint:
        st.success(insight.resolve_hint)


def _tab_motif(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    level: str,
    instrument: str,
    bpm: int,
) -> None:
    try:
        from backing_source_navigation import ensure_sbi_source_before_song_workflow

        ensure_sbi_source_before_song_workflow(session_state)
    except ImportError:
        pass
    try:
        from song_creative_focus import hydrate_creative_pages_from_song_focus

        hydrate_creative_pages_from_song_focus(session_state, tab="Phrase / Motif")
    except ImportError:
        pass
    st.markdown(creative_tool_heading_markdown("Phrase / Motif"))
    st.caption("Tap a chord → get a short phrase → transform it → view notation or TAB.")
    from practice_setup_controls import (
        DEFAULT_INSTRUMENT_OPTIONS,
        render_setup_quick_controls,
    )

    live_inst, live_level, live_focus = render_setup_quick_controls(
        st,
        session_state=session_state,
        key_prefix="improv_motif_setup",
        instrument_options=DEFAULT_INSTRUMENT_OPTIONS,
        label="Instrument · level · focus",
        show_sync_caption=False,
    )
    _render_creative_practice_focus_caption(st, session_state)
    if live_level:
        level = live_level
    if live_inst:
        instrument = live_inst

    try:
        from creative_mission_artifact_persistence import project_mission_artifacts_from_canonical
        from creative_tab_tool_persistence import selector_hydration_complete
        from music_route_gates import guard_creative_tab_heavy

        skip_motif_artifact_project = False
        try:
            from creative_mission_artifact_persistence import CREATIVE_MISSION_ARTIFACT_USER_EVENT_KEY

            user_ev = session_state.get(CREATIVE_MISSION_ARTIFACT_USER_EVENT_KEY)
            if isinstance(user_ev, dict) and user_ev.get("field") == "improv_motif":
                skip_motif_artifact_project = True
        except ImportError:
            pass
        if (
            selector_hydration_complete(session_state)
            and guard_creative_tab_heavy(session_state, "Phrase / Motif", "artifact_projection")
            and not skip_motif_artifact_project
        ):
            from creative_mission_artifact_persistence import should_skip_mission_artifact_projection

            if not should_skip_mission_artifact_projection(session_state):
                project_mission_artifacts_from_canonical(session_state, overwrite=False)
    except ImportError:
        pass

    section_rows = resolve_improv_section_rows(session_state, improv_ctx)
    section_map = [(label, clean) for label, clean, _raw in section_rows]
    try:
        from creative_mission_config_persistence import IMPROV_MISSION_SECTION_MAP_SESSION_KEY

        session_state[IMPROV_MISSION_SECTION_MAP_SESSION_KEY] = section_map
    except ImportError:
        session_state["_improv_mission_section_map"] = section_map
    chords = flatten_section_map(section_map)
    if not chords:
        st.warning("No chords available — select a song or custom progression first.")
        return
    session_state["improv_mission_chord_options"] = list(chords)

    target_scope = _render_motif_target_scope(st, session_state)
    _ensure_chord_selection(session_state, chords, section_map)
    _render_section_chord_map(
        st,
        section_map,
        session_state,
        key_prefix="improv_motif",
        source_id=_improv_source_id(session_state, improv_ctx),
        key_center=improv_ctx.key_center,
        # A span scope must not quietly generate a single-chord motif on tile taps.
        generate_motif_on_select=target_scope == SCOPE_SINGLE,
        motif_level=level,
    )
    if target_scope != SCOPE_SINGLE:
        _render_motif_span_selector(
            st,
            session_state=session_state,
            improv_ctx=improv_ctx,
            section_rows=section_rows,
            scope=target_scope,
            level=level,
            instrument=instrument,
            bpm=bpm,
            focus=str(live_focus or session_state.get("focus") or ""),
        )
        return

    cur, _idx = _selected_chord(session_state, chords, section_map)
    concert_key, _chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    # Musician-facing selected chord is the motif generator authority (not a stale concert label).
    gen_chord = _player_facing_chord(session_state, cur, concert_key=concert_key) or cur
    motif_key = _motif_notation_reference_key(improv_ctx, gen_chord)
    session_state["_motif_rhythm_applied_this_run"] = apply_pending_motif_change_rhythm(
        session_state,
        key_center=motif_key,
        bpm=bpm,
        level=level,
        instrument=instrument,
    )
    session_state["_motif_generated_this_run"] = apply_pending_motif_generate(
        session_state,
        gen_chord=gen_chord,
        motif_key=motif_key,
        level=level,
    )

    with st.container(key="improv_motif_gen_actions"):
        g0, g1, g2, g3 = st.columns(4)
        with g0:
            if st.button(
                action_label("generate", f"Generate motif for {gen_chord}"),
                type="primary",
                key="improv_gen_motif_chord",
                use_container_width=True,
                on_click=on_motif_generate_chord,
            ):
                session_state[PENDING_MOTIF_GENERATE] = True
                apply_pending_motif_generate(
                    session_state,
                    gen_chord=gen_chord,
                    motif_key=motif_key,
                    level=level,
                )
                st.rerun()
        with g1:
            if st.button(action_label("idea", "New motif"), key="improv_motif_new", use_container_width=True):
                motif = generate_musical_phrase(
                    gen_chord,
                    key_center=motif_key,
                    level=level,
                    kind="creative",
                    variant="new",
                    session_state=session_state,
                )
                if isinstance(motif, dict):
                    motif["chord"] = gen_chord
                session_state["improv_motif"] = motif
                _clear_motif_outputs(session_state)
                _persist_motif_artifact(session_state, interaction="motif_new")
                st.rerun()
        with g2:
            if st.button(action_label("harder", "Harder motif"), key="improv_motif_harder", use_container_width=True):
                motif = generate_musical_phrase(
                    gen_chord,
                    key_center=motif_key,
                    level=level,
                    kind="creative",
                    variant="harder",
                    session_state=session_state,
                )
                if isinstance(motif, dict):
                    motif["chord"] = gen_chord
                session_state["improv_motif"] = motif
                _clear_motif_outputs(session_state)
                _persist_motif_artifact(session_state, interaction="motif_harder")
                st.rerun()
        with g3:
            if st.button(action_label("easier", "Easier motif"), key="improv_motif_easier", use_container_width=True):
                motif = generate_musical_phrase(
                    gen_chord,
                    key_center=motif_key,
                    level=level,
                    kind="creative",
                    variant="easier",
                    session_state=session_state,
                )
                if isinstance(motif, dict):
                    motif["chord"] = gen_chord
                session_state["improv_motif"] = motif
                _clear_motif_outputs(session_state)
                _persist_motif_artifact(session_state, interaction="motif_easier")
                st.rerun()

    motif = session_state.get("improv_motif")
    if not motif:
        st.info(f"Click **Generate motif for {gen_chord}** or tap another chord tile.")
        return

    # Selected chord owns the heading. Stale motif.chord (e.g. G while Bb is selected)
    # must retarget immediately — never show "Motif on G" for a Bb selection.
    # Never regenerate after pitch transforms (Sequence / Invert / Rhythm) — that wiped edits.
    if _motif_needs_chord_retarget(
        session_state,
        motif,
        gen_chord=gen_chord,
        concert_key=concert_key,
        selected_concert_chord=cur,
    ):
        motif = generate_musical_phrase(
            gen_chord,
            key_center=motif_key,
            level=level,
            kind="creative",
            session_state=session_state,
        )
        if isinstance(motif, dict):
            motif["chord"] = gen_chord
        session_state["improv_motif"] = motif
        _clear_motif_outputs(session_state)
        _persist_motif_artifact(session_state, interaction="motif_retarget_selected_chord")
    elif isinstance(motif, dict) and gen_chord:
        motif["chord"] = gen_chord
        session_state["improv_motif"] = motif

    st.markdown("**Transform**")
    with st.container(key="improv_motif_transforms"):
        t1, t2, t3, t4 = st.columns(4)
        transforms = [
            (t1, "sequence_up", action_label("sequence_up", "Sequence Up"), "improv_xform_up"),
            (t2, "sequence_down", action_label("sequence_down", "Sequence Down"), "improv_xform_down"),
            (t3, "invert", action_label("reverse", "Reverse Order"), "improv_xform_invert"),
            (t4, "rhythmic", action_label("rhythm", "Change Rhythm"), "improv_xform_rhythm"),
        ]
        for col, op, label, key in transforms:
            with col:
                btn_kwargs = {"key": key, "use_container_width": True}
                if op in {"rhythmic", "change_rhythm"}:
                    btn_kwargs["on_click"] = on_motif_change_rhythm
                pressed = st.button(label, **btn_kwargs)
                if pressed:
                    if op in {"rhythmic", "change_rhythm"}:
                        if not session_state.get("_motif_rhythm_applied_this_run"):
                            session_state[PENDING_MOTIF_CHANGE_RHYTHM] = True
                            session_state["_motif_rhythm_applied_this_run"] = (
                                apply_pending_motif_change_rhythm(
                                    session_state,
                                    key_center=motif_key,
                                    bpm=bpm,
                                    level=level,
                                    instrument=instrument,
                                )
                            )
                        st.rerun()
                        continue
                    active_motif = session_state.get("improv_motif")
                    source_motif = active_motif if isinstance(active_motif, dict) else motif
                    session_state["improv_motif"] = transform_motif(
                        source_motif,
                        op,
                        key_center=motif_key,
                        level=level,
                    )
                    _refresh_motif_output_after_transform(
                        session_state,
                        key_center=_motif_notation_reference_key(improv_ctx, gen_chord),
                        bpm=bpm,
                        instrument=instrument,
                    )
                    _persist_motif_artifact(session_state, interaction=f"motif_transform_{op}")
                    st.rerun()

    motif = session_state.get("improv_motif") or motif
    motif_chord_label = gen_chord
    title_prefix = "Motif pattern on" if motif.get("is_pattern") else "Motif on"
    display_text = _motif_display_text(motif)
    coaching = ""
    try:
        from practice_focus_creative import format_practice_focus_coaching_line

        coaching = str(format_practice_focus_coaching_line(session_state) or "").strip()
    except Exception:
        coaching = str(motif.get("practice_focus_coaching") or "").strip()
    st.markdown(
        f'<div class="ui-card soft" id="motif-live-card" data-motif-generated="1" style="border-left:4px solid #a855f7;">'
        f'<p class="ui-card-title">{html.escape(title_prefix)} {html.escape(str(motif_chord_label))}</p>'
        f'<p style="font-size:1.15rem;font-weight:700;margin:0.25rem 0;">'
        f'{html.escape(display_text)}</p>'
        f'<p class="ui-card-sub" data-last-transform="{html.escape(str(motif.get("last_transform") or ""))}">'
        f'Rhythm: {html.escape(motif.get("rhythm", ""))}</p>'
        + (
            f'<p class="ui-card-sub" data-pattern-family="{html.escape(str(motif.get("pattern_family") or ""))}">'
            f'Pattern: {html.escape(str(motif.get("pattern_family_name") or ""))}'
            f' · {html.escape(str(motif.get("pattern_difficulty") or ""))}</p>'
            if motif.get("is_pattern") and motif.get("pattern_family_name")
            else ""
        )
        + (
            f'<p class="ui-card-sub">{html.escape(coaching)}</p>'
            if coaching
            else ""
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown("**Build Motif Pattern**")
    p_len = int(session_state.get("improv_motif_pattern_length") or 8)
    if p_len not in (8, 12, 16):
        p_len = 8
    pattern_type_labels = {
        "auto": "Auto / Musical",
        "scalar": "Scalar / Seconds",
        "thirds": "Thirds",
        "fourths": "Fourths",
        "pentatonic": "Pentatonic",
    }
    cur_ptype = str(motif.get("pattern_type") or session_state.get("improv_motif_pattern_type") or "auto")
    if cur_ptype == "diatonic":
        # Slice 5D: Diatonic removed — it duplicated Scalar / Seconds.
        cur_ptype = "scalar"
        session_state["improv_motif_pattern_type"] = "scalar"
    cur_dir = str(motif.get("pattern_direction") or "ascending")
    pending_dir = str(session_state.pop("_pending_motif_dir", "") or "").strip().lower()
    if pending_dir in {"ascending", "descending"}:
        session_state["improv_motif_pattern_dir_widget"] = pending_dir
        cur_dir = pending_dir
    with st.container(key="improv_motif_pattern_fields"):
        pc1, pc2, pc3 = st.columns(3)
        with pc1:
            length_choice = st.selectbox(
                "Length",
                options=[8, 12, 16],
                index=[8, 12, 16].index(p_len),
                key="improv_motif_pattern_length_widget",
            )
            session_state["improv_motif_pattern_length"] = int(length_choice)
        with pc2:
            type_choice = st.selectbox(
                "Pattern Type",
                options=list(pattern_type_labels.keys()),
                format_func=lambda k: pattern_type_labels.get(k, k),
                index=list(pattern_type_labels.keys()).index(cur_ptype)
                if cur_ptype in pattern_type_labels
                else 0,
                key="improv_motif_pattern_type_widget",
            )
            session_state["improv_motif_pattern_type"] = str(type_choice)
        with pc3:
            def _on_motif_dir_change() -> None:
                live = session_state.get("improv_motif")
                if not isinstance(live, dict):
                    return
                if not (live.get("notes") or live.get("base_motif_notes") or live.get("is_pattern")):
                    return
                if is_seed_motif(live):
                    # C3.2: while a short seed is on screen the direction choice is
                    # just recorded for the next Build — it must not expand the seed.
                    return
                direction = str(session_state.get("improv_motif_pattern_dir_widget") or "ascending")
                session_state["improv_motif"] = rebuild_phrase_pattern(
                    live,
                    key_center=motif_key,
                    pattern_type=str(
                        session_state.get("improv_motif_pattern_type")
                        or live.get("pattern_type")
                        or "auto"
                    ),
                    direction=direction,
                    length=int(
                        session_state.get("improv_motif_pattern_length")
                        or live.get("pattern_length")
                        or 8
                    ),
                    level=level,
                )
                _refresh_motif_output_after_transform(
                    session_state,
                    key_center=motif_key,
                    bpm=bpm,
                    instrument=instrument,
                )
                _persist_motif_artifact(session_state, interaction="motif_direction_change")

            # Single Ascending/Descending control (Slice 5D: no redundant Descending button).
            dir_choice = st.selectbox(
                "Direction",
                options=["ascending", "descending"],
                format_func=lambda d: "Ascending" if d == "ascending" else "Descending",
                index=0 if cur_dir != "descending" else 1,
                key="improv_motif_pattern_dir_widget",
                on_change=_on_motif_dir_change,
            )
            # Do not auto-rebuild when the selectbox lags the motif. on_change is the
            # only direction writer; a stale "ascending" widget must not flatten a
            # descending pattern on the next run.

    with st.container(key="improv_motif_pattern_actions"):
        pb1, pb2, pb3 = st.columns(3)
        with pb1:
            if st.button(action_label("build", "Build Motif Pattern"), type="primary", key="improv_build_motif_pattern", use_container_width=True):
                session_state["improv_motif"] = build_phrase_pattern(
                    motif,
                    key_center=motif_key,
                    pattern_type=str(session_state.get("improv_motif_pattern_type") or "auto"),
                    direction=str(
                        session_state.get("improv_motif_pattern_dir_widget")
                        or dir_choice
                        or "ascending"
                    ),
                    length=int(session_state.get("improv_motif_pattern_length") or 8),
                    level=level,
                    # C3.1: Build develops the motif the student already chose — it is
                    # not a request for a new idea, so the seed counter never advances
                    # here. The seed comes from the motif itself, so the same motif and
                    # settings rebuild the same pattern. New / Easier / Harder motif and
                    # Invert are the actions that change the seed.
                    pattern_seed=stable_pattern_seed(motif),
                )
                _clear_motif_outputs(session_state)
                _persist_motif_artifact(session_state, interaction="motif_build_pattern")
                st.rerun()
        with pb2:
            if st.button(
                action_label("apply_settings", "Apply Pattern Type / Direction"),
                key="improv_rebuild_motif_pattern",
                use_container_width=True,
            ):
                live_motif = session_state.get("improv_motif")
                if not isinstance(live_motif, dict):
                    live_motif = motif
                session_state["improv_motif"] = rebuild_phrase_pattern(
                    live_motif,
                    key_center=motif_key,
                    pattern_type=str(type_choice or "auto"),
                    direction=str(
                        session_state.get("_pending_motif_dir")
                        or live_motif.get("pattern_direction")
                        or session_state.get("improv_motif_pattern_dir_widget")
                        or dir_choice
                        or "ascending"
                    ),
                    length=int(session_state.get("improv_motif_pattern_length") or motif.get("pattern_length") or 8),
                    level=level,
                )
                _refresh_motif_output_after_transform(
                    session_state,
                    key_center=motif_key,
                    bpm=bpm,
                    instrument=instrument,
                )
                _persist_motif_artifact(session_state, interaction="motif_rebuild_pattern")
                st.rerun()
        with pb3:
            live_has_motif = isinstance(session_state.get("improv_motif"), dict) or bool(
                motif.get("notes") or motif.get("cells")
            )
            if live_has_motif and st.button(
                action_label("rhythm", "Change Rhythm"),
                key="improv_pattern_change_rhythm",
                type="primary",
                use_container_width=True,
                on_click=on_motif_change_rhythm,
            ):
                if not session_state.get("_motif_rhythm_applied_this_run"):
                    session_state[PENDING_MOTIF_CHANGE_RHYTHM] = True
                    session_state["_motif_rhythm_applied_this_run"] = apply_pending_motif_change_rhythm(
                        session_state,
                        key_center=motif_key,
                        bpm=bpm,
                        level=level,
                        instrument=instrument,
                    )
                st.rerun()

    st.markdown("---")
    with st.container(key="improv_motif_output_actions"):
        n1, n2 = st.columns(2)
        with n1:
            if st.button(
                action_label("sheet_music", "Generate Sheet Music"),
                key="improv_motif_sheet",
                type="primary",
                use_container_width=True,
            ):
                session_state["improv_motif_output_mode"] = MOTIF_OUTPUT_NOTATION
                session_state["improv_motif_abc"] = build_motif_notation_abc(
                    session_state["improv_motif"],
                    key_center=_motif_notation_reference_key(improv_ctx, gen_chord),
                    bpm=bpm,
                    instrument=instrument,
                )
                from song_coach_idea import motif_notation_receipt
                session_state["_song_coach_motif_notation_receipt"]=motif_notation_receipt(
                    session_state["improv_motif"],session_state,key=motif_key,instrument=instrument,level=level)
                session_state.pop("improv_motif_tab", None)
                _persist_motif_artifact(session_state, interaction="motif_notation_output")
                st.rerun()
        with n2:
            if instrument == "Guitar" and st.button(
                action_label("guitar_tab", "Generate Guitar TAB"),
                key="improv_motif_tab_btn",
                use_container_width=True,
            ):
                session_state["improv_motif_output_mode"] = MOTIF_OUTPUT_TAB
                session_state["improv_motif_tab"] = build_motif_guitar_tab(
                    session_state["improv_motif"]
                )
                session_state.pop("improv_motif_abc", None)
                _persist_motif_artifact(session_state, interaction="motif_tab_output")
                st.rerun()

    if session_state.get("improv_motif_output_mode") == MOTIF_OUTPUT_NOTATION:
        if session_state.get("improv_motif_abc"):
            st.markdown("**Sheet music**")
            motif_abc, expression_note = _focus_expression_abc(
                session_state, session_state["improv_motif_abc"], session_state.get("improv_motif"), instrument=instrument
            )
            if expression_note:
                st.caption(expression_note)
            _render_abc(st, motif_abc)

    if session_state.get("improv_motif_output_mode") == MOTIF_OUTPUT_TAB:
        if session_state.get("improv_motif_tab"):
            st.markdown("**Guitar TAB**")
            st.code(session_state["improv_motif_tab"], language=None)

    from song_coach_idea import render_send_button, motif_notation_receipt
    transfer_material=session_state.get("improv_motif") or motif
    score_valid=(bool(session_state.get("improv_motif_abc"))
                 and session_state.get("improv_motif_output_mode")==MOTIF_OUTPUT_NOTATION
                 and session_state.get("_song_coach_motif_notation_receipt")==motif_notation_receipt(
                     transfer_material,session_state,key=motif_key,instrument=instrument,level=level))
    if score_valid:
        render_send_button(st, session_state, transfer_material,
                           source="motif", title="Selected Motif", key=motif_key,
                           instrument=instrument, widget_key="motif_send_song_coach",notation_abc=motif_abc)
    if level == "Beginner":
        st.caption("🌱 Beginner: play the motif 4×, then try Build Motif Pattern for a longer exercise.")
    elif level == "Advanced":
        st.caption("🧠 Advanced: Build Motif Pattern → change type/direction/rhythm → regenerate sheet music.")


def _render_motif_target_scope(st: Any, session_state: dict) -> str:
    """Phrase / Motif target scope (Single chord stays the default)."""
    stored = session_state.get(MOTIF_TARGET_SCOPE_STATE_KEY)
    if stored not in _MOTIF_TARGET_SCOPES:
        stored = SCOPE_SINGLE
    if session_state.get(MOTIF_TARGET_SCOPE_WIDGET_KEY) not in (None, *_MOTIF_TARGET_SCOPES):
        session_state.pop(MOTIF_TARGET_SCOPE_WIDGET_KEY, None)
    choice = st.radio(
        "Target scope",
        list(_MOTIF_TARGET_SCOPES),
        index=_MOTIF_TARGET_SCOPES.index(stored),
        format_func=lambda scope: _MOTIF_TARGET_SCOPE_LABELS.get(scope, scope),
        horizontal=True,
        key=MOTIF_TARGET_SCOPE_WIDGET_KEY,
    )
    if choice not in _MOTIF_TARGET_SCOPES:
        choice = SCOPE_SINGLE
    session_state[MOTIF_TARGET_SCOPE_STATE_KEY] = choice
    return choice


def _render_motif_span_selector(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    section_rows: list[tuple[str, list[str], list[str]]],
    scope: str,
    level: str = "Intermediate",
    instrument: str = "",
    bpm: int = 100,
    focus: str = "",
) -> None:
    """The progression's 2-/3-chord spans a player at ``level`` can use, in song order, then the span motif.

    Eligibility comes from each span's harmonic ``min_level``; the analyzer ranking only
    chooses the default and the "Recommended" marks — it never reorders the song.
    """
    picked = _render_span_picker(
        st, session_state=session_state, improv_ctx=improv_ctx, section_rows=section_rows, scope=scope, level=level,
    )
    if picked is None:
        return
    span, project, concert_key = picked
    _render_span_motif_panel(
        st,
        session_state=session_state,
        span=span,
        project=project,
        concert_key=concert_key,
        level=level,
        instrument=instrument,
        bpm=bpm,
        focus=focus,
        style=str(session_state.get(SPAN_SONG_STYLE_STATE_KEY) or "default"),
    )


def _rows_in_concert_key(
    session_state: dict,
    section_rows: list[tuple[str, list[str], list[str]]],
    concert_key: str,
) -> list[tuple[str, list[str], list[str]]]:
    """Song section rows re-spelled in ``concert_key`` when they are still in an older key.

    The song's concert sections follow the song Practice Key, while a Mission can own its own
    Practice Key (changed inside Mission Backing). A span is then picked, analysed and shown
    from rows in the Mission key, so the span, its label and its example agree. Rows that
    already fit ``concert_key`` (a key change still in flight) are left alone.
    """
    try:
        from effective_practice_context import musician_facing_chord
        from harmonic_span_analyzer import best_fitting_key
        from music_theory import semitone_distance

        if not concert_key:
            return section_rows
        # Only keys the app already knows — the Mission key first (it wins a tie), then the
        # song's Practice / original keys and the keys a span Mission was made in / opened at.
        known: list[str] = [concert_key]
        try:
            from music_workflow_song_practice import resolve_song_practice_key_token

            known.append(str(resolve_song_practice_key_token(session_state) or ""))
        except ImportError:
            pass
        sel = session_state.get("selected_song")
        if isinstance(sel, dict):
            known.append(str(sel.get("key") or ""))
        state = session_state.get("improv_span_mission")
        example = state.get("example") if isinstance(state, dict) else None
        if isinstance(example, dict):
            known.append(str((example.get("handoff") or {}).get("practice_key") or ""))
        known.append(str(session_state.get("_mission_backing_opened_pk") or ""))
        known = [k.strip() for k in known if str(k or "").strip()]
        spelled = best_fitting_key(section_rows, list(dict.fromkeys(known)))
        if not spelled or not (semitone_distance(spelled, concert_key) or 0):
            return section_rows

        def move(sym: str) -> str:
            parts = str(sym).split("|")
            try:
                return "|".join(
                    musician_facing_chord(p, concert_key=spelled, chart_key=concert_key) if p.strip() else p
                    for p in parts
                )
            except Exception:
                return sym

        return [(label, [move(c) for c in clean], [move(c) for c in raw]) for label, clean, raw in section_rows]
    except Exception:
        return section_rows


@dataclass
class SpanOptions:
    """The spans a Phrase / Motif or Missions page offers for one scope (pure; no widgets)."""

    scope: str
    length: int
    concert_key: str
    chart_key: str
    section_rows: list
    analysis_key: str
    spans: list
    eligible: list
    ordered: list
    recommended: set
    progression_key: str
    project: Callable[[str], str]
    include_section: bool
    level_fallback: bool  # no span is marked for the level: every span is offered


def resolve_span_options(
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    section_rows: list[tuple[str, list[str], list[str]]],
    *,
    scope: str,
    level: str = "Intermediate",
) -> SpanOptions | None:
    """Analyse the progression into the level-eligible HarmonicSpans the span picker offers (None: no span fits).

    Shared by the span picker and AMI exercise requests, so both name the same spans with the same ids.
    """
    length = SCOPE_LENGTHS[scope]
    concert_key, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    section_rows = _rows_in_concert_key(session_state, section_rows, concert_key)
    # Roman labels describe the chords against the key they are charted in; while a
    # Practice Key change is mid-flight the authoritative key can briefly lead the chart.
    candidates = [concert_key, improv_ctx.key_center]
    try:
        from music_workflow_song_practice import resolve_song_practice_key_token

        candidates.append(resolve_song_practice_key_token(session_state) or "")
    except ImportError:
        pass
    analysis_key = best_fitting_key(section_rows, candidates)
    spans = analyze_harmonic_spans(
        section_rows,
        key_center=analysis_key,
        length=length,
        source_id=_improv_source_id(session_state, improv_ctx),
    )
    if not spans:
        return None
    from harmonic_span_analyzer import in_section_order, recommended_span_ids, spans_for_level

    eligible = spans_for_level(spans, level)
    fallback = not eligible
    if fallback:
        eligible = list(spans)
    recommended = recommended_span_ids(eligible)
    ordered = in_section_order(eligible)

    def project(chord: str) -> str:
        return _player_facing_chord(session_state, chord, concert_key=concert_key) or chord

    return SpanOptions(
        scope=scope, length=length, concert_key=concert_key, chart_key=chart_key, section_rows=section_rows,
        analysis_key=analysis_key, spans=spans, eligible=eligible, ordered=ordered, recommended=recommended,
        progression_key=spans[0].progression_key, project=project, include_section=len(section_rows) > 1,
        level_fallback=fallback,
    )


def _render_span_picker(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    section_rows: list[tuple[str, list[str], list[str]]],
    scope: str,
    level: str = "Intermediate",
    widget_key_prefix: str = "improv_motif_span_pick",
    state_key: str = MOTIF_SPAN_SELECTION_STATE_KEY,
) -> tuple[Any, Callable[[str], str], str] | None:
    """Shared HarmonicSpan picker (Phrase / Motif and Missions): ``(span, project, concert_key)`` or None.

    Level-eligible spans in section order, analyzer-recommended marks, stable span ids per
    progression, repeated-bar counts, player-facing (written / shape) chord spelling.
    """
    opts = resolve_span_options(session_state, improv_ctx, section_rows, scope=scope, level=level)
    if opts is None:
        st.info(f"No {SCOPE_LENGTHS[scope]}-chord span fits inside a single section of this progression.")
        return None
    length, concert_key, progression_key = opts.length, opts.concert_key, opts.progression_key
    if opts.level_fallback:
        st.caption(f"No {length}-chord span here is marked for {_span_level(level)} — showing every span.")
    eligible, recommended, ordered, project = opts.eligible, opts.recommended, opts.ordered, opts.project
    section_rows = opts.section_rows
    include_section = opts.include_section
    labels = {
        s.span_id: span_display_label(s, project=project, include_section=include_section)
        + (SPAN_RECOMMENDED_SUFFIX if s.span_id in recommended else "")
        for s in ordered
    }
    span_ids = list(labels)
    stored = session_state.get(state_key)
    stored = dict(stored) if isinstance(stored, dict) else {}
    if stored.get("progression_key") != progression_key:
        # Another song/progression: its span ids cannot carry over.
        stored = {"progression_key": progression_key}
    # Default: the analyzer's top span among those eligible at this level.
    chosen = stored.get(scope) if stored.get(scope) in span_ids else eligible[0].span_id
    widget_key = f"{widget_key_prefix}_{length}"
    if session_state.get(widget_key) is not None and session_state.get(widget_key) not in span_ids:
        session_state.pop(widget_key, None)
    if state_key == MISSION_SPAN_SELECTION_STATE_KEY_NAME:
        # "Open in Missions" from an AMI exercise names its span by chords + section (not by id: the id also depends on
        # the page's own song/section context). One-shot: select that span here, or say it is not on offer.
        pick = session_state.pop(MISSION_AMI_SPAN_PICK_KEY_NAME, None)
        if isinstance(pick, dict) and pick.get("scope") == scope:
            want = (tuple(pick.get("chords") or ()), str(pick.get("section") or ""))
            same = [s for s in ordered if (tuple(s.chords), s.section_label) == want]
            match = next((s for s in same if s.start_event == pick.get("start_event")), same[0] if same else None)
            if match is not None:
                chosen = match.span_id
                session_state.pop(widget_key, None)
            else:
                st.warning(
                    "The exercise you opened is on " + " → ".join(want[0]) + ", which this page does not offer "
                    "right now (check the level and the song) — showing the recommended span instead."
                )
    picked = st.selectbox(
        "Harmonic span",
        span_ids,
        index=span_ids.index(chosen),
        format_func=lambda sid: labels.get(sid, sid),
        key=widget_key,
    )
    if picked not in span_ids:
        picked = chosen
    stored[scope] = picked
    session_state[state_key] = stored

    span = find_span(ordered, picked)
    if span is None:
        return None
    # The picker input is one line (it can clip on a phone); the card under it wraps, so
    # the full chords, the relationship, the section and ★ Recommended are always readable.
    from span_choice_display import span_card_html, span_choice

    st.markdown(
        span_card_html(
            span_choice(span, project=project, include_section=include_section,
                        recommended=span.span_id in recommended, with_bars=True)
        ),
        unsafe_allow_html=True,
    )
    return span, project, concert_key


def _span_song_style(song_data: dict | None, *, genre: str, bpm: Any, is_custom: bool) -> str:
    """Style bucket from the song's metadata (genre, default groove, tags) — never its title."""
    from span_motif_engine import song_style

    if is_custom:
        return "default"
    data = song_data if isinstance(song_data, dict) else {}
    ext = data.get("extensions") if isinstance(data.get("extensions"), dict) else {}
    tags = ext.get("repertoire_tags") or []
    return song_style(
        str(genre or data.get("genre") or ""),
        groove=str(ext.get("default_groove") or ""),
        bpm=ext.get("default_bpm") or bpm,
        tags=[str(t) for t in tags] if isinstance(tags, (list, tuple)) else [str(tags)],
        jazz_ballad=bool(ext.get("jazz_ballad")),
    )


def _span_motif_state(session_state: dict, span_id: str) -> dict[str, Any]:
    """This span's seed / current motif (concert); another span's state never shows here."""
    state = session_state.get(SPAN_MOTIF_STATE_KEY)
    if isinstance(state, dict) and state.get("span_id") == span_id:
        return state
    return {"span_id": span_id, "nonce": 0}


def _render_span_motif_panel(
    st: Any,
    *,
    session_state: dict,
    span: Any,
    project: Callable[[str], str],
    concert_key: str,
    level: str,
    instrument: str,
    bpm: int,
    focus: str = "",
    style: str = "default",
) -> None:
    """One connected motif across the selected span: seed → Build → Change Rhythm → notation/TAB.

    Level, Practice Focus and the song's style choose the strategy family and rhythm feel.

    The single-chord seed (``improv_motif``) is never touched here.
    """
    from music_theory import semitone_distance
    from span_motif_engine import (
        _stable_seed,
        build_span_exercise,
        cycle_span_rhythm,
        generate_span_motif,
        project_span_motif,
    )

    state = dict(_span_motif_state(session_state, span.span_id))

    def _seed(variant: str, nonce: int) -> dict[str, Any]:
        seed = None if nonce == 0 else _stable_seed(span.span_id, level, variant, nonce)
        return generate_span_motif(
            span, level=level, variant=variant, instrument=instrument, seed=seed, focus=focus, style=style,
        )

    with st.container(key="improv_span_motif_actions"):
        c0, c1, c2, c3 = st.columns(4)
        # The icon verb is its own column, as in the span Mission row: "New span idea" is an
        # idea (💡) although its variant is "normal", so the verb cannot be read off the variant.
        actions = (
            (c0, "Generate Sheet Music", "improv_span_gen", "normal", 0, "primary", "generate"),
            (c1, "New span idea", "improv_span_new", "normal", 1, "secondary", "idea"),
            (c2, "Easier", "improv_span_easier", "easier", 0, "secondary", "easier"),
            (c3, "Harder", "improv_span_harder", "harder", 0, "secondary", "harder"),
        )
        for col, label, key, variant, bump, kind, verb in actions:
            with col:
                if st.button(action_label(verb, label), key=key, type=kind, use_container_width=True):
                    nonce = int(state.get("nonce") or 0) + bump
                    motif = _seed(variant, nonce)
                    state.update({"nonce": nonce, "seed": motif, "current": motif,
                                  "generation_settings":(str(level),str(instrument),str(focus),str(style))})
                    session_state[SPAN_MOTIF_STATE_KEY] = state

    current = state.get("current")
    seed_motif = state.get("seed")
    if (not isinstance(current, dict) or not isinstance(seed_motif, dict) or current.get("level") != _span_level(level)
            or tuple(state.get("generation_settings") or ())!=(str(level),str(instrument),str(focus),str(style))):
        st.info(f"Click **Generate Sheet Music** for one idea that travels through {' → '.join(project(c) for c in span.chords)}.")
        return

    st.markdown("**Develop**")
    with st.container(key="improv_span_motif_develop"):
        d0, d1, d2 = st.columns([2, 2, 2])
        with d0:
            build_length = st.radio(
                "Exercise length",
                ["standard", "extended"],
                format_func=lambda v: {"standard": "Standard (one pass)", "extended": "Extended (two passes)"}[v],
                horizontal=True,
                key="improv_span_build_length",
            )
        with d1:
            if st.button(action_label("build", "Build span exercise"), key="improv_span_build", type="primary", use_container_width=True):
                current = build_span_exercise(span, seed_motif, length=build_length, instrument=instrument)
                state["current"] = current
                session_state[SPAN_MOTIF_STATE_KEY] = state
        with d2:
            if st.button(action_label("rhythm", "Change Rhythm"), key="improv_span_rhythm", use_container_width=True):
                current = cycle_span_rhythm(current)
                state["current"] = current
                session_state[SPAN_MOTIF_STATE_KEY] = state
        t0, t1, t2 = st.columns(3)
        for col, label, key in (
            (t0, action_label("sequence_up", "Sequence Up"), "improv_span_seq_up"),
            (t1, action_label("sequence_down", "Sequence Down"), "improv_span_seq_down"),
            (t2, action_label("reverse", "Reverse Order"), "improv_span_invert"),
        ):
            with col:
                st.button(label, key=key, disabled=True, use_container_width=True)
        st.caption(
            "Sequence and Reverse Order are single-chord transforms: across a span they would move notes "
            "off the later chords, so they are off in multi-chord scope for now."
        )
        if current.get("span_length") != "seed":
            if st.button(action_label("reset", "Back to seed motif"), key="improv_span_back_to_seed"):
                current = seed_motif
                state["current"] = seed_motif
                session_state[SPAN_MOTIF_STATE_KEY] = state

    _, chart_key = _coherent_improv_key_pair_for_concert(session_state, concert_key)
    shift = semitone_distance(concert_key, chart_key) or 0
    shown = project_span_motif(current, semitones=shift, chart_key=chart_key, project_chord=project)
    abc_key = span.key_center if not shift else chart_key
    _render_span_motif_card(
        st, shown, key=abc_key, chords=[project(t["chord"]) for t in shown.get("chord_timeline") or []],
        seed_motif=seed_motif, concert=current,
    )
    from improvisation_motif import build_motif_abc, build_motif_guitar_tab, notation_clef_for_instrument

    abc = build_motif_abc(
        shown,
        key_center=abc_key,
        bpm=bpm,
        title=f"Span: {shown.get('chord') or ''}",
        clef=notation_clef_for_instrument(instrument),
    )
    abc, expression_note = _focus_expression_abc(session_state, abc, shown, instrument=instrument)
    session_state[SPAN_MOTIF_ABC_KEY] = abc
    if expression_note:
        st.caption(expression_note)
    _render_motif_sheet_music(st, abc)
    from song_coach_idea import render_send_button
    render_send_button(st, session_state, current, source="motif", title="Selected span motif",
                       key=concert_key, instrument=instrument, widget_key="span_motif_send_song_coach",notation_abc=abc)
    if "guitar" in str(instrument or "").lower():
        st.markdown("**Guitar TAB**")
        st.code(build_motif_guitar_tab(shown), language=None)


def _span_level(level: str) -> str:
    from span_motif_engine import _level

    return _level(level)


def _coherent_improv_key_pair_for_concert(session_state: dict, concert_key: str) -> tuple[str, str]:
    try:
        from effective_practice_context import musician_facing_chart_key

        return concert_key, musician_facing_chart_key(session_state, concert_key)
    except ImportError:
        return concert_key, concert_key


_STRATEGY_LABELS = {
    "cell_carry": "one idea carried through the changes",
    "sequence": "the idea sequenced from the same degree of each chord",
    "call_response": "a call answered by its mirror on the next chord",
    "vamp_restatement": "the vamp idea restated — repetition on purpose",
}
_FAMILY_LABELS = {
    "chord_tone_cell": "chord-tone cell",
    "pentatonic_cell": "pentatonic cell",
    "scalar_fragment": "scalar fragment",
    "lyrical_arch": "lyrical arch",
    "common_tone_anchor": "common-tone anchor",
    "rhythmic_motif": "repeated rhythmic motif",
    "guide_tone_line": "guide-tone line",
    "arpeggio_scale": "arpeggio + scale",
    "sequence": "sequence",
    "call_response": "call and response",
    "enclosure_line": "enclosure line",
    "bebop_run": "bebop run",
    "intervallic_cell": "intervallic cell",
}
def _render_span_motif_card(
    st: Any,
    motif: dict[str, Any],
    *,
    key: str = "",
    chords: list[str] | None = None,
    seed_motif: dict[str, Any] | None = None,
    concert: dict[str, Any] | None = None,
) -> None:
    """Notes per chord (seed notes in bold inside a Build), then explanations tied to those notes.

    ``motif`` is the displayed (possibly written-key) motif; ``key`` / ``chords`` spell the
    explanation in that chart. ``concert`` + ``seed_motif`` measure how much of the seed survives.
    """
    from span_motif_explain import explain_span_motif, explanation_markdown, pretty

    notes = [pretty(n) for n in motif.get("notes") or []]
    timeline = list(motif.get("chord_timeline") or [])
    symbols = list(chords) if chords else [s for s in (motif.get("bar_chord_symbols") or []) if s]
    is_build = motif.get("span_length") != "seed"
    seed_idx = set(motif.get("seed_note_indices") or []) if is_build else set()
    parts = []
    for slot, symbol in zip(timeline, symbols):
        lo, hi = int(slot["first_note"]), int(slot["last_note"])
        seg = [f"**{notes[k]}**" if k in seed_idx else notes[k] for k in range(lo, hi + 1)]
        parts.append(f"**{html.escape(pretty(symbol))}** · {' – '.join(seg)}")
    kind = "Span motif" if not is_build else "Span exercise"
    st.markdown(f"#### {kind} on {html.escape(str(motif.get('chord') or ''))}")
    from phrase_measure_format import phrase_notes_html

    st.markdown(f"**Notes:** {phrase_notes_html(motif, notes)}", unsafe_allow_html=True)
    st.markdown("  \n".join(parts))
    if is_build and seed_idx and not isinstance(seed_motif, dict):
        # A developed example shown without its starting idea (Missions, Harder): say what bold means.
        st.caption(
            "Bold notes are the line's starting idea, played in order; the other notes were added to connect them "
            "(see “How the line grows from a starting idea” below)."
        )
    if is_build and isinstance(seed_motif, dict):
        from span_motif_engine import motif_identity

        ident = motif_identity(seed_motif, concert if isinstance(concert, dict) else motif)
        st.caption(
            f"Bold notes are your seed motif, kept in order; the others develop it. "
            f"Motif identity {round(100 * ident['total'])}% (seed notes {round(100 * ident['skeleton'])}%, "
            f"rhythm {round(100 * ident['rhythm_cell'])}%, contour {round(100 * ident['contour'])}%)."
        )
    strategy = _STRATEGY_LABELS.get(str(motif.get("development_strategy") or ""), "")
    family = _FAMILY_LABELS.get(str(motif.get("strategy_family") or ""), "")
    idea = f"Idea: {family} · " if family else ""
    st.caption(f"{idea}Development: {strategy}")
    try:
        expl = explain_span_motif(motif, key=key or str(motif.get("key_center") or "C"), chords=symbols, seed_motif=seed_motif)
    except Exception:  # an explanation must never take the motif card down
        logging.getLogger(__name__).exception("span motif explanation failed")
        return
    for block in explanation_markdown(expl):
        st.markdown(block)


def _safe_widget_key_part(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", str(text).strip())
    return (slug[:48] or "x").strip("_")


def _improv_source_id(session_state: dict, improv_ctx: ImprovSessionContext) -> str:
    pick = str(session_state.get("active_catalog_pick_key") or "").strip()
    if pick:
        return _safe_widget_key_part(pick)
    if str(session_state.get("improv_song_source") or "") == "Custom progression":
        return "custom"
    return _safe_widget_key_part(improv_ctx.song_title or "song")


def _migrate_ii_chord_selection(session_state: dict) -> None:
    """Move legacy selection keys; drop stale chord-tile button widget keys."""
    if II_SELECTED_CHORD_INDEX not in session_state:
        if "improv_chord_idx" in session_state or "improv_selected_chord" in session_state:
            session_state[II_SELECTED_CHORD_INDEX] = int(
                session_state.get("improv_chord_idx", 0)
            )
            legacy_ch = str(session_state.get("improv_selected_chord") or "")
            session_state[II_SELECTED_CHORD] = legacy_ch
            session_state[II_SELECTED_CHORD_LABEL] = legacy_ch
        session_state.pop("improv_chord_idx", None)
        session_state.pop("improv_selected_chord", None)
    for key in list(session_state.keys()):
        if _LEGACY_CHORD_TILE_KEY.match(key):
            session_state.pop(key, None)


def _click_seal_predates_live_practice_key(session_state: dict, click: Any) -> bool:
    """True when a click seal carries a Practice Key other than the live one."""
    if not isinstance(click, dict):
        return False
    try:
        from creative_chord_selection_authority import _respell_sealed_symbol_for_live_key
    except ImportError:
        return False
    _sym, respelled = _respell_sealed_symbol_for_live_key(
        session_state, str(click.get("chord") or ""), str(click.get("practice_key") or "")
    )
    return bool(respelled)


def _ensure_chord_selection(
    session_state: dict,
    chords: list[str],
    section_map: list[tuple[str, list[str]]] | None = None,
) -> None:
    """Keep one canonical chord — (section, symbol) wins; index must match that pair on section_map."""
    _migrate_ii_chord_selection(session_state)
    if not chords:
        return
    try:
        from music_workflow_pending_song_practice_key_edit import pending_selected_practice_key_token

        if pending_selected_practice_key_token(session_state):
            return
    except ImportError:
        pass

    # Fresh chord-tile click already sealed index authority — do not resolve/sticky overwrite.
    # Leftover Ab/Intro from another song/key must not pin the heading when the
    # live map is Slow Dancing Em (Em/C/G/D).
    click = session_state.get("_mission_chord_click_authority")
    if isinstance(click, dict) and _click_seal_predates_live_practice_key(session_state, click):
        # Seal written in an earlier Practice Key: its spelling is stale, so it
        # is no longer a "fresh click" that may bypass resolution. Leave it in
        # place for the key-aware authority resolver, which re-spells it onto
        # the stable position instead of matching the old symbol.
        click = None
    if isinstance(click, dict):
        c_sym = str(click.get("chord") or "").strip()
        c_sec = str(click.get("section") or "").strip()
        try:
            c_idx = int(click.get("chord_index"))
        except (TypeError, ValueError):
            c_idx = -1
        in_map = False
        if section_map and c_sym and c_sec:
            for lab, chs in section_map:
                if str(lab or "").strip() == c_sec and c_sym in [
                    str(x).strip() for x in (chs or [])
                ]:
                    in_map = True
                    break
        elif c_sym:
            in_map = c_sym in [str(x).strip() for x in (chords or [])]
        matches_open = True
        try:
            from creative_chord_selection_authority import _click_matches_open_mission

            matches_open = bool(_click_matches_open_mission(session_state, click))
        except Exception:
            matches_open = True
        if c_sym and c_sec and c_idx >= 0 and in_map and matches_open:
            session_state[II_SELECTED_CHORD] = c_sym
            session_state[II_SELECTED_SECTION] = c_sec
            session_state[II_SELECTED_CHORD_INDEX] = c_idx
            session_state[II_SELECTED_CHORD_LABEL] = f"{c_sec} · {c_sym}"
            session_state["harmony_map_chord"] = c_sym
            session_state["harmony_map_section"] = c_sec
            session_state.pop("harmony_map_section_selections", None)
            session_state["improv_mission_chord_options"] = list(chords)
            return
        session_state.pop("_mission_chord_click_authority", None)

    try:
        from creative_chord_selection_authority import (
            authoritative_pair_matches_index,
            global_chord_index_for_section_chord,
            resolve_authoritative_chord_selection,
            write_authoritative_chord_selection,
        )
    except ImportError:
        authoritative_pair_matches_index = None  # type: ignore[assignment,misc]
        global_chord_index_for_section_chord = None  # type: ignore[assignment,misc]
        resolve_authoritative_chord_selection = None  # type: ignore[assignment,misc]
        write_authoritative_chord_selection = None  # type: ignore[assignment,misc]

    sym = str(session_state.get(II_SELECTED_CHORD) or "").strip()
    sec = str(session_state.get(II_SELECTED_SECTION) or "").strip()
    try:
        idx = int(session_state.get(II_SELECTED_CHORD_INDEX, -1))
    except (TypeError, ValueError):
        idx = -1

    if (
        section_map
        and sym
        and sec
        and resolve_authoritative_chord_selection is not None
        and write_authoritative_chord_selection is not None
    ):
        rsym, rsec, ridx = resolve_authoritative_chord_selection(session_state, section_map)
        if rsym and rsec:
            write_authoritative_chord_selection(
                session_state,
                section_map,
                chord_symbol=rsym,
                section_label=rsec,
                chord_index=ridx,
            )
            session_state.pop("harmony_map_section_selections", None)
            session_state["improv_mission_chord_options"] = list(chords)
            return

    try:
        from song_creative_focus import read_song_creative_focus, resolve_focus_against_progression

        focus = read_song_creative_focus(session_state)
        if focus and section_map:
            resolved = resolve_focus_against_progression(session_state, focus)
            target = str(resolved.get("selected_concert_chord") or "").strip()
            fsec = str(resolved.get("selected_section_id") or "").strip()
            if target and fsec and global_chord_index_for_section_chord:
                gidx = global_chord_index_for_section_chord(section_map, fsec, target)
                if gidx is not None and write_authoritative_chord_selection:
                    write_authoritative_chord_selection(
                        session_state,
                        section_map,
                        chord_symbol=target,
                        section_label=fsec,
                        chord_index=gidx,
                    )
                    session_state.pop("harmony_map_section_selections", None)
                    session_state["improv_mission_chord_options"] = list(chords)
                    return
            if target and target in chords:
                idx = int(resolved.get("selected_chord_id") or 0)
                if idx < 0 or idx >= len(chords) or chords[idx] != target:
                    idx = -1
                if idx < 0:
                    pass
                elif authoritative_pair_matches_index and not authoritative_pair_matches_index(
                    section_map,
                    section_label=fsec,
                    chord_symbol=target,
                    chord_index=idx,
                ):
                    pass
                else:
                    session_state[II_SELECTED_CHORD_INDEX] = idx
                    session_state[II_SELECTED_CHORD] = chords[idx]
                    sec_at, _ = section_and_chord_at_global_index(section_map, idx)
                    if sec_at:
                        session_state[II_SELECTED_SECTION] = sec_at
                        session_state[II_SELECTED_CHORD_LABEL] = f"{sec_at} · {chords[idx]}"
                    session_state["harmony_map_chord"] = chords[idx]
                    session_state["harmony_map_section"] = sec_at or fsec
                    session_state.pop("harmony_map_section_selections", None)
                    session_state["improv_mission_chord_options"] = list(chords)
                    return
    except ImportError:
        pass
    try:
        from music_workflow_state_store import get_active_workflow_pointer, get_workflow_blob

        ptr = get_active_workflow_pointer(session_state)
        if ptr and ptr.workflow_owner == "mission_jam":
            blob = get_workflow_blob(session_state, ptr.workflow_owner, ptr.workflow_session_id)
            if blob and blob.selected_chord_symbol:
                sym = str(blob.selected_chord_symbol).strip()
                bsec = str(blob.selected_section or "").strip()
                if sym and section_map and bsec and write_authoritative_chord_selection:
                    write_authoritative_chord_selection(
                        session_state,
                        section_map,
                        chord_symbol=sym,
                        section_label=bsec,
                        chord_index=int(blob.selected_chord_index or 0),
                    )
                    session_state["improv_mission_chord_options"] = list(chords)
                    return
                if sym in chords and section_map and bsec and global_chord_index_for_section_chord:
                    gidx = global_chord_index_for_section_chord(section_map, bsec, sym)
                    if gidx is not None and write_authoritative_chord_selection:
                        write_authoritative_chord_selection(
                            session_state, section_map, chord_symbol=sym, section_label=bsec, chord_index=gidx
                        )
                        session_state["improv_mission_chord_options"] = list(chords)
                        return
    except ImportError:
        pass
    try:
        from music_workflow_mutation import should_project_mission_config_from_canonical

        if not should_project_mission_config_from_canonical(session_state):
            if section_map and resolve_authoritative_chord_selection:
                sym, sec, idx = resolve_authoritative_chord_selection(session_state, section_map)
                if sym and write_authoritative_chord_selection:
                    write_authoritative_chord_selection(
                        session_state, section_map, chord_symbol=sym, section_label=sec, chord_index=idx
                    )
            return
    except ImportError:
        pass
    try:
        from creative_mission_config_persistence import canonical_mission_config_value

        raw = canonical_mission_config_value(session_state, II_SELECTED_CHORD_INDEX)
        if raw is not None:
            idx = int(raw)
        else:
            idx = int(session_state.get(II_SELECTED_CHORD_INDEX, 0))
    except ImportError:
        idx = int(session_state.get(II_SELECTED_CHORD_INDEX, 0))
    if idx < 0 or idx >= len(chords):
        idx = 0
        session_state[II_SELECTED_CHORD_INDEX] = 0
    chord = chords[idx]
    if section_map:
        sec, _ = section_and_chord_at_global_index(section_map, idx)
        if sec and write_authoritative_chord_selection:
            write_authoritative_chord_selection(
                session_state, section_map, chord_symbol=chord, section_label=sec, chord_index=idx
            )
        elif sec:
            session_state[II_SELECTED_SECTION] = sec
            session_state[II_SELECTED_CHORD_LABEL] = f"{sec} · {chord}"
            session_state[II_SELECTED_CHORD] = chord
        else:
            session_state.setdefault(II_SELECTED_SECTION, "")
            session_state[II_SELECTED_CHORD_LABEL] = chord
            session_state[II_SELECTED_CHORD] = chord
    else:
        session_state.setdefault(II_SELECTED_SECTION, "")
        if not str(session_state.get(II_SELECTED_CHORD_LABEL) or "").strip():
            session_state[II_SELECTED_CHORD_LABEL] = chord
        session_state[II_SELECTED_CHORD] = chord
    session_state["improv_mission_chord_options"] = list(chords)


def _selected_chord(session_state: dict, chords: list[str], section_map: list[tuple[str, list[str]]] | None = None) -> tuple[str, int]:
    if section_map:
        try:
            from creative_chord_selection_authority import resolve_authoritative_chord_selection

            sym, sec, idx = resolve_authoritative_chord_selection(session_state, section_map)
            if sym:
                return sym, idx
        except ImportError:
            pass
    sym = str(session_state.get(II_SELECTED_CHORD) or "").strip()
    try:
        idx = int(session_state.get(II_SELECTED_CHORD_INDEX, 0))
    except (TypeError, ValueError):
        idx = 0
    if sym and chords and 0 <= idx < len(chords) and chords[idx] == sym:
        return sym, idx
    if not chords:
        # No progression means no selected chord. The previous expression was
        # ``chords[idx], idx if chords else 0``, which binds as
        # ``chords[idx], (idx if chords else 0)`` -- so the guard only ever
        # protected the index and ``chords[idx]`` was evaluated regardless,
        # raising IndexError. An authoritative source with zero chords is now a
        # real state, which is what made that reachable.
        return "", 0
    if not (0 <= idx < len(chords)):
        # A stored index from a longer progression belongs to another owner.
        # Clamping it to the last chord would present a foreign position as the
        # musician's selection, so fall back to the established safe default
        # (the same ``idx = 0`` the sibling resolver above uses).
        idx = 0
    return chords[idx], idx


def _clear_motif_outputs(session_state: dict) -> None:
    session_state["improv_motif_output_mode"] = MOTIF_OUTPUT_NONE
    session_state.pop("_song_coach_motif_notation_receipt",None)
    session_state.pop("improv_motif_abc", None)
    session_state.pop("improv_motif_tab", None)
    _touch_creative_workspace(session_state)


def _persist_motif_artifact(session_state: dict, *, interaction: str) -> None:
    try:
        from creative_mission_artifact_persistence import handle_user_motif_artifact_change

        handle_user_motif_artifact_change(session_state, interaction=interaction)
    except ImportError:
        _touch_creative_workspace(session_state)


def _refresh_motif_output_after_transform(
    session_state: dict,
    *,
    key_center: str,
    bpm: int,
    instrument: str = "",
) -> None:
    session_state.pop("_song_coach_motif_notation_receipt",None)
    motif = session_state.get("improv_motif")
    if not motif:
        return
    if session_state.get("improv_motif_output_mode") in {MOTIF_OUTPUT_NONE, None, ""}:
        session_state["improv_motif_output_mode"] = MOTIF_OUTPUT_NOTATION
    mode = session_state.get("improv_motif_output_mode", MOTIF_OUTPUT_NOTATION)
    if mode == MOTIF_OUTPUT_NOTATION:
        session_state["improv_motif_abc"] = build_motif_notation_abc(
            motif, key_center=key_center, bpm=bpm, instrument=instrument
        )
    elif mode == MOTIF_OUTPUT_TAB:
        session_state["improv_motif_tab"] = build_motif_guitar_tab(motif)


def _apply_harmony_map_chord_selection(
    session_state: dict,
    *,
    chord: str,
    section: str,
    chord_index: int,
    button_key: str = "",
) -> None:
    """Harmony Map chord pick — same canonical path as Live Coach / Motif / Missions tiles."""
    sec = str(section or "").strip()
    ch = str(chord or "").strip()
    if not sec or not ch:
        return
    gidx = int(chord_index)
    label = f"{sec} · {ch}"
    btn = str(button_key or f"harmony_map_{gidx}_{ch}")
    try:
        from active_musical_workflow_envelope import apply_atomic_mission_chord_selection

        apply_atomic_mission_chord_selection(
            session_state,
            chord=ch,
            section=sec,
            chord_index=gidx,
            chord_label=label,
            button_key=btn,
        )
    except ImportError:
        try:
            from creative_mission_config_persistence import handle_user_mission_target_selection

            handle_user_mission_target_selection(
                session_state,
                chord=ch,
                section=sec,
                chord_index=gidx,
                chord_label=label,
                button_key=btn,
            )
        except ImportError:
            session_state[II_SELECTED_CHORD] = ch
            session_state[II_SELECTED_SECTION] = sec
            session_state[II_SELECTED_CHORD_INDEX] = gidx
            session_state[II_SELECTED_CHORD_LABEL] = label
    session_state["harmony_map_section"] = sec
    session_state["harmony_map_chord"] = ch
    try:
        from creative_context_snapshot_persistence import handle_user_harmony_map_context_change

        handle_user_harmony_map_context_change(session_state, section=sec, chord=ch)
    except ImportError:
        _touch_creative_workspace(session_state)


def _harmony_map_chord_on_click(ch: str, sec_label: str, gidx: int, button_key: str) -> None:
    import streamlit as st

    _apply_harmony_map_chord_selection(
        st.session_state,
        chord=ch,
        section=sec_label,
        chord_index=int(gidx),
        button_key=button_key,
    )


def _render_section_chord_map(
    st: Any,
    section_map: list[tuple[str, list[str]]],
    session_state: dict,
    *,
    key_prefix: str,
    source_id: str,
    key_center: str = "C",
    generate_motif_on_select: bool = False,
    motif_level: str = "Intermediate",
    select_hint: str = "Tap a chord to select.",
) -> None:
    st.markdown("**Chord map by section**")
    _migrate_ii_chord_selection(session_state)
    try:
        from creative_chord_selection_authority import resolve_authoritative_chord_selection

        sel_chord, sel_section, _sel_idx = resolve_authoritative_chord_selection(session_state, section_map)
    except ImportError:
        sel_chord = str(session_state.get(II_SELECTED_CHORD) or "")
        sel_section = str(session_state.get(II_SELECTED_SECTION) or "")
    src = _safe_widget_key_part(source_id)

    def _chord_tile_on_click(ch: str, label: str, gidx: int, btn_key: str) -> None:
        import streamlit as st

        ss = st.session_state
        token = f"{btn_key}|{gidx}|{ch}|{label}"
        if ss.get("_mission_chord_tile_applied") == token:
            return
        ss["_mission_chord_tile_applied"] = token
        try:
            from active_musical_workflow_envelope import apply_atomic_mission_chord_selection

            apply_atomic_mission_chord_selection(
                ss,
                chord=ch,
                section=label,
                chord_index=gidx,
                chord_label=f"{label} · {ch}",
                button_key=btn_key,
            )
        except ImportError:
            try:
                from creative_mission_config_persistence import handle_user_mission_target_selection

                handle_user_mission_target_selection(
                    ss,
                    chord=ch,
                    section=label,
                    chord_index=gidx,
                    chord_label=f"{label} · {ch}",
                    button_key=btn_key,
                )
            except ImportError:
                ss[II_SELECTED_CHORD] = ch
                ss[II_SELECTED_SECTION] = label
                ss[II_SELECTED_CHORD_INDEX] = int(gidx)
                ss[II_SELECTED_CHORD_LABEL] = f"{label} · {ch}"
        if generate_motif_on_select:
            try:
                from effective_practice_context import musician_facing_chart_key, musician_facing_chord

                chart_key = musician_facing_chart_key(ss, key_center)
                gen_ch = musician_facing_chord(ch, concert_key=key_center, chart_key=chart_key) or ch
            except ImportError:
                gen_ch = ch
            motif = generate_musical_phrase(
                gen_ch,
                key_center=key_center,
                level=motif_level,
                kind="creative",
                session_state=ss,
            )
            if isinstance(motif, dict):
                motif["chord"] = gen_ch
            ss["improv_motif"] = motif
            _clear_motif_outputs(ss)
            _persist_motif_artifact(ss, interaction="motif_chord_tile_select")
        # First click must remount tiles/heading from the new owner — never wait for a second click.
        st.rerun()

    clicked = False
    for sec_i, (label, chords) in enumerate(section_map):
        st.markdown(f"**{html.escape(label)}**")
        section_slug = _safe_widget_key_part(label)
        cols_per_row = 8
        for row_start in range(0, len(chords), cols_per_row):
            row = chords[row_start : row_start + cols_per_row]
            cols = st.columns(len(row))
            for ci, ch in enumerate(row):
                gidx = global_chord_index(section_map, sec_i, row_start + ci)
                safe_ch = _safe_widget_key_part(ch)
                button_key = (
                    f"ii_chord_tile_{src}_{key_prefix}_{section_slug}_{gidx}_{safe_ch}"
                )
                with cols[ci]:
                    try:
                        from effective_practice_context import musician_facing_chart_key, musician_facing_chord

                        chart_key = musician_facing_chart_key(session_state, key_center)
                        tile_label = musician_facing_chord(
                            ch,
                            concert_key=key_center,
                            chart_key=chart_key,
                        )
                    except ImportError:
                        tile_label = ch
                    is_sel = sel_section == label and (sel_chord == ch or sel_chord == tile_label)
                    pressed = st.button(
                        tile_label,
                        key=button_key,
                        type="primary" if is_sel else "secondary",
                        use_container_width=True,
                        on_click=_chord_tile_on_click,
                        args=(tile_label, label, gidx, button_key),
                    )
                    # Playwright may fire on_click, the return-True path, or both.
                    if pressed:
                        clicked = True
                        _chord_tile_on_click(tile_label, label, gidx, button_key)
    if clicked:
        return
    hint = str(select_hint or "Tap a chord to select.").strip() or "Tap a chord to select."
    cap = (
        "One progression per section — repeated verses/choruses and multi-bar holds "
        f"are collapsed. {hint}"
    )
    if generate_motif_on_select:
        cap += " Motif updates when you tap a chord."
    st.caption(cap)
    try:
        from creative_mission_config_persistence import mark_mission_widgets_instantiated

        mark_mission_widgets_instantiated(session_state)
    except ImportError:
        pass


def _focus_expression_abc(
    session_state: dict,
    abc_text: str,
    motif: dict | None,
    *,
    instrument: str = "",
    level: str = "",
) -> tuple[str, str]:
    """``abc_text`` with Practice Focus Articulation / Dynamics written into it, plus a caption.

    Markings only — pitches, rhythm, bars and chord symbols stay exactly as generated.
    """
    try:
        from phrase_expression import apply_focus_expression, expression_caption

        out, plan = apply_focus_expression(
            abc_text,
            motif,
            focus=str(session_state.get("focus") or ""),
            level=str(level or session_state.get("level") or "Intermediate"),
            instrument=str(instrument or session_state.get("instrument") or ""),
            style=str(session_state.get(SPAN_SONG_STYLE_STATE_KEY) or "default"),
        )
        return out, expression_caption(plan)
    except Exception:
        return abc_text, ""


def _render_motif_sheet_music(st: Any, abc_text: str, *, height: int = 360, responsive: bool = False, score_follow=None) -> None:
    """Staff notation only — the ABC behind it is internal, never shown to the player."""
    with st.container():
        _render_abc(st, abc_text, height=height, responsive=responsive, score_follow=score_follow)


def _split_abc_title(abc_text: str) -> tuple[str, str]:
    """(title, ABC without its ``T:`` lines). The title is drawn as wrapping HTML instead of
    inside the SVG, where a long Mission title is centred past the staff and clipped."""
    title = ""
    kept = []
    for line in str(abc_text or "").splitlines():
        if line.startswith("T:"):
            title = title or line[2:].strip()
            continue
        kept.append(line)
    return title, "\n".join(kept)


def _abc_frame_height(abc_body: str, *, height: int, has_title: bool) -> int:
    """Frame height from the bar count (2 bars per line on every device, natural staff size).

    ``height`` is the caller's old fixed guess; the bar-based estimate replaces it so dynamics,
    articulation and later systems are never hidden below the frame (measured on 390 / 1440 px).
    """
    del height
    rows = abc_body.splitlines()
    k = next((i for i, ln in enumerate(rows) if ln.startswith("K:")), -1)
    music = "\n".join(rows[k + 1:])
    bars = max(1, len([b for b in music.split("|") if b.strip()]))
    lines = -(-bars // ABC_MEASURES_PER_LINE)
    decorated = "!" in music
    est = 64 + lines * (ABC_LINE_PX_DECORATED if decorated else ABC_LINE_PX) + (30 if has_title else 0)
    return int(min(max(est, 200), 1100))


# Notation lays out the same on every device (two bars per line, natural size, never scaled
# up), so the frame height follows from the bar count and nothing is hidden below the fold.
ABC_MEASURES_PER_LINE = 2
ABC_LINE_PX = 140
ABC_LINE_PX_DECORATED = 175


def _render_abc(st: Any, abc_text: str, *, height: int = 360, responsive: bool = False, score_follow=None) -> None:
    title, body = _split_abc_title(abc_text)
    escaped = (
        body.replace("\\", "\\\\")
        .replace("`", "\\`")
        .replace("${", "\\${")
    )
    frame_h = _abc_frame_height(body, height=height, has_title=bool(title))
    title_html = f'<div class="abc-title">{html.escape(title)}</div>' if title else ""
    # Viewport-aware staffwidth (same containment idea as composition_melody_notation), measure
    # wrapping so a phone gets more lines instead of a squeezed or clipped staff, and padding so
    # chord symbols / dynamics / articulation stay inside the frame.
    maximum_width = 960 if responsive else 640
    measures = "(vw >= 650 ? 4 : 2)" if responsive else str(ABC_MEASURES_PER_LINE)
    doc = f"""
    <html>
    <head>
    <style>
      html, body {{ margin: 0; padding: 0; background: transparent; overflow-x: hidden; overflow-y: auto; }}
      body {{ padding: 6px 4px 14px 4px; max-width: 100%; box-sizing: border-box; }}
      .abc-title {{ font: 600 15px/1.35 Georgia, "Times New Roman", serif; text-align: center; margin: 2px 6px 2px;
                    overflow-wrap: anywhere; color: #111827; }}
      #paper {{ min-height: 160px; max-width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch;
                display: flex; justify-content: center; }}
      #paper svg {{ max-width: 100%; height: auto; }}
    </style>
    <script src="https://cdn.jsdelivr.net/npm/abcjs@6.4.4/dist/abcjs-basic-min.js"></script>
    </head>
    <body>
    {title_html}
    <div id="paper"></div>
    <script>
    (function () {{
      var vw = window.innerWidth || 360;
      var w = Math.max(240, Math.min({maximum_width}, vw - 30));
      ABCJS.renderAbc("paper", window.__songCoachScoreABC || `{escaped}`, {{
        add_classes: true,
        staffwidth: w,
        paddingleft: 10,
        paddingright: 10,
        paddingtop: 6,
        paddingbottom: 18,
        wrap: {{ minSpacing: 1.5, maxSpacing: 2.7, preferredMeasuresPerLine: {measures} }}
      }});
    }})();
    </script>
    </body>
    </html>
    """
    if responsive:
        from song_coach_score import render_score_document
        render_score_document(doc, follow=score_follow)
    else:
        components.html(doc, height=frame_h, scrolling=True)


def _mission_example_type_label(variant: str) -> str:
    labels = {
        "normal": "Normal",
        "harder": "Harder",
        "easier": "Easier",
        "new": "New idea",
    }
    key = str(variant or "normal").strip().lower()
    return labels.get(key, key.title() or "Normal")


def render_mission_practice_lick_on_backing(
    st: Any,
    session_state: dict,
    *,
    applied_bpm: int,
    on_return_to_mission: Callable[[], None] | None = None,
) -> None:
    """Mission lick panel on Backing Jam — notation/TAB rebuilt from stored motif at current BPM."""
    try:
        from backing_session_route import mission_backing_ui_allowed

        if not mission_backing_ui_allowed(session_state):
            return
    except ImportError:
        try:
            from backing_context import get_backing_context

            ctx = get_backing_context(session_state)
            if ctx is None or str(ctx.source or "") != "mission":
                return
        except ImportError:
            pass
    try:
        # 2 / 3-chord Mission: show the span example (its own payload), never the one-chord lick.
        from mission_span_backing import active_span_backing, render_span_lick_on_backing

        if active_span_backing(session_state):
            _live_pk = str(
                session_state.get("improv_mission_concert_key") or session_state.get("concert_key") or ""
            ).strip()
            _shown = render_span_lick_on_backing(st, session_state, applied_bpm=int(applied_bpm), concert_key=_live_pk)
            if _shown and on_return_to_mission is not None and st.button(
                "↩ Return to Mission", key="improv_span_mission_return", use_container_width=True
            ):
                on_return_to_mission()
            return
    except ImportError:
        pass
    payload = mission_practice_lick_payload(session_state)
    if not payload:
        return
    # Issue 85: the instrument selected now, not the one the lick was sent to Backing with (the panel kept
    # "Guitar" and its TAB after a switch to Alto Saxophone).
    inst = str(session_state.get("instrument") or payload.get("instrument") or "Piano")
    motif = dict(payload.get("motif") or {})
    concert_chord = str(motif.get("_concert_chord") or payload.get("chord") or "").strip()
    display_chord = ""
    sm = None
    try:
        from mission_projection_state import resolve_mission_projection_state

        sm = session_state.get("_improv_mission_section_map")
        if not isinstance(sm, list):
            try:
                from creative_chord_selection_authority import read_mission_section_map_from_session

                sm = read_mission_section_map_from_session(session_state)
            except ImportError:
                sm = None
        proj = resolve_mission_projection_state(
            session_state,
            section_map=sm if isinstance(sm, list) else None,
            fallback_key=str(payload.get("key_center") or session_state.get("display_key") or "C"),
        )
        if proj.concert_chord:
            concert_chord = proj.concert_chord
        display_chord = str(proj.display_chord or "").strip()
        concert_key_from_proj = str(proj.concert_key or "").strip()
        if concert_key_from_proj:
            session_state["_mission_projection_concert_key"] = concert_key_from_proj
    except ImportError:
        display_chord = ""
    if not display_chord:
        try:
            from effective_practice_context import musician_facing_chart_key, musician_facing_chord

            concert_key = str(
                session_state.get("_mission_projection_concert_key")
                or session_state.get("improv_mission_concert_key")
                or session_state.get("concert_key")
                or payload.get("key_center")
                or "C"
            ).strip() or "C"
            chart_key = musician_facing_chart_key(session_state, concert_key)
            src = concert_chord or str(payload.get("chord") or "")
            display_chord = musician_facing_chord(src, concert_key=concert_key, chart_key=chart_key)
        except ImportError:
            display_chord = concert_chord or str(payload.get("chord") or "")
    chord = display_chord or concert_chord or str(payload.get("chord") or "")
    concert_key = str(
        session_state.get("_mission_projection_concert_key")
        or session_state.get("improv_mission_concert_key")
        or session_state.get("concert_key")
        or payload.get("key_center")
        or "C"
    ).strip() or "C"
    key_center = str(payload.get("key_center") or concert_key or "C")
    try:
        from effective_practice_context import musician_facing_chart_key

        key_center = musician_facing_chart_key(session_state, concert_key) or key_center
    except ImportError:
        pass
    song = str(payload.get("song_title") or "")
    section = str(payload.get("section_label") or "")
    level = str(payload.get("level") or "")
    example_type = _mission_example_type_label(str(payload.get("example_variant") or "normal"))
    out = None
    try:
        from improvisation_missions import mission_example_for_display
        from mission_projection_state import project_complete_mission_example

        example = MissionExample(
            mission=str(payload.get("mission_title") or ""),
            variant=str(payload.get("example_variant") or "normal"),
            chord=concert_chord or str(payload.get("_concert_chord") or payload.get("chord") or ""),
            section=section,
            song_title=song,
            display_key=key_center,
            concert_key=concert_key,
            instrument=inst,
            level=level,
            focus="",
            motif=motif,
            abc=str(payload.get("abc") or ""),
            tab=str(payload.get("tab") or ""),
            piano_html="",
            why="",
            practice_steps=[],
            insight=chord_coach_insight(
                concert_chord or chord,
                key_center=concert_key,
                instrument=inst,
                level=level,
            ),
            show_tab=True,
            show_piano=False,
        )
        projected = project_complete_mission_example(
            session_state,
            example,
            instrument=inst,
            bpm=int(applied_bpm),
            section_map=sm if isinstance(sm, list) else None,
        )
        if projected is None:
            projected = mission_example_for_display(
                example,
                instrument=inst,
                bpm=int(applied_bpm),
                song_concert_key=concert_key,
                session_state=session_state,
                authoritative_concert_key=concert_key,
                authoritative_display_key=key_center,
            )
        if projected is not None:
            motif_out = dict(projected.motif or {})
            insight = getattr(projected, "insight", None)
            chord = str(
                display_chord
                or motif_out.get("chord")
                or getattr(insight, "chord", "")
                or chord
            )
            out = {
                "motif": motif_out,
                "abc": projected.abc,
                "tab": projected.tab,
            }
    except Exception:
        out = None
    if out is None:
        out = rebuild_mission_outputs(
            motif,
            chord=chord,
            instrument=inst,
            key_center=key_center,
            bpm=int(applied_bpm),
            song_display_key=key_center,
            song_concert_key=concert_key,
        )
    family = instrument_family(inst)
    st.markdown("---")
    head_l, head_r = st.columns([3, 1])
    with head_l:
        st.markdown(f"#### {CREATIVE_TOOL_ICONS['Missions']} Mission Practice")
        st.caption("You are still in your mission — loop the backing and work this lick at any tempo.")
    with head_r:
        if on_return_to_mission and st.button(
            feature_label("mission", "Return to Mission"),
            key="mission_practice_return_to_mission",
            type="primary",
            use_container_width=True,
        ):
            on_return_to_mission()
    st.markdown(
        f'<div class="ui-card soft" style="border-left:4px solid #8b5cf6;">'
        f'<p class="ui-card-sub">'
        f"<strong>Song</strong> {html.escape(song)} · "
        f"<strong>Section</strong> {html.escape(section)} · "
        f"<strong>Chord</strong> {html.escape(chord)} · "
        f"<strong>Instrument</strong> {html.escape(inst)} · "
        f"<strong>Difficulty</strong> {html.escape(level_label(level))} · "
        f"<strong>Example</strong> {html.escape(example_type)} · "
        f"Groove {html.escape(str(payload.get('groove') or 'Auto'))} · "
        f"Meter {html.escape(str(payload.get('meter') or '4/4'))}"
        f"</p></div>",
        unsafe_allow_html=True,
    )
    from phrase_measure_format import format_phrase_notes_by_measure

    st.markdown(
        f"**Notes:** `{format_phrase_notes_by_measure(out['motif'])}` · "
        f"**Rhythm:** `{out['motif'].get('rhythm', '')}`"
    )
    if out.get("abc"):
        st.markdown("**Sheet music** (updates when you change tempo)")
        n_notes = len(out["motif"].get("notes") or [])
        staff_h = min(720, max(360, 280 + n_notes * 14))
        lick_abc, expression_note = _focus_expression_abc(
            session_state, out["abc"], out["motif"], instrument=inst, level=level
        )
        if expression_note:
            st.caption(expression_note)
        _render_motif_sheet_music(st, lick_abc, height=staff_h)
    if family == "guitar" and out.get("tab"):
        st.markdown("**Guitar TAB**")
        st.code(out["tab"], language=None)
    if family == "wind":
        st.markdown("**Phrasing**")
        for line in wind_phrasing_lines(inst, out["motif"]):
            st.markdown(f"- {line}")


def _on_mission_pick_change() -> None:
    import streamlit as st

    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(st.session_state, "workflow_selected")
    except Exception:
        pass
    try:
        from creative_mission_config_persistence import handle_user_mission_pick_change

        handle_user_mission_pick_change(st.session_state)
    except ImportError:
        pick = str(st.session_state.get("improv_mission_pick") or "").strip()
        if pick:
            st.session_state["improv_active_mission"] = pick


def _chords_identity_equal(left: str, right: str) -> bool:
    """True when two chord labels are the same musical identity (ignore display spelling noise)."""
    a = str(left or "").strip()
    b = str(right or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    try:
        from music_theory import normalize_chord_for_theory, normalize_root, split_chord

        na = normalize_chord_for_theory(a)
        nb = normalize_chord_for_theory(b)
        if na and nb and na == nb:
            return True
        ra, qa = split_chord(na or a)
        rb, qb = split_chord(nb or b)
        return bool(ra and rb and normalize_root(ra) == normalize_root(rb) and str(qa) == str(qb))
    except Exception:
        return False


def _song_titles_compatible(stored: str, live: str) -> bool:
    a = str(stored or "").strip()
    b = str(live or "").strip()
    if not a or not b or a == b:
        return True

    def _core(value: str) -> str:
        return value.split("—")[0].split(" - ")[0].strip().casefold()

    return (
        _core(a) == _core(b)
        or a.casefold() in b.casefold()
        or b.casefold() in a.casefold()
    )


def _example_matches_active_context(
    example: MissionExample,
    *,
    mission: str,
    cur_chord: str,
    section_label: str,
    song_title: str = "",
) -> bool:
    if str(example.mission or "").strip() != str(mission or "").strip():
        return False
    if not _song_titles_compatible(str(example.song_title or ""), song_title):
        return False
    # Chord identity must match across enharmonic spellings and concert vs Shape projection
    # of the same selection (e.g. stored concert Dm vs UI Em under Guitar Shape).
    cur = str(cur_chord or "").strip()
    candidates: list[str] = [str(example.chord or "").strip()]
    motif = example.motif if isinstance(example.motif, dict) else {}
    concert_stored = str(motif.get("_concert_chord") or "").strip()
    if concert_stored:
        candidates.append(concert_stored)
    chord_ok = any(_chords_identity_equal(c, cur) for c in candidates if c)
    if not chord_ok:
        ck = str(example.concert_key or "").strip()
        dk = str(example.display_key or "").strip()
        base = concert_stored or (candidates[0] if candidates else "")
        if base and ck and dk:
            try:
                from effective_practice_context import musician_facing_chord

                facing = musician_facing_chord(base, concert_key=ck, chart_key=dk)
                chord_ok = _chords_identity_equal(facing, cur) or _chords_identity_equal(base, cur)
            except ImportError:
                chord_ok = _chords_identity_equal(base, cur)
            except Exception:
                chord_ok = _chords_identity_equal(base, cur)
        elif base:
            chord_ok = _chords_identity_equal(base, cur)
    if not chord_ok:
        return False
    ex_sec = str(example.section or "").strip()
    cur_sec = str(section_label or "").strip()
    if ex_sec and cur_sec and ex_sec != cur_sec:
        return False
    return True


def _canonical_mission_example_fingerprint(session_state: dict) -> str:
    try:
        from creative_mission_artifact_persistence import canonical_mission_artifact_value
        from improvisation_missions import mission_example_fingerprint

        raw = canonical_mission_artifact_value(session_state, MISSION_EXAMPLE_KEY)
        if not isinstance(raw, dict):
            return ""
        ctx = ImprovSessionContext(
            song_title=str(session_state.get("song") or "Song"),
            artist=str(session_state.get("artist") or ""),
            key_center=str(session_state.get("concert_key") or session_state.get("display_key") or "C"),
            display_key=str(session_state.get("display_key") or "C"),
            instrument=str(session_state.get("instrument") or "Guitar"),
            level=str(session_state.get("level") or "Intermediate"),
            focus=str(session_state.get("focus") or "Improvisation"),
            sections={},
        )
        loaded = load_mission_example(session_state | {MISSION_EXAMPLE_KEY: raw}, ctx)
        return mission_example_fingerprint(loaded) if loaded else ""
    except Exception:
        return ""


def _h1_pipeline_trace(session_state: dict, stage: str, **extra: Any) -> None:
    """Append one Generate-pipeline snapshot when H1_GENERATE_PIPELINE_TRACE=1."""
    import json
    import os
    import time

    root = str(os.environ.get("MUSIC_APP_DATA_DIR") or "").strip()
    forced = str(os.environ.get("H1_GENERATE_PIPELINE_TRACE") or "").strip() in {"1", "true", "True"}
    hotfix = "hotfix" in root.replace("\\", "/").lower()
    if not root or not (forced or hotfix):
        return
    click = session_state.get("_mission_chord_click_authority")
    click_d = click if isinstance(click, dict) else {}
    blob_sym = ""
    blob_idx: Any = None
    try:
        from music_workflow_state_store import get_active_workflow_pointer, get_workflow_blob

        ptr = get_active_workflow_pointer(session_state)
        blob = (
            get_workflow_blob(session_state, ptr.workflow_owner, ptr.workflow_session_id)
            if ptr
            else None
        )
        if blob is not None:
            blob_sym = str(blob.selected_chord_symbol or "")
            blob_idx = blob.selected_chord_index
    except Exception:
        pass
    stored = session_state.get(MISSION_EXAMPLE_KEY)
    stored_chord = ""
    if isinstance(stored, dict):
        stored_chord = str(stored.get("chord") or "")
    snap = session_state.get(MISSIONS_GENERATE_CONTEXT_KEY)
    snap_chord = ""
    snap_idx: Any = None
    if isinstance(snap, dict):
        snap_chord = str(snap.get("cur_chord") or "")
        snap_idx = snap.get("chord_idx")
    rec = {
        "t": time.time(),
        "stage": stage,
        "ii_selected_chord": session_state.get(II_SELECTED_CHORD),
        "ii_selected_section": session_state.get(II_SELECTED_SECTION),
        "ii_selected_chord_index": session_state.get(II_SELECTED_CHORD_INDEX),
        "click_chord": click_d.get("chord"),
        "click_section": click_d.get("section"),
        "click_index": click_d.get("chord_index"),
        "click_practice_key": click_d.get("practice_key"),
        "practice_key": str(
            session_state.get("display_key") or session_state.get("concert_key") or ""
        ),
        "blob_chord": blob_sym,
        "blob_index": blob_idx,
        "snap_chord": snap_chord,
        "snap_idx": snap_idx,
        "stored_example_chord": stored_chord,
        **{k: v for k, v in extra.items() if v is not None},
    }
    try:
        path = os.path.join(root, "_h1_generate_pipeline.jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
    except Exception:
        pass


def _record_mission_example_gen_diag(
    session_state: dict,
    *,
    variant: str,
    prior: MissionExample | None,
    example: MissionExample,
    prev_fp: str,
    prev_mat: str,
    gen_fp: str,
    retries: int,
    retried: bool,
) -> None:
    gen_mat = motif_material_fingerprint(example.motif)
    stored_raw = session_state.get(MISSION_EXAMPLE_KEY)
    stored_mat = ""
    if isinstance(stored_raw, dict):
        stored_mat = str(stored_raw.get("material_fp") or "")
    canon_fp = _canonical_mission_example_fingerprint(session_state)
    diag = {
        "callback": f"mission_example_generate_{variant}",
        "callback_fired": True,
        "variant": variant,
        "previous_fp": prev_fp,
        "generated_fp": gen_fp,
        "stored_artifact_fp": gen_fp,
        "canonical_artifact_fp": canon_fp,
        "previous_material_fp": prev_mat,
        "generated_material_fp": gen_mat,
        "stored_material_fp": stored_mat or gen_mat,
        "loaded_fp": gen_fp,
        "displayed_fp": gen_fp,
        "displayed_material_fp": gen_mat,
        "retried": retried,
        "retry_count": retries,
        "artifact_overwritten": False,
    }
    session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = diag
    session_state[MISSION_NEW_IDEA_DIAG_KEY] = dict(diag)


def _normalize_section_map_for_generate(raw: Any) -> list[tuple[str, list[str]]]:
    if isinstance(raw, dict):
        return [(str(k), list(v)) for k, v in raw.items() if isinstance(v, list)]
    if not isinstance(raw, list):
        return []
    out: list[tuple[str, list[str]]] = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) >= 2 and isinstance(item[1], list):
            out.append((str(item[0]), list(item[1])))
    return out


def _sync_missions_session_from_improv_ctx(
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    *,
    section_map: dict[str, list[str]] | None,
) -> None:
    session_state.setdefault("song", improv_ctx.song_title)
    session_state.setdefault("artist", improv_ctx.artist)
    session_state.setdefault("display_key", improv_ctx.display_key)
    session_state.setdefault("concert_key", improv_ctx.key_center)
    session_state.setdefault("instrument", improv_ctx.instrument)
    session_state.setdefault("level", improv_ctx.level)
    session_state.setdefault("focus", improv_ctx.focus)
    # home_sections must stay catalog-original pitch. Concert/practice section maps
    # must never be written back here — that caused Bm→Dm overlay to run twice (Fm).
    if not session_state.get("home_sections"):
        if section_map and isinstance(section_map, list):
            session_state.setdefault(
                "home_sections",
                {str(label): list(chs) for label, chs in section_map if isinstance(chs, list)},
            )
        elif section_map and isinstance(section_map, dict):
            session_state.setdefault(
                "home_sections",
                {k: list(v) for k, v in section_map.items()},
            )
        elif improv_ctx.sections and isinstance(improv_ctx.sections, dict):
            session_state.setdefault(
                "home_sections",
                {k: list(v) for k, v in improv_ctx.sections.items()},
            )


def _stash_missions_generate_context(
    session_state: dict,
    *,
    improv_ctx: ImprovSessionContext,
    section_map: list[tuple[str, list[str]]],
    mission: str,
    cur_chord: str,
    section_label: str,
    chord_idx: int,
    live_inst: str,
    live_level: str,
    live_focus: str,
    bpm: int,
) -> None:
    session_state[MISSIONS_GENERATE_CONTEXT_KEY] = {
        "mission": mission,
        "cur_chord": cur_chord,
        "section_label": section_label,
        "chord_idx": int(chord_idx),
        "live_inst": live_inst,
        "live_level": live_level,
        "live_focus": live_focus,
        "bpm": int(bpm),
        "key_center": str(improv_ctx.key_center or ""),
        "chart_key": str(improv_ctx.display_key or ""),
        "improv_ctx": {
            "song_title": improv_ctx.song_title,
            "artist": improv_ctx.artist,
            "key_center": improv_ctx.key_center,
            "display_key": improv_ctx.display_key,
            "instrument": improv_ctx.instrument,
            "level": improv_ctx.level,
            "focus": improv_ctx.focus,
            "bpm": improv_ctx.bpm,
            "style_label": str(improv_ctx.style_label or ""),
            "sections": _normalize_section_map_for_generate(section_map),
        },
    }
    _h1_pipeline_trace(
        session_state,
        "stash_generate_context",
        cur_chord=cur_chord,
        chord_idx=int(chord_idx),
        section_label=section_label,
    )


def _improv_ctx_from_generate_context(session_state: dict) -> ImprovSessionContext | None:
    snap = session_state.get(MISSIONS_GENERATE_CONTEXT_KEY)
    if not isinstance(snap, dict):
        return None
    raw = snap.get("improv_ctx")
    if not isinstance(raw, dict):
        return None
    sections_raw = raw.get("sections")
    sections: dict[str, list[str]] = {}
    if isinstance(sections_raw, list):
        for item in sections_raw:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                sections[str(item[0])] = list(item[1])
    elif isinstance(sections_raw, dict):
        sections = {str(k): list(v) for k, v in sections_raw.items() if isinstance(v, list)}
    return ImprovSessionContext(
        song_title=str(raw.get("song_title") or "Song"),
        artist=str(raw.get("artist") or ""),
        key_center=str(raw.get("key_center") or raw.get("display_key") or "C"),
        display_key=str(raw.get("display_key") or "C"),
        instrument=str(snap.get("live_inst") or raw.get("instrument") or "Guitar"),
        level=str(snap.get("live_level") or raw.get("level") or "Intermediate"),
        focus=str(snap.get("live_focus") or raw.get("focus") or "Improvisation"),
        sections={str(k): list(v) for k, v in sections.items() if isinstance(v, list)},
        bpm=int(snap.get("bpm") or raw.get("bpm") or 100),
        style_label=str(raw.get("style_label") or ""),
        progression_flat=[],
        section_order=list(sections.keys()),
    )


def _mission_improv_ctx_from_session(session_state: dict) -> ImprovSessionContext | None:
    from improvisation_motif import flatten_section_map, resolve_improv_sections

    song_title = str(session_state.get("song") or "Song")
    artist = str(session_state.get("artist") or "")
    concert_key = _authoritative_practice_chart_key(
        session_state,
        str(session_state.get("display_key") or session_state.get("chart_key") or "C"),
    )
    try:
        from effective_practice_context import musician_facing_chart_key

        chart_key = musician_facing_chart_key(session_state, concert_key)
    except ImportError:
        chart_key = concert_key
    ctx = ImprovSessionContext(
        song_title=song_title,
        artist=artist,
        key_center=concert_key,
        display_key=chart_key,
        instrument=str(session_state.get("instrument") or "Guitar"),
        level=str(session_state.get("level") or "Intermediate"),
        focus=str(session_state.get("focus") or "Improvisation"),
        sections={},
        bpm=int(session_state.get("backing_track_bpm") or 100),
        style_label=str(
            session_state.get("genre")
            or (session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}).get("genre")
            or ""
        ),
        progression_flat=[],
    )
    home = session_state.get("home_sections")
    if isinstance(home, dict) and home:
        ctx.sections = {str(k): list(v) for k, v in home.items() if isinstance(v, list)}
        ctx.progression_flat = flatten_sections(ctx.sections)
    section_map = resolve_improv_sections(session_state, ctx)
    if section_map:
        ctx.sections = {label: list(chs) for label, chs in section_map}
        ctx.progression_flat = flatten_section_map(section_map)
    return ctx


def _run_mission_example_generate(session_state: dict, variant: str) -> None:
    practice_key_before = str(
        session_state.get("display_key") or session_state.get("concert_key") or ""
    ).strip()
    try:
        from music_workflow_pending_backing_handoff import clear_stale_backing_handoff_for_mission_example_generate

        clear_stale_backing_handoff_for_mission_example_generate(session_state)
    except ImportError:
        pass
    from improvisation_motif import flatten_section_map, resolve_improv_sections
    from improvisation_missions import (
        generate_mission_example,
        generate_mission_example_distinct,
        load_mission_example,
        mission_example_artifact_id,
        mission_example_fingerprint,
        motif_material_fingerprint,
    )

    snap = session_state.get(MISSIONS_GENERATE_CONTEXT_KEY)
    _h1_pipeline_trace(session_state, "A_generate_enter")
    improv_ctx = _improv_ctx_from_generate_context(session_state)
    if improv_ctx is None:
        improv_ctx = _mission_improv_ctx_from_session(session_state)
    if improv_ctx is None:
        session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = {
            "callback": f"mission_example_generate_{variant}",
            "callback_fired": True,
            "abort": "no_improv_ctx",
            "practice_key_before": practice_key_before,
            "practice_key_after": str(session_state.get("display_key") or ""),
        }
        _h1_pipeline_trace(session_state, "ABORT_no_improv_ctx")
        return

    session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = {
        "callback": f"mission_example_generate_{variant}",
        "callback_fired": True,
        "practice_key_before": practice_key_before,
    }

    concert, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    improv_ctx.key_center = concert
    improv_ctx.display_key = chart_key

    if isinstance(snap, dict):
        snap_concert = str(snap.get("key_center") or (snap.get("improv_ctx") or {}).get("key_center") or "").strip()
        snap_chart = str(snap.get("chart_key") or (snap.get("improv_ctx") or {}).get("display_key") or "").strip()
        if (snap_concert and snap_concert != concert) or (snap_chart and snap_chart != chart_key):
            # Shape/Written or Practice Key changed since stash — drop stale projected chord.
            session_state.pop(MISSIONS_GENERATE_CONTEXT_KEY, None)
            snap = None

    if isinstance(snap, dict) and snap.get("cur_chord"):
        cur_chord = str(snap.get("cur_chord"))
        section_label = str(snap.get("section_label") or "Progression")
        mission = str(snap.get("mission") or "").strip()
        chord_idx = int(snap.get("chord_idx") or 0)
        live_inst = str(snap.get("live_inst") or improv_ctx.instrument)
        live_level = str(snap.get("live_level") or improv_ctx.level)
        live_focus = str(snap.get("live_focus") or improv_ctx.focus)
        bpm = int(snap.get("bpm") or improv_ctx.bpm or 100)
        section_map_raw = snap.get("improv_ctx", {}).get("sections")
        section_map_norm = _normalize_section_map_for_generate(section_map_raw)
        chords = flatten_section_map(section_map_norm) if section_map_norm else list(improv_ctx.progression_flat or [])
        _h1_pipeline_trace(
            session_state,
            "B_snap_loaded",
            cur_chord=cur_chord,
            chord_idx=chord_idx,
            section_label=section_label,
        )
    else:
        section_map = resolve_improv_sections(session_state, improv_ctx)
        chords = flatten_section_map(section_map) if section_map else []
        cur_chord = ""
        chord_idx = 0
        section_label = str(session_state.get(II_SELECTED_SECTION) or "Progression")
        mission = str(
            session_state.get("improv_mission_pick")
            or session_state.get("improv_active_mission")
            or ""
        ).strip()
        live_inst = str(session_state.get("instrument") or improv_ctx.instrument)
        live_level = str(session_state.get("level") or improv_ctx.level)
        live_focus = str(session_state.get("focus") or improv_ctx.focus)
        bpm = int(session_state.get("backing_track_bpm") or improv_ctx.bpm or 100)
        if chords:
            _ensure_chord_selection(session_state, chords, section_map)
            cur_chord, chord_idx = _selected_chord(session_state, chords, section_map)

    try:
        from mission_workflow_context import resolve_missions_section_map

        auth_section_map, _auth_owner = resolve_missions_section_map(session_state, improv_ctx)
    except ImportError:
        auth_section_map = resolve_improv_sections(session_state, improv_ctx)
    # Prefer live concert map identity over a sealed projected snap chord.
    sealed_from_snap = False
    if auth_section_map:
        auth_chords = flatten_section_map(auth_section_map)
        if auth_chords:
            _ensure_chord_selection(session_state, auth_chords, auth_section_map)
            try:
                from creative_chord_selection_authority import resolve_authoritative_chord_selection

                cur_chord, section_label, chord_idx = resolve_authoritative_chord_selection(
                    session_state, auth_section_map
                )
            except ImportError:
                cur_chord, chord_idx = _selected_chord(session_state, auth_chords, auth_section_map)
                section_label = str(session_state.get(II_SELECTED_SECTION) or section_label)
            chords = auth_chords
            # Keep the committed click/live symbol. Replacing it with the chord at a
            # sticky index was wiping Em clicks with a leftover G slot.
            if not cur_chord:
                try:
                    from creative_chord_selection_authority import section_chord_at_global_index

                    at_sec, at_ch = section_chord_at_global_index(auth_section_map, int(chord_idx))
                    if at_ch:
                        cur_chord = at_ch
                        if at_sec:
                            section_label = at_sec
                except ImportError:
                    pass
            _h1_pipeline_trace(
                session_state,
                "C_after_resolve_authoritative",
                cur_chord=cur_chord,
                chord_idx=chord_idx,
                section_label=section_label,
            )

    auth_ch = ""
    try:
        from creative_chord_selection_authority import read_authoritative_mission_chord_selection

        auth_ch, auth_sec, auth_idx = read_authoritative_mission_chord_selection(
            session_state, auth_section_map if auth_section_map else None
        )
        if auth_ch:
            cur_chord = auth_ch
            section_label = auth_sec or section_label
            chord_idx = int(auth_idx)
            if auth_section_map:
                try:
                    from creative_chord_selection_authority import global_chord_index_for_section_chord

                    mapped = global_chord_index_for_section_chord(
                        auth_section_map, section_label, auth_ch
                    )
                    if mapped is not None:
                        chord_idx = int(mapped)
                except ImportError:
                    pass
    except ImportError:
        pass
    _h1_pipeline_trace(
        session_state,
        "D_after_read_authoritative",
        cur_chord=cur_chord,
        chord_idx=chord_idx,
        section_label=section_label,
        auth_ch=auth_ch or None,
    )

    try:
        from mission_projection_state import resolve_mission_projection_state
        from creative_chord_selection_authority import read_mission_section_map_from_session

        live_map = auth_section_map or read_mission_section_map_from_session(session_state)
        proj = resolve_mission_projection_state(
            session_state,
            section_map=live_map if live_map else None,
            fallback_key=str(improv_ctx.key_center or concert or "C"),
        )
        if proj.concert_chord:
            if not cur_chord or proj.concert_chord == cur_chord:
                cur_chord = proj.concert_chord
                section_label = proj.section_label or section_label
                chord_idx = int(proj.chord_index)
        improv_ctx.key_center = proj.concert_key or improv_ctx.key_center
        improv_ctx.display_key = proj.chart_key or improv_ctx.display_key
    except ImportError:
        pass
    _h1_pipeline_trace(
        session_state,
        "E_after_projection",
        cur_chord=cur_chord,
        chord_idx=chord_idx,
        section_label=section_label,
    )

    if not chords:
        session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = {
            "callback": f"mission_example_generate_{variant}",
            "callback_fired": True,
            "abort": "no_chords",
            "improv_ctx_sections": bool(improv_ctx.sections),
            "home_sections": bool(session_state.get("home_sections")),
        }
        _h1_pipeline_trace(session_state, "ABORT_no_chords")
        return
    if not mission:
        session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = {
            "callback": f"mission_example_generate_{variant}",
            "callback_fired": True,
            "abort": "empty_chords_or_mission",
            "chords_n": len(chords),
            "mission": mission,
        }
        _h1_pipeline_trace(session_state, "ABORT_empty_mission", mission=mission, chords_n=len(chords))
        return

    focus_before = ""
    try:
        from song_creative_focus import read_song_creative_focus

        fb = read_song_creative_focus(session_state)
        if fb:
            focus_before = str(fb.get("selected_concert_chord") or "")
    except ImportError:
        pass

    prior = load_mission_example(session_state, improv_ctx)
    prev_fp = mission_example_fingerprint(prior)
    prev_mat = motif_material_fingerprint(prior.motif if prior else None)

    retries = 0
    retried = False
    _h1_pipeline_trace(
        session_state,
        "F_generate_input",
        cur_chord=cur_chord,
        chord_idx=chord_idx,
        section_label=section_label,
        variant=variant,
        prior_example_chord=str(getattr(prior, "chord", "") or ""),
    )
    from improvisation_missions import resolve_mission_difficulty_intent

    # C4 Slice 2: the button-press variant ("normal"/"easier"/"harder"/"new")
    # is a difficulty-state INTENT, not the final generation bucket. Resolve
    # it against the persisted (bucket, idea-index) state machine so Harder/
    # Easier move one bucket within the player Level (never escalate past
    # it), New Idea stays at the current bucket, and every one of these
    # presses explicitly varies the idea index — fixing the previous
    # behavior where Easier/Harder used a fixed, 100%-deterministic seed
    # and New Idea silently reset back to the "normal" bucket.
    intent = "generate" if variant == "normal" else variant
    bucket, idea_index = resolve_mission_difficulty_intent(
        session_state,
        mission=mission,
        chord=cur_chord,
        level=live_level,
        song_title=improv_ctx.song_title,
        intent=intent,
    )
    example, retries, retried = generate_mission_example_distinct(
        mission,
        improv_ctx=improv_ctx,
        chord=cur_chord,
        section=section_label,
        level=live_level,
        instrument=live_inst,
        focus=live_focus,
        variant=bucket,
        bpm=bpm,
        session_state=session_state,
        nonce_override=idea_index,
        prior_material_fp=prev_mat,
        max_attempts=8,
    )
    _h1_pipeline_trace(
        session_state,
        "H_generated_example",
        cur_chord=cur_chord,
        example_chord=str(getattr(example, "chord", "") or ""),
        example_section=str(getattr(example, "section", "") or ""),
        notes=list((getattr(example, "motif", {}) or {}).get("notes") or []),
        rhythm=str((getattr(example, "motif", {}) or {}).get("rhythm") or ""),
        rhythm_symbols=list((getattr(example, "motif", {}) or {}).get("rhythm_symbols") or []),
    )

    session_state["_mission_example_artifact_id"] = mission_example_artifact_id(
        session_state,
        mission=mission,
        chord=cur_chord,
        section=section_label,
        chord_index=int(chord_idx),
    )
    session_state.pop("_mission_example_last_transform", None)
    store_mission_example(
        session_state,
        example,
        persist_artifact=True,
        interaction=f"mission_example_generate_{variant}",
    )
    _h1_pipeline_trace(
        session_state,
        "I_after_store",
        cur_chord=cur_chord,
        example_chord=str(getattr(example, "chord", "") or ""),
    )
    try:
        from music_progress_activity import report_mission_started, mission_activity_context
        report_mission_started(session_state, mission_activity_context(session_state), mission)
    except Exception:
        pass
    gen_fp = mission_example_fingerprint(example)
    session_state["_song_coach_mission_generation_settings"] = (str(example.instrument),str(example.level),str(example.focus),str(improv_ctx.style_label or ""))
    session_state["_mission_example_output_fp"] = gen_fp
    session_state["_mission_example_material_fp"] = motif_material_fingerprint(example.motif)
    _record_mission_example_gen_diag(
        session_state,
        variant=variant,
        prior=prior,
        example=example,
        prev_fp=prev_fp,
        prev_mat=prev_mat,
        gen_fp=gen_fp,
        retries=retries,
        retried=retried,
    )
    diag = session_state.get(MISSION_EXAMPLE_GEN_DIAG_KEY) or {}
    if isinstance(diag, dict):
        diag["mission"] = mission
        diag["chord"] = cur_chord
        diag["section"] = section_label
        diag["used_generate_context"] = isinstance(snap, dict) and bool(snap.get("cur_chord"))
        diag["sealed_generate_context"] = sealed_from_snap
        diag["focus_chord_before"] = focus_before
        try:
            from song_creative_focus import read_song_creative_focus

            fa = read_song_creative_focus(session_state)
            diag["focus_chord_after"] = str(fa.get("selected_concert_chord") or "") if fa else focus_before
        except ImportError:
            diag["focus_chord_after"] = focus_before
        practice_after = _authoritative_practice_chart_key(session_state, improv_ctx.display_key)
        diag["parent_practice_key"] = practice_after
        diag["practice_key_before"] = str(diag.get("practice_key_before") or practice_after)
        diag["practice_key_after"] = practice_after
        diag["display_key_after"] = str(session_state.get("display_key") or "")
        diag["concert_key_after"] = str(session_state.get("concert_key") or "")
        diag["chart_key"] = str(improv_ctx.display_key or "")
        diag["example_chord"] = str(getattr(example, "chord", "") or "")
        session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = diag
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session_state, "creative")
    except ImportError:
        pass
    _h1_pipeline_trace(
        session_state,
        "K_after_save_snapshot",
        cur_chord=cur_chord,
        example_chord=str(getattr(example, "chord", "") or ""),
    )


def _finalize_mission_gen_callback(session_state: dict, variant: str) -> None:
    session_state[MISSIONS_LAST_EXAMPLE_CALLBACK_KEY] = f"mission_example_generate_{variant}"
    session_state[MISSION_EXAMPLE_FRESH_RUN_KEY] = True
    prior_notes = str(session_state.get("_missions_display_notes_before") or "")
    session_state["_missions_display_notes_before"] = prior_notes


def _on_mission_gen_normal() -> None:
    import streamlit as st

    ss = st.session_state
    token = f"normal:{ss.get('_script_run_seq')}"
    if ss.get("_mission_gen_applied") == token:
        return
    ss["_mission_gen_applied"] = token
    _run_mission_example_generate(ss, "normal")
    _finalize_mission_gen_callback(ss, "normal")


def _on_mission_gen_easier() -> None:
    import streamlit as st

    _run_mission_example_generate(st.session_state, "easier")
    _finalize_mission_gen_callback(st.session_state, "easier")


def _on_mission_gen_harder() -> None:
    import streamlit as st

    _run_mission_example_generate(st.session_state, "harder")
    _finalize_mission_gen_callback(st.session_state, "harder")


def _on_mission_gen_new_idea() -> None:
    import streamlit as st

    _run_mission_example_generate(st.session_state, "new")
    _finalize_mission_gen_callback(st.session_state, "new")


def _maybe_refresh_mission_example_outputs(
    session_state: dict,
    example: MissionExample,
    *,
    instrument: str,
    bpm: int,
) -> MissionExample:
    from improvisation_missions import mission_example_fingerprint, mission_example_for_display

    concert = str(
        example.concert_key
        or session_state.get("improv_song_concert_key")
        or ""
    ).strip()
    try:
        concert = _authoritative_practice_chart_key(session_state, concert or example.concert_key or example.display_key)
    except Exception:
        if not concert:
            concert = str(session_state.get("concert_key") or example.concert_key or example.display_key or "")
    try:
        from effective_practice_context import musician_facing_chart_key

        chart = musician_facing_chart_key(session_state, concert)
    except ImportError:
        chart = str(example.display_key or concert)
    try:
        from mission_projection_state import (
            example_needs_chart_reproject,
            project_complete_mission_example,
            resolve_mission_projection_state,
        )

        sm = session_state.get("_improv_mission_section_map")
        if not isinstance(sm, list):
            try:
                from creative_chord_selection_authority import read_mission_section_map_from_session

                sm = read_mission_section_map_from_session(session_state)
            except ImportError:
                sm = None
        proj = resolve_mission_projection_state(
            session_state,
            section_map=sm if isinstance(sm, list) else None,
            fallback_key=concert,
        )
        concert = proj.concert_key or concert
        chart = proj.chart_key or chart
        needs = example_needs_chart_reproject(example, proj)
        if needs:
            refreshed = project_complete_mission_example(
                session_state,
                example,
                instrument=instrument,
                bpm=bpm,
                section_map=sm if isinstance(sm, list) else None,
            )
            session_state["_mission_example_output_fp"] = mission_example_fingerprint(refreshed)
            try:
                from improvisation_missions import store_mission_example

                store_mission_example(
                    session_state,
                    refreshed,
                    persist_artifact=True,
                    interaction="mission_example_shape_reproject",
                )
            except Exception:
                pass
            return refreshed
        return example
    except ImportError:
        fp = mission_example_fingerprint(example)
        projected = str((example.motif or {}).get("_projected_display_key") or "")
        spell_fp = str((example.motif or {}).get("spelling_reference") or "")
        needs = (
            session_state.get("_mission_example_output_fp") != fp
            or not spell_fp
            or projected != str(chart or "")
            or str(example.concert_key or "") != str(concert or "")
        )
    if not needs:
        return example
    example.display_key = chart
    example.concert_key = concert
    refreshed = mission_example_for_display(
        example,
        instrument=instrument,
        bpm=bpm,
        song_concert_key=concert,
        session_state=session_state,
        authoritative_concert_key=concert,
        authoritative_display_key=str(chart or example.display_key or ""),
    )
    session_state["_mission_example_output_fp"] = mission_example_fingerprint(refreshed)
    try:
        from improvisation_missions import store_mission_example

        store_mission_example(
            session_state,
            refreshed,
            persist_artifact=True,
            interaction="mission_example_shape_reproject",
        )
    except Exception:
        pass
    return refreshed


def _render_mission_example_buttons_dev_panel(
    st_module: Any,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
) -> None:
    diag = dict(session_state.get(MISSION_EXAMPLE_GEN_DIAG_KEY) or {})
    loaded = load_mission_example(session_state, improv_ctx)
    loaded_fp = mission_example_fingerprint(loaded) if loaded else ""
    loaded_mat = motif_material_fingerprint(loaded.motif) if loaded else ""
    raw = session_state.get(MISSION_EXAMPLE_KEY)
    stored_mat = str((raw or {}).get("material_fp") or "") if isinstance(raw, dict) else ""
    st_module.markdown(
        f"<p style='font-size:0.72rem;color:#6b21a8;margin:0.15rem 0 0.5rem 0;'>"
        f"<strong>DEV example buttons</strong> · "
        f"callback: <code>{html.escape(str(session_state.get(MISSIONS_LAST_EXAMPLE_CALLBACK_KEY) or diag.get('callback') or '—'))}</code> · "
        f"abort: <code>{html.escape(str(diag.get('abort') or '—'))}</code> · "
        f"context: <code>{'yes' if session_state.get(MISSIONS_GENERATE_CONTEXT_KEY) else 'no'}</code><br/>"
        f"prev mat: <code>{html.escape(str(diag.get('previous_material_fp') or '—')[:12])}</code> · "
        f"gen mat: <code>{html.escape(str(diag.get('generated_material_fp') or stored_mat)[:12])}</code> · "
        f"stored mat: <code>{html.escape(stored_mat[:12] or '—')}</code> · "
        f"canon: <code>{html.escape(str(diag.get('canonical_artifact_fp') or _canonical_mission_example_fingerprint(session_state))[:12])}</code><br/>"
        f"loaded: <code>{html.escape(loaded_fp[:12] or '—')}</code> / "
        f"<code>{html.escape(loaded_mat[:12] or '—')}</code> · "
        f"display: <code>{html.escape(str(diag.get('displayed_material_fp') or loaded_mat)[:12])}</code> · "
        f"artifact id: <code>{html.escape(str(session_state.get('_mission_example_artifact_id') or '—')[:24])}</code> · "
        f"overwrite: <code>{diag.get('artifact_overwritten')}</code><br/>"
        f"notes before: <code>{html.escape(str(session_state.get('_missions_display_notes_before') or '—')[:40])}</code> · "
        f"notes now: <code>{html.escape(str(loaded.motif.get('display') if loaded else '—')[:40])}</code>"
        f"</p>",
        unsafe_allow_html=True,
    )


def _mission_improv_ctx_from_underlying_owner(
    session_state: dict,
    improv_ctx: ImprovSessionContext,
) -> ImprovSessionContext:
    """Bind Missions improv_ctx to the underlying active song — not leftover catalog Perfect.

    When Custom is Global Active, Missions must coach Trial (etc.), not a parked
    catalog selected_song. Practice Key comes from the Mission owner contract.
    """
    from dataclasses import replace

    try:
        from mission_owner_contract import (
            resolve_mission_owner_context,
            resolve_mission_underlying_practice_key,
            resolve_mission_written_key,
        )

        owner = resolve_mission_owner_context(session_state)
        practice = str(owner.practice_key or resolve_mission_underlying_practice_key(session_state) or "").strip()
        written = str(owner.written_key or resolve_mission_written_key(session_state, practice) or practice).strip()
    except ImportError:
        practice = str(improv_ctx.key_center or "").strip()
        written = str(improv_ctx.display_key or practice).strip()
        owner = None

    title = str(getattr(owner, "underlying_title", "") or "").strip() if owner else ""
    sections = dict(improv_ctx.sections or {})
    try:
        from songs.music_source import custom_progression_is_active
        from improvisation_motif import concert_song_sections_from_session

        if custom_progression_is_active(session_state):
            try:
                from custom_progression_lab import CPL_ACTIVE_KEY

                active = session_state.get(CPL_ACTIVE_KEY)
                if isinstance(active, dict):
                    title = str(active.get("name") or active.get("title") or title or "Custom").strip()
            except ImportError:
                pass
            concert_secs = concert_song_sections_from_session(session_state)
            if isinstance(concert_secs, dict) and concert_secs:
                sections = {str(k): list(v) for k, v in concert_secs.items() if isinstance(v, list)}
            # Clear stale catalog pick so later Mission paths don't reclaim Perfect.
            if str(session_state.get("active_catalog_pick_key") or "").strip() and not str(
                session_state.get("active_catalog_pick_key") or ""
            ).startswith("custom::"):
                # Keep pick for leave-restore, but mark Mission visit as custom-owned.
                session_state["_creative_visit_source"] = "missions"
            if practice:
                session_state["_creative_visit_practice_key"] = practice
                session_state["improv_mission_concert_key"] = practice
    except ImportError:
        pass

    if not title:
        title = str(improv_ctx.song_title or "Song").strip() or "Song"
    if not practice:
        practice = str(improv_ctx.key_center or "C").strip() or "C"
    if not written:
        written = practice

    return replace(
        improv_ctx,
        song_title=title,
        key_center=practice,
        display_key=written,
        sections=sections or dict(improv_ctx.sections or {}),
    )


def _tab_missions(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    bpm: int,
    on_open_backing: Callable[[], None] | None,
    on_open_practice: Callable[[], None] | None,
    on_open_analysis: Callable[[], None] | None = None,
) -> None:
    from music_dev_perf import dev_perf_span, render_dev_perf_caption

    from practice_setup_controls import (
        DEFAULT_INSTRUMENT_OPTIONS,
        render_setup_quick_controls,
    )

    try:
        improv_ctx = _mission_improv_ctx_from_underlying_owner(session_state, improv_ctx)
    except Exception:
        pass

    try:
        from song_creative_focus import hydrate_creative_pages_from_song_focus

        hydrate_creative_pages_from_song_focus(session_state, tab="Missions")
    except ImportError:
        pass

    try:
        from creative_mission_config_persistence import project_mission_config_from_canonical_before_widgets

        project_mission_config_from_canonical_before_widgets(session_state)
    except ImportError:
        pass

    try:
        from creative_mission_artifact_persistence import (
            CREATIVE_MISSION_ARTIFACT_USER_EVENT_KEY,
            project_mission_artifacts_from_canonical,
            should_skip_mission_artifact_projection,
        )
        from creative_tab_tool_persistence import selector_hydration_complete

        skip_project = bool(session_state.get(MISSION_EXAMPLE_FRESH_RUN_KEY))
        user_ev = session_state.get(CREATIVE_MISSION_ARTIFACT_USER_EVENT_KEY)
        if isinstance(user_ev, dict) and user_ev.get("field") == MISSION_EXAMPLE_KEY:
            skip_project = True
        if selector_hydration_complete(session_state) and not skip_project:
            if should_skip_mission_artifact_projection(session_state):
                try:
                    from music_dev_nav import dev_count

                    dev_count(session_state, "missions_artifact_project_skipped")
                except ImportError:
                    pass
            else:
                try:
                    from music_dev_nav import dev_count

                    dev_count(session_state, "missions_artifact_project")
                except ImportError:
                    pass
                with dev_perf_span(session_state, "missions_project_artifacts", st_module=st):
                    project_mission_artifacts_from_canonical(session_state, overwrite=False)
    except ImportError:
        pass

    st.markdown(creative_tool_heading_markdown("Missions"))
    _render_missions_route_dev_marker(
        st,
        session_state,
        renderer="_tab_missions",
        branch="missions_heading",
        extra={
            "studio_engaged": bool(session_state.get("_mission_recording_studio_engaged")),
            "has_target_chord_card": False,
        },
    )
    st.caption(
        f"Interactive coach for **{html.escape(improv_ctx.song_title)}** "
        f"({html.escape(improv_ctx.artist)})"
    )

    live_inst, live_level, live_focus = render_setup_quick_controls(
        st,
        session_state=session_state,
        key_prefix="improv_mission",
        instrument_options=DEFAULT_INSTRUMENT_OPTIONS,
        label="Instrument · level · focus",
        show_sync_caption=False,
    )
    # Practice Focus helper: filled once the Mission / scope / chord or span are known, so the
    # guidance is about *this* Mission rather than fixed per-focus copy.
    focus_slot = st.empty()
    _fill_mission_focus_slot(
        focus_slot, session_state, level=str(live_level or ""), instrument=str(live_inst or ""),
        focus=str(live_focus or ""),
    )

    from mission_span_ui import render_mission_target_scope, render_span_missions

    mission_scope = render_mission_target_scope(st, session_state)
    if mission_scope != SCOPE_SINGLE:
        # Multi-chord Missions run on the HarmonicSpan + span-motif engine; the single-chord
        # flow below (and its example / Backing state) is not touched in this scope.
        render_span_missions(
            st,
            session_state=session_state,
            improv_ctx=improv_ctx,
            scope=mission_scope,
            level=str(live_level or session_state.get("level") or "Intermediate"),
            instrument=str(live_inst or session_state.get("instrument") or ""),
            focus=str(live_focus or session_state.get("focus") or ""),
            bpm=bpm,
            focus_slot=focus_slot,
            on_open_backing=on_open_backing,
            on_open_analysis=on_open_analysis,
        )
        return

    mission_options = list(PRACTICE_MISSIONS)
    default_mission = session_state.get("improv_active_mission") or mission_options[0]
    if default_mission not in mission_options:
        default_mission = mission_options[0]
    mission_idx = mission_options.index(default_mission)

    mission = st.selectbox(
        "Choose a mission",
        mission_options,
        index=mission_idx,
        key="improv_mission_pick",
        on_change=_on_mission_pick_change,
    )
    mission = str(session_state.get("improv_mission_pick") or session_state.get("improv_active_mission") or mission_options[mission_idx])

    try:
        from music_workflow_song_practice import ensure_missions_parent_practice_key_hydrated

        ensure_missions_parent_practice_key_hydrated(session_state)
    except ImportError:
        try:
            from workflow_musical_authority import sync_song_improv_sections_to_practice_key

            sync_song_improv_sections_to_practice_key(session_state)
        except ImportError:
            pass

    concert_key, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    blob_key = str(improv_ctx.key_center or concert_key)
    try:
        from music_workflow_song_practice import resolve_song_practice_key_token

        committed = str(resolve_song_practice_key_token(session_state) or "").strip()
        if committed:
            blob_key = committed
    except ImportError:
        try:
            from workflow_key_identity import resolve_song_practice_key_identity

            ident = resolve_song_practice_key_identity(session_state)
            if ident is not None and str(ident.practice_key_token or "").strip():
                blob_key = str(ident.practice_key_token)
        except ImportError:
            pass
    try:
        from music_workflow_pending_song_practice_key_edit import overlay_sections_with_pending_practice_key

        if isinstance(improv_ctx.sections, dict) and improv_ctx.sections:
            overlayed = overlay_sections_with_pending_practice_key(
                session_state,
                dict(improv_ctx.sections),
                spelled_in_key=blob_key,
            )
            improv_ctx = replace(
                improv_ctx,
                sections=overlayed,
                key_center=concert_key,
                display_key=chart_key,
            )
        else:
            improv_ctx = replace(improv_ctx, key_center=concert_key, display_key=chart_key)
    except ImportError:
        improv_ctx = replace(improv_ctx, key_center=concert_key, display_key=chart_key)

    try:
        from active_musical_workflow_envelope import render_workflow_envelope_dev_panel

        render_workflow_envelope_dev_panel(st, session_state)
    except ImportError:
        pass

    try:
        from mission_workflow_context import resolve_missions_section_map

        section_map, _prog_owner = resolve_missions_section_map(session_state, improv_ctx)
    except ImportError:
        section_map = resolve_improv_sections(session_state, improv_ctx)
    if not section_map:
        section_map = resolve_improv_sections(session_state, improv_ctx)
    try:
        from creative_mission_config_persistence import IMPROV_MISSION_SECTION_MAP_SESSION_KEY

        session_state[IMPROV_MISSION_SECTION_MAP_SESSION_KEY] = section_map
    except ImportError:
        session_state["_improv_mission_section_map"] = section_map
    chords = flatten_section_map(section_map)
    if not chords:
        st.warning("Select a song with chords first (Song Selection or Custom Progression).")
        return

    _ensure_chord_selection(session_state, chords, section_map)
    cur_chord, chord_idx = _selected_chord(session_state, chords, section_map)
    section_label = str(session_state.get(II_SELECTED_SECTION) or "Progression")

    try:
        from mission_workflow_context import (
            reconcile_missions_workflow_context,
            render_mission_context_dev_panel,
        )

        section_map, _ = reconcile_missions_workflow_context(
            session_state,
            improv_ctx,
            mission=mission,
            cur_chord=cur_chord,
            section_label=section_label,
        )
        try:
            from music_workflow_pending_mission_envelope import (
                peek_pending_mission_envelope_reconciliation,
                request_pending_mission_envelope_rerun,
            )

            if peek_pending_mission_envelope_reconciliation(session_state):
                request_pending_mission_envelope_rerun(st, session_state)
        except ImportError:
            pass
        try:
            from creative_mission_config_persistence import IMPROV_MISSION_SECTION_MAP_SESSION_KEY

            session_state[IMPROV_MISSION_SECTION_MAP_SESSION_KEY] = section_map
        except ImportError:
            session_state["_improv_mission_section_map"] = section_map
        chords = flatten_section_map(section_map)
        _ensure_chord_selection(session_state, chords, section_map)
        cur_chord, chord_idx = _selected_chord(session_state, chords, section_map)
        section_label = str(session_state.get(II_SELECTED_SECTION) or "Progression")
        render_mission_context_dev_panel(st, session_state)
    except ImportError:
        pass

    # Same undeduped concert line as SBI — only when Custom is Global Active.
    # Catalog Missions keep the collapsed tap-map (a 32-chord Shape dump
    # made gate 6 click Gm while the example stayed on Bb).
    try:
        from songs.music_source import custom_progression_is_active
        from improvisation_motif import concert_song_sections_from_session

        if custom_progression_is_active(session_state):
            _mission_secs = concert_song_sections_from_session(session_state)
            if not _mission_secs and isinstance(getattr(improv_ctx, "sections", None), dict):
                _mission_secs = dict(improv_ctx.sections)
            if _mission_secs:
                render_creative_progression_block(
                    st,
                    session_state,
                    _mission_secs,
                    concert_key=concert_key,
                )
    except Exception:
        pass

    _render_section_chord_map(
        st,
        section_map,
        session_state,
        key_prefix="improv_mission",
        source_id=_improv_source_id(session_state, improv_ctx),
        key_center=concert_key,
        select_hint="Tap a chord to select mission target.",
    )
    cur_chord, chord_idx = _selected_chord(session_state, chords, section_map)
    section_label = str(session_state.get(II_SELECTED_SECTION) or "Progression")
    try:
        from mission_projection_state import resolve_mission_projection_state

        _proj = resolve_mission_projection_state(
            session_state,
            section_map=section_map,
            fallback_key=concert_key or blob_key,
        )
        cur_chord = _proj.concert_chord or cur_chord
        chord_idx = int(_proj.chord_index)
        section_label = _proj.section_label or section_label
        practice_key = _proj.concert_key
        chart_key = _proj.chart_key
        shown_chord = _proj.display_chord or cur_chord
    except ImportError:
        try:
            from music_workflow_pending_song_practice_key_edit import overlay_chord_with_pending_practice_key

            cur_chord = overlay_chord_with_pending_practice_key(
                session_state, cur_chord, spelled_in_key=blob_key
            )
        except ImportError:
            pass
        practice_key = _authoritative_practice_chart_key(session_state, improv_ctx.display_key)
        try:
            from effective_practice_context import musician_facing_chart_key, musician_facing_chord

            chart_key = musician_facing_chart_key(session_state, practice_key)
            shown_chord = musician_facing_chord(
                cur_chord,
                concert_key=practice_key,
                chart_key=chart_key,
            )
        except ImportError:
            shown_chord = cur_chord
            chart_key = practice_key
    hydrated_practice_key = _authoritative_practice_chart_key(
        session_state, blob_key or improv_ctx.display_key
    )
    if hydrated_practice_key:
        practice_key = hydrated_practice_key
        try:
            from effective_practice_context import musician_facing_chart_key

            chart_key = musician_facing_chart_key(session_state, practice_key)
        except ImportError:
            chart_key = practice_key
    # Missions caption must track the left-panel Practice Key the user just set.
    # Blob hydrate can lag a rerun behind the sidebar widget (Dm caption + Em/E sidebar).
    try:
        page = str(session_state.get("studio_page") or "").strip().lower()
        tab = str(
            session_state.get("improv_intelligence_tab")
            or session_state.get("creative_improv_intelligence_tab")
            or ""
        ).strip()
        live = str(
            session_state.get("display_key")
            or session_state.get("concert_key")
            or session_state.get("_pending_display_key")
            or ""
        ).strip()
        if page == "creative" and tab == "Missions" and live:
            from workflow_key_identity import normalize_user_practice_key_selection

            try:
                from music_theory import key_mode

                default_mode = key_mode(practice_key) or key_mode(blob_key) or "minor"
            except ImportError:
                default_mode = "minor"
            if default_mode not in {"major", "minor"}:
                default_mode = "minor"
            _t, _m, live_tok = normalize_user_practice_key_selection(
                live, default_mode=default_mode
            )
            if live_tok and live_tok != practice_key:
                practice_key = live_tok
                try:
                    from effective_practice_context import musician_facing_chart_key

                    chart_key = musician_facing_chart_key(session_state, practice_key)
                except ImportError:
                    chart_key = practice_key
    except ImportError:
        pass
    chart_note = ""
    if chart_key != practice_key:
        try:
            from music_theory import format_key_label_from_parts, split_key_center

            tonic, mode = split_key_center(chart_key)
            chart_label = format_key_label_from_parts(tonic, mode)
        except ImportError:
            chart_label = chart_key
        chart_note = f" · Charts in **{html.escape(chart_label)}**"
    _h1_pipeline_trace(
        session_state,
        "M_heading_render",
        cur_chord=cur_chord,
        shown_chord=shown_chord,
        section_label=section_label,
        chord_idx=chord_idx,
        practice_key=practice_key,
    )
    st.caption(
        f"Practice Key: **{html.escape(practice_key)}** · "
        f"Selected Mission Chord: **{html.escape(shown_chord)}** · "
        f"Section: **{html.escape(section_label)}**{chart_note}"
    )
    _fill_mission_focus_slot(
        focus_slot, session_state, level=str(live_level or ""), instrument=str(live_inst or ""),
        focus=str(live_focus or ""), mission=mission, scope="single", chord=str(shown_chord or ""),
    )

    _sync_missions_session_from_improv_ctx(session_state, improv_ctx, section_map=section_map)

    from improvisation_missions import mission_brief_for_practice

    st.markdown("##### Mission instructions")
    st.markdown(mission_brief_for_practice(mission))
    st.caption("Improvise freely — you are not required to copy any example notes.")

    session_state["improv_active_mission"] = mission
    try:
        from mission_practice_context import mark_mission_practice_context_dirty

        mark_mission_practice_context_dirty(session_state)
    except ImportError:
        pass

    def _open_mission_upload_analysis() -> None:
        if not on_open_analysis:
            return
        from mission_analysis_ui import prepare_mission_upload_from_missions

        session_state["improv_active_mission"] = mission
        prepare_mission_upload_from_missions(session_state)
        on_open_analysis()

    st.markdown("---")
    st.markdown("##### Optional example idea")
    st.caption(
        "This is one possible way to practice the mission. You may create your own notes and phrases."
    )

    _prior_loaded = load_mission_example(session_state, improv_ctx)
    session_state["_missions_display_notes_before"] = str(
        (_prior_loaded.motif.get("display") if _prior_loaded else "")
        or (session_state.get(MISSION_EXAMPLE_KEY) or {}).get("motif", {}).get("display")
        or ""
    )

    _stash_missions_generate_context(
        session_state,
        improv_ctx=improv_ctx,
        section_map=section_map,
        mission=mission,
        cur_chord=cur_chord,
        section_label=section_label,
        chord_idx=int(chord_idx),
        live_inst=live_inst,
        live_level=live_level,
        live_focus=live_focus,
        bpm=bpm,
    )

    with st.container(key="improv_mission_gen_actions"):
        g1, g2, g3, g4 = st.columns(4)
        with g1:
            # Prefer button return over on_click — Playwright clicks the return-True
            # path; on_click alone often misses (same as chord tiles).
            if st.button(
                action_label("sheet_music", "Generate Sheet Music"),
                key="improv_mission_gen",
                type="primary",
                use_container_width=True,
                on_click=_on_mission_gen_normal,
            ):
                _on_mission_gen_normal()
        with g2:
            if st.button(
                action_label("easier", "Easier example"),
                key="improv_mission_easier",
                use_container_width=True,
            ):
                _on_mission_gen_easier()
        with g3:
            if st.button(
                action_label("harder", "Harder example"),
                key="improv_mission_harder",
                use_container_width=True,
            ):
                _on_mission_gen_harder()
        with g4:
            if st.button(
                action_label("idea", "New idea"),
                key="improv_mission_new",
                use_container_width=True,
            ):
                _on_mission_gen_new_idea()

    if _improv_dev_mode(session_state, st):
        _render_mission_example_buttons_dev_panel(st, session_state, improv_ctx)

    example = load_mission_example(session_state, improv_ctx)
    if example and not _example_matches_active_context(
        example, mission=mission, cur_chord=cur_chord, section_label=section_label, song_title=improv_ctx.song_title
    ):
        # Fresh Generate in this run must still render — projection mismatch is
        # display-only and must not wipe a just-stored example.
        if not session_state.get(MISSION_EXAMPLE_FRESH_RUN_KEY):
            example = None

    pre_render_fp = str(session_state.get("_mission_example_output_fp") or "")
    raw_example = session_state.get(MISSION_EXAMPLE_KEY)
    pre_render_mat = ""
    if isinstance(raw_example, dict):
        pre_render_mat = str(raw_example.get("material_fp") or "")

    def _mission_backing_on_click(*, with_practice_lick: bool, widget_key: str) -> None:
        if not on_open_backing:
            return
        import streamlit as st

        from widget_callback_diagnostics import log_widget_callback_enter

        from music_workflow_mission_backing_click import (
            capture_mission_backing_click_intent,
        )

        log_widget_callback_enter(widget_key=widget_key, callback=_mission_backing_on_click)
        ss = st.session_state
        try:
            from mission_span_backing import clear_span_backing

            clear_span_backing(ss)  # a one-chord Jam loops the one Mission chord
        except ImportError:
            pass
        try:
            from creative_chord_selection_authority import read_authoritative_mission_chord_selection

            click_chord, click_section, click_idx = read_authoritative_mission_chord_selection(ss)
        except ImportError:
            click_chord = str(ss.get(II_SELECTED_CHORD) or cur_chord or "")
            click_section = str(ss.get(II_SELECTED_SECTION) or section_label or "")
            click_idx = int(ss.get(II_SELECTED_CHORD_INDEX, chord_idx))
        click_mission = str(
            ss.get("improv_mission_pick") or ss.get("improv_active_mission") or mission or ""
        ).strip()
        click_concert = str(improv_ctx.key_center or "").strip()
        try:
            from creative_key_sync import canonical_mission_practice_key

            click_concert = str(canonical_mission_practice_key(ss) or click_concert or "").strip()
        except ImportError:
            pass
        # Prefer live concert Practice over sticky/written pollution (Bb G for F).
        live_concert = str(
            ss.get("concert_key") or ss.get("practice_concert_key") or ""
        ).strip()
        if live_concert:
            try:
                from mission_owner_contract import _is_written_pollution

                if not click_concert or _is_written_pollution(ss, click_concert, live_concert):
                    click_concert = live_concert
            except ImportError:
                if not click_concert:
                    click_concert = live_concert
        capture_mission_backing_click_intent(
            ss,
            with_practice_lick=with_practice_lick,
            mission=click_mission,
            cur_chord=str(click_chord or ""),
            section_label=str(click_section or ""),
            chord_idx=int(click_idx),
            song_title=str(improv_ctx.song_title or ""),
            concert_key=click_concert,
            display_key=str(improv_ctx.display_key or ""),
        )
        try:
            from music_mission_backing_handoff_trace import log_mission_backing_click
            from music_workflow_pending_backing_handoff import (
                mission_backing_click_must_defer,
                resolve_backing_workflow_owner,
            )
            from session_widget_safe import widgets_likely_instantiated

            log_mission_backing_click(
                st.session_state,
                with_practice_lick=with_practice_lick,
                mission_id=click_mission,
                mission_session_id="",
                section=str(click_section or ""),
                chord=str(click_chord or ""),
                workflow_owner=resolve_backing_workflow_owner(st.session_state, backing_source="mission"),
                widgets_locked=widgets_likely_instantiated(st.session_state),
                mission_widgets_instantiated=bool(
                    session_state.get("_creative_mission_widgets_instantiated")
                ),
            )
            st.session_state["_mission_backing_click_must_defer"] = mission_backing_click_must_defer(
                st.session_state
            )
        except ImportError:
            pass

    def _on_plain_mission_backing() -> None:
        _mission_backing_on_click(with_practice_lick=False, widget_key="improv_mission_over_backing")

    def _on_practice_in_backing_jam() -> None:
        _mission_backing_on_click(with_practice_lick=True, widget_key="improv_mission_over_backing_bottom")

    if not example:
        if on_open_backing:
            try:
                from widget_callback_diagnostics import log_widget_callback_registration

                log_widget_callback_registration(
                    widget_key="improv_mission_over_backing",
                    callback=_on_plain_mission_backing,
                )
            except ImportError:
                pass
            pressed = st.button(
                nav_icon_button_label("backing") + " Jam",
                key="improv_mission_over_backing",
                type="primary",
                use_container_width=True,
                on_click=_on_plain_mission_backing,
            )
            if pressed:
                _on_plain_mission_backing()

    if on_open_analysis:
        pass  # optional recording expander rendered at bottom

    if not example:
        st.info(
            "Press **Generate Sheet Music** for optional inspiration tied to "
            f"**{html.escape(improv_ctx.song_title)}** — or improvise your own ideas."
        )
    else:
        example = _maybe_refresh_mission_example_outputs(
            session_state, example, instrument=live_inst, bpm=bpm
        )
        try:
            from improvisation_missions import ensure_mission_sheet_music_authority

            example = ensure_mission_sheet_music_authority(
                session_state,
                example,
                improv_ctx=improv_ctx,
                instrument=live_inst,
                bpm=bpm,
            )
        except ImportError:
            pass
        family = instrument_family(live_inst)

        st.markdown("##### Optional example (inspiration only)")
        example_heading_chord = shown_chord
        try:
            from mission_projection_state import display_chord_from_concert

            stored_concert = str(
                (example.motif or {}).get("_concert_chord") or example.chord or cur_chord or ""
            ).strip()
            if stored_concert == cur_chord:
                example_heading_chord = shown_chord
            else:
                example_heading_chord = display_chord_from_concert(
                    stored_concert or cur_chord,
                    concert_key=practice_key,
                    chart_key=chart_key,
                ) or shown_chord
        except ImportError:
            example_heading_chord = shown_chord
        if example_heading_chord:
            st.markdown(f"**Mission example · {html.escape(example_heading_chord)}**")
        notes_txt = _motif_display_text(example.motif if isinstance(example.motif, dict) else {})
        plain_notes = " – ".join(str(n) for n in (example.motif or {}).get("notes") or []) or notes_txt
        rhythm_txt = str((example.motif or {}).get("rhythm") or "").strip()
        if not rhythm_txt:
            rhythm_txt = " ".join(
                str(s) for s in list((example.motif or {}).get("rhythm_symbols") or []) if str(s).strip()
            )
        last_tx = str(
            session_state.get("_mission_example_last_transform")
            or (example.motif or {}).get("last_transform")
            or ""
        ).strip()
        st.markdown(
            f'<div id="mission-example-live" data-mission-example="1" '
            f'data-notes="{html.escape(plain_notes)}" '
            f'data-rhythm="{html.escape(rhythm_txt)}" '
            f'data-last-transform="{html.escape(last_tx)}"></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f"**Notes:** `{notes_txt}` · "
            f"**Rhythm:** `{rhythm_txt}`"
        )
        try:
            from improvisation_missions import mission_scale_label

            _scale_label, _scale_reason = mission_scale_label(example)
        except Exception:
            _scale_label, _scale_reason = "", ""
        if _scale_label:
            st.markdown(f"**Scale:** {html.escape(_scale_label)}", help=_scale_reason or None)
        st.markdown(f"**Why it works:** {example.why}")
        steps = list(example.practice_steps or [])
        live_steps = _practice_steps(
            str(example.mission or ""),
            str(live_level or example.level or ""),
            str(live_inst or example.instrument or ""),
            focus=str(live_focus or session_state.get("focus") or example.focus or ""),
        )
        if live_steps:
            steps = live_steps
        for step in steps:
            st.markdown(f"- {step}")

        st.markdown("**Transform idea**")
        transform_clicked = False

        def _on_change_rhythm() -> None:
            token = f"change_rhythm:{session_state.get('_script_run_seq')}"
            if session_state.get("_mission_rhythm_applied") == token:
                return
            session_state["_mission_rhythm_applied"] = token
            apply_mission_motif_transform(
                session_state, improv_ctx, "change_rhythm", bpm=bpm
            )
            try:
                from studio_page_persistence import save_page_snapshot

                save_page_snapshot(session_state, "creative")
            except ImportError:
                pass
            st.rerun()

        with st.container(key="improv_mission_transforms"):
            t1, t2, t3, t4 = st.columns(4)
            with t1:
                if st.button(action_label("sequence_up", "Sequence Up"), key="improv_mission_seq_up", use_container_width=True):
                    apply_mission_motif_transform(
                        session_state, improv_ctx, "sequence_up", bpm=bpm, key_center=practice_key
                    )
                    transform_clicked = True
            with t2:
                if st.button(action_label("sequence_down", "Sequence Down"), key="improv_mission_seq_down", use_container_width=True):
                    apply_mission_motif_transform(
                        session_state, improv_ctx, "sequence_down", bpm=bpm, key_center=practice_key
                    )
                    transform_clicked = True
            with t3:
                if st.button(action_label("reverse", "Reverse Order"), key="improv_mission_invert", use_container_width=True):
                    apply_mission_motif_transform(
                        session_state, improv_ctx, "invert", bpm=bpm, key_center=practice_key
                    )
                    transform_clicked = True
            with t4:
                if st.button(
                    action_label("rhythm", "Change Rhythm"),
                    key="improv_mission_change_rhythm",
                    use_container_width=True,
                    on_click=_on_change_rhythm,
                ):
                    _on_change_rhythm()
        _move_notice = session_state.pop("_mission_move_notice", None) if not transform_clicked else None
        if _move_notice:
            st.caption(str(_move_notice))
        if transform_clicked:
            try:
                from studio_page_persistence import save_page_snapshot

                save_page_snapshot(session_state, "creative")
            except ImportError:
                pass
            st.rerun()

        st.markdown("**Chord tones**")
        st.markdown("`" + " · ".join(example.insight.chord_tones) + "`")
        if family != "wind":
            st.markdown("**Suggested scales**")
            suggestions = example.insight.scale_suggestions or [
                build_scale_suggestion(label, reference_key=example.display_key)
                for label in example.insight.scales
            ]
            for suggestion in suggestions:
                st.markdown(format_scale_line(suggestion, example.insight.chord_tones))

        if example.abc:
            st.markdown("**Sheet music**")
            n_notes = len(example.motif.get("notes") or [])
            staff_h = min(720, max(360, 280 + n_notes * 14))
            mission_abc, expression_note = _focus_expression_abc(
                session_state, example.abc, example.motif, instrument=live_inst, level=live_level
            )
            if expression_note:
                st.caption(expression_note)
            _render_motif_sheet_music(st, mission_abc, height=staff_h)
            transfer_settings=(str(live_inst),str(live_level),str(live_focus),str(improv_ctx.style_label or ""))
            if (str(example.mission)==str(mission)
                    and tuple(session_state.get("_song_coach_mission_generation_settings") or ())==transfer_settings):
                from song_coach_idea import render_send_button
                render_send_button(st,session_state,example,source="mission",title=str(mission),
                    objective=str(mission),key=str(example.concert_key or improv_ctx.key_center or ""),
                    instrument=live_inst,widget_key="mission_send_song_coach",notation_abc=mission_abc)
            try:
                from suite_workspace import is_developer_mode_enabled

                if is_developer_mode_enabled(st=st):
                    diag = dict(session_state.get("_mission_notation_diag") or {})
                    if diag:
                        st.caption(
                            "DEV notation · "
                            f"concert_key={diag.get('concert_key')} · "
                            f"written_key={diag.get('written_key')} · "
                            f"chord={diag.get('chord')} · "
                            f"abc_key={diag.get('abc_key')} · "
                            f"authority_v={diag.get('authority_version')}"
                        )
            except ImportError:
                pass

        if family == "guitar" and example.tab:
            st.markdown("**Guitar TAB**")
            st.code(example.tab, language=None)

        if family == "piano" and example.piano_html:
            st.markdown("**Piano guide**")
            st.markdown(example.piano_html, unsafe_allow_html=True)

        if family == "wind":
            st.markdown("**Phrasing & articulation**")
            for line in wind_phrasing_lines(live_inst, example.motif):
                st.markdown(f"- {line}")

        st.markdown("---")
        try:
            from mission_example_normalization import MISSION_BACKING_EXAMPLE_ERROR_KEY

            mission_example_err = str(session_state.get(MISSION_BACKING_EXAMPLE_ERROR_KEY) or "").strip()
            if mission_example_err:
                st.error(mission_example_err)
        except ImportError:
            mission_example_err = ""
        try:
            from music_workflow_pending_backing_handoff import PENDING_BACKING_HANDOFF_USER_MESSAGE_KEY

            handoff_msg = str(session_state.get(PENDING_BACKING_HANDOFF_USER_MESSAGE_KEY) or "").strip()
            if handoff_msg:
                st.warning(handoff_msg)
        except ImportError:
            pass
        practice_in_jam = st.checkbox(
            "Practice this lick in Backing Jam",
            value=True,
            key="improv_mission_practice_lick_toggle",
            help="Optional: open Backing Jam with this example for reference — not required for scoring.",
        )
        if on_open_backing:
            try:
                from widget_callback_diagnostics import log_widget_callback_registration

                log_widget_callback_registration(
                    widget_key="improv_mission_over_backing_bottom",
                    callback=_on_practice_in_backing_jam,
                )
            except ImportError:
                pass
            jam_pressed = st.button(
                "▶ Practice in Backing Jam" if practice_in_jam else nav_icon_button_label("backing") + " Jam",
                key="improv_mission_over_backing_bottom",
                type="primary",
                use_container_width=True,
                on_click=_on_practice_in_backing_jam if practice_in_jam else _on_plain_mission_backing,
            )
            if jam_pressed:
                if practice_in_jam:
                    _on_practice_in_backing_jam()
                else:
                    _on_plain_mission_backing()

        st.caption(
            f"Inspiration variant: **{example.variant}** · "
            f"notation shown for **{html.escape(live_inst)}** — scoring uses your mission, not these exact pitches."
        )

    st.markdown("---")
    try:
        from mission_upload_recording_ui import (
            MISSIONS_RECORDING_KEY_PREFIX,
            render_mission_recording_upload_expander,
        )

        dev_mode = _improv_dev_mode(session_state, st)

        render_mission_recording_upload_expander(
            st,
            session_state,
            key_prefix=MISSIONS_RECORDING_KEY_PREFIX,
            on_open_upload_analysis=_open_mission_upload_analysis if on_open_analysis else None,
            dev_mode=dev_mode,
        )
    except Exception as exc:
        if _improv_dev_mode(session_state, st):
            st.error(f"Mission recording expander failed: {exc!r}")

    loaded_after = load_mission_example(session_state, improv_ctx)
    diag = dict(session_state.get(MISSION_EXAMPLE_GEN_DIAG_KEY) or {})
    if diag:
        diag["loaded_fp_after_render"] = (
            mission_example_fingerprint(loaded_after) if loaded_after else ""
        )
        if example:
            diag["displayed_fp"] = mission_example_fingerprint(example)
            diag["displayed_material_fp"] = motif_material_fingerprint(example.motif)
            diag["display_notes"] = str(example.motif.get("display") or "")
        else:
            diag["displayed_fp"] = ""
            diag["displayed_material_fp"] = ""
            diag["display_notes"] = ""
        diag["canonical_artifact_fp"] = _canonical_mission_example_fingerprint(session_state)
        post_fp = str(session_state.get("_mission_example_output_fp") or "")
        post_mat = ""
        raw_post = session_state.get(MISSION_EXAMPLE_KEY)
        if isinstance(raw_post, dict):
            post_mat = str(raw_post.get("material_fp") or "")
        diag["artifact_overwritten"] = bool(
            pre_render_fp
            and post_fp
            and pre_render_fp != post_fp
            and pre_render_mat
            and post_mat
            and pre_render_mat != post_mat
        )
        session_state[MISSION_EXAMPLE_GEN_DIAG_KEY] = diag
        session_state[MISSION_NEW_IDEA_DIAG_KEY] = dict(diag)
    session_state.pop(MISSION_EXAMPLE_FRESH_RUN_KEY, None)

    if _improv_dev_mode(session_state, st) and diag.get("callback_fired"):
        st.caption(
            f"DEV example · {diag.get('callback', '—')} · "
            f"mat {str(diag.get('previous_material_fp') or '—')[:8]}→"
            f"{str(diag.get('displayed_material_fp') or '—')[:8]} · "
            f"overwrite={diag.get('artifact_overwritten')}"
        )

    try:
        from creative_mission_artifact_persistence import collect_creative_mission_artifact_diagnostics

        if _improv_dev_mode(session_state, st):
            dev_diag = dict(session_state.get(MISSION_EXAMPLE_GEN_DIAG_KEY) or {})
            dev_diag["artifact"] = collect_creative_mission_artifact_diagnostics(session_state)
            with st.expander("Developer · mission example / artifact", expanded=False):
                st.json(dev_diag)
    except ImportError:
        pass

    render_dev_perf_caption(st, session_state, route="_tab_missions")


def _tab_harmony_map(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
) -> None:
    from practice_setup_controls import (
        DEFAULT_INSTRUMENT_OPTIONS,
        render_setup_quick_controls,
    )

    try:
        from song_creative_focus import hydrate_creative_pages_from_song_focus

        hydrate_creative_pages_from_song_focus(session_state, tab="Harmony Map")
    except ImportError:
        pass

    st.markdown(creative_tool_heading_markdown("Harmony Map"))
    concert_key, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    caption_key = chart_key if chart_key != concert_key else concert_key
    _sel = session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}
    live_title = str((_sel or {}).get("title") or session_state.get("song") or improv_ctx.song_title)
    st.caption(
        f"**{html.escape(live_title)}** · key **{html.escape(caption_key)}** · "
        "one progression per section — tap a chord for stable & color tones."
    )

    live_inst, live_level, live_focus = render_setup_quick_controls(
        st,
        session_state=session_state,
        key_prefix="improv_harmony",
        instrument_options=DEFAULT_INSTRUMENT_OPTIONS,
        label="Instrument · level · focus",
        show_sync_caption=False,
    )
    _render_creative_practice_focus_caption(st, session_state)
    try:
        from practice_focus_creative import format_focus_surface_guidance

        _hm_guide = str(format_focus_surface_guidance(session_state, "harmony") or "").strip()
        if _hm_guide:
            st.info(_hm_guide)
    except Exception:
        pass
    concert_sections = _authoritative_concert_sections(session_state, improv_ctx.sections)
    concert_key, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    _sel = session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}
    improv_ctx = ImprovSessionContext(
        song_title=str((_sel or {}).get("title") or session_state.get("song") or improv_ctx.song_title),
        artist=str((_sel or {}).get("artist") or improv_ctx.artist),
        key_center=concert_key,
        display_key=chart_key,
        instrument=live_inst,
        level=live_level,
        focus=live_focus,
        sections=concert_sections,
        bpm=improv_ctx.bpm,
        style_label=improv_ctx.style_label,
        progression_flat=flatten_sections(
            concert_sections,
            section_names=list(improv_ctx.section_order) or None,
        ),
        section_order=list(improv_ctx.section_order) or list(concert_sections.keys()),
    )

    section_map = resolve_improv_sections(session_state, improv_ctx)
    if not section_map:
        section_map = deduped_section_chords(
            improv_ctx.sections,
            section_names=list(improv_ctx.section_order) or None,
        )
    chords_flat = flatten_section_map(section_map) if section_map else []
    if section_map and chords_flat:
        _ensure_chord_selection(session_state, chords_flat, section_map)
        sel_chord, _ = _selected_chord(session_state, chords_flat, section_map)
        sel_section = str(session_state.get(II_SELECTED_SECTION) or "")
    else:
        sel_section = str(session_state.get("harmony_map_section") or "")
        sel_chord = str(session_state.get("harmony_map_chord") or "")

    if not section_map:
        st.info("No chords in the active chart — pick a song or custom progression first.")
        return

    st.markdown(HARMONY_MAP_CHIP_CSS, unsafe_allow_html=True)

    src = _safe_widget_key_part(improv_ctx.song_title or "song")

    for sec_i, (sec_label, chords) in enumerate(section_map):
        chips = []
        for ch in chords:
            selected = sel_section == sec_label and sel_chord == ch
            shown = _player_facing_chord(session_state, ch, concert_key=concert_key)
            chips.append(
                f'<span class="hm-chord-chip{" selected" if selected else ""}">'
                f"{html.escape(shown)}</span>"
            )
        st.markdown(
            f'<div class="hm-section-block">'
            f'<p class="hm-section-title">{html.escape(sec_label)}</p>'
            f'<div class="hm-chord-row">{"".join(chips)}</div></div>',
            unsafe_allow_html=True,
        )

        cols_per_row = 4
        for row_start in range(0, len(chords), cols_per_row):
            row = chords[row_start : row_start + cols_per_row]
            cols = st.columns(len(row) or 1)
            for ci, ch in enumerate(row):
                i = row_start + ci
                with cols[ci]:
                    button_key = (
                        f"hm_pick_{src}_{_safe_widget_key_part(sec_label)}_{i}_{_safe_widget_key_part(ch)}"
                    )
                    shown = _player_facing_chord(session_state, ch, concert_key=concert_key)
                    if st.button(
                        shown,
                        key=button_key,
                        type="primary" if sel_section == sec_label and sel_chord == ch else "secondary",
                        use_container_width=True,
                        on_click=_harmony_map_chord_on_click,
                        args=(ch, sec_label, global_chord_index(list(section_map), sec_i, i), button_key),
                    ):
                        pass

    if not sel_chord:
        st.info("Tap a chord above to see stable tones, color tones, and practical improvisation ideas.")
        return

    next_ch = ""
    prev_ch = ""
    for si, (sec_label, chords) in enumerate(section_map):
        if sec_label != sel_section:
            continue
        for i, ch in enumerate(chords):
            if ch != sel_chord:
                continue
            if i + 1 < len(chords):
                next_ch = chords[i + 1]
            elif si + 1 < len(section_map) and section_map[si + 1][1]:
                next_ch = section_map[si + 1][1][0]
            if i > 0:
                prev_ch = chords[i - 1]
            elif si > 0 and section_map[si - 1][1]:
                prev_ch = section_map[si - 1][1][-1]
            break

    shown_sel = _player_facing_chord(session_state, sel_chord, concert_key=concert_key)
    shown_next = _player_facing_chord(session_state, next_ch, concert_key=concert_key)
    shown_prev = _player_facing_chord(session_state, prev_ch, concert_key=concert_key)
    guide = analyze_chord_for_harmony_map(
        shown_sel or sel_chord,
        improv_ctx=improv_ctx,
        section=sel_section,
        next_chord=shown_next,
        prev_chord=shown_prev,
    )
    try:
        from harmonic_spelling import assert_mission_spelling_consistency

        scale_text = " ".join(guide.scale_lines or [])
        assert_mission_spelling_consistency(
            session_state,
            chord_symbol=shown_sel or sel_chord,
            stable_tones=guide.stable_tones,
            coaching_tones=list(guide.stable_tones),
            color_tones=[c.note for c in guide.color_tones],
            scale_note_text=scale_text,
        )
    except ImportError:
        pass

    st.markdown(
        f'<div class="hm-guide-card">'
        f'<p style="margin:0 0 0.35rem 0;font-weight:850;font-size:1.05rem;">'
        f"Chord: {html.escape(guide.chord)}</p>"
        f'<p style="margin:0;color:#64748b;font-size:0.88rem;">'
        f"Section: {html.escape(guide.section)} · {html.escape(live_inst)} · "
        f"{html.escape(level_label(live_level))} · {html.escape(live_focus)}</p></div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"**Stable chord tones:** "
        f"<span class='hm-stable'>{', '.join(html.escape(n) for n in guide.stable_tones)}</span>",
        unsafe_allow_html=True,
    )

    if guide.color_tones:
        st.markdown("**Color tones**")
        for ct in guide.color_tones:
            st.markdown(
                f"- **{html.escape(ct.note)}** = {html.escape(ct.role)} — {html.escape(ct.effect)}"
            )

    if guide.avoid_notes and live_level != "Beginner":
        st.markdown("**Avoid / use carefully**")
        for av in guide.avoid_notes:
            st.markdown(
                f"- **{html.escape(av.note)}** — {html.escape(av.reason)}"
            )

    st.markdown(guide.phrase_idea)
    if guide.focus_note:
        st.caption(guide.focus_note)

    if guide.scale_lines:
        st.markdown("**Scales (with notes)**")
        for line in guide.scale_lines:
            st.markdown(line)

    st.markdown("**Instrument tips**")
    for tip in guide.instrument_tips:
        st.markdown(f"- {tip}")

    if next_chord := shown_next:
        st.caption(f"Next chord in this section: **{html.escape(next_chord)}**")


def _tab_deep_harmony(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext,
    song_data: dict,
    genre: str,
) -> None:
    from deep_harmonic_analyzer_ui import render_deep_harmonic_analyzer_tab

    try:
        from song_creative_focus import hydrate_creative_pages_from_song_focus

        hydrate_creative_pages_from_song_focus(session_state, tab="Deep Harmony")
    except ImportError:
        pass
    _render_creative_practice_focus_caption(st, session_state)
    concert_key, chart_key = _coherent_improv_key_pair(session_state, improv_ctx)
    concert_sections = _authoritative_concert_sections(session_state, improv_ctx.sections)
    _sel = session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}
    improv_ctx = replace(
        improv_ctx,
        song_title=str((_sel or {}).get("title") or session_state.get("song") or improv_ctx.song_title),
        artist=str((_sel or {}).get("artist") or improv_ctx.artist),
        key_center=concert_key,
        display_key=chart_key,
        sections=concert_sections,
        progression_flat=flatten_sections(
            concert_sections,
            section_names=list(improv_ctx.section_order) or None,
        ),
        section_order=list(improv_ctx.section_order) or list(concert_sections.keys()),
    )
    render_deep_harmonic_analyzer_tab(
        st,
        session_state=session_state,
        improv_ctx=improv_ctx,
        song_data=song_data,
        genre=genre,
        key_prefix="improv_deep_harmony",
    )


def _tab_metrics_ai(
    st: Any,
    *,
    session_state: dict,
    improv_ctx: ImprovSessionContext | None = None,
    on_open_analysis: Callable[[], None] | None,
) -> None:
    from mission_analysis_ui import render_ai_improv_metrics_selector

    st.markdown(creative_tool_heading_markdown("Metrics & AI"))
    if improv_ctx:
        st.caption(
            f"Scores will judge your take against **{html.escape(improv_ctx.song_title)}** "
            f"in **{html.escape(improv_ctx.display_key)}** · "
            f"{html.escape(improv_ctx.instrument)} · {html.escape(level_label(improv_ctx.level))} · "
            f"{html.escape(improv_ctx.focus)}"
        )

    selected = render_ai_improv_metrics_selector(st, session_state, key_prefix="improv")

    if not selected:
        st.info(
            "Select at least one metric above, then open Upload Analysis to record or upload a take."
        )

    st.markdown("---")
    st.markdown("##### How scoring works")
    for line in ai_feedback_preview_lines():
        st.markdown(f"- {line}")

    if on_open_analysis:
        if st.button(
            page_feature_label("analysis", "Open Upload Analysis"),
            key="improv_to_analysis",
            type="primary",
            use_container_width=True,
        ):
            from mission_analysis_ui import open_upload_analysis_from_metrics

            open_upload_analysis_from_metrics(session_state)
            on_open_analysis()

    result = session_state.get("last_analysis_result")
    if result and result.get("ok") and result.get("mission_results"):
        from mission_analysis_ui import (
            ANALYSIS_RETURN_TO_METRICS,
            clear_analysis_workflow_flags,
            render_improv_metrics_results,
        )

        render_improv_metrics_results(st, result)
        if session_state.get(ANALYSIS_RETURN_TO_METRICS):
            clear_analysis_workflow_flags(session_state)
