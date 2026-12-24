#!/usr/bin/env python3
"""Test-only Streamlit shell for browser acceptance of the Teacher & Student Center.

Why this exists: ``render_education_center`` takes the signed-in account from the *verified*
session (``_edu_dev_account``), which a real deployment fills from Supabase Auth. Acceptance
testing has to be several different fictional people inside one unattended run, with no Supabase
project, no live account and no spending -- so this shim sets that one session value from a query
parameter and then calls the real renderer.

It is **not** product code and is never shipped: it lives under ``edu/tests``. The route it opens
exists only because ``edu_store.dev_identity_allowed()`` says so, and that opt-in is refused
outright whenever real sign-in is enabled, so this cannot become an impersonation route on a
deployment. Everything below the identity line is the production shell, unmodified: the same
``render_education_center`` the music app calls, dispatching to the same teacher and student
centers.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="Center (acceptance shim)", page_icon="AC", layout="wide")


def _fatal(message: str) -> None:
    st.error(message)
    st.stop()


import edu_store as store  # noqa: E402

if not store.feature_enabled():
    _fatal("EDU_FEATURE_ENABLED is not set.")
if not os.environ.get("EDU_DB_URL"):
    _fatal("EDU_DB_URL is not set.")
if not store.dev_identity_allowed():
    _fatal("EDU_DEV_IDENTITY is not set, or real sign-in is enabled.")

# The same loopback refusal the demo app carries. This shim will happily become any fictional
# account, so it must not be reachable from a network.
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
try:
    from streamlit import config as _st_config

    _bind = str(_st_config.get_option("server.address") or "")
except Exception:  # pragma: no cover
    _bind = ""
if _bind not in LOOPBACK:
    _fatal(f"This shim must bind to 127.0.0.1 only (server.address={_bind or 'unset'}).")


def _account_from_url() -> str:
    try:
        value = st.query_params.get("acct", "")
    except Exception:  # pragma: no cover - older Streamlit
        params = st.experimental_get_query_params()
        value = (params.get("acct") or [""])[0]
    return str(value or "").strip()


account = _account_from_url()
if account:
    # Changing the account must not carry the previous person's widget state with it, or a stale
    # key would make one account's form look like another's.
    if str(st.session_state.get("_edu_dev_account") or "") != account:
        for key in [k for k in list(st.session_state.keys()) if str(k).startswith("edu_")]:
            del st.session_state[key]
        st.session_state["_edu_dev_account"] = account

st.caption(f"acceptance shim · acct={st.session_state.get('_edu_dev_account') or '(none)'}")

from edu_center_ui import render_education_center  # noqa: E402

render_education_center(st, st.session_state)
