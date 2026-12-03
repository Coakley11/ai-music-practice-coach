"""Karaoke transitions silence the ELEMENT that was playing, not its source string (browser run 2026-12-03).

The card transport identified the follow-along player by "live-audio:<duration>". Next silenced song 6's take;
Previous about 1 s later came back to song 6, whose new take had the same length, so it was paused at 0.02 s and
the set sat on "starting" for minutes. Two different songs of equal length collided the same way.

Backing Claude's review cases, on the REAL makeSilencer() from backing_transport_component/index.html in Chromium:
Next -> Previous with equal-length takes; the same element given a new source is not silenced; removed frames'
elements are pruned; a card remount restores only live elements. Launches a browser: shared testing lock only.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "backing_transport_component" / "index.html").read_text(encoding="utf-8")


def _function_source() -> str:
    m = re.search(r"function makeSilencer\(win, srcOf\) \{.*?\n      \}\n", HTML, re.S)
    assert m, "makeSilencer not found"
    return m.group(0)


RUNNER = """([src, scenario]) => {
  document.body.innerHTML = '';
  const makeSilencer = new Function(src + '; return makeSilencer;')();
  const srcOf = (a) => a.id === 'live-audio' ? 'live-audio:' + a.dataset.dur : String(a.getAttribute('src') || '');
  const win = {};
  function frame(id, dur, srcAttr) {
    const f = document.createElement('iframe');
    document.body.appendChild(f);
    const a = f.contentDocument.createElement('audio');
    a.id = id;
    if (dur) a.dataset.dur = dur;
    if (srcAttr) a.setAttribute('src', srcAttr);
    f.contentDocument.body.appendChild(a);
    return { f: f, a: a };
  }
  const out = {};
  if (scenario === 'next_previous_equal_length') {
    const song6 = frame('live-audio', '22.82');
    const s = makeSilencer(win, srcOf);
    s.add(song6.a);                                   // Next from song 6
    out.oldSilenced = s.has(song6.a);
    const song7 = frame('live-audio', '17.38');
    song6.f.remove();
    s.add(song7.a);                                   // Previous from song 7, about 1 s later
    const song6again = frame('live-audio', '22.82');  // song 6's NEW take, same length
    song7.f.remove();
    out.newTakeSilenced = s.has(song6again.a);
    s.prune();
    out.sizeAfterPrune = s.size();
  } else if (scenario === 'equal_length_other_song') {
    const a = frame('live-audio', '20.00');
    const s = makeSilencer(win, srcOf);
    s.add(a.a);
    const b = frame('live-audio', '20.00');          // a different song of the same length, old frame still there
    out.otherSilenced = s.has(b.a);
    out.oldStillSilenced = s.has(a.a);
  } else if (scenario === 'same_element_new_src') {
    const p = frame('page-audio', '', 'take-a.wav');
    const s = makeSilencer(win, srcOf);
    s.add(p.a);
    out.before = s.has(p.a);
    p.a.setAttribute('src', 'take-b.wav');
    out.after = s.has(p.a);
  } else if (scenario === 'card_remount') {
    const keep = frame('live-audio', '22.82');
    const gone = frame('live-audio', '17.38');
    const s = makeSilencer(win, srcOf);
    s.add(keep.a); s.add(gone.a);
    s.save(Date.now() + 60000);
    gone.f.remove();
    const s2 = makeSilencer(win, srcOf);             // the card's iframe was re-created
    out.restoredSize = s2.size();
    out.keepSilenced = s2.has(keep.a);
    s2.clear(); s2.save(Date.now() + 60000);
    out.clearedStore = win.__backingTransportSilenced === null;
    s.save(Date.now() - 1);                          // an expired record restores nothing
    out.expiredSize = makeSilencer(win, srcOf).size();
  }
  return out;
}"""


class SilenceByElement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        cls._pw = sync_playwright().start()
        cls._b = cls._pw.chromium.launch(headless=True)
        cls.page = cls._b.new_page()
        cls.page.set_content("<html><body></body></html>")
        cls.src = _function_source()

    @classmethod
    def tearDownClass(cls):
        cls._b.close()
        cls._pw.stop()

    def run_case(self, name):
        return self.page.evaluate(RUNNER, [self.src, name])

    def test_next_then_previous_back_to_an_equal_length_take(self):
        r = self.run_case("next_previous_equal_length")
        self.assertTrue(r["oldSilenced"])
        self.assertFalse(r["newTakeSilenced"], "the destination's new take must be allowed to play")
        self.assertEqual(r["sizeAfterPrune"], 0, "removed frames' elements are pruned")

    def test_two_songs_of_equal_length(self):
        r = self.run_case("equal_length_other_song")
        self.assertFalse(r["otherSilenced"])
        self.assertTrue(r["oldStillSilenced"], "the outgoing take itself stays silenced")

    def test_the_same_element_given_a_new_source_is_not_silenced(self):
        r = self.run_case("same_element_new_src")
        self.assertTrue(r["before"])
        self.assertFalse(r["after"])

    def test_a_card_remount_restores_only_live_elements(self):
        r = self.run_case("card_remount")
        self.assertEqual(r["restoredSize"], 1)
        self.assertTrue(r["keepSilenced"])
        self.assertTrue(r["clearedStore"])
        self.assertEqual(r["expiredSize"], 0)


class EveryCheckUsesTheElement(unittest.TestCase):
    def test_no_string_identity_left(self):
        self.assertNotIn("silenced.has(srcOf(", HTML)
        self.assertNotIn("silenced.add(srcOf(", HTML)
        self.assertNotIn("new Set(sv.srcs)", HTML)
        self.assertIn("const silenced = makeSilencer(window.parent, srcOf);", HTML)
        self.assertIn("silenced.prune();", HTML)


if __name__ == "__main__":
    unittest.main()
