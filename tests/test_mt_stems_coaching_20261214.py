"""Package 4 (2026-12-14): coaching each instrument from its own separate Multitrack recording.

Synthetic stems only (numpy -> PCM WAV bytes) with known properties:

* steady drums vs drums that speed up;
* an in-tune flute vs a flute about 30 cents sharp; a tenor line;
* two lead parts playing at the same time vs taking turns;
* one part much louder at its mixer gain.

Each instrument's findings must follow its own recording, drums get rhythm-only coaching (no pitch
score, no tuning finding), muted layers are left out, a changed take falls back per instrument, no
session stems falls back in one line, the manifest is written at Send, the finished mix is unchanged,
and the new modules import nothing that talks to the network or a paid AI.
"""

from __future__ import annotations

import ast
import importlib.util
import io
import re
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

import multitrack_stem_analysis as sa
import multitrack_stem_ensemble as se
import multitrack_stem_manifest as sm

ROOT = Path(__file__).resolve().parents[1]
SR = 22050
HAS_LIBROSA = importlib.util.find_spec("librosa") is not None
PITCH_WORDS = ("pitch", "tuning", "cents", "sharp", "intonation", "melod")


# --------------------------------------------------------------------------- synthetic audio
def wav_bytes(y: np.ndarray, sr: int = SR) -> bytes:
    pcm = (np.clip(y, -1.0, 1.0) * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def drums(intervals, *, start: float = 0.2, amp: float = 0.6, seed: int = 7) -> bytes:
    rng = np.random.default_rng(seed)
    times = start + np.concatenate([[0.0], np.cumsum(intervals)])
    y = np.zeros(int((times[-1] + 0.6) * SR))
    burst_n = int(0.025 * SR)
    decay = np.exp(-np.arange(burst_n) / (0.008 * SR))
    for t in times:
        a = int(t * SR)
        y[a:a + burst_n] += amp * rng.uniform(-1, 1, burst_n) * decay
    return wav_bytes(y)


def notes(midis, *, cents: float = 0.0, starts=None, start: float = 0.2, dur: float = 0.4, gap: float = 0.1,
          amp: float = 0.3, total: float | None = None) -> bytes:
    if starts is None:
        starts = [start + i * (dur + gap) for i in range(len(midis))]
    end = total if total is not None else max(starts) + dur + 0.5
    y = np.zeros(int(end * SR))
    n = int(dur * SR)
    t = np.arange(n) / SR
    ramp = np.ones(n)
    r = int(0.01 * SR)
    ramp[:r] = np.linspace(0, 1, r)
    ramp[-r:] = np.linspace(1, 0, r)
    for m, s in zip(midis, starts):
        f = 440.0 * 2 ** ((m - 69 + cents / 100.0) / 12.0)
        tone = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
        a = int(s * SR)
        y[a:a + n] += amp * tone / 1.3 * ramp
    return wav_bytes(y)


FLUTE_LINE = [69, 71, 73, 74, 76, 74, 73, 71, 69, 71]
TENOR_LINE = [55, 57, 59, 60, 62, 60, 59, 57, 55, 57]
STEADY = [0.5] * 24
DRIFTING = list(np.linspace(0.5, 0.4, 24))


def item(slot, name, instrument, audio, *, volume=1.0, mute=False, solo=False, delay=0.0, timing=None):
    return {"slot": slot, "name": name, "instrument": instrument, "audio_bytes": audio, "filename": f"{slot}.wav",
            "volume": volume, "mute": mute, "solo": solo, "delay": delay, "timing": timing or {}}


def session_for(items, *, export_id="exp-1", bpm=120, changed=()):
    ss: dict = {"mt_tracks": {i["slot"]: i["audio_bytes"] for i in items}, "_analysis_export_handoff_id": export_id}
    sm.record_stem_manifest(ss, sm.build_stem_manifest(items, ss, export_id=export_id, mix_wav=b"RIFFmix",
                                                       bpm=bpm, meter="4/4"))
    for slot in changed:
        ss["mt_tracks"][slot] = notes([60, 62], amp=0.2)  # re-recorded after the mix was made
    return ss


def signal(audio, instrument="Flute", name=None, gain=1.0, placement=0.0):
    return se.stem_signal({"audio_bytes": audio, "instrument": instrument, "name": name or instrument,
                           "gain": gain, "placement_sec": placement})


CTX = {
    "recording_type": "Multitrack mix",
    "instruments": ["Drums", "Flute", "Tenor saxophone (Bb)"],
    "instrument_focuses": {"Drums": ["Rhythm", "Melody"], "Flute": ["Tone"],
                           "Tenor saxophone (Bb)": ["Articulation"]},
    "reference_bpm": 120,
    "time_signature": "4/4",
    "_persist_snapshot": lambda r, s: r,
}


# --------------------------------------------------------------------------- the manifest at Send
class ManifestAtSend(unittest.TestCase):
    def _send(self, *, saved=(True, "exp-1", "")):
        import multitrack_export_ui as ui

        flute = notes(FLUTE_LINE)
        items = [item("Sax / winds", "Flute", "Flute", flute, volume=0.8, delay=0.25,
                      timing={"monitor_count": 2}),
                 item("Extra layer", "Piano", "Piano", notes([60, 64]), mute=True)]
        ss: dict = {}
        wav = b"RIFF" + bytes(range(200))
        original = bytes(wav)
        with mock.patch.object(ui, "save_multitrack_export_from_session", return_value=saved) as save, \
                mock.patch.object(ui, "send_export_to_upload_analysis", return_value=(True, "")), \
                mock.patch("media_multitrack_export_catalog.replace_upload_analysis_with_multitrack_export",
                           return_value=(True, "")), \
                mock.patch("media_multitrack_export_catalog.build_multitrack_export_fields",
                           return_value={"export_name": "x"}):
            ok, _ = ui.send_finished_mix_to_coaching(None, ss, wav, song_title="Blue Bossa", track_items=items,
                                                     include_backing=True, backing_volume=0.5)
        self.assertTrue(ok)
        self.assertEqual(wav, original, "the finished mix bytes are never changed")
        self.assertEqual(save.call_args.args[1], original, "the same finished mix is saved and sent")
        return ss, flute

    def test_manifest_holds_slot_instrument_fingerprint_placement_gain(self):
        ss, flute = self._send()
        man = ss[sm.MT_STEM_MANIFEST_KEY]
        self.assertEqual(man["export_id"], "exp-1")
        self.assertTrue(man["include_backing"])
        row = man["layers"][0]
        self.assertEqual(row["slot"], "Sax / winds")
        self.assertEqual(row["instrument"], "Flute")
        self.assertEqual(row["fingerprint"], sm.audio_fingerprint(flute))
        self.assertAlmostEqual(row["placement_sec"], 0.25)
        self.assertAlmostEqual(row["gain"], 0.8)
        self.assertEqual(row["monitor_count"], 2)
        self.assertTrue(row["in_mix"])
        muted = man["layers"][1]
        self.assertFalse(muted["in_mix"])
        self.assertEqual(muted["excluded_reason"], "muted")
        for layer in man["layers"]:
            self.assertNotIn("audio_bytes", layer, "the manifest never copies audio")

    def test_fingerprint_matches_the_mixer_rule(self):
        from multitrack_mixer import fingerprint

        data = notes([69, 71])
        self.assertEqual(sm.audio_fingerprint(data), fingerprint(data))

    def test_unsaved_send_still_writes_a_manifest_for_its_session_id(self):
        ss, _ = self._send(saved=(False, "", "audio_not_stored"))
        self.assertTrue(ss[sm.MT_STEM_MANIFEST_KEY]["export_id"].startswith("unsaved-"))

    def test_instrument_comes_from_the_layer_chart_pick(self):
        ss = {"mt_layer_instrument_Extra layer": "Drums"}
        items = [{"slot": "Extra layer", "name": "Drums", "audio_bytes": b"x", "volume": 1.0}]
        man = sm.build_stem_manifest(items, ss, export_id="e")
        self.assertEqual(man["layers"][0]["instrument"], "Drums")

    def test_solo_keeps_only_soloed_layers_in_the_mix(self):
        flags = sm.in_mix_flags([{"solo": True}, {"solo": False}, {"mute": True, "solo": True}])
        self.assertEqual(flags, [(True, ""), (False, "not soloed"), (False, "muted")])


# --------------------------------------------------------------------------- drums: rhythm only
class DrumsAreCoachedOnRhythmOnly(unittest.TestCase):
    def _coach(self, intervals):
        sig = signal(drums(intervals), instrument="Drums")
        return sa.drum_coaching(sig, bpm=120, meter="4/4", focuses=["Rhythm", "Melody"])

    def test_steady_drums_hold_steady(self):
        out = self._coach(STEADY)
        text = " ".join(out["findings"]).lower()
        self.assertIn("holds steady", text)
        self.assertNotIn("speed up", text)
        self.assertNotIn("slow down", text)
        self.assertIn("tightly on the beat", text)

    def test_drifting_drums_speed_up(self):
        out = self._coach(DRIFTING)
        text = " ".join(out["findings"]).lower()
        self.assertIn("speed up", text)
        self.assertGreater(out["measures"]["drift_pct"], 4.0)

    def test_drums_never_get_pitch(self):
        for intervals in (STEADY, DRIFTING):
            out = self._coach(intervals)
            self.assertNotIn("pitch", out["scores"])
            for line in out["findings"]:
                for word in PITCH_WORDS:
                    # whole words: "accents" is not "cents"
                    self.assertIsNone(re.search(rf"\b{word}", line.lower()), line)
            melody = [n for n in out["focus_notes"] if n["focus"] == "Melody"][0]
            self.assertIn("not judged from a drum recording", melody["note"])


# --------------------------------------------------------------------------- the whole band, end to end
@unittest.skipUnless(HAS_LIBROSA, "librosa needed for the per-instrument recording analysis")
class EachInstrumentFollowsItsOwnRecording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from recording_analysis import analyze_recording

        cls.calls: list[str] = []

        def counting(audio, filename, ctx):
            cls.calls.append(ctx["instrument"])
            assert ctx["recording_type"] == "Multitrack layer"
            assert ctx["instruments"] == [ctx["instrument"]]
            return analyze_recording(audio, filename, ctx)

        cls.items = [
            item("Extra layer", "Drums", "Drums", drums(STEADY), timing={"monitor_count": 1}),
            item("Sax / winds", "Flute", "Flute", notes(FLUTE_LINE)),
            item("Vocals", "Flute 2", "Flute", notes(FLUTE_LINE, cents=30.0, amp=0.28)),
            item("Guitar", "Tenor", "Tenor saxophone (Bb)", notes(TENOR_LINE)),
            item("Piano / Keys", "Piano", "Piano", notes([60, 64, 67]), mute=True),
            item("Bass", "Bass", "Bass", notes([40, 43]), volume=0.9),
        ]
        cls.ss = session_for(cls.items, changed=("Bass",))
        cls.out = sa.analyze_session_stems(cls.ss, CTX, export_id="exp-1", analyze_fn=counting)
        cls.by_name = {e["name"]: e for e in cls.out["instruments"]}

    def test_available_and_plain_data(self):
        import json

        self.assertTrue(self.out["available"])
        json.dumps(self.out)  # stored with the result: no arrays, no audio

    def test_sharp_only_on_the_sharp_flute(self):
        in_tune = " ".join(self.by_name["Flute"]["findings"]).lower()
        sharp = " ".join(self.by_name["Flute 2"]["findings"]).lower()
        self.assertIn("sharp", sharp)
        self.assertNotIn("sharp", in_tune)
        self.assertIn("centred", in_tune)
        self.assertNotIn("sharp", " ".join(self.by_name["Tenor"]["findings"]).lower())

    def test_drift_never_appears_on_the_melodic_parts(self):
        for name in ("Flute", "Flute 2", "Tenor"):
            text = " ".join(self.by_name[name]["findings"]).lower()
            self.assertNotIn("speed up", text)
            self.assertNotIn("slow down", text)

    def test_each_instrument_uses_its_own_focus(self):
        self.assertEqual([n["focus"] for n in self.by_name["Flute"]["focus_notes"]], ["Tone"])
        self.assertEqual([n["focus"] for n in self.by_name["Tenor"]["focus_notes"]], ["Articulation"])
        self.assertEqual([n["focus"] for n in self.by_name["Drums"]["focus_notes"]], ["Rhythm", "Melody"])

    def test_drums_have_no_pitch_score_or_finding(self):
        drums_entry = self.by_name["Drums"]
        self.assertEqual(drums_entry["kind"], "drums")
        self.assertNotIn("pitch", drums_entry["scores"])
        for line in drums_entry["findings"]:
            for word in PITCH_WORDS:
                self.assertIsNone(re.search(rf"\b{word}", line.lower()), line)   # "accents" is not "cents"
        self.assertNotIn("Drums", self.calls, "drums never go through the pitched analysis")

    def test_muted_layer_is_left_out(self):
        piano = self.by_name["Piano"]
        self.assertEqual(piano["status"], "excluded")
        self.assertIn("Not in your finished mix (muted)", piano["note"])
        self.assertNotIn("Piano", self.calls)

    def test_changed_take_falls_back_for_that_instrument_only(self):
        bass = self.by_name["Bass"]
        self.assertEqual(bass["status"], "unavailable")
        self.assertEqual(bass["note"], sm.LAYER_UNAVAILABLE_LINE)
        self.assertEqual(sorted(self.calls), sorted(["Flute", "Flute", "Tenor saxophone (Bb)"]))

    def test_never_claims_perfect_isolation(self):
        for name in ("Drums", "Flute", "Flute 2", "Tenor"):
            self.assertTrue(self.by_name[name]["bleed_note"])
        self.assertIn("1 other part played through the speakers", self.by_name["Drums"]["bleed_note"])

    def test_pitch_score_only_for_lead_instruments(self):
        self.assertIn("pitch", self.by_name["Flute"]["scores"])
        self.assertNotIn("pitch", self.by_name["Drums"]["scores"])

    def test_the_band_together_is_said_once(self):
        ens = self.out["ensemble"]
        self.assertTrue(ens["findings"])
        self.assertEqual(ens["shared_pulse"]["reference"], "the drums")
        self.assertIn("Flute locks in with the drums.", ens["findings"])
        self.assertNotIn("Piano", " ".join(ens["findings"]), "a muted part is not part of the band measures")


# --------------------------------------------------------------------------- ensemble measures
class EnsembleMeasuresFollowTheConstruction(unittest.TestCase):
    def test_playing_at_the_same_time(self):
        a = signal(notes(FLUTE_LINE[:8]), "Flute")
        b = signal(notes(TENOR_LINE[:8]), "Tenor saxophone (Bb)", name="Tenor")
        out = se.space([a, b])
        self.assertGreaterEqual(out["pairs"][0]["overlap"], 0.6)
        self.assertIn("play at the same time", out["findings"][0])

    def test_taking_turns(self):
        f_starts = [0.2 + i * 0.5 for i in range(4)] + [4.2 + i * 0.5 for i in range(4)]
        t_starts = [2.2 + i * 0.5 for i in range(4)] + [6.2 + i * 0.5 for i in range(4)]
        a = signal(notes(FLUTE_LINE[:8], starts=f_starts, total=9.0), "Flute")
        b = signal(notes(TENOR_LINE[:8], starts=t_starts, total=9.0), "Tenor saxophone (Bb)", name="Tenor")
        out = se.space([a, b])
        self.assertLessEqual(out["pairs"][0]["overlap"], 0.3)
        self.assertIn("take turns", out["findings"][0])

    def test_balance_at_the_mixer_gains(self):
        a = signal(notes(FLUTE_LINE), "Flute", gain=1.0)
        b = signal(notes(TENOR_LINE), "Tenor saxophone (Bb)", name="Tenor", gain=0.08)
        out = se.balance([a, b])
        text = " ".join(out["findings"])
        self.assertIn("Flute is much louder", text)
        self.assertIn("Tenor is hard to hear", text)
        even = se.balance([signal(notes(FLUTE_LINE), "Flute"), signal(notes(TENOR_LINE), "Tenor saxophone (Bb)",
                                                                         name="Tenor")])
        self.assertIn("similar levels", " ".join(even["findings"]))

    def test_placement_moves_a_part_on_the_song_timeline(self):
        sig = signal(drums(STEADY), "Drums", placement=-0.2)
        self.assertAlmostEqual(float(sig["song_onsets"][0]), float(sig["onsets"][0]) - 0.2, places=6)

    def test_drums_are_not_a_lead_part(self):
        self.assertEqual(se.instrument_kind("Drums"), "drums")
        self.assertEqual(se.instrument_kind("Flute"), "lead")
        self.assertEqual(se.instrument_kind("Tenor saxophone (Bb)"), "lead")
        self.assertEqual(se.instrument_kind("Piano"), "chordal")
        self.assertEqual(se.instrument_kind("Bass"), "bass")


# --------------------------------------------------------------------------- honest fallbacks
class FallBackHonestly(unittest.TestCase):
    def test_no_session_stems_is_one_line(self):
        out = sa.analyze_session_stems({"_analysis_export_handoff_id": "exp-1"}, CTX, export_id="exp-1")
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], sm.REASON_NOT_LOADED)
        from multitrack_stem_report_ui import render_stem_sections_html

        html = render_stem_sections_html(out)
        self.assertEqual(html.count("finished mix only"), 1)
        self.assertNotIn(sa.SECTION_INDIVIDUAL_TITLE, html)
        self.assertNotIn(sa.SECTION_BAND_TITLE, html)

    def test_app_restart_with_manifest_but_no_bytes(self):
        ss = session_for([item("Extra layer", "Drums", "Drums", drums(STEADY))])
        ss["mt_tracks"] = {}
        out = sa.analyze_session_stems(ss, CTX, export_id="exp-1")
        self.assertEqual(out["reason"], sm.REASON_NOT_LOADED)

    def test_another_mix_is_not_linked(self):
        ss = session_for([item("Extra layer", "Drums", "Drums", drums(STEADY))], export_id="exp-1")
        out = sa.analyze_session_stems(ss, CTX, export_id="exp-OTHER")
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], sm.REASON_OTHER_MIX)

    def test_reopened_project_brings_its_stems_back(self):
        audio = drums(STEADY)
        ss = session_for([item("Extra layer", "Drums", "Drums", audio)])
        ss["mt_tracks"] = {}
        self.assertFalse(sa.analyze_session_stems(ss, CTX, export_id="exp-1")["available"])
        ss["mt_tracks"] = {"Extra layer": bytes(audio)}  # project reopened: same take back in the session
        self.assertTrue(sa.analyze_session_stems(ss, CTX, export_id="exp-1")["available"])

    def test_attach_leaves_the_mix_result_and_audio_unchanged(self):
        audio = drums(STEADY)
        ss = session_for([item("Extra layer", "Drums", "Drums", audio)])
        ss["last_analysis_audio"] = b"RIFFmix-bytes"
        mix_result = {"ok": True, "scores": {"timing": 70}, "coach_summary": "mix", "tempo": 120.0}
        before = dict(mix_result)
        out = sa.attach_stem_analysis(mix_result, ss, CTX, analyze_fn=lambda *a: {"ok": False})
        self.assertEqual(mix_result, before)
        self.assertEqual({k: v for k, v in out.items() if k != "stem_analysis"}, before)
        self.assertEqual(ss["last_analysis_audio"], b"RIFFmix-bytes")
        self.assertEqual(ss["mt_tracks"]["Extra layer"], audio)
        self.assertTrue(out["stem_analysis"]["available"])

    def test_attach_never_raises(self):
        out = sa.attach_stem_analysis({"ok": True}, None, {})  # type: ignore[arg-type]
        self.assertFalse(out["stem_analysis"]["available"])


# --------------------------------------------------------------------------- the dashboard
class DashboardSections(unittest.TestCase):
    STEM = {
        "available": True,
        "include_backing": False,
        "instruments": [
            {"name": "Flute", "instrument": "Flute", "status": "analysed", "findings": ["Your notes sit sharp <b>"],
             "scores": {"pitch": 61}, "measures": {"tuning_offset_cents": 30.0}, "bleed_note": "May contain bleed.",
             "focus_notes": [{"focus": "Tone", "note": "Steady tone.", "drill": "Long tones."}], "tip": ""},
            {"name": "Bass", "instrument": "Bass", "status": "unavailable", "note": sm.LAYER_UNAVAILABLE_LINE},
            {"name": "Piano", "instrument": "Piano", "status": "excluded",
             "note": "Not in your finished mix (muted), so it was not analysed."},
        ],
        "ensemble": {"findings": ["Flute locks in with the drums."]},
    }

    def test_both_sections_render_in_the_dashboard(self):
        from recording_analysis_ui import render_analysis_dashboard

        html = render_analysis_dashboard({"ok": True, "scores": {}, "categories": {}, "coach_summary": "Mix.",
                                          "stem_analysis": self.STEM})
        self.assertIn("Individual instruments (from your separate recordings)", html)
        self.assertIn("The band together (finished mix)", html)
        self.assertIn("Flute locks in with the drums.", html)
        self.assertIn(sm.LAYER_UNAVAILABLE_LINE.replace("'", "&#x27;"), html)
        self.assertIn("Not in your finished mix (muted)", html)
        self.assertIn("&lt;b&gt;", html, "findings are escaped")
        self.assertIn("your finished mix has no backing track", html)
        self.assertLess(html.index("Individual instruments"), html.index("The band together"))

    def test_unavailable_is_one_line_and_no_block_renders_nothing(self):
        from recording_analysis_ui import render_analysis_dashboard

        html = render_analysis_dashboard({"ok": True, "scores": {}, "categories": {},
                                          "stem_analysis": {"available": False, "reason": sm.REASON_NOT_LOADED}})
        self.assertNotIn("Individual instruments (from your separate recordings)", html)
        self.assertEqual(html.count("finished mix only"), 1)
        plain = render_analysis_dashboard({"ok": True, "scores": {}, "categories": {}})
        self.assertNotIn("separate recordings", plain)

    def test_source_wiring(self):
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        btn = app.index('key="analysis_mt_btn"')
        region = app[btn:btn + 9000]
        self.assertIn("attach_stem_analysis(mt_result, st.session_state, ctx)", region)
        self.assertIn("if _mt_use_handoff and", region, "only a mix sent from Multitrack gets stems")
        self.assertLess(region.index("attach_stem_analysis"), region.index("_finalize_upload_analysis_result"))
        ui = (ROOT / "recording_analysis_ui.py").read_text(encoding="utf-8")
        self.assertIn("render_stem_sections_html", ui)
        export_ui = (ROOT / "multitrack_export_ui.py").read_text(encoding="utf-8")
        self.assertIn("write_send_manifest", export_ui)


# --------------------------------------------------------------------------- no network, no paid AI
class NoNetworkOrPaidAI(unittest.TestCase):
    FORBIDDEN_ROOTS = {"anthropic", "openai", "requests", "httpx", "urllib", "urllib3", "aiohttp", "socket",
                       "http", "supabase", "media_storage", "media_persistence", "boto3", "google"}
    FORBIDDEN_WORDS = ("anthropic", "openai", "claude", "supabase", "llm")

    def test_new_modules_import_nothing_that_leaves_the_machine(self):
        for name in ("multitrack_stem_manifest.py", "multitrack_stem_ensemble.py", "multitrack_stem_analysis.py",
                     "multitrack_stem_report_ui.py"):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                mods: list[str] = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    mods = [node.module or ""]
                for mod in mods:
                    root = mod.split(".")[0].lower()
                    self.assertNotIn(root, self.FORBIDDEN_ROOTS, f"{name} imports {mod}")
                    for word in self.FORBIDDEN_WORDS:
                        self.assertNotIn(word, mod.lower(), f"{name} imports {mod}")


if __name__ == "__main__":
    unittest.main()


class MixSummaryPointsToTheStemsTests(unittest.TestCase):
    def test_no_isolated_stems_sentence_is_replaced_when_stems_were_analysed(self):
        import multitrack_stem_analysis as msa

        res = {"ok": True, "coach_summary": "Input: one mixed ensemble file — ensemble-first analysis with limited "
                                            "per-instrument attribution (no isolated stems)."}
        orig = msa.analyze_session_stems
        try:
            msa.analyze_session_stems = lambda *a, **k: {"available": True, "instruments": [], "ensemble": {}}
            out = msa.attach_stem_analysis(res, {}, {})
        finally:
            msa.analyze_session_stems = orig
        self.assertNotIn("(no isolated stems)", out["coach_summary"])
        self.assertIn("Individual instruments", out["coach_summary"])
        self.assertIn("(no isolated stems)", res["coach_summary"])     # the mix result itself is untouched
