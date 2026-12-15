# Paid-access security review - December 15, 2026

LOCAL ONLY. No commit, push, deployment, hosted credential read/change, Stripe object,
Supabase mutation or Account A fixture was performed in this revision. Hosted state
was not re-inspected. Preserve the last verified live rollback source checkpoint:
03fdf7f0c75706f7486774e2316f45828ab83e3e (Render deployment dep-dcg8f8mgekts73e4bfe0).
Webhook stays enabled; Checkout, Portal, client routing and live billing stay disabled.

## Reproductions and corrections

Original offline mapped Music/send_invoice regression: an active recognized-price
subscription with open unpaid invoice incorrectly granted Pro before the candidate.
The first candidate fixed that but final review reproduced two further defects:
1. A line starting after its end still produced processed/Pro.
2. An unexpanded PaymentIntent produced processed/Free and permanently processed delivery.

Both paths now fail with BillingUnavailable before subscription/projection completion.
Existing HTTP handling returns503, and fail_delivery leaves the event failed with its
lease released. Retrying the SAME unchanged event after evidence becomes available
completes once; subsequent delivery returns200/result=duplicate without provider reads.

## Complete period authorization

Active Pro requires exactly one recognized subscription item and one positive,
non-proration matching invoice line. Match customer, subscription and exact Price,
then require BOTH line boundaries equal that item's actual current_period_start/end.
Modern item periods are authoritative; legacy top-level periods are used only when
neither item boundary exists. Never mix one item boundary with a fallback boundary.
The access end may separately be shortened by cancel_at; payment still must prove
the complete actual billing period, not just that shortened access end.

Timestamps must be positive integer seconds (not bool/string/float), representable,
ordered start<end, with subscription start no later than backend UTC now. Reject
missing/reversed/future/mismatched/oversized periods. An invoice ending after the
subscription end is insufficient. Do not combine prorations or split lines to infer
full-period payment. Duplicate qualifying lines or recognized items require retry/
manual reconciliation. Unrelated lines cannot establish access; a full matching line
may coexist with unrelated lines and prorations. Truncated lists remain retryable.

Strict timestamp parsing also protects trials. Only a known-price trial with explicit,
valid, unexpired trial_end can grant Pro, bounded by that end; missing/invalid/expired
trial evidence cannot fall back to a future ordinary subscription period.

## Settlement classification and error recovery

All six existing event types fetch current subscription state under the existing
customer delivery lease. Event status/payment claims never authorize access.
Fresh invoice identity/mode/customer/subscription and payment ownership are verified.
- Fresh draft/open/void/uncollectible invoice: confirmed unpaid, processed Free.
  Partially paid open invoices stay Free.
- Paid invoice: require positive due, sufficient paid, zero remaining and known
  currency; one full matching period line; fully covered InvoicePayment allocations
  backed by expanded succeeded test PaymentIntents for the same customer/currency.
  Each allocation must be <= amount_received. Unique PaymentIntent IDs and exact
  allocation total == invoice amount_paid prevent duplicate coverage inflation.
- Zero/credits-only, explicit paid_out_of_band or amount_paid_off_stripe>0, legacy
  charge-only and PaymentRecord funding are excluded by policy and reconcile Free.
  Mixed credits are not a general supported settlement policy; no credit fixture is
  included in the Account A plan. Multiple partial allocations can authorize only
  once the invoice is fully settled and all eligible allocations cover its paid total.
- Missing/unexpanded/unknown/truncated/inconsistent evidence, stale previous-period
  invoices, ambiguous periods or insufficient PaymentIntent coverage: retryable503,
  no completed projection/subscription, event not permanently marked processed.
- Identity/mode/ownership conflicts also fail through existing503 reconciliation path.
- Provider outage/transport failure does not complete delivery. Existing handler may
  return500 for unexpected transport exceptions; both500/503 are non-success responses.
  No exception includes provider credentials or raw provider response bodies.

Failed reconciliation may create/update its event attempt and lease bookkeeping in a
future hosted run. It does not mean zero writes to the webhook journal. Subscription
and entitlement projection completion remain atomic through unchanged existing RPCs.
A previous valid stored Pro entitlement can remain until its ALREADY authorized expiry
while verification is unavailable; it cannot gain or extend access, and normal expiry
still returns Free. Fresh confirmed-unpaid state explicitly projects Free.

Old/out-of-order notifications reconcile fresh current provider state. A canceled
current subscription cannot be revived by an old paid/created event. Processed
identical duplicates still bypass provider fetching; event identity conflicts fail.

## Exact pinned API contract review

Pinned constant remains2026-10-28.endive. Public references were fetched with Stripe
CLI1.55.8 using explicit api-version=2026-10-28.endive (no private API/object reads).
Reviewed:
- https://docs.stripe.com/api/invoice-payment/object?api-version=2026-10-28.endive&query=payment
- https://docs.stripe.com/api/invoice-payment/list?api-version=2026-10-28.endive
- https://docs.stripe.com/api/invoices/object?api-version=2026-10-28.endive
- https://docs.stripe.com/api/subscription_items/object?api-version=2026-10-28.endive
- https://docs.stripe.com/api/invoice-line-item/object?api-version=2026-10-28.endive&query=period

InvoicePayment invoice links the payment allocation to the exact invoice;
payment.type discriminates payment_intent/charge/payment_record. amount_paid is
nullable until paid and reflects this invoice's allocation, potentially less than
PaymentIntent.amount_received when attached to multiple invoices. Current payment
statuses are open/paid/canceled. Invoice line period represents service coverage;
invoice-level period_start/end must not substitute for the item's service period.

Gateway uses GET invoices/:id with expand[]=amount_paid_off_stripe (this field is
includable and absent by default), then for paid invoices GET invoice_payments with
invoice=:id, limit=100, expand[]=data.payment.payment_intent. Both requests use the
pinned Stripe-Version, HTTPS, redirects disabled and existing15s timeout. The invoice
is fetched fresh rather than trusted from an expanded webhook payload. Modern
pricing.price_details.price and parent.subscription_item_details.subscription are
supported alongside legacy shapes.

Documentation and mocked HTTP contract are verified, but live successful-payment
response shapes, expansion permissions and genuine retry/redelivery remain unproven
until a separately approved isolated hosted test. No claim of live validation here.

## Exact seven-file candidate scope

- monetization_billing.py: payment flag/default-false derivation, strict timestamps,
  bounded trials, current invoice/period/funding verification and retry classification.
- monetization_service.py: read-only invoice/InvoicePayment gateway method/expansions.
- tests/test_monetization_m2.py: synthetic funded invoices, explicit period start/type.
- tests/test_monetization_phase2.py: complete item period fixture, distinct invoice IDs,
  missing-period retry expectation.
- tests/test_music_paid_access.py:98 focused offline tests including HTTP recovery.
- docs/MUSIC_PAID_ACCESS_FIX_20261215.md: this review.
- docs/MUSIC_ACCOUNT_A_PAID_LIFECYCLE_PLAN_20261215.md: revised approval-gated plan.

No deployment/env/client routing/SQL/permission/credential change. Other pre-existing
untracked audit artifacts in this worktree are excluded. Review worktree HEAD remains
4c2a060925df69bcae119166f8c886a8f7dec992; do not deploy that audit history wholesale.
A future approved deployment must isolate these seven files on the verified linked
staging branch baseline without unrelated changes or force-pushing.

payment_verified remains backend-internal. Existing JSON RPC serialization ignores
unknown keys when populating the installed table type. No schema/grant migration is
needed. Existing stored rows are not retroactively reverified on source deployment.
Historical fixtures must remain untouched; no direct privileged RPC may force Pro.

## Validation and remaining limits

302 PASSED in8.39s across the10 billing/security modules;98 focused paid-access cases.
git diff --check passed. Network sentinel forbids requests in focused regressions;
the HTTP test exercises the local ASGI handler using synthetic signatures only.

New coverage includes invalid/missing/reversed/future/excess periods, item precedence,
duplicate items/lines, prorations, stale renewal evidence, incomplete payment fields,
unexpanded-then-expanded SAME event503->200 processed->200 duplicate, expired cached
access, confirmed partial/unpaid failure, recovery, old paid notification after cancel,
legacy/non-Stripe funding exclusion and unchanged unrelated synthetic history.
Existing suite covers leases, atomic failures, ownership, signatures, installed SQL
invariants, session gates and public staging boundary. No test touches hosted records.

Remaining limits: unsupported paid shapes may retry until repaired/manual review;
pagination is rejected rather than fetched. API reads are sequential provider snapshots,
not a cross-resource Stripe transaction. Refund/dispute revocation is outside this
narrow fix and must be reviewed before production activation. No tax settings changed;
tax policy remains a separate prerequisite before any real billing rollout.

IMPORTANT: advancing a Stripe test clock beyond backend real UTC makes the new period
future dated, which this policy deliberately rejects. Do not bypass the guard or change
backend time. The lifecycle plan now requires real-time renewal/cancellation, or separate
review/approval of a trusted, isolated clock-time design before accelerated tests.

Local code is ready for staging deployment review, NOT deployed and not authorization
to create lifecycle fixtures. Reverify live SHA/linked branch, health/safety flags,
Free/Auto-Deploy OFF and full billing baseline6/3/3/34 before any approved deployment;
require unchanged hashes afterward. Preserve03fdf7f0 as rollback (not the old pre-gate
backend). Stop and request approval for hosted actions.
