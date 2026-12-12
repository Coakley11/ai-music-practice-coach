"""Workspace audio stored once and referenced (music_audio_refs, 2026-12-12).

An in-memory fake of the private Storage bucket stands in for Supabase (no network). Checked: a reference is written only
after exact size + SHA-256 verification; every failure keeps the embedded audio; references resolve only inside the own
account and workspace; caches are bounded; unresolved references and references blanked by an older app version survive
the next save; a deliberate layer removal is not undone; long Multitrack layers are no longer dropped; an audio-only
change changes the save fingerprint.
"""

from __future__ import annotations

import base64
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import music_audio_refs as refs

UID = "a0000000-0000-4000-8000-000000000002"
OTHER_UID = "c0000000-0000-4000-8000-000000000003"


def wav(n: int, seed: int = 1) -> bytes:
    body = hashlib.sha256(str(seed).encode()).digest() * (n // 32 + 1)
    return b"RIFF" + (n).to_bytes(4, "little") + b"WAVEfmt " + body[: max(0, n - 16)]


def b64w(data: bytes) -> dict:
    return {"__suite_b64__": base64.b64encode(data).decode("ascii")}


class FakeBucket:
    def __init__(self, store: "FakeStorage") -> None:
        self.s = store

    def upload(self, key, data, file_options=None):
        self.s.calls.append(("upload", key))
        if self.s.fail_upload:
            raise RuntimeError("upload refused")
        self.s.objects[key] = bytes(data)[: len(data) - self.s.truncate_upload] if self.s.truncate_upload else bytes(data)

    def download(self, key):
        self.s.calls.append(("download", key))
        if self.s.fail_download:
            raise RuntimeError("network down")
        data = self.s.objects[key]
        return (data[:-1] + bytes([data[-1] ^ 1])) if self.s.corrupt_download else data

    def list(self, folder, opts=None):
        self.s.calls.append(("list", folder))
        if self.s.fail_list:
            raise RuntimeError("list failed")
        name = (opts or {}).get("search", "")
        out = []
        for key, data in self.s.objects.items():
            f, _, n = key.rpartition("/")
            if f == folder and name in n:
                out.append({"name": n, "metadata": {"size": len(data)}})
        return out

    def remove(self, *_a, **_k):  # pragma: no cover - must never be called
        raise AssertionError("audio references never delete")


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []
        self.fail_upload = self.fail_download = self.fail_list = self.corrupt_download = False
        self.truncate_upload = 0

    @property
    def storage(self):
        return self

    def from_(self, _bucket):
        return FakeBucket(self)


class RefsCase(unittest.TestCase):
    mode = "write"

    def setUp(self) -> None:
        refs._reset_for_tests()
        self.addCleanup(refs._reset_for_tests)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeStorage()
        self.uid, self.ws = UID, "ariel"
        for p in (
            mock.patch.dict(os.environ, {refs.MODE_ENV: self.mode}),
            mock.patch("media_storage._cloud_storage_enabled", return_value=True),
            mock.patch("media_storage._service_storage_client", side_effect=lambda: self.fake),
            mock.patch("media_storage._media_bucket", return_value="music-media"),
            mock.patch("media_storage._resolve_user_id", side_effect=lambda: self.uid),
            mock.patch("suite_workspace.get_active_workspace_id", side_effect=lambda *a, **k: self.ws),
            mock.patch("suite_workspace.DATA_DIR", Path(self.tmp.name)),
        ):
            p.start()
            self.addCleanup(p.stop)

    def new_server(self) -> None:
        """A rebooted app server: no process caches and an empty disk."""
        import shutil

        refs._reset_for_tests()
        shutil.rmtree(Path(self.tmp.name) / "audio_ref_cache", ignore_errors=True)


class TestStoreAndResolve(RefsCase):
    def test_round_trip_with_exact_size_and_sha256(self) -> None:
        audio = wav(50_000)
        ref, err = refs.store_audio(audio)
        self.assertEqual(err, "")
        meta = refs.ref_meta(ref)
        self.assertEqual(meta["sha256"], hashlib.sha256(audio).hexdigest())
        self.assertEqual(meta["bytes"], len(audio))
        self.assertTrue(meta["storage_ref"].startswith(f"supabase://music-media/{UID}/ariel/audio/"))
        self.assertIn(("download", meta["storage_ref"].split("music-media/", 1)[1]), self.fake.calls)  # verified back
        self.new_server()
        data, err = refs.resolve_audio(ref)
        self.assertEqual((data, err), (audio, ""))

    def test_identical_audio_is_stored_once(self) -> None:
        audio = wav(40_000)
        refs.store_audio(audio)
        refs.store_audio(audio)
        self.assertEqual(sum(1 for c in self.fake.calls if c[0] == "upload"), 1)
        self.assertEqual(len(self.fake.objects), 1)

    def test_every_failure_returns_no_reference(self) -> None:
        cases = {"fail_upload": "upload refused", "truncate_upload": "size_mismatch", "corrupt_download": "integrity",
                 "fail_list": "size_mismatch"}
        for attr, why in cases.items():
            with self.subTest(attr=attr):
                refs._reset_for_tests()
                self.fake = FakeStorage()
                setattr(self.fake, attr, 7 if attr == "truncate_upload" else True)
                ref, err = refs.store_audio(wav(30_000, seed=len(attr)))
                self.assertIsNone(ref)
                self.assertIn(why, err)

    def test_unresolved_account_or_no_storage_keeps_audio_embedded(self) -> None:
        self.uid = "local:ariel"  # account lookup failed (outage): nothing is written to a shared key
        self.assertEqual(refs.store_audio(wav(1000))[1], "account_not_resolved")
        self.uid = UID
        with mock.patch("media_storage._cloud_storage_enabled", return_value=False):
            self.assertEqual(refs.store_audio(wav(1000))[1], "storage_unavailable")

    def test_too_large_for_storage_is_reported_not_truncated(self) -> None:
        with mock.patch("media_storage.MAX_RECORDING_BYTES", 10_000):
            ref, err = refs.store_audio(wav(20_000))
        self.assertIsNone(ref)
        self.assertEqual(err, "too_large_for_storage")
        self.assertEqual(self.fake.objects, {})

    def test_references_of_another_account_or_workspace_are_refused(self) -> None:
        ref, _ = refs.store_audio(wav(10_000))
        self.ws = "guest"
        self.assertEqual(refs.resolve_audio(ref), (None, "not_this_account_or_workspace"))
        self.ws, self.uid = "ariel", OTHER_UID
        self.assertEqual(refs.resolve_audio(ref), (None, "not_this_account_or_workspace"))
        forged = refs.make_ref(sha256="0" * 64, size=1, mime="audio/wav",
                               storage_ref=f"supabase://music-media/{OTHER_UID}/ariel/audio/../../{UID}/x.wav")
        self.assertIsNone(refs.resolve_audio(forged)[0])

    def test_a_failed_or_corrupt_download_is_unresolved_never_empty(self) -> None:
        ref, _ = refs.store_audio(wav(10_000))
        self.new_server()
        self.fake.fail_download = True
        data, err = refs.resolve_audio(ref)
        self.assertIsNone(data)
        self.assertIn("download_failed", err)
        self.assertIn(refs.ref_sha(ref), refs.unresolved_shas())
        self.fake.fail_download, self.fake.corrupt_download = False, True
        refs._UNRESOLVED.clear()  # past the retry back-off
        self.assertEqual(refs.resolve_audio(ref), (None, "integrity_mismatch"))
        self.fake.corrupt_download = False
        refs._UNRESOLVED.clear()
        self.assertIsNotNone(refs.resolve_audio(ref)[0])
        self.assertNotIn(refs.ref_sha(ref), refs.unresolved_shas())

    def test_after_a_restart_each_object_is_downloaded_once_not_again_to_verify(self) -> None:
        audio = wav(30_000, 7)
        ref, _ = refs.store_audio(audio)
        self.new_server()
        self.fake.calls.clear()
        self.assertEqual(refs.resolve_audio(ref)[0], audio)
        again, err = refs.store_audio(audio)  # the page re-captured the audio: converting it again needs no download
        self.assertEqual((again, err), (ref, ""))
        self.assertEqual([c[0] for c in self.fake.calls], ["download"])

    def test_failed_downloads_back_off_instead_of_retrying_every_rerun(self) -> None:
        ref, _ = refs.store_audio(wav(20_000, 8))
        self.new_server()
        self.fake.fail_download = True
        self.fake.calls.clear()
        for _ in range(10):
            self.assertIsNone(refs.resolve_audio(ref)[0])
        self.assertEqual(sum(1 for c in self.fake.calls if c[0] == "download"), 1)
        self.fake.fail_download = False
        with mock.patch("music_audio_refs.time.time", return_value=refs.time.time() + refs.RESOLVE_RETRY_SECONDS + 1):
            self.assertIsNotNone(refs.resolve_audio(ref)[0])

    def test_caches_are_bounded_and_a_damaged_disk_copy_is_never_served(self) -> None:
        with mock.patch.object(refs, "MEMORY_CACHE_MAX_BYTES", 100_000), \
                mock.patch.object(refs, "DISK_CACHE_MAX_BYTES", 200_000):
            made = [refs.store_audio(wav(40_000, seed=i))[0] for i in range(8)]
            self.assertLessEqual(refs.stats()["memory_cache_bytes"], 100_000)
            disk = Path(self.tmp.name) / "audio_ref_cache"
            self.assertLessEqual(sum(p.stat().st_size for p in disk.iterdir()), 200_000)
        refs._reset_for_tests()
        last = made[-1]
        cached = refs._disk_path(refs.ref_meta(last)["storage_ref"].split("music-media/", 1)[1])
        cached.write_bytes(b"garbage")
        data, _ = refs.resolve_audio(last)
        self.assertEqual(hashlib.sha256(data).hexdigest(), refs.ref_sha(last))  # fetched again, not the bad file


class TestWorkspaceBoundary(RefsCase):
    def session_slice(self) -> dict:
        return {
            "mt_tracks": {"Guitar": b64w(wav(30_000, 1)), "Bass": None},
            "last_analysis_audio": b64w(wav(25_000, 2)),
            "_studio_page_snapshots": {
                "backing": {"_last_backing_wav": b64w(wav(60_000, 3)), "bpm": 120},
                "multitrack": {"multitrack_backing_music_wav": b64w(wav(45_000, 4)), "mt_name_Guitar": "Gtr"},
            },
        }

    def test_write_mode_replaces_every_verified_embed_and_writes_the_index(self) -> None:
        extra = self.session_slice()
        ss = {"_studio_page_snapshots": {k: dict(v) for k, v in extra["_studio_page_snapshots"].items()}}
        ss["_studio_page_snapshots"]["backing"]["_last_backing_wav"] = extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"]
        diag = refs.persist_audio_refs(extra, ss)
        self.assertEqual(diag["converted"], 4)
        self.assertTrue(refs.is_ref(extra["mt_tracks"]["Guitar"]))
        self.assertIsNone(extra["mt_tracks"]["Bass"])
        self.assertTrue(refs.is_ref(extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"]))
        self.assertEqual(extra["_studio_page_snapshots"]["backing"]["bpm"], 120)
        self.assertEqual(len(extra["_studio_page_snapshots"][refs.INDEX_PAGE]["entries"]), 4)
        self.assertTrue(refs.is_ref(ss["_studio_page_snapshots"]["backing"]["_last_backing_wav"]))  # live store too
        self.assertLess(len(repr(extra)), 6_000)

    def test_any_failure_keeps_the_embedded_audio(self) -> None:
        self.fake.fail_upload = True
        extra = self.session_slice()
        before = repr(extra["_studio_page_snapshots"]["backing"])
        diag = refs.persist_audio_refs(extra, {})
        self.assertEqual(diag["converted"], 0)
        self.assertEqual(diag["kept_embedded"], 4)
        self.assertEqual(repr(extra["_studio_page_snapshots"]["backing"]), before)
        self.assertTrue(refs.is_embedded(extra["mt_tracks"]["Guitar"]))

    def test_an_unresolved_reference_survives_the_next_save(self) -> None:
        extra = self.session_slice()
        ss: dict = {}
        refs.persist_audio_refs(extra, ss)
        ref = extra["mt_tracks"]["Guitar"]
        # A new session after a reboot: the row is applied, the download fails, the page holds no audio for Guitar.
        self.new_server()
        self.fake.fail_download = True
        from multitrack_session_persistence import decode_mt_tracks_from_persist

        ss2 = {"_studio_page_snapshots": {refs.INDEX_PAGE: extra["_studio_page_snapshots"][refs.INDEX_PAGE]},
               "mt_tracks": decode_mt_tracks_from_persist(extra["mt_tracks"])}
        self.assertIsNone(ss2["mt_tracks"]["Guitar"])
        refs.heal_audio_from_index(ss2)
        next_save = {"mt_tracks": {"Guitar": None, "Bass": None}}
        diag = refs.persist_audio_refs(next_save, ss2)
        self.assertEqual(next_save["mt_tracks"]["Guitar"], ref)
        self.assertGreaterEqual(diag["re_emitted"], 1)

    def test_a_deliberate_layer_removal_is_not_undone(self) -> None:
        extra = self.session_slice()
        ss: dict = {"_studio_page_snapshots": {}}
        refs.persist_audio_refs(extra, ss)
        self.new_server()
        self.fake.fail_download = True
        ss["mt_tracks"] = {"Guitar": None, "Bass": None}
        refs.heal_audio_from_index(ss)
        from multitrack_take_removal import clear_slot_from_caches

        clear_slot_from_caches(ss, "Guitar")
        next_save = {"mt_tracks": {"Guitar": None, "Bass": None}}
        refs.persist_audio_refs(next_save, ss)
        self.assertIsNone(next_save["mt_tracks"]["Guitar"])

    def test_references_blanked_by_an_older_version_are_healed(self) -> None:
        extra = self.session_slice()
        refs.persist_audio_refs(extra, {})
        guitar = extra["mt_tracks"]["Guitar"]
        # What an older app version saves: it read the reference as "no audio" and wrote None, but kept the index page.
        old = {"mt_tracks": {"Guitar": None, "Bass": None},
               "_studio_page_snapshots": {
                   "backing": {"_last_backing_wav": None, "bpm": 120},
                   refs.INDEX_PAGE: extra["_studio_page_snapshots"][refs.INDEX_PAGE]}}
        from multitrack_session_persistence import decode_mt_tracks_from_persist

        ss = {"_studio_page_snapshots": old["_studio_page_snapshots"], "mt_tracks": decode_mt_tracks_from_persist(old["mt_tracks"])}
        diag = refs.heal_audio_from_index(ss)
        self.assertEqual(ss["mt_tracks"]["Guitar"], refs.resolve_audio(guitar)[0])  # the take is back, as audio
        self.assertTrue(refs.is_ref(ss["_studio_page_snapshots"]["backing"]["_last_backing_wav"]))
        self.assertGreaterEqual(diag["healed_live"] + diag["healed_inline"], 3)

    def test_read_mode_keeps_embeds_but_stores_what_the_old_code_dropped(self) -> None:
        with mock.patch.dict(os.environ, {refs.MODE_ENV: "read"}):
            extra = self.session_slice()
            long_take = wav(refs.LEGACY_DROPPED_LAYER_BYTES + 10, 9)
            extra["mt_tracks"]["Bass"] = b64w(long_take)
            diag = refs.persist_audio_refs(extra, {})
            self.assertTrue(refs.is_embedded(extra["mt_tracks"]["Guitar"]))  # unchanged in read mode
            self.assertTrue(refs.is_ref(extra["mt_tracks"]["Bass"]))  # formerly silently dropped
            self.assertEqual(diag["converted"], 1)
            self.fake.fail_upload = True
            refs._reset_for_tests()
            extra2 = {"mt_tracks": {"Bass": b64w(wav(refs.LEGACY_DROPPED_LAYER_BYTES + 20, 10))}}
            refs.persist_audio_refs(extra2, {})
            self.assertTrue(refs.is_embedded(extra2["mt_tracks"]["Bass"]))  # kept, never None


class TestLegacyAndFingerprint(RefsCase):
    def test_long_layers_and_mixes_are_no_longer_dropped(self) -> None:
        from multitrack_session_persistence import encode_mixed_track_for_persist, encode_mt_tracks_for_persist

        big = wav(3_000_000)
        enc, diag = encode_mt_tracks_for_persist({"Guitar": big})
        self.assertTrue(refs.is_embedded(enc["Guitar"]))
        self.assertTrue(diag["audio_persisted"])
        mix, _ = encode_mixed_track_for_persist(wav(3_000_000, 2))
        self.assertTrue(refs.is_embedded(mix))

    def test_snapshot_decoder_resolves_references_and_still_reads_old_embeds(self) -> None:
        from studio_page_persistence import _decode_snapshot_value

        audio = wav(12_000)
        ref, _ = refs.store_audio(audio)
        self.assertEqual(_decode_snapshot_value({"x": ref, "y": b64w(audio)}), {"x": audio, "y": audio})

    def test_an_audio_only_change_changes_the_fingerprint_and_representation_does_not(self) -> None:
        from music_workspace_canonical_fingerprint import workspace_canonical_content_fingerprint as fp

        a, b = wav(20_000, 1), wav(20_000, 2)
        s1 = {"core": {"instrument": "Piano"}, "session": {"mt_tracks": {"Guitar": b64w(a)}}}
        s2 = {"core": {"instrument": "Piano"}, "session": {"mt_tracks": {"Guitar": b64w(b)}}}
        self.assertNotEqual(fp(s1), fp(s2))
        ref, _ = refs.store_audio(a)
        s3 = {"core": {"instrument": "Piano"}, "session": {"mt_tracks": {"Guitar": ref}}}
        self.assertEqual(fp(s1), fp(s3))  # converting to a reference is not a content change



class TestDeletingNeverRemovesReferencedAudio(RefsCase):
    """Deleting one saved item (recording, Tone take, mix export, Multitrack project or layer) must never remove a
    content-addressed workspace audio object: other layers, mixes, snapshots or devices may still refer to it."""

    def setUp(self) -> None:
        super().setUp()
        self.removed: list = []
        p = mock.patch.object(FakeBucket, "remove", side_effect=lambda keys: (self.removed.extend(keys),
                                                                                [self.fake.objects.pop(k, None) for k in keys]))
        p.start()
        self.addCleanup(p.stop)

    def test_the_key_shape(self) -> None:
        from media_storage import is_shared_workspace_audio as shared

        sha = "ab" * 32
        self.assertTrue(shared(f"{UID}/ariel/audio/{sha}.wav"))
        self.assertTrue(shared(f"/{UID}/ariel/audio/{sha}"))
        for key in (f"{UID}/ariel/recordings/{sha}.wav", f"{UID}/ariel/audio/notasha.wav", f"{UID}/audio/{sha}.wav",
                    f"{UID}/ariel/audio/x/{sha}.wav", f"{UID}/ariel/audio/{sha[:-1]}g.wav", ""):
            self.assertFalse(shared(key), key)

    def test_no_kind_of_deletion_removes_a_referenced_object(self) -> None:
        import media_storage as ms

        ref, err = refs.store_audio(wav(40_000, 9))
        self.assertIsNotNone(ref, err)
        sref = refs.ref_meta(ref)["storage_ref"]
        key = sref.split("supabase://music-media/", 1)[1]
        ms.delete_recording_cloud(sref)
        ms.delete_track_files({"storage_ref": sref}, session_workspace="ariel")
        ms.delete_recording_files({"recording_id": "r1", "storage_ref": sref, "workspace_id": "ariel"})
        ms.delete_mix_export_files({"export_id": "e1", "storage_ref": sref, "workspace_id": "ariel"})
        ms.delete_tone_take_files({"tone_take_id": "t1", "storage_ref": sref, "workspace_id": "ariel"})
        ms.delete_multitrack_session_files({"multitrack_id": "m1", "workspace_id": "ariel",
                                            "tracks": [{"slot": "Guitar", "storage_ref": sref}],
                                            "mix_storage_ref": sref, "backing_storage_ref": sref,
                                            "backing_versions": {"v1": {"storage_ref": sref}}})
        self.assertIn(key, self.fake.objects)
        self.assertEqual(self.removed, [])
        data, err = refs.resolve_audio(ref)
        self.assertEqual(data, wav(40_000, 9), err)

    def test_an_items_own_file_is_still_deleted(self) -> None:
        import media_storage as ms

        own = f"{UID}/ariel/recordings/r2.wav"
        self.fake.objects[own] = wav(1_000, 3)
        ms.delete_recording_cloud(f"supabase://music-media/{own}")
        self.assertEqual(self.removed, [own])
        self.assertNotIn(own, self.fake.objects)



class TestReverseMigration(RefsCase):
    """``embed`` mode: undo the migration in place, keeping every newer change and never losing audio."""

    def migrated(self):
        extra = {
            "mt_tracks": {"Guitar": b64w(wav(30_000, 1)), "Bass": b64w(wav(refs.LEGACY_DROPPED_LAYER_BYTES + 10, 5))},
            "last_analysis_audio": b64w(wav(25_000, 2)),
            "_studio_page_snapshots": {
                "backing": {"_last_backing_wav": b64w(wav(60_000, 3)), "bpm": 120},
                "multitrack": {"multitrack_backing_music_wav": b64w(wav(45_000, 4))},
            },
        }
        originals = {"Guitar": wav(30_000, 1), "analysis": wav(25_000, 2), "render": wav(60_000, 3), "mtb": wav(45_000, 4)}
        refs.persist_audio_refs(extra, {})
        self.assertEqual(len(extra["_studio_page_snapshots"][refs.INDEX_PAGE]["entries"]), 5)
        return extra, originals

    def test_embed_mode_writes_the_audio_back_and_keeps_long_layers_referenced(self) -> None:
        extra, orig = self.migrated()
        objects_before = dict(self.fake.objects)
        self.new_server()
        live = {"_studio_page_snapshots": {k: dict(v) for k, v in extra["_studio_page_snapshots"].items()}}
        with mock.patch.dict(os.environ, {refs.MODE_ENV: "embed"}):
            diag = refs.persist_audio_refs(extra, live)
        self.assertEqual(diag["re_embedded"], 4)
        snaps = extra["_studio_page_snapshots"]
        self.assertEqual(refs.embedded_bytes(snaps["backing"]["_last_backing_wav"]), orig["render"])
        self.assertEqual(refs.embedded_bytes(snaps["multitrack"]["multitrack_backing_music_wav"]), orig["mtb"])
        self.assertEqual(refs.embedded_bytes(extra["last_analysis_audio"]), orig["analysis"])
        self.assertEqual(refs.embedded_bytes(extra["mt_tracks"]["Guitar"]), orig["Guitar"])
        self.assertTrue(refs.is_ref(extra["mt_tracks"]["Bass"]))  # the old code would drop it: it stays a reference
        self.assertEqual(list(snaps[refs.INDEX_PAGE]["entries"]), [refs._pkey(("mt_tracks", "Bass"))])
        self.assertTrue(refs.is_embedded(live["_studio_page_snapshots"]["backing"]["_last_backing_wav"]))  # live store too
        self.assertEqual(self.fake.objects, objects_before)  # Storage untouched

    def test_embed_mode_keeps_a_reference_it_cannot_download(self) -> None:
        extra, _orig = self.migrated()
        self.new_server()
        self.fake.fail_download = True
        with mock.patch.dict(os.environ, {refs.MODE_ENV: "embed"}):
            diag = refs.persist_audio_refs(extra, {})
        self.assertEqual(diag["re_embedded"], 0)
        self.assertEqual(diag["refs"], 5)
        self.assertTrue(refs.is_ref(extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"]))

    def test_mode_values(self) -> None:
        for raw, want in (("write", "write"), ("EMBED", "embed"), ("read", "read"), ("", "read"), ("bogus", "read")):
            with mock.patch.dict(os.environ, {refs.MODE_ENV: raw}):
                self.assertEqual(refs.refs_mode(), want, raw)



class TestStageBPrerequisites(RefsCase):
    """Owner's Stage B conditions (2026-12-12): reversal keeps newer work and survives partial failure; identity per
    account everywhere; temporarily unavailable audio is named as such, never shown as an empty recording."""

    def migrated(self):
        extra = {
            "mt_tracks": {"Guitar": b64w(wav(30_000, 1))},
            "_studio_page_snapshots": {"backing": {"_last_backing_wav": b64w(wav(60_000, 3))},
                                       "multitrack": {"multitrack_backing_music_wav": b64w(wav(45_000, 4))}},
        }
        refs.persist_audio_refs(extra, {})
        return extra

    def test_reversal_keeps_newer_work(self) -> None:
        extra = self.migrated()
        self.new_server()
        # newer work made AFTER the migration, in the session being saved: a new layer, a new analysis, a new setting
        extra["mt_tracks"]["Keys"] = b64w(wav(33_000, 7))
        extra["last_analysis_audio"] = b64w(wav(21_000, 8))
        extra["_studio_page_snapshots"]["backing"]["bpm"] = 133
        with mock.patch.dict(os.environ, {refs.MODE_ENV: "embed"}):
            diag = refs.persist_audio_refs(extra, {})
        self.assertEqual(refs.embedded_bytes(extra["mt_tracks"]["Keys"]), wav(33_000, 7))
        self.assertEqual(refs.embedded_bytes(extra["last_analysis_audio"]), wav(21_000, 8))
        self.assertEqual(extra["_studio_page_snapshots"]["backing"]["bpm"], 133)
        self.assertEqual(refs.embedded_bytes(extra["mt_tracks"]["Guitar"]), wav(30_000, 1))
        self.assertEqual(refs.embedded_bytes(extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"]), wav(60_000, 3))
        self.assertEqual(diag["refs"], 0)

    def test_partial_failure_keeps_every_reference_it_could_not_reverse(self) -> None:
        extra = self.migrated()
        self.new_server()
        render_key = refs.ref_meta(extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"])["storage_ref"].split("music-media/")[1]
        real_download = FakeBucket.download

        def flaky(bucket, key):
            if key == render_key:
                raise RuntimeError("network down for this one object")
            return real_download(bucket, key)

        with mock.patch.object(FakeBucket, "download", flaky), mock.patch.dict(os.environ, {refs.MODE_ENV: "embed"}):
            diag = refs.persist_audio_refs(extra, {})
        self.assertEqual(diag["re_embedded"], 2)
        self.assertTrue(refs.is_ref(extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"]))  # kept, not lost
        self.assertEqual(list(extra["_studio_page_snapshots"][refs.INDEX_PAGE]["entries"]),
                         [refs._pkey((refs._SNAPSHOTS, "backing", "_last_backing_wav"))])  # the rollback gate sees it
        # the next save, once the object downloads again, finishes the reversal
        refs._reset_for_tests()
        with mock.patch.dict(os.environ, {refs.MODE_ENV: "embed"}):
            diag = refs.persist_audio_refs(extra, {})
        self.assertEqual(diag["refs"], 0)
        self.assertEqual(refs.embedded_bytes(extra["_studio_page_snapshots"]["backing"]["_last_backing_wav"]), wav(60_000, 3))

    def test_one_accounts_failed_download_never_delays_another_account(self) -> None:
        data = wav(30_000, 1)
        ref_a, _ = refs.store_audio(data)
        self.uid = OTHER_UID
        ref_b, _ = refs.store_audio(data)  # the same audio, stored separately under the other account
        self.assertNotEqual(refs.ref_meta(ref_a)["storage_ref"], refs.ref_meta(ref_b)["storage_ref"])
        self.new_server()
        self.assertEqual(refs.resolve_audio(ref_a), (None, "not_this_account_or_workspace"))  # B cannot read A's object
        self.assertEqual(refs.unresolved_shas(), frozenset())  # a refusal is not "temporarily unavailable"
        self.uid = UID
        self.fake.fail_download = True
        self.assertIsNone(refs.resolve_audio(ref_a)[0])  # A's download fails ...
        self.assertEqual(refs.unresolved_shas(), frozenset({refs.ref_sha(ref_a)}))
        self.uid = OTHER_UID
        self.fake.fail_download = False
        self.assertEqual(refs.unresolved_shas(), frozenset())  # ... which B never sees,
        self.assertEqual(refs.resolve_audio(ref_b)[0], data)  # and B's identical audio is not held back by A's back-off
        self.uid = UID
        refs._UNRESOLVED.clear()
        self.assertEqual(refs.resolve_audio(ref_a)[0], data)

    def test_signed_out_or_unresolved_account_never_uploads_or_downloads(self) -> None:
        ref, _ = refs.store_audio(wav(30_000, 1))
        self.new_server()
        for uid in ("", "local:default", "local:unresolved_account"):
            self.uid = uid
            calls = len(self.fake.calls)
            self.assertEqual(refs.store_audio(wav(31_000, 2)), (None, "account_not_resolved"))
            data, err = refs.resolve_audio(ref)
            self.assertIsNone(data)
            self.assertEqual(err, "not_this_account_or_workspace")
            self.assertEqual(len(self.fake.calls), calls, "no Storage request without an authenticated account")

    def test_unavailable_audio_is_named_and_empty_audio_is_not(self) -> None:
        extra = self.migrated()
        ss = {refs._SNAPSHOTS: {refs.INDEX_PAGE: dict(extra["_studio_page_snapshots"][refs.INDEX_PAGE])}}
        self.assertEqual(refs.unavailable_audio(ss), [])  # all fine: nothing to say
        self.new_server()
        self.fake.fail_download = True
        refs.heal_audio_from_index(ss)  # a restarted server cannot download the Guitar layer
        for page in ("backing", "multitrack"):
            for _p, v in list(refs.iter_workspace_audio({refs._SNAPSHOTS: {page: extra["_studio_page_snapshots"][page]}})):
                refs.resolve_audio(v)  # the page opens and its snapshot audio cannot be fetched
        labels = refs.unavailable_audio(ss)
        self.assertIn("Multitrack layer \u201cGuitar\u201d", labels)
        self.assertIn("the last Backing take", labels)
        self.assertIn("the Multitrack backing", labels)
        msg = refs.unavailable_audio_message(labels)
        self.assertIn("temporary", msg)
        self.assertIn("not an empty recording", msg)
        self.fake.fail_download = False
        refs._UNRESOLVED.clear()
        for _p, v in list(refs.iter_workspace_audio(extra)):
            refs.resolve_audio(v)
        self.assertEqual(refs.unavailable_audio(ss), [])  # back: the notice goes away
        self.assertEqual(refs.unavailable_audio({}), [])  # a workspace with no references never shows it

    def test_a_layer_refilled_from_its_project_take_is_not_called_unavailable(self) -> None:
        # Hosted 12-12: a saved Multitrack project's long layers exist twice, as the project's own takes and as stored
        # references. If the reference cannot be downloaded but the project restore refills the slot, the layer plays:
        # the notice must not name it, while audio that really is missing is still named.
        extra = self.migrated()
        ss = {refs._SNAPSHOTS: {refs.INDEX_PAGE: dict(extra["_studio_page_snapshots"][refs.INDEX_PAGE])}}
        self.new_server()
        self.fake.fail_download = True
        refs.heal_audio_from_index(ss)
        for _p, v in list(refs.iter_workspace_audio({refs._SNAPSHOTS: {"backing": extra["_studio_page_snapshots"]["backing"]}})):
            refs.resolve_audio(v)
        self.assertIn("Multitrack layer \u201cGuitar\u201d", refs.unavailable_audio(ss))
        ss["mt_tracks"] = {"Guitar": wav(30_000, 1)}  # the project restore put the take back from its own copy
        labels = refs.unavailable_audio(ss)
        self.assertNotIn("Multitrack layer \u201cGuitar\u201d", labels)
        self.assertIn("the last Backing take", labels)  # still genuinely unavailable: still named
        ss["mt_tracks"] = {"Guitar": None}  # an empty slot is not audio
        self.assertIn("Multitrack layer \u201cGuitar\u201d", refs.unavailable_audio(ss))


if __name__ == "__main__":
    unittest.main()
