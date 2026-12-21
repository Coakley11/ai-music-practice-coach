"""Active music source: catalog song vs custom progression (shared session contract)."""

from __future__ import annotations

import contextlib
import copy
from typing import Any, Callable

ACTIVE_MUSIC_SOURCE_KEY = "active_music_source"
SOURCE_CATALOG = "catalog_song"
SOURCE_CUSTOM = "custom_progression"
SOURCE_COMPOSITION = "composition_song"
_LAST_SOURCE_KEY = "_last_active_music_source"
_LAST_ACTIVE_PICK_KEY = "_last_active_pick_key_for_reset"
PENDING_CUSTOM_ACTIVE_SONG_KEY = "_pending_custom_active_song_activation"
PENDING_CUSTOM_LIBRARY_ACTION_KEY = "_pending_custom_library_action"
SONG_PICKER_SOURCE_COMPOSITION = "Composition"


def song_picker_catalog_option_label() -> str:
    """Radio option text for Catalog Song (must match widget value exactly)."""
    return "🎵 Song Selection (catalog song)"


def song_picker_custom_option_label() -> str:
    """Radio option text for Custom Progression (must match widget value exactly)."""
    try:
        from music_feature_icons import FEATURE_ICONS

        return f"{FEATURE_ICONS.get('custom', '✍️')} Custom Progression"
    except ImportError:
        return "✍️ Custom Progression"


def song_picker_composition_option_label() -> str:
    """Radio option text for Composition (must match widget value exactly)."""
    try:
        from music_feature_icons import FEATURE_ICONS

        return f"{FEATURE_ICONS.get('composition', '🪶')} Composition"
    except ImportError:
        return "🪶 Composition"


# Canonical Catalog radio value — music-note glyph (not Songs page 🎼).
SONG_PICKER_SOURCE_CATALOG = song_picker_catalog_option_label()
# Canonical Custom radio value — always via FEATURE_ICONS['custom'], never a one-off glyph.
SONG_PICKER_SOURCE_CUSTOM = song_picker_custom_option_label()


def picker_choice_is_composition(choice: str) -> bool:
    text = str(choice or "").strip()
    return text == SONG_PICKER_SOURCE_COMPOSITION or "Composition" in text


def picker_choice_is_custom(choice: str) -> bool:
    """True for live or legacy Custom Progression radio labels."""
    text = str(choice or "").strip()
    if not text or picker_choice_is_composition(text):
        return False
    if text == SONG_PICKER_SOURCE_CUSTOM or text == song_picker_custom_option_label():
        return True
    if text.startswith("Use Custom"):
        return True
    if text == "Custom Progression" or text.endswith(" Custom Progression"):
        return True
    return False


def picker_choice_is_catalog(choice: str) -> bool:
    """True for live or legacy Catalog Song radio labels."""
    text = str(choice or "").strip()
    if not text or picker_choice_is_composition(text) or picker_choice_is_custom(text):
        return False
    if text == SONG_PICKER_SOURCE_CATALOG or text == song_picker_catalog_option_label():
        return True
    # Legacy radio value without the music-note prefix.
    if text == "Song Selection (catalog song)":
        return True
    if "Song Selection" in text and "Composition" not in text:
        return True
    return False

SONG_PICKER_ACTIVE_SOURCE_KEY = "song_picker_active_source"
PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY = "_pending_song_picker_active_source"
# Last radio label acknowledged after hydrate or a real click. Used with
# SONGS_SOURCE_RADIO_MOUNTED_KEY to distinguish frontend clicks from remount.
LAST_SONG_PICKER_SOURCE_CHOICE_KEY = "_last_song_picker_source_choice"
# True only while Songs has mounted the source radio this session cycle.
# Cleared off Songs so Upload→Songs remount leftovers hydrate (not commit).
SONGS_SOURCE_RADIO_MOUNTED_KEY = "_songs_source_radio_mounted"
LAST_CATALOG_STATE_KEY = "_last_catalog_song_state"
LAST_CUSTOM_STATE_KEY = "_last_custom_song_state"
CATALOG_BEFORE_CUSTOM_KEY = "_catalog_before_custom_state"
# Locked Catalog return pick stamped on Catalog→Custom. Survives reload and blocks
# same-run Say restamps into _catalog_before_custom_state.
CATALOG_BEFORE_CUSTOM_LOCK_KEY = "_catalog_before_custom_lock_pick"
PENDING_CATALOG_FROM_PICKER_KEY = "_pending_catalog_from_picker_switch"
CATALOG_BEFORE_CREATIVE_KEY = "_catalog_before_creative_state"
CATALOG_RESTORE_PIN_KEY = "_catalog_restore_pin_pick"
PENDING_PREVIOUS_CATALOG_RESTORE_KEY = "_pending_previous_catalog_restore"
USER_CATALOG_SOURCE_CHOICE_KEY = "_user_chose_catalog_music_source"
# Deterministic commit stamp for Songs radio / source selection. Outranks a
# stale composition:: / custom:: pick during the same rerun and after refresh.
EXPLICIT_MUSIC_SOURCE_CHOICE_KEY = "explicit_music_source_choice"
EXPLICIT_MUSIC_SOURCE_SEQ_KEY = "_explicit_music_source_seq"
# Catalog picker is showing after leaving Custom, but first_valid (Say) must
# not become Global Active until the user explicitly picks a catalog song.
CATALOG_PICKER_PENDING_EXPLICIT_KEY = "_catalog_picker_pending_explicit_pick"
# Cold-start first-valid (often Say) is picker display, not user Catalog history.
CATALOG_DEFAULT_INIT_PICK_KEY = "_catalog_default_init_pick_key"
CATALOG_RECENT_PICK_KEYS = "catalog_recent_pick_keys"
CUSTOM_RECENT_ACTIVE_NAMES_KEY = "custom_recent_active_names"
LAST_RECONCILED_SONG_PICKER_SOURCE_KEY = "_last_reconciled_song_picker_source"
EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY = "_explicit_custom_activation_epoch"
# The Custom song the user explicitly chose (library row / Set as Active). A later RESTORE of a persisted pick
# for a DIFFERENT song must not undo it: the restore replayed Blues over a Trial the user had just selected,
# leaving Trial's commit tokens on a Blues draft (a half-applied handoff).
EXPLICIT_CUSTOM_APPLIED_PICK_KEY = "_explicit_custom_applied_pick"
EXPLICIT_CATALOG_SELECTION_EPOCH_KEY = "_explicit_catalog_selection_epoch"
# Last Music-source radio value we successfully presented (or queued) to the widget.
# Used to distinguish genuine Catalog clicks from stale Catalog widget callbacks after
# Custom Set-as-Active (E5) — not a wall-clock grace window.
SONG_PICKER_PRESENTED_SOURCE_KEY = "_song_picker_presented_source"


def explicit_custom_activation_is_authoritative(session_state: dict[str, Any]) -> bool:
    """True when a newer explicit Custom Set-as-Active outranks stale catalog recovery.

    Explicit Catalog selection stamps ``EXPLICIT_CATALOG_SELECTION_EPOCH_KEY`` and then
    legitimately outranks Custom. A bare ``USER_CATALOG`` flag without that epoch is
    treated as stale and must not reclaim Country Roads after Trial Set-as-Active.
    """
    custom_epoch = session_state.get(EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY)
    if custom_epoch is None:
        return False
    catalog_epoch = session_state.get(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY)
    if catalog_epoch is None:
        return True
    try:
        return float(custom_epoch) > float(catalog_epoch)
    except Exception:
        return True


def explicit_catalog_selection_is_authoritative(session_state: dict[str, Any]) -> bool:
    """True when a newer explicit Catalog choice outranks a prior Custom Set-as-Active.

    Used so a queued Custom pending cannot re-apply Trial Song after the user
    clicked ``Use catalog song instead`` / Catalog radio (E5 reverse).
    """
    catalog_epoch = session_state.get(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY)
    if catalog_epoch is None:
        return False
    custom_epoch = session_state.get(EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY)
    if custom_epoch is None:
        return True
    try:
        return float(catalog_epoch) >= float(custom_epoch)
    except Exception:
        return True


def begin_explicit_catalog_selection(session_state: dict[str, Any]) -> None:
    """Stamp an explicit Catalog choice so Custom ownership cannot lock the switch.

    Product order: EXPLICIT USER SONG PICK > CURRENT GLOBAL ACTIVE OWNER >
    LAST_CUSTOM / preview / sticky. Call this before ``set_catalog_source`` /
    ``apply_pick_key`` on Songs dropdown, Catalog radio, or Use-catalog-instead.
    """
    try:
        import time as _time

        session_state[EXPLICIT_CATALOG_SELECTION_EPOCH_KEY] = float(_time.time())
    except Exception:
        session_state[EXPLICIT_CATALOG_SELECTION_EPOCH_KEY] = 1.0
    session_state.pop(EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY, None)
    session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
    # set_custom_source and set_composition_source each stamp their own source
    # as the explicit choice; the Catalog path never did. That asymmetry left a
    # stale ``explicit_music_source_choice`` of custom / composition in place
    # after an explicit Catalog pick, and the resolvers that branch on it then
    # kept treating the previous owner as authoritative -- Say resolving My
    # Progression's C, and Say resolving the Composition's C.
    session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_CATALOG
    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(session_state, "select")
    except Exception:
        pass
    # Choosing a global Catalog song ends any Creative-local Custom preview.
    # Leaving that stamp in place let the preview keep owning the sidebar
    # Practice Key after the switch, so Say showed the Custom progression's key.
    try:
        from source_session_state import (
            clear_restore_sbi_custom_source,
            clear_sbi_custom_sidebar_overlay_if_needed,
        )

        clear_restore_sbi_custom_source(session_state)
        session_state.pop("_sbi_custom_sidebar_overlay", None)
        clear_sbi_custom_sidebar_overlay_if_needed(session_state)
    except ImportError:
        session_state.pop("_restore_sbi_custom_source", None)
        session_state.pop("_sbi_custom_sidebar_overlay", None)
    session_state.pop(PENDING_CUSTOM_ACTIVE_SONG_KEY, None)
    session_state.pop(PENDING_CUSTOM_LIBRARY_ACTION_KEY, None)
    session_state.pop(CATALOG_PICKER_PENDING_EXPLICIT_KEY, None)
    try:
        from generated_jam_key_context import release_generated_jam_key_for_catalog_surface

        if release_generated_jam_key_for_catalog_surface(session_state):
            session_state["_explicit_catalog_fresh_activation"] = True
            session_state["_pending_catalog_fresh_activation_after_specialized"] = True
    except ImportError:
        pass
    handoff = str(session_state.get("_backing_explicit_handoff_source") or "").strip()
    if handoff in {"mission", "song_improv", "entry_jam"}:
        session_state.pop("_backing_explicit_handoff_source", None)
        session_state["_backing_released_specialized_context"] = True
        session_state["_explicit_catalog_fresh_activation"] = True
        session_state["_pending_catalog_fresh_activation_after_specialized"] = True
    if session_state.get("_pending_catalog_fresh_activation_after_specialized"):
        session_state["_explicit_catalog_fresh_activation"] = True
    if session_state.get("_backing_released_specialized_context"):
        session_state["_explicit_catalog_fresh_activation"] = True
        session_state["_pending_catalog_fresh_activation_after_specialized"] = True
    session_state["improv_song_source"] = "Active song"
    session_state.pop("guitar_capo_sounding_key", None)
    try:
        from source_session_state import bind_sbi_preview_to_active_after_explicit_catalog

        bind_sbi_preview_to_active_after_explicit_catalog(session_state)
    except Exception:
        try:
            from source_session_state import set_sbi_preview_source

            session_state["_sbi_preview_write_via"] = "bind_sbi_preview_to_active_after_explicit_catalog"
            set_sbi_preview_source(session_state, "Active song")
        except Exception:
            session_state["sbi_preview_source"] = "Active song"


def forget_catalog_visit_practice_key(session_state: dict[str, Any]) -> None:
    """Prior Catalog Practice Key does not survive Custom becoming Global Active.

    Shape Bm→Dm then Trial Set-as-Active must not keep Shape sticky Dm for a later
    explicit Shape reactivation (fresh activation = Original B minor).

    True Custom GA ends the Catalog owner's continuous activation lifetime — clear
    *all* Catalog stickies (not only the live pick / snap aliases). Temporary SBI
    Custom preview must not call this; Case C parks Catalog Practice underneath.
    """
    picks: list[str] = []
    live = str(session_state.get("active_catalog_pick_key") or "").strip()
    # Catalog sticky only — never clear Composition/Custom per-source Practice Key.
    if (
        live
        and not live.startswith(("custom::", "custom\x1f", "composition::", "composition\x1f"))
    ):
        picks.append(live)
    for snap_key in (CATALOG_BEFORE_CUSTOM_KEY, LAST_CATALOG_STATE_KEY, "catalog_session"):
        raw = session_state.get(snap_key)
        if not isinstance(raw, dict):
            continue
        pk = str(raw.get("pick_key") or "").strip()
        if pk and not pk.startswith(
            ("custom::", "custom\x1f", "composition::", "composition\x1f")
        ):
            picks.append(pk)
    try:
        from songs.practice_key_state import PRACTICE_KEY_BY_SOURCE_KEY, clear_practice_concert_key

        store = session_state.get(PRACTICE_KEY_BY_SOURCE_KEY)
        if isinstance(store, dict):
            for pk in list(store.keys()):
                token = str(pk or "").strip()
                if not token:
                    continue
                if token.startswith(
                    ("custom::", "custom\x1f", "composition::", "composition\x1f")
                ):
                    continue
                picks.append(token)
        if not picks:
            return
        from songs.practice_key_state import catalog_pick_has_user_practice_key_override

        seen: set[str] = set()
        for pk in picks:
            if pk in seen:
                continue
            seen.add(pk)
            # Visit residue is forgettable; an explicitly chosen Practice Key is
            # that song's durable saved state. Clearing it here deleted the
            # catalog pick's saved key outright (Ipanema G), so returning to the
            # song re-derived Original and the user's choice could never come
            # back. Custom/Composition picks are already parked above.
            if catalog_pick_has_user_practice_key_override(session_state, pk):
                continue
            clear_practice_concert_key(session_state, pk)
    except ImportError:
        pass


def ensure_active_music_source(session_state: dict[str, Any]) -> None:
    session_state.setdefault(ACTIVE_MUSIC_SOURCE_KEY, SOURCE_CATALOG)
    # Explicit Custom / live custom:: GA outranks a leftover Catalog leave flag
    # from a prior Songs visit (Slice 4 Catalog→Custom polluted reclaim).
    explicit_now = explicit_music_source_choice(session_state)
    pick_now = str(session_state.get("active_catalog_pick_key") or "").strip()
    if explicit_now == SOURCE_CUSTOM or (
        session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CUSTOM
        and pick_now.startswith("custom::")
        and explicit_custom_activation_is_authoritative(session_state)
    ):
        session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    # Explicit Catalog must not leave ACTIVE_MUSIC_SOURCE stuck on custom after a
    # lagging Custom radio / CPL residue (sidebar ACTIVE SONG identity).
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY) or explicit_catalog_selection_is_authoritative(
        session_state
    ):
        if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CUSTOM:
            session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_CATALOG
            pick = str(session_state.get("active_catalog_pick_key") or "").strip()
            if pick.startswith("custom::"):
                for snap_key in (LAST_CATALOG_STATE_KEY, CATALOG_BEFORE_CUSTOM_KEY):
                    raw = session_state.get(snap_key)
                    if isinstance(raw, dict) and str(raw.get("pick_key") or "").strip():
                        pk = str(raw.get("pick_key") or "").strip()
                        if pk and not pk.startswith("custom::"):
                            session_state["active_catalog_pick_key"] = pk
                            sel = raw.get("selected_song")
                            if isinstance(sel, dict) and sel:
                                session_state["selected_song"] = dict(sel)
                                session_state["song"] = str(sel.get("title") or "")
                            break



def explicit_music_source_choice(session_state: dict[str, Any]) -> str:
    """Last explicit Catalog/Custom/Composition selection (empty when unset)."""
    raw = str(session_state.get(EXPLICIT_MUSIC_SOURCE_CHOICE_KEY) or "").strip()
    if raw in {SOURCE_CATALOG, SOURCE_CUSTOM, SOURCE_COMPOSITION}:
        return raw
    return ""


def is_custom_progression(session_state: dict[str, Any]) -> bool:
    # Explicit Catalog choice outranks a lagging ACTIVE_MUSIC_SOURCE / radio.
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    if explicit_catalog_selection_is_authoritative(session_state):
        return False
    return session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CUSTOM


def is_composition_song(session_state: dict[str, Any]) -> bool:
    return session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_COMPOSITION


def _pick_looks_composition(pick_key: str) -> bool:
    return str(pick_key or "").strip().startswith("composition::")



def clear_composition_one_shot_nav_flags(session_state: dict[str, Any]) -> None:
    """Drop Composition hub/backing one-shots after an explicit non-Composition choice.

    Must not run after a Composition hub Backing ``on_click`` in the same script
    run — reconcile / ``set_custom_source`` otherwise pops ``composition_hub_backing``
    and ``_composition_hub_backing_clicked`` before ``st.button`` body can navigate.
    """
    if session_state.get("_composition_hub_backing_clicked") or session_state.get(
        "_composition_hub_backing_pending"
    ):
        return
    for key in (
        "_force_composition_backing_open",
        "_composition_hub_backing_clicked",
        "_composition_hub_backing_pending",
        "_composition_hub_promote_token",
        "_composition_hub_promote_error",
        "_composition_hub_outer_error",
        "_composition_radio_ensure_error",
        "_composition_ensure_ok",
        "_composition_ensure_commit_error",
        "composition_hub_backing",
        "composition_hub_practice",
        "composition_hub_edit",
    ):
        session_state.pop(key, None)


def commit_explicit_music_source_choice(
    session_state: dict[str, Any],
    source: str,
    *,
    clear_composition_oneshots: bool | None = None,
) -> None:
    """Single commit point for an explicit Songs source selection.

    Must run before ownership reconcile / open-backing / hub promote so a
    newer radio choice cannot lose to a stale pick or Composition one-shot.
    """
    src = str(source or "").strip()
    if src not in {SOURCE_CATALOG, SOURCE_CUSTOM, SOURCE_COMPOSITION}:
        return
    session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = src
    try:
        seq = int(session_state.get(EXPLICIT_MUSIC_SOURCE_SEQ_KEY) or 0)
    except (TypeError, ValueError):
        seq = 0
    session_state[EXPLICIT_MUSIC_SOURCE_SEQ_KEY] = seq + 1
    if src == SOURCE_CATALOG:
        session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
    else:
        session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    if clear_composition_oneshots is None:
        clear_composition_oneshots = src != SOURCE_COMPOSITION
    if clear_composition_oneshots:
        # Mid-run reconcile / set_custom must not drop an in-flight Composition
        # hub Backing ``on_click`` (same contract as
        # ``clear_composition_one_shot_nav_flags``). Intentional Catalog/Custom
        # *radio* leave paths pop the click/pending flags before calling commit.
        if session_state.get("_composition_hub_backing_clicked") or session_state.get(
            "_composition_hub_backing_pending"
        ):
            clear_composition_one_shot_nav_flags(session_state)
        else:
            session_state.pop("_composition_hub_backing_clicked", None)
            session_state.pop("_force_composition_backing_open", None)
            session_state.pop("_composition_hub_backing_pending", None)
            clear_composition_one_shot_nav_flags(session_state)
    # Songs source ownership outranks a stale Mission→Upload recording lock.
    try:
        from mission_upload_handoff import release_stale_mission_upload_identity_on_songs_leave

        release_stale_mission_upload_identity_on_songs_leave(session_state)
    except ImportError:
        pass
    # Force Upload setup to resync song identity on next analysis render.
    session_state.pop("_analysis_active_song_seed_sig", None)
    try:
        from active_song_transition import mark_committed_active_song_change

        mark_committed_active_song_change(session_state)
    except ImportError:
        pass


def composition_song_is_active(session_state: dict[str, Any]) -> bool:
    """True when a Composition document is the active song."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick_key = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    # Identity pick is SSOT. A composition:: pick is Composition even if a
    # leftover explicit Custom/Catalog stamp lagged behind the source switch.
    if _pick_looks_composition(pick_key):
        return True
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CATALOG:
        return False
    # Committed Catalog/Custom leave outranks a leftover Composition radio.
    # Remount after Upload must not treat stale Composition widget state as a
    # new source choice — real Composition clicks commit via on_change first.
    explicit = explicit_music_source_choice(session_state)
    if explicit in {SOURCE_CATALOG, SOURCE_CUSTOM}:
        return False
    if picker_custom_progression_mode(session_state):
        return False
    # Live Composition radio wins only when leave stamps are absent.
    if picker_composition_mode(session_state):
        return True
    if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CUSTOM:
        return False
    if explicit == SOURCE_COMPOSITION:
        return True
    # Composition pick/meta must win even when ACTIVE_MUSIC_SOURCE still lags on
    # Custom after Songs → Composition (sidebar/Backing otherwise stay Custom).
    if is_composition_song(session_state):
        return True
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict):
        if str(meta.get("music_source") or "") == SOURCE_COMPOSITION:
            return True
        if _pick_looks_composition(str(meta.get("pick_key") or "")):
            return True
    if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CUSTOM:
        return False
    return False


def custom_progression_is_active(session_state: dict[str, Any]) -> bool:
    """True when Custom Progression is the active song (session or canonical blob)."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick_key = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_looks_composition(pick_key):
        return False
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CATALOG:
        return False
    explicit = explicit_music_source_choice(session_state)
    if explicit == SOURCE_CATALOG:
        return False
    if explicit == SOURCE_COMPOSITION:
        return False
    # Committed Custom leave outranks a leftover Composition radio remount.
    if explicit == SOURCE_CUSTOM or is_custom_progression(session_state):
        return True
    # Live Composition radio outranks a lingering Custom pick without a stamp.
    if picker_composition_mode(session_state):
        return False
    if composition_song_is_active(session_state):
        return False
    if picker_custom_progression_mode(session_state):
        return True
    if pick_key.startswith("custom::"):
        return True
    if _pick_looks_composition(pick_key):
        return False
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict):
        if str(meta.get("music_source") or "") == SOURCE_COMPOSITION:
            return False
        if str(meta.get("music_source") or "") == SOURCE_CUSTOM:
            return True
        if str(meta.get("pick_key") or "").strip().startswith("custom::"):
            return True
    return False


def custom_song_ready_for_coaching(session_state: dict[str, Any], song: dict[str, Any] | None = None) -> bool:
    """Song-Aware Coaching needs the Custom draft to be the committed active song, with chords.

    The Custom radio alone, the blank progression the hub auto-promotes, or a draft
    loaded into the editor without Set as Active Song is not ready. The Custom editor asks
    about its own draft (the default); Songs passes the active song it is showing.
    """
    from custom_progression_lab import CPL_ACTIVE_KEY, all_chords_from_lab_sections
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    if not custom_progression_is_active(session_state):
        return False
    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if not pick.startswith("custom::"):
        return False
    active = song if song is not None else session_state.get(CPL_ACTIVE_KEY)
    if not isinstance(active, dict):
        return False
    draft_ids = {custom_pick_key_for(active), custom_pick_key_for({"name": active.get("name")})}
    if pick not in draft_ids:
        return False
    sections = active.get("original_sections") or active.get("sections") or {}
    return bool(all_chords_from_lab_sections(sections))


def source_ownership_snapshot(session_state: dict[str, Any]) -> dict[str, Any]:
    """Before/after transition capture for ownership race diagnosis."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    meta = session_state.get("active_song_state")
    meta_src = ""
    meta_pick = ""
    if isinstance(meta, dict):
        meta_src = str(meta.get("music_source") or "").strip()
        meta_pick = str(meta.get("pick_key") or "").strip()
    pref = ""
    try:
        from backing_context import get_backing_source_preference

        pref = str(get_backing_source_preference(session_state) or "").strip()
    except Exception:
        pref = str(session_state.get("_backing_source_preference") or "").strip()
    return {
        "radio": str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip(),
        "explicit": explicit_music_source_choice(session_state),
        "explicit_seq": int(session_state.get(EXPLICIT_MUSIC_SOURCE_SEQ_KEY) or 0),
        "active_music_source": str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip(),
        "pick": pick,
        "meta_source": meta_src,
        "meta_pick": meta_pick,
        "user_catalog_choice": bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY)),
        "force_composition_backing": bool(
            session_state.get("_force_composition_backing_open")
        ),
        "hub_backing_pending": bool(
            session_state.get("_composition_hub_backing_pending")
        ),
        "hub_promote_token": str(
            session_state.get("_composition_hub_promote_token") or ""
        ).strip(),
        "backing_pref": pref,
        "composition_active": bool(composition_song_is_active(session_state)),
        "custom_active": bool(custom_progression_is_active(session_state)),
    }


def picker_custom_progression_mode(session_state: dict[str, Any]) -> bool:
    """True when the Songs page radio is on Custom Progression."""
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    return picker_choice_is_custom(choice)


def picker_composition_mode(session_state: dict[str, Any]) -> bool:
    """True when the Songs page radio is on Composition."""
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    return picker_choice_is_composition(choice)


def songs_hub_custom_backing_selected(session_state: dict[str, Any]) -> bool:
    """Live Songs hub: Custom owns the next hub Backing navigation."""
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    # Live Catalog/Composition radio always outranks lagging custom activity —
    # Comp→Catalog leave can clear pick before catalog restore finishes while
    # CPL remnants still look "custom active".
    if picker_choice_is_catalog(choice):
        return False
    if picker_choice_is_composition(choice):
        return False
    # Empty mid-remount: never claim Custom from CPL remnants — Catalog/Comp
    # leave clicks remount with an empty widget key for one frame.
    if not choice:
        return False
    explicit = explicit_music_source_choice(session_state)
    if explicit == SOURCE_CUSTOM:
        return True
    if explicit == SOURCE_CATALOG or session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    if explicit == SOURCE_COMPOSITION:
        return False
    if str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() in {
        SOURCE_CATALOG,
        "catalog",
        "regular_song",
    }:
        return False
    if picker_custom_progression_mode(session_state):
        return True
    return custom_progression_is_active(session_state)


def songs_hub_catalog_backing_selected(session_state: dict[str, Any]) -> bool:
    """Live Songs hub: Catalog owns the next hub Backing navigation."""
    if songs_hub_custom_backing_selected(session_state):
        return False
    # Live Composition identity outranks a leftover USER_CATALOG stamp / radio.
    pick = ""
    try:
        from songs.state import ACTIVE_CATALOG_PICK_KEY

        pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    except ImportError:
        pick = str(session_state.get("active_catalog_pick_key") or "").strip()
    if pick.startswith("composition::") or composition_song_is_active(session_state):
        return False
    if picker_composition_mode(session_state):
        return False
    explicit = explicit_music_source_choice(session_state)
    if explicit == SOURCE_COMPOSITION:
        return False
    if explicit == SOURCE_CATALOG or session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return True
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    return picker_choice_is_catalog(choice)


def songs_hub_composition_backing_selected(session_state: dict[str, Any]) -> bool:
    """Live Songs hub: Composition owns the next hub Backing navigation."""
    if songs_hub_custom_backing_selected(session_state):
        return False
    if songs_hub_catalog_backing_selected(session_state):
        return False
    return composition_song_is_active(session_state) or picker_composition_mode(session_state)


def cpl_session_is_active(session_state: dict[str, Any]) -> bool:
    """True when the loaded song is a Custom Progression (for key display/sync)."""
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    # An explicit Catalog song pick is the top of the product order
    # (EXPLICIT USER SONG PICK > GLOBAL ACTIVE OWNER > LAST_CUSTOM), so it must
    # outrank a stale explicit_music_source_choice of custom below. Without
    # this, picking Say while a CPL progression was still loaded left this gate
    # True, and ensure_custom_active_song_identity then re-stamped
    # active_catalog_pick_key / selected_song back to the Custom song from
    # inside a Practice-Key *read* -- which is how Say showed Practice Key C
    # and, later, Original Key C.
    #
    # Scoped to a live catalog pick on purpose. Both epochs come from
    # time.time() and explicit_catalog_selection_is_authoritative resolves a tie
    # in Catalog's favour, so keying only off that flag would let an explicit
    # Catalog pick outrank a later Custom activation that happened within the
    # clock's resolution. Once Custom is reactivated the live pick is custom::
    # again and this guard correctly stops applying.
    if explicit_catalog_selection_is_authoritative(session_state):
        from songs.state import ACTIVE_CATALOG_PICK_KEY as _ACTIVE_PICK

        if _pick_key_is_catalog(str(session_state.get(_ACTIVE_PICK) or "").strip()):
            return False
    if composition_song_is_active(session_state) or picker_composition_mode(session_state):
        return False
    # Custom Global Active outranks a leftover parked catalog pick (Say/Perfect)
    # still sitting in active_catalog_pick_key after Set as Active Song.
    if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CUSTOM:
        return True
    explicit = explicit_music_source_choice(session_state)
    if explicit == SOURCE_CUSTOM:
        return True
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick_key = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    # Live Catalog pick outranks lagging Custom radio / CPL residue so Shape of You
    # never shows Original Key C after Use Catalog (H9 / Catalog↔Custom toggle).
    if _pick_key_is_catalog(pick_key):
        return False
    live_title = str(
        session_state.get("song") or session_state.get("active_song_title") or ""
    ).strip()
    if (
        live_title
        and not live_title.lower().startswith("my progression")
        and session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CATALOG
    ):
        return False
    if is_custom_progression(session_state):
        return True
    if picker_custom_progression_mode(session_state):
        return True
    if _pick_looks_composition(pick_key):
        return False
    if pick_key.startswith("custom::"):
        return True
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict) and str(meta.get("music_source") or "") == SOURCE_CUSTOM:
        return True
    if isinstance(meta, dict):
        meta_pick = str(meta.get("pick_key") or "").strip()
        if meta_pick.startswith("custom::"):
            return True
    return False


def reconcile_music_picker_source_widget(session_state: dict[str, Any]) -> bool:
    """Hydrate Songs radio + ACTIVE from the committed explicit selection.

    Custom ownership is authoritative on ordinary hydrate/rerun. A Catalog radio
    value commits here only in the no-Custom-hub transition window; mounted Custom
    hub clicks use the explicit callback path. A stale Catalog radio plus a live,
    substantive Custom source heals the widget instead of restoring an old song.

    Widget remount leftovers must never become a new source choice. Ordinary
    Catalog/Custom/Composition clicks commit via ``on_song_picker_source_change``
    or ``commit_pending_song_picker_radio_click`` (frontend change while the
    radio was already mounted); the no-hub fallback below is the sole exception.
    """
    from songs.state import ACTIVE_CATALOG_PICK_KEY
    try:
        from music_restore_phase import music_restore_phase_complete

        phase_done = music_restore_phase_complete(session_state)
    except ImportError:
        phase_done = False

    explicit_early = explicit_music_source_choice(session_state)
    # The Songs radio can change before its callback is available (notably while
    # leaving the Custom hub).  In that window the last value we actually
    # presented is the only reliable discriminator between a real
    # Custom -> Catalog click and a stale Catalog widget remount.  Commit the
    # former at this authority boundary; otherwise the Custom hydrate below
    # heals the radio and silently eats the user's source change.
    current_early = str(
        session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or ""
    ).strip()
    presented_early = str(
        session_state.get(SONG_PICKER_PRESENTED_SOURCE_KEY)
        or session_state.get(LAST_RECONCILED_SONG_PICKER_SOURCE_KEY)
        or ""
    ).strip()
    if (
        explicit_early == SOURCE_CUSTOM
        and picker_choice_is_catalog(current_early)
        # A substantive Custom hub has an intentionally stricter stale-widget
        # guard (Set-as-Active may leave Catalog mounted for a rerun).  This
        # fallback is only for the no-hub window where there is no Custom radio
        # surface capable of committing the leave itself.
        and not cpl_active_is_substantive(
            session_state.get("cpl_active_progression")
        )
        and (
            not presented_early or picker_choice_is_custom(presented_early)
        )
    ):
        begin_explicit_catalog_selection(session_state)
        commit_explicit_music_source_choice(session_state, SOURCE_CATALOG)
        set_catalog_source(session_state)
        session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = (
            SONG_PICKER_SOURCE_CATALOG
        )
        session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
        return True
    # Composition explicit must not be healed back to Catalog/Custom residue.
    if explicit_early != SOURCE_COMPOSITION:
        if phase_done and session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
            # Stale USER_CATALOG without a newer explicit Catalog epoch must not reclaim
            # after Trial Set-as-Active (E5 delayed Country Roads flake).
            if explicit_custom_activation_is_authoritative(session_state):
                session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
                session_state.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
            else:
                pick_key = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
                # USER_CATALOG can be set while identity is still custom:: (partial switch).
                # Queue a real catalog restore instead of only flipping the source flag.
                if pick_key.startswith("custom::") or (
                    isinstance(session_state.get("active_song_state"), dict)
                    and str((session_state.get("active_song_state") or {}).get("music_source") or "")
                    == SOURCE_CUSTOM
                ):
                    session_state[PENDING_CATALOG_FROM_PICKER_KEY] = True
                    if str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip() != SONG_PICKER_SOURCE_CATALOG:
                        _assign_song_picker_source_widget(session_state, SONG_PICKER_SOURCE_CATALOG)
                    session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CUSTOM
                    return True
                expected = SONG_PICKER_SOURCE_CATALOG
                current = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
                changed = False
                if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CATALOG:
                    set_catalog_source(session_state)
                    changed = True
                # Only force the Songs radio back to Catalog while the post-"Use catalog"
                # stale-Custom block is live AND we are still on Backing. On Songs, an
                # explicit Custom radio must stick immediately (H1/H8 after H9).
                page_now = str(
                    session_state.get("studio_page") or session_state.get("page") or ""
                ).strip()
                block_n = int(session_state.get("_block_stale_custom_radio_reclaim") or 0)
                force_n = int(session_state.get("_force_catalog_backing_after_use_catalog") or 0)
                if page_now == "backing" and (block_n > 0 or force_n > 0) and current != expected:
                    _assign_song_picker_source_widget(session_state, expected)
                    changed = True
                    session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = expected
                    return changed
                if current.startswith("Use Custom") or current == SONG_PICKER_SOURCE_CUSTOM:
                    # Deliberate Custom after Catalog ownership — fall through.
                    if page_now == "picker":
                        session_state.pop("_block_stale_custom_radio_reclaim", None)
                    pass
                else:
                    # Leftover Composition (or any non-Custom remount) must not
                    # outrank a committed Catalog stamp.
                    if current != expected:
                        _assign_song_picker_source_widget(session_state, expected)
                        changed = True
                    session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = expected
                    return changed

        current = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
        custom_active = custom_progression_is_active(session_state)

        # Pending catalog switch already queued (prepare reconcile → apply_pending).
        # A second reconcile in the same run (Songs radio render) must NOT heal the
        # widget back to Custom before apply_pending / on_change can run.
        if session_state.get(PENDING_CATALOG_FROM_PICKER_KEY):
            changed = False
            if current != SONG_PICKER_SOURCE_CATALOG:
                _assign_song_picker_source_widget(session_state, SONG_PICKER_SOURCE_CATALOG)
                changed = True
            session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
            return changed

        # Do NOT infer Custom→Catalog from (prev=Custom, radio=Catalog): after
        # Set-as-Active, Streamlit often lags the radio on Catalog while Custom
        # owns practice — that used to reclaim Country Roads and wipe Trial (E5).
        # Deliberate flips go through on_change / hub button (USER_CATALOG + switch)
        # or PENDING already queued above.

        # Stale catalog radio while Custom owns the source (refresh / pre-widget hydrate).
        # Force widget_safe=False so a locked radio key cannot keep Catalog and later
        # trigger an accidental Country Roads reclaim on the Songs page (E5).
        if custom_active and picker_choice_is_catalog(current):
            _assign_song_picker_source_widget(
                session_state, SONG_PICKER_SOURCE_CUSTOM, widget_safe=False
            )

    choice_live = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    # Mid-remount empty widget: do not force-assign from stamps (overwrites an
    # in-flight click before the radio remounts).
    if not choice_live:
        return False

    # Do not skip hydrate for live!=explicit here — prepare commits first.
    # Skipping without commit caused Catalog radio + Custom sidebar splits.

    explicit = explicit_music_source_choice(session_state)
    user_catalog = bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))
    if explicit == SOURCE_COMPOSITION:
        expected = song_picker_composition_option_label()
        want_active = SOURCE_COMPOSITION
    elif explicit == SOURCE_CUSTOM:
        expected = SONG_PICKER_SOURCE_CUSTOM
        want_active = SOURCE_CUSTOM
    elif explicit == SOURCE_CATALOG or user_catalog:
        expected = SONG_PICKER_SOURCE_CATALOG
        want_active = SOURCE_CATALOG
    elif phase_done and user_catalog:
        expected = SONG_PICKER_SOURCE_CATALOG
        want_active = SOURCE_CATALOG
    else:
        # No explicit stamp yet — do not invent a selection from a leftover radio.
        sync_song_picker_source_widget(session_state, force=True)
        return False

    changed = False
    if choice_live != expected:
        _assign_song_picker_source_widget(
            session_state, expected, widget_safe=False
        )
        changed = True
    if want_active == SOURCE_CATALOG:
        session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
        if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CATALOG:
            set_catalog_source(session_state)
            changed = True
    elif want_active == SOURCE_CUSTOM:
        session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
        clear_composition_one_shot_nav_flags(session_state)
        if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CUSTOM:
            set_custom_source(session_state)
            changed = True
    elif want_active == SOURCE_COMPOSITION:
        session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
        if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_COMPOSITION:
            session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_COMPOSITION
            changed = True
    session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = str(
        session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or expected
    )
    return changed


def ensure_active_music_source_from_canonical(session_state: dict[str, Any]) -> None:
    """Align session source flag with canonical custom songs after restore/hydrate."""
    if is_custom_progression(session_state):
        if not explicit_music_source_choice(session_state):
            session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_CUSTOM
        return
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        if not explicit_music_source_choice(session_state):
            session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_CATALOG
        return
    if is_composition_song(session_state):
        if not explicit_music_source_choice(session_state):
            session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_COMPOSITION
        return
    try:
        from active_song_state import ACTIVE_SONG_STATE_KEY
    except ImportError:
        return
    meta = session_state.get(ACTIVE_SONG_STATE_KEY)
    if not isinstance(meta, dict) or str(meta.get("music_source") or "") != SOURCE_CUSTOM:
        return
    try:
        from music_restore_phase import authoritative_restore_in_progress

        restore_applying = authoritative_restore_in_progress(session_state)
    except ImportError:
        restore_applying = bool(
            session_state.get("_cloud_workspace_restored_this_run")
            or session_state.get("_suite_persist_restore_applied")
        )
    pick = str(session_state.get("active_catalog_pick_key") or meta.get("pick_key") or "").strip()
    if restore_applying or pick.startswith("custom::") or custom_progression_is_active(session_state):
        session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_CUSTOM
        if not explicit_music_source_choice(session_state):
            session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_CUSTOM
        session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    elif isinstance(meta, dict) and str(meta.get("music_source") or "") == SOURCE_COMPOSITION:
        session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_COMPOSITION
        if not explicit_music_source_choice(session_state):
            session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_COMPOSITION
        session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)


def hydrate_explicit_music_source_from_active(session_state: dict[str, Any]) -> None:
    """After disk restore, seed the explicit stamp from persisted active source.

    Prevents pick-based reclaim from Composition on refresh when Custom was
    saved but the stamp key was absent from older workspace files.
    """
    if explicit_music_source_choice(session_state):
        return
    src = str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
    if src in {SOURCE_CATALOG, SOURCE_CUSTOM, SOURCE_COMPOSITION}:
        session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = src
        if src == SOURCE_CATALOG:
            session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
        else:
            session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)


def set_catalog_source(session_state: dict[str, Any]) -> None:
    try:
        from e5_reclaim_trace import note_e5_reclaim_writer

        note_e5_reclaim_writer(session_state, writer="set_catalog_source")
    except ImportError:
        pass
    # Newer explicit Custom Set-as-Active outranks stale catalog restore.
    # Intentional Catalog selection stamps EXPLICIT_CATALOG_SELECTION_EPOCH_KEY
    # first so this check returns False and the switch proceeds.
    if explicit_custom_activation_is_authoritative(session_state):
        try:
            from e5_reclaim_trace import note_e5_reclaim_writer

            note_e5_reclaim_writer(
                session_state,
                writer="set_catalog_source_blocked",
                reason="explicit_custom_epoch",
            )
        except ImportError:
            pass
        return
    session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_CATALOG
    try:
        from source_session_state import sync_catalog_session

        sync_catalog_session(session_state)
    except ImportError:
        pass


def restore_catalog_identity_from_snapshot(
    session_state: dict[str, Any],
    *,
    snap_key: str = CATALOG_BEFORE_CUSTOM_KEY,
) -> bool:
    """Restore catalog pick/title when global identity was polluted by a custom preview."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_key_is_catalog(pick):
        sel = session_state.get(SELECTED_SONG_STATE_KEY)
        if isinstance(sel, dict) and str(sel.get("title") or "").strip():
            return False
    raw = session_state.get(snap_key)
    if not isinstance(raw, dict):
        raw = session_state.get(LAST_CATALOG_STATE_KEY)
    if not isinstance(raw, dict):
        return False
    snap_pick = str(raw.get("pick_key") or "").strip()
    if not _pick_key_is_catalog(snap_pick):
        return False
    raw_sel = raw.get("selected_song")
    selected = dict(raw_sel) if isinstance(raw_sel, dict) else {}
    if not selected:
        return False
    _sync_catalog_session_surface_keys(
        session_state,
        pick_key=snap_pick,
        selected_song=selected,
    )
    pin_catalog_pick_aliases(session_state)
    session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
    try:
        from active_song_state import clear_active_song_local_edit

        clear_active_song_local_edit(session_state)
    except ImportError:
        session_state.pop("_active_song_locally_dirty", None)
    return True


def _catalog_snapshot_from_session(session_state: dict[str, Any]) -> dict[str, Any] | None:
    """Build a catalog song snapshot from the current session selection."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    sel = session_state.get(SELECTED_SONG_STATE_KEY)
    pick_key = str(
        session_state.get(ACTIVE_CATALOG_PICK_KEY)
        or (sel.get("pick_key") if isinstance(sel, dict) else "")
        or ""
    ).strip()
    # Never treat composition:: / custom:: as a catalog restore snapshot — that
    # poisons ``_last_catalog_song_state`` and later Catalog leave / Creative.
    if not _pick_key_is_catalog(pick_key):
        # Canonical active-song blob may still hold Catalog while pick is already
        # custom:: (SBI preview) — prefer that Catalog pick when present.
        meta = session_state.get("active_song_state")
        if isinstance(meta, dict) and str(meta.get("music_source") or "") == SOURCE_CATALOG:
            meta_pk = str(meta.get("pick_key") or "").strip()
            if _pick_key_is_catalog(meta_pk):
                pick_key = meta_pk
    if not _pick_key_is_catalog(pick_key):
        return None
    # Catalog library Original Key — never trust selected_song.key when it was
    # polluted by Custom C (Shape of You must snapshot as Bm, not C).
    original_key = str(
        _catalog_original_key_for_session(session_state, sel if isinstance(sel, dict) else None)
        or ""
    ).strip()
    title = ""
    artist = ""
    if isinstance(sel, dict) and str(sel.get("pick_key") or "").strip() == pick_key:
        title = str(sel.get("title") or "").strip()
        artist = str(sel.get("artist") or "").strip()
    if not title:
        title = str(
            session_state.get("active_song_title") or session_state.get("song") or ""
        ).strip()
    if not title:
        # Derive from pick label (genre\x1ftitle — artist).
        label = pick_key.split("\x1f", 1)[-1] if "\x1f" in pick_key else pick_key
        title = label.split(" — ", 1)[0].strip() or label
        if " — " in label:
            artist = label.split(" — ", 1)[-1].strip()
    selected = {
        "pick_key": pick_key,
        "title": title,
        "artist": artist,
    }
    if original_key:
        selected["key"] = original_key
    if isinstance(sel, dict) and str(sel.get("pick_key") or "").strip() == pick_key:
        selected = {**dict(sel), **selected}
    display_key = str(session_state.get("display_key") or original_key or "C").strip() or "C"
    try:
        from songs.practice_key_state import get_practice_concert_key

        sticky = str(get_practice_concert_key(session_state, pick_key) or "").strip()
        if sticky:
            display_key = sticky
    except ImportError:
        pass
    snap = {
        "pick_key": pick_key,
        "selected_song": selected,
        "display_key": display_key,
    }
    if original_key:
        snap["original_key"] = original_key
    return snap


def _catalog_title_matches_live(snap_or_pick_title: str, live_title: str) -> bool:
    a = str(snap_or_pick_title or "").strip().lower()
    b = str(live_title or "").strip().lower()
    if not a or not b:
        return False
    if b.startswith("my progression"):
        return False
    return a in b or b in a


def _resolve_catalog_pick_for_live_title(
    session_state: dict[str, Any],
    live_title: str,
) -> str:
    """Find a catalog pick whose label matches Global Active title (Shape, not Say)."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    if not live_title or live_title.lower().startswith("my progression"):
        return ""
    candidates: list[str] = []
    live_pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_key_is_catalog(live_pick):
        candidates.append(live_pick)
    for pk in session_state.get(CATALOG_RECENT_PICK_KEYS) or []:
        cand = str(pk or "").strip()
        if _pick_key_is_catalog(cand) and cand not in candidates:
            candidates.append(cand)
    for snap_key in (
        "catalog_session",
        CATALOG_BEFORE_CUSTOM_KEY,
        LAST_CATALOG_STATE_KEY,
        CATALOG_BEFORE_CREATIVE_KEY,
    ):
        raw = session_state.get(snap_key)
        if isinstance(raw, dict):
            cand = str(raw.get("pick_key") or "").strip()
            if _pick_key_is_catalog(cand) and cand not in candidates:
                candidates.append(cand)
    # Full picker catalog — Shape may be live while recent/LAST still hold Say.
    catalog = session_state.get("_reconcile_song_picker_catalog")
    if isinstance(catalog, dict):
        try:
            from song_catalog import format_pick_key
        except ImportError:
            format_pick_key = None  # type: ignore[assignment]
        for genre, songs in catalog.items():
            if not isinstance(songs, dict):
                continue
            for song_name, row in songs.items():
                label = str(song_name)
                row_title = ""
                if isinstance(row, dict):
                    row_title = str(row.get("title") or "").strip()
                title_part = label.split(" — ", 1)[0].strip()
                if not (
                    _catalog_title_matches_live(title_part, live_title)
                    or _catalog_title_matches_live(label, live_title)
                    or (row_title and _catalog_title_matches_live(row_title, live_title))
                ):
                    continue
                if format_pick_key is not None:
                    cand = format_pick_key(str(genre), song_name)
                else:
                    cand = f"{genre}\x1f{song_name}"
                if _pick_key_is_catalog(cand) and cand not in candidates:
                    candidates.append(cand)
    for cand in candidates:
        label = cand.split("\x1f", 1)[-1] if "\x1f" in cand else cand
        title_part = label.split(" — ", 1)[0].strip()
        if _catalog_title_matches_live(title_part, live_title) or _catalog_title_matches_live(
            label, live_title
        ):
            return cand
    return ""


def _is_unremembered_first_valid_pick(
    session_state: dict[str, Any],
    pick_key: str,
    song_picker_catalog: dict[str, dict[str, dict]] | None,
) -> bool:
    """True when *pick_key* is only the default catalog row (often Say), not a user pick.

    Master init / empty-catalog fallback must not become last-catalog identity.
    An explicit Songs pick (``EXPLICIT_CATALOG_PICK_COMMITTED_KEY``) is remembered
    even when it happens to be the same row as first-valid.
    A Catalog→Custom lock of a non-default song is remembered.
    Cold-start default init must not become remembered via lock/LAST merely because
    the picker needed a first-valid display value.
    """
    pk = str(pick_key or "").strip()
    if not pk or not _pick_key_is_catalog(pk):
        return False
    try:
        from song_catalog import first_valid_pick_key

        fallback = str(first_valid_pick_key(song_picker_catalog) or "").strip()
    except Exception:
        fallback = ""
    try:
        from songs.state import EXPLICIT_CATALOG_PICK_COMMITTED_KEY

        committed = str(session_state.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY) or "").strip()
    except ImportError:
        committed = ""
    if committed == pk:
        return False
    default_init = str(session_state.get(CATALOG_DEFAULT_INIT_PICK_KEY) or "").strip()
    if not default_init and session_state.get("_music_default_song_ephemeral"):
        default_init = fallback or pk
    if default_init and pk == default_init:
        return True
    lock = str(session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
    if lock == pk:
        return False
    if not fallback or pk == fallback:
        return True
    return False


def capture_catalog_before_custom(session_state: dict[str, Any]) -> bool:
    """Stamp ``_catalog_before_custom_state`` from the live Catalog Global Active.

    Call this **before** Catalog ownership is replaced by Custom on every activation
    path. Live Catalog id/title/Original Key win; never stamp Say / pick_options[0]
    / stale LAST when the live owner is Shape of You (or any other catalog song).

    Returns True when a catalog BEFORE snap was written.
    """
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    live_title = str(
        session_state.get("song") or session_state.get("active_song_title") or ""
    ).strip()
    live_pick_now = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    live_is_custom_title = bool(
        live_title.lower().startswith("my progression")
        or live_pick_now.startswith("custom::")
    )
    custom_owns_global = bool(
        live_is_custom_title
        or str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_CUSTOM
    )

    def _restore_before_from_lock(lock_pk: str) -> bool:
        """Keep/heal BEFORE to the locked Catalog pick; never leave Say under Shape lock."""
        existing = session_state.get(CATALOG_BEFORE_CUSTOM_KEY)
        if (
            isinstance(existing, dict)
            and str(existing.get("pick_key") or "").strip() == lock_pk
        ):
            return True
        for snap_key in (
            "catalog_session",
            LAST_CATALOG_STATE_KEY,
            CATALOG_BEFORE_CUSTOM_KEY,
            CATALOG_BEFORE_CREATIVE_KEY,
        ):
            raw = session_state.get(snap_key)
            if isinstance(raw, dict) and str(raw.get("pick_key") or "").strip() == lock_pk:
                session_state[CATALOG_BEFORE_CUSTOM_KEY] = dict(raw)
                return True
        # Last resort: rebuild a minimal snap from the locked pick label.
        label = lock_pk.split("\x1f", 1)[-1] if "\x1f" in lock_pk else lock_pk
        title = label.split(" — ", 1)[0].strip() or label
        artist = label.split(" — ", 1)[-1].strip() if " — " in label else ""
        probe = dict(session_state)
        probe[ACTIVE_CATALOG_PICK_KEY] = lock_pk
        orig = ""
        try:
            orig = str(_catalog_original_key_for_session(probe) or "").strip()
        except Exception:
            orig = ""
        session_state[CATALOG_BEFORE_CUSTOM_KEY] = {
            "pick_key": lock_pk,
            "original_key": orig or "C",
            "display_key": orig or "C",
            "selected_song": {
                "pick_key": lock_pk,
                "title": title,
                "artist": artist,
                "key": orig or "C",
            },
        }
        return True

    # Sticky lock wins before any live/fallback stamp. Reload hydrate often has
    # empty titles + stale Say catalog_session; never let that restamp BEFORE.
    existing_lock = str(session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
    if _pick_key_is_catalog(existing_lock):
        if custom_owns_global or not live_title:
            _restore_before_from_lock(existing_lock)
            return False
        # Catalog still owns Global: only allow restamp when live pick matches lock
        # (or title resolves to the same pick). Different live Catalog song clears
        # the lock in apply_pick_key before calling capture.

    # Do not remember master-init first_valid (Say) as last catalog.
    catalog_for_valid = session_state.get("_reconcile_song_picker_catalog")
    if not _pick_key_is_catalog(existing_lock) and _is_unremembered_first_valid_pick(
        session_state,
        live_pick_now,
        catalog_for_valid if isinstance(catalog_for_valid, dict) else None,
    ):
        return False

    # Prefer title-matched catalog pick when Global Active is still a catalog song
    # but ACTIVE_CATALOG_PICK_KEY / LAST still point at a prior song (Say).
    if live_title and not live_is_custom_title:
        matched = _resolve_catalog_pick_for_live_title(session_state, live_title)
        if matched:
            live_pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
            if live_pick != matched:
                session_state[ACTIVE_CATALOG_PICK_KEY] = matched
    live = _catalog_snapshot_from_session(session_state)
    if not live and live_title and not live_is_custom_title:
        matched = _resolve_catalog_pick_for_live_title(session_state, live_title)
        if matched:
            probe = dict(session_state)
            probe[ACTIVE_CATALOG_PICK_KEY] = matched
            live = _catalog_snapshot_from_session(probe)
    if live and _pick_key_is_catalog(str(live.get("pick_key") or "")):
        live_pk = str(live.get("pick_key") or "").strip()
        catalog_for_valid = session_state.get("_reconcile_song_picker_catalog")
        if _is_unremembered_first_valid_pick(
            session_state,
            live_pk,
            catalog_for_valid if isinstance(catalog_for_valid, dict) else None,
        ):
            live = None
        elif live:
            # Reject ambiguous snaps whose title conflicts with live Global Active title.
            snap_title = str((live.get("selected_song") or {}).get("title") or "").strip()
            if (
                live_title
                and snap_title
                and not live_is_custom_title
                and not _catalog_title_matches_live(snap_title, live_title)
            ):
                live = None
    if live and _pick_key_is_catalog(str(live.get("pick_key") or "")):
        # Prefer catalog_session Original Key when live snap fell back to "C"
        # (missing picker catalog) but the Catalog bucket already has Bm.
        live_orig = str(live.get("original_key") or "").strip()
        if not live_orig or live_orig == "C":
            cat = session_state.get("catalog_session")
            if (
                isinstance(cat, dict)
                and str(cat.get("pick_key") or "").strip() == str(live.get("pick_key") or "").strip()
            ):
                cat_orig = str(cat.get("original_key") or "").strip()
                if cat_orig and cat_orig != "C":
                    live = dict(live)
                    live["original_key"] = cat_orig
                    sel = dict(live.get("selected_song") or {})
                    sel["key"] = cat_orig
                    live["selected_song"] = sel
        # Seal sticky Practice Key onto this catalog pick for Use Catalog restore.
        # Never write Original Key into the sticky store — that overwrites C#m with Bm
        # and breaks H2 leave→return (sticky must stay the user's Practice Key).
        try:
            from songs.practice_key_state import get_practice_concert_key, set_practice_concert_key

            seal_pick = str(live.get("pick_key") or "").strip()
            seal_dk = str(live.get("display_key") or "").strip()
            seal_orig = str(live.get("original_key") or "").strip()
            if seal_pick:
                existing_pk = str(get_practice_concert_key(session_state, seal_pick) or "").strip()
                if existing_pk and seal_orig and existing_pk != seal_orig:
                    live = dict(live)
                    live["display_key"] = existing_pk
                elif seal_dk and seal_orig and seal_dk != seal_orig:
                    set_practice_concert_key(session_state, seal_dk, pick_key=seal_pick)
                elif existing_pk:
                    live = dict(live)
                    live["display_key"] = existing_pk
        except ImportError:
            pass
        lock_pk = str(live.get("pick_key") or "").strip()
        existing_lock = str(session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
        if existing_lock and lock_pk and existing_lock != lock_pk:
            # Lock is sticky until Use Catalog clears it. A same-run Say restamp
            # (title still Shape, pick lagging on Say) must not replace Shape.
            _restore_before_from_lock(existing_lock)
            return False
        session_state[CATALOG_BEFORE_CUSTOM_KEY] = live
        # Keep LAST aligned with the live Catalog owner so restore paths that
        # prefer LAST do not resurrect Say after Shape was the Global Active.
        session_state[LAST_CATALOG_STATE_KEY] = dict(live)
        if lock_pk:
            session_state[CATALOG_BEFORE_CUSTOM_LOCK_KEY] = lock_pk
        return True

    # Honor lock when Custom owns Global (or titles not yet restored on reload).
    lock_pk = str(session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
    if _pick_key_is_catalog(lock_pk) and (custom_owns_global or not live_title):
        _restore_before_from_lock(lock_pk)
        return False

    # Once Custom owns Global titles/picks, never replace a valid Catalog BEFORE.
    # Reload was stamping stale Say from catalog_session/recent[0] over Shape.
    # First-activation stamping must happen while the title is still Catalog.
    existing = session_state.get(CATALOG_BEFORE_CUSTOM_KEY)
    if (
        custom_owns_global
        and isinstance(existing, dict)
        and _pick_key_is_catalog(str(existing.get("pick_key") or ""))
    ):
        return False

    def _stamp_from_bucket(raw: Any) -> bool:
        if not isinstance(raw, dict):
            return False
        pk = str(raw.get("pick_key") or "").strip()
        if not _pick_key_is_catalog(pk):
            return False
        catalog_for_valid = session_state.get("_reconcile_song_picker_catalog")
        if _is_unremembered_first_valid_pick(
            session_state,
            pk,
            catalog_for_valid if isinstance(catalog_for_valid, dict) else None,
        ):
            return False
        bucket_title = str((raw.get("selected_song") or {}).get("title") or "").strip()
        if not bucket_title:
            label = pk.split("\x1f", 1)[-1] if "\x1f" in pk else pk
            bucket_title = label.split(" — ", 1)[0].strip()
        if live_title and not live_is_custom_title:
            if bucket_title and not _catalog_title_matches_live(bucket_title, live_title):
                return False
        existing_lock = str(session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
        if existing_lock and existing_lock != pk:
            return False
        existing_before = session_state.get(CATALOG_BEFORE_CUSTOM_KEY)
        if (
            isinstance(existing_before, dict)
            and _pick_key_is_catalog(str(existing_before.get("pick_key") or ""))
            and str(existing_before.get("pick_key") or "").strip() != pk
        ):
            # Never replace Shape BEFORE with Say via stale catalog_session/LAST
            # during Custom hydrate (empty title / mid-restore).
            return False
        # Re-resolve Original Key from catalog row for this pick (never keep Say G
        # / Custom C pollution on a Shape snap).
        healed = dict(raw)
        try:
            probe = dict(session_state)
            probe["active_catalog_pick_key"] = pk
            orig = _catalog_original_key_for_session(probe)
            bucket_orig = str(raw.get("original_key") or "").strip()
            if orig and orig != "C":
                healed["original_key"] = orig
            elif bucket_orig and bucket_orig != "C":
                healed["original_key"] = bucket_orig
                orig = bucket_orig
            if orig and orig != "C":
                sel = dict(healed.get("selected_song") or {})
                sel["key"] = orig
                sel["pick_key"] = pk
                healed["selected_song"] = sel
        except Exception:
            pass
        session_state[CATALOG_BEFORE_CUSTOM_KEY] = healed
        session_state[LAST_CATALOG_STATE_KEY] = dict(healed)
        if pk and not (existing_lock and existing_lock != pk):
            session_state[CATALOG_BEFORE_CUSTOM_LOCK_KEY] = pk
        return True

    # catalog_session is the live Catalog owner bucket — prefer it over stale
    # BEFORE/LAST (Say) once Custom has already flipped titles/picks.
    if _stamp_from_bucket(session_state.get("catalog_session")):
        return True
    # Keep an existing BEFORE only when it still matches the live Catalog title.
    existing = session_state.get(CATALOG_BEFORE_CUSTOM_KEY)
    if isinstance(existing, dict) and _pick_key_is_catalog(str(existing.get("pick_key") or "")):
        ex_title = str((existing.get("selected_song") or {}).get("title") or "").strip()
        if live_title and ex_title and _catalog_title_matches_live(ex_title, live_title):
            return False
        elif live_title and not live_is_custom_title:
            # Stale BEFORE (Say) while live Catalog title is Shape — drop it.
            session_state.pop(CATALOG_BEFORE_CUSTOM_KEY, None)
    if _stamp_from_bucket(session_state.get(LAST_CATALOG_STATE_KEY)):
        return True
    return False


def snapshot_catalog_before_custom(session_state: dict[str, Any]) -> None:
    """Remember the active catalog song before entering Custom Progression."""
    capture_catalog_before_custom(session_state)


def ensure_catalog_memory_before_leaving_for_custom(session_state: dict[str, Any]) -> None:
    """Alias for ``capture_catalog_before_custom`` (legacy call sites)."""
    capture_catalog_before_custom(session_state)


def _custom_snapshot_from_session(session_state: dict[str, Any]) -> dict[str, Any] | None:
    """Snapshot the live Custom draft for LAST_CUSTOM memory.

    Prefer a raw deepcopy of the CPL blob so incomplete drafts still snapshot;
    do not depend on Global Active being Custom.
    """
    import copy

    try:
        from custom_progression_lab import CPL_ACTIVE_KEY
    except ImportError:
        CPL_ACTIVE_KEY = "cpl_active_progression"
    raw = session_state.get(CPL_ACTIVE_KEY)
    if not isinstance(raw, dict):
        return None
    active = copy.deepcopy(raw)
    name = str(active.get("name") or "").strip()
    if not name:
        return None
    home = str(active.get("original_key_center") or "").strip()
    pick = str(custom_pick_key_for(active) or "").strip()
    snap = {"name": name, "active": active}
    if pick:
        snap["pick_key"] = pick
    if home:
        snap["custom_home_key"] = home
    practice = str(session_state.get("custom_workspace_practice_key") or "").strip()
    if not practice and pick:
        try:
            from songs.practice_key_state import get_practice_concert_key

            practice = str(get_practice_concert_key(session_state, pick) or "").strip()
        except ImportError:
            practice = ""
    custom_owns = str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_CUSTOM
    if not practice and custom_owns:
        practice = str(
            session_state.get("display_key") or active.get("practice_key") or ""
        ).strip()
    elif not practice:
        practice = str(active.get("practice_key") or "").strip()
    if practice:
        snap["practice_key"] = practice
        active["practice_key"] = practice
    return snap


def cpl_active_is_substantive(active: object) -> bool:
    """True when live CPL is a real Custom song, not the empty My Progression shell.

    ``original_sections`` alone is not enough — the default shell always has a
    truthy empty-sections dict, which previously blocked LAST_CUSTOM install.
    """
    if not isinstance(active, dict):
        return False
    title = str(active.get("name") or "").strip()
    if title and title not in {"My Progression", "My progression"}:
        return True
    for key in ("original_sections", "sections"):
        secs = active.get(key)
        if isinstance(secs, dict):
            for chs in secs.values():
                if isinstance(chs, list) and any(str(c).strip() for c in chs):
                    return True
    return False


def _cpl_chord_count(active: object) -> int:
    if not isinstance(active, dict):
        return 0
    n = 0
    for key in ("original_sections", "sections"):
        secs = active.get(key)
        if not isinstance(secs, dict):
            continue
        for chs in secs.values():
            if isinstance(chs, list):
                n += sum(1 for c in chs if str(c).strip())
    return n


# After explicit New song, do not reinstall LAST_CUSTOM over the blank draft.
CPL_SKIP_LAST_CUSTOM_RESTORE_KEY = "_cpl_skip_last_custom_restore"


def mark_cpl_intentional_new_song(session_state: dict[str, Any]) -> None:
    """User clicked New song — keep the blank draft until they load/activate another."""
    session_state[CPL_SKIP_LAST_CUSTOM_RESTORE_KEY] = True


def clear_cpl_intentional_new_song(session_state: dict[str, Any]) -> None:
    session_state.pop(CPL_SKIP_LAST_CUSTOM_RESTORE_KEY, None)


def heal_last_custom_from_library(session_state: dict[str, Any]) -> bool:
    """Restore LAST_CUSTOM from the Custom library when the snapshot is gone or generic.

    After Composition refresh, LAST_CUSTOM can be empty even though Trial Song
    is still in ``cpl_saved_progressions``. SBI Custom then shows My Progression C.
    """
    generic = {
        "",
        "My Progression",
        "My progression",
        "Custom progression",
        "Custom",
        "Custom Progression",
        "My Composition",
    }
    try:
        from creative_source_ownership_contract import GENERIC_CUSTOM_TITLES

        generic.update(GENERIC_CUSTOM_TITLES)
    except ImportError:
        pass
    snap = session_state.get(LAST_CUSTOM_STATE_KEY)
    if isinstance(snap, dict):
        exist_active = snap.get("active") if isinstance(snap.get("active"), dict) else {}
        exist_name = str((exist_active or {}).get("name") or snap.get("name") or "").strip()
        exist_orig = str((exist_active or {}).get("original_key_center") or snap.get("custom_home_key") or "").strip()
        remount = {"", "C", "C major"}
        if exist_name and exist_name not in generic and cpl_active_is_substantive(exist_active or {}):
            if exist_orig not in remount:
                return True
            # Named Trial Song with remount C: restore Original Key from the library.
            saved = session_state.get("cpl_saved_progressions")
            exist_id = str((exist_active or {}).get("id") or "").strip()
            if isinstance(saved, dict):
                for name, cand in saved.items():
                    if not isinstance(cand, dict):
                        continue
                    title = str(cand.get("name") or name or "").strip()
                    cid = str(cand.get("id") or "").strip()
                    if title != exist_name and cid != exist_id:
                        continue
                    lib_orig = str(cand.get("original_key_center") or "").strip()
                    if lib_orig and lib_orig not in remount:
                        exist_active = dict(exist_active)
                        exist_active["original_key_center"] = lib_orig
                        snap = dict(snap)
                        snap["active"] = exist_active
                        snap["custom_home_key"] = lib_orig
                        session_state[LAST_CUSTOM_STATE_KEY] = snap
                        return True
            return True
    saved = session_state.get("cpl_saved_progressions")
    if not isinstance(saved, dict) or not saved:
        return False
    recent = [
        str(n).strip()
        for n in (session_state.get(CUSTOM_RECENT_ACTIVE_NAMES_KEY) or [])
        if str(n).strip()
    ]
    names: list[str] = []
    for name in recent + [str(k) for k in saved.keys()]:
        if name and name not in generic and name not in names:
            names.append(name)
    blob = None
    title = ""
    for name in names:
        cand = saved.get(name)
        if isinstance(cand, dict) and cpl_active_is_substantive(cand):
            blob = cand
            title = str(cand.get("name") or name).strip()
            break
    if not isinstance(blob, dict):
        return False
    import copy

    active = copy.deepcopy(blob)
    if title:
        active["name"] = title
    pick = str(custom_pick_key_for(active) or "").strip()
    home = str(active.get("original_key_center") or "").strip()
    new_snap: dict[str, Any] = {"name": title or str(active.get("name") or ""), "active": active}
    if pick:
        new_snap["pick_key"] = pick
    if home:
        new_snap["custom_home_key"] = home
    session_state[LAST_CUSTOM_STATE_KEY] = new_snap
    return True


def install_last_custom_into_live_cpl(
    session_state: dict[str, Any],
    *,
    reset_practice_key_to_original: bool = False,
    ignore_new_song_skip: bool = False,
    prefer_last_custom: bool = False,
) -> bool:
    """If live CPL is non-substantive, install LAST_CUSTOM into CPL.

    Also upgrades a chordless draft whose **title matches** LAST_CUSTOM when that
    snapshot has chords (SBI Custom previously showed ``Trial Song · 0 chords``
    while the library had Em Em D D).

    Does **not** clobber an intentional New song blank (``My Progression`` / 0 chords).

    Returns True when LAST_CUSTOM was installed (or live CPL was already substantive).
    Does not promote Global Active.
    """
    try:
        from custom_progression_lab import CPL_ACTIVE_KEY, apply_cpl_session_progression
    except ImportError:
        return False
    heal_last_custom_from_library(session_state)
    live = session_state.get(CPL_ACTIVE_KEY)
    snap = session_state.get(LAST_CUSTOM_STATE_KEY)
    if not isinstance(snap, dict):
        return bool(cpl_active_is_substantive(live))
    active = snap.get("active")
    if not isinstance(active, dict) or not cpl_active_is_substantive(active):
        return bool(cpl_active_is_substantive(live))
    live_chords = _cpl_chord_count(live)
    snap_chords = _cpl_chord_count(active)
    live_name = str((live or {}).get("name") or "").strip() if isinstance(live, dict) else ""
    snap_name = str(active.get("name") or "").strip()
    remount_orig = {"", "C", "C major"}
    live_orig = str((live or {}).get("original_key_center") or "").strip() if isinstance(live, dict) else ""
    snap_orig = str(active.get("original_key_center") or snap.get("custom_home_key") or "").strip()
    live_id = str((live or {}).get("id") or "").strip() if isinstance(live, dict) else ""
    snap_id = str(active.get("id") or "").strip()
    same_identity = bool(
        (live_id and snap_id and live_id == snap_id)
        or (live_name and snap_name and live_name == snap_name)
    )
    generic_live = {
        "",
        "My Progression",
        "My progression",
        "Custom progression",
        "Custom Progression",
        "My Composition",
    }
    try:
        from creative_source_ownership_contract import GENERIC_CUSTOM_TITLES

        generic_live.update(GENERIC_CUSTOM_TITLES)
    except ImportError:
        pass
    skip_new_song = bool(session_state.get(CPL_SKIP_LAST_CUSTOM_RESTORE_KEY)) and not ignore_new_song_skip
    live_is_foreign_shell = (not live_name) or live_name in generic_live
    snap_is_named = bool(snap_name and snap_name not in generic_live)
    # SBI Custom / Custom GA must replace an empty My Progression / leftover
    # Composition shell with LAST_CUSTOM Trial — chords on the generic shell
    # are not a saved Custom identity. An intentional New song skip wins.
    if (
        not skip_new_song
        and (snap_chords > 0 or snap_is_named)
        and live_is_foreign_shell
        and not same_identity
    ):
        clear_cpl_intentional_new_song(session_state)
        apply_cpl_session_progression(
            session_state,
            dict(active),
            reset_display_key=bool(reset_practice_key_to_original),
        )
        return True
    # Explicit SBI Custom / prefer_last_custom: a named LAST_CUSTOM Trial Song
    # outranks a chord-bearing My Progression shell (Original D alone is not identity).
    live_is_named_song = bool(
        live_name and live_name not in generic_live and live_chords > 0 and cpl_active_is_substantive(live)
    )
    if prefer_last_custom and not same_identity and live_is_named_song:
        # The live draft is a real, named song (e.g. a saved song just loaded with Load
        # selected). LAST_CUSTOM is only identity memory and is stale until the next snapshot:
        # re-installing it would put the previous song's chords under the loaded song's
        # title. The live song wins and becomes the new memory.
        try:
            snapshot_last_custom_state(session_state)
        except Exception:
            pass
        return True
    if prefer_last_custom and not same_identity and (snap_chords > 0 or snap_is_named):
        clear_cpl_intentional_new_song(session_state)
        apply_cpl_session_progression(
            session_state,
            dict(active),
            reset_display_key=bool(reset_practice_key_to_original),
        )
        return True
    # Same titled Trial Song whose live Original Key was remount-clobbered to C
    # must reinstall LAST_CUSTOM D — even when chords are already present.
    if (
        live_chords > 0
        and snap_chords > 0
        and live_name
        and live_name == snap_name
        and live_orig in remount_orig
        and snap_orig
        and snap_orig not in remount_orig
    ):
        clear_cpl_intentional_new_song(session_state)
        apply_cpl_session_progression(
            session_state,
            dict(active),
            reset_display_key=bool(reset_practice_key_to_original),
        )
        return True
    if cpl_active_is_substantive(live) and live_chords > 0:
        clear_cpl_intentional_new_song(session_state)
        return True
    # Heal titled chordless draft that still bears LAST_CUSTOM's name only.
    if live_chords == 0 and snap_chords > 0 and live_name and live_name == snap_name:
        clear_cpl_intentional_new_song(session_state)
        apply_cpl_session_progression(
            session_state,
            dict(active),
            reset_display_key=bool(reset_practice_key_to_original),
        )
        return True
    if session_state.get(CPL_SKIP_LAST_CUSTOM_RESTORE_KEY) and not ignore_new_song_skip:
        return False
    if cpl_active_is_substantive(live):
        return True
    apply_cpl_session_progression(
        session_state,
        dict(active),
        reset_display_key=bool(reset_practice_key_to_original),
    )
    return True


def snapshot_last_custom_state(
    session_state: dict[str, Any],
    *,
    allow_empty_same_identity: bool = False,
) -> None:
    """Remember the Custom draft last worked on (Custom page / SBI Custom).

    LAST_CUSTOM is identity memory for the Custom workspace — not Global Active.
    Snapshot whenever the live CPL draft is substantive, even if Catalog still owns
    Global Active (user edited Custom then left via Songs without Set-as-Active).

    ``allow_empty_same_identity`` updates LAST_CUSTOM after Clear Section so a
    chordless same-title draft is not healed back from the previous snapshot.
    """
    snap = _custom_snapshot_from_session(session_state)
    if not isinstance(snap, dict) or not isinstance(snap.get("active"), dict):
        return
    try:
        if composition_song_is_active(session_state):
            return
    except Exception:
        pass
    pick = str(snap.get("pick_key") or "").strip()
    if pick.startswith("composition::"):
        return
    artist = str((snap["active"] or {}).get("artist") or "").strip()
    if artist == "Composition" or bool((snap["active"] or {}).get("is_composition")):
        return
    new_name = str(snap["active"].get("name") or "").strip()
    existing = session_state.get(LAST_CUSTOM_STATE_KEY)
    exist_name = ""
    if isinstance(existing, dict):
        exist_active = existing.get("active") if isinstance(existing.get("active"), dict) else {}
        exist_name = str(
            (exist_active or {}).get("name") or existing.get("name") or ""
        ).strip()
    generic_titles = {
        "",
        "My Progression",
        "My progression",
        "Custom progression",
        "My Composition",
    }
    try:
        from creative_source_ownership_contract import GENERIC_CUSTOM_TITLES

        generic_titles.update(GENERIC_CUSTOM_TITLES)
    except ImportError:
        pass
    if exist_name and exist_name not in generic_titles and new_name in generic_titles:
        return
    if cpl_active_is_substantive(snap["active"]):
        session_state[LAST_CUSTOM_STATE_KEY] = snap
        return
    if not allow_empty_same_identity:
        return
    existing = session_state.get(LAST_CUSTOM_STATE_KEY)
    if not isinstance(existing, dict):
        session_state[LAST_CUSTOM_STATE_KEY] = snap
        return
    existing_active = existing.get("active") if isinstance(existing.get("active"), dict) else {}
    live_name = str(snap["active"].get("name") or "").strip()
    exist_name = str(existing_active.get("name") or "").strip()
    live_id = str(snap["active"].get("id") or "").strip()
    exist_id = str(existing_active.get("id") or "").strip()
    same_identity = bool(
        (live_id and exist_id and live_id == exist_id)
        or (live_name and exist_name and live_name == exist_name)
    )
    if same_identity:
        session_state[LAST_CUSTOM_STATE_KEY] = snap


def snapshot_catalog_before_creative(
    session_state: dict[str, Any],
    *,
    refresh_if_pick_changed: bool = False,
) -> None:
    """Remember the active catalog song before entering Creative/Jam backing."""
    if is_custom_progression(session_state):
        return
    snap = _catalog_snapshot_from_session(session_state)
    if not snap:
        return
    existing = session_state.get(CATALOG_BEFORE_CREATIVE_KEY)
    if isinstance(existing, dict) and str(existing.get("pick_key") or "").strip():
        if not refresh_if_pick_changed:
            return
        from songs.state import ACTIVE_CATALOG_PICK_KEY

        live_pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        existing_pick = str(existing.get("pick_key") or "").strip()
        if live_pick and existing_pick and _pick_keys_match(
            existing_pick, live_pick, session_state=session_state
        ):
            return
    session_state[CATALOG_BEFORE_CREATIVE_KEY] = snap
    try:
        from source_session_state import sync_catalog_session

        sync_catalog_session(session_state)
    except ImportError:
        pass
    write_creative_catalog_guard_diag(
        session_state,
        catalog_snapshot_before_creative=str(snap.get("pick_key") or "").strip(),
        last_catalog_song_writer="snapshot_catalog_before_creative",
    )


def peek_catalog_restore_pin(session_state: dict[str, Any]) -> str:
    """Pinned catalog pick from a recent Use Catalog Song Backing restore."""
    return str(session_state.get(CATALOG_RESTORE_PIN_KEY) or "").strip()


def pin_catalog_restore_identity(
    session_state: dict[str, Any],
    pick_key: str,
    selected_song: dict[str, Any] | None = None,
    *,
    writer: str = "catalog_restore",
) -> None:
    """Atomically pin restored catalog identity so reconcile cannot fall back to stale picks."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    pick_key = str(pick_key or "").strip()
    if not _pick_key_is_catalog(pick_key):
        return
    session_state[CATALOG_RESTORE_PIN_KEY] = pick_key
    session_state[ACTIVE_CATALOG_PICK_KEY] = pick_key
    if isinstance(selected_song, dict) and selected_song:
        session_state[SELECTED_SONG_STATE_KEY] = dict(selected_song)
        title = str(selected_song.get("title") or "").strip()
        if title:
            session_state["song"] = title
            session_state["active_song_title"] = title
    pin_catalog_pick_aliases(session_state)
    catalog = session_state.get("_reconcile_song_picker_catalog")
    if isinstance(catalog, dict):
        try:
            from songs.state import sync_catalog_pick_identity

            sync_catalog_pick_identity(session_state, pick_key, catalog)
        except Exception:
            pass
    try:
        from active_song_state import clear_active_song_local_edit

        clear_active_song_local_edit(session_state)
    except ImportError:
        session_state.pop("_active_song_locally_dirty", None)
    snap = _catalog_snapshot_from_session(session_state)
    if snap:
        session_state[LAST_CATALOG_STATE_KEY] = snap
    try:
        from music_source_ownership import write_catalog_restore_diag

        write_catalog_restore_diag(
            session_state,
            catalog_restore_pin_pick=pick_key,
            catalog_restore_pin_writer=writer,
        )
    except ImportError:
        pass


def write_creative_catalog_guard_diag(session_state: dict[str, Any], **fields: Any) -> None:
    """Dev trace for Creative edits that must not mutate catalog ownership."""
    blob = dict(session_state.get("_creative_catalog_guard_diag") or {})
    blob.update(fields)
    session_state["_creative_catalog_guard_diag"] = blob
    if "last_catalog_song_writer" in fields:
        session_state["last_catalog_song_writer"] = str(fields.get("last_catalog_song_writer") or "").strip()


def pin_catalog_pick_aliases(session_state: dict[str, Any]) -> str:
    """Align stale picker dropdown aliases with the live catalog pick on Creative."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY, PENDING_MATCHING_SONG_DROPDOWN, SELECTED_SONG_STATE_KEY

    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if not pick:
        sel = session_state.get(SELECTED_SONG_STATE_KEY)
        if isinstance(sel, dict):
            pick = str(sel.get("pick_key") or "").strip()
    if _pick_key_is_catalog(pick):
        session_state[PENDING_MATCHING_SONG_DROPDOWN] = pick
        session_state["matching_song_dropdown"] = pick
        session_state["_master_song_pick_key"] = pick
    return pick


def restore_frozen_catalog_pick_if_mutated(
    session_state: dict[str, Any],
    before_pick: str,
    *,
    writer: str,
) -> bool:
    """Restore catalog pick when Creative widget edits incorrectly changed it."""
    try:
        from creative_key_sync import is_creative_catalog_pick_frozen
    except ImportError:
        is_creative_catalog_pick_frozen = lambda _s: False  # type: ignore[assignment,misc]
    if not is_creative_catalog_pick_frozen(session_state):
        return False
    snap = session_state.get(CATALOG_BEFORE_CREATIVE_KEY)
    snap_pick = ""
    if isinstance(snap, dict):
        snap_pick = str(snap.get("pick_key") or "").strip()
    target_pick = str(before_pick or snap_pick or "").strip()
    if not target_pick:
        return False
    current = str(session_state.get("active_catalog_pick_key") or "").strip()
    if current == target_pick:
        return False
    catalog = session_state.get("_reconcile_song_picker_catalog")
    if isinstance(catalog, dict):
        from songs.state import sync_catalog_pick_identity

        sync_catalog_pick_identity(session_state, target_pick, catalog)
    elif isinstance(snap, dict) and snap_pick == target_pick:
        from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

        session_state[ACTIVE_CATALOG_PICK_KEY] = target_pick
        raw_sel = snap.get("selected_song")
        if isinstance(raw_sel, dict) and raw_sel:
            session_state[SELECTED_SONG_STATE_KEY] = dict(raw_sel)
            title = str(raw_sel.get("title") or "").strip()
            if title:
                session_state["song"] = title
                session_state["active_song_title"] = title
        pin_catalog_pick_aliases(session_state)
    else:
        from songs.state import SELECTED_SONG_STATE_KEY

        session_state["active_catalog_pick_key"] = target_pick
        sel = session_state.get(SELECTED_SONG_STATE_KEY)
        if isinstance(sel, dict) and _pick_keys_match(
            str(sel.get("pick_key") or "").strip(),
            target_pick,
            session_state=session_state,
        ):
            title = str(sel.get("title") or "").strip()
            if title:
                session_state["song"] = title
                session_state["active_song_title"] = title
        pin_catalog_pick_aliases(session_state)
    write_creative_catalog_guard_diag(
        session_state,
        last_catalog_song_writer=f"restored_after_{writer}",
    )
    return True


def retire_catalog_transition_intents(session_state: dict[str, Any]) -> None:
    """Clear Use-catalog / Catalog-radio transition latches so a later Use Custom wins.

    USER_CATALOG / force-catalog / block-custom are *transition* intents (H9), not
    permanent locks. Explicit Songs Custom must retire them immediately (H1/H8).
    """
    session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    session_state.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
    session_state.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
    session_state.pop("_block_stale_custom_radio_reclaim", None)
    session_state.pop("_force_catalog_backing_after_use_catalog", None)


CATALOG_SWITCH_APPLIED_THIS_RUN_KEY = "_catalog_switch_applied_this_run"


def mark_catalog_switch_applied_this_run(session_state: dict[str, Any]) -> None:
    """Stamp so a lagging Custom radio cannot reclaim Custom in the same run (H9/H7)."""
    run_seq = int(session_state.get("_script_run_seq") or 0)
    session_state[CATALOG_SWITCH_APPLIED_THIS_RUN_KEY] = run_seq
    _assign_song_picker_source_widget(
        session_state, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
    )
    # Always queue for next-run apply before reconcile (widget may be locked this run).
    session_state[PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
    session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
    session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
    # Multi-run guard: Songs reconcile must not re-queue Custom while this is set.
    session_state["_catalog_owns_until_custom_click"] = True


def _ignore_stale_custom_radio_after_catalog_switch(session_state: dict[str, Any]) -> bool:
    """True when a Custom radio event is lag right after Use Catalog (H7).

    Streamlit often fires the old Custom radio on_change on the post-switch rerun,
    which used to pop ``_catalog_owns_until_custom_click`` and reclaim My Progression.
    Genuine Songs Use Custom after a couple of runs (H1/H8/H10) must still win.
    """
    page = str(session_state.get("studio_page") or session_state.get("page") or "").strip()
    block_n = int(session_state.get("_block_stale_custom_radio_reclaim") or 0)
    force_n = int(session_state.get("_force_catalog_backing_after_use_catalog") or 0)
    # Backing-only counters suppress Custom widget lag after Use catalog song backing.
    if page == "backing" and (block_n > 0 or force_n > 0):
        return True
    stamped = session_state.get(CATALOG_SWITCH_APPLIED_THIS_RUN_KEY)
    if stamped is None:
        return False
    try:
        run_seq = int(session_state.get("_script_run_seq") or 0)
        # Absorb widget lag on the switch run and the immediate following run only.
        return run_seq <= int(stamped) + 1
    except Exception:
        return bool(session_state.get("_catalog_owns_until_custom_click"))


def set_custom_source(session_state: dict[str, Any]) -> None:
    # Custom Global Active invalidates leftover "SBI follow catalog Active" from
    # a prior Songs pick. CASE A SBI Custom must be selectable.
    try:
        from source_session_state import clear_sbi_follow_active_after_explicit_catalog

        clear_sbi_follow_active_after_explicit_catalog(session_state)
    except ImportError:
        session_state.pop("_sbi_follow_active_after_explicit_catalog", None)
        session_state.pop("_sbi_follow_active_widget_seen", None)
    # Heal Catalog pick from Global Active title *before* sync — otherwise a stale
    # Say pick makes sync_catalog_session wipe a good Shape catalog_session, and
    # capture then stamps Say into _catalog_before_custom_state (H1/H9).
    leaving_catalog = str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() != SOURCE_CUSTOM
    try:
        from e5_reclaim_trace import note_e5_reclaim_writer

        # Always record Custom promotion after Catalog (H7 reclaim hunt).
        note_e5_reclaim_writer(
            session_state,
            writer="set_custom_source",
            reason=(
                "after_catalog"
                if (
                    session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                    or session_state.get(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY)
                    or str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "") == SOURCE_CATALOG
                )
                else ""
            ),
        )
    except ImportError:
        pass
    live_title = str(
        session_state.get("song") or session_state.get("active_song_title") or ""
    ).strip()
    if live_title and not live_title.lower().startswith("my progression"):
        matched = _resolve_catalog_pick_for_live_title(session_state, live_title)
        if matched:
            from songs.state import ACTIVE_CATALOG_PICK_KEY

            session_state[ACTIVE_CATALOG_PICK_KEY] = matched
    capture_catalog_before_custom(session_state)
    # Hard guarantee: never leave Say in BEFORE when Global Active title is Shape
    # (hydration can leave pick/LAST on Say while the UI already shows Shape Bm).
    live_title = str(
        session_state.get("song") or session_state.get("active_song_title") or ""
    ).strip()
    before = session_state.get(CATALOG_BEFORE_CUSTOM_KEY)
    before_pick = (
        str((before or {}).get("pick_key") or "")
        if isinstance(before, dict)
        else ""
    )
    if (
        live_title
        and not live_title.lower().startswith("my progression")
        and before_pick
        and not _catalog_title_matches_live(
            str(((before or {}).get("selected_song") or {}).get("title") or before_pick),
            live_title,
        )
    ):
        cat = session_state.get("catalog_session")
        if isinstance(cat, dict) and _pick_key_is_catalog(str(cat.get("pick_key") or "")):
            cat_title = str((cat.get("selected_song") or {}).get("title") or "").strip()
            if cat_title and _catalog_title_matches_live(cat_title, live_title):
                session_state[CATALOG_BEFORE_CUSTOM_KEY] = dict(cat)
            else:
                matched = _resolve_catalog_pick_for_live_title(session_state, live_title)
                if matched:
                    from songs.state import ACTIVE_CATALOG_PICK_KEY

                    session_state[ACTIVE_CATALOG_PICK_KEY] = matched
                    capture_catalog_before_custom(session_state)
        else:
            matched = _resolve_catalog_pick_for_live_title(session_state, live_title)
            if matched:
                from songs.state import ACTIVE_CATALOG_PICK_KEY

                session_state[ACTIVE_CATALOG_PICK_KEY] = matched
                capture_catalog_before_custom(session_state)
    retire_catalog_transition_intents(session_state)
    try:
        install_last_custom_into_live_cpl(
            session_state,
            reset_practice_key_to_original=False,
            ignore_new_song_skip=True,
            prefer_last_custom=True,
        )
    except Exception:
        pass
    try:
        import time as _time

        session_state[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = float(_time.time())
    except Exception:
        session_state[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = 1.0
    session_state.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
    session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_CUSTOM
    explicit = explicit_music_source_choice(session_state)
    # Never clobber an explicit Composition leave — that caused Composition
    # radio ↔ Custom explicit rerun loops when set_custom ran mid-ensure.
    # Catalog/empty stamps may soft-align to Custom (CPL activate / restore).
    if explicit != SOURCE_COMPOSITION and explicit != SOURCE_CUSTOM:
        session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = SOURCE_CUSTOM
    clear_composition_one_shot_nav_flags(session_state)
    try:
        from source_session_state import sync_catalog_session, sync_custom_session

        sync_catalog_session(session_state)
        sync_custom_session(session_state)
    except ImportError:
        pass
    try:
        from custom_progression_lab import (
            CPL_ACTIVE_KEY,
            CPL_LAST_DISPLAY_KEY,
            written_home_key,
        )
        from songs.practice_key_state import get_practice_concert_key

        active = active_custom_progression(session_state, CPL_ACTIVE_KEY) or {}
        pick = str(custom_pick_key_for(active) or "").strip()
        home = str(
            written_home_key(active) or active.get("original_key_center") or "C"
        ).strip() or "C"
        sticky = ""
        if pick.startswith("custom::"):
            sticky = str(get_practice_concert_key(session_state, pick, default="") or "").strip()
        if leaving_catalog:
            session_state["original_key"] = home
        # This Custom song's own saved Practice Key is restored on activation,
        # including when arriving from Catalog. Forcing ``home`` on that path
        # discarded the musician's saved Custom override, and the Original Key
        # is still stamped above so leaving Catalog stays correct.
        pk = sticky or home
        if pk:
            session_state["display_key"] = pk
            session_state["concert_key"] = pk
            session_state[CPL_LAST_DISPLAY_KEY] = pk
            try:
                from songs.key_state import PENDING_DISPLAY_KEY

                session_state[PENDING_DISPLAY_KEY] = pk
            except ImportError:
                session_state["_pending_display_key"] = pk
    except Exception:
        pass
    try:
        from workflow_musical_authority import refresh_custom_improv_concert_sections

        refresh_custom_improv_concert_sections(session_state)
    except ImportError:
        pass
    if leaving_catalog:
        # After catalog_session sync — otherwise it restamps the leftover Shape Dm.
        forget_catalog_visit_practice_key(session_state)


def promote_last_custom_for_picker_entry(session_state: dict[str, Any]) -> bool:
    """Custom→Songs: keep Custom picker only when Custom is already Global Active.

    Must not steal Catalog Global Active (Shape of You) merely because the user
    left the Custom page. LAST_CUSTOM stays snapshotted for return-to-Custom.
    """
    try:
        from songs.music_source import (
            SONG_PICKER_SOURCE_CUSTOM,
            _queue_last_custom_restore_from_session,
            custom_progression_is_active,
            install_last_custom_into_live_cpl,
            is_custom_progression,
            set_custom_source,
        )
        from songs.state import ACTIVE_CATALOG_PICK_KEY
    except ImportError:
        return False
    install_last_custom_into_live_cpl(
        session_state, reset_practice_key_to_original=False
    )
    if not (
        custom_progression_is_active(session_state) or is_custom_progression(session_state)
    ):
        return False
    session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    session_state.pop("_catalog_owns_until_custom_click", None)
    set_custom_source(session_state)
    _assign_song_picker_source_widget(
        session_state, SONG_PICKER_SOURCE_CUSTOM, widget_safe=False
    )
    session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CUSTOM
    _queue_last_custom_restore_from_session(session_state)
    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if not pick.startswith("custom::"):
        try:
            from custom_progression_lab import cpl_active_from_session
            from songs.music_source import custom_pick_key_for, ensure_custom_active_song_identity

            ensure_custom_active_song_identity(session_state)
            active = cpl_active_from_session(session_state)
            pick = str(custom_pick_key_for(active) or "").strip()
            if pick.startswith("custom::"):
                session_state[ACTIVE_CATALOG_PICK_KEY] = pick
        except ImportError:
            pass
    try:
        from workflow_musical_authority import refresh_custom_improv_concert_sections

        refresh_custom_improv_concert_sections(session_state)
    except ImportError:
        pass
    return True


def music_picker_shows_custom_hub(session_state: dict[str, Any]) -> bool:
    """True when the Song Selection UI should show the custom library, not catalog."""
    if session_state.get(CATALOG_PICKER_PENDING_EXPLICIT_KEY):
        return False
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    # Empty mid-remount must not reclaim Custom from a lagging stamp.
    if not choice:
        return False
    if picker_choice_is_catalog(choice):
        return False
    if picker_composition_mode(session_state):
        return False
    if picker_choice_is_custom(choice):
        return True
    # Live Catalog radio already handled; never show Custom hub from a stale pick
    # while the user has stamped Catalog.
    if explicit_music_source_choice(session_state) == SOURCE_CATALOG:
        return False
    return custom_progression_is_active(session_state)


def music_picker_shows_composition_hub(session_state: dict[str, Any]) -> bool:
    """True when Song Selection should show the Composition Songs library."""
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    # Empty mid-remount must not reclaim Composition from a lagging stamp —
    # hub promote would force-assign the Composition radio over Catalog/Custom.
    if not choice:
        return False
    if picker_choice_is_catalog(choice):
        return False
    if picker_custom_progression_mode(session_state) or picker_choice_is_custom(choice):
        return False
    # Live Composition radio always owns hub chrome. A stale USER_CATALOG /
    # Catalog explicit stamp from the prior Catalog visit must not keep
    # rendering Shape of You while the radio already says Composition.
    if picker_composition_mode(session_state) or "Composition" in choice:
        return True
    explicit = explicit_music_source_choice(session_state)
    if explicit in {SOURCE_CATALOG, SOURCE_CUSTOM} or bool(
        session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY)
    ):
        return False
    return composition_song_is_active(session_state)


def _expected_song_picker_source(session_state: dict[str, Any]) -> str:
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return SONG_PICKER_SOURCE_CATALOG
    if picker_custom_progression_mode(session_state):
        return SONG_PICKER_SOURCE_CUSTOM
    if picker_composition_mode(session_state):
        return song_picker_composition_option_label()
    if composition_song_is_active(session_state) or is_composition_song(session_state):
        return song_picker_composition_option_label()
    if is_custom_progression(session_state):
        return SONG_PICKER_SOURCE_CUSTOM
    return SONG_PICKER_SOURCE_CATALOG


def assign_song_picker_source_widget(
    session_state: dict[str, Any],
    value: str,
    *,
    widget_safe: bool = True,
) -> None:
    """Public wrapper for Songs source radio assignment."""
    _assign_song_picker_source_widget(session_state, value, widget_safe=widget_safe)


def _assign_song_picker_source_widget(
    session_state: dict[str, Any],
    value: str,
    *,
    widget_safe: bool = True,
) -> None:
    try:
        from session_widget_safe import safe_session_assign

        safe_session_assign(
            session_state,
            SONG_PICKER_ACTIVE_SOURCE_KEY,
            value,
            widget_safe=widget_safe,
        )
        session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = value
    except ImportError:
        try:
            session_state[SONG_PICKER_ACTIVE_SOURCE_KEY] = value
            session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = value
        except Exception:
            session_state[PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY] = value
    except Exception:
        # Streamlit locks the radio key after instantiate — queue for next run
        # (E5: Custom Set-as-Active must not crash the script mid-persist).
        session_state[PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY] = value


def apply_pending_song_picker_source_widget(session_state: dict[str, Any]) -> None:
    """Apply deferred Songs radio heal before the radio widget is created."""
    pending = session_state.pop(PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY, None)
    if pending is None:
        return
    try:
        session_state[SONG_PICKER_ACTIVE_SOURCE_KEY] = str(pending)
        session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = str(pending)
    except Exception:
        session_state[PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY] = pending


def note_song_picker_source_presented(session_state: dict[str, Any], value: str | None = None) -> None:
    """Record the Music-source radio value shown after the widget renders."""
    choice = str(value or session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    if choice:
        session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = choice


def sync_song_picker_source_widget(
    session_state: dict[str, Any],
    *,
    force: bool = False,
    widget_safe: bool = True,
) -> None:
    """Align Songs source radio to the committed selection (hydration only).

    Never treat a live radio value as a new source choice here — that is
    ``on_song_picker_source_change`` / ``commit_pending_song_picker_radio_click``
    only. Remount/refresh leftover widget values must snap to
    ``explicit_music_source_choice`` / ACTIVE, not the other way around
    (Custom→Upload→Songs must not become Catalog).

    When the Songs radio was already mounted and the live label differs from
    ``_last_song_picker_source_choice``, skip the snap so a genuine click is
    not eaten before commit.
    """
    explicit = explicit_music_source_choice(session_state)
    active = str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
    user_catalog = bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))
    if force:
        if explicit == SOURCE_COMPOSITION:
            expected = song_picker_composition_option_label()
        elif explicit == SOURCE_CUSTOM:
            expected = SONG_PICKER_SOURCE_CUSTOM
        elif explicit == SOURCE_CATALOG or user_catalog:
            expected = SONG_PICKER_SOURCE_CATALOG
        elif active == SOURCE_COMPOSITION:
            expected = song_picker_composition_option_label()
        elif active == SOURCE_CUSTOM:
            expected = SONG_PICKER_SOURCE_CUSTOM
        elif active in {SOURCE_CATALOG, "catalog", "regular_song"}:
            expected = SONG_PICKER_SOURCE_CATALOG
        else:
            expected = _expected_song_picker_source(session_state)
    else:
        expected = _expected_song_picker_source(session_state)
    current = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    # Do not skip snaps here. Songs clicks are committed in
    # ``prepare_song_picker_source_radio`` before this runs; skipping without a
    # successful commit leaves Catalog radio + Custom explicit (split identity).
    if not force:
        if current:
            return
        # Mid-remount can leave the key present but empty. Filling from a lagging
        # stamp here overwrites an in-flight leave click.
        if SONG_PICKER_ACTIVE_SOURCE_KEY in session_state:
            return
        if current == expected:
            return
    elif current == expected:
        if expected:
            session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = expected
        return
    # Forced realign respects widget locking and stages the hydrate for the next
    # run; direct mutation of a mounted Streamlit widget is not authoritative.
    _assign_song_picker_source_widget(
        session_state, expected, widget_safe=widget_safe
    )
    if expected:
        session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = expected


def snapshot_current_catalog_state(session_state: dict[str, Any]) -> None:
    """Remember the active catalog song before switching to another catalog song."""
    if is_custom_progression(session_state):
        return
    try:
        from creative_key_sync import is_creative_catalog_pick_frozen

        if is_creative_catalog_pick_frozen(session_state):
            write_creative_catalog_guard_diag(
                session_state,
                last_catalog_song_writer="snapshot_current_catalog_state_blocked",
            )
            return
    except ImportError:
        pass
    snap = _catalog_snapshot_from_session(session_state)
    if snap:
        session_state[LAST_CATALOG_STATE_KEY] = snap
        write_creative_catalog_guard_diag(
            session_state,
            last_catalog_song_writer="snapshot_current_catalog_state",
        )


def push_catalog_recent_pick_key(session_state: dict[str, Any], pick_key: str) -> None:
    """Track recent catalog picks for Load last song / quick switch."""
    pk = str(pick_key or "").strip()
    if not _pick_key_is_catalog(pk):
        return
    recent = [
        k
        for k in (session_state.get(CATALOG_RECENT_PICK_KEYS) or [])
        if str(k).strip() != pk and _pick_key_is_catalog(str(k).strip())
    ]
    recent.insert(0, pk)
    session_state[CATALOG_RECENT_PICK_KEYS] = recent[:5]


def _catalog_snapshot_for_pick_key(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> dict[str, Any] | None:
    """Build a catalog snapshot for a pick key (for recent-list fallback)."""
    pk = str(pick_key or "").strip()
    if not _pick_key_is_catalog(pk):
        return None
    for snap_key in (LAST_CATALOG_STATE_KEY, CATALOG_BEFORE_CUSTOM_KEY):
        raw = session_state.get(snap_key)
        if not isinstance(raw, dict):
            continue
        if str(raw.get("pick_key") or "").strip() == pk:
            return dict(raw)
    try:
        selected, original_key = resolve_catalog_song_for_pick(
            session_state,
            pk,
            song_picker_catalog=song_picker_catalog,
        )
    except Exception:
        return None
    if not selected:
        return None
    from songs.practice_key_state import get_practice_concert_key

    display_key = get_practice_concert_key(session_state, pick_key=pk, default=original_key)
    return {
        "pick_key": pk,
        "selected_song": dict(selected),
        "original_key": original_key,
        "display_key": display_key,
    }


def last_authoritative_catalog_snapshot(session_state: dict[str, Any]) -> dict[str, Any] | None:
    """Last Catalog selection, including the current song; never a creative pick.

    LAST is maintained by the canonical Catalog commit. Recent identities repair
    legacy sessions without that snapshot. This is distinct from browser-back.
    """
    snap = session_state.get(LAST_CATALOG_STATE_KEY)
    if isinstance(snap, dict) and _pick_key_is_catalog(str(snap.get("pick_key") or "")):
        return dict(snap)
    for raw in session_state.get(CATALOG_RECENT_PICK_KEYS) or []:
        if _pick_key_is_catalog(str(raw)):
            built = _catalog_snapshot_for_pick_key(session_state, str(raw))
            if built is not None:
                return built
    return None


def load_last_song_snapshot(session_state: dict[str, Any], *, on_catalog_page: bool) -> dict[str, Any] | None:
    """What the "Load Last Song" shortcut offers.

    On the Catalog page the current song is itself the last Catalog selection, so the
    shortcut offers the previous *distinct* Catalog song (None until one exists). From the
    Custom / Composition hubs no Catalog song is current, so the last Catalog song is the way back.
    """
    if on_catalog_page:
        return previous_catalog_snapshot(session_state)
    return last_authoritative_catalog_snapshot(session_state)


def queue_last_catalog_restore(st: Any) -> None:
    """Freeze the canonical identity at click time for the existing pre-widget queue."""
    snap = last_authoritative_catalog_snapshot(st.session_state)
    if snap is not None:
        st.session_state[PENDING_PREVIOUS_CATALOG_RESTORE_KEY] = dict(snap)


def previous_catalog_snapshot(session_state: dict[str, Any]) -> dict[str, Any] | None:
    """Previous catalog song snapshot when it differs from the active catalog pick."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    current_pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    snap = session_state.get(LAST_CATALOG_STATE_KEY)
    if isinstance(snap, dict):
        prev_pick = str(snap.get("pick_key") or "").strip()
        if _pick_key_is_catalog(prev_pick) and prev_pick != current_pick:
            return snap
    for pick_key in session_state.get(CATALOG_RECENT_PICK_KEYS) or []:
        pk = str(pick_key or "").strip()
        if not pk or pk.startswith("custom::") or pk == current_pick:
            continue
        built = _catalog_snapshot_for_pick_key(session_state, pk)
        if built is not None:
            return built
    return None


def save_last_catalog_snapshot(session_state: dict[str, Any]) -> None:
    """Backward-compatible alias for snapshot_current_catalog_state."""
    snapshot_current_catalog_state(session_state)


def queue_previous_catalog_restore(st: Any) -> None:
    """Queue previous-catalog restore for before-widget application on the next rerun."""
    st.session_state[PENDING_PREVIOUS_CATALOG_RESTORE_KEY] = True


def _commit_explicit_catalog_restore(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    writer: str,
) -> None:
    """Mark a restored catalog song as the explicitly committed pick (Load Last Song).

    Mirrors what ``apply_explicit_catalog_dropdown_pick`` leaves behind for a normal click: the
    committed pick, the restore pin, and the picker dropdown aliases. Runs before widgets, so writing
    ``matching_song_dropdown`` here is safe.
    """
    from songs.state import EXPLICIT_CATALOG_PICK_COMMITTED_KEY, SELECTED_SONG_STATE_KEY

    pick = str(pick_key or "").strip()
    if not _pick_key_is_catalog(pick):
        return
    session_state[EXPLICIT_CATALOG_PICK_COMMITTED_KEY] = pick
    try:
        sel = session_state.get(SELECTED_SONG_STATE_KEY)
        pin_catalog_restore_identity(
            session_state,
            pick,
            sel if isinstance(sel, dict) else None,
            writer=writer,
        )
    except Exception:
        pass
    pin_catalog_pick_aliases(session_state)


def apply_pending_previous_catalog_restore_before_widgets(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> bool:
    """Apply queued previous-catalog restore before sidebar/global widgets render."""
    pending = st.session_state.pop(PENDING_PREVIOUS_CATALOG_RESTORE_KEY, None)
    if not pending:
        return False
    if isinstance(pending, dict):
        pick = str(pending.get("pick_key") or "")
        if not _pick_key_is_catalog(pick):
            return False
        # This is an explicit Now Editing choice, not a passive restore/reclaimer.
        begin_explicit_catalog_selection(st.session_state)
        applied = activate_catalog_song_for_backing(
            st, pick, reason="last_catalog_restore", invalidate_backing=invalidate_backing,
            song_picker_catalog=song_picker_catalog,
        ) is not None
        if applied:
            # Record the same explicit-pick bookkeeping a dropdown / result click leaves behind.
            # Without it the identity reconciler still sees the song we came FROM as the last
            # explicitly committed pick and syncs the active song straight back to it
            # (``reconcile_pin_blocked``), so Load Last Song appeared to do nothing at all.
            _commit_explicit_catalog_restore(st.session_state, pick, writer="last_catalog_restore")
        return applied
    return restore_previous_catalog_song(
        st,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
        invalidate_backing=invalidate_backing,
    )


def restore_previous_catalog_song(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> bool:
    """Restore the previous catalog song (browser-back style shortcut)."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    session = st.session_state
    snap = previous_catalog_snapshot(session)
    if not snap:
        return False
    pick_key = str(snap.get("pick_key") or "").strip()
    if not pick_key or pick_key.startswith("custom::"):
        return False
    # Capture the song we are leaving before activate rewrites LAST.
    current_pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    leaving = None
    if current_pick and _pick_key_is_catalog(current_pick) and current_pick != pick_key:
        leaving = _catalog_snapshot_from_session(session)
        push_catalog_recent_pick_key(session, current_pick)
    # Keep ``snap`` in LAST through activate so saved Practice Key (display_key)
    # is applied for previous_catalog_restore.
    if str((session.get(LAST_CATALOG_STATE_KEY) or {}).get("pick_key") or "").strip() != pick_key:
        session[LAST_CATALOG_STATE_KEY] = dict(snap)
    ctx = activate_catalog_song_for_backing(
        st,
        pick_key,
        reason="previous_catalog_restore",
        invalidate_backing=invalidate_backing,
        song_picker_catalog=song_picker_catalog,
    )
    if ctx is None:
        return False
    if leaving:
        session[LAST_CATALOG_STATE_KEY] = dict(leaving)
    return True


def restore_last_catalog_active_song(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> bool:
    """Restore the catalog song active before Custom Progression mode."""
    session = st.session_state
    snap = session.get(CATALOG_BEFORE_CUSTOM_KEY) or session.get(LAST_CATALOG_STATE_KEY)
    if not isinstance(snap, dict) or not snap.get("pick_key"):
        return False
    pick_key = str(snap.get("pick_key") or "").strip()
    if not _pick_key_is_catalog(pick_key):
        return False
    ctx = activate_catalog_song_for_backing(
        st,
        pick_key,
        reason="last_catalog_restore",
        invalidate_backing=invalidate_backing,
        song_picker_catalog=song_picker_catalog,
    )
    return ctx is not None


def commit_catalog_active_song(
    st: Any,
    *,
    pick_key: str,
    selected_song: dict[str, Any],
    original_key: str,
    display_key: str,
    invalidate_backing,
    reason: str = "catalog_restore",
) -> None:
    """Promote a catalog song to the global active song and canonical blob."""
    from active_song_state import write_canonical_active_song_state
    from songs.playback_defaults import (
        active_song_sync_id,
        canonical_active_song_bpm,
        default_groove_for_song,
        get_song_default_meter,
        playback_song_id,
    )
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    session = st.session_state
    try:
        from e5_reclaim_trace import note_e5_reclaim_writer

        note_e5_reclaim_writer(
            session,
            writer="commit_catalog_active_song",
            reason=str(reason or ""),
            new_pick=str(pick_key or ""),
        )
    except ImportError:
        pass
    # Do not let restore/recovery catalog commits overwrite a newer Custom Set-as-Active.
    if explicit_custom_activation_is_authoritative(session):
        try:
            from e5_reclaim_trace import note_e5_reclaim_writer

            note_e5_reclaim_writer(
                session,
                writer="commit_catalog_active_song_blocked",
                reason=str(reason or "explicit_custom_epoch"),
                new_pick=str(pick_key or ""),
            )
        except ImportError:
            pass
        return
    # 2026-12-13 (owner): changing songs never asks about Multitrack here. The Issue 64 guard that
    # held this commit over an unsaved take is gone; Multitrack itself settles the previous
    # recording when it next opens with another song or key (multitrack_session_context).
    session[USER_CATALOG_SOURCE_CHOICE_KEY] = True
    # Explicit Catalog song selection must stamp ownership — otherwise a prior
    # Composition/Custom explicit stamp survives and Upload→Songs remount steals.
    commit_explicit_music_source_choice(session, SOURCE_CATALOG)
    set_catalog_source(session)
    pick_key = str(pick_key or "").strip()
    selected_song = dict(selected_song)
    # Capture prior pick BEFORE surface sync so we can clear its sticky on switch.
    _prior_pick_for_pk_reset = ""
    try:
        meta_prior = session.get("active_song_state")
        if isinstance(meta_prior, dict):
            _prior_pick_for_pk_reset = str(meta_prior.get("pick_key") or "").strip()
        if not _prior_pick_for_pk_reset:
            _prior_pick_for_pk_reset = str(session.get("active_catalog_pick_key") or "").strip()
    except Exception:
        _prior_pick_for_pk_reset = ""
    # True leave→return (Custom/Composition → Catalog) may already have synced the
    # catalog pick via apply_pick_key, so prior appears unchanged. Force a new
    # activation lifetime → Practice = Original/fixed-family (not resurrected sticky).
    _force_new_activation = bool(session.pop("_force_practice_key_new_activation", None))
    if _prior_pick_for_pk_reset and _prior_pick_for_pk_reset != pick_key:
        # Before anything reassigns it, the live key is still the previous song's (user, 2026-11-29).
        try:
            from songs.practice_key_state import note_song_change_live_key

            note_song_change_live_key(session, _prior_pick_for_pk_reset, pick_key)
        except ImportError:
            pass
    _sync_catalog_session_surface_keys(session, pick_key=pick_key, selected_song=selected_song)
    original_key = str(original_key or selected_song.get("key") or "C").strip() or "C"
    display_key = str(display_key or original_key).strip() or original_key
    _reset_reasons = (
        "catalog_source_switch",
        "creative_to_catalog",
        "switch_to_catalog_backing",
        "song_pick",
        "catalog_pick",
        "last_catalog_restore",
        "previous_catalog_restore",
    )
    _pick_identity_changed = bool(
        _force_new_activation
        or not _prior_pick_for_pk_reset
        or _prior_pick_for_pk_reset != pick_key
    )
    # Rule A (user, 2026-11-29): the same song picked again in a song-selection screen starts at its Original.
    _selection_intent = False
    try:
        from songs.practice_key_state import song_selection_intent_for as _selection_intent_for

        _selection_intent = _selection_intent_for(session, str(pick_key or ""))
    except ImportError:
        pass
    if _pick_identity_changed:
        try:
            from active_song_transition import mark_committed_active_song_change

            mark_committed_active_song_change(session)
        except ImportError:
            pass
    if reason in _reset_reasons and (_pick_identity_changed or _selection_intent):
        # Explicit *different* song/source selection → Practice = Original/Home.
        # Same canonical pick (Backing→Songs remount, duplicate catalog_pick) must
        # NOT clear a live/sticky Practice Key (Shape C#m must survive).
        try:
            from songs.practice_key_state import (
                clear_practice_concert_key,
                reset_practice_key_to_original_on_source_switch,
            )

            if _prior_pick_for_pk_reset and _prior_pick_for_pk_reset != pick_key:
                # Parked Custom Practice Keys survive catalog reclaim (Trial F).
                # Composition stickies still clear on genuine Catalog song switch.
                if not str(_prior_pick_for_pk_reset).startswith(("custom::", "custom\x1f")):
                    clear_practice_concert_key(session, _prior_pick_for_pk_reset)
            display_key = reset_practice_key_to_original_on_source_switch(
                session,
                pick_key=pick_key,
                original_key=original_key,
            )
        except ImportError:
            display_key = original_key
            session["concert_key"] = display_key
            if not session.get("_streamlit_widgets_locked_this_run"):
                session["display_key"] = display_key
            else:
                session["_pending_display_key"] = display_key
    elif reason in _reset_reasons and not _pick_identity_changed:
        # Same pick re-commit: keep sticky / live Practice, never invent Original.
        # Fixed family still rewrites sticky to the governing family member so a
        # parked per-song D cannot linger while display already shows E.
        try:
            from songs.practice_key_state import get_practice_concert_key, set_practice_concert_key
            from practice_key_mode import (
                is_fixed_practice_key_mode,
                resolve_practice_concert_key_for_song,
            )

            sticky = str(get_practice_concert_key(session, pick_key) or "").strip()
            live = str(session.get("display_key") or session.get("concert_key") or "").strip()
            display_key = resolve_practice_concert_key_for_song(
                session,
                original_key,
                pick_key=pick_key,
                fallback=sticky or live or original_key,
            )
            if is_fixed_practice_key_mode(session) and pick_key and display_key:
                set_practice_concert_key(
                    session,
                    display_key,
                    pick_key=pick_key,
                    allow_restore_original=True,
                )
                try:
                    from guitar_capo import sync_capo_from_practice_display_key

                    sync_capo_from_practice_display_key(session, display_key)
                except ImportError:
                    pass
        except ImportError:
            sticky = ""
            try:
                from songs.practice_key_state import get_practice_concert_key

                sticky = str(get_practice_concert_key(session, pick_key) or "").strip()
            except ImportError:
                pass
            live = str(session.get("display_key") or session.get("concert_key") or "").strip()
            display_key = sticky or live or original_key
    lib_record = dict(selected_song)
    default_bpm = canonical_active_song_bpm(lib_record)
    default_groove = default_groove_for_song(lib_record, infer_fn=lambda _rec, _fb: "Auto")
    default_meter = get_song_default_meter(lib_record)
    _pid = playback_song_id(
        is_custom=False,
        song_title=str(selected_song.get("title") or ""),
        song_artist=str(selected_song.get("artist") or ""),
    )
    sync_id = active_song_sync_id(pick_key=str(pick_key or "").strip(), playback_song_id=_pid, is_custom=False)
    # True catalog *song* switches may force Original Key. Same-pick restores
    # ("Use catalog song backing", leave Custom/Creative) must keep sticky PK —
    # force_reset still runs identity apply, but reconcile skips Original when
    # display_key is an explicit sticky (≠ Original).
    _force_identity_reset = reason in {
        "catalog_source_switch",
        "last_catalog_restore",
        "previous_catalog_restore",
    }
    on_active_song_identity_changed(
        st,
        pick_key=str(pick_key or "").strip(),
        title=str(selected_song.get("title") or ""),
        artist=str(selected_song.get("artist") or ""),
        original_key=original_key,
        is_custom=False,
        sync_id=sync_id,
        default_bpm=default_bpm,
        default_groove=default_groove,
        default_meter=default_meter,
        display_key=display_key,
        song_data=lib_record,
        invalidate_backing=invalidate_backing,
        force_reset=bool(_pick_identity_changed)
        and reason
        in (
            "catalog_source_switch",
            "creative_to_catalog",
            "switch_to_catalog_backing",
            "song_pick",
            "catalog_pick",
            "last_catalog_restore",
            "previous_catalog_restore",
        ),
    )
    # Force the Songs radio key immediately — widget_safe deferral leaves Custom
    # selected and the custom hub re-asserts Trial Song on the next paint.
    sync_song_picker_source_widget(session, force=True, widget_safe=False)
    session.pop(PENDING_CUSTOM_ACTIVE_SONG_KEY, None)
    note_active_source_change(st, invalidate_backing=invalidate_backing)
    ctx = {
        "pick_key": str(pick_key or "").strip(),
        "display_key": str(display_key or original_key).strip() or original_key,
        "instrument": str(session.get("instrument") or "").strip(),
        "level": str(session.get("level") or "").strip(),
        "focus": str(session.get("focus") or "").strip(),
        "selected_song": dict(selected_song),
        "music_source": SOURCE_CATALOG,
    }
    write_canonical_active_song_state(
        session,
        ctx,
        reason=reason,
        local_edit=True,
        mutate_display_key=False,
    )
    try:
        from songs.state import persist_music_local_state

        persist_music_local_state(st, save_reason="music_source_switch")
    except TypeError:
        try:
            from songs.state import persist_music_local_state

            try:
                persist_music_local_state(st, _persist_reason=reason)
            except TypeError:
                # Older persist_music_local_state(**extra) signature — stash reason
                # on session for flush paths that read it.
                st.session_state["_music_persist_save_reason"] = "music_source_switch"
                persist_music_local_state(st)
        except ImportError:
            pass
    except ImportError:
        pass
    push_catalog_recent_pick_key(session, pick_key)
    session.pop(CATALOG_DEFAULT_INIT_PICK_KEY, None)
    pin_catalog_restore_identity(
        session,
        pick_key,
        selected_song,
        writer=reason,
    )
    # Catalog commit must rewrite last-catalog + scrub stale composition::
    # leftovers so Creative/Upload cannot re-project My Composition.
    snap = _catalog_snapshot_from_session(session)
    if snap:
        session[LAST_CATALOG_STATE_KEY] = dict(snap)
        session[CATALOG_BEFORE_CREATIVE_KEY] = dict(snap)
    elif _pick_key_is_catalog(pick_key):
        # Keep LAST_CATALOG aligned with Global Catalog so Custom → Catalog restores
        # the song that was actually active (Shape), not a stale Say snap on disk.
        session[LAST_CATALOG_STATE_KEY] = {
            "pick_key": pick_key,
            "selected_song": dict(selected_song),
            "original_key": original_key,
            "display_key": display_key,
        }
    try:
        mission_ctx = session.get("improv_mission_practice_context")
        if isinstance(mission_ctx, dict):
            mission_pick = str(mission_ctx.get("pick_key") or "").strip()
            if mission_pick.startswith(("composition::", "custom::")):
                updated = dict(mission_ctx)
                updated["pick_key"] = pick_key
                updated["song_title"] = str(selected_song.get("title") or "")
                updated["display_key"] = str(display_key or original_key)
                session["improv_mission_practice_context"] = updated
    except Exception:
        pass
    try:
        from music_source_ownership import rebuild_catalog_backing_from_canonical_pick

        rebuild_catalog_backing_from_canonical_pick(
            session,
            st_like=st,
            pick_key=pick_key,
            practice_concert_key=str(display_key or original_key),
            # Same-pick remount must not force Original into sticky (C#m→Bm).
            reset_to_original=bool(_pick_identity_changed)
            and reason
            in (
                "catalog_source_switch",
                "creative_to_catalog",
                "switch_to_catalog_backing",
                "song_pick",
                "catalog_pick",
            ),
        )
    except ImportError:
        pass
    # Final Practice Key rebind AFTER identity/note_active_source_change so a
    # leftover Composition sticky A cannot win the display widget.
    if reason in _reset_reasons and display_key:
        try:
            from songs.key_state import (
                begin_display_key_owner_transition,
                clear_display_key_owner_transition,
            )

            clear_display_key_owner_transition(session)
            begin_display_key_owner_transition(
                session,
                new_owner_id=f"catalog::{pick_key}",
                canonical=str(display_key),
                stale=str(session.get("display_key") or ""),
                st_like=st,
            )
        except Exception:
            pass
        try:
            from session_widget_safe import reconcile_practice_key_fields

            reconcile_practice_key_fields(session, authoritative=str(display_key))
        except ImportError:
            session["concert_key"] = str(display_key)
            session["display_key"] = str(display_key)
            session.pop("_pending_display_key", None)


def switch_to_catalog_from_custom(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
    force: bool = False,
    explicit_activation: bool = False,
) -> bool:
    """Leave Custom/Composition for the last catalog song (or current catalog pick).

    When ``force`` is True (explicit "Use catalog song backing"), always restore
    the remembered Global Catalog source even if Custom flags were already cleared.

    ``explicit_activation`` marks the musician's own global source switch (the
    Songs-page source radio). That starts the catalog song's new activation at
    its Original Key, so a Practice Key chosen during an earlier activation of
    the same song -- even an explicit override -- does not come back.
    """
    from songs.state import ACTIVE_CATALOG_PICK_KEY, apply_pick_key, first_valid_pick_key

    session = st.session_state
    pick_now = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    # Capture Custom identity BEFORE stamping the catalog epoch — otherwise
    # is_custom_progression() yields False and soft switch early-returns.
    identity_still_custom = bool(
        pick_now.startswith("custom::")
        or pick_now.startswith("custom\x1f")
        or str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_CUSTOM
        or (
            isinstance(session.get("active_song_state"), dict)
            and str((session.get("active_song_state") or {}).get("music_source") or "") == SOURCE_CUSTOM
        )
        or (
            not session.get(USER_CATALOG_SOURCE_CHOICE_KEY)
            and (is_custom_progression(session) or custom_progression_is_active(session))
        )
    )
    leaving_creative = (
        identity_still_custom
        or composition_song_is_active(session)
        or is_composition_song(session)
        or str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
        in {SOURCE_CUSTOM, SOURCE_COMPOSITION}
        or pick_now.startswith(("custom::", "composition::"))
    )
    # True leave of Custom GA ends Custom's continuous Practice lifetime — next
    # Custom reactivation starts at Original (not resurrected Trial F). Temporary
    # SBI Custom never reaches this switch path.
    if identity_still_custom and pick_now.startswith(("custom::", "custom\x1f")):
        try:
            from songs.practice_key_state import clear_practice_concert_key

            clear_practice_concert_key(session, pick_now)
        except ImportError:
            pass
    saved_custom_epoch = session.get(EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY)
    # Stamp explicit catalog epoch BEFORE set_catalog_source so Custom epoch yields.
    begin_explicit_catalog_selection(session)
    # Drop queued Custom activation so the next prepare cannot re-apply Trial (E5 reverse).
    session.pop(PENDING_CUSTOM_ACTIVE_SONG_KEY, None)
    session.pop(PENDING_CUSTOM_LIBRARY_ACTION_KEY, None)
    try:
        from e5_reclaim_trace import note_e5_reclaim_writer

        note_e5_reclaim_writer(session, writer="switch_to_catalog_from_custom")
    except ImportError:
        pass
    if (
        not force
        and not leaving_creative
        and not identity_still_custom
        and str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
        not in {SOURCE_CUSTOM, SOURCE_COMPOSITION}
    ):
        return False
    if is_custom_progression(session) or custom_progression_is_active(session):
        snapshot_last_custom_state(session)
    session[USER_CATALOG_SOURCE_CHOICE_KEY] = True
    # Drop Composition force-open so Songs→Backing cannot rebuild Composition.
    session.pop("_composition_hub_backing_clicked", None)
    session.pop("_composition_hub_backing_pending", None)
    clear_composition_one_shot_nav_flags(session)
    try:
        from composition_songs_bridge import PENDING_COMPOSITION_ACTIVE_SONG_KEY

        session.pop(PENDING_COMPOSITION_ACTIVE_SONG_KEY, None)
    except ImportError:
        session.pop("_pending_composition_active_song_activation", None)
    session.pop("_composition_activation_from_songs_library", None)
    session.pop(CATALOG_SWITCH_APPLIED_THIS_RUN_KEY, None)
    mark_catalog_switch_applied_this_run(session)
    # Keep lock until restore succeeds so apply_pick_key can treat lock==pick as
    # an explicit Catalog switch (and BEFORE Say cannot outrank Shape lock).
    lock_pick = str(session.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()

    # prepare_canonical pops reconcile catalog; Backing click must still resolve Shape.
    song_picker_catalog = ensure_song_picker_catalog(session, song_picker_catalog)
    song_library = ensure_song_library(session, song_library)

    def _trace(msg: str) -> None:
        try:
            from pathlib import Path

            p = Path("scripts/evidence-creative-backing/e5-switch-trace.txt")
            prev = p.read_text(encoding="utf-8") if p.exists() else ""
            p.write_text(prev + msg + "\n", encoding="utf-8")
        except Exception:
            pass

    _trace(
        f"enter pick={pick_now!r} genres={list((song_picker_catalog or {}).keys())[:6]!r} "
        f"has_last={isinstance(session.get(LAST_CATALOG_STATE_KEY), dict)} "
        f"has_before={isinstance(session.get(CATALOG_BEFORE_CUSTOM_KEY), dict)} "
        f"lock={lock_pick!r}"
    )

    def _snap_for_lock(pk: str) -> dict[str, Any] | None:
        if not _pick_key_is_catalog(pk):
            return None
        for snap_key in (
            CATALOG_BEFORE_CUSTOM_KEY,
            LAST_CATALOG_STATE_KEY,
            "catalog_session",
        ):
            raw = session.get(snap_key)
            if isinstance(raw, dict) and str(raw.get("pick_key") or "").strip() == pk:
                return dict(raw)
        label = pk.split("\x1f", 1)[-1] if "\x1f" in pk else pk
        title = label.split(" — ", 1)[0].strip() or label
        artist = label.split(" — ", 1)[-1].strip() if " — " in label else ""
        return {
            "pick_key": pk,
            "selected_song": {
                "pick_key": pk,
                "title": title,
                "artist": artist,
            },
        }

    def _data_matches_pick(data: dict[str, Any], pick_key: str) -> bool:
        """Reject apply_pick blocked-returns of Custom / wrong SELECTED."""
        title = str(data.get("title") or "").strip()
        if not title:
            return False
        if title.lower().startswith("my progression"):
            return False
        label = pick_key.split("\x1f", 1)[-1] if "\x1f" in pick_key else pick_key
        expected = label.split(" — ", 1)[0].strip()
        if expected and not _catalog_title_matches_live(title, expected):
            return False
        return True

    def _try_restore_from_snap(snap: dict[str, Any], *, origin: str = "user") -> bool:
        pick_key = str(snap.get("pick_key") or "").strip()
        if not _pick_key_is_catalog(pick_key):
            return False
        if _is_unremembered_first_valid_pick(session, pick_key, song_picker_catalog):
            _trace(f"skip_unremembered_first_valid pick={pick_key!r}")
            return False
        selected = dict(snap.get("selected_song") or {})
        data = apply_pick_key(
            st,
            pick_key,
            song_picker_catalog,
            song_library=song_library,
            skip_activity_log=True,
            origin=origin,
        )
        if not data or not _data_matches_pick(data, pick_key):
            return False
        # Catalog row key is authoritative Original Key — never trust a hardcoded
        # snap fallback of "C" (that polluted Shape of You → Original Key C).
        catalog_key = str(data.get("key") or "").strip()
        snap_orig = str(snap.get("original_key") or selected.get("key") or "").strip()
        original_key = catalog_key or snap_orig or "C"
        if original_key == "C" and catalog_key and catalog_key != "C":
            original_key = catalog_key
        # Prefer non-C snap/catalog when row key is missing but snap has Bm.
        if (not catalog_key or catalog_key == "C") and snap_orig and snap_orig != "C":
            original_key = snap_orig
        selected.setdefault("title", str(data.get("title") or ""))
        selected.setdefault("artist", str(data.get("artist") or ""))
        selected["key"] = original_key
        selected["pick_key"] = pick_key
        # Explicit Catalog activation always starts at Original/Home.
        # apply_pick_key may already have stamped this catalog pick, so commit
        # would see "same pick" and keep a resurrected sticky — force new lifetime.
        # Exception: a Practice Key the user explicitly chose for this pick is
        # durable. Resetting it here made the Custom -> Catalog return show
        # Original F for a song saved as G, which only corrected itself on
        # refresh because the restore path skips this reset.
        display_key = original_key
        target_user_override = False
        saved_target_key = ""
        try:
            from songs.practice_key_state import (
                catalog_pick_has_user_practice_key_override,
                get_practice_concert_key,
            )

            # Explicit source navigation restores this pick's saved user choice.
            # Only automatic visit residue is eligible for an Original-key reset.
            target_user_override = bool(
                catalog_pick_has_user_practice_key_override(session, pick_key)
            )
            if target_user_override:
                saved_target_key = str(
                    get_practice_concert_key(session, pick_key, default="") or ""
                ).strip()
        except ImportError:
            target_user_override = False
        if target_user_override and saved_target_key:
            # Restore the saved choice and do not force a new activation
            # lifetime, which would let Original replace it on the next rerun.
            display_key = saved_target_key
        elif identity_still_custom or leaving_creative:
            try:
                from songs.practice_key_state import (
                    clear_practice_concert_key,
                    reset_practice_key_to_original_on_source_switch,
                )

                clear_practice_concert_key(session, pick_key)
                display_key = reset_practice_key_to_original_on_source_switch(
                    session,
                    pick_key=pick_key,
                    original_key=original_key,
                )
            except ImportError:
                pass
            session["_force_practice_key_new_activation"] = True
        commit_catalog_active_song(
            st,
            pick_key=pick_key,
            selected_song=selected,
            original_key=original_key,
            display_key=display_key,
            invalidate_backing=invalidate_backing,
            reason="last_catalog_restore",
        )
        # Restore succeeded — clear sticky Catalog→Custom lock.
        session.pop(CATALOG_BEFORE_CUSTOM_LOCK_KEY, None)
        _trace(
            f"after_commit pick={session.get(ACTIVE_CATALOG_PICK_KEY)!r} "
            f"source={session.get(ACTIVE_MUSIC_SOURCE_KEY)!r} "
            f"song={session.get('song')!r} orig={original_key!r} dk={display_key!r}"
        )
        return True

    # Lock pick wins over a polluted BEFORE (Say) when live Catalog was Shape.
    if _pick_key_is_catalog(lock_pick):
        lock_snap = _snap_for_lock(lock_pick)
        if lock_snap and _try_restore_from_snap(lock_snap):
            _trace(f"restored_from lock pick={lock_pick!r}")
            return True

    for snap_key in (CATALOG_BEFORE_CUSTOM_KEY, LAST_CATALOG_STATE_KEY):
        snap = session.get(snap_key)
        if isinstance(snap, dict) and _try_restore_from_snap(snap):
            _trace(f"restored_from {snap_key} pick={snap.get('pick_key')!r}")
            return True

    # Prefer the live catalog pick when leaving Custom if snaps were polluted
    # (e.g. LAST_CATALOG still Say while the user had Shape active).
    pick_key = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_key_is_catalog(pick_key):
        if _try_restore_from_snap({"pick_key": pick_key, "selected_song": {}}):
            _trace(f"restored_from live_pick={pick_key!r}")
            return True

    for pick_key in session.get(CATALOG_RECENT_PICK_KEYS) or []:
        pk = str(pick_key or "").strip()
        if not _pick_key_is_catalog(pk):
            continue
        # Do not pass original_key/display_key "C" — catalog row supplies them.
        if _try_restore_from_snap({"pick_key": pk, "selected_song": {}}):
            _trace(f"restored_from recent pick={pk!r}")
            return True

    pick_key = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_key_is_catalog(pick_key):
        # Live Catalog owner (H9 flags-cleared Shape) may still be first_valid in a
        # tiny catalog. Only skip when Custom still owns and this pick is default init.
        if identity_still_custom and _is_unremembered_first_valid_pick(
            session, pick_key, song_picker_catalog
        ):
            pick_key = ""
    if _pick_key_is_catalog(pick_key):
        data = apply_pick_key(
            st,
            pick_key,
            song_picker_catalog,
            song_library=song_library,
            skip_activity_log=True,
        )
        if data and _data_matches_pick(data, pick_key):
            original_key = str(data.get("key") or "C").strip() or "C"
            display_key = original_key
            if not identity_still_custom:
                try:
                    from songs.practice_key_state import get_practice_concert_key

                    sticky = str(get_practice_concert_key(session, pick_key) or "").strip()
                    if sticky:
                        display_key = sticky
                except ImportError:
                    pass
            else:
                try:
                    from songs.practice_key_state import clear_practice_concert_key

                    clear_practice_concert_key(session, pick_key)
                except ImportError:
                    pass
            commit_catalog_active_song(
                st,
                pick_key=pick_key,
                selected_song={
                    "pick_key": pick_key,
                    "title": str(data.get("title") or ""),
                    "artist": str(data.get("artist") or ""),
                    "key": original_key,
                },
                original_key=original_key,
                display_key=display_key,
                invalidate_backing=invalidate_backing,
                reason="last_catalog_restore",
            )
            session.pop(CATALOG_BEFORE_CUSTOM_LOCK_KEY, None)
            return True

    # Prefer lock/BEFORE target over first_valid (Say) when catalog was empty then loaded.
    preferred = lock_pick
    if not _pick_key_is_catalog(preferred):
        before = session.get(CATALOG_BEFORE_CUSTOM_KEY)
        if isinstance(before, dict):
            preferred = str(before.get("pick_key") or "").strip()
    if _pick_key_is_catalog(preferred):
        # Second chance after disk load above — catalog may have been empty on entry.
        song_picker_catalog = ensure_song_picker_catalog(session, song_picker_catalog)
        song_library = ensure_song_library(session, song_library)
        if _try_restore_from_snap(_snap_for_lock(preferred) or {"pick_key": preferred}):
            _trace(f"restored_from preferred_retry pick={preferred!r}")
            return True

    def _open_catalog_picker_keep_custom_ga() -> bool:
        """Show Catalog picker without making first_valid (Say) Global Active."""
        session[CATALOG_PICKER_PENDING_EXPLICIT_KEY] = True
        session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
        session.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
        if saved_custom_epoch is not None:
            session[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = saved_custom_epoch
        _assign_song_picker_source_widget(
            session, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
        )
        session[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
        _trace("pending_explicit_catalog_pick_keep_custom_ga")
        return True

    # Catalog radio leave must never keep composition::/custom:: or empty pick —
    # Songs→Backing would otherwise open the prior Custom card.
    live_pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if (not live_pick) or live_pick.startswith(("custom::", "composition::")):
        for snap_key in (LAST_CATALOG_STATE_KEY, CATALOG_BEFORE_CUSTOM_KEY):
            snap = session.get(snap_key)
            if isinstance(snap, dict) and _try_restore_from_snap(snap):
                return True

    # Never commit first_valid (Say) as Global Active just to leave Custom.
    if _pick_key_is_catalog(preferred) and not _is_unremembered_first_valid_pick(
        session, preferred, song_picker_catalog
    ):
        _trace(f"restore_failed_keep_attempting preferred={preferred!r}")
        snap = _snap_for_lock(preferred) or {}
        sel = dict(snap.get("selected_song") or {})
        if sel.get("title"):
            orig = str(snap.get("original_key") or sel.get("key") or "C").strip() or "C"
            commit_catalog_active_song(
                st,
                pick_key=preferred,
                selected_song=sel,
                original_key=orig,
                display_key=str(snap.get("display_key") or orig).strip() or orig,
                invalidate_backing=invalidate_backing,
                reason="last_catalog_restore",
            )
            session.pop(CATALOG_BEFORE_CUSTOM_LOCK_KEY, None)
            if str(session.get("song") or "").strip() and not str(
                session.get("song") or ""
            ).lower().startswith("trial"):
                _trace(f"restored_from snap_direct pick={preferred!r}")
                return True

    # Composition → Catalog: always establish Catalog ownership even when no
    # remembered catalog song restores. Never fall through to
    # ``_open_catalog_picker_keep_custom_ga`` (that path clears USER_CATALOG and
    # leaves composition:: pick authoritative — live Catalog UI failure).
    live_pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    leaving_composition = bool(
        live_pick.startswith("composition::")
        or composition_song_is_active(session)
        or is_composition_song(session)
        or str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_COMPOSITION
    )
    if leaving_composition:
        set_catalog_source(session)
        session[USER_CATALOG_SOURCE_CHOICE_KEY] = True
        begin_explicit_catalog_selection(session)
        _assign_song_picker_source_widget(
            session, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
        )
        session[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
        # Scrub Composition identity from active pick/selected so chart/hub
        # cannot keep treating composition:: as authoritative.
        sel = session.get("selected_song")
        if isinstance(sel, dict) and (
            bool(sel.get("is_composition"))
            or str(sel.get("source") or "") == SOURCE_COMPOSITION
            or str(sel.get("pick_key") or "").startswith("composition::")
        ):
            session["selected_song"] = {}
        if live_pick.startswith("composition::"):
            session.pop(ACTIVE_CATALOG_PICK_KEY, None)
        fv = first_valid_pick_key(song_picker_catalog)
        if fv and _pick_key_is_catalog(fv):
            if _try_restore_from_snap({"pick_key": fv, "selected_song": {}}):
                _trace(f"composition_leave_restored_first_valid pick={fv!r}")
                return True
            # Soft stamp so Songs catalog browse can resolve a row.
            session[ACTIVE_CATALOG_PICK_KEY] = fv
        _trace("composition_leave_catalog_owns_without_restore")
        return True

    return _open_catalog_picker_keep_custom_ga()


def restore_last_custom_active_song(
    st: Any,
    *,
    invalidate_backing,
    reset_practice_to_original: bool = False,
) -> bool:
    """Restore the last custom progression when returning from catalog."""
    session = st.session_state
    # Explicit Catalog ownership (Use catalog / Catalog radio) must not be
    # overwritten by LAST_CUSTOM memory (H9).
    if session.get(USER_CATALOG_SOURCE_CHOICE_KEY) or explicit_catalog_selection_is_authoritative(session):
        return False
    snap = session.get(LAST_CUSTOM_STATE_KEY)
    if isinstance(snap, dict) and isinstance(snap.get("active"), dict):
        commit_custom_active_song(
            st,
            dict(snap["active"]),
            invalidate_backing=invalidate_backing,
            reset_practice_to_original=reset_practice_to_original,
        )
        return True
    try:
        from custom_progression_lab import cpl_active_from_session

        active = cpl_active_from_session(session)
        if str(active.get("name") or "").strip():
            commit_custom_active_song(
                st,
                active,
                invalidate_backing=invalidate_backing,
                reset_practice_to_original=reset_practice_to_original,
            )
            return True
    except Exception:
        pass
    return False


def apply_pending_catalog_from_picker_before_widgets(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> bool:
    """Apply catalog restore when the picker radio shows catalog while custom is still active."""
    if not st.session_state.pop(PENDING_CATALOG_FROM_PICKER_KEY, None):
        return False
    session = st.session_state
    choice = str(session.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    # Catalog-bounce mid Custom→Composition can leave this flag set. Never let it
    # reclaim after the live radio (or explicit stamp) already left Catalog.
    if picker_choice_is_custom(choice) or picker_choice_is_composition(choice):
        return False
    if not choice:
        explicit = explicit_music_source_choice(session)
        if explicit in (SOURCE_CUSTOM, SOURCE_COMPOSITION):
            return False
    # Stale PENDING after Set-as-Active must not reclaim Country Roads while Custom
    # owns practice and the user has not stamped an explicit Catalog epoch (E5).
    if explicit_custom_activation_is_authoritative(st.session_state):
        return False
    if custom_progression_is_active(st.session_state) and not st.session_state.get(
        USER_CATALOG_SOURCE_CHOICE_KEY
    ):
        return False
    return switch_to_catalog_from_custom(
        st,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
        invalidate_backing=invalidate_backing,
    )


def ensure_composition_owns_active_song(
    st: Any,
    *,
    invalidate_backing=None,
    force: bool = False,
) -> dict[str, Any] | None:
    """Make Composition the global active owner for the arriving identity.

    Prefers the pending / live / recent composition document. Generic
    ``My Composition`` in C is only the empty-library fallback.

    Safe to call from the Songs radio callback or Composition hub when the
    radio is on Composition but Catalog/Custom still owns the active song.

    ``force=True``: chart-gate / Practice entry already verified Composition
    identity (radio, pick, or selected_song) — do not honor stale Catalog leave
    stamps that would leave chart on an empty-key Catalog song.
    """
    from composition_songs_bridge import (
        commit_composition_active_song,
        ensure_composition_library_hydrated,
        ensure_generic_composition_document,
        mark_composition_songs_source_ready,
        set_composition_source,
    )

    session = st.session_state
    # Committed Catalog/Custom leave always outranks a leftover Composition
    # radio remount (Upload→Songs). Real Composition radio clicks commit the
    # explicit stamp in ``on_song_picker_source_change`` *before* ensure runs.
    explicit_leave = explicit_music_source_choice(session)
    if not force and explicit_leave in {SOURCE_CATALOG, SOURCE_CUSTOM}:
        choice_live = str(session.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
        live_composition = bool(choice_live) and "Composition" in choice_live
        if not live_composition:
            session["_composition_ensure_skipped_explicit_leave"] = True
            return None
    if not force and session.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        session["_composition_ensure_skipped_user_catalog"] = True
        return None
    # Live Songs radio is highest authority when the widget key is mounted.
    # Hub promote / orphan recover must never force Composition over an
    # in-flight Catalog/Custom leave (verify switch + authority leave).
    # Key absent = pre-widget / unit-test / backing ensure — allow promote
    # *only* when Catalog/Custom leave stamps are also absent. Songs→Backing
    # remounts unmount the radio key while USER_CATALOG / explicit Catalog
    # still mark an intentional Catalog leave (stress Catalog hub open).
    if not force and SONG_PICKER_ACTIVE_SOURCE_KEY in session:
        choice_live = str(session.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
        if not choice_live:
            session["_composition_ensure_skipped_empty"] = True
            return None
        if picker_choice_is_catalog(choice_live):
            session["_composition_ensure_skipped_live_catalog"] = True
            return None
        if picker_choice_is_custom(choice_live):
            session["_composition_ensure_skipped_live_custom"] = True
            return None

    # Explicit Songs radio switch sets this oneshot. Refresh / hub promote /
    # chart-gate force ownership repair must preserve a saved Composition
    # Practice Key (same-source persistence). force=True clears stale Catalog
    # leave stamps only — it is NOT a Practice Key reset.
    # Custom workspace → Composition is a fresh activation even when the pick
    # is already composition:: (create composition, then Custom D, then Songs).
    prior_pick_for_pk = str(session.get("active_catalog_pick_key") or "").strip()
    reset_pk = bool(session.pop("_composition_reset_practice_on_ensure", False))
    visited_custom_workspace = bool(session.pop("_visited_custom_workspace", False))
    if visited_custom_workspace:
        reset_pk = True
        session["_composition_init_from_original"] = True
    # True leave of Catalog/Custom (or another composition:: id) must reset even
    # when the oneshot was lost — otherwise sticky-empty resolve falls back to
    # leftover display_key D from the previous owner.
    if prior_pick_for_pk and not prior_pick_for_pk.startswith(
        ("composition::", "composition\x1f")
    ):
        reset_pk = True
        session["_composition_init_from_original"] = True
    if force:
        session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    commit_explicit_music_source_choice(
        session,
        SOURCE_COMPOSITION,
        clear_composition_oneshots=False,
    )
    session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    session.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
    ensure_composition_library_hydrated(session)
    mark_composition_songs_source_ready(session)
    # Defer set_composition_source until after Practice Key is resolved when this
    # is a true leave→Composition activation — early context build can seal the
    # previous owner's display_key (D) onto Composition before reset runs.
    if not reset_pk:
        set_composition_source(session)
    # Prefer the live/saved Composition document over inventing "My Composition"
    # when the library already has a real song (Save → Songs → activate path).
    doc = None
    try:
        from composition_session_state import get_active_document, list_library_documents
        from composition_songs_bridge import find_composition_document
        from songs.state import ACTIVE_CATALOG_PICK_KEY

        pick_live = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        sel_live = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
        if pick_live.startswith("composition::"):
            doc = find_composition_document(session, pick_live)
        if doc is None:
            cid = str(sel_live.get("composition_id") or "").strip()
            if cid:
                doc = find_composition_document(session, cid)
        if doc is None and str(sel_live.get("pick_key") or "").startswith("composition::"):
            doc = find_composition_document(session, str(sel_live.get("pick_key")))
        if doc is None:
            active = get_active_document(session)
            if isinstance(active, dict) and str(active.get("id") or "").strip():
                doc = active
        if doc is None:
            rows = list_library_documents(session)
            if rows:
                doc = rows[0]
    except Exception:
        doc = None
    if doc is None:
        doc = ensure_generic_composition_document(session)
    if visited_custom_workspace:
        # A Custom workspace visit can leave its key under this Composition's pick.
        # Only a choice recorded for the Composition survives; an unrecorded
        # override from that visit is residue and the key starts at Original.
        try:
            from composition_songs_bridge import composition_pick_key_for as _comp_pick_for
            from songs.practice_key_state import (
                clear_practice_key_user_override,
                composition_practice_key_choice,
            )

            _doc_pick = str(_comp_pick_for(doc) or "").strip()
            if _doc_pick and not composition_practice_key_choice(session, _doc_pick):
                clear_practice_key_user_override(session, _doc_pick)
        except ImportError:
            pass
    try:
        commit_composition_active_song(
            st,
            doc,
            invalidate_backing=invalidate_backing,
            reset_practice_to_original=reset_pk,
        )
        if reset_pk:
            # commit_composition stamps source; ensure flag if commit skipped it.
            try:
                if str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "") != SOURCE_COMPOSITION:
                    set_composition_source(session)
            except Exception:
                pass
    except Exception as exc:
        # Keep source flag + doc even if identity commit fails mid-flight.
        session["_composition_ensure_commit_error"] = f"{type(exc).__name__}: {exc}"
        # Still stamp composition:: ownership so hub ready cannot stall on custom::.
        try:
            from composition_songs_bridge import (
                composition_pick_key_for,
                composition_selected_song_record,
            )
            from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

            selected = composition_selected_song_record(doc)
            pick_key = str(
                selected.get("pick_key") or composition_pick_key_for(doc) or ""
            ).strip()
            if pick_key:
                session[ACTIVE_CATALOG_PICK_KEY] = pick_key
                session[SELECTED_SONG_STATE_KEY] = selected
        except Exception:
            pass
        # Do not re-raise: ownership stamp above is enough for hub readiness;
        # key hydration retries on the next pre-widget rerun.
        if reset_pk:
            try:
                set_composition_source(session)
            except Exception:
                pass
    _assign_song_picker_source_widget(
        session,
        song_picker_composition_option_label(),
    )
    # Final ownership guard — Custom refresh leftovers must never stick.
    try:
        from composition_songs_bridge import (
            composition_pick_key_for,
            composition_selected_song_record,
        )
        from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

        live_pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        if not live_pick.startswith("composition::"):
            selected = composition_selected_song_record(doc)
            pick_key = str(
                selected.get("pick_key") or composition_pick_key_for(doc) or ""
            ).strip()
            if pick_key:
                session[ACTIVE_CATALOG_PICK_KEY] = pick_key
                session[SELECTED_SONG_STATE_KEY] = selected
                session["_composition_ensure_forced_pick"] = pick_key
    except Exception:
        pass
    session.pop("_composition_ensure_commit_error", None)
    session["_composition_ensure_ok"] = {
        "pick": str(session.get("active_catalog_pick_key") or ""),
        "source": str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or ""),
        "active": bool(composition_song_is_active(session)),
    }
    return doc


def picker_label_to_music_source(choice: str) -> str:
    """Map a Songs radio label to SOURCE_* (empty when unrecognized/empty)."""
    text = str(choice or "").strip()
    if not text:
        return ""
    if "Composition" in text:
        return SOURCE_COMPOSITION
    if picker_choice_is_custom(text):
        return SOURCE_CUSTOM
    return SOURCE_CATALOG


def expected_song_picker_label_for_explicit(session_state: dict[str, Any]) -> str:
    """Radio label that matches the committed explicit / catalog stamp."""
    explicit = explicit_music_source_choice(session_state)
    user_catalog = bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))
    if explicit == SOURCE_COMPOSITION:
        return song_picker_composition_option_label()
    if explicit == SOURCE_CUSTOM:
        return SONG_PICKER_SOURCE_CUSTOM
    if explicit == SOURCE_CATALOG or user_catalog:
        return SONG_PICKER_SOURCE_CATALOG
    active = str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
    if active == SOURCE_COMPOSITION:
        return song_picker_composition_option_label()
    if active == SOURCE_CUSTOM:
        return SONG_PICKER_SOURCE_CUSTOM
    if active in {SOURCE_CATALOG, "catalog", "regular_song"}:
        return SONG_PICKER_SOURCE_CATALOG
    return _expected_song_picker_source(session_state)


def commit_pending_song_picker_radio_click(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> bool:
    """Commit a frontend radio change that landed before hydrate can snap it.

    Streamlit applies the new widget value before script body runs. If we
    ``sync(..., force=True)`` first, a Custom→Catalog/Composition click is
    overwritten. Detect intent when the live radio's source disagrees with
    ``explicit_music_source_choice``.

    Called only from ``prepare_song_picker_source_radio`` on Songs. Off Songs
    already snaps the dormant radio to explicit so Upload→Songs should arrive
    aligned (live_src == explicit) and this no-ops. A genuine click always
    disagrees with explicit until commit runs.
    """
    session_state = st.session_state
    live = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    live_src = picker_label_to_music_source(live)
    explicit = explicit_music_source_choice(session_state)
    if not live_src or not explicit or live_src == explicit:
        return False
    # A queued programmatic heal toward the committed source means this run's
    # radio value is a restored frontend leftover, not a click (the widget was
    # already mounted when the source changed, e.g. a Karaoke row activating a
    # catalog song). Committing it would reinstate the source the user left.
    pending = str(session_state.get(PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    if pending and pending != live and picker_label_to_music_source(pending) == explicit:
        return False
    session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = live
    session_state[SONGS_SOURCE_RADIO_MOUNTED_KEY] = True
    on_song_picker_source_change(
        st,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
        invalidate_backing=invalidate_backing,
    )
    return True


def prepare_song_picker_source_radio(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> None:
    """Before mounting the Songs source radio: commit click or hydrate.

    Order is load-bearing: pending click commit must run before
    ``sync(..., force=True)`` so hydrate cannot eat the frontend value.
    """
    if commit_pending_song_picker_radio_click(
        st,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
        invalidate_backing=invalidate_backing,
    ):
        return
    sync_song_picker_source_widget(st.session_state, force=True)
    reconcile_music_picker_source_widget(st.session_state)
    cur = str(st.session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    if cur:
        st.session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = cur


def mark_song_picker_source_radio_mounted(session_state: dict[str, Any]) -> None:
    """Call immediately after ``st.radio`` for the Songs source toggle."""
    session_state[SONGS_SOURCE_RADIO_MOUNTED_KEY] = True
    cur = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    if cur:
        session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = cur


def on_song_picker_source_change(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
    in_callback: bool = False,
) -> None:
    """Radio callback: switch catalog ↔ custom ↔ composition without post-render loops.

    ``in_callback`` is True when this runs as the radio's ``on_change``. Streamlit
    reruns on its own once a callback returns, so calling ``st.rerun()`` there is a
    no-op that only renders a warning banner above the page.
    """

    def _rerun() -> None:
        if not in_callback:
            st.rerun()

    choice = str(st.session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    if "Composition" in choice:
        # After "Use catalog song backing", Streamlit often re-fires the prior
        # Composition radio on the next remount. That used to pop USER_CATALOG,
        # rewrite pick to composition::, and reclaim Composition (R1 D).
        # Genuine Songs Composition clicks still win once force/block age out.
        _force_cat = int(
            st.session_state.get("_force_catalog_backing_after_use_catalog") or 0
        )
        _block_comp = int(
            st.session_state.get("_block_stale_composition_radio_reclaim") or 0
        )
        if _force_cat > 0 or _block_comp > 0:
            if _block_comp > 0:
                st.session_state["_block_stale_composition_radio_reclaim"] = _block_comp - 1
                if st.session_state["_block_stale_composition_radio_reclaim"] <= 0:
                    st.session_state.pop("_block_stale_composition_radio_reclaim", None)
            _assign_song_picker_source_widget(
                st.session_state, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
            )
            st.session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = (
                SONG_PICKER_SOURCE_CATALOG
            )
            return
        # Commit stamp first so the same-rerun reconcile / open-backing cannot
        # reclaim Custom from a stale custom:: pick.
        st.session_state.pop(PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY, None)
        st.session_state.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
        # Explicit Composition click must clear Catalog leave stamps immediately
        # so hub chrome cannot keep returning Catalog while radio says Composition.
        st.session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
        already = explicit_music_source_choice(st.session_state) == SOURCE_COMPOSITION
        # Catalog/Custom → Composition radio is an explicit song/source selection:
        # Practice Key must start at Composition Original (not resurrect sticky A).
        if not already:
            st.session_state["_composition_reset_practice_on_ensure"] = True
        commit_explicit_music_source_choice(
            st.session_state,
            SOURCE_COMPOSITION,
            clear_composition_oneshots=False,
        )
        last_choice = str(
            st.session_state.get(LAST_SONG_PICKER_SOURCE_CHOICE_KEY) or ""
        ).strip()
        st.session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = choice
        # Same-composition radio remounts keep sticky PK. Custom/Catalog →
        # Composition, or a leftover custom:: pick, is a fresh activation.
        prior_pick = str(st.session_state.get("active_catalog_pick_key") or "").strip()
        from_other_source = bool(
            st.session_state.get("_visited_custom_workspace")
            or (prior_pick and not prior_pick.startswith("composition::"))
            or picker_choice_is_custom(last_choice)
            or (last_choice and "Composition" not in last_choice)
        )
        if from_other_source or prior_pick.startswith("custom::"):
            st.session_state["_composition_reset_practice_on_ensure"] = True
        try:
            ensure_composition_owns_active_song(
                st,
                invalidate_backing=invalidate_backing,
            )
        except Exception as exc:
            # Still force the widget label; hub promote retries ownership.
            st.session_state["_composition_radio_ensure_error"] = (
                f"{type(exc).__name__}: {exc}"
            )
            try:
                _assign_song_picker_source_widget(
                    st.session_state,
                    song_picker_composition_option_label(),
                )
            except Exception:
                pass
        else:
            st.session_state.pop("_composition_radio_ensure_error", None)
        if not already or from_other_source:
            _rerun()
        return
    if picker_choice_is_custom(choice):
        # After "Use catalog song backing/instead", suppress stale Custom radio
        # restores from Streamlit widget lag (H7/H9). Genuine Songs Custom a few
        # seconds later still wins (H1/H8) once the Catalog epoch ages out.
        # Never suppress when Composition owns — explicit Composition→Custom must
        # always take ownership (Catalog-switch lag stamps are unrelated).
        leaving_composition = bool(
            composition_song_is_active(st.session_state)
            or is_composition_song(st.session_state)
            or str(st.session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
            == SOURCE_COMPOSITION
            or str(st.session_state.get("active_catalog_pick_key") or "")
            .strip()
            .startswith("composition::")
        )
        # A mounted Catalog radio actually changing to Custom is a new explicit
        # choice. The short post-Catalog guard only absorbs the old Custom
        # widget's echo, whose last presented value was still Custom.
        genuine_catalog_to_custom_click = bool(
            in_callback
            and str(st.session_state.get("studio_page") or "") == "picker"
            and picker_choice_is_catalog(str(st.session_state.get(SONG_PICKER_PRESENTED_SOURCE_KEY) or ""))
        )
        if (not leaving_composition) and not genuine_catalog_to_custom_click and _ignore_stale_custom_radio_after_catalog_switch(
            st.session_state
        ):
            _block_n = int(st.session_state.get("_block_stale_custom_radio_reclaim") or 0)
            if _block_n > 0:
                st.session_state["_block_stale_custom_radio_reclaim"] = _block_n - 1
                if st.session_state["_block_stale_custom_radio_reclaim"] <= 0:
                    st.session_state.pop("_block_stale_custom_radio_reclaim", None)
            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    st.session_state,
                    writer="on_song_picker_source_change_ignored",
                    reason="stale_custom_radio_after_use_catalog",
                )
            except ImportError:
                pass
            _assign_song_picker_source_widget(
                st.session_state, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
            )
            st.session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
            return
        # Songs (or other): retire Catalog transition intents; explicit Custom wins.
        session_state = st.session_state
        session_state.pop("_catalog_owns_until_custom_click", None)
        retire_catalog_transition_intents(session_state)
        # Intentional leave Composition — drop leftover/in-flight hub Backing
        # one-shots before commit so mid-run preserve cannot keep force-open.
        st.session_state.pop("_composition_hub_backing_clicked", None)
        st.session_state.pop("_force_composition_backing_open", None)
        st.session_state.pop("_composition_hub_backing_pending", None)
        # Drop lagging Composition/Catalog pending widget stamps so the next
        # apply_pending_widget_hydrates cannot snap the radio back.
        st.session_state.pop(PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY, None)
        # Drop Catalog-bounce restore oneshot (Custom→Composition bounce).
        st.session_state.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
        try:
            from composition_songs_bridge import PENDING_COMPOSITION_ACTIVE_SONG_KEY

            st.session_state.pop(PENDING_COMPOSITION_ACTIVE_SONG_KEY, None)
        except ImportError:
            st.session_state.pop("_pending_composition_active_song_activation", None)
        st.session_state.pop("_composition_activation_from_songs_library", None)
        st.session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = choice
        try:
            from custom_progression_lab import cpl_active_from_session

            # Do not pre-stamp SOURCE_CUSTOM / set_custom_source before commit.
            # commit_custom_active_song must observe the prior Catalog/Composition
            # owner so fresh-activation seals Practice Key at Original (R1).
            if not restore_last_custom_active_song(
                st,
                invalidate_backing=invalidate_backing,
                reset_practice_to_original=True,
            ):
                commit_custom_active_song(
                    st,
                    cpl_active_from_session(st.session_state),
                    invalidate_backing=invalidate_backing,
                    reset_practice_to_original=True,
                )
            else:
                note_active_source_change(st, invalidate_backing=invalidate_backing)
                # restore already committed; force a second persist if pick
                # still looks non-custom (defensive against partial restores).
                pick = str(st.session_state.get("active_catalog_pick_key") or "").strip()
                if not pick.startswith("custom::"):
                    commit_custom_active_song(
                        st,
                        cpl_active_from_session(st.session_state),
                        invalidate_backing=invalidate_backing,
                        reset_practice_to_original=True,
                    )
        except Exception:
            try:
                from custom_progression_lab import cpl_active_from_session

                commit_custom_active_song(
                    st,
                    cpl_active_from_session(st.session_state),
                    invalidate_backing=invalidate_backing,
                    reset_practice_to_original=True,
                )
            except Exception:
                try:
                    from custom_progression_lab import cpl_active_from_session

                    queue_custom_active_song_activation(
                        st, cpl_active_from_session(st.session_state)
                    )
                except Exception:
                    pass
        # Composition → Custom: never leave composition:: authoritative after an
        # explicit Custom radio click (mirror Catalog leave scrub).
        pick_after = str(st.session_state.get("active_catalog_pick_key") or "").strip()
        if pick_after.startswith("composition::") or composition_song_is_active(
            st.session_state
        ):
            set_custom_source(st.session_state)
            try:
                from custom_progression_lab import cpl_active_from_session

                if not str(st.session_state.get("active_catalog_pick_key") or "").startswith(
                    "custom::"
                ):
                    commit_custom_active_song(
                        st,
                        cpl_active_from_session(st.session_state),
                        invalidate_backing=invalidate_backing,
                        reset_practice_to_original=True,
                    )
            except Exception:
                st.session_state.pop("active_catalog_pick_key", None)
        st.session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CUSTOM
        _rerun()
        return
    # Catalog — stamp before leaving_non_catalog detection so composition_active
    # does not stay True from a stale composition:: pick.
    # Stale Catalog radio callbacks after Custom Set-as-Active must not reclaim
    # Country Roads (E5). Distinguish:
    # - Spurious: Custom owns AND the radio never left Catalog (presented still Catalog)
    #   → heal, ignore.
    # - Genuine: Custom owns AND radio was showing Custom (or last reconciled Custom),
    #   user selected Catalog → switch immediately. Explicit user choice always wins.
    if explicit_custom_activation_is_authoritative(st.session_state):
        presented = str(st.session_state.get(SONG_PICKER_PRESENTED_SOURCE_KEY) or "").strip()
        presented_custom = presented.startswith("Use Custom") or presented == SONG_PICKER_SOURCE_CUSTOM
        last_rec = str(st.session_state.get(LAST_RECONCILED_SONG_PICKER_SOURCE_KEY) or "").strip()
        last_was_custom = last_rec.startswith("Use Custom") or last_rec == SONG_PICKER_SOURCE_CUSTOM
        genuine_catalog_from_custom = presented_custom or last_was_custom
        if not genuine_catalog_from_custom:
            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    st.session_state,
                    writer="on_song_picker_source_change_ignored",
                    reason="stale_catalog_widget_not_presented_custom",
                )
            except ImportError:
                pass
            st.session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            _assign_song_picker_source_widget(
                st.session_state, SONG_PICKER_SOURCE_CUSTOM, widget_safe=False
            )
            st.session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CUSTOM
            return
    # Intentional leave Composition — drop leftover/in-flight hub Backing one-shots
    # before commit (mid-run preserve must not keep force-open across Catalog radio).
    st.session_state.pop("_composition_hub_backing_clicked", None)
    st.session_state.pop("_force_composition_backing_open", None)
    st.session_state.pop("_composition_hub_backing_pending", None)
    st.session_state.pop(PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY, None)
    # Drop queued Composition activate so chart-gate cannot re-steal Catalog.
    try:
        from composition_songs_bridge import PENDING_COMPOSITION_ACTIVE_SONG_KEY

        st.session_state.pop(PENDING_COMPOSITION_ACTIVE_SONG_KEY, None)
    except ImportError:
        st.session_state.pop("_pending_composition_active_song_activation", None)
    st.session_state.pop("_composition_activation_from_songs_library", None)
    commit_explicit_music_source_choice(st.session_state, SOURCE_CATALOG)
    st.session_state[LAST_SONG_PICKER_SOURCE_CHOICE_KEY] = choice
    st.session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
    begin_explicit_catalog_selection(st.session_state)
    st.session_state[SONG_PICKER_PRESENTED_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
    mark_catalog_switch_applied_this_run(st.session_state)
    leaving_non_catalog = (
        is_custom_progression(st.session_state)
        or custom_progression_is_active(st.session_state)
        or composition_song_is_active(st.session_state)
        or is_composition_song(st.session_state)
        or str(st.session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
        in {SOURCE_CUSTOM, SOURCE_COMPOSITION}
        or str(st.session_state.get("active_catalog_pick_key") or "")
        .strip()
        .startswith(("custom::", "composition::"))
    )
    # Explicit Catalog leave: drop prior Composition Practice sticky so a later
    # return starts at Composition Original (not resurrected A).
    if leaving_non_catalog:
        try:
            from songs.practice_key_state import clear_practice_concert_key

            leave_pick = str(st.session_state.get("active_catalog_pick_key") or "").strip()
            if leave_pick.startswith(("composition::", "composition\x1f")):
                clear_practice_concert_key(st.session_state, leave_pick)
        except ImportError:
            pass
    if leaving_non_catalog:
        switch_to_catalog_from_custom(
            st,
            song_picker_catalog=song_picker_catalog,
            song_library=song_library,
            invalidate_backing=invalidate_backing,
            explicit_activation=True,
        )
    _rerun()
    return


def _queue_last_custom_restore_from_session(session_state: dict[str, Any]) -> bool:
    """Queue LAST_CUSTOM / CPL active for before-widget commit (Songs Use Custom)."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    # Source flag alone is not enough — after H9, set_custom_source may flip the
    # flag while Global identity is still Shape. Only skip when Custom already owns.
    if pick.startswith("custom::") and is_custom_progression(session_state):
        return False
    active = None
    snap = session_state.get(LAST_CUSTOM_STATE_KEY)
    if isinstance(snap, dict) and isinstance(snap.get("active"), dict):
        active = copy.deepcopy(snap["active"])
    if active is None:
        try:
            from custom_progression_lab import cpl_active_from_session

            candidate = cpl_active_from_session(session_state)
            if str(candidate.get("name") or "").strip():
                active = candidate
        except Exception:
            active = None
    if not isinstance(active, dict):
        return False
    try:
        import time as _time

        session_state[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = float(_time.time())
    except Exception:
        session_state[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = 1.0
    session_state.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
    session_state["cpl_active_progression"] = active
    session_state[PENDING_CUSTOM_ACTIVE_SONG_KEY] = {
        "cpl_active_key": "cpl_active_progression",
    }
    return True


def reconcile_picker_music_source(session_state: dict[str, Any]) -> bool:
    """Align active source with Songs page picker widget before widgets render."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    page = str(
        session_state.get("studio_page") or session_state.get("page") or ""
    ).strip()
    choice = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
    choice_custom = choice.startswith("Use Custom") or choice == SONG_PICKER_SOURCE_CUSTOM
    # After Use catalog, heal lagging Custom radio ONLY on Backing (widget lag).
    # On Songs, the same latch must never defeat an explicit Use Custom (H1/H8).
    if (
        page == "backing"
        and int(session_state.get("_block_stale_custom_radio_reclaim") or 0) > 0
        and choice_custom
    ):
        _assign_song_picker_source_widget(
            session_state, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
        )
        session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
        session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
        if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CATALOG:
            set_catalog_source(session_state)
        return True
    if page != "picker":
        # Off Songs the radio is not mounted. A stale Catalog radio value must
        # never commit Catalog leave / pending Gravity restore on Upload or
        # Creative — that steals Custom/Composition ownership every run.
        # Realign the dormant label from ownership stamps only; also clear a
        # lagging ACTIVE Composition/Custom when Catalog/Custom leave is live.
        session_state.pop(SONGS_SOURCE_RADIO_MOUNTED_KEY, None)
        explicit = explicit_music_source_choice(session_state)
        user_catalog = bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))
        if explicit == SOURCE_COMPOSITION:
            session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_COMPOSITION:
                session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_COMPOSITION
        elif explicit == SOURCE_CUSTOM:
            session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CUSTOM:
                set_custom_source(session_state)
        elif explicit == SOURCE_CATALOG or user_catalog:
            session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
            if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CATALOG:
                set_catalog_source(session_state)
        elif composition_song_is_active(session_state):
            session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_COMPOSITION:
                session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_COMPOSITION
        elif custom_progression_is_active(session_state):
            session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CUSTOM:
                set_custom_source(session_state)
        before = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
        sync_song_picker_source_widget(session_state, force=True)
        after = str(session_state.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
        return before != after

    # On Songs: hydrate radio/ACTIVE from committed explicit only.
    # Live radio must not commit a new source here — that is on_change only.
    # Incoming catalog-switch guards still apply for Custom widget lag (H1/H8/H9).
    explicit_on_songs = explicit_music_source_choice(session_state)
    if explicit_on_songs != SOURCE_COMPOSITION and choice_custom:
        stamped = session_state.get(CATALOG_SWITCH_APPLIED_THIS_RUN_KEY)
        run_seq = int(session_state.get("_script_run_seq") or 0)
        catalog_guard = bool(session_state.get("_catalog_owns_until_custom_click"))
        if (
            (stamped is not None and int(stamped) == run_seq)
            or catalog_guard
            or _ignore_stale_custom_radio_after_catalog_switch(session_state)
        ):
            # Catalog switch still owns — heal lagging Custom radio; do not reclaim.
            # Cleared only by explicit Songs Custom on_change / set_custom (H1/H8).
            _assign_song_picker_source_widget(
                session_state, SONG_PICKER_SOURCE_CATALOG, widget_safe=False
            )
            session_state[PENDING_SONG_PICKER_ACTIVE_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
            session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CATALOG
            session_state.pop(PENDING_CUSTOM_ACTIVE_SONG_KEY, None)
            if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) != SOURCE_CATALOG:
                set_catalog_source(session_state)
            return True
        # Explicit Songs Custom (H1/H8): retire Catalog transition intents and promote.
        session_state.pop("_catalog_owns_until_custom_click", None)
        retire_catalog_transition_intents(session_state)
        changed = False
        if not is_custom_progression(session_state):
            set_custom_source(session_state)
            changed = True
        else:
            retire_catalog_transition_intents(session_state)
        _assign_song_picker_source_widget(
            session_state, SONG_PICKER_SOURCE_CUSTOM, widget_safe=False
        )
        session_state[LAST_RECONCILED_SONG_PICKER_SOURCE_KEY] = SONG_PICKER_SOURCE_CUSTOM
        if _queue_last_custom_restore_from_session(session_state):
            changed = True
        return changed or True
    # Catalog radio showing. Keep ``_catalog_owns_until_custom_click`` until an
    # explicit Custom click — clearing it here let lagging Custom reclaim after
    # Use Catalog restored Shape (H7).
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return reconcile_music_picker_source_widget(session_state)
    return reconcile_music_picker_source_widget(session_state)


def custom_original_key(active: dict[str, Any]) -> str:
    """User-chosen CPL original key (never inferred from chord analysis)."""
    from custom_progression_lab import cpl_draft_written_key, ensure_original_structure

    return cpl_draft_written_key(ensure_original_structure(active))


def _catalog_original_key_for_session(
    session_state: dict[str, Any],
    rec: dict[str, Any] | None = None,
) -> str:
    """Original/home key from catalog library — never a Custom-polluted selected.key.

    Shape of You must stay Bm even when selected_song.key was overwritten with C
    from a Custom progression snapshot (H9).
    """
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    selected = session_state.get(SELECTED_SONG_STATE_KEY) or {}
    pick_key = str(
        session_state.get(ACTIVE_CATALOG_PICK_KEY)
        or selected.get("pick_key")
        or ""
    ).strip()
    # Active SBI must use parked Perfect catalog identity, not leftover custom::.
    if pick_key.startswith("custom::") or pick_key.startswith("composition::"):
        preview = str(session_state.get("sbi_preview_source") or "").strip()
        if preview == "Active song" and not session_state.get("_restore_sbi_custom_source"):
            cat = session_state.get("catalog_session")
            if isinstance(cat, dict):
                cat_pick = str(cat.get("pick_key") or "").strip()
                if cat_pick and not cat_pick.startswith("custom::") and not cat_pick.startswith("composition::"):
                    pick_key = cat_pick
    record = rec if isinstance(rec, dict) else {}
    # Prefer live catalog row over selected_song.key / passed rec (which can carry
    # Custom C pollution onto Shape of You).
    try:
        catalog = session_state.get("_reconcile_song_picker_catalog")
        row = _catalog_row_for_pick(pick_key, catalog) if pick_key and isinstance(catalog, dict) else None
        if isinstance(row, dict) and row.get("key"):
            return str(row.get("key") or "C").strip() or "C"
    except Exception:
        pass
    try:
        selected_resolved, original = resolve_catalog_song_for_pick(session_state, pick_key)
        if original:
            # Heal polluted selected_song.key so sidebar stays on catalog Original.
            if isinstance(selected_resolved, dict) and pick_key:
                live_sel = dict(selected) if isinstance(selected, dict) else {}
                if str(live_sel.get("pick_key") or "").strip() == pick_key:
                    if str(live_sel.get("key") or "").strip() != str(original).strip():
                        live_sel["key"] = str(original).strip()
                        session_state[SELECTED_SONG_STATE_KEY] = live_sel
            return str(original).strip() or "C"
    except Exception:
        pass
    if record.get("key") and pick_key and not str(pick_key).startswith("custom"):
        # Only trust passed rec after catalog row lookup failed. "C" is
        # ambiguous here — Perfect Practice C is often stuffed into
        # catalog_song_data.key and must not beat selected_song / library G.
        rec_key = str(record.get("key") or "").strip()
        if rec_key and rec_key not in {"C", "C major"}:
            return rec_key
    if pick_key and str(selected.get("pick_key") or "").strip() == pick_key and selected.get("key"):
        return str(selected.get("key") or "").strip()
    cat = session_state.get("catalog_session")
    if isinstance(cat, dict) and str(cat.get("pick_key") or "").strip() == pick_key:
        cat_orig = str(cat.get("original_key") or "").strip()
        if cat_orig and cat_orig not in {"", "C", "C major"}:
            return cat_orig
    # Do not invent "C" when the library row is unavailable — a fabricated C
    # stamped into catalog_session would overwrite the real original key (e.g. G)
    # during chart resolve merge.
    return ""


def resolve_active_song_keys(
    session_state: dict[str, Any],
    rec: dict[str, Any] | None = None,
) -> tuple[str, str, str | None]:
    """Single source of truth: original, display/practice, optional written chart key."""
    from songs.key_state import get_authoritative_display_key, trace_display_key_surface

    composition_rec = False
    if isinstance(rec, dict):
        rec_pick = str(rec.get("pick_key") or "").strip()
        rec_src = str(rec.get("source") or "").strip()
        composition_rec = rec_pick.startswith(("composition::", "composition\x1f")) or rec_src in {
            "Composition",
            SOURCE_COMPOSITION,
        }
    if composition_song_is_active(session_state) or composition_rec:
        # Songs card must use the Composition document home key, not a leftover
        # Catalog row (screenshot: card G vs sidebar/Backing C).
        original = ""
        try:
            from composition_session_state import get_active_document
            from composition_songs_bridge import (
                composition_source_original_key,
                find_composition_document,
            )

            doc = get_active_document(session_state)
            if not isinstance(doc, dict) and composition_rec and isinstance(rec, dict):
                doc = find_composition_document(
                    session_state, str(rec.get("pick_key") or rec.get("composition_id") or "")
                )
            if isinstance(doc, dict):
                original = composition_source_original_key(doc)
        except Exception:
            original = ""
        if not original and isinstance(rec, dict):
            original = str(rec.get("key") or rec.get("original_key") or "").strip()
        original = str(original or "").strip()
        display = get_authoritative_display_key(
            session_state,
            original_key=original,
            surface="song_card",
        )
    elif cpl_session_is_active(session_state):
        from custom_progression_lab import (
            CPL_ACTIVE_KEY,
            default_active_progression,
            ensure_original_structure,
        )

        active = ensure_original_structure(
            session_state.get(CPL_ACTIVE_KEY) or default_active_progression()
        )
        original = custom_original_key(active)
        display = get_authoritative_display_key(
            session_state,
            original_key=original,
            surface="song_card",
        )
    else:
        original = _catalog_original_key_for_session(session_state, rec)
        display = get_authoritative_display_key(
            session_state,
            original_key=original,
            surface="song_card",
        )
    trace_display_key_surface(
        session_state,
        "song_card",
        display,
        source="resolve_active_song_keys",
    )
    from instrument_transposition import (
        chart_in_instrument_key,
        effective_chart_key,
        is_transposing_instrument,
    )

    written: str | None = None
    inst = str(session_state.get("instrument") or "Piano")
    if is_transposing_instrument(inst) and chart_in_instrument_key(session_state):
        chart_k, _ = effective_chart_key(display, inst, session_state)
        written = chart_k
    return original, display, written


def active_song_key_pair(
    session_state: dict[str, Any],
    rec: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Original key and Practice / Concert key for Active Song cards.

    For chart/coach/analysis surfaces use ``resolve_active_musical_key()`` instead
    (written or guitar shape key when those modes are active).
    """
    original, display, _written = resolve_active_song_keys(session_state, rec)
    return original, display


def active_song_musical_key(
    session_state: dict[str, Any],
    rec: dict[str, Any] | None = None,
    *,
    instrument: str | None = None,
    surface: str = "song_card",
) -> str:
    """Chart/analysis key honoring written-instrument and guitar capo shape modes."""
    from songs.key_state import resolve_active_musical_key

    return resolve_active_musical_key(
        session_state,
        rec=rec,
        instrument=instrument,
        surface=surface,
    ).chart_key


def active_song_written_chart_key(
    session_state: dict[str, Any],
    *,
    display_key: str | None = None,
) -> str | None:
    """Written/shape chart key for cards — transposing instrument or guitar capo shape."""
    from instrument_transposition import (
        chart_in_instrument_key,
        effective_chart_key,
        is_transposing_instrument,
    )

    _, display = active_song_key_pair(session_state)
    concert = str(display_key or display or "C").strip() or "C"
    inst = str(session_state.get("instrument") or "Piano")
    if is_transposing_instrument(inst) and chart_in_instrument_key(session_state):
        chart_k, _ = effective_chart_key(concert, inst, session_state)
        return chart_k
    try:
        from guitar_capo import CAPO_ENABLED_KEY, CAPO_SHAPE_KEY

        if inst == "Guitar" and session_state.get(CAPO_ENABLED_KEY):
            shape = str(session_state.get(CAPO_SHAPE_KEY) or "").strip()
            if shape:
                return shape
    except ImportError:
        pass
    return None


def note_active_source_change(st: Any, *, invalidate_backing) -> bool:
    """Invalidate backing/chart caches when active song source or pick changes."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    from .playback_defaults import reset_playback_song_tracking, retarget_backing_tempo_ownership

    session_state = st.session_state
    current_source = session_state.get(ACTIVE_MUSIC_SOURCE_KEY, SOURCE_CATALOG)
    previous_source = session_state.get(_LAST_SOURCE_KEY)
    current_pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    previous_pick = session_state.get(_LAST_ACTIVE_PICK_KEY)

    session_state[_LAST_SOURCE_KEY] = current_source
    session_state[_LAST_ACTIVE_PICK_KEY] = current_pick

    source_changed = previous_source is not None and previous_source != current_source
    pick_changed = previous_pick is not None and previous_pick != current_pick
    try:
        from creative_chord_selection_authority import note_mission_selection_song

        note_mission_selection_song(session_state, song_changed=bool(pick_changed))
    except ImportError:
        pass
    if source_changed or pick_changed:
        # A normal Backing Play belongs to the old source. Selecting a new
        # Now Editing song must not carry that permission or pending completion
        # into its card. Karaoke independently belongs to Now Singing.
        import karaoke_mode as km
        from backing_transport_intent import stop_playback, transport_session_active

        if not km.is_karaoke_session_active(session_state):
            if transport_session_active(session_state):
                stop_playback(session_state, reason="active_source_changed")
            session_state["_backing_autoplay"] = False
            session_state["_backing_transport_user_stopped"] = True
            session_state.pop("_backing_play_request", None)
            session_state.pop("_backing_take_awaiting_mount", None)
            session_state.pop("_backing_wav_building_signature", None)
        reset_playback_song_tracking(st)
        if current_source == SOURCE_CATALOG and current_pick:
            retarget_backing_tempo_ownership(session_state, f"pk::{current_pick}")
        invalidate_backing(st)
        try:
            from backing_source_navigation import invalidate_backing_restore_for_active_source_change

            prev_id = f"pk::{previous_pick}" if previous_pick else ""
            new_id = f"pk::{current_pick}" if current_pick else ""
            if current_source == SOURCE_CUSTOM:
                new_id = compute_active_song_identity(is_custom=True, pick_key=current_pick)
            invalidate_backing_restore_for_active_source_change(
                session_state,
                previous_identity=str(prev_id or ""),
                new_identity=str(new_id or ""),
                reason="note_active_source_change",
            )
        except ImportError:
            pass
        if pick_changed and current_source == SOURCE_CATALOG:
            try:
                snapshot_catalog_before_creative(session_state, refresh_if_pick_changed=True)
            except Exception:
                pass
        try:
            from studio_cache import invalidate_session_cache

            invalidate_session_cache(session_state, "chart_bundle")
        except Exception:
            pass
        return True
    return False


ACTIVE_SONG_IDENTITY_KEY = "_active_song_identity"
PREVIOUS_ACTIVE_SONG_IDENTITY_KEY = "_previous_active_song_identity"
SONG_IDENTITY_DIAG_KEY = "_song_identity_diag"


def compute_active_song_identity(
    *,
    pick_key: str = "",
    title: str = "",
    artist: str = "",
    original_key: str = "",
    is_custom: bool = False,
    custom_revision: str = "",
) -> str:
    """Stable identity string for catalog pick_key or custom progression revision."""
    pk = str(pick_key or "").strip()
    if is_custom or pk.startswith("custom::"):
        rev = str(custom_revision or "").strip()
        if rev:
            return f"cpl::{rev}"
        if pk:
            return f"cpl::{pk}"
        return f"cpl::{title}|{artist}|{original_key}"
    if pk:
        return f"pk::{pk}"
    return f"cat::{title}|{artist}|{original_key}"


def on_active_song_identity_changed(
    st: Any,
    *,
    pick_key: str,
    title: str,
    artist: str,
    original_key: str,
    is_custom: bool,
    sync_id: str,
    default_bpm: int,
    default_groove: str,
    default_meter: str,
    display_key: str | None = None,
    custom_revision: str = "",
    song_data: dict[str, Any] | None = None,
    invalidate_backing,
    force_reset: bool = False,
    keep_restored_backing: bool = False,
) -> bool:
    """Reset display key and backing defaults when the active song identity changes.

    Must run before widget-bound session keys (``display_key``, BPM slider, etc.)
    are instantiated for the rerun.

    ``keep_restored_backing``: a saved session is being restored (reload), not a new song chosen. The song's
    identity and Practice Key are applied as usual, but Backing is not reset to the song's defaults: the saved
    Backing (a jam's Feel, tempo, progression, or the song's own) is restored after this runs.
    """
    from songs.key_state import apply_display_key_for_active_song, song_display_identity
    from songs.playback_defaults import (
        canonicalize_backing_defaults_for_song,
        prime_active_song_bpm,
        reset_playback_song_tracking,
        retarget_backing_tempo_ownership,
    )

    session = st.session_state
    new_identity = compute_active_song_identity(
        pick_key=pick_key,
        title=title,
        artist=artist,
        original_key=original_key,
        is_custom=is_custom,
        custom_revision=custom_revision,
    )
    prev_identity = session.get(ACTIVE_SONG_IDENTITY_KEY)
    session[PREVIOUS_ACTIVE_SONG_IDENTITY_KEY] = prev_identity
    identity_changed = force_reset or (
        prev_identity is not None and prev_identity != new_identity
    )
    if not identity_changed:
        # First stamp (prev None) or same-identity re-entry can still leave
        # composition::/custom:: bound ids while the live pick is already catalog
        # (Gravity title + Composition bound → Creative/Upload).
        try:
            from backing_context import get_backing_context

            ctx = get_backing_context(session)
            bound = (
                str(ctx.bound_pick_key or ctx.active_song_id or "").strip()
                if ctx is not None
                else ""
            )
        except ImportError:
            bound = ""
        new_pk = str(pick_key or "").strip()
        if bound and new_pk and bound != new_pk:
            identity_changed = True

    if identity_changed:
        # Explicit Mission/SBI/Jam Backing visit: sticky Custom restore / force_reset
        # must not wipe the live Practice Key or reclaim specialized ownership.
        handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
        if handoff in {"mission", "song_improv", "entry_jam"} and not session.get(
            "_backing_released_specialized_context"
        ):
            session[ACTIVE_SONG_IDENTITY_KEY] = new_identity
            try:
                from mission_pk_reclaim_trace import note_mission_pk_reclaim

                note_mission_pk_reclaim(
                    session,
                    writer="on_active_song_identity_changed:skipped_specialized",
                    extra={
                        "force_reset": bool(force_reset),
                        "prev_identity": str(prev_identity or ""),
                        "new_identity": new_identity,
                        "handoff": handoff,
                    },
                )
            except ImportError:
                pass
            return False
        try:
            from songs.key_state import PENDING_DISPLAY_KEY

            session.pop(PENDING_DISPLAY_KEY, None)
        except ImportError:
            pass
        try:
            from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

            session.pop(DISPLAY_KEY_CHANGE_SOURCE_KEY, None)
        except ImportError:
            pass
        target_display = str(display_key if display_key is not None else original_key).strip() or original_key
        try:
            from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

            if is_fixed_practice_key_mode(session):
                target_display = resolve_practice_concert_key_for_song(
                    session,
                    original_key,
                    pick_key=pick_key,
                    fallback=target_display,
                )
            elif display_key is None:
                target_display = resolve_practice_concert_key_for_song(
                    session,
                    original_key,
                    pick_key=pick_key,
                    fallback=target_display,
                )
        except ImportError:
            pass
        if not is_custom and pick_key:
            try:
                from music_workflow_song_practice import reconcile_practice_key_after_active_source_change

                prev_pick = ""
                prev_id = str(prev_identity or "").strip()
                if prev_id.startswith("pk::"):
                    prev_pick = prev_id[4:]
                # When the caller already resolved sticky Practice Key into
                # display_key, do not force Original via source-change reconcile.
                explicit_sticky = (
                    display_key is not None
                    and str(display_key).strip()
                    and str(display_key).strip() != str(original_key or "").strip()
                )
                healed = reconcile_practice_key_after_active_source_change(
                    session,
                    pick_key=str(pick_key).strip(),
                    original_key=str(original_key or "").strip(),
                    previous_pick_key=prev_pick,
                    source="on_active_song_identity_changed",
                    force_source_change=bool(force_reset) and not explicit_sticky,
                )
                if healed and not explicit_sticky:
                    target_display = healed
            except ImportError:
                pass
        if pick_key:
            session["active_catalog_pick_key"] = str(pick_key).strip()
        try:
            from session_widget_safe import reconcile_practice_key_fields

            reconcile_practice_key_fields(session, authoritative=target_display)
        except ImportError:
            session["concert_key"] = target_display
            session["_pending_display_key"] = target_display
        try:
            from music_workflow_song_practice import ensure_song_practice_blob_for_active_song

            ensure_song_practice_blob_for_active_song(
                session,
                practice_key=target_display,
                original_key=original_key,
            )
        except ImportError:
            pass
        try:
            from guitar_capo import sync_capo_from_practice_display_key

            sync_capo_from_practice_display_key(session, target_display)
        except ImportError:
            session.pop("guitar_capo_sounding_key", None)
        song_identity = song_display_identity(title, artist, original_key, pick_key=pick_key)
        apply_display_key_for_active_song(
            st,
            original_key,
            song_identity,
            pending_key=target_display,
        )
        try:
            from session_widget_safe import reconcile_practice_key_fields

            reconcile_practice_key_fields(session, authoritative=target_display)
        except ImportError:
            pass
        try:
            from backing_source_navigation import PRACTICE_SOURCE_DISPLAY_KEY, PRACTICE_SOURCE_PICK_KEY

            session[PRACTICE_SOURCE_DISPLAY_KEY] = target_display
            session[PRACTICE_SOURCE_PICK_KEY] = pick_key
        except ImportError:
            pass
        # A genuine saved meter override belongs to its song: capture it before the
        # song-change reset wipes it so re-activating the SAME song ("Load Last
        # Song", restore) can put it back; a different song never inherits it.
        try:
            from songs.meter_state import capture_saved_meter_override

            _saved_meter_override = capture_saved_meter_override(session)
        except ImportError:
            _saved_meter_override = None
        # During a Voice Karaoke set Backing belongs to Now Singing. A Now Editing change applies the
        # edited song's identity and Practice Key above, but not the Backing-side reset below - that
        # moved Trial Song's tempo / groove onto Blackbird's performance and discarded its take
        # (measured mid-set: no Karaoke panel, "Press Play"). The debt is recorded and End Set pays
        # it, so Backing then sets itself up for the edited song.
        _karaoke_set_owns_backing = False
        try:
            import karaoke_mode as _km

            _karaoke_set_owns_backing = _km.now_editing_change_spares_sung_take(session)
        except Exception:
            _karaoke_set_owns_backing = False
        if _karaoke_set_owns_backing:
            _canon_result = {"skipped_for_creative_context": True, "skipped_for_karaoke_set": True}
        elif keep_restored_backing:
            # Reload: the song's default tempo / groove queued here were flushed onto Backing after the saved
            # session had been restored (a Style Jam's Bossa nova card became "Jazz swing").
            _canon_result = {"skipped_for_creative_context": True, "skipped_for_restore": True}
        else:
            reset_playback_song_tracking(st)
            # Backing tempo ownership follows the active song -- retarget before the
            # Backing invalidation below can read or persist the previous song's tempo.
            retarget_backing_tempo_ownership(session, sync_id)
            invalidate_backing(st)
            try:
                from backing_source_navigation import invalidate_backing_restore_for_active_source_change

                invalidate_backing_restore_for_active_source_change(
                    session,
                    previous_identity=str(prev_identity or ""),
                    new_identity=str(new_identity or ""),
                    reason="on_active_song_identity_changed",
                )
            except ImportError:
                pass
            try:
                from songs.bpm_state import LAST_BPM_SONG

                session.pop(LAST_BPM_SONG, None)
            except ImportError:
                session.pop("_last_bpm_song", None)
            session.pop("last_backing_defaults_song_id", None)
            try:
                from studio_cache import invalidate_session_cache

                invalidate_session_cache(session, "chart_bundle")
            except Exception:
                pass
            prime_active_song_bpm(st, sync_id=sync_id, active_song_bpm=int(default_bpm))
            _canon_result = canonicalize_backing_defaults_for_song(
                st,
                sync_id=sync_id,
                active_song_bpm=int(default_bpm),
                active_song_groove=str(default_groove),
                active_song_meter=str(default_meter),
            )

    if identity_changed:
        try:
            from songs.key_state import DISPLAY_KEY_OWNER_IDENTITY_KEY

            session.pop(DISPLAY_KEY_OWNER_IDENTITY_KEY, None)
        except ImportError:
            pass

    session[ACTIVE_SONG_IDENTITY_KEY] = new_identity
    try:
        from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

        last_change_source = session.get(DISPLAY_KEY_CHANGE_SOURCE_KEY)
    except ImportError:
        last_change_source = None
    session[SONG_IDENTITY_DIAG_KEY] = {
        "active_song_id": new_identity,
        "active_song_identity": new_identity,
        "previous_active_song_identity": prev_identity,
        "active_music_source": SOURCE_CUSTOM if is_custom else SOURCE_CATALOG,
        "song_source": SOURCE_CUSTOM if is_custom else SOURCE_CATALOG,
        "pick_key": pick_key,
        "original_key": original_key,
        "practice_display_key": session.get("display_key"),
        "display_key": session.get("display_key"),
        "last_song_change_source": last_change_source,
        "default_bpm": default_bpm,
        "backing_bpm": session.get("backing_track_bpm"),
        "default_style": default_groove,
        "backing_groove": session.get("backing_groove_style"),
        "default_meter": default_meter,
        "backing_meter": session.get("backing_time_signature"),
        "identity_changed": identity_changed,
    }
    if identity_changed:
        try:
            from songs.state import ACTIVE_CATALOG_PICK_KEY

            if pick_key and not is_custom:
                session[ACTIVE_CATALOG_PICK_KEY] = str(pick_key).strip()
            if title:
                session["song"] = str(title)
            try:
                from songs.state import SELECTED_SONG_STATE_KEY as _SEL_KEY
            except ImportError:
                _SEL_KEY = "selected_song"
            sel = _selected_song_for_identity(
                session.get(_SEL_KEY),
                pick_key=pick_key,
                title=title,
                artist=artist,
                original_key=original_key,
                song_data=song_data,
            )
            if sel:
                session[_SEL_KEY] = sel
        except ImportError:
            if pick_key and not is_custom:
                session["active_catalog_pick_key"] = str(pick_key).strip()
            if title:
                session["song"] = str(title)
            sel = _selected_song_for_identity(
                session.get("selected_song"),
                pick_key=pick_key,
                title=title,
                artist=artist,
                original_key=original_key,
                song_data=song_data,
            )
            if sel:
                session["selected_song"] = sel
        for stale_key in (
            "improv_song_concert_sections",
            "home_sections",
            "_music_song_creative_focus",
            "improv_mission_example",
            "_missions_tab_generate_context",
            "_mission_example_output_fp",
            "_mission_example_material_fp",
            "harmony_map_section_selections",
            "_creative_session_hydrated_creative",
        ):
            session.pop(stale_key, None)
        try:
            from workflow_musical_authority import sync_song_improv_sections_to_practice_key

            sync_song_improv_sections_to_practice_key(session)
        except ImportError:
            pass
        try:
            from backing_context import reset_backing_on_active_song_change

            # Explicit specialized Backing handoff outranks Custom/Catalog identity
            # force_reset (workspace sticky restore must not reclaim Mission PK visit).
            handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
            skip_reset = keep_restored_backing or (
                handoff in {"mission", "song_improv", "entry_jam"}
                and not session.get("_backing_released_specialized_context")
            )
            if not skip_reset:
                reset_backing_on_active_song_change(
                    session,
                    new_pick_key=pick_key,
                    practice_concert_key=target_display,
                )
        except ImportError:
            pass
        # Last: the song-change resets above (playback defaults, regular-song
        # backing reset) have all run; now put back this song's own override.
        if not (_canon_result or {}).get("skipped_for_creative_context"):
            try:
                from songs.meter_state import restore_saved_meter_override

                restore_saved_meter_override(
                    session,
                    _saved_meter_override,
                    sync_id=sync_id,
                    song_default_meter=str(default_meter),
                    untagged_ok=prev_identity == new_identity,
                )
            except ImportError:
                pass
        try:
            from workflow_musical_authority import sync_song_improv_sections_to_practice_key

            sync_song_improv_sections_to_practice_key(session)
        except ImportError:
            pass
    return identity_changed


def active_source_labels(
    session_state: dict[str, Any],
    *,
    catalog_title: str,
    catalog_artist: str,
    custom_name: str,
) -> tuple[str, str]:
    """Return ``(source_kind, source_detail)`` for the sidebar active-source banner.

    Committed ``explicit_music_source_choice`` is the normal source-kind authority.
    Lagging ACTIVE / custom:: picks must not keep a Custom banner after Catalog
    or Composition was explicitly selected (radio/card/sidebar must agree).

    Exception (H5-safe): nested SBI Custom preview / Custom-bound ``song_improv``
    Backing projects Trial Song identity into the banner without flipping Global
    Active Catalog — Songs must still restore Perfect/Shape after leave.
    """
    explicit = explicit_music_source_choice(session_state)
    user_catalog = bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))

    # Nested SBI Custom / Custom SBI Backing: show Trial Song Custom, not parked
    # Catalog Perfect, while Global Active stays Catalog (H5).
    try:
        from source_session_state import custom_sbi_owns_sidebar_practice_key

        if custom_sbi_owns_sidebar_practice_key(session_state):
            try:
                from creative_source_ownership_contract import resolve_custom_song_display_title

                name = str(
                    resolve_custom_song_display_title(
                        session_state, fallback=str(custom_name or "")
                    )
                    or custom_name
                    or "Custom Progression"
                ).strip()
            except ImportError:
                name = str(custom_name or "Custom Progression").strip() or "Custom Progression"
            return "Custom Progression", name
    except ImportError:
        pass

    if explicit == SOURCE_CATALOG or user_catalog:
        title = str(catalog_title or "").strip()
        artist = str(catalog_artist or "").strip()
        detail = f"{title} — {artist}".strip(" —") if title or artist else ""
        return "Song", detail

    if explicit == SOURCE_COMPOSITION:
        title = ""
        try:
            from composition_session_state import get_active_document
            from composition_songs_bridge import (
                composition_title,
                ensure_generic_composition_document,
                find_composition_document,
            )

            doc = get_active_document(session_state)
            if not isinstance(doc, dict):
                pick = str(session_state.get("active_catalog_pick_key") or "").strip()
                doc = find_composition_document(session_state, pick) if pick else None
            if not isinstance(doc, dict):
                doc = ensure_generic_composition_document(session_state)
            title = composition_title(doc) if isinstance(doc, dict) else ""
        except Exception:
            title = ""
        if not title:
            sel = session_state.get("selected_song")
            if isinstance(sel, dict) and sel.get("is_composition"):
                title = str(sel.get("title") or "").strip()
        return "Composition", title or "My Composition"

    if explicit == SOURCE_CUSTOM:
        try:
            from creative_source_ownership_contract import resolve_custom_song_display_title

            name = str(
                resolve_custom_song_display_title(
                    session_state, fallback=str(custom_name or "")
                )
                or custom_name
                or "Custom Progression"
            ).strip()
        except ImportError:
            name = str(custom_name or "Custom Progression").strip() or "Custom Progression"
        return "Custom Progression", name

    # No explicit stamp — fall back to ACTIVE / pick heuristics.
    if composition_song_is_active(session_state):
        return "Composition", "My Composition"
    if custom_progression_is_active(session_state) or is_custom_progression(session_state):
        try:
            from creative_source_ownership_contract import resolve_custom_song_display_title

            name = str(
                resolve_custom_song_display_title(
                    session_state, fallback=str(custom_name or "")
                )
                or custom_name
                or "Custom Progression"
            ).strip()
        except ImportError:
            name = str(custom_name or "Custom Progression").strip() or "Custom Progression"
        return "Custom Progression", name
    title = str(catalog_title or "").strip()
    artist = str(catalog_artist or "").strip()
    detail = f"{title} — {artist}".strip(" —") if title or artist else ""
    return "Song", detail


def _parse_legacy_active_source_markdown(text: str) -> tuple[str, str]:
    """Older builds returned one markdown string (``Song Picker — title — artist``)."""
    raw = str(text or "").replace("**", "").strip()
    if raw.lower().startswith("active source:"):
        raw = raw.split(":", 1)[1].strip()
    parts = [p.strip() for p in raw.split("—") if p.strip()]
    if not parts:
        return "Song", ""
    kind = parts[0].replace("Song Picker", "Song").strip() or "Song"
    detail = " — ".join(parts[1:]) if len(parts) > 1 else ""
    return kind, detail


def unpack_active_source_banner(result: Any) -> tuple[str, str]:
    """Normalize banner return value to exactly ``(kind, detail)``."""
    if isinstance(result, tuple):
        if len(result) >= 2:
            return str(result[0]), str(result[1])
        if len(result) == 1:
            return str(result[0]), ""
        return "Song", ""
    if isinstance(result, str):
        return _parse_legacy_active_source_markdown(result)
    if result is None:
        return "Song", ""
    return "Song", str(result)


def active_source_banner(
    session_state: dict[str, Any],
    *,
    catalog_title: str,
    catalog_artist: str,
    custom_name: str,
) -> tuple[str, str]:
    """Return ``(source_kind, source_detail)`` — always a 2-tuple (never markdown)."""
    kind, detail = active_source_labels(
        session_state,
        catalog_title=catalog_title,
        catalog_artist=catalog_artist,
        custom_name=custom_name,
    )
    return (str(kind), str(detail))


def display_key_context(
    session_state: dict[str, Any],
    *,
    catalog_song_data: dict[str, Any],
    cpl_active_key: str,
) -> tuple[str, tuple]:
    """Original/home key and identity tuple for the global display-key widget."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    # Composition must resolve before Custom/CPL leftovers — a lingering
    # custom:: pick or CPL blob must not own the Practice Key identity.
    # A composition:: pick is SSOT even if an explicit Custom/Catalog stamp lagged.

    pick_key = str(
        session_state.get(ACTIVE_CATALOG_PICK_KEY)
        or (session_state.get(SELECTED_SONG_STATE_KEY) or {}).get("pick_key")
        or ""
    ).strip()
    explicit = explicit_music_source_choice(session_state)
    user_catalog = bool(session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))
    composition_owns = False
    if _pick_looks_composition(pick_key):
        composition_owns = True
    elif explicit not in {SOURCE_CATALOG, SOURCE_CUSTOM} and not user_catalog:
        composition_owns = (
            composition_song_is_active(session_state)
            or explicit == SOURCE_COMPOSITION
        )
    if composition_owns:
        from songs.key_state import song_display_identity

        home = "C"
        title = "My Composition"
        try:
            from composition_session_state import get_active_document
            from composition_songs_bridge import (
                composition_home_key,
                composition_pick_key_for,
                composition_title,
                ensure_generic_composition_document,
                find_composition_document,
            )

            doc = get_active_document(session_state)
            if not isinstance(doc, dict) and pick_key.startswith("composition::"):
                doc = find_composition_document(session_state, pick_key)
            if not isinstance(doc, dict):
                doc = ensure_generic_composition_document(session_state)
            home = composition_home_key(doc)
            title = composition_title(doc)
            pick_key = composition_pick_key_for(doc) or pick_key
        except Exception:
            pass
        return home, song_display_identity(
            str(title),
            "Composition",
            home,
            pick_key=pick_key,
        )

    pick_key = str(
        session_state.get(ACTIVE_CATALOG_PICK_KEY)
        or (session_state.get(SELECTED_SONG_STATE_KEY) or {}).get("pick_key")
        or ""
    ).strip()
    sbi_active_orig = ""
    try:
        from source_session_state import (
            SBI_SONG_SOURCE_ACTIVE,
            genuine_sbi_active_leave,
            resolve_sbi_active_catalog_identity,
            sbi_should_install_active_catalog_identity,
        )

        preview = str(session_state.get("sbi_preview_source") or "").strip()
        # The SBI "Active song" lane only describes a Catalog owner. Leaving a
        # Catalog song leaves this preview on "Active song", and treating that
        # leftover as authoritative made this resolver answer with the previous
        # Catalog song's Original Key while Custom or Composition owned the app
        # (My Progression reporting Say's G).
        _sbi_active_lane_owns = True
        try:
            from source_session_state import global_music_source_owner

            _sbi_active_lane_owns = global_music_source_owner(session_state) == "catalog"
        except ImportError:
            _sbi_active_lane_owns = True
        if (
            _sbi_active_lane_owns
            and not session_state.get("_restore_sbi_custom_source")
            and (
                sbi_should_install_active_catalog_identity(session_state)
                or genuine_sbi_active_leave(session_state)
                or preview == SBI_SONG_SOURCE_ACTIVE
            )
        ):
            _id_pick, _id_sel, sbi_active_orig = resolve_sbi_active_catalog_identity(
                session_state
            )
            if sbi_active_orig and sbi_active_orig not in {"C", "C major"}:
                from songs.key_state import song_display_identity

                title = str(
                    (_id_sel or {}).get("title")
                    or catalog_song_data.get("title")
                    or session_state.get("song")
                    or ""
                )
                artist = str((_id_sel or {}).get("artist") or catalog_song_data.get("artist") or "")
                return sbi_active_orig, song_display_identity(
                    title,
                    artist,
                    sbi_active_orig,
                    pick_key=_id_pick or pick_key,
                )
    except Exception:
        sbi_active_orig = ""
    # Catalog Global Active must use catalog Original Key even if CPL widgets lag.
    if _pick_key_is_catalog(pick_key) or (
        session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_CATALOG
        and not str(session_state.get("song") or "").lower().startswith("my progression")
        and not custom_progression_is_active(session_state)
    ):
        original = _catalog_original_key_for_session(session_state, catalog_song_data)
        if sbi_active_orig and sbi_active_orig not in {"C", "C major"}:
            original = sbi_active_orig
        elif not original or original == "C":
            rec_key = str(catalog_song_data.get("key") or "").strip()
            # Practice C must not replace catalog Original when SBI Active owns
            # Perfect. Love Story (true Original C) still falls through.
            if rec_key and rec_key not in {"C", "C major"}:
                original = rec_key
            elif not original:
                original = rec_key or "C"
        from songs.key_state import song_display_identity

        identity = song_display_identity(
            str(catalog_song_data.get("title") or session_state.get("song") or ""),
            str(catalog_song_data.get("artist") or ""),
            str(original),
            pick_key=pick_key,
        )
        try:
            from sbi_gc_lifecycle_trace import emit_sbi_gc

            emit_sbi_gc(
                session_state,
                "display_key_context:catalog",
                resolved_orig=original,
                resolved_pick=pick_key,
                catalog_song_key=str(catalog_song_data.get("key") or ""),
                catalog_song_title=str(catalog_song_data.get("title") or ""),
            )
        except Exception:
            pass
        return original, identity

    if custom_progression_is_active(session_state) or cpl_session_is_active(session_state):
        from custom_progression_lab import (
            default_active_progression,
            ensure_original_structure,
        )

        ensure_custom_active_song_identity(session_state, cpl_active_key=cpl_active_key)
        active = ensure_original_structure(
            active_custom_progression(session_state, cpl_active_key) or default_active_progression()
        )
        home = custom_original_key(active)
        title = active.get("name", "Custom Progression")
        pick_key = str(
            session_state.get(ACTIVE_CATALOG_PICK_KEY)
            or (session_state.get(SELECTED_SONG_STATE_KEY) or {}).get("pick_key")
            or ""
        ).strip()
        from songs.key_state import song_display_identity

        return home, song_display_identity(
            str(title),
            "Custom progression",
            home,
            pick_key=pick_key,
        )

    original = catalog_song_data.get("key", "C")
    pick_key = str(
        session_state.get(ACTIVE_CATALOG_PICK_KEY)
        or (session_state.get(SELECTED_SONG_STATE_KEY) or {}).get("pick_key")
        or ""
    ).strip()
    from songs.key_state import song_display_identity

    return original, song_display_identity(
        str(catalog_song_data.get("title") or ""),
        str(catalog_song_data.get("artist") or ""),
        str(original),
        pick_key=pick_key,
    )


ACTIVE_CUSTOM_SNAPSHOT_KEY = "_active_custom_song_snapshot"


def active_custom_progression(session_state: dict[str, Any], cpl_active_key: str = "cpl_active_progression") -> Any:
    """The Custom song that is ACTIVE, which is not always the song in the Custom editor.

    Loading or editing another saved song in the editor replaces ``cpl_active_progression`` (the editor draft) but never the
    active song (owner 2026-12-17). ``commit_custom_active_song`` (Set as Active, a Songs pick) keeps a copy of the song it
    activated; while the editor holds a different song, every reader of the active song gets that copy. Editing the active song
    itself still reads the live draft, and without a copy (an older session) the draft is used as before.
    """
    editor = session_state.get(cpl_active_key)
    snap = session_state.get(ACTIVE_CUSTOM_SNAPSHOT_KEY)
    if not isinstance(snap, dict) or not snap:
        return editor
    if isinstance(editor, dict) and editor and custom_pick_key_for(editor) == custom_pick_key_for(snap):
        return editor
    return snap


@contextlib.contextmanager
def active_song_in_editor_slot(session_state: dict[str, Any], cpl_active_key: str = "cpl_active_progression"):
    """While the body runs, the ACTIVE Custom song sits in the editor slot; afterwards the editor's own song is put back.

    The routines that re-establish the active Custom song for Backing (restore / ensure) read and write the editor draft. When the
    editor holds a different saved song (Load selected, owner 2026-12-17) they must work on the active song and leave the editor
    alone: loading a song is never activating it. Without a copy, or when the editor holds the active song, nothing is swapped.
    """
    editor = session_state.get(cpl_active_key)
    active = active_custom_progression(session_state, cpl_active_key)
    if active is editor or not isinstance(active, dict) or not active:
        yield
        return
    session_state[cpl_active_key] = active
    try:
        yield
    finally:
        if editor is None:
            session_state.pop(cpl_active_key, None)
        else:
            session_state[cpl_active_key] = editor


def custom_pick_key_for(active: dict[str, Any]) -> str:
    """Stable session pick_key for a custom progression (not a catalog pk:: id)."""
    title = str(active.get("name") or "My Progression").strip() or "My Progression"
    rev = str(active.get("id") or "").strip()
    if rev:
        return f"custom::{rev}"
    safe = title.replace(":", "_").replace("/", "_")[:80]
    return f"custom::{safe}"


def _custom_pick_key_suffix(pick_key: str) -> str:
    return str(pick_key or "").strip().removeprefix("custom::").strip()


def _title_from_custom_blob(blob: dict[str, Any], store_name: str = "") -> tuple[str, str]:
    title = str(blob.get("name") or store_name or "").strip()
    artist = str(blob.get("artist") or "Your progression").strip() or "Your progression"
    return title, artist


def custom_progression_for_pick_key(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    cpl_active_key: str = "cpl_active_progression",
    cpl_saved_key: str = "cpl_saved_progressions",
) -> dict[str, Any] | None:
    """A copy of the custom progression a ``custom::`` pick names, or None.

    The live CPL active progression when it is that pick, else the saved one.
    Never activates anything: a Karaoke entry charts from this.
    """
    import copy

    pk = str(pick_key or "").strip()
    if not pk.startswith("custom::"):
        return None
    suffix = _custom_pick_key_suffix(pk)
    if not suffix:
        return None
    active = active_custom_progression(session_state, cpl_active_key)
    if isinstance(active, dict) and custom_pick_key_for(active) == pk:
        return copy.deepcopy(active)
    saved = session_state.get(cpl_saved_key) or {}
    if isinstance(saved, dict):
        for store_name, blob in saved.items():
            if not isinstance(blob, dict):
                continue
            if custom_pick_key_for(blob) == pk or suffix == str(store_name):
                return copy.deepcopy(blob)
    return None


def custom_display_title_for_pick_key(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    fallback_title: str = "",
    cpl_active_key: str = "cpl_active_progression",
    cpl_saved_key: str = "cpl_saved_progressions",
) -> str:
    """User-facing title for a custom song (never an internal id/code)."""
    from custom_progression_lab import default_active_progression, ensure_original_structure
    from songs.state import SELECTED_SONG_STATE_KEY

    pk = str(pick_key or "").strip()
    fb = str(fallback_title or "").strip()
    if not pk.startswith("custom::"):
        return fb
    suffix = _custom_pick_key_suffix(pk)
    if fb and not fb.startswith("custom::") and fb != suffix:
        return fb

    sel = session_state.get(SELECTED_SONG_STATE_KEY)
    if isinstance(sel, dict) and str(sel.get("pick_key") or "").strip() == pk:
        title = str(sel.get("title") or "").strip()
        if title and title != suffix:
            return title

    active = ensure_original_structure(
        active_custom_progression(session_state, cpl_active_key) or default_active_progression()
    )
    active_id = str(active.get("id") or "").strip()
    active_name = str(active.get("name") or "").strip()
    if active_id and suffix == active_id and active_name:
        return active_name
    if active_name and suffix == active_name.replace(":", "_").replace("/", "_")[:80]:
        return active_name

    saved = session_state.get(cpl_saved_key) or {}
    if isinstance(saved, dict):
        for store_name, blob in saved.items():
            if not isinstance(blob, dict):
                continue
            blob_id = str(blob.get("id") or "").strip()
            blob_name = str(blob.get("name") or store_name).strip()
            if suffix and (suffix == blob_id or suffix == blob_name or suffix == store_name):
                return blob_name or store_name

    meta = session_state.get("active_song_state")
    if isinstance(meta, dict) and str(meta.get("pick_key") or "").strip() == pk:
        title = str(meta.get("custom_progression_name") or meta.get("title") or "").strip()
        if title and title != suffix:
            return title

    if suffix and " " in suffix.replace("_", " "):
        return suffix.replace("_", " ")
    return active_name or fb or "My Progression"


def custom_display_artist_for_pick_key(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    fallback_artist: str = "",
    cpl_active_key: str = "cpl_active_progression",
    cpl_saved_key: str = "cpl_saved_progressions",
) -> str:
    """User-facing artist for a custom song pick_key."""
    from custom_progression_lab import default_active_progression, ensure_original_structure

    pk = str(pick_key or "").strip()
    fb = str(fallback_artist or "").strip() or "Your progression"
    if not pk.startswith("custom::"):
        return fb
    suffix = _custom_pick_key_suffix(pk)

    active = ensure_original_structure(
        active_custom_progression(session_state, cpl_active_key) or default_active_progression()
    )
    active_id = str(active.get("id") or "").strip()
    if active_id and suffix == active_id:
        return str(active.get("artist") or fb).strip() or fb

    saved = session_state.get(cpl_saved_key) or {}
    if isinstance(saved, dict):
        for store_name, blob in saved.items():
            if not isinstance(blob, dict):
                continue
            blob_id = str(blob.get("id") or "").strip()
            blob_name = str(blob.get("name") or store_name).strip()
            if suffix and (suffix == blob_id or suffix == blob_name or suffix == store_name):
                return _title_from_custom_blob(blob, store_name)[1]

    return fb


def _push_recent_custom_name(session_state: dict[str, Any], name: str) -> None:
    label = str(name or "").strip()
    if not label:
        return
    recent = [
        str(n).strip()
        for n in (session_state.get(CUSTOM_RECENT_ACTIVE_NAMES_KEY) or [])
        if str(n).strip()
    ]
    if label in recent:
        recent.remove(label)
    recent.insert(0, label)
    session_state[CUSTOM_RECENT_ACTIVE_NAMES_KEY] = recent[:8]


def custom_song_data_from_active(active: dict[str, Any]) -> dict[str, Any]:
    """Catalog-shaped song row for charts/backing when Custom Progression is active."""
    from custom_progression_lab import (
        cpl_draft_written_key,
        ensure_original_structure,
        sections_to_chord_lists,
    )

    active = ensure_original_structure(active)
    title = str(active.get("name") or "My Progression")
    home_key = cpl_draft_written_key(active)
    artist = str(active.get("artist") or "").strip()
    sections = sections_to_chord_lists(active.get("original_sections") or {})
    style = str(active.get("progression_style") or "Custom")
    bpm = int(active.get("bpm") or 100)
    groove = str(active.get("groove_style") or "Auto")
    meter = str(active.get("time_signature") or "4/4")
    extensions = {
        "default_bpm": bpm,
        "default_groove": groove,
        "time_signature": meter,
        "arrangement_notes": f"Custom progression — {style} feel",
    }
    chosen_style = str(active.get("progression_style") or "").strip()
    if chosen_style:
        extensions["default_style"] = chosen_style
    return {
        "title": title,
        "artist": artist or "Your progression",
        "genre": "Custom",
        "key": home_key,
        "sections": sections,
        "chart_versions": {
            "Beginner": sections,
            "Intermediate": sections,
            "Advanced": sections,
        },
        "chart_status": "custom",
        "extensions": extensions,
    }


def custom_song_context_from_session(
    session_state: dict[str, Any],
    *,
    cpl_active_key: str = "cpl_active_progression",
) -> tuple[str, str, dict[str, Any]]:
    """Return (genre, title, song_data) for an active Custom Progression song."""
    from custom_progression_lab import default_active_progression, ensure_original_structure

    active = ensure_original_structure(
        active_custom_progression(session_state, cpl_active_key) or default_active_progression()
    )
    song_data = custom_song_data_from_active(active)
    return "Custom", str(song_data.get("title") or "My Progression"), song_data


def composition_song_context_from_session(
    session_state: dict[str, Any],
) -> tuple[str, str, dict[str, Any]]:
    """Return (genre, title, song_data) for the active Composition document.

    Never returns Custom/Catalog leftovers by title matching.
    """
    from composition_session_state import get_active_document
    from composition_songs_bridge import (
        composition_as_chart_active,
        composition_home_key,
        composition_title,
        ensure_generic_composition_document,
        find_composition_document,
    )

    pick = str(session_state.get("active_catalog_pick_key") or "").strip()
    doc = get_active_document(session_state)
    if not isinstance(doc, dict) and pick.startswith("composition::"):
        doc = find_composition_document(session_state, pick)
    if not isinstance(doc, dict):
        doc = ensure_generic_composition_document(session_state)
    title = composition_title(doc)
    try:
        song_data = composition_as_chart_active(doc)
    except Exception:
        song_data = {
            "title": title,
            "artist": "Composition",
            "key": composition_home_key(doc),
            "source": SOURCE_COMPOSITION,
            "is_composition": True,
        }
    if not isinstance(song_data, dict):
        song_data = {}
    song_data = dict(song_data)
    if "title" not in song_data and song_data.get("name"):
        song_data["title"] = song_data["name"]
    song_data.setdefault("title", title)
    song_data.setdefault("artist", "Composition")
    song_data.setdefault("key", composition_home_key(doc))
    song_data["source"] = SOURCE_COMPOSITION
    song_data["is_composition"] = True
    song_data["is_custom"] = False
    return "Composition", title, song_data


def custom_selected_song_record(active: dict[str, Any]) -> dict[str, Any]:
    """Sidebar/global ``selected_song`` shape for an active custom progression."""
    from custom_progression_lab import ensure_original_structure

    active = ensure_original_structure(active)
    home_key = custom_original_key(active)
    title = str(active.get("name") or "My Progression").strip() or "My Progression"
    artist = str(active.get("artist") or "Your progression").strip() or "Your progression"
    pick_key = custom_pick_key_for(active)
    return {
        "pick_key": pick_key,
        "title": title,
        "artist": artist,
        "key": home_key,
        "source": SOURCE_CUSTOM,
        "is_custom": True,
    }


def ensure_custom_active_song_identity(
    session_state: dict[str, Any],
    *,
    cpl_active_key: str = "cpl_active_progression",
) -> dict[str, Any] | None:
    """Sync CPL pick_key, selected_song, and active identity before key widgets resolve."""
    if not cpl_session_is_active(session_state):
        return None
    try:
        from custom_progression_lab import default_active_progression, ensure_original_structure
        from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY
    except ImportError:
        return None

    active_raw = active_custom_progression(session_state, cpl_active_key)
    if active_raw is None:
        selected = session_state.get(SELECTED_SONG_STATE_KEY)
        if isinstance(selected, dict) and str(selected.get("pick_key") or "").strip():
            return selected
        return None

    active = ensure_original_structure(active_raw or default_active_progression())
    selected = custom_selected_song_record(active)
    pick_key = str(selected.get("pick_key") or "").strip()
    existing_pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if not existing_pick.startswith("custom::"):
        selected_state = session_state.get(SELECTED_SONG_STATE_KEY) or {}
        existing_pick = str(selected_state.get("pick_key") or "").strip()
    if not existing_pick.startswith("custom::"):
        try:
            from active_song_state import ACTIVE_SONG_STATE_KEY

            meta = session_state.get(ACTIVE_SONG_STATE_KEY)
            if isinstance(meta, dict):
                existing_pick = str(meta.get("pick_key") or "").strip()
        except ImportError:
            pass
    if existing_pick.startswith("custom::"):
        pick_key = existing_pick
        selected = {**selected, "pick_key": pick_key}
    if pick_key:
        session_state[ACTIVE_CATALOG_PICK_KEY] = pick_key
    session_state[SELECTED_SONG_STATE_KEY] = selected
    identity = compute_active_song_identity(
        pick_key=pick_key,
        title=str(selected.get("title") or ""),
        artist=str(selected.get("artist") or ""),
        original_key=str(selected.get("key") or "C"),
        is_custom=True,
        custom_revision=str(active.get("id") or ""),
    )
    session_state[ACTIVE_SONG_IDENTITY_KEY] = identity
    return selected


def resolve_active_song_identity(
    session_state: dict[str, Any],
    *,
    cpl_active_key: str = "cpl_active_progression",
) -> str:
    """Recompute stable identity for display-key ownership (CPL-aware)."""
    try:
        from songs.key_state import DISPLAY_KEY_OWNER_IDENTITY_KEY
    except ImportError:
        DISPLAY_KEY_OWNER_IDENTITY_KEY = "_display_key_owner_identity"

    owner = str(session_state.get(DISPLAY_KEY_OWNER_IDENTITY_KEY) or "").strip()
    cached = str(session_state.get(ACTIVE_SONG_IDENTITY_KEY) or "").strip()
    if owner and cached and owner == cached:
        return cached

    if cpl_session_is_active(session_state):
        ensure_custom_active_song_identity(session_state, cpl_active_key=cpl_active_key)
        identity = str(session_state.get(ACTIVE_SONG_IDENTITY_KEY) or "").strip()
        if identity:
            return identity
        try:
            from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY
        except ImportError:
            return cached
        selected = session_state.get(SELECTED_SONG_STATE_KEY) or {}
        pick_key = str(
            session_state.get(ACTIVE_CATALOG_PICK_KEY) or selected.get("pick_key") or ""
        ).strip()
        return compute_active_song_identity(
            pick_key=pick_key,
            title=str(selected.get("title") or ""),
            artist=str(selected.get("artist") or ""),
            original_key=str(selected.get("key") or "C"),
            is_custom=True,
            custom_revision="",
        )

    try:
        from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY
    except ImportError:
        return cached

    selected = session_state.get(SELECTED_SONG_STATE_KEY) or {}
    pick_key = str(
        session_state.get(ACTIVE_CATALOG_PICK_KEY) or selected.get("pick_key") or ""
    ).strip()
    return compute_active_song_identity(
        pick_key=pick_key,
        title=str(selected.get("title") or ""),
        artist=str(selected.get("artist") or ""),
        original_key=str(selected.get("key") or "C"),
        is_custom=False,
    )


def queue_custom_active_song_activation(
    st: Any,
    active: dict[str, Any],
    *,
    cpl_active_key: str = "cpl_active_progression",
    toast_title: str | None = None,
) -> None:
    """Queue CPL activation for the next run (before sidebar/global widgets render)."""
    from custom_progression_lab import ensure_all_cpl_sections, ensure_original_structure

    session = st.session_state
    # Capture BEFORE Catalog identity is replaced on the next-run commit.
    capture_catalog_before_custom(session)
    active = ensure_original_structure(active)
    active["original_sections"] = ensure_all_cpl_sections(active.get("original_sections"))
    active["user_locked_home_key"] = True
    session[cpl_active_key] = active
    # Stale Custom→Catalog pending must not beat Set-as-Active (E5): catalog
    # apply+persist would leave Trial in session while disk stays Country Roads.
    session.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
    session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    # Stamp Custom epoch on queue (not only on commit). Otherwise a prior Catalog
    # pick (e.g. Country Roads before Trial) makes
    # ``explicit_catalog_selection_is_authoritative`` discard this pending on the
    # next run and Set-as-Active never lands (E5 after E1–E4 residue).
    try:
        import time as _time

        session[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = float(_time.time())
    except Exception:
        session[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = 1.0
    session.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
    payload: dict[str, Any] = {"cpl_active_key": cpl_active_key}
    if toast_title:
        payload["toast_title"] = str(toast_title).strip()
    session[PENDING_CUSTOM_ACTIVE_SONG_KEY] = payload
    # "Set as Active Song" is a deliberate Custom selection: report it so another device can follow.
    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(session, "song_selected")
    except Exception:
        pass


def begin_explicit_custom_selection(session_state: dict[str, Any]) -> None:
    """Stamp a deliberate Custom song pick so an older Catalog epoch cannot discard it.

    ``apply_pending_custom_library_action_before_widgets`` drops a queued Custom
    activation while an explicit Catalog selection is authoritative, to stop a *stale*
    queue from reclaiming a Catalog switch. A row the user has just tapped is not stale.
    """
    try:
        import time as _time

        session_state[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = float(_time.time())
    except Exception:
        session_state[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = 1.0
    session_state.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(session_state, "select")
    except Exception:
        pass


def queue_custom_library_action(
    st: Any,
    *,
    name: str = "",
    action: str = "activate",
    explicit: bool = False,
) -> None:
    """Queue saved custom song load/activate/edit for before-widget application.

    ``explicit=True`` marks a direct user tap (library row / New Song).
    """
    if explicit:
        begin_explicit_custom_selection(st.session_state)
    payload: dict[str, Any] = {"action": str(action or "activate").strip()}
    if explicit:
        # Rule A (user, 2026-11-29): a song picked in the Custom library starts at its Original Key.
        payload["selection"] = True
    label = str(name or "").strip()
    if label:
        payload["name"] = label
    st.session_state[PENDING_CUSTOM_LIBRARY_ACTION_KEY] = payload


def apply_pending_custom_library_action_before_widgets(
    st: Any,
    *,
    invalidate_backing,
) -> bool:
    """Load a saved custom song (or reseed active) before sidebar/global widgets render."""
    session = st.session_state
    if explicit_catalog_selection_is_authoritative(session):
        # Do not let a stale Custom library activate reclaim Trial after Catalog switch.
        pending_peek = session.get(PENDING_CUSTOM_LIBRARY_ACTION_KEY)
        if isinstance(pending_peek, dict) and str(pending_peek.get("action") or "") == "activate":
            session.pop(PENDING_CUSTOM_LIBRARY_ACTION_KEY, None)
            return False
    pending = session.pop(PENDING_CUSTOM_LIBRARY_ACTION_KEY, None)
    if not isinstance(pending, dict):
        return False
    action = str(pending.get("action") or "activate").strip()
    from custom_progression_lab import (
        CPL_SAVED_KEY,
        apply_cpl_session_progression,
        cpl_active_from_session,
        load_saved_progression,
        start_new_progression,
    )

    if action == "edit_active":
        active = cpl_active_from_session(session)
    elif action == "new_song":
        mark_cpl_intentional_new_song(session)
        active = start_new_progression()
    else:
        name = str(pending.get("name") or "").strip()
        if not name:
            return False
        saved = session.get(CPL_SAVED_KEY) or {}
        active = load_saved_progression(saved, name)
        clear_cpl_intentional_new_song(session)

    apply_cpl_session_progression(session, active, reset_display_key=True)
    try:
        _applied_pick = str(custom_pick_key_for(active) or "").strip()
    except Exception:
        _applied_pick = ""
    if _applied_pick.startswith("custom::"):
        session[EXPLICIT_CUSTOM_APPLIED_PICK_KEY] = _applied_pick

    if action == "activate":
        clear_cpl_intentional_new_song(session)
        song_name = str(pending.get("name") or active.get("name") or "").strip()
        _selection = bool(pending.get("selection")) and _applied_pick.startswith("custom::")
        if _selection:
            try:
                from songs.practice_key_state import set_song_selection_intent

                set_song_selection_intent(session, _applied_pick, "custom")
            except ImportError:
                pass
        try:
            commit_custom_active_song(st, active, invalidate_backing=invalidate_backing)
        finally:
            if _selection:
                try:
                    from songs.practice_key_state import clear_song_selection_intent

                    clear_song_selection_intent(session)
                except ImportError:
                    pass
        if song_name:
            session["_cpl_activation_toast"] = song_name
        session["_custom_active_song_applied_this_run"] = True
    elif action in ("edit", "edit_active", "new_song"):
        try:
            from studio_nav_history import navigate_studio_page

            navigate_studio_page(session, "custom")
        except ImportError:
            session["studio_page"] = "custom"

    session["_custom_library_action_applied_this_run"] = True
    return True


def apply_pending_custom_active_song_activation_before_widgets(
    st: Any,
    *,
    invalidate_backing,
) -> bool:
    """Apply queued CPL activation before any widget-bound session keys are touched."""
    session = st.session_state
    if explicit_catalog_selection_is_authoritative(session):
        session.pop(PENDING_CUSTOM_ACTIVE_SONG_KEY, None)
        return False
    pending = session.pop(PENDING_CUSTOM_ACTIVE_SONG_KEY, None)
    if not isinstance(pending, dict):
        return False
    cpl_active_key = str(pending.get("cpl_active_key") or "cpl_active_progression").strip()
    active = session.get(cpl_active_key)
    if not isinstance(active, dict):
        return False
    commit_custom_active_song(
        st,
        active,
        cpl_active_key=cpl_active_key,
        invalidate_backing=invalidate_backing,
    )
    toast_title = str(pending.get("toast_title") or "").strip()
    if toast_title:
        session["_cpl_activation_toast"] = toast_title
    session["_custom_active_song_applied_this_run"] = True
    return True


def commit_custom_active_song(
    st: Any,
    active: dict[str, Any],
    *,
    cpl_active_key: str = "cpl_active_progression",
    invalidate_backing,
    reset_practice_to_original: bool = False,
) -> dict[str, Any]:
    """Promote CPL draft to the global active song (source, title, key, playback, cloud).

    Must run before sidebar/global widgets render. Use ``queue_custom_active_song_activation``
    from page callbacks, then ``apply_pending_custom_active_song_activation_before_widgets``
    at app startup.

    ``reset_practice_to_original``: True on explicit Catalog/Custom/Composition or
    song switch — clears saved Practice Key and uses the progression's original key.
    False for same-source refresh / hub disk sync (preserve current Practice Key).
    """
    from custom_progression_lab import (
        ensure_all_cpl_sections,
        ensure_original_structure,
        prepare_cpl_backing_handoff,
        cpl_draft_written_key,
        cpl_default_groove_for_active,
    )
    from songs.playback_defaults import (
        active_song_sync_id,
        canonical_active_song_bpm,
        get_song_default_meter,
        normalize_groove_label,
        playback_song_id,
    )
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    session = st.session_state
    prior_source = str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
    prior_pick = str(session.get("active_catalog_pick_key") or "").strip()
    # Capture Catalog identity before pick_key becomes custom:: (H1/H9 toggle).
    capture_catalog_before_custom(session)
    active = ensure_original_structure(active)
    active["original_sections"] = ensure_all_cpl_sections(active.get("original_sections"))
    active["user_locked_home_key"] = True
    session[cpl_active_key] = active
    session[ACTIVE_CUSTOM_SNAPSHOT_KEY] = copy.deepcopy(active)
    # Explicit Set-as-Active / Use Custom outranks post-Use-Catalog guard.
    session.pop("_catalog_owns_until_custom_click", None)
    retire_catalog_transition_intents(session)
    try:
        from songs.state import EXPLICIT_CATALOG_PICK_COMMITTED_KEY

        session.pop(EXPLICIT_CATALOG_PICK_COMMITTED_KEY, None)
    except ImportError:
        pass
    session.pop(CATALOG_PICKER_PENDING_EXPLICIT_KEY, None)
    # Explicit Custom activation epoch — outranks stale catalog restore/recovery.
    try:
        import time as _time

        session[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = float(_time.time())
    except Exception:
        session[EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY] = 1.0
    # Until the Songs radio successfully presents Custom, Catalog on_change is stale.
    session.pop(SONG_PICKER_PRESENTED_SOURCE_KEY, None)
    try:
        from e5_reclaim_trace import enable_e5_reclaim_sampling

        enable_e5_reclaim_sampling(session)
    except ImportError:
        pass
    _push_recent_custom_name(session, str(active.get("name") or "My Progression"))
    snapshot_last_custom_state(session)
    # Capture leave-Catalog *before* commit_explicit stamps SOURCE_CUSTOM, otherwise
    # the fresh-activation Practice Key seal is skipped and a prior Catalog key
    # (e.g. fixed-family C#m from Shape) can remain on the sidebar.
    leaving_catalog = str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() != SOURCE_CUSTOM
    # Stamp Custom ownership so a prior Composition/Catalog explicit cannot
    # survive Upload→Songs remount after this promote.
    commit_explicit_music_source_choice(session, SOURCE_CUSTOM)

    home_key = cpl_draft_written_key(active)
    selected = custom_selected_song_record(active)
    pick_key = str(selected.get("pick_key") or "").strip()
    # Hub/set_custom_source may stamp SOURCE_CUSTOM before this commit. Treat a
    # Catalog/Composition pick (or a different custom:: id) as a true activation.
    identity_changed = bool(
        prior_source != SOURCE_CUSTOM
        or not prior_pick.startswith("custom::")
        or (pick_key.startswith("custom::") and prior_pick != pick_key)
    )
    fresh_activation = bool(reset_practice_to_original or identity_changed)
    # A durable, explicit Practice Key override for THIS Custom pick (set by the
    # user editing the workspace before ever clicking Set as Active Song) is a
    # real deliberate choice, not stale leftover from a different prior source —
    # auto-derived identity_changed/leaving_catalog must not discard it. An
    # source-navigation reset request must preserve this saved choice too.
    explicit_pk_override = False
    if pick_key.startswith("custom::"):
        try:
            from songs.practice_key_state import catalog_pick_has_user_practice_key_override

            explicit_pk_override = catalog_pick_has_user_practice_key_override(session, pick_key)
        except ImportError:
            explicit_pk_override = False
    # Rule A (user, 2026-11-29): picked in the Custom library -> its Original Key, over a key saved earlier.
    _selection_intent = False
    if pick_key.startswith("custom::"):
        try:
            from songs.practice_key_state import song_selection_intent_for

            _selection_intent = song_selection_intent_for(session, pick_key)
        except ImportError:
            _selection_intent = False
    if explicit_pk_override and not _selection_intent:
        fresh_activation = False
        leaving_catalog = False
        reset_practice_to_original = False
    if _selection_intent:
        reset_practice_to_original = True
    practice_key = home_key
    if fresh_activation:
        reset_practice_to_original = True
    if reset_practice_to_original:
        try:
            from songs.practice_key_state import reset_practice_key_to_original_on_source_switch

            practice_key = reset_practice_key_to_original_on_source_switch(
                session,
                pick_key=pick_key,
                original_key=home_key,
            )
        except ImportError:
            practice_key = home_key
    if leaving_catalog or fresh_activation:
        # New Custom activation from Catalog is fresh at Original Key.
        # Leftover Perfect G / Shape Dm must not become Trial Practice Key.
        try:
            from practice_key_mode import apply_fixed_mode_target, is_fixed_practice_key_mode

            if is_fixed_practice_key_mode(session):
                practice_key = apply_fixed_mode_target(session, home_key, home_key)
        except ImportError:
            pass
        session["display_key"] = practice_key
        session["concert_key"] = practice_key
        try:
            from custom_progression_lab import (
                CPL_LAST_DISPLAY_KEY,
                CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET,
            )

            session[CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET] = practice_key
            session[CPL_LAST_DISPLAY_KEY] = practice_key
            session["_cpl_force_pk_to_home"] = practice_key
        except ImportError:
            pass
        try:
            from songs.practice_key_state import set_practice_concert_key

            if pick_key.startswith("custom::"):
                # Catalog's last sidebar commit (Perfect G) must not block Original D.
                session.pop("_pk_user_commit_token", None)
                session.pop("_pk_user_commit_at", None)
                set_practice_concert_key(
                    session,
                    practice_key,
                    pick_key=pick_key,
                    allow_restore_original=True,
                )
        except ImportError:
            pass
    elif not reset_practice_to_original:
        try:
            from practice_key_mode import resolve_practice_concert_key_for_song

            practice_key = resolve_practice_concert_key_for_song(
                session,
                home_key,
                pick_key=pick_key,
                fallback=home_key,
            )
        except ImportError:
            try:
                from songs.key_state import canonical_display_key_for_pick

                saved = canonical_display_key_for_pick(session, pick_key)
                if saved:
                    practice_key = saved
            except ImportError:
                pass

    try:
        # The Custom Practice Key control mirrors the key of the song just activated. Going from one Custom song to another,
        # it would otherwise keep the previous song's key and hand it back to the Practice Key when a page reads it.
        from custom_progression_lab import CPL_LAST_DISPLAY_KEY, CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET

        if practice_key:
            session[CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET] = practice_key
            session[CPL_LAST_DISPLAY_KEY] = practice_key
    except ImportError:
        pass
    # A Creative visit's Custom key (and its control) belongs to the song that was visited; after another song is activated it
    # must not hand that key back to the Practice Key.
    # Likewise a Creative preview key made on a different Custom song.
    try:
        from sbi_lane_practice_key import LANE_CUSTOM, PREVIEW_LANE_KEYS

        _lanes = session.get(PREVIEW_LANE_KEYS)
        if isinstance(_lanes, dict) and LANE_CUSTOM in _lanes:
            if str((_lanes.get(LANE_CUSTOM) or {}).get("pick") or "") != pick_key:
                session[PREVIEW_LANE_KEYS] = {k: v for k, v in _lanes.items() if k != LANE_CUSTOM}
    except ImportError:
        pass
    for _visit_key in ("display_key_sbi_custom", "_sbi_custom_visit_pk", "_sbi_custom_last_visit_pk", "_sbi_custom_case_a_key_bound"):
        session.pop(_visit_key, None)
    set_custom_source(session)
    sync_song_picker_source_widget(session, force=True)

    try:
        from workflow_musical_authority import refresh_custom_improv_concert_sections

        refresh_custom_improv_concert_sections(session)
    except ImportError:
        pass

    default_bpm = int(active.get("bpm") or canonical_active_song_bpm(active) or 100)
    default_groove = normalize_groove_label(cpl_default_groove_for_active(active), song_data=active)
    default_meter = str(active.get("time_signature") or get_song_default_meter(active) or "4/4")
    song_id = playback_song_id(
        is_custom=True,
        song_title=str(active.get("name", "") or ""),
        song_artist="",
        custom_name=str(active.get("name", "") or ""),
        custom_revision=str(active.get("id", "") or ""),
    )
    sync_id = active_song_sync_id(pick_key=pick_key, playback_song_id=song_id, is_custom=True)
    on_active_song_identity_changed(
        st,
        pick_key=pick_key,
        title=str(selected.get("title") or ""),
        artist=str(selected.get("artist") or ""),
        original_key=home_key,
        is_custom=True,
        sync_id=sync_id,
        default_bpm=default_bpm,
        default_groove=default_groove,
        default_meter=default_meter,
        display_key=practice_key,
        custom_revision=str(active.get("id") or ""),
        song_data=active,
        invalidate_backing=invalidate_backing,
        force_reset=True,
    )
    session["original_key"] = home_key
    try:
        # A Creative workflow saved for this song under another Practice Key (made while a different song's key was still
        # live) must not bring that key back when Creative opens; it is rebuilt from the key set here.
        from music_theory import normalize_root, split_key_center
        from music_workflow_state_store import blob_storage_key, get_music_workflow_state_store

        _blobs = (get_music_workflow_state_store(session) or {}).get("blobs")
        _bk = blob_storage_key("song_based_improvisation", f"custom|{active.get('id') or ''}")
        _raw = _blobs.get(_bk) if isinstance(_blobs, dict) else None
        if isinstance(_raw, dict):
            _keys = _raw.get("keys") if isinstance(_raw.get("keys"), dict) else {}
            _t, _m = split_key_center(str(practice_key or ""))
            _same = normalize_root(str(_keys.get("practice_tonic") or "")) == normalize_root(_t or "") and (
                str(_keys.get("practice_mode") or "major").lower() == str(_m or "major").lower()
            )
            if not _same:
                _blobs.pop(_bk, None)
    except Exception:
        pass
    note_active_source_change(st, invalidate_backing=invalidate_backing)

    session[SELECTED_SONG_STATE_KEY] = selected
    if pick_key:
        session[ACTIVE_CATALOG_PICK_KEY] = pick_key

    prepare_cpl_backing_handoff(session, active)

    try:
        from active_song_state import write_canonical_active_song_state
        from global_active_song_state import sync_active_song_to_canonical

        ctx = {
            "pick_key": pick_key,
            "display_key": practice_key,
            "instrument": str(session.get("instrument") or "").strip(),
            "level": str(session.get("level") or "").strip(),
            "focus": str(session.get("focus") or "").strip(),
            "selected_song": selected,
            "music_source": SOURCE_CUSTOM,
            "custom_progression_name": selected.get("title", ""),
            "custom_home_key": home_key,
        }
        write_canonical_active_song_state(
            session,
            ctx,
            reason="custom_active_song",
            local_edit=True,
        )
        sync_active_song_to_canonical(session)
    except ImportError:
        pass

    try:
        from songs.state import persist_music_local_state

        persist_music_local_state(st, save_reason="music_source_switch")
        session.pop("_suite_deferred_page_change_save", None)
    except TypeError:
        try:
            from songs.state import persist_music_local_state

            try:
                persist_music_local_state(st, _persist_reason="custom_active_song")
            except TypeError:
                # Older persist_music_local_state(**extra) signature — stash reason
                # on session for flush paths that read it.
                st.session_state["_music_persist_save_reason"] = "music_source_switch"
                persist_music_local_state(st)
            session.pop("_suite_deferred_page_change_save", None)
        except ImportError:
            pass
    except ImportError:
        pass

    try:
        from music_persistent_state import clear_music_ephemeral_default_song

        clear_music_ephemeral_default_song(session)
    except ImportError:
        pass

    if leaving_catalog:
        session["display_key"] = practice_key
        session["concert_key"] = practice_key
        try:
            from songs.practice_key_state import set_practice_concert_key

            if pick_key.startswith("custom::"):
                set_practice_concert_key(
                    session,
                    practice_key,
                    pick_key=pick_key,
                    allow_restore_original=True,
                )
        except ImportError:
            pass

    return active


def _merge_chart_song_overlay(canonical: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    from songs.catalog_song_resolution import merge_chart_song_overlay

    return merge_chart_song_overlay(canonical, overlay)


def resolve_catalog_song_for_chart(
    session_state: dict[str, Any],
    catalog_song_data: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    song_library: dict[str, dict[str, dict]] | None = None,
) -> tuple[dict[str, Any], str]:
    from songs.catalog_song_resolution import resolve_catalog_song_for_chart as _resolve

    return _resolve(
        session_state,
        catalog_song_data,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
    )


def _session_requests_composition_chart(session_state: dict[str, Any]) -> bool:
    """True when chart build must use the Composition document (not Catalog/Custom).

    Active ``composition::`` pick is hard-authoritative (never Catalog-resolve it).
    Explicit Catalog/Custom ownership + sealed regular_song BackingContext outrank
    leftover Composition selected_song / active_song_state stamps — otherwise
    Backing header (Catalog) and body/chart (Composition) diverge.
    """
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()

    # Hard rule: the live active pick is composition:: → Composition chart only.
    if _pick_looks_composition(pick):
        return True

    # Catalog/Custom ownership with a non-composition pick must never rebuild
    # Composition chart from stale sel/meta (Shape of You + Pending Key Test).
    explicit = explicit_music_source_choice(session_state)
    if explicit in {SOURCE_CATALOG, SOURCE_CUSTOM}:
        return False
    if session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return False
    if str(session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_CATALOG:
        return False

    # Sealed Catalog BackingContext outranks leftover Composition radio/stamps
    # on the Backing page (banner already correct; body must match).
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session_state)
        page = str(session_state.get("studio_page") or "").strip().lower()
        if (
            page == "backing"
            and ctx is not None
            and str(getattr(ctx, "source", "") or "").strip() == "regular_song"
        ):
            return False
    except Exception:
        pass

    sel = session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}
    sel_pick = str(sel.get("pick_key") or "").strip()
    meta = session_state.get("active_song_state") if isinstance(session_state.get("active_song_state"), dict) else {}
    meta_pick = str(meta.get("pick_key") or "").strip()

    if (
        _pick_looks_composition(sel_pick)
        or _pick_looks_composition(meta_pick)
        or bool(sel.get("is_composition"))
        or str(sel.get("source") or "").strip() == SOURCE_COMPOSITION
        or str(meta.get("music_source") or "").strip() == SOURCE_COMPOSITION
    ):
        return True

    if composition_song_is_active(session_state):
        return True
    if picker_composition_mode(session_state):
        return True
    return False


def _resolve_composition_document_for_chart(session_state: dict[str, Any]) -> dict[str, Any] | None:
    """Hydrate library and resolve the Composition document for chart/transpose."""
    from composition_songs_bridge import (
        ensure_composition_library_hydrated,
        find_composition_document,
    )

    ensure_composition_library_hydrated(session_state)
    doc = None
    try:
        from composition_session_state import get_active_document as _get_active_doc

        doc = _get_active_doc(session_state)
    except ImportError:
        doc = None
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    sel = session_state.get("selected_song") if isinstance(session_state.get("selected_song"), dict) else {}
    if not pick:
        pick = str(sel.get("pick_key") or "").strip()
    if isinstance(doc, dict) and pick and _pick_looks_composition(pick):
        # Prefer the document that matches the active composition pick.
        doc_id = str(doc.get("id") or "").strip()
        want = pick.removeprefix("composition::").strip() if pick.startswith("composition::") else ""
        if want and doc_id and doc_id != want:
            matched = find_composition_document(session_state, pick)
            if isinstance(matched, dict):
                doc = matched
    if not isinstance(doc, dict):
        doc = find_composition_document(session_state, pick) if pick else None
    if not isinstance(doc, dict):
        cid = str(sel.get("composition_id") or "").strip()
        if cid:
            doc = find_composition_document(session_state, cid)
    return doc if isinstance(doc, dict) else None


def _build_composition_chart_bundle(
    session_state: dict[str, Any],
    *,
    display_key: str,
    transpose_sections: Callable[[dict, str], dict],
    doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Chart bundle for the active Composition, or for ``doc`` when given.

    A given ``doc`` (a Karaoke Composition entry) is charted without touching
    the global selection.
    """
    entry_doc = doc is not None
    from composition_songs_bridge import (
        SOURCE_COMPOSITION as _SRC_COMP,
        composition_as_chart_active,
        composition_home_key,
        composition_playback_sections,
    )
    from custom_progression_lab import sections_to_chord_lists
    from music_theory import MissingOriginalSongKeyError, validate_chart_song_for_transpose
    from songs.catalog_song_resolution import CHART_SONG_RESOLVE_DIAG_KEY

    if not entry_doc:
        doc = _resolve_composition_document_for_chart(session_state)
    if not isinstance(doc, dict):
        raise MissingOriginalSongKeyError(
            "Cannot transpose composition sections because the Composition document "
            "could not be loaded for chart build."
        )

    projected = composition_as_chart_active(doc)
    home_key = str(composition_home_key(doc) or "").strip()
    if not home_key:
        # Document contract always has original_key_center; never fall through to Catalog.
        g = doc.get("global") if isinstance(doc.get("global"), dict) else {}
        home_key = str(g.get("original_key_center") or "").strip()
    if not home_key:
        raise MissingOriginalSongKeyError(
            "Cannot transpose composition sections because the original key is not set."
        )

    home_sections = projected.get("original_sections") or {}
    level_source_sections = sections_to_chord_lists(home_sections)
    title = str(projected.get("name") or "Composition")
    level_song_data = {
        "key": home_key,
        "original_key": home_key,
        "sections": level_source_sections,
        "title": title,
        "source_type": SOURCE_COMPOSITION,
        "is_composition": True,
    }
    validate_chart_song_for_transpose(
        level_song_data,
        original_key=home_key,
        provenance="composition_chart_bundle",
    )
    # Transpose operates on a projected copy — never mutates the saved document.
    sections = composition_playback_sections(
        doc, display_key, transpose_sections_fn=transpose_sections
    )
    session_state.pop(CHART_SONG_RESOLVE_DIAG_KEY, None)
    # Keep selected_song card key aligned with Composition original/home key.
    sel = session_state.get("selected_song") if not entry_doc else None
    if isinstance(sel, dict):
        sel = dict(sel)
        sel["key"] = home_key
        sel["source"] = SOURCE_COMPOSITION
        sel["is_composition"] = True
        sel["composition_id"] = str(doc.get("id") or "").strip()
        session_state["selected_song"] = sel
    return {
        "source": _SRC_COMP,
        "genre": "Composition",
        "song": title,
        "song_data": {
            "title": title,
            "artist": "Composition",
            "genre": "Composition",
            "key": home_key,
            "original_key": home_key,
            "sections": level_source_sections,
            "chart_status": "composition",
            "trusted_core": False,
            "source_type": SOURCE_COMPOSITION,
            # The Composition's own time signature is the song default for
            # Backing / Practice / follow-along (default_time_signature_for_record
            # reads extensions.time_signature before any title heuristic).
            "extensions": {
                "time_signature": str(projected.get("time_signature") or "4/4"),
            },
        },
        "original_key": home_key,
        "level_source_sections": level_source_sections,
        "sections": sections,
        "cpl_active": None,
        "composition_document": doc,
        "default_bpm": int(projected.get("bpm", 96) or 96),
        "default_loops": int(projected.get("loops", 2) or 2),
        "default_groove": str(projected.get("groove_style") or "Auto"),
        "time_signature": projected.get("time_signature", "4/4") or "4/4",
    }


class KaraokeEntrySongMissingError(ValueError):
    """Now Singing names a Composition or Custom song whose own chart cannot be found (Issue 84)."""


def build_active_chart_bundle(
    session_state: dict[str, Any],
    *,
    catalog_genre: str,
    catalog_song: str,
    catalog_song_data: dict[str, Any],
    level: str,
    display_key: str,
    cpl_active_key: str,
    sections_for_level: Callable[[dict, str], dict],
    transpose_sections: Callable[[dict, str], dict],
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    song_library: dict[str, dict[str, dict]] | None = None,
    karaoke_catalog: bool = False,
    karaoke_custom: dict[str, Any] | None = None,
    karaoke_composition: dict[str, Any] | None = None,
    karaoke_entry_pick: str = "",
) -> dict[str, Any]:
    """Resolve genre, song, song_data, and chord sections for the active source.

    ``karaoke_catalog``: a Karaoke set is performing a Catalog entry (passed in
    as ``catalog_*``) while Custom or Composition is Now Editing; chart the entry.
    ``karaoke_custom``: the custom progression a Karaoke Custom entry names;
    charted as given and never written back as the CPL active progression.
    ``karaoke_composition``: the document a Karaoke Composition entry names;
    charted as given without touching the global selection.
    ``karaoke_entry_pick``: the pick Now Singing names. A Composition or Custom
    entry without its own document is refused: the fallbacks below would chart
    the active song, so the set would sing another song's harmony (Issue 84).
    """
    entry_pick = str(karaoke_entry_pick or "").strip()
    if (entry_pick.startswith("composition::") and karaoke_composition is None) or (
        entry_pick.startswith("custom::") and karaoke_custom is None
    ):
        raise KaraokeEntrySongMissingError(entry_pick)
    if karaoke_composition is not None:
        return _build_composition_chart_bundle(
            session_state,
            display_key=display_key,
            transpose_sections=transpose_sections,
            doc=karaoke_composition,
        )
    if karaoke_custom is not None:
        karaoke_catalog = False
    elif not karaoke_catalog and _session_requests_composition_chart(session_state):
        return _build_composition_chart_bundle(
            session_state,
            display_key=display_key,
            transpose_sections=transpose_sections,
        )

    if karaoke_custom is not None or (
        not karaoke_catalog and custom_progression_is_active(session_state)
    ):
        from custom_progression_lab import (
            cpl_default_groove_for_active,
            default_active_progression,
            ensure_all_cpl_sections,
            ensure_original_structure,
            sections_to_chord_lists,
        )

        active = ensure_original_structure(
            karaoke_custom or active_custom_progression(session_state, cpl_active_key) or default_active_progression()
        )
        active["original_sections"] = ensure_all_cpl_sections(active.get("original_sections"))
        # Only the song the editor holds is written back to the editor; the active song must not overwrite the draft.
        _editor_now = session_state.get(cpl_active_key)
        if karaoke_custom is None and not (
            isinstance(_editor_now, dict) and _editor_now and custom_pick_key_for(_editor_now) != custom_pick_key_for(active)
        ):
            session_state[cpl_active_key] = active
        home_key = custom_original_key(active)
        if not str(home_key or "").strip():
            from music_theory import MissingOriginalSongKeyError

            raise MissingOriginalSongKeyError(
                "Cannot transpose custom progression sections because the original key is not set."
            )
        home_sections = active.get("original_sections") or {}
        level_source_sections = sections_to_chord_lists(home_sections)
        title = active.get("name", "Custom Progression")
        level_song_data = {
            "key": home_key,
            "sections": level_source_sections,
            "title": title,
        }
        from music_theory import validate_chart_song_for_transpose

        validate_chart_song_for_transpose(
            level_song_data,
            original_key=home_key,
            provenance="custom_chart_bundle",
        )
        sections = transpose_sections(level_song_data, display_key)
        return {
            "source": SOURCE_CUSTOM,
            "genre": "Custom",
            "song": title,
            "song_data": {
                "title": title,
                "artist": "Your progression",
                "genre": "Custom",
                "key": home_key,
                "sections": level_source_sections,
                "chart_status": "custom",
                "trusted_core": False,
            },
            "original_key": home_key,
            "level_source_sections": level_source_sections,
            "sections": sections,
            "cpl_active": active,
            "default_bpm": int(active.get("bpm", 100) or 100),
            "default_loops": int(active.get("loops", 2) or 2),
            "default_groove": cpl_default_groove_for_active(active),
            "time_signature": active.get("time_signature", "4/4") or "4/4",
        }

    from backing_audio import infer_groove_style
    from music_theory import validate_chart_song_for_transpose
    from .playback_defaults import default_bpm_for_song_data, default_groove_for_song

    if song_picker_catalog is None:
        song_picker_catalog = _catalog_picker_from_session(session_state)
    if song_library is None:
        song_library = _catalog_library_from_session(session_state)

    resolved_song_data, original_key = resolve_catalog_song_for_chart(
        session_state,
        catalog_song_data,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
    )
    level_source_sections = sections_for_level(resolved_song_data, level)
    level_song_data = {
        **resolved_song_data,
        "key": original_key,
        "sections": level_source_sections,
    }
    validate_chart_song_for_transpose(
        level_song_data,
        original_key=original_key,
        provenance="catalog_chart_bundle",
    )
    sections = transpose_sections(level_song_data, display_key)
    ext = resolved_song_data.get("extensions") or {}
    return {
        "source": SOURCE_CATALOG,
        "genre": catalog_genre,
        "song": catalog_song,
        "song_data": resolved_song_data,
        "original_key": original_key,
        "level_source_sections": level_source_sections,
        "sections": sections,
        "cpl_active": None,
        "default_bpm": default_bpm_for_song_data(resolved_song_data),
        "default_loops": int(ext.get("default_loops", 2) or 2),
        "default_groove": default_groove_for_song(
            resolved_song_data,
            infer_fn=infer_groove_style,
        ),
        "time_signature": ext.get("time_signature", "4/4") or "4/4",
    }


def _pick_key_is_catalog(pick_key: str) -> bool:
    pk = str(pick_key or "").strip()
    return bool(pk) and not pk.startswith(("custom::", "custom\x1f", "composition::"))


def _catalog_picker_from_session(session_state: dict[str, Any]) -> dict[str, dict[str, dict]] | None:
    for key in ("_reconcile_song_picker_catalog", "_catalog_backup_picker", "song_picker_catalog"):
        raw = session_state.get(key)
        if isinstance(raw, dict) and raw:
            return raw
    return None


def _catalog_library_from_session(session_state: dict[str, Any]) -> dict[str, dict[str, dict]] | None:
    for key in ("_reconcile_song_library", "_catalog_backup_library", "song_library"):
        raw = session_state.get(key)
        if isinstance(raw, dict) and raw:
            return raw
    return None


def ensure_song_picker_catalog(
    session_state: dict[str, Any],
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> dict[str, dict[str, dict]]:
    """Resolve a non-empty picker catalog for Use Catalog / ownership switches.

    ``prepare_canonical`` pops ``_reconcile_song_picker_catalog`` after each run.
    Backing ``Use catalog song backing`` must still restore Shape of You even when
    that transient key is missing — fall back to backup handles, then disk load.
    """
    if isinstance(song_picker_catalog, dict) and song_picker_catalog:
        stamp_chart_bundle_catalog_context(
            session_state, song_picker_catalog=song_picker_catalog
        )
        return song_picker_catalog
    cached = _catalog_picker_from_session(session_state)
    if isinstance(cached, dict) and cached:
        return cached
    try:
        from song_catalog.catalog import load_song_catalog

        _library, picker, _genres, _records = load_song_catalog()
        if isinstance(picker, dict) and picker:
            stamp_chart_bundle_catalog_context(
                session_state,
                song_picker_catalog=picker,
                song_library=_library if isinstance(_library, dict) else None,
            )
            return picker
    except Exception:
        pass
    return {}


def ensure_song_library(
    session_state: dict[str, Any],
    song_library: dict[str, dict[str, dict]] | None = None,
) -> dict[str, dict[str, dict]] | None:
    if isinstance(song_library, dict) and song_library:
        return song_library
    cached = _catalog_library_from_session(session_state)
    if isinstance(cached, dict) and cached:
        return cached
    try:
        from song_catalog.catalog import load_song_catalog

        library, picker, _genres, _records = load_song_catalog()
        if isinstance(picker, dict) and picker:
            stamp_chart_bundle_catalog_context(
                session_state,
                song_picker_catalog=picker,
                song_library=library if isinstance(library, dict) else None,
            )
        return library if isinstance(library, dict) else None
    except Exception:
        return None


def stamp_chart_bundle_catalog_context(
    session_state: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    song_library: dict[str, dict[str, dict]] | None = None,
) -> None:
    """Persist catalog handles on session so chart bundle build survives API/caller drift."""
    if isinstance(song_picker_catalog, dict) and song_picker_catalog:
        session_state["_reconcile_song_picker_catalog"] = song_picker_catalog
        session_state["_catalog_backup_picker"] = song_picker_catalog
    if isinstance(song_library, dict) and song_library:
        session_state["_reconcile_song_library"] = song_library
        session_state["_catalog_backup_library"] = song_library


def build_active_chart_bundle_for_app(
    session_state: dict[str, Any],
    *,
    catalog_genre: str,
    catalog_song: str,
    catalog_song_data: dict[str, Any],
    level: str,
    display_key: str,
    cpl_active_key: str,
    sections_for_level: Callable[[dict, str], dict],
    transpose_sections: Callable[[dict, str], dict],
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    song_library: dict[str, dict[str, dict]] | None = None,
    karaoke_catalog: bool = False,
    karaoke_custom: dict[str, Any] | None = None,
    karaoke_composition: dict[str, Any] | None = None,
    karaoke_entry_pick: str = "",
) -> dict[str, Any]:
    """App entry point: stamp session catalog context, then build (stable for Streamlit factory)."""
    import inspect

    stamp_chart_bundle_catalog_context(
        session_state,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
    )
    picker = song_picker_catalog or _catalog_picker_from_session(session_state)
    library = song_library or _catalog_library_from_session(session_state)
    kwargs: dict[str, Any] = {
        "catalog_genre": catalog_genre,
        "catalog_song": catalog_song,
        "catalog_song_data": catalog_song_data,
        "level": level,
        "display_key": display_key,
        "cpl_active_key": cpl_active_key,
        "sections_for_level": sections_for_level,
        "transpose_sections": transpose_sections,
    }
    params = inspect.signature(build_active_chart_bundle).parameters
    if "song_picker_catalog" in params:
        kwargs["song_picker_catalog"] = picker
    if "song_library" in params:
        kwargs["song_library"] = library
    if karaoke_catalog and "karaoke_catalog" in params:
        kwargs["karaoke_catalog"] = True
    if karaoke_custom is not None and "karaoke_custom" in params:
        kwargs["karaoke_custom"] = karaoke_custom
    if karaoke_composition is not None and "karaoke_composition" in params:
        kwargs["karaoke_composition"] = karaoke_composition
    if karaoke_entry_pick and "karaoke_entry_pick" in params:
        kwargs["karaoke_entry_pick"] = karaoke_entry_pick
    return build_active_chart_bundle(session_state, **kwargs)


def normalize_catalog_pick_key(
    pick_key: str,
    *,
    session_state: dict[str, Any] | None = None,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Resolve legacy/plain pick keys to canonical catalog pick_key when possible."""
    pk = str(pick_key or "").strip()
    if not pk:
        return ""
    try:
        from song_catalog.catalog import PICK_KEY_SEP, format_pick_key, resolve_pick_key
    except ImportError:
        return pk
    if "::" in pk and PICK_KEY_SEP not in pk:
        # Never rewrite custom:: / creative:: / composition:: identities into
        # Genre\x1fLabel form — that corrupts Practice Key sticky lookups and
        # can make Catalog Genre::Label aliases collide with composition::uuid.
        if not pk.startswith(("custom::", "creative::", "composition::")):
            genre, _, label = pk.partition("::")
            if genre.strip() and label.strip():
                pk = format_pick_key(genre.strip(), label.strip())
    catalog = song_picker_catalog
    if catalog is None and session_state is not None:
        catalog = _catalog_picker_from_session(session_state)
    if isinstance(catalog, dict):
        resolved = resolve_pick_key(pk, song_picker_catalog=catalog)
        if resolved:
            return resolved
    return pk


def _pick_keys_match(left: str, right: str, *, session_state: dict[str, Any] | None = None) -> bool:
    a = normalize_catalog_pick_key(left, session_state=session_state)
    b = normalize_catalog_pick_key(right, session_state=session_state)
    return bool(a) and a == b


def _catalog_row_for_pick(
    pick_key: str,
    song_picker_catalog: dict[str, dict[str, dict]],
    *,
    records: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    if not isinstance(song_picker_catalog, dict) or not song_picker_catalog:
        return None
    try:
        from song_catalog.catalog import (
            format_pick_key,
            parse_pick_key,
            resolve_pick_key,
            resolve_picker_catalog_selection,
        )
    except ImportError:
        return None
    resolved = resolve_pick_key(
        pick_key,
        song_picker_catalog=song_picker_catalog,
        records=records,
    )
    candidate = str(resolved or pick_key or "").strip()
    genre, label = parse_pick_key(candidate)
    if genre and label:
        labels = song_picker_catalog.get(genre)
        if isinstance(labels, dict) and label in labels:
            data = dict(labels[label])
            data.setdefault("genre", genre)
            data.setdefault("label", label)
            data["pick_key"] = format_pick_key(genre, label)
            return data
    _genre, _label, row = resolve_picker_catalog_selection(
        pick_key,
        song_picker_catalog,
        records=records,
    )
    if not row:
        return None
    data = dict(row)
    if _genre:
        data.setdefault("genre", _genre)
    if _label:
        data.setdefault("label", _label)
        data["pick_key"] = format_pick_key(_genre, _label) if _genre else pick_key
    return data


def catalog_transport_bpm_for_pick(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> int:
    """Authoritative catalog BPM from picker row extensions.default_bpm."""
    # custom:: / composition:: picks have no catalog row. The picker lookup falls
    # back to the first catalog song, so a Custom progression read as Say's 82.
    if not _pick_key_is_catalog(pick_key):
        return 0
    catalog = song_picker_catalog or _catalog_picker_from_session(session_state)
    if not isinstance(catalog, dict):
        return 0
    pick = normalize_catalog_pick_key(
        pick_key,
        session_state=session_state,
        song_picker_catalog=catalog,
    )
    row = _catalog_row_for_pick(pick, catalog)
    return _catalog_bpm_from_row(row) if row else 0


def _catalog_bpm_from_row(row: dict[str, Any]) -> int:
    ext = row.get("extensions") if isinstance(row.get("extensions"), dict) else {}
    try:
        bpm = int(row.get("bpm") or ext.get("default_bpm") or 0)
    except (TypeError, ValueError):
        return 0
    return bpm if bpm > 0 else 0


def _section_map_from_record(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[str]] = {}
    for name, chords in raw.items():
        if not isinstance(chords, list):
            continue
        clean = [str(c).strip() for c in chords if str(c).strip()]
        if clean:
            out[str(name)] = clean
    return out


def _selected_song_for_identity(
    existing: Any,
    *,
    pick_key: str,
    title: str,
    artist: str,
    original_key: str,
    song_data: dict[str, Any] | None,
) -> dict[str, Any]:
    """Replace prior-song identity AND chart sections with the newly selected catalog row."""
    sel = dict(song_data) if isinstance(song_data, dict) and song_data else {}
    prior = dict(existing) if isinstance(existing, dict) else {}
    if not sel:
        sel = dict(prior)
        sel.pop("sections", None)
    elif str(prior.get("pick_key") or "").strip() != str(pick_key or "").strip():
        if not _section_map_from_record(sel.get("sections")):
            sel.pop("sections", None)
    if pick_key:
        sel["pick_key"] = str(pick_key).strip()
    if title:
        sel["title"] = str(title)
    if artist:
        sel["artist"] = str(artist)
    if original_key:
        sel["key"] = str(original_key)
    sections = _section_map_from_record(sel.get("sections"))
    if sections:
        sel["sections"] = copy.deepcopy(sections)
    elif "sections" in sel:
        sel.pop("sections", None)
    return sel


def catalog_chart_sections_for_pick(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    selected: dict[str, Any] | None = None,
) -> dict[str, list[str]]:
    """Catalog original-key sections for a pick — selected row, home, library, or picker."""
    sections = _section_map_from_record((selected or {}).get("sections"))
    if sections:
        return sections
    home = _section_map_from_record(session_state.get("home_sections"))
    if home:
        return home
    for catalog in (
        _catalog_library_from_session(session_state),
        _catalog_picker_from_session(session_state),
    ):
        if not isinstance(catalog, dict) or not catalog:
            continue
        row = _catalog_row_for_pick(pick_key, catalog)
        sections = _section_map_from_record((row or {}).get("sections"))
        if sections:
            return sections
    return {}


def _merge_catalog_transport_into_selected(
    selected: dict[str, Any],
    pick_key: str,
    catalog: dict[str, dict[str, dict]] | None,
    *,
    authoritative: bool = False,
) -> dict[str, Any]:
    """Fill BPM/groove/extensions from picker catalog row when session blob is thin or stale."""
    if not isinstance(catalog, dict):
        return selected
    row = _catalog_row_for_pick(pick_key, catalog)
    if not row:
        return selected
    out = dict(selected)
    ext = row.get("extensions") if isinstance(row.get("extensions"), dict) else {}
    row_bpm = _catalog_bpm_from_row(row)
    if row_bpm > 0 and (authoritative or not int(out.get("bpm") or 0)):
        out["bpm"] = row_bpm
    row_groove = str(ext.get("default_groove") or row.get("groove") or "").strip()
    if row_groove and (authoritative or not str(out.get("groove") or "").strip()):
        out["groove"] = row_groove
    if ext and (authoritative or not isinstance(out.get("extensions"), dict) or not out.get("extensions")):
        out["extensions"] = dict(ext)
    if authoritative or not str(out.get("genre") or "").strip():
        genre = str(row.get("genre") or out.get("genre") or "").strip()
        if genre:
            out["genre"] = genre
    for field in ("title", "artist", "key"):
        val = str(row.get(field) or "").strip()
        if val and (authoritative or not str(out.get(field) or "").strip()):
            out[field] = val
    row_sections = _section_map_from_record(row.get("sections"))
    if row_sections and (authoritative or not _section_map_from_record(out.get("sections"))):
        out["sections"] = copy.deepcopy(row_sections)
    return out


def resolve_catalog_song_for_pick(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    authoritative_transport: bool = False,
) -> tuple[dict[str, Any], str]:
    """Return (selected_song, original_key) for a catalog pick — never a mismatched stale blob."""
    from songs.state import SELECTED_SONG_STATE_KEY

    pick_key = normalize_catalog_pick_key(
        pick_key,
        session_state=session_state,
        song_picker_catalog=song_picker_catalog,
    )
    if not _pick_key_is_catalog(pick_key):
        return {}, "C"

    catalog = song_picker_catalog or _catalog_picker_from_session(session_state)

    def _catalog_row_original() -> str:
        row = _catalog_row_for_pick(pick_key, catalog) if isinstance(catalog, dict) else None
        if not row:
            return ""
        return str(row.get("key") or "").strip()

    def _finish(selected: dict[str, Any], original_key: str) -> tuple[dict[str, Any], str]:
        # Catalog library key is the only authoritative Original Key. Snapshots /
        # selected blobs may carry a polluted "C" from legacy restore fallbacks.
        row_key = _catalog_row_original()
        if row_key:
            original_key = row_key
            selected = dict(selected)
            selected["key"] = row_key
        merged = _merge_catalog_transport_into_selected(
            selected,
            pick_key,
            catalog,
            authoritative=authoritative_transport,
        )
        if row_key:
            merged["key"] = row_key
        if not _section_map_from_record(merged.get("sections")):
            extra = catalog_chart_sections_for_pick(session_state, pick_key, selected=merged)
            if extra:
                merged["sections"] = copy.deepcopy(extra)
        return merged, (row_key or original_key)

    snap_keys = (
        (CATALOG_BEFORE_CREATIVE_KEY, CATALOG_BEFORE_CUSTOM_KEY, LAST_CATALOG_STATE_KEY)
        if authoritative_transport
        else (LAST_CATALOG_STATE_KEY, CATALOG_BEFORE_CUSTOM_KEY, CATALOG_BEFORE_CREATIVE_KEY)
    )
    for snap_key in snap_keys:
        raw = session_state.get(snap_key)
        if not isinstance(raw, dict):
            continue
        snap_pick = normalize_catalog_pick_key(
            str(raw.get("pick_key") or "").strip(),
            session_state=session_state,
            song_picker_catalog=catalog,
        )
        if snap_pick != pick_key:
            continue
        raw_sel = raw.get("selected_song")
        if isinstance(raw_sel, dict) and raw_sel:
            selected = dict(raw_sel)
            selected["pick_key"] = pick_key
            original = str(
                raw.get("original_key") or selected.get("key") or "C"
            ).strip() or "C"
            return _finish(selected, original)

    sel = session_state.get(SELECTED_SONG_STATE_KEY)
    if isinstance(sel, dict) and _pick_keys_match(
        str(sel.get("pick_key") or "").strip(), pick_key, session_state=session_state
    ):
        selected = dict(sel)
        selected["pick_key"] = pick_key
        original = str(selected.get("key") or "C").strip() or "C"
        return _finish(selected, original)

    meta = session_state.get("active_song_state")
    if isinstance(meta, dict) and _pick_keys_match(
        str(meta.get("pick_key") or "").strip(), pick_key, session_state=session_state
    ):
        raw_sel = meta.get("selected_song")
        if isinstance(raw_sel, dict) and raw_sel:
            selected = dict(raw_sel)
            selected["pick_key"] = pick_key
            original = str(
                meta.get("original_key") or selected.get("key") or "C"
            ).strip() or "C"
            return _finish(selected, original)

    if isinstance(catalog, dict):
        row = _catalog_row_for_pick(pick_key, catalog)
        if row:
            try:
                from song_catalog.catalog import parse_pick_key
            except ImportError:
                parse_pick_key = lambda _k: ("", "")  # type: ignore[assignment,misc]
            genre, label = parse_pick_key(pick_key)
            ext = row.get("extensions") if isinstance(row.get("extensions"), dict) else {}
            selected = {
                "pick_key": pick_key,
                "title": str(row.get("title") or label or "").strip(),
                "artist": str(row.get("artist") or "").strip(),
                "genre": genre or str(row.get("genre") or "").strip(),
                "label": label or str(row.get("label") or "").strip(),
                "key": str(row.get("key") or "C").strip() or "C",
                "extensions": dict(ext),
            }
            row_sections = _section_map_from_record(row.get("sections"))
            if row_sections:
                selected["sections"] = copy.deepcopy(row_sections)
            row_bpm = _catalog_bpm_from_row(row)
            if row_bpm > 0:
                selected["bpm"] = row_bpm
            row_groove = str(ext.get("default_groove") or "").strip()
            if row_groove:
                selected["groove"] = row_groove
            return _finish(selected, selected["key"])

    try:
        from song_catalog.catalog import parse_pick_key
    except ImportError:
        parse_pick_key = lambda _k: ("", "")  # type: ignore[assignment,misc]
    genre, label = parse_pick_key(pick_key)
    title = str(label or pick_key).strip() or pick_key
    return {
        "pick_key": pick_key,
        "title": title,
        "artist": "",
        "genre": genre,
        "label": label or title,
        "key": "C",
    }, "C"


def _sync_catalog_session_surface_keys(
    session: dict[str, Any],
    *,
    pick_key: str,
    selected_song: dict[str, Any],
) -> None:
    """Mirror promoted catalog song into live session title keys."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    pick_key = str(pick_key or "").strip()
    selected = dict(selected_song)
    if pick_key:
        selected["pick_key"] = pick_key
    session[SELECTED_SONG_STATE_KEY] = selected
    if pick_key:
        session[ACTIVE_CATALOG_PICK_KEY] = pick_key
    title = str(selected.get("title") or "").strip()
    if title:
        session["song"] = title
        session["active_song_title"] = title
    genre = str(selected.get("genre") or "").strip()
    if genre:
        session["active_genre"] = genre


def resolve_catalog_pick_for_backing_restore(
    session_state: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    reason: str = "",
) -> str:
    """Catalog pick when leaving custom/creative backing."""
    pick, _source = resolve_catalog_pick_for_backing_restore_with_source(
        session_state,
        song_picker_catalog=song_picker_catalog,
        reason=reason,
    )
    return pick


def resolve_catalog_pick_for_backing_restore_with_source(
    session_state: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    reason: str = "",
) -> tuple[str, str]:
    """Catalog pick + source label for restore diagnostics."""
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    try:
        from backing_source_navigation import PRACTICE_SOURCE_PICK_KEY
    except ImportError:
        PRACTICE_SOURCE_PICK_KEY = "_practice_source_pick_key"  # type: ignore[misc,assignment]

    _creative_return_reasons = {
        "creative_to_catalog",
        "switch_to_catalog_backing",
        "catalog_source_switch",
    }

    def _normalize(pk: str) -> str:
        return normalize_catalog_pick_key(
            pk,
            session_state=session_state,
            song_picker_catalog=song_picker_catalog,
        )

    def _record(source: str, pk: str) -> tuple[str, str]:
        session_state["catalog_restore_pick_source"] = source
        return _normalize(pk), source

    if str(reason or "").strip() in _creative_return_reasons:
        live = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        practice_pk = str(session_state.get(PRACTICE_SOURCE_PICK_KEY) or "").strip()
        auth_pick = ""
        try:
            from backing_source_navigation import _authoritative_catalog_pick_for_nav

            auth_pick = _authoritative_catalog_pick_for_nav(session_state)
        except ImportError:
            auth_pick = ""
        # Source-change initialize (E4/E5): live committed pick wins over
        # catalog_before_creative (Love Story snapshot after Mission on same song).
        if str(reason) == "switch_to_catalog_backing":
            for source, pk in (
                ("authoritative_nav_pick", auth_pick),
                ("active_catalog_pick_key", live),
                ("practice_source_pick", practice_pk),
            ):
                if _pick_key_is_catalog(pk):
                    return _record(source, pk)
        # Capo is player context: after refresh, a stale catalog_before_creative
        # (Country Roads) must not displace the live Love Story identity when Capo
        # Shape Mode is on. Prefer live / active_song_state first.
        capo_on = False
        try:
            from guitar_capo import CAPO_ENABLED_KEY

            capo_on = bool(session_state.get(CAPO_ENABLED_KEY))
            if not capo_on:
                meta_capo = session_state.get("active_song_state")
                if isinstance(meta_capo, dict):
                    capo_on = bool(meta_capo.get(CAPO_ENABLED_KEY))
        except ImportError:
            capo_on = False
        if capo_on:
            meta = session_state.get("active_song_state")
            meta_pick = (
                str(meta.get("pick_key") or "").strip() if isinstance(meta, dict) else ""
            )
            for source, pk in (
                ("active_catalog_pick_key", live),
                ("practice_source_pick", practice_pk),
                ("active_song_state", meta_pick),
                ("authoritative_nav_pick", auth_pick),
            ):
                if _pick_key_is_catalog(pk):
                    return _record(f"capo_live:{source}", pk)
        # Pre-Creative snapshot wins when Jam/Creative overwrote the live pick.
        # Live catalog pick wins over stale last_catalog (e.g. leftover Say).
        snap_order = (
            ("catalog_before_creative", CATALOG_BEFORE_CREATIVE_KEY),
            ("catalog_before_custom", CATALOG_BEFORE_CUSTOM_KEY),
        )
        for source, snap_key in snap_order:
            raw = session_state.get(snap_key)
            if not isinstance(raw, dict):
                continue
            pk = str(raw.get("pick_key") or "").strip()
            if _pick_key_is_catalog(pk):
                return _record(source, pk)
        if _pick_key_is_catalog(live):
            return _record("active_catalog_pick_key", live)
        if _pick_key_is_catalog(practice_pk):
            return _record("practice_source_pick", practice_pk)
        meta = session_state.get("active_song_state")
        if isinstance(meta, dict):
            pk = str(meta.get("pick_key") or "").strip()
            if _pick_key_is_catalog(pk):
                return _record("active_song_state", pk)
        raw_last = session_state.get(LAST_CATALOG_STATE_KEY)
        if isinstance(raw_last, dict):
            pk = str(raw_last.get("pick_key") or "").strip()
            if _pick_key_is_catalog(pk):
                return _record("last_catalog_state", pk)
        session_state["catalog_restore_pick_source"] = "none"
        return "", "none"

    for source, snap_key in (
        ("catalog_before_custom", CATALOG_BEFORE_CUSTOM_KEY),
        ("last_catalog_state", LAST_CATALOG_STATE_KEY),
    ):
        raw = session_state.get(snap_key)
        if not isinstance(raw, dict):
            continue
        pk = str(raw.get("pick_key") or "").strip()
        if _pick_key_is_catalog(pk):
            return _record(source, pk)
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict):
        pk = str(meta.get("pick_key") or "").strip()
        if _pick_key_is_catalog(pk):
            return _record("active_song_state", pk)
    live = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_key_is_catalog(live):
        return _record("active_catalog_pick_key", live)
    last = resolve_last_catalog_pick_key(session_state)
    if last:
        return _record("recent_catalog_fallback", last)
    session_state["catalog_restore_pick_source"] = "none"
    return "", "none"


def activate_catalog_song_for_backing(
    st: Any,
    pick_key: str = "",
    *,
    reason: str = "catalog_source_switch",
    invalidate_backing: Callable[[Any], None] | None = None,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> Any:
    """Atomically commit a catalog song and rebuild regular_song backing context."""
    from music_source_ownership import (
        rebuild_catalog_backing_from_canonical_pick,
        write_catalog_backing_restore_diag,
        write_catalog_restore_diag,
        write_key_transition_diag,
    )

    session = st.session_state
    pick_before = str(session.get("active_catalog_pick_key") or "").strip()
    pick_key = str(pick_key or "").strip()
    if not _pick_key_is_catalog(pick_key):
        pick_key, pick_source = resolve_catalog_pick_for_backing_restore_with_source(
            session,
            song_picker_catalog=song_picker_catalog,
            reason=reason,
        )
    else:
        pick_source = "explicit_argument"
    if pick_key and pick_key != pick_before:
        # A genuine song switch must not let a leftover "backing has a
        # pending local edit" flag from the PREVIOUS song survive into the
        # new one. apply_backing_defaults_for_song() treats that flag as
        # "preserve the musician's live session groove/BPM instead of the
        # new song's own default" (deliberately, for a mid-session Key
        # Cycle/override tweak) -- but the flag only clears on the next
        # successful autosave, which can lag (or never complete without
        # cloud sync configured), so a Pop song's leftover dirty flag can
        # silently make a freshly-picked Jazz standard describe itself with
        # the old Pop groove instead of its own catalog default. An
        # explicit pick here is unambiguous user intent to switch songs, so
        # start the new song's backing context clean.
        try:
            from backing_track_state import clear_backing_local_edit

            clear_backing_local_edit(session)
        except ImportError:
            pass
    before_creative = session.get(CATALOG_BEFORE_CREATIVE_KEY) if isinstance(session.get(CATALOG_BEFORE_CREATIVE_KEY), dict) else {}
    creative_key_before = str(
        session.get("display_key") or session.get("concert_key") or session.get("improv_jam_key") or ""
    ).strip()
    write_catalog_restore_diag(
        session,
        catalog_before_creative_pick=str(before_creative.get("pick_key") or "").strip(),
        catalog_restore_pick_chosen=pick_key,
        catalog_restore_pick_source=pick_source,
        creative_key_before_restore=creative_key_before,
        catalog_restore_reason=reason,
    )
    write_catalog_backing_restore_diag(
        session,
        pick_before=pick_before,
        pick_chosen=pick_key,
        action=reason,
    )
    if not pick_key:
        write_catalog_backing_restore_diag(session, ok=False, error="no_catalog_pick")
        return None
    if invalidate_backing is None:
        invalidate_backing = lambda _st: None
    selected, original_key = resolve_catalog_song_for_pick(
        session,
        pick_key,
        song_picker_catalog=song_picker_catalog,
        authoritative_transport=True,
    )
    if not selected:
        write_catalog_backing_restore_diag(session, ok=False, error="catalog_row_missing")
        return None
    catalog_original = str(original_key or selected.get("key") or "C").strip() or "C"
    # Reset Practice→Original only when canonical pick identity changes.
    # Same-pick remount / Backing→Songs must preserve sticky Practice (C#m).
    _prior_pick = ""
    try:
        meta_prior = session.get("active_song_state")
        if isinstance(meta_prior, dict):
            _prior_pick = str(meta_prior.get("pick_key") or "").strip()
        if not _prior_pick:
            _prior_pick = str(session.get("active_catalog_pick_key") or "").strip()
    except Exception:
        _prior_pick = ""
    _pick_changed = bool(not _prior_pick or _prior_pick != str(pick_key or "").strip())
    # Rule A (user, 2026-11-29): picking the same song again in a song-selection screen is a selection too.
    try:
        from songs.practice_key_state import song_selection_intent_for as _selection_intent_for

        if _selection_intent_for(session, str(pick_key or "")):
            _pick_changed = True
    except ImportError:
        pass
    reset_to_original = _pick_changed and reason in {
        "catalog_source_switch",
        "creative_to_catalog",
        "switch_to_catalog_backing",
        "catalog_pick",
        "song_pick",
        "last_catalog_restore",
        "previous_catalog_restore",
    }
    display_key = catalog_original
    if not reset_to_original:
        try:
            from songs.practice_key_state import get_practice_concert_key
            from practice_key_mode import resolve_practice_concert_key_for_song

            sticky = str(get_practice_concert_key(session, pick_key) or "").strip()
            live = str(session.get("display_key") or session.get("concert_key") or "").strip()
            display_key = resolve_practice_concert_key_for_song(
                session,
                catalog_original,
                pick_key=str(pick_key or ""),
                fallback=sticky or live or catalog_original,
            )
        except ImportError:
            display_key = str(
                session.get("display_key") or session.get("concert_key") or catalog_original
            ).strip() or catalog_original
    write_key_transition_diag(
        session,
        catalog_original_key=catalog_original,
        catalog_target_key=display_key,
        key_transition_intent=reason,
        active_transport_owner="catalog",
        last_key_writer="activate_catalog_song_for_backing",
    )
    commit_catalog_active_song(
        st,
        pick_key=pick_key,
        selected_song=selected,
        original_key=catalog_original,
        display_key=display_key,
        invalidate_backing=invalidate_backing,
        reason=reason,
    )
    # Prefer live/sticky Practice after commit (same-pick preserve path).
    practice_after = str(
        session.get("display_key") or session.get("concert_key") or display_key or catalog_original
    ).strip() or catalog_original
    ctx = rebuild_catalog_backing_from_canonical_pick(
        session,
        st_like=st,
        pick_key=pick_key,
        practice_concert_key=practice_after,
        reset_to_original=reset_to_original,
        force_bpm_reset=True,
    )
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session) or ctx
    except ImportError:
        pass
    write_catalog_restore_diag(
        session,
        catalog_restore_original_key=catalog_original,
        catalog_restore_target_key=str(session.get("display_key") or session.get("concert_key") or "").strip(),
        catalog_restore_bpm=int(getattr(ctx, "bpm", 0) or session.get("backing_track_bpm") or 0) if ctx else 0,
        display_key_after_restore=str(session.get("display_key") or "").strip(),
        concert_key_after_restore=str(session.get("concert_key") or "").strip(),
        backing_context_title_after_restore=str(getattr(ctx, "song_title", "") or "") if ctx else "",
    )
    write_catalog_backing_restore_diag(
        session,
        ok=ctx is not None,
        pick_after=str(session.get("active_catalog_pick_key") or "").strip(),
        active_song_title=str(session.get("song") or session.get("active_song_title") or "").strip(),
        backing_source=str(getattr(ctx, "source", "") or "") if ctx else "",
        backing_title=str(getattr(ctx, "song_title", "") or "") if ctx else "",
        bound_pick=str(getattr(ctx, "bound_pick_key", "") or "") if ctx else "",
        catalog_restore_pin_pick=str(session.get(CATALOG_RESTORE_PIN_KEY) or pick_key).strip(),
    )
    try:  # diagnostic: which operation changed the active song (active_song_change_ledger)
        from active_song_change_ledger import note_active_song

        note_active_song(
            session,
            "backing_activate_catalog",
            reason=reason,
            pick_source=session.get("catalog_restore_pick_source"),
        )
    except Exception:
        pass
    return ctx


def resolve_last_catalog_pick_key(session_state: dict[str, Any]) -> str:
    """Last catalog song pick for Use Catalog Song Backing — never custom."""
    try:
        from backing_source_navigation import PRACTICE_SOURCE_PICK_KEY
    except ImportError:
        PRACTICE_SOURCE_PICK_KEY = "_practice_source_pick_key"
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    candidates: list[str] = []
    for raw in (
        session_state.get(PRACTICE_SOURCE_PICK_KEY),
        (session_state.get(LAST_CATALOG_STATE_KEY) or {}).get("pick_key")
        if isinstance(session_state.get(LAST_CATALOG_STATE_KEY), dict)
        else None,
        (session_state.get(CATALOG_BEFORE_CUSTOM_KEY) or {}).get("pick_key")
        if isinstance(session_state.get(CATALOG_BEFORE_CUSTOM_KEY), dict)
        else None,
    ):
        pk = str(raw or "").strip()
        if _pick_key_is_catalog(pk):
            candidates.append(pk)
    recent = session_state.get(CATALOG_RECENT_PICK_KEYS)
    if isinstance(recent, list):
        for pk in recent:
            text = str(pk or "").strip()
            if _pick_key_is_catalog(text):
                candidates.append(text)
    live = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if _pick_key_is_catalog(live):
        candidates.append(live)
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict):
        mp = str(meta.get("pick_key") or "").strip()
        if _pick_key_is_catalog(mp):
            candidates.append(mp)
    for pk in candidates:
        return pk
    return ""


def activate_catalog_pick_for_backing(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    st_like: Any | None = None,
    invalidate_backing=None,
) -> str:
    """Promote a catalog pick into session for catalog backing — returns original key."""
    pick_key = str(pick_key or "").strip()
    if not _pick_key_is_catalog(pick_key):
        pick_key = resolve_last_catalog_pick_key(session_state)
    selected, original_key = resolve_catalog_song_for_pick(session_state, pick_key)
    if not selected:
        selected = {"pick_key": pick_key, "key": original_key}
    if invalidate_backing is None:
        invalidate_backing = lambda _st: None
    if st_like is None:
        from types import SimpleNamespace

        st_like = SimpleNamespace(session_state=session_state)
    commit_catalog_active_song(
        st_like,
        pick_key=pick_key,
        selected_song=selected,
        original_key=original_key,
        display_key=original_key,
        invalidate_backing=invalidate_backing,
        reason="catalog_source_switch",
    )
    return original_key


def ensure_custom_progression_for_backing(
    session_state: dict[str, Any],
    *,
    promote_to_global_active: bool = True,
) -> str:
    """Ensure CPL active progression exists for Custom Backing (the ACTIVE song, never the one only loaded in the editor)."""
    if not promote_to_global_active:
        return _ensure_custom_progression_for_backing(session_state, promote_to_global_active=False)
    with active_song_in_editor_slot(session_state):
        return _ensure_custom_progression_for_backing(session_state, promote_to_global_active=True)


def _ensure_custom_progression_for_backing(
    session_state: dict[str, Any],
    *,
    promote_to_global_active: bool = True,
) -> str:
    """Ensure CPL active progression exists for Custom Backing.

    When ``promote_to_global_active`` is False (SBI → Custom preview/handoff), only
    ensure CPL blob / LAST_CUSTOM material is present — do not steal Global Active.
    Refuse to clobber Composition ownership (Songs→Backing after Composition).
    """
    if composition_song_is_active(session_state) or picker_composition_mode(session_state):
        try:
            from composition_session_state import get_active_document
            from composition_songs_bridge import composition_home_key, find_composition_document

            doc = get_active_document(session_state)
            if not isinstance(doc, dict):
                from songs.state import ACTIVE_CATALOG_PICK_KEY

                doc = find_composition_document(
                    session_state,
                    str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or ""),
                )
            if isinstance(doc, dict):
                return str(composition_home_key(doc) or "C").strip() or "C"
        except ImportError:
            pass
        return str(session_state.get("display_key") or "C").strip() or "C"
    try:
        from custom_progression_lab import (
            CPL_ACTIVE_KEY,
            default_active_progression,
            ensure_original_structure,
            written_home_key,
        )
    except ImportError:
        return "C"
    active = session_state.get(CPL_ACTIVE_KEY)
    # Default My Progression shell has truthy empty original_sections — must use
    # substantive check or LAST_CUSTOM (Trial Song) never installs for SBI Custom.
    if not cpl_active_is_substantive(active):
        if session_state.get(CPL_SKIP_LAST_CUSTOM_RESTORE_KEY):
            # Intentional New song blank — do not reinstall LAST_CUSTOM for Backing.
            pass
        else:
            snap = session_state.get(LAST_CUSTOM_STATE_KEY)
            if isinstance(snap, dict) and isinstance(snap.get("active"), dict) and cpl_active_is_substantive(
                snap["active"]
            ):
                active = copy.deepcopy(snap["active"])
            elif not isinstance(active, dict):
                active = default_active_progression()
            # else keep non-substantive live shell only when LAST_CUSTOM is absent
    if not isinstance(active, dict):
        active = default_active_progression()
    active = ensure_original_structure(active)
    session_state[CPL_ACTIVE_KEY] = active
    try:
        from creative_source_ownership_contract import resolve_custom_saved_original_key

        home = str(
            resolve_custom_saved_original_key(session_state, active)
            or active.get("original_key_center")
            or "C"
        ).strip() or "C"
    except ImportError:
        home = str(written_home_key(active) or active.get("original_key_center") or "C").strip() or "C"
    if not promote_to_global_active:
        # Keep Global Catalog identity snapshotted so Songs cannot fall through to
        # an unrelated catalog default (Say) after SBI Custom preview (H5).
        try:
            from source_session_state import sync_catalog_session

            sync_catalog_session(session_state)
        except ImportError:
            pass
        try:
            snapshot_catalog_before_custom(session_state)
        except Exception:
            pass
        return home
    set_custom_source(session_state)
    name = str(active.get("name") or "My Progression").strip()
    session_state["song"] = name
    session_state["active_song_title"] = name
    pick = custom_pick_key_for(active)
    if pick:
        from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

        session_state[ACTIVE_CATALOG_PICK_KEY] = pick
        session_state[SELECTED_SONG_STATE_KEY] = {
            "pick_key": pick,
            "title": name,
            "artist": "Your progression",
            "key": home,
        }
    return home


# --- Explicit Backing source switch: Catalog / Composition -> last Custom song ------------------


def last_custom_song_for_backing_switch(session_state: dict[str, Any]) -> dict[str, Any] | None:
    """The saved Custom song an explicit "Use Custom Progression Backing" would restore.

    Only a real saved record qualifies (never invented or substituted): the last-active Custom
    memory, resolved against the saved library so title, chords, key and style come from one
    record. Returns None when there is nothing valid to restore.
    """
    snap = session_state.get(LAST_CUSTOM_STATE_KEY)
    active = snap.get("active") if isinstance(snap, dict) else None
    if not isinstance(active, dict):
        return None
    name = str(active.get("name") or "").strip()
    if not name:
        return None
    try:
        from custom_progression_lab import CPL_SAVED_KEY

        library = session_state.get(CPL_SAVED_KEY)
    except ImportError:
        return None
    if not isinstance(library, dict):
        return None
    record = None
    for key, rec in library.items():
        if not isinstance(rec, dict):
            continue
        if (active.get("id") and rec.get("id") == active.get("id")) or str(rec.get("name") or key).strip() == name:
            record = rec
            break
    if record is None:
        return None
    sections = record.get("original_sections") or record.get("sections")
    if not isinstance(sections, dict) or not any(sections.values()):
        return None
    return record


def protect_composition_before_source_switch(session_state: dict[str, Any]) -> bool:
    """Persist the active Composition to its library record before another source takes Backing.

    The document itself is never altered; this only makes sure the library copy equals the live
    one so nothing is lost. Returns True when the library copy was refreshed.
    """
    try:
        from composition_session_state import (
            COMPOSER_LIBRARY_KEY,
            get_active_document,
            save_document_to_library,
        )
    except ImportError:
        return False
    doc = get_active_document(session_state)
    if not isinstance(doc, dict) or not doc.get("id"):
        return False
    lib = session_state.get(COMPOSER_LIBRARY_KEY) or {}
    if isinstance(lib, dict) and lib.get(doc.get("id")) == doc:
        return False
    save_document_to_library(session_state, doc, reason="source_switch_protect")
    return True


def switch_backing_source_to_custom(
    st: Any,
    *,
    invalidate_backing,
    song_picker_catalog: dict | None = None,
    song_library: dict | None = None,
) -> str:
    """Explicit Catalog/Composition -> Custom switch, through the Songs Music-source path.

    Returns "switched", or "no_custom" when no valid saved Custom song exists (nothing changes).
    """
    session = st.session_state
    if last_custom_song_for_backing_switch(session) is None:
        return "no_custom"
    protect_composition_before_source_switch(session)
    # An explicit click, not widget lag: drop the post-"Use catalog" echo guards.
    for key in ("_block_stale_custom_radio_reclaim", "_force_catalog_backing_after_use_catalog",
                CATALOG_SWITCH_APPLIED_THIS_RUN_KEY, "_backing_released_specialized_context"):
        session.pop(key, None)
    session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    _assign_song_picker_source_widget(session, SONG_PICKER_SOURCE_CUSTOM, widget_safe=False)
    try:
        from backing_context import BACKING_PREF_CUSTOM, clear_backing_context, set_backing_source_preference

        clear_backing_context(session)
        set_backing_source_preference(session, BACKING_PREF_CUSTOM)
    except ImportError:
        session.pop("backing_context", None)
    on_song_picker_source_change(
        st,
        song_picker_catalog=song_picker_catalog or {},
        song_library=song_library,
        invalidate_backing=invalidate_backing,
        in_callback=True,  # the caller reruns once; avoid a second st.rerun inside
    )
    # A deliberate click that changes the active song: report it so another device can follow.
    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(session, "song_selected")
    except Exception:
        pass
    return "switched"
