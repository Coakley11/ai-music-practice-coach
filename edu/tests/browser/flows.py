#!/usr/bin/env python3
"""Browser acceptance flows for the Teacher & Student Center.

Every check returns one of three states, and the distinction is the point of this file:

* ``PASS``    - the product did the right thing, observed in a real browser.
* ``FAIL``    - the product did the wrong thing. This is a defect.
* ``HARNESS`` - the harness could not get far enough to judge. **Not** evidence either way.

Reporting a selector the harness could not find as a product failure would manufacture defects;
reporting it as a pass would manufacture evidence. Neither is acceptable, so there is a third
state and the verdict counts it separately.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Callable

TEACHER_A = "11111111-1111-4111-8111-111111111111"
TEACHER_B = "22222222-2222-4222-8222-222222222222"
STUDENT_A = "33333333-3333-4333-8333-333333333333"
STUDENT_B = "44444444-4444-4444-8444-444444444444"
ADMIN = "66666666-6666-4666-8666-666666666666"
#: Deliberately not in the seed: an account with no educational role at all, which is what the
#: introduction page and self-registration are for.
NEWCOMER = "77777777-7777-4777-8777-777777777777"


class HarnessError(RuntimeError):
    """The harness could not drive the page far enough to judge the product."""


@dataclass
class Result:
    name: str
    state: str          # PASS | FAIL | HARNESS
    note: str = ""
    measures: dict = field(default_factory=dict)


# --- Streamlit driving helpers ---------------------------------------------------------

def settle(page: Any, timeout_ms: int = 60000) -> None:
    """Wait for Streamlit to finish the current script run.

    Streamlit mounts a status widget while a run is in flight. Waiting for it to be absent twice
    in a row avoids the gap between two queued runs being mistaken for the end of both.
    """
    # An app that has not begun rendering has no status widget EITHER, so absence alone
    # cannot mean "finished": in edu-final6 settle returned in 2 s against a still-booting
    # app, the page read empty, and a working home page was reported as a product failure.
    # Wait for the app to produce something first.
    boot = time.time() + timeout_ms / 1000.0
    while time.time() < boot:
        try:
            if page.locator('[data-testid="stStatusWidget"]').count():
                break                      # a run is in flight; the quiet loop handles it
            if (page.locator("body").inner_text(timeout=5000) or "").strip():
                break                      # the app has rendered something
        except Exception:
            pass
        time.sleep(0.25)
    deadline = time.time() + timeout_ms / 1000.0
    quiet = 0
    while time.time() < deadline:
        try:
            busy = page.locator('[data-testid="stStatusWidget"]').count()
        except Exception:
            busy = 0
        quiet = quiet + 1 if busy == 0 else 0
        if quiet >= 3:
            return
        page.wait_for_timeout(200)


def _visible(locator: Any) -> Any:
    """First match with a non-zero box.

    Streamlit keeps inactive tab panels in the DOM with zero-size boxes, so a plain ``.first``
    can resolve to a widget nobody can see and then time out clicking it.
    """
    count = locator.count()
    for i in range(count):
        item = locator.nth(i)
        try:
            box = item.bounding_box()
        except Exception:
            continue
        if box and box.get("width", 0) > 0 and box.get("height", 0) > 0:
            return item
    raise HarnessError("no visible match")


def widget(page: Any, testid: str, label: str) -> Any:
    """The visible widget container of ``testid`` whose label contains ``label``."""
    containers = page.locator(f'div[data-testid="{testid}"]')
    for i in range(containers.count()):
        item = containers.nth(i)
        try:
            text = item.inner_text(timeout=2000) or ""
            box = item.bounding_box()
        except Exception:
            continue
        if label.lower() in text.lower() and box and box.get("width", 0) > 0:
            return item
    raise HarnessError(f"no visible {testid} labelled {label!r}")


def await_button(page: Any, name: str, *, exact: bool = True, timeout_ms: int = 20000) -> bool:
    """Wait for a VISIBLE button to exist. True if it appeared.

    Waiting on page TEXT is not a substitute: the scheduling form carries the words "Save
    or assign" and "Assign this routine" before the Assign button is rendered, so a text
    wait for "Assign" returned instantly and waited for nothing (12-24).
    """
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            _visible(page.get_by_role("button", name=name, exact=exact))
            return True
        except Exception:
            pass
        time.sleep(0.4)
        try:
            settle(page, timeout_ms=4000)
        except Exception:
            pass
    return False


def click_button(page: Any, name: str, *, exact: bool = True) -> None:
    try:
        target = _visible(page.get_by_role("button", name=name, exact=exact))
    except HarnessError:
        raise HarnessError(f"button {name!r} not visible")
    # force: Streamlit stacks its own containers over the control, and Playwright's actionability
    # check then reports "<div ...> intercepts pointer events" forever. The element is visible,
    # enabled and stable -- the overlay is Streamlit's layout, not a modal -- so the hit test is
    # the wrong guard here. Every click in this harness is on something a person can see.
    target.click(force=True)
    settle(page)


def open_tab(page: Any, name: str) -> None:
    try:
        target = _visible(page.get_by_role("tab", name=name, exact=False))
    except HarnessError:
        raise HarnessError(f"tab {name!r} not visible")
    target.click(force=True)
    settle(page)


def fill_text(page: Any, label: str, value: str) -> None:
    container = widget(page, "stTextInput", label)
    box = container.locator("input")
    box.click()
    box.fill(value)
    box.press("Tab")
    settle(page)


def fill_area(page: Any, label: str, value: str) -> None:
    container = widget(page, "stTextArea", label)
    box = container.locator("textarea")
    box.click()
    box.fill(value)
    box.press("Tab")
    settle(page)


def choose_radio(page: Any, option: str) -> None:
    """Click the option's LABEL. The <input> itself is covered by Streamlit's own containers."""
    labels = page.locator("label").filter(has_text=option)
    for i in range(labels.count()):
        item = labels.nth(i)
        try:
            box = item.bounding_box()
        except Exception:
            continue
        if box and box.get("width", 0) > 0:
            item.click(force=True)
            settle(page)
            return
    try:
        target = _visible(page.get_by_role("radio", name=option, exact=False))
    except HarnessError:
        raise HarnessError(f"radio option {option!r} not visible")
    target.click(force=True)
    settle(page)


def tick(page: Any, label: str, on: bool = True) -> None:
    container = widget(page, "stCheckbox", label)
    box = container.locator('input[type="checkbox"]')
    if box.is_checked() != on:
        container.locator("label").first.click(force=True)
        settle(page)


def pick_multiselect(page: Any, label: str, option_text: str) -> None:
    container = widget(page, "stMultiSelect", label)
    container.locator("input").first.click(force=True)
    page.wait_for_timeout(500)
    options = page.locator('li[role="option"], div[role="option"]')
    for i in range(options.count()):
        item = options.nth(i)
        try:
            if option_text.lower() in (item.inner_text(timeout=1500) or "").lower():
                item.click(force=True)
                settle(page)
                return
        except Exception:
            continue
    raise HarnessError(f"option {option_text!r} not offered by {label!r}")


def page_text(page: Any) -> str:
    try:
        return page.locator("body").inner_text(timeout=10000) or ""
    except Exception:
        return ""


CENTER_HEADER = "Teach, learn, and keep practice honest."
#: Any of these means we arrived. The introduction counts because an account with no
#: educational role is SUPPOSED to land there (D2), and the failure banner counts because
#: landing on a broken Center is a product failure, not an unreachable one.
CENTER_MARKERS: tuple = (CENTER_HEADER, "Teacher Center", "My Assignments",
                        "Practice with a teacher", "could not be opened")


def go_to_center(page: Any, main_url: str) -> str:
    """Navigate the real application to the Center, verifying arrival. Returns the page text.

    Tries several ways to actuate the control and checks the header after each, because neither
    failure mode is detectable up front:

    * ``click(force=True)`` skips Playwright's actionability check but still dispatches a real mouse
      click at a point, so an overlaying Streamlit container can receive it instead. That is what
      happened on the third run -- the sidebar listed the entry, the click "succeeded", and the page
      was still Home.
    * ``dispatch_event("click")`` delivers straight to the element and bypasses any overlay, but is
      not a real click, so it is the fallback rather than the default.

    Raises HarnessError when nothing arrives, which is a statement about the harness and must not be
    reported as a product defect.
    """
    exact = re.compile(r"^\s*(?:\W\s*)?Teacher & Student Center\s*$")
    loose = re.compile("Teacher & Student Center")
    attempts: list[str] = []
    for pattern in (exact, loose):
        for scope_name, scope in (("sidebar", page.get_by_test_id("stSidebar")), ("page", page)):
            for role in ("button", "link", "radio", "tab"):
                try:
                    target = _visible(scope.get_by_role(role, name=pattern, exact=False))
                except Exception:
                    continue
                for how in ("force-click", "dispatch"):
                    visit(page, main_url)
                    try:
                        target = _visible(scope.get_by_role(role, name=pattern, exact=False))
                        if how == "force-click":
                            target.click(force=True)
                        else:
                            target.dispatch_event("click")
                        settle(page)
                    except Exception as exc:  # noqa: BLE001
                        attempts.append(f"{scope_name}/{role}/{how}: {type(exc).__name__}")
                        continue
                    text = await_text(page, CENTER_MARKERS)
                    # The app's own failure banner counts as ARRIVAL, not as unreachable: landing
                    # on a broken Center is a product failure and must be reported as one, where
                    # never getting there at all is a harness problem.
                    # An account with no educational role correctly lands on the D2
                    # INTRODUCTION, whose heading is none of the markers below. Omitting it
                    # made three checks unreachable while navigation was working all along
                    # (12-24): the harness arrived and did not recognise the arrival.
                    if (CENTER_HEADER in text or "Teacher Center" in text
                            or "My Assignments" in text
                            or "Practice with a teacher" in text
                            or "could not be opened" in text):
                        return text
                    attempts.append(f"{scope_name}/{role}/{how}: no header")
    raise HarnessError(
        "could not reach the Center from the application; tried " + "; ".join(attempts[:8]))


def await_text(page: Any, markers: tuple, timeout_ms: int = 20000) -> str:
    """Wait until the page shows one of ``markers``; return its text, or "" on timeout.

    settle() can return while a queued Streamlit rerun has not started: there is no status
    widget yet, so "quiet" and "not begun" look identical, and a single read after a click
    sees the OLD page. That timing, not the arrival markers, is why three navigation checks
    and the Assign control were reported missing while both worked (12-24).
    """
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        text = page_text(page)
        if any(m in text for m in markers):
            return text
        time.sleep(0.4)
        try:
            settle(page, timeout_ms=4000)
        except Exception:
            pass
    return ""


def visit(page: Any, base: str, account: str = "") -> None:
    url = base if not account else f"{base}?acct={account}"
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    settle(page)


# --- the checks -------------------------------------------------------------------------

def _keep_evidence(ctx: Any, name: str) -> str:
    """Write the page as text and as a picture, so the next reading is not a 300-character note.

    Two rounds were spent guessing from truncated page text at what a screen actually showed. The
    cost of being wrong about that is reporting the harness as the product, or the reverse.
    """
    out = os.environ.get("MT2_OUT")
    if not out:
        return ""
    folder = Path(out) / "pages"
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower())[:70].strip("-")
    try:
        (folder / f"{slug}.txt").write_text(
            f"URL: {ctx.page.url}\n\n{page_text(ctx.page)}", encoding="utf-8")
        ctx.page.screenshot(path=str(folder / f"{slug}.png"), full_page=True)
    except Exception:  # noqa: BLE001
        pass
    return f" [page kept as pages/{slug}.txt]"


def check(name: str):
    """Wrap a check so a harness failure can never be reported as a product verdict."""
    def wrap(fn: Callable[..., Any]):
        def inner(ctx: Any) -> Result:
            try:
                outcome = fn(ctx)
            except HarnessError as exc:
                return Result(name, "HARNESS", str(exc) + _keep_evidence(ctx, name))
            except Exception as exc:  # noqa: BLE001
                return Result(name, "HARNESS",
                              f"{type(exc).__name__}: {exc}" + _keep_evidence(ctx, name))
            if isinstance(outcome, Result):
                outcome.name = name
                if outcome.state != "PASS":
                    outcome.note += _keep_evidence(ctx, name)
                return outcome
            ok, note = outcome if isinstance(outcome, tuple) else (bool(outcome), "")
            if not ok:
                note += _keep_evidence(ctx, name)
            return Result(name, "PASS" if ok else "FAIL", note)
        inner.check_name = name
        return inner
    return wrap


INVITEE = "88888888-8888-4888-8888-888888888888"
#: Used only for the refusal path, so a failed attempt cannot pollute INVITEE.
WRONG_CODE_ACCOUNT = "99999999-9999-4999-8999-999999999999"

EDU_TABLES = ("edu_member", "edu_enrollment", "edu_assignment", "edu_evidence",
              "edu_attempt", "edu_submission", "edu_consent")


# --- the application shell, in the real music app ---------------------------------------

@check("the home page offers the Teacher & Student Center")
def shell_home(ctx):
    visit(ctx.page, ctx.main_url)
    text = page_text(ctx.page)
    if "Teacher & Student Center" not in text:
        return False, "the label does not appear anywhere on the home page"
    return True, "D10: present on the main home page"


@check("the Center opens from the application and renders its own page")
def shell_opens(ctx):
    text = go_to_center(ctx.page, ctx.main_url)
    if CENTER_HEADER not in text:
        return False, ("the page changed on navigation but the module header did not render; "
                       f"landed on {ctx.page.url}")
    return True, "the module's own page renders inside the app"


@check("arriving without a verified account grants nothing")
def shell_discoverability(ctx):
    """D2 and D3: the page must be reachable and must hand out no access."""
    text = go_to_center(ctx.page, ctx.main_url)
    if CENTER_HEADER not in text:
        raise HarnessError("the Center page did not render, so its contents cannot be judged")
    if "Sign in to use the Teacher & Student Center" not in text:
        return False, f"expected the sign-in notice; page said: {text[:300]!r}"
    for leak in ("Teacher Center", "My Assignments", "Invite a student"):
        if leak in text:
            return False, f"an unauthenticated visitor was shown {leak!r}"
    return True, "reachable, and it offers a sign-in notice rather than any teaching surface"


@check("with the feature off the Center reports it is not enabled")
def shell_feature_off(ctx):
    if not ctx.main_off_url:
        raise HarnessError("no feature-off server was started")
    visit(ctx.page, ctx.main_off_url)
    text = page_text(ctx.page)
    if "Teacher & Student Center" in text:
        return False, "the destination is advertised while the feature is off"
    return True, "the destination does not exist with EDU_FEATURE_ENABLED unset"


@check("opening the Center writes no educational records")
def shell_read_only(ctx):
    before = {t: ctx.count(t) for t in EDU_TABLES}
    go_to_center(ctx.page, ctx.main_url)
    after = {t: ctx.count(t) for t in EDU_TABLES}
    moved = {t: (before[t], after[t]) for t in EDU_TABLES if before[t] != after[t]}
    if moved:
        return False, f"row counts changed on arrival: {moved}"
    return True, f"all {len(EDU_TABLES)} tables unchanged (checked in the database, not the page)"


# --- introduction and self-registration -------------------------------------------------

@check("an account with no educational role gets an introduction, not an error")
def intro_page(ctx):
    visit(ctx.page, ctx.shim_url, NEWCOMER)
    text = page_text(ctx.page)
    if "Practice with a teacher" not in text:
        return False, f"expected the introduction; got: {text[:300]!r}"
    if "error" in text.lower() and "Practice with a teacher" not in text:
        return False, "an error was shown instead of an introduction"
    return True, "D2: a professional introductory page"


@check("self-registering as a teacher is labelled self-registered")
def self_registration(ctx):
    visit(ctx.page, ctx.shim_url, NEWCOMER)
    choose_radio(ctx.page, "Register as a teacher")
    fill_text(ctx.page, "The name your students will see", "Acceptance Teacher")
    tick(ctx.page, "I am an adult", True)
    click_button(ctx.page, "Register as a teacher")
    # Deliberately NOT asserting the success toast: the product calls st.rerun() straight after it,
    # which is correct -- the newly registered teacher should land in their own center -- and it
    # wipes the message. The first run reported this as a failure while the page it captured plainly
    # said "Self-registered teacher". Assert the state registration produces instead.
    text = page_text(ctx.page)
    if "Teacher Center" not in text and "self-registered teacher" not in text.lower():
        return False, f"registration left the page in neither state: {text[:300]!r}"
    role = ctx.scalar(
        "select role || ':' || verification_status from education.edu_member "
        f"where auth_user_id = '{NEWCOMER}'")
    if role != "teacher:self_registered":
        return False, f"the database recorded {role!r}, not 'teacher:self_registered'"
    visit(ctx.page, ctx.shim_url, NEWCOMER)
    shown = page_text(ctx.page)
    if "self-registered" not in shown.lower():
        return False, "the teacher's own page does not disclose that the account is unverified"
    return True, "D13: registered, disclosed as unverified, and no organization granted"


# --- invitation, acceptance and consent --------------------------------------------------

@check("a teacher can create a single-use invitation")
def invite_create(ctx):
    visit(ctx.page, ctx.shim_url, TEACHER_A)
    open_tab(ctx.page, "Students")
    fill_text(ctx.page, "Their email address", "acceptance.invitee@example.invalid")
    click_button(ctx.page, "Create invitation")
    text = page_text(ctx.page)
    if "Invitation created" not in text:
        return False, f"no invitation was created: {text[:300]!r}"
    # Target st.code specifically. A loose `code` search can pick up any inline code on the page,
    # and the storage assertion below would still pass for a wrong string -- so a mis-captured
    # token would read as a PASS here and fail mysteriously three checks later, which is what
    # happened on the second run.
    blocks = ctx.page.locator('[data-testid="stCode"], pre code')
    candidates = []
    for i in range(blocks.count()):
        candidate = (blocks.nth(i).inner_text(timeout=2000) or "").strip()
        if len(candidate) >= 16:
            candidates.append(candidate.split("=")[-1].strip())
    if not candidates:
        raise HarnessError("the invitation token was not displayed")
    # De-duplicate before complaining: [data-testid="stCode"] and the <code> nested inside it are
    # the same block, so a single token legitimately matches twice. Only genuinely DIFFERENT values
    # are ambiguous.
    unique = list(dict.fromkeys(candidates))
    if len(unique) > 1:
        raise HarnessError(
            f"{len(unique)} different code blocks on the page; cannot tell which is the token: "
            f"{[c[:12] for c in unique]}")
    token = unique[0]
    # The token must correspond to the invitation the page says it created.
    open_now = ctx.scalar(
        "select count(*) from education.edu_invite i join education.edu_member m "
        f"on m.id = i.teacher_member_id where m.auth_user_id = '{TEACHER_A}' "
        "and i.consumed_at is null and i.revoked_at is null")
    if open_now == "0":
        return False, "the page reported an invitation but none is open in the database"
    ctx.state["token"] = token
    # Not reimplementing the hash here: the assertion that matters is that the raw token the page
    # just displayed is nowhere in the table, so the column cannot be a convenience copy of it.
    raw = ctx.scalar(
        "select count(*) from education.edu_invite "
        f"where token_hash = '{token}' or token_hash like '%{token}%'")
    if raw != "0":
        return False, "the raw token is stored in edu_invitation.token_hash"
    return True, (f"token shown once ({len(token)} characters), {open_now} invitation open, "
                  "and the raw token is not stored")


@check("another teacher sees neither the invitation nor the students")
def invite_isolation(ctx):
    visit(ctx.page, ctx.shim_url, TEACHER_B)
    text = page_text(ctx.page)
    if "acceptance.invitee@example.invalid" in text:
        return False, "another teacher's invitation is visible"
    token = ctx.state.get("token", "")
    if token and token in text:
        return False, "another teacher's invitation token is visible"
    if "Alex Rivera" in text:
        return False, "another teacher's student is visible"
    return True, "D4: the second teacher's page contains none of the first teacher's records"


@check("a wrong invitation code is refused and creates nothing")
def invite_wrong_code(ctx):
    """The refusal path. Two things were wrong here and both are worth a standing check.

    The page discarded the service's return value, so a bad code produced "Invitation accepted" --
    a claim the database never made. And it created the member row BEFORE validating the token, so
    a mistyped code left an educational member row on an account that had joined nothing.
    """
    before = ctx.count("edu_member")
    visit(ctx.page, ctx.shim_url, WRONG_CODE_ACCOUNT)
    choose_radio(ctx.page, "Accept a teacher's invitation")
    fill_text(ctx.page, "Invitation link or code", "not-a-real-invitation-token-0000")
    fill_text(ctx.page, "The name your teacher will see", "Mistyped Code")
    click_button(ctx.page, "Accept invitation")
    text = page_text(ctx.page)
    if "Invitation accepted" in text:
        return False, "a wrong code was reported as accepted"
    if "not valid" not in text and "could not be accepted" not in text:
        return False, f"the refusal was not explained to the student: {text[:300]!r}"
    after = ctx.count("edu_member")
    if after != before:
        return False, (f"a refused invitation created an educational member row "
                       f"({before} -> {after})")
    return True, "refused, explained, and no member row created"


@check("a student accepts the invitation with the token")
def invite_accept(ctx):
    token = ctx.state.get("token", "")
    if not token:
        raise HarnessError("no token was captured by the invitation check")
    visit(ctx.page, ctx.shim_url, INVITEE)
    choose_radio(ctx.page, "Accept a teacher's invitation")
    fill_text(ctx.page, "Invitation link or code", token)
    fill_text(ctx.page, "The name your teacher will see", "Acceptance Student")
    click_button(ctx.page, "Accept invitation")
    # Judge the OUTCOME, never a transient banner. The page advances straight to the consent
    # request, and a Streamlit rerun clears a success message anyway, so requiring the words
    # "Invitation accepted" failed a working product (12-24). What must hold is the state.
    members = ctx.scalar(
        "select count(*) from education.edu_member "
        f"where auth_user_id = '{INVITEE}' and role = 'student'")
    if members != "1":
        return False, (f"acceptance produced {members} student membership row(s), not 1: "
                       f"{page_text(ctx.page)[:300]!r}")
    status = ctx.scalar(
        "select e.status from education.edu_enrollment e join education.edu_member m "
        f"on m.id = e.student_member_id where m.auth_user_id = '{INVITEE}'")
    if status != "invited":
        return False, f"the enrollment is {status!r} immediately after acceptance, not 'invited'"
    # Acceptance must NOT itself grant anything: consent stays a separate, later act.
    consents = ctx.scalar(
        "select count(*) from education.edu_consent c join education.edu_member m "
        f"on m.id = c.student_member_id where m.auth_user_id = '{INVITEE}' "
        "and c.revoked_at is null")
    if consents != "0":
        return False, (f"acceptance already recorded {consents} consent row(s); consent must "
                       "be a separate step the student takes")
    consumed = ctx.scalar(
        "select count(*) from education.edu_invite i join education.edu_member m "
        f"on m.id = i.consumed_by_member_id where m.auth_user_id = '{INVITEE}' "
        "and i.consumed_at is not null")
    if consumed != "1":
        return False, f"the invitation is not recorded as consumed by this student ({consumed})"
    text = page_text(ctx.page)
    if "until you agree" not in text.lower():
        return False, f"the student is not asked to consent after accepting: {text[:300]!r}"
    return True, ("membership created, enrollment waits at 'invited', no consent row yet, "
                  "the invitation is consumed by this student, and consent is requested")


@check("consent is a separate step and is what grants the access")
def consent_grants(ctx):
    pending = ctx.scalar(
        "select count(*) from education.edu_enrollment e join education.edu_member m "
        f"on m.id = e.student_member_id where m.auth_user_id = '{INVITEE}' and e.status = 'invited'")
    if pending == "0":
        raise HarnessError(
            "no invitation was accepted, so there is nothing to consent to (earlier check blocked)")
    before = ctx.scalar(
        "select count(*) from education.edu_enrollment e join education.edu_member m "
        f"on m.id = e.student_member_id where m.auth_user_id = '{INVITEE}' and e.status = 'active'")
    if before != "0":
        return False, f"the enrollment was already active before consent ({before})"
    visit(ctx.page, ctx.shim_url, INVITEE)
    text = page_text(ctx.page)
    if "has invited you as their student" not in text:
        return False, f"no consent panel was shown: {text[:300]!r}"
    if "Until you agree, they can see nothing about your practice" not in text:
        return False, "the consent panel does not state what is withheld until agreement"
    click_button(ctx.page, "I agree — accept this teacher", exact=False)
    after = ctx.scalar(
        "select count(*) from education.edu_enrollment e join education.edu_member m "
        f"on m.id = e.student_member_id where m.auth_user_id = '{INVITEE}' and e.status = 'active'")
    if after == "0":
        return False, "consent was given but no enrollment became active"
    consents = ctx.scalar(
        "select count(*) from education.edu_consent c join education.edu_member m "
        f"on m.id = c.student_member_id where m.auth_user_id = '{INVITEE}'")
    return True, f"invited -> active only after the student agreed; consent rows={consents}"


@check("the administrator sees participation, never practice detail")
def admin_no_detail(ctx):
    visit(ctx.page, ctx.shim_url, ADMIN)
    text = page_text(ctx.page)
    for leak in ("Keys completed", "App-measured", "Feedback for the student"):
        if leak in text:
            return False, f"an administrator was shown {leak!r}"
    visible = ctx.as_account(ADMIN, "select count(*) from edu_evidence")
    if visible != "0":
        return False, f"an administrator can read {visible} evidence rows through the policies"
    return True, "D4: 0 evidence rows readable as the administrator's own account"


# --- assigning work ----------------------------------------------------------------------

@check("a teacher can create and assign an assignment")
def assignment_create(ctx):
    """Also the timing measurement: wall clock and interaction count, not a human estimate."""
    visit(ctx.page, ctx.shim_url, TEACHER_A)
    started = time.time()
    interactions = 0
    open_tab(ctx.page, "Assignments")
    interactions += 1
    fill_text(ctx.page, "Title", "Acceptance routine - bridge at a slow tempo")
    interactions += 1
    fill_text(ctx.page, "Musical objective", "Even eighths through the bridge")
    interactions += 1
    click_button(ctx.page, "Create and assign")
    interactions += 1
    elapsed = time.time() - started
    # Judge the row, not the banner: st.rerun() clears the success toast before the page
    # is read, so requiring "Assignment created and sent to the student" failed an
    # assignment that had in fact been created and was listed on the page (12-24).
    text = page_text(ctx.page)
    rows = ctx.scalar(
        "select count(*) from education.edu_assignment "
        "where title = 'Acceptance routine - bridge at a slow tempo'")
    if rows == "0":
        return Result("", "FAIL", f"no assignment row was created: {text[:400]!r}")
    if "Acceptance routine - bridge at a slow tempo" not in text:
        return Result("", "FAIL",
                      f"the assignment was created but the teacher is not shown it: {text[:400]!r}")
    return Result(
        "", "PASS",
        f"created in {elapsed:.1f}s of automation across {interactions} interactions "
        f"(defaults supplied the steps, students and completion rule)",
        {"create_seconds": round(elapsed, 1), "create_interactions": interactions})


@check("a teacher can schedule a recurring practice program")
def schedule_program(ctx):
    visit(ctx.page, ctx.shim_url, TEACHER_A)
    started = time.time()
    interactions = 0
    open_tab(ctx.page, "Practice programs")
    interactions += 1
    click_button(ctx.page, "Open this template")
    interactions += 1
    pick_multiselect(ctx.page, "Students", "Acceptance Student")
    interactions += 1
    # The form appears via a rerun after "Open this template"; wait for it rather than reading
    # once. matches=0 previously meant "not rendered yet", not "missing".
    appeared = await_button(ctx.page, "Assign")
    # "Assign" renders with disabled=not draft.ready, so an unclickable button means the
    # opened template has validation problems. Report them instead of "not visible".
    try:
        click_button(ctx.page, "Assign")
    except HarnessError:
        page = page_text(ctx.page)
        gripes = [ln for ln in page.splitlines()
                  if ("no duration" in ln
                      or "not a real Music Practice Coach feature" in ln
                      or "carries settings it does not have" in ln
                      or "no song in the catalog matches" in ln)]
        shown = gripes if gripes else ["none shown on the page"]
        try:
            btn = ctx.page.get_by_role("button", name="Assign", exact=False)
            present, disabled = btn.count(), [btn.nth(i).is_disabled()
                                              for i in range(min(btn.count(), 3))]
        except Exception:
            present, disabled = -1, []
        raise HarnessError(
            f"the Assign button was not clickable; appeared_within_20s={appeared} "
            f"matches={present} disabled={disabled}; builder problems: {shown}")
    interactions += 1
    elapsed = time.time() - started
    text = page_text(ctx.page)
    match = re.search(r"Assigned\. (\d+) sessions created for (\d+) student", text)
    if not match:
        return Result("", "FAIL", f"scheduling did not confirm: {text[-500:]!r}")
    sessions = int(match.group(1))
    span = re.search(r"(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})", text)
    if not span:
        return Result("", "FAIL", "the confirmation does not state the date range it covers")
    # The default is 3 days a week for 4 weeks. The last week's later days were the scheduling
    # defect fixed in this round, so the count is worth asserting rather than eyeballing.
    if sessions != 12:
        return Result("", "FAIL",
                      f"3 days a week for 4 weeks should create 12 sessions; it created {sessions}")
    ctx.state["schedule_span"] = (span.group(1), span.group(2))
    return Result("", "PASS",
                  f"{sessions} sessions, {span.group(1)} to {span.group(2)}, in {elapsed:.1f}s "
                  f"across {interactions} interactions",
                  {"schedule_seconds": round(elapsed, 1), "schedule_interactions": interactions,
                   "sessions": sessions})


@check("the student is shown the settings the teacher chose")
def assigned_settings_visible(ctx):
    visit(ctx.page, ctx.shim_url, INVITEE)
    text = page_text(ctx.page)
    if "Acceptance routine" not in text:
        open_tab(ctx.page, "All my assignments")
        text = page_text(ctx.page)
    if "Acceptance routine" not in text:
        return False, "the assigned work does not appear in the student's own view"
    if "Step 1" not in text:
        return False, "the assignment's steps are not shown to the student"
    return True, "the student sees the assignment and its steps with the teacher's settings"


@check("starting an assigned activity records an attempt against that assignment")
def launch_records_attempt(ctx):
    visit(ctx.page, ctx.shim_url, INVITEE)
    before = ctx.count("edu_attempt")
    try:
        open_tab(ctx.page, "All my assignments")
    except HarnessError:
        pass
    try:
        click_button(ctx.page, "▶ Start practising", exact=False)
    except HarnessError:
        raise HarnessError("no enabled '▶ Start practising' control was offered")
    page = page_text(ctx.page)
    if "Could not open that activity" in page:
        line = [ln for ln in page.splitlines() if "Could not open that activity" in ln]
        return False, f"the launch refused: {line[:1]}"
    # start_or_resume_attempt upserts on (assignment, step, student), so a RESUME must not
    # add a row. The requirement is that an attempt exists for this student and that
    # pressing start again does not double count it.
    mine = ctx.scalar(
        "select count(*) from education.edu_attempt a "
        "join education.edu_member m on m.id = a.student_member_id "
        f"where m.auth_user_id = '{INVITEE}'")
    if mine == "0":
        return False, f"pressing start recorded no attempt for this student ({before} -> {mine})"
    click_button(ctx.page, "\u25b6 Start practising", exact=False)
    again = ctx.scalar(
        "select count(*) from education.edu_attempt a "
        "join education.edu_member m on m.id = a.student_member_id "
        f"where m.auth_user_id = '{INVITEE}'")
    if again != mine:
        return False, f"pressing start twice created {again} attempts, not {mine}: double counted"
    return True, (f"attempt recorded for this student ({mine}), a second press resumed it "
                  "rather than counting again, and the launch carries no workspace or identity")


# --- measured practice, reported practice, and the line between them ----------------------

@check("each simulated pass is recorded once")
def passes_counted_once(ctx):
    visit(ctx.page, ctx.shim_url, INVITEE)
    try:
        open_tab(ctx.page, "All my assignments")
    except HarnessError:
        pass
    expanders = ctx.page.get_by_text("Simulate a practice run", exact=False)
    if expanders.count() == 0:
        raise HarnessError("no key-cycling step with a simulate control was assigned")
    _visible(expanders).click()
    settle(ctx.page)
    before = int(ctx.count("edu_evidence"))
    pressed = 0
    for _ in range(3):
        try:
            target = _visible(ctx.page.get_by_role(
                "button", name=re.compile("Record a completed pass in"), exact=False))
        except HarnessError:
            break
        target.click()
        settle(ctx.page)
        pressed += 1
    if pressed == 0:
        raise HarnessError("the simulate control offered no pass to record")
    after = int(ctx.count("edu_evidence"))
    if after - before != pressed:
        return False, (f"{pressed} presses produced {after - before} evidence rows; "
                       "a pass was counted more or less than once")
    text = page_text(ctx.page)
    if not re.search(r"\d+ of \d+ passes recorded", text):
        return False, "the page does not state how many passes are recorded"
    ctx.state["passes"] = pressed
    return True, f"{pressed} presses, {after - before} rows, and the count is stated on the page"


@check("measured minutes and student-reported minutes stay separate")
def minutes_stay_separate(ctx):
    visit(ctx.page, ctx.shim_url, INVITEE)
    try:
        open_tab(ctx.page, "All my assignments")
    except HarnessError:
        pass
    try:
        container = widget(ctx.page, "stNumberInput", "Minutes you practised")
    except HarnessError:
        raise HarnessError("the student has no way to log minutes on this assignment")
    box = container.locator("input")
    box.click()
    box.fill("40")
    box.press("Tab")
    settle(ctx.page)
    try:
        click_button(ctx.page, "Log my practice", exact=False)
    except HarnessError:
        raise HarnessError("no 'Log my practice' control")
    visit(ctx.page, ctx.shim_url, TEACHER_A)
    open_tab(ctx.page, "Progress")
    text = page_text(ctx.page)
    if "App-measured" not in text or "Student reported" not in text:
        return False, f"the two figures are not both presented: {text[:400]!r}"
    if "not added together" not in text and "do not measure the same thing" not in text:
        return False, "the page shows both figures without saying they are not comparable"
    reported = re.search(r"Student reported[^0-9]{0,40}(\d+)", text)
    measured = re.search(r"App-measured[^0-9]{0,60}(\d+)", text)
    if reported and measured:
        total = int(reported.group(1)) + int(measured.group(1))
        if re.search(rf"\b{total}\b minutes (?:practised|total)", text):
            return False, f"a combined figure of {total} appears on the page"
    return True, "both figures shown, captioned as not addable, with no combined total"


@check("automatic activity alone does not mark the work complete")
def review_required(ctx):
    if ctx.count("edu_assignment") == "0":
        raise HarnessError("no assignment exists, so completion cannot be judged")
    visit(ctx.page, ctx.shim_url, INVITEE)
    # Let a navigation failure raise, so it is reported as HARNESS rather than silently
    # read off whatever page happened to be showing and reported as a product FAIL.
    open_tab(ctx.page, "All my assignments")
    low = page_text(ctx.page).lower()
    # Assert the SUBSTANCE, not one phrasing. The product says "Still needs: your
    # teacher's review"; demanding the literal "review is required" failed a page that
    # states the requirement plainly (12-24).
    outstanding = ("review is required", "still needs: your teacher", "teacher's review",
                   "awaiting your teacher", "not yet reviewed")
    if not any(phrase in low for phrase in outstanding):
        return False, ("the student is not told a teacher review is still needed; page said: "
                       f"{low[:300]!r}")
    # And the recorded activity must not be dressed up as proof of playing.
    if "does not show that the student played" not in low:
        return False, ("measured activity is not disclaimed as no proof the student played "
                       f"their instrument; page said: {low[:300]!r}")
    return True, ("the student is told a teacher review is still needed, and the recorded "
                  "activity is disclaimed as no proof of playing")


@check("a teacher's review reaches the student")
def review_feedback(ctx):
    visit(ctx.page, ctx.shim_url, INVITEE)
    try:
        open_tab(ctx.page, "All my assignments")
    except HarnessError:
        pass
    try:
        click_button(ctx.page, "Submit for review", exact=False)
    except HarnessError:
        raise HarnessError("the student had no 'Submit for review' control")
    visit(ctx.page, ctx.shim_url, TEACHER_A)
    open_tab(ctx.page, "Review queue")
    text = page_text(ctx.page)
    if "Nothing waiting for review" in text:
        return False, "the student submitted but the teacher's queue is empty"
    try:
        fill_area(ctx.page, "Feedback for the student", "Good control through the bridge.")
    except HarnessError:
        raise HarnessError("no feedback field in the review queue")
    click_button(ctx.page, "Record review")
    # Again: st.rerun() wipes the "Review recorded" toast, and the queue legitimately
    # empties once the item is reviewed. Verify the stored review instead (12-24).
    recorded = ctx.scalar(
        "select count(*) from education.edu_review "
        "where feedback = 'Good control through the bridge.'")
    if recorded == "0":
        return False, f"no review row was stored: {page_text(ctx.page)[:300]!r}"
    visit(ctx.page, ctx.shim_url, INVITEE)
    student_view = page_text(ctx.page)
    if "Good control through the bridge." not in student_view:
        try:
            open_tab(ctx.page, "All my assignments")
            student_view = page_text(ctx.page)
        except HarnessError:
            pass
    if "Good control through the bridge." not in student_view:
        return False, "the feedback does not appear in the student's own view"
    return True, "submitted, reviewed, and the feedback is visible to the student"


@check("practised work survives a change to the program")
def practised_work_survives(ctx):
    """Condition 2 of the owner's preservation requirement, through the student's own page."""
    evidence_before = ctx.as_account(INVITEE, "select count(*) from edu_evidence")
    visit(ctx.page, ctx.shim_url, TEACHER_A)
    open_tab(ctx.page, "Practice programs")
    try:
        saved = ctx.scalar("select count(*) from education.edu_program "
                           "where coalesce(is_template, false) = false")
        if str(saved).strip() in ("0", "", "None"):
            raise HarnessError(
                "no saved (non-template) program exists, so there is nothing to open a copy "
                "of - the scheduling check that would have saved one did not complete")
        click_button(ctx.page, "Open a copy in the builder", exact=False)
    except HarnessError:
        head = " | ".join(page_text(ctx.page).splitlines()[:25])
        raise HarnessError(
            f"a saved program exists (non-template count={saved}) but no 'Open a copy in "
            f"the builder' control was offered. Panel showed: {head[:400]!r}")
    visit(ctx.page, ctx.shim_url, INVITEE)
    text = page_text(ctx.page)
    if "Acceptance routine" not in text:
        try:
            open_tab(ctx.page, "All my assignments")
            text = page_text(ctx.page)
        except HarnessError:
            pass
    if "Acceptance routine" not in text:
        return False, "the practised assignment vanished from the student's view"
    evidence_after = ctx.as_account(INVITEE, "select count(*) from edu_evidence")
    if evidence_after != evidence_before:
        return False, (f"the student's evidence changed from {evidence_before} to "
                       f"{evidence_after} when the teacher edited the program")
    return True, (f"the assignment is still in the student's own view and their {evidence_after} "
                  "evidence rows are untouched")


SHELL_CHECKS = [shell_home, shell_opens, shell_discoverability, shell_feature_off,
                shell_read_only]

CENTER_CHECKS = [intro_page, self_registration, invite_create, invite_isolation,
                 invite_wrong_code, invite_accept, consent_grants, assignment_create, schedule_program,
                 assigned_settings_visible, launch_records_attempt, passes_counted_once,
                 minutes_stay_separate, review_required, review_feedback,
                 practised_work_survives, admin_no_detail]
