"""The Backing transport, at hand inside every sheet-music panel on the Backing page.

User, 2026-12-10: "Wherever I'm reading the music, I should be able to control the same backing playback from that
location." Each panel (Practice Melody, Original Melody, every open uploaded melody, the AMI exercise) starts with one
compact strip: Back to loop start | Pause / Resume | Close <panel>.

The strip has no playback of its own -- no player, no timer, no Pause or loop state. It presses the controls that exist:

* Pause / Resume presses the card's Pause / Resume, or the Key Cycling console's while a cycle runs. Its word is read from
  that same control, so two strips, the card and the Lead Sheet cannot disagree.
* Back to loop start presses the Lead Sheet's button when the sheet is open. With the sheet closed it moves the take that
  sounds (or is paused) to the first chord of the loop it is in, by the Lead Sheet's rules: ordinary Backing stays
  paused if it was paused; Key Cycling plays. The key, the song and the cycle are never touched.
* Close presses the panel's own header: only that panel folds, and the music goes on.

With nothing playing (stopped, or still counting in) the two playback buttons are greyed out; Close always works.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Mapping, Sequence

from melody_staff_follow import SOUNDING_TAKE_JS

SLOT_PREFIX = "bk_panel_transport_"
STRIP_HEIGHT = 46


def loop_start_times(timeline: Sequence[Mapping[str, Any]] | None, loops: Any) -> list[float]:
    """When each repetition of the selected range starts in the take (the Lead Sheet's own rule). ``[0.0]`` if unknown."""
    rows = [r for r in (timeline or []) if isinstance(r, Mapping)]
    if not rows:
        return [0.0]
    try:
        count = max(1, int(loops or 1))
        total = max(1, int(rows[-1].get("total_bars") or 0) or max(int(r.get("absolute_bar") or 1) for r in rows))
    except (TypeError, ValueError):
        return [0.0]
    per_loop = max(1, round(total / count))
    starts: dict[int, float] = {}
    for r in rows:
        bar = int(r.get("absolute_bar") or 1)
        if (bar - 1) % per_loop == 0:
            at = float(r.get("start_time") or 0.0)
            starts[bar] = min(starts.get(bar, at), at)
    return sorted(round(t, 4) for t in starts.values()) or [0.0]


_CSS = """
  html, body { margin: 0; background: transparent; overflow: hidden; }
  .strip { display: flex; align-items: center; gap: 6px; padding: 4px 2px; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  button { border: 1px solid rgba(15,23,42,.18); border-radius: 10px; min-height: 36px; padding: 6px 12px; font: 700 .86rem/1 inherit;
           font-family: inherit; font-size: .86rem; font-weight: 700; background: #fff; color: #0f172a; cursor: pointer; white-space: nowrap;
           touch-action: manipulation; }
  button:focus-visible { outline: 3px solid #93c5fd; outline-offset: 1px; }
  button:disabled { opacity: .45; cursor: not-allowed; }
  #toggle { background: #0f172a; border-color: #0f172a; color: #f8fafc; min-width: 6.6em; }
  #toggle[data-mode="resume"] { background: #15803d; border-color: #15803d; color: #fff; }
  #close { margin-left: auto; border-radius: 999px; background: rgba(248,250,252,.96); overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .short { display: none; }
  @media (max-width: 480px) {
    .strip { gap: 5px; padding: 4px 0; }
    button { padding: 6px 8px; font-size: .78rem; }
    #toggle { min-width: 6.1em; }
    .long { display: none; } .short { display: inline; }
  }
  @media (max-width: 420px) {
    .strip { gap: 4px; }
    button { padding: 6px 6px; font-size: .7rem; }
    #toggle { min-width: 5em; }
  }
"""

_JS = r"""
(function () {
  var P = __P__, app;
  try { app = window.parent; void app.document.body; } catch (e) { return; }
  var lastEnd = Number(P.seconds) || 0;
__TAKE__
  var loop = document.getElementById("loop"), toggle = document.getElementById("toggle"), shut = document.getElementById("close");
  function card() {
    try {
      var f = app.document.querySelector(".st-key-backing_card_transport_row iframe"), d = f && f.contentDocument;
      var btn = d && d.getElementById("btn");
      return btn ? { btn: btn, pause: d.getElementById("pz") } : null;
    } catch (e) { return null; }
  }
  function cycling() {
    try {
      return cycleOn() && typeof app.__kcPressCycleTransport === "function"
        && !!app.document.querySelector('[class*="st-key-backing_key_cycle_pause_btn"] button');
    } catch (e) { return false; }
  }
  // "playing" | "paused" | "" (nothing to control: stopped, loading, counting in). Read from the shared controls only.
  function state() {
    var c = card();
    if (!c) return "";
    var s = c.btn.getAttribute("data-state");
    if (s === "stopped") return "";
    if (cycling()) {
      // The console decides, not the card: between two keys, and while a cycle is held, the card can say "starting",
      // and a strip that went grey then left no Resume where the musician was reading. Only a cycle whose first take
      // has not been loaded yet has nothing to control.
      var take = sounding();
      if (!take || !(take.el.currentSrc || take.el.src)) return "";
      try { return app.__kcCyclePressPauses() ? "playing" : "paused"; } catch (e) { return s === "paused" ? "paused" : "playing"; }
    }
    if (s !== "playing" && s !== "paused") return "";
    if (!c.pause || c.pause.hidden) return "";
    return c.pause.getAttribute("data-mode") === "resume" ? "paused" : "playing";
  }
  function paint() {
    var s = state(), mode = s === "paused" ? "resume" : "pause";
    toggle.disabled = !s; loop.disabled = !s;
    if (toggle.getAttribute("data-mode") !== mode) {
      toggle.setAttribute("data-mode", mode);
      toggle.textContent = mode === "resume" ? "\u25B6 Resume" : "\u23F8 Pause";
    }
    toggle.title = s ? (mode === "resume" ? "Resume the backing track" : "Pause the backing track") : "Press Play on the Backing card first";
    loop.title = s ? "Back to the first chord of the current loop" : toggle.title;
  }
  // Every strip on the page repaints in the same moment as the one that was pressed.
  function paintAll() {
    try { app.document.querySelectorAll('[class*="' + P.slot + '"] iframe').forEach(function (f) {
      try { f.contentWindow.__panelTransportPaint(); } catch (e) {} }); } catch (e2) {}
  }
  window.__panelTransportPaint = paint;
  window.__panelTransportState = state;
  toggle.addEventListener("click", function () {
    if (!state()) return;
    if (cycling()) app.__kcPressCycleTransport();
    else card().pause.click();
    paintAll();
  });
  function sheetLoopButton() {
    var out = null;
    try { app.document.querySelectorAll("iframe").forEach(function (f) {
      try { var b = f.contentDocument && f.contentDocument.getElementById("live-loop-start-btn");
            if (b && !b.disabled && f.getBoundingClientRect().height > 0) out = out || b; } catch (e) {} }); } catch (e2) {}
    return out;
  }
  loop.addEventListener("click", function () {
    var s = state();
    if (!s) return;
    var take = sounding(), paused = null;
    // Key Cycling playing: the take that sounds is moved here, Lead Sheet open or not. The sheet's own Loop start goes
    // through Key Cycling's seek-and-play, which pauses whichever buffer the cycle calls active and restarts it from
    // timers (cloud, 2026-12-10, Lead Sheet open: 4 of 4 presses failed, twice silent, once the next key's buffer started).
    var cycPlaying = cycling() && take && take.playing;
    var sheet = cycPlaying ? null : sheetLoopButton();
    if (sheet) { sheet.click(); paintAll(); return; }
    if (!take && !cycling()) {
      // Paused before this strip was drawn: the card keeps the paused take.
      try { paused = app.__backingPausedTake; } catch (e) {}
      if (paused && paused.el && paused.el.isConnected) take = { el: paused.el, t: Number(paused.el.currentTime) || 0 };
    }
    if (!take) return;
    var start = 0;
    (P.loops || [0]).forEach(function (t) { if (t <= take.t + 0.02) start = t; });
    if (cycling() && take.playing) {
      // Playing: the sounding take only moves, as in ordinary Backing. Key Cycling's seek-and-play pauses it and restarts
      // it from timers; with the Lead Sheet closed that restart came 1-1.5 s late, or never (full app, 2026-12-10: 1 of 3
      // presses left both buffers paused at 0:00). The key and the cycle are untouched either way.
      take.el.currentTime = start;
      try { app.__kcLastSeekT = start; } catch (e4) {}
      try { app.document.querySelectorAll("iframe").forEach(function (f) {
        try { if (f.contentWindow && typeof f.contentWindow.__kcRestartChordFollow === "function") f.contentWindow.__kcRestartChordFollow(start); } catch (e5) {} }); } catch (e6) {}
    }
    else if (cycling()) { if (typeof app.__kcSeekAndPlay === "function") app.__kcSeekAndPlay(start); }   // paused: it rewinds and plays
    else {
      take.el.currentTime = start;
      // Resume after a rerun re-created the player starts from the card's record of the place.
      try { if (app.__backingPausedTake) app.__backingPausedTake.t = start; } catch (e3) {}
    }
    paintAll();
  });
  shut.addEventListener("click", function () {
    try {
      var d = window.frameElement.closest("details"), h = d && d.querySelector("summary");
      if (h && d.open) h.click();
    } catch (e) {}
  });
  // It stays at the top of the window while its panel is being read: a long melody is many screens tall. Streamlit wraps
  // an element in boxes of its own height, where nothing can stick, so the outermost of those is the one that is pinned;
  // and a box that clips its content (the panel) is told to clip without becoming a scroller, or it would pin to that.
  function pin() {
    try {
      var box = window.frameElement.closest('[class*="' + P.slot + '"]'), panel = box && box.closest("details");
      var hd = app.document.querySelector('[data-testid="stHeader"]'), main = app.document.querySelector('[data-testid="stMain"]');
      if (!box || !panel) return;
      var h = box.getBoundingClientRect().height;
      while (box.parentElement && box.parentElement !== panel && box.parentElement.getBoundingClientRect().height <= h + 4) box = box.parentElement;
      for (var n = box.parentElement; n && n !== main && n !== app.document.body; n = n.parentElement) {
        var cs = app.getComputedStyle(n);
        if (cs.overflowY === "hidden" || cs.overflowX === "hidden") n.style.setProperty("overflow", "clip", "important");
      }
      var top = (hd ? Math.max(0, Math.round(hd.getBoundingClientRect().bottom)) : 0) + "px";
      if (app.getComputedStyle(box).position === "sticky" && box.style.top === top) return;
      box.style.setProperty("position", "sticky", "important"); box.style.setProperty("top", top, "important");
      box.style.zIndex = "20"; box.style.background = "#fff"; box.style.borderRadius = "10px";
    } catch (e) {}
  }
  paint(); pin();
  window.setInterval(paint, 100);
  window.setInterval(pin, 1000);
})();
"""


def strip_html(panel_name: str, *, timeline: Sequence[Mapping[str, Any]] | None, loops: Any) -> str:
    """One strip. The same for every key and every run of the same take, so a rerun never reloads it."""
    rows = [r for r in (timeline or []) if isinstance(r, Mapping)]
    config = {
        "loops": loop_start_times(rows, loops),
        "seconds": round(max((float(r.get("end_time") or 0.0) for r in rows), default=0.0), 3),
        "slot": SLOT_PREFIX,
    }
    name = html.escape(str(panel_name or "panel"))
    script = _JS.replace("__TAKE__", SOUNDING_TAKE_JS).replace("__P__", json.dumps(config).replace("</", "<\\u002f"))
    return (
        f"<!doctype html><html><head><meta charset='utf-8'><style>{_CSS}</style></head><body>"
        "<div class='strip' role='toolbar' aria-label='Backing playback'>"
        "<button type='button' id='loop' disabled aria-label='Back to loop start'>↺ <span class='long'>Back to loop start</span>"
        "<span class='short'>Loop start</span></button>"
        "<button type='button' id='toggle' data-mode='pause' disabled>⏸ Pause</button>"
        f"<button type='button' id='close'>Close {name}</button></div><script>{script}</script></body></html>"
    )


def render_panel_transport(
    st: Any, panel_name: str, *, slot: str, timeline: Sequence[Mapping[str, Any]] | None, loops: Any
) -> None:
    """Draw the strip at the top of an open panel (inside its expander). Never raises into the page."""
    try:
        import streamlit.components.v1 as components

        key = SLOT_PREFIX + re.sub(r"[^A-Za-z0-9_]+", "_", str(slot or panel_name))[:60]
        with st.container(key=key):
            components.html(strip_html(panel_name, timeline=timeline, loops=loops), height=STRIP_HEIGHT)
    except Exception:
        return


__all__ = ("SLOT_PREFIX", "loop_start_times", "render_panel_transport", "strip_html")
