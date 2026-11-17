"""Measure the two reported phone-width clipping defects, before and after a fix.

1. Karaoke setlist: every status chip (Catalog / Custom / Composition source chip, Now Editing /
   Now Singing marker) above a queued song must be fully visible - nothing covering its centre or
   its corners, not cut by an ancestor with hidden overflow.
2. Songs page: no text in the Song Selection introduction is clipped (content larger than its
   box with hidden overflow, an ellipsis, or a line clamp).

    python -X utf8 scripts/_probe_mobile_clipping.py http://127.0.0.1:<port> [--width 390]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parent))
URL = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8660")
WIDTH = int(sys.argv[sys.argv.index("--width") + 1]) if "--width" in sys.argv else 390

from _accept_issue69_karaoke_transposition import click_key, click_text, settle, wait_for_app  # noqa: E402
from _accept_karaoke_qa import open_karaoke  # noqa: E402
import _accept_issue78c_visibility as H  # noqa: E402
from walk_creative_backing_matrix import click_nav, expand_sidebar, set_baseweb_select  # noqa: E402
from walk_guitar_shape_key import pick_song  # noqa: E402

OUT = SCRIPTS / "evidence-mobile-clipping"
OUT.mkdir(parents=True, exist_ok=True)
RESULTS: list = []
NOTES: list = []

CHIPS_JS = """async () => {
  const out = [];
  const chips = [...document.querySelectorAll('.ui-karaoke-row-source, .ui-karaoke-row-marker')];
  for (const c of chips) {
    // Centre the chip first, so a fixed bar at the window's edge cannot be what covers it.
    c.scrollIntoView({block: 'center'});
    await new Promise((res) => setTimeout(res, 250));
    const r = c.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) { out.push({text: c.innerText.trim(), zero: true}); continue; }
    const wrap = c.closest('.ui-karaoke-pick-wrap') || c.parentElement;
    // Points INSIDE the pill shape (it is fully rounded: corners lie outside it).
    const inset = r.height / 2, cy = r.top + r.height / 2;
    const pts = [[r.left + r.width / 2, cy], [r.left + inset, cy], [r.right - inset, cy],
                 [r.left + r.width / 2, r.top + 2], [r.left + r.width / 2, r.bottom - 2]];
    let coveredBy = '';
    const covered = pts.filter(([x, y]) => {
      const e = document.elementFromPoint(x, y);
      // Covered = something outside this chip's own row strip is on top at that point.
      const ok = e && (e === c || c.contains(e) || e === wrap || (wrap && wrap.contains(e) && !e.closest('button')));
      if (!ok && e && !coveredBy) coveredBy = e.tagName + ' testid=' + (e.getAttribute('data-testid') || '');
      return !ok;
    }).length;
    out.push({text: c.innerText.trim(), top: Math.round(r.top), h: Math.round(r.height), covered, coveredBy});
  }
  return out;
}"""

CLIPPED_TEXT_JS = """() => {
  const main = document.querySelector('[data-testid="stMain"]') || document.body;
  const hits = [];
  main.querySelectorAll('p, span, div, h1, h2, h3, li, small').forEach((e) => {
    if (!e.innerText || e.children.length > 3) return;
    const cs = getComputedStyle(e);
    const hidesX = /(hidden|clip)/.test(cs.overflowX) || cs.textOverflow === 'ellipsis';
    const hidesY = /(hidden|clip)/.test(cs.overflowY) || (cs.webkitLineClamp && cs.webkitLineClamp !== 'none');
    const over = (hidesX && e.scrollWidth > e.clientWidth + 1) || (hidesY && e.scrollHeight > e.clientHeight + 1);
    if (over) {
      const r = e.getBoundingClientRect();
      if (r.width > 0 && r.height > 0)
        hits.push({text: e.innerText.trim().slice(0, 90), cls: (e.className || '').toString().slice(0, 60),
                   sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight,
                   clamp: cs.webkitLineClamp, ws: cs.whiteSpace});
    }
  });
  return {hits, overflowX: document.documentElement.scrollWidth > window.innerWidth + 1};
}"""


def mark(gate: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((gate, bool(ok), detail))
    print(f"  {'PASS' if ok else 'FAIL'}  [{WIDTH}px] {gate}" + (f"  [{detail}]" if detail else ""), flush=True)
    return bool(ok)


def main() -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(30000)
        H.URL = URL
        try:
            page.goto(URL, wait_until="domcontentloaded")
            settle(page, 5)
            wait_for_app(page, 300)
            # --- Songs page ------------------------------------------------------------------
            H.open_studio_page(page, "Song Selection", "song selection", tries=6)
            settle(page, 5)
            page.set_viewport_size({"width": WIDTH, "height": 800})
            settle(page, 4)
            songs = page.evaluate(CLIPPED_TEXT_JS)
            NOTES.append(f"songs clipped text: {json.dumps(songs)[:900]}")
            page.screenshot(path=str(OUT / f"songs-{WIDTH}.png"))
            intro = [h for h in songs["hits"] if "song" in h["text"].lower() or "choose" in h["text"].lower()
                     or "pick" in h["text"].lower() or "select" in h["text"].lower()]
            mark("Songs: no clipped introductory text", not intro, f"{intro[:3]}")
            mark("Songs: no sideways page scroll", not songs["overflowX"])
            # --- Karaoke setlist with queued songs --------------------------------------------
            page.set_viewport_size({"width": 1280, "height": 900})
            settle(page, 2)
            for title in ("Say", "Perfect"):
                pick_song(page, NOTES, title, "pop")
                settle(page, 4)
                expand_sidebar(page)
                set_baseweb_select(page, "Instrument", "Voice")
                settle(page, 5)
                click_nav(page, "Songs")
                settle(page, 3)
                click_key(page, "karaoke_add_card_") or click_text(page, "Add to Karaoke Set")
                settle(page, 4)
            click_nav(page, "Songs")
            settle(page, 3)
            open_karaoke(page)
            settle(page, 4)
            page.set_viewport_size({"width": WIDTH, "height": 800})
            settle(page, 4)
            page.locator(".ui-karaoke-pick-wrap").first.scroll_into_view_if_needed()
            settle(page, 2)
            geo = page.evaluate("""() => {
              const c = document.querySelector('.ui-karaoke-row-source, .ui-karaoke-row-marker');
              if (!c) return null;
              const chain = [];
              let a = c;
              for (let i = 0; a && i < 9; i++, a = a.parentElement) {
                const r = a.getBoundingClientRect(), cs = getComputedStyle(a);
                chain.push({tag: a.tagName, cls: String(a.className || '').slice(0, 70), testid: a.getAttribute('data-testid') || '',
                            top: Math.round(r.top), h: Math.round(r.height), pos: cs.position, mt: cs.marginTop, mb: cs.marginBottom,
                            z: cs.zIndex});
              }
              const r = c.getBoundingClientRect();
              const b = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
              const btn = b && b.closest('button'), br = btn ? btn.getBoundingClientRect() : null;
              const bc = btn ? btn.closest('[data-testid="stElementContainer"]') : null, bcr = bc ? bc.getBoundingClientRect() : null;
              return {chain, button: br ? {top: Math.round(br.top), h: Math.round(br.height)} : null,
                      buttonContainer: bcr ? {top: Math.round(bcr.top), h: Math.round(bcr.height),
                        mt: getComputedStyle(bc).marginTop} : null};
            }""")
            NOTES.append(f"chip geometry: {json.dumps(geo)[:2500]}")
            chips = page.evaluate(CHIPS_JS)
            NOTES.append(f"karaoke chips: {json.dumps(chips)[:900]}")
            page.screenshot(path=str(OUT / f"karaoke-{WIDTH}.png"))
            mark("Karaoke: status chips are rendered", bool(chips), f"{len(chips)} chip(s)")
            bad = [c for c in chips if c.get("zero") or c.get("covered") or c.get("cut")]
            mark("Karaoke: every status chip is fully visible (nothing covering it, not cut)", bool(chips) and not bad,
                 f"{bad[:4]}")
        finally:
            (OUT / f"results-{WIDTH}.json").write_text(json.dumps({"results": RESULTS, "notes": NOTES}, indent=1), encoding="utf-8")
            browser.close()
    failed = [g for g, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} gates passed at {WIDTH}px")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
