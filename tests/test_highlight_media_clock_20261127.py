"""The chord highlight follows the audio element's clock, with no estimated latency (user, 2026-11-27).

Measured: the 2026-11-26 code subtracted an estimate of the output device's latency (AudioContext.outputLatency)
from currentTime, which in Chrome/Firefox already reports the position leaving the device, so the highlight was
late by that latency again. Nothing in the app may set the latency the three followers read; only a diagnosis
override (window.top.__bkHeardLatencyOverride) can shift them.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
KC = (ROOT / "backing_key_cycle.py").read_text(encoding="utf-8")


def _shipped_sources() -> list[tuple[str, str]]:
    out = []
    for p in ROOT.rglob("*"):
        if p.suffix not in {".py", ".html", ".js"} or not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(("tests/", "scripts/", ".", "_")) or "/." in rel or "node_modules" in rel:
            continue
        try:
            out.append((rel, p.read_text(encoding="utf-8")))
        except (UnicodeDecodeError, OSError):
            continue
    return out


def test_no_shipped_code_estimates_or_sets_the_heard_latency():
    writes = re.compile(r"__bkHeardLatency\s*=(?!=)")
    for rel, text in _shipped_sources():
        assert not writes.search(text), rel
        assert "__bkHeardLatencyNext" not in text, rel


def test_the_lead_sheet_reads_the_media_clock_and_only_the_override_shifts_it():
    i = APP.index("    function heardLatency() {{")
    body = APP[i:APP.index("\n    }}\n", i)]
    assert "__bkHeardLatencyOverride" in body
    assert "new AC(" not in body and "outputLatency" not in body
    assert body.rstrip().endswith("return 0;")


def test_key_cycling_and_the_practice_melody_staff_fall_back_to_no_shift():
    j = KC.index("function kcUpdateChordHighlight(force)")
    seg = KC[j:j + 1400]
    assert "Number(w.__bkHeardLatency) || 0" in seg  # never set -> 0
    pm = APP[APP.index("      function tick() {{"):]
    assert "Number(window.top.__bkHeardLatency) || 0" in pm[:1400]  # never set -> 0
