# -*- coding: utf-8 -*-
"""The saved Custom Original Key is authoritative; no repair may move it.

User report 2026-12-08: "Two Five One practice" was saved in C major and later showed
Original Key D major after being practised in D. Measured on dev 7d8f6775: when the app
shell's remount repair fires it rewrites the draft's Original Key AND transposes the
stored chords (Dm7 G7 Cmaj7 -> Em7 A7 Dmaj7).

The two witnesses that existed before could not defend the song:
  * _cpl_original_key_user_choice is session-only and never persisted;
  * user_locked_home_key is stamped by set_original_key_center itself, so a wrong repair
    marks its own output as locked.
The library record is durable and is not written by the repair, so it is the authority.
"""
from __future__ import annotations

import unittest

from custom_progression_lab import (
    CPL_ACTIVE_KEY,
    CPL_ORIGINAL_KEY_USER_CHOICE,
    CPL_SAVED_KEY,
    cpl_original_key_heal_is_blocked,
    cpl_saved_library_original_key,
    empty_cpl_sections,
    set_original_key_center,
    sync_custom_workspace_practice_key,
)

UUID = "2f51aaaa-0000-4000-8000-000000000001"
NAME = "Two Five One practice"


def _song(key: str = "C", *, name: str = NAME, sid: str = UUID) -> dict:
    secs = empty_cpl_sections()
    secs["Verse"] = [
        {"chord": "Dm7", "bars": 2},
        {"chord": "G7", "bars": 2},
        {"chord": "Cmaj7", "bars": 2},
    ]
    return {
        "name": name,
        "original_key_center": key,
        "original_sections": secs,
        "progression_style": "Latin jazz",
        "user_locked_home_key": True,
        "time_signature": "4/4",
        "bpm": 130,
        "id": sid,
    }


def _chords(blob: dict) -> list[str]:
    out: list[str] = []
    for rows in (blob.get("original_sections") or {}).values():
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("chord"):
                out.append(str(row["chord"]))
    return out


def _session(in_library: bool = True, lib_key: str = "C") -> dict:
    s = {CPL_ACTIVE_KEY: _song("C")}
    if in_library:
        s[CPL_SAVED_KEY] = {NAME: _song(lib_key)}
    return s


class TestSavedLibraryKeyIsAuthority(unittest.TestCase):
    def test_repair_to_a_different_key_is_blocked_for_a_saved_song(self) -> None:
        s = _session()
        self.assertTrue(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "D"))

    def test_blocked_even_though_the_session_choice_marker_is_absent(self) -> None:
        """The reload case: the ephemeral marker is gone, the library still speaks."""
        s = _session()
        self.assertNotIn(CPL_ORIGINAL_KEY_USER_CHOICE, s)
        self.assertTrue(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "D"))

    def test_blocked_for_every_key_not_just_g_or_d(self) -> None:
        for token in ("D", "Eb", "F#", "Bm", "Abm", "G"):
            s = _session()
            with self.subTest(token=token):
                self.assertTrue(
                    cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], token)
                )

    def test_minor_key_song_is_protected_too(self) -> None:
        s = {CPL_ACTIVE_KEY: _song("Fm"), CPL_SAVED_KEY: {NAME: _song("Fm")}}
        self.assertTrue(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "Gm"))

    def test_same_key_repair_is_not_blocked(self) -> None:
        s = _session()
        self.assertFalse(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "C"))


class TestLegitimateRecoveryStillPossible(unittest.TestCase):
    def test_unsaved_draft_is_not_protected_by_the_library(self) -> None:
        """A brand-new draft has no authoring decision on record yet."""
        s = _session(in_library=False)
        self.assertEqual(cpl_saved_library_original_key(s, s[CPL_ACTIVE_KEY]), "")
        self.assertFalse(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "D"))

    def test_library_record_without_a_key_still_allows_repair(self) -> None:
        s = _session(lib_key="")
        self.assertFalse(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "D"))

    def test_title_match_naming_a_different_song_is_not_trusted(self) -> None:
        s = {
            CPL_ACTIVE_KEY: _song("C", sid="aaaa-0000"),
            CPL_SAVED_KEY: {NAME: _song("C", sid="bbbb-9999")},
        }
        self.assertEqual(cpl_saved_library_original_key(s, s[CPL_ACTIVE_KEY]), "")

    def test_generic_title_does_not_borrow_a_record(self) -> None:
        s = {
            CPL_ACTIVE_KEY: _song("C", name="My Progression", sid="zzz-1"),
            CPL_SAVED_KEY: {NAME: _song("C")},
        }
        self.assertEqual(cpl_saved_library_original_key(s, s[CPL_ACTIVE_KEY]), "")

    def test_id_match_wins_over_a_renamed_draft(self) -> None:
        s = {
            CPL_ACTIVE_KEY: _song("C", name="Renamed in the editor"),
            CPL_SAVED_KEY: {NAME: _song("C")},
        }
        self.assertEqual(cpl_saved_library_original_key(s, s[CPL_ACTIVE_KEY]), "C")


class TestTwoSavedSongsWithTheSameTitle(unittest.TestCase):
    """A title match must never import the OTHER song's key (user requirement, 12-08)."""

    def _library_with_two_namesakes(self) -> dict:
        # Same display name, different stable ids, stored under different library slots.
        first = _song("C", sid="aaaa-1111")
        second = _song("F", sid="bbbb-2222")
        return {NAME: first, f"{NAME} (2)": second}

    def test_each_namesake_resolves_to_its_own_key(self) -> None:
        for sid, expected in (("aaaa-1111", "C"), ("bbbb-2222", "F")):
            s = {
                CPL_ACTIVE_KEY: _song("C", sid=sid),
                CPL_SAVED_KEY: self._library_with_two_namesakes(),
            }
            with self.subTest(sid=sid):
                self.assertEqual(
                    cpl_saved_library_original_key(s, s[CPL_ACTIVE_KEY]), expected
                )

    def test_namesake_key_does_not_block_the_other_song(self) -> None:
        """Song bbbb (saved in F) must not be defended with song aaaa's C."""
        s = {
            CPL_ACTIVE_KEY: _song("F", sid="bbbb-2222"),
            CPL_SAVED_KEY: self._library_with_two_namesakes(),
        }
        self.assertFalse(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "F"))
        self.assertTrue(cpl_original_key_heal_is_blocked(s, s[CPL_ACTIVE_KEY], "C"))

    def test_unknown_id_sharing_a_title_is_not_trusted(self) -> None:
        s = {
            CPL_ACTIVE_KEY: _song("C", sid="cccc-3333"),
            CPL_SAVED_KEY: self._library_with_two_namesakes(),
        }
        self.assertEqual(cpl_saved_library_original_key(s, s[CPL_ACTIVE_KEY]), "")


class TestPracticeKeyNeverRewritesTheOriginal(unittest.TestCase):
    def test_practice_key_change_leaves_draft_and_library_alone(self) -> None:
        s = _session()
        sync_custom_workspace_practice_key(s, practice_key="D")
        draft = s[CPL_ACTIVE_KEY]
        self.assertEqual(str(draft.get("original_key_center")), "C")
        self.assertEqual(_chords(draft), ["Dm7", "G7", "Cmaj7"])
        self.assertEqual(
            str(s[CPL_SAVED_KEY][NAME].get("original_key_center")), "C"
        )
        self.assertEqual(_chords(s[CPL_SAVED_KEY][NAME]), ["Dm7", "G7", "Cmaj7"])


class TestDeliberateRehomeStillWorks(unittest.TestCase):
    def test_explicit_set_original_key_center_still_transposes(self) -> None:
        """The deliberate authoring operation must keep working; only repair is blocked."""
        song = set_original_key_center(_song("C"), "D")
        self.assertEqual(str(song.get("original_key_center")), "D")
        self.assertEqual(_chords(song), ["Em7", "A7", "Dmaj7"])

    def test_rehome_does_not_touch_the_library_copy(self) -> None:
        s = _session()
        s[CPL_ACTIVE_KEY] = set_original_key_center(dict(s[CPL_ACTIVE_KEY]), "D")
        self.assertEqual(
            str(s[CPL_SAVED_KEY][NAME].get("original_key_center")), "C"
        )
        self.assertEqual(_chords(s[CPL_SAVED_KEY][NAME]), ["Dm7", "G7", "Cmaj7"])


if __name__ == "__main__":
    unittest.main()
