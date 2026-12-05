"""The Multitrack mixer component in Chromium (2026-12-03 redesign): live mixing while the music plays.

The component page is the top document and every request is routed, like the recorder's browser tests. Real
Web Audio runs (fake output device); the component's read-only hook ``window.__mtMixerState()`` reports the
running mix: its run token (``generation``), the AudioContext state, the number of scheduled sources and each
track's live gain. A change made while playing must alter only the gains - same run, same sources, no restart.
Launches a browser: shared testing lock only.
"""

from __future__ import annotations

import io
import math
import struct
import unittest
import wave
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    sync_playwright = None

HTML = (Path(__file__).resolve().parents[1] / "multitrack_mixer_component" / "index.html").read_text(encoding="utf-8")
ORIGIN = "http://localhost:4998"
COMPONENT = "component/multitrack_mixer.multitrack_mixer/index.html"
SENT_JS = """window.__sent = []; window.__heights = [];
window.addEventListener('message', (e) => {
  if (!e.data || !e.data.isStreamlitMessage) return;
  if (e.data.type === 'streamlit:setComponentValue') window.__sent.push(e.data.value);
  if (e.data.type === 'streamlit:setFrameHeight') window.__heights.push(e.data.height);
});"""


def wav_bytes(seconds: float, hz: float, sr: int = 44100) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * hz * i / sr)))
                               for i in range(int(seconds * sr))))
    return buf.getvalue()


MEDIA = {"b.wav": wav_bytes(6.0, 220.0), "g.wav": wav_bytes(6.0, 330.0), "s.wav": wav_bytes(6.0, 440.0)}


def args(**over):
    a = {
        "tracks": [
            {"id": "Guitar", "name": "Guitar", "url": "/media/g.wav", "fp": "fpg", "volume": 1.0, "mute": False, "solo": False,
             "startDelaySec": 0.0, "bufferOffsetSec": 0.0},
            {"id": "Sax / winds", "name": "Alto Sax", "url": "/media/s.wav", "fp": "fps", "volume": 1.0, "mute": False,
             "solo": False, "startDelaySec": 0.0, "bufferOffsetSec": 0.0},
        ],
        "backing": {"url": "/media/b.wav", "fp": "fpb", "duration_sec": 6.0, "volume": 0.75, "mute": False, "solo": False},
        "bpm": 120, "beats_per_bar": 4, "bar_duration": 2.0, "count_in_bars": 0, "loop_backing": False,
        "metronome": False, "position_context": "test", "position_token": "0", "clock_key": "__mtClock", "applied": {},
    }
    a.update(over)
    return a


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class LiveMixer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pw = sync_playwright().start()
        try:
            cls.browser = cls._pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required",
                                                        "--use-fake-ui-for-media-stream"])
        except Exception as exc:  # pragma: no cover
            cls._pw.stop()
            raise unittest.SkipTest(f"chromium unavailable: {exc}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls._pw.stop()

    def open(self, base: str = "/") -> None:
        self.ctx = self.browser.new_context(viewport={"width": 1000, "height": 900})
        self.page = self.ctx.new_page()
        self.page.add_init_script(SENT_JS)
        self.fetched: list[str] = []
        here = base + COMPONENT

        def handler(route):
            path = route.request.url[len(ORIGIN):].split("?", 1)[0]
            if path == here:
                return route.fulfill(status=200, content_type="text/html", body=HTML)
            name = path.rsplit("/", 1)[-1]
            if path == base + "media/" + name and name in MEDIA:
                self.fetched.append(path)
                return route.fulfill(status=200, content_type="audio/wav", body=MEDIA[name])
            self.fetched.append(path + " (page)")
            return route.fulfill(status=200, content_type="text/html", body="<html>wrapper</html>")

        self.page.route(ORIGIN + "/**", handler)
        self.page.goto(ORIGIN + here)
        self.page.wait_for_function("() => typeof window.__mtMixerState === 'function'")

    def tearDown(self) -> None:
        if getattr(self, "ctx", None) is not None:
            self.ctx.close()

    def render(self, a) -> None:
        self.page.evaluate("(a) => window.postMessage({type: 'streamlit:render', args: a}, '*')", a)
        self.page.wait_for_timeout(150)

    def st(self) -> dict:
        return self.page.evaluate("() => window.__mtMixerState()")

    def row(self, name):
        return self.page.locator(".trk", has=self.page.locator("strong", has_text=name))

    def play(self):
        self.page.click("#play")
        self.page.wait_for_function("() => window.__mtMixerState().state === 'playing'", timeout=15000)
        self.page.wait_for_timeout(300)

    def slide(self, name, value):
        """Move a volume slider the way a drag does: input events while moving, change on release."""
        self.row(name).locator("input").evaluate(
            "(el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true}));"
            " el.dispatchEvent(new Event('change', {bubbles: true})); }", value)

    def gains(self):
        self.page.wait_for_timeout(250)   # setTargetAtTime, 15 ms time constant
        return {k: round(v, 2) for k, v in self.st()["gains"].items()}

    # ------------------------------------------------------------------ what is shown
    def test_every_track_has_real_controls_backing_first(self):
        self.open(); self.render(args())
        names = self.page.locator(".trk strong").all_inner_texts()
        self.assertEqual(names, ["Backing track", "Guitar", "Alto Sax"])
        for b in self.page.locator(".trk button, .trk input").all():
            self.assertFalse(b.is_disabled(), "nothing in the mixer may look clickable and not be")
        self.assertEqual(self.row("Backing track").locator("output").inner_text(), "75%")
        self.assertEqual(self.row("Guitar").locator("output").inner_text(), "100%")
        self.assertEqual(self.page.locator(".trk .mute").first.inner_text(), "Mute")
        self.assertTrue(self.page.locator("#all").is_hidden(), "nothing to clear yet")

    def test_without_a_backing_there_is_no_backing_row(self):
        self.open(); self.render(args(backing=None))
        self.assertEqual(self.page.locator(".trk strong").all_inner_texts(), ["Guitar", "Alto Sax"])

    def test_no_recordings_yet(self):
        self.open(); self.render(args(tracks=[], backing=None))
        self.assertIn("Record an instrument", self.page.locator("#mixer").inner_text())
        self.assertTrue(self.page.locator("#play").is_disabled())

    # ------------------------------------------------------------------ changes while playing
    def test_mute_solo_and_volume_change_the_running_mix_without_restarting_it(self):
        self.open(); self.render(args()); self.play()
        before = self.st()
        self.assertEqual(before["sources"], 3)
        self.assertEqual(self.gains(), {"backing": 0.75, "Guitar": 1.0, "Sax / winds": 1.0})

        self.row("Guitar").locator(".mute").click()
        self.assertEqual(self.gains()["Guitar"], 0.0)
        self.assertIn("MUTED", self.row("Guitar").locator(".state").inner_text().upper())

        self.row("Alto Sax").locator(".solo").click()
        self.assertEqual(self.gains(), {"backing": 0.0, "Guitar": 0.0, "Sax / winds": 1.0},
                         "Solo silences everything else, the backing included")

        self.row("Backing track").locator(".solo").click()
        self.assertEqual(self.gains(), {"backing": 0.75, "Guitar": 0.0, "Sax / winds": 1.0}, "several solos together")

        self.slide("Alto Sax", 50)
        self.assertEqual(self.gains()["Sax / winds"], 0.5)
        self.assertEqual(self.row("Alto Sax").locator("output").inner_text(), "50%")

        after = self.st()
        self.assertEqual(after["state"], "playing")
        self.assertEqual(after["generation"], before["generation"], "the same run - nothing restarted")
        self.assertEqual(after["sources"], 3)
        self.assertEqual(after["ctx"], "running")
        self.assertGreater(after["position"], before["position"])

    def test_listen_to_all_tracks_clears_mute_and_solo_and_keeps_volumes(self):
        self.open(); self.render(args()); self.play()
        self.slide("Guitar", 40)
        self.row("Guitar").locator(".mute").click()
        self.row("Alto Sax").locator(".solo").click()
        self.assertTrue(self.page.locator("#all").is_visible())
        self.page.click("#all")
        self.assertEqual(self.gains(), {"backing": 0.75, "Guitar": 0.4, "Sax / winds": 1.0})
        self.assertTrue(self.page.locator("#all").is_hidden())
        self.page.wait_for_timeout(200)
        last = self.page.evaluate("() => window.__sent[window.__sent.length - 1]")
        self.assertEqual(last["controls"]["Guitar"], {"volume": 0.4, "mute": False, "solo": False})

    def test_each_change_is_sent_back_for_the_saved_project_and_the_download(self):
        self.open(); self.render(args())
        self.row("Backing track").locator(".mute").click()
        self.page.wait_for_timeout(150)
        sent = self.page.evaluate("() => window.__sent")
        self.assertTrue(sent)
        last = sent[-1]
        self.assertEqual(last["controls"]["backing"], {"volume": 0.75, "mute": True, "solo": False})
        self.assertTrue(last["mount"] and last["seq"] >= 1)

    def test_a_page_update_during_playback_does_not_stop_the_music(self):
        self.open(); self.render(args()); self.play()
        gen = self.st()["generation"]
        self.row("Guitar").locator(".mute").click()
        self.page.wait_for_timeout(150)
        sent = self.page.evaluate("() => window.__sent[window.__sent.length - 1]")
        # The page applies the change and draws again with it (and the same audio).
        a = args(applied={"mount": sent["mount"], "seq": sent["seq"]})
        a["tracks"][0]["mute"] = True
        self.render(a)
        s = self.st()
        self.assertEqual((s["state"], s["generation"], s["sources"]), ("playing", gen, 3))
        self.assertTrue(s["controls"]["Guitar"]["mute"])

    def test_an_unapplied_change_is_not_undone_by_a_stale_page_update(self):
        self.open(); self.render(args())
        self.row("Guitar").locator(".mute").click()
        self.render(args())               # drawn before the page applied the change
        self.assertTrue(self.st()["controls"]["Guitar"]["mute"])

    def test_values_from_the_page_are_adopted_when_nothing_is_pending(self):
        self.open(); self.render(args())
        a = args(); a["tracks"][0]["volume"] = 0.3; a["backing"]["solo"] = True   # e.g. a project was opened
        self.render(a)
        c = self.st()["controls"]
        self.assertEqual((c["Guitar"]["vol"], c["backing"]["solo"]), (30, True))
        self.assertEqual(self.row("Guitar").locator("output").inner_text(), "30%")

    # ------------------------------------------------------------------ the player
    def test_pause_resume_stop_restart(self):
        self.open(); self.render(args()); self.play()
        gen = self.st()["generation"]
        self.page.click("#play")          # Pause
        self.page.wait_for_function("() => window.__mtMixerState().state === 'paused'")
        p1 = self.st()["position"]; self.page.wait_for_timeout(500); p2 = self.st()["position"]
        self.assertAlmostEqual(p1, p2, places=2, msg="paused means the music stays where it is")
        self.assertEqual(self.page.locator("#play").inner_text().strip(), "▶ Resume")
        self.page.click("#play")          # Resume - same run, from the same place
        self.page.wait_for_function("() => window.__mtMixerState().state === 'playing'")
        s = self.st()
        self.assertEqual(s["generation"], gen)
        self.assertGreaterEqual(s["position"], p2)
        self.page.click("#stop")
        s = self.st()
        self.assertEqual((s["state"], s["sources"]), ("stopped", 0))
        self.assertEqual(self.page.evaluate("() => window.__mtClock"), {**self.page.evaluate("() => window.__mtClock"), "t": 0, "playing": False})
        self.page.click("#restart")
        self.page.wait_for_function("() => window.__mtMixerState().state === 'playing'")
        self.assertGreater(self.st()["generation"], gen)

    def test_the_count_in_message_ends_on_beat_one(self):
        # 12-05 browser review: "Counting in" stayed up for the whole song.
        self.open(); self.render(args(count_in_bars=1)); self.play()   # 1 bar at 120 BPM = 2 s
        self.assertTrue(self.page.locator("#status").inner_text().startswith("Counting in"))
        self.page.wait_for_function("() => document.getElementById('status').textContent === 'Playing.'", timeout=6000)
        self.assertEqual(self.st()["state"], "playing")

    def test_the_chord_clock_follows_the_player(self):
        self.open(); self.render(args()); self.play()
        clock = self.page.evaluate("() => window.__mtClock")
        self.assertTrue(clock["playing"])
        self.assertGreater(clock["t"], 0)
        self.page.click("#play")
        self.page.wait_for_function("() => window.__mtMixerState().state === 'paused'")
        self.assertFalse(self.page.evaluate("() => window.__mtClock.playing"))

    def test_a_muted_track_is_still_in_time_when_unmuted(self):
        # Muted tracks are scheduled at gain 0 rather than left out, so unmuting is instant and in sync.
        a = args(); a["tracks"][0]["mute"] = True
        self.open(); self.render(a); self.play()
        self.assertEqual(self.st()["sources"], 3)
        self.assertEqual(self.gains()["Guitar"], 0.0)
        self.row("Guitar").locator(".mute").click()
        self.assertEqual(self.gains()["Guitar"], 1.0)

    # ------------------------------------------------------------------ Cloud
    def test_under_the_cloud_prefix_the_audio_is_fetched_inside_the_app(self):
        self.open("/~/+/"); self.render(args()); self.play()
        for name in ("b.wav", "g.wav", "s.wav"):
            self.assertIn(f"/~/+/media/{name}", self.fetched)
        self.assertFalse([f for f in self.fetched if f.startswith("/media/")], "never the site root")


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class PhoneWidth(unittest.TestCase):
    def test_390_and_360_fit_without_sideways_scrolling_and_controls_are_tappable(self):
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            try:
                for width in (390, 360):
                    page = b.new_page(viewport={"width": width, "height": 800})
                    page.route(ORIGIN + "/**", lambda r: r.fulfill(status=200, content_type="text/html", body=HTML))
                    page.goto(ORIGIN + "/" + COMPONENT)
                    page.wait_for_function("() => typeof window.__mtMixerState === 'function'")
                    page.evaluate("(a) => window.postMessage({type: 'streamlit:render', args: a}, '*')", args())
                    page.wait_for_timeout(200)
                    self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), width, width)
                    for el in page.locator(".trk button, .tb").all():
                        box = el.bounding_box()
                        self.assertGreaterEqual(box["height"], 44, f"{width}px touch target")
                    page.close()
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
