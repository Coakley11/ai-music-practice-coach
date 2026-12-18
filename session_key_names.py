"""Session key NAMES without materialising every value.

Streamlit's ``st.session_state.keys()`` / ``iter`` / ``len`` go through ``SessionState.filtered_state``, which builds a
full dict of the session - every value deserialised and presented - just to list the keys. Backing's tempo helpers ask
for the key list hundreds of times per rerun (profiled 2026-12-05: ~1,330 full-state rebuilds per Backing rerun, ~48%
of the rerun). This returns the same user-visible key names from Streamlit's key bookkeeping alone, under the same
lock, and falls back to ``list(session.keys())`` for plain dicts or if Streamlit's internals change.
"""
from __future__ import annotations

from typing import Any


def _streamlit_key_names(session: Any) -> list[str] | None:
    try:
        from streamlit.runtime.state.session_state_proxy import SessionStateProxy, get_session_state
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(session, SessionStateProxy):
        return None
    try:
        from streamlit.runtime.state.common import is_element_id, is_keyed_element_id
        from streamlit.runtime.state.session_state import _is_internal_key

        safe = get_session_state()
        state = object.__getattribute__(safe, "_state")
        lock = object.__getattribute__(safe, "_lock")
        with lock:
            id_to_key = state._key_id_mapper.id_key_mapping
            out: list[str] = []
            # Same selection as SessionState.filtered_state, without reading the values.
            for k in state._keys():
                if _is_internal_key(k):
                    continue
                if not is_element_id(k):
                    out.append(k)
                elif is_keyed_element_id(k):
                    key = id_to_key.get(k)
                    if key is not None:
                        out.append(key)
            return out
    except Exception:  # noqa: BLE001 - never break the page over a speed-up
        return None


_SELFCHECK_LEFT = [200]


def _selfcheck(session: Any, names: list[str]) -> None:
    """Test harness only (MUSIC_KEYNAMES_SELFCHECK=<file>): compare with Streamlit's own key list."""
    import os

    path = os.environ.get("MUSIC_KEYNAMES_SELFCHECK")
    if not path or _SELFCHECK_LEFT[0] <= 0:
        return
    _SELFCHECK_LEFT[0] -= 1
    try:
        ref = set(session.keys())
        got = set(names)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"n={len(ref)} same={ref == got} missing={sorted(map(str, ref - got))[:8]} extra={sorted(map(str, got - ref))[:8]}\n")
    except Exception as exc:  # noqa: BLE001
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(f"error {exc!r}\n")
        except Exception:  # noqa: BLE001
            pass


def session_key_names(session: Any) -> list[str]:
    """The session's key names (a list snapshot; safe to mutate the session while iterating it)."""
    names = _streamlit_key_names(session)
    if names is not None:
        _selfcheck(session, names)
        return names
    try:
        return list(session.keys())
    except Exception:  # noqa: BLE001
        return []


def session_key_names_with_prefix(session: Any, prefix: str) -> list[str]:
    return [k for k in session_key_names(session) if str(k).startswith(prefix)]


__all__ = ("session_key_names", "session_key_names_with_prefix")
