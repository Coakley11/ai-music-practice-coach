# -*- coding: utf-8 -*-
"""Browser acceptance for the Holiday genre and the Christmas artwork.

Captures the seven screenshots the product owner asked for, at 1280 and 390,
and checks the things a screenshot alone cannot show:

  * the Holiday pill carries the supplied logo image and no emoji;
  * Holiday filters to exactly the seven Christmas songs;
  * every Christmas song loads christmas.svg on the Songs card AND on the
    Backing card;
  * the artwork does NOT change when the practice key, tempo, instrument or
    backing groove changes - the owner's hard requirement;
  * a Jewish song still loads jewish.svg, and a Kenny G song loads pop.svg;
  * the hero title/artist are not buried under the supplied wordmark, measured
    as the overlap between the title text box and the artwork's bright band.

Runs locally or on the shared cloud browser VM.

Locally, only while holding C:\\tmp\\CLAUDE_HEAVY_JOB:

    python scripts/_accept_holiday_artwork.py http://127.0.0.1:<port> [1280|390]

On the cloud VM (no local lock, no local memory gate) - see
C:/tmp/mpc-cloud-testing/AGENTS-QUICKSTART.md:

    python mpc_cloud.py submit --worktree <this worktree> \\
      --command "python scripts/_accept_holiday_artwork.py $APP_URL 390" \\
      --width 390 --label holiday-390

Output goes to ``MT2_OUT`` when the cloud sets it - that is the folder the job
downloads as ``out/probe/`` - and to scripts/evidence-holiday-artwork/
otherwise, which is where the committed evidence lives.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(ROOT)]

from walk_creative_backing_matrix import (  # noqa: E402
    bump_number_input,
    click_button_has,
    click_nav,
    expand_pages_nav,
    expand_sidebar,
    set_baseweb_select,
    set_instrument,
    wait_idle,
)
from walk_guitar_shape_key import (  # noqa: E402
    ensure_songs_catalog_source,
    pick_active_song_from_dropdown,
)

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8731"
OUT = Path(os.environ.get("MT2_OUT") or (SCRIPTS / "evidence-holiday-artwork"))
OUT.mkdir(parents=True, exist_ok=True)

CHRISTMAS = [
    "White Christmas",
    "Have Yourself a Merry Little Christmas",
    "The Christmas Song",
    "Let It Snow! Let It Snow! Let It Snow!",
    "Winter Wonderland",
    "Jingle Bell Rock",
    "Rockin' Around the Christmas Tree",
]
JEWISH_SONG = "Shalom Aleichem"
POP_SONG = "Songbird"

_ALL_VIEWPORTS = (("1280", {"width": 1280, "height": 900}), ("390", {"width": 390, "height": 844}))


def _wanted_viewports(argv: list[str]) -> tuple:
    """Which viewports to run. Accepts both calling conventions.

    Locally:              ... <url> [1280|390]
    Cloud ``--probe``:    ... <url> <code folder> --width <w> [extra args]

    The cloud contract puts the CODE FOLDER in argv[2], and the old code read
    argv[2] as the viewport name. That matched nothing, left VIEWPORTS empty,
    and the probe then checked NOTHING while still exiting 0 - a pass that
    proves nothing is worse than a failure. So the width is now looked for
    anywhere in the arguments, a bare viewport name is still accepted, and an
    unrecognised width raises instead of quietly running zero viewports.
    """
    names = [n for n, _ in _ALL_VIEWPORTS]
    want = ""
    rest = argv[2:]
    for i, a in enumerate(rest):
        if a == "--width" and i + 1 < len(rest):
            want = rest[i + 1].strip()
            break
        if a.startswith("--width="):
            want = a.split("=", 1)[1].strip()
            break
        if a in names:
            want = a
            break
    if not want:
        return _ALL_VIEWPORTS
    chosen = tuple(v for v in _ALL_VIEWPORTS if v[0] == want)
    if not chosen:
        raise SystemExit(
            f"unknown viewport {want!r}; this probe captures {', '.join(names)}. "
            "Refusing to run with no viewport selected - that would report success "
            "while checking nothing."
        )
    return chosen


VIEWPORTS = _wanted_viewports(sys.argv)

report: dict = {"url": URL, "viewports": {}}


def note(vp: str, key: str, value) -> None:
    report["viewports"].setdefault(vp, {})[key] = value
    print(f"  [{vp}] {key}: {value}")


def shot(page: Page, name: str) -> None:
    page.screenshot(path=str(OUT / name), full_page=False)


def shot_card(page: Page, name: str) -> None:
    """Screenshot with the song card in frame.

    Without this the viewport can sit anywhere down the page - the first 390
    run produced a picture of the playback controls and called it the Backing
    card.
    """
    page.evaluate(
        """() => { const el = document.querySelector('.sc-frag-hero');
                   if (el) el.scrollIntoView({block: 'start'}); }"""
    )
    page.wait_for_timeout(900)
    page.screenshot(path=str(OUT / name), full_page=False)


# --- readers -------------------------------------------------------------

HERO_JS = """() => {
  const img = document.querySelector('img.sc-heroart');
  if (!img) return null;
  const src = img.getAttribute('src') || '';
  const pic = img.closest('picture');
  const srcset = pic ? [...pic.querySelectorAll('source')].map(s => s.getAttribute('srcset')) : [];
  const frag = img.closest('.sc-frag-hero');
  const title = document.querySelector('.sc-title');
  const artist = document.querySelector('.sc-artist');
  const r = el => { if (!el) return null; const b = el.getBoundingClientRect();
    return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height)}; };
  return {
    src, srcset,
    file: (src.split('/').pop() || '').split('?')[0],
    classes: frag ? frag.className : '',
    hero: r(img), title: r(title), artist: r(artist),
    titleText: title ? title.innerText.trim() : '',
    artistText: artist ? artist.innerText.trim() : '',
  };
}"""

PILL_JS = """() => {
  const out = [];
  const btns = document.querySelectorAll('[class*="st-key-genre_pill_"] button, [class*="st-key-genre_more_"] button');
  for (const b of btns) {
    const cs = getComputedStyle(b);
    out.push({
      text: (b.innerText || '').trim(),
      kind: b.getAttribute('kind'),
      hasImage: cs.backgroundImage.includes('data:image'),
      bgImgHead: cs.backgroundImage.slice(0, 60),
    });
  }
  return out;
}"""


def pill_grid_present(page: Page) -> bool:
    return bool(page.evaluate(
        """() => !!document.querySelector('[class*="genre_filter_pill_grid"]')"""
    ))


def open_songs(page: Page) -> bool:
    """Open Songs and settle on the CATALOG library, not the Custom hub.

    A custom progression left active in data/ makes the Songs page render the
    Custom hub, which has no genre pills at all - that silently produced a
    screenshot of the wrong page on the first run, so this now insists.
    """
    expand_sidebar(page)
    expand_pages_nav(page)
    click_nav(page, "Songs") or click_button_has(page, r"Song Selection")
    wait_idle(page, 4000)
    for _ in range(4):
        if pill_grid_present(page):
            return True
        # At 390 the sidebar is translated off-canvas (its Songs button sits at
        # x=-300, y=-4077, and a 0x0 duplicate shares its key), so coordinate
        # clicks land on nothing. Dispatch the DOM click at the widget itself.
        click_nav(page, "Songs")
        wait_idle(page, 2500)
        if not pill_grid_present(page):
            page.evaluate(
                '''() => {
                  const b = [...document.querySelectorAll(
                    '[class*="st-key-sidebar_goto_song_selection"] button')];
                  const t = b.find(x => x.getBoundingClientRect().width > 0) || b[0];
                  if (t) t.click();
                }'''
            )
        wait_idle(page, 4000)
        ensure_songs_catalog_source(page)
        wait_idle(page, 2500)
        click_button_has(page, r"Use catalog song instead")
        wait_idle(page, 2000)
    return pill_grid_present(page)


def select(page: Page, title: str) -> bool:
    ok = pick_active_song_from_dropdown(page, title)
    wait_idle(page, 4000)
    return bool(ok)


def goto_backing(page: Page) -> bool:
    """Navigate to Backing and PROVE it, via the card's own p-backing class.

    click_nav returns True at 390 without actually navigating (the sidebar is
    off-canvas), which silently left an earlier run measuring the Songs card
    and calling it the Backing card.
    """
    for _ in range(4):
        if page.evaluate("""() => !!document.querySelector('.sc-frag-hero.p-backing')"""):
            return True
        click_nav(page, "Backing")
        wait_idle(page, 4000)
        if page.evaluate("""() => !!document.querySelector('.sc-frag-hero.p-backing')"""):
            return True
        page.evaluate(
            """() => {
              const want = 'backing';
              const b = [...document.querySelectorAll(
                'section[data-testid="stSidebar"] button, button')]
                .find(x => (x.innerText || '').trim().toLowerCase().endsWith(want));
              if (b) b.click();
            }"""
        )
        wait_idle(page, 5000)
    return page.evaluate("""() => !!document.querySelector('.sc-frag-hero.p-backing')""")


def hero(page: Page) -> dict | None:
    return page.evaluate(HERO_JS)


def overlap(title: dict | None, hero_box: dict | None) -> float:
    """Fraction of the title box that sits inside the artwork box."""
    if not title or not hero_box or not title["w"] or not title["h"]:
        return -1.0
    x = max(0, min(title["x"] + title["w"], hero_box["x"] + hero_box["w"]) - max(title["x"], hero_box["x"]))
    y = max(0, min(title["y"] + title["h"], hero_box["y"] + hero_box["h"]) - max(title["y"], hero_box["y"]))
    return round((x * y) / float(title["w"] * title["h"]), 3)


# --- the run -------------------------------------------------------------

def run_viewport(browser, vp_name: str, vp: dict) -> None:
    page = browser.new_page(viewport=vp)
    page.goto(URL, wait_until="domcontentloaded", timeout=120000)
    wait_idle(page, 4000)
    on_catalog = open_songs(page)
    note(vp_name, "catalog_library_reached", on_catalog)
    if not on_catalog:
        note(vp_name, "BLOCKER", "Songs page never showed the genre pill grid")
        shot(page, f"00-blocker-no-pill-grid-{vp_name}.png")
        page.close()
        return

    # 1. the genre selector, with the Holiday logo on its pill
    click_button_has(page, r"Clear filters")
    wait_idle(page, 1500)
    page.evaluate(
        """() => { const el = document.querySelector('[class*="genre_filter_pill_grid"]');
                   if (el) el.scrollIntoView({block: 'center'}); }"""
    )
    wait_idle(page, 500)
    shot(page, f"01-holiday-selector-{vp_name}.png")
    pills = page.evaluate(PILL_JS)
    hol = [p for p in pills if p["text"].strip().lower().endswith("holiday")]
    note(vp_name, "holiday_pill_present", bool(hol))
    note(vp_name, "holiday_pill", hol[0] if hol else None)
    note(vp_name, "holiday_pill_has_logo_image", bool(hol and hol[0]["hasImage"]))
    note(vp_name, "holiday_pill_label_has_no_emoji", bool(hol and hol[0]["text"].strip() == "Holiday"))

    # 2. Holiday-filtered catalog
    # Pills read like "🎷 Jazz"; Holiday has a logo image instead of an
    # emoji, so match the NAME at the end rather than the whole label.
    clicked = click_button_has(page, r"(^|\s)Holiday$")
    wait_idle(page, 3000)
    shot(page, f"02-holiday-filtered-{vp_name}.png")
    body = page.inner_text("body")
    found = [t for t in CHRISTMAS if t in body]
    note(vp_name, "holiday_filter_clicked", clicked)
    note(vp_name, "christmas_titles_visible_under_holiday", len(found))
    note(vp_name, "christmas_titles_missing", [t for t in CHRISTMAS if t not in body])
    click_button_has(page, r"Clear filters")
    wait_idle(page, 2000)

    # 3. every Christmas song, Songs card
    songs_art = {}
    for title in CHRISTMAS:
        if not select(page, title):
            songs_art[title] = "SELECT-FAILED"
            continue
        h = hero(page)
        songs_art[title] = h["file"] if h else "NO-HERO"
        if title == "White Christmas":
            shot_card(page, f"03-christmas-songs-card-{vp_name}.png")
            note(vp_name, "christmas_card_hero", h)
            note(vp_name, "christmas_title_overlap_fraction",
                 overlap(h.get("title") if h else None, h.get("hero") if h else None))
    note(vp_name, "songs_card_artwork", songs_art)
    note(vp_name, "all_seven_use_christmas_svg",
         all(v == "christmas.svg" for v in songs_art.values()))

    # 4. Backing card, and artwork stability under musical changes
    select(page, "White Christmas")
    on_backing = goto_backing(page)
    note(vp_name, "backing_page_reached", on_backing)
    if on_backing:
        wait_idle(page, 3000)
        shot_card(page, f"04-christmas-backing-card-{vp_name}.png")
        before = hero(page)
        note(vp_name, "backing_card_hero", before)

        stability = {"start": before["file"] if before else None}
        for label, fn in (
            ("groove", lambda: set_baseweb_select(page, "Groove", "Bossa nova")),
            # Backing tempo is a number input, not a select.
            ("tempo", lambda: bump_number_input(page, "BPM", 2)),
            ("practice_key", lambda: set_baseweb_select(page, "Practice Key", "F")),
            ("instrument", lambda: set_instrument(page, "Piano")),
        ):
            try:
                fn()
            except Exception as exc:  # a control that moved must not lose the run
                stability[label] = f"CONTROL-ERROR {exc!r}"
                continue
            wait_idle(page, 3500)
            h = hero(page)
            stability[label] = h["file"] if h else "NO-HERO"
        shot_card(page, f"05-christmas-backing-after-changes-{vp_name}.png")
        note(vp_name, "artwork_stability", stability)
        note(vp_name, "artwork_survived_all_changes",
             all(v == "christmas.svg" for v in stability.values()))
        open_songs(page)

    # 5. Jewish card, for visual comparison
    if select(page, JEWISH_SONG):
        h = hero(page)
        shot_card(page, f"06-jewish-card-{vp_name}.png")
        note(vp_name, "jewish_card_art", h["file"] if h else None)
        note(vp_name, "jewish_title_overlap_fraction",
             overlap(h.get("title") if h else None, h.get("hero") if h else None))

    # 6. Kenny G under Pop
    if select(page, POP_SONG):
        h = hero(page)
        shot_card(page, f"07-kennyg-pop-card-{vp_name}.png")
        note(vp_name, "kennyg_card_art", h["file"] if h else None)
        note(vp_name, "kennyg_classes", h["classes"] if h else None)

    page.close()


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for vp_name, vp in VIEWPORTS:
            print(f"== viewport {vp_name} ==")
            try:
                run_viewport(browser, vp_name, vp)
            except Exception as exc:
                report["viewports"].setdefault(vp_name, {})["FATAL"] = repr(exc)
                print(f"  [{vp_name}] FATAL {exc!r}")
        browser.close()
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT / 'report.json'}")
    print(f"screenshots in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
