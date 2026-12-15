# Account A paid sandbox lifecycle - review only, December 15, 2026

NOT EXECUTED. Requires separate approval for the Stripe test fixtures, trusted
mapping, test payments, clock advancement and resulting Supabase reconciliation.
Checkout, Portal, client routing and live billing stay disabled throughout.

BLOCKED FOR EXECUTION until the local paid-access regression fix is reviewed and,
under separate staging deployment approval, verified live. Existing hosted safety
commit03fdf7f0 still grants on active status alone. Do not create A's clock,
customer, mapping, subscription or payments on that implementation. The local
fix and its offline regression are recorded in MUSIC_PAID_ACCESS_FIX_20261215.md.

Boundary: acct_1Ub8HEGSM5yahQur test only; existing endpoint
we_1UmjRjGSM5yahQurWZY8UfGJ and API2026-10-28.endive; safety commit
03fdf7f0c75706f7486774e2316f45828ab83e3e; project smpyutzfktjgpdibdbqb.
Existing monthly Price price_1Ub8MiGSM5yahQursL7MlBcs, USD1499.
A: 8beda112-370e-4711-9c06-d6e98341e791 / music-billing-test-a@example.invalid.
B: af2b6810-1272-499c-bb0f-606c68a9c137 / music-billing-test-b@example.invalid.
Both currently Free with no mapping/entitlement. No new Auth users or password resets.

Never reuse the preserved foreign-app customer/subscription or historical Phase6
fixtures. Use one NEW Music test customer and one NEW subscription with unique
run tags. Mapping A is immutable once attached; B gets no customer/mapping.

## Before any write

Reverify all identities, live commit, exact endpoint/Price/mode, five RPC permissions,
existing security fingerprint and all-four-table baseline. Obtain scoped owner
baseline snapshots for historical rows. Verify available private A/B sign-in
credentials for genuine JWT/RLS assertions; if unavailable stop for separately
authorized sign-in rather than resetting credentials or simulating identities.
Confirm both Free, no existing A mapping, no unexpected supported deliveries.
Run focused offline ownership/payment-state/dedup/clock-format tests against exact
deployed code first; keep any discovered code fix local/review-only until approved.
Require the revised active+unpaid manual-invoice regression to pass on the exact
candidate source, plus an independently verified staging deployment of that source
before this run. Recheck new provider read permissions for invoice and InvoicePayment
retrieval without changing keys/grants automatically. No trial is introduced in
this paid scenario; valid trial preservation remains covered offline.

Use a dedicated Stripe test clock created before the new customer, if current
account/API support and time limits pass read-only/documentation preflight. Clock
starts near current UTC; only this customer/subscription attaches to it. Do not
advance an existing/shared clock. Wait for ready after every advancement and for
webhooks to settle; do not alter backend system time or shared account defaults.
If clocks cannot support this exact scenario, stop and propose a real-time test
schedule rather than substituting fabricated locally signed lifecycle events.

## Clock compatibility blocker - local revision

The revised verifier rejects subscription periods starting after backend real UTC.
Stripe test-clock advancement into a future renewal therefore cannot currently pass
this entitlement policy. A Stripe clock does not advance backend time or entitlement
expiry. Do not advance a clock, alter backend time, add a future-date exception or
weaken period matching to force the test through.

The accelerated sequence below is DESIGN ONLY and BLOCKED until a separately reviewed
trusted test-clock-time design is approved and deployed. The currently compatible
alternative is one new synthetic A customer/subscription with no clock, followed by
real-time monthly renewal and scheduled cancellation. Do not silently substitute a
shorter/different Price or create more subscriptions. Request separate approval for
that real-time schedule if acceleration is not supported. Both alternatives must use
only run-owned new objects and preserve B and historical fixtures.

## Proposed sequence - requires separate approval and clock decision

1. Free baseline: create one test clock and one fresh synthetic Music customer
   with app=music, app_user_id=A, environment=staging, purpose=paid-lifecycle,
   unique run_id, reserved example-domain email and no real personal/card details.
   Attach its exact ID once to A through existing music_billing_attach_customer
   RPC using current service-role EXECUTE. Read back both ownership directions
   before any subscription creation. Expected customer delta+1; A still Free.
2. Unpaid negative: create one subscription with collection_method=charge_automatically,
   payment_behavior=default_incomplete, quantity1, existing monthly Price and the
   same Music/A metadata. No trial, discount, credit, send_invoice or payment method
   at creation. Require the supported non-zero initial invoice/payment flow to
   remain unpaid/incomplete and A to remain Free. If it unexpectedly becomes
   active/paid or Pro, stop. Generated failed-payment notifications are expected
   only within the approved mapped lifecycle scenario and must reconcile safely.
   A freshly fetched paid webhook payload alone must not be enough: while provider
   invoice/payment remains unpaid, genuine supported notifications must leave A
   Free. Do not fabricate a provider event or open a second manual subscription to
   prove the active/send_invoice negative; that case is an offline regression.
3. Paid Pro: create/attach only an official Stripe synthetic successful payment
   method under separate payment-fixture approval. Use the reviewed invoice-payment
   flow to pay the initial invoice with test funds. Never mark paid out-of-band,
   use customer credits, or mutate entitlement records directly. Require invoice
   paid with1499 test cents, successful linked PaymentIntent/test charge, subscription
   active at the known Price, future period end, genuine endpoint deliveries200
   processed, and A Pro/active via owner JWT. B remains Free/cannot read A's row.
   Capture freshly fetched invoice identity, recognized subscription-line Price,
   exact subscription-item start AND end equal to the full invoice service period,
   positive paid amount and linked succeeded PaymentIntent/InvoicePayment allocations.
   Request amount_paid_off_stripe explicitly and require zero; inspect the pinned
   expansion permissions and fully populated responses without exposing secrets.
   The webhook payload's claim or subscription active status is not sufficient.
4. Duplicate check: resend ONE already processed genuine event ID to the exact
   endpoint. Require200/result=duplicate, one event row for that ID, unchanged
   event attempt_count/fingerprint and unchanged projection/period; no extra charge,
   invoice or entitlement. Old foreign-app ignoring is not this deduplication test.
5. Renewal: ensure the synthetic payment method is correctly configured for future
   automatic invoices; advance only the dedicated clock to the next billing cycle,
   then through documented invoice-finalization grace as needed. Wait for ready
   and all events. Require exactly the expected second paid invoice/test payment,
   later period end and continued Pro for A; B/history unchanged. Capture each
   object/event/payment ID and delivery response; no unlimited clock advance loop.
   If the provider rolls into a new term with a fresh confirmed-unpaid invoice,
   expect Free until that term's verified payment arrives. If evidence is missing,
   unexpanded, stale or inconsistent, require503 (or non-success transport error),
   failed/retryable event and no access extension; a prior entitlement expires at
   its existing boundary. Retry the same event only after fresh evidence resolves.
   The old paid invoice must not extend access to the new period. Require Pro restoration after actual renewal settlement.
6. Scheduled cancellation: set cancel_at_period_end=true on only this subscription.
   Require genuine updated event, A Pro/canceled_period_end until end. Advance
   only its clock past that boundary; require canceled/deleted current snapshot
   and A Free/expired, with no subsequent renewal charge. Resend an old created/paid
   event: backend must fetch the current canceled subscription and must not revive
   Pro. Do not add an immediate-cancellation second fixture under this approval.

Revised entitlement contract: known Price plus active status requires verified,
positive current-term invoice settlement backed by succeeded Stripe PaymentIntents,
bound to the same customer/subscription/Price and period. Scheduled cancellation
uses the same payment gate. Valid trialing status can grant only until an explicit
unexpired trial_end. Confirmed unpaid manual invoices and zero/free or excluded
credits-only/out-of-band settlement reconcile Free. Missing/unexpanded/stale payment
evidence or ambiguous/proration-only period coverage remains retryable, with no
new Pro or access extension. These fail closed
under this conservative candidate policy. Legitimate successful Stripe-paid manual
and automatic subscriptions are covered offline. Additional settlement methods
need a separately reviewed policy; do not use them to force the lifecycle pass.

## Expected effects, assertions and stop conditions

Persistent Supabase deltas: customers+1, subscriptions+1, entitlements+1 for A;
events+N for unique supported notifications. Event/customer leases update during
processing, then release; duplicates must not create extra records. Existing
6/3/3/34 historical rows must retain hashes; use an ID-filtered comparison after
new fixtures exist. B remains no mapping/no entitlement and Free throughout.
The only clock that may advance is the newly recorded run-owned clock, checked
against this new A customer's test_clock before every advancement. Reject any
existing clock/customer ID or metadata/ownership mismatch. Never attach B or a
historical customer to that clock. Provider actions target only ledger IDs; RPC
attachment targets the exact A UUID, not a value supplied by event metadata.
Clock advances can generate many A events but cannot directly write B's mapping.
Validate B/history hashes and RLS results after each settled transition; stop on
any unexpected effect. These are required execution guards, not a claim that a
plan alone proves a future run safe.
RPC writes happen through existing security-definer interfaces; no new SELECT or
write grants. Do not directly patch plan/status or grant Pro to force a pass.

Stripe effects include one clock/customer/subscription, subscription items,
invoices/lines/InvoicePayments, synthetic payment method, PaymentIntents/test charges,
and genuine events. At least initial and renewal test payments are intended; no
live charge. Exact IDs, amounts and maximum clock steps must be recorded in the
run ledger. No wildcard triggers, additional Prices, coupons, tax setting changes,
Checkout sessions, Portal sessions or public/client URLs.

At every transition: exact mode/ownership, current provider snapshot, event/lease
state, A owner read, B denial/Free, historical hashes and health gates. Stop for
unexpected user/Price/version, invoice amount, subscription count, payment attempt,
status, mutation scope, failed/retrying deliveries or stuck lease. Do not change
ACLs, metadata ownership, deployment or secrets as a workaround. Events can arrive
out of order; assertions use current provider state after delivery settlement.

## Recovery and next approval

Approve scoped recovery with the lifecycle run: stop clock advances/resends, cancel
only its new subscription without final invoice/proration, void only its unpaid
fixture invoices, and observe final Free projection. Successful synthetic payments
remain audit history; no refund or record purge unless explicitly approved. Retain
the immutable mapping and audit rows with recorded deltas. Do not delete A/B Auth
accounts or historical data. A Render rollback cannot undo provider/database writes.

Next required approval must explicitly cover this one A-only fixture graph, trusted
customer attachment RPC, official synthetic payment method and initial/renewal test
payments, dedicated clock creation/advancement, genuine event resend, scheduled
cancellation and scoped recovery. This document grants none of that authorization.

Current Stripe references reviewed: https://docs.stripe.com/billing/testing/test-clocks
and https://docs.stripe.com/api/subscriptions/create. Exact execution parameters,
test-clock limits and invoice-payment confirmation path must be revalidated just
before a future authorized run. No lifecycle command has been executed here.


## Revised local gate and retry assertions

Local revision:302 billing/security tests pass, including98 focused paid-access cases.
Require this revised seven-file diff, not the earlier247-test candidate, for final
staging review. Live rollback stays03fdf7f0c75706f7486774e2316f45828ab83e3e.
No hosted state was re-read or changed by the local revision.

Before a later run, verify unchanged6/3/3/34 baseline hashes and A/B Free. During the
run distinguish legitimate webhook-journal attempts/lease updates from forbidden
subscription/projection completion on failed verification. A failed attempt is not
permanently processed. Safe same-event retry must yield one processed event/projection;
subsequent duplicate must not fetch provider or change rows. Do not induce incomplete
provider shapes by changing Stripe records; offline HTTP recovery proves this branch.
Use genuine resend only for the separately approved real-provider deduplication test.

Stop on unexpected invoice shapes, nonzero off-Stripe amount, future/mismatched period,
503/retries after evidence should be complete, unexpected charges, B/history changes or
safety flags changing. Capture IDs and request approval for recovery; do not automatically
cancel/pay/edit objects or database rows as a workaround. Account A creation, mapping,
clock/payment fixture, subscription, actual test payment and cleanup each require the
future run's explicit scope. Current authorization permits none of those actions.
