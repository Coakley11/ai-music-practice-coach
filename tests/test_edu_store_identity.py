"""Identity resolution: claims must come from a verified session, never from page input.

These cover the impersonation path the owner asked about. They need no database: the point is that
a request to act as another account is refused before any connection is opened.
"""

from __future__ import annotations

import pytest

import edu_store

VERIFIED = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(edu_store, "verified_auth_user_id", lambda: VERIFIED)
    monkeypatch.setattr(edu_store, "dev_identity_allowed", lambda: False)


@pytest.fixture
def signed_out(monkeypatch):
    monkeypatch.setattr(edu_store, "verified_auth_user_id", lambda: "")
    monkeypatch.setattr(edu_store, "dev_identity_allowed", lambda: False)


@pytest.fixture
def signed_out_dev(monkeypatch):
    monkeypatch.setattr(edu_store, "verified_auth_user_id", lambda: "")
    monkeypatch.setattr(edu_store, "dev_identity_allowed", lambda: True)


def test_no_request_uses_the_verified_session(signed_in):
    assert edu_store.resolve_identity() == VERIFIED


def test_a_matching_request_is_allowed(signed_in):
    assert edu_store.resolve_identity(VERIFIED) == VERIFIED


def test_a_matching_request_in_any_case_is_allowed(signed_in):
    assert edu_store.resolve_identity(VERIFIED.upper()) == VERIFIED


def test_requesting_another_account_is_refused(signed_in):
    """The impersonation path. A page asking to be someone else is refused outright."""
    with pytest.raises(edu_store.EduStoreError) as err:
        edu_store.resolve_identity(OTHER)
    assert "verified session" in str(err.value).lower()


def test_a_page_supplied_id_without_a_session_is_refused(signed_out):
    with pytest.raises(edu_store.EduStoreError):
        edu_store.resolve_identity(OTHER)


def test_no_session_and_no_request_is_refused(signed_out):
    with pytest.raises(edu_store.EduStoreError):
        edu_store.resolve_identity()


def test_dev_identity_allows_a_fictional_account_only_when_opted_in(signed_out_dev):
    assert edu_store.resolve_identity(OTHER) == OTHER


def test_dev_identity_still_refuses_an_empty_request(signed_out_dev):
    with pytest.raises(edu_store.EduStoreError):
        edu_store.resolve_identity("")


def test_dev_identity_cannot_override_a_real_session(monkeypatch):
    """Even with the dev flag on, a verified session wins and impersonation stays closed."""
    monkeypatch.setattr(edu_store, "verified_auth_user_id", lambda: VERIFIED)
    monkeypatch.setattr(edu_store, "dev_identity_allowed", lambda: True)
    with pytest.raises(edu_store.EduStoreError):
        edu_store.resolve_identity(OTHER)


@pytest.mark.parametrize("junk", ["", "daniel", "not-a-uuid", "'; drop table edu_member;--", None])
def test_malformed_ids_never_resolve(signed_out_dev, junk):
    with pytest.raises(edu_store.EduStoreError):
        edu_store.resolve_identity(junk)


def test_dev_identity_is_off_when_real_auth_is_on(monkeypatch):
    """The fictional-account switch must be unreachable on a deployment with sign-in enabled."""
    monkeypatch.setenv("EDU_DEV_IDENTITY", "1")
    monkeypatch.setattr(edu_store, "_real_auth_enabled", lambda: True)
    assert edu_store.dev_identity_allowed() is False


def test_dev_identity_needs_the_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("EDU_DEV_IDENTITY", raising=False)
    monkeypatch.setattr(edu_store, "_real_auth_enabled", lambda: False)
    assert edu_store.dev_identity_allowed() is False


def test_feature_is_off_unless_switched_on(monkeypatch):
    monkeypatch.delenv("EDU_FEATURE_ENABLED", raising=False)
    assert edu_store.feature_enabled() is False
    monkeypatch.setenv("EDU_FEATURE_ENABLED", "true")
    assert edu_store.feature_enabled() is True


def test_an_unsafe_connection_role_is_refused():
    """A SUPERUSER or BYPASSRLS login would read through every policy, so the store refuses it."""

    class Cur:
        def __init__(self, row):
            self.row = row

        def execute(self, *_a, **_k):
            return None

        def fetchone(self):
            return self.row

    edu_store._ROLE_CHECKED.clear()
    with pytest.raises(edu_store.EduStoreError) as err:
        edu_store._assert_connection_role_is_safe(
            Cur({"rolsuper": True, "rolbypassrls": False, "who": "postgres"})
        )
    assert "row-level security would not apply" in str(err.value)

    edu_store._ROLE_CHECKED.clear()
    with pytest.raises(edu_store.EduStoreError):
        edu_store._assert_connection_role_is_safe(
            Cur({"rolsuper": False, "rolbypassrls": True, "who": "service_role"})
        )

    edu_store._ROLE_CHECKED.clear()
    edu_store._assert_connection_role_is_safe(
        Cur({"rolsuper": False, "rolbypassrls": False, "who": "edu_app"})
    )
    assert edu_store._ROLE_CHECKED.get("ok") is True
