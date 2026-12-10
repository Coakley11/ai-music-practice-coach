"""What the melody staff shows is what the audio plays: measure, chord and key, at that moment.

User, 2026-12-10: the Practice Melody was a chord or a measure behind, in Key Cycling also a key or two behind. The
real staff frame (``render_abc``) runs in Chromium beside real (silent) takes. Every few milliseconds the position of
the take that is playing is compared with what is lit on the staff, and every interval in which they differ is
measured. "It matched a few seconds later" is a failure here: the limit is ``LIMIT_MS``.

    python -m tests.test_melody_staff_follows_the_sounding_take      prints the measurements (also on older code)
"""
from __future__ import annotations

import inspect
import io
import json
import struct
import unittest
import wave
from unittest import mock

LIMIT_MS = 120          # longest time the staff may differ from the take (a frame or two; generous for a busy machine)
BAR = 1.5               # seconds per bar (160 BPM, 4/4)
SECTION = "Head"
BARS = ["Am7", "Dm7|G7", "Cmaj7", "Bm7b5|E7|Am7|A7", "Dm7", "E7", "Am7|E7", "Am7"]
CYCLE = ["Am", "Dm", "Gm", "Cm"]


def _wav(seconds: float, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(seconds * rate))
    return buf.getvalue()


def _melody(key: str = "Am"):
    """One whole note in every bar: it is held over every chord change, the case that went wrong."""
    from music_theory import transpose_sections_dict
    from practice_melody_generator import generate_practice_melody
    from practice_melody_model import MelodyEvent
    from practice_melody_transpose import transpose_practice_melody
    from dataclasses import replace

    melody = generate_practice_melody(song_id="s", song_title="Song", sections={SECTION: BARS}, key_center="Am", level="Beginner")
    section = melody.sections[0]
    events = tuple(
        MelodyEvent(**{**next(e for e in section.events if e.measure == m and not e.is_rest).__dict__, "beat": 0.0, "duration_beats": 4.0})
        for m in range(section.measures)
    )
    melody = replace(melody, sections=(replace(section, events=events),))
    del transpose_sections_dict
    return melody if key == "Am" else transpose_practice_melody(melody, new_key_center=key)


def _timeline() -> list[dict]:
    import chord_subdivisions as cs

    rows = []
    for i, token in enumerate(BARS):
        beat = 0.0
        for sub in cs.parse_subdivisions(token, beats_per_bar=4.0):
            start = i * BAR + beat * BAR / 4
            beat += float(sub.weight)
            rows.append({"section": SECTION, "bar_in_section": i + 1, "absolute_bar": i + 1, "chord": sub.chord,
                         "start_time": start, "end_time": i * BAR + beat * BAR / 4})
    return rows


def staff_html(key: str = "Am", *, cycle: bool = False) -> str:
    """The component HTML ``render_abc`` sends for this melody when the server's last run was in ``key``."""
    import streamlit_music_practice_app as app
    from practice_melody_notation import practice_melody_sections_abc
    from practice_melody_sync import build_melody_measure_sync_data, resolve_melody_measure_timing

    melody = _melody(key)
    sync = resolve_melody_measure_timing(build_melody_measure_sync_data(list(melody.sections)), _timeline())
    extra = {}
    if cycle and "cycle_keys" in inspect.signature(app.render_abc).parameters:
        from melody_staff_follow import cycle_staves

        extra["cycle_keys"] = cycle_staves(_melody(), CYCLE, display_key=lambda k: k, in_key=None, section_ids=[SECTION])
    with mock.patch.object(app.components, "html") as html:
        app.render_abc(practice_melody_sections_abc(melody, list(melody.sections)), measure_sync=sync, **extra)
    return html.call_args[0][0]


_PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><div data-testid="stApp"><div data-testid="stMain">
%s<iframe id="staff" style="width:760px;height:700px;border:0"></iframe>
</div></div></body></html>"""

# Reads, as often as the page runs, what plays and what is lit; keeps every interval in which they differ.
_WATCH = r"""(cfg) => {
  const rows = cfg.rows, W = window; W.__bad = []; W.__n = 0; W.__marks = [];
  const open = {};
  const plain = (s) => s.trim().replace(/\u266d/g, 'b').replace(/\u266f/g, '#');      // abcjs draws Bb7 as B\u266d7
  const shown = () => {
    const d = document.getElementById('staff').contentDocument;
    const c = d.querySelector('.pm-current-chord'), m = d.querySelector('.pm-current-measure');
    const mm = m && [...m.classList].find(x => /^abcjs-mm\d+$/.test(x));
    const paper = d.getElementById('paper');
    const first = paper && paper.querySelector('.abcjs-chord');
    return { chord: c ? plain(c.textContent) : '', measure: mm ? Number(mm.slice(8)) : -1, tonic: first ? plain(first.textContent) : '' };
  };
  W.__shown = shown;
  const check = (name, ok, now, detail) => {
    if (!ok && !open[name]) open[name] = { name, from: now, detail };
    if (ok && open[name]) { open[name].ms = now - open[name].from; W.__bad.push(open[name]); delete open[name]; }
  };
  W.__close = () => Object.values(open).forEach(o => W.__bad.push({ ...o, ms: performance.now() - o.from, open: true }));
  setInterval(() => {
    const a = [...document.querySelectorAll('audio')].find(x => !x.paused && !x.ended && !x.muted && x.id !== 'other');
    if (!a) return;
    const t = a.currentTime, row = rows.find(r => t >= r.start_time && t < r.end_time), now = performance.now();
    if (!row || t < 0.03) return;
    W.__n++;
    const s = shown(), key = a.getAttribute('data-kc-sounding') || cfg.key, names = cfg.names[key];
    check('measure', s.measure === row.absolute_bar - 1, now, `bar ${row.absolute_bar} plays, staff at ${s.measure + 1}`);
    check('chord', s.chord === names[rows.indexOf(row)], now, `${names[rows.indexOf(row)]} plays, ${s.chord || 'nothing'} lit (bar ${row.absolute_bar})`);
    check('key', s.tonic === names[0], now, `${key} sounds, the staff starts on ${s.tonic}`);
  }, 4);
}"""


def _names() -> dict[str, list[str]]:
    from music_theory import semitone_distance, transpose_chord

    chords = [r["chord"] for r in _timeline()]
    return {k: [transpose_chord(c, semitone_distance("Am", k), reference_key=k) for c in chords] for k in CYCLE}


def run(script, *, cycle: bool = False, width: int = 1280, server_key: str = "Am", other: bool = True) -> dict:
    """Open the page, run ``script(page)``, return what differed and for how long. ``other``: a second player (a
    recording, an uploaded melody) is on the page before the take, as often happens on Backing."""
    from playwright.sync_api import sync_playwright

    html = staff_html(server_key, cycle=cycle)
    take, short = _wav(len(BARS) * BAR + 1.0), _wav(3.0)
    if cycle:
        players = "".join(f'<audio id="kc-buf-{i}" preload="auto"></audio>' for i in (0, 1)) + '<span class="pm-cycle-key" data-key="Am"></span>'
    else:
        players = '<audio id="take" preload="auto" src="/take.wav"></audio>'

    def serve(route):
        url = route.request.url
        if url.endswith(".wav"):
            body = short if "short" in url else take
            rng = (route.request.headers.get("range") or "").replace("bytes=", "")
            a, _, b = rng.partition("-")
            start, end = int(a or 0), int(b) if b else len(body) - 1
            route.fulfill(status=206 if rng else 200, body=body[start:end + 1], headers={
                "Content-Type": "audio/wav", "Accept-Ranges": "bytes", "Content-Length": str(end - start + 1),
                **({"Content-Range": f"bytes {start}-{end}/{len(body)}"} if rng else {})})
        else:
            route.fulfill(status=200, content_type="text/html", body=_PAGE % (('<audio id="other" src="/short.wav" preload="auto"></audio>' if other else '') + players))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        try:
            page = browser.new_page(viewport={"width": width, "height": 800})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("http://staff.test/**", serve)
            page.goto("http://staff.test/")
            page.evaluate("(h) => { document.getElementById('staff').srcdoc = h; }", html)
            page.wait_for_function("() => { const d = document.getElementById('staff').contentDocument; return !!(d && d.querySelector('#paper svg .abcjs-note')); }", timeout=30000)
            page.wait_for_timeout(700)          # the staff has been idle on the page, as before every Play
            page.evaluate(_WATCH, {"rows": _timeline(), "names": _names(), "key": "Am"})
            script(page)
            page.evaluate("() => window.__close()")
            out = page.evaluate("() => ({ bad: window.__bad, n: window.__n, err: document.getElementById('staff').contentWindow.__pmError || '' })")
            out["errors"] = errors
            return out
        finally:
            browser.close()


def worst(result: dict, name: str) -> float:
    return round(max([b["ms"] for b in result["bad"] if b["name"] == name] or [0.0]), 1)


def _play_ordinary(page) -> None:
    page.evaluate("() => document.getElementById('take').play()")
    page.wait_for_timeout(int(len(BARS) * BAR * 1000) - 300)


# Key Cycling as its page does it: two buffers, the idle one already holding the NEXT key, swapped at the end.
_LOAD = "([id, key]) => { const a = document.getElementById(id); window.__kcUrlToKey = window.__kcUrlToKey || {}; const u = '/kc-' + key + '.wav'; window.__kcUrlToKey[u] = key; a.setAttribute('data-kc-url', u); a.setAttribute('data-kc-sounding', key); a.src = u; a.load(); }"
_CYCLE_ON = "() => { window.__kcDual = { enabled: true, active: 0 }; window.__kcActiveAudio = () => document.getElementById('kc-buf-' + window.__kcDual.active); }"
_SWAP = "() => { const d = window.__kcDual, o = document.getElementById('kc-buf-' + d.active); o.pause(); o.muted = true; d.active = 1 - d.active; const n = document.getElementById('kc-buf-' + d.active); n.muted = false; n.currentTime = 0; return n.play(); }"


def _play_cycle(page) -> None:
    page.evaluate(_CYCLE_ON)
    page.evaluate(_LOAD, ["kc-buf-0", CYCLE[0]])
    page.evaluate(_LOAD, ["kc-buf-1", CYCLE[1]])
    page.wait_for_timeout(500)
    page.evaluate("() => document.getElementById('kc-buf-0').play()")
    for i, _key in enumerate(CYCLE):
        page.wait_for_timeout(2600)
        if i + 1 == len(CYCLE):
            break
        page.evaluate(_SWAP)
        if i + 2 < len(CYCLE):
            page.evaluate(_LOAD, [f"kc-buf-{i % 2}", CYCLE[i + 2]])   # the next key is prepared at once, while this one plays


class _Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import playwright.sync_api  # noqa: F401
        except Exception as exc:  # pragma: no cover - environment without a browser
            raise unittest.SkipTest(f"Playwright is not installed: {exc}") from exc

    def assertInStep(self, result: dict) -> None:
        self.assertEqual((result["errors"], result["err"]), ([], ""))
        self.assertGreater(result["n"], 100, "the take never played: nothing was measured")
        late = [b for b in result["bad"] if b["ms"] > LIMIT_MS]
        self.assertEqual(late, [], json.dumps(late, indent=1))


class OrdinaryBacking(_Browser):
    def test_measure_and_chord_are_the_ones_that_sound(self) -> None:
        self.assertInStep(run(_play_ordinary))

    def test_the_same_on_a_phone(self) -> None:
        self.assertInStep(run(_play_ordinary, width=390))

    def test_pause_resume_mid_measure_and_a_seek(self) -> None:
        def script(page):
            page.evaluate("() => document.getElementById('take').play()")
            page.wait_for_timeout(2300)
            page.evaluate("() => document.getElementById('take').pause()")
            page.wait_for_timeout(700)
            self.assertEqual(page.evaluate("() => window.__shown().measure"), 1)       # the place is kept while paused
            page.evaluate("() => document.getElementById('take').play()")
            page.wait_for_timeout(1500)
            page.evaluate("() => { document.getElementById('take').currentTime = 5.0; }")
            page.wait_for_timeout(1500)

        self.assertInStep(run(script))

    def test_a_stop_leaves_nothing_lit_and_the_next_play_follows(self) -> None:
        def script(page):
            page.evaluate("() => document.getElementById('take').play()")
            page.wait_for_timeout(2500)
            page.evaluate("() => { const a = document.getElementById('take'); a.pause(); a.currentTime = 0; }")
            page.wait_for_timeout(400)
            self.assertEqual(page.evaluate("() => [window.__shown().measure, window.__shown().chord]"), [-1, ""])
            page.evaluate("() => document.getElementById('take').play()")       # the same element, no new frame
            page.wait_for_timeout(2500)

        self.assertInStep(run(script))

    def test_another_sound_on_the_page_never_moves_the_staff(self) -> None:
        def script(page):
            page.evaluate("() => document.getElementById('other').play()")       # an uploaded melody, a recording
            page.wait_for_timeout(900)
            self.assertEqual(page.evaluate("() => window.__shown().measure"), -1)
            _play_ordinary(page)

        self.assertInStep(run(script))


class KeyCycling(_Browser):
    def test_the_staff_is_in_the_key_that_sounds_through_every_change(self) -> None:
        self.assertInStep(run(_play_cycle, cycle=True))

    def test_the_same_on_a_phone(self) -> None:
        self.assertInStep(run(_play_cycle, cycle=True, width=390))

    def test_a_prepared_next_key_is_not_shown_before_it_sounds(self) -> None:
        def script(page):
            page.evaluate(_CYCLE_ON)
            page.evaluate(_LOAD, ["kc-buf-0", "Am"])
            page.evaluate(_LOAD, ["kc-buf-1", "Dm"])
            page.wait_for_timeout(400)
            # Warmed up the way the page does it: playing, but muted.
            page.evaluate("() => { document.getElementById('kc-buf-0').play(); const b = document.getElementById('kc-buf-1'); b.muted = true; b.play(); }")
            page.wait_for_timeout(1800)
            self.assertEqual(page.evaluate("() => window.__shown().tonic"), "Am7")

        run(script, cycle=True)


class TheFrameIsNeverReloadedByAKeyChange(unittest.TestCase):
    def test_the_same_html_whatever_key_the_server_last_ran_in(self) -> None:
        self.assertEqual(staff_html("Am", cycle=True), staff_html("Gm", cycle=True))


class EveryChordHasItsOwnSymbol(unittest.TestCase):
    def test_chords_under_a_held_note_are_drawn_on_their_beats(self) -> None:
        from practice_melody_notation import practice_melody_sections_abc

        melody = _melody()
        music = "".join(practice_melody_sections_abc(melody, list(melody.sections)).split("\n")[6:])
        for chord in ("Dm7", "G7", "Bm7b5", "E7", "A7"):
            self.assertIn(f'"{chord}"', music)
        self.assertIn('& "Bm7b5"x2 "E7"x2 "Am7"x2 "A7"x2', music)

    def test_a_bar_whose_notes_carry_its_chords_is_written_as_before(self) -> None:
        from practice_melody_notation import _chords_on_their_own_beats

        melody = _melody()
        plain = "X:1\nK:Am\n" + " | ".join(['"Am7"A8'] * len(BARS)) + " |"
        one = [s for s in melody.sections]
        from dataclasses import replace

        self.assertEqual(_chords_on_their_own_beats(plain, [replace(one[0], chords=("Am7",) * len(BARS))], meter="4/4"), plain)


if __name__ == "__main__":
    for title, script, kw in (("ordinary 1280, only the take on the page", _play_ordinary, {"other": False}),
                              ("cycling 1280, only its takes on the page", _play_cycle, {"cycle": True, "other": False}),
                              ("ordinary 1280", _play_ordinary, {}), ("ordinary 390", _play_ordinary, {"width": 390}),
                              ("cycling 1280", _play_cycle, {"cycle": True}), ("cycling 390", _play_cycle, {"cycle": True, "width": 390})):
        r = run(script, **kw)
        wrong = {n: round(sum(b["ms"] for b in r["bad"] if b["name"] == n)) for n in ("measure", "chord", "key")}
        print(title, "| samples", r["n"], "| longest ms behind", {n: worst(r, n) for n in wrong}, "| total ms wrong", wrong, "|", r["errors"], r["err"])
        for b in sorted(r["bad"], key=lambda x: -x["ms"])[:3]:
            print("    %6.0f ms  %s" % (b["ms"], b["detail"]))
