"""Song-Aware Coaching (S5) — the in-page practice-loop player.

A compact transport inside the challenge card: Play / Pause / Stop, a seamless loop of the
practice bars, a practice tempo, a volume control, and the bars / meter / concert Practice Key
on display. The challenge text and example notation stay on screen while it plays.

Isolation:

- **Its own playback.** The loop plays through the Web Audio API inside this component's own
  iframe — no HTML audio element (Key Cycling's watchers attach to those), none of its globals,
  no Backing Studio transport, cache or session keys. Leaving the tab, or any change to the
  song, chart, Practice Key or bars, removes or replaces the iframe and its audio stops.
- **Only coaching state is written**: the tempo and loop-range preferences in the coaching
  record (through the same user-event save path as every coaching choice) and a session-only
  diagnostic. Practice Key, Practice Focus, instrument, source, Backing, Key Cycling, Missions,
  Motif and SBI state are read at most, never written.
- **One loop at a time.** Players talk over a same-origin ``BroadcastChannel``: starting one
  stops any other, and a newly mounted player for a different loop stops a lingering old one,
  so rapid navigation can never leave two loops sounding.
- **Stable across reruns.** The player's HTML depends only on the loop (its audio and labels),
  so a rerun or a change to a challenge that loops the same bars leaves it playing.
- **Never starts by itself (S6)** — except straight after the musician changes the tempo of the
  loop that was playing: the tempo callback leaves a one-shot signal, rendered *after* the
  player for that run only, and the new player resumes only for that same range when the old
  one was playing a moment earlier. A refresh, returning to the tab or navigating between
  challenges never sends the signal, so audio is never revived.
"""

from __future__ import annotations

import base64
import html
import json
from typing import Any, Callable

from song_coach_state import LOOP_RANGE_CHALLENGE, LOOP_RANGE_SELECTION, commit, with_loop

LOOP_DIAG_KEY = "_song_coach_loop_diag"  # session-only: what the loop player drew this run
LOOP_RESUME_KEY = "_song_coach_loop_resume"  # session-only one-shot: the musician just changed the tempo
W_LOOP_BPM = "song_coach_loop_bpm"
W_LOOP_RANGE = "song_coach_loop_range"
PLAYER_HEIGHT = 132
RESUME_WINDOW_MS = 4000
RANGE_LABELS = {LOOP_RANGE_CHALLENGE: "This challenge's bars", LOOP_RANGE_SELECTION: "Whole selection"}
SCOPE_TEXT = {LOOP_RANGE_CHALLENGE: "Looping this challenge's bars", LOOP_RANGE_SELECTION: "Looping the whole selection"}
CHANNEL = "song-coach-loop"


# --------------------------------------------------------------------------- pure helpers


def loop_bars(plan: Any, challenge: Any, loop_range: str) -> tuple[int, int]:
    """Section bars to loop: the challenge's practice bars, or the plan's whole selection."""
    if loop_range == LOOP_RANGE_SELECTION or challenge is None:
        return int(plan.start_bar), int(plan.end_bar)
    return int(challenge.loop_start), int(challenge.loop_end)


def song_style(session: Any, ctx: Any) -> str:
    """The arranger groove: a catalog song's own groove (as Backing Studio's "Auto"), else the
    coaching style mapped. Read-only."""
    from song_coach_backing import arranger_style

    record = None
    try:
        from song_coach_context import SOURCE_CATALOG, live_catalog_record

        if ctx.source_kind == SOURCE_CATALOG:
            record = live_catalog_record(session) or None
    except ImportError:
        record = None
    return arranger_style(ctx.style, record)


def song_bpm(ctx: Any) -> int:
    from song_coach_backing import DEFAULT_BPM, clamp_bpm

    return clamp_bpm(getattr(ctx, "bpm", 0) or DEFAULT_BPM)


_TEMPLATE = """<!doctype html><html><head><meta charset="utf-8"><style>
:root{color-scheme:light dark;--bg:#f8fafc;--fg:#0f172a;--muted:#64748b;--line:#e2e8f0;--accent:#7c3aed;--btn:#ffffff}
@media (prefers-color-scheme:dark){:root{--bg:#111827;--fg:#e5e7eb;--muted:#9ca3af;--line:#374151;--accent:#a78bfa;--btn:#1f2937}}
html,body{margin:0;padding:0;background:transparent;font-family:"Source Sans Pro",system-ui,sans-serif;color:var(--fg)}
.scl{border:1px solid var(--line);border-radius:12px;padding:8px 12px;background:var(--bg)}
.row{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
button{font:inherit;font-size:14px;border:1px solid var(--line);background:var(--btn);color:var(--fg);border-radius:8px;padding:4px 12px;cursor:pointer}
button:disabled{opacity:.45;cursor:default}
button.on{border-color:var(--accent);color:var(--accent)}
#play{font-size:16px;font-weight:700;min-height:40px;padding:8px 18px;border-color:var(--accent)}
.row{flex-wrap:wrap}
.vol{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:13px;margin-left:auto}
.vol input{width:96px;accent-color:var(--accent)}
.meta{color:var(--muted);font-size:13px;margin-top:6px}
.meta .scope{color:var(--fg);font-weight:600}
.now{font-size:14px;margin-top:2px}
.now b{color:var(--accent)}
.hint{color:var(--muted);font-size:12px}
</style></head><body>
<div class="scl" data-song-coach-loop="__SIG__">
  <div class="row">
    <button id="play" title="Play the loop">&#9654; Play</button>
    <button id="pause" title="Pause" disabled>&#10074;&#10074; Pause</button>
    <button id="stop" title="Stop and go back to the first bar" disabled>&#9632; Stop</button>
    <button id="restart" title="Restart the selected passage with a fresh count-in">&#8635; Restart</button>
    <label class="vol"><span aria-hidden="true">&#128266;</span> Volume <input id="vol" type="range" min="0" max="100" value="80" aria-label="Loop volume"></label>
  </div>
  <div class="meta" id="meta"><b class="scope">__SCOPE__</b> &middot; __META__</div>
  <div class="now"><span id="pos">__FIRST__</span> &middot; <b id="chord">__FIRST_CHORD__</b> <span id="state" class="hint">Stopped</span></div>
</div>
<script>
(function () {
  "use strict";
  var CFG = __CFG__;
  var B64 = "__B64__";
  var ctx = null, gain = null, buffer = null, decoding = null, src = null;
  var startedAt = 0, offset = 0, state = "stopped", wantPlay = false, raf = 0;
  var $ = function (id) { return document.getElementById(id); };
  var ME = Math.random().toString(36).slice(2) + Date.now().toString(36);
  var bus = null;
  var epoch = 0, fresh = true, clicks = [];
  try { bus = new BroadcastChannel("__CHANNEL__"); } catch (e) { bus = null; }
  function tell(type) { try { if (bus) bus.postMessage({type: type, id: ME, sig: CFG.sig, range: CFG.range, followId: CFG.followId}); } catch (e) {} }
  var lastPosition = "";
  function publishPosition(bar, force) {
    if (!CFG.followId || !bus) return;
    var position = where(Math.max(0, elapsed()));
    var tag = CFG.followId + "|" + bar + "|" + state + "|" + position.change;
    if (!force && tag === lastPosition) return;
    lastPosition = tag;
    try { bus.postMessage({type:"position",id:ME,followId:CFG.followId,bar:bar,state:state,fraction:position.fraction,audible:elapsed()>=0&&(state==="playing"||state==="paused")}); } catch(e) {}
  }
  var LABELS = {stopped: "Stopped", loading: "Loading…", playing: "Playing", paused: "Paused", countin: "Count-in", complete: "Complete", error: "Audio could not start. Please retry Play."};

  function setState(s) {
    state = s;
    $("state").textContent = LABELS[s] || s;
    $("play").textContent = s === "loading" ? "Preparing audio..." : "\u25b6 Play";
    $("play").ariaBusy = s === "loading" ? "true" : "false";
    $("play").disabled = (s === "playing" || s === "countin" || s === "loading");
    $("pause").disabled = (s !== "playing" && s !== "countin" && s !== "loading");
    $("stop").disabled = (s === "stopped");
    $("play").classList.toggle("on", s === "playing");
  }
  function ensureCtx() {
    if (!ctx || ctx.state === "closed") {
      var AC = window.AudioContext || window.webkitAudioContext;
      ctx = new AC();
      gain = ctx.createGain();
      gain.gain.value = volume() / 100;
      gain.connect(ctx.destination);
    }
    return ctx;
  }
  function ensureBuffer() {
    if (buffer) return Promise.resolve(buffer);
    if (!decoding) {
      var bin = atob(B64), bytes = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      var decodedAudio = B64, decodedRevision = CFG.revision;
      decoding = new Promise(function (resolve, reject) {
        ensureCtx().decodeAudioData(bytes.buffer, resolve, reject);
      }).then(function (b) {
        if (decodedAudio === B64 && decodedRevision === CFG.revision) buffer = b;
        return b;
      }, function (e) {
        if (decodedAudio === B64 && decodedRevision === CFG.revision) decoding = null;
        throw e;
      });
    }
    return decoding;
  }
  function elapsed() {
    // The scheduled source starts 30 ms ahead. Until then, retain the held
    // position rather than briefly moving backwards on every Resume.
    if ((state === "playing" || state === "countin") && ctx) return Math.max(offset, ctx.currentTime - startedAt);
    return offset;
  }
  function stopSource() {
    if (src) {
      src.onended = null;
      try { src.stop(); } catch (e) {}
      try { src.disconnect(); } catch (e) {}
      src = null;
    }
    clicks.forEach(function (o) { try { o.stop(); o.disconnect(); } catch (e) {} });
    clicks = [];
  }
  function startSource() {
    stopSource();
    var spec = CFG.countIn, lead = spec ? spec.bars * spec.bar_sec : 0;
    if (fresh) { offset = -lead; fresh = false; }
    var at = ctx.currentTime + 0.03;
    startedAt = at - offset;
    if (offset < 0 && spec) {
      for (var i = 0; i < spec.bars * spec.pulses; i++) {
        var delay = i * spec.pulse_sec - (lead + offset);
        if (delay < -0.001) continue;
        var osc = ctx.createOscillator(), envelope = ctx.createGain();
        osc.frequency.value = i % spec.pulses === 0 ? 1200 : 880;
        var t = at + Math.max(0, delay);
        envelope.gain.setValueAtTime(i % spec.pulses === 0 ? .22 : .13, t);
        envelope.gain.exponentialRampToValueAtTime(.0001, t + .045);
        osc.connect(envelope); envelope.connect(gain);
        osc.start(t); osc.stop(t + .05);
        osc.onended = (function (o, g) { return function () { o.disconnect(); g.disconnect(); }; })(osc, envelope);
        clicks.push(osc);
      }
    }
    src = ctx.createBufferSource(); src.buffer = buffer;
    src.loop = true; src.loopStart = 0; src.loopEnd = buffer.duration; src.connect(gain);
    var from = Math.max(0, offset) % buffer.duration;
    var playingSource = src;
    src.onended = function () {
      if (src !== playingSource || (state !== "playing" && state !== "countin")) return;
      src.disconnect(); src = null; wantPlay = false;
      offset = CFG.loop * CFG.repeats;
      setState("complete"); remember(false); tell("complete"); draw();
    };
    if (CFG.repeats) {
      var remaining = CFG.loop * CFG.repeats - Math.max(0, offset);
      src.start(at + Math.max(0, -offset), from, Math.max(0, remaining));
    } else src.start(at + Math.max(0, -offset), from);
    setState(offset < 0 ? "countin" : "playing");
    remember(true); tell("play"); draw();
  }
  function play() {
    if (state === "playing" || state === "countin" || state === "loading") return;
    if (state === "complete") { offset = 0; fresh = true; }
    wantPlay = true;
    var ticket = ++epoch;
    setState("loading");
    var c;
    try { c = ensureCtx(); } catch (e) { setState("error"); return; }
    // Called synchronously by the one native Play gesture, before decoding.
    var resumed = c.resume ? c.resume() : Promise.resolve();
    if (CFG.deferred && !B64) {
      Promise.resolve(resumed).then(function () {
        if (ticket !== epoch || !wantPlay) return;
        if (c.state !== "running") { wantPlay = false; setState("error"); return; }
        if (window.__coachComponent) window.__coachComponent.request(CFG.revision);
        else { wantPlay = false; setState("error"); }
      }, function () { if (ticket === epoch) setState("error"); });
      return;
    }
    finishPlay(ticket, resumed);
  }
  function finishPlay(ticket, resumed) {
    var running = resumed || (ctx.state === "running" ? Promise.resolve() : ctx.resume());
    Promise.all([running, ensureBuffer()]).then(function () {
      if (ticket !== epoch || !wantPlay) return;
      if (ctx.state !== "running") { wantPlay = false; setState("error"); return; }
      startSource();
    }, function () { if (ticket === epoch) { wantPlay = false; setState("error"); } });
  }
  function update(config, audio, error) {
    if (typeof config.updateSeq === "number" && typeof CFG.updateSeq === "number" && config.updateSeq < CFG.updateSeq) return;
    var changed = config.revision !== CFG.revision;
    var tempoOnly = changed && config.tempoIdentity && config.tempoIdentity === CFG.tempoIdentity && config.bpm !== CFG.bpm;
    var resumeTempo = tempoOnly && wantPlay && (state === "playing" || state === "countin" || state === "loading");
    var pausedTempo = tempoOnly && state === "paused";
    if (changed) { stop(); decoding = null; buffer = null; }
    if (audio !== B64) { decoding = null; buffer = null; }
    CFG = config; B64 = audio || "";
    $("meta").textContent = CFG.meta || "";
    if (error) {
      ++epoch; wantPlay = false; stopSource(); setState("error"); $("state").textContent = error; return;
    }
    if (resumeTempo) { play(); return; }
    if (pausedTempo) setState("paused");
    if (wantPlay && state === "loading" && B64) finishPlay(epoch);
    else draw();
  }
  function pause() {
    if (state !== "playing" && state !== "countin" && state !== "loading") return;
    if (state !== "loading") offset = elapsed();
    ++epoch; wantPlay = false; stopSource(); setState("paused"); remember(false); draw();
  }
  function stop() {
    ++epoch; wantPlay = false; stopSource(); offset = 0; fresh = true;
    setState("stopped"); remember(false); draw();
  }
  function restart() { stop(); play(); }
  function where(t) {
    var pos = ((t % CFG.loop) + CFG.loop) % CFG.loop;
    var bar = Math.min(CFG.bars - 1, Math.floor(pos / CFG.bar + 1e-9));
    var label = CFG.events.length ? CFG.events[0][2] : "";
    var change = 0;
    for (var i = 0; i < CFG.events.length; i++) {
      if (pos + 1e-6 >= CFG.events[i][0]) {label = CFG.events[i][2];change=i;}
    }
    return {bar: CFG.first + bar, chord: label, change:change, fraction:(pos % CFG.bar)/CFG.bar};
  }
  function draw() {
    cancelAnimationFrame(raf);
    if (state === "countin" && elapsed() >= 0) setState("playing");
    var w = where(state === "complete" ? Math.max(0, elapsed() - 0.001) : Math.max(0, elapsed()));
    var positionText = "Bar " + w.bar + " (" + (w.bar - CFG.first + 1) + " of " + CFG.bars + ")";
    var chordText = (w.chord || "N.C.") + (CFG.repeats ? " | Repeat " +
      Math.min(CFG.repeats, Math.floor(Math.max(0, elapsed()) / CFG.loop) + 1) + " of " + CFG.repeats +
      (state === "complete" ? " - Complete" : "") : "");
    if (state === "countin" || (state === "paused" && offset < 0)) {
      var lead = CFG.countIn.bars * CFG.countIn.bar_sec;
      var beat = Math.max(0, Math.floor((lead + elapsed()) / CFG.countIn.pulse_sec));
      positionText = "Count-in: bar " + (Math.floor(beat / CFG.countIn.pulses) + 1) +
        " of " + CFG.countIn.bars + ", beat " + (beat % CFG.countIn.pulses + 1);
      chordText = "Get ready";
    }
    // Keep the audio clock animation accurate without replacing identical text
    // nodes at 60 Hz (especially disruptive to accessibility during count-in).
    if ($("pos").textContent !== positionText) $("pos").textContent = positionText;
    if ($("chord").textContent !== chordText) $("chord").textContent = chordText;
    publishPosition(w.bar);
    if (state === "playing" || state === "countin") raf = requestAnimationFrame(draw);
  }
  function volume() {
    var v = Number($("vol").value);
    return isFinite(v) ? v : 80;
  }
  try {
    var saved = window.localStorage.getItem("songCoachLoopVolume");
    if (saved !== null && saved !== "") $("vol").value = String(Math.max(0, Math.min(100, Number(saved))));
  } catch (e) {}
  $("vol").addEventListener("input", function () {
    if (gain && ctx) gain.gain.setTargetAtTime(volume() / 100, ctx.currentTime, 0.015);
    try { window.localStorage.setItem("songCoachLoopVolume", String(volume())); } catch (e) {}
  });
  function remember(playing) {
    try {
      if (playing) window.sessionStorage.setItem("songCoachLoopPlaying", JSON.stringify({range: CFG.range, t: Date.now()}));
      else window.sessionStorage.removeItem("songCoachLoopPlaying");
    } catch (e) {}
  }
  $("play").addEventListener("click", play);
  $("pause").addEventListener("click", pause);
  $("stop").addEventListener("click", stop);
  $("restart").addEventListener("click", restart);
  if (bus) {
    bus.onmessage = function (ev) {
      var m = ev && ev.data || {};
      if (!m.id || m.id === ME) return;
      if (m.type === "score-ready" && m.followId === CFG.followId) {
        publishPosition(where(Math.max(0, elapsed() - (state === "complete" ? 0.001 : 0))).bar, true); return;
      }
      if (m.type === "ping") { tell("pong:" + state); return; }
      if (m.type === "resume") { tryResume(m); return; }
      // Another loop started, or a player for a different loop appeared: this one gives way.
      if (m.type === "play" || (m.type === "mount" && m.sig !== CFG.sig)) {
        if (state === "playing" || state === "countin" || state === "loading" || state === "paused") stop();
      }
    };
  }
  window.addEventListener("pagehide", function () {
    try {
      if (state === "playing") window.sessionStorage.setItem("songCoachLoopPlaying", JSON.stringify({range: CFG.range, t: Date.now()}));
    } catch (e) {}
    var was = state;
    ++epoch; wantPlay = false;
    stopSource();
    try { if (ctx) ctx.close(); } catch (e) {}
    state = "stopped";
    tell(was === "playing" ? "stopped-on-leave" : "left");
    try { if (bus) bus.close(); } catch (e) {}
  });
  window.__songCoachLoop = {
    sig: CFG.sig, range: CFG.range, loopSeconds: CFG.loop, barSeconds: CFG.bar, id: ME, scope: CFG.scope,
    get state() { return state; },
    get elapsed() { return elapsed(); },
    get loops() { return Math.floor(Math.max(0, elapsed()) / CFG.loop); },
    get position() { return where(Math.max(0, elapsed())); },
    get volume() { return volume(); },
    get contextState() { return ctx ? ctx.state : "none"; },
    get bufferSeconds() { return buffer ? buffer.duration : 0; },
    play: play, pause: pause, stop: stop, restart: restart, update: update
  };
  // Resume only on the one-shot tempo signal for this same range, if it was just playing.
  function tryResume(token) {
    try {
      if (!token || token.range !== CFG.range || Date.now() - Number(token.t || 0) > __RESUME_MS__) return;
      var prev = JSON.parse(window.sessionStorage.getItem("songCoachLoopPlaying") || "null");
      window.sessionStorage.removeItem("songCoachLoopResume");
      if (prev && prev.range === CFG.range && Date.now() - Number(prev.t || 0) < __RESUME_MS__) play();
    } catch (e) {}
  }
  try { tryResume(JSON.parse(window.sessionStorage.getItem("songCoachLoopResume") || "null")); } catch (e) {}
  tell("mount");
  setState(state);
  draw();
  if (CFG.autoplay) play();
})();
</script></body></html>"""


_SIGNAL = """<!doctype html><html><head><meta charset="utf-8"></head><body><script>
(function () {
  var token = {type: "resume", id: "tempo-signal", range: "__RANGE__", t: Date.now()};
  try { window.sessionStorage.setItem("songCoachLoopResume", JSON.stringify(token)); } catch (e) {}
  try { var bus = new BroadcastChannel("__CHANNEL__"); bus.postMessage(token); bus.close(); } catch (e) {}
})();
</script></body></html>"""


def resume_signal_html(range_key: str) -> str:
    """One-shot document telling the player for ``range_key`` that the tempo just changed."""
    return _SIGNAL.replace("__RANGE__", html.escape(range_key)).replace("__CHANNEL__", CHANNEL)


def player_html(loop: Any, *, chord_label: Callable[[str], str] | None = None, style_label: str = "",
                scope: str = LOOP_RANGE_CHALLENGE, repeat_count: int | None = None, autoplay: bool = False, count_in: bool = False,
                deferred: bool = False, revision: str = "", payload: dict | None = None, follow_id: str = "", tempo_identity: str = "", update_seq: int = 0) -> str:
    """The self-contained player for ``loop`` (deterministic for the same loop and labels)."""
    req = loop.request
    if repeat_count is not None and (type(repeat_count) is not int or not 1 <= repeat_count <= 100):
        raise ValueError("Choose between 1 and 100 repeats.")
    label = chord_label or (lambda c: c)
    events = [[round(ev.start, 6), round(ev.end, 6), label(ev.chord) if ev.chord else "N.C."] for ev in loop.events]
    from backing_count_in import count_in_spec
    cfg = {
        "sig": loop.signature, "range": req.range_key(), "loop": round(loop.loop_seconds, 6),
        "bar": round(loop.bar_seconds, 6), "bars": req.bar_count, "first": req.start_bar, "events": events,
        "scope": scope, "repeats": repeat_count, "autoplay": autoplay,
        "countIn": count_in_spec(bpm=req.bpm, time_signature=req.meter) if count_in else None,
        "deferred": deferred, "revision": revision,
        "followId": follow_id, "tempoIdentity": tempo_identity, "bpm": req.bpm, "updateSeq": update_seq,
    }
    bars = f"Bar {req.start_bar}" if req.start_bar == req.end_bar else f"Bars {req.start_bar}–{req.end_bar}"
    meta = (f"{bars} · {req.meter} · {req.bpm} BPM · Practice Key {req.concert_key} (concert)"
            + (f" · {style_label} feel" if style_label else ""))
    cfg["meta"] = meta
    encoded_audio = base64.b64encode(loop.wav).decode("ascii")
    if payload is not None:
        payload.update(config=cfg, audio=encoded_audio)
    first = events[0][2] if events else "N.C."
    out = _TEMPLATE
    for token, value in (
        ("__SIG__", html.escape(loop.signature)),
        ("__SCOPE__", html.escape(SCOPE_TEXT.get(scope, SCOPE_TEXT[LOOP_RANGE_CHALLENGE]))),
        ("__CHANNEL__", CHANNEL),
        ("__META__", html.escape(meta)),
        ("__FIRST__", html.escape(f"Bar {req.start_bar} (1 of {req.bar_count})")),
        ("__FIRST_CHORD__", html.escape(first)),
        ("__RESUME_MS__", str(RESUME_WINDOW_MS)),
        ("__CFG__", json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")),
        ("__B64__", "" if deferred else encoded_audio),
    ):
        out = out.replace(token, value)
    return out


# --------------------------------------------------------------------------- user actions


def _current(session: Any, ctx: Any) -> Any:
    from song_coach_ui import current

    return current(session, ctx)


def on_loop_tempo(session: Any, ctx: Any) -> None:
    from song_coach_backing import clamp_bpm

    rec = _current(session, ctx)
    if rec.plan is None:
        return
    raw = session.get(W_LOOP_BPM)
    bpm = clamp_bpm(raw, song_bpm(ctx)) if raw else 0
    bpm = 0 if bpm == song_bpm(ctx) else bpm
    if bpm == rec.state.loop_bpm:
        return
    session[LOOP_RESUME_KEY] = True  # the very next render may carry on playing (same bars)
    commit(session, with_loop(rec.state, bpm=bpm), interaction="loop_tempo")


def on_loop_range(session: Any, ctx: Any) -> None:
    rec = _current(session, ctx)
    if rec.plan is None:
        return
    choice = str(session.get(W_LOOP_RANGE) or LOOP_RANGE_CHALLENGE)
    if choice == rec.state.loop_range:
        return
    commit(session, with_loop(rec.state, loop_range=choice), interaction="loop_range")


# --------------------------------------------------------------------------- rendering


def render_practice_loop(st: Any, session: Any, ctx: Any, rec: Any, challenge: Any,
                         chord_label: Callable[[str], str] | None = None) -> None:
    """The practice-loop block for ``challenge`` (controls, then the player or why not)."""
    from song_coach_backing import TEMPO_MAX, TEMPO_MIN, check_loop, clamp_bpm, loop_request, render_loop

    state, plan = rec.state, rec.plan
    default = song_bpm(ctx)
    bpm = clamp_bpm(state.loop_bpm or default, default)  # a damaged record never breaks the slider
    resume = bool(session.pop(LOOP_RESUME_KEY, False)) if hasattr(session, "pop") else False
    if session.get(W_LOOP_BPM) != bpm:
        session[W_LOOP_BPM] = bpm
    if session.get(W_LOOP_RANGE) != state.loop_range:
        session[W_LOOP_RANGE] = state.loop_range
    st.markdown("**🎧 Practice loop**")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.radio("Loop", list(RANGE_LABELS), format_func=lambda k: RANGE_LABELS[k], horizontal=True, key=W_LOOP_RANGE,
                 on_change=on_loop_range, args=(session, ctx), label_visibility="collapsed")
    with c2:
        st.slider("Practice tempo (BPM)", TEMPO_MIN, TEMPO_MAX, key=W_LOOP_BPM, on_change=on_loop_tempo,
                  args=(session, ctx), help=f"The song's tempo is {default} BPM.")
    start, end = loop_bars(plan, challenge, state.loop_range)
    from song_coach_settings import effective_groove
    style = effective_groove(session, ctx)
    request = loop_request(ctx, rec.scope, start_bar=start, end_bar=end, bpm=bpm, style=style, level=plan.level)
    diag: dict[str, Any] = {
        "scope": state.loop_range,
        "signature": request.signature(), "range_key": request.range_key(), "bars": [request.start_bar, request.end_bar],
        "tokens": list(request.bars), "meter": request.meter, "bpm": request.bpm, "style": request.style,
        "concert_key": request.concert_key, "identity": request.identity, "refusal": "",
    }
    refusal = check_loop(request)
    if refusal is not None:
        diag["refusal"] = refusal.kind
        session[LOOP_DIAG_KEY] = diag
        st.info(refusal.message)
        return
    loop = render_loop(request)
    diag.update({"seconds": round(loop.loop_seconds, 4), "bar_seconds": round(loop.bar_seconds, 6),
                 "events": [[e.start, e.end, e.chord] for e in loop.events], "passes": loop.passes})
    session[LOOP_DIAG_KEY] = diag
    try:
        import streamlit.components.v1 as components

        components.html(player_html(loop, chord_label=chord_label, style_label=style, scope=state.loop_range),
                        height=PLAYER_HEIGHT)
        if resume:  # after the player, so the player keeps its place in the page
            components.html(resume_signal_html(request.range_key()), height=0)
        diag["resume_signal"] = resume
    except Exception:  # pragma: no cover - never fall back to an HTML audio element (Key Cycling watches those)
        st.caption("The practice loop player isn't available here.")


__all__ = [
    "LOOP_DIAG_KEY",
    "LOOP_RESUME_KEY",
    "PLAYER_HEIGHT",
    "RANGE_LABELS",
    "CHANNEL",
    "RESUME_WINDOW_MS",
    "SCOPE_TEXT",
    "W_LOOP_BPM",
    "W_LOOP_RANGE",
    "loop_bars",
    "on_loop_range",
    "on_loop_tempo",
    "player_html",
    "render_practice_loop",
    "resume_signal_html",
    "song_bpm",
    "song_style",
]
