"""The Karaoke count-in never starts a paused song (user contract 2026-12-03).

Browser runs 2026-12-03: a performance player re-created while the song was paused ran the count-in - it reset to
0:00, showed 5-4-3-2-1 and called play() - so Pause resumed by itself. The mount guard removed only autoplay.

Runs the REAL script from karaoke_ui.build_karaoke_countdown_script in Chromium (Backing Claude's review cases):
a player created while paused gets no count-in and no play; Pause during a count-in holds it and Resume continues
it; a STALE "paused" record (the card is gone) never suppresses a fresh Play's count-in; with no record the
count-in plays as before. Launches a browser: shared testing lock only.
"""

from __future__ import annotations

import unittest

from karaoke_ui import build_karaoke_countdown_script

SCRIPT = build_karaoke_countdown_script(enabled=True, seconds=2)

SETUP = """([script, state]) => {
  document.body.innerHTML = '';
  window.__played = 0;
  window.__backingTransportLocal = null;
  if (window.__liveCard) { clearInterval(window.__liveCard); window.__liveCard = null; }
  window.__setState = (transport, ageMs) => {
    window.__backingTransportState = transport ? { transport: transport, restart_on_resume: false, at: Date.now() - (ageMs || 0) } : null;
  };
  // A live card refreshes its record every 250 ms.
  window.__liveTransport = (transport) => {
    if (window.__liveCard) clearInterval(window.__liveCard);
    window.__setState(transport, 0);
    window.__liveCard = setInterval(() => window.__setState(transport, 0), 250);
  };
  if (state && state.live) window.__liveTransport(state.live);
  else if (state && state.stale) window.__setState(state.stale, 10000);
  else window.__setState(null);
  const audio = document.createElement('audio');
  audio.id = 'live-audio';
  audio.play = () => { window.__played += 1; return Promise.resolve(); };
  document.body.appendChild(audio);
  new Function('audio', script)(audio);
  return { overlay: !!document.querySelector('.karaoke-countdown-overlay') };
}"""

PROBE = "() => ({ played: window.__played, overlay: !!document.querySelector('.karaoke-countdown-overlay') })"


class CountInRespectsPause(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        cls._pw = sync_playwright().start()
        cls._b = cls._pw.chromium.launch(headless=True)
        cls.page = cls._b.new_page()
        cls.page.set_content("<html><body></body></html>")

    @classmethod
    def tearDownClass(cls):
        cls._b.close()
        cls._pw.stop()

    def mount(self, state=None):
        self.page.set_content("<html><body></body></html>")  # a fresh document: no timers from another case
        return self.page.evaluate(SETUP, [SCRIPT, state or {}])

    def after(self, ms):
        self.page.wait_for_timeout(ms)
        return self.page.evaluate(PROBE)

    def test_without_a_record_the_count_in_plays_as_before(self):
        self.assertTrue(self.mount()["overlay"])
        r = self.after(3200)
        self.assertEqual(r["played"], 1)
        self.assertFalse(r["overlay"])

    def test_a_fresh_play_counts_in_and_plays(self):
        self.assertTrue(self.mount({"live": "playing"})["overlay"])
        self.assertEqual(self.after(3200)["played"], 1)

    def test_a_player_created_while_paused_stays_paused(self):
        self.assertFalse(self.mount({"live": "paused"})["overlay"], "no count-in over a paused song")
        r = self.after(6000)
        self.assertEqual(r["played"], 0, "a rerun never restarts a paused song")
        self.assertFalse(r["overlay"])

    def test_pause_during_the_count_in_holds_it_and_resume_continues_it(self):
        self.mount({"live": "playing"})
        self.page.wait_for_timeout(500)
        self.page.evaluate("() => window.__liveTransport('paused')")
        r = self.after(5000)
        self.assertEqual(r["played"], 0, "held while paused")
        self.assertTrue(r["overlay"])
        self.page.evaluate("() => window.__liveTransport('playing')")
        r = self.after(3200)
        self.assertEqual(r["played"], 1, "Resume continues the count-in")

    def test_a_stale_paused_record_never_suppresses_a_fresh_count_in(self):
        self.assertTrue(self.mount({"stale": "paused"})["overlay"])
        self.assertEqual(self.after(3200)["played"], 1)


if __name__ == "__main__":
    unittest.main()
