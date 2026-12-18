"""The Multitrack song-position panel: section, repeat, bars, beat, highlighted chord, what is coming, which key.

It only READS the clock the transport / recorder publish (``window.parent[clock_key]`` = seconds from the start
of the count-in), so it can never drift from what is audible. All lookups use ``song_position_map``'s data.
"""
from __future__ import annotations

import html
import json
from typing import Any, Mapping

from song_position_map import section_label


def song_position_strip_html(pmap: Mapping[str, Any], *, layer_id: str, concert_label: str, key_label: str,
                             instrument: str, clock_key: str = "__mtClock") -> str:
    safe = "".join(ch if ch.isalnum() else "_" for ch in str(layer_id))[:60] or "layer"
    spans = [{"label": section_label(sp), "name": sp["name"] or "Song", "first": sp["first_bar"], "last": sp["last_bar"],
              "ret": sp["return_no"], "rets": sp["returns"]} for sp in pmap["sections"]]
    bars = [{"b": b["bar"], "p": b["pass"], "s": b["start"], "e": b["end"], "sp": b["span"],
             "c": [[c["chord"], c["beat"]] for c in b["chords"]]} for b in pmap["bars"]]
    data = json.dumps({"bars": bars, "spans": spans, "beatSec": pmap["beat_sec"], "bpb": pmap["beats_per_bar"],
                       "loops": pmap["loops"], "countIn": pmap["count_in_sec"], "perPass": pmap["bars_per_pass"]})
    chips = []
    for i, b in enumerate(pmap["bars"]):
        sp = pmap["sections"][b["span"]]
        first = b["bar"] == sp["first_bar"]
        chord_html = "".join(f"<span class='sp-ch'>{html.escape(c['chord'] or '–')}</span>" for c in b["chords"])
        mark = f"<span class='sp-start'>{html.escape(section_label(sp))}</span>" if first else ""
        chips.append(f"<div class='sp-bar{' sp-first' if first else ''}' data-i='{i}'>{mark}"
                     f"<span class='sp-n'>Bar {b['bar']}</span><span class='sp-chs'>{chord_html}</span></div>")
    return f"""
<div class="sp-wrap" id="sp-{safe}" data-song-position="2026-12-17">
<style>
.sp-wrap {{ font-family: system-ui,-apple-system,"Segoe UI",sans-serif; color:#0f172a; }}
.sp-keys {{ font-size:.74rem; font-weight:700; color:#475569; display:flex; flex-wrap:wrap; gap:4px 12px; margin-bottom:4px; }}
.sp-keys .sp-w {{ color:#b45309; }}
.sp-banner {{ display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 12px; margin:2px 0 4px; }}
.sp-section {{ font-size:1.2rem; font-weight:800; }}
.sp-range {{ font-size:.9rem; font-weight:700; color:#475569; }}
.sp-rep {{ font-size:.78rem; font-weight:800; background:#e0f2fe; color:#075985; border-radius:999px; padding:2px 9px; }}
.sp-pos {{ margin-left:auto; font-variant-numeric:tabular-nums; font-weight:800; color:#b45309; font-size:.95rem; }}
.sp-next {{ font-size:.86rem; font-weight:700; color:#475569; margin:0 0 5px; min-height:1.2em; }}
.sp-next.soon {{ color:#c2410c; background:#fff7ed; border-radius:8px; padding:3px 8px; }}
.sp-strip {{ display:flex; gap:5px; overflow-x:auto; padding:3px 2px 7px; scrollbar-width:thin; }}
.sp-bar {{ flex:0 0 auto; min-width:58px; padding:5px 8px; border-radius:9px; border:1px solid #e2e8f0; background:#fff;
           text-align:center; display:flex; flex-direction:column; gap:2px; position:relative; }}
.sp-bar.sp-first {{ border-left:4px solid #0ea5e9; }}
.sp-start {{ font-size:.66rem; font-weight:800; color:#0369a1; text-align:left; white-space:nowrap; }}
.sp-n {{ font-size:.64rem; font-weight:700; color:#64748b; }}
.sp-chs {{ display:flex; gap:6px; justify-content:center; font-size:.86rem; font-weight:800; }}
.sp-ch.cur {{ color:#fff; background:#ea580c; border-radius:6px; padding:0 4px; }}
.sp-bar.current {{ border-color:#c2410c; box-shadow:0 3px 10px rgba(234,88,12,.3); background:#fff7ed; }}
</style>
<div class="sp-keys"><span>{html.escape(concert_label)}</span><span class="sp-w">{html.escape(instrument)} — {html.escape(key_label)}</span></div>
<div class="sp-banner"><span class="sp-section" id="sp-sec-{safe}">Press Play</span><span class="sp-range" id="sp-rng-{safe}"></span>
<span class="sp-rep" id="sp-rep-{safe}" hidden></span><span class="sp-pos" id="sp-pos-{safe}"></span></div>
<div class="sp-next" id="sp-next-{safe}"></div>
<div class="sp-strip" id="sp-strip-{safe}">{''.join(chips)}</div>
<script>
(function () {{
  const D = {data};
  try {{ window.parent.__sp = window.parent.__sp || {{}}; window.parent.__sp["{safe}"] = D; }} catch (e) {{}}
  const $ = (id) => document.getElementById(id + "-{safe}");
  const strip = $("sp-strip"), els = Array.from(strip.querySelectorAll(".sp-bar"));
  let shown = -2, shownChord = -1;
  const clock = () => {{ try {{ return window.parent["{clock_key}"]; }} catch (e) {{ return null; }} }};
  function find(t) {{ for (let i = 0; i < D.bars.length; i++) if (t >= D.bars[i].s && t < D.bars[i].e) return i; return -1; }}
  function paint() {{
    const c = clock(); let idx = -1, t = 0, playing = false;
    if (c) {{ t = Number(c.t) || 0; playing = !!c.playing; idx = find(t); if (!playing && t <= 0) idx = 0; }}
    const sec = $("sp-sec"), rng = $("sp-rng"), rep = $("sp-rep"), pos = $("sp-pos"), nxt = $("sp-next");
    if (!c) {{ sec.textContent = "Press Play"; rng.textContent = ""; rep.hidden = true; pos.textContent = ""; nxt.textContent = ""; }}
    else if (playing && t < D.countIn && idx < 0) {{
      const beat = Math.min(D.bpb * Math.max(1, Math.round(D.countIn / (D.beatSec * D.bpb))), Math.floor(t / D.beatSec) + 1);
      sec.textContent = "Count-in"; rng.textContent = ""; rep.hidden = true; pos.textContent = "Beat " + beat;
      nxt.textContent = D.spans.length ? ("Coming first: " + D.spans[0].label + " — Bar " + D.spans[0].first) : ""; nxt.className = "sp-next soon";
    }} else if (idx >= 0) {{
      const b = D.bars[idx], sp = D.spans[b.sp];
      const beatF = (t - b.s) / D.beatSec; const beat = Math.max(1, Math.min(D.bpb, Math.floor(beatF) + 1));
      let ci = 0; for (let k = 0; k < b.c.length; k++) if (beatF + 1e-6 >= b.c[k][1]) ci = k;
      sec.textContent = sp.label; rng.textContent = "Bars " + sp.first + (sp.last > sp.first ? "–" + sp.last : "");
      if (D.loops > 1) {{ rep.hidden = false; rep.textContent = "\\u{{1F501}} Pass " + b.p + " of " + D.loops; }}
      else if (sp.rets > 1) {{ rep.hidden = false; rep.textContent = "\\u{{1F501}} " + sp.name + " — " + (sp.ret === 1 ? "first time" : "repeat " + sp.ret + " of " + sp.rets); }}
      else rep.hidden = true;
      pos.textContent = (playing ? "" : "paused · ") + "Bar " + b.b + " · Beat " + beat;
      const nx = D.spans[b.sp + 1];
      const barsLeft = nx ? (nx.first - b.b) : (D.perPass - b.b + 1);
      if (nx) {{ nxt.textContent = "Coming next: " + nx.label + " — Bar " + nx.first + (barsLeft <= 2 ? "  (" + (barsLeft === 1 ? "next bar" : "in " + barsLeft + " bars") + ")" : ""); nxt.className = "sp-next" + (barsLeft <= 2 ? " soon" : ""); }}
      else {{ nxt.textContent = b.p < D.loops ? "Coming next: back to Bar 1 — pass " + (b.p + 1) + " of " + D.loops : "Last section — the end of the song follows"; nxt.className = "sp-next" + (barsLeft <= 2 ? " soon" : ""); }}
      if (idx !== shown || ci !== shownChord) {{
        els.forEach((el, i) => el.classList.toggle("current", i === idx));
        els[idx].querySelectorAll(".sp-ch").forEach((x, k) => x.classList.toggle("cur", k === ci));
        if (idx !== shown) {{ const el = els[idx]; strip.scrollTo({{ left: Math.max(0, el.offsetLeft - (strip.clientWidth - el.clientWidth) / 2), behavior: "smooth" }}); }}
        shown = idx; shownChord = ci;
      }}
    }} else {{ sec.textContent = playing ? "Finished" : "Press Play"; rng.textContent = ""; rep.hidden = true; pos.textContent = ""; nxt.textContent = ""; }}
    requestAnimationFrame(paint);
  }}
  requestAnimationFrame(paint);
}})();
</script>
</div>
"""


__all__ = ["song_position_strip_html"]
