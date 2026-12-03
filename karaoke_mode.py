"""Karaoke / Vocal Performance Mode for the AI Music Practice Coach.

When the active instrument is ``Voice`` (or one of its aliases), the app
shifts into a karaoke-oriented experience: voice-aware wording on the
Backing Track page, a lightweight Performance Setlist on Song Selection,
and automatic transitions between queued songs.

Design notes:

* All state lives in :mod:`streamlit.session_state` under stable string
  keys defined here. **No** module in this package may import the main
  ``streamlit_music_practice_app`` module - this file is pure state +
  helpers so it can be imported by any page.
* Queue entries are structured dicts with a unique ``entry_id``. The same
  song (``pick_key``) may appear multiple times; each row owns its own
  Practice Key snapshot and optional play count.
* Legacy persisted queues of bare ``pick_key`` strings are normalized on
  read so older sessions still load.
* The pending / advance pattern mirrors the other ``_pending_*`` keys in
  the app (e.g. ``_pending_backing_single_section``).
"""

from __future__ import annotations

import copy
import uuid
from typing import Any, Iterable, Mapping

# ---------------------------------------------------------------------------
# Voice instrument aliases
# ---------------------------------------------------------------------------

VOICE_INSTRUMENT_ALIASES: frozenset[str] = frozenset(
    {"voice", "vocals", "vocal", "singer", "vocalist", "karaoke"}
)


def _state(session_state: Any) -> Any:
    """``session_state``, or ``{}`` for None.

    Not ``session_state or {}``: the truth test of st.session_state calls its
    ``__len__``, which builds a filtered copy of the whole session. These
    helpers run many times per Karaoke rerun, and that copying measured about a
    third of every Karaoke Backing run (the old song stayed on screen while it
    ran).
    """
    return {} if session_state is None else session_state


def is_voice_mode(session_state: Any) -> bool:
    """Return ``True`` when the active instrument is Voice (or an alias)."""
    instrument = str(_state(session_state).get("instrument") or "").strip().lower()
    if not instrument:
        return False
    return instrument in VOICE_INSTRUMENT_ALIASES


# ---------------------------------------------------------------------------
# Session-state keys
# ---------------------------------------------------------------------------

KARAOKE_QUEUE_KEY = "karaoke_queue"
"""``list[dict]`` of karaoke entries (legacy ``list[str]`` still accepted)."""

KARAOKE_SESSION_ACTIVE_KEY = "karaoke_session_active"
KARAOKE_SESSION_INDEX_KEY = "karaoke_session_index"
KARAOKE_AUTO_ADVANCE_KEY = "karaoke_auto_advance"
PENDING_KARAOKE_ADVANCE_KEY = "_pending_karaoke_advance"
KARAOKE_SONG_ENDED_KEY = "_karaoke_song_ended"
KARAOKE_TRANSITION_LABEL_KEY = "_karaoke_transition_label"
KARAOKE_COUNTDOWN_KEY = "karaoke_countdown_enabled"
KARAOKE_COUNTDOWN_SECONDS_KEY = "karaoke_countdown_seconds"
KARAOKE_SHOW_CHORDS_KEY = "karaoke_show_chords"
KARAOKE_LYRIC_COLOR_KEY = "karaoke_lyric_color"
PENDING_KARAOKE_AUTO_GENERATE_KEY = "_pending_karaoke_auto_generate"
#: Set when the final song finished (or Next was pressed on it): the set stays open on that song,
#: playback is stopped, and nothing repeats the set (user contract 2026-12-02).
KARAOKE_SET_COMPLETE_KEY = "_karaoke_set_complete"
# One-shot: the next Backing render starts the Now Singing song at its own tempo.
KARAOKE_TEMPO_RESET_PENDING_KEY = "_karaoke_tempo_reset_pending"
# Bumped on every singing transition so a late outgoing WAV cannot install.
KARAOKE_PLAYBACK_GENERATION_KEY = "_karaoke_playback_generation"
# Carries an open Lead Sheet across a singing transition (a new Backing source).
KARAOKE_SHEET_FOLLOW_KEY = "_karaoke_sheet_follow"
KARAOKE_ENTRY_PLAYS_LEFT_KEY = "_karaoke_entry_plays_left"
"""Remaining playthroughs for the current entry (includes the current play)."""

KARAOKE_ACTIVE_ENTRY_ID_KEY = "_karaoke_active_entry_id"
KARAOKE_EDITING_ENTRY_ID_KEY = "_karaoke_editing_entry_id"
KARAOKE_EDITING_PICK_KEY = "_karaoke_editing_pick_key"
#: The Lead Sheet choice made DURING a set, carried across its songs (Backing reads it when the
#: next song's source is initialised). Set-scoped: a fresh set and End Set both start clean.
KARAOKE_SET_LEAD_SHEET_OPEN_KEY = "_karaoke_set_lead_sheet_open"
"""Pick key the user was editing on the Songs page before karaoke overrode the active song."""

PENDING_KARAOKE_LYRICS_NAV_KEY = "_pending_karaoke_lyrics_nav"
"""Deferred navigation flag: dict with pick_key, entry_id, target_page. Consumed pre-render."""

PENDING_KARAOKE_ENTRY_ACTIVATION_KEY = "_pending_karaoke_entry_activation"
"""Setlist row click: the entry to make Now Editing. Consumed pre-render, before widgets."""

# After a cold reboot / refresh, an active karaoke session may restore its
# queue index and entry identity, but audio always restarts from the start
# of that entry (no mid-song resume). Prefer safe restart over fragile
# playback-state restoration.
KARAOKE_SESSION_RESUME_POLICY = "restart_entry_from_start"


# ---------------------------------------------------------------------------
# Entry model
# ---------------------------------------------------------------------------


def _new_entry_id() -> str:
    return str(uuid.uuid4())


def _infer_source(pick_key: str) -> str:
    pk = str(pick_key or "")
    if pk.startswith("custom::"):
        return "custom_progression"
    if pk.startswith("composition::"):
        return "composition_song"
    return "catalog_song"


def normalize_karaoke_entry(
    raw: Any,
    *,
    practice_key: str = "",
    play_count: int = 1,
    title: str = "",
    artist: str = "",
) -> dict[str, Any] | None:
    """Normalize a legacy pick_key string or entry dict into a karaoke entry."""
    if isinstance(raw, str):
        pick_key = raw.strip()
        if not pick_key:
            return None
        return {
            "entry_id": _new_entry_id(),
            "pick_key": pick_key,
            "source": _infer_source(pick_key),
            "practice_key": str(practice_key or "").strip(),
            "play_count": max(1, int(play_count or 1)),
            "title": str(title or "").strip(),
            "artist": str(artist or "").strip(),
            "bpm": 0,
            "groove": "",
            "meter": "",
        }
    if not isinstance(raw, dict):
        return None
    pick_key = str(raw.get("pick_key") or "").strip()
    if not pick_key:
        return None
    try:
        plays = max(1, int(raw.get("play_count") or play_count or 1))
    except (TypeError, ValueError):
        plays = 1
    entry_id = str(raw.get("entry_id") or "").strip() or _new_entry_id()
    source = str(raw.get("source") or "").strip() or _infer_source(pick_key)
    try:
        bpm = int(raw.get("bpm") or 0)
    except (TypeError, ValueError):
        bpm = 0
    return {
        "entry_id": entry_id,
        "pick_key": pick_key,
        "source": source,
        "practice_key": str(raw.get("practice_key") or practice_key or "").strip(),
        "play_count": plays,
        "title": str(raw.get("title") or title or "").strip(),
        "artist": str(raw.get("artist") or artist or "").strip(),
        "bpm": bpm if bpm > 0 else 0,
        # An explicit Feel / meter chosen while this entry was sung ("" = the
        # song's own). Never the set's or Now Editing's.
        "groove": str(raw.get("groove") or "").strip(),
        "meter": str(raw.get("meter") or "").strip(),
    }


def normalize_karaoke_queue(raw: Any) -> list[dict[str, Any]]:
    """Upgrade legacy ``list[str]`` queues and drop invalid rows."""
    out: list[dict[str, Any]] = []
    for item in list(raw or []):
        entry = normalize_karaoke_entry(item)
        if entry:
            out.append(entry)
    return out


def _write_queue(session_state: Any, queue: list[dict[str, Any]]) -> None:
    session_state[KARAOKE_QUEUE_KEY] = [copy.deepcopy(e) for e in queue]


def get_queue(session_state: Any) -> list[dict[str, Any]]:
    """Return a normalized copy of the karaoke queue (structured entries)."""
    raw = _state(session_state).get(KARAOKE_QUEUE_KEY)
    normalized = normalize_karaoke_queue(raw)
    # Persist upgrade in-place so later code and disk see entry dicts.
    if isinstance(raw, list) and (
        len(raw) != len(normalized)
        or any(not isinstance(x, dict) for x in raw)
        or any(not str((x or {}).get("entry_id") or "").strip() for x in raw if isinstance(x, dict))
    ):
        _write_queue(session_state, normalized)
    reconcile_karaoke_session_after_restore(session_state)
    return [copy.deepcopy(e) for e in normalized]


def reconcile_karaoke_session_after_restore(session_state: Any) -> None:
    """Keep restored session index safe; never invent mid-song audio resume.

    Queue + entry Practice Keys survive refresh. If a session was active,
    we keep the entry index when valid so Start/Voice can continue the
    setlist from that row — audio always restarts from the entry start
    (``KARAOKE_SESSION_RESUME_POLICY``).
    """
    if session_state is None or (isinstance(session_state, dict) and not session_state):
        return
    queue = normalize_karaoke_queue(session_state.get(KARAOKE_QUEUE_KEY))
    if not queue:
        if session_state.get(KARAOKE_SESSION_ACTIVE_KEY):
            stop_session(session_state)
        return
    if not session_state.get(KARAOKE_SESSION_ACTIVE_KEY):
        return
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    if idx < 0 or idx >= len(queue):
        session_state[KARAOKE_SESSION_INDEX_KEY] = 0
        idx = 0
    entry = queue[idx]
    session_state[KARAOKE_ACTIVE_ENTRY_ID_KEY] = str(entry.get("entry_id") or "")
    session_state["_karaoke_active_pick_key"] = str(entry.get("pick_key") or "")
    if KARAOKE_ENTRY_PLAYS_LEFT_KEY not in session_state:
        try:
            plays = max(1, int(entry.get("play_count") or 1))
        except (TypeError, ValueError):
            plays = 1
        session_state[KARAOKE_ENTRY_PLAYS_LEFT_KEY] = plays


def get_queue_pick_keys(session_state: Any) -> list[str]:
    return [str(e.get("pick_key") or "") for e in get_queue(session_state)]


def queue_length(session_state: Any) -> int:
    return len(get_queue(session_state))


def entry_by_id(session_state: Any, entry_id: str) -> dict[str, Any] | None:
    eid = str(entry_id or "").strip()
    if not eid:
        return None
    for entry in get_queue(session_state):
        if str(entry.get("entry_id") or "") == eid:
            return copy.deepcopy(entry)
    return None


def is_in_queue(session_state: Any, pick_key: str) -> bool:
    """True if *any* entry uses this pick_key (duplicates still count as in-queue)."""
    return bool(pick_key) and pick_key in get_queue_pick_keys(session_state)


def count_pick_key_in_queue(session_state: Any, pick_key: str) -> int:
    pk = str(pick_key or "")
    return sum(1 for e in get_queue(session_state) if str(e.get("pick_key") or "") == pk)


def _snapshot_practice_key(session_state: Any, pick_key: str) -> str:
    """Capture the live Practice Concert Key for a new karaoke entry."""
    try:
        from songs.practice_key_state import get_practice_concert_key

        saved = get_practice_concert_key(session_state, pick_key, default="")
        if saved:
            return str(saved).strip()
    except Exception:
        pass
    # The live key is only this song's when this song is the active one and the value is not the one the previous
    # song left behind (user, 2026-11-29: a setlist entry must not take the previous entry's key). Otherwise the
    # song's own Original Key.
    state = _state(session_state)
    try:
        from songs.practice_key_state import live_key_is_previous_songs, same_practice_pick

        active = str(state.get("active_catalog_pick_key") or (state.get("selected_song") or {}).get("pick_key") or "")
        live_is_this_songs = same_practice_pick(active, pick_key)
    except Exception:
        live_key_is_previous_songs = None  # type: ignore[assignment]
        live_is_this_songs = True
    if live_is_this_songs:
        for key in (
            "practice_concert_key",
            "display_key",
            "practice_key",
            "song_key",
        ):
            val = str(state.get(key) or "").strip()
            if val and not (live_key_is_previous_songs and live_key_is_previous_songs(session_state, pick_key, val)):
                return val
    else:
        try:
            from songs.music_source import ensure_song_picker_catalog, resolve_catalog_song_for_pick

            # A copy: the catalog lookup may stamp context handles, and Karaoke must not write the session here.
            _probe = dict(state)
            _sel, original = resolve_catalog_song_for_pick(
                _probe, pick_key, song_picker_catalog=ensure_song_picker_catalog(_probe) or None
            )
            original = str(original or (_sel or {}).get("key") or "").strip()
            if original:
                return original
        except Exception:
            pass
        return ""
    sel = state.get("selected_song")
    if isinstance(sel, dict):
        for key in ("practice_key", "key", "original_key"):
            val = str(sel.get(key) or "").strip()
            if val:
                return val
    return ""


def add_to_queue(
    session_state: Any,
    pick_key: str,
    *,
    practice_key: str | None = None,
    play_count: int = 1,
    title: str = "",
    artist: str = "",
    source: str = "",
    bpm: int | None = None,
) -> dict[str, Any] | None:
    """Append a new karaoke entry (duplicates allowed).

    Snapshots ``practice_key`` at add time. Later global Practice Key
    changes do not rewrite this entry.
    """
    pk = str(pick_key or "").strip()
    if not pk:
        return None
    snap = str(practice_key).strip() if practice_key is not None else _snapshot_practice_key(session_state, pk)
    try:
        plays = max(1, int(play_count or 1))
    except (TypeError, ValueError):
        plays = 1
    entry = normalize_karaoke_entry(
        {
            "entry_id": _new_entry_id(),
            "pick_key": pk,
            "source": source or _infer_source(pk),
            "practice_key": snap,
            "play_count": plays,
            "title": title,
            "artist": artist,
            "bpm": int(bpm) if bpm else 0,
        }
    )
    if not entry:
        return None
    queue = get_queue(session_state)
    queue.append(entry)
    _write_queue(session_state, queue)
    return copy.deepcopy(entry)


def add_many_to_queue(session_state: Any, pick_keys: Iterable[str]) -> int:
    """Append a batch of pick_keys as separate entries. Returns count added."""
    added = 0
    for pk in pick_keys:
        if add_to_queue(session_state, pk):
            added += 1
    return added


def remove_from_queue(session_state: Any, pick_key_or_entry_id: str) -> bool:
    """Remove by ``entry_id``, or the first matching ``pick_key`` (legacy)."""
    token = str(pick_key_or_entry_id or "").strip()
    if not token:
        return False
    queue = get_queue(session_state)
    remove_idx = -1
    for i, entry in enumerate(queue):
        if str(entry.get("entry_id") or "") == token or str(entry.get("pick_key") or "") == token:
            remove_idx = i
            break
    if remove_idx < 0:
        return False
    removed = queue.pop(remove_idx)
    _write_queue(session_state, queue)
    if str(session_state.get(KARAOKE_EDITING_ENTRY_ID_KEY) or "") == str(removed.get("entry_id") or ""):
        session_state.pop(KARAOKE_EDITING_ENTRY_ID_KEY, None)
    if session_state.get(KARAOKE_SESSION_ACTIVE_KEY):
        idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
        if remove_idx < idx:
            session_state[KARAOKE_SESSION_INDEX_KEY] = max(0, idx - 1)
        elif remove_idx == idx:
            session_state[KARAOKE_SESSION_INDEX_KEY] = min(idx, max(0, len(queue) - 1))
            if queue:
                _activate_entry_at(session_state, int(session_state[KARAOKE_SESSION_INDEX_KEY]))
        if not queue:
            stop_session(session_state)
        # If we removed the active entry id, refresh pointer
        if str(session_state.get(KARAOKE_ACTIVE_ENTRY_ID_KEY) or "") == str(removed.get("entry_id") or ""):
            if queue and is_karaoke_session_active(session_state):
                _activate_entry_at(session_state, int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0))
    return True


def remove_entry_at(session_state: Any, index: int) -> bool:
    queue = get_queue(session_state)
    if index < 0 or index >= len(queue):
        return False
    return remove_from_queue(session_state, str(queue[index].get("entry_id") or ""))


def move_in_queue(session_state: Any, pick_key_or_entry_id: str, direction: int) -> bool:
    """Swap an entry with its neighbour. Prefers ``entry_id`` match."""
    if direction not in (-1, 1):
        return False
    token = str(pick_key_or_entry_id or "").strip()
    queue = get_queue(session_state)
    idx = -1
    for i, entry in enumerate(queue):
        if str(entry.get("entry_id") or "") == token:
            idx = i
            break
    if idx < 0:
        for i, entry in enumerate(queue):
            if str(entry.get("pick_key") or "") == token:
                idx = i
                break
    if idx < 0:
        return False
    new_idx = idx + direction
    if new_idx < 0 or new_idx >= len(queue):
        return False
    queue[idx], queue[new_idx] = queue[new_idx], queue[idx]
    _write_queue(session_state, queue)
    if session_state.get(KARAOKE_SESSION_ACTIVE_KEY):
        active_id = str(session_state.get(KARAOKE_ACTIVE_ENTRY_ID_KEY) or "")
        if active_id:
            for i, entry in enumerate(queue):
                if str(entry.get("entry_id") or "") == active_id:
                    session_state[KARAOKE_SESSION_INDEX_KEY] = i
                    break
    return True


def move_entry_at(session_state: Any, index: int, direction: int) -> bool:
    queue = get_queue(session_state)
    if index < 0 or index >= len(queue):
        return False
    return move_in_queue(session_state, str(queue[index].get("entry_id") or ""), direction)


def clear_queue(session_state: Any) -> None:
    """Empty the karaoke queue (also ends any active session)."""
    session_state[KARAOKE_QUEUE_KEY] = []
    session_state.pop(KARAOKE_EDITING_ENTRY_ID_KEY, None)
    session_state.pop(KARAOKE_EDITING_PICK_KEY, None)
    stop_session(session_state)


def set_entry_play_count(session_state: Any, entry_id: str, play_count: int) -> bool:
    queue = get_queue(session_state)
    eid = str(entry_id or "").strip()
    try:
        plays = max(1, int(play_count))
    except (TypeError, ValueError):
        return False
    for entry in queue:
        if str(entry.get("entry_id") or "") == eid:
            entry["play_count"] = plays
            _write_queue(session_state, queue)
            return True
    return False


# ---------------------------------------------------------------------------
# Session lifecycle
# ---------------------------------------------------------------------------


def is_karaoke_session_active(session_state: Any) -> bool:
    return bool(_state(session_state).get(KARAOKE_SESSION_ACTIVE_KEY))


def session_position(session_state: Any) -> tuple[int, int]:
    total = queue_length(session_state)
    if not is_karaoke_session_active(session_state):
        return (0, total)
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    return (max(0, min(idx, max(total - 1, 0))) + 1, total)


def current_session_entry(session_state: Any) -> dict[str, Any] | None:
    if not is_karaoke_session_active(session_state):
        return None
    queue = get_queue(session_state)
    if not queue:
        return None
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    if 0 <= idx < len(queue):
        return copy.deepcopy(queue[idx])
    return None


def current_session_pick_key(session_state: Any) -> str | None:
    entry = current_session_entry(session_state)
    if not entry:
        return None
    pk = str(entry.get("pick_key") or "").strip()
    return pk or None


#: Part 3: keys a performance is *currently* in, by entry id, over the top of the keys the
#: entries are *saved* in. A different singer wants Say in Ab tonight; the setlist still says Bb
#: tomorrow. Session-scoped and never persisted, cleared when the set ends - so replaying the
#: entry later starts from its saved key, and an entry nobody retuned has no layer at all, which
#: is how the next entry in a set loads its own saved key without anything resetting anything.
KARAOKE_PERFORMANCE_KEYS_KEY = "_karaoke_performance_keys"


def performance_keys(session_state: Any) -> dict[str, str]:
    """The temporary performance keys in force, by entry id. A copy - writes go through below."""
    raw = _state(session_state).get(KARAOKE_PERFORMANCE_KEYS_KEY)
    if not isinstance(raw, Mapping):
        return {}
    return {str(k): str(v or "").strip() for k, v in raw.items() if str(v or "").strip()}


def performance_key_for_entry(session_state: Any, entry: Any = None) -> str:
    """The temporary key this entry is being performed in, or "" when it is in its saved key."""
    row = entry if isinstance(entry, Mapping) else current_session_entry(session_state)
    entry_id = str((row or {}).get("entry_id") or "").strip()
    if not entry_id:
        return ""
    return performance_keys(session_state).get(entry_id, "")


def set_performance_key(session_state: Any, entry_id: str, key: str) -> str:
    """Put one entry into a temporary key, or take it out of one with an empty ``key``."""
    ident = str(entry_id or "").strip()
    if not ident:
        return ""
    token = str(key or "").strip()
    current = dict(performance_keys(session_state))
    if token:
        current[ident] = token
    else:
        current.pop(ident, None)
    try:
        session_state[KARAOKE_PERFORMANCE_KEYS_KEY] = current
    except Exception:
        return ""
    return token


#: Entry ids the musician has re-keyed during this set. A retune records one here and it
#: stays for the rest of the set, even if the key is put back: what it marks is not "sounds
#: different" but "this song's key belongs to tonight's performance", which is what keeps the
#: ordinary durable commit off the song's own saved Practice Key. Choosing the entry's saved
#: key again lifts the temporary key (above) without handing ownership back mid-performance.
KARAOKE_PERFORMANCE_RETUNED_KEY = "_karaoke_performance_retuned"


def performance_retuned_entry_ids(session_state: Any) -> list[str]:
    """Entry ids re-keyed during this set, in the order they were first re-keyed."""
    raw = _state(session_state).get(KARAOKE_PERFORMANCE_RETUNED_KEY)
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    for item in raw:
        ident = str(item or "").strip()
        if ident and ident not in out:
            out.append(ident)
    return out


def note_performance_retune(session_state: Any, entry_id: str) -> None:
    """Record that this entry's key is the performance's for the rest of the set."""
    ident = str(entry_id or "").strip()
    if not ident:
        return
    current = performance_retuned_entry_ids(session_state)
    if ident in current:
        return
    try:
        session_state[KARAOKE_PERFORMANCE_RETUNED_KEY] = current + [ident]
    except Exception:
        pass


def _performance_entry(session_state: Any) -> Any:
    """The Now Singing entry, read without reconciling the queue.

    ``get_queue`` reconciles a restored session, and reconciliation can call ``stop_session``,
    which asks the helpers below what the performance owns - a loop, and a RecursionError in
    two tests the first time the freeze was wired in. These helpers answer a question about the
    state as it stands, so they read the stored queue and change nothing.
    """
    if not is_karaoke_session_active(session_state):
        return None
    queue = normalize_karaoke_queue(_state(session_state).get(KARAOKE_QUEUE_KEY))
    if not queue:
        return None
    try:
        idx = int(_state(session_state).get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    except (TypeError, ValueError):
        return None
    if 0 <= idx < len(queue):
        return queue[idx]
    return None


def performance_owns_song_key(session_state: Any, pick_key: str = "") -> bool:
    """Is the song being sung under the performance's own key rather than its saved one?

    True only while a set is running, for the entry being sung, and only once the musician
    has re-keyed it during this set. ``pick_key`` narrows it to one song: empty asks about
    the song being sung whatever it is.

    This is what the Practice Key write primitives consult. Tonight's transposition is not a
    change to the song's saved preference, and the two must not be the same write.
    """
    entry = _performance_entry(session_state)
    if not isinstance(entry, Mapping):
        return False
    entry_id = str(entry.get("entry_id") or "").strip()
    if not entry_id or entry_id not in performance_retuned_entry_ids(session_state):
        return False
    wanted = str(pick_key or "").strip()
    if not wanted:
        return True
    return wanted == str(entry.get("pick_key") or "").strip()


def performance_locks_song_key(session_state: Any, pick_key: str = "") -> bool:
    """Is this song's SAVED Practice Key frozen because a set is performing it?

    The write-side predicate, and deliberately not the read-side one. It asks only whether a
    set is performing this song - not whether the musician has already re-keyed it - because a
    freeze that depends on the register is a freeze that depends on call ORDER, and ordering is
    not a safety property.

    Measured, with the register-dependent predicate here: one sidebar gesture on the Backing
    page committed the durable store (``commit_backing_practice_key`` ->
    ``set_practice_concert_key``) 43 lines BEFORE the retune registered the performance, so the
    first retune of a set wrote tonight's Ab over the musician's own saved D and End Set did not
    bring it back. Every later retune in the same set was protected, which is what made it look
    correct.

    While a set is performing a song, a key gesture is a performance retune and never a change
    to what the song is saved in - so there is no state in which this should answer False for
    the song being sung.
    """
    entry = _performance_entry(session_state)
    if not isinstance(entry, Mapping):
        return False
    if not str(entry.get("entry_id") or "").strip():
        return False
    wanted = str(pick_key or "").strip()
    if not wanted:
        return True
    # Only the song being sung. Another song's saved key, and this song's with no set running,
    # persist exactly as they always did.
    return wanted == str(entry.get("pick_key") or "").strip()


def performance_key_for_pick(session_state: Any, pick_key: str = "") -> str:
    """Tonight's key for ``pick_key``, if that is the song being sung in one. "" otherwise.

    This is the read side of the freeze. Everything that asks "what key does this song play
    in" has to see it, or the musician re-keys the performance and the control they used goes
    back to showing the song's saved key - measured in a browser, Ab chosen and D displayed.
    """
    pick = str(pick_key or "").strip()
    if not pick or not performance_owns_song_key(session_state, pick):
        return ""
    return performance_key_for_entry(session_state, _performance_entry(session_state))


def performance_song_pick(session_state: Any) -> str:
    """The pick_key of the song being sung under the performance's own key, else ""."""
    if not performance_owns_song_key(session_state):
        return ""
    entry = _performance_entry(session_state) or {}
    return str(entry.get("pick_key") or "").strip()


def clear_performance_keys(session_state: Any) -> None:
    """Forget every temporary key. The saved entries were never touched, so nothing is restored."""
    for state_key in (KARAOKE_PERFORMANCE_KEYS_KEY, KARAOKE_PERFORMANCE_RETUNED_KEY, KARAOKE_PERFORMANCE_FEEL_KEY):
        try:
            session_state.pop(state_key, None)
        except Exception:
            pass


#: Temporary Feel (groove / meter) chosen while an entry is being sung, by entry id. Session-only:
#: user rule 2026-11-19 - a groove change during a performance is that performance's, the saved
#: setlist entry and the song keep their own, and the entry starts again from the song's normal
#: groove whenever it begins (next song, Previous Song, a new set). The old design wrote it INTO
#: the setlist entry and persisted it, so one experiment came back in every later set.
KARAOKE_PERFORMANCE_FEEL_KEY = "_karaoke_performance_feel"


def performance_feel_for_entry(session_state: Any, entry: Any = None) -> dict[str, str]:
    """The temporary groove / meter of this entry's current performance ({} when none)."""
    row = entry if isinstance(entry, Mapping) else current_session_entry(session_state)
    entry_id = str((row or {}).get("entry_id") or "").strip()
    raw = _state(session_state).get(KARAOKE_PERFORMANCE_FEEL_KEY)
    if not entry_id or not isinstance(raw, Mapping):
        return {}
    got = raw.get(entry_id)
    if not isinstance(got, Mapping):
        return {}
    return {k: str(got.get(k) or "").strip() for k in ("groove", "meter") if str(got.get(k) or "").strip()}


def reset_entry_performance(session_state: Any, entry_id: str) -> None:
    """An entry is beginning: forget ITS temporary key and Feel, so it starts from its saved key
    and its song's own groove. The retuned register is kept on purpose - it is the write-side
    lock that keeps tonight's key gestures off the song's saved Practice Key for the whole set."""
    ident = str(entry_id or "").strip()
    if not ident:
        return
    if ident in performance_keys(session_state):
        set_performance_key(session_state, ident, "")
    raw = _state(session_state).get(KARAOKE_PERFORMANCE_FEEL_KEY)
    if isinstance(raw, Mapping) and ident in raw:
        current = {str(k): v for k, v in raw.items() if str(k) != ident}
        try:
            session_state[KARAOKE_PERFORMANCE_FEEL_KEY] = current
        except Exception:
            pass


#: Repeat count every entry STARTS with during a set: the existing Backing Loop Count, 1 in a set (not
#: Backing's 2). User rule 2026-11-21 (superseding 2026-11-19's "carried to every following song"): a
#: Repeat change is TEMPORARY - it is the current song's performance only (kept by that performance's
#: play-session override) and never carries to the next entry, a loop back through the setlist or a new
#: set. Backing reads this for its play-session defaults during a set; it is gone with the set.
KARAOKE_SET_LOOPS_KEY = "_karaoke_set_loops"
KARAOKE_SET_LOOPS_DEFAULT = 1


def karaoke_set_loops(session_state: Any) -> int:
    """The set's repeat count while a set is active, else 0 (Backing uses its own)."""
    if not is_karaoke_session_active(session_state):
        return 0
    try:
        n = int(_state(session_state).get(KARAOKE_SET_LOOPS_KEY) or KARAOKE_SET_LOOPS_DEFAULT)
    except (TypeError, ValueError):
        n = KARAOKE_SET_LOOPS_DEFAULT
    return max(1, min(10, n))


def note_karaoke_set_loops(session_state: Any, loops: Any) -> int:
    """An explicit Loop Count change during a set: the CURRENT song's performance only (user rule 2026-11-21).

    Returns the clamped count (0 outside a set) and stores nothing set-wide: the sung song keeps it through its
    own play-session override, and the next entry - or this one again later - starts from Repeat 1.
    """
    if not is_karaoke_session_active(session_state):
        return 0
    try:
        return max(1, min(10, int(loops)))
    except (TypeError, ValueError):
        return 0


def entry_default_practice_key(entry: Any) -> str:
    """The entry's own default key - what the setlist shows and what a replay starts from.

    Named "default" rather than "saved" on purpose: ``retune_now_singing_entry`` is guarded by a
    test that forbids it from calling anything whose name contains "save", "store", "catalog" or
    "media", because a retune has no business near stored audio. That guard is worth keeping
    sharp, so the helper is named to pass it honestly instead of the guard being loosened to let
    a name through. "Default key" is also what the assignment calls it.
    """
    if not isinstance(entry, Mapping):
        return ""
    return str(entry.get("practice_key") or "").strip()


def effective_entry_practice_key(session_state: Any, entry: Any = None) -> str:
    """The key an entry is actually sounding in: its temporary key if it has one, else its saved
    key. Every performance surface - the card, the chord hints, the chart and the audio - must ask
    this rather than the entry, or the label and the sound part company."""
    row = entry if isinstance(entry, Mapping) else current_session_entry(session_state)
    return performance_key_for_entry(session_state, row) or entry_default_practice_key(row)


def current_session_practice_key(session_state: Any) -> str:
    entry = current_session_entry(session_state)
    if not entry:
        return ""
    return effective_entry_practice_key(session_state, entry)


KARAOKE_GENERATION_ATTEMPT_KEY = "_karaoke_generation_attempt_sig"


def karaoke_take_requires_generation(
    session_state: Any,
    signature: Any,
    *,
    has_chords: bool,
    has_exact_wav: bool,
    has_exact_build: bool,
) -> bool:
    """Whether the Now Singing take must be generated now.

    A destination without its exact WAV either has a build for that exact
    signature in flight or needs generation; it must never settle at "no WAV,
    no build, no regeneration". True once per signature, so a build that fails
    does not retry forever.
    """
    if not has_chords or has_exact_wav or has_exact_build or signature is None:
        return False
    if session_state.get(KARAOKE_GENERATION_ATTEMPT_KEY) == signature:
        return False
    session_state[KARAOKE_GENERATION_ATTEMPT_KEY] = signature
    return True


def bump_karaoke_playback_generation(session_state: Any) -> int:
    """Retire the outgoing take. A later install must carry this generation."""
    try:
        n = int(_state(session_state).get(KARAOKE_PLAYBACK_GENERATION_KEY) or 0) + 1
    except (TypeError, ValueError):
        n = 1
    session_state[KARAOKE_PLAYBACK_GENERATION_KEY] = n
    return n


def karaoke_take_install_allowed(session_state: Any, started_entry_id: str) -> bool:
    """False when a render started for a singing entry that is no longer current."""
    if not is_karaoke_session_active(session_state) or not is_voice_mode(session_state):
        return True
    started = str(started_entry_id or "").strip()
    if not started:
        return True
    return started == str(session_state.get(KARAOKE_ACTIVE_ENTRY_ID_KEY) or "")


def resolve_karaoke_entry_bpm(session_state: Any, entry: dict[str, Any] | None = None) -> int:
    """BPM owned by one Karaoke entry. Never the live slider or another source.

    Stored entry BPM wins. Otherwise the destination's own Catalog row, Custom
    progression, or Composition document. Global ``backing_track_bpm``, the
    outgoing play session, and a title lookup are not consulted.
    """
    row = entry if isinstance(entry, dict) else current_session_entry(session_state)
    if not isinstance(row, dict):
        return 0
    try:
        stored = int(row.get("bpm") or 0)
    except (TypeError, ValueError):
        stored = 0
    if stored > 0:
        return stored
    pick = str(row.get("pick_key") or "").strip()
    if not pick:
        return 0
    if pick.startswith("custom::"):
        try:
            from songs.music_source import custom_progression_for_pick_key

            prog = custom_progression_for_pick_key(session_state, pick) or {}
            bpm = int(prog.get("bpm") or 0)
        except Exception:
            bpm = 0
        return bpm if bpm > 0 else 0
    if pick.startswith("composition::"):
        try:
            from composition_songs_bridge import find_composition_document, playback_globals

            doc = find_composition_document(session_state, pick)
            bpm = int((playback_globals(doc) or {}).get("bpm") or 0) if isinstance(doc, dict) else 0
        except Exception:
            bpm = 0
        return bpm if bpm > 0 else 0
    try:
        from songs.music_source import catalog_transport_bpm_for_pick

        return int(catalog_transport_bpm_for_pick(session_state, pick) or 0)
    except Exception:
        return 0


def resolve_karaoke_entry_groove(session_state: Any, entry: dict[str, Any] | None = None) -> str:
    """Feel owned by one Karaoke entry: its own override, else its own song's style.

    Like :func:`resolve_karaoke_entry_bpm`, never Now Editing or the live Feel
    widget, which carried the first song's Ballad into every later entry. A ``groove``
    saved on the setlist row by the old override is deliberately NOT read (left in the
    saved data, untouched): it was a past performance's experiment, not the song's groove.
    """
    row = entry if isinstance(entry, dict) else current_session_entry(session_state)
    if not isinstance(row, dict):
        return ""
    stored = performance_feel_for_entry(session_state, row).get("groove", "")
    if stored:
        return stored
    pick = str(row.get("pick_key") or "").strip()
    try:
        if pick.startswith("custom::"):
            from songs.music_source import custom_progression_for_pick_key
            from songs.playback_defaults import normalize_groove_label

            prog = custom_progression_for_pick_key(session_state, pick) or {}
            style = str(prog.get("progression_style") or "").strip()
            return normalize_groove_label(style) if style else ""
        if pick.startswith("composition::"):
            from backing_context import _composition_style_groove_for_pick
            from songs.playback_defaults import normalize_groove_label

            style, groove = _composition_style_groove_for_pick(session_state, pick)
            label = style or (groove if groove not in {"Light", "Medium", "Heavy"} else "")
            return normalize_groove_label(label) if label else ""
        from backing_context import catalog_default_groove_for_pick

        return catalog_default_groove_for_pick(pick)
    except Exception:
        return ""


def resolve_karaoke_entry_meter(session_state: Any, entry: dict[str, Any] | None = None) -> str:
    """Meter owned by one Karaoke entry: this performance's temporary meter, else its song's."""
    row = entry if isinstance(entry, dict) else current_session_entry(session_state)
    if not isinstance(row, dict):
        return ""
    stored = performance_feel_for_entry(session_state, row).get("meter", "")
    if stored:
        return stored
    pick = str(row.get("pick_key") or "").strip()
    try:
        if pick.startswith("custom::"):
            from songs.music_source import custom_progression_for_pick_key

            prog = custom_progression_for_pick_key(session_state, pick) or {}
            return str(prog.get("time_signature") or "").strip()
        if pick.startswith("composition::"):
            from composition_document import playback_globals
            from composition_songs_bridge import find_composition_document

            doc = find_composition_document(session_state, pick)
            return str((playback_globals(doc) or {}).get("time_signature") or "") if isinstance(doc, dict) else ""
        from song_catalog.catalog import load_song_catalog, record_for_pick_key
        from songs.playback_defaults import get_song_default_meter

        record = record_for_pick_key(load_song_catalog()[3], pick)
        return str(get_song_default_meter(record) or "") if isinstance(record, dict) and record else ""
    except Exception:
        return ""


def record_entry_feel_override(session_state: Any, *, groove: str = "", meter: str = "") -> bool:
    """Keep an explicit Feel / meter change for the entry being sung - THIS performance only.

    Session-only (user rule 2026-11-19): never written to the setlist entry, never persisted.
    The next entry, Previous Song back to this one, and a new set all start from the song's own
    groove. Returns True when the temporary Feel changed.
    """
    if not is_karaoke_session_active(session_state):
        return False
    current = current_session_entry(session_state)
    entry_id = str((current or {}).get("entry_id") or "").strip()
    if not entry_id:
        return False
    raw = _state(session_state).get(KARAOKE_PERFORMANCE_FEEL_KEY)
    bag = {str(k): dict(v) for k, v in raw.items() if isinstance(v, Mapping)} if isinstance(raw, Mapping) else {}
    mine = dict(bag.get(entry_id) or {})
    changed = False
    if groove and str(mine.get("groove") or "") != groove:
        mine["groove"] = groove
        changed = True
    if meter and str(mine.get("meter") or "") != meter:
        mine["meter"] = meter
        changed = True
    if changed:
        bag[entry_id] = mine
        try:
            session_state[KARAOKE_PERFORMANCE_FEEL_KEY] = bag
        except Exception:
            return False
    return changed


#: Where a re-key keeps the key it moved away from, so a failed regeneration can put
#: the performance back exactly as it was.
KARAOKE_RETUNE_ROLLBACK_KEY = "_karaoke_retune_rollback"

#: State that describes the *old* key and must not survive a re-key.
#:
#: Deliberately not the song-change set: a key change happens inside one song, so the
#: tempo, scope, section selection, play session and Backing context all still apply,
#: and clearing those would silently reset the arrangement the musician had set up.
#:
#: The second group is the one the first version of this missed, and the Part D data-flow
#: map is what found it. ``stash_audible_arrangement_after_generate`` records the
#: arrangement that was actually installed - its chord-event timeline, its chart markup
#: and the signature it was rendered under, noting that "each timeline carries the
#: signature (and so the key) it was rendered in". Clearing only the WAV left those
#: behind, so the chord tiles and the Current / Next Chord could have gone on showing
#: the old key's chords after a re-key: precisely the defect being fixed.
#:
#: `_kc_audible_bpm` / `_groove` / `_meter` / `_section_names` are *not* cleared. They
#: are facts about the arrangement that a key change does not alter, and they are
#: rewritten as a set by the next stash.
_RETUNE_STALE_AUDIO_KEYS = (
    # The take itself.
    "_last_backing_wav",
    "_last_backing_wav_b64",
    "_last_backing_wav_path",
    "_last_backing_signature",
    # A build already in flight was started for the old key; it must not install.
    "_backing_wav_building_signature",
    "_kc_current_static_url",
    "_kc_arrangement_url",
    # The chords on screen and the timeline the Current / Next Chord reads.
    "_last_backing_timeline",
    "_last_backing_timeline_signature",
    "_kc_audible_follow_timeline",
    "_kc_audible_follow_timeline_signature",
    "_kc_audible_follow_timeline_space",
    "_kc_audible_signature",
    "_kc_audible_chart_html",
    "_kc_last_open_chart_html",
)


def _retune_trace(session_state: Any, stage: str, **fields: Any) -> None:
    """Append one line of what a re-key attempt saw. Diagnostics only, env-gated.

    Added because a browser run could not change the Practice Key during a performance
    and nothing on the page said why. The interesting state is the one only a live
    session has.
    """
    import os as _os

    if not _os.environ.get("MUSIC_KARAOKE_RETUNE_TRACE"):
        return
    try:
        import json as _json
        import time as _time

        path = _os.path.join(_os.environ.get("MUSIC_APP_DATA_DIR") or ".",
                             "_karaoke_retune.jsonl")
        row = {"t": round(_time.time(), 3), "stage": stage}
        row.update({k: ("" if v is None else v) for k, v in fields.items()})
        state = _state(session_state)
        row["voice_mode"] = bool(is_voice_mode(session_state))
        row["session_active"] = bool(is_karaoke_session_active(session_state))
        for name in ("display_key", "concert_key", "instrument"):
            try:
                row[name] = str(state.get(name) or "")
            except Exception:
                row[name] = "<unreadable>"
        try:
            row["entry_key"] = str(current_session_practice_key(session_state) or "")
        except Exception:
            row["entry_key"] = "<unreadable>"
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(_json.dumps(row, ensure_ascii=True) + chr(10))
    except Exception:
        pass


def retune_now_singing_entry(session_state: Any, key: str) -> dict[str, Any]:
    """An explicit Practice Key change re-keys the song being sung. Nothing else.

    The entry's key is frozen on purpose: a global change must not re-key a song that
    is only being *edited* in another key elsewhere, and reruns, hydration, navigation
    and backing updates must never move a live performance. So this is not called from
    any of those - only from the sidebar's own on_change, which fires on a musician's
    action and nothing else. It is the same arrangement ``record_entry_feel_override``
    already uses for an explicit Feel change: the Now Singing row only, written back
    through ``_write_queue``.

    What it does beyond recording the key is retire the outgoing take and drop the audio
    that describes the old key, so nothing can go on playing in C under chords labelled
    in D. Tempo, scope, sections, the play session and the Backing context are left
    alone - a key change happens *inside* one song, and a song-change reset would throw
    away the arrangement the musician built.

    ``reason`` says why nothing happened, and ``previous`` is kept for
    :func:`rollback_now_singing_retune` so a failed regeneration can be undone.
    """
    token = str(key or "").strip()
    _retune_trace(session_state, "called", requested=token)
    if not is_voice_mode(session_state) or not is_karaoke_session_active(session_state):
        return {"changed": False, "reason": "not performing"}
    if not token:
        return {"changed": False, "reason": "no key"}
    current = current_session_entry(session_state)
    entry_id = str((current or {}).get("entry_id") or "").strip()
    if not entry_id:
        return {"changed": False, "reason": "no entry"}

    # The key it is sounding in now, which is its temporary key if one is in force - not its
    # saved key, or a second change in the same performance would compare against the wrong
    # thing and transpose from Bb when the singer is already in Ab.
    previous = effective_entry_practice_key(session_state, current)
    saved = entry_default_practice_key(current)
    if previous == token:
        # Already performing in that key. Re-keying again would transpose a second time.
        return {"changed": False, "reason": "already in key", "previous": previous}

    if not any(str(row.get("entry_id") or "") == entry_id for row in get_queue(session_state)):
        return {"changed": False, "reason": "entry not in queue"}
    # Temporary, in session only. The saved entry keeps the key the musician chose for it:
    # returning to the Songs page, or playing this entry again after the set, finds that key.
    # Choosing the saved key again simply lifts the temporary one rather than pinning it.
    set_performance_key(session_state, entry_id, "" if token == saved else token)
    # From here to the end of the set, this song's key is the performance's. Without this the
    # ordinary durable commit that rides along with the same sidebar gesture wrote tonight's
    # key into the song's saved Practice Key and the musician's own choice was gone.
    note_performance_retune(session_state, entry_id)

    bump_karaoke_playback_generation(session_state)
    for stale in _RETUNE_STALE_AUDIO_KEYS:
        try:
            session_state.pop(stale, None)
        except Exception:
            pass
    try:
        session_state.pop(KARAOKE_GENERATION_ATTEMPT_KEY, None)
    except Exception:
        pass
    try:
        session_state[KARAOKE_RETUNE_ROLLBACK_KEY] = {
            "entry_id": entry_id,
            "previous_key": previous,
            "requested_key": token,
        }
    except Exception:
        pass
    _retune_trace(session_state, "retuned", previous=previous, to=token)
    return {"changed": True, "entry_id": entry_id, "previous": previous, "to": token,
            "reason": "retuned"}


def pending_now_singing_retune(session_state: Any) -> dict[str, Any]:
    """The re-key waiting to be confirmed or undone, or an empty dict."""
    record = _state(session_state).get(KARAOKE_RETUNE_ROLLBACK_KEY)
    return dict(record) if isinstance(record, Mapping) else {}


def confirm_now_singing_retune(session_state: Any) -> dict[str, Any]:
    """The new key's take built: the performance is now in that key for good."""
    record = pending_now_singing_retune(session_state)
    try:
        session_state.pop(KARAOKE_RETUNE_ROLLBACK_KEY, None)
    except Exception:
        pass
    return record


def rollback_now_singing_retune(session_state: Any) -> dict[str, Any]:
    """Regeneration failed: put the entry back in the key it was performing in.

    The previous take was retired on the way out, so the performance is silent rather
    than wrong - which is the safe end of that trade. The caller is expected to say so
    plainly instead of leaving the sidebar claiming a key nothing is playing.
    """
    record = pending_now_singing_retune(session_state)
    if not record:
        return {"restored": False, "reason": "nothing pending"}
    entry_id = str(record.get("entry_id") or "").strip()
    previous = str(record.get("previous_key") or "").strip()
    try:
        session_state.pop(KARAOKE_RETUNE_ROLLBACK_KEY, None)
    except Exception:
        pass
    if not entry_id:
        return {"restored": False, "reason": "no entry"}
    if not any(str(row.get("entry_id") or "") == entry_id for row in get_queue(session_state)):
        return {"restored": False, "entry_id": entry_id, "previous_key": previous,
                "reason": "entry not in queue"}
    # Put the temporary layer back where it was. If the performance had been in the entry's own
    # saved key, "back" means no layer at all rather than a layer that happens to agree - so a
    # later replay still reads the saved key from the entry and not from a leftover.
    saved = entry_default_practice_key(current_session_entry(session_state))
    set_performance_key(session_state, entry_id, "" if previous == saved else previous)
    bump_karaoke_playback_generation(session_state)
    return {"restored": True, "entry_id": entry_id, "previous_key": previous,
            "reason": "rolled back"}


def karaoke_display_lyrics(
    session_state: Any,
    *,
    song_library: dict | None = None,
    song_picker_catalog: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Lyrics for Now Singing, or None when Karaoke is not performing.

    Empty dicts mean the destination has no lyrics. Callers must not keep the
    outgoing song's lines, and must not read Now Editing's lyrics instead.
    """
    if not is_karaoke_session_active(session_state) or not is_voice_mode(session_state):
        return None
    if str(_state(session_state).get("studio_page") or "").strip().lower() == "picker":
        return None
    entry = current_session_entry(session_state) or {}
    pick = str(entry.get("pick_key") or "").strip()
    if not pick:
        return {}, {}
    if pick.startswith("composition::"):
        doc: dict | None = None
        try:
            from composition_songs_bridge import (
                composition_section_lyrics,
                composition_section_lyrics_alignment,
                find_composition_document,
            )

            doc = find_composition_document(session_state, pick)
            lyrics = composition_section_lyrics(doc) if isinstance(doc, dict) else {}
        except Exception:
            lyrics = {}
        cues: dict[str, list[str]] = {}
        if isinstance(doc, dict) and lyrics:
            try:
                alignments = composition_section_lyrics_alignment(doc)
                for sec_key, alignment in alignments.items():
                    syllables = alignment.get("syllables") or []
                    if not syllables:
                        continue
                    lines: list[str] = []
                    current: list[str] = []
                    for syl in syllables:
                        current.append(str(syl.get("text") or ""))
                        if syl.get("is_line_end"):
                            line = " ".join(
                                t for t in current if t
                            ).replace(" -", "-").replace("- ", "-")
                            if line.strip():
                                lines.append(line.strip())
                            current = []
                    if current:
                        line = " ".join(
                            t for t in current if t
                        ).replace(" -", "-").replace("- ", "-")
                        if line.strip():
                            lines.append(line.strip())
                    if lines:
                        cues[sec_key] = lines
            except Exception:
                pass
        if not cues and lyrics:
            for sec_key, text in lyrics.items():
                lines = [ln.strip() for ln in str(text).splitlines() if ln.strip()]
                if lines:
                    cues[sec_key] = lines
        return dict(lyrics or {}), cues
    if pick.startswith("custom::"):
        return {}, {}
    title = str(entry.get("title") or "").strip()
    artist = str(entry.get("artist") or "").strip()
    song_data: dict[str, Any] = {}
    ctx = karaoke_song_context(
        session_state,
        song_library or {},
        song_picker_catalog or {},
    )
    if ctx:
        _genre, ctx_title, ctx_data = ctx
        song_data = dict(ctx_data or {})
        title = str(song_data.get("title") or ctx_title or title).strip()
        artist = str(song_data.get("artist") or artist).strip()
    try:
        from songs.user_lyrics_runtime import resolve_user_lyrics_and_cues

        section_lyrics, cues, _notes = resolve_user_lyrics_and_cues(
            session_state,
            title=title,
            artist=artist,
            song_data=song_data or {"title": title, "artist": artist, "pick_key": pick},
            include_catalog_cues=bool((song_data or {}).get("trusted_core")),
        )
        return dict(section_lyrics or {}), dict(cues or {})
    except Exception:
        return {}, {}


def now_singing_entry_id(session_state: Any) -> str:
    """Entry ID for the Now Singing marker, valid even when session is stopped."""
    return str(session_state.get(KARAOKE_ACTIVE_ENTRY_ID_KEY) or "")


def now_singing_pick_key(session_state: Any) -> str:
    """Pick key of the Now Singing entry, valid even when session is stopped."""
    return str(session_state.get("_karaoke_active_pick_key") or "")


def next_session_entry(session_state: Any) -> dict[str, Any] | None:
    if not is_karaoke_session_active(session_state):
        return None
    queue = get_queue(session_state)
    if not queue:
        return None
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    nxt = idx + 1
    if 0 <= nxt < len(queue):
        return copy.deepcopy(queue[nxt])
    return None


def next_session_pick_key(session_state: Any) -> str | None:
    entry = next_session_entry(session_state)
    if not entry:
        return None
    pk = str(entry.get("pick_key") or "").strip()
    return pk or None


def apply_entry_practice_key(session_state: Any, entry: dict[str, Any] | None = None) -> str:
    """Apply a karaoke entry's Practice Key snapshot to live practice state.

    Writes the snapshot into ``practice_key_by_source`` for the entry's
    pick_key so backing/charts resolve to that key for this playthrough.
    Does not mutate other karaoke entries.
    """
    row = entry if isinstance(entry, dict) else current_session_entry(session_state)
    if not row:
        return ""
    pick_key = str(row.get("pick_key") or "").strip()
    # The key the entry is SAVED in. This is the Now Editing path - clicking a setlist row to
    # bring that song up for editing - and it writes the song's own Practice Key store, so a
    # temporary performance key must not travel through it. What the performance sounds in is
    # read from ``current_session_practice_key``, which does see the temporary key.
    key = entry_default_practice_key(row)
    if not pick_key or not key:
        return key
    try:
        from songs.practice_key_state import PRACTICE_KEY_BY_SOURCE_KEY, fixed_key_holds_song_keys

        # Fixed Key plays the song in its fixed key and keeps the song's own saved key.
        if fixed_key_holds_song_keys(session_state):
            return key
        # So does a performance key, for the song being sung. This writes the store directly
        # rather than through set_practice_concert_key, so the guard there does not cover it -
        # found by a test, after it had written the entry's Bb over the musician's own D.
        if performance_owns_song_key(session_state, pick_key):
            return key
        store = session_state.setdefault(PRACTICE_KEY_BY_SOURCE_KEY, {})
        store[pick_key] = key
    except Exception:
        pass
    return key


def karaoke_key_identity(key: Any) -> str:
    """Normalized Practice Key identity: tonic + mode (A != Am, Gb == F#)."""
    raw = str(key or "").strip()
    if not raw:
        return ""
    try:
        from music_theory import normalize_root, split_key_center

        tonic, mode = split_key_center(raw)
        return f"{normalize_root(tonic)}|{mode}"
    except Exception:
        return raw


def entry_selection_identity(entry: dict[str, Any] | None) -> str:
    """``song pick | key identity`` for one setlist entry."""
    row = entry if isinstance(entry, dict) else {}
    pick = str(row.get("pick_key") or "").strip()
    return f"{pick}||{karaoke_key_identity(row.get('practice_key'))}" if pick else ""


def global_selection_identity(session_state: Any) -> str:
    """``song pick | key identity`` of the global active song at its Practice Key."""
    pick = str(_state(session_state).get("active_catalog_pick_key") or "").strip()
    if not pick:
        return ""
    key = ""
    try:
        from songs.practice_key_state import get_practice_concert_key

        key = str(get_practice_concert_key(session_state, pick, default="") or "").strip()
    except Exception:
        key = ""
    if not key:
        key = str(session_state.get("display_key") or "").strip()
    return f"{pick}||{karaoke_key_identity(key)}"


def now_editing_entry_ids(session_state: Any) -> set[str]:
    """Setlist entries that ARE the global song at the global Practice Key.

    Normally one row; identical duplicates (same song, same key) all match.
    Same song in a different key does not.
    """
    target = global_selection_identity(session_state)
    if not target:
        return set()
    return {
        str(e.get("entry_id") or "")
        for e in get_queue(session_state)
        if entry_selection_identity(e) == target
    }


def commit_entry_practice_key(session_state: Any, entry: dict[str, Any] | None) -> str:
    """Make the entry's Practice Key the active song's own Practice Key.

    Same commit a sidebar Practice Key change makes for a Catalog song: the
    per-song store (durable), the user-override mark, the commit token for this
    pick, and the queued display key for the next widget render.
    """
    row = entry if isinstance(entry, dict) else {}
    pick = str(row.get("pick_key") or "").strip()
    key = str(row.get("practice_key") or "").strip()
    if not pick or not key:
        return ""
    try:
        from songs.practice_key_state import mark_practice_key_user_override, set_practice_concert_key

        mark_practice_key_user_override(session_state, pick)
        set_practice_concert_key(
            session_state,
            key,
            pick_key=pick,
            allow_restore_original=True,
            commit_catalog_practice_key=True,
        )
    except Exception:
        apply_entry_practice_key(session_state, row)
    session_state["_pk_user_commit_token"] = key
    session_state["_pk_user_commit_pick"] = pick
    session_state["concert_key"] = key
    try:
        # An explicit song + key selection makes the shared Catalog Backing
        # widget's leftover value foreign even for the same song (Perfect G ->
        # Perfect A): forget whose value it holds, so Backing seeds from this key.
        from backing_practice_key_control import CATALOG_BACKING_PK_WIDGET_PICK_KEY

        session_state.pop(CATALOG_BACKING_PK_WIDGET_PICK_KEY, None)
    except Exception:
        pass
    try:
        from songs.key_state import request_display_key

        request_display_key(session_state, key)
    except Exception:
        pass
    return key


def _activate_entry_at(session_state: Any, index: int) -> str | None:
    queue = get_queue(session_state)
    if not queue or index < 0 or index >= len(queue):
        return None
    entry = queue[index]
    session_state.pop(KARAOKE_SET_COMPLETE_KEY, None)  # a song is selected again: the set is not "complete"
    session_state[KARAOKE_SESSION_INDEX_KEY] = index
    session_state["_karaoke_active_pick_key"] = str(entry.get("pick_key") or "")
    session_state[KARAOKE_ACTIVE_ENTRY_ID_KEY] = str(entry.get("entry_id") or "")
    try:
        plays = max(1, int(entry.get("play_count") or 1))
    except (TypeError, ValueError):
        plays = 1
    session_state[KARAOKE_ENTRY_PLAYS_LEFT_KEY] = plays
    # The entry begins: its own saved key and its song's own groove, never a temporary choice
    # from an earlier performance of it (Previous Song used to bring back E / Jazz Swing).
    reset_entry_performance(session_state, str(entry.get("entry_id") or ""))
    # Now Singing only: Karaoke Backing reads this entry's own key through
    # current_session_practice_key. Writing it into the song's shared Practice
    # Key store would rewrite Now Editing when the same song is being edited in
    # another key (Perfect G edited while Perfect A sings).
    return str(entry.get("pick_key") or "") or None


#: Set when a Now Editing change during a set left the Backing take alone (it is the Now Singing
#: take). Paid at the end of the set: Backing is invalidated so it regenerates for the edited song.
KARAOKE_EDIT_REGEN_OWED_KEY = "_karaoke_edit_regen_owed"


def now_editing_change_spares_sung_take(session_state: Any) -> bool:
    """During a Voice Karaoke set the Backing take IS the Now Singing take. A Now Editing song or
    Practice Key change must not drop it - measured: a mid-set tap on Trial Song cleared it and
    Backing came back with no Karaoke panel and "Press Play" on song 1 of 3. True means: skip the
    Backing invalidation (only that); the debt is recorded and paid by ``stop_session``. Retune and
    advance clear the take themselves, so they never needed this invalidation."""
    try:
        if not (is_voice_mode(session_state) and is_karaoke_session_active(session_state)):
            return False
        session_state[KARAOKE_EDIT_REGEN_OWED_KEY] = True
        return True
    except Exception:
        return False


def _pay_edit_regen_owed(session_state: Any) -> None:
    """End of set: if an editing change was spared, Backing now regenerates for the edited song."""
    try:
        owed = session_state.pop(KARAOKE_EDIT_REGEN_OWED_KEY, None)
    except Exception:
        owed = None
    if not owed:
        return
    try:
        from songs.key_state import BACKING_NEEDS_REGEN, invalidate_backing_cache

        for key in ("_last_backing_wav", "_last_backing_wav_b64", "_last_backing_wav_path",
                    "_last_backing_signature", "_last_backing_timeline"):
            session_state.pop(key, None)
        invalidate_backing_cache(session_state)
        session_state[BACKING_NEEDS_REGEN] = True
        # And the Backing set-up the edited song skipped during the set: its tempo and defaults are
        # re-derived on the next Backing render (the same markers an ordinary song change clears).
        for key in ("last_backing_defaults_song_id", "_last_bpm_song", "_active_bpm_sync_id",
                    "_backing_trace_sync_id"):
            session_state.pop(key, None)
    except Exception:
        pass


def _set_lifecycle_hook(module: str, name: str, session_state: Any) -> None:
    """Call another owner's set start / end hook if it exists (guarded: absent = no-op)."""
    try:
        import importlib

        fn = getattr(importlib.import_module(module), name, None)
        if callable(fn):
            fn(session_state)
    except Exception:
        pass


def start_session(
    session_state: Any,
    *,
    starting_pick_key: str | None = None,
    starting_entry_id: str | None = None,
) -> str | None:
    """Begin a karaoke performance. Returns the active pick_key."""
    queue = get_queue(session_state)
    if not queue:
        return None
    # Last night's released key has no authority over this set.
    clear_released_performance_key(session_state)
    start_idx = 0
    if starting_entry_id:
        for i, entry in enumerate(queue):
            if str(entry.get("entry_id") or "") == str(starting_entry_id):
                start_idx = i
                break
    elif starting_pick_key:
        for i, entry in enumerate(queue):
            if str(entry.get("pick_key") or "") == str(starting_pick_key):
                start_idx = i
                break
    # A fresh set (user rule 2026-11-19): nothing from an earlier set or a previous singer.
    # Every entry starts in its saved key with its song's own groove; Repeat 1, Lead Sheet Off and
    # Key Cycling Off until the singer changes them during this set.
    clear_performance_keys(session_state)
    # Key Cycling's snapshot + Off runs BEFORE the set flag goes up (its owner's tested order: while
    # a set is active Key Cycling adopts song changes silently, which must not apply to this call).
    _set_lifecycle_hook("backing_key_cycle", "key_cycle_karaoke_set_started", session_state)
    session_state[KARAOKE_SESSION_ACTIVE_KEY] = True
    session_state[KARAOKE_SET_LEAD_SHEET_OPEN_KEY] = False
    session_state[KARAOKE_SET_LOOPS_KEY] = KARAOKE_SET_LOOPS_DEFAULT
    session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
    session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
    session_state.setdefault(KARAOKE_AUTO_ADVANCE_KEY, True)
    session_state[PENDING_KARAOKE_AUTO_GENERATE_KEY] = True
    session_state.pop("_pending_matching_song_dropdown", None)
    session_state.pop("_pending_catalog_pick_key", None)
    session_state.pop("_pending_catalog_from_picker", None)
    return _activate_entry_at(session_state, start_idx)


def stop_session(session_state: Any) -> None:
    """End the karaoke performance (queue is left intact).

    Resets Now Singing to the first queued entry so the setlist panel
    shows where the next performance would start from.
    """
    session_state.pop(KARAOKE_SET_COMPLETE_KEY, None)
    # Part 3: temporary keys last as long as the performance. The next set starts every entry in
    # the key it is saved in - and the live sidebar/Backing key goes back to the song's own.
    # Before the flag drops: the release asks whether a performance owns the key, and once the
    # set is marked inactive the answer is no and the temporary key stayed on screen.
    release_performance_key_display(session_state)
    clear_performance_keys(session_state)
    session_state[KARAOKE_SESSION_ACTIVE_KEY] = False
    session_state.pop(KARAOKE_SET_LEAD_SHEET_OPEN_KEY, None)
    _pay_edit_regen_owed(session_state)
    session_state.pop(KARAOKE_SET_LOOPS_KEY, None)
    session_state.pop(KARAOKE_HELD_TAKE_HTML_KEY, None)
    # End Set (user rule 2026-11-20, superseding "restore the pre-set values"): Now Editing comes
    # back as an ordinary song with ordinary Backing defaults - 2 repeats, Full song, its own BPM,
    # groove and meter - never the pre-set overrides or the set's. Backing's owner does the reset.
    _set_lifecycle_hook("backing_play_session", "reset_backing_after_karaoke_set", session_state)
    _set_lifecycle_hook("backing_key_cycle", "key_cycle_karaoke_set_ended", session_state)
    session_state.pop(KARAOKE_ENTRY_PLAYS_LEFT_KEY, None)
    session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
    session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
    session_state.pop(KARAOKE_TRANSITION_LABEL_KEY, None)
    session_state.pop(KARAOKE_SHEET_FOLLOW_KEY, None)
    queue = get_queue(session_state)
    if queue:
        first = queue[0]
        session_state[KARAOKE_SESSION_INDEX_KEY] = 0
        session_state["_karaoke_active_pick_key"] = str(first.get("pick_key") or "")
        session_state[KARAOKE_ACTIVE_ENTRY_ID_KEY] = str(first.get("entry_id") or "")
    else:
        session_state.pop("_karaoke_active_pick_key", None)
        session_state.pop(KARAOKE_ACTIVE_ENTRY_ID_KEY, None)
        session_state.pop(KARAOKE_SESSION_INDEX_KEY, None)


#: The key a finished performance just handed back, and the song it belonged to. It exists
#: because the live Practice Key control is a Streamlit WIDGET: once it has been instantiated in
#: a run its session value cannot be rewritten, and End Set is handled inline after the sidebar
#: has rendered - so tonight's key survives in the widget, wins the next rerun, and the catalog
#: reconciler saves it as the song's own. Chasing it through the session does not work; refusing
#: the write does.
RELEASED_PERFORMANCE_KEY = "_karaoke_released_performance_key"


def note_released_performance_key(session_state: Any, pick_key: str, key: str) -> None:
    """Remember that ``key`` was tonight's key for ``pick_key``, not the song's own."""
    pick, tok = str(pick_key or "").strip(), str(key or "").strip()
    if not pick or not tok:
        return
    try:
        session_state[RELEASED_PERFORMANCE_KEY] = {"pick": pick, "key": tok}
    except Exception:
        pass


def clear_released_performance_key(session_state: Any) -> None:
    try:
        session_state.pop(RELEASED_PERFORMANCE_KEY, None)
    except Exception:
        pass


def released_performance_key_pick(session_state: Any) -> str:
    """The song a finished set handed a temporary key back for, if any."""
    try:
        marker = _state(session_state).get(RELEASED_PERFORMANCE_KEY)
    except Exception:
        return ""
    if not isinstance(marker, Mapping):
        return ""
    return str(marker.get("pick") or "").strip()


def released_performance_key_blocks(session_state: Any, pick_key: str, value: str = "") -> bool:
    """Is ``value`` the key a finished set just handed back for ``pick_key``?

    Narrow by design: this song, that exact key, and only until the musician chooses something
    themselves. It says nothing about any other song, any other key, or a deliberate gesture -
    the caller decides whether the write it is guarding is a reconciliation or a choice.
    """
    pick, tok = str(pick_key or "").strip(), str(value or "").strip()
    if not pick or not tok:
        return False
    try:
        marker = _state(session_state).get(RELEASED_PERFORMANCE_KEY)
    except Exception:
        return False
    if not isinstance(marker, Mapping):
        return False
    if str(marker.get("pick") or "").strip() != pick:
        return False
    return karaoke_key_identity(tok) == karaoke_key_identity(marker.get("key"))


def release_performance_key_display(session_state: Any) -> str:
    """Leaving karaoke must not leave tonight's key behind in Backing or Practice.

    The live Practice Key scalars still hold the temporary key when a set ends. This puts the
    song's own saved key back - but only while the live value is still the temporary key this
    performance installed. If the musician has since chosen something else, that newer choice
    is theirs and stands; nothing stale is restored over it.
    """
    pick = performance_song_pick(session_state)
    if not pick:
        return ""
    entry = _performance_entry(session_state) or {}
    temporary = performance_key_for_entry(session_state, entry)
    if not temporary:
        return ""
    # On the record FIRST, and by identity rather than spelling. Everything below can decline to
    # touch the live controls - and must still not let tonight's key be reconciled into the
    # song's saved key afterwards. This used to compare raw strings and return here: the sidebar
    # widget holds "A♭ major" where the entry holds "Ab", so in the real app it left without
    # restoring anything or recording anything, which is why a fix that worked headlessly did
    # nothing in a browser.
    note_released_performance_key(session_state, pick, temporary)
    live = str(
        _state(session_state).get("display_key")
        or _state(session_state).get("concert_key")
        or ""
    ).strip()
    if karaoke_key_identity(live) != karaoke_key_identity(temporary):
        return ""
    own = ""
    try:
        from songs.practice_key_state import saved_practice_concert_key

        own = str(saved_practice_concert_key(session_state, pick, default="") or "").strip()
    except ImportError:
        own = ""
    own = own or entry_default_practice_key(entry)
    if not own or karaoke_key_identity(own) == karaoke_key_identity(temporary):
        return ""
    try:
        session_state["display_key"] = own
        session_state["concert_key"] = own
    except Exception:
        return ""
    try:
        from songs.key_state import request_display_key

        request_display_key(session_state, own)
    except ImportError:
        pass
    # These two scalars are not the only place the performance key was installed. The Backing
    # Practice Key control commits "the current owner's canonical concert key and its widget
    # together", plus _pending_display_key and _pk_user_commit_token - and a leftover widget
    # wins the next rerun, after which the catalog reconciler saves the live key as the song's
    # own. Measured: the store held D through the whole performance and through Stop, and End
    # Set still wrote Ab, from reconcile_catalog_practice_key_owner.
    #
    # So the song's own key goes back through the same production commit, rather than this
    # function keeping its own list of session keys in step with that one. This runs before the
    # active flag drops, so the commit's store write is refused by the freeze - correctly: the
    # store already holds the key being restored.
    try:
        from backing_practice_key_control import commit_backing_practice_key

        commit_backing_practice_key(session_state, own)
    except ImportError:
        pass
    except Exception:
        pass
    return own


def stop_set_playback_keep_entry(session_state: Any) -> str | None:
    """Stop Backing Track during a Karaoke set (user contract 2026-12-02).

    Stops the current song and cancels anything that would start the set again by itself (a pending
    auto-generate, a pending advance, an ended marker, the transition label) - but Now Singing stays
    on the SAME song. The next Play restarts that song and the set continues from there; only End
    Karaoke Set returns to the first song. Returns the current pick key, or None outside a set.
    """
    if not is_karaoke_session_active(session_state):
        return None
    session_state.pop(PENDING_KARAOKE_AUTO_GENERATE_KEY, None)
    session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
    session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
    session_state.pop(KARAOKE_TRANSITION_LABEL_KEY, None)
    return current_session_pick_key(session_state)


def rewind_session_to_first_entry(session_state: Any) -> str | None:
    """Stop Backing Track in Karaoke: Now Singing returns to the first entry.

    The set stays open (Karaoke Backing keeps showing it) but nothing is armed:
    the next Play starts the setlist again from that entry.
    """
    if not is_karaoke_session_active(session_state):
        return None
    session_state.pop(PENDING_KARAOKE_AUTO_GENERATE_KEY, None)
    session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
    session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
    session_state.pop(KARAOKE_TRANSITION_LABEL_KEY, None)
    return _activate_entry_at(session_state, 0)


def advance_session(session_state: Any, *, skip_repeats: bool = False) -> str | None:
    """Advance within play_count, then to the next queued entry.

    ``skip_repeats`` is the explicit "Skip to next song": it moves to the next
    setlist entry even when this entry still has plays left. Natural end of a
    song keeps playing the entry's remaining repeats.
    """
    queue = get_queue(session_state)
    if not queue or not is_karaoke_session_active(session_state):
        return None
    left = int(session_state.get(KARAOKE_ENTRY_PLAYS_LEFT_KEY) or 1)
    if left > 1 and not skip_repeats:
        session_state[KARAOKE_ENTRY_PLAYS_LEFT_KEY] = left - 1
        session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
        session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
        session_state[PENDING_KARAOKE_AUTO_GENERATE_KEY] = True
        # Same entry plays again; its key comes from the entry (Now Singing),
        # not the song's shared Practice Key store.
        return current_session_pick_key(session_state)

    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    nxt = idx + 1
    if nxt >= len(queue):
        # The final song is done: the set is complete. It stays open on that song (only End Karaoke
        # Set returns to the first song) and nothing is armed, so it never repeats by itself.
        session_state[KARAOKE_TRANSITION_LABEL_KEY] = "Karaoke set complete"
        session_state[KARAOKE_SET_COMPLETE_KEY] = True
        session_state.pop(PENDING_KARAOKE_AUTO_GENERATE_KEY, None)
        session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
        session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
        return None
    session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
    session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
    session_state[PENDING_KARAOKE_AUTO_GENERATE_KEY] = True
    return _activate_entry_at(session_state, nxt)


def regress_session(session_state: Any) -> str | None:
    """Step back to the previous queued entry."""
    queue = get_queue(session_state)
    if not queue or not is_karaoke_session_active(session_state):
        return None
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    prev_idx = idx - 1
    if prev_idx < 0:
        return None
    session_state.pop(KARAOKE_SONG_ENDED_KEY, None)
    session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, None)
    session_state[PENDING_KARAOKE_AUTO_GENERATE_KEY] = True
    return _activate_entry_at(session_state, prev_idx)


def previous_session_pick_key(session_state: Any) -> str | None:
    if not is_karaoke_session_active(session_state):
        return None
    queue = get_queue(session_state)
    if not queue:
        return None
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    if idx - 1 < 0:
        return None
    return str(queue[idx - 1].get("pick_key") or "") or None


def upcoming_session_pick_keys(session_state: Any, *, limit: int = 3) -> list[str]:
    if not is_karaoke_session_active(session_state):
        return []
    queue = get_queue(session_state)
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    return [str(e.get("pick_key") or "") for e in queue[idx + 1 : idx + 1 + max(0, int(limit))]]


def upcoming_session_entries(session_state: Any, *, limit: int = 3) -> list[dict[str, Any]]:
    if not is_karaoke_session_active(session_state):
        return []
    queue = get_queue(session_state)
    idx = int(session_state.get(KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    return [copy.deepcopy(e) for e in queue[idx + 1 : idx + 1 + max(0, int(limit))]]


# ---------------------------------------------------------------------------
# Countdown / prefs
# ---------------------------------------------------------------------------


def countdown_enabled(session_state: Any) -> bool:
    raw = _state(session_state).get(KARAOKE_COUNTDOWN_KEY)
    if raw is None:
        return True
    return bool(raw)


def countdown_seconds(session_state: Any) -> int:
    raw = _state(session_state).get(KARAOKE_COUNTDOWN_SECONDS_KEY)
    try:
        if raw is None:
            return 5
        n = int(raw)
    except (TypeError, ValueError):
        return 5
    return max(1, min(10, n))


def consume_pending_auto_generate(session_state: Any) -> bool:
    return bool(session_state.pop(PENDING_KARAOKE_AUTO_GENERATE_KEY, False))


def auto_advance_enabled(session_state: Any) -> bool:
    raw = _state(session_state).get(KARAOKE_AUTO_ADVANCE_KEY)
    if raw is None:
        return True
    return bool(raw)


def show_chords_enabled(session_state: Any) -> bool:
    raw = _state(session_state).get(KARAOKE_SHOW_CHORDS_KEY)
    if raw is None:
        return True
    return bool(raw)


_LYRIC_COLOR_OPTIONS = ("white", "gold", "cyan", "cream")


def lyric_color(session_state: Any) -> str:
    raw = _state(session_state).get(KARAOKE_LYRIC_COLOR_KEY)
    token = str(raw or "").strip().lower()
    if token in _LYRIC_COLOR_OPTIONS:
        return token
    return "white"


def request_advance(session_state: Any, *, reason: str = "user") -> None:
    if not is_karaoke_session_active(session_state):
        return
    session_state[PENDING_KARAOKE_ADVANCE_KEY] = True
    if reason == "audio_ended":
        session_state[KARAOKE_TRANSITION_LABEL_KEY] = "Next song"
    elif reason == "skip":
        session_state[KARAOKE_TRANSITION_LABEL_KEY] = "Skipping ahead"
    else:
        session_state[KARAOKE_TRANSITION_LABEL_KEY] = "Continue"


def consume_pending_advance(session_state: Any) -> str | None:
    if not session_state.pop(PENDING_KARAOKE_ADVANCE_KEY, False):
        return None
    return advance_session(session_state)


def note_song_ended(session_state: Any) -> None:
    """JS bridge / player marks the current track finished."""
    if not is_karaoke_session_active(session_state):
        return
    session_state[KARAOKE_SONG_ENDED_KEY] = True
    if auto_advance_enabled(session_state):
        request_advance(session_state, reason="audio_ended")


_VOICE_WORDING: dict[str, dict[str, str]] = {
    "backing_page_title": {"default": "Backing Track", "voice": "Vocal Performance Mode"},
    "backing_page_subtitle": {
        "default": "Generate accompaniment matched to your active song - then play along.",
        "voice": (
            "Sing along to a backing track shaped for your voice - "
            "phrasing, breath, and emotional delivery first."
        ),
    },
    "backing_kicker": {
        "default": "Active song · Backing Track",
        "voice": "Now Singing · Vocal Performance",
    },
    "active_song_kicker": {"default": "Active Song", "voice": "Now Singing"},
    "queue_section_title": {
        "default": "Performance Setlist",
        "voice": "Karaoke Performance Setlist",
    },
    "queue_empty_caption": {
        "default": "Add songs from the catalog below to build your setlist.",
        "voice": (
            "Build your karaoke setlist — each entry keeps the Practice Key "
            "from the sidebar at the moment you add it."
        ),
    },
    "add_to_queue_button": {"default": "Add to Setlist", "voice": "Add to Karaoke Queue"},
    "remove_from_queue": {"default": "Remove", "voice": "Remove from Setlist"},
    "start_session_button": {"default": "Start Performance", "voice": "Start Karaoke Set"},
    "stop_session_button": {"default": "End Performance", "voice": "End Karaoke Set"},
    "continue_button": {"default": "Continue to next song", "voice": "Continue to next song"},
    "next_up_label": {"default": "Up next", "voice": "Next on the setlist"},
}


def voice_wording(key: str, *, voice: bool) -> str:
    """Return the voice-aware label for ``key``, or the default."""
    entry = _VOICE_WORDING.get(key)
    if not entry:
        return key
    return entry["voice"] if voice else entry["default"]


def voice_mode_modifier_classes(
    session_state: Any,
    *,
    base: str = "",
) -> str:
    """Return CSS modifier classes to layer on top of the base class string."""
    bits: list[str] = []
    if is_voice_mode(session_state):
        bits.append("inst-voice")
    if is_karaoke_session_active(session_state):
        bits.append("mode-karaoke")
    if not bits:
        return ""
    joined = " ".join(bits)
    if base and not base.endswith(" "):
        return " " + joined
    return joined


def record_vocal_score(
    session_state: Any,
    pick_key: str = "",
    *,
    accuracy: float = 0.0,
    breath_score: float | None = None,
    phrasing_score: float | None = None,
    **kwargs: Any,
) -> None:
    """Reserved hook for vocal scoring / pitch tracking (no-op)."""
    return None


def set_vocal_focus_target(
    session_state: Any,
    *,
    target: str | None = None,
    **kwargs: Any,
) -> None:
    """Reserved hook for vocal practice focus (no-op)."""
    return None


def entry_display_line(entry: dict[str, Any] | None, *, title_override: str | None = None) -> str:
    """Compact managed-setlist label: Title · Key [· Play N×].

    Uses the Practice Key **snapshot on the entry**, never the live sidebar key.
    """
    if not isinstance(entry, dict):
        return ""
    title = str(title_override if title_override is not None else entry.get("title") or "").strip()
    if not title:
        pk = str(entry.get("pick_key") or "")
        title = pk.split("\x1f", 1)[-1] if "\x1f" in pk else pk
        if title.startswith("custom::"):
            title = title.removeprefix("custom::").replace("_", " ")
        if title.startswith("composition::"):
            title = title.removeprefix("composition::").replace("_", " ")
        if " — " in title:
            title = title.split(" — ", 1)[0].strip()
    key = str(entry.get("practice_key") or "").strip() or "?"
    try:
        plays = max(1, int(entry.get("play_count") or 1))
    except (TypeError, ValueError):
        plays = 1
    base = f"{title} · {key}"
    if plays > 1:
        base = f"{base} · Play {plays}×"
    return base


def managed_setlist_display_rows(session_state: Any) -> list[dict[str, Any]]:
    """Stable view of queue rows for manage UI / tests (order, keys, labels)."""
    rows: list[dict[str, Any]] = []
    for idx, entry in enumerate(get_queue(session_state)):
        if not isinstance(entry, dict):
            continue
        try:
            plays = max(1, int(entry.get("play_count") or 1))
        except (TypeError, ValueError):
            plays = 1
        rows.append(
            {
                "index": idx,
                "entry_id": str(entry.get("entry_id") or ""),
                "pick_key": str(entry.get("pick_key") or ""),
                "practice_key": str(entry.get("practice_key") or "").strip(),
                "play_count": plays,
                "label": entry_display_line(entry),
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Karaoke isolation helpers — Backing page reads these instead of global state
# ---------------------------------------------------------------------------


def effective_catalog_pick_key(session_state: Any) -> str:
    """Return the karaoke singing pick when active, else the global catalog pick.

    Backing infrastructure should call this instead of reading
    ``active_catalog_pick_key`` directly so the Backing page renders the
    karaoke song without overwriting the global Active Song.
    """
    if is_karaoke_session_active(session_state) and is_voice_mode(session_state):
        pk = current_session_pick_key(session_state)
        if pk:
            return pk
    return str(_state(session_state).get("active_catalog_pick_key") or "").strip()


def karaoke_song_context(
    session_state: Any,
    song_library: dict,
    song_picker_catalog: dict,
) -> tuple[str, str, dict] | None:
    """Resolve the current karaoke song's (genre, title, song_data) from the catalog.

    Returns ``None`` when karaoke is inactive or the pick cannot be resolved.
    """
    if not is_karaoke_session_active(session_state) or not is_voice_mode(session_state):
        return None
    pk = current_session_pick_key(session_state)
    if not pk:
        return None
    if pk.startswith("custom::"):
        # Custom and Composition entries have no catalog row; describe them
        # from their own saved progression / document (title and home key).
        try:
            from songs.music_source import custom_original_key, custom_progression_for_pick_key

            prog = custom_progression_for_pick_key(session_state, pk)
        except ImportError:
            prog = None
        if prog:
            title = str(prog.get("name") or "").strip() or "Custom Progression"
            return (
                "Custom",
                title,
                {
                    "title": title,
                    "artist": "Your progression",
                    "genre": "Custom",
                    "key": custom_original_key(prog),
                    "pick_key": pk,
                },
            )
    if pk.startswith("composition::"):
        try:
            from composition_songs_bridge import (
                composition_home_key,
                composition_title,
                find_composition_document,
            )

            doc = find_composition_document(session_state, pk)
        except ImportError:
            doc = None
        if doc:
            title = composition_title(doc)
            return (
                "Composition",
                title,
                {
                    "title": title,
                    "artist": "Composition",
                    "genre": "Composition",
                    "key": composition_home_key(doc),
                    "pick_key": pk,
                },
            )
    sep = "\x1f"
    if sep in pk:
        genre_part, title_part = pk.split(sep, 1)
        genre_songs = song_picker_catalog.get(genre_part)
        if isinstance(genre_songs, dict):
            for title, data in genre_songs.items():
                if title == title_part or str(data.get("pick_key") or "") == pk:
                    return (genre_part, title, data)
    for genre, songs in song_picker_catalog.items():
        if not isinstance(songs, dict):
            continue
        for title, data in songs.items():
            if str(data.get("pick_key") or "") == pk:
                return (genre, title, data)
    entry = current_session_entry(session_state)
    if entry:
        return (
            str(entry.get("genre") or ""),
            str(entry.get("title") or ""),
            dict(entry),
        )
    return None


# --- ownership diagnostics ---------------------------------------------------

GLOBAL_IDENTITY_KEYS = (
    "active_catalog_pick_key",
    "selected_song",
    "active_song_state",
    "practice_concert_key",
)

EXPLICIT_GLOBAL_CHANGE_KEY = "_karaoke_explicit_global_change"


def snapshot_global_identity(session_state: Any) -> dict[str, Any]:
    """Copy the global identity keys so a later check can detect a karaoke write."""
    return {k: copy.deepcopy(session_state.get(k)) for k in GLOBAL_IDENTITY_KEYS}


def audit_global_identity(
    session_state: Any,
    before: dict[str, Any],
    *,
    where: str = "",
) -> list[dict[str, Any]]:
    """Report global identity keys a karaoke run changed toward Now Singing.

    Karaoke owns no global identity. A difference here is an ownership
    violation unless an explicit editing action authorised it (setlist click or
    Add Lyrics, which set EXPLICIT_GLOBAL_CHANGE_KEY). Returns one record per
    offending key; empty means the boundary held.
    """
    if not is_karaoke_session_active(session_state) or not is_voice_mode(session_state):
        return []
    if session_state.get(EXPLICIT_GLOBAL_CHANGE_KEY):
        return []
    singing = str(current_session_pick_key(session_state) or "").strip()
    out: list[dict[str, Any]] = []
    def _identity(v: Any) -> str:
        """The song identity a value denotes, ignoring incidental fields."""
        if isinstance(v, dict):
            return str(v.get("pick_key") or v.get("title") or "")
        return str(v or "")

    for key in GLOBAL_IDENTITY_KEYS:
        now = session_state.get(key)
        was = before.get(key)
        # Compare song IDENTITY, not dict equality. Comparing whole dicts
        # reported every incidental field update (bpm, title spelling, groove)
        # as an ownership violation, which buried the real signal: a run of 52
        # alerts that all read "PopGravity -> PopGravity". Only a change of the
        # song a key denotes, or of the practice key itself, is a violation.
        if _identity(now) == _identity(was):
            continue
        record = {
            "where": str(where or ""),
            "key": key,
            "was": _identity(was)[-30:],
            "now": _identity(now)[-30:],
            "matches_now_singing": bool(singing and _identity(now) == singing),
        }
        out.append(record)
    return out


LYRICS_TARGET_REQUEST_KEY = "_karaoke_lyrics_target_request"


def record_lyrics_target_request(session_state: Any, pick_key: str, entry_id: str = "") -> None:
    """Remember which entry an explicit Add Lyrics action asked to edit.

    Survives the rerun that performs the navigation so the editor actually
    opened can be compared against what was requested. Cleared once verified.
    """
    pk = str(pick_key or "").strip()
    if not pk:
        return
    session_state[LYRICS_TARGET_REQUEST_KEY] = {
        "pick_key": pk,
        "entry_id": str(entry_id or ""),
    }


def audit_lyrics_target(session_state: Any, opened_pick_key: str) -> dict[str, Any] | None:
    """Compare the editor that opened against the Add Lyrics request.

    Returns a record when they disagree -- the "Add lyrics for Perfect opened
    Gravity" failure -- and None when they agree or nothing was requested. This
    catches the mismatch even though no global-state mutation is involved, so a
    silently retargeted editor cannot pass unnoticed. Consumes the request.
    """
    req = session_state.get(LYRICS_TARGET_REQUEST_KEY)
    if not isinstance(req, dict):
        return None
    want = str(req.get("pick_key") or "").strip()
    got = str(opened_pick_key or "").strip()
    if not want:
        session_state.pop(LYRICS_TARGET_REQUEST_KEY, None)
        return None
    if not got:
        return None                      # editor not resolved yet this run
    session_state.pop(LYRICS_TARGET_REQUEST_KEY, None)
    if want == got:
        return None
    return {
        "requested": want,
        "opened": got,
        "entry_id": str(req.get("entry_id") or ""),
    }


LAST_EXPLICIT_GLOBAL_KEY = "_karaoke_last_explicit_global"


def remember_explicit_global_selection(session_state: Any) -> None:
    """Record the global identity an explicit editing action just established.

    Lets a later run detect that the explicit selection was reverted, which a
    single-run baseline cannot see: returning to the Backing page appeared to
    snap the sidebar back to the current playlist entry.
    """
    sel = session_state.get("selected_song")
    pick = ""
    if isinstance(sel, dict):
        pick = str(sel.get("pick_key") or "")
    pick = pick or str(session_state.get("active_catalog_pick_key") or "")
    if not pick:
        return
    session_state[LAST_EXPLICIT_GLOBAL_KEY] = {
        "pick_key": pick,
        "practice_key": str(session_state.get("practice_concert_key") or ""),
    }


def audit_explicit_global_reverted(session_state: Any) -> dict[str, Any] | None:
    """Report that a remembered explicit global selection no longer holds.

    Returns None when nothing was remembered, when it still holds, or when a
    fresh explicit action is in flight. A hit means some non-explicit path
    rewrote the user's global editing selection.
    """
    remembered = session_state.get(LAST_EXPLICIT_GLOBAL_KEY)
    if not isinstance(remembered, dict):
        return None
    if session_state.get(EXPLICIT_GLOBAL_CHANGE_KEY):
        return None
    want = str(remembered.get("pick_key") or "").strip()
    if not want:
        return None
    sel = session_state.get("selected_song")
    live_sel = str(sel.get("pick_key") or "") if isinstance(sel, dict) else ""
    live_pick = str(session_state.get("active_catalog_pick_key") or "").strip()
    now_pick = live_sel or live_pick
    if not now_pick or now_pick == want:
        return None
    singing = str(current_session_pick_key(session_state) or "").strip()
    return {
        "expected": want[-30:],
        "actual": now_pick[-30:],
        "reverted_to_now_singing": bool(singing and now_pick == singing),
    }


KARAOKE_RENDER_GENERATION_KEY = "_karaoke_render_generation"


def entry_play_marker(session_state: Any) -> str:
    """Which play of the entry's Repeat this is ("p2" = two plays left, ...).

    Part of the render generation: a Repeat's next play is a new take. Without it the second play of
    a Repeat 2 song had the SAME generation as the first, nothing keyed by it remounted, and the
    performance player stayed on the finished first take - paused at its end, never reporting "ended" -
    so the set stalled on that song (browser runs 2026-12-02, ten-song set, song 6 Repeat 2; also on Dev).
    """
    try:
        return "p{}".format(max(1, int(session_state.get(KARAOKE_ENTRY_PLAYS_LEFT_KEY) or 1)))
    except (TypeError, ValueError):
        return "p1"


def render_generation(session_state: Any) -> str:
    """Identity of the current performance render: entry id + saved key + index.

    Components keyed by this remount when the entry changes, so the previous
    entry's mounted chart, chord grid or player cannot survive underneath the
    new entry's title. Derived only from the karaoke entry -- never from the
    global Active Song, so refreshing a performance surface never requires
    touching global identity.
    """
    stored = str(session_state.get(KARAOKE_RENDER_GENERATION_KEY) or "").strip()
    if stored:
        return stored
    entry = current_session_entry(session_state) or {}
    return "{}::{}::{}::{}".format(
        str(entry.get("entry_id") or ""),
        # The key it is SOUNDING in. With the saved key here, a temporary re-key left every
        # component keyed by this generation mounted - the old key's chart and player surviving
        # under the new key's label.
        effective_entry_practice_key(session_state, entry),
        int(session_state.get(KARAOKE_SESSION_INDEX_KEY) or 0),
        entry_play_marker(session_state),
    )


#: The performed take that a Pause held (see :func:`note_paused_take`). Run-time only, never persisted.
KARAOKE_PAUSED_TAKE_KEY = "_karaoke_paused_take"


def performed_take_identity(session_state: Any) -> str:
    """The take being performed now: entry, the key it sounds in, set position and play of its Repeat.

    Always derived from the entry (never the stored render generation, which only a transition re-stamps):
    removing the sung entry from the setlist moves Now Singing without a transition.
    """
    if not is_karaoke_session_active(session_state):
        return ""
    entry = current_session_entry(session_state) or {}
    return "{}::{}::{}::{}".format(
        str(entry.get("entry_id") or ""),
        effective_entry_practice_key(session_state, entry),
        int(session_state.get(KARAOKE_SESSION_INDEX_KEY) or 0),
        entry_play_marker(session_state),
    )


def note_paused_take(session_state: Any) -> None:
    """A Pause during a Karaoke set holds THIS take (user contract 2026-12-03: Resume continues it)."""
    ident = performed_take_identity(session_state)
    if ident:
        session_state[KARAOKE_PAUSED_TAKE_KEY] = ident
    else:
        session_state.pop(KARAOKE_PAUSED_TAKE_KEY, None)


def paused_take_is_current(session_state: Any) -> bool:
    """The take a Pause held is still the one being performed (no Next / Previous / advance / re-key /
    removal of the sung entry since)."""
    held = str(session_state.get(KARAOKE_PAUSED_TAKE_KEY) or "")
    return bool(held) and held == performed_take_identity(session_state)


def held_take_lyric_text(panel: Any) -> tuple:
    """The lyric text a performance panel shows, section by section (no chords, no per-run fields).

    Part of the held-take key: the panel's chord lists are rebuilt from the loop count on every run, so the
    panel object itself is not a stable input; the words are.
    """
    if not isinstance(panel, Mapping):
        return ()
    out = []
    for name, sec in panel.items():
        if not isinstance(sec, Mapping):
            continue
        lines = tuple(str(x) for x in (sec.get("lyrics") or []))
        by_key = sec.get("lyrics_by_key")
        keyed = tuple(sorted((str(k), tuple(str(x) for x in (v or []))) for k, v in by_key.items())) \
            if isinstance(by_key, Mapping) else ()
        if lines or keyed:
            out.append((str(name), lines, keyed))
    return tuple(out)


#: The performance player's HTML for the take being performed (one slot: the latest take only).
KARAOKE_HELD_TAKE_HTML_KEY = "_karaoke_held_take_html"
#: Only a page that carries its audio by URL is held (never an inline data: URL of the whole WAV).
KARAOKE_HELD_TAKE_HTML_MAX = 2_000_000


def hold_performed_take_html(session_state: Any, html: Any, *, take: str, static_audio: bool, shown: Any) -> Any:
    """The same performed take gets the same player HTML on every rerun (user contract 2026-12-03).

    Streamlit re-creates the frame whenever the HTML differs, and the new player keeps the take's frozen
    autoplay / count-in: after a Pause it counted in and played by itself. Measured 2026-12-03: Backing's loop
    count fell back to its default 2 on the card-command reruns while the take was made with 1, so the timeline
    and the HTML changed. This is a Karaoke-only containment of that drift (Backing owns the loop count).

    ``take`` is the mounted take (audio URL | transport generation | Karaoke playback generation); ``shown`` is
    everything that changes what the panel SHOWS mid-song (instrument, written key / transposition, Practice
    Key, lyrics, labels, Karaoke settings). A different take, entry, play of a Repeat, key or ``shown`` value -
    or a setting changed while paused (restart on Resume) - gets the new HTML.
    """
    import hashlib

    ident = performed_take_identity(session_state)
    restart = False
    try:
        from backing_transport_intent import restart_on_resume

        restart = bool(restart_on_resume(session_state))
    except Exception:
        restart = False
    if (not ident or not take or not static_audio or restart or not isinstance(html, str)
            or len(html) > KARAOKE_HELD_TAKE_HTML_MAX):
        session_state.pop(KARAOKE_HELD_TAKE_HTML_KEY, None)
        return html
    digest = hashlib.sha1(repr(shown).encode("utf-8", "replace")).hexdigest()
    key = f"{ident}|{take}|{digest}"
    held = session_state.get(KARAOKE_HELD_TAKE_HTML_KEY)
    if isinstance(held, Mapping) and held.get("key") == key and isinstance(held.get("html"), str):
        return held["html"]
    session_state[KARAOKE_HELD_TAKE_HTML_KEY] = {"key": key, "html": html}
    return html
