"""Minimum Composition → Songs / Karaoke ownership bridge.

Keeps Composition Studio documents (UUID library) as a first-class music
source without converting them into Catalog or Custom songs.

Scope: pick_key identity, Songs listing/activation, chart/backing projection,
Karaoke activation. Not a Composition Studio editor rewrite.
"""

from __future__ import annotations

import copy
from typing import Any, Callable

from composition_document import (
    deep_copy_document,
    document_summary_line,
    harmony_edit_target,
    ordered_sections,
    playback_globals,
    touch_composition,
)
from composition_session_state import (
    COMPOSER_ACTIVE_KEY,
    COMPOSER_LIBRARY_KEY,
    get_active_document,
    list_library_documents,
    load_library_document,
    save_document_to_library,
    set_active_document,
)

SOURCE_COMPOSITION = "composition_song"
SONG_PICKER_SOURCE_COMPOSITION = "Composition"
GENERIC_COMPOSITION_TITLE = "My Composition"
GENERIC_COMPOSITION_KEY = "C"
COMPOSITION_PICK_PREFIX = "composition::"
COMPOSITION_RECENT_IDS_KEY = "composition_recent_active_ids"
PENDING_COMPOSITION_ACTIVE_SONG_KEY = "_pending_composition_active_song_activation"
COMPOSITION_SONGS_SOURCE_READY_KEY = "_composition_songs_source_ready"
# Songs → Composition Studio Edit: selected library UUID must win over last-active snapshot.
PENDING_COMPOSER_STUDIO_EDIT_ID_KEY = "_pending_composer_studio_edit_document_id"
# Which Studio step to open on with that handoff ("lyrics" for Add Lyrics). Applied once, after the
# exact document has been reloaded, so it lands on THAT song and nowhere else.
PENDING_COMPOSER_OPEN_PHASE_KEY = "_pending_composer_open_phase"
# Songs New Song / Studio Start new song: empty seed must win over workspace restore.
PENDING_COMPOSER_NEW_SONG_KEY = "_pending_composer_new_song"


def composition_pick_key_for(doc: dict[str, Any] | None) -> str:
    """Stable pick_key for a Composition document (UUID-owned)."""
    if not isinstance(doc, dict):
        return ""
    doc_id = str(doc.get("id") or "").strip()
    if not doc_id:
        return ""
    return f"{COMPOSITION_PICK_PREFIX}{doc_id}"


def composition_id_from_pick_key(pick_key: str) -> str:
    pk = str(pick_key or "").strip()
    if not pk.startswith(COMPOSITION_PICK_PREFIX):
        return ""
    return pk.removeprefix(COMPOSITION_PICK_PREFIX).strip()


def is_composition_pick_key(pick_key: str) -> bool:
    return bool(composition_id_from_pick_key(pick_key))


def mark_composition_songs_source_ready(session_state: dict[str, Any]) -> None:
    session_state[COMPOSITION_SONGS_SOURCE_READY_KEY] = True


def composition_songs_source_ready(session_state: dict[str, Any]) -> bool:
    return bool(session_state.get(COMPOSITION_SONGS_SOURCE_READY_KEY, True))


def ensure_composition_library_hydrated(session_state: dict[str, Any]) -> dict[str, Any]:
    """Ensure ``composer_saved_compositions`` is available outside Composition Studio.

    Prefer live session library; else hydrate from durable
    ``composition_workspace_state.library``; else fall back to the composer page
    snapshot (recovery/compatibility) without fully restoring composer UI widgets.
    """
    canonical = session_state.get("composition_workspace_state") or {}
    deleted = set(session_state.get("composer_deleted_document_ids") or [])
    if isinstance(canonical, dict):
        deleted.update(canonical.get("deleted_document_ids") or [])
    active = session_state.get(COMPOSER_ACTIVE_KEY)
    if isinstance(active, dict) and str(active.get("id") or "") in deleted:
        session_state.pop(COMPOSER_ACTIVE_KEY, None)
    live = session_state.get(COMPOSER_LIBRARY_KEY)
    if isinstance(live, dict):
        for sid, doc in list(live.items()):
            if sid in deleted or (isinstance(doc, dict) and str(doc.get("id") or "") in deleted):
                live.pop(sid, None)
    lib = session_state.get(COMPOSER_LIBRARY_KEY)
    if isinstance(lib, dict) and lib:
        mark_composition_songs_source_ready(session_state)
        return lib

    # Durable workspace library is the authoritative restore path for Songs.
    try:
        from composition_workspace_state_persistence import COMPOSITION_WORKSPACE_STATE_KEY
    except ImportError:
        COMPOSITION_WORKSPACE_STATE_KEY = "composition_workspace_state"
    ws = session_state.get(COMPOSITION_WORKSPACE_STATE_KEY)
    if isinstance(ws, dict):
        ws_lib = ws.get("library")
        if isinstance(ws_lib, dict) and ws_lib:
            session_state[COMPOSER_LIBRARY_KEY] = {sid: copy.deepcopy(doc) for sid, doc in ws_lib.items() if sid not in deleted and isinstance(doc, dict) and str(doc.get("id") or "") not in deleted}
            if COMPOSER_ACTIVE_KEY not in session_state or not isinstance(
                session_state.get(COMPOSER_ACTIVE_KEY), dict
            ):
                ws_active = ws.get("active_document")
                if isinstance(ws_active, dict) and str(ws_active.get("id") or "") not in deleted:
                    session_state[COMPOSER_ACTIVE_KEY] = copy.deepcopy(ws_active)
            mark_composition_songs_source_ready(session_state)
            return session_state[COMPOSER_LIBRARY_KEY]

    if isinstance(ws, dict) and ws.get("library_initialized"):
        # A confirmed empty library is not permission to resurrect a page snapshot.
        session_state.setdefault(COMPOSER_LIBRARY_KEY, {})
        mark_composition_songs_source_ready(session_state)
        return session_state[COMPOSER_LIBRARY_KEY]
    store = session_state.get("_studio_page_snapshots") or {}
    snap = store.get("composer") if isinstance(store, dict) else None
    if isinstance(snap, dict):
        snap_lib = snap.get(COMPOSER_LIBRARY_KEY)
        if isinstance(snap_lib, dict) and snap_lib:
            session_state[COMPOSER_LIBRARY_KEY] = {sid: copy.deepcopy(doc) for sid, doc in snap_lib.items() if sid not in deleted and isinstance(doc, dict) and str(doc.get("id") or "") not in deleted}
            if COMPOSER_ACTIVE_KEY not in session_state or not isinstance(
                session_state.get(COMPOSER_ACTIVE_KEY), dict
            ):
                snap_active = snap.get(COMPOSER_ACTIVE_KEY)
                if isinstance(snap_active, dict) and str(snap_active.get("id") or "") not in deleted:
                    session_state[COMPOSER_ACTIVE_KEY] = copy.deepcopy(snap_active)
            mark_composition_songs_source_ready(session_state)
            return session_state[COMPOSER_LIBRARY_KEY]

    session_state.setdefault(COMPOSER_LIBRARY_KEY, {})
    mark_composition_songs_source_ready(session_state)
    return session_state[COMPOSER_LIBRARY_KEY] if isinstance(session_state.get(COMPOSER_LIBRARY_KEY), dict) else {}


def find_composition_document(
    session_state: dict[str, Any],
    pick_key_or_id: str,
) -> dict[str, Any] | None:
    """Resolve a composition document by pick_key or raw UUID."""
    ensure_composition_library_hydrated(session_state)
    token = str(pick_key_or_id or "").strip()
    doc_id = composition_id_from_pick_key(token) or token
    if not doc_id:
        return None

    active = get_active_document(session_state)
    if isinstance(active, dict) and str(active.get("id") or "").strip() == doc_id:
        return deep_copy_document(active)

    lib = session_state.get(COMPOSER_LIBRARY_KEY) or {}
    if isinstance(lib, dict):
        doc = lib.get(doc_id)
        if isinstance(doc, dict):
            return deep_copy_document(doc)
        for doc in lib.values():
            if isinstance(doc, dict) and str(doc.get("id") or "").strip() == doc_id:
                return deep_copy_document(doc)
    # Issue 84: the live library can be loaded and still lack a song the saved workspace has. Read only; a song
    # deleted here never comes back.
    ws = session_state.get("composition_workspace_state")
    ws = ws if isinstance(ws, dict) else {}
    deleted = {str(d) for d in session_state.get("composer_deleted_document_ids") or []}
    deleted.update(str(d) for d in ws.get("deleted_document_ids") or [])
    ws_lib = ws.get("library")
    if doc_id not in deleted and isinstance(ws_lib, dict):
        for key, doc in ws_lib.items():
            if key in deleted or not isinstance(doc, dict):
                continue
            if doc_id in (str(key), str(doc.get("id") or "").strip()) and str(doc.get("id") or "") not in deleted:
                return deep_copy_document(doc)
    return None


def composition_source_original_key(doc: dict[str, Any]) -> str:
    """Canonical Composition home/original key for every surface.

    Reads ``global.original_key_center`` only. Practice Key, leftover Catalog
    rows, and display_key must not substitute for this value.
    """
    g = doc.get("global") if isinstance(doc.get("global"), dict) else {}
    token = str((g or {}).get("original_key_center") or "").strip()
    if token:
        return token
    pg = playback_globals(doc)
    return str(pg.get("key_center") or "C").strip() or "C"


def composition_home_key(doc: dict[str, Any]) -> str:
    """Alias of :func:`composition_source_original_key`."""
    return composition_source_original_key(doc)


def resolve_composition_canonical_keys(
    session: dict[str, Any],
    doc: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Original + Practice keys for one Composition UUID.

    A newly activated Composition with no UUID-scoped Practice Key edit
    initializes Practice from Original. Catalog/Custom/Jam leftovers must
    not become this document's Practice Key.
    """
    if not isinstance(doc, dict) or not doc:
        try:
            from composition_session_state import get_active_document

            doc = get_active_document(session) or {}
        except ImportError:
            doc = {}
    if not isinstance(doc, dict) or not doc:
        return "", ""
    home = composition_home_key(doc)
    pick = composition_pick_key_for(doc)
    saved = ""
    try:
        from songs.practice_key_state import get_practice_concert_key

        if pick:
            saved = str(get_practice_concert_key(session, pick, default="") or "").strip()
    except ImportError:
        saved = ""
    meta = session.get("active_song_state")
    if isinstance(meta, dict):
        meta_pick = str(meta.get("pick_key") or "").strip()
        meta_pk = str(meta.get("display_key") or "").strip()
        leftover_custom = bool(
            session.get("_visited_custom_workspace")
            or session.get("_composition_init_from_original")
        )
        user_override = False
        try:
            from songs.practice_key_state import catalog_pick_has_user_practice_key_override

            user_override = catalog_pick_has_user_practice_key_override(session, pick)
        except ImportError:
            pass
        same_pick = bool(pick) and meta_pick == pick
        if (
            same_pick
            and meta_pk
            and (not saved or saved == home)
            and meta_pk != home
            and user_override
            and not leftover_custom
        ):
            saved = meta_pk
            if pick:
                try:
                    from songs.practice_key_state import set_practice_concert_key

                    set_practice_concert_key(
                        session,
                        meta_pk,
                        pick_key=pick,
                        allow_restore_original=True,
                        commit_catalog_practice_key=True,
                    )
                except ImportError:
                    pass
    # Fixed-family mode governs Practice for every owner — never resurrect a
    # parked Composition sticky over the active family member.
    try:
        from practice_key_mode import (
            is_fixed_practice_key_mode,
            resolve_fixed_practice_concert_key_for_owner,
        )

        if is_fixed_practice_key_mode(session):
            # The Composition's own mode, never the mode of a Custom/Catalog owner that
            # is still live while this Composition is being activated or hydrated.
            return home, resolve_fixed_practice_concert_key_for_owner(session, home)
    except ImportError:
        pass
    if saved:
        return home, saved
    return home, home


def hydrate_composition_practice_key(session: dict[str, Any], practice: str) -> str:
    """Align sidebar/concert Practice Key to the Composition UUID authority.

    Never writes Practice Key into the authored Composition Original Key.
    Queues a pending display_key when sidebar widgets are already locked.
    """
    token = str(practice or "").strip()
    if not token:
        return ""
    pick = ""
    try:
        doc = get_active_document(session) or {}
        if isinstance(doc, dict) and doc:
            pick = composition_pick_key_for(doc)
    except Exception:
        pick = str(session.get("active_catalog_pick_key") or "").strip()
    session["concert_key"] = token
    session["_pk_user_commit_token"] = token
    if pick:
        session["_pk_user_commit_pick"] = pick
    try:
        from session_widget_safe import (
            PENDING_DISPLAY_KEY,
            PENDING_DISPLAY_KEY_PICK,
            PENDING_DISPLAY_KEY_SOURCE,
            safe_assign_display_key,
        )

        safe_assign_display_key(session, token, widget_safe=True)
        session[PENDING_DISPLAY_KEY] = token
        session[PENDING_DISPLAY_KEY_SOURCE] = "composition"
        if pick:
            session[PENDING_DISPLAY_KEY_PICK] = pick
    except ImportError:
        session["display_key"] = token
        session["_pending_display_key"] = token
        session["_pending_display_key_source"] = "composition"
        if pick:
            session["_pending_display_key_pick"] = pick
    return token


def commit_composition_owned_practice_key(
    session: dict[str, Any], live_pk: str, *, user_choice: bool = False
) -> str:
    """Persist a Songs/sidebar Practice Key edit onto the loaded Composition UUID.

    ``user_choice`` marks the musician's own edit (sidebar / Backing Practice Key
    widget callbacks). Only that is recorded as the Composition's chosen key;
    the per-rerun display-key sync also lands here, e.g. with a Custom song's
    key while the Custom page loads it.
    """
    token = str(live_pk or "").strip()
    if not token:
        return ""
    try:
        doc = get_active_document(session) or {}
    except Exception:
        doc = {}
    if not isinstance(doc, dict) or not doc:
        return token
    pick = composition_pick_key_for(doc)
    try:
        from songs.practice_key_state import (
            get_practice_concert_key,
            record_composition_practice_key_choice,
            set_practice_concert_key,
        )

        set_practice_concert_key(
            session,
            token,
            pick_key=pick,
            allow_restore_original=True,
            commit_catalog_practice_key=True,
        )
        # The musician's own choice for this Composition survives leaving for a
        # Catalog / Custom song and coming back (only if the write landed).
        if user_choice and pick and str(get_practice_concert_key(session, pick, default="") or "").strip() == token:
            record_composition_practice_key_choice(session, pick, token)
    except ImportError:
        pass
    hydrate_composition_practice_key(session, token)
    return token


def ensure_generic_composition_document(session_state: dict[str, Any]) -> dict[str, Any]:
    """Stable first-pass Composition identity: ``My Composition`` in C.

    Used when Composition is the active music source but no document is
    resolvable — never fall back to Catalog/Custom by title matching.
    """
    from composition_document import apply_section_chords, new_composition_document, parse_chord_paste

    ensure_composition_library_hydrated(session_state)
    active = get_active_document(session_state)
    if isinstance(active, dict) and str(active.get("title") or "").strip() == GENERIC_COMPOSITION_TITLE:
        g = active.get("global") if isinstance(active.get("global"), dict) else {}
        if str((g or {}).get("original_key_center") or "").strip() in ("", GENERIC_COMPOSITION_KEY):
            return deep_copy_document(active)

    lib = session_state.get(COMPOSER_LIBRARY_KEY) or {}
    if isinstance(lib, dict):
        for doc in lib.values():
            if not isinstance(doc, dict):
                continue
            if str(doc.get("title") or "").strip() != GENERIC_COMPOSITION_TITLE:
                continue
            prepared = deep_copy_document(doc)
            set_active_document(session_state, prepared)
            return prepared

    doc = new_composition_document(title=GENERIC_COMPOSITION_TITLE)
    doc["global"]["original_key_center"] = GENERIC_COMPOSITION_KEY
    order = list((doc.get("form") or {}).get("section_order") or [])
    if order:
        try:
            apply_section_chords(doc, order[0], parse_chord_paste("C Am F G"))
        except Exception:
            pass
    prepared = touch_composition(doc)
    save_document_to_library(session_state, prepared)
    set_active_document(session_state, prepared)
    return deep_copy_document(prepared)


def composition_title(doc: dict[str, Any]) -> str:
    return str(doc.get("title") or "Untitled Song").strip() or "Untitled Song"


def composition_artist(_doc: dict[str, Any] | None = None) -> str:
    return "Composition"


def composition_selected_song_record(doc: dict[str, Any]) -> dict[str, Any]:
    pick_key = composition_pick_key_for(doc)
    home = composition_home_key(doc)
    return {
        "pick_key": pick_key,
        "title": composition_title(doc),
        "artist": composition_artist(doc),
        "key": home,
        "source": SOURCE_COMPOSITION,
        "is_custom": False,
        "is_composition": True,
        "composition_id": str(doc.get("id") or "").strip(),
    }


def composition_original_sections(doc: dict[str, Any]) -> dict[str, list]:
    """Project Composition form sections into CPL-shaped ``original_sections``.

    Keys are musician-facing section labels. Chord entries keep Composition
    entry shape so ``sections_to_chord_lists`` / expand helpers work.
    """
    out: dict[str, list] = {}
    used_labels: dict[str, int] = {}
    for sec in ordered_sections(doc):
        sid = str(sec.get("id") or "")
        _, resolved = harmony_edit_target(doc, sid)
        target = resolved if isinstance(resolved, dict) else sec
        label = str(target.get("label") or sec.get("label") or "Section").strip() or "Section"
        count = used_labels.get(label, 0) + 1
        used_labels[label] = count
        key = label if count == 1 else f"{label} {count}"
        chords = copy.deepcopy(target.get("chords") or [])
        if chords:
            out[key] = chords
    return out


def composition_playback_sections(
    doc: dict[str, Any],
    display_key: str,
    *,
    transpose_sections_fn: Any | None = None,
) -> dict[str, list[str]]:
    """The Composition's ordered form as concert-key chord lists.

    The one representation that the chart, Backing generation and the player
    all use. It must not pass through the Custom Progression Lab section schema
    (``ensure_original_structure``): that keeps one key per CPL section name,
    so a repeated form section such as "Verse 2" was dropped and generation
    signed a 4-chord take while the player expected 8.
    """
    from custom_progression_lab import sections_to_chord_lists
    from music_theory import transpose_sections as _transpose_sections

    projected = composition_as_chart_active(doc)
    home = str(composition_home_key(doc) or "").strip() or "C"
    song_data = {
        "key": home,
        "original_key": home,
        "sections": sections_to_chord_lists(projected.get("original_sections") or {}),
        "title": composition_title(doc),
        "source_type": SOURCE_COMPOSITION,
        "is_composition": True,
    }
    target = str(display_key or home).strip() or home
    return dict((transpose_sections_fn or _transpose_sections)(song_data, target) or {})


def composition_song_card_record(doc: dict[str, Any]) -> dict[str, Any]:
    """Songs-page card record for a Composition, carrying its own chord chart.

    The composition owns the authoritative chart; this projects it (concert
    chords in the composition's home key) into the ``sections`` shape the
    card's harmony analysis reads, so the card never claims "no chart" for a
    saved composition that Backing is playing. No second chart is stored.
    """
    from custom_progression_lab import sections_to_chord_lists

    sections = sections_to_chord_lists(composition_original_sections(doc))
    sections = {k: v for k, v in sections.items() if v}
    melody = composition_section_melody_events(doc)
    return {
        "title": composition_title(doc),
        "artist": "Composition",
        "key": composition_home_key(doc),
        "genre": "Auto",
        "source": "Composition",
        "pick_key": composition_pick_key_for(doc),
        "sections": sections,
        "extensions": {"composition_melody_sections": list(melody.keys())},
    }


def composition_as_chart_active(doc: dict[str, Any]) -> dict[str, Any]:
    """CPL-shaped projection for chart/backing — identity stays Composition."""
    pg = playback_globals(doc)
    return {
        "id": str(doc.get("id") or "").strip(),
        "name": composition_title(doc),
        "artist": composition_artist(doc),
        "original_key_center": composition_home_key(doc),
        "user_locked_home_key": True,
        "original_sections": composition_original_sections(doc),
        "bpm": int(pg.get("bpm") or 96),
        "time_signature": str(pg.get("time_signature") or "4/4"),
        "progression_style": str(pg.get("style") or "Pop"),
        "groove_style": str(pg.get("groove") or "Auto"),
        "loops": 2,
        "source": SOURCE_COMPOSITION,
    }


def composition_section_lyrics(doc: dict[str, Any]) -> dict[str, str]:
    """Extract accepted lyrics from each Composition section.

    Returns ``{section_label: raw_text}`` — only sections whose lyrics
    have been saved/accepted in the document.  Unaccepted AI suggestions
    live in session-state only and are deliberately excluded.
    """
    from composition_document import section_has_lyrics

    out: dict[str, str] = {}
    used_labels: dict[str, int] = {}
    for sec in ordered_sections(doc):
        sid = str(sec.get("id") or "")
        _, resolved = harmony_edit_target(doc, sid)
        target = resolved if isinstance(resolved, dict) else sec
        label = str(target.get("label") or sec.get("label") or "Section").strip() or "Section"
        count = used_labels.get(label, 0) + 1
        used_labels[label] = count
        key = label if count == 1 else f"{label} {count}"
        if not section_has_lyrics(target):
            continue
        lyrics_block = target.get("lyrics")
        if not isinstance(lyrics_block, dict):
            continue
        text = str(lyrics_block.get("raw_text") or "").strip()
        if not text:
            lines = lyrics_block.get("lines") or []
            text = "\n".join(str(l) for l in lines if str(l or "").strip()).strip()
        if text:
            out[key] = text
    return out


def composition_section_lyrics_alignment(doc: dict[str, Any]) -> dict[str, dict]:
    """Extract lyrics alignment data from each Composition section.

    Returns ``{section_label: alignment_dict}`` — only sections with
    provisional or confirmed alignment.
    """
    from composition_lyrics_alignment import get_alignment

    out: dict[str, dict] = {}
    used_labels: dict[str, int] = {}
    for sec in ordered_sections(doc):
        sid = str(sec.get("id") or "")
        _, resolved = harmony_edit_target(doc, sid)
        target = resolved if isinstance(resolved, dict) else sec
        label = str(target.get("label") or sec.get("label") or "Section").strip() or "Section"
        count = used_labels.get(label, 0) + 1
        used_labels[label] = count
        key = label if count == 1 else f"{label} {count}"
        alignment = get_alignment(target)
        if alignment.get("status") in {"provisional", "confirmed"}:
            out[key] = alignment
    return out


def composition_section_melody_events(doc: dict[str, Any]) -> dict[str, list]:
    """Extract melody events from each Composition section.

    Returns ``{section_label: [event_dicts]}`` — only sections with
    user-composed melody events.  Empty sections are excluded.
    """
    from composition_document import section_melody_events

    out: dict[str, list] = {}
    used_labels: dict[str, int] = {}
    for sec in ordered_sections(doc):
        sid = str(sec.get("id") or "")
        _, resolved = harmony_edit_target(doc, sid)
        target = resolved if isinstance(resolved, dict) else sec
        label = str(target.get("label") or sec.get("label") or "Section").strip() or "Section"
        count = used_labels.get(label, 0) + 1
        used_labels[label] = count
        key = label if count == 1 else f"{label} {count}"
        events = section_melody_events(target)
        if events:
            out[key] = events
    return out


_OCTAVE_TRANSPOSING_INSTRUMENTS: frozenset[str] = frozenset({
    "tenor sax", "tenor saxophone", "bari sax", "baritone sax",
    "baritone saxophone",
})


def composition_written_pitch_semitones(
    instrument: str,
    session_state: dict[str, Any] | None = None,
) -> int:
    """Full concert-to-written semitone offset for composed melody notation.

    Standard notation convention: tenor sax and bari sax write an octave
    higher than their pitch-class transposition implies.  The app's
    ``semitones_up`` metadata stores pitch-class offsets only (Bb=+2,
    Eb=+9), which is correct for chord-symbol transposition but missing
    the octave for these instruments.  This function adds +12 for
    octave-transposing saxophones so composed melodies display at the
    correct written register.

    When *session_state* is provided, the selected transposing type
    (e.g. "Tenor saxophone (Bb)") is resolved so that generic instrument
    names like "Saxophone" produce the correct offset.
    """
    from instrument_transposition import get_instrument_transposition_simple

    resolved_name = str(instrument or "").strip()
    if session_state is not None:
        try:
            from instrument_transposition import (
                is_transposing_instrument,
                selected_transposing_type,
                semitone_steps_for_label,
            )
            if is_transposing_instrument(resolved_name):
                t_type = selected_transposing_type(session_state, resolved_name)
                if t_type:
                    resolved_name = t_type
                    base = semitone_steps_for_label(t_type)
                    low = t_type.lower()
                    if any(tag in low for tag in _OCTAVE_TRANSPOSING_INSTRUMENTS):
                        return base + 12
                    return base
        except (ImportError, Exception):
            pass
    meta = get_instrument_transposition_simple(resolved_name)
    base = int(meta.get("semitones_up", 0))
    low = resolved_name.lower()
    if any(tag in low for tag in _OCTAVE_TRANSPOSING_INSTRUMENTS):
        return base + 12
    return base


def composition_display_title_for_pick_key(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    fallback_title: str = "",
) -> str:
    doc = find_composition_document(session_state, pick_key)
    if doc:
        return composition_title(doc)
    fb = str(fallback_title or "").strip()
    if fb:
        return fb
    return "Composition song"


def composition_display_artist_for_pick_key(
    session_state: dict[str, Any],
    pick_key: str,
    *,
    fallback_artist: str = "",
) -> str:
    _ = (session_state, pick_key)
    return str(fallback_artist or "").strip() or composition_artist()


def _push_recent_composition_id(session_state: dict[str, Any], doc_id: str) -> None:
    sid = str(doc_id or "").strip()
    if not sid:
        return
    recent = [str(x) for x in (session_state.get(COMPOSITION_RECENT_IDS_KEY) or []) if str(x).strip()]
    recent = [sid] + [x for x in recent if x != sid]
    session_state[COMPOSITION_RECENT_IDS_KEY] = recent[:20]


def set_composition_source(session_state: dict[str, Any]) -> None:
    from songs.music_source import (
        ACTIVE_MUSIC_SOURCE_KEY,
        EXPLICIT_CATALOG_SELECTION_EPOCH_KEY,
        EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY,
        EXPLICIT_MUSIC_SOURCE_CHOICE_KEY,
        SOURCE_COMPOSITION as _SRC_COMPOSITION,
        USER_CATALOG_SOURCE_CHOICE_KEY,
        explicit_music_source_choice,
    )

    session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    # Activating a Composition is itself an explicit user choice and is the
    # newest one, so the prior explicit Catalog / Custom epochs must not keep
    # outranking it. set_custom_source already pops the catalog epoch for the
    # same reason; without the symmetric pop here,
    # explicit_catalog_selection_is_authoritative stayed True for the rest of
    # the session and every owner check treated the previous Catalog song as
    # authoritative over the active Composition -- which is how Creative and
    # Missions kept resolving Say's material while My Composition owned the app.
    session_state.pop(EXPLICIT_CATALOG_SELECTION_EPOCH_KEY, None)
    session_state.pop(EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY, None)
    session_state[ACTIVE_MUSIC_SOURCE_KEY] = SOURCE_COMPOSITION
    if explicit_music_source_choice(session_state) != _SRC_COMPOSITION:
        session_state[EXPLICIT_MUSIC_SOURCE_CHOICE_KEY] = _SRC_COMPOSITION
    mark_composition_songs_source_ready(session_state)
    # Drop stale Custom Backing preference so Songs→Backing cannot revive Custom.
    try:
        from backing_context import (
            BACKING_PREF_CUSTOM,
            clear_backing_source_preference,
            get_backing_source_preference,
        )

        pref = str(get_backing_source_preference(session_state) or "").strip()
        if pref == BACKING_PREF_CUSTOM or pref == "custom":
            clear_backing_source_preference(session_state)
    except Exception:
        session_state.pop("_backing_source_preference", None)
        session_state.pop("backing_source_preference", None)
    # Hydrate Composition Practice Key authority immediately so Custom's live
    # display_key (e.g. E♭) cannot leak into the sidebar before Backing rebuild.
    try:
        from backing_context import build_composition_song_context

        build_composition_song_context(session_state)
    except Exception:
        pass

def is_composition_source(session_state: dict[str, Any]) -> bool:
    from songs.music_source import ACTIVE_MUSIC_SOURCE_KEY
    from songs.state import ACTIVE_CATALOG_PICK_KEY

    if session_state.get(ACTIVE_MUSIC_SOURCE_KEY) == SOURCE_COMPOSITION:
        return True
    pick = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if is_composition_pick_key(pick):
        return True
    meta = session_state.get("active_song_state")
    if isinstance(meta, dict):
        if str(meta.get("music_source") or "") == SOURCE_COMPOSITION:
            return True
        if is_composition_pick_key(str(meta.get("pick_key") or "")):
            return True
    return False


def prepare_composition_backing_handoff(
    session_state: dict[str, Any],
    doc: dict[str, Any],
    *,
    apply_to_session: bool = True,
) -> None:
    """``apply_to_session=False`` (reload): the song's context is set, but its tempo / groove are not queued
    onto Backing -- the saved Backing session, restored next, keeps its own."""
    try:
        from backing_context import (
            apply_backing_context_to_session,
            build_composition_song_context,
            set_backing_context,
        )

        ctx = build_composition_song_context(session_state, doc=doc)
        set_backing_context(session_state, ctx)
        if apply_to_session:
            apply_backing_context_to_session(session_state, ctx)
    except ImportError:
        pass


def commit_composition_active_song(
    st: Any,
    doc: dict[str, Any],
    *,
    invalidate_backing: Callable[[Any], None] | None = None,
    reset_practice_to_original: bool = False,
    restoring_saved_session: bool = False,
) -> dict[str, Any]:
    """Promote a saved Composition document to the global active song.

    ``reset_practice_to_original``: True on explicit source/song switch — clears
    saved Practice Key and uses the Composition document original key.

    ``restoring_saved_session``: a reload re-establishes the same active song. Its identity and Practice Key
    are applied as before, but Backing is not reset to the song's defaults (a generated jam open in Backing
    keeps its Feel, tempo and progression; the song's own Backing keeps its tempo).
    """
    from songs.music_source import (
        note_active_source_change,
        on_active_song_identity_changed,
        sync_song_picker_source_widget,
    )
    from songs.playback_defaults import (
        active_song_sync_id,
        playback_song_id,
    )
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    session = st.session_state
    ensure_composition_library_hydrated(session)
    prepared = touch_composition(deep_copy_document(doc))
    ensure_workflow = None
    try:
        from composition_document import ensure_workflow as _ensure_workflow

        ensure_workflow = _ensure_workflow
    except ImportError:
        pass
    if ensure_workflow is not None:
        ensure_workflow(prepared)

    # Keep library + active document in sync without inventing a new song.
    set_active_document(session, prepared)
    save_document_to_library(session, prepared)

    try:
        from songs.music_source import (
            SOURCE_COMPOSITION as _SRC_COMPOSITION,
            commit_explicit_music_source_choice,
        )

        commit_explicit_music_source_choice(
            session,
            _SRC_COMPOSITION,
            clear_composition_oneshots=False,
        )
    except ImportError:
        pass

    integration = prepared.setdefault("integration", {})
    if isinstance(integration, dict):
        integration["practice_ready"] = True

    selected = composition_selected_song_record(prepared)
    pick_key = str(selected.get("pick_key") or "")
    home_key = composition_home_key(prepared)
    practice_key = home_key
    if reset_practice_to_original:
        # True Composition activation begins a new Practice lifetime at Original
        # (or fixed-family). Clear Catalog/Custom commit tokens that would refuse
        # sealing C# after a recent sidebar D write, then write Composition sticky.
        session.pop("_pk_user_commit_token", None)
        session.pop("_pk_user_commit_at", None)
        session.pop("_pk_user_commit_pick", None)
        try:
            from songs.practice_key_state import (
                reset_practice_key_to_original_on_source_switch,
                set_practice_concert_key,
            )

            practice_key = reset_practice_key_to_original_on_source_switch(
                session,
                pick_key=pick_key,
                original_key=home_key,
            )
            if pick_key:
                set_practice_concert_key(
                    session,
                    practice_key,
                    pick_key=pick_key,
                    allow_restore_original=True,
                )
        except ImportError:
            practice_key = home_key
        try:
            from session_widget_safe import reconcile_practice_key_fields

            reconcile_practice_key_fields(session, authoritative=practice_key)
        except ImportError:
            session["concert_key"] = practice_key
            session["_pending_display_key"] = practice_key
        # Mirror Custom's leave-Catalog seal so a locked widget cannot keep
        # Catalog/Custom D as the live Practice Key for this activation.
        session["concert_key"] = practice_key
        if not session.get("_streamlit_widgets_locked_this_run"):
            session["display_key"] = practice_key
            session.pop("_pending_display_key", None)
        else:
            session["_pending_display_key"] = practice_key
        try:
            from active_song_transition import mark_committed_active_song_change

            mark_committed_active_song_change(session)
        except ImportError:
            pass
    else:
        try:
            from practice_key_mode import resolve_practice_concert_key_for_song

            practice_key = resolve_practice_concert_key_for_song(
                session,
                home_key,
                pick_key=pick_key,
                fallback=home_key,
            )
        except ImportError:
            pass
        try:
            _home, practice_key = resolve_composition_canonical_keys(session, prepared)
        except Exception:
            pass

    # Stamp ownership BEFORE widget/key hydration. Mid-render Streamlit locks on
    # display_key / radio must never leave a lingering custom:: pick while the
    # Composition radio is already selected (Custom → Composition after refresh).
    session[SELECTED_SONG_STATE_KEY] = selected
    if pick_key:
        session[ACTIVE_CATALOG_PICK_KEY] = pick_key
    _push_recent_composition_id(session, str(prepared.get("id") or ""))

    set_composition_source(session)
    try:
        from songs.music_source import (
            assign_song_picker_source_widget,
            song_picker_composition_option_label,
        )

        assign_song_picker_source_widget(session, song_picker_composition_option_label())
    except Exception:
        try:
            from session_widget_safe import safe_session_assign

            safe_session_assign(
                session,
                "song_picker_active_source",
                "🪶 Composition",
                widget_safe=True,
            )
        except Exception:
            pass

    try:
        sync_song_picker_source_widget(session, force=True)
    except Exception:
        pass

    pg = playback_globals(prepared)
    default_bpm = int(pg.get("bpm") or 96)
    default_groove = str(pg.get("groove") or "Auto")
    default_meter = str(pg.get("time_signature") or "4/4")
    song_id = playback_song_id(
        is_custom=False,
        song_title=composition_title(prepared),
        song_artist=composition_artist(prepared),
        custom_revision=str(prepared.get("id") or ""),
    )
    sync_id = active_song_sync_id(pick_key=pick_key, playback_song_id=song_id, is_custom=False)

    def _invalidate(st_like: Any) -> None:
        if invalidate_backing is not None:
            invalidate_backing(st_like)
        else:
            try:
                from songs.key_state import invalidate_backing_cache

                invalidate_backing_cache(st_like)
            except ImportError:
                pass

    try:
        on_active_song_identity_changed(
            st,
            pick_key=pick_key,
            title=str(selected.get("title") or ""),
            artist=str(selected.get("artist") or ""),
            original_key=home_key,
            is_custom=False,
            sync_id=sync_id,
            default_bpm=default_bpm,
            default_groove=default_groove,
            default_meter=default_meter,
            display_key=practice_key,
            custom_revision=str(prepared.get("id") or ""),
            song_data=composition_as_chart_active(prepared),
            invalidate_backing=_invalidate,
            force_reset=True,
            keep_restored_backing=restoring_saved_session,
        )
        note_active_source_change(st, invalidate_backing=_invalidate)
    except Exception as exc:
        # Ownership stamps above must survive key/widget hydration failures.
        session["_composition_commit_identity_error"] = f"{type(exc).__name__}: {exc}"
    if pick_key:
        session[ACTIVE_CATALOG_PICK_KEY] = pick_key
        session[SELECTED_SONG_STATE_KEY] = selected

    prepare_composition_backing_handoff(session, prepared, apply_to_session=not restoring_saved_session)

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
            "music_source": SOURCE_COMPOSITION,
            "composition_id": str(prepared.get("id") or ""),
            "composition_title": composition_title(prepared),
            "composition_home_key": home_key,
        }
        write_canonical_active_song_state(
            session,
            ctx,
            reason="composition_active_song",
            local_edit=True,
        )
        sync_active_song_to_canonical(session)
    except ImportError:
        pass

    try:
        from songs.state import persist_music_local_state

        # Must bypass startup song_edit suppression so Custom→Composition
        # ownership survives refresh / next-run disk restore.
        persist_music_local_state(st, save_reason="music_source_switch")
    except TypeError:
        try:
            from songs.state import persist_music_local_state

            st.session_state["_music_persist_save_reason"] = "music_source_switch"
            persist_music_local_state(st)
        except ImportError:
            pass
    except ImportError:
        pass

    try:
        from music_persistent_state import clear_music_ephemeral_default_song

        clear_music_ephemeral_default_song(session)
    except ImportError:
        pass

    return prepared


def activate_composition_by_pick_key(
    st: Any,
    pick_key: str,
    *,
    invalidate_backing: Callable[[Any], None] | None = None,
    restore: bool = False,
) -> bool:
    doc = find_composition_document(st.session_state, pick_key)
    if not doc:
        return False
    prior = str(st.session_state.get("active_catalog_pick_key") or "").strip()
    target = str(pick_key or "").strip()
    # True Composition activation (new pick / leaving Catalog or Custom) starts at
    # Original/Home — do not resurrect sticky from a prior activation lifetime.
    # Same-pick re-activate while Composition remains Global Active keeps sticky
    # (continuous owner lifetime). Temporary SBI Composition never enters here.
    reset = bool(not prior or prior != target)
    # Rule A (user, 2026-11-29): the same Composition picked again in its library starts at its Original too.
    try:
        from songs.practice_key_state import song_selection_intent_for

        if song_selection_intent_for(st.session_state, target):
            reset = True
    except ImportError:
        pass
    if restore:
        # Restoring a saved session (refresh / reboot) is not an activation. It
        # runs on an empty session, so ``prior`` is empty and this was being
        # classified as a brand-new activation: the Composition's saved Practice
        # Key (Eb) was reset to its Original (C) on every refresh. The restore
        # caller re-applied the saved key afterwards, which made the visible
        # result race between Eb and C. Boot is distinguished explicitly here
        # rather than inferred.
        reset = False
    commit_composition_active_song(
        st,
        doc,
        invalidate_backing=invalidate_backing,
        reset_practice_to_original=reset,
        # The same song coming back on a reload keeps the restored Backing. A restore that changes the song
        # mid-session (another device chose a different one) is a real song change and still resets it.
        restoring_saved_session=bool(restore) and not (prior and prior != target),
    )
    return True


def queue_composition_active_song_activation(st: Any, doc_id: str) -> None:
    """Queue a Composition document id for activation on the next safe run phase.

    Prefer :func:`activate_composition_song_from_library` for Songs library clicks —
    that path establishes source+pick+key atomically in the same transition.
    """
    session = st.session_state
    session[PENDING_COMPOSITION_ACTIVE_SONG_KEY] = str(doc_id or "").strip()
    # Mark intentional Composition activate so stale Catalog leave stamps cannot
    # silently discard the queue (pop-then-return-False used to lose the pick).
    session["_composition_activation_from_songs_library"] = True


def activate_composition_song_from_library(
    st: Any,
    doc_id: str,
    *,
    invalidate_backing: Callable[[Any], None] | None = None,
) -> bool:
    """Atomic Songs → Composition song selection: source + pick + document key.

    Clears stale Catalog leave stamps so Practice/Backing chart gates never see
    ``pick_key=catalog`` while the UI already shows Composition.
    """
    token = str(doc_id or "").strip()
    if not token:
        return False
    session = st.session_state
    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(session, "select")
    except Exception:
        pass
    try:
        from songs.music_source import (
            SOURCE_COMPOSITION,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            commit_explicit_music_source_choice,
        )

        session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
        commit_explicit_music_source_choice(
            session,
            SOURCE_COMPOSITION,
            clear_composition_oneshots=False,
        )
    except ImportError:
        session.pop("_user_chose_catalog_music_source", None)
    session.pop(PENDING_COMPOSITION_ACTIVE_SONG_KEY, None)
    session.pop("_composition_activation_from_songs_library", None)
    pick = token if token.startswith("composition::") else f"composition::{token}"
    # Rule A (user, 2026-11-29): a Composition picked in its library starts at its Original (home) key.
    try:
        from songs.practice_key_state import clear_song_selection_intent, set_song_selection_intent

        set_song_selection_intent(session, pick, "composition")
    except ImportError:
        clear_song_selection_intent = None  # type: ignore[assignment]
    try:
        return bool(
            activate_composition_by_pick_key(
                st,
                pick,
                invalidate_backing=invalidate_backing,
            )
        )
    finally:
        if clear_song_selection_intent is not None:
            clear_song_selection_intent(session)


def apply_pending_composition_active_song_activation_before_widgets(st: Any) -> bool:
    session = st.session_state
    pending = str(session.get(PENDING_COMPOSITION_ACTIVE_SONG_KEY) or "").strip()
    if not pending:
        return False
    from_library = bool(session.get("_composition_activation_from_songs_library"))
    try:
        from songs.music_source import (
            SOURCE_CATALOG,
            SOURCE_CUSTOM,
            SONG_PICKER_ACTIVE_SOURCE_KEY,
            SONG_PICKER_SOURCE_CATALOG,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            explicit_music_source_choice,
            picker_choice_is_custom,
            picker_composition_mode,
        )

        # Live Songs radio is the only leave signal that may discard a queue.
        # Stale USER_CATALOG / explicit Catalog after a Composition library click
        # must not permanently drop the pending id (previous pop-then-abort bug).
        if SONG_PICKER_ACTIVE_SOURCE_KEY in session:
            live = str(session.get(SONG_PICKER_ACTIVE_SOURCE_KEY) or "").strip()
            if live and (
                live == SONG_PICKER_SOURCE_CATALOG
                or ("Song Selection" in live and "Composition" not in live)
                or picker_choice_is_custom(live)
            ):
                session.pop(PENDING_COMPOSITION_ACTIVE_SONG_KEY, None)
                session.pop("_composition_activation_from_songs_library", None)
                return False
        if not from_library and not picker_composition_mode(session):
            explicit = explicit_music_source_choice(session)
            if explicit in {SOURCE_CATALOG, SOURCE_CUSTOM} or session.get(
                USER_CATALOG_SOURCE_CHOICE_KEY
            ):
                # Keep pending — chart gate / next Composition remount may still
                # honor it once leave stamps clear. Do not pop.
                return False
        # Intentional Composition activate outranks leftover Catalog leave stamps.
        session.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
    except ImportError:
        pass
    session.pop(PENDING_COMPOSITION_ACTIVE_SONG_KEY, None)
    session.pop("_composition_activation_from_songs_library", None)
    try:
        from songs.key_state import invalidate_backing_cache

        invalidate = invalidate_backing_cache
    except ImportError:
        invalidate = None
    pick = pending if pending.startswith("composition::") else f"composition::{pending}"
    return activate_composition_by_pick_key(st, pick, invalidate_backing=invalidate)


def list_composition_songs_for_picker(session_state: dict[str, Any]) -> list[dict[str, Any]]:
    ensure_composition_library_hydrated(session_state)
    rows = list_library_documents(session_state)
    recent = [str(x) for x in (session_state.get(COMPOSITION_RECENT_IDS_KEY) or []) if str(x)]
    by_id = {str(d.get("id") or ""): d for d in rows if str(d.get("id") or "")}
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rid in recent:
        doc = by_id.get(rid)
        if doc:
            ordered.append(doc)
            seen.add(rid)
    for doc in rows:
        sid = str(doc.get("id") or "")
        if sid and sid not in seen:
            ordered.append(doc)
    return ordered


def composition_row_summary(doc: dict[str, Any]) -> str:
    try:
        return document_summary_line(doc)
    except Exception:
        return composition_home_key(doc)


def navigate_new_composition_song(st: Any) -> None:
    """Open Composition Studio for a new song (no fake Songs-page object)."""
    from composition_document import new_composition_document
    from composition_session_state import COMPOSER_NEEDS_SEED_KEY

    ensure_composition_library_hydrated(st.session_state)
    # Leave an empty seed state; Studio owns creation UX.
    st.session_state.pop(COMPOSER_ACTIVE_KEY, None)
    st.session_state[COMPOSER_NEEDS_SEED_KEY] = True
    st.session_state.pop(PENDING_COMPOSER_STUDIO_EDIT_ID_KEY, None)
    st.session_state[PENDING_COMPOSER_NEW_SONG_KEY] = True
    # Soft-touch a placeholder only if Studio requires an object; prefer seed flow.
    _ = new_composition_document
    try:
        from studio_nav_history import navigate_studio_page

        navigate_studio_page(st.session_state, "composer")
    except ImportError:
        st.session_state["studio_page"] = "composer"


def apply_pending_composer_new_song(session_state: dict[str, Any]) -> bool:
    """Re-apply explicit new-song seed after Composition workspace restore.

    ``prepare_composition_workspace_for_render`` projects the last active
    document, which would hide Welcome after Songs New Song or Studio
    Start new song. The oneshot must win.
    """
    if not session_state.pop(PENDING_COMPOSER_NEW_SONG_KEY, False):
        return False
    from composition_session_state import COMPOSER_ACTIVE_KEY, COMPOSER_NEEDS_SEED_KEY

    try:
        from composition_library import preserve_active_document

        preserve_active_document(session_state)  # the previous draft must stay in the library
    except Exception:
        pass
    session_state.pop(COMPOSER_ACTIVE_KEY, None)
    session_state[COMPOSER_NEEDS_SEED_KEY] = True
    try:
        from composition_workspace_state_persistence import COMPOSITION_WORKSPACE_STATE_KEY

        meta = session_state.get(COMPOSITION_WORKSPACE_STATE_KEY)
        if isinstance(meta, dict):
            cleared = dict(meta)
            cleared["active_document"] = None
            cleared["needs_seed"] = True
            session_state[COMPOSITION_WORKSPACE_STATE_KEY] = cleared
    except ImportError:
        pass
    return True


def apply_pending_composer_studio_edit(session_state: dict[str, Any]) -> bool:
    """Re-apply Songs Edit handoff after composer page-snapshot restore.

    ``handle_studio_page_transition`` restores the last composer snapshot, which
    can be a *different* saved song than the one the user just chose to edit.
    The selected library UUID must win.
    """
    pending = str(session_state.pop(PENDING_COMPOSER_STUDIO_EDIT_ID_KEY, "") or "").strip()
    phase = str(session_state.pop(PENDING_COMPOSER_OPEN_PHASE_KEY, "") or "").strip()
    if not pending:
        return False
    doc_id = composition_id_from_pick_key(pending) or pending
    if not doc_id:
        return False
    loaded = load_library_document(session_state, doc_id)
    ok = isinstance(loaded, dict) and str(loaded.get("id") or "").strip() == doc_id
    if ok and phase:
        from composition_document import set_workflow_phase
        from composition_session_state import get_active_document

        # Which step is open is navigation, not content: set it on the loaded document in place,
        # without touching its modified time or saving it.
        active = get_active_document(session_state)
        if isinstance(active, dict) and str(active.get("id") or "").strip() == doc_id:
            set_workflow_phase(active, phase)
    return ok


def resolve_songs_composition_edit_id(session_state: dict[str, Any]) -> str:
    """Resolve the Songs-selected Composition UUID for Studio Edit.

    Prefers the active card's ``composition_id``, then ``composition::<uuid>``.
    """
    sel = session_state.get("selected_song") or {}
    if not isinstance(sel, dict):
        sel = {}
    doc_id = str(sel.get("composition_id") or "").strip()
    if doc_id:
        return doc_id
    nested = composition_id_from_pick_key(str(sel.get("pick_key") or ""))
    if nested:
        return nested
    pk = str(session_state.get("active_catalog_pick_key") or "").strip()
    return composition_id_from_pick_key(pk)


def open_saved_composition_for_studio_edit(st: Any, doc_id_or_pick: str, *, phase: str = "") -> bool:
    """Songs → Composition Studio: open the exact saved library document.

    Loads ``composition::<uuid>`` via the canonical library helper, installs it
    as the active Studio document, seals the composer page snapshot so navigation
    restore cannot resurrect the last-active song, then routes to Studio.

    Does not mint a new UUID, copy card metadata into a new document, or write
    the Songs Practice Key into the saved Composition.
    """
    session = st.session_state
    ensure_composition_library_hydrated(session)
    token = str(doc_id_or_pick or "").strip()
    doc_id = composition_id_from_pick_key(token) or token
    if not doc_id:
        return False
    loaded = load_library_document(session, doc_id)
    if not isinstance(loaded, dict) or str(loaded.get("id") or "").strip() != doc_id:
        return False
    session[PENDING_COMPOSER_STUDIO_EDIT_ID_KEY] = doc_id
    if phase:
        session[PENDING_COMPOSER_OPEN_PHASE_KEY] = str(phase)
    else:
        session.pop(PENDING_COMPOSER_OPEN_PHASE_KEY, None)
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session, "composer")
    except ImportError:
        pass
    try:
        from studio_nav_history import navigate_studio_page

        navigate_studio_page(session, "composer")
    except ImportError:
        session["studio_page"] = "composer"
    return True
