"""Package 3 (owner 2026-12-13): a short, musical, honest coaching report.

Synthetic recordings with known properties go through the REAL analysis (librosa), and the musician's
report is checked for: level-appropriate depth in plain English, no technical jargon in the main report,
the recorded tempo as the reference (not the catalog's), no instrument leaking into another's section,
the blended-mix limitation said once, and no weaknesses invented for a clean take."""

from __future__ import annotations

import io
import re
import unittest
import wave

import numpy as np

from coach_report_summary import (
    build_musician_report,
    normalize_level,
    observations,
    render_musician_report_html,
    report_as_text,
)
from recording_analysis_context import RECORDING_TYPE_MT_MIX

SR = 22050
JARGON = re.compile(r"spectral|centroid|\brms\b|onset|\bf0\b|proxy|flatness|cents|attack cluster|within-note|"
                    r"score|/100|confidence", re.I)


def _wav(y: np.ndarray) -> bytes:
    y = np.clip(y, -1, 1)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def band_take(bpm: float = 130.0, seconds: float = 20.0, *, drift: float = 0.0, seed: int = 1) -> bytes:
    """Flute-like melody + tenor-like line + drum hits on every beat, steady (or drifting) tempo."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    y = np.zeros(n)
    beat = 60.0 / bpm
    t, k = 0.0, 0
    flute = [784.0, 880.0, 988.0, 784.0]
    tenor = [196.0, 247.0, 294.0, 247.0]
    while t < seconds - beat:
        a = int(t * SR)
        m = min(n - a, int(0.09 * SR))
        y[a:a + m] += 0.5 * rng.standard_normal(m) * np.exp(-np.arange(m) / (0.02 * SR))    # drums
        L = min(n - a, int(beat * 0.9 * SR))
        tt = np.arange(L) / SR
        env = np.minimum(1.0, tt / 0.02) * np.exp(-tt / 0.6)
        y[a:a + L] += 0.25 * env * np.sin(2 * np.pi * flute[k % 4] * tt)
        y[a:a + L] += 0.25 * env * (np.sin(2 * np.pi * tenor[k % 4] * tt) + 0.4 * np.sin(4 * np.pi * tenor[k % 4] * tt))
        k += 1
        t += beat * (1.0 + drift * (k / 40.0))
    return _wav(0.8 * y / np.max(np.abs(y)))


def mix_ctx(level: str = "Advanced") -> dict:
    return {
        "recording_type": RECORDING_TYPE_MT_MIX,
        "workflow": "multitrack_recording",
        "instruments": ["Flute", "Drums", "Tenor saxophone (Bb)"],
        "instrument": "Flute",
        "instrument_focuses": {"Flute": ["Tone"], "Drums": ["Rhythm"], "Tenor saxophone (Bb)": ["Bebop Phrasing"]},
        "practice_focuses": ["Tone"],
        "level": level,
        "reference_bpm": 130,
        "practice_bpm": 130,
        "time_signature": "4/4",
        "song": "I'll Remember April",
        "song_source_name": "I'll Remember April",
        "song_source_type": "catalog",
        "display_key": "G",
        "selected_song_analysis_context": {"title": "I'll Remember April", "bpm": 160, "meter": "4/4", "key": "G"},
    }


def analyse(level: str = "Advanced", **kw) -> dict:
    from multitrack_upload_analysis import run_multitrack_upload_analysis

    take = band_take(**kw)
    return run_multitrack_upload_analysis([{"name": "mix.wav", "filename": "mix.wav", "bytes": take}], mix_ctx(level))


class RealPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = analyse("Advanced")

    def test_analysis_runs(self):
        self.assertTrue(self.result.get("ok"), self.result.get("message"))

    def test_no_flute_identity_leaks_into_the_mix_analysis(self):
        cats = self.result.get("categories") or {}
        text = " ".join(str(x) for c in cats.values() for x in (c.get("findings") or []) + (c.get("tips") or []))
        self.assertNotIn("Flute attack profile", text)
        self.assertNotIn("Flute's sounding range", text)
        for block in self.result.get("practice_focus_analysis") or []:
            inst = str(block.get("instrument") or "")
            if inst and "flute" not in inst.lower():
                self.assertNotIn("Flute attack", " ".join(str(v) for v in block.values()), inst)

    def test_recorded_tempo_leads_not_the_catalog_tempo(self):
        plan = " ".join(self.result.get("practice_plan") or [])
        self.assertNotIn("near 160 BPM", plan)
        self.assertIn("130", plan)
        summary = str(self.result.get("coach_summary") or "")
        self.assertNotIn("Reference tempo: 160", summary)

    def test_report_sections_and_plain_language(self):
        for level in ("Beginner", "Intermediate", "Advanced"):
            rep = build_musician_report(self.result, level=level)
            main = " ".join([rep["overall"], *rep["did_well"], *[i["what"] + " " + i["how"] for i in rep["improve"]],
                             *[ln for i in rep["instruments"] for ln in i["lines"]], *rep["ensemble"], *rep["next_session"]])
            self.assertIsNone(JARGON.search(main), (level, JARGON.search(main) and JARGON.search(main).group(0), main))
            self.assertNotIn("160 BPM", " ".join(rep["next_session"]), level)
            self.assertEqual([i["name"] for i in rep["instruments"]], ["Flute", "Drums", "Tenor saxophone (Bb)"])
            # Each instrument section talks about that instrument's own Practice Focus.
            self.assertTrue(any("Tone" in ln for ln in rep["instruments"][0]["lines"]))
            self.assertTrue(any("Rhythm" in ln for ln in rep["instruments"][1]["lines"]))
            # The limitation of one blended recording is said once.
            self.assertEqual(sum("cannot tell exactly which instrument" in n for n in rep["notes"]), 1)
            self.assertTrue(rep["ensemble"], "the band together is assessed once")
            self.assertTrue(any("original tempo is 160" in n for n in rep["notes"]))

    def test_main_report_stays_short(self):
        for level in ("Beginner", "Intermediate", "Advanced"):
            words = len(report_as_text(build_musician_report(self.result, level=level)).split())
            self.assertLess(words, 420, level)   # about one to two minutes of reading

    def test_beginner_gets_fewer_items(self):
        b = build_musician_report(self.result, level="Beginner")
        a = build_musician_report(self.result, level="Advanced")
        self.assertLessEqual(len(b["improve"]), 2)
        self.assertLessEqual(len(b["did_well"]), 2)
        self.assertLessEqual(sum(len(i["lines"]) for i in b["instruments"]), sum(len(i["lines"]) for i in a["instruments"]))

    def test_blended_mix_gets_no_pitch_verdict(self):
        keys = {o.key for o in observations(self.result)}
        self.assertFalse(keys & {"in_tune", "pitch_drift", "crowded"}, keys)

    def test_html(self):
        h = render_musician_report_html(build_musician_report(self.result, level="Intermediate"))
        for head in ("Overall performance", "Individual instrument coaching", "Multitrack ensemble coaching",
                     "Your next practice session"):
            self.assertIn(head, h)

    def test_dashboard_puts_details_behind_one_click(self):
        from recording_analysis_ui import render_analysis_dashboard

        h = render_analysis_dashboard(dict(self.result))
        self.assertIn("Overall performance", h)
        self.assertIn('<details class="ra-detail">', h)
        self.assertLess(h.index("Overall performance"), h.index("Detailed analysis"))
        self.assertIn("Energy &amp; attack", h)
        self.assertNotIn(">Confidence", h)
        self.assertIn("Recorded at 130 BPM", h)


class SteadyVsDriftTests(unittest.TestCase):
    def test_a_clean_steady_take_is_not_given_invented_problems(self):
        res = analyse("Intermediate")
        rep = build_musician_report(res, level="Intermediate")
        self.assertFalse(any(i["what"].startswith("The pulse moved") for i in rep["improve"]), rep["improve"])

    def test_a_drifting_take_is_told_about_the_time(self):
        res = analyse("Intermediate", drift=0.25, seed=3)
        keys = {o.key for o in observations(res)}
        self.assertTrue(keys & {"unsteady", "rushing", "dragging", "loose"}, keys)


class UnitTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(normalize_level("advanced"), "Advanced")
        self.assertEqual(normalize_level(None), "Intermediate")

    def test_no_evidence_no_invented_findings(self):
        rep = build_musician_report({"ok": True, "instruments": ["Flute"], "level": "Beginner"})
        self.assertEqual(rep["improve"], [])
        self.assertEqual(rep["did_well"], [])
        self.assertIn("little to measure", " ".join(rep["notes"]))


if __name__ == "__main__":
    unittest.main()
