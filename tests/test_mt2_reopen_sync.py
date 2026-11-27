"""MT-2 - Multitrack reopen and synchronization (2026-11-27).

Synthetic audio and fake storage only: numpy clicks, temp directories, no network, no microphone.
A simulated take here is a click placed where the recorder's measurement says bar 1 lands; nothing
in this file is evidence about a physical microphone or a real listening test.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

os.environ.setdefault("SUITE_AUTH_ENABLED", "0")

SR = 8000
SAX = "Sax / winds"
GTR = "Guitar"
TOL_SEC = 0.010  # the acceptance tolerance: within +/-10 ms of bar 1


def _click_take(pre_roll_sec: float, total_sec: float = 4.0, sr: int = SR) -> np.ndarray:
    """Silence, then one full-scale click where the player's bar 1 beat 1 sits in the capture."""
    y = np.zeros(int(total_sec * sr), dtype=np.float32)
    y[int(round(pre_roll_sec * sr))] = 1.0
    return y


def _onset_sec(y: np.ndarray, sr: int = SR) -> float:
    return float(np.argmax(np.abs(y) > 0.5)) / sr


def _measured_timing(music_offset: float = 2.701, *, backing_fp: str = "") -> dict:
    """What the shared-clock recorder posts for a synchronized take (bar 1 at ``music_offset``)."""
    return {
        "sample_rate": 48000,
        "capture_first_frame": 1000,
        "music_start_frame": 1000 + int(round(music_offset * 48000)),
        "music_offset_sec": music_offset,
        "backing_offset_sec": music_offset,
        "count_in_sec": 2.0,
        "monitor_count": 1 if backing_fp else 0,
        "monitors_expected": 1 if backing_fp else 0,
        "backing_fp": backing_fp,
    }


def _wav(y: np.ndarray, sr: int = SR) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


# ============================================================================ A. one placement rule
class A_NewTakesSynchronizeAutomatically(unittest.TestCase):
    def setUp(self):
        from multitrack_live_recorder import record_take_timing

        self.ss: dict = {"mt_tracks": {SAX: b"x"}}
        self.timing = record_take_timing(self.ss, SAX, _measured_timing(2.701))

    def test_a_new_synchronized_take_is_stamped_for_measured_placement(self):
        from multitrack_take_placement import PLACEMENT_MEASURED, TIMING_VERSION

        self.assertTrue(self.timing["synchronized"])
        self.assertEqual(self.timing["timing_version"], TIMING_VERSION)
        self.assertEqual(self.timing["placement"], PLACEMENT_MEASURED)

    def test_the_2701_ms_preroll_lands_on_bar_1_in_the_export_within_10_ms(self):
        from multitrack_align_contract import apply_to_samples
        from multitrack_take_placement import placement_delay

        take = _click_take(2.701)
        placed = apply_to_samples(take, placement_delay(0.0, self.timing), SR)
        self.assertLessEqual(abs(_onset_sec(placed) - 0.0), TOL_SEC)

    def test_transport_and_export_apply_the_same_numbers(self):
        from multitrack_take_placement import schedule, slot_transport_payload

        payload = slot_transport_payload(self.ss, SAX, 0.0)
        sched = schedule(0.0, self.timing)
        self.assertAlmostEqual(payload["bufferOffsetSec"], 2.701, places=6)
        self.assertEqual(payload["startDelaySec"], 0.0)
        self.assertAlmostEqual(sched.buffer_offset_sec, payload["bufferOffsetSec"], places=9)

    def test_the_overdub_monitor_plays_the_layer_where_the_mix_puts_it(self):
        from multitrack_live_recorder import build_monitors

        self.ss["mt_tracks"] = {SAX: b"take-bytes", GTR: None}
        monitors = build_monitors(self.ss, recording_slot=GTR, slots=[SAX, GTR],
                                  media_url=lambda data, coords: f"/m/{coords}")
        self.assertEqual(len(monitors), 1)
        self.assertAlmostEqual(monitors[0]["buffer_offset_sec"], 2.701, places=6)
        self.assertEqual(monitors[0]["start_delay_sec"], 0.0)

    def test_align_still_fine_tunes_a_measured_take(self):
        from multitrack_align_contract import apply_to_samples
        from multitrack_take_placement import placement_delay

        take = _click_take(2.701)
        for align in (0.05, -0.05, 0.25):
            placed = apply_to_samples(take, placement_delay(align, self.timing), SR)
            if align >= 0:
                self.assertLessEqual(abs(_onset_sec(placed) - align), TOL_SEC, align)
            else:
                # 50 ms earlier than bar 1: the click sits 50 ms before where bar 1 would be heard,
                # i.e. the head is skipped 50 ms further than the measurement.
                self.assertAlmostEqual(placement_delay(align, self.timing), -2.751, places=6)

    def test_an_unsynchronized_new_take_is_placed_by_align_alone(self):
        from multitrack_live_recorder import record_take_timing, record_unsynchronized_take
        from multitrack_take_placement import PLACEMENT_ALIGN_ONLY, placement_delay

        up = record_unsynchronized_take(self.ss, GTR, source="upload")
        self.assertEqual(up["placement"], PLACEMENT_ALIGN_ONLY)
        self.assertEqual(placement_delay(0.4, up), 0.4)
        # A shared-clock take whose monitors did not all start is not synchronized either.
        broken = dict(_measured_timing(2.701, backing_fp="fp1"))
        broken["monitor_count"] = 0
        t = record_take_timing(self.ss, GTR, broken)
        self.assertFalse(t["synchronized"])
        self.assertEqual(t["placement"], PLACEMENT_ALIGN_ONLY)
        self.assertEqual(placement_delay(-1.0, t), -1.0)

    def test_the_stamp_survives_normalization(self):
        from multitrack_live_recorder import normalize_timing

        again = normalize_timing(self.timing)
        for key in ("timing_version", "placement", "music_offset_sec"):
            self.assertEqual(again[key], self.timing[key], key)


class A_OlderTakesKeepTheirAlignment(unittest.TestCase):
    """A take recorded before MT-2 sounds exactly as it did on Dev 9c09cca9 unless its owner opts in."""

    def setUp(self):
        from multitrack_live_recorder import normalize_timing, sync_state

        legacy = normalize_timing(_measured_timing(2.701))
        legacy["source"] = "shared-clock"
        legacy["synchronized"] = sync_state(legacy)["synchronized"]
        self.legacy = legacy
        self.ss: dict = {"mt_tracks": {SAX: b"take"}, "mt_take_timing": {SAX: legacy},
                         "mt_delay_" + SAX: -2.70, "mt_track_controls": {SAX: {"delay": -2.70}}}

    def test_a_hand_aligned_older_take_is_not_moved_twice(self):
        from multitrack_align_contract import apply_to_samples
        from multitrack_take_placement import PLACEMENT_ALIGN_ONLY, placement_delay, placement_mode

        self.assertEqual(placement_mode(self.legacy), PLACEMENT_ALIGN_ONLY)
        self.assertEqual(placement_delay(-2.70, self.legacy), -2.70)
        take = _click_take(2.701)
        before = apply_to_samples(take, -2.70, SR)  # Dev 9c09cca9: Align alone
        after = apply_to_samples(take, placement_delay(-2.70, self.legacy), SR)
        np.testing.assert_array_equal(before, after)

    def test_an_older_take_with_no_timing_at_all_is_unchanged(self):
        from multitrack_take_placement import placement_delay

        for align in (-3.0, -0.5, 0.0, 1.25):
            self.assertEqual(placement_delay(align, {}), align)
            self.assertEqual(placement_delay(align, None), align)

    def test_the_one_time_choice_is_offered_only_for_a_measured_older_take(self):
        from multitrack_take_placement import needs_placement_choice

        self.assertTrue(needs_placement_choice(self.legacy))
        self.assertFalse(needs_placement_choice({}))
        self.assertFalse(needs_placement_choice({"source": "upload"}))

    def test_choosing_measured_timing_resets_align_and_keeps_the_old_value(self):
        from multitrack_take_placement import (
            PLACEMENT_MEASURED,
            can_restore_manual_align,
            choose_measured_placement,
            needs_placement_choice,
            placement_mode,
            slot_placement_delay,
        )

        self.assertTrue(choose_measured_placement(self.ss, SAX))
        timing = self.ss["mt_take_timing"][SAX]
        self.assertEqual(placement_mode(timing), PLACEMENT_MEASURED)
        self.assertEqual(self.ss["mt_delay_" + SAX], 0.0)
        self.assertEqual(self.ss["mt_track_controls"][SAX]["delay"], 0.0)
        self.assertAlmostEqual(timing["align_before_choice"], -2.70)
        self.assertAlmostEqual(slot_placement_delay(self.ss, SAX), -2.701, places=6)
        self.assertFalse(needs_placement_choice(timing), "asked once")
        self.assertTrue(can_restore_manual_align(timing))

    def test_returning_to_manual_align_puts_the_old_value_back(self):
        from multitrack_take_placement import (
            PLACEMENT_ALIGN_ONLY,
            choose_measured_placement,
            placement_mode,
            restore_manual_align,
            slot_placement_delay,
        )

        choose_measured_placement(self.ss, SAX)
        self.assertTrue(restore_manual_align(self.ss, SAX))
        self.assertEqual(placement_mode(self.ss["mt_take_timing"][SAX]), PLACEMENT_ALIGN_ONLY)
        self.assertAlmostEqual(self.ss["mt_delay_" + SAX], -2.70)
        self.assertAlmostEqual(slot_placement_delay(self.ss, SAX), -2.70)

    def test_keeping_manual_align_moves_nothing_and_is_not_asked_again(self):
        from multitrack_take_placement import keep_manual_align, needs_placement_choice, slot_placement_delay

        self.assertTrue(keep_manual_align(self.ss, SAX))
        self.assertAlmostEqual(slot_placement_delay(self.ss, SAX), -2.70)
        self.assertFalse(needs_placement_choice(self.ss["mt_take_timing"][SAX]))

    def test_the_choice_survives_normalization(self):
        from multitrack_live_recorder import normalize_timing
        from multitrack_take_placement import choose_measured_placement

        choose_measured_placement(self.ss, SAX)
        again = normalize_timing(self.ss["mt_take_timing"][SAX])
        for key in ("placement", "placement_choice", "align_before_choice"):
            self.assertEqual(again[key], self.ss["mt_take_timing"][SAX][key], key)
        self.assertNotIn("timing_version", again, "an older take stays an older take")


class A_ANewMeasuredTakeDoesNotInheritAHandAlignment(unittest.TestCase):
    def test_align_set_for_a_hand_aligned_take_resets_for_a_measured_one(self):
        from multitrack_live_recorder import record_take_timing
        from multitrack_take_placement import align_for_new_take

        ss: dict = {"mt_take_timing": {}, "mt_delay_" + SAX: -2.70, "mt_track_controls": {SAX: {"delay": -2.70}}}
        new = record_take_timing(ss, SAX, _measured_timing(2.701))
        res = align_for_new_take(ss, SAX, previous_timing={}, new_timing=new)
        self.assertTrue(res["reset"])
        self.assertAlmostEqual(res["previous_align"], -2.70)
        self.assertEqual(ss["mt_delay_" + SAX], 0.0)

    def test_a_fine_adjustment_on_a_measured_take_carries_to_the_next_measured_take(self):
        from multitrack_live_recorder import record_take_timing
        from multitrack_take_placement import align_for_new_take

        ss: dict = {"mt_take_timing": {}, "mt_delay_" + SAX: 0.03, "mt_track_controls": {SAX: {"delay": 0.03}}}
        prev = record_take_timing(ss, SAX, _measured_timing(2.5))
        new = record_take_timing(ss, SAX, _measured_timing(2.701))
        self.assertFalse(align_for_new_take(ss, SAX, previous_timing=prev, new_timing=new)["reset"])
        self.assertEqual(ss["mt_delay_" + SAX], 0.03)

    def test_an_upload_never_resets_align(self):
        from multitrack_live_recorder import record_unsynchronized_take
        from multitrack_take_placement import align_for_new_take

        ss: dict = {"mt_take_timing": {}, "mt_delay_" + SAX: -1.0}
        new = record_unsynchronized_take(ss, SAX, source="upload")
        self.assertFalse(align_for_new_take(ss, SAX, previous_timing={}, new_timing=new)["reset"])
        self.assertEqual(ss["mt_delay_" + SAX], -1.0)


class A_EverySurfaceUsesThePlacementRule(unittest.TestCase):
    """Source-level: the app's mixer, transport payload and monitors all go through one function."""

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parent.parent
        cls.app = (root / "streamlit_music_practice_app.py").read_text(encoding="utf-8", errors="replace")
        cls.rec = (root / "multitrack_live_recorder.py").read_text(encoding="utf-8", errors="replace")

    def _body(self, name: str) -> str:
        start = self.app.index(f"def {name}(")
        end = self.app.index("\ndef ", start + 10)
        return self.app[start:end]

    def test_the_export_mixer_places_by_the_rule(self):
        body = self._body("mix_multitrack")
        self.assertIn("placement_delay", body)
        self.assertIn('item.get("timing")', body)

    def test_the_transport_places_by_the_rule(self):
        body = self._body("multitrack_studio_track_payloads")
        self.assertIn("placement_delay", body)
        self.assertIn("transport_payload(_place_delay)", body)

    def test_the_monitors_place_by_the_rule(self):
        self.assertIn("slot_transport_payload(session_state, slot", self.rec)

    def test_track_items_carry_the_take_timing(self):
        self.assertIn('"timing": _mt_take_timing_for_mix(slot)', self.app)


# ============================================================================ B. reopen with timing
def _fake_project_env(tmp: str):
    """A private library in a temp dir: local catalog + local media, no cloud, no network."""
    path = Path(tmp) / "media_catalog.json"
    ws_dir = Path(tmp) / "daniel"
    return path, [
        mock.patch("media_persistence._local_path", lambda *a, **k: path),
        mock.patch("media_persistence._resolve_workspace_id", lambda *, st=None: "daniel"),
        mock.patch("media_persistence._load_cloud_catalog", lambda *, st=None: ({}, None)),
        mock.patch("media_persistence._save_cloud_catalog", lambda catalog, *, st=None: (True, "")),
        mock.patch("media_storage._resolve_workspace_id", lambda *, st=None: "daniel"),
        mock.patch("media_storage._cloud_storage_enabled", lambda: False),
        mock.patch("media_storage.recording_local_abs_path", lambda ws, rel: ws_dir / rel),
    ]


class _ProjectCase(unittest.TestCase):
    """Record (simulated), save the project, start a fresh session, reopen it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.catalog_path, patches = _fake_project_env(self.tmp.name)
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    @staticmethod
    def _session() -> dict:
        from multitrack_slots import MULTITRACK_SLOTS

        return {
            "mt_tracks": {slot: None for slot in MULTITRACK_SLOTS},
            "mt_track_filenames": {},
            "mt_track_controls": {},
            "active_song_title": "Synthetic Song",
        }

    def _save(self, ss: dict, name: str = "MT-2 synthetic") -> str:
        from media_multitrack_catalog import save_multitrack_session_with_notes

        ok, mid, msg = save_multitrack_session_with_notes(ss, project_name=name, song_title="Synthetic Song")
        self.assertTrue(ok, msg)
        return mid

    def _reopen(self, mid: str) -> dict:
        from media_multitrack_catalog import load_multitrack_project_from_catalog

        fresh = self._session()
        ok, msg = load_multitrack_project_from_catalog(fresh, mid, load_audio=True)
        self.assertTrue(ok, msg)
        return fresh

    def _record(self, ss: dict, slot: str, take: np.ndarray, timing: dict | None, *, align: float = 0.0,
                volume: float = 1.0, mute: bool = False, solo: bool = False) -> None:
        from multitrack_live_recorder import record_take_timing, record_unsynchronized_take

        ss["mt_tracks"][slot] = _wav(take)
        ss["mt_track_filenames"][slot] = f"{slot[:3].lower()}-take.wav"
        if timing is None:
            record_unsynchronized_take(ss, slot, source="upload")
        else:
            record_take_timing(ss, slot, timing)
        for prefix, value in (("mt_vol_", volume), ("mt_delay_", align), ("mt_mute_", mute), ("mt_solo_", solo)):
            ss[f"{prefix}{slot}"] = value
        ss["mt_track_controls"][slot] = {"volume": volume, "delay": align, "mute": mute, "solo": solo}


class B_SavedProjectsReopenSynchronized(_ProjectCase):
    def test_layers_timing_align_and_mixer_settings_come_back(self):
        from multitrack_take_placement import PLACEMENT_MEASURED, placement_mode, slot_placement_delay

        ss = self._session()
        self._record(ss, SAX, _click_take(2.701), _measured_timing(2.701), align=0.05, volume=0.8, mute=True)
        self._record(ss, GTR, _click_take(0.4), None, align=-0.4, volume=1.2, solo=True)
        mid = self._save(ss)

        back = self._reopen(mid)
        self.assertEqual(back["mt_tracks"][SAX], ss["mt_tracks"][SAX], "audio intact")
        self.assertEqual(back["mt_tracks"][GTR], ss["mt_tracks"][GTR], "audio intact")
        self.assertEqual(placement_mode(back["mt_take_timing"][SAX]), PLACEMENT_MEASURED)
        self.assertAlmostEqual(back["mt_take_timing"][SAX]["music_offset_sec"], 2.701)
        self.assertEqual(back["mt_take_timing"][GTR]["source"], "upload")
        self.assertAlmostEqual(back[f"mt_delay_{SAX}"], 0.05)
        self.assertAlmostEqual(back[f"mt_delay_{GTR}"], -0.4)
        self.assertAlmostEqual(back[f"mt_vol_{SAX}"], 0.8)
        self.assertTrue(back[f"mt_mute_{SAX}"])
        self.assertTrue(back[f"mt_solo_{GTR}"])
        # Placed exactly as before closing.
        self.assertAlmostEqual(slot_placement_delay(back, SAX), slot_placement_delay(ss, SAX), places=9)
        self.assertAlmostEqual(slot_placement_delay(back, GTR), slot_placement_delay(ss, GTR), places=9)

    def test_the_reopened_export_lands_bar_1_within_10_ms(self):
        from multitrack_align_contract import apply_to_samples
        from multitrack_take_placement import slot_placement_delay

        ss = self._session()
        self._record(ss, SAX, _click_take(2.701), _measured_timing(2.701))
        back = self._reopen(self._save(ss))
        placed = apply_to_samples(_click_take(2.701), slot_placement_delay(back, SAX), SR)
        self.assertLessEqual(abs(_onset_sec(placed)), TOL_SEC)

    def test_an_older_takes_choice_survives_save_and_reopen(self):
        from multitrack_live_recorder import normalize_timing
        from multitrack_take_placement import (
            PLACEMENT_MEASURED,
            choose_measured_placement,
            needs_placement_choice,
            placement_mode,
        )

        ss = self._session()
        self._record(ss, SAX, _click_take(2.701), None, align=-2.70)
        legacy = normalize_timing(_measured_timing(2.701))
        legacy["source"] = "shared-clock"
        ss["mt_take_timing"][SAX] = legacy  # recorded before MT-2: no timing_version
        choose_measured_placement(ss, SAX)
        back = self._reopen(self._save(ss))
        timing = back["mt_take_timing"][SAX]
        self.assertEqual(placement_mode(timing), PLACEMENT_MEASURED)
        self.assertFalse(needs_placement_choice(timing))
        self.assertAlmostEqual(timing["align_before_choice"], -2.70)
        self.assertAlmostEqual(back[f"mt_delay_{SAX}"], 0.0)

    def test_resaving_in_a_session_without_timing_keeps_the_saved_timing(self):
        from media_multitrack_catalog import save_multitrack_session_with_notes

        ss = self._session()
        self._record(ss, SAX, _click_take(2.701), _measured_timing(2.701))
        mid = self._save(ss)
        back = self._reopen(mid)
        back.pop("mt_take_timing")  # e.g. a workspace restored without its timing record
        back["mt_vol_" + SAX] = 0.5
        ok, _mid, msg = save_multitrack_session_with_notes(back, project_name="MT-2 synthetic", save_mode="update")
        self.assertTrue(ok, msg)
        again = self._reopen(mid)
        self.assertAlmostEqual(again["mt_take_timing"][SAX]["music_offset_sec"], 2.701)

    def test_a_project_saved_before_mt2_opens_exactly_as_before(self):
        from media_persistence import load_media_catalog, save_media_catalog
        from multitrack_take_placement import slot_placement_delay

        ss = self._session()
        self._record(ss, SAX, _click_take(2.701), _measured_timing(2.701), align=-2.70)
        mid = self._save(ss)
        # Strip what MT-2 added, as a row written by Dev 9c09cca9 would look.
        catalog = load_media_catalog()
        for row in catalog["multitrack_sessions"]:
            for track in row.get("tracks") or []:
                track.pop("take_timing", None)
        save_media_catalog(catalog)
        back = self._reopen(mid)
        self.assertEqual(back.get("mt_take_timing") or {}, {})
        self.assertAlmostEqual(slot_placement_delay(back, SAX), -2.70, msg="Align alone, as on Dev")

    def test_loading_a_project_drops_timing_left_from_the_previous_workspace(self):
        from media_multitrack_catalog import load_multitrack_project_from_catalog

        ss = self._session()
        self._record(ss, SAX, _click_take(0.4), None)
        mid = self._save(ss)
        other = self._session()
        other["mt_take_timing"] = {GTR: _measured_timing(1.0)}
        ok, _ = load_multitrack_project_from_catalog(other, mid, load_audio=True)
        self.assertTrue(ok)
        self.assertNotIn(GTR, other["mt_take_timing"], "timing of a take that is not in this project")


if __name__ == "__main__":
    unittest.main()
