"""Small "what did the last operation do" records that belong to ONE browser session.

A module-level dict is shared by everyone on the server, so one person's result could be shown to another. These
containers look like the dict or set they replace but keep their content in the running session's ``session_state``.
Outside a script run (tests, scripts) there is one user, and the content stays in the object itself.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, MutableMapping, MutableSet
from typing import Any


def _running_session() -> Any | None:
    try:
        import streamlit as st  # noqa: WPS433
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        return st.session_state if get_script_run_ctx(suppress_warning=True) is not None else None
    except Exception:
        return None


class SessionDict(MutableMapping):
    def __init__(self, key: str, defaults: dict[str, Any]) -> None:
        self._key, self._defaults, self._outside = key, dict(defaults), dict(defaults)

    def _data(self) -> dict[str, Any]:
        session = _running_session()
        if session is None:
            return self._outside
        if not isinstance(session.get(self._key), dict):
            session[self._key] = dict(self._defaults)
        return session[self._key]

    def __getitem__(self, name: str) -> Any:
        return self._data()[name]

    def __setitem__(self, name: str, value: Any) -> None:
        self._data()[name] = value

    def __delitem__(self, name: str) -> None:
        del self._data()[name]

    def __iter__(self) -> Iterator[str]:
        return iter(dict(self._data()))

    def __len__(self) -> int:
        return len(self._data())

    def __repr__(self) -> str:
        return repr(self._data())


class SessionSet(MutableSet):
    def __init__(self, key: str, values: Iterable[Any] = ()) -> None:
        self._key, self._outside = key, set(values)

    @classmethod
    def _from_iterable(cls, it: Iterable[Any]) -> set:  # the result of ``a | b`` is a plain set
        return set(it)

    def _data(self) -> set:
        session = _running_session()
        if session is None:
            return self._outside
        if not isinstance(session.get(self._key), set):
            session[self._key] = set()
        return session[self._key]

    def __contains__(self, item: object) -> bool:
        return item in self._data()

    def __iter__(self) -> Iterator[Any]:
        return iter(set(self._data()))

    def __len__(self) -> int:
        return len(self._data())

    def add(self, item: Any) -> None:
        self._data().add(item)

    def discard(self, item: Any) -> None:
        self._data().discard(item)
