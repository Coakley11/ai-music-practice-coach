"""The quick WAV reader returns exactly librosa's samples, without importing librosa."""
import io
import subprocess
import sys
import unittest
import wave
from pathlib import Path

import numpy as np

from quick_wav import load_wav_mono

ROOT = Path(__file__).resolve().parents[1]


def wav(y, rate, channels=1):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(channels); w.setsampwidth(2); w.setframerate(rate); w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


class QuickWavTests(unittest.TestCase):
    def test_identical_to_librosa(self):
        import tempfile

        import librosa

        rng = np.random.default_rng(1)
        for rate, channels, n in ((22050, 1, 22050 * 3 + 7), (44100, 1, 50001), (44100, 2, 30003), (48000, 2, 40001), (16000, 1, 12345), (8000, 1, 4001)):
            raw = wav(np.cumsum(rng.normal(0, .02, n * channels)) * .2, rate, channels)
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "a.wav"; p.write_bytes(raw)
                want, _ = librosa.load(str(p), sr=44100, mono=True)
            got = load_wav_mono(raw, 44100)
            self.assertEqual(got.dtype, want.dtype)
            self.assertTrue(np.array_equal(got, want), (rate, channels))

    def test_anything_else_is_left_to_librosa(self):
        for raw in (b"", b"ID3 not a wav", b"RIFFbroken", b"\x1aE\xdf\xa3webm"):
            self.assertIsNone(load_wav_mono(raw, 44100))

    def test_it_does_not_load_the_slow_library(self):
        code = ("import sys, io, wave; from quick_wav import load_wav_mono; b = io.BytesIO(); w = wave.open(b, 'wb'); w.setnchannels(1); "
                "w.setsampwidth(2); w.setframerate(22050); w.writeframes(bytes(44100)); w.close(); assert load_wav_mono(b.getvalue(), 44100).size == 44100; "
                "assert 'librosa' not in sys.modules and 'numba' not in sys.modules")
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True, timeout=60)

    def test_the_mix_reads_recordings_this_way_first(self):
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        body = app[app.index("def _load_audio_mono_bytes("):]
        self.assertLess(body.index("load_wav_mono("), body.index("librosa.load("))


if __name__ == "__main__":
    unittest.main()
