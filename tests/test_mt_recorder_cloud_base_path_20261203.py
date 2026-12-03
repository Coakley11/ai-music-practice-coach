"""The recorder fetches its backing and monitored layers under the app's base path (user report 2026-12-03).

On Streamlit Community Cloud the app is served under /~/+/. Streamlit registers media as "/media/<id>.wav"
(root-relative) and prefixes the base path only for its own elements; the recorder component resolved the
path against the site root, so on Cloud it fetched Cloud's own page (text/html, 9782 bytes, "Unable to decode
audio data") and Recording stayed unavailable. Reproduced locally under --server.baseUrlPath as an HTTP 404 on
"/media/..." while the page's own player fetched "/cloudbase/media/..." fine.

Driven in Chromium like test_mc4_recorder_component_browser: the component page is the top document, every
request is routed. The Cloud wrapper is simulated: the site root answers any unknown path with an HTML page.
Launches a browser: shared testing lock only.
"""

from __future__ import annotations

import io
import math
import re
import struct
import unittest
import wave
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - optional dependency
    sync_playwright = None

HTML = (Path(__file__).resolve().parents[1] / "mission_recorder_component" / "index.html").read_text(encoding="utf-8")
ORIGIN = "http://localhost:4999"
CLOUD_PAGE = "<!doctype html><html><body>" + ("Streamlit Community Cloud " * 360) + "</body></html>"  # ~9.8 KB
COMPONENT = "component/mission_recorder.mission_recorder/index.html"
SENT_JS = """window.__sent = [];
window.addEventListener('message', (e) => {
  if (e.data && e.data.isStreamlitMessage && e.data.type === 'streamlit:setComponentValue') window.__sent.push(e.data.value);
});"""


def wav_bytes(seconds: float, sr: int = 44100, hz: float = 440.0) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        n = int(seconds * sr)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * hz * i / sr))) for i in range(n)))
    return buf.getvalue()


def _resolver_source() -> str:
    m = re.search(r"function resolveAssetUrl\(url, here, parentHref\) \{.*?\n      \}\n", HTML, re.S)
    assert m, "resolveAssetUrl not found"
    return m.group(0)


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class RecorderUnderABasePath(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pw = sync_playwright().start()
        try:
            cls.browser = cls._pw.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
        except Exception as exc:  # pragma: no cover
            cls._pw.stop()
            raise unittest.SkipTest(f"chromium unavailable: {exc}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls._pw.stop()

    def open(self, base: str, media: dict[str, bytes], *, html_media: tuple[str, ...] = ()) -> None:
        """Serve the component at <origin><base><COMPONENT>; media only at the given paths; the site root
        answers anything else the way Cloud's wrapper does (an HTML page, HTTP 200)."""
        self.ctx = self.browser.new_context()
        self.page = self.ctx.new_page()
        self.page.add_init_script(SENT_JS)
        self.requests: list[tuple[str, str]] = []
        here = base + COMPONENT

        def handler(route):
            path = route.request.url[len(ORIGIN):].split("?", 1)[0]
            if path == here:
                return route.fulfill(status=200, content_type="text/html", body=HTML)
            if path in html_media:
                self.requests.append((path, "html"))
                return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=CLOUD_PAGE)
            if path in media:
                self.requests.append((path, "wav"))
                return route.fulfill(status=200, content_type="audio/wav", body=media[path])
            self.requests.append((path, "wrapper"))
            return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=CLOUD_PAGE)

        self.page.route(ORIGIN + "/**", handler)
        self.page.goto(ORIGIN + here + "?streamlitUrl=" + (ORIGIN + base).replace(":", "%3A").replace("/", "%2F"))
        self.page.wait_for_function("() => typeof window.__recorderState === 'function'")

    def tearDown(self) -> None:
        ctx = getattr(self, "ctx", None)
        if ctx is not None:
            ctx.close()

    def render(self, **args) -> None:
        base = {"require_backing": True, "disabled": False, "disabled_reason": "", "backing_fp": "", "backing_url": "",
                "backing_duration_sec": 0.0, "load_nonce": 1, "acked_instance": "", "constraints": {}}
        base.update(args)
        self.page.evaluate("(a) => window.postMessage({type: 'streamlit:render', args: a}, '*')", base)

    def wait_state(self, want: str, timeout: int = 15000) -> None:
        self.page.wait_for_function("(w) => window.__recorderState().bk.state === w", arg=want, timeout=timeout)

    def state(self) -> dict:
        return self.page.evaluate("() => window.__recorderState()")

    # -- Community Cloud: the app under /~/+/
    def test_the_backing_is_fetched_under_the_cloud_base_path(self):
        self.open("/~/+/", {"/~/+/media/a.wav": wav_bytes(1.0)})
        self.render(backing_fp="fpA", backing_url="/media/a.wav", backing_duration_sec=1.0)
        self.wait_state("ready")
        self.assertIn(("/~/+/media/a.wav", "wav"), self.requests)
        self.assertNotIn(("/media/a.wav", "wrapper"), self.requests, "never the site root")
        self.assertFalse(self.page.locator("#rec").is_disabled())

    def test_a_monitored_layer_is_fetched_under_it_too(self):
        self.open("/~/+/", {"/~/+/media/a.wav": wav_bytes(1.0), "/~/+/media/g.wav": wav_bytes(1.0, hz=330.0)})
        self.render(backing_fp="fpA", backing_url="/media/a.wav", backing_duration_sec=1.0,
                    monitors=[{"id": "layer:Guitar", "fp": "fpG", "url": "/media/g.wav", "expected_duration_sec": 1.0}])
        self.wait_state("ready")
        self.assertIn(("/~/+/media/g.wav", "wav"), self.requests)
        self.assertEqual(self.state()["bk"]["state"], "ready")

    def test_a_web_page_instead_of_audio_is_named_as_such(self):
        self.open("/~/+/", {}, html_media=("/~/+/media/a.wav",))
        self.render(backing_fp="fpA", backing_url="/media/a.wav", backing_duration_sec=1.0)
        self.wait_state("failed")
        err = str(self.state()["bk"].get("error") or "")
        self.assertIn("web page", err)
        self.assertNotIn("decode", err.lower())

    # -- served at "/" (local, every harness so far): unchanged
    def test_served_at_the_root_nothing_changes(self):
        self.open("/", {"/media/a.wav": wav_bytes(1.0)})
        self.render(backing_fp="fpA", backing_url="/media/a.wav", backing_duration_sec=1.0)
        self.wait_state("ready")
        self.assertIn(("/media/a.wav", "wav"), self.requests)


@unittest.skipIf(sync_playwright is None, "playwright is not installed")
class ResolveAssetUrl(unittest.TestCase):
    """The real resolveAssetUrl from the component, evaluated in Chromium."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._pw = sync_playwright().start()
        cls.browser = cls._pw.chromium.launch()
        cls.page = cls.browser.new_page()
        cls.page.set_content("<html><body></body></html>")
        cls.src = _resolver_source()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls._pw.stop()

    def resolve(self, url, here, parent=None):
        return self.page.evaluate("([s, u, h, p]) => new Function(s + '; return resolveAssetUrl;')()(u, h, p)",
                                  [self.src, url, here, parent])

    def test_cloud(self):
        here = "https://app.streamlit.app/~/+/component/mission_recorder.mission_recorder/index.html?streamlitUrl=x"
        self.assertEqual(self.resolve("/media/a.wav", here, "https://app.streamlit.app/~/+/"),
                         "https://app.streamlit.app/~/+/media/a.wav")

    def test_local_root(self):
        here = "http://127.0.0.1:8501/component/mission_recorder.mission_recorder/index.html"
        self.assertEqual(self.resolve("/media/a.wav", here, "http://127.0.0.1:8501/"), "http://127.0.0.1:8501/media/a.wav")

    def test_streamlit_url_when_the_path_has_no_component_segment(self):
        here = "https://h.example/x/index.html?streamlitUrl=https%3A%2F%2Fh.example%2Fapp%2F"
        self.assertEqual(self.resolve("/media/a.wav", here), "https://h.example/app/media/a.wav")

    def test_data_blob_absolute_and_relative_urls_are_untouched_or_resolved_as_before(self):
        here = "https://app.streamlit.app/~/+/component/c/index.html"
        self.assertEqual(self.resolve("data:audio/wav;base64,AAAA", here), "data:audio/wav;base64,AAAA")
        self.assertEqual(self.resolve("https://cdn.example/a.wav", here), "https://cdn.example/a.wav")
        self.assertEqual(self.resolve("media/a.wav", here, "https://app.streamlit.app/~/+/"),
                         "https://app.streamlit.app/~/+/media/a.wav")


if __name__ == "__main__":
    unittest.main()
