# Music staging activation review — December 7, 2026

Local preparation only. Nothing pushed, deployed, enabled or changed in hosted
Stripe, Render, Streamlit or Supabase. No production, Music Dev, Baseball or shared
production Supabase access. All proposed activation steps below require separate
approval. This review supersedes pending gates in the November handoffs where the
user has since supplied successful hosted evidence; those historical reports remain
intact. No SQL rehearsal, synthetic account creation or credential reset repeated.

## Preserved checkpoint and scope

GitHub connector confirmed current branch heads on December 7:

| Branch | SHA |
| --- | --- |
| feature/music-billing-frontend-20261127 | 6c21bdf0b795643c4b3b39ed6d01eea055e3eff1 |
| feature/music-billing-resume-20261127 | c15ac8443a431edf73e2e981951f13c803a057d5 |
| dev | d7d55813ad919621573b7733f4d5af8f23c60e1c |
| main | 377e7192fde5c6ba4ec618e91028c5c0202c6235 |

GitHub branch search found the same two billing branches. Shell GitHub network
access failed; connector reads succeeded. Dev has 237 commits outside the frontend
checkpoint ancestry. Do not merge current dev or the historical billing branch
wholesale. Frontend checkpoint already includes backend c15ac844; billing handler,
gateway and store are identical between those checkpoints. Original root checkout
and other worktrees are preserved. Changes are uncommitted in the existing isolated
frontend worktree; no branch/ref was moved.

Accepted user-reported infrastructure: Free music-billing-staging, Auto-Deploy OFF;
Music sandbox acct_1Ub8HEGSM5yahQur; isolated project smpyutzfktjgpdibdbqb;
Portal bpc_1UgXsDGSM5yahQurJFpU6jRV; monthly price
price_1Ub8MiGSM5yahQursL7MlBcs. Two synthetic users authenticated and displayed
Free; neutral hosted return message displayed. Existing owner SQL rollback PASS
and hosted RLS/lifecycle/concurrency results remain accepted as recorded November 27.
These are preserved evidence, not newly observed dashboard state.

## Exact local changes

1. staging/music_billing/frontend.py: optional private server setting
   MUSIC_BILLING_STAGING_ACTIVATION accepts only absent/empty/off (disabled) or
   approved-test (enabled). Existing exact test mode/project/anon guards remain.
   No setting has been added to the hosted app or default secrets example.
   Signed-out or failed-entitlement sessions cannot use either button.
2. Optional actions reverify the synthetic identity and call only the existing
   staging backend POST /billing/checkout (monthly) or POST /billing/portal (empty
   body). Only the user JWT crosses that boundary. TLS remains verified; redirects
   and inherited proxies are disabled. Only exact HTTPS checkout.stripe.com or
   billing.stripe.com response origins are accepted. Links appear only on the
   initiating render, without session-state caching, URL auth restore or Pro grants.
   Backend lifecycle/customer code is reused. A small pinned transport avoids the
   existing general UI helpers' Suite session/environment dependency; the general
   Music UI helpers and production entrypoint are unchanged.
3. monetization_config.py: Checkout readiness now also requires webhook readiness.
   This applies to Portal through its existing Checkout readiness guard. It blocks
   accidentally enabling these backend routes before configuring the signing
   secret. Readiness cannot prove an endpoint is registered or a delivery passed.
4. Existing frontend and phase2 tests extended for activation rejection/defaults,
   signed-out controls, transient links, exact transport, foreign URLs/identity and
   webhook-only staging. Existing lifecycle tests retained, without a second engine.

Deploy backend guard separately to the backend branch after reviewed approval;
do not change Render's linked branch to the frontend branch. An approved backend
commit can contain just monetization_config.py and its focused regression tests.
Any push to the frontend's linked branch may redeploy Streamlit immediately.

## Verification boundary

| Requirement | Local evidence | Remaining hosted evidence |
| --- | --- | --- |
| Synthetic A/B auth and Free | Offline identity/ownership tests; user supplied hosted PASS | No repeat needed for completed sign-ins |
| Private sharing | Cannot establish from source, repository privacy or successful login | Owner Settings > Sharing must show Only specific people; inspect viewer list without inviting anyone; uninvited fresh browser denied before app. Do not change another app to free capacity |
| Neutral return | AppTest and user supplied hosted message PASS | Confirm actual address bar loses ALL query keys after ?billing=success&session_id=nonsecret_test_marker&plan=pro; reload/back cannot grant Pro; also test billing=cancelled, sign-out and A-to-B session separation |
| Python | Local 3.13.7 tests; six relevant modules parse with 3.12 grammar; installed Streamlit 1.59.1 metadata >=3.10, requests 2.32.5 >=3.9 | Private build logs: frontend actual Python 3.12, entry staging/music_billing/app.py, minimal entry-directory requirements; backend actual 3.12.8 and deployed SHA. Grammar/metadata are not a 3.12 execution test |
| Payments disabled | Default-off AppTest and backend health-only route tests | Read current /billing/health; all three readiness flags false before activation; inspect Stripe destination inventory read-only |
| Free/Pro | Existing lifecycle, expiry, cross-user/RLS tests and prior hosted SQL PASS | Real Checkout-to-webhook-to-owner-read plus other user still Free, under separate transaction approval; full Music Pro-feature acceptance remains separate |

No authenticated hosted dashboard/browser was inspected in this continuation.

## Backend security review

- Signature: ASGI reads untouched body bytes before JSON; HMAC-SHA256 signs
  timestamp + dot + raw bytes; constant-time v1 comparison, multiple v1 signatures
  supported, absolute 300-second clock tolerance rejects old and far-future requests.
  Missing/bad signature returns 400 once webhook configuration is ready. Keep clock
  synchronized. Signing timestamp freshness differs from event.created: old events
  legitimately retried with fresh signatures remain processable.
- Replay/idempotency: durable event ID plus immutable identity fingerprint detects
  collisions; processed retries return duplicate. Customer leases serialize provider
  reads; five-minute token leases prevent stale worker commits. Failure releases
  work for retry, busy/conflict returns retryable status. Database completion commits
  snapshot, per-subscription projection, chosen owner entitlement and processed
  marker atomically. PostgreSQL advisory/row locks back the RPC boundary. Existing
  hosted owner tests establish more than the offline in-memory fake alone.
- Ownership: Supabase /auth/v1/user supplies trusted identity. Browser cannot select
  owner, price, customer, entitlement or return URL. Immutable DB customer mappings,
  reverse Portal check, Music-tagged test customer gateway check, provider
  subscription/customer match, and conflicting metadata rejection constrain access.
  Metadata alone cannot establish ownership. Webhook ignores explicit foreign apps;
  unknown untagged owners retry rather than binding themselves. Stripe account scope
  is enforced by selected credentials/signing secret and activation checks, not a
  hard-coded account-ID assertion in this generic backend.
- Checkout: hashed per-user customer idempotency key, durable one-hour per-user
  reservation, duplicate/open-subscription checks and reservation-based Stripe key.
  Existing mapping races converge on the DB owner. A customer retry after Stripe's
  idempotency retention expires and before any mapping persisted remains a recovery
  case requiring reconciliation; no claim of unlimited idempotency is made.
- Entitlements: supported notifications fetch current Stripe subscription under the
  lease, so old deliveries cannot replay old snapshots. Only recognized prices and
  active/trialing unexpired periods grant Pro; scheduled cancellation keeps access
  until its boundary; past_due/unpaid/canceled/incomplete/paused/expired fail closed.
  invoice.payment_failed follows the CURRENT subscription status: if Stripe still
  says active, access remains active. Return URLs never grant access. Multiple
  subscription projections avoid an old cancellation revoking another active one.

Limitations before broader rollout: only the six lifecycle event types below are
handled. Async Checkout success/failure, refunds, disputes and fraud events are not
implemented; asynchronous methods must not be represented as tested. Review sandbox
payment-method settings read-only and obtain approval for any change; if methods
require async coverage, add handlers/tests before exercising them. No production
readiness claim. Pinned existing REST API version remains 2026-10-28.endive; do not
silently upgrade API/SDK while resuming this checkpoint. Generic gateway currently
accepts sk_test_ only; restricted rk_test_ requires a separately tested guard change.
Prefer a least-privilege restricted key when that support is implemented. No key
migration, tax setting or account-wide default was changed.

## Exact return destinations

Portal default_return_url proposal:
https://music-practice-coach-billing-stage.streamlit.app/

Backend MUSIC_PUBLIC_BASE_URL proposal:
https://music-practice-coach-billing-stage.streamlit.app

BillingConfig strips trailing slashes. Portal sessions explicitly use the backend
base URL as return_url, overriding the Portal default. Both forms resolve to the
same staging root. No health path, backend origin, query, session ID, production
URL or Music Dev URL belongs in either setting. Backend service origin remains
https://music-billing-staging.onrender.com. Do not set MUSIC_PUBLIC_BASE_URL in the
Streamlit app. Private Streamlit sharing can require a Cloud login on return; it
does not replace the isolated Supabase synthetic login.

## Proposed webhook-first sequence — do not execute without approval

1. Finish read-only hosted gates above, record exact deployed backend/frontend SHA,
   Python versions and safe health booleans. Confirm sandbox account ID and price
   non-live/monthly/active, Music Portal ID/non-live, sandbox isolation and no existing
   equivalent webhook. Preserve existing records and the completed SQL evidence.
2. Approve exact commits/pushes and deployments separately. Deploy backend readiness
   guard to music-billing-staging with Auto-Deploy OFF, still health-only; deploy
   frontend preparation with activation absent/off. Require both buttons disabled.
3. With separate webhook/environment approval, register ONE Music sandbox snapshot
   destination for your account (not connected accounts), pinned API
   2026-10-28.endive, at:
   https://music-billing-staging.onrender.com/billing/webhooks/stripe
   Events: checkout.session.completed, customer.subscription.created,
   customer.subscription.updated, customer.subscription.deleted, invoice.paid,
   invoice.payment_failed. Do not subscribe to everything, use thin events or change
   the account default API version. Initial deliveries may fail until secret setup;
   do not acknowledge failures falsely or generate payments in that interval.
4. Reveal this destination's signing secret directly in Stripe's private dashboard
   and transfer into ONLY music-billing-staging's private STRIPE_WEBHOOK_SECRET
   field. Never route through chat, tool output, command arguments, logs, Git, a
   report, Streamlit secrets or shared env groups. A CLI listener secret is different
   and cannot substitute. If exposed, rotate this destination secret privately.
   Store Music sandbox API key as STRIPE_SECRET_KEY privately in the same backend.
   Keep the isolated Supabase env values, set STRIPE_PRO_MONTHLY_PRICE_ID to
   price_1Ub8MiGSM5yahQursL7MlBcs. Annual remains unset.
5. Keep MUSIC_PUBLIC_BASE_URL and MUSIC_BILLING_SERVICE_URL UNSET on backend.
   Restart/deploy only the approved staging service. Health must show webhook=true,
   checkout=false, client=false. This is webhook-only operation. Frontend activation
   remains off. A public webhook must remain accessible to Stripe; Streamlit private
   sharing applies to the frontend only.
6. With separately approved delivery testing, prove invalid signature -> 400 and a
   Stripe-signed delivery reaches the handler with expected response. Dashboard
   canned events may reference nonexistent/unknown customers/subscriptions and
   correctly return retryable failure, proving transport but not reconciliation.
   An ignored test event is also not lifecycle proof. Require an OWNED retrievable
   Music sandbox subscription to prove processed + duplicate with no duplicate
   entitlement. If none exists, this proof needs the separately approved synthetic
   fixture/test transaction; do not create one silently or reuse SQL fake Stripe IDs.
7. Only after transport/signature readiness, approve minimal transaction activation:
   set backend MUSIC_PUBLIC_BASE_URL to the exact frontend base above and
   MUSIC_STRIPE_PORTAL_CONFIGURATION_ID=bpc_1UgXsDGSM5yahQurJFpU6jRV; verify sandbox
   key scope again. A separately approved Portal default_return_url update may use
   the root above; explicit session return_url already controls this integration.
   No backend MUSIC_BILLING_SERVICE_URL is needed for this pinned frontend.
   Saving MUSIC_PUBLIC_BASE_URL enables BACKEND Checkout/Portal; treat this as
   activation even while UI is disabled. Require health checkout=true/webhook=true,
   client=false (backend has no client service URL).
8. Only under the separately approved frontend activation, set its private
   MUSIC_BILLING_STAGING_ACTIVATION="approved-test". No Stripe or service-role secret
   belongs there. Use pre-created synthetic A: Free -> monthly Checkout, repeated
   creation same reservation/session -> approved test payment -> genuine signed
   delivery -> Pro read from owner projection; B remains Free. Portal must target
   only A; forged owner/customer/return fields cannot select B. Canceled Checkout
   return remains Free; period-end cancel retains Pro to boundary; immediate cancel,
   past_due/unpaid and expiry become Free; recovery/renewal restore valid Pro.
   Test duplicate/reordered delivery. Test clocks/fixture changes require their own
   approved sandbox scope. Record only sanitized outcomes, not provider session URLs,
   JWTs, passwords or signing secrets. Full lifecycle proof completes here.

## Rollback

Before deployment: leave the local diff unpushed. After preparation deployment:
activation absent/off keeps UI disabled. During an activated test: set frontend
activation=off first; remove backend MUSIC_PUBLIC_BASE_URL next, retaining signing
secret/provider keys and webhook destination so existing events can reconcile.
Existing Checkout/Portal URLs are bearer capabilities; disabling buttons or backend
creation does not revoke sessions already issued. Inventory/expire outstanding test
Checkout sessions and handle test subscriptions only within approved rollback scope.
Do not delete billing history, synthetic accounts or schema. If handler integrity
is suspect, stop only this staging service/destination with explicit approval and
record pending deliveries for later reconciliation/resend; do not lose events by
claiming 2xx. Retire destination and private credentials only after reconciliation.
No production, Music Dev, Baseball or shared Supabase operation is part of rollback.

## Next smallest safe step

Read-only hosted owner inspection of Sharing, actual frontend/backend Python builds,
deployed SHA and browser query clearing. No payment activation or Portal edit is
needed. First mutation afterward should be separately approved deployment of the
reviewed default-off preparation, followed by webhook-only setup, not Checkout.

## Offline results

Final focused run: **189 passed in 27.18 seconds**, Python 3.13.7. Command:

```powershell
python -m pytest tests/test_music_billing_staging_frontend.py tests/test_monetization_phase2.py tests/test_monetization_customer_ownership.py tests/test_monetization_m2.py tests/test_music_staging.py tests/test_music_billing_shared_install.py tests/test_monetization_entitlements.py -q --basetemp=.test-tmp-activation-20261207 -p no:cacheprovider
```

Includes Checkout/customer reservations, Portal ownership, cancellation, failure,
expiry, renewal/recovery, replay/reorder/atomic completion, Free/Pro rules, isolated
frontend AppTest and SQL-install contract checks. No hosted calls or SQL execution.
Python 3.12 grammar checks passed for six relevant frontend/backend modules;
dependency metadata supports 3.12. Actual 3.12 runtime was unavailable locally.
git diff --check passed (Git emitted only an LF-to-CRLF normalization notice).
Initial 134-test subset also passed before extending the tests.

References checked: https://docs.stripe.com/webhooks (raw bodies, signatures,
duplicates and destinations); https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app
(private viewer settings); https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies
(entry-directory dependencies). Before real-money rollout, tax registration and
Stripe Tax configuration remain a separate review; no tax change is proposed here.
