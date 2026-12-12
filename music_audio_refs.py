"""Workspace audio stored once, referenced everywhere (2026-12-12).

The saved Music workspace used to carry audio as base64 (``{"__suite_b64__": ...}``): recorded Multitrack layers, mixes, the
recording being analysed and generated backing tracks, inside the top-level keys AND inside every page snapshot. One
returning page load then moved the whole row ~13 times, so an 11 MB row cost ~130 MB per page.

This module replaces an embedded copy with a small reference to ONE private Storage object per distinct audio:

    {"__suite_audio_ref__": {"v": 1, "sha256": "<hex>", "bytes": <int>, "mime": "audio/wav",
                             "storage_ref": "supabase://<bucket>/<uid>/<ws>/audio/<sha256>.wav"}}

Rules (owner requirements 2026-12-12):
* A reference is written only after the object is in Storage at the exact byte size AND was downloaded back and its
  SHA-256 matched. Anything that fails keeps the embedded copy exactly as before; nothing is truncated or discarded.
* Objects live under the account's own ``<uid>/<workspace>/audio/`` prefix in the private bucket. Identical audio is
  stored once per account and workspace, never shared across accounts. This module never deletes anything.
* A reference is resolved only for the session's own account and workspace prefix; anything else is refused.
* Resolving uses bounded caches (memory and server disk); a failed download is reported, never treated as "no audio".
* ``MUSIC_AUDIO_REFS`` (env, or ``[music] audio_refs`` in secrets): ``read`` (default) resolves references but keeps
  writing embedded audio, except audio that the old code would have DROPPED (a Multitrack layer over 2 MiB or a mix over
  2.5 MiB), which is now stored by reference instead of being lost. ``write`` replaces every verified embed with a
  reference. Deploying with ``read`` first gives a rollback floor that understands references. ``embed`` reverses the
  migration in place: every reference that resolves is written back as embedded audio (except audio the old code would
  drop, which stays a reference), so no backup has to be restored and no newer work is lost. Storage objects are kept.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

REF_KEY = "__suite_audio_ref__"
B64_KEY = "__suite_b64__"
REF_VERSION = 1
MODE_ENV = "MUSIC_AUDIO_REFS"

#: Bounded server-side caches (requirement: no unbounded audio caching on the app server).
MEMORY_CACHE_MAX_BYTES = 48 * 1024 * 1024
DISK_CACHE_MAX_BYTES = 256 * 1024 * 1024

#: After a failed download, the same audio is not fetched again for this long (no retry storm while Storage is down).
RESOLVE_RETRY_SECONDS = 20.0

#: Sizes above which the previous code silently dropped the audio from the saved workspace.
LEGACY_DROPPED_LAYER_BYTES = 2_097_152
LEGACY_DROPPED_MIX_BYTES = 2_621_440

_LOCK = threading.RLock()
_MEM: "OrderedDict[str, bytes]" = OrderedDict()  # object key -> audio
_MEM_BYTES = 0
_VERIFIED: dict[str, float] = {}  # object key -> when it passed size + SHA-256 verification in this process
_UNRESOLVED: dict[str, dict[str, Any]] = {}  # "<uid>/<ws>/audio/" + sha256 -> {"at": time, "error": str}: per account
_STATS: dict[str, int] = {
    "stored": 0, "store_failed": 0, "verified_existing": 0, "uploaded_bytes": 0, "verify_download_bytes": 0,
    "resolved_memory": 0, "resolved_disk": 0, "resolved_download": 0, "download_bytes": 0, "resolve_failed": 0,
    "refused_foreign": 0,
}


# --------------------------------------------------------------------------------------------------------- basics
def refs_mode() -> str:
    """``write``, ``embed`` or ``read`` (default)."""
    val = str(os.environ.get(MODE_ENV, "") or "").strip().lower()
    if not val:
        try:
            import streamlit as st  # noqa: WPS433

            block = st.secrets.get("music") if hasattr(st, "secrets") else None
            if block is not None:
                val = str(block.get("audio_refs") or "").strip().lower()
        except Exception:
            val = ""
    return val if val in ("write", "embed") else "read"


def refs_write_enabled() -> bool:
    return refs_mode() == "write"


def is_ref(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and len(value) == 1
        and isinstance(value.get(REF_KEY), dict)
        and isinstance(value[REF_KEY].get("sha256"), str)
    )


def is_embedded(value: Any) -> bool:
    return isinstance(value, dict) and len(value) == 1 and isinstance(value.get(B64_KEY), str)


def ref_meta(value: Any) -> dict[str, Any]:
    return dict(value[REF_KEY]) if is_ref(value) else {}


def ref_sha(value: Any) -> str:
    return str(ref_meta(value).get("sha256") or "")


def make_ref(*, sha256: str, size: int, mime: str, storage_ref: str) -> dict[str, Any]:
    return {REF_KEY: {"v": REF_VERSION, "sha256": sha256, "bytes": int(size), "mime": mime, "storage_ref": storage_ref}}


def embedded_bytes(value: Any) -> bytes | None:
    """The audio inside an embedded wrapper (or raw bytes), else None."""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value) or None
    if is_embedded(value):
        try:
            return base64.b64decode(value[B64_KEY].encode("ascii"), validate=False) or None
        except (binascii.Error, ValueError):
            return None
    return None


def stats() -> dict[str, Any]:
    with _LOCK:
        return {**_STATS, "memory_cache_bytes": _MEM_BYTES, "memory_cache_items": len(_MEM),
                "unresolved": sorted(_UNRESOLVED)}


def _ukey(sha: str) -> str:
    """Failed-download state is kept per account and workspace, so one account can never delay another's audio."""
    return _own_prefix() + str(sha or "")


def unresolved_shas() -> frozenset[str]:
    """SHA-256 of this account's audio whose last download failed (temporarily unavailable, not empty)."""
    prefix = _own_prefix()
    with _LOCK:
        return frozenset(k[len(prefix):] for k in _UNRESOLVED if prefix and k.startswith(prefix))


def _reset_for_tests() -> None:
    global _MEM_BYTES
    with _LOCK:
        _MEM.clear()
        _MEM_BYTES = 0
        _VERIFIED.clear()
        _UNRESOLVED.clear()
        for k in _STATS:
            _STATS[k] = 0


# ---------------------------------------------------------------------------------------------- account and keys
def _owner() -> tuple[str, str]:
    """``(account user id, active workspace)``; the user id is "" when the account is not resolved in the cloud."""
    try:
        from media_storage import _resolve_user_id

        uid = str(_resolve_user_id() or "").strip()
    except Exception:
        uid = ""
    if not uid or uid.startswith("local"):  # account lookup failed or no cloud: never write or read shared keys
        uid = ""
    try:
        from suite_workspace import get_active_workspace_id

        ws = str(get_active_workspace_id() or "").strip()
    except Exception:
        ws = ""
    return uid, ws


def _ext(mime: str) -> str:
    m = str(mime or "").lower()
    if "mpeg" in m or "mp3" in m:
        return ".mp3"
    if "ogg" in m:
        return ".ogg"
    if "webm" in m:
        return ".webm"
    if "mp4" in m or "m4a" in m or "aac" in m:
        return ".m4a"
    return ".wav"


def object_key_for(uid: str, ws: str, sha256: str, mime: str = "audio/wav") -> str:
    return f"{uid}/{ws}/audio/{sha256}{_ext(mime)}"


def _own_prefix() -> str:
    uid, ws = _owner()
    return f"{uid}/{ws}/audio/" if uid and ws else ""


def _key_is_own(object_key: str) -> bool:
    prefix = _own_prefix()
    key = str(object_key or "")
    return bool(prefix) and key.startswith(prefix) and "/../" not in key and not key.endswith("/")


def _sniff_mime(data: bytes) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if data[:4] == b"OggS":
        return "audio/ogg"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "audio/webm"
    if data[4:8] == b"ftyp":
        return "audio/mp4"
    return "application/octet-stream"


# ---------------------------------------------------------------------------------------------------------- caches
def _mem_get(key: str) -> bytes | None:
    with _LOCK:
        data = _MEM.get(key)
        if data is not None:
            _MEM.move_to_end(key)
        return data


def _mem_put(key: str, data: bytes) -> None:
    global _MEM_BYTES
    if len(data) > MEMORY_CACHE_MAX_BYTES // 2:  # one recording never takes more than half the cache
        return
    with _LOCK:
        old = _MEM.pop(key, None)
        if old is not None:
            _MEM_BYTES -= len(old)
        _MEM[key] = data
        _MEM_BYTES += len(data)
        while _MEM_BYTES > MEMORY_CACHE_MAX_BYTES and _MEM:
            _k, v = _MEM.popitem(last=False)
            _MEM_BYTES -= len(v)


def _disk_root() -> Path | None:
    try:
        from suite_workspace import DATA_DIR

        return Path(DATA_DIR) / "audio_ref_cache"
    except Exception:
        return None


def _disk_path(key: str) -> Path | None:
    root = _disk_root()
    if root is None:
        return None
    return root / hashlib.sha256(key.encode("utf-8")).hexdigest()[:40]  # flat names: no account path on disk


def _disk_get(key: str, sha256: str) -> bytes | None:
    path = _disk_path(key)
    if path is None or not path.is_file():
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if hashlib.sha256(data).hexdigest() != sha256:  # a damaged cache file is ignored, never served
        try:
            path.unlink()
        except OSError:
            pass
        return None
    try:
        os.utime(path, None)
    except OSError:
        pass
    return data


def _disk_put(key: str, data: bytes) -> None:
    path = _disk_path(key)
    if path is None or len(data) > DISK_CACHE_MAX_BYTES // 4:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        _disk_trim(path.parent)
    except OSError:
        pass


def _disk_trim(root: Path) -> None:
    try:
        files = [(p.stat().st_mtime, p.stat().st_size, p) for p in root.iterdir() if p.is_file()]
    except OSError:
        return
    total = sum(s for _m, s, _p in files)
    for _m, size, p in sorted(files):
        if total <= DISK_CACHE_MAX_BYTES:
            break
        try:
            p.unlink()
            total -= size
        except OSError:
            pass


# ---------------------------------------------------------------------------------------------- store and verify
def _client_and_bucket() -> tuple[Any | None, str]:
    try:
        from media_storage import _cloud_storage_enabled, _media_bucket, _service_storage_client

        if not _cloud_storage_enabled():
            return None, ""
        return _service_storage_client(), _media_bucket()
    except Exception:
        return None, ""


def store_audio(data: Any, *, mime: str = "") -> tuple[dict[str, Any] | None, str]:
    """Put ``data`` in Storage (once), verify it, and return a reference; ``(None, reason)`` on any failure."""
    raw = bytes(data) if isinstance(data, (bytes, bytearray)) else b""
    if not raw:
        return None, "no_audio"
    try:
        from media_storage import MAX_RECORDING_BYTES
    except Exception:
        MAX_RECORDING_BYTES = 50 * 1024 * 1024  # noqa: N806
    if len(raw) > MAX_RECORDING_BYTES:
        with _LOCK:
            _STATS["store_failed"] += 1
        return None, "too_large_for_storage"  # kept embedded, never dropped
    uid, ws = _owner()
    if not uid or not ws:
        with _LOCK:
            _STATS["store_failed"] += 1
        return None, "account_not_resolved"
    client, bucket = _client_and_bucket()
    if client is None or not bucket:
        with _LOCK:
            _STATS["store_failed"] += 1
        return None, "storage_unavailable"
    mime = mime or _sniff_mime(raw)
    sha = hashlib.sha256(raw).hexdigest()
    key = object_key_for(uid, ws, sha, mime)
    from media_storage import build_storage_ref, verify_uploaded_object

    storage_ref = build_storage_ref(bucket, key)
    with _LOCK:
        if key in _VERIFIED:
            return make_ref(sha256=sha, size=len(raw), mime=mime, storage_ref=storage_ref), ""
    try:
        present = verify_uploaded_object(client, bucket, key, len(raw))
        if not present:
            client.storage.from_(bucket).upload(key, raw, file_options={"content-type": mime, "upsert": "true"})
            with _LOCK:
                _STATS["uploaded_bytes"] += len(raw)
            if not verify_uploaded_object(client, bucket, key, len(raw)):
                raise RuntimeError("size_mismatch_after_upload")
        else:
            with _LOCK:
                _STATS["verified_existing"] += 1
        back = client.storage.from_(bucket).download(key)
        back = bytes(back or b"")
        with _LOCK:
            _STATS["verify_download_bytes"] += len(back)
        if len(back) != len(raw) or hashlib.sha256(back).hexdigest() != sha:
            raise RuntimeError("integrity_mismatch")
    except Exception as exc:
        with _LOCK:
            _STATS["store_failed"] += 1
        return None, f"{type(exc).__name__}: {str(exc)[:160]}"
    with _LOCK:
        _VERIFIED[key] = time.time()
        _STATS["stored"] += 1
        _UNRESOLVED.pop(_ukey(sha), None)
    _mem_put(key, raw)
    _disk_put(key, raw)
    return make_ref(sha256=sha, size=len(raw), mime=mime, storage_ref=storage_ref), ""


# ---------------------------------------------------------------------------------------------------------- resolve
def resolve_audio(value: Any) -> tuple[bytes | None, str]:
    """Bytes for a reference (own account and workspace only), checked against its SHA-256; ``(None, reason)`` else."""
    meta = ref_meta(value)
    sha = str(meta.get("sha256") or "")
    if not sha:
        return None, "not_a_reference"
    from media_storage import parse_storage_ref

    bucket, key = parse_storage_ref(str(meta.get("storage_ref") or ""))
    if not bucket or not key:
        return None, _fail(sha, "invalid_reference")
    if not _key_is_own(key):
        with _LOCK:
            _STATS["refused_foreign"] += 1
        return None, "not_this_account_or_workspace"  # refused, not "temporarily unavailable": no back-off, no notice
    data = _mem_get(key)
    if data is not None and hashlib.sha256(data).hexdigest() == sha:
        with _LOCK:
            _STATS["resolved_memory"] += 1
            _UNRESOLVED.pop(_ukey(sha), None)
        return data, ""
    data = _disk_get(key, sha)
    if data is not None:
        _mem_put(key, data)
        with _LOCK:
            _STATS["resolved_disk"] += 1
            _UNRESOLVED.pop(_ukey(sha), None)
        return data, ""
    with _LOCK:
        last = _UNRESOLVED.get(_ukey(sha))
    if last and time.time() - float(last.get("at") or 0) < RESOLVE_RETRY_SECONDS:
        return None, str(last.get("error") or "recently_failed")  # still unresolved; no new request yet
    client, _bucket = _client_and_bucket()
    if client is None:
        return None, _fail(sha, "storage_unavailable")
    try:
        data = bytes(client.storage.from_(bucket).download(key) or b"")
    except Exception as exc:
        return None, _fail(sha, f"download_failed: {type(exc).__name__}")
    if not data or hashlib.sha256(data).hexdigest() != sha:
        return None, _fail(sha, "integrity_mismatch")
    with _LOCK:
        _STATS["resolved_download"] += 1
        _STATS["download_bytes"] += len(data)
        _UNRESOLVED.pop(_ukey(sha), None)
        _VERIFIED[key] = time.time()  # just downloaded from Storage and its SHA-256 matched: no second download to verify
    try:
        from media_storage import record_cloud_download

        record_cloud_download(bytes_count=len(data))
    except Exception:
        pass
    _mem_put(key, data)
    _disk_put(key, data)
    return data, ""


def _fail(sha: str, reason: str) -> str:
    with _LOCK:
        _STATS["resolve_failed"] += 1
        _UNRESOLVED[_ukey(sha)] = {"at": time.time(), "error": reason}
    return reason


# ------------------------------------------------------------------------------------------- workspace boundary
#: A pseudo page inside ``_studio_page_snapshots`` that holds every reference the workspace uses. Older app versions
#: keep unknown snapshot pages as they are when they save, so even if they blank an inline reference (they read it as
#: "no audio"), this index survives and the new code puts the reference back (re-heal).
INDEX_PAGE = "_audio_ref_index"
KEEP_KEY = "_audio_refs_keep"  # session: path -> reference that must survive the next save (not resolved / healed)
_SNAPSHOTS = "_studio_page_snapshots"
_TOP_AUDIO_KEYS = ("mt_tracks", "mixed_track_wav", "last_analysis_audio")
#: Recordings (user content) whose change must reach the cloud; generated backing renders are not listed here.
_RECORDING_LEAVES = ("mt_tracks", "mixed_track_wav", "last_analysis_audio", "multitrack_backing_music_wav")


def _pkey(path: tuple[str, ...]) -> str:
    import json

    return json.dumps(list(path), ensure_ascii=False)


def _path(pkey: str) -> tuple[str, ...]:
    import json

    try:
        return tuple(str(p) for p in json.loads(pkey))
    except (TypeError, ValueError):
        return ()


def _get(root: Any, path: tuple[str, ...]) -> Any:
    cur = root
    for part in path:
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return cur


def _set(root: dict, path: tuple[str, ...], value: Any) -> bool:
    cur: Any = root
    for part in path[:-1]:
        if isinstance(cur, dict):
            nxt = cur.get(part)
            if not isinstance(nxt, (dict, list)):
                nxt = {}
                cur[part] = nxt
            cur = nxt
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return False
        else:
            return False
    if isinstance(cur, dict):
        cur[path[-1]] = value
        return True
    if isinstance(cur, list):
        try:
            cur[int(path[-1])] = value
            return True
        except (ValueError, IndexError):
            return False
    return False


def _iter_audio(node: Any, path: tuple[str, ...]):
    if is_ref(node) or is_embedded(node) or isinstance(node, (bytes, bytearray)):
        yield path, node
        return
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if path == (_SNAPSHOTS,) and k == INDEX_PAGE:
                continue
            yield from _iter_audio(v, path + (str(k),))
    elif isinstance(node, list):
        for i, v in enumerate(list(node)):
            yield from _iter_audio(v, path + (str(i),))


def iter_workspace_audio(session_extra: dict[str, Any]):
    """``(path, value)`` for every embedded audio or reference in the persisted session slice."""
    for key in _TOP_AUDIO_KEYS + (_SNAPSHOTS,):
        if key in session_extra:
            yield from _iter_audio(session_extra[key], (key,))


def _legacy_would_drop(path: tuple[str, ...], size: int) -> bool:
    """True where the previous code silently replaced the audio with "nothing" (Multitrack size caps)."""
    if path and path[0] == "mt_tracks":
        return size > LEGACY_DROPPED_LAYER_BYTES
    if path and path[0] == "mixed_track_wav":
        return size > LEGACY_DROPPED_MIX_BYTES
    return False


def _deliberately_empty(session_state: Any) -> bool:
    try:
        from multitrack_take_removal import layers_deliberately_empty

        return bool(layers_deliberately_empty(session_state))
    except Exception:
        return False


def _is_layer_path(path: tuple[str, ...]) -> bool:
    return (path[:1] == ("mt_tracks",)) or (path[:4] == (_SNAPSHOTS, "multitrack", "mt_tracks") and len(path) == 4)


def persist_audio_refs(session_extra: dict[str, Any], session_state: Any) -> dict[str, Any]:
    """Called with the session slice that is about to be saved (disk and cloud). Converts embedded audio to verified
    references (see module rules), keeps references that could not be resolved or were healed, and writes the index.
    Never removes audio that is not safely stored; returns a small diagnostic."""
    diag: dict[str, Any] = {"mode": refs_mode(), "converted": 0, "kept_embedded": 0, "kept_reasons": {}, "re_emitted": 0,
                            "re_embedded": 0, "refs": 0}
    write = refs_write_enabled()
    embed = diag["mode"] == "embed"
    entries: dict[str, dict[str, Any]] = {}
    store_live = session_state.get(_SNAPSHOTS) if hasattr(session_state, "get") else None
    for path, val in list(iter_workspace_audio(session_extra)):
        if is_ref(val):
            if embed and not _legacy_would_drop(path, int(ref_meta(val).get("bytes") or 0)):
                data, _err = resolve_audio(val)
                if data is not None:  # reverse the migration here; a reference that does not resolve stays
                    enc = {B64_KEY: base64.b64encode(data).decode("ascii")}
                    _set(session_extra, path, enc)
                    if path[0] == _SNAPSHOTS and isinstance(store_live, dict) and is_ref(_get({_SNAPSHOTS: store_live}, path)):
                        _set({_SNAPSHOTS: store_live}, path, dict(enc))
                    diag["re_embedded"] += 1
                    continue
            entries[_pkey(path)] = val
            continue
        raw = embedded_bytes(val)
        if raw is None:
            continue
        if not (write or _legacy_would_drop(path, len(raw))):
            continue
        ref, err = store_audio(raw)
        if ref is None:
            diag["kept_embedded"] += 1
            diag["kept_reasons"][err] = diag["kept_reasons"].get(err, 0) + 1
            continue
        _set(session_extra, path, ref)
        entries[_pkey(path)] = ref
        diag["converted"] += 1
        if path[0] == _SNAPSHOTS and isinstance(store_live, dict):  # the live snapshot store keeps the ref too
            live = _get({_SNAPSHOTS: store_live}, path)
            if is_embedded(live) and is_embedded(val) and live[B64_KEY] is val[B64_KEY]:
                _set({_SNAPSHOTS: store_live}, path, ref)
    # References that must survive although this session holds no audio for them: not resolved (Storage or network
    # down), or re-healed from the index after an older version blanked them. A deliberate removal clears them first.
    prev_index = {}
    if isinstance(store_live, dict) and isinstance(store_live.get(INDEX_PAGE), dict):
        prev_index = dict(store_live[INDEX_PAGE].get("entries") or {})
    keep = dict(session_state.get(KEEP_KEY) or {}) if hasattr(session_state, "get") else {}
    unresolved = unresolved_shas()
    for pkey, ref in list(prev_index.items()) + list(keep.items()):
        if pkey in entries or not is_ref(ref):
            continue
        path = _path(pkey)
        if not path:
            continue
        if not (pkey in keep or ref_sha(ref) in unresolved):
            continue  # an ordinary change or removal in this session: the new state decides
        if _is_layer_path(path) and _deliberately_empty(session_state):
            continue
        if _get(session_extra, path) not in (None, {}, b""):
            continue
        if _set(session_extra, path, ref):
            entries[pkey] = ref
            diag["re_emitted"] += 1
    snaps = session_extra.get(_SNAPSHOTS)
    if not isinstance(snaps, dict):
        snaps = {}
        session_extra[_SNAPSHOTS] = snaps
    snaps[INDEX_PAGE] = {"v": REF_VERSION, "entries": entries}
    if isinstance(store_live, dict):
        store_live[INDEX_PAGE] = {"v": REF_VERSION, "entries": dict(entries)}
    diag["refs"] = len(entries)
    if hasattr(session_state, "__setitem__"):
        try:
            session_state["_audio_refs_persist_diag"] = diag
        except Exception:
            pass
    return diag


def heal_audio_from_index(session_state: Any) -> dict[str, Any]:
    """After the workspace was applied to the session: put back any reference an older version blanked, and remember
    references that could not be resolved now, so the next save keeps them instead of writing "no audio"."""
    diag = {"healed_inline": 0, "healed_live": 0, "kept_unresolved": 0}
    store = session_state.get(_SNAPSHOTS) if hasattr(session_state, "get") else None
    if not isinstance(store, dict) or not isinstance(store.get(INDEX_PAGE), dict):
        return diag
    entries = dict(store[INDEX_PAGE].get("entries") or {})
    keep: dict[str, Any] = {}
    for pkey, ref in entries.items():
        path = _path(pkey)
        if not path or not is_ref(ref):
            continue
        if path[0] == _SNAPSHOTS:
            if _get({_SNAPSHOTS: store}, path) in (None, {}, b""):
                _set({_SNAPSHOTS: store}, path, ref)  # stays encoded in the store; resolved when that page opens
                keep[pkey] = ref
                diag["healed_inline"] += 1
            continue
        live = _get(session_state, path)
        if isinstance(live, (bytes, bytearray)) and live:
            continue
        if _is_layer_path(path) and _deliberately_empty(session_state):
            continue
        data, _err = resolve_audio(ref)
        if data is not None:
            if path[0] == "mt_tracks":
                layers = session_state.get("mt_tracks")
                layers = dict(layers) if isinstance(layers, dict) else {}
                layers[path[1]] = data
                session_state["mt_tracks"] = layers
            else:
                session_state[path[0]] = data
            diag["healed_live"] += 1
        else:
            keep[pkey] = ref
            diag["kept_unresolved"] += 1
    session_state[KEEP_KEY] = keep
    session_state["_audio_refs_heal_diag"] = diag
    return diag


def _label(path: tuple[str, ...]) -> str:
    if path[:1] == ("mt_tracks",) and len(path) > 1:
        return f"Multitrack layer \u201c{path[1]}\u201d"
    if path[:4] == (_SNAPSHOTS, "multitrack", "mt_tracks") and len(path) > 4:
        return f"Multitrack layer \u201c{path[4]}\u201d"
    last = path[-1] if path else ""
    return {"mixed_track_wav": "Multitrack mix", "last_analysis_audio": "the recording under analysis",
            "_last_backing_wav": "the last Backing take", "multitrack_backing_music_wav": "the Multitrack backing"
            }.get(last, "saved audio")


def _live_has_audio(session_state: Any, path: tuple[str, ...]) -> bool:
    """True when the session already holds audio at ``path`` (works for Streamlit's session state, not only dicts)."""
    try:
        top = session_state.get(path[0])
    except Exception:
        return False
    val = _get(top, path[1:]) if len(path) > 1 else top
    return isinstance(val, (bytes, bytearray)) and len(val) > 0


def unavailable_audio(session_state: Any) -> list[str]:
    """Saved audio this workspace refers to whose download failed: TEMPORARILY UNAVAILABLE (stored, not deleted), as
    opposed to a recording that is genuinely empty (no reference at all) or deliberately removed (reference forgotten)."""
    unresolved = unresolved_shas()
    if not unresolved or not hasattr(session_state, "get"):
        return []
    refs_now: dict[str, Any] = {}
    store = session_state.get(_SNAPSHOTS)
    if isinstance(store, dict) and isinstance(store.get(INDEX_PAGE), dict):
        refs_now.update(store[INDEX_PAGE].get("entries") or {})
    refs_now.update(session_state.get(KEEP_KEY) or {})
    labels: list[str] = []
    for pkey, ref in refs_now.items():
        path = _path(pkey)
        if path and is_ref(ref) and ref_sha(ref) in unresolved:
            if path[0] != _SNAPSHOTS and _live_has_audio(session_state, path):
                continue  # already playing from another saved copy (e.g. the project's own take): nothing is missing
            label = _label(path)
            if label not in labels:
                labels.append(label)
    return labels


def unavailable_audio_message(labels: list[str]) -> str:
    if not labels:
        return ""
    what = ", ".join(labels)
    return ("Some saved audio can't be loaded right now: " + what + ". It is safely stored and has not been deleted; "
            "this is a temporary connection problem, not an empty recording. Your other work is unaffected. "
            "Reload the page in a minute to try again.")


def render_unavailable_audio_notice(st: Any) -> None:
    """One plain notice at the top of every page while any saved audio is temporarily unavailable."""
    msg = unavailable_audio_message(unavailable_audio(st.session_state))
    if msg:
        st.warning(msg, icon="\u26a0\ufe0f")


def forget_layer_refs(session_state: Any, slot: str) -> None:
    """A deliberate removal of one Multitrack layer: its reference must not be kept or re-healed."""
    targets = {_pkey(("mt_tracks", str(slot))), _pkey((_SNAPSHOTS, "multitrack", "mt_tracks", str(slot)))}
    keep = session_state.get(KEEP_KEY)
    if isinstance(keep, dict):
        for t in targets:
            keep.pop(t, None)
    store = session_state.get(_SNAPSHOTS)
    if isinstance(store, dict) and isinstance(store.get(INDEX_PAGE), dict):
        ent = store[INDEX_PAGE].get("entries")
        if isinstance(ent, dict):
            for t in targets:
                ent.pop(t, None)


_DIGEST_MEMO: "OrderedDict[int, tuple[str, str]]" = OrderedDict()


def _digest_of(value: Any) -> str:
    if is_ref(value):
        return ref_sha(value)
    if is_embedded(value):
        s = value[B64_KEY]
        hit = _DIGEST_MEMO.get(id(s))
        if hit is not None and hit[0] is s:  # same string object as last time: no rehash
            return hit[1]
        raw = embedded_bytes(value) or b""
        d = hashlib.sha256(raw).hexdigest()
        _DIGEST_MEMO[id(s)] = (s, d)  # type: ignore[assignment]
        while len(_DIGEST_MEMO) > 16:
            _DIGEST_MEMO.popitem(last=False)
        return d
    if isinstance(value, (bytes, bytearray)):
        return hashlib.sha256(bytes(value)).hexdigest()
    return ""


def recordings_digest(session_extra: Any) -> list[list[str]]:
    """``[[path, sha256], ...]`` for recordings in the persisted session slice (for the save fingerprint, so a change
    to audio alone is a change). Generated backing renders are excluded; the index page is excluded."""
    if not isinstance(session_extra, dict):
        return []
    out: list[list[str]] = []
    for path, val in iter_workspace_audio(session_extra):
        if not any(p in _RECORDING_LEAVES for p in path):
            continue
        d = _digest_of(val)
        if d:
            out.append([_pkey(path), d])
    return sorted(out)
