"""Backing Claude's review cases for the transport card's 'Stop always wins' rule (96ab16cf + hardening), run on the
REAL sharedUnhandledStop() taken from backing_transport_component/index.html, evaluated in Chromium (Playwright).

(a) another instance's sent, unhandled Stop makes this instance read "stopped" (no 'ended', no autoplay);
(b) once any instance sees args.consumed === the Stop's token it is latched handled - a later echo of another
    command cannot revive it;
(c) the End Set hook's local Stop (not sent) never blocks a server-started song.
Launches a browser: run only under the shared testing lock.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _function_source() -> str:
    html = (ROOT / "backing_transport_component" / "index.html").read_text(encoding="utf-8")
    m = re.search(r"function sharedUnhandledStop\(\) \{.*?\n      \}\n", html, re.S)
    assert m, "sharedUnhandledStop not found"
    return m.group(0)


RUNNER = """([src, local, consumed, now]) => {
  const win = { __backingTransportLocal: local };
  const args = { consumed: consumed };
  const realNow = Date.now; Date.now = () => now;
  try {
    const f = new Function('window', 'args', src.replace('function sharedUnhandledStop()', 'return function ()') )(
      { parent: win }, args);
    const first = f();
    return { result: first, handled: !!(win.__backingTransportLocal || {}).handled };
  } finally { Date.now = realNow; }
}"""


class StopWinsJs(unittest.TestCase):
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

    def run_rule(self, local, consumed, now=1000):
        return self.page.evaluate(RUNNER, [self.src, local, consumed, now])

    def test_a_a_sent_unhandled_stop_from_another_instance_counts(self):
        stop = {"intent": "stopped", "token": "AAA:3", "until": 21000, "at": 1000, "sent": True, "handled": False}
        self.assertTrue(self.run_rule(stop, consumed="BBB:7")["result"])

    def test_b_handled_is_latched_and_cannot_be_revived(self):
        stop = {"intent": "stopped", "token": "AAA:3", "until": 21000, "at": 1000, "sent": True, "handled": False}
        first = self.run_rule(stop, consumed="AAA:3")
        self.assertFalse(first["result"])
        self.assertTrue(first["handled"], "latched")
        stop_after = dict(stop, handled=True)
        self.assertFalse(self.run_rule(stop_after, consumed="CCC:9")["result"], "a later echo does not revive it")

    def test_c_the_end_set_hooks_local_stop_never_blocks(self):
        local = {"intent": "stopped", "token": "AAA:3", "until": 21000, "at": 1000, "sent": False, "handled": False}
        self.assertFalse(self.run_rule(local, consumed="BBB:7")["result"])

    def test_an_expired_or_playing_record_never_blocks(self):
        self.assertFalse(self.run_rule({"intent": "stopped", "token": "A:1", "until": 900, "sent": True}, "B:2")["result"])
        self.assertFalse(self.run_rule({"intent": "playing", "token": "A:1", "until": 21000, "sent": True}, "B:2")["result"])


if __name__ == "__main__":
    unittest.main()
