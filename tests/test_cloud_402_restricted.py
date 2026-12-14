"""Every cloud request answered with HTTP 402 (a restricted project): data safety, no endless loading, honest notices.

When the hosted project is restricted, PostgREST (/rest/v1), Storage (/storage/v1) and Auth (/auth/v1) answer EVERY
request with 402 and a small JSON body. These tests replace only the HTTP layer (``requests.request`` for PostgREST,
an ``httpx.MockTransport`` for the real Auth and Storage client libraries), so the app's own error handling is what
runs. Synthetic accounts, no network.

Checked for a returning user: the remembered-workspace lookup (one read, no default substituted, back-off), a cold
restore (a 402 is a failed read, never "no saved work"), save attempts (nothing written, refusal reported), a Stage B
audio reference (temporarily unavailable, kept for the next save), and sign-in (plain message, no raw service text).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import httpx

_UID = "a0000000-0000-4000-8000-000000000002"
_URL = "http://127.0.0.1:9"
_BODY = {"message": "Service for this project is restricted. Contact support."}
_WRITE_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


class _Resp:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code = status
        self.text = json.dumps(body)
        self.content = self.text.encode("utf-8")

    def json(self):
        return json.loads(self.text)


class _Rest402:
    """``requests.request`` stand-in: every PostgREST call gets 402 (or, when ``up``, an empty 200 list)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.up = False

    def __call__(self, method, url, **_kw):
        self.calls.append((str(method).upper(), str(url).split("/rest/v1/", 1)[-1]))
        if self.up:  # the account row exists; nothing else is stored
            rows = [{"id": _UID}] if "suite_users" in str(url) else []
            return _Resp(200, rows)  # type: ignore[arg-type]
        return _Resp(402, _BODY)

    def writes(self) -> list[tuple[str, str]]:
        return [c for c in self.calls if c[0] in _WRITE_METHODS]


class _Clock:
    def __init__(self) -> None:
        self.now = 2_000_000.0

    def __call__(self) -> float:
        return self.now


class Cloud402Case(unittest.TestCase):
    """Cloud configured (sign-in off, identity "ariel" from the deployment), every REST request answered with 402."""

    account_already_resolved = True  # the server process looked the account up before the restriction began

    def setUp(self) -> None:
        import suite_storage_config
        import suite_user

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.rest = _Rest402()
        self.clock = _Clock()
        self.session: dict = {}
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.dict(os.environ, {
            "SUITE_SUPABASE_URL": _URL,
            "SUITE_SUPABASE_KEY": "FAKE_TEST_KEY",
            "SUITE_USER_ID": "ariel",
            "SUITE_PERSONAL_ACCOUNTS": json.dumps({_UID: "ariel"}),
        }))
        for target, value in (
            ("suite_workspace.DATA_DIR", self.data),
            ("suite_workspace._PERSISTED_FILE", self.data / "suite_active_workspace.json"),
            ("suite_workspace_registry.DATA_DIR", self.data),
            ("suite_workspace_registry.REGISTRY_FILE", self.data / "workspaces" / "_ownership_registry.json"),
            ("suite_workspace_registry.ACTIVE_DIR", self.data / "workspaces" / "_active"),
            ("suite_user_persistence._LEGACY_COMBINED_FILE", self.data / "app_state.json"),
        ):
            stack.enter_context(mock.patch(target, value))
        stack.enter_context(mock.patch("suite_auth.is_auth_enabled", return_value=False))
        stack.enter_context(mock.patch("requests.request", self.rest))
        stack.enter_context(mock.patch("streamlit.session_state", self.session, create=True))
        import suite_workspace

        if hasattr(suite_workspace, "time"):  # the lookup's back-off clock (absent before the outage fix)
            stack.enter_context(mock.patch("suite_workspace.time.time", self.clock))
        suite_storage_config.reset_cloud_config_cache()
        suite_user.reset_account_cache()
        self.addCleanup(suite_user.reset_account_cache)
        if self.account_already_resolved:
            suite_user._ACCOUNT_UID_CACHE["ariel"] = _UID

    def advance(self, seconds: float) -> None:
        """Let time pass for every back-off (the account lookup's own back-off reads the real clock)."""
        import suite_user

        self.clock.now += seconds
        failed_at = float(suite_user._ACCOUNT_UID_FAILURE.get("at") or 0.0)
        if failed_at:
            suite_user._ACCOUNT_UID_FAILURE["at"] = failed_at - seconds

    def boot(self, query: dict | None = None):
        import suite_workspace as sw

        st = SimpleNamespace(session_state=self.session, query_params=dict(query or {}))
        return st, sw.init_suite_workspace(st)


# ------------------------------------------------------------------------------------------- workspace-pref lookup
class TestWorkspaceLookup(Cloud402Case):
    def test_one_lookup_sends_at_most_one_request_and_nothing_is_written(self) -> None:
        self.boot()
        self.assertLessEqual(len(self.rest.calls), 1, f"{len(self.rest.calls)} requests for one workspace lookup")
        self.assertEqual(self.rest.writes(), [])

    def test_a_402_is_not_taken_as_no_workspace_remembered(self) -> None:
        import suite_workspace as sw

        self.boot()
        # The account's remembered workspace could not be read: no default may be settled on as the account's.
        self.assertNotIn(sw.SESSION_KEY, self.session)
        self.assertFalse(self.session.get(sw._INITIALIZED_KEY))
        self.assertEqual(list(self.data.rglob("suite_active_workspace.json")), [])

    def test_the_outage_screen_is_shown_and_reruns_back_off(self) -> None:
        self.boot()
        from music_db_outage_gate import database_unavailable_at_startup

        self.assertTrue(database_unavailable_at_startup(self.session))
        n = len(self.rest.calls)
        for _ in range(5):  # reruns, button presses and the automatic check inside the back-off window
            self.boot()
        self.assertEqual(len(self.rest.calls), n)
        self.advance(20)
        self.boot()
        self.assertEqual(len(self.rest.calls), n + 1)

    def test_recovery_continues_normally(self) -> None:
        import suite_workspace as sw

        self.boot()
        self.rest.up = True
        self.advance(60)
        _st, ws = self.boot()
        self.assertEqual(self.session.get(sw.SESSION_KEY), ws)
        self.assertEqual(self.rest.writes(), [])


class TestWorkspaceLookupFreshServer(TestWorkspaceLookup):
    """The server process restarted during the restriction: the account lookup itself gets 402."""

    account_already_resolved = False

    def test_one_lookup_sends_at_most_one_request_and_nothing_is_written(self) -> None:
        self.boot()
        # account lookup (GET suite_users) only; no saved-item read, no POST creating a user row
        self.assertLessEqual(len(self.rest.calls), 1, self.rest.calls)
        self.assertEqual(self.rest.writes(), [])


# ------------------------------------------------------------------------------------------------------ cold restore
class TestColdRestore(Cloud402Case):
    def setUp(self) -> None:
        super().setUp()
        import suite_workspace as sw

        self.session[sw.SESSION_KEY] = "ariel"  # workspace known (e.g. named in the link): the restore read runs

    def test_load_cloud_full_session_reports_a_failed_read_not_an_empty_document(self) -> None:
        from suite_cloud_state import load_cloud_full_session

        state, ts = load_cloud_full_session("music")
        self.assertEqual((state, ts), ({}, None))
        self.assertIs(self.session.get("_cloud_fetch_succeeded"), False)
        self.assertIn("402", str(self.session.get("_cloud_fetch_error") or ""))  # distinguishable from "no row"
        self.assertEqual(self.rest.writes(), [])

    def test_restore_with_no_local_copy_applies_nothing_and_writes_nothing(self) -> None:
        from suite_user_persistence import sync_workspace_protocol

        applied: list = []
        st = SimpleNamespace(session_state=self.session, query_params={})
        ok = sync_workspace_protocol(st, "music", apply_state=lambda _st, s: applied.append(s))
        self.assertFalse(ok)
        self.assertEqual(applied, [])
        reason = str(self.session.get("_suite_persist_restore_skip_reason") or "")
        self.assertTrue(reason.startswith("cloud_fetch_failed:"), reason)
        self.assertEqual(self.rest.writes(), [])

    def test_restore_never_marks_the_account_as_restored_from_the_cloud(self) -> None:
        from suite_user_persistence import save_user_state, sync_workspace_protocol

        save_user_state("music", {"active_song": "Synthetic Song", "page": "Home"}, workspace_id="ariel")
        self.rest.calls.clear()
        applied: list = []
        st = SimpleNamespace(session_state=self.session, query_params={})
        sync_workspace_protocol(st, "music", apply_state=lambda _st, s: applied.append(s))
        # The server's local copy may be shown, but never as the cloud's, and nothing reaches the cloud.
        self.assertFalse(self.session.get("_cloud_workspace_restored"))
        self.assertNotEqual(self.session.get("_suite_persist_last_restore_source"), "cloud")
        self.assertEqual(self.rest.writes(), [])


# ------------------------------------------------------------------------------------------------------ save attempts
class TestSavesAreRefused(Cloud402Case):
    def setUp(self) -> None:
        super().setUp()
        import suite_workspace as sw

        self.session[sw.SESSION_KEY] = "ariel"

    def test_workspace_compare_and_swap_writes_nothing(self) -> None:
        import suite_storage_supabase as s

        with self.assertRaises(s.StateRowReadError):
            s.save_current_state_conditional_cas(
                "music", page="Home", summary="x", metrics={"full_session": {"workspace_revision": 3}},
                expected_workspace_revision=2, candidate_workspace_revision=3,
            )
        self.assertEqual(self.rest.writes(), [])
        self.assertEqual(s.STATE_WRITE_REFUSALS[-1]["reason"], "prior_read_failed")

    def test_first_save_after_a_402_read_is_not_treated_as_a_new_account(self) -> None:
        import suite_storage_supabase as s

        # expected 0 = "this session never loaded a workspace": a failed read must not look like "no row" -> INSERT
        with self.assertRaises(s.StateRowReadError):
            s.save_current_state_conditional_cas(
                "music", page="Home", summary="x", metrics={"full_session": {"workspace_revision": 1}},
                expected_workspace_revision=0, candidate_workspace_revision=1,
            )
        self.assertEqual(self.rest.writes(), [])

    def test_page_save_is_refused_and_reported(self) -> None:
        import suite_storage_supabase as s

        out = s.save_current_state("music", page="Home", summary="x", metrics={"active_song": "y"})
        self.assertEqual((out["accepted"], out["reason"]), (False, "prior_read_failed"))
        self.assertEqual(self.rest.writes(), [])

    def test_full_session_save_reports_a_failed_save_with_its_status(self) -> None:
        from suite_cloud_state import save_cloud_full_session

        result = save_cloud_full_session("music", {"workspace_revision": 4, "active_song": "Synthetic Song"})
        self.assertFalse(result.success)
        self.assertEqual(result.failure_stage, "supabase_http_error")
        self.assertEqual(result.supabase_response_status, 402)
        self.assertEqual(self.rest.writes(), [])

    def test_reset_clear_does_not_blank_the_saved_workspace(self) -> None:
        from suite_cloud_state import clear_cloud_full_session

        clear_cloud_full_session("music")
        self.assertEqual(self.rest.writes(), [])


# ------------------------------------------------------------------------------------------------- audio references
class TestAudioReference(unittest.TestCase):
    """A Stage B audio reference whose Storage download gets 402 (real storage3 client, mocked transport)."""

    def setUp(self) -> None:
        import music_audio_refs as refs
        from tests.test_music_audio_refs import FakeStorage

        self.refs = refs
        refs._reset_for_tests()
        self.addCleanup(refs._reset_for_tests)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage_calls: list[str] = []
        self.client = FakeStorage()
        self.body: dict = dict(_BODY)
        for p in (
            mock.patch.dict(os.environ, {refs.MODE_ENV: "write"}),
            mock.patch("media_storage._cloud_storage_enabled", return_value=True),
            mock.patch("media_storage._service_storage_client", side_effect=lambda: self.client),
            mock.patch("media_storage._media_bucket", return_value="music-media"),
            mock.patch("media_storage._resolve_user_id", return_value=_UID),
            mock.patch("suite_workspace.get_active_workspace_id", side_effect=lambda *a, **k: "ariel"),
            mock.patch("suite_workspace.DATA_DIR", Path(self.tmp.name)),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _restricted_storage(self):
        from storage3 import SyncStorageClient

        def handler(request: httpx.Request) -> httpx.Response:
            self.storage_calls.append(f"{request.method} {request.url.path}")
            return httpx.Response(402, json=self.body)

        http = httpx.Client(transport=httpx.MockTransport(handler), base_url=f"{_URL}/storage/v1")
        return SimpleNamespace(storage=SyncStorageClient(f"{_URL}/storage/v1", {"apikey": "FAKE_TEST_KEY"},
                                                         http_client=http))

    def _stored_layer(self) -> tuple[bytes, dict]:
        import shutil

        audio = b"RIFF" + hashlib.sha256(b"layer").digest() * 2000
        ref, err = self.refs.store_audio(audio)
        self.assertEqual(err, "")
        self.refs._reset_for_tests()  # a restarted server: no memory or disk copy
        shutil.rmtree(Path(self.tmp.name) / "audio_ref_cache", ignore_errors=True)
        self.client = self._restricted_storage()
        return audio, ref

    def check_402(self) -> None:
        _audio, ref = self._stored_layer()
        data, reason = self.refs.resolve_audio(ref)
        self.assertIsNone(data)
        self.assertTrue(reason)
        self.assertEqual(len(self.storage_calls), 1)
        self.assertIn(self.refs.ref_sha(ref), self.refs.unresolved_shas())  # temporarily unavailable, not empty
        # The session that loaded the workspace keeps the reference and names it in the notice.
        pkey = self.refs._pkey(("mt_tracks", "Layer 1"))
        ss: dict = {"_studio_page_snapshots": {self.refs.INDEX_PAGE: {"v": 1, "entries": {pkey: ref}}}}
        self.refs.heal_audio_from_index(ss)
        self.assertIn(pkey, ss[self.refs.KEEP_KEY])
        labels = self.refs.unavailable_audio(ss)
        self.assertEqual(labels, ["Multitrack layer “Layer 1”"])
        self.assertIn("temporary", self.refs.unavailable_audio_message(labels))
        # The next save carries the reference instead of "no audio".
        extra: dict = {"mt_tracks": {}}
        self.refs.persist_audio_refs(extra, ss)
        self.assertEqual(extra["mt_tracks"].get("Layer 1"), ref)
        # Back-off: a rerun does not ask Storage again at once.
        self.refs.resolve_audio(ref)
        self.assertEqual(len(self.storage_calls), 1)

    def test_402_with_a_message_only_body(self) -> None:
        self.check_402()

    def test_402_with_a_storage_style_body(self) -> None:
        self.body = {"statusCode": "402", "error": "Restricted", "message": _BODY["message"]}
        self.check_402()

    def test_402_while_saving_new_audio_keeps_it_embedded(self) -> None:
        self.client = self._restricted_storage()
        audio = b"RIFF" + hashlib.sha256(b"new").digest() * 2000
        ref, err = self.refs.store_audio(audio)
        self.assertIsNone(ref)
        self.assertTrue(err)
        extra = {"mt_tracks": {"Layer 2": {"__suite_b64__": base64.b64encode(audio).decode("ascii")}}}
        self.refs.persist_audio_refs(extra, {})
        self.assertEqual(base64.b64decode(extra["mt_tracks"]["Layer 2"]["__suite_b64__"]), audio)  # never dropped


# ---------------------------------------------------------------------------------------------------------- sign-in
class TestSignIn(unittest.TestCase):
    def setUp(self) -> None:
        import suite_auth
        from supabase_auth import SyncGoTrueClient

        self.suite_auth = suite_auth
        self.auth_calls = 0
        self.reply = lambda: httpx.Response(402, json=_BODY)

        def handler(_request: httpx.Request) -> httpx.Response:
            self.auth_calls += 1
            return self.reply()

        client = SyncGoTrueClient(url=f"{_URL}/auth/v1", headers={"apikey": "FAKE_TEST_KEY"}, auto_refresh_token=False,
                                  persist_session=False, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        self.session: dict = {suite_auth.AUTH_CLIENT_KEY: SimpleNamespace(auth=client)}
        self.user_rows = mock.Mock(return_value="suite-user-row-id")
        for p in (
            mock.patch.dict(os.environ, {"SUITE_PERSONAL_ACCOUNTS": json.dumps({_UID: "ariel"})}),
            mock.patch("suite_auth.is_auth_enabled", return_value=True),
            mock.patch("suite_storage_supabase.ensure_user_row", self.user_rows),
            mock.patch("suite_auth.enforce_workspace_ownership"),
            mock.patch("suite_auth_browser.save_browser_auth_tokens"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_sign_in_shows_a_plain_message_not_the_service_text(self) -> None:
        ok, msg = self.suite_auth.login_with_email(self.session, email="ariel@example.com", password="pw")
        self.assertFalse(ok)
        self.assertEqual(self.auth_calls, 1)
        self.assertNotIn("restricted", msg.lower())
        self.assertNotIn("402", msg)
        self.assertEqual(msg, getattr(self.suite_auth, "AUTH_SERVICE_UNAVAILABLE_MESSAGE", "<no plain message>"))
        self.assertFalse(self.suite_auth.is_authenticated(self.session))
        self.user_rows.assert_not_called()

    def test_replies_without_a_json_body_get_the_plain_message_too(self) -> None:
        for status in (402, 500):
            with self.subTest(status=status):
                self.reply = lambda status=status: httpx.Response(status, text="<html>unavailable</html>")
                ok, msg = self.suite_auth.login_with_email(self.session, email="ariel@example.com", password="pw")
                self.assertFalse(ok)
                self.assertNotIn("127.0.0.1", msg)
                self.assertEqual(msg, getattr(self.suite_auth, "AUTH_SERVICE_UNAVAILABLE_MESSAGE", "<none>"))

    def test_an_open_signed_in_tab_is_not_signed_out(self) -> None:
        s = self.suite_auth
        self.session.update({
            "_suite_auth_session": True, s.AUTH_USER_ID_KEY: _UID, s.AUTH_EXTERNAL_ID_KEY: "ariel",
            s.AUTH_TOKENS_KEY: {"access_token": "FAKE_a", "refresh_token": "FAKE_r"},
        })
        self.assertTrue(s.restore_auth_session(self.session))
        self.assertEqual(self.auth_calls, 0)
        self.assertTrue(s.is_authenticated(self.session))

    def test_402_classification(self) -> None:
        from supabase_auth.errors import AuthApiError

        check = getattr(self.suite_auth, "_auth_service_unavailable", None)
        self.assertIsNotNone(check, "no service-unavailable classification")
        self.assertTrue(check(AuthApiError("restricted", 402, None)))
        self.assertFalse(check(AuthApiError("Invalid login credentials", 400, "invalid_credentials")))


if __name__ == "__main__":
    unittest.main()
