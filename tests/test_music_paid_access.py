"""Offline payment provenance regressions: no Stripe/Supabase requests."""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta

import pytest

from monetization_billing import BillingError, BillingUnavailable, CustomerRecord, InMemoryBillingStore, WebhookProcessor, derive_entitlement
from monetization_entitlements import Plan, SubscriptionStatus
from monetization_service import StripeHttpGateway
from tests.test_monetization_m2 import FakeStripe, _config, _event, _subscription, _paid_invoice
from tests.test_monetization_phase2 import runtime, deliver


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Offline regression attempted network access')
    monkeypatch.setattr('requests.sessions.Session.request', forbidden)


def test_mapped_active_manual_invoice_unpaid_is_free():
    store = InMemoryBillingStore()
    store.upsert_customer(CustomerRecord('user-1', 'cus_1'))
    stripe = FakeStripe()
    sub = _subscription(status='active')
    sub.update(collection_method='send_invoice', latest_invoice='in_unpaid',
               metadata={'app': 'music', 'app_user_id': 'user-1'})
    stripe.subscriptions['sub_1'] = sub
    stripe.retrieve_invoice = lambda _: {
        'id': 'in_unpaid', 'object': 'invoice', 'livemode': False,
        'customer': 'cus_1', 'status': 'open', 'amount_due': 1499,
        'amount_paid': 0, 'amount_remaining': 1499,
        'parent': {'subscription_details': {'subscription': 'sub_1'}},
    }
    assert WebhookProcessor(_config(), store, stripe).process(
        _event(sub, event_id='evt_unpaid_manual', created=100)) == 'processed'
    entitlement = store.entitlement_for_user('user-1')
    assert entitlement.plan is Plan.FREE
    assert store.entitlement_for_user('user-2') is None


@pytest.mark.parametrize('method', ['send_invoice', 'charge_automatically'])
@pytest.mark.parametrize('cancel_at_end', [False, True])
def test_verified_paid_current_term_preserves_pro(runtime, method, cancel_at_end):
    store, stripe, _, _ = runtime
    stripe.subscriptions['sub_1'].update(collection_method=method, cancel_at_period_end=cancel_at_end)
    deliver(runtime)
    entitlement = store.entitlement_for_user('user-1')
    assert entitlement.plan is Plan.PRO
    assert entitlement.status is (SubscriptionStatus.CANCELED_PERIOD_END if cancel_at_end else SubscriptionStatus.ACTIVE)
    assert store.entitlement_for_user('user-2') is None


@pytest.mark.parametrize('mutation', [
    'open', 'draft', 'void', 'no_invoice', 'zero_invoice', 'remaining', 'out_of_band',
    'old_period', 'wrong_price', 'wrong_line_subscription', 'proration', 'free_line',
    'no_payment', 'unexpanded_payment', 'payment_unpaid', 'intent_unpaid',
    'intent_wrong_owner', 'intent_live', 'intent_wrong_currency', 'underpaid',
    'payment_wrong_invoice', 'payment_live', 'duplicate_intent',
])
def test_unpaid_policy_exclusions_are_free_and_incomplete_evidence_retries(runtime, mutation):
    store, stripe, _, _ = runtime
    sub = stripe.subscriptions['sub_1']
    invoice = deepcopy(_paid_invoice(sub))
    line = invoice['lines']['data'][0]
    payment = invoice['payments']['data'][0]
    intent = payment['payment']['payment_intent']
    if mutation in ['open', 'draft', 'void']: invoice['status'] = mutation
    elif mutation == 'no_invoice': sub['latest_invoice'] = None
    elif mutation == 'zero_invoice': invoice.update(amount_due=0, amount_paid=0)
    elif mutation == 'remaining': invoice['amount_remaining'] = 1
    elif mutation == 'out_of_band': invoice['paid_out_of_band'] = True
    elif mutation == 'old_period': line['period']['end'] -= 86400
    elif mutation == 'wrong_price': line['price'] = {'id': 'price_other'}
    elif mutation == 'wrong_line_subscription': line['subscription'] = 'sub_other'
    elif mutation == 'proration': line['proration'] = True
    elif mutation == 'free_line': line['amount'] = 0
    elif mutation == 'no_payment': invoice['payments']['data'] = []
    elif mutation == 'unexpanded_payment': payment['payment']['payment_intent'] = 'pi_synthetic'
    elif mutation == 'payment_unpaid': payment['status'] = 'open'
    elif mutation == 'intent_unpaid': intent['status'] = 'requires_payment_method'
    elif mutation == 'intent_wrong_owner': intent['customer'] = 'cus_other'
    elif mutation == 'intent_live': intent['livemode'] = True
    elif mutation == 'intent_wrong_currency': intent['currency'] = 'eur'
    elif mutation == 'underpaid': intent['amount_received'] = 1498
    elif mutation == 'payment_wrong_invoice': payment['invoice'] = 'in_other'
    elif mutation == 'payment_live': payment['livemode'] = True
    elif mutation == 'duplicate_intent':
        payment['amount_paid'] = 800
        intent['amount_received'] = 800
        invoice['payments']['data'].append(deepcopy(payment))
    sub['cancel_at_period_end'] = True  # scheduled cancellation cannot bypass payment gate
    stripe.retrieve_invoice = lambda _: invoice
    if mutation in {'open', 'draft', 'void', 'zero_invoice', 'out_of_band'}:
        assert deliver(runtime) == 'processed'
        assert store.entitlement_for_user('user-1').plan is Plan.FREE
    else:
        with pytest.raises((BillingUnavailable, BillingError)):
            deliver(runtime)
        assert store.entitlement_for_user('user-1') is None
        assert not store.subscriptions and not store.projections
        assert store.events['evt_1']['state'] == 'failed'
        assert store.events['evt_1']['token'] == ''
    assert store.entitlement_for_user('user-2') is None


@pytest.mark.parametrize('field,value', [('id','in_other'), ('customer','cus_other'), ('livemode',True)])
def test_invoice_identity_conflict_fails_without_grant(runtime, field, value):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    invoice[field] = value
    stripe.retrieve_invoice = lambda _: invoice
    with pytest.raises(BillingError, match='Invoice identity'):
        deliver(runtime)
    assert store.entitlement_for_user('user-1') is None
    assert store.events['evt_1']['state'] == 'failed'


@pytest.mark.parametrize('part', ['lines','payments'])
def test_truncated_evidence_retries_without_pro(runtime, part):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    invoice[part]['has_more'] = True
    stripe.retrieve_invoice = lambda _: invoice
    with pytest.raises(BillingUnavailable, match='pagination'):
        deliver(runtime)
    assert store.entitlement_for_user('user-1') is None


def test_valid_trial_is_bounded_by_trial_end_without_invoice(runtime):
    store, stripe, _, clock = runtime
    sub = stripe.subscriptions['sub_1']
    end = clock.instant + timedelta(days=7)
    sub.update(status='trialing', trial_end=int(end.timestamp()), latest_invoice=None)
    stripe.retrieve_invoice = lambda _: pytest.fail('trial fetched invoice')
    deliver(runtime)
    entitlement = store.entitlement_for_user('user-1')
    assert entitlement.plan is Plan.PRO and entitlement.status is SubscriptionStatus.TRIALING
    assert entitlement.current_period_end == end


@pytest.mark.parametrize('trial_end', [None, 0, 1])
def test_missing_or_expired_trial_does_not_use_active_period(runtime, trial_end):
    store, stripe, _, _ = runtime
    stripe.subscriptions['sub_1'].update(status='trialing', trial_end=trial_end)
    deliver(runtime)
    assert store.entitlement_for_user('user-1').plan is Plan.FREE


def test_forged_paid_webhook_cannot_override_fresh_unpaid_invoice(runtime):
    store, stripe, _, _ = runtime
    sub = stripe.subscriptions['sub_1']
    invoice = _paid_invoice(sub)
    invoice.update(status='open', amount_paid=0, amount_remaining=1499)
    stripe.retrieve_invoice = lambda _: invoice
    deliver(runtime, kind='invoice.paid', payload={
        'customer':'cus_1', 'subscription':'sub_1', 'status':'paid', 'amount_paid':1499})
    assert store.entitlement_for_user('user-1').plan is Plan.FREE
    invoice.update(status='paid', amount_paid=1499, amount_remaining=0)
    deliver(runtime, 'evt_recovery', kind='invoice.paid', payload={'customer':'cus_1','subscription':'sub_1'})
    assert store.entitlement_for_user('user-1').plan is Plan.PRO
    sub['status'] = 'canceled'
    deliver(runtime, 'evt_cancel', kind='customer.subscription.deleted')
    assert store.entitlement_for_user('user-1').plan is Plan.FREE


def test_direct_active_derivation_defaults_to_unverified(runtime):
    _, stripe, processor, _ = runtime
    record = processor._record(stripe.subscriptions['sub_1'], event_id='evt_direct', created=1)
    record = replace(record, payment_verified=False)
    assert derive_entitlement(record, known_price_ids=_config().known_price_ids).plan is Plan.FREE


def test_modern_invoice_line_price_and_subscription_shape(runtime):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    line = invoice['lines']['data'][0]
    line['pricing'] = {'price_details': {'price': line.pop('price')['id']}}
    line['parent'] = {'subscription_item_details': {'subscription': line.pop('subscription'), 'proration': False}}
    stripe.retrieve_invoice = lambda _: invoice
    deliver(runtime)
    assert store.entitlement_for_user('user-1').plan is Plan.PRO


def test_renewal_cannot_reuse_last_terms_paid_invoice(runtime):
    store, stripe, _, _ = runtime
    sub = stripe.subscriptions['sub_1']
    old_invoice = _paid_invoice(sub)
    deliver(runtime)
    sub['current_period_end'] += 30 * 86400
    stripe.retrieve_invoice = lambda _: old_invoice
    prior = store.entitlement_for_user('user-1')
    with pytest.raises(BillingUnavailable):
        deliver(runtime, 'evt_unpaid_new_term')
    assert store.entitlement_for_user('user-1') == prior
    assert store.events['evt_unpaid_new_term']['state'] == 'failed'
    stripe.retrieve_invoice = lambda _: _paid_invoice(sub)
    deliver(runtime, 'evt_paid_new_term')
    assert store.entitlement_for_user('user-1').plan is Plan.PRO


def test_invoice_fetch_failure_releases_lease_and_can_retry(runtime):
    store, stripe, _, _ = runtime
    def unavailable(_): raise BillingUnavailable('synthetic provider outage')
    stripe.retrieve_invoice = unavailable
    with pytest.raises(BillingUnavailable): deliver(runtime)
    assert store.entitlement_for_user('user-1') is None
    stripe.retrieve_invoice = lambda _: _paid_invoice(stripe.subscriptions['sub_1'])
    assert deliver(runtime) == 'processed'
    assert store.entitlement_for_user('user-1').plan is Plan.PRO


def test_gateway_fetches_fresh_invoice_and_expanded_payments(monkeypatch):
    calls=[]
    gateway=StripeHttpGateway('sk_test_synthetic')
    def request(method,path,**kwargs):
        calls.append((method,path,kwargs))
        return {'id':'in_fixture','status':'paid'} if path.startswith('invoices/') else {'data':[],'has_more':False}
    monkeypatch.setattr(gateway,'_request',request)
    gateway.retrieve_invoice('in_fixture')
    assert calls == [('GET','invoices/in_fixture',{'data': {'expand[]': ['amount_paid_off_stripe']}}),('GET','invoice_payments',{
        'data':{'invoice':'in_fixture','limit':100,'expand[]':['data.payment.payment_intent']}})]


@pytest.mark.parametrize('boundary,value', [
    ('start', None), ('end', None), ('start', 0), ('end', -1),
    ('start', True), ('end', False), ('start', '1790000000'),
    ('end', 1900000000.5), ('start', 10**100), ('end', 10**100),
])
def test_invalid_invoice_period_timestamps_retry(runtime, boundary, value):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    invoice['lines']['data'][0]['period'][boundary] = value
    stripe.retrieve_invoice = lambda _: invoice
    with pytest.raises(BillingUnavailable): deliver(runtime)
    assert not store.subscriptions and not store.entitlements
    assert store.events['evt_1']['state'] == 'failed'


@pytest.mark.parametrize('mutation', [
    'missing_start', 'missing_end', 'reversed', 'zero_duration', 'later_start',
    'earlier_start', 'later_end', 'earlier_end', 'future_line',
    'future_subscription', 'missing_item_start', 'missing_item_end',
    'invalid_subscription_start', 'invalid_subscription_end', 'reversed_subscription',
    'duplicate_item', 'duplicate_line', 'split_prorations',
])
def test_period_must_exactly_match_one_current_subscription_item(runtime, mutation):
    store, stripe, _, clock = runtime
    sub = stripe.subscriptions['sub_1']
    invoice = _paid_invoice(sub)
    line = invoice['lines']['data'][0]
    period = line['period']
    if mutation == 'missing_start': period.pop('start')
    elif mutation == 'missing_end': period.pop('end')
    elif mutation == 'reversed': period['start'] = period['end'] + 86400
    elif mutation == 'zero_duration': period['start'] = period['end']
    elif mutation == 'later_start': period['start'] += 86400
    elif mutation == 'earlier_start': period['start'] -= 86400
    elif mutation == 'later_end': period['end'] += 86400
    elif mutation == 'earlier_end': period['end'] -= 86400
    elif mutation == 'future_line': period['start'] = int((clock.instant + timedelta(days=1)).timestamp())
    elif mutation == 'future_subscription':
        sub['current_period_start'] = period['start'] = int((clock.instant + timedelta(days=1)).timestamp())
    elif mutation == 'missing_item_start':
        sub['items']['data'][0]['current_period_end'] = sub['current_period_end']
    elif mutation == 'missing_item_end':
        sub['items']['data'][0]['current_period_start'] = sub['current_period_start']
    elif mutation == 'invalid_subscription_start': sub['current_period_start'] = True
    elif mutation == 'invalid_subscription_end': sub['current_period_end'] = '1900000000'
    elif mutation == 'reversed_subscription': sub['current_period_start'] = sub['current_period_end'] + 1
    elif mutation == 'duplicate_item': sub['items']['data'].append(deepcopy(sub['items']['data'][0]))
    elif mutation == 'duplicate_line': invoice['lines']['data'].append(deepcopy(line))
    elif mutation == 'split_prorations':
        line['proration'] = True
        other = deepcopy(line)
        line['period']['end'] -= 86400
        other['period']['start'] = line['period']['end']
        invoice['lines']['data'].append(other)
    stripe.retrieve_invoice = lambda _: invoice
    with pytest.raises(BillingUnavailable): deliver(runtime)
    assert not store.subscriptions and not store.entitlements
    assert store.events['evt_1']['state'] == 'failed'


def test_modern_item_boundaries_override_top_level_and_ignore_unrelated_lines(runtime):
    store, stripe, _, clock = runtime
    sub = stripe.subscriptions['sub_1']
    item = sub['items']['data'][0]
    item.update(current_period_start=int(clock.instant.timestamp()),
                current_period_end=int((clock.instant + timedelta(days=30)).timestamp()))
    invoice = _paid_invoice(sub)
    unrelated = deepcopy(invoice['lines']['data'][0])
    unrelated.update(price={'id':'price_other'}, subscription='sub_other', period={})
    proration = deepcopy(invoice['lines']['data'][0])
    proration.update(proration=True, period={})
    invoice['lines']['data'] = [unrelated, proration, invoice['lines']['data'][0]]
    stripe.retrieve_invoice = lambda _: invoice
    assert deliver(runtime) == 'processed'
    assert store.entitlement_for_user('user-1').plan is Plan.PRO
    assert store.entitlement_for_user('user-1').current_period_end.timestamp() == item['current_period_end']


@pytest.mark.parametrize('mutation', [
    'missing_payments', 'missing_lines', 'missing_off_stripe', 'unknown_status',
    'missing_type', 'empty_payments', 'missing_paid', 'unknown_payment_status',
    'unknown_funding', 'missing_intent_status', 'missing_received',
])
def test_missing_or_incomplete_paid_evidence_remains_retryable(runtime, mutation):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    payment = invoice['payments']['data'][0]
    intent = payment['payment']['payment_intent']
    if mutation == 'missing_payments': invoice.pop('payments')
    elif mutation == 'missing_lines': invoice.pop('lines')
    elif mutation == 'missing_off_stripe': invoice.pop('amount_paid_off_stripe')
    elif mutation == 'unknown_status': invoice['status'] = None
    elif mutation == 'missing_type': payment['payment'].pop('type')
    elif mutation == 'empty_payments': invoice['payments']['data'] = []
    elif mutation == 'missing_paid': invoice.pop('amount_paid')
    elif mutation == 'unknown_payment_status': payment['status'] = None
    elif mutation == 'unknown_funding': payment['payment']['type'] = 'new_unreviewed_method'
    elif mutation == 'missing_intent_status': intent.pop('status')
    elif mutation == 'missing_received': intent.pop('amount_received')
    stripe.retrieve_invoice = lambda _: invoice
    with pytest.raises(BillingUnavailable): deliver(runtime)
    assert not store.subscriptions and not store.entitlements
    assert store.events['evt_1']['state'] == 'failed'
    assert store.events['evt_1']['token'] == ''


@pytest.mark.parametrize('settlement', ['off_stripe', 'credit_only', 'payment_record', 'charge', 'partial_open'])
def test_confirmed_unpaid_or_excluded_settlement_is_free(runtime, settlement):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    if settlement == 'off_stripe': invoice['amount_paid_off_stripe'] = 1499
    elif settlement == 'credit_only': invoice.update(amount_due=0, amount_paid=0)
    elif settlement in {'payment_record', 'charge'}:
        invoice['payments']['data'][0]['payment'] = {'type': settlement, settlement: 'synthetic'}
    elif settlement == 'partial_open': invoice.update(status='open', amount_paid=800, amount_remaining=699)
    stripe.retrieve_invoice = lambda _: invoice
    assert deliver(runtime) == 'processed'
    assert store.entitlement_for_user('user-1').plan is Plan.FREE


def test_unexpanded_intent_http_503_then_same_event_recovers_and_deduplicates(runtime, monkeypatch):
    import hashlib
    import hmac
    import json
    import time
    from starlette.testclient import TestClient
    from monetization_service import app
    store, stripe, _, _ = runtime
    config = _config()
    monkeypatch.setattr('monetization_service._dependencies', lambda: (config, store, stripe))
    event = _event(stripe.subscriptions['sub_1'], event_id='evt_expansion_retry', created=100)
    raw = json.dumps(event).encode()
    stamp = str(int(time.time()))
    digest = hmac.new(config.stripe_webhook_secret.encode(), stamp.encode()+b'.'+raw, hashlib.sha256).hexdigest()
    headers = {'stripe-signature': f't={stamp},v1={digest}'}
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    funding = invoice['payments']['data'][0]['payment']
    intent = funding['payment_intent']
    funding['payment_intent'] = intent['id']
    stripe.retrieve_invoice = lambda _: invoice
    customers_before = deepcopy(store.customers_by_user)
    with TestClient(app) as client:
        response = client.post('/billing/webhooks/stripe', content=raw, headers=headers)
        assert response.status_code == 503
        assert 'received' not in response.json()
        assert store.events[event['id']]['state'] == 'failed'
        assert not store.subscriptions and not store.entitlements and not store.projections
        funding['payment_intent'] = intent
        response = client.post('/billing/webhooks/stripe', content=raw, headers=headers)
        assert response.status_code == 200 and response.json()['result'] == 'processed'
        snapshot = deepcopy((store.subscriptions, store.entitlements, store.events, store.projections))
        stripe.retrieve_subscription = lambda _: pytest.fail('duplicate fetched provider')
        response = client.post('/billing/webhooks/stripe', content=raw, headers=headers)
        assert response.status_code == 200 and response.json()['result'] == 'duplicate'
        assert (store.subscriptions, store.entitlements, store.events, store.projections) == snapshot
    assert store.customers_by_user == customers_before
    assert len(store.events) == len(store.subscriptions) == len(store.entitlements) == 1
    assert store.entitlement_for_user('user-2') is None


def test_stale_renewal_evidence_cannot_extend_old_access_then_recovers(runtime):
    store, stripe, _, clock = runtime
    sub = stripe.subscriptions['sub_1']
    sub.update(current_period_start=int(clock.instant.timestamp()),
               current_period_end=int((clock.instant + timedelta(days=30)).timestamp()))
    old_invoice = _paid_invoice(sub)
    deliver(runtime)
    prior = deepcopy(store.entitlement_for_user('user-1'))
    clock.instant += timedelta(days=30, seconds=1)
    sub.update(current_period_start=sub['current_period_end'], current_period_end=sub['current_period_end']+30*86400)
    stripe.retrieve_invoice = lambda _: old_invoice
    with pytest.raises(BillingUnavailable): deliver(runtime, 'evt_new_term')
    assert store.entitlements['user-1'] == prior
    assert store.entitlement_for_user('user-1').plan is Plan.FREE
    stripe.retrieve_invoice = lambda _: _paid_invoice(sub)
    assert deliver(runtime, 'evt_new_term') == 'processed'
    assert store.entitlement_for_user('user-1').plan is Plan.PRO
    sub['status'] = 'canceled'
    assert deliver(runtime, 'evt_cancel_new', kind='customer.subscription.deleted') == 'processed'
    old_payload = dict(sub, status='active')
    assert deliver(runtime, 'evt_old_paid', created=1, payload=old_payload) == 'processed'
    assert store.entitlement_for_user('user-1').plan is Plan.FREE


@pytest.mark.parametrize('trial_end', [True, '1900000000', 1900000000.5, 10**100])
def test_invalid_trial_timestamps_cannot_grant(runtime, trial_end):
    store, stripe, _, _ = runtime
    stripe.subscriptions['sub_1'].update(status='trialing', trial_end=trial_end)
    deliver(runtime)
    assert store.entitlement_for_user('user-1').plan is Plan.FREE


def test_gateway_pins_version_and_expands_off_stripe_and_invoice_payment(monkeypatch):
    from monetization_service import STRIPE_API_VERSION
    calls = []
    class Response:
        status_code = 200
        def __init__(self, value): self.value = value
        def json(self): return self.value
    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return Response({'id':'in_fixture','status':'paid','amount_paid_off_stripe':0}
                        if '/invoices/' in url else {'data':[],'has_more':False})
    monkeypatch.setattr('monetization_service.requests.request', request)
    StripeHttpGateway('sk_test_synthetic').retrieve_invoice('in_fixture')
    assert STRIPE_API_VERSION == '2026-10-28.endive'
    assert all(call[2]['headers']['Stripe-Version'] == STRIPE_API_VERSION for call in calls)
    assert calls[0][2]['params'] == {'expand[]':['amount_paid_off_stripe']}
    assert calls[1][2]['params'] == {'invoice':'in_fixture','limit':100,'expand[]':['data.payment.payment_intent']}
    assert all(call[0]=='GET' and call[2]['allow_redirects'] is False for call in calls)



def test_two_recognized_subscription_items_require_explicit_reconciliation(runtime):
    store, stripe, _, _ = runtime
    stripe.subscriptions['sub_1']['items']['data'].append({'price': {'id':'price_pro_annual'}})
    with pytest.raises(BillingUnavailable, match='ambiguous'): deliver(runtime)
    assert not store.entitlements


def test_fresh_unpaid_payment_failure_and_old_paid_event_do_not_restore_pro(runtime):
    store, stripe, _, _ = runtime
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    stripe.retrieve_invoice = lambda _: invoice
    deliver(runtime)
    assert store.entitlement_for_user('user-1').plan is Plan.PRO
    invoice.update(status='open', amount_paid=800, amount_remaining=699)
    payload = {'customer':'cus_1', 'subscription':'sub_1', 'status':'paid'}
    deliver(runtime, 'evt_failure', kind='invoice.payment_failed', payload=payload)
    assert store.entitlement_for_user('user-1').plan is Plan.FREE
    deliver(runtime, 'evt_old_payment', kind='invoice.paid', created=1, payload=payload)
    assert store.entitlement_for_user('user-1').plan is Plan.FREE
    invoice.update(status='paid', amount_paid=1499, amount_remaining=0)
    deliver(runtime, 'evt_recovered', kind='invoice.paid', payload=payload)
    assert store.entitlement_for_user('user-1').plan is Plan.PRO


def test_failed_a_reconciliation_preserves_unrelated_historical_rows(runtime):
    store, stripe, _, _ = runtime
    other = _subscription(status='active', user_id='historical-user')
    other.update(id='sub_history', customer='cus_history', latest_invoice='in_history')
    store.upsert_customer(CustomerRecord('historical-user', 'cus_history'))
    stripe.subscriptions['sub_history'] = other
    deliver(runtime, 'evt_history', payload=other)
    before = deepcopy((store.customers_by_user, store.subscriptions['sub_history'],
                       store.entitlements['historical-user'], store.events['evt_history']))
    invoice = _paid_invoice(stripe.subscriptions['sub_1'])
    invoice['payments']['data'][0]['payment']['payment_intent'] = 'pi_synthetic'
    stripe.retrieve_invoice = lambda _: invoice
    with pytest.raises(BillingUnavailable): deliver(runtime)
    assert before == (store.customers_by_user, store.subscriptions['sub_history'],
                      store.entitlements['historical-user'], store.events['evt_history'])
    assert store.entitlement_for_user('user-2') is None
