"""Confirm the editor / active-song defects in a real browser against the real server (cloud VM only, synthetic songs).

    python tests/custom_identity_browser.py --out DIR [--rounds N]

Starts the app through ``serve`` (this same file), which records the arguments that reach
``backing_audio.generate_backing_track`` and returns a short silent take, so a round is fast and "audible" is measured.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
PORT = 8791
URL = f"http://127.0.0.1:{PORT}"


def serve(log: str) -> None:
    import custom_identity_harness as H

    import backing_audio

    def generate_backing_track(events, *a, **k):
        chords = H.flat({"x": [H._chord_of(e) for e in (events or [])]})
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.time(), "who": H.who(chords), "chords": chords[:12], "title": k.get("song_title"),
                                 "bpm": k.get("bpm"), "style": k.get("style")}) + "\n")
        return H._wav()

    backing_audio.generate_backing_track = generate_backing_track
    from streamlit.web import cli

    sys.argv = ["streamlit", "run", H.APP, "--server.port", str(PORT), "--server.headless", "true", "--browser.gatherUsageStats", "false"]
    cli.main()


class Page:
    def __init__(self, page):
        self.p = page

    def idle(self, ms: int = 1200) -> None:
        """Until the running indicator has been gone for ``ms``."""
        quiet, t0 = time.time(), time.time()
        while time.time() - t0 < 180:
            busy = self.p.evaluate("""() => { const s = document.querySelector('[data-testid=stApp]');
                return !s || s.getAttribute('data-test-script-state') !== 'notRunning' || !!document.querySelector('[data-testid=stSpinner]'); }""")
            if busy:
                quiet = time.time()
            elif (time.time() - quiet) * 1000 >= ms:
                return
            self.p.wait_for_timeout(200)
        raise AssertionError("app never became idle")

    def box(self, frag: str, sel: str = "button", text: str = ""):
        loc = self.p.locator(f'[class*="st-key-{frag}"] {sel}')
        for i in range(loc.count()):
            b = loc.nth(i).bounding_box()
            if b and b["width"] > 0 and b["height"] > 0 and (not text or text in loc.nth(i).inner_text()):
                return loc.nth(i)
        return None

    def click(self, frag: str, text: str = "") -> None:
        for _ in range(40):
            el = self.box(frag, text=text)
            if el is not None:
                el.scroll_into_view_if_needed()
                el.click()
                self.p.wait_for_timeout(500)
                self.idle()
                return
            self.p.wait_for_timeout(500)
        raise AssertionError(f"no visible button {frag} {text}")

    def nav(self, page: str) -> None:
        self.click(f"studio_quick_nav_btn_{page}")

    def source(self, word: str) -> None:
        radio = self.p.locator('[class*="st-key-song_picker_active_source"] label').filter(has_text=word)
        radio.first.scroll_into_view_if_needed()
        if not radio.first.locator("input").is_checked():
            radio.first.click()
            self.p.wait_for_timeout(500)
            self.idle()

    def sidebar(self) -> str:
        return self.p.locator('[data-testid="stSidebar"]').inner_text()

    def main(self) -> str:
        return self.p.locator('[data-testid="stMain"]').inner_text()

    def pick_custom(self, title: str) -> str:
        self.nav("picker")
        self.source("Custom")
        if self.box("custom_lib_pick_", text=title) is None:
            return "row not clickable"
        self.click("custom_lib_pick_", text=title)
        return "clicked"

    def load(self, title: str) -> None:
        self.nav("custom")
        ex = self.p.locator('[data-testid="stExpander"]').filter(has_text="Load saved or demo charts").first
        ex.scroll_into_view_if_needed()
        if not ex.locator("details").first.evaluate("e => e.open"):
            ex.locator("summary").first.click()
            self.p.wait_for_timeout(700)
        combo = self.box("cpl_load_pick", "input")
        combo.click()
        self.p.keyboard.type(title)
        self.p.wait_for_timeout(500)
        self.p.locator('[role="option"]').filter(has_text=title).first.click()
        self.p.wait_for_timeout(500)
        self.idle()
        ex = self.p.locator('[data-testid="stExpander"]').filter(has_text="Load saved or demo charts").first
        if not ex.locator("details").first.evaluate("e => e.open"):
            ex.locator("summary").first.click()
            self.p.wait_for_timeout(700)
        self.click("cpl_load_btn")

    def play(self, log: str) -> dict:
        self.nav("backing")
        n = len(Path(log).read_text(encoding="utf-8").splitlines()) if Path(log).exists() else 0
        rx = re.compile(r"^\s*\W*\s*play backing track\s*$", re.I)
        for _ in range(60):
            for f in self.p.frames:
                b = f.get_by_role("button", name=rx)
                if b.count() and b.first.is_visible():
                    b.first.click()
                    for _ in range(120):
                        rows = Path(log).read_text(encoding="utf-8").splitlines() if Path(log).exists() else []
                        if len(rows) > n:
                            self.idle()
                            return json.loads(Path(log).read_text(encoding="utf-8").splitlines()[n])
                        self.p.wait_for_timeout(250)
                    return {"error": "pressed Play, no render (cached take or nothing)"}
            self.p.wait_for_timeout(500)
        return {"error": "no Play button"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--serve", default="")
    args = ap.parse_args()
    if args.serve:
        serve(args.serve)
        return 0
    from playwright.sync_api import sync_playwright

    import custom_identity_harness as H

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    pairs = [("B", "C"), ("BL", "TF"), ("C", "B"), ("TF", "TR")]
    for n in range(args.rounds):
        x, y = pairs[n % len(pairs)]
        X, Y = H.spec(x), H.spec(y)
        data = tempfile.mkdtemp(prefix="cidb_")
        env = dict(os.environ, MUSIC_APP_DATA_DIR=data, PYTHONIOENCODING="utf-8")
        seed = f"import sys; sys.path.insert(0, {str(HERE)!r}); import custom_identity_harness as H; d = H.Driver({data!r}); d.nav('practice'); d.nav('picker'); print(len(d.disk().get('library', {{}})))"
        r = subprocess.run([sys.executable, "-c", seed], env=env, capture_output=True, text=True, cwd=str(HERE.parent))
        seeded = r.stdout.strip().splitlines()[-1:] or [r.stderr[-400:]]
        log = str(out / f"audio_{n}.jsonl")
        slog = open(out / f"server_{n}.log", "w", encoding="utf-8")
        srv = subprocess.Popen([sys.executable, __file__, "--serve", log], env=env, stdout=slog, stderr=subprocess.STDOUT, cwd=str(HERE.parent))
        row: dict = {"round": n, "active": X["title"], "loaded": Y["title"], "seeded": seeded}
        try:
            for _ in range(120):
                try:
                    urllib.request.urlopen(URL + "/_stcore/health", timeout=2).read()
                    break
                except Exception:
                    time.sleep(1)
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_context(viewport={"width": 1280, "height": 1200}).new_page()
                pg.goto(URL, wait_until="domcontentloaded", timeout=120000)
                P = Page(pg)
                P.idle(4000)
                row["pick"] = P.pick_custom(X["title"])
                row["1_play_before_load"] = P.play(log)
                row["1_sidebar_names"] = [s for s in (X["title"], Y["title"]) if s in P.sidebar()]
                P.load(Y["title"])
                pg.screenshot(path=str(out / f"r{n}_custom_after_load.png"))
                row["2_custom_sidebar"] = [s for s in (X["title"], Y["title"]) if s in P.sidebar()]
                P.nav("practice")
                row["3_practice_sidebar"] = [s for s in (X["title"], Y["title"]) if s in P.sidebar()]
                row["3_practice_harmony"] = H.who([m.group(0) for m in H._CH.finditer(P.main().replace("\u266d", "b").replace("\u266f", "#"))])
                pg.screenshot(path=str(out / f"r{n}_practice_after_load.png"))
                row["4_play_after_load"] = P.play(log)
                pg.screenshot(path=str(out / f"r{n}_backing_after_load.png"))
                pg.goto(URL, wait_until="domcontentloaded", timeout=120000)
                P.idle(4000)
                row["5_refresh_sidebar"] = [s for s in (X["title"], Y["title"]) if s in P.sidebar()]
                row["5_refresh_play"] = P.play(log)
                row["6_pick_back"] = P.pick_custom(X["title"])
                row["6_sidebar"] = [s for s in (X["title"], Y["title"]) if s in P.sidebar()]
                P.nav("custom")
                row["7_custom_harmony"] = H.who([m.group(0) for m in H._CH.finditer(P.main().replace("\u266d", "b").replace("\u266f", "#"))])
                pg.screenshot(path=str(out / f"r{n}_custom_after_songs_pick.png"))
                b.close()
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {str(exc)[:600]}"
        finally:
            srv.terminate()
            srv.wait(30)
            slog.close()
        disk = {}
        for f in Path(data).rglob("music_user_state.json"):
            disk = f.name
            (out / f"state_{n}.json").write_bytes(f.read_bytes())
        row["disk"] = bool(disk)
        row["active_ok_after_load"] = (row.get("4_play_after_load") or {}).get("who") == [x]
        results.append(row)
        print(json.dumps(row, indent=1), flush=True)
    (out / "browser.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    measured = [r for r in results if "who" in (r.get("4_play_after_load") or {})]
    print(f"ROUNDS {len(results)} measured {len(measured)}; active song kept after Load: {sum(r['active_ok_after_load'] for r in measured)}")
    return 0 if len(measured) == len(results) and all(r["active_ok_after_load"] for r in measured) else 1


if __name__ == "__main__":
    raise SystemExit(main())
