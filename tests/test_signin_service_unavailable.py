"""Sign-in while the sign-in service is unavailable (hosted Dev outage, 2026-12-11).

Before: a sign-in attempt during the outage showed the raw library text ("Server error '521' ..."). Now a failure of the
service itself gets a plain message that says the details were not checked, while a wrong password, a rate limit and
every other rejection keep their existing messages. Nothing is stored for a failed attempt.

The real Supabase Auth client is used, with its HTTP transport replaced by a local function, so the library's own error
wrapping is what is tested. No network.
"""

from __future__ import annotations

import json
import os
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import httpx
from supabase_auth import SyncGoTrueClient

import suite_auth

_UID = "a0000000-0000-4000-8000-000000000002"
_URL = "http://127.0.0.1:9/auth/v1"


def _session_json() -> dict:
    return {
        "access_token": "FAKE_access_token",
        "token_type": "bearer",
        "expires_in": 3600,
        "expires_at": int(time.time()) + 3600,
        "refresh_token": "FAKE_refresh_token",
        "user": {
            "id": _UID,
            "aud": "authenticated",
            "role": "authenticated",
            "email": "ariel@example.com",
            "app_metadata": {"provider": "email"},
            "user_metadata": {},
            "created_at": "2026-12-01T00:00:00Z",
        },
    }


class _Service:
    """What the sign-in service does with the next request."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.mode == "ok":
            if json.loads(request.content or b"{}").get("password") != "right-password":
                return httpx.Response(400, json={"code": "invalid_credentials", "error_code": "invalid_credentials",
                                                 "msg": "Invalid login credentials"})
            return httpx.Response(200, json=_session_json())
        if self.mode == "521":  # Cloudflare: the origin is down
            return httpx.Response(521, text="<html>Web server is down</html>")
        if self.mode == "connect":
            raise httpx.ConnectError("[Errno 111] Connection refused", request=request)
        if self.mode == "timeout":
            raise httpx.ReadTimeout("The read operation timed out", request=request)
        if self.mode == "500":  # the sign-in service is up but its database is not
            return httpx.Response(500, json={"code": 500, "error_code": "unexpected_failure",
                                             "msg": "Database error querying schema"})
        if self.mode == "429":
            return httpx.Response(429, json={"code": 429, "error_code": "over_request_rate_limit",
                                             "msg": "Request rate limit reached"})
        raise AssertionError(self.mode)


class SignInCase(unittest.TestCase):
    def setUp(self) -> None:
        self.service = _Service()
        client = SyncGoTrueClient(url=_URL, headers={"apikey": "FAKE_TEST_KEY"}, auto_refresh_token=False,
                                  persist_session=False, http_client=httpx.Client(transport=httpx.MockTransport(self.service)))
        self.session: dict = {suite_auth.AUTH_CLIENT_KEY: SimpleNamespace(auth=client)}
        self.user_rows = mock.Mock(return_value="suite-user-row-id")
        for patcher in (
            mock.patch.dict(os.environ, {"SUITE_PERSONAL_ACCOUNTS": json.dumps({_UID: "ariel"})}),
            mock.patch("suite_auth.is_auth_enabled", return_value=True),
            mock.patch("suite_storage_supabase.ensure_user_row", self.user_rows),
            mock.patch("suite_auth.enforce_workspace_ownership"),
            mock.patch("suite_auth_browser.save_browser_auth_tokens"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def sign_in(self, password: str = "right-password") -> tuple[bool, str]:
        return suite_auth.login_with_email(self.session, email="ariel@example.com", password=password)

    def assert_not_signed_in(self) -> None:
        self.assertFalse(suite_auth.is_authenticated(self.session))
        self.assertNotIn(suite_auth.AUTH_TOKENS_KEY, self.session)
        self.assertNotIn(suite_auth.AUTH_USER_ID_KEY, self.session)
        self.user_rows.assert_not_called()  # nothing looked up or created for a failed attempt


class TestServiceUnavailable(SignInCase):
    def test_each_kind_of_service_failure_gets_the_plain_message(self) -> None:
        for mode in ("521", "connect", "timeout", "500"):
            with self.subTest(mode=mode):
                self.service.mode = mode
                ok, msg = self.sign_in()
                self.assertFalse(ok)
                self.assertEqual(msg, suite_auth.AUTH_SERVICE_UNAVAILABLE_MESSAGE)
                self.assert_not_signed_in()

    def test_the_message_reveals_nothing_internal_and_promises_nothing_unconfirmed(self) -> None:
        text = suite_auth.AUTH_SERVICE_UNAVAILABLE_MESSAGE
        for leak in ("521", "500", "Server error", "Supabase", "Cloudflare", "127.0.0.1", "auth/v1", "Traceback",
                     "Database error", "Errno"):
            self.assertNotIn(leak, text)
        for promise in ("is safe", "all your work", "nothing was lost", "everything is saved", "not affected"):
            self.assertNotIn(promise, text.lower())
        self.assertIn("could not be checked", text)  # it says the details were not judged wrong
        self.assertIn("already saved", text)  # confirmed saved work ...
        self.assertIn("had not finished saving", text)  # ... is distinguished from pending changes

    def test_sign_in_works_once_the_service_is_back(self) -> None:
        self.service.mode = "521"
        self.assertFalse(self.sign_in()[0])
        self.service.mode = "ok"
        ok, msg = self.sign_in()
        self.assertTrue(ok, msg)
        self.assertTrue(suite_auth.is_authenticated(self.session))
        self.assertEqual(self.session[suite_auth.AUTH_USER_ID_KEY], _UID)
        self.assertEqual(self.session[suite_auth.AUTH_EXTERNAL_ID_KEY], "ariel")  # the account's own workspace
        self.user_rows.assert_called_once()


class TestRejectionsKeepTheirMessages(SignInCase):
    def test_a_wrong_password_is_still_reported_as_a_wrong_password(self) -> None:
        ok, msg = self.sign_in(password="wrong-password")
        self.assertFalse(ok)
        self.assertEqual(msg, "Invalid login credentials")
        self.assertNotEqual(msg, suite_auth.AUTH_SERVICE_UNAVAILABLE_MESSAGE)
        self.assert_not_signed_in()

    def test_a_rate_limit_is_not_reported_as_an_outage(self) -> None:
        self.service.mode = "429"
        ok, msg = self.sign_in()
        self.assertFalse(ok)
        self.assertEqual(msg, "Request rate limit reached")
        self.assert_not_signed_in()

    def test_a_wrong_password_after_the_outage_is_still_rejected(self) -> None:
        self.service.mode = "connect"
        self.assertEqual(self.sign_in(password="wrong-password")[1], suite_auth.AUTH_SERVICE_UNAVAILABLE_MESSAGE)
        self.service.mode = "ok"
        self.assertEqual(self.sign_in(password="wrong-password"), (False, "Invalid login credentials"))
        self.assert_not_signed_in()


class TestClassification(unittest.TestCase):
    def test_only_service_side_failures_count(self) -> None:
        from supabase_auth.errors import AuthApiError, AuthRetryableError

        req = httpx.Request("POST", _URL + "/token")
        self.assertTrue(suite_auth._auth_service_unavailable(AuthRetryableError("Server error '521'", 521)))
        self.assertTrue(suite_auth._auth_service_unavailable(httpx.ConnectTimeout("t", request=req)))
        self.assertTrue(suite_auth._auth_service_unavailable(AuthApiError("Database error", 503, None)))
        for exc in (AuthApiError("Invalid login credentials", 400, "invalid_credentials"),
                    AuthApiError("Email not confirmed", 400, "email_not_confirmed"),
                    AuthApiError("Weak", 422, None), AuthApiError("Rate", 429, None),
                    RuntimeError("Supabase Auth key missing"), ValueError("x")):
            self.assertFalse(suite_auth._auth_service_unavailable(exc), exc)


if __name__ == "__main__":
    unittest.main()
