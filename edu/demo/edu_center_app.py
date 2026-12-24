#!/usr/bin/env python3
"""Teacher & Student Center — isolated demonstration app.

Run against the local database that ``bootstrap_local_db.py`` creates. It is a thin shell: the
account switcher, a banner saying this is a demonstration, and then the real Teacher Center and
Student Center renderers from ``edu_center_ui``, talking to the real schema through ``edu_store``.

The account switcher only works because ``EDU_DEV_IDENTITY=1`` is set and real sign-in is off. On a
deployment with sign-in enabled, ``edu_store.resolve_identity`` refuses a page-supplied account
outright, so this switcher cannot exist there — which is the point of it being a separate demo entry
rather than a mode of the real app.

    streamlit run edu/demo/edu_center_app.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import streamlit as st  # noqa: E402

import edu_store as store  # noqa: E402
from edu_center_ui import render_student_center, render_teacher_center  # noqa: E402

DEMO_ACCOUNTS = [
    ("11111111-1111-4111-8111-111111111111", "Ms. Harper (Teacher A)"),
    ("22222222-2222-4222-8222-222222222222", "Mr. Oyelaran (Teacher B)"),
    ("33333333-3333-4333-8333-333333333333", "Alex Rivera (Student A)"),
    ("44444444-4444-4444-8444-444444444444", "Jamie Lin (Student B)"),
    ("55555555-5555-4555-8555-555555555555", "Sam Patel (Student C)"),
    ("66666666-6666-4666-8666-666666666666", "Dana Reed (Administrator)"),
]

st.set_page_config(page_title="Teacher & Student Center (demo)", page_icon="🎓", layout="wide")


def _fatal(message: str) -> None:
    st.error(message)
    st.stop()


if not store.feature_enabled():
    _fatal("EDU_FEATURE_ENABLED is not set. The Teacher & Student Center is off by default.")
if not os.environ.get("EDU_DB_URL"):
    _fatal(
        "EDU_DB_URL is not set. Run `python edu/demo/bootstrap_local_db.py <folder>` first and "
        "export the variables it prints."
    )
if not store.dev_identity_allowed():
    _fatal(
        "EDU_DEV_IDENTITY is not set, or real sign-in is enabled. The fictional-account switcher "
        "is only available in isolated development."
    )
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
try:
    from streamlit import config as _st_config

    _bind = str(_st_config.get_option("server.address") or "")
except Exception:  # pragma: no cover - older Streamlit builds
    _bind = ""
if _bind not in LOOPBACK:
    # Streamlit's default is every interface (0.0.0.0 and [::]), measured. The database is
    # loopback-only, but the app is not, and this app carries a switcher that lets whoever opens it
    # become any fictional teacher or student. On a shared network that is reachable by anyone on
    # the subnet.
    #
    # The flag is what stops it binding; this check only stops the app being *usable* if the flag is
    # forgotten, since by now the socket is already open. Belt and braces, not a substitute.
    _fatal(
        "This demonstration must bind to 127.0.0.1 only.\n\n"
        f"Current `server.address`: `{_bind or 'unset — Streamlit listens on every interface'}`\n\n"
        "Restart it with:\n\n"
        f"    {sys.executable} -m streamlit run edu/demo/edu_center_app.py "
        "--server.address 127.0.0.1\n\n"
        "The account switcher below would otherwise be reachable from your local network."
    )
try:
    import psycopg2  # noqa: F401
except ImportError:
    # Checked here rather than left to the first query, so the cause is named instead of appearing
    # as "psycopg2 is required for the postgres backend" from somewhere deep in edu_store.
    _fatal(
        f"This Streamlit process has no psycopg2, so it cannot reach the database.\n\n"
        f"Interpreter running the app: `{sys.executable}`\n\n"
        f"Install the driver into **this** interpreter and restart:\n\n"
        f"    {sys.executable} -m pip install psycopg2-binary\n\n"
        "A `streamlit` on PATH may be a different interpreter from the one the bootstrap used. "
        "Launching with `<interpreter> -m streamlit run ...` keeps the two the same."
    )

st.warning(
    "**Demonstration environment.** Fictional adult accounts, a local database, no Supabase project "
    "and no real student data. The account switcher below exists only because this is isolated "
    "development — on a deployment with sign-in enabled the store refuses a page-supplied account.",
    icon="🧪",
)

with st.sidebar:
    st.markdown("### Signed in as")
    account = st.selectbox(
        "Fictional account", DEMO_ACCOUNTS, format_func=lambda a: a[1], key="edu_demo_account"
    )
    auth_user_id = account[0]
    st.caption(f"`{auth_user_id}`")
    st.divider()

    try:
        members = store.my_members(auth_user_id)
    except Exception as exc:  # noqa: BLE001
        members = []
        st.error(str(exc))

    if members:
        st.markdown("**Educational roles**")
        for m in members:
            st.caption(f"{m['role']} · {m['status']}")
    else:
        st.caption("No educational role on this account.")
    st.divider()
    st.caption(
        "Roles are granted explicitly. Having a Music Practice Coach account does not make "
        "somebody a teacher or a student."
    )

roles = {m["role"] for m in members if m["status"] == "active"}

if not roles:
    st.info(
        "This account has no educational role yet. A student gets one by accepting a teacher's "
        "invitation; switch to a teacher account to create one."
    )
    st.stop()

views = []
if "teacher" in roles:
    views.append("Teacher Center")
if "student" in roles:
    views.append("Student Center")
if "school_admin" in roles:
    views.append("Administrator")

view = st.radio("View", views, horizontal=True, key="edu_demo_view") if len(views) > 1 else views[0]

app_base = os.environ.get("EDU_APP_BASE_URL", "https://example.invalid/music")

if view == "Teacher Center":
    render_teacher_center(auth_user_id, app_base_url=app_base)
elif view == "Student Center":
    render_student_center(
        auth_user_id,
        app_base_url=app_base,
        student_workspace_id="u" + auth_user_id.replace("-", "")[:20],
    )
else:
    st.header("Administrator")
    st.info(
        "School administration is Phase 6 and is not built. By design an administrator will see "
        "participation counts for their own institution only — never practice detail, and never "
        "another institution. The policies already refuse them everything else: this account can "
        "read no evidence, no attempts and no submissions."
    )
    try:
        with store.as_account(auth_user_id) as cur:
            cur.execute("select count(*) as n from edu_evidence")
            visible = cur.fetchone()["n"]
        st.success(f"Evidence rows visible to this administrator: {visible} (expected 0).")
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
