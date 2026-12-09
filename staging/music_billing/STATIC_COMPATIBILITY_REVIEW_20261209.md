# Frontend static-response compatibility review

Base: security checkpoint 68fbebdafdd5fcf755242236c7c56f19d509156a.
Review only: no linked-branch push, deployment, hosted setting change, provider
mutation, authentication attempt, or payment action was performed in this review.

## Evidence and cause

The complete downloaded December 9 hosted log contains five identical ASGI
exceptions. It records Python 3.12.16, Streamlit 1.59.1, Starlette 1.10.0 and
Uvicorn 0.56.0. Each stack enters Streamlit's core static handler, FileResponse,
Streamlit's media-aware gzip responder, then Uvicorn's response-order guard.
There is no billing frontend, Supabase transport or login handler in those stacks.
Request URLs are absent: the original five URLs cannot be recovered from this log.

Read-only HTTP probes independently identified a current failing hosted request:
GET /~/+/favicon.png with Accept-Encoding: gzip returns 500 text/plain.
GET /~/+/ returns 200 HTML. The installed KaTeX WOFF2 route returns 200 on this
host as application/octet-stream, so it does not trigger the excluded-font path.
The public root is a Community Cloud wrapper; its 200 alone does not prove app IO.

Python 3.12.16 was installed in a workspace-isolated Windows environment. With
the same three server package versions, real Uvicorn reproduces the exact error:
RuntimeError: Expected ASGI message 'http.response.start', but got 'http.response.body'.
The request /~/+/static/media/KaTeX_AMS-Regular.BQhdFMY1.woff2 returns 500 when
registered with its standard font/woff2 MIME type; JavaScript returns 200.
Windows does not register WOFF2 by default, so the regression test registers it
explicitly. The PNG/favicon case needs no special MIME registration.

Streamlit 1.59.1 overrides response-start processing and retains the initial
message without invoking Starlette's parent implementation. Starlette 1.10.0
expects that implementation to immediately forward response-start for excluded
MIME types. It forwards subsequent bodies directly. Together these send a body
without a start. The prefixed /~/+/static/... route misses Streamlit's /static/
gzip bypass. Both gzip and identity responders are affected. Uvicorn correctly
rejects the malformed ASGI message sequence; changing Uvicorn is not necessary.

This is an evidenced compatibility failure, not merely a match to a forum report.
The older upstream constructor bug involving Starlette 1.4.0 is a different error.
Streamlit metadata allows starlette>=0.40.0 without an upper bound, so a resolver
accepts the broken combination. A successful dependency check is insufficient.

## Minimal candidate

Add starlette==1.4.1 ONLY to staging/music_billing/requirements.txt. Keep
Streamlit 1.59.1 and all billing code unchanged. Starlette 1.4.1 preserves the
response-start contract used by this Streamlit release and satisfies its metadata.
The backend requirements and Render service are outside this change.

No middleware patch, disabled compression/security option, credential change,
allowlist change, activation setting or SQL migration is proposed. The existing
corrected private allowlist stays on the hosts and is not copied into this report.
The pin is a bounded compatibility workaround, not a claim of indefinite support
or a comprehensive security audit of every older dependency. Re-evaluate it with
a separately reviewed Streamlit upgrade that supports newer responder contracts.

## Verification

Regression matrix uses the installed Streamlit static handler and gzip middleware:
prefixed PNG, WOFF2 and JavaScript with gzip and identity, plus unprefixed font
controls. Starlette 1.10.0: 4 failed, 4 passed (PNG/font prefixed failures).
Starlette 1.4.1: all 8 pass. Real Uvicorn 0.56.0 with the pin returns 200 for
prefixed font, favicon and JavaScript, with zero ASGI RuntimeErrors.
uv pip check passes. The final focused suite includes the original 250 checks
plus the 8 transport regressions, using Python 3.12.16 and the candidate pin.
Final result: **258 passed, no skips or failures, in 13.56 seconds**. Two upstream
test-client deprecation warnings remain (httpx and AnyIO BlockingPortal aliases).
SQL parsing uses pglast; no SQL is executed against a hosted database.

Run from the review worktree using the isolated Python environment:

```text
python -m pytest tests/test_music_frontend_static_transport.py tests/test_music_public_staging_security.py tests/test_music_billing_staging_frontend.py tests/test_monetization_phase2.py tests/test_monetization_customer_ownership.py tests/test_monetization_m2.py tests/test_music_staging.py tests/test_music_billing_shared_install.py tests/test_monetization_entitlements.py tests/test_music_stripe_inspection.py -q -rs --basetemp=.test-tmp-static-complete -p no:cacheprovider
```

The invalid-configuration AppTest and mandatory-policy rejection tests remain
included. Authentication and entitlement tests use mocked providers. Earlier
hosted inspection rendered the signed-out form with disabled billing controls;
neither that nor these static probes establish real A/B sign-in or sign-out.
Those checks still require the existing credentials and a hosted acceptance run.
Do not label this harmless: a 500 may affect an icon today and other excluded
static MIME types on future requests. No evidence implicates billing auth code.

## After separate deployment approval

Fast-forward only the existing staging frontend branch to the reviewed fix.
Preserve private secrets and activation absent/off. Verify runtime/package versions,
the exact failing favicon route returns 200, no new ASGI errors, anonymous controls,
invalid-policy failure, A/B owner reads, sign-out and return-query clearing.
Keep Checkout/Portal disabled and verify Render's three readiness flags remain
false. Webhook setup and any payment transaction require separate approval.

Primary sources:
- https://raw.githubusercontent.com/streamlit/streamlit/1.59.1/lib/streamlit/web/server/starlette/starlette_gzip_middleware.py
- https://raw.githubusercontent.com/Kludex/starlette/1.10.0/starlette/middleware/gzip.py
- https://raw.githubusercontent.com/Kludex/starlette/1.4.1/starlette/middleware/gzip.py
- https://github.com/Kludex/starlette/issues/3414 (distinct older constructor issue)
