"""MT-2: keep the backing audio each take was recorded against, and mix with exactly that audio.

Before MT-2 a project had one backing file (``media/multitrack/<id>/backing.wav``). Preparing the
backing again overwrote it - in the session and, for a loaded project, in storage - so a layer
recorded against the first preparation was afterwards heard against a different one. "Create mixed
WAV" did not even use the prepared file: it rendered a new backing from whatever the Backing settings
said at export time.

**What a take records.** The shared-clock recorder already stamps each take's timing with
``backing_fp``: the fingerprint (``multitrack_live_recorder.monitor_fingerprint``) of the exact backing
bytes it played. That is the link from a recording to its backing; nothing new is needed on the take.

**What is kept.**

* Session: ``VERSIONS_KEY`` holds the bytes of any earlier preparation a take still refers to, so
  preparing a new backing never drops the audio an existing take was recorded with. Session memory
  only - never part of the workspace save - so like an unsaved layer it is lost if the app restarts
  before the project is saved.
* Project: each distinct backing is stored once under ``backing-<fp>.wav`` in the project's own
  folder and listed in the row's ``backing_versions``. Nothing writes ``backing.wav`` any more, so a
  project saved before MT-2 keeps its original file. A version is never removed while the project
  exists; there is no automatic cleanup. Each project stores its own copies, so deleting one project
  can never take audio another project needs.

**Mixing.** ``resolve_backing`` decides which backing the layers being mixed were recorded with:

* ``none``     - no included layer recorded against a backing: the current prepared backing is used.
* ``matched``  - they all used one backing and its audio is available: that audio is used.
* ``missing``  - they used one backing whose audio is no longer available: reported, never replaced.
* ``conflict`` - they used different backings: the musician must pick one (or mix without backing).

Pure Python over plain mappings, so it is unit-testable without Streamlit.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, MutableMapping

VERSIONS_KEY = "_mt_backing_versions"
#: The loaded project's stored versions ``{fp: {local_path, storage_ref, ...}}`` and its id.
PROJECT_VERSIONS_KEY = "_mt_project_backing_versions"
PROJECT_VERSIONS_MID_KEY = "_mt_project_backing_versions_mid"
#: The musician's resolution when layers used different backings: a fingerprint, or NO_BACKING.
CHOICE_KEY = "mt_backing_version_choice"
NO_BACKING = "__no_backing__"

STATUS_NONE = "none"
STATUS_MATCHED = "matched"
STATUS_MISSING = "missing"
STATUS_CONFLICT = "conflict"
STATUS_EXCLUDED = "excluded"

_REF_FIELDS = ("local_path", "storage_ref", "cloud_verified", "playback_status", "prepared_at")


def fingerprint(data: Any) -> str:
    if not isinstance(data, (bytes, bytearray)) or not data:
        return ""
    from multitrack_live_recorder import monitor_fingerprint

    return monitor_fingerprint(bytes(data))


def clean_fp(fp: Any) -> str:
    """A fingerprint safe to use in a storage path (the recorder's 16 hex characters)."""
    text = str(fp or "").strip().lower()
    if 8 <= len(text) <= 40 and all(ch in "0123456789abcdef" for ch in text):
        return text
    return ""


def current_bytes(session_state: Mapping[str, Any]) -> bytes | None:
    data = session_state.get("multitrack_backing_music_wav")
    return bytes(data) if isinstance(data, (bytes, bytearray)) and data else None


_FP_MEMO_KEY = "_mt_backing_fp_memo"
_MISSES_KEY = "_mt_backing_version_misses"


def current_fp(session_state: Mapping[str, Any]) -> str:
    """Fingerprint of the current backing, hashed once per distinct buffer rather than every rerun."""
    data = session_state.get("multitrack_backing_music_wav")
    if not isinstance(data, (bytes, bytearray)) or not data:
        return ""
    probe = (id(data), len(data), bytes(data[:64]), bytes(data[-64:]))
    memo = session_state.get(_FP_MEMO_KEY)
    if isinstance(memo, tuple) and len(memo) == 2 and memo[0] == probe:
        return str(memo[1])
    fp = fingerprint(data)
    try:
        session_state[_FP_MEMO_KEY] = (probe, fp)  # type: ignore[index]
    except Exception:
        pass
    return fp


def _cache(session_state: MutableMapping[str, Any]) -> dict[str, bytes]:
    cache = session_state.get(VERSIONS_KEY)
    if not isinstance(cache, dict):
        cache = {}
        session_state[VERSIONS_KEY] = cache
    return cache


def remember(session_state: MutableMapping[str, Any], data: Any) -> str:
    """Keep these backing bytes for the rest of the session. Returns their fingerprint."""
    fp = fingerprint(data)
    if fp:
        _cache(session_state)[fp] = bytes(data)
    return fp


def _layer_slots(session_state: Mapping[str, Any], slots: Iterable[str] | None) -> list[str]:
    tracks = session_state.get("mt_tracks") if isinstance(session_state.get("mt_tracks"), Mapping) else {}
    chosen = list(slots) if slots is not None else list(tracks.keys())
    return [s for s in chosen if tracks.get(s)]


def recorded_backing_fp(timing: Mapping[str, Any] | None) -> str:
    """The backing a take was recorded against, from its timing record.

    The recorder now reports the backing asset's own fingerprint. Takes recorded before that (MT-2 D2)
    carry the whole monitoring request instead - ``"<backing>+<layer>+..."`` - and the recorder only
    ever reported a non-empty value when the backing itself played, and always lists the backing
    asset FIRST (``requestAssets`` in mission_recorder_component), so the first segment is the backing.
    """
    data = timing if isinstance(timing, Mapping) else {}
    raw = str(data.get("backing_fp") or "").strip()
    if not raw:
        return ""
    return clean_fp(raw.split("+", 1)[0])


def take_backing_fp(session_state: Mapping[str, Any], slot: str) -> str:
    try:
        from multitrack_live_recorder import take_timing

        return recorded_backing_fp(take_timing(session_state, slot))
    except ImportError:
        return ""


def referenced(session_state: Mapping[str, Any], slots: Iterable[str] | None = None) -> dict[str, list[str]]:
    """``{fingerprint: [slots]}`` for layers (with audio) that were recorded against a backing."""
    out: dict[str, list[str]] = {}
    for slot in _layer_slots(session_state, slots):
        fp = take_backing_fp(session_state, slot)
        if fp:
            out.setdefault(fp, []).append(slot)
    return out


def retain_current_before_replacing(session_state: MutableMapping[str, Any]) -> str:
    """Called before a new backing replaces the current one: keep the current audio if a layer
    was recorded against it. Returns the fingerprint kept, or ""."""
    data = current_bytes(session_state)
    fp = current_fp(session_state)
    if fp and fp in referenced(session_state):
        return remember(session_state, data)
    return ""


def register_project_versions(
    session_state: MutableMapping[str, Any],
    row: Mapping[str, Any],
    *,
    loaded_backing: bytes | None = None,
) -> None:
    """After a project load: remember where its stored versions are, without downloading them.

    A row saved before MT-2 has no ``backing_versions``; its one ``backing.wav`` is registered under
    the fingerprint of the bytes just loaded from it, so a later save keeps pointing at that file.
    """
    versions: dict[str, dict[str, Any]] = {}
    raw = row.get("backing_versions") if isinstance(row.get("backing_versions"), Mapping) else {}
    for fp, refs in raw.items():
        key = clean_fp(fp)
        if key and isinstance(refs, Mapping):
            versions[key] = {k: refs.get(k) for k in _REF_FIELDS if refs.get(k) is not None}
    loaded_fp = fingerprint(loaded_backing)
    if loaded_fp and loaded_fp not in versions and (row.get("backing_local_path") or row.get("backing_storage_ref")):
        versions[loaded_fp] = {
            "local_path": row.get("backing_local_path"),
            "storage_ref": row.get("backing_storage_ref"),
            "cloud_verified": bool(row.get("backing_cloud_verified")),
            "playback_status": row.get("backing_playback_status") or "",
            "prepared_at": row.get("backing_prepared_at"),
        }
    session_state[PROJECT_VERSIONS_KEY] = versions
    session_state[PROJECT_VERSIONS_MID_KEY] = str(row.get("multitrack_id") or "")
    session_state.pop(_MISSES_KEY, None)


def _project_versions(session_state: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    raw = session_state.get(PROJECT_VERSIONS_KEY)
    return dict(raw) if isinstance(raw, Mapping) else {}


def version_bytes(session_state: MutableMapping[str, Any], fp: str, *, st: Any = None) -> tuple[bytes | None, str]:
    """The audio of one backing version: ``(bytes, where)`` - current / session / project / ""."""
    key = clean_fp(fp)
    if not key:
        return None, ""
    data = current_bytes(session_state)
    if data is not None and current_fp(session_state) == key:
        return data, "current"
    cached = _cache(session_state).get(key)
    if isinstance(cached, (bytes, bytearray)) and cached:
        return bytes(cached), "session"
    misses = session_state.get(_MISSES_KEY)
    misses = misses if isinstance(misses, list) else []
    refs = _project_versions(session_state).get(key)
    if key not in misses and isinstance(refs, Mapping) and (refs.get("local_path") or refs.get("storage_ref")):
        try:
            from media_storage import load_backing_audio

            # local_path is always given, so a cloud download is cached at THIS version's own path
            # and never written over another file.
            stored, _err = load_backing_audio(
                {
                    "workspace_id": "",  # the active workspace, as for every project load
                    "backing_local_path": refs.get("local_path") or "",
                    "backing_storage_ref": refs.get("storage_ref") or "",
                },
                st=st,
            )
        except Exception:
            stored = None
        if stored and fingerprint(stored) == key:
            _cache(session_state)[key] = bytes(stored)
            return bytes(stored), "project"
        # Not there (or not the same audio): say so, and do not download again on every rerun.
        session_state[_MISSES_KEY] = misses + [key]
    return None, ""


def _included_slots(track_items: Iterable[Mapping[str, Any]]) -> list[str]:
    items = [i for i in track_items if isinstance(i, Mapping)]
    solo = any(bool(i.get("solo")) for i in items)
    return [
        str(i.get("slot") or "")
        for i in items
        if not i.get("mute") and (not solo or i.get("solo")) and i.get("slot")
    ]


def resolve_backing(
    session_state: MutableMapping[str, Any],
    track_items: Iterable[Mapping[str, Any]],
    *,
    st: Any = None,
    choice: str | None = None,
) -> dict[str, Any]:
    """Which backing audio goes with the layers being heard or mixed (see the module docstring)."""
    slots = _included_slots(track_items)
    refs = referenced(session_state, slots)
    pick = str(session_state.get(CHOICE_KEY) or "") if choice is None else str(choice or "")
    out: dict[str, Any] = {"slots_by_fp": refs, "fp": "", "bytes": None, "where": "", "is_current": False}
    if len(refs) > 1:
        if pick == NO_BACKING:
            out["status"] = STATUS_EXCLUDED
            return out
        if pick not in refs:
            out["status"] = STATUS_CONFLICT
            return out
        refs_pick = pick
    elif len(refs) == 1:
        refs_pick = next(iter(refs))
    else:
        data = current_bytes(session_state)
        out.update(status=STATUS_NONE, fp=current_fp(session_state), bytes=data,
                   where="current" if data else "", is_current=bool(data))
        return out
    data, where = version_bytes(session_state, refs_pick, st=st)
    out["fp"] = refs_pick
    out["is_current"] = refs_pick == current_fp(session_state)
    if data is None:
        out["status"] = STATUS_MISSING
        return out
    out.update(status=STATUS_MATCHED, bytes=data, where=where)
    return out


def _slot_list(slots: Iterable[str], session_state: Mapping[str, Any] | None = None) -> str:
    """The instruments' own names ("Alto Sax"), not their storage slots ("Sax / winds"), when known."""
    ss = session_state if isinstance(session_state, Mapping) else {}
    names = [str(ss.get(f"mt_name_{s}") or s) for s in slots]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def resolution_message(res: Mapping[str, Any], session_state: Mapping[str, Any] | None = None) -> tuple[str, str]:
    """(level, text) for the Export and Transport panels; ("", "") when nothing needs saying."""
    status = res.get("status")
    if status == STATUS_MATCHED and not res.get("is_current"):
        slots = (res.get("slots_by_fp") or {}).get(res.get("fp")) or []
        return "info", (
            f"Your finished recording uses the backing track {_slot_list(slots, session_state)} "
            f"{'was' if len(slots) == 1 else 'were'} recorded with, not the one you made since. Anything you "
            "record now uses the new one."
        )
    if status == STATUS_MISSING:
        slots = (res.get("slots_by_fp") or {}).get(res.get("fp")) or []
        return "error", (
            f"{_slot_list(slots, session_state)} {'was' if len(slots) == 1 else 'were'} recorded with a backing "
            "track that is no longer available (it was never saved in a project, or the app restarted). We won't "
            "swap in a different one. Choose Without backing track to use the instruments on their own, or "
            "record again."
        )
    if status == STATUS_CONFLICT:
        return "warning", (
            "Your instruments were recorded with different versions of the backing track. Choose which one "
            "goes in your finished recording, so nothing is mixed with the wrong one."
        )
    return "", ""


def conflict_options(res: Mapping[str, Any], session_state: Mapping[str, Any]) -> list[tuple[str, str]]:
    """``[(value, label)]`` for the explicit choice when layers used different backings."""
    current = current_fp(session_state)
    out: list[tuple[str, str]] = []
    for fp, slots in (res.get("slots_by_fp") or {}).items():
        tag = " (the newest)" if fp == current else ""
        names = _slot_list(slots, session_state)
        out.append((fp, f"The one {names} {'was' if len(list(slots)) == 1 else 'were'} recorded with{tag}"))
    out.append((NO_BACKING, "No backing track"))
    return out


def clear_session_versions(session_state: MutableMapping[str, Any]) -> None:
    """Clear All: forget this workspace's cached versions and the link to a project's stored ones.
    Never touches stored audio."""
    for key in (VERSIONS_KEY, PROJECT_VERSIONS_KEY, PROJECT_VERSIONS_MID_KEY, CHOICE_KEY, _MISSES_KEY, _FP_MEMO_KEY):
        session_state.pop(key, None)


__all__ = [
    "CHOICE_KEY",
    "NO_BACKING",
    "PROJECT_VERSIONS_KEY",
    "STATUS_CONFLICT",
    "STATUS_EXCLUDED",
    "STATUS_MATCHED",
    "STATUS_MISSING",
    "STATUS_NONE",
    "VERSIONS_KEY",
    "clean_fp",
    "clear_session_versions",
    "conflict_options",
    "current_bytes",
    "current_fp",
    "fingerprint",
    "referenced",
    "register_project_versions",
    "remember",
    "resolution_message",
    "resolve_backing",
    "retain_current_before_replacing",
    "recorded_backing_fp",
    "take_backing_fp",
    "version_bytes",
]
