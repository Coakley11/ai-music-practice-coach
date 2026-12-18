"""Each song + Practice Key is its own Multitrack recording (owner decision 2026-12-13).

After recording *I'll Remember April* in G major and moving to another song, Multitrack still
showed the G major tracks. Nothing compared the workspace's own song and key with the song and
key in front of the musician, so the old layers, backing, mixer and project link were simply
carried along.

**The rule.** The workspace remembers the song and Practice Key it was last used with (its
*context*). When Multitrack opens with a different song, or the same song in a different
Practice Key, the musician gets a clean workspace with the normal Multitrack defaults:

* nothing unsaved (a saved project with no changes, a backing track with no instrument, an
  empty workspace) - it starts clean straight away, without a question;
* unsaved recordings or changes - one question first, before anything is drawn or cleared:
  **Save and start new** / **Start new without saving** / **Cancel**.

**Only on Multitrack.** Changing songs or keys anywhere else never asks anything; the question
is settled the moment Multitrack opens. The commit-time song guard that used to hold a Catalog
pick on other pages no longer does (``multitrack_navigation_guard``).

**A Practice Key changed while ON Multitrack** (owner 2026-12-14) is a new session too, decided
on the very next run: saved and unchanged starts clean, unsaved work gets the same question. Its
Cancel puts the previous key back through the Practice Key commit opening a project uses
(``multitrack_project_key_restore.commit_project_practice_key``) and keeps the session; Cancel
after a song change leaves Multitrack instead and changes nothing elsewhere.

**A new session is detached completely** from the project it replaced: links, the working token,
stored backing references, the loaded-project song, draft identity, and the copies of the page
snapshot (live, Back/Forward history and the saved user state). The detached project ids are
remembered; a link to one of them that comes back by any route but opening that project is
removed before the library marks it, before a save, and before a backing is prepared - so saving
the new session always creates a new project.

**Opening a saved project is deliberate.** A load (including a project of another song, and
the Practice Key restore that follows it one run later) is accepted as the new context; it is
never wiped by this check. A workspace whose own song and recorded key match the song and key
now open is also kept.

**What a reset never touches.** Saved projects and their audio. "Start new without saving"
throws away the unsaved working changes and the unsaved take files (drafts) of the previous
workspace only. Recorded audio is never transposed or relabelled: "Save and start new" files
the project under its own song and the key it was recorded in, not the sidebar's new key.

Pure session logic plus two small render helpers; every rule is unit-testable with a dict.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any, Callable, Mapping

__all__ = [
    "ACCEPT_NEXT_KEY",
    "CHOICE_CANCEL",
    "CHOICE_SAVE_AND_START_NEW",
    "CHOICE_START_NEW_WITHOUT_SAVING",
    "CONTEXT_KEY",
    "BOUND_KEY",
    "DETACHED_KEY",
    "KIND_ENTRY",
    "KIND_KEY_ON_PAGE",
    "NOTICE_KEY",
    "REVERT_KEY",
    "ON_PAGE_KEY",
    "PENDING_KEY",
    "describe_entry_prompt",
    "detach_from_previous_project",
    "enforce_session_context",
    "bind_project",
    "note_new_take",
    "NEW_TAKES_KEY",
    "guard_detached_project_link",
    "guard_save_target",
    "live_key_fields",
    "note_project_loaded",
    "note_studio_page_run",
    "pending_entry_switch",
    "render_entry_prompt",
    "render_switch_notice",
    "reset_to_clean_workspace",
    "resolve_entry_choice",
    "workspace_context",
    "workspace_save_key_fields",
]

#: The song + Practice Key this workspace was last used with on Multitrack. Persisted with the
#: user state (``music_persistent_state._PERSIST_KEYS``) so a refresh is not a song change.
CONTEXT_KEY = "_mt_session_context"
#: The open question when Multitrack opened with another song or key over unsaved work. Its own
#: key, not ``multitrack_switch_intent.PENDING_KEY``: that one is also drawn in the sidebar of
#: every page, and this question must never appear anywhere but Multitrack.
PENDING_KEY = "_mt_session_switch_pending"
#: Set while the musician stays on Multitrack; dropped by the first run of any other page, so
#: the next Multitrack run is an *entry*.
ON_PAGE_KEY = "_mt_session_on_page"
#: One shot, set when a saved project is opened: the next check accepts the song and key in
#: front of the musician as this workspace's context.
ACCEPT_NEXT_KEY = "_mt_session_accept_next"
#: One line for the page the musician lands on after Cancel.
NOTICE_KEY = "_mt_session_switch_notice"
#: Saved projects a new workspace was detached from (persisted). A link to one of them that comes
#: back by any route other than deliberately opening that project is removed again, so a new
#: recording can never be saved into - or prepare its backing into - another project (12-14).
DETACHED_KEY = "_mt_session_detached"
#: After Cancel on a Practice Key changed on Multitrack: the key is being put back. Until the
#: sidebar shows it again (at most a few runs) the not-yet-reverted key is not a new change.
REVERT_KEY = "_mt_session_key_revert"
#: The saved project this workspace is bound to, and the song + Practice Key it was bound in
#: (opened on purpose, or saved here). Persisted. A save into the linked project is trusted only
#: while the song and key are still those; otherwise the save checks the project's own song and
#: key (``guard_save_target``).
BOUND_KEY = "_mt_session_bound_project"

#: Instruments recorded since the linked project was opened or last saved: ``{slot: {owner_keys, key}}``,
#: the song and key each was played in. Opening another song's project on purpose is fine, and so is
#: changing its mix; a NEW take of the song now open must not be saved into it (12-17).
NEW_TAKES_KEY = "_mt_session_new_takes"

#: Why the question is asked: Multitrack opened with another song or key, or the Practice Key
#: was changed while staying on Multitrack (owner 2026-12-14: a fresh session too; its Cancel
#: puts the previous key back and stays).
KIND_ENTRY = "entry"
KIND_KEY_ON_PAGE = "key_on_page"

#: Everything that ties a workspace to a saved project or to the audio stored for one. A new
#: workspace drops all of it (owner 2026-12-14: detach completely).
_PROJECT_LINK_KEYS = ("multitrack_catalog_active_id", "mt_hist_active_item",
                      "_last_catalog_multitrack_id", "multitrack_history_loaded_item_key")
_DETACH_KEYS = _PROJECT_LINK_KEYS + (
    "_mt_loaded_backing_project_id", "_mt_session_backing_storage_ref", "mt_backing_storage_ref",
    "_mt_loaded_project_song", "_mt_loaded_project_original_key", "_pending_catalog_multitrack_id",
    "multitrack_id", "_mt_project_context_mid", "multitrack_history_loaded_notes",
)

CHOICE_SAVE_AND_START_NEW = "Save and start new"
CHOICE_START_NEW_WITHOUT_SAVING = "Start new without saving"
CHOICE_CANCEL = "Cancel"
RETURN_SONG_KEY = "_mt_return_song"
CHOICES = (CHOICE_SAVE_AND_START_NEW, CHOICE_START_NEW_WITHOUT_SAVING, CHOICE_CANCEL)

_KEY_FIELD_NAMES = ("original_key", "display_key", "practice_concert_key", "written_key",
                    "guitar_shape_key")


# ------------------------------------------------------------------------------ small helpers
def _text(value: Any) -> str:
    return str(value or "").strip()


def _get(ss: Any, key: str, default: Any = None) -> Any:
    try:
        return ss.get(key, default)
    except Exception:
        return default


def _set(ss: Any, key: str, value: Any) -> None:
    try:
        ss[key] = value
    except Exception:
        pass


def _pop(ss: Any, key: str) -> Any:
    try:
        return ss.pop(key, None)
    except Exception:
        return None


def _active_pick(ss: Any) -> str:
    try:
        from songs.state import ACTIVE_CATALOG_PICK_KEY
    except Exception:
        ACTIVE_CATALOG_PICK_KEY = "active_catalog_pick_key"
    return _text(_get(ss, ACTIVE_CATALOG_PICK_KEY))


def _same_key(a: Any, b: Any) -> bool:
    """Enharmonic spellings are the same key (Bb = A#). Unreadable tokens compare as text."""
    a, b = _text(a), _text(b)
    if a == b:
        return True
    try:
        from song_card_keys import same_key

        return bool(same_key(a, b))
    except Exception:
        return False


def _key_words(token: Any) -> str:
    try:
        from multitrack_project_key_restore import _key_words as words

        return _text(words(_text(token))) or _text(token)
    except Exception:
        return _text(token)


def _owner_keys(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    try:
        return [_text(v) for v in (value or ()) if _text(v)]
    except TypeError:
        return []


def _same_owner(a: Any, b: Any) -> bool:
    """Both name the same song. Unknown on either side cannot prove a difference."""
    left, right = set(_owner_keys(a)), set(_owner_keys(b))
    if not left or not right:
        return True
    return bool(left & right)


def _current_owner_keys(ss: Any) -> list[str]:
    """The Global Active song, as owner keys (``catalog|<pick>``, ``custom|<id>``, ...)."""
    try:
        import multitrack_work_state as w

        return _owner_keys(w._song_owner_keys(ss))
    except Exception:
        return []


#: How many Multitrack runs after a restore are given to settle before the check decides anyway.
RESTORE_GRACE_RUNS = 3
#: ``{"stamp": <restore time>, "runs": n}`` - Multitrack runs seen since that restore.
RESTORE_WINDOW_KEY = "_mt_session_restore_window"


def _restore_in_progress(ss: Any) -> bool:
    """While a refresh is still putting the session back, the song in front of us may be a
    stand-in - deciding then could clear a workspace that belongs to the song about to return.

    Bounded (browser 12-14): ``authoritative_restore_in_progress`` is not a "this refresh is still
    running" signal. It is true whenever the restore-phase COMPLETE flag is missing and a restore
    was EVER applied - ``_suite_persist_restore_applied`` is set by every restore and never cleared
    (suite_user_persistence.py:1213), and COMPLETE is set once by the startup finalize
    (music_persistent_state.py:476) but dropped by every later applied sync
    (music_restore_phase.py:77, called at music_persistent_state.py:5193) or by
    ``clear_stale_restore_completion_flags`` (music_workspace_hydration.py:77-90), with the
    finalize never running again (music_persistent_state.py:366-367). On the VM it stayed true for
    the whole session, so every check was deferred. Here it may defer at most
    ``RESTORE_GRACE_RUNS`` Multitrack runs per restore (a new restore, a new window).
    """
    try:
        from music_restore_phase import authoritative_restore_in_progress

        in_progress = bool(authoritative_restore_in_progress(ss))
    except Exception:
        in_progress = False
    if not in_progress:
        _pop(ss, RESTORE_WINDOW_KEY)
        return False
    stamp = _text(_get(ss, "_suite_persist_last_restore_at")) or "restore"
    window = _get(ss, RESTORE_WINDOW_KEY)
    runs = 0
    if isinstance(window, Mapping) and _text(window.get("stamp")) == stamp:
        try:
            runs = int(window.get("runs") or 0)
        except (TypeError, ValueError):
            runs = RESTORE_GRACE_RUNS
    runs += 1
    _set(ss, RESTORE_WINDOW_KEY, {"stamp": stamp, "runs": runs})
    return runs <= RESTORE_GRACE_RUNS


# ------------------------------------------------------------------- trace (opt-in, read-only)
def _trace_on() -> bool:
    """On when MUSIC_MT_SESSION_TRACE is set, or a test harness put ``_mt_session_trace.on`` in the data folder."""
    if os.environ.get("MUSIC_MT_SESSION_TRACE"):
        return True
    try:
        return os.path.exists(os.path.join(os.environ.get("MUSIC_APP_DATA_DIR") or ".", "_mt_session_trace.on"))
    except Exception:
        return False


def _trace(ss: Any, stage: str, **fields: Any) -> None:
    """One JSON line per decision when ``MUSIC_MT_SESSION_TRACE`` is set (browser diagnosis).

    Records the project link keys as the session holds them at that moment, so a link that comes
    back after a reset can be pinned to the run and the step where it reappeared.
    """
    if not _trace_on():
        return
    try:
        row = {"t": round(time.time(), 3), "stage": stage}
        row.update({k: ("" if v is None else v) for k, v in fields.items()})
        for key in _PROJECT_LINK_KEYS + ("studio_page", "active_catalog_pick_key",
                                         "display_key", ON_PAGE_KEY):
            row[key] = _text(_get(ss, key))
        record = _get(ss, CONTEXT_KEY)
        if isinstance(record, Mapping):
            row["ctx_key"] = _text(record.get("key"))
            row["ctx_owner"] = list(record.get("owner_keys") or [])
        store = _get(ss, "_studio_page_snapshots")
        snap = store.get("multitrack") if isinstance(store, Mapping) else None
        if isinstance(snap, Mapping):
            row["snapshot_link"] = _text(snap.get("multitrack_catalog_active_id")
                                         or snap.get("_last_catalog_multitrack_id"))
        row["detached"] = list(_get(ss, DETACHED_KEY) or [])
        path = os.path.join(os.environ.get("MUSIC_APP_DATA_DIR") or ".", "_mt_session_trace.jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=True, default=str) + chr(10))
    except Exception:
        pass


# ------------------------------------------------------------- detaching from a saved project
def _linked_project_ids(ss: Any) -> list[str]:
    ids: list[str] = []
    for key in _PROJECT_LINK_KEYS + ("_mt_loaded_backing_project_id", "_pending_catalog_multitrack_id"):
        mid = _text(_get(ss, key))
        if mid and mid not in ids:
            ids.append(mid)
    return ids


def _scrub_snapshot(snap: Any) -> Any:
    """A multitrack page snapshot with every project link and stored-audio reference removed."""
    if not isinstance(snap, Mapping):
        return snap
    clean = dict(snap)
    for key in _DETACH_KEYS:
        clean.pop(key, None)
    return clean


def _scrub_snapshots(ss: Any) -> None:
    """The page snapshot and the Back / Forward history copies of the Multitrack page.

    Each of them can be applied to the session again later (a page transition, a refresh, a
    history step), and each still named the previous project.
    """
    store = _get(ss, "_studio_page_snapshots")
    if isinstance(store, dict) and isinstance(store.get("multitrack"), Mapping):
        store["multitrack"] = _scrub_snapshot(store["multitrack"])
    for stack_key in ("studio_nav_back", "studio_nav_forward"):
        stack = _get(ss, stack_key)
        if not isinstance(stack, list):
            continue
        for i, entry in enumerate(stack):
            if (isinstance(entry, dict) and str(entry.get("page") or "") == "multitrack"
                    and isinstance(entry.get("snapshot"), Mapping)):
                stack[i] = {**entry, "snapshot": _scrub_snapshot(entry["snapshot"])}


def detach_from_previous_project(ss: Any) -> list[str]:
    """Cut every tie between the workspace and the project it showed. Returns the project ids.

    The ids are remembered (``DETACHED_KEY``) so a link that returns by any other route than
    opening that project on purpose is removed again (``guard_detached_project_link``).
    Saved projects and their stored audio are not touched.
    """
    ids = _linked_project_ids(ss)
    for key in _DETACH_KEYS:
        _pop(ss, key)
    _pop(ss, BOUND_KEY)
    _pop(ss, NEW_TAKES_KEY)
    if ids:
        fence = [m for m in _owner_keys(_get(ss, DETACHED_KEY)) if m not in ids] + ids
        _set(ss, DETACHED_KEY, fence[-20:])
    _scrub_snapshots(ss)
    _trace(ss, "detached", ids=ids)
    return ids


def guard_detached_project_link(ss: Any, *, where: str = "") -> bool:
    """Remove a link to a project this workspace was detached from. True when one was removed.

    Cheap (a few lookups); called on every Multitrack run, by the Project Library before it marks
    a row "Currently loaded", and before a save or a backing preparation writes to a project.
    """
    fence = set(_owner_keys(_get(ss, DETACHED_KEY)))
    if not fence:
        return False
    linked = [m for m in _linked_project_ids(ss) if m in fence]
    if not linked:
        return False
    _trace(ss, "relink_removed", where=where, ids=linked)
    for key in _DETACH_KEYS:
        _pop(ss, key)
    _scrub_snapshots(ss)
    return True


def _live_song_and_key(ss: Any, key_fields: Mapping[str, Any] | None = None) -> tuple[list[str], str]:
    """The song + Practice Key a save is made in.

    With ``key_fields`` (a save of the workspace under its own context: Save and start new, the
    Library prompt) that is the recording's own song and the key the fields name; otherwise the
    Global Active song and the Practice Key now.
    """
    if isinstance(key_fields, Mapping) and key_fields:
        try:
            from multitrack_work_state import recording_owner

            owners = _owner_keys(recording_owner(ss).get("keys"))
        except Exception:
            owners = []
        return owners, _text(key_fields.get("practice_concert_key") or key_fields.get("display_key"))
    owners = _current_owner_keys(ss)
    if not owners:
        return [], ""
    return owners, _text(live_key_fields(ss).get("practice_concert_key"))


def bind_project(ss: Any, mid: str, *, key_fields: Mapping[str, Any] | None = None) -> None:
    """Remember that the workspace is (now) this project, in the song and key in front of it."""
    mid = _text(mid)
    if not mid:
        return
    owners, key = _live_song_and_key(ss, key_fields)
    _set(ss, BOUND_KEY, {"mid": mid, "owner_keys": owners, "key": key})
    _pop(ss, NEW_TAKES_KEY)


def note_new_take(ss: Any, slot: str, key: str = "") -> None:
    """An instrument was just recorded while a saved project is open: remember for which song and key."""
    slot = _text(slot)
    if not slot or not _active_link(ss):
        return
    owners, live_key = _live_song_and_key(ss)
    takes = _get(ss, NEW_TAKES_KEY)
    takes = dict(takes) if isinstance(takes, Mapping) else {}
    takes[slot] = {"owner_keys": owners, "key": _text(key) or live_key}
    _set(ss, NEW_TAKES_KEY, takes)


def _foreign_take(ss: Any, row: Mapping[str, Any]) -> str:
    """"song" / "key" when an instrument recorded since the project was opened belongs to another one."""
    takes = _get(ss, NEW_TAKES_KEY)
    if not isinstance(takes, Mapping) or not takes:
        return ""
    row_owners, row_keys = _row_song_and_keys(row)
    for take in takes.values():
        if not isinstance(take, Mapping):
            continue
        owners, key = _owner_keys(take.get("owner_keys")), _text(take.get("key"))
        if row_owners and owners and not set(row_owners) & set(owners):
            return "song"
        if key and row_keys and not any(_same_key(k, key) for k in row_keys):
            return "key"
    return ""


def _active_link(ss: Any) -> str:
    for key in ("_last_catalog_multitrack_id", "multitrack_catalog_active_id", "mt_hist_active_item"):
        mid = _text(_get(ss, key))
        if mid:
            return mid
    return ""


def _project_row(mid: str, st: Any = None) -> dict[str, Any]:
    try:
        import media_multitrack_catalog as mmc

        catalog = mmc.load_media_catalog(st=st)
        for row in catalog.get("multitrack_sessions") or []:
            if isinstance(row, Mapping) and _text(row.get("multitrack_id")) == mid:
                return dict(row)
    except Exception:
        return {}
    return {}


def _row_song_and_keys(row: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """The project's own song (owner keys) and the key(s) its layers were recorded in."""
    owners: list[str] = []
    try:
        from multitrack_work_state import owner_key
    except Exception:
        owner_key = None  # type: ignore[assignment]
    if owner_key is not None:
        ctx = row.get("activity_source_context")
        if isinstance(ctx, Mapping):
            k = owner_key(ctx.get("source_type"), ctx.get("source_id"))
            if k:
                owners.append(k)
        ident = row.get("recording_identity")
        if isinstance(ident, Mapping):
            k = owner_key(ident.get("song_source_type"), ident.get("song_source_id"))
            if k and k not in owners:
                owners.append(k)
    keys: list[str] = []
    for track in row.get("tracks") or []:
        if isinstance(track, Mapping) and not track.get("deleted"):
            k = _text(track.get("recording_concert_key"))
            if k and k not in keys:
                keys.append(k)
    if not keys and _text(row.get("practice_concert_key")):
        keys.append(_text(row.get("practice_concert_key")))
    return owners, keys


def guard_save_target(
    ss: Any,
    *,
    st: Any = None,
    where: str = "",
    key_fields: Mapping[str, Any] | None = None,
) -> str:
    """Never let a save (or a backing preparation) write into a project of another song or key.

    Independent of the entry check (12-14: with that check deferred, "Save project" on Tenor
    Madness renamed and overwrote the open Let It Be project). The linked project is trusted
    while the workspace is still in the song + key it was opened or saved in; otherwise its own
    song and recorded key are compared with the song + key of the save, and when either provably
    differs the link is dropped (and remembered as detached) so the save creates a NEW project.
    Returns ``""`` when the link may be used (or there is none), else ``"song"`` / ``"key"``.
    Unknown on either side never counts as a difference.
    """
    mid = _active_link(ss)
    if not mid:
        return ""
    owners, key = _live_song_and_key(ss, key_fields)
    if not owners:
        return ""
    bound = _get(ss, BOUND_KEY)
    new_takes = bool(_get(ss, NEW_TAKES_KEY))
    if (not new_takes and isinstance(bound, Mapping) and _text(bound.get("mid")) == mid
            and _same_owner(bound.get("owner_keys"), owners)
            and (not _text(bound.get("key")) or not key or _same_key(bound.get("key"), key))):
        return ""
    row = _project_row(mid, st)
    if not row:
        return ""
    row_owners, row_keys = _row_song_and_keys(row)
    reason = ""
    if (isinstance(bound, Mapping) and _text(bound.get("mid")) == mid
            and _same_owner(bound.get("owner_keys"), owners)
            and (not _text(bound.get("key")) or not key or _same_key(bound.get("key"), key))):
        # Opened on purpose and still where it was opened: only a new take of another song or key counts.
        reason = _foreign_take(ss, row)
    elif row_owners and not set(row_owners) & set(owners):
        reason = "song"
    elif key and row_keys and not any(_same_key(k, key) for k in row_keys):
        reason = "key"
    if not reason:
        return ""
    _trace(ss, "save_target_refused", where=where, mid=mid, reason=reason, key=key)
    for k in _DETACH_KEYS:
        _pop(ss, k)
    _pop(ss, BOUND_KEY)
    _pop(ss, NEW_TAKES_KEY)
    fence = [m for m in _owner_keys(_get(ss, DETACHED_KEY)) if m != mid] + [mid]
    _set(ss, DETACHED_KEY, fence[-20:])
    _scrub_snapshots(ss)
    return reason


def _unfence(ss: Any, mid: str) -> None:
    mid = _text(mid)
    fence = _owner_keys(_get(ss, DETACHED_KEY))
    if mid and mid in fence:
        _set(ss, DETACHED_KEY, [m for m in fence if m != mid])


# ------------------------------------------------------------------------ the workspace's own
def _own_recorded_key(ss: Any) -> tuple[str, list[str]]:
    """``(key, all_keys)``: the one key the recording was made in ("" when mixed or unknown)."""
    try:
        from multitrack_key_return import working_recording_keys

        known, _unknown = working_recording_keys(ss)
    except Exception:
        known = []
    if len(known) == 1:
        return known[0], list(known)
    if len(known) > 1:
        return "", list(known)
    identity = _get(ss, "mt_recording_identity")
    if isinstance(identity, Mapping) and _text(identity.get("recording_concert_key")):
        key = _text(identity.get("recording_concert_key"))
        return key, [key]
    ctx = _get(ss, "mt_activity_source_context")
    if isinstance(ctx, Mapping) and _text(ctx.get("practice_key")):
        key = _text(ctx.get("practice_key"))
        return key, [key]
    return "", []


def _own_context(ss: Any) -> dict[str, Any]:
    """Who the recording itself belongs to, read from what was frozen when it was made."""
    try:
        from multitrack_work_state import recording_owner

        owner = recording_owner(ss)
    except Exception:
        owner = {"keys": (), "title": "", "known": False}
    key, keys = _own_recorded_key(ss)
    return {"owner_keys": list(owner.get("keys") or ()), "song": _text(owner.get("title")),
            "key": key, "keys": keys}


def workspace_context(ss: Any) -> dict[str, Any]:
    """The context this workspace belongs to: the stored record, else what the recording names.

    A workspace from before this record existed is read from its own recording (the source
    context bound at the first layer, then the frozen recording identity). ``{}`` when nothing
    identifies it - an empty or unowned workspace, which is never asked about.
    """
    record = _get(ss, CONTEXT_KEY)
    if isinstance(record, Mapping) and (record.get("owner_keys") or _text(record.get("key"))):
        return dict(record)
    own = _own_context(ss)
    if not own["owner_keys"]:
        return {}
    return {"owner_keys": own["owner_keys"], "song": own["song"], "key": own["key"],
            "pick": "", "legacy": True}


def _matches(context: Mapping[str, Any], current: Mapping[str, Any]) -> bool:
    return _same_owner(context.get("owner_keys"), current.get("owner_keys")) and (
        not _text(context.get("key")) or _same_key(context.get("key"), current.get("key")))


def _matches_own(ss: Any, current: Mapping[str, Any]) -> bool:
    """The song and key now open ARE the recording's own (e.g. the song of a project opened
    from the library has since been chosen). Both sides must be known to count."""
    own = _own_context(ss)
    if not own["owner_keys"] or not own["key"]:
        return False
    if not current.get("owner_keys") or not _text(current.get("key")):
        return False
    return bool(set(own["owner_keys"]) & set(current["owner_keys"])) and _same_key(
        own["key"], current["key"])


def _accept(ss: Any, current: Mapping[str, Any]) -> None:
    """The workspace now belongs to ``current``. Written only when it changed."""
    record = {k: v for k, v in dict(current).items() if k != "at"}
    old = _get(ss, CONTEXT_KEY)
    if isinstance(old, Mapping) and {k: v for k, v in old.items() if k != "at"} == record:
        return
    record["at"] = int(time.time())
    _set(ss, CONTEXT_KEY, record)


def _resolve_key_fields(key_fields: Any, stored: Mapping[str, Any], *, pick: str,
                        current_key: str) -> dict[str, Any]:
    """The live key fields (original / practice / written / shape) for this song and key.

    ``key_fields`` may be a mapping or a zero-argument callable; the callable is only called when
    the song or key differs from the stored context, so an ordinary Multitrack run does not
    resolve keys again.
    """
    if (stored and _text(stored.get("pick")) == pick and _same_key(stored.get("key"), current_key)
            and isinstance(stored.get("key_fields"), Mapping)):
        return dict(stored["key_fields"])
    if callable(key_fields):
        try:
            key_fields = key_fields()
        except Exception:
            key_fields = None
    return dict(key_fields) if isinstance(key_fields, Mapping) else {}


def live_key_fields(ss: Any) -> dict[str, str]:
    """The key fields a save would read from the sidebar right now (``gather_practice_log_keys``)."""
    try:
        from practice_log_state import gather_practice_log_keys

        return dict(gather_practice_log_keys(ss))
    except Exception:
        return {}


def _current_record(ss: Any, *, owner_keys: list[str], song_title: str, current_key: str,
                    key_fields: Mapping[str, Any] | None, pick: str) -> dict[str, Any]:
    fields = {name: _text((key_fields or {}).get(name)) for name in _KEY_FIELD_NAMES}
    if not fields["practice_concert_key"]:
        fields["practice_concert_key"] = _text(current_key)
    if not fields["display_key"]:
        fields["display_key"] = _text(current_key)
    return {
        "owner_keys": list(owner_keys),
        "song": _text(song_title),
        "key": _text(current_key),
        "key_fields": fields,
        "pick": pick,
        # Drafts are filed under the active pick and title (multitrack_draft_store.draft_identity);
        # kept so the previous workspace's drafts can still be found after the song has changed.
        "draft_title": _text(_get(ss, "active_song_title")),
    }


# ------------------------------------------------------------------------------ the decision
def note_studio_page_run(ss: Any, page: str) -> None:
    """Called once per run with the page being drawn. Any other page ends the Multitrack visit:
    the next Multitrack run is an entry, and a question left open there is dropped (the
    workspace is untouched, and Multitrack asks again when it opens with another song or key)."""
    if _text(page).lower() == "multitrack":
        return
    _pop(ss, ON_PAGE_KEY)
    _pop(ss, PENDING_KEY)
    _pop(ss, REVERT_KEY)
    opened = _get(ss, ACCEPT_NEXT_KEY)
    if isinstance(opened, Mapping) and opened.get("used"):
        _pop(ss, ACCEPT_NEXT_KEY)          # the open was settled on Multitrack already


def note_project_loaded(ss: Any, mid: str = "") -> None:
    """A saved project was opened on purpose: accept the song and key it brings, and let its link
    stand even if an earlier new workspace was detached from it."""
    # The key the load restores reaches the sidebar a run later; it is part of the open, not a
    # Practice Key change (a restored project's layers carry no per-layer stamps to recognise it).
    keys: list[str] = []
    note = _get(ss, "_mt_key_note_meta")
    for candidate in ((note or {}).get("key") if isinstance(note, Mapping) else "",
                      _get(ss, "_mt_restore_display_key")):
        if _text(candidate) and _text(candidate) not in keys:
            keys.append(_text(candidate))
    _set(ss, ACCEPT_NEXT_KEY, {"left": 3, "keys": keys, "used": False})
    _pop(ss, PENDING_KEY)
    _pop(ss, REVERT_KEY)
    mid = mid or _text(_get(ss, "multitrack_catalog_active_id"))
    _unfence(ss, mid)
    bind_project(ss, mid)


def pending_entry_switch(ss: Any) -> dict[str, Any]:
    record = _get(ss, PENDING_KEY)
    return dict(record) if isinstance(record, Mapping) else {}


def _old_draft_identity(ss: Any, context: Mapping[str, Any]) -> dict[str, str]:
    """Where the previous workspace's unsaved takes are filed, captured before anything moves."""
    try:
        from multitrack_draft_store import draft_identity

        identity = dict(draft_identity(ss))
    except Exception:
        return {}
    if not context.get("legacy") and "pick" in context:
        identity["song_pick"] = _text(context.get("pick"))
        identity["song_title"] = _text(context.get("draft_title"))
    return identity


def workspace_save_key_fields(ss: Any, context: Mapping[str, Any] | None = None) -> dict[str, str] | None:
    """The key fields a save of THIS workspace must carry: its own, never the sidebar's now.

    The context's key fields (captured on Multitrack while the workspace was in use) with the
    Practice Key replaced by the key the instruments were actually recorded in when that is
    known and differs. ``None`` when the workspace has no context - the save then reads the
    live sidebar as it always did.
    """
    context = dict(context) if isinstance(context, Mapping) else workspace_context(ss)
    if not context:
        return None
    fields = {name: _text((context.get("key_fields") or {}).get(name)) for name in _KEY_FIELD_NAMES}
    if not fields["practice_concert_key"]:
        fields["practice_concert_key"] = _text(context.get("key"))
        fields["display_key"] = fields["display_key"] or _text(context.get("key"))
    own_key, _all = _own_recorded_key(ss)
    if own_key and not _same_key(own_key, fields["practice_concert_key"]):
        # The take was played in another key than the one the page was last on: label it with
        # the key it was played in. Written / shape keys belonged to the other key - unknown now.
        fields.update(practice_concert_key=own_key, display_key=own_key,
                      written_key="", guitar_shape_key="")
    loaded_original = _text(_get(ss, "_mt_loaded_project_original_key"))
    if loaded_original and _text(_get(ss, "multitrack_catalog_active_id")):
        fields["original_key"] = loaded_original
    if not any(fields.values()):
        return None
    return fields


def _project_name_if_open(ss: Any) -> str:
    if not _text(_get(ss, "multitrack_catalog_active_id") or _get(ss, "_last_catalog_multitrack_id")):
        return ""
    return _text(_get(ss, "mt_history_save_name"))


def enforce_session_context(ss: Any, **kwargs: Any) -> dict[str, Any]:
    """See ``_enforce_session_context``; every outcome is traced (opt-in) with what it was given."""
    out = _enforce_session_context(ss, **kwargs)
    if _trace_on():
        _trace(ss, "enforce", action=_text((out or {}).get("action")), reason=_text((out or {}).get("reason")),
               song=_text(kwargs.get("song_title")), key=_text(kwargs.get("current_key")))
    return out


def _enforce_session_context(
    ss: Any,
    *,
    song_title: str = "",
    current_key: str = "",
    key_fields: Mapping[str, Any] | Callable[[], Mapping[str, Any]] | None = None,
    owner_keys: Any = None,
    st: Any = None,
) -> dict[str, Any]:
    """Run at the top of the Multitrack page, before any Multitrack widget exists.

    Returns ``{"action": ...}``:

    ``keep``      same song and key (or nothing can be told yet): the workspace is untouched.
    ``accept``    a project was just opened, or the workspace had no context: it is adopted.
    ``reset``     another song or key, nothing unsaved: a clean workspace, no question.
    ``ask``       another song or key over unsaved work: the question is open
                  (``pending_entry_switch``) and the page must render it and stop.
    ``deferred``  a refresh is still restoring the session; nothing is decided this run.

    "Another key" counts on entry AND while staying on Multitrack (owner 2026-12-14): a Practice
    Key changed in the sidebar on this page is a new recording session, like a song change.
    """
    if _restore_in_progress(ss):
        _trace(ss, "deferred")
        return {"action": "deferred"}
    guard_detached_project_link(ss, where="multitrack_run")
    entering = not bool(_get(ss, ON_PAGE_KEY))
    if entering:
        _pop(ss, REVERT_KEY)

    pick = _active_pick(ss)
    stored = _get(ss, CONTEXT_KEY)
    stored = dict(stored) if isinstance(stored, Mapping) else {}
    if owner_keys is None:
        if not entering and stored.get("owner_keys") and _text(stored.get("pick")) == pick:
            owner_keys = stored["owner_keys"]          # same song as last run: no lookup
        else:
            owner_keys = _current_owner_keys(ss)
    current = _current_record(
        ss, owner_keys=_owner_keys(owner_keys), song_title=song_title, current_key=current_key,
        key_fields=_resolve_key_fields(key_fields, stored, pick=pick, current_key=current_key),
        pick=pick)
    pending = pending_entry_switch(ss)
    if not current["owner_keys"] or not current["key"]:
        # Cannot tell which song or key is open: change nothing, and decide on a later run.
        if pending and not entering:
            return {"action": "ask", "pending": pending}
        return {"action": "keep", "reason": "unknown_current"}

    if pending:
        target = pending.get("target") if isinstance(pending.get("target"), Mapping) else {}
        if not entering and target and _same_owner(target.get("owner_keys"), current["owner_keys"]) \
                and _same_key(target.get("key"), current["key"]):
            return {"action": "ask", "pending": pending}
        # From an earlier visit, or the song / key moved again while it was open: decide afresh.
        _pop(ss, PENDING_KEY)

    opened = _get(ss, ACCEPT_NEXT_KEY)
    if opened:
        opened = dict(opened) if isinstance(opened, Mapping) else {"left": 1, "keys": [], "used": False}
        keys = [k for k in (opened.get("keys") or ()) if _text(k)]
        first = not opened.get("used")
        restored = (not first) and any(_same_key(k, current["key"]) for k in keys)
        left = int(opened.get("left") or 0) - 1
        if restored or left <= 0 or (first and not keys):
            _pop(ss, ACCEPT_NEXT_KEY)        # settled: nothing further belongs to the open
        else:
            _set(ss, ACCEPT_NEXT_KEY, {**opened, "left": left, "used": True})
        if first or restored:
            # The run that opened the project, and the run its restored key reaches the sidebar.
            _accept(ss, current)
            _set(ss, ON_PAGE_KEY, True)
            _trace(ss, "accept_project_loaded", key=current["key"])
            return {"action": "accept", "reason": "project_loaded"}

    kind = KIND_ENTRY
    if not entering and stored and _same_owner(stored.get("owner_keys"), current["owner_keys"]):
        # Still on Multitrack, same song.
        if _same_key(stored.get("key"), current["key"]) or _matches_own(ss, current):
            # Same key - or the key the recording itself was made in (the Practice Key restored one
            # run after opening a project, or "Continue recording in ..."): the same session.
            _pop(ss, REVERT_KEY)
            _accept(ss, current)
            return {"action": "keep", "reason": "on_page"}
        revert = _get(ss, REVERT_KEY)
        if isinstance(revert, Mapping) and _same_key(revert.get("from"), current["key"]) \
                and int(revert.get("left") or 0) > 0:
            # Cancel is putting the previous key back; the sidebar has not caught up yet.
            _set(ss, REVERT_KEY, {**dict(revert), "left": int(revert.get("left") or 0) - 1})
            return {"action": "keep", "reason": "key_revert_pending"}
        kind = KIND_KEY_ON_PAGE           # owner 2026-12-14: a key changed here is a new session

    previous = stored or workspace_context(ss)
    if not previous:
        _accept(ss, current)
        _set(ss, ON_PAGE_KEY, True)
        return {"action": "accept", "reason": "no_context"}
    if kind == KIND_ENTRY and (_matches(previous, current) or _matches_own(ss, current)):
        _accept(ss, current)
        _set(ss, ON_PAGE_KEY, True)
        return {"action": "keep", "reason": "same_context"}

    try:
        from multitrack_work_state import WORK_LOADED_CHANGED, WORK_UNSAVED_TAKE, classify_work

        state = classify_work(ss)
        at_risk = state in (WORK_UNSAVED_TAKE, WORK_LOADED_CHANGED)
    except Exception:
        state, at_risk = "", True        # cannot tell: ask rather than clear

    if at_risk:
        own = _own_context(ss)
        own_key = own["key"] or _text(previous.get("key"))
        record = {
            "token": uuid.uuid4().hex,
            "kind": kind,
            "state": state,
            "previous": {
                "song": own["song"] or _text(previous.get("song")),
                "key": own_key,
                "key_words": (" and ".join(_key_words(k) for k in own["keys"])
                              if len(own["keys"]) > 1 else _key_words(own_key)),
                # The Practice Key the page was on before the change: what Cancel puts back.
                "context_key": _text(previous.get("key")),
                "pick": _text(previous.get("pick")) or pick,
                "project_name": _project_name_if_open(ss),
                "owner_keys": own["owner_keys"] or _owner_keys(previous.get("owner_keys")),
                "draft_identity": _old_draft_identity(ss, previous),
                "key_fields": workspace_save_key_fields(ss, previous) or {},
            },
            "target": current,
            "error": "",
        }
        _set(ss, PENDING_KEY, record)
        _set(ss, ON_PAGE_KEY, True)
        _trace(ss, "ask", kind=kind, state=state, key=current["key"])
        return {"action": "ask", "pending": record}

    reset_to_clean_workspace(ss, song_title=current["song"], st=st)
    _accept(ss, current)
    _set(ss, ON_PAGE_KEY, True)
    _trace(ss, "reset", kind=kind, state=state, key=current["key"])
    return {"action": "reset", "state": state, "kind": kind}


# --------------------------------------------------------------------------------- the reset

def _discard_drafts_of(identity: Mapping[str, str] | None, *, st: Any = None) -> int:
    if not isinstance(identity, Mapping) or not identity:
        return 0
    try:
        from multitrack_draft_store import discard_drafts_for_identity
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        return 0
    # An unsaved project's drafts are all unsaved work. Under a saved project, a draft marked saved
    # may be that project's own copy of a layer: it stays.
    unsaved_only = not str(identity.get("project") or "").startswith("new")
    try:
        return int(discard_drafts_for_identity(identity, MULTITRACK_SLOTS,
                                               unsaved_only=unsaved_only, st=st))
    except Exception:
        return 0


#: Working-session keys a fresh workspace must not inherit that neither New Project nor Clear All
#: drops: per-layer instrument/chord views, restored-draft flags, the key note of the previous
#: project, its unanswered key question, the library-open request, the transport choices and
#: the typed name of an unsaved project.
_EXTRA_PREFIXES = ("mt_layer_instrument_", "mt_layer_chords_on_", "mt_draft_restored_")
_EXTRA_KEYS = ("_mt_key_note", "_mt_key_note_meta", "_mt_open_library", "_mt_transport_choices",
               "_mt_project_text_choices", "_mt_project_key_confirm",
               "_mt_loaded_project_original_key", "mt_backing_storage_ref", "mt_backing_duration",
               "_mt_free_layering_prev", "_mt_save_status_for", "_mt_project_save_status")


def reset_to_clean_workspace(
    ss: Any,
    *,
    song_title: str = "",
    discard_drafts_of: Mapping[str, str] | None = None,
    st: Any = None,
) -> None:
    """One clean Multitrack workspace with the normal defaults, for the song now open.

    New Project's reset plus Clear All's (layers, mix, backing audio, mixer, section and
    transport settings, project link, project-audio cache, backing versions, take timing) plus
    the leftovers neither drops. Saved projects and their stored audio are never touched. The
    unsaved take files of ``discard_drafts_of`` (the previous workspace's draft identity, taken
    before its link and token were cleared) are deleted and tombstoned when given.
    """
    _discard_drafts_of(discard_drafts_of, st=st)
    # Every tie to the project the workspace showed goes first, before anything below can save a
    # snapshot that still names it (owner 2026-12-14: a new recording never writes into another
    # project).
    detach_from_previous_project(ss)
    try:
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        MULTITRACK_SLOTS = ()  # type: ignore[assignment]
    try:
        from multitrack_session_persistence import (
            clear_multitrack_persisted_state,
            start_new_multitrack_project,
        )
    except ImportError:
        clear_multitrack_persisted_state = start_new_multitrack_project = None  # type: ignore
    if clear_multitrack_persisted_state is not None:
        # Drafts are handled above, for the identity they were filed under; Clear All's own
        # discard would look under the song open NOW.
        clear_multitrack_persisted_state(ss, discard_drafts=False)
    # Each recorder gets a fresh widget, so the previous take cannot play back or land again.
    try:
        from multitrack_takes import discard_take

        for slot in MULTITRACK_SLOTS:
            discard_take(ss, slot)
    except ImportError:
        pass
    # Before New Project's own snapshot save below: a page snapshot carries forward any of its
    # keys missing from the session, so a key dropped after it would come back from there.
    for key in list(ss.keys()):
        if str(key).startswith(_EXTRA_PREFIXES):
            _pop(ss, key)
    for key in _EXTRA_KEYS:
        _pop(ss, key)
    if start_new_multitrack_project is not None:
        start_new_multitrack_project(ss, song_title=song_title)
    try:
        from multitrack_mixer_state import reset_reverb

        reset_reverb(ss)
    except ImportError:
        pass
    try:
        from multitrack_work_state import mark_project_saved

        mark_project_saved(ss)            # nothing is at risk in an empty workspace
    except ImportError:
        pass
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(ss, "multitrack")
    except Exception:
        pass
    _scrub_snapshots(ss)
    if st is not None:
        # The saved user state still holds the previous workspace (and its project link) until the
        # next save; a later restore of it must find the new, empty workspace instead.
        try:
            from music_persistent_state import force_save_music_state

            force_save_music_state(st, reason="multitrack_new_session")
        except Exception:
            pass


# ------------------------------------------------------------------------------- the answers
def _format_error(err: Any) -> str:
    code = _text(err)
    try:
        from studio_history_ui import _format_save_error

        text = _format_save_error(code)
    except Exception:
        text = code
    if code == "catalog_save_failed" or not text:
        text = "Your saved projects could not be updated just now."
    return text


def _save_previous(ss: Any, record: Mapping[str, Any], *, st: Any = None) -> tuple[bool, str]:
    """Save the previous workspace under ITS song and recorded key, through the Library's save."""
    previous = record.get("previous") if isinstance(record.get("previous"), Mapping) else {}
    try:
        from media_multitrack_catalog import save_multitrack_session_with_notes
    except ImportError:
        return False, "Saving is not available here."
    try:
        from multitrack_mixer_state import commit_all_multitrack_mixer_widgets
        from multitrack_session_persistence import flush_multitrack_workspace_snapshot

        commit_all_multitrack_mixer_widgets(ss)
        flush_multitrack_workspace_snapshot(ss, st=st)
    except Exception:
        pass
    song = _text(previous.get("song"))
    name = _text(_get(ss, "mt_history_save_name"))
    if not name:
        try:
            from multitrack_history import default_project_name

            name = default_project_name(ss, song_title=song)
        except Exception:
            name = song or "My project"
    mode = "update" if _text(record.get("state")) == "loaded_with_changes" else "new"
    extra: dict[str, Any] = {}
    if previous.get("key_fields"):
        extra["key_fields"] = dict(previous["key_fields"])
    if previous.get("draft_identity"):
        extra["drafts_filed_under"] = dict(previous["draft_identity"])
    try:
        ok, item_key, err = save_multitrack_session_with_notes(
            ss,
            project_name=name,
            notes=_text(_get(ss, "mt_history_save_notes")),
            song_title=song,
            st=st,
            save_mode=mode,
            **extra,
        )
    except Exception as exc:
        return False, str(exc) or exc.__class__.__name__
    if not ok:
        return False, _format_error(err)
    for key in ("mt_hist_active_item", "multitrack_catalog_active_id", "_last_catalog_multitrack_id"):
        _set(ss, key, item_key)
    _set(ss, "_mt_save_status_for", item_key)
    _pop(ss, "_mt_editing_new_project")
    try:
        from multitrack_work_state import mark_project_saved

        mark_project_saved(ss)
    except ImportError:
        pass
    return True, name


def _flash(ss: Any, text: str, level: str = "success") -> None:
    try:
        from multitrack_history import FLASH_KEY
    except ImportError:
        FLASH_KEY = "mt_hist_flash"
    _set(ss, FLASH_KEY, text)
    _set(ss, "_mt_flash_level", level)


def _target_words(target: Mapping[str, Any]) -> str:
    song = _text(target.get("song")) or "this song"
    words = _key_words(target.get("key"))
    return f"{song} in {words}" if words else song


def _revert_practice_key(ss: Any, key: str, previous: Mapping[str, Any]) -> tuple[bool, str]:
    """Put the song's Practice Key back to ``key`` the way opening a project does."""
    key = _text(key)
    pick = _active_pick(ss) or _text(previous.get("pick"))
    if not pick:
        try:
            from multitrack_key_return import recording_pick_key

            pick = recording_pick_key(ss)
        except Exception:
            pick = ""
    if not key or not pick:
        return False, ""
    try:
        from multitrack_project_key_restore import commit_project_practice_key

        applied = commit_project_practice_key(ss, pick_key=pick, key=key)
    except Exception:
        applied = ""
    return (True, "") if applied else (False, "")


def _navigate_back(ss: Any) -> str:
    """Leave Multitrack for the page the musician came from (Home when there is none)."""
    target = "home"
    try:
        from studio_nav_history import NAV_BACK_STACK, STUDIO_PAGE_IDS, _normalize_stack_entry

        for entry in reversed(list(_get(ss, NAV_BACK_STACK) or [])):
            page = _text(_normalize_stack_entry(entry).get("page"))
            if page and page != "multitrack" and page in STUDIO_PAGE_IDS:
                target = page
                break
    except Exception:
        pass
    try:
        try:
            from app_ui import navigate_studio_page
        except Exception:
            from studio_nav_history import navigate_studio_page
        navigate_studio_page(ss, target)
    except Exception:
        _set(ss, "studio_page", target)
    return target


def resolve_entry_choice(
    ss: Any,
    choice: str,
    *,
    token: str = "",
    st: Any = None,
    save: Callable[[Any, Mapping[str, Any]], tuple[bool, str]] | None = None,
    navigate: Callable[[Any], Any] | None = None,
    revert_key: Callable[[Any, str, Mapping[str, Any]], tuple[bool, str]] | None = None,
) -> dict[str, Any]:
    """Carry out one answer to the open question. Used as the buttons' click callback.

    ``status``: ``stale`` (nothing open, or an older question), ``started`` (a clean workspace
    for the new song and key), ``failed`` (the save did not work: nothing changed, still
    asked), ``cancelled`` (the previous workspace is kept untouched).
    """
    record = pending_entry_switch(ss)
    if not record or (token and _text(record.get("token")) != _text(token)):
        return {"status": "stale"}
    target = record.get("target") if isinstance(record.get("target"), Mapping) else {}
    previous = record.get("previous") if isinstance(record.get("previous"), Mapping) else {}
    answer = _text(choice)

    if answer == CHOICE_CANCEL and _text(record.get("kind")) == KIND_KEY_ON_PAGE:
        # Owner 2026-12-14: Cancel on a key changed here cancels THAT change - the previous
        # Practice Key goes back, through the same commit opening a project uses (never a
        # widget written after it was drawn), and the recording session stays as it is.
        back = _text(previous.get("context_key")) or _text(previous.get("key"))
        ok, detail = (revert_key or _revert_practice_key)(ss, back, previous)
        if not ok:
            again = dict(record)
            again["error"] = detail or (f"The Practice Key could not be changed back here. Choose "
                                        f"{_key_words(back) or 'the previous key'} in the sidebar.")
            _set(ss, PENDING_KEY, again)
            return {"status": "failed", "error": again["error"]}
        _pop(ss, PENDING_KEY)
        _set(ss, REVERT_KEY, {"from": _text(target.get("key")), "to": back, "left": 3})
        _flash(ss, f"Key change cancelled. The Practice Key is back to {_key_words(back)}; "
                   "your recording is unchanged.", "info")
        return {"status": "cancelled", "reverted_to": back}

    if answer == CHOICE_CANCEL:
        _pop(ss, PENDING_KEY)
        song = _text(previous.get("song")) or "previous"
        key_words = _text(previous.get("key_words"))
        kept = f"your {song} recording in {key_words}" if key_words else f"your {song} recording"
        back_pick = _text(previous.get("pick"))
        if back_pick:
            # Owner 12-18: "Return to <project>" must really return: the previous song and key become active again
            # (done at the next page boundary, where the song catalog is available) and the musician stays on
            # Multitrack with every recording and unsaved change. It used to leave for another page with the new
            # song still active.
            _set(ss, RETURN_SONG_KEY, {"pick": back_pick, "key": _text(previous.get("context_key")) or _text(previous.get("key"))})
            _set(ss, NOTICE_KEY, f"Back on {song}{(' in ' + key_words) if key_words else ''}: {kept} is kept, with everything you recorded.")
            _pop(ss, ON_PAGE_KEY)
            _set(ss, "studio_page", "multitrack")
            return {"status": "cancelled", "returned_to": back_pick}
        _set(ss, NOTICE_KEY, f"Switch cancelled — {kept} is kept. Multitrack will ask again "
                             "when you open it with a different song or key.")
        _pop(ss, ON_PAGE_KEY)
        try:
            (navigate or _navigate_back)(ss)
        except Exception:
            pass
        return {"status": "cancelled"}

    if answer == CHOICE_SAVE_AND_START_NEW:
        try:
            ok, detail = (save or (lambda s, r: _save_previous(s, r, st=st)))(ss, record)
        except Exception as exc:                      # a save that raises is a failed save
            ok, detail = False, str(exc) or exc.__class__.__name__
        if not ok:
            again = dict(record)
            again["error"] = (f"Saving did not work, so nothing was changed. {detail}".strip())
            _set(ss, PENDING_KEY, again)
            return {"status": "failed", "error": again["error"]}
        reset_to_clean_workspace(ss, song_title=_text(target.get("song")), st=st)
        _accept(ss, target)
        _pop(ss, PENDING_KEY)
        _flash(ss, f"Saved “{detail}”. New recording started for {_target_words(target)}.")
        return {"status": "started", "saved": True, "project_name": detail}

    if answer == CHOICE_START_NEW_WITHOUT_SAVING:
        reset_to_clean_workspace(ss, song_title=_text(target.get("song")),
                                 discard_drafts_of=previous.get("draft_identity") or None, st=st)
        _accept(ss, target)
        _pop(ss, PENDING_KEY)
        _flash(ss, f"New recording started for {_target_words(target)}. "
                   "Your saved projects are not changed.")
        return {"status": "started", "saved": False}

    return {"status": "stale"}


# -------------------------------------------------------------------------------- rendering
def describe_entry_prompt(ss: Any) -> dict[str, Any]:
    """The words of the open question, or ``{}``."""
    record = pending_entry_switch(ss)
    if not record:
        return {}
    previous = record.get("previous") if isinstance(record.get("previous"), Mapping) else {}
    target = record.get("target") if isinstance(record.get("target"), Mapping) else {}
    song = _text(previous.get("song"))
    words = _text(previous.get("key_words"))
    what = f"**{song}**" if song else "your previous song"
    in_key = f" in **{words}**" if words else ""
    project = _text(previous.get("project_name"))
    if _text(record.get("state")) == "loaded_with_changes" and project:
        about = (song or "your previous song") + (f" in {words}" if words else "")
        heading = f"Your project **{project}** ({about}) has changes that are not saved."
    elif _text(record.get("state")) == "loaded_with_changes":
        heading = f"Your recording of {what}{in_key} has changes that are not saved."
    else:
        heading = f"Your recording of {what}{in_key} is not saved."
    new_song = _text(target.get("song")) or "another song"
    new_words = _key_words(target.get("key"))
    on_key = _text(record.get("kind")) == KIND_KEY_ON_PAGE
    if on_key:
        message = (f"You changed the Practice Key to **{new_words or 'another key'}**, so Multitrack "
                   "starts a new recording. What would you like to do?")
        back = _key_words(previous.get("context_key") or previous.get("key"))
        cancel_help = (f"Keeps your recording as it is and changes the Practice Key back to "
                       f"{back or 'the previous key'}.")
    else:
        now = f"**{new_song}**" + (f" in **{new_words}**" if new_words else "")
        message = (f"You are now on {now}, so Multitrack starts a new recording. "
                   "What would you like to do?")
        cancel_help = "Keeps the previous recording exactly as it is and leaves Multitrack."
    # 12-17 owner: every button says WHAT it saves, WHERE it goes and what it leaves alone.
    prev_song = song or "your previous song"
    prev_words = prev_song + (f" in {words}" if words else "")
    prev_name = project or prev_song
    saved_before = bool(project)
    dest_words = (new_song + (f" in {_text(new_words)}" if new_words else "")) if not on_key else (
        f"{song or 'this song'} in {_text(new_words) or 'the new key'}")
    dest_short = new_song if not on_key else f"{_text(new_words) or 'the new key'}"
    status = ("Unsaved changes" if _text(record.get("state")) == "loaded_with_changes" or not saved_before
              else "Saved project")
    labels = {
        CHOICE_SAVE_AND_START_NEW: f"\U0001F4BE Save {prev_name} & open {dest_short}",
        CHOICE_START_NEW_WITHOUT_SAVING: f"\U0001F4C4 Open {dest_short} without saving changes",
        CHOICE_CANCEL: f"\u21A9\uFE0F Return to {prev_name}",
    }
    save_help = (
        f"Saves the latest changes, including any newly recorded instruments, to your existing project "
        f"“{project}”, then opens a clean {dest_words} project."
        if saved_before else
        f"Saves {prev_words} as a new project (it has not been saved before), then opens a clean {dest_words} project."
    )
    discard_help = (
        f"Throws away only the unsaved changes to {prev_name} and opens a clean {dest_words} project. "
        + (f"The version of “{project}” you saved earlier stays exactly as it is." if saved_before
           else "Nothing of it has been saved, so these recordings will be gone.")
    )
    return_help = (f"Stays on {prev_words}: nothing is switched, and every recording and unsaved change you have "
                   "now is kept. " + (cancel_help if on_key else ""))
    return {
        "heading": heading,
        "message": message + f"\n\n**Now:** {prev_name} · {prev_words} · {status}.  \n**Going to:** {dest_words}.",
        "labels": labels,
        "project_name": project,
        "error": _text(record.get("error")),
        "token": _text(record.get("token")),
        "kind": _text(record.get("kind")) or KIND_ENTRY,
        "choices": list(CHOICES),
        "help": {
            CHOICE_SAVE_AND_START_NEW: save_help + " If saving does not work, nothing is changed.",
            CHOICE_START_NEW_WITHOUT_SAVING: discard_help,
            CHOICE_CANCEL: return_help,
        },
    }


def _button_label(choice: str) -> str:
    if choice == CHOICE_SAVE_AND_START_NEW:
        return "💾 Save and start new"
    return choice


def render_entry_prompt(st_obj: Any, ss: Any) -> bool:
    """Draw the open question with its three buttons. True when it was drawn.

    The buttons act in their click callbacks, which run before the next run draws anything, so
    the reset never touches a widget that already exists. Stacked full-width: the same on a
    phone and a desktop.
    """
    prompt = describe_entry_prompt(ss)
    if not prompt:
        return False
    token = prompt["token"]
    try:
        container = st_obj.container(border=True)
    except Exception:
        container = st_obj
    with container:
        st_obj.warning(prompt["heading"])
        st_obj.markdown(prompt["message"])
        if prompt["error"]:
            st_obj.error(prompt["error"])
        for choice in prompt["choices"]:
            st_obj.button(
                (prompt.get("labels") or {}).get(choice) or _button_label(choice),
                key=f"mt_sessctx_{choice.replace(' ', '_').lower()}_{token}",
                type="primary" if choice == CHOICE_SAVE_AND_START_NEW else "secondary",
                use_container_width=True,
                help=prompt["help"].get(choice, ""),
                on_click=resolve_entry_choice,
                args=(ss, choice),
                kwargs={"token": token, "st": st_obj},
            )
    return True


def render_switch_notice(st_obj: Any, ss: Any) -> bool:
    """The one line left by Cancel, on the page the musician went back to. Shown once."""
    text = _text(_pop(ss, NOTICE_KEY))
    if not text:
        return False
    try:
        st_obj.info(text)
    except Exception:
        return False
    return True
