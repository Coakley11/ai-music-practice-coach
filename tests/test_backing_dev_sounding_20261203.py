"""Developer diagnostics for the user's phone re-test of the Ballad/BPM report (2026-12-03).

Developer mode must identify: the deployed build, the last rendered take (groove, BPM, meter, length) and the audio
actually sounding (which player, which file, position/length, whether it is that take). Display only; no personal
data (take ids are hashes, never signatures that may contain song titles).
"""
from __future__ import annotations

import io
import pathlib
import wave

import backing_dev_sounding as ds
from backing_groove_ledger import LEDGER_KEY, ledger_lines, record

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _wav(seconds: float, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


def test_take_id_is_a_short_hash_without_titles():
    sig = "Pop\x1fPerfect — Ed Sheeran|Ballad|63|6/8"
    tid = ds.take_id(sig)
    assert len(tid) == 8 and tid == ds.take_id(sig)
    assert "Perfect" not in tid and ds.take_id("") == ""


def test_wav_seconds_reads_the_header():
    assert ds.wav_seconds(_wav(2.5)) == 2.5
    assert ds.wav_seconds(b"") == 0.0 and ds.wav_seconds(b"not a wav") == 0.0


def test_last_rendered_take_line_names_groove_bpm_meter_length_and_content():
    s: dict = {}
    assert "none yet" in ds.last_take_line(s)
    wav = _wav(3.0)
    ds.note_last_take(s, signature="sig-1", groove="Jazz swing", bpm=136, meter="4/4", wav=wav)
    line = ds.last_take_line(s)
    assert ds.take_id("sig-1") in line
    for part in ("Jazz swing", "136 BPM", "4/4", "3.0 s", ds.content_fingerprint(wav)):
        assert part in line, part


def test_content_fingerprint_is_sha1_of_the_wav_bytes():
    import hashlib

    wav = _wav(1.0)
    assert ds.content_fingerprint(wav) == hashlib.sha1(wav).hexdigest()[:12]
    assert ds.content_fingerprint(b"") == ""


def test_requested_line_compares_the_jam_with_the_take(monkeypatch):
    import backing_context

    ctx = type("Ctx", (), {"source": "entry_jam", "groove": "Jazz swing", "bpm": 136, "meter": "4/4"})()
    monkeypatch.setattr(backing_context, "get_backing_context", lambda s: ctx)
    s: dict = {}
    ds.note_last_take(s, signature="a", groove="Jazz swing", bpm=136, meter="4/4", wav=_wav(1.0))
    line = ds.requested_line(s)
    assert "entry_jam" in line and "groove ✓" in line and "bpm ✓" in line and "meter ✓" in line
    ds.note_last_take(s, signature="b", groove="Ballad", bpm=100, meter="6/8", wav=_wav(1.0))
    line = ds.requested_line(s)
    assert "groove ✗ take Ballad" in line and "bpm ✗ take 100" in line and "meter ✗ take 6/8" in line
    monkeypatch.setattr(backing_context, "get_backing_context", lambda s: None)
    assert "Catalog song" in ds.requested_line(s)


def test_now_sounding_line_compares_the_playing_file_with_the_take():
    s: dict = {}
    ds.note_last_take(s, signature="sig-1", groove="Blues groove", bpm=136, meter="4/4", wav=_wav(4.0))
    html = ds.now_sounding_html(s)
    assert '"expected": 4.0' in html and ds.take_id("sig-1") in html
    assert ds.content_fingerprint(_wav(4.0)) in html
    for player in ("Key Cycling", "Karaoke", "Page player", "Lead sheet / frame"):
        assert player in html
    # genuinely playing (position advances), the same length, the same CONTENT as the take
    for mark in ("advancing", "NOT ADVANCING", "LENGTH DIFFERS", "length = take", "content = take", "CONTENT IS NOT take",
                 'crypto.subtle.digest("SHA-1"'):
        assert mark in html, mark
    assert 'indexOf("data:") === 0' in html  # inline audio is never fetched for hashing
    # display only: it never drives playback
    for verb in (".play(", ".pause(", "currentTime =", ".muted =", ".volume ="):
        assert verb not in html, verb


def test_ledger_take_rows_carry_meter_and_take_id():
    s: dict = {}
    record(s, "take_rendered", reason="generate", groove="Latin jazz", bpm=136, meter="4/4", take="ab12cd34")
    row = s[LEDGER_KEY][-1]
    assert row["meter"] == "4/4" and row["take"] == "ab12cd34"
    line = ledger_lines(s)[0]
    assert "meter 4/4" in line and "take ab12cd34" in line
    record(s, "saved_settings", reason="cloud_restore", groove="Ballad", bpm=100)  # older rows: unchanged shape
    assert "meter" not in s[LEDGER_KEY][-1] and "take" not in s[LEDGER_KEY][-1]


def test_build_sha_is_cached_per_process():
    ds.build_sha.cache_clear()
    first = ds.build_sha()
    assert first and ds.build_sha() is first


def test_the_app_shows_the_diagnostics_only_in_developer_mode_and_notes_both_take_paths():
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = src.index("Developer · Build")
    block = src[src.rindex("if _developer_mode_enabled():", 0, i):i]
    assert "Developer · Groove/BPM ledger" in block
    assert src.count("_dev_note_take(st.session_state") == 2  # the generate path and the Key Cycling path
    assert src.count("take=_dev_take_id(_current_backing_signature)") == 2  # ledger rows carry the take id
