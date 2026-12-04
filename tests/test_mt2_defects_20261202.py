"""MT-2 defects found by the 2026-12-02 browser verification of 8551ea22 (synthetic audio, private temp library).

D2  an overdub's backing link was lost: the recorder reported the whole monitoring request ("<backing>+<layer>")
    as the take's backing, which is not a fingerprint, so the take had no backing and the different-backing
    safeguard could never trigger.
D3  after a real restart the export said the backing a layer was recorded with was "no longer available"
    although the project stores it: the layers came back from their drafts and the newer backing from the page
    snapshot first, so the project restore never registered the project's stored backing versions.
D4  the same path never restored "Chart this layer for".
D5  Save Changes renamed the project to an automatic "<song> - n layer(s) - <date>" name.
D6  after Clear All, a fresh session showed "your unsaved recording would be lost" for an EMPTY workspace.
"""

from __future__ import annotations

import copy
import io
import re
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

SR = 48000
GTR, SAX = "Guitar", "Sax / winds"
ROOT = Path(__file__).resolve().parent.parent


def _wav(y: np.ndarray, sr: int = SR) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def _take(seed: int, seconds: float = 1.0) -> bytes:
    t = np.arange(int(seconds * SR)) / SR
    return _wav(0.2 * np.sin(2 * np.pi * (330 + 25 * seed) * t))


def _backing(seed: int, seconds: float = 1.0) -> bytes:
    t = np.arange(int(seconds * SR)) / SR
    return _wav(0.3 * np.sin(2 * np.pi * (220 + 40 * seed) * t))


def _fp(data: bytes) -> str:
    from multitrack_live_recorder import monitor_fingerprint

    return monitor_fingerprint(data)


def _timing(backing_fp: str) -> dict:
    return {"capture_sample_rate": SR, "music_offset_sec": 2.701, "scheduled_music_offset_sec": 2.69,
            "count_in_sec": 2.4, "monitor_count": 1, "monitors_expected": 1, "backing_fp": backing_fp}


def _item(slot: str, **kw) -> dict:
    return {"slot": slot, "name": slot, "mute": kw.get("mute", False), "solo": kw.get("solo", False)}


def _fake_project_env(tmp: str):
    path = Path(tmp) / "media_catalog.json"
    ws_dir = Path(tmp) / "daniel"
    return [
        mock.patch("media_persistence._local_path", lambda *a, **k: path),
        mock.patch("media_persistence._resolve_workspace_id", lambda *, st=None: "daniel"),
        mock.patch("media_persistence._load_cloud_catalog", lambda *, st=None: ({}, None)),
        mock.patch("media_persistence._save_cloud_catalog", lambda catalog, *, st=None: (True, "")),
        mock.patch("media_storage._resolve_workspace_id", lambda *, st=None: "daniel"),
        mock.patch("media_storage._cloud_storage_enabled", lambda: False),
        mock.patch("media_storage.recording_local_abs_path", lambda ws, rel: ws_dir / rel),
    ]


class _ProjectCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for p in _fake_project_env(self.tmp.name):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.a, self.b = _backing(1), _backing(2)

    @staticmethod
    def _session() -> dict:
        from multitrack_slots import MULTITRACK_SLOTS

        return {"mt_tracks": {slot: None for slot in MULTITRACK_SLOTS}, "mt_track_filenames": {},
                "mt_track_controls": {}, "active_song_title": "Synthetic Song"}

    def _record(self, ss: dict, slot: str, audio: bytes, backing_fp: str) -> None:
        from multitrack_live_recorder import record_take_timing

        ss["mt_tracks"][slot] = audio
        ss["mt_track_filenames"][slot] = f"{slot[:3].lower()}-take.wav"
        record_take_timing(ss, slot, _timing(backing_fp))

    def _save(self, ss: dict, name: str = "My arrangement", mode: str = "new") -> str:
        from media_multitrack_catalog import save_multitrack_session_with_notes

        ok, mid, msg = save_multitrack_session_with_notes(ss, project_name=name, song_title="Synthetic Song",
                                                           save_mode=mode)
        self.assertTrue(ok, msg)
        return mid

    def _two_backing_project(self, *, legacy_overdub_fp: bool) -> tuple[dict, str]:
        """Guitar recorded alone against A (charted for Bass); backing B prepared; Sax overdubbed against B
        while Guitar played along - the recorder's request fingerprint is "<B>+<guitar monitor>"."""
        from media_multitrack_catalog import persist_prepared_multitrack_backing

        ss = self._session()
        ss["multitrack_backing_music_wav"] = self.a
        self._record(ss, GTR, _take(1), _fp(self.a))
        ss["mt_layer_instrument_" + GTR] = "Bass"
        mid = self._save(ss)
        ok, msg = persist_prepared_multitrack_backing(ss, self.b)
        self.assertTrue(ok, msg)
        overdub_fp = f"{_fp(self.b)}+{_fp(_take(1))}" if legacy_overdub_fp else _fp(self.b)
        self._record(ss, SAX, _take(2), overdub_fp)
        self._save(ss, mode="update")
        return ss, mid

    def _restarted(self, before: dict, mid: str) -> dict:
        """The state the browser showed after a REAL server restart, before the project restore runs: the
        layers back from their drafts (with their timing), the newest backing from the page snapshot, the
        project still active - and nothing from this session's memory (no stored-version registry, no
        chart picks, no session backing cache)."""
        fresh = self._session()
        for slot in (GTR, SAX):
            fresh["mt_tracks"][slot] = before["mt_tracks"][slot]
        fresh["mt_take_timing"] = copy.deepcopy(before["mt_take_timing"])
        fresh["multitrack_backing_music_wav"] = self.b
        fresh["multitrack_catalog_active_id"] = mid
        return fresh


# ============================================================================ D2
class D2_AnOverdubKeepsItsBackingLink(_ProjectCase):
    def test_the_backing_of_a_combined_request_fingerprint_is_its_first_segment(self):
        from multitrack_backing_versions import recorded_backing_fp

        a, layer = _fp(self.a), _fp(_take(1))
        self.assertEqual(recorded_backing_fp({"backing_fp": a}), a)
        self.assertEqual(recorded_backing_fp({"backing_fp": f"{a}+{layer}"}), a)
        self.assertEqual(recorded_backing_fp({"backing_fp": f"{a}+{layer}+{_fp(_take(3))}"}), a)
        self.assertEqual(recorded_backing_fp({"backing_fp": ""}), "")
        self.assertEqual(recorded_backing_fp({}), "")
        self.assertEqual(recorded_backing_fp({"backing_fp": "not-a-fingerprint"}), "")

    def test_the_recorder_reports_the_backing_assets_own_fingerprint(self):
        html = (ROOT / "mission_recorder_component" / "index.html").read_text(encoding="utf-8")
        self.assertIn('rec.backingFp = String(entry.asset.fp || "")', html)
        self.assertRegex(html, r"backing_fp: r\.backingFrame !== null \? r\.backingFp : \"\"")
        self.assertIn("request_fp: bk.fp", html, "the monitoring mix keeps its own identity")
        # The backing asset is always requested first, which is what makes old values readable.
        req = html[html.index("function requestAssets()"):html.index("function requestFp(")]
        self.assertLess(req.index('id: "backing"'), req.index("args.monitors"))

    def test_layers_recorded_against_different_backings_need_a_choice(self):
        from multitrack_backing_versions import CHOICE_KEY, STATUS_CONFLICT, STATUS_MATCHED, resolve_backing

        for legacy in (False, True):
            with self.subTest(legacy_overdub_fp=legacy):
                ss, _mid = self._two_backing_project(legacy_overdub_fp=legacy)
                res = resolve_backing(ss, [_item(GTR), _item(SAX)])
                self.assertEqual(res["status"], STATUS_CONFLICT, "the overdub's backing (B) is recognised")
                self.assertEqual(set(res["slots_by_fp"]), {_fp(self.a), _fp(self.b)})
                ss[CHOICE_KEY] = _fp(self.a)
                chosen = resolve_backing(ss, [_item(GTR), _item(SAX)])
                self.assertEqual((chosen["status"], chosen["bytes"]), (STATUS_MATCHED, self.a))

    def test_the_saved_project_stores_the_overdubs_backing_too(self):
        from media_persistence import load_media_catalog

        _ss, mid = self._two_backing_project(legacy_overdub_fp=True)
        row = next(r for r in load_media_catalog()["multitrack_sessions"] if r.get("multitrack_id") == mid)
        self.assertEqual(set(row.get("backing_versions") or {}), {_fp(self.a), _fp(self.b)})


# ============================================================================ D3 / D4
class D3_D4_AfterARealRestart(_ProjectCase):
    def test_the_export_uses_the_backing_the_layer_was_recorded_with(self):
        from multitrack_backing_versions import STATUS_MATCHED, resolve_backing
        from multitrack_project_audio_restore import restore_active_project_audio
        from multitrack_slots import MULTITRACK_SLOTS

        ss, mid = self._two_backing_project(legacy_overdub_fp=False)
        fresh = self._restarted(ss, mid)
        restore_active_project_audio(fresh, MULTITRACK_SLOTS)
        gtr = resolve_backing(fresh, [_item(GTR), _item(SAX, mute=True)])
        self.assertEqual((gtr["status"], gtr["where"]), (STATUS_MATCHED, "project"))
        self.assertEqual(gtr["bytes"], self.a, "backing A from the project folder, not B and not 'missing'")

    def test_the_different_backing_choice_still_applies_after_restart(self):
        from multitrack_backing_versions import STATUS_CONFLICT, resolve_backing
        from multitrack_project_audio_restore import restore_active_project_audio
        from multitrack_slots import MULTITRACK_SLOTS

        ss, mid = self._two_backing_project(legacy_overdub_fp=True)
        fresh = self._restarted(ss, mid)
        restore_active_project_audio(fresh, MULTITRACK_SLOTS)
        self.assertEqual(resolve_backing(fresh, [_item(GTR), _item(SAX)])["status"], STATUS_CONFLICT)

    def test_chart_this_layer_for_comes_back(self):
        from multitrack_project_audio_restore import restore_active_project_audio
        from multitrack_slots import MULTITRACK_SLOTS

        ss, mid = self._two_backing_project(legacy_overdub_fp=False)
        fresh = self._restarted(ss, mid)
        restore_active_project_audio(fresh, MULTITRACK_SLOTS)
        self.assertEqual(fresh.get("mt_layer_instrument_" + GTR), "Bass")

    def test_a_pick_made_in_this_session_is_not_overwritten(self):
        from multitrack_project_audio_restore import restore_active_project_audio
        from multitrack_slots import MULTITRACK_SLOTS

        ss, mid = self._two_backing_project(legacy_overdub_fp=False)
        fresh = self._restarted(ss, mid)
        fresh["mt_layer_instrument_" + GTR] = "Piano"
        restore_active_project_audio(fresh, MULTITRACK_SLOTS)
        self.assertEqual(fresh["mt_layer_instrument_" + GTR], "Piano")

    def test_the_context_is_registered_once_per_project(self):
        from multitrack_project_audio_restore import CONTEXT_KEY, ensure_project_context

        ss, mid = self._two_backing_project(legacy_overdub_fp=False)
        fresh = self._restarted(ss, mid)
        self.assertTrue(ensure_project_context(fresh, mid))
        self.assertEqual(fresh[CONTEXT_KEY], mid)
        self.assertFalse(ensure_project_context(fresh, mid), "not again on every rerun")

    def test_clear_all_and_new_project_forget_the_registered_context(self):
        from multitrack_project_audio_restore import CONTEXT_KEY
        from multitrack_session_persistence import clear_multitrack_persisted_state, start_new_multitrack_project

        for clear in (clear_multitrack_persisted_state, start_new_multitrack_project):
            with self.subTest(clear=clear.__name__):
                ss = self._session()
                ss[CONTEXT_KEY] = "mt-1"
                clear(ss)
                self.assertNotIn(CONTEXT_KEY, ss)


# ============================================================================ D5
class D5_SaveChangesKeepsTheProjectName(_ProjectCase):
    def test_the_open_project_name_comes_from_the_project(self):
        from media_multitrack_catalog import active_project_title

        ss = self._session()
        self._record(ss, GTR, _take(1), _fp(self.a))
        mid = self._save(ss, name="Blues in F - band take")
        probe = {"multitrack_catalog_active_id": mid}
        self.assertEqual(active_project_title(probe), "Blues in F - band take")
        self.assertEqual(active_project_title({}), "", "no project open: no name")
        self.assertEqual(active_project_title({"multitrack_catalog_active_id": "missing"}), "")

    def test_the_library_panel_uses_the_project_name_before_any_automatic_one(self):
        src = (ROOT / "studio_history_ui.py").read_text(encoding="utf-8")
        fill = src[src.index("MT-2 D5"):src.index('st_obj.caption(f"Open project:')]
        self.assertIn("if active_catalog_id:", fill)
        self.assertIn("active_project_title(ss", fill)
        self.assertIn("own_title or default_project_name(", fill, "automatic names only without a project")
        self.assertNotIn('if "mt_history_save_name" not in ss:', src, "the old new-project-only default")

    def test_save_changes_with_the_restored_name_keeps_the_title(self):
        from media_multitrack_catalog import active_project_title
        from media_persistence import load_media_catalog

        ss = self._session()
        self._record(ss, GTR, _take(1), _fp(self.a))
        mid = self._save(ss, name="Blues in F - band take")
        ss["multitrack_catalog_active_id"] = mid
        ss.pop("mt_history_save_name", None)  # the widget state Streamlit dropped
        name = active_project_title(ss)
        self._save(ss, name=name, mode="update")
        row = next(r for r in load_media_catalog()["multitrack_sessions"] if r.get("multitrack_id") == mid)
        self.assertEqual(row["title"], "Blues in F - band take")


# ============================================================================ D6
class D6_AnEmptyWorkspaceIsNotUnsavedWork(_ProjectCase):
    def _snapshot_session(self) -> dict:
        ss = self._session()
        self._record(ss, GTR, _take(1), _fp(self.a))
        ss["multitrack_backing_music_wav"] = self.a
        ss["mt_backing_prepared_at"] = "2026-12-02T10:00:00Z"
        ss["_studio_page_snapshots"] = {"multitrack": {
            "mt_tracks": dict(ss["mt_tracks"]), "multitrack_backing_music_wav": self.a,
            "mt_backing_prepared_at": "2026-12-02T10:00:00Z", "multitrack_bpm": 100}}
        return ss

    @staticmethod
    def _fresh_from_snapshot(ss: dict) -> dict:
        """A fresh session hydrated from the saved page snapshot, as after Clear All + a new browser session."""
        fresh = dict(copy.deepcopy(ss["_studio_page_snapshots"]["multitrack"]))
        fresh["_studio_page_snapshots"] = copy.deepcopy(ss["_studio_page_snapshots"])
        return fresh

    def test_after_clear_all_a_fresh_session_has_nothing_at_risk(self):
        from multitrack_session_persistence import clear_multitrack_persisted_state
        from multitrack_work_state import WORK_NONE, classify_work, describe_work

        ss = self._snapshot_session()
        clear_multitrack_persisted_state(ss)
        self.assertNotIn("mt_backing_prepared_at", ss["_studio_page_snapshots"]["multitrack"])
        fresh = self._fresh_from_snapshot(ss)
        self.assertEqual(classify_work(fresh), WORK_NONE)
        self.assertFalse(describe_work(fresh)["at_risk"], "no 'your unsaved recording' prompt")

    def test_a_genuine_unsaved_take_is_still_protected(self):
        from multitrack_work_state import WORK_UNSAVED_TAKE, classify_work, describe_work

        ss = self._snapshot_session()
        self.assertEqual(classify_work(ss), WORK_UNSAVED_TAKE)
        self.assertTrue(describe_work(ss)["at_risk"])


# ============================================================================ D1 + phone layout
class D1_ChordsFollowTheRecordingClock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "mission_recorder_component" / "index.html").read_text(encoding="utf-8")
        cls.app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")

    def test_the_recorder_publishes_its_own_audio_clock_while_recording(self):
        tick = self.html[self.html.index("function tick()"):self.html.index("async function stop()")]
        self.assertIn("publishClock(ctx.currentTime - rec.countInStartTime, true)", tick,
                      "seconds from the count-in start, on the AudioContext the backing is scheduled on")
        self.assertIn("rec.countInStartTime = countInStart;", self.html)
        self.assertNotIn("Date.now() -", tick, "no separate wall-clock timer drives the strips")

    def test_stop_stops_the_strips(self):
        stop = self.html[self.html.index("async function stop()"):]
        first = stop[:stop.index("const tStopClick")]
        self.assertIn("publishClock(0, false)", first)

    def test_only_a_page_that_asks_gets_the_clock(self):
        fn = self.html[self.html.index("function publishClock("):self.html.index("function countInSeconds()")]
        self.assertIn('const key = String(args.publish_clock || "");', fn)
        self.assertIn("if (!key) return;", fn)
        for other in ("mission_recorder.py", "composition_shared_recorder.py"):
            self.assertNotIn("publish_clock", (ROOT / other).read_text(encoding="utf-8"), other)

    def test_multitrack_asks_with_the_key_the_strips_read(self):
        import inspect

        from multitrack_layer_chords import layer_chord_strip_html
        from multitrack_live_recorder import MT_CLOCK_KEY

        self.assertEqual(MT_CLOCK_KEY, inspect.signature(layer_chord_strip_html).parameters["clock_key"].default)
        src = (ROOT / "multitrack_live_recorder.py").read_text(encoding="utf-8")
        self.assertIn('"publish_clock": MT_CLOCK_KEY,', src)

    def test_the_strip_reads_the_same_scale_as_the_transport(self):
        self.assertIn("mtPublishClock(audioCtx.currentTime - countInStartedAt, true);", self.app)


class Mobile_RecordingLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "mission_recorder_component" / "index.html").read_text(encoding="utf-8")
        cls.app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")

    def test_a_44px_record_and_stop_button_on_multitrack_only(self):
        self.assertIn("body.lg button { min-height: 44px; }", self.html)
        self.assertIn('document.body.classList.toggle("lg", !!args.large_controls)', self.html)
        self.assertIn('"large_controls": True,', (ROOT / "multitrack_live_recorder.py").read_text(encoding="utf-8"))
        for other in ("mission_recorder.py", "composition_shared_recorder.py"):
            self.assertNotIn("large_controls", (ROOT / other).read_text(encoding="utf-8"), other)

    def test_each_layers_chords_sit_directly_above_its_record_control(self):
        self.assertEqual(self.app.count("layer_chord_strip_html("), 1, "one strip per layer")
        i_up = self.app.index('action_label("upload", "Use a recording file instead")')
        i_strip = self.app.index("layer_chord_strip_html(")
        i_rec = self.app.index("_mt_live_take = _mt_live_fn(")
        self.assertLess(i_up, i_strip)
        self.assertLess(i_strip, i_rec)
        between = self.app[i_strip:i_rec]
        for widget in ("st.slider(", "st.checkbox(", "st.columns(", "st.expander("):
            self.assertNotIn(widget, between, "nothing pushes Record away from the chords")


if __name__ == "__main__":
    unittest.main()
