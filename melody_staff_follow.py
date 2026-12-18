"""The melody staff follows the take that is SOUNDING: its position, its chord and (Key Cycling) its key.

User, 2026-12-10: "What I HEAR and what I SEE must match precisely." The staff (Practice Melody, a Composition's
Original Melody, an AMI exercise) is drawn in its own component frame. Four causes made it trail the music:

* Its key came from the server's last run. Key Cycling changes key in the browser, so the staff showed the previous
  key until a whole server round trip had finished, and a key further behind when passes outran the server. The
  staff now carries every key of the cycle and shows the one whose take is sounding.
* It kept the first ``<audio>`` it found for as long as that element stayed on the page. Another player, or Key
  Cycling's second buffer, could be the one sounding, and the staff then stood still on an earlier measure.
* Its chord moved only when a melody note started, so a note held over a chord change kept the old chord lit. Chords
  now change at the Lead Sheet's own chord times (``practice_melody_sync``).
* A measure stayed lit after the music had left the staff (an intro, another section, a stop).

There is no clock here. Position is ``currentTime`` of the element that sounds, read again on every frame; nothing is
estimated, delayed or carried forward, and nothing is reset by a new take or a new frame, because the next frame
simply reads whatever sounds then.

Plain JavaScript, not an f-string: ``staff_follow_js`` fills the ``__PM__`` configuration in.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Mapping, Sequence

#: Rendered beside the staff on every run: the key the server shows when nothing sounds (before Play, after Stop).
#: Outside the frame on purpose -- the frame's own HTML is then the same in every key, so a key change never reloads it.
CYCLE_KEY_MARKER_CLASS = "pm-cycle-key"

#: JavaScript shared with the panels' transport strip (``panel_transport``): which take sounds, where, in which key.
#: Uses ``app`` (the window that holds the Streamlit app) and ``lastEnd`` (seconds) from the code around it.
SOUNDING_TAKE_JS = r"""  // ---- the take that sounds now -------------------------------------------------------------------------------
  function audible(a) {
    try { return !!a && !a.paused && !a.ended && !a.muted && Number(a.volume) > 0.01; } catch (e) { return false; }
  }
  function cycleOn() { try { return !!(app.__kcDual && app.__kcDual.enabled); } catch (e) { return false; } }
  // The key a take was rendered for: the server's own URL -> key map, else the label on the element.
  function takeKey(a) {
    try {
      var url = String(a.getAttribute("data-kc-url") || a.getAttribute("src") || ""), map = app.__kcUrlToKey || {};
      if (url && map[url]) return String(map[url]).trim();
      for (var k in map) if (k && map[k] && url && (url.indexOf(k) !== -1 || k.indexOf(url) !== -1)) return String(map[k]).trim();
      return String(a.getAttribute("data-kc-sounding") || "").trim();
    } catch (e) { return ""; }
  }
  // Ordinary Backing: the page's own player, or the Lead Sheet's in its frame. A take shorter than
  // ``lastEnd``, the timeline of whoever asks, is something else (an uploaded melody, a recording, a preview) and is never taken for the backing.
  function isBackingTake(a) {
    try {
      if (String(a.id || "").indexOf("kc-") === 0) return false;
      if (a.closest && a.closest('[class*="st-key-bk_upref_"]')) return false;
      return isFinite(a.duration) && a.duration >= lastEnd - 0.5;
    } catch (e) { return false; }
  }
  var pool = [], pooledAt = 0;
  function players() {
    var t = Date.now();
    if (t - pooledAt < 400 && pool.every(function (a) { return a.isConnected; })) return pool;
    pooledAt = t; pool = [];
    try {
      [].push.apply(pool, app.document.querySelectorAll("audio"));
      app.document.querySelectorAll("iframe").forEach(function (f) {
        try { if (f.contentDocument) [].push.apply(pool, f.contentDocument.querySelectorAll("audio")); } catch (e) {}
      });
    } catch (e2) {}
    return pool;
  }
  var current = null;
  function sounding() {
    var el = null;
    if (cycleOn()) {
      var kc = [];
      try { kc = [].slice.call(app.document.querySelectorAll('audio[id^="kc-"]')); } catch (e) {}
      // At a hand-off the take nearest its start is the one that has just begun (the navigator's own rule).
      kc.filter(audible).forEach(function (a) { if (!el || a.currentTime < el.currentTime) el = a; });
      if (!el) { try { el = app.__kcActiveAudio ? app.__kcActiveAudio() : null; } catch (e3) {} }
      if (!el) return null;
      return { el: el, t: Number(el.currentTime) || 0, playing: audible(el), key: takeKey(el), cycle: true };
    }
    if (audible(current) && current.isConnected && isBackingTake(current)) el = current;
    else {
      var live = players().filter(function (a) { return audible(a) && isBackingTake(a); });
      live.sort(function (a, b) { return Math.abs(a.duration - lastEnd) - Math.abs(b.duration - lastEnd); });
      el = live[0] || null;
      if (el) current = el;
      else if (current && current.isConnected && isBackingTake(current)) el = current;   // paused: keep its place
    }
    if (!el) { current = null; return null; }
    return { el: el, t: Number(el.currentTime) || 0, playing: audible(el), key: "", cycle: false };
  }
"""

_FOLLOW_JS = r"""
(function () {
  var PM = __PM__;
  var measureTimeline = PM.timeline || [];
  if (!measureTimeline.length) return;
  var app;
  try { app = window.parent; void app.document.body; } catch (e) { return; }

  var lastEnd = 0;
  measureTimeline.forEach(function (m) { lastEnd = Math.max(lastEnd, Number(m.end) || 0); });
__TAKE__
  // ---- the key on the staff -----------------------------------------------------------------------------------
  var LETTER = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
  function keyId(k) {
    var m = /^\s*([A-Ga-g])([#b♯♭]*)\s*(.*)$/.exec(String(k || ""));
    if (!m) return "";
    var pc = LETTER[m[1].toUpperCase()];
    for (var i = 0; i < m[2].length; i++) pc += (m[2][i] === "#" || m[2][i] === "♯") ? 1 : -1;
    var minor = /^(m(?!aj)|min)/i.test(m[3]) && !/^M(?!in)/.test(m[3]);
    return (((pc % 12) + 12) % 12) + (minor ? "m" : "");
  }
  var variants = {}, order = [], shownKey = "", shownPaper = null, ready = {};
  (PM.keys || []).forEach(function (v) {
    var id = keyId(v.key);
    if (!id || variants[id]) return;
    variants[id] = v; order.push(id);
  });
  function perLine() {
    return pmIsNarrowViewport() ? pmMobileMeasuresPerLine : pmDesktopMeasuresPerLine;
  }
  // A staff in another key is engraved ahead of time in an invisible box, so a key change only swaps boxes: engraving
  // a whole song at the change would itself be late.
  var HIDDEN = "position:absolute;left:0;right:0;top:0;visibility:hidden;pointer-events:none;height:0;overflow:hidden;";
  function paperFor(id) {
    if (ready[id]) return ready[id];
    var box = document.createElement("div");
    box.className = "pm-paper";
    box.style.cssText = HIDDEN;
    box.appendChild(document.createElement("div"));      // abcjs sizes the element it draws into with inline styles
    document.body.appendChild(box);
    pmRenderAbc(perLine(), variants[id].abc, box.firstChild);
    ready[id] = box;
    return box;
  }
  function prepareNeighbours() {
    var i = order.indexOf(shownKey), n = order.length;
    if (i < 0 || n < 2) return;
    var want = [order[(i + 1) % n], order[(i - 1 + n) % n], order[(i + 2) % n]].filter(function (id) { return !ready[id]; });
    if (!want.length) return;
    paperFor(want[0]);
    if (want.length > 1) window.setTimeout(prepareNeighbours, 120);
  }
  function showKey(key) {
    var id = keyId(key);
    if (!variants[id] || id === shownKey) return false;
    var first = !shownKey, box = paperFor(id), base = document.getElementById("paper");
    clearHighlight();
    if (shownPaper) { shownPaper.removeAttribute("id"); shownPaper.style.cssText = HIDDEN; }
    else if (first && base) { base.removeAttribute("id"); base.style.display = "none"; }
    box.id = "paper"; box.style.cssText = "";
    shownPaper = box; shownKey = id; boxEl = null;
    var label = document.getElementById("pm-key-label");
    if (label) label.textContent = variants[id].label || "";
    try { if (window.__pmFit) window.__pmFit(); } catch (eFit) {}
    window.setTimeout(prepareNeighbours, 60);
    return true;
  }
  function serverKey() {
    try {
      var m = app.document.querySelector(".__MARKER__[data-key]");
      return m ? String(m.getAttribute("data-key") || "") : "";
    } catch (e) { return ""; }
  }
  // What sounds; in the silence of a Previous / Next still being prepared, the key asked for; else the server's key.
  function keyNow(take) {
    if (take && take.cycle && take.playing && take.key) return take.key;
    if (take && take.cycle) {
      try {
        var p = app.__kcPendingTakeNow ? app.__kcPendingTakeNow() : null;
        if (p && p.key) return p.key;
      } catch (e) {}
      if (take.key && take.t > 0.05) return take.key;
    }
    return serverKey() || (take && take.key) || (PM.keys && PM.keys[0] && PM.keys[0].key) || "";
  }

  // ---- the highlight ------------------------------------------------------------------------------------------
  var lastKey = null, lastNote = "", lastChord = "", boxEl = null, pmPlaying = false, pmMatched = false;
  function each(sel, fn) { [].forEach.call(document.querySelectorAll(sel), fn); }
  function clearNote() {
    each(".pm-current-note, .pm-current-lyric", function (el) { el.classList.remove("pm-current-note", "pm-current-lyric"); });
    lastNote = "";
  }
  function clearChord() {
    each(".pm-current-chord", function (el) { el.classList.remove("pm-current-chord"); });
    lastChord = "";
  }
  function clearHighlight() {
    each(".pm-current-measure", function (el) { el.classList.remove("pm-current-measure"); });
    clearNote(); clearChord();
    if (boxEl) boxEl.style.display = "none";
    lastKey = null;
  }
  function classLike(el, re) { return [].slice.call(el.classList).filter(function (c) { return re.test(c); })[0] || null; }
  function measureClass(m) {
    if (typeof m.measure === "number") return "abcjs-mm" + m.measure;
    var n = document.querySelectorAll("#paper .abcjs-note")[m.note_start];
    return (m.note_end > m.note_start && n) ? classLike(n, /^abcjs-mm[0-9]+$/) : null;
  }
  function chordsIn(mm) {
    if (!mm) return [];
    return [].slice.call(document.querySelectorAll("#paper .abcjs-chord." + mm)).sort(function (a, b) {
      return a.getBoundingClientRect().left - b.getBoundingClientRect().left;
    });
  }
  function positionBox(els) {
    var svg = document.querySelector("#paper svg");
    if (!svg || !els.length) return;
    if (!boxEl || !boxEl.isConnected) {
      boxEl = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      boxEl.id = "pm-highlight-box";
      svg.insertBefore(boxEl, svg.firstChild);
    }
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    els.forEach(function (el) {
      try {
        var b = el.getBBox();
        x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.width); y1 = Math.max(y1, b.y + b.height);
      } catch (e) {}
    });
    if (!isFinite(x0)) return;
    boxEl.setAttribute("x", x0 - 10); boxEl.setAttribute("y", y0 - 14);
    boxEl.setAttribute("width", Math.max(1, x1 - x0 + 20)); boxEl.setAttribute("height", Math.max(1, y1 - y0 + 28));
    boxEl.style.display = "block";
  }
  // The note sounding at ``t`` (none during a rest) and its syllable.
  function highlightNote(match, t) {
    var f = (t - match.start) / Math.max(0.001, match.end - match.start), idx = -1, notes = match.notes || [];
    for (var i = 0; i < notes.length; i++) if (f >= notes[i][0] - 1e-6) idx = i;
    if (idx >= 0 && f >= notes[idx][0] + notes[idx][1] - 1e-6) idx = -1;
    var id = match.key + "#" + idx;
    if (id === lastNote) return;
    clearNote(); lastNote = id;
    var el = idx < 0 ? null : document.querySelectorAll("#paper .abcjs-note")[match.note_start + idx];
    if (!el) return;
    el.classList.add("pm-current-note");
    var mm = classLike(el, /^abcjs-mm[0-9]+$/), nn = classLike(el, /^abcjs-n[0-9]+$/);
    var lyric = mm && nn && document.querySelector("#paper .abcjs-lyric." + mm + "." + nn);
    if (lyric) lyric.classList.add("pm-current-lyric");
  }
  // The chord sounding at ``t``: the Lead Sheet's own chord starts for this bar, whatever the melody does meanwhile.
  function highlightChord(match, t) {
    var starts = match.chords || [], idx = 0;
    for (var i = 0; i < starts.length; i++) if (t >= starts[i] - 1e-6) idx = i;
    var id = match.key + "@" + match.start + "#" + idx;
    if (id === lastChord) return;
    clearChord(); lastChord = id;
    var drawn = chordsIn(measureClass(match)), el = null;
    if (drawn.length === Math.max(1, starts.length)) el = drawn[idx];
    else if (drawn.length) {
      // A staff whose bar is written with other chords than Backing plays there: the last one at or before this point.
      var f = (t - match.start) / Math.max(0.001, match.end - match.start);
      el = drawn[Math.min(drawn.length - 1, Math.max(0, Math.floor(f * drawn.length)))];
    }
    if (el) el.classList.add("pm-current-chord");
  }
  function windowAt(t) {
    var lo = 0, hi = measureTimeline.length - 1;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1, m = measureTimeline[mid];
      if (t < m.start) hi = mid - 1; else if (t >= m.end) lo = mid + 1; else return m;
    }
    // The last chord ringing out after the final bar still belongs to it.
    var last = measureTimeline[measureTimeline.length - 1];
    return (t >= last.end && t < last.end + 3) ? last : null;
  }
  function followTarget() {
    return (boxEl && boxEl.isConnected && boxEl.style.display !== "none") ? boxEl : document.querySelector(".pm-current-measure");
  }
  function highlightFor(t) {
    var match = windowAt(t);
    if (!match) {
      // Nothing of this staff plays now (an intro bar, a section another staff shows): nothing stays lit, and the
      // page controller lets the Lead Sheet lead meanwhile.
      pmMatched = false;
      if (lastKey !== null) clearHighlight();
      return;
    }
    pmMatched = true;
    var id = match.key + "@" + match.start;
    if (id !== lastKey) {
      clearHighlight(); lastKey = id;
      var notes = document.querySelectorAll("#paper .abcjs-note"), els = [];
      for (var i = match.note_start; i < match.note_end && i < notes.length; i++) els.push(notes[i]);
      if (!els.length) {                       // a bar of rests is a bar too
        var mm = measureClass(match);
        if (mm) els = [].slice.call(document.querySelectorAll("#paper .abcjs-rest." + mm));
      }
      els.forEach(function (el) { el.classList.add("pm-current-measure"); });
      positionBox(els);
      var target = followTarget();
      // The page moves only through the one page controller, which honours the musician's own scrolling.
      try { if (target && window.top.__lsFollow) window.top.__lsFollow.request(PM.followId, target, { why: "measure" }); } catch (e) {}
    }
    highlightNote(match, t);
    highlightChord(match, t);
  }

  // Paused at 0:00 (Back to loop start while paused) is a place in the music; stopped at 0:00 is not.
  function pausedNow() {
    try { return String((app.__backingTransportState || {}).transport || "") === "paused"; } catch (e) { return false; }
  }
  function tick() {
    try {
      var take = sounding();
      if (order.length) showKey(keyNow(take));
      pmPlaying = !!(take && take.playing);
      if (!take || (!take.playing && !(take.t > 0.05) && !pausedNow())) {       // stopped, or not started
        pmMatched = false;
        if (lastKey !== null) clearHighlight();
      } else highlightFor(take.t);                              // playing, or paused / moved to this place
      window.__pmNow = { t: take ? take.t : null, playing: pmPlaying, key: shownKey ? variants[shownKey].key : "",
                         takeKey: take ? take.key : "", measure: lastKey, chord: lastChord, note: lastNote, at: Date.now() };
    } catch (e) { window.__pmError = String(e && e.stack || e); }
  }
  (function frame() { tick(); window.requestAnimationFrame(frame); })();
  window.setInterval(tick, 100);      // a frame the browser is not painting gets no animation frames
  window.__pmRelayout = function () {
    if (!order.length) { lastKey = null; return; }
    Object.keys(ready).forEach(function (id) { if (id !== shownKey) { ready[id].remove(); delete ready[id]; } });
    if (shownKey) pmRenderAbc(perLine(), variants[shownKey].abc, ready[shownKey].firstChild);
    boxEl = null; lastKey = null;
    window.setTimeout(prepareNeighbours, 60);
  };

  // One page controller for every surface (lead_sheet_page_follow).
  var tries = 0;
  function pmRegister() {
    try {
      var ctl = window.top.__lsFollow, fe = window.frameElement;
      if (ctl && fe && ctl.register) {
        ctl.register({ id: PM.followId, priority: PM.followPriority, frame: fe, transport: false,
          playing: function () { return pmPlaying; },
          hasCurrent: function () { return pmMatched && !!document.querySelector(".pm-current-measure"); },
          current: function () { return pmMatched ? followTarget() : null; } });
        return;
      }
    } catch (e) {}
    if (++tries < 40) setTimeout(pmRegister, 250);
  }
  pmRegister();
})();
"""


def staff_follow_js(
    measure_sync: Sequence[Mapping[str, Any]],
    *,
    follow_id: str,
    follow_priority: int,
    keys: Sequence[Mapping[str, str]] = (),
) -> str:
    """The follower for one staff. ``keys``: ``{key, label, abc}`` per key of the running cycle, in cycle order."""
    config = {
        "timeline": [dict(m) for m in measure_sync],
        "followId": follow_id,
        "followPriority": int(follow_priority),
        "keys": [dict(k) for k in keys],
    }
    payload = json.dumps(config).replace("</", "<\\u002f")
    code = _FOLLOW_JS.replace("__TAKE__", SOUNDING_TAKE_JS).replace("__MARKER__", CYCLE_KEY_MARKER_CLASS)
    return code.replace("__PM__", payload)


def cycle_key_marker_html(key: str) -> str:
    """The key the server shows, for the staff to use while nothing sounds."""
    import html

    return (
        f'<span class="{CYCLE_KEY_MARKER_CLASS}" data-key="{html.escape(str(key or ""), quote=True)}" '
        'aria-hidden="true" style="display:none"></span>'
    )


_STAVES: dict[Any, list[dict[str, str]]] = {}


def cycle_staves(
    melody: Any,
    sequence: Sequence[str],
    *,
    display_key: Callable[[str], str],
    in_key: Callable[[str], Any] | None,
    section_ids: Sequence[str],
    clef: str = "treble",
) -> list[dict[str, str]]:
    """The shown melody in every key of the cycle: ``{key, label, abc}`` in cycle order.

    ``key`` is the cycle's own concert token (the one its takes are labelled with); the notes are in the key the
    musician reads for it (written pitch, a guitar shape, a spelling choice). ``in_key`` returns the melody for a
    reading key; a key it cannot supply is the same melody transposed. Empty unless every key could be drawn: a staff
    that followed only some keys would stand still in the others.
    """
    from practice_melody_notation import practice_melody_sections_abc
    from practice_melody_transpose import transpose_practice_melody

    tokens = [t for t in dict.fromkeys(str(k or "").strip() for k in sequence) if t]
    readings = [str(display_key(t) or t) for t in tokens]
    if not tokens:
        return []
    # The same melody, keys and clef are asked for again on every run while the cycle plays.
    asked = (in_key(readings[0]) if in_key is not None else None) or melody
    cache_key = (asked, tuple(tokens), tuple(readings), tuple(section_ids), clef, in_key is None)
    if cache_key in _STAVES:
        return [dict(v) for v in _STAVES[cache_key]]
    out: list[dict[str, str]] = []
    for token, reading in zip(tokens, readings):
        shown = in_key(reading) if in_key is not None else None
        if shown is None or shown.key_center != reading:
            shown = transpose_practice_melody(melody, new_key_center=reading)
        by_id = {s.section_id: s for s in shown.sections}
        sections = [by_id[i] for i in section_ids if i in by_id]
        if len(sections) != len(section_ids):
            return []
        whole = len(sections) == len(shown.sections)
        out.append({
            "key": token,
            "label": f"Key: {key_name(reading)}",
            "abc": practice_melody_sections_abc(shown, list(shown.sections) if whole else sections, clef=clef),
        })
    while len(_STAVES) >= 12:
        _STAVES.pop(next(iter(_STAVES)), None)
    _STAVES[cache_key] = [dict(v) for v in out]
    return out


def key_name(key: str) -> str:
    """"Bbm" -> "B\u266d minor"."""
    from music_theory import split_chord

    root, quality = split_chord(str(key or "").strip())
    pretty = root[:1] + root[1:].replace("b", "\u266d").replace("#", "\u266f")
    minor = str(quality or "").strip().lower().startswith("m") and not str(quality).strip().lower().startswith("maj")
    return f"{pretty} {'minor' if minor else 'major'}"
