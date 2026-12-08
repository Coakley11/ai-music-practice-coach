# Public staging security review

## Decision and current block

Public Streamlit hosting is conditionally acceptable for a short, supervised,
two-user Stripe sandbox test after the local protections below are deployed and
verified. **The currently deployed checkpoint is not approved for activation.**
Public hosting exposes the login page and consumes free compute, but need not give
visitors billing access. No private-app slot, paid hosting or Music Dev change is
required. Application authorization must protect both frontend and backend.

The owner reports that isolated Supabase smpyutzfktjgpdibdbqb may be paused and that
the real Auth UUIDs for A/B are unavailable. No project was resumed, paused,
replaced or upgraded. No real UUID was inferred or invented. The mandatory policy
has no operational default. Missing/invalid policy blocks frontend access and
backend startup/requests. UUIDs in tests are offline fixtures only. Keep Checkout,
Portal and payments disabled. Hosted verification waits for the correct project.

No hosted service/configuration was changed, and no push, deployment, payment,
Stripe destination/Portal edit or Supabase write was performed. The public URL,
prior two hosted Free sign-ins and neutral return display are owner-reported
evidence. The November owner SQL/RLS rollback PASS remains accepted; it was not
repeated. This review supersedes the private-sharing gate in the earlier activation
review; the app may remain Public under the conditions here.

## Findings and local remedies

| Finding at deployed checkpoint | Local remedy / assessment |
| --- | --- |
| Frontend accepted any verified example.invalid account | Exact A/B UUID policy, verified provider identity and exact mapped email required; suffix is insufficient |
| Backend had no equivalent approved-user allowlist | Backend verifies the same policy independently; CheckoutService rechecks owner identity; webhook ownership is restricted before retrieval/commit |
| No staging request budget or body bound | Single-worker process-wide budgets, per-approved-user action budget, actual-body byte bounds and read deadline added |
| Backend provider HTTP calls followed redirects by default | Stripe/Supabase REST redirects disabled; non-2xx rejected; auth transport pins project, disables proxies and redirects |
| Checkout session response could be cached | no-store on session responses and all staging POST responses |
| Checkout readiness did not require webhook configuration | Preserved prior local readiness fix requiring signing-secret/webhook configuration before Checkout/Portal |
| Publicness and a successful login could be mistaken for authorization | Public page can show generic banner/login only; identity allowlist is checked on every entitlement/action attempt |

New shared policy module: music_billing_staging_security.py. New staging-only ASGI
boundary: music_billing_staging_middleware.py. Existing billing state machine,
customer persistence, RLS migration, Stripe API version and production entrypoint
are retained. The previous 189-test preparation is included and preserved.

## Exact mandatory policy

Both frontend private Streamlit Secrets and backend private Render environment
must eventually receive the **same** MUSIC_BILLING_STAGING_ALLOWED_USERS JSON
object. It must contain exactly these keys:

- music-billing-test-a@example.invalid -> that user's verified isolated Auth UUID
- music-billing-test-b@example.invalid -> that user's verified isolated Auth UUID

Both IDs must be distinct, canonical nonzero UUIDs. Duplicate keys, extra/missing
keys, malformed values and empty policy fail closed. The secrets example contains
deliberately invalid placeholders, never operational fixture IDs. Do not fill it
with real credentials or use test-fixture UUIDs in a hosted configuration.

Email is an additional consistency check on Supabase's response, never a substitute
for the verified UUID. Obtain the IDs from Auth Users in the correct isolated
project when it is available. No signup/reset action is needed or authorized.

## Authentication, isolation and session review

- JWT payload decoding only rejects bad candidates. It does not verify signatures.
  Frontend and backend each call the fixed isolated Supabase /auth/v1/user over TLS
  and require a successful response with the exact mapped UUID/email. A forged JWT
  claiming an approved UUID still fails provider verification. Role must be
  authenticated, audience authenticated, issuer exactly the isolated project,
  expiry finite and in the future; anonymous Auth users are rejected. Unknown UUIDs
  fail before any provider request. Wrong/expired/malformed tokens fail closed.
- The frontend configuration rejects Suite settings, server-role/Stripe secrets,
  other projects and live mode. Backend startup requires isolated URL/key claims,
  test rollout/mode, no SUITE_* configuration, and sk_test_ credentials only when
  present. Key-claim decoding is a configuration guard, not key authenticity proof;
  hosted provider verification remains necessary. Stripe account ownership is a
  hosted credential-scope check, not a hard-coded account assertion.
- Frontend entitlement reads still use the user's JWT, exact owner filter and row
  ownership checks. No global paid-state cache. Existing SQL grants authenticated
  users SELECT only on their own entitlement row using auth.uid(); anon has no
  entitlement read grant; private billing writes/RPCs remain server-only. No schema
  migration is proposed. These guarantees depend on the installed RLS remaining
  intact; source/tests are not a fresh inspection of the paused hosted project.
- The app/backend allowlist does not rewrite Supabase's direct REST policy: another
  authenticated user may still read its OWN existing entitlement row directly if
  the current RLS permits it. It cannot read A/B through the reviewed owner policy.
  If denying all non-A/B direct Supabase entitlement reads is required, that would
  require a separately approved database-policy change, outside this task's scope.
- Access token exists only in server-side Streamlit session memory. No refresh token
  or password is retained in the auth record, no URL/browser-storage sign-in restore.
  Failed identity/entitlement lookup clears local auth. Sign-out clears all staging
  auth/form keys and ephemeral action links disappear on rerun. Sign-out does not
  revoke a stolen bearer token at Supabase; it remains usable until provider expiry
  or revocation. Keep both synthetic passwords private and strong. No payload,
  password, token, API key or provider session URL is logged by these modules.
- Anonymous users have no backend entitlement endpoint and cannot pass session
  creation authorization. The health endpoint exposes safe readiness booleans only.
  Unconfigured policy returns a generic unavailable response. No sensitive account,
  key, JWT or billing record is rendered in health/errors.

## Payment, webhook and redirect review

- Default frontend activation remains absent/off. Only the separately approved
  private setting MUSIC_BILLING_STAGING_ACTIVATION=approved-test allows buttons
  after verified login/entitlement read. It cannot bypass the required UUID policy.
- Backend Checkout/Portal require test rollout/mode, test key, known price, isolated
  database settings, webhook configuration and public return base. Missing backend
  public base leaves Checkout/Portal disabled even when webhooks are ready. The
  health-only Blueprint omits Stripe/return settings and now requires the policy.
- Client request bodies cannot choose user, customer, plan, price or return URL.
  Verified identity resolves the immutable Music-owned customer mapping. Repeated
  Checkout uses existing durable reservation/idempotency protections; Portal verifies
  reverse ownership and explicitly selects the Music configuration. No production,
  Baseball or Music Dev configuration is imported by the staging frontend.
- Webhook signature uses untouched body bytes, timestamped HMAC-SHA256 and
  constant-time v1 comparison within 300 seconds. Bounded buffering preserves exact
  bytes. Processed event IDs/fingerprints prevent duplicate processing/collisions;
  customer leases and atomic database completion prevent stale concurrent commits.
  Old notifications fetch fresh Stripe state. Bad signatures/old signature timestamps
  fail; a legitimate retry with a fresh signature can be accepted once. Unknown or
  nonapproved owners cannot grant entitlements. Generic lifecycle behavior is retained.
- Only valid, known-price active/trialing periods grant Pro. Scheduled cancellation
  expires at its boundary; past_due/unpaid/incomplete/canceled/expired fail closed.
  An invoice failure notification follows the current retrieved subscription state;
  it does not arbitrarily revoke a still-active subscription. Neutral return pages
  clear all query keys and never grant Pro. Owner reads show Pro only after trusted
  reconciliation; a successful redirect is not payment evidence.
- Exact backend return base is enforced at staging startup:
  https://music-practice-coach-billing-stage.streamlit.app
  Portal default return proposal uses the same root with trailing slash. Neither
  value is set locally or hosted. Frontend actions pin the backend origin and accept
  only exact HTTPS checkout.stripe.com / billing.stripe.com response origins, with
  no username, port or foreign suffix. No action URL is cached in session state.
- Async payment success/failure and risk events (refund/dispute/fraud) remain outside
  the existing six-event lifecycle coverage. Do not claim production readiness or
  exercise asynchronous methods without implementing/testing their required path.
  Review current sandbox payment methods before a controlled test; changing them
  needs separate approval. No tax settings changed; review tax before real payments.

## Abuse protection and limits

| Budget | Limit |
| --- | --- |
| Frontend password attempts | 10/minute across the process |
| Frontend provider calls | 120/minute across the process |
| Backend Checkout + Portal requests, before auth | 30/minute combined across the process |
| Backend Checkout + Portal actions, verified owner | 6/minute combined per approved UUID |
| Webhook ingress | Separate 120/minute across the process |
| Actual Checkout/Portal body | 4 KiB |
| Actual webhook body | 256 KiB |
| Request body read deadline | 10 seconds |

Backend limits return 429/Retry-After 60; body limits return 413 and deadline 408.
Unknown routes/methods are rejected. Forwarded IP headers cannot create new rate
buckets. The limiter stores timestamps under fixed keys or two verified IDs, with
bounded queues; no raw token, password or arbitrary-IP dictionary is retained.
Webhook budget is separate to avoid ordinary login/session activity starving it.

These limits reset on restart and are not shared across replicas. Use the existing
single-worker/single-instance staging service. Public Streamlit WebSocket sessions,
host platform bandwidth and direct Supabase requests are outside this application
limiter. Attackers can exhaust the global budget and cause temporary denial of
service. No DDoS-resistance claim; this is acceptable only for a supervised,
short-lived sandbox rehearsal with no production users/data. Do not publish test
credentials. Platform-native Auth throttling should be inspected read-only later;
no paid firewall, Redis or new service is proposed.

## Default-disabled deployment and webhook-first activation

1. **Now:** leave everything unpushed, undeployed and disabled. Wait for the isolated
   project and real verified A/B UUIDs. Do not change another project to recover
   capacity. Offline results do not satisfy this gate.
2. After the correct project is available, verify both UUIDs and the existing RLS/
   Auth configuration read-only. Prepare identical private policy on both hosts;
   real IDs need not be committed. Obtain separate approval for exact commits,
   targeted staging configuration and deployment. Missing IDs intentionally make
   this build unavailable; do not deploy it as a usable login with placeholders.
3. Backend deployment must use monetization_staging:app, one worker, no access log,
   existing Free music-billing-staging and Auto-Deploy OFF. The backend code set is
   monetization_{billing,config,service,staging,staging_config,supabase}.py plus both
   music_billing_staging_*.py modules and focused tests/specs. Prepare a reviewed
   backend-only commit on its existing branch before any approved push. Do not
   change its linked branch or cherry-pick the frontend commit wholesale.
4. Frontend stays on its isolated branch/entrypoint; deploy reviewed preparation with
   the mandatory policy and activation absent/off. Keep backend health-only: no
   Stripe key/signing secret/price/public base. All readiness flags false and both
   frontend buttons disabled. A push to the linked Streamlit branch may deploy
   immediately, so push and deployment approval must cover that behavior.
5. Hosted acceptance under approved staging scope: record deployed SHAs, actual
   frontend Python 3.12/backend 3.12.8 and minimal dependencies. Test anonymous UI,
   direct anonymous backend routes and forged/expired JWT rejection. Reuse A/B,
   verify Free and sign-out/session separation; do not create/reset a third user.
   Nonapproved-account coverage can use an existing suitable isolated account only
   with approval; otherwise retain offline evidence. Confirm actual browser query
   clearing for success/cancel/extra keys and no query-driven entitlement grant.
6. With separate webhook setup approval, verify sandbox acct_1Ub8HEGSM5yahQur,
   monthly price price_1Ub8MiGSM5yahQursL7MlBcs and Music Portal
   bpc_1UgXsDGSM5yahQurJFpU6jRV; confirm all non-live and isolated. Register/reuse ONE
   approved Music snapshot destination at
   https://music-billing-staging.onrender.com/billing/webhooks/stripe,
   version 2026-10-28.endive, six supported events: checkout.session.completed,
   customer.subscription.created/updated/deleted, invoice.paid, invoice.payment_failed.
   Do not edit account-wide API defaults or Portal settings.
7. Transfer the destination-specific whsec directly from private Stripe Dashboard
   to backend private STRIPE_WEBHOOK_SECRET; sandbox API key only to backend private
   STRIPE_SECRET_KEY. Never put either in chat, CLI arguments, logs, source,
   Streamlit secrets or shared env groups. CLI listener secret is different. Set
   monthly price privately; annual stays absent. Keep backend public base UNSET and
   frontend activation off. Deploy/restart only with approval: webhook=true,
   checkout=false, client=false. Verify bad signature rejection and real signed
   delivery. A canned unknown-owner event returning retryable failure proves ingress,
   not lifecycle processing. The handler must remain publicly reachable by Stripe.
8. Only after transport/signature proof, approve the bounded synthetic transaction
   and rollback scope. Set backend exact public base and explicit Music Portal ID;
   this enables BACKEND session creation and is itself payment activation. Then
   separately set frontend activation=approved-test. Test A Free -> monthly Checkout
   -> approved sandbox payment -> signed webhook -> A Pro, while B stays Free.
   Verify duplicate/reordered delivery, Portal owner scope, cancellation, failure,
   expiry and recovery. An owned retrievable Stripe subscription is needed to prove
   reconciliation; SQL fake IDs and ignored canned events cannot substitute.

Rollback: frontend activation=off first; remove backend public base next, preserving
webhook processing for outstanding test events. Existing provider URLs remain bearer
capabilities; disabling creation does not revoke already-issued sessions. Expiring
outstanding sessions or canceling test subscriptions requires the approved rollback
scope. Preserve history, fixtures and schema. If handler integrity is suspect, stop
only this staging destination/service under approval and reconcile pending events
before retiring secrets. Never modify other services/projects.

## Verification record

The initial prior 189-test suite remained green after allowlist integration. New
public-security subset initially passed 47 tests; the combined intermediate run
passed 236. A later expanded run found six outdated fake HTTP responses missing
status_code after strict non-2xx handling was added (241 passed, 6 failed). Their
mock response contracts were corrected and explicit redirect tests added. Final
run: **250 passed in 35.70 seconds**, no skips or failures. Command:

```powershell
python -m pytest tests/test_music_public_staging_security.py tests/test_music_billing_staging_frontend.py tests/test_monetization_phase2.py tests/test_monetization_customer_ownership.py tests/test_monetization_m2.py tests/test_music_staging.py tests/test_music_billing_shared_install.py tests/test_monetization_entitlements.py tests/test_music_stripe_inspection.py -q --basetemp=.test-tmp-public-final2 -p no:cacheprovider
```

All eight existing billing/Stripe/staging test files plus the new public-security
file were included. Tests use mocked provider calls; no network, Auth creation,
payment or hosted schema operation was part of this run. git diff --check passed
with only LF/CRLF normalization notices. Python 3.12 grammar parsing passed
for nine relevant modules; this host runs Python 3.13.7, not a 3.12 runtime proof.

No new hosted verification occurred. Real UUID policy, project availability, exact
deployed entrypoint/SHAs/runtime, actual query clearing and signed sandbox lifecycle
remain open gates. Prior hosted owner SQL evidence is preserved, not repeated.

References checked: [Supabase JWTs](https://supabase.com/docs/guides/auth/jwts),
[Supabase RLS](https://supabase.com/docs/guides/database/postgres/row-level-security),
[Stripe webhooks](https://docs.stripe.com/webhooks). Signature decoding alone does
not verify JWT authenticity; RLS and provider signature verification remain essential.
