"""Navigate from Backing Studio back to the source that created the current context."""

from __future__ import annotations

from typing import Any, Literal

from backing_context import (
    BACKING_CONTEXT_KEY,
    BackingContext,
    get_backing_context,
)
from music_feature_icons import FEATURE_ICONS, feature_label

CreativeReturnPage = Literal["creative", "custom", "picker", "practice", "composer"]

BACKING_OPEN_INTENT_KEY = "_backing_open_intent"
BACKING_OPEN_PROVENANCE_KEY = "_backing_open_provenance"
BACKING_PROVENANCE_CREATIVE = "creative"
BACKING_PROVENANCE_SONGS = "songs"
BACKING_PROVENANCE_COMPOSER = "composer"
BACKING_PROVENANCE_DIRECT = "direct"
BACKING_PROVENANCE_PRACTICE = "practice"
PRACTICE_LOOP_BACKING_KEY = "_practice_loop_backing"
_PRACTICE_LOOP_OWNERS = frozenset({"catalog", "custom", "composition"})
_SPECIALIZED_STEAL_SOURCES = frozenset({"mission", "song_improv", "entry_jam"})
BACKING_INTENT_RESTORE_LAST = "restore_last"
BACKING_INTENT_FROM_PRACTICE = "from_practice"
BACKING_INTENT_FROM_SONG_TO_BACKING = "from_song_or_practice_to_backing"
BACKING_INTENT_FROM_CREATIVE = "from_creative"
BACKING_INTENT_SWITCH_CATALOG = "switch_to_catalog_backing"
BACKING_INTENT_SWITCH_CUSTOM = "switch_to_custom_backing"
BACKING_INTENT_CREATIVE_TO_CATALOG = "creative_to_catalog"
KEY_TRANSITION_INTENT_KEY = "_key_transition_intent"
PRACTICE_SOURCE_DISPLAY_KEY = "_practice_source_display_key"
PRACTICE_SOURCE_PICK_KEY = "_practice_source_pick_key"
CREATIVE_RESTORE_FROM_BACKING_KEY = "_creative_restore_from_backing"

# Active-source epoch for top-level Backing restore eligibility.
# Restore last Mission/Jam/SBI Backing only while this matches the current
# catalog/custom active source identity.
BACKING_RESTORE_ANCHOR_KEY = "_backing_restore_anchor_source"
BACKING_RESTORE_EPOCH_KEY = "_backing_restore_epoch"



class _SkipDebugTrace(Exception):
    """Developer trace switched off (see backing_debug_traces)."""


def karaoke_singing_catalog_pick(session: dict[str, Any]) -> str:
    """Now Singing Catalog pick when Karaoke must own Backing on its own, else "".

    During a Voice Karaoke set Backing plays the Now Singing entry. With a
    Catalog song as Now Editing the Catalog path already does that (the context
    follows Now Editing and the entry overrides chart, sections and keys at
    their last-writer points). With a Custom progression or Composition as Now
    Editing nothing did: every ownership reclaim rebuilt the Custom context from
    the global source, so the card read "Custom progression · Perfect", nothing
    played and Next waited forever. This names that case.
    """
    try:
        import karaoke_mode as _km

        if not (_km.is_karaoke_session_active(session) and _km.is_voice_mode(session)):
            return ""
        pick = str(_km.current_session_pick_key(session) or "").strip()
    except ImportError:
        return ""
    try:
        from music_source_ownership import _raw_practice_owner
        from songs.music_source import _pick_key_is_catalog
    except ImportError:
        return ""
    if not _pick_key_is_catalog(pick):
        return ""
    if _raw_practice_owner(session) == "catalog":
        return ""
    return pick


def bind_karaoke_singing_backing(session: dict[str, Any]) -> BackingContext | None:
    """Bind Backing to the Now Singing Catalog entry without touching global state.

    Returns None when ``karaoke_singing_catalog_pick`` does not apply. Global
    identity, the sidebar Practice Key and Now Editing's own key are left alone:
    the context is built for the entry and only ``backing_context`` is written.
    """
    pick = karaoke_singing_catalog_pick(session)
    if not pick:
        return None
    import karaoke_mode as _km
    from backing_context import build_regular_song_context, set_backing_context

    entry = _km.current_session_entry(session) or {}
    entry_key = str(_km.current_session_practice_key(session) or "").strip()
    bpm = int(_km.resolve_karaoke_entry_bpm(session, entry) or 0)
    groove = str(_km.resolve_karaoke_entry_groove(session, entry) or "").strip()
    meter = str(_km.resolve_karaoke_entry_meter(session, entry) or "").strip()
    ctx = get_backing_context(session)
    if _karaoke_bound_context_current(
        ctx, source="regular_song", pick=pick, key=entry_key, bpm=bpm, groove=groove, meter=meter
    ):
        return ctx
    ctx = build_regular_song_context(session, pick_key=pick)
    # Apart from the pick, build_regular_song_context describes the global song;
    # take identity, keys and tempo from the entry and its catalog row instead.
    title = str(entry.get("title") or "").strip()
    original = ""
    try:
        from songs.music_source import (
            _catalog_picker_from_session,
            _catalog_row_for_pick,
        )

        row = _catalog_row_for_pick(pick, _catalog_picker_from_session(session) or {}) or {}
        title = title or str(row.get("title") or "").strip()
        original = str(row.get("key") or row.get("original_key") or "").strip()
    except Exception:
        pass
    if title:
        ctx.song_title = title
    if original:
        ctx.key = original
    if entry_key or original:
        ctx.concert_key = ctx.display_key = entry_key or original
    if bpm > 0:
        ctx.bpm = bpm
    if groove:
        # build_regular_song_context fell back to the live Feel widget.
        ctx.style = ""
        ctx.groove = groove
    if meter:
        ctx.meter = meter
    set_backing_context(session, ctx, trace_caller="bind_karaoke_singing_backing")
    return ctx


def _karaoke_bound_context_current(
    ctx: Any, *, source: str, pick: str, key: str, bpm: int, groove: str = "", meter: str = ""
) -> bool:
    """True only when the sealed context already is this entry's key, BPM and Feel."""
    if ctx is None:
        return False
    if str(getattr(ctx, "source", "") or "") != source:
        return False
    if str(getattr(ctx, "bound_pick_key", "") or "") != pick:
        return False
    if key and str(getattr(ctx, "concert_key", "") or "") != key:
        return False
    if bpm > 0 and int(getattr(ctx, "bpm", 0) or 0) != int(bpm):
        return False
    if groove and str(getattr(ctx, "style", "") or getattr(ctx, "groove", "") or "") != groove:
        return False
    if meter and str(getattr(ctx, "meter", "") or "") != meter:
        return False
    return True


def _karaoke_voice_singing_pick(session: dict[str, Any]) -> str:
    try:
        import karaoke_mode as _km

        if not (_km.is_karaoke_session_active(session) and _km.is_voice_mode(session)):
            return ""
        return str(_km.current_session_pick_key(session) or "").strip()
    except ImportError:
        return ""


def karaoke_owns_backing_transport(session: dict[str, Any]) -> bool:
    """True during a Voice Karaoke set whose Now Singing entry is not Now Editing.

    The Backing transport (take, BPM, groove) then belongs to Now Singing, even
    where the context still follows Now Editing with entry overrides.
    """
    singing = _karaoke_voice_singing_pick(session)
    return bool(singing) and singing != str(session.get("active_catalog_pick_key") or "").strip()


def karaoke_performance_owns_backing(session: dict[str, Any], ctx: Any | None = None) -> bool:
    """True while Backing is bound to a Now Singing entry that is not Now Editing.

    Global ownership code (sidebar Practice Key owner, source reconcile) must
    then leave Backing alone: the context describes the Karaoke cursor, not the
    global source, and reading it as the global owner projected the entry's key
    into the sidebar and invalidated the entry's freshly installed take.
    """
    singing = _karaoke_voice_singing_pick(session)
    if not singing:
        return False
    if singing == str(session.get("active_catalog_pick_key") or "").strip():
        return False
    if ctx is None:
        ctx = get_backing_context(session)
    if ctx is None:
        return False
    bound = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip()
    return bound == singing


def _composition_globally_active(session: dict[str, Any]) -> bool:
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    if pick.startswith("composition::"):
        return True
    try:
        from songs.music_source import (
            SOURCE_COMPOSITION,
            composition_song_is_active,
            explicit_music_source_choice,
            picker_composition_mode,
        )

        if (
            composition_song_is_active(session)
            or explicit_music_source_choice(session) == SOURCE_COMPOSITION
            or picker_composition_mode(session)
        ):
            return True
    except ImportError:
        pass
    return False


def karaoke_singing_composition_pick(session: dict[str, Any]) -> str:
    """Now Singing composition:: pick that must not become Now Editing.

    Empty when karaoke is off, the entry is not a Composition, or that
    Composition is already the global active source.
    """
    pick = _karaoke_voice_singing_pick(session)
    if not pick.startswith("composition::"):
        return ""
    if pick == str(session.get("active_catalog_pick_key") or "").strip():
        return ""
    return pick


def karaoke_blocks_composition_reclaim(session: dict[str, Any]) -> bool:
    """Composition ownership must not take Backing from a different Karaoke entry.

    Now Editing may stay Composition while Now Singing is Catalog, Custom, or
    another Composition. A Composition entry becoming Now Singing must not
    launch global Composition activation.
    """
    singing = _karaoke_voice_singing_pick(session)
    if not singing:
        return False
    global_pick = str(session.get("active_catalog_pick_key") or "").strip()
    if singing == global_pick:
        return False
    if singing.startswith("composition::"):
        return True
    return _composition_globally_active(session)


def karaoke_composition_owns_card(session: dict[str, Any], ctx: BackingContext | None) -> bool:
    """The Backing context really is the Now Singing Composition entry's, so an active Custom song that is only Now
    Editing must not take the card or replace the context (Issue 84). Read only; no document, no ownership."""
    pick = karaoke_singing_composition_pick(session)
    if not pick or ctx is None or str(getattr(ctx, "source", "") or "") != "composition_song":
        return False
    bound = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip()
    return bound == pick


def bind_karaoke_singing_composition_backing(session: dict[str, Any]) -> BackingContext | None:
    """Bind Backing to the Now Singing Composition without global activation.

    Chart lookup uses ``find_composition_document``. Identity, the sidebar
    Practice Key, and Now Editing are not written. Only ``backing_context`` is.
    """
    pick = karaoke_singing_composition_pick(session)
    if not pick:
        return None
    import karaoke_mode as _km

    entry_key = str(_km.current_session_practice_key(session) or "").strip()
    entry_bpm = int(_km.resolve_karaoke_entry_bpm(session) or 0)
    ctx = get_backing_context(session)
    if _karaoke_bound_context_current(
        ctx, source="composition_song", pick=pick, key=entry_key, bpm=entry_bpm
    ):
        return ctx
    try:
        from composition_songs_bridge import find_composition_document
    except ImportError:
        return None
    doc = find_composition_document(session, pick)
    if not isinstance(doc, dict):
        return None
    from backing_context import build_composition_song_context, set_backing_context

    ctx = build_composition_song_context(
        session,
        doc=doc,
        write_global_keys=False,
    )
    if entry_key:
        ctx.concert_key = ctx.display_key = entry_key
    if entry_bpm > 0:
        ctx.bpm = entry_bpm
    ctx.bound_pick_key = pick
    ctx.active_song_id = pick
    set_backing_context(session, ctx, trace_caller="bind_karaoke_singing_composition_backing")
    return ctx


def bind_karaoke_singing_custom_backing(session: dict[str, Any]) -> BackingContext | None:
    """Bind a Custom Karaoke entry while Composition is Now Editing.

    Does not activate the Custom progression or write global identity. Catalog
    Now Editing already plays Custom entries; this only stops Composition
    reclaim from owning that performance.
    """
    pick = _karaoke_voice_singing_pick(session)
    if not pick.startswith("custom::"):
        return None
    if pick == str(session.get("active_catalog_pick_key") or "").strip():
        return None
    if not _composition_globally_active(session):
        return None
    import karaoke_mode as _km

    entry_key = str(_km.current_session_practice_key(session) or "").strip()
    entry_bpm = int(_km.resolve_karaoke_entry_bpm(session) or 0)
    ctx = get_backing_context(session)
    if _karaoke_bound_context_current(
        ctx, source="custom_progression", pick=pick, key=entry_key, bpm=entry_bpm
    ):
        return ctx
    try:
        from songs.music_source import custom_original_key, custom_progression_for_pick_key
    except ImportError:
        return None
    prog = custom_progression_for_pick_key(session, pick)
    if not isinstance(prog, dict):
        return None
    from backing_context import (
        BackingContext,
        _custom_progression_sections_at_concert_key,
        set_backing_context,
    )

    home = str(custom_original_key(prog) or "C").strip() or "C"
    entry_key = str(_km.current_session_practice_key(session) or "").strip() or home
    _sections, progression = _custom_progression_sections_at_concert_key(
        session,
        concert_key=entry_key,
        active=prog,
    )
    title = str(prog.get("name") or "Custom progression").strip() or "Custom progression"
    bpm = entry_bpm
    if bpm <= 0:
        try:
            bpm = int(prog.get("bpm") or 0)
        except (TypeError, ValueError):
            bpm = 0
    if bpm <= 0:
        bpm = 100
    ctx = BackingContext(
        source="custom_progression",
        source_label="Custom progression",
        active_song_id=pick,
        song_title=title,
        key=home,
        display_key=entry_key,
        concert_key=entry_key,
        bpm=bpm,
        style=str(prog.get("progression_style") or "").strip(),
        groove=str(prog.get("groove_style") or "Auto").strip() or "Auto",
        scope=str(session.get("backing_track_scope") or "Full song"),
        loops=int(prog.get("loops") or session.get("backing_track_loops") or 2),
        progression=list(progression or []),
        progression_label=title,
        loop=True,
        custom_revision_id=str(prog.get("id") or "").strip() or None,
        bound_pick_key=pick,
    )
    set_backing_context(session, ctx, trace_caller="bind_karaoke_singing_custom_backing")
    return ctx


def bind_karaoke_performance_backing(session: dict[str, Any]) -> BackingContext | None:
    """Own Backing for the Karaoke cursor without writing Now Editing."""
    ctx = bind_karaoke_singing_backing(session)
    if ctx is not None:
        return ctx
    ctx = bind_karaoke_singing_composition_backing(session)
    if ctx is not None:
        return ctx
    return bind_karaoke_singing_custom_backing(session)


def resolve_active_source_identity_for_restore(session: dict[str, Any]) -> str:
    """Stable active base-source identity (catalog pick or custom progression).

    Always derive from the live catalog/custom pick — never prefer a stale
    ``ACTIVE_SONG_IDENTITY_KEY`` that can lag behind ``selected_song`` / sidebar
    (E4 split-brain: sidebar Country Roads, identity still Love Story).
    """
    try:
        from songs.music_source import (
            ACTIVE_SONG_IDENTITY_KEY,
            compute_active_song_identity,
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
        )

        is_custom = bool(
            cpl_session_is_active(session)
            or is_custom_progression(session)
            or custom_progression_is_active(session)
        )
        pick = str(session.get("active_catalog_pick_key") or "").strip()
        title = ""
        artist = ""
        original = ""
        sel = session.get("selected_song")
        if isinstance(sel, dict):
            sel_pick = str(sel.get("pick_key") or "").strip()
            if sel_pick and not pick:
                pick = sel_pick
            title = str(sel.get("title") or sel.get("name") or "").strip()
            artist = str(sel.get("artist") or "").strip()
            original = str(sel.get("key") or sel.get("original_key") or "").strip()
        if not pick and not is_custom:
            try:
                from active_song_state import canonical_active_song_context

                ctx = canonical_active_song_context(session)
                if isinstance(ctx, dict):
                    pick = str(ctx.get("pick_key") or "").strip()
            except ImportError:
                pass
        custom_rev = str(
            session.get("custom_progression_revision_id")
            or session.get("cpl_revision_id")
            or ""
        ).strip()
        computed = compute_active_song_identity(
            pick_key=pick,
            title=title,
            artist=artist,
            original_key=original,
            is_custom=is_custom,
            custom_revision=custom_rev,
        )
        existing = str(session.get(ACTIVE_SONG_IDENTITY_KEY) or "").strip()
        if computed and existing != computed:
            session[ACTIVE_SONG_IDENTITY_KEY] = computed
        return computed or existing
    except ImportError:
        pick = str(session.get("active_catalog_pick_key") or "").strip()
        sel = session.get("selected_song")
        if isinstance(sel, dict):
            sel_pick = str(sel.get("pick_key") or "").strip()
            if sel_pick:
                pick = sel_pick
        return f"pk::{pick}" if pick else ""


def stamp_backing_restore_anchor(session: dict[str, Any], *, anchor: str = "") -> str:
    """Record which active source owns the current Backing restore eligibility."""
    identity = str(anchor or resolve_active_source_identity_for_restore(session) or "").strip()
    if identity:
        session[BACKING_RESTORE_ANCHOR_KEY] = identity
        try:
            import time

            session[BACKING_RESTORE_EPOCH_KEY] = float(time.time())
        except Exception:
            session[BACKING_RESTORE_EPOCH_KEY] = 1
    return identity


def backing_restore_anchor(session: dict[str, Any]) -> str:
    return str(session.get(BACKING_RESTORE_ANCHOR_KEY) or "").strip()


def backing_restore_eligible(session: dict[str, Any]) -> bool:
    """True when last Backing may be restored for top-level Backing nav."""
    anchor = backing_restore_anchor(session)
    current = resolve_active_source_identity_for_restore(session)
    if not anchor or not current:
        return False
    return anchor == current


def invalidate_backing_restore_for_active_source_change(
    session: dict[str, Any],
    *,
    previous_identity: str = "",
    new_identity: str = "",
    reason: str = "active_source_change",
) -> bool:
    """Invalidate CURRENT Backing restore/play-session pointers for a new active source.

    Does not delete separately persisted library history — only clears the current
    restore eligibility so top-level Backing initializes regular Backing for the
    newly active source.

    Must prove a real identity change before expiring. Empty previous identity with
    no restore anchor is a first-commit / same-catalog hydrate (Case A Current BPM
    must survive ``restore_regular_song_backing`` / ``force_reset`` creative_to_catalog).
    """
    prev = str(previous_identity or "").strip()
    if not prev:
        prev = backing_restore_anchor(session)
    nxt = str(new_identity or "").strip()
    if not nxt:
        nxt = resolve_active_source_identity_for_restore(session)
    # No proven change → do not expire play session or clear restore pointers.
    if not prev or not nxt or prev == nxt:
        return False
    # Explicit Mission/SBI/Jam Backing visit must survive Practice Key / identity
    # churn on the same visit. Clearing handoff here is what lets Custom GA
    # reclaim Mission after a sidebar key write.
    handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    if handoff in {"mission", "song_improv", "entry_jam"} and not session.get(
        "_backing_released_specialized_context"
    ):
        try:
            from mission_pk_reclaim_trace import note_mission_pk_reclaim

            note_mission_pk_reclaim(
                session,
                writer="invalidate_restore:skipped_specialized_handoff",
                extra={
                    "reason": str(reason or ""),
                    "previous_identity": prev,
                    "new_identity": nxt,
                    "handoff": handoff,
                },
            )
        except ImportError:
            pass
        # Refresh ordinary restore anchor only — keep specialized ctx/handoff.
        if nxt:
            session[BACKING_RESTORE_ANCHOR_KEY] = nxt
        session["_backing_restore_invalidated_reason"] = f"skipped_specialized:{reason}"
        session["_backing_restore_invalidated_from"] = prev
        session["_backing_restore_invalidated_to"] = nxt
        return False
    try:
        from mission_pk_reclaim_trace import note_mission_pk_reclaim

        note_mission_pk_reclaim(
            session,
            writer="invalidate_backing_restore_for_active_source_change",
            extra={
                "reason": str(reason or ""),
                "previous_identity": prev,
                "new_identity": nxt,
            },
        )
    except ImportError:
        pass
    try:
        from backing_play_session import expire_backing_play_session

        # prev != nxt is proven above: the outgoing song's play session ends
        # without projecting its defaults onto the incoming song.
        expire_backing_play_session(session, song_changed=True)
    except ImportError:
        session.pop("_backing_play_session", None)
        session["_backing_play_session_expired"] = True
    try:
        from backing_context import clear_backing_context

        clear_backing_context(session)
    except ImportError:
        session.pop(BACKING_CONTEXT_KEY, None)
    session.pop(BACKING_RESTORE_ANCHOR_KEY, None)
    session.pop(BACKING_RESTORE_EPOCH_KEY, None)
    session.pop(BACKING_OPEN_INTENT_KEY, None)
    session.pop(BACKING_ENTRY_CLASS_KEY, None)
    session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None)
    session.pop("improv_mission_backing_handoff", None)
    session.pop("_backing_explicit_handoff_source", None)
    try:
        from music_workflow_pending_backing_handoff import PENDING_BACKING_WORKFLOW_KEY

        session.pop(PENDING_BACKING_WORKFLOW_KEY, None)
    except ImportError:
        pass
    try:
        from creative_key_sync import invalidate_creative_backing_context

        invalidate_creative_backing_context(session)
    except ImportError:
        pass
    # Explicit Songs Catalog/Custom switch outranks sealed Mission/SBI/Jam.
    session["_backing_released_specialized_context"] = True
    try:
        from backing_context import (
            BACKING_PREF_CATALOG,
            BACKING_PREF_CUSTOM,
            set_backing_source_preference,
        )
        from songs.music_source import SOURCE_CUSTOM, is_custom_progression

        if is_custom_progression(session) or str(session.get("active_music_source") or "") == SOURCE_CUSTOM:
            set_backing_source_preference(session, BACKING_PREF_CUSTOM)
        else:
            set_backing_source_preference(session, BACKING_PREF_CATALOG)
    except ImportError:
        pass
    session["_backing_restore_invalidated_reason"] = str(reason or "active_source_change")
    session["_backing_restore_invalidated_from"] = prev
    session["_backing_restore_invalidated_to"] = nxt
    return True


# Page-snapshot keys that must not clobber an explicit Return-to-Creative handoff.
# ``handle_studio_page_transition`` runs before early Creative hydrate; skipping these
# prevents stale SBI widget values from winning over entry_jam backing context.
CREATIVE_BACKING_RETURN_WIDGET_KEYS: frozenset[str] = frozenset(
    {
        "improv_entry_mode",
        "improv_intelligence_tab",
        "creative_improv_intelligence_tab",
        "creative_session",
        "_improv_tab_user_touched",
        "improv_active_mission",
        "improv_mission_pick",
        "ii_selected_chord",
        "II_SELECTED_CHORD",
        "ii_selected_section",
        "II_SELECTED_SECTION",
    }
)


def set_backing_open_intent(session: dict[str, Any], intent: str) -> None:
    session[BACKING_OPEN_INTENT_KEY] = str(intent or BACKING_INTENT_RESTORE_LAST).strip()


def set_backing_open_provenance(session: dict[str, Any], origin: str) -> None:
    """Stamp where Backing was opened from (one-shot; superseded on next open)."""
    origin_n = str(origin or "").strip().lower()
    if origin_n not in {
        BACKING_PROVENANCE_CREATIVE,
        BACKING_PROVENANCE_SONGS,
        BACKING_PROVENANCE_COMPOSER,
        BACKING_PROVENANCE_DIRECT,
        BACKING_PROVENANCE_PRACTICE,
    }:
        origin_n = BACKING_PROVENANCE_DIRECT
    session[BACKING_OPEN_PROVENANCE_KEY] = origin_n


def peek_backing_open_provenance(session: dict[str, Any]) -> str:
    return str(session.get(BACKING_OPEN_PROVENANCE_KEY) or "").strip().lower()


def clear_backing_open_provenance(session: dict[str, Any]) -> None:
    session.pop(BACKING_OPEN_PROVENANCE_KEY, None)


def consume_backing_open_provenance(session: dict[str, Any]) -> str:
    """Read and clear provenance (e.g. after Return-to-Creative is used)."""
    value = peek_backing_open_provenance(session)
    clear_backing_open_provenance(session)
    return value


def backing_opened_from_creative(session: dict[str, Any]) -> bool:
    return peek_backing_open_provenance(session) == BACKING_PROVENANCE_CREATIVE


def consume_backing_open_intent(session: dict[str, Any]) -> str:
    return str(session.pop(BACKING_OPEN_INTENT_KEY, BACKING_INTENT_RESTORE_LAST) or BACKING_INTENT_RESTORE_LAST)


def set_key_transition_intent(session: dict[str, Any], intent: str) -> None:
    session[KEY_TRANSITION_INTENT_KEY] = str(intent or "").strip()


def peek_key_transition_intent(session: dict[str, Any]) -> str:
    return str(session.get(KEY_TRANSITION_INTENT_KEY) or "").strip()


def consume_key_transition_intent(session: dict[str, Any]) -> str:
    return str(session.pop(KEY_TRANSITION_INTENT_KEY, "") or "").strip()


def _backing_intent_preserves_practice_key(intent: str) -> bool:
    return intent in {
        BACKING_INTENT_FROM_PRACTICE,
        BACKING_INTENT_FROM_SONG_TO_BACKING,
        BACKING_INTENT_RESTORE_LAST,
    }


def _handoff_preserves_practice_key(session: dict[str, Any]) -> bool:
    """Page navigation and same-source refresh preserve Practice Key; only explicit source/song switches reset."""
    transition = peek_key_transition_intent(session)
    if transition:
        if _key_transition_resets_to_original(transition):
            return False
        return _backing_intent_preserves_practice_key(transition)
    open_intent = str(session.get(BACKING_OPEN_INTENT_KEY) or "").strip()
    if open_intent:
        return _backing_intent_preserves_practice_key(open_intent)
    return True


def _backing_owner_stale_for_active_source(session: dict[str, Any]) -> bool:
    """True when persisted backing_context disagrees with the active music source."""
    try:
        from music_source_ownership import intentional_creative_backing_active

        if intentional_creative_backing_active(session):
            return False
    except ImportError:
        pass
    ctx = get_backing_context(session)
    if karaoke_blocks_composition_reclaim(session):
        singing = _karaoke_voice_singing_pick(session)
        bound = str(
            getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or ""
        ).strip() if ctx is not None else ""
        if singing and bound == singing:
            return False
    ctx_source = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    if ctx_source in {"entry_jam", "song_improv", "mission"}:
        return False
    try:
        from songs.music_source import (
            SOURCE_CATALOG,
            SOURCE_COMPOSITION,
            SOURCE_CUSTOM,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            composition_song_is_active,
            cpl_session_is_active,
            custom_progression_is_active,
            explicit_music_source_choice,
            is_custom_progression,
            picker_composition_mode,
        )
    except ImportError:
        return False

    explicit = explicit_music_source_choice(session)
    if (
        composition_song_is_active(session)
        or picker_composition_mode(session)
        or explicit == SOURCE_COMPOSITION
    ):
        return ctx_source != "composition_song"
    if (
        custom_progression_is_active(session)
        or cpl_session_is_active(session)
        or is_custom_progression(session)
        or explicit == SOURCE_CUSTOM
    ):
        return ctx_source != "custom_progression"
    if explicit == SOURCE_CATALOG or session.get(USER_CATALOG_SOURCE_CHOICE_KEY):
        return ctx_source != "regular_song"
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    if pick.startswith("composition::"):
        return ctx_source != "composition_song"
    if pick.startswith("custom::"):
        return ctx_source != "custom_progression"
    if pick and not pick.startswith("custom::") and not pick.startswith("composition::"):
        return ctx_source != "regular_song"
    return False


def restore_practice_backing_if_stale(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
) -> bool:
    """Rebuild backing_context from the active source when a stale Catalog owner survives."""
    if not _backing_owner_stale_for_active_source(session):
        return False
    set_key_transition_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
    open_backing_for_practice_source(session, st_like=st_like)
    consume_key_transition_intent(session)
    return True


def prepare_global_backing_navigation(session: dict[str, Any], *, from_page: str = "") -> None:
    """Stamp source-qualified Backing handoff before top-bar navigation."""
    if session.get(BACKING_OPEN_INTENT_KEY):
        return
    page = str(from_page or session.get("studio_page") or "").strip()
    # Plain top-bar navigation from Creative is ordinary navigation, even while
    # an SBI preview (Custom / Catalog / Composition) is on screen: it opens
    # regular Backing for the global source. Only an explicit "Open in Backing
    # Studio" creates a specialized session (it marks its own handoff entry).
    try:
        from songs.music_source import (
            songs_hub_catalog_backing_selected,
            songs_hub_composition_backing_selected,
            songs_hub_custom_backing_selected,
        )

        if songs_hub_custom_backing_selected(session):
            clear_practice_loop_backing_snapshot(session)
            session.pop("_force_composition_backing_open", None)
            session.pop("_composition_hub_backing_clicked", None)
            session.pop("_composition_hub_backing_pending", None)
            set_backing_open_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
            set_backing_open_provenance(session, BACKING_PROVENANCE_SONGS)
            return
        if songs_hub_catalog_backing_selected(session):
            clear_practice_loop_backing_snapshot(session)
            session.pop("_force_composition_backing_open", None)
            session.pop("_composition_hub_backing_clicked", None)
            session.pop("_composition_hub_backing_pending", None)
            set_backing_open_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
            set_backing_open_provenance(session, BACKING_PROVENANCE_SONGS)
            return
        if songs_hub_composition_backing_selected(session):
            clear_practice_loop_backing_snapshot(session)
            session["_force_composition_backing_open"] = True
            set_backing_open_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
            set_backing_open_provenance(session, BACKING_PROVENANCE_SONGS)
            return
    except ImportError:
        pass
    if page == "practice":
        set_backing_open_intent(session, BACKING_INTENT_FROM_PRACTICE)
    elif page == "picker":
        set_backing_open_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
        set_backing_open_provenance(session, BACKING_PROVENANCE_SONGS)
    else:
        set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)


def _key_transition_resets_to_original(intent: str) -> bool:
    return intent in {
        BACKING_INTENT_SWITCH_CATALOG,
        BACKING_INTENT_SWITCH_CUSTOM,
        BACKING_INTENT_CREATIVE_TO_CATALOG,
    }


def _backing_sections_for_practice_handoff(session: dict[str, Any]) -> dict[str, list[str]]:
    """Best-effort section map for Practice → Backing scope handoff."""
    try:
        from backing_context import get_backing_context, sections_dict_from_backing_context

        ctx = get_backing_context(session)
        if ctx is not None:
            sections = sections_dict_from_backing_context(session, ctx)
            if sections:
                return sections
    except ImportError:
        pass
    for key in ("active_song_data", "selected_song"):
        raw = session.get(key)
        if isinstance(raw, dict):
            sections = raw.get("sections")
            if isinstance(sections, dict) and sections:
                return sections
    return {}


def _practice_focus_section_names(
    session: dict[str, Any],
    sections: dict[str, list[str]],
) -> list[str]:
    """Resolve Practice section focus to concrete chart section keys."""
    multi_raw = session.get("practice_focus_sections")
    if isinstance(multi_raw, list) and multi_raw:
        resolved: list[str] = []
        try:
            from practice_studio import practice_active_section_name, practice_is_full_song
        except ImportError:
            return []
        for item in multi_raw:
            if practice_is_full_song(item):
                continue
            name = practice_active_section_name(item, sections) if sections else str(item).strip()
            if name and name not in resolved:
                resolved.append(name)
        if resolved:
            return resolved
    focus = str(session.get("practice_focus_section") or "").strip()
    try:
        from practice_studio import practice_active_section_name, practice_is_full_song
    except ImportError:
        return [focus] if focus else []
    if practice_is_full_song(focus):
        return []
    name = practice_active_section_name(focus, sections) if sections else focus
    return [name] if name else []


def queue_backing_scope_from_practice_focus(
    session: dict[str, Any],
    *,
    section_key: str | None = None,
    section_keys: list[str] | None = None,
    loops: int | None = None,
    force: bool = False,
) -> None:
    """Queue backing playback scope from Practice section focus (widget-safe)."""
    try:
        from custom_progression_lab import (
            PENDING_BACKING_LOOPS,
            PENDING_BACKING_MULTI_SECTIONS,
            PENDING_BACKING_SCOPE,
            PENDING_BACKING_SINGLE_SECTION,
        )
    except ImportError:
        return
    if session.get(PENDING_BACKING_SCOPE) and not force:
        return

    def _queue_selected(names: list[str]) -> None:
        ordered = [str(n).strip() for n in names if str(n).strip()]
        if not ordered:
            return
        session[PENDING_BACKING_SCOPE] = "Selected sections"
        session[PENDING_BACKING_MULTI_SECTIONS] = ordered
        if len(ordered) == 1:
            session[PENDING_BACKING_SINGLE_SECTION] = ordered[0]
        else:
            session.pop(PENDING_BACKING_SINGLE_SECTION, None)
        if loops is not None:
            session[PENDING_BACKING_LOOPS] = int(loops)

    if section_keys:
        _queue_selected(list(section_keys))
        return
    if section_key:
        _queue_selected([str(section_key).strip()])
        return
    sections = _backing_sections_for_practice_handoff(session)
    resolved = _practice_focus_section_names(session, sections)
    if resolved:
        _queue_selected(resolved)
        return
    focus = str(session.get("practice_focus_section") or "").strip()
    try:
        from practice_studio import practice_is_full_song
    except ImportError:
        return
    if practice_is_full_song(focus):
        session[PENDING_BACKING_SCOPE] = "Full song"
        session.pop(PENDING_BACKING_SINGLE_SECTION, None)
        session.pop(PENDING_BACKING_MULTI_SECTIONS, None)


def practice_loop_backing_snapshot(session: dict[str, Any]) -> dict[str, Any] | None:
    raw = session.get(PRACTICE_LOOP_BACKING_KEY)
    if not isinstance(raw, dict):
        return None
    owner = str(raw.get("owner") or "").strip()
    if owner not in _PRACTICE_LOOP_OWNERS:
        return None
    return raw


def practice_loop_backing_is_active(session: dict[str, Any]) -> bool:
    return practice_loop_backing_snapshot(session) is not None


def practice_loop_scope_handoff_pending(session: dict[str, Any]) -> bool:
    """A Practice "Loop <section> in Backing" handoff whose sections are queued and not yet applied to the scope
    controls: exactly the snapshot's own sections in the pending keys. A song-change fresh start must leave these
    alone -- they ARE this song's chosen sections (user, 2026-11-27)."""
    snap = practice_loop_backing_snapshot(session)
    if snap is None:
        return False
    want = [str(x).strip() for x in list(snap.get("sections") or []) if str(x).strip()]
    if not want:
        return False
    pending = session.get("_pending_backing_multi_sections")
    got = [str(x).strip() for x in list(pending or []) if str(x).strip()] if isinstance(pending, list) else []
    return str(session.get("_pending_backing_scope") or "") == "Selected sections" and got == want


def clear_practice_loop_backing_snapshot(session: dict[str, Any]) -> None:
    session.pop(PRACTICE_LOOP_BACKING_KEY, None)


def resolve_regular_practice_backing_owner(session: dict[str, Any]) -> str:
    """Catalog / Custom / Composition owner for a Practice → Backing loop click.

    Ignores leftover Mission / Jam / SBI locks. Explicit Catalog or Custom
    leave still outranks a stale composition pick.
    """
    try:
        from songs.music_source import (
            SOURCE_CATALOG,
            SOURCE_COMPOSITION,
            SOURCE_CUSTOM,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            composition_song_is_active,
            cpl_session_is_active,
            custom_progression_is_active,
            explicit_music_source_choice,
            is_custom_progression,
            picker_composition_mode,
            picker_custom_progression_mode,
        )
    except ImportError:
        return "catalog"

    explicit = explicit_music_source_choice(session)
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    meta = session.get("active_song_state")
    meta_pick = (
        str((meta or {}).get("pick_key") or "").strip() if isinstance(meta, dict) else ""
    )
    explicit_leave_composition = explicit in {SOURCE_CATALOG, SOURCE_CUSTOM} or bool(
        session.get(USER_CATALOG_SOURCE_CHOICE_KEY)
    )
    try:
        if picker_custom_progression_mode(session):
            explicit_leave_composition = True
    except Exception:
        pass
    pick_looks_composition = pick.startswith("composition::") or meta_pick.startswith(
        "composition::"
    )
    if not explicit_leave_composition and (
        explicit == SOURCE_COMPOSITION
        or pick_looks_composition
        or composition_song_is_active(session)
        or picker_composition_mode(session)
    ):
        return "composition"
    if (
        explicit == SOURCE_CUSTOM
        or picker_custom_progression_mode(session)
        or custom_progression_is_active(session)
        or cpl_session_is_active(session)
        or is_custom_progression(session)
        or pick.startswith("custom::")
        or meta_pick.startswith("custom::")
    ):
        if explicit != SOURCE_CATALOG and not session.get(USER_CATALOG_SOURCE_CHOICE_KEY):
            return "custom"
    return "catalog"


def _practice_loop_owner_ctx_source(owner: str) -> str:
    if owner == "custom":
        return "custom_progression"
    if owner == "composition":
        return "composition_song"
    return "regular_song"


def release_workflow_tempo_to_active_song(session: dict[str, Any], *, owner: str = "") -> bool:
    """A released jam / SBI / Mission takes its tempo with it; the Active Song's own tempo takes Backing's transport.

    Call once that session's Backing context has been released for the Active Song (``owner``: "catalog", "custom"
    or "composition"; derived when empty). A no-op unless the cached BPM sync ids or the play session still belong to
    a generated session. Returns True when it released something.
    """
    if not owner:
        try:
            owner = resolve_regular_practice_backing_owner(session)
        except Exception:
            owner = ""
    released = False
    # The released session's tempo goes with it. A jam stamps its own id into the cached active-song BPM sync id and
    # keeps its tempo / Feel in its Backing play session. Left behind, the song's Backing resolved to that play session
    # (an empty or jam identity matches it) and reopened at the jam's tempo and Feel (browser QA 2026-11-30: Blue Bossa
    # and a Composition at the Style Jam's 82 BPM). Both are dropped and the song's own id is derived again now --
    # Backing's pre-widget play-session sync runs before any render could derive it.
    try:
        from backing_play_session import BACKING_PLAY_SESSION_KEY, _identity_family

        _tempo_ids = ("_active_bpm_sync_id", "_backing_trace_sync_id", "_backing_page_bpm_sync_id")
        _bag = session.get(BACKING_PLAY_SESSION_KEY)
        _bag_ident = str(_bag.get("source_identity") or "") if isinstance(_bag, dict) else ""
        _jam_bag = _identity_family(_bag_ident).startswith("creative:")
        if _jam_bag or any(_identity_family(str(session.get(k) or "")).startswith("creative:") for k in _tempo_ids):
            released = True
            for k in _tempo_ids + ("_backing_catalog_default_bpm", "_backing_source_default_bpm"):
                session.pop(k, None)
            if _jam_bag:
                session.pop(BACKING_PLAY_SESSION_KEY, None)
                # The bag's Current-tempo lock: with no bag, Backing restores "the user's Current" from it.
                session.pop("_backing_current_bpm_lock", None)
            from songs.playback_defaults import resolve_active_bpm_sync_id

            _pick = str(session.get("active_catalog_pick_key") or "").strip()
            if owner == "custom":
                _cpl = session.get("cpl_active_progression")
                _cpl = _cpl if isinstance(_cpl, dict) else {}
                resolve_active_bpm_sync_id(
                    session,
                    custom_name=str(_cpl.get("name") or ""),
                    custom_revision=str(_cpl.get("id") or ""),
                    is_custom=True,
                )
            elif owner in {"catalog", "composition"} and _pick and not _pick.startswith(("custom::", "creative::")):
                # A Composition's id is its pick's, exactly as the Practice page derives it (pk::composition::<id>).
                resolve_active_bpm_sync_id(session, pick_key=_pick)
            # The jam's saved Backing record and its tempo in the shared transport keys go too: the song's Backing
            # context rebuild stamps the record with the song's owner but keeps the tempo it finds there.
            from backing_track_state import BACKING_STATE_KEY, BACKING_STATE_OWNER_FIELD

            _canon = session.get(BACKING_STATE_KEY)
            if isinstance(_canon, dict):
                _canon_owner = str(_canon.get(BACKING_STATE_OWNER_FIELD) or "").strip()
                if _canon_owner in {"entry_jam", "mission"} or _identity_family(_canon_owner).startswith("creative:"):
                    session.pop(BACKING_STATE_KEY, None)
            try:
                # The saved Backing page snapshot is the jam's page too.
                from songs.playback_defaults import invalidate_backing_page_snapshots

                invalidate_backing_page_snapshots(session)
            except ImportError:
                pass
            from song_visit_bpm import active_song_own_bpm

            _own = int(active_song_own_bpm(session) or 0)
            if _own > 0:
                session["backing_track_bpm"] = _own
                session["bpm"] = _own
                _sid = str(session.get("_active_bpm_sync_id") or "").strip()
                if _sid:
                    try:
                        from songs.playback_defaults import seed_backing_bpm_slider_before_widget

                        seed_backing_bpm_slider_before_widget(session, sync_id=_sid, bpm=_own)
                    except ImportError:
                        pass
    except ImportError:
        pass
    return released


def _release_specialized_for_practice_loop(session: dict[str, Any], *, owner: str) -> None:
    """Drop Mission / Jam / SBI so an ordinary Practice loop opens regular Backing."""
    try:
        from backing_context import clear_backing_context, get_backing_context

        ctx = get_backing_context(session)
        src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
        if src in _SPECIALIZED_STEAL_SOURCES:
            clear_backing_context(session)
        elif owner == "catalog" and src in {"custom_progression", "composition_song"}:
            clear_backing_context(session)
        elif owner == "custom" and src in {"regular_song", "composition_song"}:
            clear_backing_context(session)
        elif owner == "composition" and src in {"regular_song", "custom_progression"}:
            clear_backing_context(session)
    except ImportError:
        pass
    # The sealed owner envelope outranks the context everywhere on Backing (Practice Key widget, BPM owner). Left on a
    # jam / Mission it kept the released jam's widget -- and its key -- on the first Backing render of the Active
    # Song's handoff (user design 2026-11-30: the Practice Melody opens the Active Song's backing, not the jam).
    try:
        from backing_owner_envelope import (
            OWNER_ENTRY_JAM,
            OWNER_MISSION,
            clear_backing_owner_envelope,
            live_backing_owner,
        )

        if live_backing_owner(session) in {OWNER_ENTRY_JAM, OWNER_MISSION}:
            clear_backing_owner_envelope(session)
    except ImportError:
        pass
    release_workflow_tempo_to_active_song(session, owner=owner)
    session["_backing_released_specialized_context"] = True
    session.pop("_backing_explicit_handoff_source", None)
    try:
        session.pop(BACKING_ENTRY_CLASS_KEY, None)
        session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None)
    except NameError:
        session.pop("_backing_entry_class", None)
        session.pop("_backing_generic_catalog_entry", None)
    try:
        from music_workflow_pending_backing_handoff import clear_pending_backing_workflow_handoff

        clear_pending_backing_workflow_handoff(session)
    except ImportError:
        session.pop("_music_pending_backing_workflow_handoff", None)
        session.pop("_music_pending_backing_workflow_consume_armed_seq", None)
    last_src = str(session.get("_last_valid_backing_source") or "").strip()
    intended_src = _practice_loop_owner_ctx_source(owner)
    if last_src in _SPECIALIZED_STEAL_SOURCES or not last_src:
        session["_last_valid_backing_source"] = intended_src
    else:
        session["_last_valid_backing_source"] = intended_src


def capture_live_backing_scope_override(session: dict[str, Any]) -> None:
    """Durably record the musician's own live Backing scope choice.

    Called from the scope/section widgets' own on_change (the moment we know
    for certain this is a real user edit, not a hydrate/restore default).
    Stored *inside* the practice-loop snapshot itself -- not a plain session
    key -- because ordinary autosave (``clear_backing_local_edit``) and the
    play-session-expiry/canonicalization passes that run on every hydrate
    both clobber plain "is this dirty" flags well before the next rerun, but
    nothing else touches this snapshot's own fields. A no-op when no
    practice-loop handoff is active.
    """
    snap = practice_loop_backing_snapshot(session)
    if snap is None:
        return
    multi = [str(x).strip() for x in list(session.get("backing_track_multi_sections") or []) if str(x).strip()]
    single = str(session.get("backing_track_single_section") or "").strip()
    snap["live_scope"] = {
        "scope": str(session.get("backing_track_scope") or "").strip(),
        "single_section": single,
        "multi_sections": multi or ([single] if single else []),
        "loops": session.get("backing_track_loops"),
    }


def apply_practice_loop_backing_snapshot_scope(session: dict[str, Any]) -> None:
    """Seed Backing's scope from the Practice loop snapshot -- default only.

    This also runs from ordinary rehydrate/restore passes (e.g. a browser
    refresh while still on Backing) that re-arm the rest of the practice-
    loop identity on every rerun -- including resetting the live scope
    widgets to a blank "Full song" default first (play-session expiry,
    canonical-state rebuild), which this function exists to correct. Once
    the musician has made a live scope edit of their own (captured by
    ``capture_live_backing_scope_override`` above), that edit -- not the
    section Practice was on when the handoff began -- is what gets restored
    here. Practice's handoff only ever supplies the *initial* default;
    after that, Backing owns its own live scope.
    """
    snap = practice_loop_backing_snapshot(session)
    if snap is None:
        return
    live = snap.get("live_scope")
    if isinstance(live, dict):
        names = [str(x).strip() for x in list(live.get("multi_sections") or []) if str(x).strip()]
        if not names and live.get("single_section"):
            names = [str(live["single_section"]).strip()]
        scope = str(live.get("scope") or "").strip() or ("Selected sections" if names else "Full song")
        loops_raw = live.get("loops")
    else:
        sections = [str(x).strip() for x in list(snap.get("sections") or []) if str(x).strip()]
        section = str(snap.get("section") or "").strip()
        names = sections or ([section] if section else [])
        scope = "Selected sections" if names else "Full song"
        loops_raw = snap.get("loops")
    loops = int(loops_raw) if loops_raw is not None else None
    if scope == "Full song" or not names:
        session["backing_track_scope"] = "Full song"
        session.pop("backing_track_single_section", None)
        session.pop("backing_track_multi_sections", None)
        session["backing_quick_section"] = "Full song"
    else:
        queue_backing_scope_from_practice_focus(
            session,
            section_keys=names,
            loops=loops,
            force=True,
        )
        session["backing_track_scope"] = "Selected sections"
        session["backing_track_multi_sections"] = list(names)
        if len(names) == 1:
            session["backing_track_single_section"] = names[0]
        else:
            session.pop("backing_track_single_section", None)
        session["backing_quick_section"] = names[0] if len(names) == 1 else "Full song"
    if loops is not None:
        try:
            session["backing_track_loops"] = int(loops)
        except (TypeError, ValueError):
            pass


def apply_practice_loop_backing_transport(session: dict[str, Any]) -> None:
    """Keep Practice Key / BPM from the loop click after owner rebuild."""
    snap = practice_loop_backing_snapshot(session)
    if snap is None:
        return
    bpm_raw = snap.get("bpm")
    try:
        bpm = int(bpm_raw) if bpm_raw is not None else 0
    except (TypeError, ValueError):
        bpm = 0
    display_key = str(snap.get("display_key") or snap.get("concert_key") or "").strip()
    concert_key = str(snap.get("concert_key") or display_key).strip()
    original_key = str(snap.get("original_key") or "").strip()
    if bpm > 0:
        session["backing_track_bpm"] = bpm
        session["bpm"] = bpm
    if original_key:
        session["original_key"] = original_key
    if display_key:
        session["display_key"] = display_key
        session["concert_key"] = concert_key or display_key
        session["_pending_display_key"] = display_key
    try:
        from backing_context import get_backing_context, set_backing_context

        ctx = get_backing_context(session)
        if ctx is not None:
            if display_key:
                ctx.display_key = display_key
                ctx.concert_key = concert_key or display_key
            if original_key and str(getattr(ctx, "source", "") or "") == "custom_progression":
                ctx.key = original_key
            if bpm > 0:
                ctx.bpm = bpm
            set_backing_context(session, ctx)
    except Exception:
        pass


def begin_practice_loop_backing_handoff(
    session: dict[str, Any],
    *,
    section_key: str | None = None,
    section_keys: list[str] | None = None,
    loops: int = 4,
) -> dict[str, Any]:
    """Stamp regular Catalog/Custom/Composition Backing from a Practice loop click."""
    # A song switched since Backing last ran resets Backing's temporary settings (Full song, default repeats).
    # That fresh start belongs BEFORE this handoff, not after it: run on the Backing page it wiped the section
    # just handed over (user, 2026-11-27: Loop B1 in Backing opened on Full Song).
    try:
        from backing_play_session import follow_active_song_activation

        follow_active_song_activation(session)
    except ImportError:
        pass
    owner = resolve_regular_practice_backing_owner(session)
    # Asked before the release drops the jam's context: while a jam / SBI / Mission held Backing, the shared transport
    # keys are its tempo, never the song's (browser QA 2026-11-30: Blue Bossa's Backing opened at the Style Jam's 82).
    try:
        from song_visit_bpm import backing_tempo_is_a_workflows

        _workflow_tempo = bool(backing_tempo_is_a_workflows(session))
    except ImportError:
        _workflow_tempo = False
    _release_specialized_for_practice_loop(session, owner=owner)
    # A fresh handoff always gets its own one-shot default scope, regardless
    # of leftover "user edited Backing's scope" state from a previous visit
    # -- see apply_practice_loop_backing_snapshot_scope's docstring.
    try:
        from backing_track_state import clear_backing_local_edit

        clear_backing_local_edit(session)
    except ImportError:
        pass
    try:
        from songs.music_source import (
            SOURCE_CATALOG,
            SOURCE_COMPOSITION,
            SOURCE_CUSTOM,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            commit_explicit_music_source_choice,
        )

        if owner == "catalog":
            session[USER_CATALOG_SOURCE_CHOICE_KEY] = True
            session.pop("_force_composition_backing_open", None)
            commit_explicit_music_source_choice(
                session, SOURCE_CATALOG, clear_composition_oneshots=True
            )
        elif owner == "custom":
            session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            session.pop("_force_composition_backing_open", None)
            commit_explicit_music_source_choice(
                session, SOURCE_CUSTOM, clear_composition_oneshots=True
            )
        elif owner == "composition":
            session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            session["_force_composition_backing_open"] = True
            commit_explicit_music_source_choice(
                session, SOURCE_COMPOSITION, clear_composition_oneshots=False
            )
    except ImportError:
        pass
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    if not pick:
        meta = session.get("active_song_state")
        if isinstance(meta, dict):
            pick = str(meta.get("pick_key") or "").strip()
    display_key = str(session.get("display_key") or session.get("concert_key") or "").strip()
    concert_key = str(session.get("concert_key") or display_key).strip()
    original_key = str(session.get("original_key") or "").strip()
    if owner == "custom":
        cpl = session.get("cpl_active_progression")
        if isinstance(cpl, dict):
            original_key = str(
                cpl.get("original_key_center") or cpl.get("original_key") or original_key
            ).strip()
            if not pick:
                pick = str(cpl.get("id") or cpl.get("name") or "").strip()
    try:
        bpm = int(session.get("backing_track_bpm") or session.get("bpm") or 0)
    except (TypeError, ValueError):
        bpm = 0
    if _workflow_tempo:
        try:
            from song_visit_bpm import active_song_own_bpm

            bpm = int(active_song_own_bpm(session) or 0)
        except ImportError:
            bpm = 0
    names = [str(n).strip() for n in list(section_keys or []) if str(n).strip()]
    section = str(section_key or "").strip()
    if not names and section:
        names = [section]
    if not names:
        names = _practice_focus_section_names(session, _backing_sections_for_practice_handoff(session))
        if names:
            section = names[0]
    snap = {
        "owner": owner,
        "pick_key": pick,
        "section": section or (names[0] if names else ""),
        "sections": names,
        "loops": int(loops),
        "display_key": display_key,
        "concert_key": concert_key,
        "original_key": original_key,
        "bpm": bpm,
        "from_page": "practice",
    }
    session[PRACTICE_LOOP_BACKING_KEY] = snap
    set_backing_open_intent(session, BACKING_INTENT_FROM_PRACTICE)
    set_backing_open_provenance(session, BACKING_PROVENANCE_PRACTICE)
    queue_backing_scope_from_practice_focus(
        session,
        section_key=section or None,
        section_keys=names or None,
        loops=int(loops),
        force=True,
    )
    apply_practice_loop_backing_snapshot_scope(session)
    return snap


def snapshot_practice_source_display_key(session: dict[str, Any]) -> None:
    """Remember the active practice-song concert key before Creative backing overrides it."""
    key = str(session.get("display_key") or session.get("concert_key") or "").strip()
    if not key:
        # No key yet (a restore before the song's key is applied): remember nothing rather than a made-up C,
        # which the Backing rebuild then kept as the Practice Key (Shallow, Original G -> C; 2026-11-18).
        session.pop(PRACTICE_SOURCE_DISPLAY_KEY, None)
        session.pop(PRACTICE_SOURCE_PICK_KEY, None)
        return
    session[PRACTICE_SOURCE_DISPLAY_KEY] = key
    session[PRACTICE_SOURCE_PICK_KEY] = str(session.get("active_catalog_pick_key") or "").strip()


def _resolved_practice_display_key(session: dict[str, Any]) -> str:
    saved = str(session.get(PRACTICE_SOURCE_DISPLAY_KEY) or "").strip()
    saved_pick = str(session.get(PRACTICE_SOURCE_PICK_KEY) or "").strip()
    live_pick = str(session.get("active_catalog_pick_key") or "").strip()
    if saved and saved_pick and live_pick and saved_pick != live_pick:
        saved = ""
    if saved:
        return saved
    try:
        from active_song_state import canonical_active_song_context

        ctx = canonical_active_song_context(session)
        if isinstance(ctx, dict):
            key = str(ctx.get("display_key") or ctx.get("concert_key") or "").strip()
            if key:
                return key
    except ImportError:
        pass
    # Nothing saved: "" -- the caller falls back to the song's own Original Key. A made-up C here was kept as the
    # "Practice Key to preserve" by the Backing rebuild (Shallow, Original G, played in C -- 2026-11-18).
    return str(session.get("display_key") or session.get("concert_key") or "").strip()


def _active_song_original_key(session: dict[str, Any]) -> str:
    try:
        from songs.music_source import resolve_active_song_keys

        original, _concert, _written = resolve_active_song_keys(session, None)
        return str(original or "").strip()
    except Exception:
        return ""


def restore_practice_source_display_key(session: dict[str, Any], *, st_like: Any | None = None) -> str:
    """Practice page owns the active song key — not the last Creative backing key."""
    key = _resolved_practice_display_key(session) or _active_song_original_key(session)
    if not key:
        return ""
    try:
        from session_widget_safe import safe_assign_display_key

        safe_assign_display_key(session, key, widget_safe=True, st_like=st_like)
    except ImportError:
        session["concert_key"] = key
        session["_pending_display_key"] = key
        if st_like is not None:
            try:
                from songs.key_state import request_display_key

                request_display_key(st_like, key)
            except ImportError:
                pass
        else:
            session["display_key"] = key
    return key


def hydrate_practice_source_for_page(session: dict[str, Any], *, st_like: Any | None = None) -> None:
    """Re-apply active practice song context when entering Practice (Case A)."""
    try:
        from music_source_ownership import maybe_reset_practice_key_on_source_activation

        maybe_reset_practice_key_on_source_activation(session, st_like=st_like, surface="practice")
    except ImportError:
        pass
    try:
        from music_source_ownership import reconcile_source_ownership

        reconcile_source_ownership(session, st_like=st_like, reason="practice_hydrate")
    except ImportError:
        pass
    try:
        from backing_context import active_creative_backing_context

        if active_creative_backing_context(session) is not None:
            return
    except ImportError:
        pass
    try:
        from active_song_state import canonical_active_song_context

        canon = canonical_active_song_context(session)
        if isinstance(canon, dict):
            pick = str(session.get("active_catalog_pick_key") or canon.get("pick_key") or "").strip()
            original = str(canon.get("original_key") or canon.get("key") or "").strip()
            key = original
            if pick:
                try:
                    from songs.key_state import canonical_display_key_for_pick
                    from songs.practice_key_state import get_practice_concert_key

                    scoped = (
                        get_practice_concert_key(session, pick)
                        or canonical_display_key_for_pick(session, pick)
                    )
                    if scoped:
                        key = scoped
                except ImportError:
                    pass
            if key:
                session[PRACTICE_SOURCE_DISPLAY_KEY] = key
                session[PRACTICE_SOURCE_PICK_KEY] = pick
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, key, widget_safe=True, st_like=st_like)
                except ImportError:
                    session["display_key"] = key
                    session["concert_key"] = key
                    session["_pending_display_key"] = key
                return
    except ImportError:
        pass
    restore_practice_source_display_key(session, st_like=st_like)


def hydrate_picker_source_for_page(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
    song_picker_catalog: dict | None = None,
) -> None:
    """Rebuild stale catalog backing_context when Song Selection shows identity drift."""
    try:
        from workflow_musical_authority import (
            custom_owns_active_song_material,
            refresh_custom_improv_concert_sections,
        )

        if custom_owns_active_song_material(session):
            refresh_custom_improv_concert_sections(session)
    except ImportError:
        pass
    injected_catalog = False
    if isinstance(song_picker_catalog, dict) and song_picker_catalog:
        if not isinstance(session.get("_reconcile_song_picker_catalog"), dict):
            session["_reconcile_song_picker_catalog"] = song_picker_catalog
            injected_catalog = True
    try:
        from music_source_ownership import maybe_reset_practice_key_on_source_activation

        maybe_reset_practice_key_on_source_activation(session, st_like=st_like, surface="picker")
    except ImportError:
        pass
    try:
        from music_source_ownership import reconcile_source_ownership

        reconcile_source_ownership(session, st_like=st_like, reason="picker_hydrate")
    except ImportError:
        pass
    finally:
        if injected_catalog:
            session.pop("_reconcile_song_picker_catalog", None)


def open_backing_for_practice_source(session: dict[str, Any], *, st_like: Any | None = None) -> BackingContext | None:
    """Open Backing Studio for the current Practice catalog/custom/composition source (Case C)."""
    karaoke_ctx = bind_karaoke_performance_backing(session)
    if karaoke_ctx is not None:
        return karaoke_ctx
    snapshot_practice_source_display_key(session)
    preserve_key = _handoff_preserves_practice_key(session)
    _loop_snap = practice_loop_backing_snapshot(session)
    stamped_owner = str((_loop_snap or {}).get("owner") or "").strip()
    force_composition = False
    # An explicit Creative handoff owns the Backing session: the workflow the
    # musician launched from is the Backing owner, which is the separation
    # Mission Backing already relies on. Global source ownership is a different
    # concept and must not reclaim it -- opening Backing from Entry/Style Jam or
    # the Jam Session Generator while Composition was the global source
    # otherwise rebuilt Composition Song Backing over the jam.
    _creative_handoff = ""
    try:
        from creative_source_ownership_contract import consume_explicit_backing_handoff

        _creative_handoff = consume_explicit_backing_handoff(session)
    except ImportError:
        _creative_handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    _handoff_owns_backing = _creative_handoff in {
        "entry_jam",
        "song_improv",
        "mission",
        "custom_progression",
        "jam_session_generator",
    }
    if _handoff_owns_backing:
        # This opener exists to build Backing for the Practice *source*. When a
        # Creative workflow already owns the session it must be left exactly as
        # the handoff sealed it -- rebuilding here replaced the jam with the
        # global source's material (Composition, or the catalog fallthrough).
        try:
            from backing_context import get_backing_context as _get_ctx

            _live_ctx = _get_ctx(session)
        except ImportError:
            _live_ctx = None
        if _live_ctx is not None and str(
            getattr(_live_ctx, "source", "") or ""
        ) == _creative_handoff:
            return _live_ctx
    # Composition must win before catalog/custom fallbacks — otherwise Songs→Backing
    # after Custom→Composition steals ownership back to Custom/Catalog.
    try:
        from songs.music_source import (
            SOURCE_CATALOG,
            SOURCE_COMPOSITION,
            SOURCE_CUSTOM,
            composition_song_is_active,
            explicit_music_source_choice,
            picker_composition_mode,
        )

        force_composition = bool(session.pop("_force_composition_backing_open", None))
        if stamped_owner == "composition":
            force_composition = True
        elif stamped_owner in {"catalog", "custom"}:
            force_composition = False
        explicit = explicit_music_source_choice(session)
        pick_now = str(session.get("active_catalog_pick_key") or "").strip()
        try:
            import karaoke_mode as _km
            if _km.is_karaoke_session_active(session) and _km.is_voice_mode(session):
                _kr_pk = str(_km.current_session_pick_key(session) or "").strip()
                # composition:: is the playback cursor, not a global launch.
                # Substituting it made pick_looks_composition true and
                # ensure_composition_owns_active_song rewrote Now Editing.
                if _kr_pk and not _kr_pk.startswith("composition::"):
                    pick_now = _kr_pk
        except ImportError:
            pass
        meta = session.get("active_song_state")
        meta_pick = (
            str((meta or {}).get("pick_key") or "").strip()
            if isinstance(meta, dict)
            else ""
        )
        # active_catalog_pick_key is the committed live identity.  Consult the
        # metadata fallback only when no live pick exists; otherwise a stale
        # Composition meta stamp can veto an explicit Catalog leave.
        pick_looks_composition = (
            pick_now.startswith("composition::")
            if pick_now
            else meta_pick.startswith("composition::")
        )
        # Explicit Catalog/Custom choice outranks a stale composition pick.
        try:
            from songs.music_source import (
                USER_CATALOG_SOURCE_CHOICE_KEY,
                picker_custom_progression_mode,
            )

            explicit_leave_composition = (
                explicit in {SOURCE_CATALOG, SOURCE_CUSTOM}
                or bool(session.get(USER_CATALOG_SOURCE_CHOICE_KEY))
                or picker_custom_progression_mode(session)
            )
        except ImportError:
            explicit_leave_composition = explicit in {SOURCE_CATALOG, SOURCE_CUSTOM}
        # Live catalog pick (Shape of You etc.) must also leave Composition even
        # when a stale practice-loop stamp still says owner=composition.
        # The canonical live pick outranks stale active_song_state metadata.
        # Requiring both to agree lets an old Composition stamp reclaim Backing
        # after the user has explicitly selected a Catalog song.
        live_catalog_pick = bool(
            pick_now
            and not pick_now.startswith(("composition::", "custom::"))
        )
        if live_catalog_pick and (
            explicit == SOURCE_CATALOG
            or bool(session.get(USER_CATALOG_SOURCE_CHOICE_KEY))
            or stamped_owner in {"", "catalog"}
            or explicit_leave_composition
        ):
            explicit_leave_composition = True
        force_catalog = int(session.get("_force_catalog_backing_after_use_catalog") or 0) > 0
        # Use Catalog leave is authoritative when force is live OR USER_CATALOG is
        # paired with a live Catalog pick (not a composition:: identity).
        explicit_catalog_leave = bool(
            force_catalog
            or (
                explicit_leave_composition
                and live_catalog_pick
                and not pick_looks_composition
                and explicit != SOURCE_COMPOSITION
            )
        )
        # Live / deliberate Composition launch outranks a leftover USER_CATALOG
        # flag AND a stale practice-loop owner=custom/catalog. Otherwise Case B
        # releases Mission/Jam but fallthrough builds Composition UI without
        # replacing the specialized envelope (Journey E: sbi_custom Trial seal).
        deliberate_composition = bool(
            force_composition
            or stamped_owner == "composition"
            or explicit == SOURCE_COMPOSITION
            or pick_looks_composition
            or composition_song_is_active(session)
            or picker_composition_mode(session)
        )
        if deliberate_composition and not explicit_catalog_leave:
            explicit_leave_composition = False
            # Stale Songs Custom/Catalog loop stamp must not veto Composition.
            if stamped_owner in {"catalog", "custom"}:
                stamped_owner = ""
                try:
                    clear_practice_loop_backing_snapshot(session)
                except Exception:
                    session.pop(PRACTICE_LOOP_BACKING_KEY, None)
        elif explicit_catalog_leave:
            # R1 D: lagging Composition radio / stale practice-loop owner=composition
            # must not wipe an explicit Use Catalog leave and reclaim Composition.
            deliberate_composition = False
            force_composition = False
            if stamped_owner == "composition":
                stamped_owner = ""
                try:
                    clear_practice_loop_backing_snapshot(session)
                except Exception:
                    session.pop(PRACTICE_LOOP_BACKING_KEY, None)
        if explicit_leave_composition or stamped_owner in {"catalog", "custom"}:
            pick_looks_composition = False
            force_composition = False
            # Stale practice-loop owner=composition must not reopen Composition
            # after the user selected Catalog/Custom (Shape of You → Backing
            # previously showed Composition with Catalog's Practice Key).
            if stamped_owner == "composition" and explicit_leave_composition:
                stamped_owner = ""
                try:
                    clear_practice_loop_backing_snapshot(session)
                except Exception:
                    session.pop(PRACTICE_LOOP_BACKING_KEY, None)
        want_composition = False
        if _handoff_owns_backing:
            # The launching Creative workflow keeps Backing; fall through to the
            # specialized context rather than rebuilding Composition over it.
            deliberate_composition = False
            force_composition = False
            pick_looks_composition = False
        elif deliberate_composition or (
            not explicit_leave_composition and stamped_owner not in {"catalog", "custom"}
        ):
            want_composition = bool(
                deliberate_composition
                or force_composition
                or stamped_owner == "composition"
                or explicit == SOURCE_COMPOSITION
                or pick_looks_composition
                or composition_song_is_active(session)
                or picker_composition_mode(session)
            )
        if explicit_catalog_leave:
            want_composition = False
        if karaoke_blocks_composition_reclaim(session):
            want_composition = False
        if want_composition:
            from backing_context import (
                apply_backing_context_to_session,
                build_composition_song_context,
                set_backing_context,
            )
            from composition_songs_bridge import set_composition_source

            set_composition_source(session)
            if not composition_song_is_active(session):
                try:
                    from songs.music_source import ensure_composition_owns_active_song
                    from types import SimpleNamespace

                    st_proxy = st_like if st_like is not None else SimpleNamespace(session_state=session)
                    if not hasattr(st_proxy, "session_state"):
                        st_proxy = SimpleNamespace(session_state=session)
                    ensure_composition_owns_active_song(st_proxy, invalidate_backing=None)
                except Exception:
                    pass
            ctx = build_composition_song_context(session)
            set_backing_context(session, ctx)
            apply_backing_context_to_session(session, ctx, st_like=st_like)
            try:
                from backing_owner_envelope import OWNER_COMPOSITION, stamp_envelope_from_backing_context

                stamp_envelope_from_backing_context(
                    session,
                    ctx,
                    source_override=OWNER_COMPOSITION,
                    return_destination=OWNER_COMPOSITION,
                )
                if st_like is not None:
                    try:
                        from music_persistent_state import force_save_music_state

                        force_save_music_state(st_like, reason="composition_open_envelope")
                    except Exception:
                        pass
            except ImportError:
                pass
            return ctx
    except ImportError:
        pass
    # Explicit Mission/SBI/Jam Backing visit outranks Global Active Custom/Catalog.
    # Practice Key / BPM / style mutations must not rebuild ordinary Custom Backing.
    try:
        from backing_context import get_backing_context
        from backing_owner_envelope import (
            OWNER_CATALOG,
            OWNER_ENTRY_JAM,
            OWNER_MISSION,
            OWNER_SBI_CUSTOM,
            live_backing_owner,
        )

        handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
        env_owner = live_backing_owner(session)
        ctx_live = get_backing_context(session)
        live_src = str(getattr(ctx_live, "source", "") or "").strip() if ctx_live is not None else ""
        specialized_env = env_owner in {OWNER_MISSION, OWNER_SBI_CUSTOM, OWNER_ENTRY_JAM}
        # Do NOT include custom_progression here: CPL/Custom Open sets that handoff
        # while the envelope may still be stale catalog Perfect (Slice 4 B reclaim).
        # Fall through so activate_custom_ownership can stamp sbi_custom.
        specialized_handoff = handoff in {"mission", "song_improv", "entry_jam"}
        # Case B — deliberate Songs Catalog/Custom/Composition launch must replace
        # a leftover Mission/Jam/SBI envelope. intended_practice_owner is often
        # None while intentional_creative_backing_active (stale specialized ctx).
        intended_practice = None
        try:
            from music_source_ownership import intended_practice_owner

            intended_practice = intended_practice_owner(session)
        except ImportError:
            intended_practice = None
        try:
            from songs.music_source import (
                SOURCE_CATALOG,
                SOURCE_COMPOSITION,
                SOURCE_CUSTOM,
                USER_CATALOG_SOURCE_CHOICE_KEY,
                explicit_music_source_choice,
            )

            _ex_launch = explicit_music_source_choice(session)
            _pick_launch = str(session.get("active_catalog_pick_key") or "").strip()
            _catalog_pick_live = bool(
                _pick_launch
                and not _pick_launch.startswith(("custom::", "composition::"))
            )
            explicit_practice_open = bool(
                intended_practice in {"catalog", "custom"}
                or force_composition
                or stamped_owner in _PRACTICE_LOOP_OWNERS
                or session.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                or _ex_launch in {SOURCE_CATALOG, SOURCE_CUSTOM, SOURCE_COMPOSITION}
                or (
                    _catalog_pick_live
                    and (
                        session.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                        or _ex_launch == SOURCE_CATALOG
                        or stamped_owner == "catalog"
                    )
                )
            )
        except ImportError:
            explicit_practice_open = bool(
                intended_practice in {"catalog", "custom"}
                or force_composition
                or stamped_owner in _PRACTICE_LOOP_OWNERS
            )
        if explicit_practice_open:
            # Release specialized seal so fallthrough cannot return stale mission/jam.
            session["_backing_released_specialized_context"] = True
            if handoff in {"mission", "song_improv", "entry_jam"}:
                session.pop("_backing_explicit_handoff_source", None)
        # Stale catalog envelope + Custom GA / custom_progression ctx must never
        # short-circuit — activate_custom_ownership stamps sbi_custom.
        stale_catalog_under_custom = bool(
            env_owner == OWNER_CATALOG
            and (
                handoff == "custom_progression"
                or live_src == "custom_progression"
                or str(session.get("active_catalog_pick_key") or "").startswith("custom::")
                or str(session.get("active_music_source") or "").strip()
                in {"custom_progression", "custom"}
            )
        )
        if (
            not explicit_practice_open
            and not stale_catalog_under_custom
            and not session.get("_backing_released_specialized_context")
            and stamped_owner not in _PRACTICE_LOOP_OWNERS
            and (specialized_env or specialized_handoff)
            and (
                specialized_env
                or live_src == handoff
                or live_src in {"", handoff}
            )
        ):
            try:
                from mission_pk_reclaim_trace import note_mission_pk_reclaim

                note_mission_pk_reclaim(
                    session,
                    writer="open_backing_for_practice_source:blocked_by_explicit_handoff",
                    extra={"handoff": handoff, "live_src": live_src, "env_owner": env_owner},
                )
            except ImportError:
                pass
            return ctx_live
    except ImportError:
        try:
            from backing_context import get_backing_context

            handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
            ctx_live = get_backing_context(session)
            live_src = str(getattr(ctx_live, "source", "") or "").strip() if ctx_live is not None else ""
            if (
                not session.get("_backing_released_specialized_context")
                and stamped_owner not in _PRACTICE_LOOP_OWNERS
                and handoff in {"mission", "song_improv", "entry_jam"}
                and (live_src == handoff or live_src in {"", handoff})
            ):
                return ctx_live
        except ImportError:
            pass
    # CPL/Custom Open often leaves intended_practice_owner None (intentional
    # creative ctx) while the envelope is still stale catalog Perfect — stamp
    # sbi_custom via activate_custom_ownership (Slice 4 Journey B reclaim).
    try:
        from backing_context import get_backing_context
        from backing_owner_envelope import OWNER_CATALOG, live_backing_owner
        from music_source_ownership import activate_custom_ownership

        _handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
        _ctx = get_backing_context(session)
        _live_src = str(getattr(_ctx, "source", "") or "").strip() if _ctx is not None else ""
        if live_backing_owner(session) == OWNER_CATALOG and (
            _handoff == "custom_progression"
            or _live_src == "custom_progression"
            or str(session.get("active_catalog_pick_key") or "").startswith("custom::")
            or str(session.get("active_music_source") or "").strip()
            in {"custom_progression", "custom"}
        ):
            try:
                from songs.music_source import ensure_custom_active_song_identity

                ensure_custom_active_song_identity(session)
            except ImportError:
                pass
            return activate_custom_ownership(
                session,
                st_like=st_like,
                preserve_practice_key=preserve_key,
            )
    except ImportError:
        pass
    try:
        from music_source_ownership import (
            activate_catalog_ownership,
            activate_custom_ownership,
            intended_practice_owner,
        )

        # activate_*_ownership rebuilds GLOBAL identity from the canonical pick:
        # it writes active_catalog_pick_key, selected_song, song and
        # active_song_title via _sync_catalog_session_surface_keys. Reached from
        # a karaoke performance page it rewrites the user's global Active Song
        # to the current entry while practice_concert_key keeps the previous
        # song's value -- the measured "Perfect / G / Eb" sidebar. Karaoke owns
        # the performance only, never global ownership, so skip the activation
        # and fall through to plain BackingContext construction below.
        _kr_perf_owner = False
        try:
            import karaoke_mode as _km

            _kr_perf_owner = bool(
                _km.is_karaoke_session_active(session)
                and _km.is_voice_mode(session)
                and str(session.get("studio_page") or "").strip().lower() != "picker"
            )
        except Exception:
            _kr_perf_owner = False

        owner = intended_practice_owner(session)
        if owner == "custom" and not _kr_perf_owner:
            try:
                from songs.music_source import ensure_custom_active_song_identity

                ensure_custom_active_song_identity(session)
            except ImportError:
                pass
            return activate_custom_ownership(
                session,
                st_like=st_like,
                preserve_practice_key=preserve_key,
            )
        if owner == "catalog" and not _kr_perf_owner:
            return activate_catalog_ownership(
                session,
                st_like=st_like,
                preserve_practice_key=preserve_key,
            )
    except ImportError:
        pass
    try:
        from backing_context import (
            BACKING_PREF_CATALOG,
            BACKING_PREF_CUSTOM,
            apply_backing_context_to_session,
            build_custom_progression_context,
            get_backing_context,
            restore_regular_song_backing,
            set_backing_context,
            set_backing_source_preference,
        )
        from songs.music_source import (
            composition_song_is_active,
            cpl_session_is_active,
            ensure_custom_active_song_identity,
            is_custom_progression,
            picker_composition_mode,
        )

        # Lagging Composition radio must not reopen Composition after Catalog leave
        # (Shape of You selected + USER_CATALOG, radio still Composition for one run).
        try:
            from songs.music_source import (
                SOURCE_CATALOG,
                SOURCE_CUSTOM,
                USER_CATALOG_SOURCE_CHOICE_KEY,
                explicit_music_source_choice,
            )

            _ex = explicit_music_source_choice(session)
            _catalog_leave = bool(
                session.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                or _ex in {SOURCE_CATALOG, SOURCE_CUSTOM}
            )
            _live_pick = str(session.get("active_catalog_pick_key") or "").strip()
            _live_is_catalog = bool(
                _live_pick
                and not _live_pick.startswith(("composition::", "custom::"))
            )
        except ImportError:
            _catalog_leave = False
            _live_is_catalog = False
        if (
            not karaoke_blocks_composition_reclaim(session)
            and not _handoff_owns_backing
            and not _catalog_leave
            and not _live_is_catalog
            and (composition_song_is_active(session) or picker_composition_mode(session))
        ):
            from backing_context import build_composition_song_context
            from composition_songs_bridge import set_composition_source

            set_composition_source(session)
            ctx = build_composition_song_context(session)
            set_backing_context(session, ctx)
            apply_backing_context_to_session(session, ctx, st_like=st_like)
            # Case B fallthrough — Composition UI without envelope stamp left
            # stale Mission/Jam seals intact (Slice 4 Composition-after-Mission).
            try:
                from backing_owner_envelope import OWNER_COMPOSITION, stamp_envelope_from_backing_context

                stamp_envelope_from_backing_context(
                    session,
                    ctx,
                    source_override=OWNER_COMPOSITION,
                    return_destination=OWNER_COMPOSITION,
                )
                if st_like is not None:
                    try:
                        from music_persistent_state import force_save_music_state

                        force_save_music_state(st_like, reason="composition_fallthrough_envelope")
                    except Exception:
                        pass
            except ImportError:
                pass
            return ctx
        # Never clobber an explicit specialized session via CPL fallthrough when
        # intended_practice_owner is None (intentional Creative still active).
        # Case B: deliberate Songs practice launch already released specialized.
        existing = get_backing_context(session)
        existing_src = str(getattr(existing, "source", "") or "").strip() if existing else ""
        handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
        if (
            existing_src in {"mission", "song_improv", "entry_jam"}
            and handoff == existing_src
            and stamped_owner not in _PRACTICE_LOOP_OWNERS
            and not session.get("_backing_released_specialized_context")
        ):
            return existing

        if cpl_session_is_active(session) or is_custom_progression(session):
            ensure_custom_active_song_identity(session)
            set_backing_source_preference(session, BACKING_PREF_CUSTOM)
            ctx = build_custom_progression_context(session)
            set_backing_context(session, ctx, trace_caller="open_backing_for_practice_source:custom_fallthrough")
            apply_backing_context_to_session(session, ctx, st_like=st_like)
            try:
                from backing_owner_envelope import OWNER_SBI_CUSTOM, RETURN_CUSTOM_PAGE, stamp_envelope_from_backing_context

                stamp_envelope_from_backing_context(
                    session,
                    ctx,
                    source_override=OWNER_SBI_CUSTOM,
                    return_destination=RETURN_CUSTOM_PAGE,
                )
            except ImportError:
                pass
            return ctx
        set_backing_source_preference(session, BACKING_PREF_CATALOG)
        return restore_regular_song_backing(session, st_like=st_like)
    except ImportError:
        return None


def _ctx_is_stale_creative_for_practice(session: dict[str, Any], ctx: BackingContext | None) -> bool:
    try:
        from backing_context import ctx_is_stale_creative_for_practice

        return ctx_is_stale_creative_for_practice(session, ctx)
    except ImportError:
        return False


def _open_live_practice_backing(session: dict[str, Any], *, st_like: Any | None = None) -> None:
    try:
        from backing_context import open_live_practice_backing

        open_live_practice_backing(session, st_like=st_like)
    except ImportError:
        open_backing_for_practice_source(session, st_like=st_like)


def _creative_handoff_entry_mode(session: dict[str, Any]) -> str:
    """Authoritative Creative entry mode for Open Backing / return handoff."""
    try:
        from studio_page_state import IMPROV_ENTRY_MODES
    except ImportError:
        IMPROV_ENTRY_MODES = ("Song-Based Improvisation", "Style Jam Mode", "Jam Session Generator")  # type: ignore[misc,assignment]
    live = str(
        session.get("improv_entry_mode") or session.get("creative_improv_entry_mode") or ""
    ).strip()
    # Live Entry & Jam submode is the user selection. Leftover Style Jam blob must
    # not own a Jam Generator launch (or the reverse). Leftover SBI radio is ignored
    # here so generated Style Jam still owns Backing.
    if live in ("Style Jam Mode", "Jam Session Generator"):
        return live
    try:
        from session_widget_safe import PENDING_IMPROV_ENTRY_MODE_KEY

        pending = str(session.get(PENDING_IMPROV_ENTRY_MODE_KEY) or "").strip()
        if pending in ("Style Jam Mode", "Jam Session Generator"):
            return pending
    except ImportError:
        pending = str(session.get("_pending_improv_entry_mode") or "").strip()
        if pending in ("Style Jam Mode", "Jam Session Generator"):
            return pending
    tab = str(session.get("improv_intelligence_tab") or session.get("creative_improv_intelligence_tab") or "").strip()
    if tab == "Entry & Jam":
        try:
            from creative_session_state import get_creative_session

            sess = get_creative_session(session)
            if sess is not None:
                if sess.tool_type == "jam_session_generator":
                    return "Jam Session Generator"
                if sess.tool_type == "entry_style_jam":
                    return "Style Jam Mode"
        except ImportError:
            pass
        try:
            from music_workflow_state_store import get_active_workflow_pointer

            ptr = get_active_workflow_pointer(session)
            if ptr is not None:
                owner = str(ptr.workflow_owner or "")
                if owner == "jam_session_generator":
                    return "Jam Session Generator"
                if owner == "style_jam":
                    return "Style Jam Mode"
        except ImportError:
            pass
    if live in IMPROV_ENTRY_MODES:
        return live
    try:
        from session_widget_safe import PENDING_IMPROV_ENTRY_MODE_KEY

        pending = str(session.get(PENDING_IMPROV_ENTRY_MODE_KEY) or "").strip()
        if pending in IMPROV_ENTRY_MODES:
            return pending
    except ImportError:
        pass
    try:
        from creative_session_state import get_creative_session

        sess = get_creative_session(session)
        if sess is not None:
            if sess.tool_type == "jam_session_generator":
                return "Jam Session Generator"
            if sess.tool_type == "entry_style_jam":
                return "Style Jam Mode"
            if sess.tool_type == "song_based_improvisation":
                return "Song-Based Improvisation"
            if sess.tool_type == "mission":
                return "Song-Based Improvisation"
            entry = str(sess.entry_mode or "").strip()
            if entry in IMPROV_ENTRY_MODES:
                return entry
    except ImportError:
        pass
    return str(session.get("improv_entry_mode") or "").strip()


def resolve_open_backing_entry_mode(session: dict[str, Any]) -> str:
    """Entry mode for Open in Backing Studio.

    Live Style Jam / Jam Generator outranks a leftover SBI workflow pointer so
    Open Backing after CASE B SBI Custom cannot reopen Trial at D.
    """
    entry = _creative_handoff_entry_mode(session)
    if entry in ("Style Jam Mode", "Jam Session Generator"):
        return entry
    try:
        from music_workflow_state_store import get_active_workflow_pointer

        ptr = get_active_workflow_pointer(session)
        if ptr and str(ptr.workflow_owner or "") == "song_based_improvisation":
            return "Song-Based Improvisation"
    except ImportError:
        pass
    return entry


def open_backing_for_creative_source(session: dict[str, Any], *, st_like: Any | None = None) -> BackingContext | None:
    """Re-apply Creative backing when explicitly opening Backing Studio from Creative Lab."""
    try:
        from music_source_ownership import (
            activate_custom_ownership,
            activate_entry_jam_ownership,
            activate_mission_ownership,
            activate_sbi_ownership,
        )

        handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
        entry = _creative_handoff_entry_mode(session)
        mission_launch = bool(session.get("improv_mission_backing_handoff"))
        if not mission_launch:
            try:
                from music_workflow_mission_backing_click import peek_mission_backing_click_intent

                mission_launch = peek_mission_backing_click_intent(session) is not None
            except ImportError:
                mission_launch = False
        if handoff == "mission" or mission_launch:
            session.pop("improv_mission_backing_handoff", None)
            try:
                from mission_owner_contract import stamp_mission_backing_handoff

                stamp_mission_backing_handoff(session)
            except ImportError:
                session["_backing_explicit_handoff_source"] = "mission"
            return activate_mission_ownership(session, st_like=st_like)
        if handoff == "song_improv":
            return activate_sbi_ownership(session, st_like=st_like)
        if handoff == "entry_jam":
            return activate_entry_jam_ownership(session, st_like=st_like)
        if handoff == "custom_progression":
            return activate_custom_ownership(session, st_like=st_like)

        # Live Creative entry wins over a sealed Mission/Jam ctx. Opening SBI
        # Backing after a prior Mission visit must not resurrect Mission.
        if entry == "Song-Based Improvisation":
            session.pop("improv_mission_backing_handoff", None)
            try:
                from mission_owner_contract import clear_mission_return_eligibility

                clear_mission_return_eligibility(session)
            except ImportError:
                pass
            try:
                from studio_page_state import resolve_improv_song_source

                source = resolve_improv_song_source(session)
            except ImportError:
                source = "Active song"
            if source == "Custom progression":
                # SBI Custom Backing uses song_improv + LAST_CUSTOM preview — do not
                # promote Custom to Global Active Source (H5).
                return activate_sbi_ownership(session, st_like=st_like)
            return activate_sbi_ownership(session, st_like=st_like)
        if entry in ("Style Jam Mode", "Jam Session Generator"):
            session.pop("improv_mission_backing_handoff", None)
            try:
                from mission_owner_contract import clear_mission_return_eligibility

                clear_mission_return_eligibility(session)
            except ImportError:
                pass
            return activate_entry_jam_ownership(session, st_like=st_like)

        if session.get("improv_mission_backing_handoff"):
            session.pop("improv_mission_backing_handoff", None)
            return activate_mission_ownership(session, st_like=st_like)

        # Specialized Mission handoff may already have cleared the one-shot flag;
        # prefer existing mission context / pending / active mission_jam owner.
        try:
            ctx = get_backing_context(session)
            if ctx is not None and str(getattr(ctx, "source", "") or "") == "mission":
                return activate_mission_ownership(session, st_like=st_like)
        except Exception:
            pass
        try:
            from music_workflow_pending_backing_handoff import peek_pending_backing_workflow_handoff

            pending = peek_pending_backing_workflow_handoff(session) or {}
            if str(pending.get("backing_source") or "").strip() == "mission":
                return activate_mission_ownership(session, st_like=st_like)
        except ImportError:
            pass
        try:
            from music_workflow_state_store import get_active_workflow_pointer

            ptr = get_active_workflow_pointer(session)
            if ptr and str(ptr.workflow_owner or "") == "mission_jam":
                return activate_mission_ownership(session, st_like=st_like)
        except ImportError:
            pass
        try:
            from creative_session_state import get_creative_session

            sess = get_creative_session(session)
            if sess is not None and str(getattr(sess, "tool_type", "") or "") == "mission":
                return activate_mission_ownership(session, st_like=st_like)
        except ImportError:
            pass

        # Jam / Style Jam handoff mirrors Mission: prefer sealed ctx + workflow owner
        # over stale Song-Based Improvisation widget residue.
        try:
            ctx = get_backing_context(session)
            if ctx is not None and str(getattr(ctx, "source", "") or "") == "entry_jam":
                return activate_entry_jam_ownership(session, st_like=st_like)
        except Exception:
            pass
        try:
            from music_workflow_pending_backing_handoff import peek_pending_backing_workflow_handoff

            pending = peek_pending_backing_workflow_handoff(session) or {}
            pending_src = str(pending.get("backing_source") or "").strip()
            if pending_src in {"entry_jam", "jam", "style_jam", "jam_session_generator"}:
                return activate_entry_jam_ownership(session, st_like=st_like)
        except ImportError:
            pass
        try:
            from music_workflow_state_store import get_active_workflow_pointer

            ptr = get_active_workflow_pointer(session)
            if ptr and str(ptr.workflow_owner or "") in {"jam_session_generator", "style_jam"}:
                return activate_entry_jam_ownership(session, st_like=st_like)
        except ImportError:
            pass
        try:
            from creative_session_state import get_creative_session

            sess = get_creative_session(session)
            if sess is not None and str(getattr(sess, "tool_type", "") or "") in {
                "jam_session_generator",
                "entry_style_jam",
            }:
                return activate_entry_jam_ownership(session, st_like=st_like)
        except ImportError:
            pass

        return activate_entry_jam_ownership(session, st_like=st_like)
    except ImportError:
        pass
    try:
        from backing_context import open_backing_from_creative

        return open_backing_from_creative(session, source="entry_jam", st_like=st_like)
    except ImportError:
        return None


BACKING_GENERIC_CATALOG_ENTRY_KEY = "_backing_generic_catalog_entry"
BACKING_ENTRY_CLASS_KEY = "_backing_entry_class"
BACKING_ENTRY_GENERIC_CATALOG = "generic_catalog_navigation"
BACKING_ENTRY_SPECIALIZED_HANDOFF = "specialized_handoff"
SPECIALIZED_BACKING_SOURCES = frozenset(
    {
        "entry_jam",
        "song_improv",
        "mission",
        "custom_progression",
    }
)
#: What ordinary Backing navigation may restore. Only regular Backing of the
#: global source: a specialized session (SBI / Style Jam / Generator / Mission)
#: is opened only by its own explicit "Open in Backing Studio" and is never a
#: standing preference for the next plain Backing visit. ``custom_progression``
#: survives only while Custom is the global owner (see the check below).
LAST_SURVIVING_BACKING_SOURCES = frozenset({"regular_song", "composition_song", "custom_progression"})


def explicit_specialized_backing_handoff_pending(session: dict[str, Any]) -> bool:
    """Creative/Mission/Jam/SBI → Backing handoff in flight (not ordinary top-level Backing)."""
    if str(session.get(BACKING_ENTRY_CLASS_KEY) or "").strip() == BACKING_ENTRY_SPECIALIZED_HANDOFF:
        return True
    try:
        from music_workflow_pending_backing_handoff import PENDING_BACKING_WORKFLOW_KEY

        pending = session.get(PENDING_BACKING_WORKFLOW_KEY)
        if isinstance(pending, dict) and str(pending.get("backing_source") or "").strip():
            return True
    except ImportError:
        pass
    if session.get("improv_mission_backing_handoff"):
        return True
    return False


def _is_custom_bound_sbi_backing_ctx(ctx: Any) -> bool:
    if ctx is None:
        return False
    src = str(getattr(ctx, "source", "") or "").strip()
    if src != "song_improv":
        return False
    bound = str(getattr(ctx, "bound_pick_key", "") or "").strip()
    return bound.lower().startswith("custom") or bool(getattr(ctx, "custom_revision_id", None))


def catalog_global_active_for_regular_backing(session: dict[str, Any]) -> bool:
    """True when Global Active is a catalog song, not Custom GA."""
    try:
        from songs.music_source import (
            SOURCE_CATALOG,
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
        )

        if (
            is_custom_progression(session)
            or custom_progression_is_active(session)
            or cpl_session_is_active(session)
        ):
            return False
        pick = str(session.get("active_catalog_pick_key") or "").strip()
        if pick and not pick.startswith("custom::"):
            return True
        return str(session.get("active_music_source") or "").strip() == SOURCE_CATALOG
    except ImportError:
        pick = str(session.get("active_catalog_pick_key") or "").strip()
        return bool(pick) and not pick.startswith("custom::")


def stale_custom_sbi_overlay_blocks_catalog_backing(session: dict[str, Any]) -> bool:
    """Sealed Custom SBI play-session while Global Active is catalog (core-wf-05)."""
    if not catalog_global_active_for_regular_backing(session):
        return False
    try:
        from backing_context import get_backing_context, is_backing_context_valid

        ctx = get_backing_context(session)
        if not _is_custom_bound_sbi_backing_ctx(ctx):
            return False
        return is_backing_context_valid(session, ctx)
    except ImportError:
        return False


def _selected_catalog_pick_key(session: dict[str, Any]) -> str:
    sel = session.get("selected_song")
    if not isinstance(sel, dict):
        return ""
    return str(sel.get("pick_key") or "").strip()


def _visible_song_title(session: dict[str, Any]) -> str:
    sel = session.get("selected_song")
    if isinstance(sel, dict):
        title = str(sel.get("title") or sel.get("name") or "").strip()
        if title:
            return title
    title = str(session.get("song") or session.get("active_song_title") or "").strip()
    if title:
        return title
    try:
        from active_song_state import canonical_active_song_context

        ctx = canonical_active_song_context(session)
        if isinstance(ctx, dict):
            return str(ctx.get("title") or ctx.get("song") or "").strip()
    except ImportError:
        pass
    return ""


def _pick_label_for_title_compare(pick: str) -> str:
    raw = str(pick or "").strip()
    if "::" in raw:
        raw = raw.split("::", 1)[-1]
    if "|" in raw:
        raw = raw.split("|", 1)[0]
    return raw.strip().lower()


def _fold_title_for_pick_compare(value: str) -> str:
    raw = str(value or "").lower()
    out = []
    prev_space = False
    for ch in raw:
        if ch.isalnum():
            out.append(ch)
            prev_space = False
        elif not prev_space:
            out.append(" ")
            prev_space = True
    return "".join(out).strip()


def _title_conflicts_with_pick(title: str, pick: str) -> bool:
    label = _fold_title_for_pick_compare(_pick_label_for_title_compare(pick))
    text = _fold_title_for_pick_compare(title)
    if not label or not text or label in {"pick", "active"}:
        return False
    if label in text or text in label:
        return False
    label_tokens = {tok for tok in label.split() if tok}
    text_tokens = {tok for tok in text.split() if tok}
    if label_tokens and label_tokens <= text_tokens:
        return False
    if len(label_tokens & text_tokens) >= 2:
        return False
    return True


def _recover_pick_from_visible_title(session: dict[str, Any]) -> str:
    title = _visible_song_title(session)
    if not title:
        return ""
    sel = session.get("selected_song")
    blob = dict(sel) if isinstance(sel, dict) else {}
    blob.setdefault("title", title)
    try:
        from songs.music_source import _catalog_picker_from_session
        from songs.state import _recover_pick_key_by_title

        catalog = _catalog_picker_from_session(session)
        if isinstance(catalog, dict) and catalog:
            recovered = _recover_pick_key_by_title(blob, catalog)
            if recovered:
                return str(recovered).strip()
    except ImportError:
        pass
    try:
        from active_song_state import ACTIVE_SONG_STATE_KEY, canonical_active_song_context

        ctx = canonical_active_song_context(session)
        if isinstance(ctx, dict):
            pk = str(ctx.get("pick_key") or "").strip()
            if pk and not _title_conflicts_with_pick(title, pk):
                return pk
        meta = session.get(ACTIVE_SONG_STATE_KEY)
        if isinstance(meta, dict):
            pk = str(meta.get("pick_key") or "").strip()
            if pk and not _title_conflicts_with_pick(title, pk):
                return pk
    except ImportError:
        meta = session.get("active_song_state")
        if isinstance(meta, dict):
            pk = str(meta.get("pick_key") or "").strip()
            if pk and not _title_conflicts_with_pick(title, pk):
                return pk
    return ""


def _authoritative_catalog_pick_for_nav(session: dict[str, Any]) -> str:
    """Catalog pick for the song the sidebar is showing (not a lagged pick key).

    Returns "" on a performance page during a karaoke set. Every caller treats
    this value as authority to rewrite active_catalog_pick_key, and it is
    derived from the *visible* song. On the Backing page the visible song is the
    Now Singing entry, so returning it hands karaoke authority over global
    identity -- the mixed "Perfect / G / Eb" sidebar, where the title came from
    the entry and practice_concert_key stayed on the previous global song.
    Blocking it at this single source covers every caller at once; the Songs
    page is exempt because there the visible song IS the editing target.
    """
    try:
        import karaoke_mode as _km

        if (
            _km.is_karaoke_session_active(session)
            and _km.is_voice_mode(session)
            and str(session.get("studio_page") or "").strip().lower() != "picker"
        ):
            return ""
    except Exception:
        pass
    title = _visible_song_title(session)
    recovered = _recover_pick_from_visible_title(session)
    if recovered and not _title_conflicts_with_pick(title, recovered):
        return recovered
    sel_pick = _selected_catalog_pick_key(session)
    if sel_pick and not _title_conflicts_with_pick(title, sel_pick):
        return sel_pick
    return ""


def _catalog_picks_conflict(session: dict[str, Any], left: str, right: str) -> bool:
    a = str(left or "").strip()
    b = str(right or "").strip()
    if not a or not b:
        return False
    if a in {"pick", "active"} or b in {"pick", "active"}:
        return False
    try:
        from songs.music_source import _pick_keys_match

        return not _pick_keys_match(a, b, session_state=session)
    except ImportError:
        return a != b


def _align_live_catalog_pick_to_selected_song(session: dict[str, Any]) -> None:
    """Sidebar/selected song wins when catalog pick hydrator lagged (E4 split-brain)."""
    live = str(session.get("active_catalog_pick_key") or "").strip()
    # This reconciler assumes that a visible song differing from the live pick
    # means the pick lagged behind the user's selection. On a performance page
    # during a karaoke set that assumption is false by design: the visible song
    # is the Now Singing entry, which carries no authority over global
    # identity. Letting it run there writes the performance cursor into
    # active_catalog_pick_key while leaving practice_concert_key on the
    # previous global song -- the mixed "Perfect / G / Eb" sidebar.
    #
    # The Songs (picker) page is the opposite case: what is visible there IS
    # the editing target, so alignment is exactly right and must still happen.
    # Skipping it there would strand the Add Lyrics navigation on the old song.
    try:
        import karaoke_mode as _km

        if (
            _km.is_karaoke_session_active(session)
            and _km.is_voice_mode(session)
            and str(session.get("studio_page") or "").strip().lower() != "picker"
        ):
            return
    except Exception:
        pass
    # True Composition/Custom identity must not be rewritten from a leftover
    # Catalog selected_song.pick_key during Backing hydrate remounts (R1).
    if live.startswith(("composition::", "custom::")):
        return
    try:
        from songs.music_source import (
            composition_song_is_active,
            custom_progression_is_active,
            picker_composition_mode,
        )

        if (
            composition_song_is_active(session)
            or picker_composition_mode(session)
            or custom_progression_is_active(session)
        ):
            return
    except ImportError:
        pass
    visible = _authoritative_catalog_pick_for_nav(session)
    if visible:
        if not live or _catalog_picks_conflict(session, visible, live) or _title_conflicts_with_pick(
            _visible_song_title(session), live
        ):
            session["active_catalog_pick_key"] = visible
        return
    sel_pick = _selected_catalog_pick_key(session)
    if not sel_pick or sel_pick.lower().startswith(("custom", "composition")):
        return
    if not live or not _catalog_picks_conflict(session, sel_pick, live):
        return
    session["active_catalog_pick_key"] = sel_pick


def _backing_ctx_bound_conflicts_with_live_source(session: dict[str, Any], ctx: Any) -> bool:
    """True when sealed ctx is bound to a different catalog/custom pick than live."""
    bound = str(getattr(ctx, "bound_pick_key", "") or "").strip()
    if not bound:
        return False
    try:
        from songs.music_source import (
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
        )

        is_custom = bool(
            cpl_session_is_active(session)
            or is_custom_progression(session)
            or custom_progression_is_active(session)
        )
    except ImportError:
        is_custom = False
    if is_custom:
        return not bound.lower().startswith("custom")
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    if not pick:
        return False
    try:
        from songs.music_source import _pick_keys_match

        return not _pick_keys_match(bound, pick, session_state=session)
    except ImportError:
        return bound != pick


def last_valid_backing_session_survives_ordinary_nav(session: dict[str, Any]) -> bool:
    """True when Upload/Multitrack/Practice/etc. must restore the last Backing session.

    Ordinary top-level navigation must not destroy Mission / Style Jam / Jam Generator /
    Regular Song backing unless that session was intentionally invalidated.

    Restore is CONDITIONAL on the active base source (catalog/custom identity):
    same active source → restore; different active source → ineligible.
    """
    try:
        from backing_context import get_backing_context, is_backing_context_valid
    except ImportError:
        return False
    ctx = get_backing_context(session)
    if ctx is None:
        return False
    src = str(getattr(ctx, "source", "") or "").strip()
    if src not in LAST_SURVIVING_BACKING_SOURCES:
        return False
    if src == "custom_progression":
        # Custom Backing is regular only for a global Custom; otherwise it was a
        # Custom SBI preview handoff.
        try:
            from source_session_state import global_music_source_owner

            if global_music_source_owner(session) != "custom":
                return False
        except ImportError:
            return False
    if not is_backing_context_valid(session, ctx):
        return False
    # Split-brain: sidebar selected_song already moved (Country Roads) while
    # active_catalog_pick_key / ctx still Love Story — do not restore.
    sel_pick = _authoritative_catalog_pick_for_nav(session) or _selected_catalog_pick_key(session)
    live_pick = str(session.get("active_catalog_pick_key") or "").strip()
    bound = str(getattr(ctx, "bound_pick_key", "") or "").strip()
    visible_title = _visible_song_title(session)
    # Custom-bound specialized Backing (Custom SBI) may disagree with Global Active
    # Catalog pick — that is intentional temporary overlay, not split-brain.
    custom_bound_specialized = src in SPECIALIZED_BACKING_SOURCES and (
        bound.lower().startswith("custom")
        or bool(getattr(ctx, "custom_revision_id", None))
    )
    if custom_bound_specialized:
        if _catalog_picks_conflict(session, sel_pick, live_pick):
            return False
    elif (
        _catalog_picks_conflict(session, sel_pick, live_pick)
        or _catalog_picks_conflict(session, sel_pick, bound)
        or _title_conflicts_with_pick(visible_title, bound)
        or _title_conflicts_with_pick(visible_title, live_pick)
    ):
        return False
    # Regular catalog sessions can lose bound_pick_key after song hops; still refuse
    # when sealed song_title disagrees with the sidebar active song (Capo/PK drift).
    # Specialized Mission/Jam titles are not catalog titles — skip this gate for them.
    if src == "regular_song":
        ctx_title = str(getattr(ctx, "song_title", "") or "").strip()
        if _title_conflicts_with_pick(visible_title, ctx_title):
            return False
    # Active-source epoch gate: Clocks Mission must not restore after Love Story pick.
    if not backing_restore_eligible(session):
        # Legacy bags without an anchor: stamp from *live* active source only when
        # ctx is not bound to a conflicting catalog/custom pick (stale Say jam
        # must not become eligible just because we stamped the live custom id).
        # Custom-bound specialized overlays are allowed while catalog Global Active differs.
        if custom_bound_specialized:
            pass
        else:
            anchor = backing_restore_anchor(session)
            if not anchor:
                if _backing_ctx_bound_conflicts_with_live_source(session, ctx):
                    return False
                try:
                    current = resolve_active_source_identity_for_restore(session)
                    if current:
                        stamp_backing_restore_anchor(session, anchor=current)
                    else:
                        stamp_backing_restore_anchor(session)
                except Exception:
                    stamp_backing_restore_anchor(session)
                if not backing_restore_eligible(session):
                    return False
            else:
                return False
    try:
        from songs.music_source import (
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
        )

        # Custom-in-session must not destroy a sealed Jam/Mission/SBI session
        # (Jam generated on a custom practice source still restores). Regular
        # catalog Backing is ineligible while custom owns practice.
        if src == "regular_song" and (
            cpl_session_is_active(session)
            or is_custom_progression(session)
            or custom_progression_is_active(session)
        ):
            return False
    except ImportError:
        pass
    # Explicit Songs Custom/Catalog ownership outranks a sealed Mission/SBI overlay
    # that was never opened from this active source (H9 Custom + stale Mission).
    try:
        from music_source_ownership import _raw_practice_owner

        raw = _raw_practice_owner(session)
        if raw == "custom" and src in {"mission", "song_improv", "entry_jam"}:
            # Explicit Creative handoff outranks Custom Global Active.
            handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
            if (
                handoff == src
                and not session.get("_backing_released_specialized_context")
            ):
                pass  # survive — intentional Mission/SBI/Jam under Custom GA
            # Custom SBI is the intentional overlay when bound to custom::
            elif not custom_bound_specialized:
                return False
        if session.get("_backing_released_specialized_context") and src in {
            "mission",
            "song_improv",
            "entry_jam",
        }:
            return False
    except ImportError:
        pass
    return True


def restore_last_valid_backing_on_ordinary_nav(session: dict[str, Any], *, st_like: Any | None = None) -> bool:
    """Re-apply the last valid Backing owner after visiting an ordinary page."""
    if not last_valid_backing_session_survives_ordinary_nav(session):
        return False
    try:
        from backing_context import (
            BACKING_PREF_CATALOG,
            BACKING_PREF_CREATIVE,
            get_backing_context,
            get_backing_source_preference,
            set_backing_source_preference,
            sync_live_keys_from_backing_context,
        )
    except ImportError:
        return False
    ctx = get_backing_context(session)
    src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    if not src and get_backing_source_preference(session) == BACKING_PREF_CATALOG:
        src = "regular_song"
    if src == "regular_song":
        try:
            from backing_context import restore_regular_song_backing
            from songs.practice_key_state import (
                get_practice_concert_key,
                resolve_practice_source_pick,
                set_practice_concert_key,
            )

            pick = str(
                resolve_practice_source_pick(session)
                or session.get("active_catalog_pick_key")
                or getattr(ctx, "bound_pick_key", "")
                or ""
            ).strip()
            sticky_before = str(get_practice_concert_key(session, pick) or "").strip() if pick else ""
            live_before = str(session.get("display_key") or session.get("concert_key") or "").strip()
            sealed = str(getattr(ctx, "concert_key", "") or getattr(ctx, "display_key", "") or "").strip()
            # Prefer live sidebar when it already diverged from the sealed Backing ctx
            # (user changed Practice Key after the last Backing visit).
            if live_before and sealed and live_before != sealed:
                keep_pk = live_before
            else:
                keep_pk = sticky_before or live_before
            restore_regular_song_backing(session, st_like=st_like)
            if keep_pk and pick:
                set_practice_concert_key(session, keep_pk, pick_key=pick)
                session["display_key"] = keep_pk
                session["concert_key"] = keep_pk
                session["_pending_display_key"] = keep_pk
                try:
                    from backing_context import get_backing_context, set_backing_context

                    restored = get_backing_context(session)
                    if restored is not None and str(getattr(restored, "source", "") or "") == "regular_song":
                        restored.concert_key = keep_pk
                        restored.display_key = keep_pk
                        set_backing_context(session, restored)
                except Exception:
                    pass
                # Persist sticky Practice Key so browser refresh cannot revive Original Key. Only when this restore
                # changed it: on every Backing rerun (twice a run) the same value was written and force-saved again,
                # a third of a rerun's time (profiled 2026-12-18); the run's own autosave keeps the rest.
                _key_changed = bool(sticky_before != keep_pk or live_before != keep_pk)
                try:
                    if st_like is not None and _key_changed:
                        from songs.state import persist_music_local_state

                        persist_music_local_state(st_like)
                except Exception:
                    pass
                try:
                    if st_like is not None and _key_changed:
                        from music_persistent_state import force_save_music_state

                        force_save_music_state(st_like, reason="backing_restore_keep_practice_key")
                except Exception:
                    pass
        except Exception:
            pass
        return True
    if src in SPECIALIZED_BACKING_SOURCES:
        # Re-seal preference + live keys only. Do NOT call activate_*_ownership /
        # open_backing_from_creative here — that rebuilds from improv state and
        # wipes already-valid sealed Mission/Jam envelopes (E1/E3 restore).
        set_backing_source_preference(session, BACKING_PREF_CREATIVE)
        try:
            sync_live_keys_from_backing_context(session, st_like=st_like)
        except Exception:
            pass
        if src == "mission":
            try:
                from mission_return_destination import (
                    rehydrate_mission_return_destination_from_backing_context,
                )

                rehydrate_mission_return_destination_from_backing_context(session)
            except ImportError:
                pass
    return True


def mark_specialized_backing_handoff_entry(session: dict[str, Any]) -> None:
    """Seal explicit specialized Backing entry (consumed once on hydrate)."""
    clear_practice_loop_backing_snapshot(session)
    session[BACKING_ENTRY_CLASS_KEY] = BACKING_ENTRY_SPECIALIZED_HANDOFF
    session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None)
    # New explicit Creative → Backing handoff outranks a prior release latch.
    session.pop("_backing_released_specialized_context", None)
    stamp_backing_restore_anchor(session)
    set_backing_open_intent(session, BACKING_INTENT_FROM_CREATIVE)


def mark_generic_catalog_backing_entry(session: dict[str, Any]) -> None:
    """User opened Backing from a top-level page — not an in-flight Creative handoff."""
    try:
        from jam_generator_live_runtime_trace import append_jam_backing_handoff_trace

        append_jam_backing_handoff_trace(session, "mark_generic_catalog_backing_entry")
    except ImportError:
        pass
    session[BACKING_ENTRY_CLASS_KEY] = BACKING_ENTRY_GENERIC_CATALOG
    session[BACKING_GENERIC_CATALOG_ENTRY_KEY] = True
    set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)


def release_specialized_backing_for_generic_navigation(session: dict[str, Any], *, st_like: Any | None = None) -> None:
    """Drop stale mission/jam backing ownership when entering Backing generically."""
    try:
        from jam_generator_live_runtime_trace import append_jam_backing_handoff_trace

        append_jam_backing_handoff_trace(session, "release_specialized_backing_for_generic_navigation")
    except ImportError:
        pass
    session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None)
    try:
        from backing_context import (
            BACKING_PREF_CATALOG,
            clear_backing_context,
            get_backing_context,
            set_backing_source_preference,
        )

        ctx = get_backing_context(session)
        src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
        if src in {"entry_jam", "song_improv", "mission", "custom_progression"}:
            set_backing_source_preference(session, BACKING_PREF_CATALOG)
            # Stale specialized ctx must not survive a restore miss (song change → Catalog).
            clear_backing_context(session)
            if src != "custom_progression":
                release_workflow_tempo_to_active_song(session)
    except ImportError:
        src = ""
    session["_backing_released_specialized_context"] = True
    # Explicit leave (Return Regular / ordinary Catalog Backing) must drop the
    # Creative handoff latch. Hydrate otherwise reopens song_improv/jam/mission.
    session.pop("_backing_explicit_handoff_source", None)
    try:
        from music_workflow_pending_backing_handoff import clear_pending_backing_workflow_handoff

        clear_pending_backing_workflow_handoff(session)
    except ImportError:
        session.pop("_music_pending_backing_workflow_handoff", None)
        session.pop("_music_pending_backing_workflow_consume_armed_seq", None)
    last_src = str(session.get("_last_valid_backing_source") or "").strip()
    if last_src in {"entry_jam", "song_improv", "mission"}:
        session["_last_valid_backing_source"] = "regular_song"
    try:
        from backing_track_state import reset_backing_playback_scope_to_full_song

        reset_backing_playback_scope_to_full_song(session, source="generic_catalog_backing_entry")
    except ImportError:
        pass
    # Seal live Practice Key onto the active catalog pick before ownership reconcile
    # so opening ordinary Backing cannot treat a missing sticky slot as Original Key.
    # Do not copy a specialized Jam/Mission live token onto Catalog (H4).
    # Do not copy Composition (or another pick's) sticky onto a fresh Catalog pick.
    try:
        from songs.practice_key_state import (
            get_practice_concert_key,
            resolve_practice_source_pick,
            set_practice_concert_key,
            PRACTICE_KEY_BY_SOURCE_KEY,
        )

        pick = str(
            resolve_practice_source_pick(session)
            or session.get("active_catalog_pick_key")
            or ""
        ).strip()
        live_dk = str(session.get("display_key") or session.get("concert_key") or "").strip()
        jam_live = False
        try:
            from generated_jam_key_context import generated_jam_practice_key_tokens

            jam_live = bool(live_dk and live_dk in generated_jam_practice_key_tokens(session))
        except ImportError:
            jam_live = bool(session.get("_specialized_practice_token_leaving") == live_dk)
        foreign_sticky = False
        if live_dk and pick and not pick.startswith(("composition::", "custom::")):
            store = session.get(PRACTICE_KEY_BY_SOURCE_KEY)
            if isinstance(store, dict):
                for other_pk, other_key in store.items():
                    opk = str(other_pk or "").strip()
                    if not opk or opk == pick:
                        continue
                    if str(other_key or "").strip() == live_dk and opk.startswith(
                        ("composition::", "composition\x1f", "custom::")
                    ):
                        foreign_sticky = True
                        break
        if (
            pick
            and live_dk
            and not pick.startswith(("custom::", "composition::"))
            and not jam_live
            and not foreign_sticky
            and str(session.get("_specialized_practice_token_leaving") or "") != live_dk
        ):
            sticky = str(get_practice_concert_key(session, pick) or "").strip()
            if not sticky:
                set_practice_concert_key(session, live_dk, pick_key=pick)
    except ImportError:
        pass
    try:
        from music_source_ownership import reconcile_source_ownership

        reconcile_source_ownership(session, st_like=st_like, reason="generic_backing_entry")
    except ImportError:
        pass


#: Set by plain Backing navigation (no explicit Open in Backing Studio click),
#: consumed once by the Backing hydrate of that page entry.
PLAIN_BACKING_NAVIGATION_KEY = "_plain_backing_navigation"


def plain_backing_navigation_in_flight(session: dict[str, Any]) -> bool:
    return bool(session.get(PLAIN_BACKING_NAVIGATION_KEY))


def specialized_backing_context_is_live(session: dict[str, Any], ctx: Any = None) -> bool:
    """True when the Backing context is a specialized (non-regular) session."""
    try:
        from backing_context import BackingContext, get_backing_context
    except ImportError:
        return False
    if ctx is None:
        ctx = get_backing_context(session)
    elif isinstance(ctx, dict):
        ctx = BackingContext.from_dict(ctx)
    src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    if src not in SPECIALIZED_BACKING_SOURCES:
        return False
    if src == "custom_progression":
        try:
            from source_session_state import global_music_source_owner

            return global_music_source_owner(session) != "custom"
        except ImportError:
            return True
    return True


def release_stale_specialized_backing_for_plain_navigation(
    session: dict[str, Any], *, st_like: Any | None = None
) -> bool:
    """Plain Backing navigation (no Open in Backing Studio click) opens regular Backing.

    A specialized session -- SBI Custom / Catalog / Composition, Style Jam,
    Jam Generator, Mission -- belongs to its explicit handoff only. It is not a
    standing preference: after it, the top-bar Backing button must not reopen it,
    neither from the live context nor from the Backing page snapshot that the
    page transition re-applies. The Creative-side session (jam, preview) is left
    alone; its own Open in Backing Studio reopens it.
    """
    released = False
    # One-shot navigation intent for this page entry, consumed by the Backing
    # hydrate. The page-transition restore must not rebuild a specialized
    # session from leftover stamps (nested Custom SBI, preview source) while it
    # is set.
    session[PLAIN_BACKING_NAVIGATION_KEY] = True
    session.pop("_nested_custom_sbi_backing", None)
    session.pop("_backing_explicit_handoff_source", None)
    if specialized_backing_context_is_live(session):
        release_specialized_backing_for_generic_navigation(session, st_like=st_like)
        released = True
        # The ownership reconcile inside the release can re-stamp a handoff
        # source; plain navigation has none.
        session.pop("_backing_explicit_handoff_source", None)
        session.pop("_nested_custom_sbi_backing", None)
    store = session.get("_studio_page_snapshots")
    if isinstance(store, dict):
        snap = store.get("backing")
        if isinstance(snap, dict) and specialized_backing_context_is_live(
            session, snap.get("backing_context")
        ):
            snap.pop("backing_context", None)
            released = True
    return released


def release_specialized_backing_owner_for_creative_return(session: dict[str, Any]) -> None:
    """Release temporary specialized Backing *page* ownership after Return.

    Keeps the Style Jam / SBI / Mission *session* (generated sections, keys,
    ``backing_context`` snapshot used to restore Creative). Only drops the
    in-flight Backing handoff that would reclaim ``studio_page=backing``.
    """
    session.pop("_backing_explicit_handoff_source", None)
    if str(session.get(BACKING_ENTRY_CLASS_KEY) or "").strip() == BACKING_ENTRY_SPECIALIZED_HANDOFF:
        session.pop(BACKING_ENTRY_CLASS_KEY, None)
    try:
        from music_workflow_pending_backing_handoff import clear_pending_backing_workflow_handoff

        clear_pending_backing_workflow_handoff(session)
    except ImportError:
        session.pop("_music_pending_backing_workflow_handoff", None)
        session.pop("_music_pending_backing_workflow_consume_armed_seq", None)
    # FROM_CREATIVE is a one-shot open. Restore-last remains so an explicit later
    # Backing visit can reopen the same Style Jam session; it must not force the page.
    if str(session.get(BACKING_OPEN_INTENT_KEY) or "").strip() == BACKING_INTENT_FROM_CREATIVE:
        set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)


def release_mission_creative_page_ownership(
    session: dict[str, Any],
    *,
    reason: str = "leave_missions",
    force_entry_jam_tab: bool = False,
) -> None:
    """Explicit Entry & Jam / SBI selection outranks sealed Mission Creative ownership (H5).

    Does not change Global Active Source. Clears Mission handoff / sealed Mission
    backing so the next Open in Backing Studio can own song_improv.
    """
    _ = reason
    session.pop("improv_mission_backing_handoff", None)
    session.pop("_backing_explicit_handoff_source", None)
    try:
        from music_workflow_pending_backing_handoff import PENDING_BACKING_WORKFLOW_KEY

        session.pop(PENDING_BACKING_WORKFLOW_KEY, None)
    except ImportError:
        pass
    try:
        from backing_context import clear_backing_context, get_backing_context

        ctx = get_backing_context(session)
        if ctx is not None and str(getattr(ctx, "source", "") or "") == "mission":
            clear_backing_context(session)
    except ImportError:
        pass
    session["_backing_released_specialized_context"] = True
    try:
        from creative_session_state import get_creative_session, set_creative_session

        sess = get_creative_session(session)
        if sess is not None and str(getattr(sess, "tool_type", "") or "") == "mission":
            entry = str(session.get("improv_entry_mode") or "Song-Based Improvisation").strip()
            sess.tool_type = (
                "song_based_improvisation"
                if entry == "Song-Based Improvisation"
                else "entry_style_jam"
                if entry == "Style Jam Mode"
                else "jam_session_generator"
                if entry == "Jam Session Generator"
                else "song_based_improvisation"
            )
            sess.entry_mode = entry or "Song-Based Improvisation"
            set_creative_session(session, sess)
    except ImportError:
        pass
    if force_entry_jam_tab or reason in {"entry_mode_song_based", "test"}:
        try:
            from studio_page_state import CREATIVE_IMPROV_INTELLIGENCE_TAB_KEY

            session["improv_intelligence_tab"] = "Entry & Jam"
            session[CREATIVE_IMPROV_INTELLIGENCE_TAB_KEY] = "Entry & Jam"
        except ImportError:
            session["improv_intelligence_tab"] = "Entry & Jam"
            session["creative_improv_intelligence_tab"] = "Entry & Jam"


def initialize_active_source_backing_after_restore_miss(
    session: dict[str, Any], *, st_like: Any | None = None
) -> None:
    """After same-source restore fails, initialize regular Backing for the live active source.

    Song-change path (E2/E4/E5): Love Story Mission → Country Roads → top-level Backing must
    open Catalog Country Roads with that song's Practice Key (D), not preserve Love Story C
    and not keep a stale specialized session.

    Same Global Active Source (ordinary Songs/Practice → Backing with no prior session):
    opening Backing is NOT a new song activation — keep the current sticky Practice Key.
    """
    session["_backing_released_specialized_context"] = True
    _align_live_catalog_pick_to_selected_song(session)
    pick = str(session.get("active_catalog_pick_key") or _selected_catalog_pick_key(session) or "").strip()
    prev_pick = ""
    try:
        from songs.music_source import _LAST_ACTIVE_PICK_KEY

        prev_pick = str(session.get(_LAST_ACTIVE_PICK_KEY) or "").strip()
    except ImportError:
        prev_pick = ""
    # Same pick (or no prior pick recorded) → preserve Practice Key for this activation.
    same_active_source = bool(pick) and (not prev_pick or prev_pick == pick)
    if not same_active_source:
        try:
            from music_workflow_song_practice import reconcile_practice_key_after_active_source_change

            sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
            reconcile_practice_key_after_active_source_change(
                session,
                pick_key=pick,
                original_key=str((sel or {}).get("key") or ""),
                previous_pick_key=prev_pick,
                source="initialize_active_source_backing",
            )
        except ImportError:
            pass
        # Reset to the newly active source original/practice owner — do not preserve prior song key.
        set_key_transition_intent(session, BACKING_INTENT_SWITCH_CATALOG)
    else:
        # Ordinary Backing open for the current Global Active Source.
        try:
            from songs.practice_key_state import get_practice_concert_key, set_practice_concert_key

            live_dk = str(session.get("display_key") or session.get("concert_key") or "").strip()
            sticky = str(get_practice_concert_key(session, pick) or "").strip() if pick else ""
            if not sticky and live_dk and pick:
                set_practice_concert_key(session, live_dk, pick_key=pick)
            elif sticky:
                session["display_key"] = sticky
                session["concert_key"] = sticky
                session["_pending_display_key"] = sticky
        except ImportError:
            pass
        set_key_transition_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
    try:
        from songs.music_source import (
            composition_song_is_active,
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
            picker_composition_mode,
            SOURCE_COMPOSITION,
        )

        composition_owns = bool(
            composition_song_is_active(session)
            or picker_composition_mode(session)
            or pick.startswith("composition::")
            or str(session.get("active_music_source") or "").strip() == SOURCE_COMPOSITION
        )
        if (
            not composition_owns
            and (
                cpl_session_is_active(session)
                or is_custom_progression(session)
                or custom_progression_is_active(session)
            )
        ):
            set_key_transition_intent(session, BACKING_INTENT_SWITCH_CUSTOM)
    except ImportError:
        pass
    try:
        open_backing_for_practice_source(session, st_like=st_like)
    finally:
        consume_key_transition_intent(session)
    stamp_backing_restore_anchor(session)


def trace_backing_hydrate_phase(session: dict[str, Any], phase: str, **extra: Any) -> None:
    """Sequence-numbered trace for early-hydrate vs song-pick commit ordering (E4)."""
    seq = int(session.get("_backing_hydrate_trace_seq") or 0) + 1
    session["_backing_hydrate_trace_seq"] = seq
    ctx = get_backing_context(session)
    ctx_source = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    ctx_title = str(getattr(ctx, "song_title", "") or "").strip() if ctx is not None else ""
    ctx_bound = str(getattr(ctx, "bound_pick_key", "") or "").strip() if ctx is not None else ""
    row: dict[str, Any] = {
        "seq": seq,
        "phase": phase,
        "route": str(session.get("studio_page") or ""),
        "visible_title": _visible_song_title(session),
        "selected_pick": _selected_catalog_pick_key(session),
        "active_pick": str(session.get("active_catalog_pick_key") or ""),
        "identity": resolve_active_source_identity_for_restore(session),
        "ctx_source": ctx_source,
        "ctx_title": ctx_title,
        "ctx_bound": ctx_bound,
        "anchor": backing_restore_anchor(session),
        "restore_eligible": backing_restore_eligible(session),
        "intent": str(session.get(BACKING_OPEN_INTENT_KEY) or ""),
        "display_key": str(session.get("display_key") or session.get("concert_key") or ""),
    }
    if extra:
        row.update(extra)
    trace = session.get("_backing_hydrate_trace")
    if not isinstance(trace, list):
        trace = []
    trace.append(row)
    if len(trace) > 48:
        trace = trace[-48:]
    session["_backing_hydrate_trace"] = trace


def commit_active_catalog_source_before_backing_hydrate(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
    song_picker_catalog: dict | None = None,
    song_library: dict | None = None,
    invalidate_backing: Any | None = None,
) -> bool:
    """Commit pending/new catalog source before early Backing hydrate.

    Sidebar Active Song can already show Country Roads while ``catalog_before_creative``
    and stale BackingContext still reference Love Story. This applies pending picks,
    aligns the live catalog pick with the visible song, and invalidates stale restore
    state before ``hydrate_backing_source_for_page`` runs.
    """
    trace_backing_hydrate_phase(session, "01_pre_commit_entry")
    try:
        from songs.music_source import (
            SOURCE_COMPOSITION,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            composition_song_is_active,
            custom_progression_is_active,
            picker_composition_mode,
        )

        live_pick = str(session.get("active_catalog_pick_key") or "").strip()
        composition_owns = bool(
            composition_song_is_active(session)
            or picker_composition_mode(session)
            or live_pick.startswith("composition::")
            or str(session.get("active_music_source") or "").strip() == SOURCE_COMPOSITION
        )
        custom_owns = bool(
            custom_progression_is_active(session) and live_pick.startswith("custom::")
        )
        force_catalog = int(session.get("_force_catalog_backing_after_use_catalog") or 0) > 0
        explicit_catalog = bool(session.get(USER_CATALOG_SOURCE_CHOICE_KEY))
        # Stale USER_CATALOG must not defeat a live composition:: / Composition GA.
        # Keep a fresh explicit Use-catalog force (or clear USER_CATALOG only when
        # Composition still owns the live pick and no force seal is pending).
        if composition_owns and not force_catalog:
            explicit_catalog = False
        if (composition_owns or custom_owns) and not force_catalog and not explicit_catalog:
            trace_backing_hydrate_phase(session, "01_skip_catalog_commit_true_owner")
            return True
    except ImportError:
        pass
    if song_picker_catalog and st_like is not None:
        try:
            from songs.state import apply_pending_catalog_pick_before_widgets

            apply_pending_catalog_pick_before_widgets(
                st_like,
                song_picker_catalog,
                song_library=song_library,
                invalidate_backing=invalidate_backing or (lambda _st: None),
            )
        except ImportError:
            pass

    authoritative = _authoritative_catalog_pick_for_nav(session) or _selected_catalog_pick_key(session)
    live = str(session.get("active_catalog_pick_key") or "").strip()
    # Blocking the nav-authority source alone is not enough here: this falls
    # back to _selected_catalog_pick_key, so a selected_song that has drifted
    # onto the performance entry still gets promoted into global identity, and
    # practice_concert_key is left on the previous song. Backing hydrate binds
    # the karaoke entry through auth_pick below; it has no business repointing
    # the user's global selection, so suppress the promotion entirely here.
    _kr_owns_performance = False
    try:
        import karaoke_mode as _km

        _kr_owns_performance = bool(
            _km.is_karaoke_session_active(session)
            and _km.is_voice_mode(session)
            and str(session.get("studio_page") or "").strip().lower() != "picker"
        )
    except Exception:
        _kr_owns_performance = False
    if authoritative and not _kr_owns_performance and (
        not live or _catalog_picks_conflict(session, authoritative, live)
    ):
        session["active_catalog_pick_key"] = authoritative
        if isinstance(song_picker_catalog, dict) and song_picker_catalog:
            try:
                from songs.state import sync_catalog_pick_identity

                sync_catalog_pick_identity(session, authoritative, song_picker_catalog)
            except ImportError:
                pass

    ctx = get_backing_context(session)
    auth_pick = str(session.get("active_catalog_pick_key") or authoritative or "").strip()
    karaoke_singing = False
    try:
        import karaoke_mode as _km
        if _km.is_karaoke_session_active(session) and _km.is_voice_mode(session):
            _kr_pk = _km.current_session_pick_key(session)
            if _kr_pk:
                auth_pick = _kr_pk
                karaoke_singing = True
    except ImportError:
        pass
    if ctx is not None and auth_pick:
        bound = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip()
        title = _visible_song_title(session)
        stale_ctx = bool(
            bound
            and (
                _catalog_picks_conflict(session, auth_pick, bound)
                or _title_conflicts_with_pick(title, bound)
            )
        )
        # Custom SBI / Mission / Jam Backing legitimately bind a specialized
        # identity while Global Active stays a catalog pick (P6). That mismatch
        # is NOT an active-source change — invalidating here expires the Current
        # play session and remints BPM/style from source defaults on reboot.
        if stale_ctx:
            ctx_src = str(getattr(ctx, "source", "") or "").strip()
            specialized = {"song_improv", "mission", "entry_jam", "custom_progression"}
            keep_specialized = False
            if ctx_src in specialized:
                try:
                    from backing_context import (
                        ctx_is_stale_creative_for_practice,
                        is_backing_context_valid,
                    )
                    from music_source_ownership import intentional_creative_backing_active

                    keep_specialized = bool(
                        intentional_creative_backing_active(session)
                        or (
                            is_backing_context_valid(session, ctx)
                            and not ctx_is_stale_creative_for_practice(session, ctx)
                        )
                    )
                except ImportError:
                    keep_specialized = ctx_src in specialized
            if keep_specialized:
                stale_ctx = False
        if stale_ctx:
            prev_id = backing_restore_anchor(session) or (f"pk::{bound}" if bound else "")
            new_id = resolve_active_source_identity_for_restore(session)
            prev_pick = bound
            invalidate_backing_restore_for_active_source_change(
                session,
                previous_identity=str(prev_id or ""),
                new_identity=str(new_id or ""),
                reason="pre_hydrate_source_commit",
            )
            # A Karaoke switch rebinds Backing to the Now Singing entry, which is
            # not the global source: reconciling it here projected the entry's
            # key into the shared sidebar Practice Key (display_key), and the
            # heal below then saved it as Now Editing's own key. The entry's key
            # drives Karaoke audio on its own (current_session_practice_key).
            if not karaoke_singing:
                try:
                    from music_workflow_song_practice import reconcile_practice_key_after_active_source_change

                    sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
                    reconcile_practice_key_after_active_source_change(
                        session,
                        pick_key=auth_pick,
                        original_key=str((sel or {}).get("key") or ""),
                        previous_pick_key=prev_pick,
                        source="pre_hydrate_source_commit",
                    )
                except ImportError:
                    pass
            if st_like is not None and invalidate_backing is not None:
                try:
                    from songs.music_source import note_active_source_change

                    note_active_source_change(st_like, invalidate_backing=invalidate_backing)
                except ImportError:
                    pass

    trace_backing_hydrate_phase(session, "02_post_commit")
    return True


def hydrate_backing_source_for_page(session: dict[str, Any], *, st_like: Any | None = None) -> None:
    """Apply backing navigation intent and preserve last Backing Studio source (Cases B + refresh)."""
    try:
        from backing_context import get_backing_context
        from h3_live_key_trace import dump_backing_owner_write

        ctx = get_backing_context(session)
        dump_backing_owner_write(
            session,
            old_source=str(getattr(ctx, "source", "") or "") if ctx is not None else "",
            new_source=str(getattr(ctx, "source", "") or "") if ctx is not None else "",
            caller="hydrate_backing_source_for_page:entry",
            reason="hydrate_entry",
        )
    except Exception:
        pass
    # Karaoke owns Backing for a Catalog entry while Custom/Composition is Now
    # Editing. A Custom "Set active" left from_creative intent, and that route
    # rebuilt the Custom context over the set. The intent stays queued for after
    # the set; nothing global is written here.
    if bind_karaoke_performance_backing(session) is not None:
        return
    # Explicit "Use catalog song backing" — next hydrates must seal Catalog ownership.
    # Backing runs hydrate twice per paint; keep the force for 2 consumes so the
    # second pass cannot restore_last a stale custom_progression ctx (H9).
    _force_n = int(session.get("_force_catalog_backing_after_use_catalog") or 0)
    if _force_n > 0:
        session["_force_catalog_backing_after_use_catalog"] = _force_n - 1
        if session["_force_catalog_backing_after_use_catalog"] <= 0:
            session.pop("_force_catalog_backing_after_use_catalog", None)
        try:
            from backing_context import BACKING_PREF_CATALOG, restore_regular_song_backing, set_backing_source_preference

            set_backing_source_preference(session, BACKING_PREF_CATALOG)
            restore_regular_song_backing(session, st_like=st_like)
            set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
            session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None)
            session.pop(BACKING_ENTRY_CLASS_KEY, None)
            return
        except ImportError:
            pass
    trace_backing_hydrate_phase(session, "03_hydrate_entry")
    try:
        from backing_debug_traces import backing_debug_traces_enabled

        if not backing_debug_traces_enabled():
            raise _SkipDebugTrace

        import json
        from pathlib import Path

        _dbg = Path(__file__).resolve().parent / "scripts" / "evidence-creative-backing" / "h2-hydrate-trace.jsonl"
        _dbg.parent.mkdir(parents=True, exist_ok=True)
        with _dbg.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "phase": "entry",
                        "display_key": str(session.get("display_key") or ""),
                        "concert_key": str(session.get("concert_key") or ""),
                        "pick": str(session.get("active_catalog_pick_key") or ""),
                        "sticky": dict(session.get("practice_key_by_source") or {}),
                        "intent": str(session.get("_backing_open_intent") or ""),
                        "generic": bool(session.get("_backing_generic_catalog_entry")),
                        "page": str(session.get("studio_page") or ""),
                    },
                    default=str,
                )
                + "\n"
            )
    except Exception:
        pass
    # Heal: live sidebar Practice Key ahead of sticky store for this catalog pick.
    try:
        from songs.key_state import (
            apply_display_key_owner_transition_if_needed,
            widget_value_is_stale_owner_transition,
        )
        from songs.music_source import cpl_session_is_active, is_custom_progression
        from songs.practice_key_state import (
            get_practice_concert_key,
            heal_write_lands_in_creative_jam_store,
            resolve_practice_source_pick,
            set_practice_concert_key,
        )

        # A generated Jam has its own temporary working-key field.  It must not
        # open a display_key owner transition because display_key belongs to the
        # normal global source and is restored when the workflow exits.
        _ctx_for_key_owner = get_backing_context(session)
        _ctx_for_key_owner_src = str(
            getattr(_ctx_for_key_owner, "source", "") or ""
        ).strip()
        if _ctx_for_key_owner_src != "entry_jam":
            apply_display_key_owner_transition_if_needed(session, st_like=st_like)
        if not (is_custom_progression(session) or cpl_session_is_active(session)):
            pick = str(
                resolve_practice_source_pick(session) or session.get("active_catalog_pick_key") or ""
            ).strip()
            live = str(session.get("display_key") or session.get("concert_key") or "").strip()
            sticky = str(get_practice_concert_key(session, pick) or "").strip() if pick else ""
            leaving = str(
                session.get("_specialized_practice_token_leaving")
                or ""
            ).strip()
            sealed = str(session.get("_specialized_leave_catalog_pk") or "").strip()
            # The seal may belong to the song that was active before this one, so
            # the song's own saved key always comes first.
            if leaving and live == leaving:
                live = sticky or sealed
            if widget_value_is_stale_owner_transition(session, live):
                live = sticky or sealed
            # Custom and Composition songs save every explicit change themselves;
            # opening Backing only reads their key.
            if (
                pick
                and live
                and live != sticky
                and not pick.startswith("custom::")
                and not (sticky and pick.startswith("composition::"))
            ):
                if (
                    not (leaving and live == leaving)
                    and not widget_value_is_stale_owner_transition(session, live)
                    and not heal_write_lands_in_creative_jam_store(session, pick)
                ):
                    set_practice_concert_key(session, live, pick_key=pick)
    except ImportError:
        pass
    generic_entry = bool(session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None))
    entry_class = str(session.pop(BACKING_ENTRY_CLASS_KEY, "") or "").strip()
    intent = consume_backing_open_intent(session)
    # Plain Backing navigation (no explicit Open in Backing Studio click):
    # regular Backing for the global source, never a specialized session.
    plain_nav = bool(session.pop(PLAIN_BACKING_NAVIGATION_KEY, None))
    if plain_nav and entry_class != BACKING_ENTRY_SPECIALIZED_HANDOFF:
        if intent == BACKING_INTENT_FROM_CREATIVE:
            intent = BACKING_INTENT_RESTORE_LAST
        if specialized_backing_context_is_live(session):
            release_specialized_backing_for_generic_navigation(session, st_like=st_like)
            generic_entry = True
    try:
        from jam_generator_live_runtime_trace import append_jam_backing_handoff_trace

        append_jam_backing_handoff_trace(
            session,
            "hydrate_backing_source_for_page",
            generic_entry=generic_entry,
            entry_class=entry_class,
            intent=intent,
        )
    except ImportError:
        pass
    if generic_entry or entry_class == BACKING_ENTRY_GENERIC_CATALOG:
        # Ordinary top-level Backing — clear any stale Creative handoff stamp.
        session.pop("_backing_explicit_handoff_source", None)
        selected_pick_snapshot = (
            _authoritative_catalog_pick_for_nav(session) or _selected_catalog_pick_key(session)
        )
        _align_live_catalog_pick_to_selected_song(session)
        restore_ok = False
        if not stale_custom_sbi_overlay_blocks_catalog_backing(session):
            restore_ok = restore_last_valid_backing_on_ordinary_nav(session, st_like=st_like)
        if restore_ok:
            set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
            return
        release_specialized_backing_for_generic_navigation(session, st_like=st_like)
        # Reconcile during release can restore a lagged catalog pick. Re-apply the
        # sidebar-selected song before initializing regular Backing (E4).
        if selected_pick_snapshot:
            live = str(session.get("active_catalog_pick_key") or "").strip()
            if _catalog_picks_conflict(session, selected_pick_snapshot, live) or not live:
                session["active_catalog_pick_key"] = selected_pick_snapshot
        initialize_active_source_backing_after_restore_miss(session, st_like=st_like)
        try:
            from backing_debug_traces import backing_debug_traces_enabled

            if not backing_debug_traces_enabled():
                raise _SkipDebugTrace

            import json
            from pathlib import Path

            from backing_context import get_backing_context

            _ctx = get_backing_context(session)
            _dbg = Path(__file__).resolve().parent / "scripts" / "evidence-creative-backing" / "h2-hydrate-trace.jsonl"
            with _dbg.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "phase": "after_generic_init",
                            "display_key": str(session.get("display_key") or ""),
                            "sticky": dict(session.get("practice_key_by_source") or {}),
                            "ctx_key": str(getattr(_ctx, "concert_key", "") or "") if _ctx else "",
                            "ctx_source": str(getattr(_ctx, "source", "") or "") if _ctx else "",
                        },
                        default=str,
                    )
                    + "\n"
                )
        except Exception:
            pass
        return
    elif intent == BACKING_INTENT_FROM_CREATIVE or entry_class == BACKING_ENTRY_SPECIALIZED_HANDOFF:
        # Refresh persists leftover specialized_handoff. That is not a new
        # Creative open — re-sealing against leftover Generator Eb crashes Style Jam F.
        already_specialized = False
        if intent != BACKING_INTENT_FROM_CREATIVE:
            try:
                from backing_context import get_backing_context, is_backing_context_valid

                ctx0 = get_backing_context(session)
                src0 = str(getattr(ctx0, "source", "") or "") if ctx0 is not None else ""
                if (
                    ctx0 is not None
                    and src0 in {"entry_jam", "mission", "song_improv", "custom_progression"}
                    and is_backing_context_valid(session, ctx0)
                ):
                    already_specialized = True
            except Exception:
                already_specialized = False
        if already_specialized:
            intent = BACKING_INTENT_RESTORE_LAST
        else:
            open_backing_for_creative_source(session, st_like=st_like)
            try:
                from backing_context import sync_live_keys_from_backing_context

                sync_live_keys_from_backing_context(session, st_like=st_like)
            except ImportError:
                pass
            try:
                from songs.key_state import PENDING_DISPLAY_KEY

                _launched_ctx = get_backing_context(session)
                if str(getattr(_launched_ctx, "source", "") or "") == "entry_jam":
                    # The Jam key is carried by backing_context/improv_*; it is
                    # not a pending write to the global source's Practice Key.
                    session.pop(PENDING_DISPLAY_KEY, None)
            except Exception:
                pass
            # Handoff is one-shot. open_backing_from_creative re-marks specialized /
            # from_creative; leave restore_last so the next Backing visit reseals
            # the same session instead of rebuilding.
            set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
            session.pop(BACKING_ENTRY_CLASS_KEY, None)
            session.pop(BACKING_GENERIC_CATALOG_ENTRY_KEY, None)
            return
    if intent == BACKING_INTENT_RESTORE_LAST:
        selected_pick_snapshot = (
            _authoritative_catalog_pick_for_nav(session) or _selected_catalog_pick_key(session)
        )
        _align_live_catalog_pick_to_selected_song(session)
        _practice_loop = practice_loop_backing_is_active(session)
        if _practice_loop:
            session["_backing_released_specialized_context"] = True
            session.pop("_backing_explicit_handoff_source", None)
        # Case B — live Songs Catalog/Composition must outrank a leftover
        # Mission/Jam/SBI handoff on ordinary Backing navigation (sidebar Open).
        # Without this, restore_last reopens Creative and never stamps Composition.
        # Do NOT treat live Custom GA alone as Case B — Mission Backing over Trial
        # Custom (Slice 3) must survive refresh.
        _case_b_songs_launch = False
        try:
            from songs.music_source import (
                SOURCE_CATALOG,
                SOURCE_COMPOSITION,
                USER_CATALOG_SOURCE_CHOICE_KEY,
                composition_song_is_active,
                explicit_music_source_choice,
                picker_composition_mode,
            )

            _ex_b = explicit_music_source_choice(session)
            _pick_b = str(session.get("active_catalog_pick_key") or "").strip()
            _catalog_pick_b = bool(
                _pick_b and not _pick_b.startswith(("custom::", "composition::"))
            )
            _case_b_songs_launch = bool(
                _ex_b == SOURCE_COMPOSITION
                or composition_song_is_active(session)
                or picker_composition_mode(session)
                or (
                    (_ex_b == SOURCE_CATALOG or session.get(USER_CATALOG_SOURCE_CHOICE_KEY))
                    and _catalog_pick_b
                )
            )
        except ImportError:
            _case_b_songs_launch = False
        if _case_b_songs_launch and not _practice_loop:
            try:
                from backing_owner_envelope import (
                    OWNER_ENTRY_JAM,
                    OWNER_MISSION,
                    OWNER_SBI_CUSTOM,
                    live_backing_owner,
                )
                from music_source_ownership import intentional_creative_backing_active

                # Case B is for ordinary Songs/Practice → Backing when a leftover
                # Mission/Jam/SBI envelope would otherwise win. A sealed Creative
                # handoff (FROM_CREATIVE → restore_last) must keep Jam/Mission/SBI
                # for this visit — including the second hydrate pass per paint.
                # Exception: live Composition Songs ownership must replace that
                # leftover (Journey E: Trial/SBI seal after pollution).
                _composition_songs_launch = False
                try:
                    from songs.music_source import (
                        composition_song_is_active,
                        picker_composition_mode,
                    )

                    _composition_songs_launch = bool(
                        composition_song_is_active(session) or picker_composition_mode(session)
                    )
                except ImportError:
                    _composition_songs_launch = False
                if intentional_creative_backing_active(session) and not _composition_songs_launch:
                    _case_b_songs_launch = False
                else:
                    _env_b = live_backing_owner(session)
                    _handoff_b = str(session.get("_backing_explicit_handoff_source") or "").strip()
                    if _composition_songs_launch or (
                        _env_b in {OWNER_MISSION, OWNER_SBI_CUSTOM, OWNER_ENTRY_JAM}
                        or _handoff_b in {"mission", "song_improv", "entry_jam"}
                    ):
                        if _composition_songs_launch:
                            session["_force_composition_backing_open"] = True
                        open_backing_for_practice_source(session, st_like=st_like)
                        set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                        return
            except ImportError:
                pass
        # Reboot/refresh of nested Creative SBI/Mission Backing: do not treat a
        # stale catalog ctx as restore_last — reopen Creative specialized ownership.
        try:
            from backing_context import (
                creative_nested_backing_should_override_catalog,
                get_backing_context,
            )

            ctx = get_backing_context(session)
            ctx_src = str(getattr(ctx, "source", "") or "") if ctx is not None else ""
            if (
                not _practice_loop
                and not _case_b_songs_launch
                and creative_nested_backing_should_override_catalog(session)
                and ctx_src in {
                    "",
                    "regular_song",
                }
            ):
                open_backing_for_creative_source(session, st_like=st_like)
                set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                return
        except ImportError:
            pass
        if restore_last_valid_backing_on_ordinary_nav(session, st_like=st_like):
            # Keep specialized (and catalog) identity armed across browser refresh.
            if _practice_loop:
                apply_practice_loop_backing_snapshot_scope(session)
                apply_practice_loop_backing_transport(session)
            set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
            return
        # Explicit Creative handoff must not fall through to regular song Backing.
        try:
            from backing_context import get_backing_context, is_backing_context_valid

            ctx = get_backing_context(session)
            handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
            specialized = {"mission", "song_improv", "entry_jam", "custom_progression"}
            if _practice_loop:
                open_backing_for_practice_source(session, st_like=st_like)
                apply_practice_loop_backing_snapshot_scope(session)
                apply_practice_loop_backing_transport(session)
                set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                return
            if _case_b_songs_launch:
                # Same guard as above: sealed Creative ownership must not fall
                # through to Catalog after a restore miss.
                try:
                    from music_source_ownership import intentional_creative_backing_active

                    if intentional_creative_backing_active(session):
                        set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                        return
                except ImportError:
                    pass
                open_backing_for_practice_source(session, st_like=st_like)
                set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                return
            if (
                ctx is not None
                and str(getattr(ctx, "source", "") or "") in specialized
                and is_backing_context_valid(session, ctx)
                and not _ctx_is_stale_creative_for_practice(session, ctx)
            ):
                # Refresh is not leave — keep specialized identity armed for next load.
                set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                return
            if handoff in specialized:
                open_backing_for_creative_source(session, st_like=st_like)
                set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                return
            # Browser refresh is not a true leave — keep Entry/Jam/Mission/SBI identity.
            last_src = str(
                session.get("_last_valid_backing_source")
                or session.get("backing_last_source")
                or session.get("_backing_explicit_handoff_source")
                or ""
            ).strip()
            ctx_src = str(getattr(ctx, "source", "") or "") if ctx is not None else ""
            if last_src in specialized or ctx_src in specialized:
                if (
                    ctx is not None
                    and ctx_src in specialized
                    and not _ctx_is_stale_creative_for_practice(session, ctx)
                ):
                    set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                    return
                if ctx is None or not _ctx_is_stale_creative_for_practice(session, ctx):
                    open_backing_for_creative_source(session, st_like=st_like)
                    set_backing_open_intent(session, BACKING_INTENT_RESTORE_LAST)
                    return
        except ImportError:
            pass

        # Restore intent but session ineligible (song change): initialize for live active source.
        try:
            from mission_pk_reclaim_trace import note_mission_pk_reclaim

            note_mission_pk_reclaim(
                session,
                writer="hydrate:restore_last_miss→release_specialized",
            )
        except ImportError:
            pass
        release_specialized_backing_for_generic_navigation(session, st_like=st_like)
        if selected_pick_snapshot:
            live = str(session.get("active_catalog_pick_key") or "").strip()
            if _catalog_picks_conflict(session, selected_pick_snapshot, live) or not live:
                session["active_catalog_pick_key"] = selected_pick_snapshot
        initialize_active_source_backing_after_restore_miss(session, st_like=st_like)
        return
    if intent == BACKING_INTENT_FROM_PRACTICE or intent == BACKING_INTENT_FROM_SONG_TO_BACKING:
        try:
            from custom_progression_lab import (
                PENDING_BACKING_LOOPS,
                PENDING_BACKING_MULTI_SECTIONS,
                PENDING_BACKING_SCOPE,
                PENDING_BACKING_SINGLE_SECTION,
            )
        except ImportError:
            PENDING_BACKING_LOOPS = "_pending_backing_loops"  # type: ignore[misc,assignment]
            PENDING_BACKING_MULTI_SECTIONS = "_pending_backing_multi_sections"  # type: ignore[misc,assignment]
            PENDING_BACKING_SCOPE = "_pending_backing_scope"  # type: ignore[misc,assignment]
            PENDING_BACKING_SINGLE_SECTION = "_pending_backing_single_section"  # type: ignore[misc,assignment]
        _saved_scope = session.get(PENDING_BACKING_SCOPE)
        _saved_section = session.get(PENDING_BACKING_SINGLE_SECTION)
        _saved_multi = session.get(PENDING_BACKING_MULTI_SECTIONS)
        _saved_loops = session.get(PENDING_BACKING_LOOPS)
        if intent == BACKING_INTENT_FROM_PRACTICE and not practice_loop_backing_is_active(session):
            begin_practice_loop_backing_handoff(session)
            _saved_scope = session.get(PENDING_BACKING_SCOPE) or _saved_scope
            _saved_section = session.get(PENDING_BACKING_SINGLE_SECTION) or _saved_section
            _saved_multi = session.get(PENDING_BACKING_MULTI_SECTIONS) or _saved_multi
            _saved_loops = session.get(PENDING_BACKING_LOOPS) if session.get(PENDING_BACKING_LOOPS) is not None else _saved_loops
        _loop_snap = practice_loop_backing_snapshot(session)
        _loop_owner = str((_loop_snap or {}).get("owner") or "").strip()
        # Songs→Backing with Composition radio must not revive a stale Custom
        # preference even when the force one-shot was lost mid-remount.
        try:
            from songs.music_source import (
                SOURCE_COMPOSITION,
                USER_CATALOG_SOURCE_CHOICE_KEY,
                commit_explicit_music_source_choice,
                composition_song_is_active,
                picker_composition_mode,
            )

            _force_cat = int(session.get("_force_catalog_backing_after_use_catalog") or 0) > 0
            _uc = bool(session.get(USER_CATALOG_SOURCE_CHOICE_KEY))
            _pick_now = str(session.get("active_catalog_pick_key") or "").strip()
            _live_cat = bool(
                _pick_now and not _pick_now.startswith(("composition::", "custom::"))
            )
            # R1 D: do not re-stamp Composition from a lagging radio after Use Catalog.
            if not (_force_cat or (_uc and _live_cat)) and (
                picker_composition_mode(session) or composition_song_is_active(session)
            ):
                session["_force_composition_backing_open"] = True
                commit_explicit_music_source_choice(
                    session,
                    SOURCE_COMPOSITION,
                    clear_composition_oneshots=False,
                )
        except ImportError:
            pass
        set_key_transition_intent(session, BACKING_INTENT_FROM_SONG_TO_BACKING)
        open_backing_for_practice_source(session, st_like=st_like)
        if _saved_scope:
            session[PENDING_BACKING_SCOPE] = _saved_scope
            if _saved_multi:
                session[PENDING_BACKING_MULTI_SECTIONS] = list(_saved_multi)
            if _saved_section:
                session[PENDING_BACKING_SINGLE_SECTION] = _saved_section
            if _saved_loops is not None:
                session[PENDING_BACKING_LOOPS] = int(_saved_loops)
        else:
            queue_backing_scope_from_practice_focus(session, force=True)
        if intent == BACKING_INTENT_FROM_PRACTICE:
            apply_practice_loop_backing_snapshot_scope(session)
            apply_practice_loop_backing_transport(session)
        consume_key_transition_intent(session)
        return
    try:
        from music_source_ownership import intentional_creative_backing_active

        if intentional_creative_backing_active(session):
            # Composition Songs GA outranks leftover Creative specialized ctx.
            _comp_owns = False
            try:
                from songs.music_source import (
                    composition_song_is_active,
                    picker_composition_mode,
                )

                _comp_owns = bool(
                    composition_song_is_active(session) or picker_composition_mode(session)
                )
            except ImportError:
                _comp_owns = False
            if not _comp_owns:
                ctx = get_backing_context(session)
                if ctx is not None and str(getattr(ctx, "source", "") or "") in {
                    "entry_jam",
                    "song_improv",
                    "mission",
                }:
                    try:
                        from backing_context import sync_live_keys_from_backing_context

                        sync_live_keys_from_backing_context(session, st_like=st_like)
                    except ImportError:
                        pass
                    return
    except ImportError:
        pass
    restore_practice_backing_if_stale(session, st_like=st_like)
    try:
        from music_source_ownership import intentional_creative_backing_active, reconcile_source_ownership

        if not intentional_creative_backing_active(session):
            reconcile_source_ownership(session, st_like=st_like, reason="backing_hydrate")
    except ImportError:
        pass
    try:
        from songs.music_source import (
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
        )

        if (
            cpl_session_is_active(session)
            or is_custom_progression(session)
            or custom_progression_is_active(session)
        ):
            try:
                from music_source_ownership import intentional_creative_backing_active

                if intentional_creative_backing_active(session):
                    ctx = get_backing_context(session)
                    if ctx is not None and str(getattr(ctx, "source", "") or "") in {
                        "entry_jam",
                        "song_improv",
                        "mission",
                    }:
                        return
            except ImportError:
                pass
            ctx = get_backing_context(session)
            ctx_source = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
            if ctx is None or ctx_source in {
                "entry_jam",
                "song_improv",
                "mission",
            } or ctx_source == "regular_song":
                # Explicit specialized handoff outranks Custom GA reclaim.
                handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
                if (
                    ctx_source in {"mission", "song_improv", "entry_jam"}
                    and handoff in {"mission", "song_improv", "entry_jam"}
                    and not session.get("_backing_released_specialized_context")
                ):
                    return
                open_backing_for_practice_source(session, st_like=st_like)
                return
    except ImportError:
        pass
    try:
        from songs.music_source import composition_song_is_active, picker_composition_mode

        if composition_song_is_active(session) or picker_composition_mode(session):
            ctx = get_backing_context(session)
            ctx_source = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
            if ctx is None or ctx_source != "composition_song":
                open_backing_for_practice_source(session, st_like=st_like)
                return
    except ImportError:
        pass
    if session.get("_backing_released_specialized_context"):
        session.pop("_backing_released_specialized_context", None)
        return
    try:
        from backing_context import (
            PENDING_BACKING_CONTEXT_APPLY,
            active_creative_backing_context,
            ensure_backing_context_from_creative_session,
            is_backing_context_valid,
            reset_backing_on_active_song_change,
        )
        from creative_session_state import creative_session_is_active, hydrate_creative_session_for_page
        from songs.music_source import cpl_session_is_active, is_custom_progression

        hydrate_creative_session_for_page(session)
        ctx = get_backing_context(session)
        if _ctx_is_stale_creative_for_practice(session, ctx):
            _open_live_practice_backing(session, st_like=st_like)
            return
        if ctx is not None and ctx.source != "regular_song":
            if not is_backing_context_valid(session, ctx):
                reset_backing_on_active_song_change(session)
                ctx = get_backing_context(session)
        if ctx is None:
            if cpl_session_is_active(session) or is_custom_progression(session):
                _open_live_practice_backing(session, st_like=st_like)
                return
            if not creative_session_is_active(session):
                _open_live_practice_backing(session, st_like=st_like)
                return
            ensure_backing_context_from_creative_session(session)
        ctx = active_creative_backing_context(session) or get_backing_context(session)
        if ctx is not None and ctx.source != "regular_song":
            try:
                from backing_context import sync_live_keys_from_backing_context

                sync_live_keys_from_backing_context(session, st_like=st_like)
            except ImportError:
                pass
            concert = str(ctx.concert_key or ctx.display_key or ctx.key or "").strip()
            if concert:
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, concert, widget_safe=True, st_like=st_like)
                except ImportError:
                    session["concert_key"] = concert
                    session["_pending_display_key"] = concert
            session[PENDING_BACKING_CONTEXT_APPLY] = True
    except ImportError:
        pass


def _practice_source_type(session: dict[str, Any]) -> str:
    try:
        from songs.music_source import cpl_session_is_active, is_custom_progression

        if cpl_session_is_active(session) or is_custom_progression(session):
            return "custom"
    except ImportError:
        pass
    return "catalog"


def _practice_source_name(session: dict[str, Any]) -> str:
    try:
        from songs.music_source import cpl_session_is_active

        if cpl_session_is_active(session):
            active = session.get("cpl_active_progression") or {}
            if isinstance(active, dict):
                return str(active.get("name") or "Custom progression").strip()
    except ImportError:
        pass
    sel = session.get("selected_song")
    if isinstance(sel, dict):
        title = str(sel.get("title") or "").strip()
        if title:
            return title
    return str(session.get("active_song_title") or session.get("selected_song") or "Song").strip() or "Song"


def _backing_source_type(session: dict[str, Any]) -> str:
    ctx = get_backing_context(session)
    if ctx is None:
        return "none"
    return str(ctx.source or "none")


def _backing_source_name(session: dict[str, Any]) -> str:
    ctx = get_backing_context(session)
    if ctx is None:
        return ""
    if ctx.source == "regular_song":
        return str(ctx.song_title or _practice_source_name(session)).strip()
    if ctx.source == "entry_jam":
        entry = str(ctx.entry_mode or "").strip()
        if entry == "Style Jam Mode":
            return "Entry Style Jam"
        if entry == "Jam Session Generator":
            return "Jam Session Generator"
        return str(ctx.style or ctx.song_title or "Creative backing").strip()
    return str(ctx.song_title or ctx.style or ctx.source_label or "Backing").strip()


def _backing_open_intent_label(session: dict[str, Any]) -> str:
    return str(session.get(BACKING_OPEN_INTENT_KEY) or "none").strip() or "none"


def _last_catalog_song_label(session: dict[str, Any]) -> str:
    try:
        from songs.music_source import previous_catalog_snapshot

        snap = previous_catalog_snapshot(session)
        if not snap:
            return ""
        sel = snap.get("selected_song") or {}
        title = str(sel.get("title") or "").strip()
        return title
    except ImportError:
        return ""


def _custom_progression_label(session: dict[str, Any]) -> str:
    active = session.get("cpl_active_progression")
    if isinstance(active, dict):
        return str(active.get("name") or "").strip()
    return ""


def _chart_visibility_label(session: dict[str, Any]) -> str:
    val = session.get("chart_in_instrument_key")
    if val is None:
        return "unknown"
    return "ON" if bool(val) else "OFF"


def _sections_source_label(session: dict[str, Any], ctx: BackingContext | None) -> str:
    if ctx is None:
        return "none"
    if ctx.source == "custom_progression":
        return "cpl_active_progression"
    if ctx.source == "regular_song":
        return "catalog_song_data"
    if ctx.source == "song_improv":
        if session.get("improv_song_concert_sections"):
            return "improv_song_concert_sections"
        return "backing_context.progression"
    if ctx.source == "entry_jam":
        if session.get("improv_generated_sections"):
            return "improv_generated_sections"
        return "backing_context.progression"
    return f"backing_context.{ctx.source}"


def source_ownership_diagnostics_enabled(*, st: Any | None = None) -> bool:
    """True when ?dev=1 (or dev session flag) — any workspace, not Daniel-only."""
    try:
        from suite_workspace import is_developer_mode_enabled

        return is_developer_mode_enabled(st=st)
    except ImportError:
        return False


def _diag_value(value: Any, *, default: str = "n/a") -> str:
    """Format diagnostics table values; never raise."""
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _diag_attr(obj: Any, *names: str, default: str = "n/a") -> str:
    """Read first present attribute from an object for diagnostics display."""
    if obj is None:
        return default
    for name in names:
        try:
            val = getattr(obj, name, None)
        except Exception:
            continue
        if val is not None and str(val).strip():
            return str(val).strip()
    return default


def render_source_ownership_dev_table(st: Any, session: dict[str, Any]) -> None:
    """Dev-only ownership matrix (?dev=1) — Song, Creative, and Backing pages."""
    if not source_ownership_diagnostics_enabled(st=st):
        return
    try:
        _render_source_ownership_dev_table_body(st, session)
    except Exception as exc:
        st.caption("**Debug:** Source ownership diagnostics active")
        with st.expander("Source ownership diagnostics", expanded=True):
            st.warning(f"Diagnostics failed safely: {exc!r}")


def _render_source_ownership_dev_table_body(st: Any, session: dict[str, Any]) -> None:
    ctx = get_backing_context(session)
    tool = "n/a"
    creative_title = "n/a"
    try:
        from creative_session_state import get_creative_session

        sess = get_creative_session(session)
        if sess is not None:
            tool = _diag_attr(sess, "tool_type", default="none")
            creative_title = str(
                getattr(sess, "song_title", None)
                or getattr(sess, "title", None)
                or getattr(sess, "style", None)
                or ""
            ).strip() or "n/a"
    except Exception:
        pass

    try:
        from songs.music_source import ACTIVE_MUSIC_SOURCE_KEY, SOURCE_CATALOG, SOURCE_CUSTOM
        from songs.state import ACTIVE_CATALOG_PICK_KEY

        music_source = str(session.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
        if music_source == SOURCE_CUSTOM:
            source_type = "custom"
        elif music_source == SOURCE_CATALOG:
            source_type = "catalog"
        else:
            source_type = music_source or "unknown"
        active_pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    except ImportError:
        source_type = _practice_source_type(session)
        active_pick = ""

    try:
        from songs.key_state import PENDING_DISPLAY_KEY
    except ImportError:
        PENDING_DISPLAY_KEY = "_pending_display_key"  # type: ignore[misc,assignment]

    pref = "n/a"
    ctx_valid = False
    bound_pick = "n/a"
    current_pick = active_pick
    banner = "n/a"
    try:
        from backing_context import (
            format_backing_context_banner,
            get_backing_source_preference,
            is_backing_context_valid,
        )
        from backing_context import _current_pick_key as backing_current_pick_key

        pref = _diag_value(get_backing_source_preference(session))
        ctx_valid = bool(is_backing_context_valid(session, ctx)) if ctx else False
        bound_pick = _diag_attr(ctx, "bound_pick_key") if ctx else "n/a"
        current_pick = _diag_value(backing_current_pick_key(session))
        banner = _diag_value(format_backing_context_banner(ctx) if ctx else None)
    except Exception:
        pass

    backing_title = "n/a"
    try:
        backing_title = _diag_value(_backing_source_name(session) if ctx else None)
    except Exception:
        pass

    owners_aligned = "n/a"
    intended_owner = "n/a"
    backing_owner = "n/a"
    identity_aligned = "n/a"
    canonical_pick = "n/a"
    try:
        from music_source_ownership import (
            active_catalog_pick_key,
            catalog_identity_aligns,
            current_backing_owner,
            intended_practice_owner,
            practice_backing_owners_align,
        )

        intended_owner = _diag_value(intended_practice_owner(session), default="none")
        backing_owner = _diag_value(current_backing_owner(session), default="none")
        owners_aligned = str(practice_backing_owners_align(session))
        identity_aligned = str(catalog_identity_aligns(session))
        canonical_pick = _diag_value(active_catalog_pick_key(session))
    except Exception:
        pass

    rows = {
        "page": _diag_value(session.get("studio_page")),
        "active_music_source": _diag_value(source_type),
        "intended_practice_owner": intended_owner,
        "current_backing_owner": backing_owner,
        "canonical_active_pick_key": canonical_pick,
        "catalog_identity_aligned": identity_aligned,
        "practice_backing_aligned": owners_aligned,
        "active_song_title": _diag_value(
            session.get("song") or session.get("active_song_title")
        ),
        "active_pick_key": _diag_value(active_pick),
        "custom_progression": _diag_value(_custom_progression_label(session)),
        "last_catalog_song": _diag_value(_last_catalog_song_label(session)),
        "backing_open_intent": _diag_value(_backing_open_intent_label(session), default="none"),
        "backing_pref": pref,
        "backing_context.source": _diag_attr(ctx, "source") if ctx else "n/a",
        "backing_context.title": backing_title,
        "backing_context.valid": str(ctx_valid),
        "backing_context.bound_pick": bound_pick,
        "current_pick_key": current_pick,
        "creative_session.tool": tool,
        "creative_session.title": creative_title,
        "original_key": _diag_value(session.get("original_key")),
        "display_key": _diag_value(session.get("display_key")),
        "pending_display_key": _diag_value(session.get(PENDING_DISPLAY_KEY)),
        "concert_key": _diag_value(session.get("concert_key")),
        "chart_visibility": _chart_visibility_label(session),
        "instrument": _diag_value(session.get("instrument")),
        "sections_source": _sections_source_label(session, ctx),
        "top_backing_banner": banner,
        "catalog_rebuild_needed": _diag_value(session.get("catalog_rebuild_needed")),
        "catalog_rebuild_ran": _diag_value(session.get("catalog_rebuild_ran")),
        "catalog_rebuild_pick_key": _diag_value(session.get("catalog_rebuild_pick_key")),
        "catalog_rebuild_result_bound_pick": _diag_value(
            session.get("catalog_rebuild_result_bound_pick")
        ),
        "catalog_rebuild_result_key": _diag_value(session.get("catalog_rebuild_result_key")),
        "catalog_rebuild_result_bpm": _diag_value(session.get("catalog_rebuild_result_bpm")),
        "catalog_rebuild_catalog_present": _diag_value(session.get("catalog_rebuild_catalog_present")),
        "catalog_rebuild_row_bpm": _diag_value(session.get("catalog_rebuild_row_bpm")),
        "catalog_rebuild_row_default_bpm": _diag_value(session.get("catalog_rebuild_row_default_bpm")),
        "catalog_rebuild_selected_bpm_after_merge": _diag_value(
            session.get("catalog_rebuild_selected_bpm_after_merge")
        ),
        "catalog_rebuild_canonical_bpm": _diag_value(session.get("catalog_rebuild_canonical_bpm")),
        "catalog_rebuild_ctx_bpm": _diag_value(session.get("catalog_rebuild_ctx_bpm")),
        "last_reconcile_reason": _diag_value(session.get("last_reconcile_reason")),
    }
    restore_diag = dict(session.get("_catalog_restore_diag") or {})
    restore_diag.update(dict(session.get("_catalog_backing_restore_diag") or {}))
    guard_diag = dict(session.get("_creative_catalog_guard_diag") or {})
    for key in (
        "catalog_before_creative_pick",
        "catalog_restore_pick_chosen",
        "catalog_restore_pick_source",
        "catalog_restore_original_key",
        "catalog_restore_target_key",
        "catalog_restore_bpm",
        "creative_key_before_restore",
        "display_key_after_restore",
        "concert_key_after_restore",
        "backing_context_title_after_restore",
        "catalog_song_before_jam_edit",
        "catalog_song_after_jam_edit",
        "catalog_snapshot_before_creative",
        "catalog_snapshot_after_creative",
        "last_catalog_song_writer",
        "catalog_restore_pin_pick",
        "catalog_restore_pin_writer",
    ):
        val = restore_diag.get(key)
        if val in (None, "") and key in guard_diag:
            val = guard_diag.get(key)
        if val not in (None, ""):
            rows[key] = _diag_value(val)
    try:
        from songs.bpm_state import BPM_WIDGET_KEY, LAST_BPM_SONG
        from songs.playback_defaults import LAST_BACKING_DEFAULTS_SONG_ID

        rows["backing_track_bpm"] = _diag_value(session.get("backing_track_bpm"))
        rows["last_bpm_song"] = _diag_value(session.get(LAST_BPM_SONG))
        rows["last_backing_defaults_song_id"] = _diag_value(session.get(LAST_BACKING_DEFAULTS_SONG_ID))
        rows["bpm_widget_key"] = _diag_value(session.get(BPM_WIDGET_KEY))
    except ImportError:
        pass

    st.caption("**Debug:** Source ownership diagnostics active")
    with st.expander("Source ownership diagnostics", expanded=True):
        try:
            from suite_deploy_probe import deploy_info

            deploy = deploy_info()
            commit = str(deploy.get("commit") or "unknown").strip()[:12]
        except Exception:
            commit = "unknown"
        try:
            from suite_workspace import is_developer_workspace, resolve_workspace_id

            workspace = str(resolve_workspace_id(st=st) or "").strip()
            daniel_only_tools = is_developer_workspace(st=st)
        except Exception:
            workspace = ""
            daniel_only_tools = False
        st.caption(
            f"URL gate: `?dev=1` · workspace `{workspace or 'unknown'}` · "
            f"commit `{commit}` · Daniel-only sidebar tools: "
            f"{'yes' if daniel_only_tools else 'no (this panel works on any workspace)'}"
        )
        st.table([{"field": k, "value": v} for k, v in rows.items()])


def render_source_context_debug(st: Any, session: dict[str, Any]) -> None:
    """Dev-only source context visibility (?dev=1) — caption, expander, and quick summary."""
    if not source_ownership_diagnostics_enabled(st=st):
        return
    render_source_ownership_dev_table(st, session)


def _tool_type_for_backing_context(ctx: BackingContext) -> str:
    """Map backing_context source to canonical CreativeSession tool_type."""
    if ctx.source == "mission":
        return "mission"
    if ctx.source == "song_improv":
        return "song_based_improvisation"
    if ctx.source == "entry_jam":
        entry = str(ctx.entry_mode or "").strip()
        if entry == "Jam Session Generator":
            return "jam_session_generator"
        return "entry_style_jam"
    return "entry_style_jam"


def _jam_sections_from_context(ctx: Any) -> dict[str, list[str]]:
    """A generated jam's own section map, from the sealed jam its Backing context carries.

    Only when those sections spell exactly the context's progression (e.g. not after a Style Jam key
    change re-transposed the context); otherwise {} and the caller keeps its own fallback.
    """
    raw = getattr(ctx, "sealed_jam_snapshot", None)
    sm = raw.get("section_map") if isinstance(raw, dict) else None
    if not isinstance(sm, dict) or not sm:
        return {}
    sections = {str(k): [str(c) for c in (v or [])] for k, v in sm.items() if isinstance(v, list)}
    flat = [c for chs in sections.values() for c in chs]
    if not flat or flat != [str(c) for c in (getattr(ctx, "progression", None) or [])]:
        return {}
    return sections


def _style_jam_sections_for_restore(session: dict[str, Any], ctx: Any) -> dict[str, list[str]]:
    """Style Jam's own sections when Creative is restored from its Backing context ({} = keep what it has).

    Style Jam's record owns its sections, then the sealed jam's own section map. A Backing context's flat
    progression under its label is not a section map: it folded A / B / A' into one section, and under a
    song's label ("Jazz tune · Dmaj7–G7–C7–G7") it showed another song's chords as Style Jam's jam.
    """
    try:
        from jam_control_ownership import owner_record

        rec = owner_record(session, "style_jam")
        sm = getattr(rec, "section_map", None) if rec is not None else None
        if isinstance(sm, dict) and sm:
            return {str(k): [str(c) for c in (v or [])] for k, v in sm.items() if isinstance(v, list)}
    except ImportError:
        pass
    own = _jam_sections_from_context(ctx)
    if own:
        return own
    current = session.get("improv_generated_sections")
    if isinstance(current, dict) and current:
        return {}
    style = str(getattr(ctx, "style", "") or "Style Jam").strip() or "Style Jam"
    # Named as Style Jam's generator names its sections ("<part> (<style>)").
    return {f"A ({style})": [str(c) for c in (getattr(ctx, "progression", None) or [])]}


def resolve_entry_jam_entry_mode(
    session: dict[str, Any],
    *,
    ctx: BackingContext | None = None,
) -> str:
    """Authoritative entry mode for entry_jam — never inherit stale SBI widget state."""
    handoff = str(session.get("_backing_handoff_entry_mode") or "").strip()
    if handoff in ("Style Jam Mode", "Jam Session Generator"):
        return handoff
    try:
        from generated_workflow_artifact import BACKING_OWNER_ARTIFACT_SNAPSHOT_KEY

        raw = session.get(BACKING_OWNER_ARTIFACT_SNAPSHOT_KEY)
        if isinstance(raw, dict):
            snap_entry = str(raw.get("entry_mode") or "").strip()
            if snap_entry in ("Style Jam Mode", "Jam Session Generator"):
                return snap_entry
    except ImportError:
        pass
    # The jam being returned from names its own mode. The widget may hold a transient default
    # (it resets whenever Creative's controls unmount), so it comes second.
    if ctx is not None:
        ctx_entry = str(ctx.entry_mode or "").strip()
        if ctx_entry in ("Style Jam Mode", "Jam Session Generator"):
            return ctx_entry
    try:
        from generated_workflow_artifact import creative_jam_controls_live, stored_entry_jam_context

        if not (
            creative_jam_controls_live(session, "style_jam") or creative_jam_controls_live(session, "jam_session_generator")
        ):
            stored = stored_entry_jam_context(session)  # Backing, e.g. after a reload: the jam on screen
            if stored is not None:
                return str(stored.entry_mode)
    except ImportError:
        pass
    widget = str(session.get("improv_entry_mode") or "").strip()
    if widget == "Style Jam Mode":
        return "Style Jam Mode"
    if widget == "Jam Session Generator":
        return "Jam Session Generator"
    if widget == "Jam Session Generator":
        return widget
    try:
        from backing_source_navigation import _creative_handoff_entry_mode

        resolved = _creative_handoff_entry_mode(session)
        if resolved in ("Style Jam Mode", "Jam Session Generator"):
            return resolved
    except ImportError:
        pass
    try:
        from creative_session_state import get_creative_session
        from studio_page_state import IMPROV_ENTRY_MODES

        sess = get_creative_session(session)
        if sess is not None:
            if sess.tool_type == "jam_session_generator":
                return "Jam Session Generator"
            if sess.tool_type == "entry_style_jam":
                return "Style Jam Mode"
            entry = str(sess.entry_mode or "").strip()
            if entry in IMPROV_ENTRY_MODES and entry != "Song-Based Improvisation":
                return entry
    except ImportError:
        pass
    if session.get("improv_generated_sections"):
        return "Style Jam Mode"
    if widget == "Style Jam Mode":
        return widget
    return "Style Jam Mode"


def _backing_creative_concert_key(session: dict[str, Any]) -> str:
    """Concert key from active Creative backing_context — authoritative on return."""
    try:
        from backing_context import active_creative_backing_context

        ctx = active_creative_backing_context(session)
        if ctx is not None:
            return str(ctx.concert_key or ctx.display_key or ctx.key or "").strip()
    except ImportError:
        pass
    return ""


def _clear_creative_page_hydrate_flags(session: dict[str, Any]) -> None:
    for key in list(session.keys()):
        if str(key).startswith("_creative_session_hydrated_"):
            session.pop(key, None)


def creative_return_identity_from_backing_context(
    session: dict[str, Any],
    ctx: BackingContext,
) -> dict[str, str]:
    """Authoritative Creative tab + entry submode from backing_context (not stale session widgets)."""
    source = str(ctx.source or "").strip()
    if source == "song_improv":
        return {
            "backing_source": source,
            "intelligence_tab": "Entry & Jam",
            "entry_mode": "Song-Based Improvisation",
            "workflow_owner": "song_based_improvisation",
        }
    if source == "entry_jam":
        entry = str(ctx.entry_mode or "").strip()
        if entry not in ("Style Jam Mode", "Jam Session Generator"):
            entry = resolve_entry_jam_entry_mode(session, ctx=ctx)
        owner = "jam_session_generator" if entry == "Jam Session Generator" else "style_jam"
        return {
            "backing_source": source,
            "intelligence_tab": "Entry & Jam",
            "entry_mode": entry,
            "workflow_owner": owner,
        }
    if source == "mission":
        entry = str(ctx.entry_mode or "Song-Based Improvisation").strip() or "Song-Based Improvisation"
        return {
            "backing_source": source,
            "intelligence_tab": "Missions",
            "entry_mode": entry,
            "workflow_owner": "mission_jam",
        }
    tab = str(session.get("improv_intelligence_tab") or session.get("creative_improv_intelligence_tab") or "Entry & Jam").strip()
    entry = str(session.get("improv_entry_mode") or "").strip() or "Style Jam Mode"
    return {
        "backing_source": source or "entry_jam",
        "intelligence_tab": tab or "Entry & Jam",
        "entry_mode": entry,
        "workflow_owner": "style_jam",
    }


def seal_creative_return_context_from_backing(
    session: dict[str, Any],
    ctx: BackingContext,
) -> dict[str, str]:
    """Return-click payload — mirrors launch-sealed route (no re-inference)."""
    try:
        from backing_creative_return_route import get_creative_return_route

        route = get_creative_return_route(session)
    except ImportError:
        route = None
    if isinstance(route, dict):
        sealed = {
            "source": str(route.get("backing_source") or getattr(ctx, "source", "") or ""),
            "entry_mode": str(route.get("entry_mode") or ""),
            "creative_tab": str(route.get("intelligence_tab") or ""),
            "workflow_owner": str(route.get("workflow_owner") or ""),
            "display_key": str(getattr(ctx, "display_key", "") or getattr(ctx, "concert_key", "") or ""),
            "concert_key": str(getattr(ctx, "concert_key", "") or ""),
            "song_pick": str(session.get("active_catalog_pick_key") or route.get("song_pick_key") or ""),
        }
        return sealed
    ident = creative_return_identity_from_backing_context(session, ctx)
    return {
        "source": ident["backing_source"],
        "entry_mode": ident["entry_mode"],
        "creative_tab": ident["intelligence_tab"],
        "workflow_owner": ident["workflow_owner"],
        "display_key": str(getattr(ctx, "display_key", "") or getattr(ctx, "concert_key", "") or ""),
        "concert_key": str(getattr(ctx, "concert_key", "") or ""),
        "song_pick": str(session.get("active_catalog_pick_key") or ""),
    }


def apply_creative_return_identity_to_session(
    session: dict[str, Any],
    ctx: BackingContext,
    *,
    widget_safe: bool = False,
) -> dict[str, str]:
    """Prime improv tab + entry mode from backing_context before workflow activation."""
    ident = creative_return_identity_from_backing_context(session, ctx)
    tab = ident["intelligence_tab"]
    entry = ident["entry_mode"]
    try:
        from session_widget_safe import safe_session_assign
        from studio_page_state import CREATIVE_IMPROV_INTELLIGENCE_TAB_KEY

        safe_session_assign(session, "improv_intelligence_tab", tab, widget_safe=widget_safe)
        safe_session_assign(session, "improv_entry_mode", entry, widget_safe=widget_safe)
        session[CREATIVE_IMPROV_INTELLIGENCE_TAB_KEY] = tab
    except ImportError:
        session["improv_intelligence_tab"] = tab
        session["creative_improv_intelligence_tab"] = tab
        session["improv_entry_mode"] = entry
    session.pop("_improv_tab_user_touched", None)
    return ident


def _activate_workflow_for_creative_return(session: dict[str, Any], ctx: BackingContext, ident: dict[str, str]) -> None:
    owner = str(ident.get("workflow_owner") or "").strip()
    try:
        from generated_jam_key_context import deactivate_generated_jam_key_ownership
        from music_workflow_activation import activate_workflow_simple

        if owner == "song_based_improvisation":
            restore_sbi_song_source_from_backing_context(session, ctx)
            align_legacy_workflow_owner_to_pointer(session)
            try:
                from music_workflow_pending_backing_handoff import clear_pending_backing_workflow_handoff

                clear_pending_backing_workflow_handoff(session)
            except ImportError:
                pass
            activate_workflow_simple(
                session,
                "song_based_improvisation",
                activation_source="return_from_backing",
                return_route="creative",
            )
            try:
                from song_improv_scope_authority import (
                    apply_song_improv_entry_defaults,
                    restore_song_improv_creative_navigation,
                )

                restore_song_improv_creative_navigation(session)
                apply_song_improv_entry_defaults(session, source="return_from_backing")
            except ImportError:
                pass
            deactivate_generated_jam_key_ownership(session)
            return
        if owner == "style_jam":
            activate_workflow_simple(
                session,
                "style_jam",
                activation_source="return_from_backing",
                return_route="creative",
            )
            return
        if owner == "jam_session_generator":
            activate_workflow_simple(
                session,
                "jam_session_generator",
                activation_source="return_from_backing",
                return_route="creative",
            )
            return
        if owner == "mission_jam":
            activate_workflow_simple(
                session,
                "mission_jam",
                activation_source="return_from_backing",
                return_route="creative",
                navigation_intent="return_from_backing",
            )
            return
        if str(ctx.source or "") == "entry_jam":
            activate_workflow_simple(
                session,
                owner or "style_jam",
                activation_source="return_from_backing",
                return_route="creative",
            )
    except ImportError:
        try:
            from generated_jam_key_context import deactivate_generated_jam_key_ownership
            from workflow_musical_authority import switch_workflow_owner

            if owner in {"style_jam", "jam_session_generator", "song_based_improvisation", "mission_jam"}:
                switch_workflow_owner(session, owner)
                if owner == "song_based_improvisation":
                    deactivate_generated_jam_key_ownership(session)
        except ImportError:
            pass


def rehydrate_creative_from_backing_context(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
    widget_safe: bool = True,
) -> bool:
    """Restore Creative widgets + session blob from active entry_jam/song_improv/mission ctx."""
    try:
        from backing_context import active_creative_backing_context
    except ImportError:
        return False
    ctx = active_creative_backing_context(session)
    if ctx is None:
        return False
    restore_session_widgets_from_backing_context(session, ctx, widget_safe=widget_safe)
    try:
        from music_workflow_state_store import get_active_workflow_pointer, get_workflow_blob
        from music_workflow_legacy_projection import restore_workflow_blob_to_session

        ptr = get_active_workflow_pointer(session)
        if ptr and str(ptr.workflow_owner or "") in {"jam_session_generator", "style_jam"}:
            blob = get_workflow_blob(session, ptr.workflow_owner, ptr.workflow_session_id)
            if blob is not None and blob.section_map:
                restore_workflow_blob_to_session(session, blob)
                try:
                    from generated_workflow_projection import project_generated_owner_from_active_blob

                    project_generated_owner_from_active_blob(
                        session, writer="return_from_backing_generated"
                    )
                except ImportError:
                    pass
                try:
                    from workflow_key_identity import apply_practice_key_identity_to_session, resolve_active_workflow_key_identity

                    ident = resolve_active_workflow_key_identity(session)
                    if ident is not None:
                        apply_practice_key_identity_to_session(
                            session,
                            ident,
                            source="return_from_backing_generated_blob",
                            widget_safe=widget_safe,
                        )
                except ImportError:
                    pass
    except ImportError:
        pass
    try:
        from backing_context import sync_live_keys_from_backing_context

        sync_live_keys_from_backing_context(session, st_like=st_like, widget_safe=widget_safe)
    except ImportError:
        pass
    page = str(session.get("studio_page") or "").strip().lower()
    if page:
        session[f"_creative_session_hydrated_{page}"] = True
    return True


def target_page_for_backing_context(
    ctx: BackingContext | None,
    session: dict[str, Any] | None = None,
) -> CreativeReturnPage:
    """Resolve studio page id for Edit-in-Creative / return-to-source.

    Persistence contract: Creative → SBI → Custom is a *nested* Creative workflow.
    Selecting the Custom source tab inside SBI must never become top-level ``custom``.
    Only true Custom Progression Lab backing (``custom_progression``) returns to
    the Custom page. Custom SBI Backing returns to Creative with SBI + Custom source.
    Practice loop clicks return to Practice.
    """
    if session is not None and practice_loop_backing_is_active(session):
        return "practice"
    if ctx is None:
        return "practice"
    if ctx.source == "custom_progression":
        return "custom"
    if ctx.source == "regular_song":
        return "picker"
    if ctx.source == "composition_song":
        return "composer"
    # song_improv (Active or Custom), mission, entry_jam → Creative nested workflow
    return "creative"


def return_to_source_button_label(ctx: BackingContext | None) -> str:
    """User-facing label for the return-to-source button."""
    if ctx is None:
        return "Return to source"
    if ctx.source == "custom_progression":
        return "✏️ Return to Custom Page"
    if ctx.source == "song_improv":
        if backing_context_is_sbi_custom(ctx):
            return "🎨 Return to Creative · SBI Custom"
        return "🎨 Return to Creative · SBI"
    if ctx.source == "regular_song":
        return feature_label("songs", "Return to Catalog Song")
    if ctx.source == "composition_song":
        return feature_label("composition", "Return to Composition")
    return "🎨 Return to Creative Page"


def backing_context_is_sbi_custom(ctx: Any) -> bool:
    """True when BackingContext is Song-Based Improvisation over a Custom progression."""
    if ctx is None:
        return False
    if str(getattr(ctx, "source", "") or "") != "song_improv":
        return False
    return bool(
        getattr(ctx, "custom_revision_id", None)
        or str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower() == "custom"
        or str(getattr(ctx, "sbi_source_owner", "") or "") == "Custom progression"
        or str(getattr(ctx, "active_song_id", "") or "").startswith("custom::")
        or str(getattr(ctx, "bound_pick_key", "") or "").startswith("custom::")
    )


def align_legacy_workflow_owner_to_pointer(session: dict[str, Any]) -> None:
    """Make leftover ``_active_workflow_owner`` match the canonical pointer.

    Return from SBI Custom Backing used to abort with a Canonical identity
    conflict when a prior Missions visit left ``mission_jam`` in the legacy
    owner key while the pointer stayed ``song_based_improvisation``. Pointer
    is canonical; the leftover key is not a second owner.
    """
    try:
        from music_workflow_state_store import get_active_workflow_pointer
        from workflow_musical_authority import ACTIVE_WORKFLOW_OWNER_KEY
    except ImportError:
        return
    ptr = get_active_workflow_pointer(session)
    pointer_owner = str(ptr.workflow_owner or "").strip() if ptr else ""
    if not pointer_owner:
        return
    legacy = str(session.get(ACTIVE_WORKFLOW_OWNER_KEY) or "").strip()
    if legacy != pointer_owner:
        session[ACTIVE_WORKFLOW_OWNER_KEY] = pointer_owner


def restore_sbi_song_source_from_backing_context(session: dict[str, Any], ctx: Any) -> None:
    """Restore SBI Custom/Catalog/Composition preview *before* workflow activation."""
    if ctx is None or str(getattr(ctx, "source", "") or "") != "song_improv":
        return
    live = str(session.get("improv_song_source") or "").strip()
    pending = str(
        session.get("_pending_improv_song_source")
        or session.get("PENDING_IMPROV_SONG_SOURCE")
        or ""
    ).strip()
    try:
        from source_session_state import SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY, SBI_SONG_SOURCE_ACTIVE

        seen = bool(session.get(SBI_FOLLOW_ACTIVE_WIDGET_SEEN_KEY))
    except ImportError:
        SBI_SONG_SOURCE_ACTIVE = "Active song"
        seen = bool(session.get("_sbi_follow_active_widget_seen"))
    # A genuine later Active click (or pending Active) outranks a leftover
    # Custom song_improv backing ctx from the prior nested visit.
    if live == SBI_SONG_SOURCE_ACTIVE and (
        seen or pending == SBI_SONG_SOURCE_ACTIVE
    ):
        return
    try:
        from source_session_state import (
            RESTORE_SBI_CUSTOM_SOURCE_KEY,
            SBI_PREVIEW_SOURCE_KEY,
        )

        last = str(session.get("_last_improv_song_source") or "").strip()
        preview = str(
            session.get(SBI_PREVIEW_SOURCE_KEY) or session.get("sbi_preview_source") or ""
        ).strip()
        restore = bool(session.get(RESTORE_SBI_CUSTOM_SOURCE_KEY))
        clicked = str(session.get("_sbi_radio_on_change_this_run") or "").strip()
        # Custom→Active→refresh remounts with seen=False. Persisted Active leave
        # must not be restamped as a Custom click by leftover Trial ctx.
        # A live Custom radio that already mounted this session is a later click.
        if (
            preview == SBI_SONG_SOURCE_ACTIVE
            and last == SBI_SONG_SOURCE_ACTIVE
            and not restore
            and clicked not in {"Custom progression", "Composition"}
            and not (live == "Custom progression" and seen)
        ):
            session.pop("_pending_improv_song_source", None)
            session.pop("PENDING_IMPROV_SONG_SOURCE", None)
            session.pop("_explicit_sbi_source_click", None)
            return
    except ImportError:
        pass
    if backing_context_is_sbi_custom(ctx):
        session["improv_song_source"] = "Custom progression"
        try:
            from studio_page_state import CREATIVE_BACKING_SONG_SOURCE_KEY

            session[CREATIVE_BACKING_SONG_SOURCE_KEY] = "Custom progression"
        except ImportError:
            pass
        try:
            from source_session_state import note_explicit_sbi_source_selection, set_sbi_preview_source

            session["_sbi_preview_write_via"] = "restore_sbi_song_source_from_backing_context"
            set_sbi_preview_source(session, "Custom progression")
            note_explicit_sbi_source_selection(session, "Custom progression")
        except ImportError:
            pass
        return
    if str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower() == "composition":
        session["improv_song_source"] = "Composition"
        try:
            from source_session_state import set_sbi_preview_source

            set_sbi_preview_source(session, "Composition")
        except ImportError:
            pass
        return
    session["improv_song_source"] = "Active song"
    try:
        from source_session_state import set_sbi_preview_source

        set_sbi_preview_source(session, "Active song")
    except ImportError:
        pass


def ensure_sbi_source_before_song_workflow(session: dict[str, Any]) -> None:
    """Keep Custom SBI identity before Phrase/Motif or other song-based activation."""
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
    except ImportError:
        ctx = None
    if ctx is not None and str(getattr(ctx, "source", "") or "") == "song_improv":
        restore_sbi_song_source_from_backing_context(session, ctx)
    align_legacy_workflow_owner_to_pointer(session)
    try:
        from source_session_state import seed_sbi_custom_radio_before_render

        seed_sbi_custom_radio_before_render(session)
    except ImportError:
        pass


def restore_session_widgets_from_backing_context(
    session: dict[str, Any],
    ctx: BackingContext,
    *,
    widget_safe: bool = True,
) -> None:
    """Push backing_context snapshot fields into Creative/custom session widgets."""
    def _fixed_concert(candidate: str) -> str:
        try:
            from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

            if is_fixed_practice_key_mode(session):
                original = str(ctx.key or candidate or "C").strip() or "C"
                return resolve_practice_concert_key_for_song(session, original, fallback=candidate or original)
        except ImportError:
            pass
        return str(candidate or "").strip()

    # Song sources (Catalog, Custom, Composition) return to their own pages, not Creative: they never become a
    # Creative tool. A Composition song's context restored on reload used to turn the Creative session into a
    # Style Jam holding the song's chords ("Jazz tune · Dmaj7–G7–C7–G7" as Style Jam's jam).
    if ctx.source in {"custom_progression", "regular_song", "composition_song"}:
        concert = str(
            ctx.concert_key or ctx.display_key or ctx.key or session.get("display_key") or ""
        ).strip()
        concert = _fixed_concert(concert)
        if concert:
            try:
                from session_widget_safe import safe_assign_display_key

                safe_assign_display_key(session, concert, widget_safe=widget_safe)
            except ImportError:
                session["concert_key"] = concert
                session["display_key"] = concert
                session["_pending_display_key"] = concert
        return

    concert = str(
        ctx.concert_key or ctx.display_key or ctx.key or session.get("display_key") or ""
    ).strip()
    concert = _fixed_concert(concert)
    if concert and ctx.source not in {"entry_jam"}:
        try:
            from session_widget_safe import safe_assign_display_key

            safe_assign_display_key(session, concert, widget_safe=widget_safe)
        except ImportError:
            session["concert_key"] = concert
            session["display_key"] = concert
            session["_pending_display_key"] = concert

    session["creative_lab_analysis_mode"] = "Improvisation Intelligence"
    session["creative_lab_last_mode"] = "Improvisation Intelligence"

    if ctx.source == "mission":
        session["improv_intelligence_tab"] = "Missions"
        session["creative_improv_intelligence_tab"] = "Missions"
        if ctx.mission_id:
            session["improv_active_mission"] = ctx.mission_id
            session["improv_mission_pick"] = ctx.mission_id
        if ctx.progression:
            chord = str(ctx.progression[0] or "").strip()
            existing = str(
                session.get("ii_selected_chord") or session.get("II_SELECTED_CHORD") or ""
            ).strip()
            # Persisted Mission chord identity wins. progression[0] is only a
            # fallback when restore has no selected chord yet — never replace
            # transposed Em with Shape-in-Cm's first chord.
            if chord and not existing:
                session["ii_selected_chord"] = chord
                session["II_SELECTED_CHORD"] = chord
        if ctx.section:
            sec = str(ctx.section).split("·")[0].strip()
            if sec:
                session["ii_selected_section"] = sec
                session["II_SELECTED_SECTION"] = sec
        try:
            from mission_practice_context import refresh_mission_practice_context

            refresh_mission_practice_context(session)
        except ImportError:
            pass
        entry = str(ctx.entry_mode or "Song-Based Improvisation").strip()
        session["improv_entry_mode"] = entry or "Song-Based Improvisation"
        meta = dict(session.get("improv_style_meta") or {})
        meta.update(
            {
                "style": str(ctx.style or meta.get("style") or ""),
                "bpm": int(ctx.bpm or meta.get("bpm") or 100),
                "key": concert or str(meta.get("key") or ""),
                "entry_mode": entry,
            }
        )
        session["improv_style_meta"] = meta
    elif ctx.source == "song_improv":
        session["improv_intelligence_tab"] = "Entry & Jam"
        session["creative_improv_intelligence_tab"] = "Entry & Jam"
        session["improv_entry_mode"] = "Song-Based Improvisation"
        try:
            from song_improv_scope_authority import apply_song_improv_entry_defaults

            apply_song_improv_entry_defaults(session, source="restore_from_song_improv_ctx")
        except ImportError:
            pass
        restore_sbi_song_source_from_backing_context(session, ctx)
    elif ctx.source == "entry_jam":
        entry = resolve_entry_jam_entry_mode(session, ctx=ctx)
        tab = "Entry & Jam"
        try:
            from session_widget_safe import safe_session_assign
            from studio_page_state import CREATIVE_IMPROV_INTELLIGENCE_TAB_KEY

            safe_session_assign(session, "improv_intelligence_tab", tab, widget_safe=widget_safe)
            safe_session_assign(session, "improv_entry_mode", entry, widget_safe=widget_safe)
            session[CREATIVE_IMPROV_INTELLIGENCE_TAB_KEY] = tab
        except ImportError:
            session["improv_intelligence_tab"] = tab
            session["improv_entry_mode"] = entry
        if entry == "Jam Session Generator":
            if concert:
                try:
                    from session_widget_safe import safe_session_assign

                    safe_session_assign(session, "improv_jam_key", concert, widget_safe=widget_safe)
                except ImportError:
                    session["improv_jam_key"] = concert
            if ctx.style:
                session["improv_jam_style"] = ctx.style
            if ctx.bpm:
                session["improv_jam_bpm"] = int(ctx.bpm)
            if ctx.mood:
                session["improv_jam_mood"] = ctx.mood
            # The Generator's own Groove intensity / Difficulty / Ensemble come back
            # as chosen (Style Jam's widgets are not touched).
            if ctx.groove_intensity:
                session["improv_jam_intensity"] = ctx.groove_intensity
            if ctx.difficulty:
                session["improv_jam_difficulty"] = ctx.difficulty
            if str(getattr(ctx, "ensemble", "") or ""):
                session["improv_ensemble"] = ctx.ensemble
            jam = session.get("improv_jam_session")
            if isinstance(jam, dict) and ctx.progression:
                sections = jam.get("sections")
                if not isinstance(sections, dict) or not sections:
                    label = str(ctx.progression_label or ctx.style or "Jam").strip() or "Jam"
                    jam = {**jam, "sections": _jam_sections_from_context(ctx) or {label: list(ctx.progression)}}
                    session["improv_jam_session"] = jam
        else:
            if ctx.style:
                try:
                    from session_widget_safe import safe_session_assign

                    safe_session_assign(session, "improv_style", ctx.style, widget_safe=widget_safe)
                except ImportError:
                    session["improv_style"] = ctx.style
            if concert:
                try:
                    from session_widget_safe import safe_session_assign

                    safe_session_assign(session, "improv_style_key", concert, widget_safe=widget_safe)
                except ImportError:
                    session["improv_style_key"] = concert
            if ctx.bpm:
                ctx_bpm = int(ctx.bpm)
                skip_catalog_bpm = False
                try:
                    from backing_play_session import _foreign_catalog_leftover_bpms

                    skip_catalog_bpm = ctx_bpm in _foreign_catalog_leftover_bpms(session)
                except Exception:
                    skip_catalog_bpm = False
                if not skip_catalog_bpm:
                    try:
                        from session_widget_safe import safe_session_assign

                        safe_session_assign(session, "improv_style_bpm", ctx_bpm, widget_safe=widget_safe)
                    except ImportError:
                        session["improv_style_bpm"] = ctx_bpm
            if ctx.mood:
                session["improv_mood"] = ctx.mood
            if ctx.groove_intensity:
                session["improv_groove"] = ctx.groove_intensity
            if ctx.difficulty:
                session["improv_difficulty"] = ctx.difficulty
            if ctx.meter:
                session["improv_style_meter"] = ctx.meter
            try:
                # The jam's own Horn section (Off / On), from the ensemble it plays (backing_catalog_horns).
                from backing_catalog_horns import style_jam_choice_for_ensemble

                session["improv_style_horns"] = style_jam_choice_for_ensemble(getattr(ctx, "ensemble", ""))
            except ImportError:
                pass
            if ctx.progression:
                sections = _style_jam_sections_for_restore(session, ctx)
                if sections:
                    session["improv_generated_sections"] = sections
        meta = dict(session.get("improv_style_meta") or {})
        meta_bpm = int(ctx.bpm or meta.get("bpm") or 100)
        try:
            from backing_play_session import _foreign_catalog_leftover_bpms

            if int(ctx.bpm or 0) in _foreign_catalog_leftover_bpms(session):
                meta_bpm = int(meta.get("bpm") or session.get("improv_style_bpm") or 100)
        except Exception:
            pass
        meta.update(
            {
                "style": str(ctx.style or meta.get("style") or ""),
                "bpm": meta_bpm,
                "groove": str(ctx.groove or meta.get("groove") or "Medium"),
                "groove_intensity": str(ctx.groove_intensity or meta.get("groove_intensity") or "Medium"),
                "key": concert or str(meta.get("key") or ""),
                "mood": str(ctx.mood or meta.get("mood") or "Mellow"),
                "difficulty": str(ctx.difficulty or meta.get("difficulty") or "Intermediate"),
                "meter": str(ctx.meter or meta.get("meter") or "4/4"),
                "entry_mode": entry,
            }
        )
        session["improv_style_meta"] = meta

    try:
        from backing_context import BACKING_PREF_CREATIVE, set_backing_source_preference

        set_backing_source_preference(session, BACKING_PREF_CREATIVE)
    except ImportError:
        pass

    try:
        from creative_session_state import (
            apply_creative_session_to_session,
            get_creative_session,
            set_creative_session,
            sync_creative_session_from_session,
        )

        sess = get_creative_session(session)
        if sess is None:
            sync_creative_session_from_session(session)
            sess = get_creative_session(session)
        if sess is not None:
            tool_type = _tool_type_for_backing_context(ctx)
            sess.tool_type = tool_type  # type: ignore[assignment]
            if ctx.source == "entry_jam":
                sess.entry_mode = resolve_entry_jam_entry_mode(session, ctx=ctx)
            elif ctx.source == "song_improv":
                sess.entry_mode = "Song-Based Improvisation"
            elif ctx.source == "mission":
                sess.entry_mode = str(ctx.entry_mode or "Song-Based Improvisation").strip()
            if ctx.style:
                sess.style = str(ctx.style).strip()
            if ctx.bpm:
                ctx_bpm = int(ctx.bpm)
                skip_catalog_bpm = False
                try:
                    from backing_play_session import _foreign_catalog_leftover_bpms

                    skip_catalog_bpm = ctx_bpm in _foreign_catalog_leftover_bpms(session)
                except Exception:
                    skip_catalog_bpm = False
                if not skip_catalog_bpm:
                    sess.bpm = ctx_bpm
            if ctx.mood:
                sess.mood = str(ctx.mood).strip()
            if ctx.groove_intensity:
                sess.groove_intensity = str(ctx.groove_intensity).strip()
            if ctx.difficulty:
                sess.difficulty = str(ctx.difficulty).strip()
            if ctx.meter:
                sess.meter = str(ctx.meter).strip()
            if ctx.progression:
                if sess.tool_type == "entry_style_jam":
                    # Style Jam's session takes Style Jam's own sections (its record), never the context's
                    # label over its flat progression.
                    own = _style_jam_sections_for_restore(session, ctx) or dict(
                        session.get("improv_generated_sections") or {}
                    )
                    if own:
                        sess.sections = own
                else:
                    label = str(ctx.progression_label or ctx.style or "Jam").strip() or "Jam"
                    # The jam's own sections (A / B / A'), never one merged section, when the context has them.
                    sess.sections = _jam_sections_from_context(ctx) or {label: list(ctx.progression)}
            if concert:
                sess.concert_key = concert
                if sess.tool_type in {"entry_style_jam", "jam_session_generator"}:
                    sess.display_key = concert
                else:
                    sess.display_key = concert
            set_creative_session(session, sess)
            apply_creative_session_to_session(session, sess, widget_safe=widget_safe)
    except ImportError:
        pass


def prepare_return_to_backing_source(session: dict[str, Any]) -> CreativeReturnPage:
    """Restore Creative from launch-sealed return route + backing_context snapshot."""
    ctx = get_backing_context(session)
    if practice_loop_backing_is_active(session):
        return "practice"
    page = target_page_for_backing_context(ctx, session=session)
    if ctx is None:
        return page
    route = None
    route_source = "none"
    try:
        from backing_creative_return_route import apply_creative_return_route, get_creative_return_route
        from creative_return_trace import snapshot_return_surface, trace_return_after_apply, trace_return_route_read

        route = get_creative_return_route(session)
        route_source = "blob_sealed" if isinstance(route, dict) else "legacy_inference_fallback"
        trace_return_route_read(session, route=route, route_source=route_source)
        before_apply = snapshot_return_surface(session)
        if isinstance(route, dict):
            apply_creative_return_route(session, route, ctx=ctx)
            requested = dict(route)
        else:
            ident = apply_creative_return_identity_to_session(session, ctx)
            _activate_workflow_for_creative_return(session, ctx, ident)
            restore_session_widgets_from_backing_context(session, ctx)
            requested = {"legacy": True, "ident": str(ident)}
            project_return_destination_to_canonical_creative_selectors(session)
        after_apply = snapshot_return_surface(session)
        trace_return_after_apply(
            session,
            requested={
                "studio_page": "creative",
                "intelligence_tab": requested.get("intelligence_tab"),
                "entry_mode": requested.get("entry_mode"),
                "workflow_owner": requested.get("workflow_owner"),
                "backing_source": requested.get("backing_source"),
                "mission_id": requested.get("mission_id"),
            },
            written={
                "studio_page": str(session.get("studio_page") or ""),
                "improv_intelligence_tab": after_apply.get("improv_intelligence_tab"),
                "creative_improv_intelligence_tab": after_apply.get("creative_improv_intelligence_tab"),
                "improv_entry_mode": after_apply.get("improv_entry_mode"),
                "improv_active_mission": after_apply.get("improv_active_mission"),
                "before_apply_snapshot": before_apply,
            },
        )
    except ImportError:
        ident = apply_creative_return_identity_to_session(session, ctx)
        _activate_workflow_for_creative_return(session, ctx, ident)
        restore_session_widgets_from_backing_context(session, ctx)
        project_return_destination_to_canonical_creative_selectors(session)
    _clear_creative_page_hydrate_flags(session)
    session[CREATIVE_RESTORE_FROM_BACKING_KEY] = True
    try:
        from creative_session_state import sync_creative_session_from_session

        sync_creative_session_from_session(session)
    except ImportError:
        pass
    merge_live_practice_into_creative_session(session, prefer_backing_context_key=True)
    return page


def project_return_destination_to_canonical_creative_selectors(
    session: dict[str, Any],
    *,
    intelligence_tab: str = "",
    entry_mode: str = "",
) -> None:
    """Make sealed Return destination authoritative in canonical Creative selector blob (first widget sync)."""
    tab = str(intelligence_tab or session.get("improv_intelligence_tab") or "").strip()
    entry = str(entry_mode or session.get("improv_entry_mode") or "").strip()
    if not tab and not entry:
        return
    try:
        from creative_tab_tool_persistence import commit_creative_selector_to_canonical
    except ImportError:
        return
    if tab:
        commit_creative_selector_to_canonical(
            session,
            "improv_intelligence_tab",
            tab,
            reason="return_from_backing",
            projection_source="sealed_return_route",
        )
    if entry:
        commit_creative_selector_to_canonical(
            session,
            "improv_entry_mode",
            entry,
            reason="return_from_backing",
            projection_source="sealed_return_route",
        )


def prepare_return_to_mission_detail(session: dict[str, Any]) -> CreativeReturnPage:
    """Return to Creative with exact mission section/chord/example context restored."""
    ctx = get_backing_context(session)
    page = prepare_return_to_backing_source(session)
    try:
        from mission_return_destination import apply_sealed_mission_return_destination

        if apply_sealed_mission_return_destination(session):
            session["improv_intelligence_tab"] = "Missions"
            session["creative_improv_intelligence_tab"] = "Missions"
            if ctx is not None and str(ctx.source or "") == "mission":
                restore_session_widgets_from_backing_context(session, ctx)
            return page
    except ImportError:
        pass
    if ctx is not None and str(ctx.source or "") == "mission":
        session["improv_intelligence_tab"] = "Missions"
        session["creative_improv_intelligence_tab"] = "Missions"
        restore_session_widgets_from_backing_context(session, ctx)
        try:
            from active_musical_workflow_envelope import reconcile_mission_workflow_envelope

            reconcile_mission_workflow_envelope(session)
        except ImportError:
            pass
    return page


def merge_live_practice_into_creative_session(
    session: dict[str, Any],
    *,
    prefer_backing_context_key: bool = False,
) -> None:
    """Return-to-Creative: keep saved workflow settings but adopt live key + instrument."""
    try:
        from creative_session_state import (
            apply_creative_session_to_session,
            get_creative_session,
            set_creative_session,
        )
        from music_theory import key_is_minor
    except ImportError:
        return
    sess = get_creative_session(session)
    if sess is None:
        return
    try:
        from songs.key_state import PENDING_DISPLAY_KEY
    except ImportError:
        PENDING_DISPLAY_KEY = "_pending_display_key"  # type: ignore[misc,assignment]
    ctx_key = _backing_creative_concert_key(session) if prefer_backing_context_key else ""
    if ctx_key:
        live_key = ctx_key
    else:
        live_key = str(
            session.get("concert_key")
            or session.get(PENDING_DISPLAY_KEY)
            or session.get("display_key")
            or ""
        ).strip()
    live_inst = str(session.get("instrument") or "").strip()
    if live_key:
        try:
            from backing_context import get_backing_context
            from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

            if is_fixed_practice_key_mode(session):
                ctx = get_backing_context(session)
                original = str(getattr(ctx, "key", "") or live_key or "C").strip() or "C"
                live_key = resolve_practice_concert_key_for_song(session, original, fallback=live_key)
        except ImportError:
            pass
        if sess.tool_type in {"entry_style_jam", "jam_session_generator"}:
            try:
                from creative_key_sync import to_major_key_preserve_spelling

                saved_major = to_major_key_preserve_spelling(str(sess.concert_key or "C"))
                if key_is_minor(live_key):
                    live_key = saved_major
                else:
                    live_key = to_major_key_preserve_spelling(live_key)
            except ImportError:
                pass
        sess.concert_key = live_key
        if sess.tool_type in {"entry_style_jam", "jam_session_generator"}:
            try:
                from creative_key_sync import to_major_key_preserve_spelling

                sess.display_key = to_major_key_preserve_spelling(live_key)
            except ImportError:
                sess.display_key = live_key
        else:
            sess.display_key = live_key
    if live_inst:
        sess.instrument = live_inst
    set_creative_session(session, sess)
    apply_creative_session_to_session(session, sess, widget_safe=True)


def return_to_catalog_song_backing_label(*, custom: bool = False) -> str:
    from music_feature_icons import feature_label

    if custom:
        return feature_label("backing", "Return to Custom Song Backing")
    return feature_label("backing", "Return to Regular Catalog Song Backing")


def return_to_source_button_label(
    ctx: BackingContext | None,
    session: dict[str, Any] | None = None,
) -> str:
    """User-facing label for the return-to-source button.

    Custom SBI stays under Creative (nested SBI Custom source) — never top-level Custom.
    """
    if session is not None:
        try:
            import karaoke_mode as _km
            if _km.is_karaoke_session_active(session) and _km.is_voice_mode(session):
                return feature_label("songs", "Return to Song Catalog")
        except Exception:
            pass
    if session is not None and practice_loop_backing_is_active(session):
        return feature_label("practice", "Return to Practice")
    if ctx is None:
        return "Return to source"
    if ctx.source == "custom_progression":
        return feature_label("custom", "Return to Custom Page")
    if ctx.source == "song_improv":
        if backing_context_is_sbi_custom(ctx):
            return "🎨 Return to Creative · SBI Custom"
        return "🎨 Return to Creative · SBI"
    if ctx.source == "regular_song":
        return feature_label("songs", "Return to Catalog Song")
    if ctx.source == "composition_song":
        return feature_label("composition", "Return to Composition")
    return feature_label("creative", "Return to Creative Page")


def edit_in_creative_button_label(ctx: BackingContext | None) -> str:
    """Backward-compatible alias."""
    return return_to_source_button_label(ctx)


__all__ = [
    "BACKING_CONTEXT_KEY",
    "BACKING_INTENT_CREATIVE_TO_CATALOG",
    "BACKING_INTENT_FROM_PRACTICE",
    "BACKING_INTENT_FROM_SONG_TO_BACKING",
    "BACKING_INTENT_RESTORE_LAST",
    "BACKING_INTENT_SWITCH_CATALOG",
    "BACKING_INTENT_SWITCH_CUSTOM",
    "BACKING_OPEN_INTENT_KEY",
    "BACKING_OPEN_PROVENANCE_KEY",
    "BACKING_PROVENANCE_COMPOSER",
    "BACKING_PROVENANCE_CREATIVE",
    "BACKING_PROVENANCE_DIRECT",
    "BACKING_PROVENANCE_PRACTICE",
    "BACKING_PROVENANCE_SONGS",
    "PRACTICE_LOOP_BACKING_KEY",
    "release_workflow_tempo_to_active_song",
    "KEY_TRANSITION_INTENT_KEY",
    "CreativeReturnPage",
    "PRACTICE_SOURCE_DISPLAY_KEY",
    "CREATIVE_RESTORE_FROM_BACKING_KEY",
    "apply_creative_return_identity_to_session",
    "backing_opened_from_creative",
    "clear_backing_open_provenance",
    "consume_backing_open_intent",
    "consume_backing_open_provenance",
    "consume_key_transition_intent",
    "creative_return_identity_from_backing_context",
    "edit_in_creative_button_label",
    "explicit_specialized_backing_handoff_pending",
    "hydrate_backing_source_for_page",
    "hydrate_picker_source_for_page",
    "hydrate_practice_source_for_page",
    "last_valid_backing_session_survives_ordinary_nav",
    "restore_last_valid_backing_on_ordinary_nav",
    "merge_live_practice_into_creative_session",
    "open_backing_for_practice_source",
    "begin_practice_loop_backing_handoff",
    "practice_loop_backing_is_active",
    "practice_loop_backing_snapshot",
    "clear_practice_loop_backing_snapshot",
    "resolve_regular_practice_backing_owner",
    "prepare_global_backing_navigation",
    "peek_backing_open_provenance",
    "restore_practice_backing_if_stale",
    "queue_backing_scope_from_practice_focus",
    "prepare_return_to_backing_source",
    "prepare_return_to_mission_detail",
    "project_return_destination_to_canonical_creative_selectors",
    "rehydrate_creative_from_backing_context",
    "release_mission_creative_page_ownership",
    "release_specialized_backing_owner_for_creative_return",
    "resolve_entry_jam_entry_mode",
    "resolve_open_backing_entry_mode",
    "render_source_context_debug",
    "render_source_ownership_dev_table",
    "source_ownership_diagnostics_enabled",
    "restore_practice_source_display_key",
    "restore_session_widgets_from_backing_context",
    "restore_sbi_song_source_from_backing_context",
    "align_legacy_workflow_owner_to_pointer",
    "ensure_sbi_source_before_song_workflow",
    "backing_context_is_sbi_custom",
    "return_to_catalog_song_backing_label",
    "return_to_source_button_label",
    "seal_creative_return_context_from_backing",
    "set_backing_open_intent",
    "set_backing_open_provenance",
    "set_key_transition_intent",
    "peek_key_transition_intent",
    "snapshot_practice_source_display_key",
    "target_page_for_backing_context",
]
