"""Offline public staging boundaries: real routes, fake provider; no external writes."""
from dataclasses import replace
import hashlib
import hmac
import json
import time

import pytest
import requests
from starlette.testclient import TestClient

from music_billing_staging_security import (
    ALLOWLIST_ENV, ACTION_LIMIT, FRONTEND_LIMIT, ORIGIN, AccessDenied,
    WindowLimit, parse_allowed_users, token_subject,
)
from music_billing_staging_middleware import StagingBoundary
from monetization_billing import CustomerRecord, InMemoryBillingStore
from monetization_service import app
from monetization_staging_config import validate_staging_environment
from staging.music_billing import frontend as f
from tests.test_music_billing_staging_frontend import UID, OTHER, EMAIL, access, settings, token
from tests.test_music_staging import env
from tests.test_monetization_m2 import FakeStripe, _config, _event, _subscription

THIRD = '33333333-3333-4333-8333-333333333333'


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    import os
    for name in list(os.environ):
        if name.startswith(('MUSIC_', 'STRIPE_', 'SUITE_', 'SUPABASE_')):
            monkeypatch.delenv(name)
    for name,value in env().items():
        monkeypatch.setenv(name,value)
    ACTION_LIMIT.buckets.clear()
    FRONTEND_LIMIT.buckets.clear()
    def forbidden(*args, **kwargs):
        pytest.fail('Unexpected external request')
    monkeypatch.setattr(requests.sessions.Session,'request',forbidden)


@pytest.mark.parametrize('raw', ['', '{}', 'null', '[]', '"all"',
    json.dumps({EMAIL:UID}),
    json.dumps({EMAIL:UID,'music-billing-test-b@example.invalid':UID}),
    json.dumps({EMAIL:'not-a-uuid','music-billing-test-b@example.invalid':OTHER}),
    json.dumps({EMAIL:UID,'other@example.invalid':OTHER}),
    '{"'+EMAIL+'":"'+UID+'","'+EMAIL+'":"'+OTHER+'"}',
])
def test_bad_or_missing_policy_blocks_both_sides(raw):
    with pytest.raises(AccessDenied): parse_allowed_users(raw)
    with pytest.raises(f.StagingError): f.load_settings(settings() | {ALLOWLIST_ENV:raw}, {})
    with pytest.raises(ValueError): validate_staging_environment(env() | {ALLOWLIST_ENV:raw})


@pytest.mark.parametrize('changes', [
    {'sub':THIRD}, {'sub':'invalid'}, {'role':'anon'}, {'role':'service_role'},
    {'exp':0}, {'exp':float('nan')}, {'exp':float('inf')},
    {'aud':'other'}, {'iss':'https://other.supabase.co/auth/v1'}, {'is_anonymous':True},
])
def test_invalid_or_unapproved_claims_never_reach_provider(changes):
    client = f.Client(f.load_settings(settings(), {}))
    with pytest.raises(f.StagingError): client.identity(access(**changes))
    with pytest.raises(AccessDenied): token_subject(access(**changes), client.settings.allowed_users)


@pytest.mark.parametrize('email', ['other@example.invalid','real@example.com',''])
def test_unapproved_email_never_starts_password_auth(email):
    client = f.Client(f.load_settings(settings(), {}))
    with pytest.raises(f.StagingError): client.sign_in(email,'fixture-only')


@pytest.fixture
def backend(monkeypatch):
    users = parse_allowed_users(env()[ALLOWLIST_ENV])
    config = replace(_config(), supabase_url=ORIGIN, staging_allowed_users=users)
    store = InMemoryBillingStore()
    store.upsert_customer(CustomerRecord(UID,'cus_1'))
    store.upsert_customer(CustomerRecord(OTHER,'cus_2'))
    stripe = FakeStripe()
    stripe.portal_calls = []
    def portal(**kwargs):
        stripe.portal_calls.append(kwargs)
        return {'url':'https://billing.stripe.com/session'}
    stripe.create_portal = portal
    monkeypatch.setattr('monetization_service._dependencies',lambda:(config,store,stripe))
    return TestClient(StagingBoundary(app)),store,stripe,config


def identity_response(monkeypatch, user=None, status=200):
    calls=[]
    class Response:
        status_code=status
        def json(self): return user or {'id':UID,'email':EMAIL,'is_anonymous':False}
    def get(session,url,**kwargs):
        calls.append(url)
        assert url == ORIGIN + '/auth/v1/user'
        assert kwargs['allow_redirects'] is False and session.trust_env is False
        return Response()
    monkeypatch.setattr(requests.Session,'get',get)
    return calls


@pytest.mark.parametrize('path', ['checkout','portal'])
@pytest.mark.parametrize('bearer', ['', 'garbage', access(sub=THIRD), access(exp=0), access(role='anon')],
                         ids=['missing','malformed','unapproved','expired','anonymous'])
def test_backend_anonymous_and_unapproved_never_create_sessions(backend,path,bearer):
    client,store,stripe,_=backend
    response=client.post('/billing/'+path,headers={'Authorization':'Bearer '+bearer},json={})
    assert response.status_code == 401
    assert response.headers['cache-control'] == 'no-store'
    assert not stripe.checkout_calls and not stripe.portal_calls
    assert not store.entitlements


@pytest.mark.parametrize('status,user', [
    (401,None), (302,None), (503,None),
    (200,{'id':OTHER,'email':EMAIL}),
    (200,{'id':UID,'email':'other@example.invalid'}),
    (200,{'id':UID,'email':EMAIL,'is_anonymous':True}),
])
def test_backend_rejects_unverified_or_mismatched_identity(backend,monkeypatch,status,user):
    client,_,stripe,_=backend
    identity_response(monkeypatch,user,status)
    result=client.post('/billing/checkout',headers={'Authorization':'Bearer '+access()},json={})
    assert result.status_code == 401
    assert not stripe.checkout_calls


@pytest.mark.parametrize('path', ['checkout','portal'])
def test_approved_backend_ignores_cross_user_and_redirect_body(backend,monkeypatch,path):
    client,store,stripe,_=backend
    identity_response(monkeypatch)
    response=client.post('/billing/'+path,headers={'Authorization':'Bearer '+access()},json={
        'user_id':OTHER,'customer':'cus_2','plan':'pro','price':'price_foreign',
        'return_url':'https://evil.test','success_url':'https://evil.test'})
    assert response.status_code == 201
    call=(stripe.checkout_calls if path=='checkout' else stripe.portal_calls)[0]
    assert call['customer_id'] == 'cus_1'
    assert 'evil.test' not in str(call)
    assert not store.entitlements


def test_backend_rate_budget_is_shared_between_checkout_and_portal(backend,monkeypatch):
    client,_,stripe,_=backend
    identity_response(monkeypatch)
    for _ in range(6):
        assert client.post('/billing/portal',headers={'Authorization':'Bearer '+access()}).status_code == 201
    result=client.post('/billing/checkout',headers={'Authorization':'Bearer '+access()},json={})
    assert result.status_code == 429 and result.headers['retry-after'] == '60'
    assert len(stripe.portal_calls) == 6 and not stripe.checkout_calls


def test_global_limit_cannot_be_bypassed_with_forged_forwarded_ip(backend):
    client,_,_,_=backend
    for index in range(30):
        assert client.post('/billing/portal',headers={'X-Forwarded-For':str(index)}).status_code == 401
    assert client.post('/billing/checkout').status_code == 429


def test_request_size_and_missing_runtime_policy_are_closed(backend,monkeypatch):
    client,_,stripe,_=backend
    assert client.post('/billing/checkout',content=b'x'*4097).status_code == 413
    assert client.post('/billing/webhooks/stripe',content=b'x'*262145).status_code == 413
    monkeypatch.delenv(ALLOWLIST_ENV)
    assert client.post('/billing/portal').status_code == 503
    assert client.get('/billing/health').status_code == 503
    assert not stripe.portal_calls


def signed(event,secret='whsec_placeholder',stamp=None):
    body=json.dumps(event).encode()
    stamp=int(time.time()) if stamp is None else stamp
    signature=hmac.new(secret.encode(),str(stamp).encode()+b'.'+body,hashlib.sha256).hexdigest()
    return body,{'Stripe-Signature':f't={stamp},v1={signature}'}


def test_webhook_replay_signature_and_owner_boundaries(backend):
    client,store,stripe,_=backend
    subscription=_subscription(status='active',user_id=UID)
    stripe.subscriptions['sub_1']=subscription
    event=_event(subscription,event_id='evt_public',created=100)
    body,headers=signed(event)
    assert client.post('/billing/webhooks/stripe',content=body,headers={'Stripe-Signature':'bad'}).status_code == 400
    expired,old_headers=signed(event,stamp=int(time.time())-301)
    assert client.post('/billing/webhooks/stripe',content=expired,headers=old_headers).status_code == 400
    assert not store.entitlements
    first=client.post('/billing/webhooks/stripe',content=body,headers=headers)
    assert first.status_code == 200 and first.json()['result'] == 'processed'
    assert client.post('/billing/webhooks/stripe',content=body,headers=headers).json()['result'] == 'duplicate'
    assert store.entitlement_for_user(UID).as_product_entitlement().grants_pro
    assert store.entitlement_for_user(OTHER) is None
    event['data']['object']['customer']='cus_2'
    conflicting,conflict_headers=signed(event)
    assert client.post('/billing/webhooks/stripe',content=conflicting,headers=conflict_headers).status_code == 503
    assert store.entitlement_for_user(OTHER) is None


def test_webhook_rejects_unapproved_owner_without_retrieval(backend):
    client,store,stripe,_=backend
    store.upsert_customer(CustomerRecord(THIRD,'cus_foreign'))
    subscription=_subscription(status='active',user_id=THIRD)
    subscription['customer']='cus_foreign'
    body,headers=signed(_event(subscription,event_id='evt_foreign',created=101))
    assert client.post('/billing/webhooks/stripe',content=body,headers=headers).status_code == 503
    assert not store.events and not store.entitlements


def test_rate_window_expires_without_token_or_ip_storage(monkeypatch):
    limiter=WindowLimit()
    monkeypatch.setattr('music_billing_staging_security.time.monotonic',lambda:1)
    assert limiter.take('login',1) and not limiter.take('login',1)
    monkeypatch.setattr('music_billing_staging_security.time.monotonic',lambda:61)
    assert limiter.take('login',1)
    assert list(limiter.buckets) == ['login']


@pytest.mark.parametrize('provider', ['stripe','supabase'])
def test_backend_provider_redirects_are_rejected_without_parsing(monkeypatch,provider):
    from monetization_billing import BillingError
    from monetization_service import StripeHttpGateway
    from monetization_supabase import _RestClient
    def redirect(*args,**kwargs):
        assert kwargs['allow_redirects'] is False
        class Response:
            status_code=302
            def json(self): pytest.fail('Redirect body must not be used')
        return Response()
    monkeypatch.setattr(requests,'request',redirect)
    with pytest.raises(BillingError):
        if provider == 'stripe':
            StripeHttpGateway('sk_test_fixture')._request('GET','customers/cus_fixture')
        else:
            _RestClient(ORIGIN,'fixture-key').request('GET','music_billing_entitlements')


def test_frontend_login_budget_blocks_repeated_auth_requests(monkeypatch):
    client=f.Client(f.load_settings(settings(), {}))
    calls=[]
    def fail_login(*args,**kwargs):
        calls.append(1)
        raise f.StagingError('Sign-in failed')
    monkeypatch.setattr(client,'call',fail_login)
    for _ in range(11):
        with pytest.raises(f.StagingError): client.sign_in(EMAIL,'fixture-only')
    assert len(calls) == 10
