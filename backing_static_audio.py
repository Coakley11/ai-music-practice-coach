"""File-backed Backing page player: the take is served from Streamlit static files.

``st.audio(<path>)`` hands the file to Streamlit's in-memory media storage, which reads the
WHOLE WAV into RAM and keeps it while the session's last run references it: one extra copy of
an 87-137 MB loops-10 take per session (two while a new take swaps in). ``st.audio`` also
accepts a ``/app/static/...`` URL, which it passes to the browser untouched (the frontend puts
the app's base path in front, as it does for ``/media`` URLs, so Streamlit Community Cloud's
``/~/+/`` prefix works). The browser then streams the file with HTTP range requests and the
server never holds it in memory. Same ``st.audio`` element, same bytes, same controls.

Isolation. Static files are served to anyone who has the URL, with no listing (a folder
answers 404) and no path escapes. Every session publishes into its own folder named by a
random token (192 bits, not the Streamlit session id) and every take gets a random file name
(128 bits). The URL is only ever sent to the session that owns it, so another session cannot
reach it, and nothing in a URL can be derived from a song, a signature or a session id.

Cleanup. A session keeps its current take and, for a short grace, the one it replaced (the
browser may still be reading it while the new element arrives); older files are deleted at
once. Other sessions' folders are removed once Streamlit no longer has that session active and
the folder has been idle past a grace period (shorter while the process-wide budget is
exceeded). A background sweep runs this even when no session publishes. Folders left by an
earlier server process belong to no live session and are collected the same way.

Fallback. When static serving is off, the file is larger than Streamlit serves statically, or
publishing fails, the caller keeps the previous ``st.audio(<path>)`` behaviour.
"""

from __future__ import annotations

import os
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any

# st.audio passes URLs that start with /app/static/ straight to the browser (Streamlit 1.61
# url_util.is_relative_static_url); the frontend's buildMediaURL adds the server base path.
BK_STATIC_URL_PREFIX = "/app/static/bk/"
SESSION_TOKEN_KEY = "_bk_static_token"
SESSION_CURRENT_KEY = "_bk_static_current"
SESSION_RETIRED_KEY = "_bk_static_retired"

# Streamlit answers 404 for static files above 200 MB (MAX_APP_STATIC_FILE_SIZE).
BK_STATIC_MAX_FILE_BYTES = 200 * 1024 * 1024
BK_STATIC_OWN_MAX_FILES = 2
BK_STATIC_SUPERSEDED_GRACE_SEC = 90.0
BK_STATIC_INACTIVE_GRACE_SEC = 2 * 60 * 60
BK_STATIC_PRESSURE_GRACE_SEC = 10 * 60
BK_STATIC_BUDGET_BYTES = 320 * 1024 * 1024
BK_STATIC_COLLECT_INTERVAL_SEC = 60.0
BK_STATIC_SWEEP_INTERVAL_SEC = 5 * 60.0

_lock = threading.RLock()
# token -> Streamlit session id, for this server process only.
_TOKEN_OWNERS: dict[str, str] = {}
# Streamlit session id -> the token it publishes under now. A session whose state was cleared
# gets a new token; its older folders are then superseded, not "owned by a live session".
_SID_CURRENT: dict[str, str] = {}
_last_collect = 0.0
_sweeper_started = False
# Tests point this at a temporary folder.
_root_override: Path | None = None


def _static_root() -> Path:
    if _root_override is not None:
        root = Path(_root_override)
    else:
        root = Path(__file__).resolve().parent / "static" / "bk"
    root.mkdir(parents=True, exist_ok=True)
    return root


def static_serving_enabled() -> bool:
    """True when Streamlit serves ./static (server.enableStaticServing)."""
    try:
        from streamlit import config

        return bool(config.get_option("server.enableStaticServing"))
    except Exception:
        return False


def _current_session_id() -> str:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx(suppress_warning=True)
        return str(getattr(ctx, "session_id", "") or "")
    except Exception:
        return ""


def _session_active(session_id: str) -> bool:
    if not session_id:
        return False
    try:
        from streamlit.runtime import Runtime

        if not Runtime.exists():
            return False
        return bool(Runtime.instance().is_active_session(session_id))
    except Exception:
        return False


def _valid_token(token: str) -> bool:
    return bool(token) and len(token) >= 24 and all(ch.isalnum() or ch in "-_" for ch in token)


def session_token(session: Any) -> str:
    """This session's random folder token (created on first use, registered to the session)."""
    token = str(session.get(SESSION_TOKEN_KEY) or "")
    if not _valid_token(token):
        token = secrets.token_urlsafe(24)
        session[SESSION_TOKEN_KEY] = token
    sid = _current_session_id()
    with _lock:
        if sid:
            _TOKEN_OWNERS[token] = sid
            _SID_CURRENT[sid] = token
        else:
            _TOKEN_OWNERS.setdefault(token, "")
    return token


def _session_dir(token: str) -> Path:
    folder = _static_root() / token
    folder.mkdir(parents=True, exist_ok=True)
    try:
        os.utime(folder, None)  # renews the folder's idle clock
    except OSError:
        pass
    return folder


def _url_for(token: str, name: str) -> str:
    return f"{BK_STATIC_URL_PREFIX}{token}/{name}"


def _link_or_copy(src: Path, dest: Path) -> None:
    """Hard link (no copy, no time) when possible; a copy across file systems."""
    try:
        os.link(src, dest)
        return
    except (OSError, AttributeError, NotImplementedError):
        pass
    tmp = dest.with_name(dest.name + ".part")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _prune_own(session: Any, folder: Path, keep: str, *, now: float) -> None:
    """Delete this session's superseded files: at once beyond the cap, else after the grace."""
    retired = dict(session.get(SESSION_RETIRED_KEY) or {})
    retired.pop(keep, None)
    ordered = sorted(retired.items(), key=lambda kv: float(kv[1] or 0), reverse=True)
    still: dict[str, float] = {}
    for idx, (name, when) in enumerate(ordered):
        within_cap = idx < BK_STATIC_OWN_MAX_FILES - 1
        if within_cap and now - float(when or 0) < BK_STATIC_SUPERSEDED_GRACE_SEC:
            still[name] = float(when or 0)
            continue
        _unlink(folder / name)
    # Anything else in the folder that this session does not know about (e.g. a crashed
    # publish) goes too.
    try:
        for child in folder.iterdir():
            if child.name != keep and child.name not in still:
                if child.is_file():
                    _unlink(child)
    except OSError:
        pass
    session[SESSION_RETIRED_KEY] = still


def backing_page_audio_url(session: Any, wav_path: str) -> str:
    """Static URL for the page player's take, publishing it when it is new; "" to fall back.

    The same take keeps the same URL across reruns (a changed URL would re-create the
    sounding ``st.audio`` element). A new take gets a new random name; the previous one is
    retired and deleted after a short grace.
    """
    if not static_serving_enabled():
        return ""
    try:
        src = Path(str(wav_path or "").strip())
        if not str(src) or not src.is_file():
            return ""
        st_src = src.stat()
        if st_src.st_size <= 0 or st_src.st_size > BK_STATIC_MAX_FILE_BYTES:
            return ""
        token = session_token(session)
        folder = _session_dir(token)
        now = time.time()
        cur = session.get(SESSION_CURRENT_KEY)
        if isinstance(cur, dict) and cur.get("token") == token:
            same_take = (
                cur.get("src") == str(src)
                and int(cur.get("size") or -1) == int(st_src.st_size)
                and int(cur.get("mtime_ns") or -1) == int(st_src.st_mtime_ns)
            )
            published = folder / str(cur.get("name") or "")
            if same_take and cur.get("name") and published.is_file() and published.stat().st_size == st_src.st_size:
                _prune_own(session, folder, str(cur["name"]), now=now)
                _maybe_collect()
                return str(cur.get("url") or "")
        name = secrets.token_urlsafe(16) + ".wav"
        dest = folder / name
        _link_or_copy(src, dest)
        if dest.stat().st_size != st_src.st_size:
            _unlink(dest)
            return ""
        retired = dict(session.get(SESSION_RETIRED_KEY) or {})
        if isinstance(cur, dict) and cur.get("name") and cur.get("token") == token:
            retired[str(cur["name"])] = now
        session[SESSION_RETIRED_KEY] = retired
        url = _url_for(token, name)
        session[SESSION_CURRENT_KEY] = {
            "token": token,
            "name": name,
            "url": url,
            "src": str(src),
            "size": int(st_src.st_size),
            "mtime_ns": int(st_src.st_mtime_ns),
        }
        _prune_own(session, folder, name, now=now)
        _maybe_collect(force=True)
        _ensure_sweeper()
        return url
    except Exception:
        return ""


def release_session_files(session: Any) -> None:
    """Delete every file this session published (its folder goes too)."""
    token = str(session.get(SESSION_TOKEN_KEY) or "")
    session.pop(SESSION_CURRENT_KEY, None)
    session.pop(SESSION_RETIRED_KEY, None)
    if not _valid_token(token):
        return
    shutil.rmtree(_static_root() / token, ignore_errors=True)


def _folder_bytes(folder: Path) -> int:
    total = 0
    try:
        for child in folder.iterdir():
            try:
                if child.is_file():
                    total += child.stat().st_size
            except OSError:
                continue
    except OSError:
        return 0
    return total


def collect_inactive(*, now: float | None = None) -> list[str]:
    """Remove folders of sessions Streamlit no longer has active, once idle past the grace.

    The grace is shorter while the static/bk total is above the budget. A live session's
    folder is never touched (its own run keeps it within two files). Returns removed tokens."""
    now = time.time() if now is None else float(now)
    removed: list[str] = []
    try:
        root = _static_root()
        children = [c for c in root.iterdir() if c.is_dir()]
    except OSError:
        return removed
    entries = []
    total = 0
    for child in children:
        size = _folder_bytes(child)
        total += size
        try:
            mtime = child.stat().st_mtime
        except OSError:
            continue
        entries.append((mtime, child, size))
    with _lock:
        owners = dict(_TOKEN_OWNERS)
        current = dict(_SID_CURRENT)
    own_sid = _current_session_id()
    for mtime, child, size in sorted(entries, key=lambda e: e[0]):
        sid = owners.get(child.name)
        idle = now - mtime
        if sid and (sid == own_sid or _session_active(sid)):
            if current.get(sid, child.name) == child.name:
                continue
            # A live session's earlier folder (its state was cleared): superseded.
            grace = BK_STATIC_SUPERSEDED_GRACE_SEC
        else:
            grace = BK_STATIC_PRESSURE_GRACE_SEC if total > BK_STATIC_BUDGET_BYTES else BK_STATIC_INACTIVE_GRACE_SEC
        if idle < grace:
            continue
        shutil.rmtree(child, ignore_errors=True)
        if not child.exists():
            total -= size
            removed.append(child.name)
            with _lock:
                _TOKEN_OWNERS.pop(child.name, None)
    return removed


def _maybe_collect(*, force: bool = False) -> None:
    global _last_collect
    now = time.time()
    with _lock:
        if not force and now - _last_collect < BK_STATIC_COLLECT_INTERVAL_SEC:
            return
        _last_collect = now
    try:
        collect_inactive(now=now)
    except Exception:
        pass


def _sweep_forever() -> None:
    while True:
        time.sleep(BK_STATIC_SWEEP_INTERVAL_SEC)
        try:
            collect_inactive()
        except Exception:
            pass


def _ensure_sweeper() -> None:
    """One daemon thread per process so idle folders go even when nobody publishes."""
    global _sweeper_started
    with _lock:
        if _sweeper_started:
            return
        _sweeper_started = True
    try:
        threading.Thread(target=_sweep_forever, name="bk-static-sweep", daemon=True).start()
    except Exception:
        pass


def static_usage() -> dict[str, int]:
    """Folders and bytes under static/bk (diagnostics and tests)."""
    folders = 0
    files = 0
    total = 0
    try:
        for child in _static_root().iterdir():
            if child.is_dir():
                folders += 1
                for f in child.iterdir():
                    if f.is_file():
                        files += 1
                        total += f.stat().st_size
    except OSError:
        pass
    return {"folders": folders, "files": files, "bytes": total}


__all__ = [
    "BK_STATIC_URL_PREFIX",
    "backing_page_audio_url",
    "collect_inactive",
    "release_session_files",
    "session_token",
    "static_serving_enabled",
    "static_usage",
]
