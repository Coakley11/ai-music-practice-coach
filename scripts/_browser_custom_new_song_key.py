# -*- coding: utf-8 -*-
"""Browser acceptance: New song is a new song, and C major can be chosen.

The user's phone report: Blues in F minor -> New song -> the old title and F minor stayed,
and choosing C major would not stick. Fixed at state level in custom_progression_lab; this
round is the part the unit tests cannot claim - the real Streamlit interaction path, where
the selectbox genuinely remounts and republishes its own value.

Evidence rule: every key/title claim is checked against what the app PERSISTED
(``cpl_active_progression`` and ``cpl_saved_progressions`` in its own state file), not only
against what is on screen.

Usage:
  MUSIC_APP_DATA_DIR=<dir> streamlit run streamlit_music_practice_app.py --server.port 8617
  python scripts/_browser_custom_new_song_key.py http://127.0.0.1:8617 <dir> 1440,390

Isolation: the data dir must be a throwaway. The Cloud app is never opened - the suite pins
suite_user_id="daniel", so a non-isolated run could autosave over the real workspace.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(ROOT)]

from _browser_composition_recorder_accept import (  # noqa: E402
    GATES,
    click_key,
    click_text,
    log,
    mark,
    settle,
    shot,
    wait_ready,
)

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8617"
DATA_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("C:/tmp/custom-key-8617")
WIDTHS = [int(w) for w in (sys.argv[3].split(",") if len(sys.argv) > 3 else ["1440"])]
MODE = sys.argv[4].strip().lower() if len(sys.argv) > 4 else "full"
OUT = SCRIPTS / "evidence-custom-new-song-key"
OUT.mkdir(parents=True, exist_ok=True)
STATE = DATA_DIR / "workspaces" / "daniel" / "music_user_state.json"

BLUES_TITLE = "Blues in F minor"
NEW_TITLE = "Brand New Song"
LOAD_EXPANDER = "Load saved or demo charts"
TRANSITIONS: list[str] = []


# ------------------------------------------------------------------ the app's persisted state

def session_blob() -> dict:
    for _ in range(8):
        try:
            blob = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            time.sleep(0.4)
            continue
        sess = ((blob.get("state") or {}).get("session") or {})
        if isinstance(sess, dict) and sess:
            return sess
        time.sleep(0.4)
    return {}


def draft() -> dict:
    live = session_blob().get("cpl_active_progression")
    return live if isinstance(live, dict) else {}


def draft_key() -> str:
    return str(draft().get("original_key_center") or "").strip()


def draft_name() -> str:
    return str(draft().get("name") or "").strip()


def draft_id() -> str:
    return str(draft().get("id") or "").strip()


def library() -> dict:
    saved = session_blob().get("cpl_saved_progressions")
    return saved if isinstance(saved, dict) else {}


def saved_record(title: str) -> dict:
    rec = library().get(title)
    return rec if isinstance(rec, dict) else {}


def note(label: str) -> None:
    TRANSITIONS.append(
        f"{label} | draft id={draft_id()[:8]} name={draft_name()!r} key={draft_key()!r}"
    )
    log(f"    [{label}] name={draft_name()!r} key={draft_key()!r} id={draft_id()[:8]}")


# ---------------------------------------------------------------------------- widget helpers

def _visible_box(page, key_fragment: str):
    """The VISIBLE container for a widget key, or None.

    Streamlit renders hidden duplicate containers for the same widget key (notably at phone
    widths), and a hidden element's innerText is the empty string. That is why every read of
    "what does this selectbox show" came back blank while the application had in fact stored
    the right value: the locator's first match was the invisible copy. Identified by the
    Backing session on Streamlit 1.61; the combobox input carries the shown label.
    """
    wrap = page.locator(f'[class*="st-key-{key_fragment}"]')
    count = wrap.count()
    for i in range(count):
        node = wrap.nth(i)
        try:
            box = node.bounding_box()
        except Exception:
            box = None
        if box and (box.get("width") or 0) > 0 and (box.get("height") or 0) > 0:
            return node
    return wrap.first if count else None


def selectbox_text(page, key_fragment: str) -> str:
    """Everything the selectbox widget renders, whitespace-collapsed.

    I first tried to read a dedicated "current value" node ([data-baseweb="select"] and
    friends). Every strategy returned an empty string on this Streamlit version, so every
    pick self-reported failure while the application had in fact stored the right key. The
    widget's own rendered text is the stable signal: it contains the caption and the
    selected value, and containment of the requested label is enough to tell whether the
    pick landed.
    """
    node = _visible_box(page, key_fragment)
    if node is None:
        return ""
    parts = []
    for read in (
        # The input's value is the reliable one; innerText is kept as corroboration and for
        # the diagnostic line, since it also carries the widget's caption.
        lambda: node.evaluate(
            "el => Array.from(el.querySelectorAll('input'))"
            ".map(i => [i.value, i.getAttribute('aria-label'), i.placeholder]"
            ".filter(Boolean).join(' ')).join(' ')"
        ),
        lambda: node.evaluate("el => el.innerText"),
    ):
        try:
            got = read()
        except Exception:
            continue
        if got:
            parts.append(" ".join(str(got).split()))
    return " ".join(parts)


def _options_closed(page, timeout_ms: int = 3000) -> None:
    """Wait for the dropdown list to go away before reading the widget's text.

    While it is open its option labels are inside the widget, so a containment check would
    pass on the list rather than on the selected value.
    """
    step = 150
    waited = 0
    while waited < timeout_ms:
        try:
            if page.locator('[role="option"]').count() == 0:
                return
        except Exception:
            return
        page.wait_for_timeout(step)
        waited += step


def selectbox_shows(page, key_fragment: str, label: str, mode: str = "exact") -> bool:
    """Is the selectbox now showing the requested option?"""
    want = str(label or "").strip()
    if not want:
        return False
    _options_closed(page)
    return want in selectbox_text(page, key_fragment)


def _label_matches(shown: str, wanted: str, mode: str = "exact") -> bool:
    shown = str(shown or "").strip()
    wanted = str(wanted or "").strip()
    if not shown or not wanted:
        return False
    if mode == "prefix":
        # saved_progression_label appends " \u00b7 #<id>" when two records share a title.
        return shown == wanted or shown.startswith(wanted)
    return shown == wanted


def expand_section(page, header_text: str) -> bool:
    """Open a collapsed st.expander by its header text.

    A collapsed expander still renders its children into the DOM, but hidden - so a picker
    inside one can be located and still never be clickable. That is why the Reopen step
    could not select the saved song: the load picker lives inside "Load saved or demo
    charts", which is collapsed by default.
    """
    head = page.locator('summary, [data-testid="stExpanderHeader"]').filter(
        has_text=header_text
    )
    if head.count() == 0:
        return False
    node = head.first
    try:
        node.scroll_into_view_if_needed(timeout=4000)
    except Exception:
        pass
    try:
        state = node.get_attribute("aria-expanded")
        if state is None:
            state = node.evaluate(
                "el => { const d = el.closest('details'); return d ? String(d.open) : null; }"
            )
        if str(state).lower() == "true":
            return True
    except Exception:
        pass
    try:
        node.click(timeout=6000)
        settle(page, 2.0)
        return True
    except Exception:
        return False


def _open_selectbox(page, key_fragment: str) -> bool:
    node = _visible_box(page, key_fragment)
    if node is None:
        return False
    try:
        node.scroll_into_view_if_needed(timeout=4000)
    except Exception:
        pass
    ctrl = node.locator('[data-baseweb="select"], div[role="button"], input')
    try:
        (ctrl.first if ctrl.count() else node).click(timeout=8000)
        page.wait_for_selector('[role="option"]', timeout=8000)
        return True
    except Exception:
        return False


def pick_in_selectbox(
    page,
    key_fragment: str,
    option_label: str,
    *,
    match: str = "exact",
    expander: str = "",
    tries: int = 3,
) -> bool:
    """Choose an option and CONFIRM the box now shows it.

    A pick counts as successful only when the resulting widget value is the one asked for.
    The first version of this returned True as soon as it had clicked something, and a
    virtualised option list at 390px let it click the neighbouring row: a request for
    "C major" selected B, and the round then reported that as an application defect. A
    picker that cannot verify itself must not be allowed to accuse the app.
    """
    if expander:
        expand_section(page, expander)
    if page.locator(f'[class*="st-key-{key_fragment}"]').count() == 0:
        log(f"  PICK {key_fragment}: no such widget on the page")
        return False
    for attempt in range(1, tries + 1):
        if selectbox_shows(page, key_fragment, option_label, match):
            return True
        if not _open_selectbox(page, key_fragment):
            continue
        clicked = _click_option(page, option_label, match)
        if not clicked:
            # A long list is virtualised, so the row may not exist until it is filtered.
            box = _visible_box(page, key_fragment)
            node = box.locator("input") if box is not None else None
            if node is not None and node.count():
                try:
                    node.first.fill(option_label, timeout=4000)
                    page.wait_for_timeout(600)
                    clicked = _click_option(page, option_label, match)
                except Exception:
                    clicked = False
        ok = selectbox_shows(page, key_fragment, option_label, match)
        if clicked and ok:
            return True
        log(
            f"  PICK {key_fragment} attempt {attempt}/{tries}: clicked={clicked} "
            f"wanted={option_label!r} match={match} "
            f"widget_text={selectbox_text(page, key_fragment)[:140]!r}"
        )
        try:
            page.keyboard.press("Escape")
            settle(page, 1.0)
        except Exception:
            pass
    _dump_selectbox(page, key_fragment, option_label)
    return False


def _click_option(page, option_label: str, mode: str = "exact") -> bool:
    opts = page.locator('[role="option"]')
    for i in range(min(opts.count(), 200)):
        row = opts.nth(i)
        try:
            text = (row.inner_text(timeout=1000) or "").strip()
        except Exception:
            continue
        if not _label_matches(text, option_label, mode):
            continue
        try:
            row.scroll_into_view_if_needed(timeout=2000)
            # Re-read the row after scrolling. A virtualised list can move rows under the
            # cursor between the read and the click, which is how a click meant for
            # "C major" once landed on "B".
            again = (row.inner_text(timeout=1000) or "").strip()
            if not _label_matches(again, option_label, mode):
                return False
            row.click(timeout=5000)
            settle(page, 3.0)
            return True
        except Exception:
            return False
    return False


def _dump_selectbox(page, key_fragment: str, wanted: str) -> None:
    """Say why a pick failed, so the next run fixes the harness and not the app."""
    wrap = page.locator(f'[class*="st-key-{key_fragment}"]')
    node = _visible_box(page, key_fragment)
    log(
        f"  DIAG {key_fragment}: containers={wrap.count()} "
        f"visible_found={node is not None} wanted={wanted!r}"
    )
    if node is not None:
        for sel in ('[data-baseweb="select"]', 'div[role="button"]', "input", "button"):
            try:
                log(f"    control {sel}: {node.locator(sel).count()}")
            except Exception:
                pass
        log(f"    widget text: {selectbox_text(page, key_fragment)[:160]!r}")
    seen = []
    opts = page.locator('[role="option"]')
    for i in range(min(opts.count(), 25)):
        try:
            seen.append((opts.nth(i).inner_text(timeout=600) or "").strip())
        except Exception:
            continue
    log(f"    visible options ({opts.count()}): {seen[:25]}")
    for role in ("listbox", "combobox", "dialog"):
        try:
            log(f"    role={role} count={page.locator(f'[role=\"{role}\"]').count()}")
        except Exception:
            pass


def selectbox_options(page, key_fragment: str) -> list[str]:
    """Every visible option label in a selectbox, then close it again."""
    node = _visible_box(page, key_fragment)
    if node is None:
        return []
    try:
        node.scroll_into_view_if_needed(timeout=4000)
        ctrl = node.locator('[data-baseweb="select"], div[role="button"], input')
        (ctrl.first if ctrl.count() else node).click(timeout=8000)
        page.wait_for_selector('[role="option"]', timeout=8000)
    except Exception:
        return []
    out: list[str] = []
    opts = page.locator('[role="option"]')
    for i in range(min(opts.count(), 200)):
        try:
            out.append((opts.nth(i).inner_text(timeout=800) or "").strip())
        except Exception:
            continue
    try:
        page.keyboard.press("Escape")
        settle(page, 1.0)
    except Exception:
        pass
    return [o for o in out if o]


def fill_text(page, key_fragment: str, value: str) -> bool:
    box = _visible_box(page, key_fragment)
    if box is None:
        return False
    for sel in ("input", "textarea"):
        node = box.locator(sel)
        if node.count():
            try:
                node.first.scroll_into_view_if_needed(timeout=4000)
                node.first.fill(value, timeout=5000)
                node.first.press("Tab")
                settle(page, 2.5)
                return True
            except Exception:
                continue
    return False


def open_custom_page(page) -> bool:
    marker = '[class*="st-key-cpl_original_key"], [class*="st-key-custom_song_builder_panel"]'
    if page.locator(marker).count():
        return True
    for frag in ("studio_quick_nav_btn_custom", "studio_quick_nav_btn_cpl"):
        if click_key(page, frag, settle_s=5.0) and page.locator(marker).count():
            return True
    try:
        from walk_creative_backing_matrix import click_nav, expand_sidebar  # noqa: PLC0415

        expand_sidebar(page)
        for name in ("Custom", "Custom Progressions", "Progressions"):
            if click_nav(page, name):
                settle(page, 5.0)
                if page.locator(marker).count():
                    return True
    except Exception:
        pass
    for alt in ("Custom Progressions", "Custom"):
        if click_text(page, alt, settle_s=5.0) and page.locator(marker).count():
            return True
    return bool(page.locator(marker).count())


def add_a_few_chords(page) -> bool:
    """Give the draft chords, so Save to library has something substantive to store."""
    grid = page.locator('[class*="st-key-cpl_chord_pick_grid"] button')
    if not grid.count():
        return False
    added = 0
    for i in range(min(4, grid.count())):
        try:
            btn = grid.nth(i)
            btn.scroll_into_view_if_needed(timeout=3000)
            btn.click(timeout=5000)
            settle(page, 1.8)
            added += 1
        except Exception:
            continue
    return added > 0


def check_visible_widget_locator(page, tag: str) -> None:
    """Red if the harness is reading a hidden duplicate container.

    Streamlit renders the same widget key more than once in some contexts, with the extra
    copies hidden, and a hidden element's innerText is the empty string. The first
    acceptance round reported every pick as failed for exactly that reason while the
    application was storing the right value. This is written so that reverting
    ``_visible_box`` to ``wrap.first`` turns it red: the naive locator yields no text on a
    page where the hidden copy comes first.
    """
    report = []
    all_ok = True
    for frag in ("cpl_original_key", "cpl_style_early", "cpl_title_input"):
        wrap = page.locator(f'[class*="st-key-{frag}"]')
        total = wrap.count()
        shown = []
        for i in range(total):
            try:
                box = wrap.nth(i).bounding_box()
            except Exception:
                box = None
            shown.append(bool(box and (box.get("width") or 0) > 0 and (box.get("height") or 0) > 0))
        node = _visible_box(page, frag)
        chosen_ok = False
        if node is not None:
            try:
                box = node.bounding_box()
                chosen_ok = bool(box and (box.get("width") or 0) > 0 and (box.get("height") or 0) > 0)
            except Exception:
                chosen_ok = False
        text = selectbox_text(page, frag)
        ok = bool(total) and chosen_ok and bool(text)
        all_ok = all_ok and ok
        note_dup = " (hidden copy comes first)" if total > 1 and shown and not shown[0] else ""
        report.append(
            f"{frag}: containers={total} visible={shown} picked_visible={chosen_ok} "
            f"text={text[:36]!r}{note_dup}"
        )
    mark(f"{tag} 0 the harness reads the visible widget, not a hidden duplicate", all_ok,
         " | ".join(report))


# -------------------------------------------------------------------------------- the round

def run(page, width: int) -> None:
    tag = f"[{width}px]"
    # Both viewports share one server and one library, so unique titles per width keep the
    # records apart. They also keep the picker labels plain: saved_progression_label
    # appends a " \u00b7 #id" suffix as soon as two records share a title, which is what
    # defeated the exact-match Reopen step at 390px.
    blues_title = f"{BLUES_TITLE} {width}"
    new_title = f"{NEW_TITLE} {width}"

    if not open_custom_page(page):
        mark(f"{tag} the Custom page opens", False, "")
        return
    mark(f"{tag} the Custom page opens", True)
    settle(page, 2.0)
    check_visible_widget_locator(page, tag)

    # Practice Key isolation: nothing done on this page may rewrite the practice key of a
    # source that belongs to another part of the app (the globally active catalog song).
    pk_before = {
        k: v
        for k, v in (session_blob().get("practice_key_by_source") or {}).items()
        if not str(k).startswith("custom::")
    }

    # --- a starting song in F minor, like the user's Blues -------------------------------
    add_a_few_chords(page)
    fill_text(page, "cpl_title_input", blues_title)
    ok_fm = pick_in_selectbox(page, "cpl_original_key", "F minor")
    mark(f"{tag} 1 a starting song can be set to F minor", ok_fm, f"persisted={draft_key()!r}")
    note("after setting F minor")
    if not ok_fm:
        return
    mark(f"{tag} 1 F minor is persisted", draft_key() == "Fm", f"persisted={draft_key()!r}")

    click_key(page, "cpl_save_prog", settle_s=5.0)
    blues_saved = bool(saved_record(blues_title))
    blues_key = str(saved_record(blues_title).get("original_key_center") or "")
    mark(f"{tag} 1 the starting song saves as F minor", blues_saved and blues_key == "Fm",
         f"saved={blues_saved} key={blues_key!r}")
    shot(page, f"custom-{width}-1-blues-fm")
    blues_id = draft_id()
    # Captured, not assumed: "existing saved styles still load" is checked against what
    # this song actually saved, not against a style the harness hoped for.
    blues_style = str(saved_record(blues_title).get("progression_style") or "")

    # --- New song ------------------------------------------------------------------------
    if not click_key(page, "cpl_start_new", settle_s=6.0):
        mark(f"{tag} 2 New song can be pressed", False, "")
        return
    mark(f"{tag} 2 New song can be pressed", True)
    settle(page, 3.0)
    note("after New song")
    new_id = draft_id()
    mark(f"{tag} 2 New song creates a different draft", bool(new_id) and new_id != blues_id,
         f"{blues_id[:8]} -> {new_id[:8]}")
    mark(f"{tag} 3 the previous title does not carry over", blues_title not in draft_name(),
         f"name={draft_name()!r}")
    mark(f"{tag} 3 the previous Original Key does not carry over", draft_key() != "Fm",
         f"key={draft_key()!r}")
    shot(page, f"custom-{width}-2-after-new-song")

    # --- choose C major, the key that used to be impossible ------------------------------
    # Move the key away from C first. Otherwise the box may already read "C major" - a new
    # draft is seeded in C - and then "choosing C" selects the value already shown, which
    # fires no change event at all. The defect was that an EXPLICIT choice of C was
    # discarded as a remount placeholder, so the pick has to be a real event to mean
    # anything. D major is the detour: it must take, and then C must take over it.
    ok_detour = pick_in_selectbox(page, "cpl_original_key", "D major")
    settle(page, 2.0)
    mark(f"{tag} 4 another key can be set on the new draft first", ok_detour and draft_key() == "D",
         f"picked={ok_detour} key={draft_key()!r}")
    ok_c = pick_in_selectbox(page, "cpl_original_key", "C major")
    mark(f"{tag} 4 C major can be chosen", ok_c, f"persisted={draft_key()!r}")
    settle(page, 2.0)
    note("after choosing C major")
    mark(f"{tag} 4 C major is what the app persisted", draft_key() == "C",
         f"persisted={draft_key()!r} (the reported bug left this as the previous key)")
    shot(page, f"custom-{width}-3-c-major")

    # it must also survive ordinary reruns, which is where the remount republishes
    for _ in range(2):
        click_text(page, r"Choose the Original Key", settle_s=2.0)
        settle(page, 2.0)
    mark(f"{tag} 5 C major survives further reruns", draft_key() == "C", f"key={draft_key()!r}")
    note("after reruns")

    # --- style selector ------------------------------------------------------------------
    labels = selectbox_options(page, "cpl_style_early")
    mark(f"{tag} 6 the style selector offers Latin jazz", "Latin jazz" in labels,
         f"{len(labels)} options")
    mark(f"{tag} 6 the style selector offers Samba", "Samba" in labels, f"{len(labels)} options")
    if labels:
        (OUT / f"styles-{width}.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    pick_in_selectbox(page, "cpl_style_early", "Latin jazz")
    settle(page, 2.0)
    mark(f"{tag} 6 Latin jazz is persisted as the song's style",
         str(draft().get("progression_style") or "") == "Latin jazz",
         f"style={draft().get('progression_style')!r}")
    # With MUSIC_LATIN_GROOVES off the style is still stored as Latin jazz, but the page
    # must say which groove will actually play rather than implying its own backing exists.
    # The server for this round is started without the flag.
    try:
        body = page.locator("body").inner_text(timeout=4000) or ""
    except Exception:
        body = ""
    mark(f"{tag} 6 the page says which groove actually plays",
         "its own backing groove is not switched on" in body,
         "expected the substitution note next to the style selector")

    # --- Save and reopen -----------------------------------------------------------------
    add_a_few_chords(page)
    fill_text(page, "cpl_title_input", new_title)
    settle(page, 2.0)
    click_key(page, "cpl_save_prog", settle_s=6.0)
    rec = saved_record(new_title)
    mark(f"{tag} 7 the new song saves", bool(rec), f"library={sorted(library().keys())}")
    mark(f"{tag} 7 it saves in C major", str(rec.get("original_key_center") or "") == "C",
         f"saved key={rec.get('original_key_center')!r}")
    mark(f"{tag} 7 it saves with its style", str(rec.get("progression_style") or "") == "Latin jazz",
         f"saved style={rec.get('progression_style')!r}")

    # Blues must be untouched by all of that
    blues_now = saved_record(blues_title)
    mark(f"{tag} 8 Blues in F minor is unchanged",
         str(blues_now.get("original_key_center") or "") == "Fm",
         f"key={blues_now.get('original_key_center')!r}")

    # Reopen the new song
    if pick_in_selectbox(page, "cpl_load_pick", new_title,
                         match="prefix", expander=LOAD_EXPANDER):
        click_key(page, "cpl_load_btn", settle_s=6.0)
        settle(page, 3.0)
        note("after reopening the new song")
        # Proving it is the right chart, not merely a chart with a similar title.
        want_id = str(saved_record(new_title).get("id") or "")
        mark(f"{tag} 9 reopening loaded that exact saved chart",
             bool(want_id) and draft_id() == want_id,
             f"draft={draft_id()[:8]} saved={want_id[:8]} name={draft_name()!r}")
        mark(f"{tag} 9 reopening brings back C major", draft_key() == "C", f"key={draft_key()!r}")
        mark(f"{tag} 9 reopening brings back the style",
             str(draft().get("progression_style") or "") == "Latin jazz",
             f"style={draft().get('progression_style')!r}")
        shot(page, f"custom-{width}-4-reopened")
    else:
        mark(f"{tag} 9 reopening brings back C major", False,
             f"could not select {new_title!r} in the load picker")

    # --- the Active Song must not have moved ---------------------------------------------
    sess = session_blob()
    mark(f"{tag} 10 New song did not promote itself to the Active Song",
         str(sess.get("active_music_source") or "").lower() != "custom"
         or not str(sess.get("active_catalog_pick_key") or "").startswith("custom::"),
         f"source={sess.get('active_music_source')!r} pick={sess.get('active_catalog_pick_key')!r}")

    # --- a further key change must still be possible --------------------------------------
    # The ownership guard's failure mode is refusing the musician's own later edits, so this
    # changes the key again on the reopened song and then puts it back.
    if pick_in_selectbox(page, "cpl_original_key", "A major"):
        settle(page, 2.0)
        mark(f"{tag} 11 a further key change after C major is accepted", draft_key() == "A",
             f"key={draft_key()!r}")
        if pick_in_selectbox(page, "cpl_original_key", "C major"):
            settle(page, 2.0)
            mark(f"{tag} 11 and C major can be chosen again", draft_key() == "C",
                 f"key={draft_key()!r}")
        else:
            mark(f"{tag} 11 and C major can be chosen again", False, "harness pick failed")
    else:
        mark(f"{tag} 11 a further key change after C major is accepted", False,
             "harness could not select 'A major'")
    note("after a further key change")

    # --- a second consecutive New song, and Samba end to end ------------------------------
    samba_title = f"Samba Song {width}"
    if click_key(page, "cpl_start_new", settle_s=6.0):
        settle(page, 3.0)
        note("after the second New song")
        samba_id = draft_id()
        mark(f"{tag} 12 a second consecutive New song is independent too",
             bool(samba_id) and samba_id not in (blues_id, new_id),
             f"id={samba_id[:8]} (earlier: {blues_id[:8]}, {new_id[:8]})")
        mark(f"{tag} 12 the second New song does not inherit the previous key",
             draft_key() != "A", f"key={draft_key()!r}")

        add_a_few_chords(page)
        fill_text(page, "cpl_title_input", samba_title)
        ok_samba = pick_in_selectbox(page, "cpl_style_early", "Samba")
        settle(page, 2.0)
        mark(f"{tag} 12 Samba can be chosen and is kept",
             ok_samba and str(draft().get("progression_style") or "") == "Samba",
             f"picked={ok_samba} style={draft().get('progression_style')!r}")
        pick_in_selectbox(page, "cpl_original_key", "D minor")
        settle(page, 2.0)

        # The re-seeding loop showed up as widgets resetting under the musician, so push
        # several ordinary reruns through with all three edits in place and check none of
        # them is reverted to the draft's earlier values.
        for _ in range(3):
            click_text(page, r"Choose the Original Key", settle_s=2.0)
            settle(page, 2.0)
        note("after reruns with title, style and key set")
        mark(f"{tag} 12 reruns do not reset the title",
             str(draft().get("name") or "") == samba_title,
             f"name={draft().get('name')!r} wanted={samba_title!r}")
        mark(f"{tag} 12 reruns do not reset the style",
             str(draft().get("progression_style") or "") == "Samba",
             f"style={draft().get('progression_style')!r}")
        mark(f"{tag} 12 reruns do not reset the key", draft_key() == "Dm",
             f"key={draft_key()!r}")

        click_key(page, "cpl_save_prog", settle_s=6.0)
        srec = saved_record(samba_title)
        mark(f"{tag} 12 Samba survives Save",
             str(srec.get("progression_style") or "") == "Samba",
             f"saved style={srec.get('progression_style')!r}")
        mark(f"{tag} 12 the Samba song saves in D minor",
             str(srec.get("original_key_center") or "") == "Dm",
             f"saved key={srec.get('original_key_center')!r}")
        shot(page, f"custom-{width}-5-samba")

        if pick_in_selectbox(page, "cpl_load_pick", samba_title,
                             match="prefix", expander=LOAD_EXPANDER):
            click_key(page, "cpl_load_btn", settle_s=6.0)
            settle(page, 3.0)
            note("after reopening the Samba song")
            mark(f"{tag} 12 Samba survives Reopen",
                 str(draft().get("progression_style") or "") == "Samba",
                 f"style={draft().get('progression_style')!r}")
            mark(f"{tag} 12 the Samba song reopens in D minor", draft_key() == "Dm",
                 f"key={draft_key()!r}")
        else:
            mark(f"{tag} 12 Samba survives Reopen", False,
                 f"harness could not select {samba_title!r}")
    else:
        mark(f"{tag} 12 a second consecutive New song is independent too", False,
             "New song could not be pressed a second time")

    # --- an existing saved song must still load as itself ---------------------------------
    if pick_in_selectbox(page, "cpl_load_pick", blues_title,
                         match="prefix", expander=LOAD_EXPANDER):
        click_key(page, "cpl_load_btn", settle_s=6.0)
        settle(page, 3.0)
        note("after reopening the starting song")
        want_id = str(saved_record(blues_title).get("id") or "")
        mark(f"{tag} 13 reopening loaded that exact saved chart",
             bool(want_id) and draft_id() == want_id,
             f"draft={draft_id()[:8]} saved={want_id[:8]} name={draft_name()!r}")
        mark(f"{tag} 13 an existing saved song reopens in its own key", draft_key() == "Fm",
             f"key={draft_key()!r}")
        mark(f"{tag} 13 an existing saved song keeps the style it was saved with",
             str(draft().get("progression_style") or "") == blues_style,
             f"style={draft().get('progression_style')!r} saved as {blues_style!r}")
        shot(page, f"custom-{width}-6-reopened-blues")

        # --- and a reload must not put another song's key back ----------------------------
        try:
            page.reload(wait_until="domcontentloaded")
            wait_ready(page)
            settle(page, 5.0)
            reopened_ok = open_custom_page(page)
        except Exception as exc:
            reopened_ok = False
            log(f"  reload failed: {exc}")
        if reopened_ok:
            settle(page, 3.0)
            note("after a reload")
            mark(f"{tag} 14 a reload does not reintroduce another song's key",
                 draft_key() == "Fm", f"key={draft_key()!r}")
        else:
            mark(f"{tag} 14 a reload does not reintroduce another song's key", False,
                 "the Custom page did not come back after the reload")
    else:
        mark(f"{tag} 13 an existing saved song reopens in its own key", False,
             f"harness could not select {blues_title!r}")

    # --- an explicit choice of the OUTGOING song's key, on a new draft --------------------
    # The guard refuses "the key of the song we just left". Choosing that same key on
    # purpose is legitimate and must be accepted, so this is the case most likely to have
    # been broken by the protection itself.
    if click_key(page, "cpl_start_new", settle_s=6.0):
        settle(page, 3.0)
        fm_id = draft_id()
        add_a_few_chords(page)
        fill_text(page, "cpl_title_input", f"Deliberate Fm {width}")
        ok_fm2 = pick_in_selectbox(page, "cpl_original_key", "F minor")
        settle(page, 2.0)
        note("after deliberately choosing F minor on a new draft")
        mark(f"{tag} 16 an explicit F minor is accepted on a new song",
             ok_fm2 and draft_key() == "Fm", f"picked={ok_fm2} key={draft_key()!r}")
        for _ in range(2):
            click_text(page, r"Choose the Original Key", settle_s=2.0)
            settle(page, 2.0)
        mark(f"{tag} 16 the deliberate F minor survives reruns", draft_key() == "Fm",
             f"key={draft_key()!r}")
        click_key(page, "cpl_save_prog", settle_s=6.0)
        frec = saved_record(f"Deliberate Fm {width}")
        mark(f"{tag} 16 it saves in F minor",
             str(frec.get("original_key_center") or "") == "Fm",
             f"saved key={frec.get('original_key_center')!r}")
        mark(f"{tag} 16 and it is still its own draft",
             bool(fm_id) and fm_id not in (blues_id, new_id),
             f"id={fm_id[:8]}")
    else:
        mark(f"{tag} 16 an explicit F minor is accepted on a new song", False,
             "New song could not be pressed")

    # --- Practice Key must not have reached into another source --------------------------
    pk_after = session_blob().get("practice_key_by_source") or {}
    drifted = {
        k: (v, pk_after.get(k))
        for k, v in pk_before.items()
        if str(pk_after.get(k) or "") != str(v or "")
    }
    mark(f"{tag} 15 Practice Key for other sources is untouched", not drifted,
         f"changed={drifted}" if drifted else f"{len(pk_before)} other-source entries unchanged")



def run_styles_only(page, width: int) -> None:
    """The style half of the round, for the other MUSIC_LATIN_GROOVES setting.

    MODE=styles. With the flag ON the styles must behave identically as metadata AND the
    substitution note must be ABSENT, because the groove really is their own. Running all
    48 gates a second time would spend the shared slot twice over for one question.
    """
    tag = f"[{width}px flag-on]"
    if not open_custom_page(page):
        mark(f"{tag} the Custom page opens", False, "")
        return
    mark(f"{tag} the Custom page opens", True)
    settle(page, 2.0)
    check_visible_widget_locator(page, tag)

    labels = selectbox_options(page, "cpl_style_early")
    (OUT / f"styles-flagon-{width}.json").write_text(
        json.dumps(labels, indent=1), encoding="utf-8"
    )
    for style in ("Latin jazz", "Samba"):
        mark(f"{tag} the style selector still offers {style}", style in labels,
             f"{len(labels)} options")

    for style, key_label, key_token in (
        ("Latin jazz", "A minor", "Am"),
        ("Samba", "G major", "G"),
    ):
        title = f"{style} FlagOn {width}"
        if not click_key(page, "cpl_start_new", settle_s=6.0):
            mark(f"{tag} {style}: New song can be pressed", False, "")
            continue
        settle(page, 3.0)
        add_a_few_chords(page)
        fill_text(page, "cpl_title_input", title)
        picked = pick_in_selectbox(page, "cpl_style_early", style)
        settle(page, 2.0)
        mark(f"{tag} {style} is selectable and kept",
             picked and str(draft().get("progression_style") or "") == style,
             f"picked={picked} style={draft().get('progression_style')!r}")

        # With its own groove switched on there is nothing to warn about.
        try:
            body = page.locator("body").inner_text(timeout=4000) or ""
        except Exception:
            body = ""
        mark(f"{tag} {style} shows no substitution note",
             "its own backing groove is not switched on" not in body,
             "the note must appear only where another groove really is substituted")

        pick_in_selectbox(page, "cpl_original_key", key_label)
        settle(page, 2.0)
        click_key(page, "cpl_save_prog", settle_s=6.0)
        rec = saved_record(title)
        mark(f"{tag} {style} survives Save",
             str(rec.get("progression_style") or "") == style,
             f"saved style={rec.get('progression_style')!r}")
        mark(f"{tag} {style} saves in {key_label}",
             str(rec.get("original_key_center") or "") == key_token,
             f"saved key={rec.get('original_key_center')!r}")

        if pick_in_selectbox(page, "cpl_load_pick", title,
                             match="prefix", expander=LOAD_EXPANDER):
            click_key(page, "cpl_load_btn", settle_s=6.0)
            settle(page, 3.0)
            mark(f"{tag} {style} survives Reopen",
                 str(draft().get("progression_style") or "") == style,
                 f"style={draft().get('progression_style')!r}")
            mark(f"{tag} {style} reopens in {key_label}", draft_key() == key_token,
                 f"key={draft_key()!r}")
        else:
            mark(f"{tag} {style} survives Reopen", False,
                 f"harness could not select {title!r}")
        shot(page, f"custom-flagon-{width}-{style.replace(' ', '-')}")


def run_trace_only(page, width: int) -> None:
    """Both user sequences, with the provenance trace on. MODE=trace.

    Sequence A is the reported bug: Blues in F minor -> New song -> C major, with no other
    key chosen in between. It is a real change event in the running app precisely BECAUSE
    of the defect: after New song the box is showing F minor, so selecting C changes it.

    Sequence B is the one my earlier round used: New song -> D major -> C major. A fix that
    allowed B but not A would leave the reported problem in place, so both are driven here
    and the trace is split by markers.
    """
    tag = f"[{width}px trace]"
    if not open_custom_page(page):
        mark(f"{tag} the Custom page opens", False, "")
        return
    mark(f"{tag} the Custom page opens", True)
    settle(page, 2.0)

    add_a_few_chords(page)
    fill_text(page, "cpl_title_input", f"Trace Blues {width}")
    ok = pick_in_selectbox(page, "cpl_original_key", "F minor")
    mark(f"{tag} starting song set to F minor", ok and draft_key() == "Fm",
         f"picked={ok} key={draft_key()!r}")
    click_key(page, "cpl_save_prog", settle_s=5.0)
    note("saved the starting song in F minor")

    # ---------------------------------------------------------------- Sequence A
    log("  ==== SEQUENCE A: New song, then C major directly ====")
    click_key(page, "cpl_start_new", settle_s=6.0)
    settle(page, 3.0)
    note("A: after New song")
    mark(f"{tag} A the new draft does not start in F minor", draft_key() != "Fm",
         f"key={draft_key()!r}")
    log("  ---- A: picking C major ----")
    ok_a = pick_in_selectbox(page, "cpl_original_key", "C major")
    settle(page, 2.5)
    note("A: after picking C major")
    mark(f"{tag} A C major commits straight after New song",
         ok_a and draft_key() == "C", f"picked={ok_a} key={draft_key()!r}")
    fill_text(page, "cpl_title_input", f"Trace A {width}")
    click_key(page, "cpl_save_prog", settle_s=5.0)
    rec_a = saved_record(f"Trace A {width}")
    mark(f"{tag} A it saves in C major",
         str(rec_a.get("original_key_center") or "") == "C",
         f"saved key={rec_a.get('original_key_center')!r}")

    # ---------------------------------------------------------------- Sequence B
    log("  ==== SEQUENCE B: New song, D major, then C major ====")
    click_key(page, "cpl_start_new", settle_s=6.0)
    settle(page, 3.0)
    note("B: after New song")
    log("  ---- B: picking D major ----")
    ok_d = pick_in_selectbox(page, "cpl_original_key", "D major")
    settle(page, 2.0)
    note("B: after picking D major")
    mark(f"{tag} B D major commits", ok_d and draft_key() == "D",
         f"picked={ok_d} key={draft_key()!r}")
    log("  ---- B: changing to C major ----")
    ok_c = pick_in_selectbox(page, "cpl_original_key", "C major")
    settle(page, 2.5)
    note("B: after picking C major")
    mark(f"{tag} B C major commits after D", ok_c and draft_key() == "C",
         f"picked={ok_c} key={draft_key()!r}")

    # ------------------------------------------- the deliberate outgoing key must still work
    log("  ==== SEQUENCE C: New song, then a deliberate F minor ====")
    click_key(page, "cpl_start_new", settle_s=6.0)
    settle(page, 3.0)
    ok_fm = pick_in_selectbox(page, "cpl_original_key", "F minor")
    settle(page, 2.0)
    note("C: after deliberately picking F minor")
    mark(f"{tag} C a deliberate F minor is still accepted",
         ok_fm and draft_key() == "Fm", f"picked={ok_fm} key={draft_key()!r}")
    shot(page, f"custom-trace-{width}")


def main() -> int:
    log(f"url={URL} data={DATA_DIR} widths={WIDTHS} mode={MODE}")
    log("key/title claims are checked against the PERSISTED draft and library.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            for width in WIDTHS:
                ctx = browser.new_context(
                    viewport={"width": width, "height": 900 if width > 500 else 844}
                )
                page = ctx.new_page()
                page.set_default_timeout(20000)
                page.goto(URL, wait_until="domcontentloaded")
                if not wait_ready(page):
                    mark(f"[{width}px] the app loads", False, "")
                    ctx.close()
                    continue
                settle(page, 4.0)
                if MODE == "styles":
                    run_styles_only(page, width)
                elif MODE == "trace":
                    run_trace_only(page, width)
                else:
                    run(page, width)
                ctx.close()
        finally:
            browser.close()
    suffix = "" if MODE == "full" else f"-{MODE}"
    (OUT / f"gates-custom-key{suffix}.json").write_text(json.dumps(GATES, indent=1), encoding="utf-8")
    (OUT / f"transitions{suffix}.txt").write_text("\n".join(TRANSITIONS), encoding="utf-8")
    failed = [g for g, ok in GATES.items() if not ok]
    log("")
    log(f"{len(GATES) - len(failed)}/{len(GATES)} gates passed")
    for g in failed:
        log(f"  FAILED: {g}")
    return 0 if GATES and not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
