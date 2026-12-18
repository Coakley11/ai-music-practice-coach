"""Real Streamlit script-run contexts for tests: each ``BrowserSession`` is one visitor with their own session state.

``run`` executes a function the way the server does - in a script thread with that session's context - so code that asks
``st.session_state`` gets this visitor's, and two sessions can run at the same time.
"""

from __future__ import annotations

import os
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable
from unittest import mock

from streamlit.runtime.fragment import MemoryFragmentStorage
from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
from streamlit.runtime.pages_manager import PagesManager
from streamlit.runtime.scriptrunner_utils.script_run_context import ScriptRunContext, add_script_run_ctx
from streamlit.runtime.state import SafeSessionState, SessionState

PRESETS = ("daniel", "ariel", "guest", "test_user")
AUTH_AND_STORE_ENV = (
    "MUSIC_LOCAL_SINGLE_USER", "SUITE_AUTH_ENABLED", "SUITE_SUPABASE_URL", "SUITE_SUPABASE_KEY",
    "SUITE_SUPABASE_ANON_KEY", "SUITE_USER_ID", "SUITE_USER_EMAIL", "SUITE_USER_DISPLAY_NAME",
    "SUITE_PERSONAL_ACCOUNTS", "SUITE_ADMIN_USER_IDS",
)


class BrowserSession:
    def __init__(self) -> None:
        self.session_id = str(uuid.uuid4())
        self.state = SafeSessionState(SessionState(), lambda: None)
        self.pages = PagesManager(str(Path(__file__)))

    def run(self, fn: Callable[[], Any]) -> Any:
        out: dict[str, Any] = {}

        def target() -> None:
            try:
                out["value"] = fn()
            except BaseException as exc:  # noqa: BLE001 - handed to the caller
                out["error"] = exc

        thread = threading.Thread(target=target)
        ctx = ScriptRunContext(
            session_id=self.session_id, _enqueue=lambda _m: None, query_string="", session_state=self.state,
            uploaded_file_mgr=MemoryUploadedFileManager("/upload"), main_script_path=str(Path(__file__)), user_info={},
            fragment_storage=MemoryFragmentStorage(), pages_manager=self.pages,
        )
        add_script_run_ctx(thread, ctx)
        thread.start()
        thread.join(120)
        assert not thread.is_alive(), "the session's run did not finish"
        if "error" in out:
            raise out["error"]
        return out.get("value")

    def open_app(self, **query: str) -> str:
        """First lines of the app: pick the workspace, with this page URL."""
        def start() -> str:
            import streamlit as st

            import suite_workspace

            return suite_workspace.bootstrap_suite_workspace(
                SimpleNamespace(session_state=st.session_state, query_params=dict(query)))
        return self.run(start)


def together(*jobs: tuple[BrowserSession, Callable[[], Any]]) -> list[Any]:
    """Run one function per session at the same time; results in order (the first error is raised)."""
    results: list[Any] = [None] * len(jobs)
    errors: list[BaseException] = []

    def one(i: int) -> None:
        try:
            results[i] = jobs[i][0].run(jobs[i][1])
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=one, args=(i,)) for i in range(len(jobs))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    if errors:
        raise errors[0]
    return results


@contextmanager
def isolated_server(root: Path, **env: str):
    """The app's server with its data under ``root`` and only the given settings (no local opt-in unless given)."""
    import suite_activity_client
    import suite_storage_config
    import suite_user_persistence
    import suite_workspace
    import suite_workspace_registry

    data = Path(root) / "data"
    (data / "workspaces").mkdir(parents=True, exist_ok=True)
    cwd = os.getcwd()
    with mock.patch.dict(os.environ, {}, clear=False):
        for name in AUTH_AND_STORE_ENV:
            os.environ.pop(name, None)
        os.environ["MUSIC_APP_DATA_DIR"] = str(data)
        os.environ.update(env)
        patches = [
            mock.patch.object(suite_workspace, "DATA_DIR", data),
            mock.patch.object(suite_workspace, "_PERSISTED_FILE", data / "suite_active_workspace.json"),
            mock.patch.object(suite_workspace_registry, "REGISTRY_FILE", data / "workspaces" / "_ownership_registry.json"),
            mock.patch.object(suite_workspace_registry, "ACTIVE_DIR", data / "workspaces" / "_active"),
            mock.patch.object(suite_user_persistence, "DATA_DIR", data),
            mock.patch.object(suite_user_persistence, "_LEGACY_COMBINED_FILE", data / "app_state.json"),
            mock.patch.object(suite_activity_client, "LOCAL_FALLBACK_DIR", data),
        ]
        for p in patches:
            p.start()
        suite_storage_config.reset_cloud_config_cache()
        os.chdir(root)  # the old files without an owner are looked up in the working directory
        try:
            yield data
        finally:
            os.chdir(cwd)
            for p in patches:
                p.stop()
            suite_storage_config.reset_cloud_config_cache()
