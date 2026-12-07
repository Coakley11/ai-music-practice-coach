"""Voice layer: the song's lyrics with its concert-key chords, following the Multitrack clock (12-06).

What the singer sees under the Voice layer's Record / Stop:

* every part of the song in its played order (a repeated chorus appears each time it is played), with
  the part's chords in CONCERT key - a voice reads the sounding chords - and its lyrics;
* while the recorder or the transport runs, the part being played and the chord sounding are
  highlighted and the panel scrolls inside itself (never the page, so Record / Stop stay put on a
  phone). The timing is the same clock and the same bar maths the chord strip uses - bar-accurate,
  nothing estimated. Lines inside a part are NOT given made-up times;
* with nothing playing it is plain readable lyrics;
* a song with no lyrics gets one short line saying where to add them - never an empty panel and never
  another song's words.

Lyrics come from the page's own resolution (Catalog: your lyrics + catalog lyrics; Karaoke set; a
Composition), or for the Custom song on the page from its own Custom-editor lyrics.
"""

from __future__ import annotations

import html
import json
from typing import Any, Iterable, Mapping, Sequence

VOICE_INSTRUMENT = "Voice"
LYRICS_PANEL_VERSION = "2026-12-06-v1"
DASH = "–"


def is_voice_layer(instrument: str) -> bool:
    return str(instrument or "").strip().lower() == VOICE_INSTRUMENT.lower()


# ------------------------------------------------------------------ lyrics
def custom_song_lyrics(session_state: Mapping[str, Any] | None) -> dict[str, str]:
    """The Custom song's own lyrics (Custom editor), only while a Custom song is the page's song."""
    if session_state is None:
        return {}
    try:
        from custom_progression_lab import CPL_ACTIVE_KEY
        from songs.music_source import custom_progression_is_active
    except ImportError:
        return {}
    try:
        if not custom_progression_is_active(session_state):
            return {}
        active = session_state.get(CPL_ACTIVE_KEY)
        if not isinstance(active, dict):
            return {}
        from songs.cpl_lyrics_runtime import resolve_cpl_section_lyrics

        out = resolve_cpl_section_lyrics(dict(session_state), active)
    except Exception:
        return {}
    return {str(k): str(v) for k, v in (out or {}).items() if str(v or "").strip()}


def lyrics_by_section(
    page_section_lyrics: Mapping[str, Any] | None,
    session_state: Mapping[str, Any] | None = None,
) -> dict[str, list[str]]:
    """``{section: [lines]}`` for the song on the page; Custom editor lyrics fill what the page lacks."""
    merged: dict[str, str] = {}
    for name, text in (page_section_lyrics or {}).items():
        if isinstance(text, (list, tuple)):
            text = "\n".join(str(t) for t in text)
        if str(text or "").strip():
            merged[str(name)] = str(text)
    for name, text in custom_song_lyrics(session_state).items():
        merged.setdefault(name, text)
    out: dict[str, list[str]] = {}
    for name, text in merged.items():
        lines = [ln.strip() for ln in str(text).replace("\r\n", "\n").split("\n")]
        lines = [ln for ln in lines if ln]
        if lines:
            out[name] = lines
    return out


def _lyrics_for(name: str, lyrics: Mapping[str, Sequence[str]]) -> list[str]:
    """Exact section name first, then the same name ignoring case and surrounding space."""
    if name in lyrics:
        return list(lyrics[name])
    want = str(name).strip().lower()
    for key, lines in lyrics.items():
        if str(key).strip().lower() == want:
            return list(lines)
    return []


# ------------------------------------------------------------------ timing
def section_blocks(
    bar_sections: Sequence[str],
    bar_chords: Sequence[str],
) -> list[dict[str, Any]]:
    """Consecutive bars of one part -> one block ``{name, first_bar, bars: [chord, ...]}`` (0-based)."""
    blocks: list[dict[str, Any]] = []
    for i, name in enumerate(bar_sections):
        chord = str(bar_chords[i]) if i < len(bar_chords) else ""
        if blocks and blocks[-1]["name"] == name:
            blocks[-1]["bars"].append(chord)
        else:
            blocks.append({"name": str(name), "first_bar": i, "bars": [chord]})
    return blocks


def voice_panel_model(
    bar_sections: Sequence[str],
    bar_chords: Sequence[str],
    lyrics: Mapping[str, Sequence[str]],
) -> dict[str, Any]:
    blocks = section_blocks(bar_sections, bar_chords)
    for b in blocks:
        b["lyrics"] = _lyrics_for(b["name"], lyrics)
    if not blocks or not any(b["lyrics"] for b in blocks):
        # No chords in the range (or none of its parts has words): the singer still gets the song's
        # lyrics, readable, in the order they are stored - with no timing and no chords made up.
        static = [{"name": str(n), "first_bar": -1, "bars": [], "lyrics": list(lines)}
                  for n, lines in lyrics.items() if lines]
        if static:
            return {"blocks": static, "total_bars": 0, "has_lyrics": True, "static": True}
    return {
        "blocks": blocks,
        "total_bars": len(bar_sections),
        "has_lyrics": any(b["lyrics"] for b in blocks),
    }


# ------------------------------------------------------------------ html
def no_lyrics_message(is_custom: bool) -> str:
    where = ("Custom Progression → Lyrics" if is_custom
             else "Songs → the song's Lyrics & Cues")
    return f"No lyrics for this song yet. Add them in {where}; they will show here while you sing."


def voice_lyrics_panel_html(
    model: Mapping[str, Any],
    *,
    bar_duration: float,
    loops: int = 1,
    count_in_sec: float = 0.0,
    key_label: str = "",
    clock_key: str = "__mtClock",
    panel_height: int = 230,
) -> str:
    """Lyrics + concert chords for each played part, following ``window.parent[clock_key]``.

    Scrolling happens only inside the panel's own box (``scrollTo`` on that box), so the page - and the
    Record / Stop buttons above it - never move.
    """
    blocks = list(model.get("blocks") or [])
    data = {
        "bar": float(bar_duration or 0.0),
        "loops": max(1, int(loops or 1)),
        "countIn": float(count_in_sec or 0.0),
        "total": int(model.get("total_bars") or 0),
        "blocks": [{"first": int(b["first_bar"]), "n": len(b["bars"])} for b in blocks],
    }
    parts = []
    for bi, b in enumerate(blocks):
        chips = "".join(
            f'<span class="vl-chord" data-bar="{b["first_bar"] + j}">{html.escape(c or DASH)}</span>'
            for j, c in enumerate(b["bars"])
        )
        lines = "".join(f'<p class="vl-line">{html.escape(ln)}</p>' for ln in b["lyrics"])
        if not lines:
            lines = '<p class="vl-line vl-instr">(instrumental)</p>'
        parts.append(
            f'<section class="vl-block" data-i="{bi}">'
            f'<h4 class="vl-name">{html.escape(b["name"])}</h4>'
            f'<div class="vl-chords">{chips}</div>{lines}</section>'
        )
    body = "".join(parts) or '<p class="vl-line vl-instr">No chords in the selected range.</p>'
    return f"""
<div class="vl-wrap" data-mt-voice-lyrics="{LYRICS_PANEL_VERSION}">
  <style>
    .vl-wrap {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color:#0f172a; }}
    .vl-head {{ display:flex; gap:8px; align-items:baseline; font-size:0.74rem; font-weight:700;
                color:#475569; margin:0 0 4px 0; }}
    .vl-head .vl-key {{ color:#b45309; }}
    .vl-box {{ height:{int(panel_height) - 28}px; overflow-y:auto; border:1px solid #e2e8f0; border-radius:10px;
               padding:6px 10px; background:#fff; -webkit-overflow-scrolling:touch; }}
    .vl-block {{ padding:6px 8px; margin:0 0 6px 0; border-radius:8px; border:1px solid transparent; }}
    .vl-block.current {{ background:#fff7ed; border-color:#fdba74; }}
    .vl-name {{ margin:0 0 3px 0; font-size:0.78rem; letter-spacing:.02em; color:#7c2d12; }}
    .vl-chords {{ display:flex; flex-wrap:wrap; gap:4px; margin:0 0 4px 0; }}
    .vl-chord {{ font-size:0.78rem; font-weight:700; padding:2px 7px; border-radius:7px;
                 border:1px solid #e2e8f0; background:#f8fafc; font-variant-numeric:tabular-nums; }}
    .vl-chord.current {{ background:linear-gradient(135deg,#f59e0b,#ea580c); color:#fff; border-color:#c2410c; }}
    .vl-line {{ margin:0 0 2px 0; font-size:1.02rem; line-height:1.35; }}
    .vl-instr {{ color:#94a3b8; font-size:0.85rem; }}
    @media (max-width: 420px) {{ .vl-line {{ font-size:0.98rem; }} }}
  </style>
  <div class="vl-head"><span>Lyrics</span><span class="vl-key">{html.escape(key_label)}</span>
    <span id="vl-state" style="color:#94a3b8">follows Record and Play</span></div>
  <div class="vl-box" id="vl-box">{body}</div>
  <script>
    (function () {{
      const D = {json.dumps(data)};
      const box = document.getElementById("vl-box");
      const state = document.getElementById("vl-state");
      const blocks = Array.from(box.querySelectorAll(".vl-block"));
      const chords = Array.from(box.querySelectorAll(".vl-chord"));
      let shownBar = -2;
      function clock() {{ try {{ return window.parent ? window.parent["{clock_key}"] : null; }} catch (e) {{ return null; }} }}
      function barAt(t) {{
        if (!(D.bar > 0) || !(D.total > 0)) return -1;
        const x = t - D.countIn;
        if (x < 0) return -1;
        const loopLen = D.total * D.bar;
        if (x >= loopLen * D.loops) return -1;
        return Math.floor((x % loopLen) / D.bar);
      }}
      function blockOf(bar) {{
        for (let i = 0; i < D.blocks.length; i++) {{
          const b = D.blocks[i];
          if (bar >= b.first && bar < b.first + b.n) return i;
        }}
        return -1;
      }}
      function paint() {{
        const c = clock();
        let bar = -1;
        if (c) {{
          const t = Number(c.t) || 0;
          bar = barAt(t);
          state.textContent = c.playing ? (bar < 0 ? "count-in" : "following") : "paused";
        }}
        if (bar !== shownBar) {{
          const bi = bar < 0 ? -1 : blockOf(bar);
          blocks.forEach((el, i) => el.classList.toggle("current", i === bi));
          chords.forEach((el) => el.classList.toggle("current", Number(el.dataset.bar) === bar));
          if (bi >= 0 && blocks[bi]) {{
            box.scrollTo({{ top: Math.max(0, blocks[bi].offsetTop - 6), behavior: "smooth" }});
          }}
          shownBar = bar;
        }}
        requestAnimationFrame(paint);
      }}
      requestAnimationFrame(paint);
    }})();
  </script>
</div>
"""


__all__ = [
    "LYRICS_PANEL_VERSION",
    "VOICE_INSTRUMENT",
    "custom_song_lyrics",
    "is_voice_layer",
    "lyrics_by_section",
    "no_lyrics_message",
    "section_blocks",
    "voice_lyrics_panel_html",
    "voice_panel_model",
]
