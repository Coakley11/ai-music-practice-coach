"""A saved Karaoke setlist stays saved until the singer deliberately changes it.

The defect this closes (reproduced on dev f42e1d0b, isolated data,
``scripts/_accept_karaoke_setlist_durability.py``): every save writes a WHOLE session - to the
server's disk and to the cloud row - and the setlist rode along in it. So any session that did not
hold the setlist could erase it without anyone touching it:

1. a tab opened before the setlist existed changes page, and its save writes a session with no
   setlist to the server disk;
2. the next new session on that server restores from that disk, so it shows an empty setlist;
3. that session changes page, and its save replaces the cloud row's session - setlist gone;
4. the tab that built the setlist is now behind the cloud, so its saves are refused, silently;
5. a restart or redeploy replaces the disk, and nothing anywhere still holds the setlist.

The rule here: **only a deliberate edit can change a stored setlist.** Every edit made through the
setlist controls is stamped (``karaoke_setlist_meta.saved_at``). Whenever two copies meet - a save
meeting what is already stored, or a restore meeting the copies on disk and in the cloud - the
newest deliberate edit wins. A copy that is missing, or empty without a deliberate clear behind it,
never replaces a real setlist. A deliberate Clear is an edit like any other, so it does win.

Two deliberate edits that did not see each other (two tabs or devices, each editing the copy it
loaded) are MERGED, not raced: every edit remembers the copy it started from (``base_stamp`` and a
fingerprint per entry), so the newer edit's own changes - songs it added, songs it removed, entries
it changed - are applied on top of the other copy. Nobody's change is silently lost, and the result
does not depend on which save reaches storage first.

No expiry: nothing here ages a setlist out.
"""
from __future__ import annotations

import copy
import threading
from datetime import datetime, timezone
from typing import Any

QUEUE_KEY = "karaoke_queue"
META_KEY = "karaoke_setlist_meta"
SAVE_STATUS_KEY = "_karaoke_setlist_save_status"
TRACE_KEY = "_karaoke_setlist_durability_trace"
#: The stored version this session's setlist last agreed with: what its next edit starts from.
SYNCED_KEY = "_karaoke_setlist_synced"

_LOCK = threading.Lock()
#: Last setlist this server process wrote to (or read from) each disk state file. All sessions on a
#: server share the process, so this is what the file holds without re-reading a large file on
#: every save. A process restart empties it and the file is read once.
_DISK_SETLIST: dict[str, tuple[tuple[int, int], list | None, dict | None]] = {}


def _file_sig(path_key: str) -> tuple[int, int] | None:
    import os

    try:
        st_ = os.stat(path_key)
    except OSError:
        return None
    return (int(st_.st_mtime_ns), int(st_.st_size))


def _disk_known(path_key: str, load_prior: Any) -> tuple[list | None, dict | None]:
    """What the disk file holds now. The cache is trusted only while the file is unchanged."""
    sig = _file_sig(path_key)
    if sig is None:
        return None, None
    with _LOCK:
        hit = _DISK_SETLIST.get(path_key)
    if hit is not None and hit[0] == sig:
        return hit[1], hit[2]
    try:
        known = setlist_of(load_prior())
    except Exception:
        return None, None
    with _LOCK:
        _DISK_SETLIST[path_key] = (sig, copy.deepcopy(known[0]), copy.deepcopy(known[1]))
    return known


def now_stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _session_part(state: Any) -> dict | None:
    """The dict that holds the setlist: a disk/cloud state has it under ``session``."""
    if not isinstance(state, dict):
        return None
    inner = state.get("session")
    if isinstance(inner, dict):
        return inner
    if QUEUE_KEY in state or META_KEY in state:
        return state
    return None


def setlist_of(state: Any) -> tuple[list | None, dict | None]:
    part = _session_part(state)
    if part is None:
        return None, None
    queue = part.get(QUEUE_KEY)
    meta = part.get(META_KEY)
    return (queue if isinstance(queue, list) else None), (meta if isinstance(meta, dict) else None)


def _rank(queue: list | None, meta: dict | None) -> tuple:
    """Higher wins. Missing < legacy (no stamp) < stamped; stamped ones by time.

    Among unstamped (older) copies a non-empty one beats an empty one, so an empty list that no
    deliberate clear produced can never replace songs.
    """
    if queue is None:
        return (0,)
    stamp = str((meta or {}).get("saved_at") or "")
    if stamp:
        return (2, stamp)
    return (1, 1 if queue else 0)


def better(candidate: tuple[list | None, dict | None], incumbent: tuple[list | None, dict | None]) -> bool:
    """True when ``candidate`` should replace ``incumbent``."""
    return _rank(*candidate) > _rank(*incumbent)


def _entry_hash(entry: Any) -> str:
    import hashlib
    import json

    try:
        return hashlib.sha1(json.dumps(entry, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
    except Exception:
        return ""


def _eid(entry: Any) -> str:
    return str((entry or {}).get("entry_id") or "") if isinstance(entry, dict) else ""


def fingerprints(queue: list | None) -> dict[str, str]:
    return {_eid(e): _entry_hash(e) for e in (queue or []) if _eid(e)}


def _stamp(meta: dict | None) -> str:
    return str((meta or {}).get("saved_at") or "")


def _three_way(newer: tuple[list, dict], older: tuple[list, dict]) -> tuple[list, dict]:
    """Apply the newer edit's own changes (against the copy it started from) on top of ``older``."""
    mine, meta = newer
    theirs, older_meta = older
    base = dict((meta or {}).get("base") or {})
    mine_by_id = {_eid(e): e for e in mine if _eid(e)}
    removed = set(base) - set(mine_by_id)
    added = [e for e in mine if _eid(e) and _eid(e) not in base]
    changed = {i for i, e in mine_by_id.items() if i in base and _entry_hash(e) != base[i]}
    result: list = []
    for e in theirs or []:
        i = _eid(e)
        if i in removed:
            continue
        result.append(copy.deepcopy(mine_by_id[i]) if i in changed else copy.deepcopy(e))
    have = {_eid(e) for e in result}
    for e in added:
        if _eid(e) not in have:
            result.append(copy.deepcopy(e))
    merged_meta = {
        "saved_at": _stamp(meta),
        "count": len(result),
        "deliberate": True,
        "merged": True,
        "base_stamp": _stamp(older_meta),
        "base": fingerprints(theirs),
    }
    return result, merged_meta


def resolve(a: tuple[list | None, dict | None], b: tuple[list | None, dict | None]) -> tuple[list | None, dict | None]:
    """The setlist to keep when two copies meet (``b`` is the incumbent on a tie)."""
    sa, sb = _stamp(a[1]), _stamp(b[1])
    if not (sa and sb and a[0] is not None and b[0] is not None):
        return a if better(a, b) else b
    if sa == sb:
        return b
    newer, older = (a, b) if sa > sb else (b, a)
    base_stamp = str((newer[1] or {}).get("base_stamp") or "")
    # The newer copy was made from the older one (or from nothing on record): it simply wins.
    if not base_stamp or base_stamp == _stamp(older[1]) or not isinstance((newer[1] or {}).get("base"), dict):
        return newer
    # The newer edit started from a copy older than ``older``: two edits that did not see each other.
    if base_stamp > _stamp(older[1]):
        return newer
    return _three_way(newer, older)  # type: ignore[arg-type]


def note_synced(session: Any, setlist: tuple[list | None, dict | None]) -> None:
    """This session now agrees with this stored version: its next edit starts from it."""
    try:
        session[SYNCED_KEY] = {"stamp": _stamp(setlist[1]), "base": fingerprints(setlist[0])}
    except Exception:
        pass


def _trace(session: Any, event: str, **fields: Any) -> None:
    try:
        if session is None:
            return
        log = session.get(TRACE_KEY)
        if not isinstance(log, list):
            log = []
        rec = {"event": event, **fields}
        log.append(rec)
        session[TRACE_KEY] = log[-40:]
    except Exception:
        pass


def _summary(queue: list | None, meta: dict | None) -> dict:
    return {"songs": None if queue is None else len(queue), "stamp": str((meta or {}).get("saved_at") or "")}


# --------------------------------------------------------------------------- edits

def stamp_deliberate_edit(session: Any) -> dict:
    """Mark the session's current setlist as the singer's latest deliberate choice."""
    queue = session.get(QUEUE_KEY)
    if not isinstance(queue, list):
        queue = []
        session[QUEUE_KEY] = queue
    synced = session.get(SYNCED_KEY) if isinstance(session.get(SYNCED_KEY), dict) else {}
    prev = session.get(META_KEY) if isinstance(session.get(META_KEY), dict) else {}
    if not synced and prev.get("saved_at"):
        # No confirmed sync recorded in this session yet: start from the version it holds.
        synced = {"stamp": prev.get("base_stamp") if prev.get("unsynced") else prev.get("saved_at"),
                  "base": prev.get("base") if prev.get("unsynced") else {}}
    meta = {"saved_at": now_stamp(), "count": len(queue), "deliberate": True, "unsynced": True,
            "base_stamp": str(synced.get("stamp") or ""), "base": dict(synced.get("base") or {})}
    session[META_KEY] = meta
    _trace(session, "deliberate_edit", **_summary(queue, meta))
    return meta


# --------------------------------------------------------------------------- saves

def merge_into_state(new_state: dict, prior_state: Any, *, where: str, session: Any = None) -> dict:
    """Return ``new_state`` with the stored setlist kept when the new one may not replace it."""
    prior = setlist_of(prior_state)
    if prior[0] is None:
        return new_state
    incoming = setlist_of(new_state)
    kept = resolve(incoming, prior)
    if kept is incoming:
        return new_state
    if kept is prior:
        chosen = prior
    else:
        chosen = kept
        _trace(session, "merged_two_edits", where=where, result=_summary(*kept))
    out = dict(new_state)
    if isinstance(out.get("session"), dict):
        part = dict(out["session"])
        out["session"] = part
    elif "core" in out:
        part = {}
        out["session"] = part
    else:
        part = out
    part[QUEUE_KEY] = copy.deepcopy(chosen[0])
    if chosen[1] is not None:
        part[META_KEY] = copy.deepcopy(chosen[1])
    else:
        part.pop(META_KEY, None)
    _trace(session, "kept_stored_setlist", where=where, stored=_summary(*prior), refused=_summary(*incoming),
           result=_summary(*chosen))
    return out


def merge_disk_state(path_key: str, new_state: dict, load_prior: Any, *, session: Any = None) -> dict:
    """Disk save: keep the setlist the file holds unless this save may replace it."""
    known = _disk_known(path_key, load_prior)
    prior = {"session": {QUEUE_KEY: known[0], META_KEY: known[1]}} if known[0] is not None else None
    return merge_into_state(new_state, prior, where="disk", session=session)


def note_disk_written(path_key: str, state: Any) -> None:
    q, m = setlist_of(state)
    sig = _file_sig(path_key)
    with _LOCK:
        if sig is None:
            _DISK_SETLIST.pop(path_key, None)
        else:
            _DISK_SETLIST[path_key] = (sig, copy.deepcopy(q), copy.deepcopy(m))


def merge_cloud_full_session(incoming_full_session: Any, prior_full_session: Any, *, session: Any = None) -> Any:
    """Cloud save: the same rule against the full session the row already stores.

    When the stored setlist is kept, the saving session adopts it too, so what it shows and what
    it saves next match the row (otherwise its read-back check would see a mismatch and retry).
    """
    if not isinstance(incoming_full_session, dict):
        return incoming_full_session
    merged = merge_into_state(incoming_full_session, prior_full_session, where="cloud", session=session)
    if merged is not incoming_full_session and session is not None:
        _adopt(session, setlist_of(merged), where="cloud_save")
    return merged


def _adopt(session: Any, setlist: tuple[list | None, dict | None], *, where: str) -> None:
    queue, meta = setlist
    if queue is None:
        return
    try:
        session[QUEUE_KEY] = copy.deepcopy(queue)
        if meta is not None:
            session[META_KEY] = copy.deepcopy(meta)
        else:
            session.pop(META_KEY, None)
        _trace(session, "adopted_stored_setlist", where=where, **_summary(queue, meta))
    except Exception:
        pass


def forget_disk_file(path_key: str) -> None:
    """The file was deleted on purpose (Reset to default): forget what it held.

    Only a reset calls this, as its first step. While Reset is paused, a Music reset stops here (music_reset_pause).
    """
    from music_reset_pause import is_music_state_file, refuse_reset

    if is_music_state_file(path_key):
        refuse_reset()
    with _LOCK:
        _DISK_SETLIST.pop(path_key, None)


def reset_disk_cache_for_tests() -> None:
    with _LOCK:
        _DISK_SETLIST.clear()


# --------------------------------------------------------------------------- restores

def reconcile_session(session: Any, sources: list[tuple[str, Any]]) -> str:
    """Give the session the best setlist among its own and each restore source. Returns the winner."""
    best_name = "session"
    best = (session.get(QUEUE_KEY) if isinstance(session.get(QUEUE_KEY), list) else None,
            session.get(META_KEY) if isinstance(session.get(META_KEY), dict) else None)
    seen = {"session": _summary(*best)}
    for name, state in sources:
        cand = setlist_of(state)
        seen[name] = _summary(*cand)
        # Copies saved before stamps existed keep the old behaviour: the copy being restored
        # brings its setlist (a song added on another device arrives) - unless it is empty.
        legacy_sync = (
            name == "payload" and cand[0] and not (cand[1] or {}).get("saved_at")
            and not (best[1] or {}).get("saved_at") and _rank(*cand) == _rank(*best)
        )
        if legacy_sync:
            best, best_name = cand, name
            continue
        kept = resolve(cand, best)
        if kept is cand:
            best, best_name = cand, name
        elif kept is not best:
            best, best_name = kept, f"merged:{best_name}+{name}"
    if best_name != "session":
        session[QUEUE_KEY] = copy.deepcopy(best[0])
        if best[1] is not None:
            meta = copy.deepcopy(best[1])
            if not best_name.startswith("merged:"):
                meta.pop("unsynced", None)  # this session now holds exactly the stored version
            session[META_KEY] = meta
        else:
            session.pop(META_KEY, None)
    if best[0] is not None and not (best_name == "session" and (best[1] or {}).get("unsynced"))             and not best_name.startswith("merged:"):
        note_synced(session, best)
    _trace(session, "restore_reconcile", winner=best_name, seen=seen)
    return best_name


# --------------------------------------------------------------------------- save status

def record_save_status(session: Any, *, ok: bool, cloud_enabled: bool, cloud_ok: bool, reason: str = "") -> dict:
    queue = session.get(QUEUE_KEY) if isinstance(session.get(QUEUE_KEY), list) else []
    if cloud_enabled:
        where = "cloud" if (ok and cloud_ok) else "not_saved_to_cloud"
    else:
        where = "server" if ok else "not_saved"
    status = {"where": where, "songs": len(queue), "reason": str(reason or ""), "at": now_stamp()}
    session[SAVE_STATUS_KEY] = status
    _trace(session, "save_status", **status)
    return status


def save_status_message(status: dict | None) -> tuple[str, str]:
    """(level, text) for the setlist panel. Levels: success / error / info."""
    if not isinstance(status, dict):
        return "", ""
    n = int(status.get("songs") or 0)
    songs = f"{n} song{'s' if n != 1 else ''}"
    where = status.get("where")
    if where == "cloud":
        return "success", f"Setlist saved to your account ({songs})."
    if where == "server":
        from suite_workspace_access import visitor_mode

        if visitor_mode():
            return "info", f"Setlist kept in this tab only ({songs}). It is lost when you refresh or close the tab."
        return "info", f"Setlist saved ({songs}). Cloud storage is not set up for this app, so it is kept on this server."
    reason = str(status.get("reason") or "")
    if reason == "stale_revision_conflict":
        return "error", (
            "Your setlist change was NOT saved to your account yet: another tab or device saved your "
            "workspace more recently. Refresh this page - your change is kept on this server and is "
            "merged with the latest setlist when the page reloads, without undoing the other change."
        )
    if reason:
        why = f"the save did not complete ({reason})"
    else:
        why = "the save could not be confirmed"
    return "error", (
        f"Your setlist was NOT saved to your account: {why}. It is still here on this page - "
        "press Retry saving setlist to try again."
    )
