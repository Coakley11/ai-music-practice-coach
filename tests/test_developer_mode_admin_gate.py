"""Developer mode is admin-only: ``?dev=1`` or a session flag is a request, never a grant.

All identities here are synthetic. Auth is simulated as ON (the hosted
configuration): admin = an operator-listed Supabase Auth user id on an
authenticated session.
"""

from __future__ import annotations

import unittest
from contextlib import ExitStack
from typing import Any
from unittest.mock import patch

import suite_workspace
from suite_auth import AUTH_SESSION_KEY, AUTH_USER_ID_KEY

ADMIN_UID = "a0000000-0000-4000-8000-00000000ad01"
MEMBER_UID = "b0000000-0000-4000-8000-00000000be02"

ALL_DEV_FLAGS = suite_workspace.DEVELOPER_SESSION_FLAG_KEYS + ("dev_mode", "_dev_mode")


class _Recorder:
    """Stands in for ``st`` / ``st.sidebar``: records every UI call it receives."""

    def __init__(self, calls: list[str], name: str = "st") -> None:
        self._calls = calls
        self._name = name

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("__"):
            raise AttributeError(attr)

        def _call(*_a: Any, **_k: Any) -> "_Recorder":
            self._calls.append(f"{self._name}.{attr}")
            return _Recorder(self._calls, f"{self._name}.{attr}")

        return _call

    def __enter__(self) -> "_Recorder":
        return self

    def __exit__(self, *_exc: Any) -> bool:
        return False

    def __iter__(self):  # st.columns(...) unpacking
        return iter([_Recorder(self._calls, f"{self._name}[{i}]") for i in range(8)])


class _FakeSt:
    def __init__(self, *, uid: str = "", signed_in: bool = True, dev_query: bool = False,
                 session: dict | None = None) -> None:
        self.calls: list[str] = []
        self.session_state: dict[str, Any] = dict(session or {})
        if uid and signed_in:
            self.session_state[AUTH_USER_ID_KEY] = uid
            self.session_state[AUTH_SESSION_KEY] = {"access_token": "synthetic"}
        self.query_params: dict[str, str] = {"dev": "1"} if dev_query else {}
        self.sidebar = _Recorder(self.calls, "sidebar")

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("__"):
            raise AttributeError(attr)
        return getattr(_Recorder(self.calls, "st"), attr)


def _auth_on() -> ExitStack:
    stack = ExitStack()
    stack.enter_context(patch("suite_auth.is_auth_enabled", return_value=True))
    stack.enter_context(patch("suite_access_policy.admin_user_ids", return_value=frozenset({ADMIN_UID})))
    return stack


class TestDeveloperModeAuthorization(unittest.TestCase):
    def setUp(self) -> None:
        self._auth = _auth_on()
        self._auth.__enter__()

    def tearDown(self) -> None:
        self._auth.__exit__(None, None, None)

    # --- who gets developer mode -------------------------------------------------
    def _assert_denied(self, st: _FakeSt) -> None:
        from music_dev_ui import music_dev_mode_enabled
        from music_persistence_trace import init_developer_mode_from_query, music_developer_mode
        from suite_deploy_probe import developer_mode as probe_developer_mode

        init_developer_mode_from_query(st)
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))
        self.assertFalse(suite_workspace.can_show_developer_tools(st=st))
        self.assertFalse(music_dev_mode_enabled(st=st))
        self.assertFalse(music_developer_mode(st))
        self.assertFalse(probe_developer_mode(st))
        for key in ALL_DEV_FLAGS:
            self.assertNotIn(key, st.session_state, key)

    def test_signed_in_member_with_dev_query_is_denied(self) -> None:
        self._assert_denied(_FakeSt(uid=MEMBER_UID, dev_query=True))

    def test_signed_out_visitor_with_dev_query_is_denied(self) -> None:
        self._assert_denied(_FakeSt(uid=ADMIN_UID, signed_in=False, dev_query=True))

    def test_admin_id_without_auth_session_is_denied(self) -> None:
        st = _FakeSt(dev_query=True, session={AUTH_USER_ID_KEY: ADMIN_UID})
        self._assert_denied(st)

    def test_member_with_injected_session_flags_is_denied_and_flags_cleared(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, session={k: True for k in ALL_DEV_FLAGS})
        self._assert_denied(st)

    def test_member_session_flags_cleared_even_without_query(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, session={"developer_mode": True, "dev_mode": True})
        self.assertFalse(suite_workspace.sync_developer_mode_session_flags(st))
        self.assertNotIn("developer_mode", st.session_state)
        self.assertNotIn("dev_mode", st.session_state)

    def test_dev_query_variants_are_all_denied_for_member(self) -> None:
        for val in ("1", "true", "TRUE", "yes", "on", " 1 "):
            st = _FakeSt(uid=MEMBER_UID)
            st.query_params = {"dev": val}
            self._assert_denied(st)

    def test_admin_check_failure_fails_closed(self) -> None:
        st = _FakeSt(uid=ADMIN_UID, dev_query=True)
        with patch("suite_workspace_registry.is_admin_user", side_effect=RuntimeError("boom")):
            self._assert_denied(st)

    def test_admin_with_dev_query_is_enabled(self) -> None:
        from music_dev_ui import music_dev_mode_enabled
        from music_persistence_trace import init_developer_mode_from_query, music_developer_mode
        from suite_deploy_probe import developer_mode as probe_developer_mode

        st = _FakeSt(uid=ADMIN_UID, dev_query=True)
        init_developer_mode_from_query(st)
        self.assertTrue(st.session_state.get("developer_mode"))
        self.assertTrue(suite_workspace.is_developer_mode_enabled(st=st))
        self.assertTrue(suite_workspace.can_show_developer_tools(st=st))
        self.assertTrue(music_dev_mode_enabled(st=st))
        self.assertTrue(music_developer_mode(st))
        self.assertTrue(probe_developer_mode(st))

    def test_admin_sidebar_toggle_without_query_stays_enabled(self) -> None:
        st = _FakeSt(uid=ADMIN_UID, session={"developer_mode": True})
        self.assertTrue(suite_workspace.sync_developer_mode_session_flags(st))
        self.assertTrue(st.session_state.get("developer_mode"))
        self.assertTrue(suite_workspace.is_developer_mode_enabled(st=st))

    def test_admin_without_request_sees_normal_app(self) -> None:
        st = _FakeSt(uid=ADMIN_UID)
        self.assertFalse(suite_workspace.sync_developer_mode_session_flags(st))
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))
        self.assertNotIn("developer_mode", st.session_state)

    # --- ordinary sessions: no behaviour change, no extra cost ------------------
    def test_ordinary_session_is_untouched_and_skips_admin_lookup(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, session={"music_song": "Synthetic Song", "practice_key": "C"})
        before = dict(st.session_state)
        with patch("suite_workspace.is_admin_session") as admin_lookup:
            self.assertFalse(suite_workspace.sync_developer_mode_session_flags(st))
            self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))
        admin_lookup.assert_not_called()
        self.assertEqual(st.session_state, before)
        self.assertEqual(st.calls, [])

    def test_request_check_is_separate_from_authorization(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, dev_query=True)
        self.assertTrue(suite_workspace.is_developer_mode_requested(st=st))
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))


class TestRestrictedDiagnosticsRenderNothing(unittest.TestCase):
    """Representative diagnostics panels draw nothing for a member using ``?dev=1``."""

    def setUp(self) -> None:
        self._auth = _auth_on()
        self._auth.__enter__()

    def tearDown(self) -> None:
        self._auth.__exit__(None, None, None)

    def _member(self) -> _FakeSt:
        from music_persistence_trace import init_developer_mode_from_query

        st = _FakeSt(uid=MEMBER_UID, dev_query=True, session={"developer_mode": True})
        init_developer_mode_from_query(st)
        return st

    def test_persistence_trace_sidebar(self) -> None:
        from music_persistence_trace import render_persistence_trace_sidebar

        st = self._member()
        render_persistence_trace_sidebar(st)
        self.assertEqual(st.calls, [])

    def test_key_display_diagnostics(self) -> None:
        from key_display_diagnostics import render_key_display_diagnostics

        st = self._member()
        render_key_display_diagnostics(st, st.session_state)
        self.assertEqual(st.calls, [])

    def test_widget_control_debug(self) -> None:
        from widget_control_debug import render_widget_control_debug

        st = self._member()
        render_widget_control_debug(st, st.session_state)
        self.assertEqual(st.calls, [])

    def test_admin_does_see_a_diagnostics_panel(self) -> None:
        from key_display_diagnostics import render_key_display_diagnostics
        from music_persistence_trace import init_developer_mode_from_query

        st = _FakeSt(uid=ADMIN_UID, dev_query=True)
        init_developer_mode_from_query(st)
        try:
            render_key_display_diagnostics(st, st.session_state)
        except Exception:
            pass  # the fake st is not a full Streamlit; drawing must at least start
        self.assertTrue(any(c.startswith("sidebar.expander") for c in st.calls), st.calls)


class TestFormerDirectQueryReaders(unittest.TestCase):
    """Sites that used to read ``?dev`` themselves now follow the admin-only gate."""

    def setUp(self) -> None:
        self._auth = _auth_on()
        self._auth.__enter__()

    def tearDown(self) -> None:
        self._auth.__exit__(None, None, None)

    def _sites(self, st: _FakeSt) -> dict[str, bool]:
        from creative_return_trace import should_show_trace_ui
        from music_deploy_verification import render_dev_deploy_verification_panel
        from music_page_cloud_durability_deploy_probe import _dev_enabled
        from music_rerun_loop_guard import render_rerun_loop_dev_notice
        from music_run_lifecycle import render_run_lifecycle_dev_caption

        out: dict[str, bool] = {"durability_probe": bool(_dev_enabled(st))}
        for name, fn in (
            ("deploy_verification", lambda: render_dev_deploy_verification_panel(st, st.session_state)),
            ("rerun_loop_notice", lambda: render_rerun_loop_dev_notice(st, st.session_state)),
            ("run_lifecycle_caption", lambda: render_run_lifecycle_dev_caption(st, st.session_state)),
        ):
            st.calls.clear()
            st.session_state.setdefault("_music_rerun_loop_blocked", True)
            try:
                fn()
            except Exception:
                pass  # admin path may need a fuller st; drawing must at least start
            out[name] = bool(st.calls)
        out["creative_return_trace"] = bool(should_show_trace_ui(st.session_state, st))
        return out

    def test_member_with_dev_query_gets_none_of_them(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, dev_query=True)
        st.query_params["creative_return_trace"] = "1"
        sites = self._sites(st)
        self.assertFalse(sites.pop("durability_probe"))
        self.assertFalse(sites.pop("creative_return_trace"))
        self.assertFalse(sites.pop("deploy_verification"))
        # These two draw only when their own diagnostics exist; either way, nothing for a member.
        self.assertFalse(sites.pop("rerun_loop_notice"))
        self.assertFalse(sites.pop("run_lifecycle_caption"))

    def test_signed_out_with_trace_query_is_denied(self) -> None:
        from creative_return_trace import should_show_trace_ui

        st = _FakeSt(uid=ADMIN_UID, signed_in=False)
        st.query_params = {"creative_return_trace": "1", "dev": "1"}
        self.assertFalse(should_show_trace_ui(st.session_state, st))

    def test_admin_with_dev_query_keeps_them(self) -> None:
        st = _FakeSt(uid=ADMIN_UID, dev_query=True)
        sites = self._sites(st)
        self.assertTrue(sites["durability_probe"])
        self.assertTrue(sites["creative_return_trace"])
        self.assertTrue(sites["deploy_verification"])

    def test_admin_trace_query_alone_still_works(self) -> None:
        from creative_return_trace import should_show_trace_ui

        st = _FakeSt(uid=ADMIN_UID)
        st.query_params = {"creative_return_trace": "1"}
        self.assertTrue(should_show_trace_ui(st.session_state, st))

    def test_paid_ai_developer_flags_are_cleared_for_member(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, session={"_ami_claude_dev_mode": True, "_ami_claude_dev_enabled": True})
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertNotIn("_ami_claude_dev_mode", st.session_state)
        self.assertNotIn("_ami_claude_dev_enabled", st.session_state)

    def test_paid_ai_developer_flags_kept_for_admin(self) -> None:
        st = _FakeSt(uid=ADMIN_UID, session={"_ami_claude_dev_mode": True, "_ami_claude_dev_enabled": True})
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertTrue(st.session_state.get("_ami_claude_dev_enabled"))


class TestSessionLifecycleCannotKeepDeveloperAccess(unittest.TestCase):
    """Sign-out, account switch, refresh and restore never carry developer access to a non-admin."""

    def setUp(self) -> None:
        self._auth = _auth_on()
        self._auth.__enter__()

    def tearDown(self) -> None:
        self._auth.__exit__(None, None, None)

    def _admin_in_dev_mode(self) -> _FakeSt:
        from music_persistence_trace import init_developer_mode_from_query

        st = _FakeSt(uid=ADMIN_UID, dev_query=True,
                     session={"_ami_claude_dev_mode": True, "_ami_claude_dev_enabled": True})
        init_developer_mode_from_query(st)
        self.assertTrue(suite_workspace.is_developer_mode_enabled(st=st))
        return st

    def test_sign_out_removes_developer_access(self) -> None:
        from suite_auth import logout

        st = self._admin_in_dev_mode()
        logout(st.session_state, st=None)
        # ?dev=1 is still in the URL after signing out.
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))
        suite_workspace.sync_developer_mode_session_flags(st)
        for key in ALL_DEV_FLAGS + ("_ami_claude_dev_mode", "_ami_claude_dev_enabled"):
            self.assertNotIn(key, st.session_state, key)

    def test_switching_to_a_member_account_in_the_same_tab(self) -> None:
        st = self._admin_in_dev_mode()
        st.session_state[AUTH_USER_ID_KEY] = MEMBER_UID  # different account, same browser session
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))  # immediately, before any sync
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertNotIn("developer_mode", st.session_state)
        self.assertNotIn("_ami_claude_dev_mode", st.session_state)
        self.assertNotIn("_ami_claude_dev_enabled", st.session_state)

    def test_refresh_gives_a_member_nothing_from_the_url(self) -> None:
        from music_persistence_trace import init_developer_mode_from_query

        self._admin_in_dev_mode()
        refreshed = _FakeSt(uid=MEMBER_UID, dev_query=True)  # a refresh is a brand-new session
        init_developer_mode_from_query(refreshed)
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=refreshed))
        self.assertNotIn("developer_mode", refreshed.session_state)

    def test_restored_session_values_cannot_reintroduce_flags(self) -> None:
        # Even if a restore wrote developer flags back into a member's session, the next run clears them.
        restored = {k: True for k in ALL_DEV_FLAGS}
        restored.update({"_ami_claude_dev_mode": True, "_ami_claude_dev_enabled": True})
        st = _FakeSt(uid=MEMBER_UID, session=restored)
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertFalse(suite_workspace.is_developer_mode_enabled(st=st))
        for key in restored:
            self.assertNotIn(key, st.session_state, key)

    def test_admin_session_restore_keeps_admin_access(self) -> None:
        st = _FakeSt(uid=ADMIN_UID, session={"developer_mode": True})
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertTrue(suite_workspace.is_developer_mode_enabled(st=st))


class TestPaidAiStaysBehindAdminDeveloperMode(unittest.TestCase):
    """The paid Claude calls need the developer flags; a member never keeps them."""

    def setUp(self) -> None:
        self._auth = _auth_on()
        self._auth.__enter__()
        from music_coach_ami.claude_settings import PRICING_USD_PER_MTOK, ClaudeSettings

        self.cfg = ClaudeSettings(
            master_enabled=True, model=next(iter(PRICING_USD_PER_MTOK)), max_output_tokens=100,
            effort="low", budget_usd=1.0, session_call_cap=1, timeout_s=1.0, interpret_enabled=True,
        )

    def tearDown(self) -> None:
        self._auth.__exit__(None, None, None)

    def _gates(self, st: _FakeSt) -> tuple[bool, bool]:
        from music_coach_ami.claude_interpret import interpretation_gate
        from music_coach_ami.claude_settings import enrichment_gate

        return enrichment_gate(self.cfg, st.session_state)[0], interpretation_gate(self.cfg, st.session_state)[0]

    def test_member_with_injected_flags_cannot_reach_paid_calls(self) -> None:
        st = _FakeSt(uid=MEMBER_UID, dev_query=True,
                     session={"_ami_claude_dev_mode": True, "_ami_claude_dev_enabled": True})
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertEqual(self._gates(st), (False, False))

    def test_admin_with_developer_toggle_still_reaches_them(self) -> None:
        st = _FakeSt(uid=ADMIN_UID, dev_query=True,
                     session={"_ami_claude_dev_mode": True, "_ami_claude_dev_enabled": True})
        suite_workspace.sync_developer_mode_session_flags(st)
        self.assertEqual(self._gates(st), (True, True))

    def test_ai_submit_derives_its_developer_flag_from_the_admin_gate(self) -> None:
        # suite_analytical_question sets _ami_claude_dev_mode from the developer_mode argument; every
        # Music call site passes the app's admin-gated _developer_mode_enabled().
        import re
        from pathlib import Path

        root = Path(suite_workspace.__file__).resolve().parent
        aq = (root / "suite_analytical_question.py").read_text(encoding="utf-8")
        self.assertIn('session_state["_ami_claude_dev_mode"] = bool(developer_mode)', aq)
        app = (root / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        passed = re.findall(r"developer_mode\s*=\s*([A-Za-z_][\w.]*)\(\)", app)
        self.assertTrue(passed)
        self.assertEqual(set(passed), {"_developer_mode_enabled"}, passed)


class TestNoModuleInterpretsDevQueryItself(unittest.TestCase):
    """Permanent guard: only suite_workspace may read the ``dev`` / ``developer`` query params.

    Any other module reading them directly would bypass the admin check again.
    """

    _PATTERN = (
        r"""(query_params|qp)\s*(\.get\(|\[)\s*["'](dev|developer)["']"""
    )

    def test_no_direct_dev_query_reads_outside_suite_workspace(self) -> None:
        import re
        from pathlib import Path

        root = Path(suite_workspace.__file__).resolve().parent
        rx = re.compile(self._PATTERN)
        offenders = []
        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            if rel == "suite_workspace.py" or rel.startswith(("tests/", ".", "_", "scripts/")):
                continue
            if any(part.startswith((".", "_runtime", "node_modules")) for part in path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for n, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    offenders.append(f"{rel}:{n}: {line.strip()}")
        self.assertEqual(offenders, [], "use suite_workspace.is_developer_mode_enabled instead")


if __name__ == "__main__":
    unittest.main()
