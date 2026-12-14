"""Synthetic, offline webhook-first rollout regression tests."""
from dataclasses import replace
import pytest
from monetization_billing import (CheckoutService, BillingUnavailable, CustomerRecord,
    InMemoryBillingStore, VerifiedUser, WebhookProcessor, SUPPORTED_WEBHOOK_EVENTS)
from monetization_config import BillingConfig
from tests.test_monetization_m2 import _config, _event, _subscription, FakeStripe

@pytest.mark.parametrize("flag", [None, "", "false", "TRUE", "1", "true"])
def test_staging_sessions_require_exact_opt_in(flag):
    # Exercise environment parsing separately from the synthetic config fixture.
    env = {} if flag is None else {"MUSIC_BILLING_STAGING_SESSIONS_ENABLED": flag}
    parsed = BillingConfig.from_environ(env)
    config = replace(_config(), staging_allowed_users={"a@example.invalid": "user-1"},
                     staging_sessions_enabled=parsed.staging_sessions_enabled)
    assert config.webhook_enabled
    assert config.checkout_enabled is (flag == "true")

@pytest.mark.parametrize("operation", ["checkout", "portal"])
def test_webhook_ready_configuration_cannot_open_sessions(operation):
    config = replace(_config(), staging_allowed_users={"a@example.invalid": "user-1"})
    class NoProviderCalls:
        def __getattr__(self, name):
            pytest.fail("Disabled sessions touched provider: " + name)
    service = CheckoutService(config, InMemoryBillingStore(), NoProviderCalls())
    user = VerifiedUser("user-1", "a@example.invalid")
    with pytest.raises(BillingUnavailable):
        service.create(user, interval="monthly") if operation == "checkout" else service.portal(user)

@pytest.mark.parametrize("event_type", sorted(SUPPORTED_WEBHOOK_EVENTS))
@pytest.mark.parametrize("status,expected", [("active", "pro"), ("past_due", "free"), ("canceled", "free")])
def test_supported_events_reconcile_current_state_and_deduplicate(event_type, status, expected):
    config = replace(_config(), staging_allowed_users={"a@example.invalid": "user-1"})
    store, stripe = InMemoryBillingStore(), FakeStripe()
    store.upsert_customer(CustomerRecord("user-1", "cus_1"))
    stripe.subscriptions["sub_1"] = _subscription(status=status)
    obj = _subscription(status="active")
    if not event_type.startswith("customer.subscription."):
        obj = {"id": "in_fixture" if event_type.startswith("invoice.") else "cs_fixture",
               "customer": "cus_1", "parent": {"subscription_details": {"subscription": "sub_1"}}}
    event = _event(obj, event_id="evt_fixture", created=100)
    event["type"] = event_type
    processor = WebhookProcessor(config, store, stripe)
    assert processor.process(event) == "processed"
    assert store.entitlement_for_user("user-1").plan.value == expected
    assert processor.process(event) == "duplicate"
