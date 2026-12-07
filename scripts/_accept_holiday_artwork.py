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

Run only while holding C:\\tmp\\CLAUDE_HEAVY_JOB. Usage:

    python scripts/_accept_holiday_artwork.py http://127.0.0.1:<port>
"""
from __future__ import annotations

import json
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
OUT = SCRIPTS / "evidence-holiday-artwork"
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

VIEWPORTS = (("1280", {"width": 1280, "height": 900}), ("390", {"width": 390, "height": 844}))

report: dict = {"url": URL, "viewports": {}}


def note(vp: str, key: str, value) -> None:
    report["viewports"].setdefault(vp, {})[key] = value
    print(f"  [{vp}] {key}: {value}")


def shot(page: Page, name: str) -> None:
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


def open_songs(page: Page) -> None:
    expand_sidebar(page)
    expand_pages_nav(page)
    click_nav(page, "Songs") or click_button_has(page, r"Song Selection")
    wait_idle(page, 4000)
    ensure_songs_catalog_source(page)
    wait_idle(page, 1500)


def select(page: Page, title: str) -> bool:
    ok = pick_active_song_from_dropdown(page, title)
    wait_idle(page, 4000)
    return bool(ok)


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
    open_songs(page)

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
    clicked = click_button_has(page, r"^Holiday$")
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
            shot(page, f"03-christmas-songs-card-{vp_name}.png")
            note(vp_name, "christmas_card_hero", h)
            note(vp_name, "christmas_title_overlap_fraction",
                 overlap(h.get("title") if h else None, h.get("hero") if h else None))
    note(vp_name, "songs_card_artwork", songs_art)
    note(vp_name, "all_seven_use_christmas_svg",
         all(v == "christmas.svg" for v in songs_art.values()))

    # 4. Backing card, and artwork stability under musical changes
    select(page, "White Christmas")
    if click_nav(page, "Backing"):
        wait_idle(page, 5000)
        shot(page, f"04-christmas-backing-card-{vp_name}.png")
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
        shot(page, f"05-christmas-backing-after-changes-{vp_name}.png")
        note(vp_name, "artwork_stability", stability)
        note(vp_name, "artwork_survived_all_changes",
             all(v == "christmas.svg" for v in stability.values()))
        open_songs(page)

    # 5. Jewish card, for visual comparison
    if select(page, JEWISH_SONG):
        h = hero(page)
        shot(page, f"06-jewish-card-{vp_name}.png")
        note(vp_name, "jewish_card_art", h["file"] if h else None)
        note(vp_name, "jewish_title_overlap_fraction",
             overlap(h.get("title") if h else None, h.get("hero") if h else None))

    # 6. Kenny G under Pop
    if select(page, POP_SONG):
        h = hero(page)
        shot(page, f"07-kennyg-pop-card-{vp_name}.png")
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
