"""Developer diagnostic: which audio is actually SOUNDING on Backing, and is it the take just rendered (2026-12-03).

User phone report (2026-12-01): Jazz Swing / Blues / Latin Jazz jams at 136 BPM sounded like a slow Ballad at ~100
or ~67 BPM; browser simulations on Dev 7afa1910 never reproduced it. For the user's own phone re-test, Developer mode
(``?dev=1``) shows, next to the Groove/BPM ledger under Advanced playback settings:

* the build (deployed commit);
* the requested settings of the active Backing source (groove, BPM, meter) beside the last rendered take's, with a
  per-field match;
* the last rendered take: short id, groove, BPM, meter, length and a content fingerprint (SHA-1 of the WAV bytes);
* a live line, read in the browser every second, for each unmuted playing audio element: which player it is, the end
  of its file name, its position / length, whether the position ADVANCED since the previous second, whether its
  length matches the take, and whether its CONTENT is the take (the browser fingerprints the file once per file).

Display only: it never plays, pauses, seeks or changes anything. No personal data (ids are hashes; no paths, account
keys or song titles).
"""
from __future__ import annotations

import functools
import hashlib
import io
import json
import wave
from typing import Any, MutableMapping

LAST_TAKE_KEY = "_dev_last_rendered_take"


@functools.lru_cache(maxsize=1)
def build_sha() -> str:
    """The deployed commit (Cloud env or git), looked up once per server process."""
    try:
        from suite_deploy_probe import _git_short

        return str(_git_short() or "unknown")
    except Exception:
        return "unknown"


def take_id(signature: Any) -> str:
    """Short stable id for a take signature (never the signature itself: it can hold song titles)."""
    raw = str(signature or "")
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:8] if raw else ""


def content_fingerprint(wav: bytes | None) -> str:
    """SHA-1 of the WAV bytes, 12 hex digits: what the browser compares the sounding file with."""
    return hashlib.sha1(wav).hexdigest()[:12] if wav else ""


def wav_seconds(wav: bytes | None) -> float:
    """Length of a WAV in seconds from its header (0.0 when unreadable)."""
    if not wav:
        return 0.0
    try:
        with wave.open(io.BytesIO(wav)) as w:
            rate = w.getframerate()
            return round(w.getnframes() / float(rate), 2) if rate else 0.0
    except Exception:
        return 0.0


def note_last_take(session: MutableMapping[str, Any], *, signature: Any, groove: Any, bpm: Any, meter: Any,
                   wav: bytes | None) -> dict[str, Any]:
    rec = {
        "take": take_id(signature),
        "groove": str(groove or ""),
        "bpm": int(bpm or 0),
        "meter": str(meter or ""),
        "seconds": wav_seconds(wav),
        "sha": content_fingerprint(wav),
    }
    try:
        session[LAST_TAKE_KEY] = rec
    except Exception:
        pass
    return rec


def _last(session: Any) -> dict[str, Any] | None:
    rec = session.get(LAST_TAKE_KEY) if hasattr(session, "get") else None
    return rec if isinstance(rec, dict) and rec.get("take") else None


def last_take_line(session: Any) -> str:
    rec = _last(session)
    if rec is None:
        return "Developer · Last rendered take: none yet in this session"
    return (f"Developer · Last rendered take {rec['take']}: {rec.get('groove') or '—'} · {rec.get('bpm') or '—'} BPM"
            f" · {rec.get('meter') or '—'} · {float(rec.get('seconds') or 0):.1f} s · content {rec.get('sha') or '—'}")


def requested_line(session: Any) -> str:
    """The active Backing source's own groove / BPM / meter beside the last take's (per-field match)."""
    try:
        from backing_context import get_backing_context
        from backing_track_state import normalize_backing_groove

        ctx = get_backing_context(session)
    except Exception:
        ctx = None
    if ctx is None:
        return "Developer · Requested: Catalog song (its own defaults; see the Feel / BPM controls)"
    want = {"groove": str(getattr(ctx, "groove", "") or ""), "bpm": int(getattr(ctx, "bpm", 0) or 0),
            "meter": str(getattr(ctx, "meter", "") or "")}
    # Backing state v2 (user, 2026-12-04): "requested" is the active source's own settings record - the same record
    # the controls show and the renderer reads - not the source's generated defaults (Tenor at 130 read "140").
    try:
        from backing_track_state import own_settings_record

        rec = own_settings_record(session)
    except Exception:  # noqa: BLE001
        rec = None
    if isinstance(rec, dict):
        if rec.get("backing_groove_style"):
            want["groove"] = str(rec["backing_groove_style"])
        try:
            if int(rec.get("backing_track_bpm") or 0) > 0:
                want["bpm"] = int(rec["backing_track_bpm"])
        except (TypeError, ValueError):
            pass
        if rec.get("backing_time_signature_override") and rec.get("backing_time_signature"):
            want["meter"] = str(rec["backing_time_signature"])
    head = (f"Developer · Requested ({getattr(ctx, 'source', '') or 'source'}): {want['groove'] or '—'} · "
            f"{want['bpm'] or '—'} BPM · {want['meter'] or '—'}")
    rec = _last(session)
    if rec is None:
        return head
    marks = []
    for field in ("groove", "bpm", "meter"):
        a, b = want[field], rec.get(field)
        if field == "groove":
            a, b = normalize_backing_groove(a) or a, normalize_backing_groove(b) or b
        if not a:
            continue
        ok = str(a) == str(b)
        marks.append(f"{field} {'✓' if ok else '✗ take ' + str(b)}")
    if want["bpm"] and rec.get("bpm") and int(rec["bpm"]) != want["bpm"]:
        marks.append("(a BPM change on Backing is expected to differ)")
    return head + " — take: " + ", ".join(marks)


def now_sounding_html(session: Any) -> str:
    """A tiny self-updating line (components.html) describing the audio sounding in the page right now."""
    rec = _last(session) or {}
    cfg = json.dumps({"expected": float(rec.get("seconds") or 0), "take": str(rec.get("take") or ""),
                      "sha": str(rec.get("sha") or "")})
    return """<div id="ns" style="font:12px/1.35 ui-monospace,Menlo,Consolas,monospace;color:#64748b;white-space:pre-wrap"></div>
<script>
(function () {
  const CFG = %s;
  const out = document.getElementById("ns");
  const lastPos = new Map();   // element -> position one second ago
  const hashes = {};           // file URL -> "pending" | 12-hex content fingerprint | "unavailable"
  function kind(a, inFrame) {
    const id = a.id || "";
    if (id.indexOf("kc-") === 0) return "Key Cycling";
    if (id === "live-audio") return "Karaoke";
    try { if (a.closest('[data-testid="stAudio"]') || a.getAttribute("data-testid") === "stAudio") return "Page player"; } catch (e) {}
    return inFrame ? "Lead sheet / frame" : "Other page audio";
  }
  function srcOf(a) { return String(a.currentSrc || a.src || ""); }
  function tail(s) {
    if (s.indexOf("data:") === 0) return "(inline audio)";
    const f = s.split("?")[0].split("/").pop() || "";
    return f.length > 14 ? "…" + f.slice(-14) : f;
  }
  function fingerprint(s) {
    // Once per file, only for same-origin URLs (never data: / blob:): fetch the bytes the player has and hash them.
    if (hashes[s] || s.indexOf("data:") === 0 || s.indexOf("blob:") === 0) return;
    hashes[s] = "pending";
    try {
      fetch(s).then(function (r) { return r.arrayBuffer(); })
        .then(function (buf) { return crypto.subtle.digest("SHA-1", buf); })
        .then(function (d) { hashes[s] = Array.from(new Uint8Array(d)).map(function (b) { return b.toString(16).padStart(2, "0"); }).join("").slice(0, 12); })
        .catch(function () { hashes[s] = "unavailable"; });
    } catch (e) { hashes[s] = "unavailable"; }
  }
  function tick() {
    const rows = [];
    let pdoc = null;
    try { pdoc = window.parent.document; } catch (e) { out.textContent = "Developer · Now sounding: unavailable"; return; }
    const seen = [];
    try { pdoc.querySelectorAll("audio").forEach(function (a) { seen.push([a, false]); }); } catch (e) {}
    try {
      pdoc.querySelectorAll("iframe").forEach(function (f) {
        try { const d = f.contentDocument; if (d && d !== document) d.querySelectorAll("audio").forEach(function (a) { seen.push([a, true]); }); } catch (e) {}
      });
    } catch (e) {}
    seen.forEach(function (p) {
      const a = p[0];
      const s = srcOf(a);
      if (!a || !s) return;
      const pos = Number(a.currentTime || 0);
      const prev = lastPos.has(a) ? lastPos.get(a) : null;
      lastPos.set(a, pos);
      if (a.paused || a.ended || a.muted || Number(a.volume || 0) <= 0.01) return;
      const dur = Number(a.duration || 0);
      const adv = prev === null ? "checking…" : (pos > prev + 0.05 ? "advancing" : "NOT ADVANCING");
      let len = "";
      if (CFG.expected > 0 && dur > 0) {
        len = Math.abs(dur - CFG.expected) <= 0.35 ? "length = take" : "LENGTH DIFFERS (take " + CFG.expected.toFixed(1) + " s)";
      }
      fingerprint(s);
      const h = hashes[s];
      let content = "";
      if (CFG.sha && h && h !== "pending" && h !== "unavailable") {
        content = h === CFG.sha ? "content = take " + CFG.take : "CONTENT IS NOT take " + CFG.take + " (" + h + ")";
      } else if (h === "pending") { content = "content: checking…"; }
      else if (s.indexOf("data:") === 0) { content = "content: inline (not checked)"; }
      rows.push(kind(a, p[1]) + " · " + tail(s) + " · " + pos.toFixed(1) + " / " + dur.toFixed(1) + " s · " + adv
                + (a.playbackRate !== 1 ? " · rate " + a.playbackRate : "")
                + (len ? " · " + len : "") + (content ? " · " + content : ""));
    });
    let kc = "";
    try { const k = window.parent.__kcDual; kc = k && k.enabled ? " · Key Cycling ON" : ""; } catch (e) {}
    out.textContent = "Developer · Now sounding" + kc + ": " + (rows.length ? "\\n  " + rows.join("\\n  ") : "nothing");
  }
  tick();
  setInterval(tick, 1000);
})();
</script>""" % cfg


__all__ = ["LAST_TAKE_KEY", "build_sha", "content_fingerprint", "last_take_line", "note_last_take",
           "now_sounding_html", "requested_line", "take_id", "wav_seconds"]
