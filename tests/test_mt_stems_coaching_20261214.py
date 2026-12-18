"""Package 4 (2026-12-14): coaching each instrument from its own separate Multitrack recording.

Synthetic stems only (numpy -> PCM WAV bytes) with known properties:

* steady, swung and busy drums vs drums that speed up, run fast or have no clear beat;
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
import multitrack_stem_coaching as sc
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
STEADY = [0.5] * 60
DRIFTING = list(np.linspace(0.5, 0.45, 60))          # about 10 % faster by the end
SWING = [2 / 6, 1 / 6] * 60                          # long-short eighths at 120 BPM
BUSY = ([0.5] * 4 + [0.25] * 8 + [0.125] * 16) * 8    # quarters, eighths and sixteenths in turn


def steady_line(line, n=48, **kw):
    """A melodic line in quarter notes at 120 BPM, with a rest at the end of every second bar."""
    starts = [0.5 * i for i in range(n) if i % 8 != 7]
    return notes([line[i % len(line)] for i in range(len(starts))], starts=starts, **kw)


def item(slot, name, instrument, audio, *, volume=1.0, mute=False, solo=False, delay=0.0, timing=None):
    return {"slot": slot, "name": name, "instrument": instrument, "audio_bytes": audio, "filename": f"{slot}.wav",
            "volume": volume, "mute": mute, "solo": solo, "delay": delay, "timing": timing or {}}


def drum_report(intervals, *, level="Intermediate", focuses=("Rhythm",), bpm=120):
    sig = signal(drums(intervals), instrument="Drums")
    return sc.coach_signal(sig, level=level, bpm=bpm, meter="4/4", focuses=list(focuses))


def all_text(entry):
    """Everything the musician reads about one instrument."""
    rows = list(entry.get("well") or []) + [f"{i['what']} {i['how']}" for i in entry.get("improve") or []]
    return " ".join(rows + [f"{n['note']} {n['drill']}" for n in entry.get("focus_notes") or []]).lower()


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
    def test_good_time_is_recognised_whatever_the_pattern(self):
        for name, pattern in (("steady", STEADY), ("swing", SWING), ("quarters, eighths, sixteenths", BUSY)):
            out = drum_report(pattern)
            self.assertIn("steady", all_text(out), name)
            for word in ("speed up", "slow down", "picks up", "drops", "early or late", "uneven"):
                self.assertNotIn(word, all_text(out), name)

    def test_drums_that_speed_up_are_told_where(self):
        out = drum_report(DRIFTING)
        self.assertIn("picks up", all_text(out))
        self.assertRegex(all_text(out), r"from about \d:\d\d")

    def test_drums_faster_than_the_recording(self):
        # 3 % off, perfectly even: a faster player or a project set a little slow. The report does not claim to know.
        out = drum_report([0.5 / 1.03] * 100)
        self.assertNotIn("ahead of the recording's tempo", all_text(out))
        self.assertTrue(any("tempo is close to the project's but not on it" in x for x in out["not_judged"]), out["not_judged"])

    def test_hits_all_over_the_place(self):
        rng = np.random.default_rng(5)
        out = drum_report(list(rng.uniform(0.12, 0.6, 140)))
        self.assertIn("do not settle on one clear beat", all_text(out))

    def test_a_short_take_is_not_judged(self):
        out = drum_report([0.5] * 8)
        self.assertEqual(out["improve"], [])
        self.assertTrue(any("too few clear hits" in x for x in out["not_judged"]))

    def test_drums_never_get_pitch(self):
        for intervals in (STEADY, DRIFTING):
            out = drum_report(intervals, focuses=("Rhythm", "Melody"))
            for line in out["findings"]:
                for word in PITCH_WORDS:
                    self.assertIsNone(re.search(rf"\b{word}", line.lower()), line)   # "accents" is not "cents"
            melody = [n for n in out["focus_notes"] if n["focus"] == "Melody"][0]
            self.assertIn("not judged from a drum recording", melody["note"])


class ARecordingAtAnotherTempoIsNotCompared(unittest.TestCase):
    """2026-12-17: a 130 BPM take in a 160 BPM project was told it ran "slightly ahead"."""

    @staticmethod
    def _onsets(bpm, beats=96, swing=True, seed=3):
        rng = np.random.default_rng(seed)
        out = [b + o for b in range(beats) for o in ((0.0, 2 / 3) if swing and b % 2 else (0.0,) if swing else (0.0, 0.5))]
        return np.asarray(out) * 60.0 / bpm + rng.normal(0, .007, len(out)) + .2

    def test_it_is_recognised_and_never_judged(self):
        from multitrack_time_feel import time_feel, time_verdict

        for swing in (True, False):
            for played, project in ((130, 160), (120, 100), (100, 111), (140, 120)):
                with self.subTest(played=played, project=project, swing=swing):
                    feel = time_feel(self._onsets(played, swing=swing), project)
                    self.assertTrue(feel.other_tempo)
                    self.assertEqual(time_verdict(feel), "unclear")

    def test_in_tempo_and_slightly_off_is_still_judged(self):
        from multitrack_time_feel import time_feel, time_verdict

        for swing in (True, False):
            self.assertEqual(time_verdict(time_feel(self._onsets(160, swing=swing), 160)), "steady")
            # 3 % off cannot be told from a slightly different tempo setting: said as unsure, never as a fault
            self.assertEqual(time_verdict(time_feel(self._onsets(165, swing=swing), 160)), "tempo_unsure")
            self.assertEqual(time_verdict(time_feel(self._onsets(150, swing=swing), 160)), "tempo_unsure")

    def test_the_report_says_it_once_and_blames_nobody(self):
        state = {}
        take = drums([60 / 130] * 90)
        items = [{"slot": "Extra layer", "name": "Drums", "instrument": "Drums", "audio_bytes": take, "filename": "d.wav",
                  "volume": 1.0, "timing": {}}]
        state["mt_tracks"] = {"Extra layer": take}
        sm.record_stem_manifest(state, sm.build_stem_manifest(items, state, export_id="e", mix_wav=b"x", bpm=160, meter="4/4"))
        out = sa.analyze_session_stems(state, {"level": "Intermediate", "instruments": ["Drums"]}, export_id="e")
        self.assertEqual(out["other_tempo"], ["Drums"])
        said = " ".join(out["ensemble"]["findings"])
        self.assertIn("not follow the project's tempo (160 BPM)", said)
        text = " ".join(out["instruments"][0]["findings"]).lower()
        for word in ("ahead", "behind", "steady beat", "clear beat", "bar "):
            self.assertNotIn(word, text)


class ATempoThatCannotBeToldApartIsSaidHonestly(unittest.TestCase):
    """2026-12-17 (owner): when a tempo mismatch cannot be told from rushing or dragging, say so."""

    def test_a_real_slowing_down_is_still_a_fault(self):
        from multitrack_time_feel import time_feel, time_verdict

        on = ARecordingAtAnotherTempoIsNotCompared._onsets(160, beats=120, swing=False)
        slow = on + .12 * on ** 2 / (2 * on[-1])
        self.assertEqual(time_verdict(time_feel(slow, 160)), "slows_down")

    def test_in_tempo_is_not_unsure(self):
        from multitrack_time_feel import time_feel

        for swing in (True, False):
            self.assertLessEqual(time_feel(ARecordingAtAnotherTempoIsNotCompared._onsets(160, swing=swing), 160).peak_off, .02)

    def test_the_report_says_it_cannot_tell_and_blames_nobody(self):
        state = {}
        take = drums([60 / 154] * 90)
        items = [{"slot": "Extra layer", "name": "Drums", "instrument": "Drums", "audio_bytes": take, "filename": "d.wav",
                  "volume": 1.0, "timing": {}}]
        state["mt_tracks"] = {"Extra layer": take}
        sm.record_stem_manifest(state, sm.build_stem_manifest(items, state, export_id="e", mix_wav=b"x", bpm=160, meter="4/4"))
        for level in ("Beginner", "Intermediate", "Advanced"):
            out = sa.analyze_session_stems(state, {"level": level, "instruments": ["Drums"]}, export_id="e")
            self.assertEqual(out["tempo_unsure"], ["Drums"], level)
            self.assertEqual(out["other_tempo"], [], level)
            said = " ".join(out["ensemble"]["findings"])
            self.assertIn("160 BPM", said)
            self.assertRegex(said, r"not judged|no rush or drag is claimed")
            text = " ".join(out["instruments"][0]["findings"]).lower()
            for word in ("ahead", "behind", "faster", "slower", "bar "):
                self.assertNotIn(word, text, level)


class LevelsChangeTheMusicNotTheEnglish(unittest.TestCase):
    CHORD = re.compile(r"\b[A-G](?:b|#|♭|♯)?(?:maj|min|m|dim|sus)?[679]\b|ii.v|enclosure|chromatic|guide tone|altered", re.I)

    def test_beginner_reads_little_and_no_theory(self):
        from multitrack_focus_ideas import _BEGINNER_IDEAS, focus_exercise

        for inst, focus in (("Tenor saxophone (Bb)", "Bebop Phrasing"), ("Flute", "Tone"), ("Piano", "Reharmonization"),
                            ("Guitar", "Voice Leading"), ("Voice", "Vibrato"), ("Drums", "Fills"), ("Bass", "Walking Bass")):
            what, how = focus_exercise(inst, focus, "Beginner", bpm=130)
            self.assertTrue(what and how)
            self.assertIsNone(self.CHORD.search(what + " " + how), (focus, what, how))
        for what, how in _BEGINNER_IDEAS.values():
            self.assertLess(max(len(x.split()) for x in re.split(r"[.?!:]", what + " " + how)), 19, (what, how))
        out = drum_report(DRIFTING, level="Beginner")
        self.assertLessEqual(len(out["well"]) + len(out["improve"]) + len(out["focus_notes"]), 3)

    def test_a_chosen_focus_is_introduced_not_replaced(self):
        from multitrack_focus_ideas import focus_exercise

        what, how = focus_exercise("Tenor saxophone (Bb)", "Bebop Phrasing", "Beginner", bpm=130)
        self.assertIn("Bebop", what)
        self.assertIn("leave a little space", how)

    def test_every_focus_has_three_different_levels(self):
        from multitrack_focus_ideas import focus_exercise
        from practice_setup_controls import FOCUS_OPTIONS_BY_INSTRUMENT

        for inst, options in FOCUS_OPTIONS_BY_INSTRUMENT.items():
            for focus in options:
                texts = {focus_exercise(inst, focus, lv, bpm=120)[1] for lv in ("Beginner", "Intermediate", "Advanced")}
                self.assertEqual(len(texts), 3, (inst, focus, texts))


class InstrumentsAreHeardWhereTheySound(unittest.TestCase):
    def test_transposing_instruments_use_their_sounding_range(self):
        from instrument_pitch_range import sounding_pitch_range

        for inst, low in (("Tenor saxophone (Bb)", 44), ("Baritone saxophone (Eb)", 36), ("Alto saxophone (Eb)", 49),
                          ("Soprano saxophone (Bb)", 56), ("Bb Clarinet", 50), ("Bb Trumpet", 52), ("Trombone", 40)):
            lo, hi, specific = sounding_pitch_range(inst)
            self.assertEqual((lo, specific), (low, True), inst)
            self.assertGreaterEqual(hi - lo, 30, inst)
        self.assertEqual(sounding_pitch_range("Flute")[0], 60)

    @unittest.skipUnless(HAS_LIBROSA, "librosa needed")
    def test_low_tenor_notes_are_heard(self):
        sig = signal(steady_line([46, 48, 50, 51, 53, 51, 50, 48]), "Tenor saxophone (Bb)")
        self.assertGreaterEqual(len(sig["notes"]), 36)
        self.assertEqual(sig["tuning"]["pitch_evidence"], "high")


class RestsShapeAndFeelAreNotMistakes(unittest.TestCase):
    def _lead(self, sig, level="Intermediate"):
        """Every finding about the line itself, before the report keeps only the most useful ones."""
        rows, _ = sc.lead_rows(sig, level=level)
        return {"well": [r["what"] for r in rows if r["good"]],
                "improve": [{"what": r["what"], "how": r["how"]} for r in rows if not r["good"]]}

    def _sig(self, levels, *, dur=0.4, gap=0.1, rest_every=8):
        t, rows = 0.0, []
        for i, lv in enumerate(levels):
            rows.append({"t": t, "dur": dur, "midi": 60.0 + i % 5, "cents": 0.0, "wobble": 8.0, "level_db": float(lv)})
            t += dur + gap + (0.5 if rest_every and i % rest_every == rest_every - 1 else 0.0)
        on = np.asarray([r["t"] for r in rows])
        return {"kind": "lead", "instrument": "Flute", "name": "Flute", "notes": rows, "tuning": {}, "onsets": on,
                "song_onsets": on, "placement_sec": 0.0, "env": np.ones(10)}

    def test_rests_are_phrasing(self):
        self.assertIn("space between", all_text(self._lead(self._sig([-20] * 40))))

    def test_a_crescendo_is_shape_not_unevenness(self):
        out = self._lead(self._sig(np.linspace(-32, -14, 48)), "Advanced")
        self.assertIn("volume follows the phrases", all_text(out))
        self.assertNotIn("jump out", all_text(out))

    def test_notes_that_jump_out_are_found(self):
        rng = np.random.default_rng(2)
        out = self._lead(self._sig(-22 + rng.choice([-11, 0, 11], 60)))
        self.assertIn("jump out", all_text(out))
        self.assertRegex(all_text(out), r"at \d:\d\d")

    def test_no_place_to_breathe_only_for_wind_and_voice(self):
        sig = self._sig([-20] * 60, rest_every=0, gap=0.05)
        self.assertIn("without a rest", all_text(self._lead(sig)))
        violin = dict(self._sig([-20] * 60, rest_every=0, gap=0.05), instrument="Violin")
        self.assertNotIn("without a rest", all_text(self._lead(violin)))


# --------------------------------------------------------------------------- the whole band, end to end
@unittest.skipUnless(HAS_LIBROSA, "librosa needed for the per-instrument recording analysis")
class EachInstrumentFollowsItsOwnRecording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heard: list[tuple[str, bool]] = []
        original = sa.stem_signal

        def counting(layer, **kw):
            sig = original(layer, **kw)
            cls.heard.append((layer["instrument"], bool(sig["notes"])))
            return sig

        cls.items = [
            item("Extra layer", "Drums", "Drums", drums(STEADY, start=0.0), timing={"monitor_count": 1}),
            item("Sax / winds", "Flute", "Flute", steady_line(FLUTE_LINE)),
            item("Vocals", "Flute 2", "Flute", steady_line(FLUTE_LINE, cents=30.0, amp=0.28)),
            item("Guitar", "Tenor", "Tenor saxophone (Bb)", steady_line(TENOR_LINE)),
            item("Other", "Guitar", "Guitar", steady_line(TENOR_LINE)),
            item("Piano / Keys", "Piano", "Piano", notes([60, 64, 67]), mute=True),
            item("Bass", "Bass", "Bass", notes([40, 43]), volume=0.9),
        ]
        cls.ss = session_for(cls.items, changed=("Bass",))
        cls.steps: list[tuple[float, str]] = []
        with mock.patch.object(sa, "stem_signal", counting):
            cls.out = sa.analyze_session_stems(cls.ss, CTX, export_id="exp-1",
                                               progress=lambda d, t: cls.steps.append((d, t)))
            cls.first = list(cls.heard)
            cls.again = sa.analyze_session_stems(cls.ss, dict(CTX, level="Beginner"), export_id="exp-1")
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
        self.assertIn("in tune", in_tune)
        self.assertNotIn("sharp", " ".join(self.by_name["Tenor"]["findings"]).lower())

    def test_steady_parts_are_not_told_to_fix_their_time(self):
        for name in ("Drums", "Flute", "Flute 2", "Tenor", "Guitar"):
            text = all_text(self.by_name[name])
            for word in ("picks up", "drops", "early or late", "ahead of the recording", "behind the recording"):
                self.assertNotIn(word, text, name)

    def test_the_same_recordings_are_not_listened_to_again(self):
        self.assertEqual(self.heard, self.first, "a new level or focus reuses the measurements")
        self.assertTrue(self.again["available"])
        self.assertEqual(self.again["level"], "Beginner")

    def test_progress_names_each_instrument_then_the_band(self):
        texts = [t for _, t in self.steps]
        self.assertIn("Listening to Drums (1 of 5)…", texts)
        self.assertIn("Listening to Tenor (4 of 5)…", texts)
        self.assertEqual(texts[-1], "Listening to the band together…")
        self.assertEqual([d for d, _ in self.steps], sorted(d for d, _ in self.steps))

    def test_chords_never_go_through_the_one_note_pitch_tracker(self):
        self.assertIn(("Guitar", False), self.first)
        self.assertIn(("Drums", False), self.first)
        self.assertIn(("Flute", True), self.first)
        guitar = self.by_name["Guitar"]
        self.assertTrue(any("several notes sound at once" in x for x in guitar["not_judged"]))
        self.assertNotIn("tune", " ".join(guitar["findings"]).lower())

    def test_each_instrument_uses_its_own_focus(self):
        self.assertEqual([n["focus"] for n in self.by_name["Flute"]["focus_notes"]], ["Tone"])
        self.assertEqual([n["focus"] for n in self.by_name["Tenor"]["focus_notes"]], ["Articulation"])
        self.assertEqual([n["focus"] for n in self.by_name["Drums"]["focus_notes"]], ["Rhythm", "Melody"])

    def test_drums_have_no_pitch_score_or_finding(self):
        drums_entry = self.by_name["Drums"]
        self.assertEqual(drums_entry["kind"], "drums")
        self.assertNotIn("tuning_offset_cents", drums_entry["measures"])
        for line in drums_entry["findings"]:
            for word in PITCH_WORDS:
                self.assertIsNone(re.search(rf"\b{word}", line.lower()), line)   # "accents" is not "cents"

    def test_muted_layer_is_left_out(self):
        piano = self.by_name["Piano"]
        self.assertEqual(piano["status"], "excluded")
        self.assertIn("Not in your finished mix (muted)", piano["note"])
        self.assertNotIn("Piano", [i for i, _ in self.first])

    def test_changed_take_falls_back_for_that_instrument_only(self):
        bass = self.by_name["Bass"]
        self.assertEqual(bass["status"], "unavailable")
        self.assertEqual(bass["note"], sm.LAYER_UNAVAILABLE_LINE)
        self.assertNotIn("Bass", [i for i, _ in self.first])

    def test_the_microphone_note_is_short_and_only_where_it_applies(self):
        note = self.by_name["Drums"]["bleed_note"]
        self.assertIn("Other parts were playing", note)
        self.assertLess(len(note.split()), 20)
        self.assertEqual(self.by_name["Flute"]["bleed_note"], "", "recorded with nothing else playing")

    def test_the_band_together_is_said_once(self):
        ens = self.out["ensemble"]
        self.assertTrue(ens["findings"])
        self.assertEqual(ens["shared_pulse"]["reference"], "Drums")
        self.assertIn("held the same pulse", " ".join(ens["findings"]))
        self.assertNotIn("Piano", " ".join(ens["findings"]), "a muted part is not part of the band measures")


# --------------------------------------------------------------------------- ensemble measures
class EnsembleMeasuresFollowTheConstruction(unittest.TestCase):
    @staticmethod
    def _part(name, on, instrument="Flute", gain=1.0, level=-20.0):
        on = np.asarray(on, float)
        env = np.zeros(int((on.max() + 1.0) / se.HOP_SEC))
        for t in on:
            a = int(t / se.HOP_SEC)
            env[a:a + 30] = 0.2
        return {"name": name, "instrument": instrument, "kind": se.instrument_kind(instrument), "env": env, "onsets": on,
                "song_onsets": on, "notes": [], "tuning": {}, "placement_sec": 0.0, "gain": gain, "level_db": level,
                "duration": float(on.max() + 1)}

    def _text(self, rows):
        return " ".join(r["text"] for r in rows["findings"])

    def test_two_busy_lines_at_once_are_pointed_out(self):
        rng = np.random.default_rng(3)
        a = self._part("Flute", np.arange(0, 40, 0.25))
        b = self._part("Tenor", np.sort(rng.uniform(0, 40, 150)), "Tenor saxophone (Bb)")
        self.assertIn("both busy at the same moment", self._text(se.space([a, b])))

    def test_playing_in_harmony_is_not_clutter(self):
        a = self._part("Flute", np.arange(0, 40, 0.25))
        b = self._part("Tenor", np.arange(0, 40, 0.25) + 0.015, "Tenor saxophone (Bb)")
        out = self._text(se.space([a, b]))
        self.assertIn("same rhythm", out)
        self.assertNotIn("busy", out)

    def test_a_moving_line_over_long_notes_is_not_clutter(self):
        a = self._part("Flute", np.arange(0, 40, 0.25))
        b = self._part("Tenor", np.arange(0, 40, 2.0), "Tenor saxophone (Bb)")
        self.assertNotIn("busy", self._text(se.space([a, b])))

    def test_taking_turns(self):
        on = np.arange(0, 40, 0.25)
        a = self._part("Flute", on[(on % 8) < 4])
        b = self._part("Tenor", on[(on % 8) >= 4], "Tenor saxophone (Bb)")
        self.assertIn("take turns", self._text(se.space([a, b])))

    def test_balance_at_the_mixer_gains(self):
        flute = signal(steady_line(FLUTE_LINE), "Flute", gain=1.0)
        buried = signal(steady_line(TENOR_LINE), "Tenor saxophone (Bb)", name="Tenor", gain=0.08)
        text = self._text(se.balance([flute, buried]))
        self.assertIn("Flute is much louder", text)
        self.assertIn("Tenor is hard to hear", text)
        even = signal(steady_line(TENOR_LINE), "Tenor saxophone (Bb)", name="Tenor")
        self.assertIn("well balanced", self._text(se.balance([flute, even])))

    def test_a_lead_a_little_on_top_is_normal(self):
        a = self._part("Flute", np.arange(0, 20, 0.5), level=-14.0)
        b = self._part("Piano", np.arange(0, 20, 0.5), "Piano", level=-24.0)
        self.assertIn("well balanced", self._text(se.balance([a, b])))

    def test_one_player_leaving_the_drums_is_found_with_the_place(self):
        grid = np.arange(0, 100, 0.5)
        drifting = grid.copy()
        drifting[100:] = 50 + (grid[100:] - 50) / 1.06
        parts = [self._part("Drums", grid, "Drums"), self._part("Bass", drifting, "Bass")]
        out = se.shared_pulse(parts, bpm=120)
        self.assertRegex(self._text(out), r"Bass moves ahead of Drums from about 0:[45]\d")

    def test_behind_the_beat_is_a_feel(self):
        grid = np.arange(0, 60, 0.5)
        parts = [self._part("Drums", grid, "Drums"), self._part("Tenor", grid + 0.1, "Tenor saxophone (Bb)")]
        text = self._text(se.shared_pulse(parts, bpm=120))
        self.assertIn("a feel, not a mistake", text)
        self.assertIn("held the same pulse", text)

    def test_placement_moves_a_part_on_the_song_timeline(self):
        sig = signal(drums(STEADY), "Drums", placement=-0.2)
        self.assertAlmostEqual(float(sig["song_onsets"][0]), float(sig["onsets"][0]) - 0.2, places=6)

    def test_drums_are_not_a_lead_part(self):
        self.assertEqual(se.instrument_kind("Drums"), "drums")
        self.assertEqual(se.instrument_kind("Flute"), "lead")
        self.assertEqual(se.instrument_kind("Tenor saxophone (Bb)"), "lead")
        self.assertEqual(se.instrument_kind("Piano"), "chordal")
        self.assertEqual(se.instrument_kind("Bass"), "bass")


class TheFasterPitchTrackerGivesTheSameAnswer(unittest.TestCase):
    @unittest.skipUnless(HAS_LIBROSA, "librosa needed")
    def test_identical_to_librosa(self):
        import librosa

        import fast_pitch_track as fast

        rng = np.random.default_rng(1)
        t = np.arange(SR * 3) / SR
        tones = {
            "line": np.frombuffer(notes(FLUTE_LINE[:6])[44:], "<i2") / 32768.0,
            "glide": 0.3 * np.sin(2 * np.pi * np.cumsum(np.linspace(220, 1400, t.size)) / SR),
            "noise": 0.1 * rng.standard_normal(t.size),
            "tone and silence": np.concatenate([np.zeros(SR), 0.3 * np.sin(2 * np.pi * 440 * t[:SR]), np.zeros(SR)]),
        }
        kw = dict(fmin=float(librosa.midi_to_hz(58)), fmax=float(librosa.midi_to_hz(96)), sr=SR, frame_length=2048,
                  hop_length=512)
        decoder = fast._pyin_with_fast_decoder()      # the fast path itself, not the fallback
        for name, y in tones.items():
            for ours, theirs in zip(decoder(y, **kw), librosa.pyin(y, **kw)):
                np.testing.assert_array_equal(ours, theirs, err_msg=name)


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
        out = sa.attach_stem_analysis(mix_result, ss, CTX)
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
            {"name": "Flute", "instrument": "Flute", "status": "analysed", "well": ["Your time is steady."],
             "improve": [{"what": "Your notes sit sharp <b>", "how": "Check with a tuner."}],
             "measures": {"tuning_offset_cents": 30.0}, "bleed_note": "May contain bleed.", "not_judged": ["the time"],
             "focus_notes": [{"focus": "Tone", "note": "Steady tone.", "drill": "Long tones."}]},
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
        self.assertIn("average tuning +30 cents", html)
        self.assertLess(html.index("ra-stem-details"), html.index("average tuning"), "numbers stay behind Details")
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
        self.assertIn("attach_stem_analysis(mt_result,st.session_state,ctx", "".join(region.split()))
        self.assertIn("st.progress", region)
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
                     "multitrack_stem_report_ui.py", "multitrack_stem_coaching.py", "multitrack_stem_notes.py",
                     "multitrack_time_feel.py", "multitrack_focus_ideas.py", "fast_pitch_track.py"):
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
