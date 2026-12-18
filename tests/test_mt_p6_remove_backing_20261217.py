"""Owner 12-17: trash can per instrument; backing left out means left out; bleed is explained."""
import re
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SLOTS = ["Piano / Keys", "Sax / winds", "Extra layer"]


def _session():
    return {"mt_tracks": {}, "mt_added_slots": ["Piano / Keys", "Sax / winds"], "mt_active_slot": "Piano / Keys",
            "mt_name_Piano / Keys": "Piano", "mt_name_Sax / winds": "Clarinet",
            "mt_vol_Sax / winds": 0.8, "mt_mute_Sax / winds": True}


class RemoveInstrument(unittest.TestCase):
    def test_not_recorded_goes_at_once(self):
        from multitrack_remove_ui import ask_or_remove
        s = _session()
        ask_or_remove(s, "Piano / Keys", SLOTS)
        self.assertEqual(s["mt_added_slots"], ["Sax / winds"])
        self.assertNotIn("mt_name_Piano / Keys", s)

    def test_recorded_asks_first_then_removes_everything_of_it(self):
        from multitrack_remove_ui import ask_or_remove, confirm, cancel, is_pending
        s = _session()
        s["mt_tracks"] = {"Sax / winds": {"audio_bytes": b"x", "filename": "a.wav"}}
        ask_or_remove(s, "Sax / winds", SLOTS)
        self.assertTrue(is_pending(s, "Sax / winds"))
        self.assertIn("Sax / winds", s["mt_added_slots"])          # nothing happened yet
        cancel(s, "Sax / winds")
        self.assertFalse(is_pending(s, "Sax / winds"))
        self.assertIn("Sax / winds", s["mt_added_slots"])
        ask_or_remove(s, "Sax / winds", SLOTS)
        confirm(s, "Sax / winds", SLOTS)
        self.assertNotIn("Sax / winds", s["mt_added_slots"])
        self.assertFalse(s["mt_tracks"].get("Sax / winds"))
        for k in ("mt_vol_Sax / winds", "mt_mute_Sax / winds", "mt_name_Sax / winds"):
            self.assertNotIn(k, s)

    def test_removing_the_last_one_is_not_undone(self):
        from multitrack_instruments import ensure_first_instrument
        from multitrack_remove_ui import ask_or_remove
        s = _session()
        ask_or_remove(s, "Piano / Keys", SLOTS)
        ask_or_remove(s, "Sax / winds", SLOTS)
        ensure_first_instrument(s, SLOTS, "Piano")
        self.assertEqual(s["mt_added_slots"], [])

    def test_it_can_be_added_again(self):
        from multitrack_instruments import add_instrument
        from multitrack_remove_ui import ask_or_remove
        s = _session()
        ask_or_remove(s, "Sax / winds", SLOTS)
        slot = add_instrument(s, "Clarinet", SLOTS)
        self.assertIsNotNone(slot)
        self.assertIn(slot, s["mt_added_slots"])

    def test_trash_sits_beside_record_in_the_page(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(src.count("_mt_trash_button(_hd_t"), 2)   # on the open row and on the others


class BackingLeftOut(unittest.TestCase):
    def test_without_backing_the_mixer_is_given_no_backing(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertRegex(src, r"if _mt_mix_backing and not include_backing_in_mix:\s+_mt_mix_backing = None")

    def test_a_muted_backing_does_not_stretch_the_mix(self):
        js = (ROOT / "multitrack_mixer_component" / "index.html").read_text(encoding="utf-8")
        self.assertIn('if (targetGain("backing") > 0) maxEnd', js)


class Bleed(unittest.TestCase):
    def _backing(self):
        from backing_audio import backing_bytes_to_float
        ev = [{"chord": c, "beats": float(b)} for c, b in
              [("Cm7", 8), ("Fm7", 8), ("Dm7b5", 4), ("G7", 4), ("Cm7", 8), ("Ebm7", 4), ("Ab7", 4), ("Dbmaj7", 8)]]
        return np.asarray(backing_bytes_to_float(ev, bpm=135, style="Bossa Nova", level="intermediate",
                                                 time_signature="4/4"), dtype=np.float32)

    def test_clean_take_is_not_flagged_and_a_speaker_take_is(self):
        from multitrack_backing_bleed import backing_in_take
        y = self._backing(); sr = 44100
        t = np.arange(len(y)) / sr
        rng = np.random.default_rng(0); mel = np.zeros_like(y); pos = 0
        notes = [261.6, 311.1, 349.2, 392, 466.2, 523.3, 293.7, 415.3]
        while pos < len(y):
            d = int(rng.choice([0.25, 0.5, 0.75, 1.0]) * sr * 0.44); f = rng.choice(notes)
            s = slice(pos, min(len(y), pos + d)); tt = t[s]
            mel[s] += 0.3 * np.sin(2 * np.pi * f * tt) * np.hanning(len(tt)) ** 0.3; pos += d
        mel += 0.003 * rng.standard_normal(len(y)).astype(np.float32)
        self.assertFalse(backing_in_take(mel, y, sr)["likely"])
        bleed = mel + 0.5 * np.roll(y, int(0.25 * sr)) / np.abs(y).max()
        self.assertTrue(backing_in_take(bleed, y, sr)["likely"])


if __name__ == "__main__":
    unittest.main()
