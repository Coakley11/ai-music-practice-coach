"""Workspace lookup while the account database is down (hosted Dev outage, 2026-12-11).

The remembered-workspace read resolves the workspace itself (load_saved_items -> workspace_storage_app_keys ->
resolve_workspace_id -> ... -> cloud_workspace_pref), so before the fix one page load nested ~140 reads deep and, with
the database down, waited for every one of them. The fake cloud below re-enters exactly that way.

Rules checked: one read per lookup; a failed read leaves the session unidentified (no default substituted, nothing
stored, persisted or written); retries wait 5/10/20/40/60 s; recovery picks the account's real workspace; behaviour
with a working or unconfigured cloud is unchanged. No network.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

import suite_workspace as sw
import tests.test_workspace_restart_safe as base  # module import: pytest would collect an imported class again


def setUpModule() -> None:
    base.setUpModule()


def tearDownModule() -> None:
    base.tearDownModule()


class _Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


class OutageCase(base.RestartCase):
    def setUp(self) -> None:
        super().setUp()
        self.reads = 0
        self.depth = 0
        self.max_depth = 0
        self.clock = _Clock()
        # Re-enter like the real load_saved_items: it works out the allowed storage keys (which resolves the
        # workspace through Streamlit's session) BEFORE it sends its request.
        self.session: dict = {}
        for patcher in (  # stopped one by one: mock.patch.stopall would also stop the module's environment patch
            mock.patch("suite_workspace.time.time", self.clock),
            mock.patch("streamlit.session_state", self.session, create=True),
            mock.patch("suite_account.load_saved_items", side_effect=self._load),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _load(self, **kw):
        self.depth += 1
        self.max_depth = max(self.max_depth, self.depth)
        try:
            import suite_storage_supabase as storage

            storage._workspace_storage_app_keys()
            self.reads += 1
            return self.cloud.load(**kw)
        finally:
            self.depth -= 1

    def boot_here(self, query: dict | None = None):
        st = base._FakeSt(query=query)
        st.session_state = self.session  # the same Streamlit session the re-entrant lookup sees
        return st, sw.init_suite_workspace(st)

    def remember_ariel(self) -> None:
        self.cloud.remember("_workspace_pref__global", "workspace_pref", "active_workspace", title="x",
                            payload={"workspace_id": "ariel"})
        self.cloud.writes.clear()


class TestOneReadNoRecursion(OutageCase):
    def test_database_down_one_lookup_sends_one_read_not_a_hundred(self) -> None:
        self.cloud.fail_reads = True
        self.boot_here()
        self.assertEqual(self.reads, 1)
        self.assertEqual(self.max_depth, 1)

    def test_database_up_normal_startup_is_one_read_and_the_remembered_workspace(self) -> None:
        self.remember_ariel()
        _st, ws = self.boot_here()
        self.assertEqual(ws, "ariel")
        self.assertEqual(self.session[sw.SESSION_KEY], "ariel")
        self.assertTrue(self.session.get(sw._INITIALIZED_KEY))
        self.assertEqual(self.reads, 1)
        self.assertFalse(sw.workspace_identification_unavailable(self.session))
        self.assertEqual(self.cloud.writes, [])  # booting does not rewrite an unchanged choice


class TestFailedReadIsNotAWorkspace(OutageCase):
    def test_nothing_is_chosen_stored_persisted_or_written(self) -> None:
        self.remember_ariel()
        self.cloud.fail_reads = True
        self.boot_here()
        self.assertNotIn(sw.SESSION_KEY, self.session)  # no default substituted for the account's workspace
        self.assertFalse(self.session.get(sw._INITIALIZED_KEY))
        self.assertTrue(sw.workspace_identification_unavailable(self.session))
        self.assertEqual(self.cloud.writes, [])
        self.assertEqual(list(self.data.rglob("*.json")), [])  # no local workspace file written either
        pref = sw.cloud_workspace_pref(self.session)
        self.assertFalse(pref["ok"])
        self.assertTrue(pref["unavailable"])  # "not known", never "nothing remembered"

    def test_after_recovery_the_accounts_real_workspace_is_picked(self) -> None:
        self.remember_ariel()
        self.cloud.fail_reads = True
        self.boot_here()
        self.boot_here()  # reruns inside the back-off window
        self.cloud.fail_reads = False
        self.clock.now += 5
        _st, ws = self.boot_here()
        self.assertEqual(ws, "ariel")
        self.assertEqual(self.session[sw.SESSION_KEY], "ariel")
        self.assertFalse(sw.workspace_identification_unavailable(self.session))
        self.assertEqual(self.cloud.writes, [])
        self.assertEqual(self.reads, 2)

    def test_an_explicit_url_workspace_still_opens_during_an_outage(self) -> None:
        self.cloud.fail_reads = True
        _st, ws = self.boot_here(query={"suite_workspace": "guest"})
        self.assertEqual(ws, "guest")
        self.assertEqual(self.session[sw.SESSION_KEY], "guest")
        self.assertFalse(sw.workspace_identification_unavailable(self.session))


class TestBackOff(OutageCase):
    def test_reads_wait_5_10_20_40_then_every_60_seconds(self) -> None:
        self.cloud.fail_reads = True
        waits = []
        self.boot_here()
        for _ in range(7):
            due = sw.cloud_pref_next_retry_at(self.session)
            waits.append(round(due - self.clock.now))
            before = self.reads
            self.clock.now = due - 0.5
            self.boot_here()
            self.boot_here()
            self.assertEqual(self.reads, before, "asked again before the wait was over")
            self.clock.now = due
            self.boot_here()
            self.assertEqual(self.reads, before + 1)
        self.assertEqual(waits, [5, 10, 20, 40, 60, 60, 60])

    def test_many_reruns_in_a_minute_send_at_most_four_reads(self) -> None:
        self.cloud.fail_reads = True
        for _ in range(120):  # a rerun every half second for a minute
            self.boot_here()
            self.clock.now += 0.5
        self.assertLessEqual(self.reads, 4)

    def test_separate_tabs_each_keep_their_own_back_off(self) -> None:
        self.cloud.fail_reads = True
        tabs = [dict() for _ in range(3)]
        for _ in range(20):
            for tab in tabs:
                self.session.clear()
                self.session.update(tab)
                self.boot_here()
                tab.clear()
                tab.update(self.session)
            self.clock.now += 1
        self.assertLessEqual(self.reads, 3 * 3)  # 0 s, 5 s, 15 s per tab within 20 s


class TestUnchangedOutsideAnOutage(OutageCase):
    def test_cloud_not_configured_behaves_as_before(self) -> None:
        with mock.patch("custom_song_library.cloud_storage_status",
                        return_value={"durable": False, "state": "not_configured"}):
            _st, ws = self.boot_here()
        self.assertEqual(ws, "daniel")
        self.assertEqual(self.session[sw.SESSION_KEY], "daniel")
        self.assertFalse(sw.workspace_identification_unavailable(self.session))
        self.assertEqual(self.reads, 0)

    def test_an_app_without_musics_song_library_is_not_an_outage(self) -> None:
        with mock.patch.dict("sys.modules", {"custom_song_library": None}):  # import fails, as in other Suite apps
            _st, ws = self.boot_here()
        self.assertEqual(ws, "daniel")
        self.assertEqual(self.session[sw.SESSION_KEY], "daniel")
        self.assertFalse(sw.workspace_identification_unavailable(self.session))
        self.assertEqual(self.reads, 0)

    def test_not_signed_in_is_not_an_outage(self) -> None:
        with mock.patch("custom_song_library.cloud_storage_status",
                        return_value={"durable": False, "state": "identity_unavailable"}), \
                mock.patch("suite_user.last_account_error", return_value=""):
            self.boot_here()
        self.assertFalse(sw.workspace_identification_unavailable(self.session))

    def test_an_account_lookup_that_failed_is_an_outage(self) -> None:
        with mock.patch("custom_song_library.cloud_storage_status",
                        return_value={"durable": False, "state": "identity_unavailable"}), \
                mock.patch("suite_user.last_account_error", return_value="RuntimeError: Supabase GET failed (521)"):
            self.boot_here()
        self.assertTrue(sw.workspace_identification_unavailable(self.session))
        self.assertNotIn(sw.SESSION_KEY, self.session)

    def test_a_rerun_that_interrupts_the_read_is_not_an_outage(self) -> None:
        class _Rerun(BaseException):
            pass

        self.remember_ariel()
        with mock.patch("suite_account.load_saved_items", side_effect=_Rerun()):
            with self.assertRaises(_Rerun):
                self.boot_here()
        self.assertNotIn(sw._CLOUD_PREF_SESSION_KEY, self.session)
        self.assertFalse(sw.workspace_identification_unavailable(self.session))
        _st, ws = self.boot_here()  # the next run simply reads again, no waiting
        self.assertEqual(ws, "ariel")


class TestSignedInAccounts(OutageCase):
    auth = True

    def test_admin_with_no_local_file_is_not_moved_to_its_owned_workspace_during_an_outage(self) -> None:
        self.who = "daniel"
        self.remember_ariel()
        self.session.update(base._auth("daniel.cohen11@example.com", "daniel"))
        self.cloud.fail_reads = True
        self.boot_here()
        self.assertNotIn(sw.SESSION_KEY, self.session)
        self.assertTrue(sw.workspace_identification_unavailable(self.session))
        self.cloud.fail_reads = False
        self.clock.now += 5
        _st, ws = self.boot_here()
        self.assertEqual(ws, "ariel")

    def test_an_account_with_its_own_local_file_keeps_it_during_an_outage(self) -> None:
        self.who = "daniel"
        self.session.update(base._auth("daniel.cohen11@example.com", "daniel"))
        st, _ = self.boot_here()
        sw.set_active_workspace_id(st, "guest")  # writes the per-account file on this server
        self.session.clear()
        self.session.update(base._auth("daniel.cohen11@example.com", "daniel"))
        self.cloud.fail_reads = True
        _st, ws = self.boot_here()
        self.assertEqual(ws, "guest")  # the account's own file decides, as on Dev
        self.assertEqual(self.session[sw.SESSION_KEY], "guest")
        self.assertFalse(sw.workspace_identification_unavailable(self.session))


class TestMusicOutageScreen(OutageCase):
    class _St:
        class _Stop(Exception):
            pass

        def __init__(self, session):
            self.session_state = session
            self.shown: list[tuple[str, str]] = []

        def error(self, t):
            self.shown.append(("error", t))

        def markdown(self, t):
            self.shown.append(("markdown", t))

        def caption(self, t):
            self.shown.append(("caption", t))

        def info(self, t):
            self.shown.append(("info", t))

        def button(self, *_a, **_k):
            return False

        def fragment(self, **_k):
            return lambda f: f

        def rerun(self):
            raise AssertionError("must not rerun while the wait is not over")

        def stop(self):
            raise self._Stop()

    def test_shows_a_plain_message_and_stops_before_anything_else(self) -> None:
        import music_db_outage_gate as gate

        self.cloud.fail_reads = True
        self.boot_here()
        st = self._St(self.session)
        with self.assertRaises(self._St._Stop):
            gate.render_database_unavailable_and_stop(st)
        text = " ".join(t for _k, t in st.shown)
        self.assertIn("can't be opened right now", text)
        self.assertIn("does **not** mean your library is empty", text)
        self.assertIn("check again in about 5 seconds", text)
        for claim in ("safe", "saved in your account", "Traceback", "57014", "Supabase"):
            self.assertNotIn(claim, text)

    def test_does_nothing_when_the_workspace_is_known(self) -> None:
        import music_db_outage_gate as gate

        self.remember_ariel()
        self.boot_here()
        st = self._St(self.session)
        gate.render_database_unavailable_and_stop(st)
        self.assertEqual(st.shown, [])


import custom_song_library as _csl  # noqa: E402
import suite_user as _su  # noqa: E402

_REAL_STORAGE_STATUS = _csl.cloud_storage_status  # OutageCase stubs it to "durable"; these tests need the real one


class TestSignInEnabled(OutageCase):
    """Hosted Dev runs with sign-in enabled. The account-lookup failure record is shared by the whole server."""

    def setUp(self) -> None:
        super().setUp()
        import time as _time

        self.real_now = _time.time
        for patcher in (
            mock.patch("suite_auth.is_auth_enabled", return_value=True),
            mock.patch("custom_song_library.cloud_enabled", return_value=True),
            mock.patch("custom_song_library.cloud_storage_status", _REAL_STORAGE_STATUS),
            mock.patch("suite_user.get_cloud_config", return_value=object()),
            mock.patch.dict(_su._ACCOUNT_UID_FAILURE, {"at": 0.0, "error": ""}),
            mock.patch.dict(_su._ACCOUNT_UID_CACHE, {}, clear=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _lookup_failed_just_now(self) -> None:
        _su._ACCOUNT_UID_FAILURE.update({"at": self.real_now(), "error": "RuntimeError: Supabase GET failed (521)"})

    def test_signed_out_visitor_after_recovery_gets_the_sign_in_screen_not_the_outage_screen(self) -> None:
        self._lookup_failed_just_now()  # left over from a signed-in session during the outage
        self.boot_here()
        self.assertFalse(sw.workspace_identification_unavailable(self.session))

    def test_signed_in_session_whose_account_lookup_failed_gets_the_outage_screen(self) -> None:
        self.session.update(base._auth("ariel@example.com", "ariel"))
        self.who = "ariel"
        self._lookup_failed_just_now()  # inside the 20 s back-off: suite_user reports the failure, no new lookup
        self.boot_here()
        self.assertTrue(sw.workspace_identification_unavailable(self.session))
        self.assertNotIn(sw.SESSION_KEY, self.session)
        self.assertEqual(self.cloud.writes, [])


if __name__ == "__main__":
    unittest.main()
