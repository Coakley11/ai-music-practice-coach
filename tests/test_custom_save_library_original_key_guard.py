# -*- coding: utf-8 -*-
"""Save to Library must refuse a contaminated Original Key - and still allow valid saves.

Measured 2026-12-08: with the live draft re-homed to D while the library record holds C,
``cpl_on_save_library_callback`` refuses and leaves
``_cpl_save_library_flash = "error: ... Original Key would change from C to D ..."``.
That guard is the last line of defence for an authoritative saved original, so it is pinned
here. The companion test checks the system has not become so strict that an ordinary,
unchanged C-major draft can no longer be saved.
"""
from __future__ import annotations

import unittest

import streamlit as st

from custom_progression_lab import (
    CPL_ACTIVE_KEY,
    CPL_SAVED_KEY,
    commit_user_original_key,
    cpl_on_save_library_callback,
    empty_cpl_sections,
)
from songs.music_source import (
    LAST_CUSTOM_STATE_KEY,
    SOURCE_CUSTOM,
    custom_pick_key_for,
)

NAME = "Two Five One practice"
UUID = "2f51aaaa-0000-4000-8000-000000000001"
FLASH = "_cpl_save_library_flash"


def _song(key: str = "C") -> dict:
    secs = empty_cpl_sections()
    secs["Verse"] = [
        {"chord": "Dm7", "bars": 2},
        {"chord": "G7", "bars": 2},
        {"chord": "Cmaj7", "bars": 2},
    ]
    return {
        "name": NAME,
        "original_key_center": key,
        "original_sections": secs,
        "progression_style": "Latin jazz",
        "user_locked_home_key": True,
        "time_signature": "4/4",
        "bpm": 130,
        "id": UUID,
    }


def _chords(blob: dict) -> list[str]:
    out: list[str] = []
    for rows in (blob.get("original_sections") or {}).values():
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("chord"):
                out.append(str(row["chord"]))
    return out


class _SaveCase(unittest.TestCase):
    def setUp(self) -> None:
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        song = _song()
        pick = custom_pick_key_for(song) or f"custom::{UUID}"
        seed = {
            CPL_ACTIVE_KEY: song,
            CPL_SAVED_KEY: {NAME: _song()},
            LAST_CUSTOM_STATE_KEY: {
                "pick_key": pick, "active": _song(), "custom_home_key": "C",
            },
            "active_music_source": SOURCE_CUSTOM,
            "active_catalog_pick_key": pick,
            "selected_song": {
                "pick_key": pick, "title": NAME, "source": "custom", "key": "C",
            },
            "instrument": "Piano",
            "studio_page": "creative",
        }
        for k, v in seed.items():
            st.session_state[k] = v

    def library(self) -> dict:
        return (st.session_state.get(CPL_SAVED_KEY) or {}).get(NAME) or {}


class TestSaveRefusesAContaminatedOriginalKey(_SaveCase):
    def test_library_c_major_survives_a_d_major_draft(self) -> None:
        commit_user_original_key(st.session_state, "D", source="selectbox")
        self.assertEqual(
            str(st.session_state[CPL_ACTIVE_KEY].get("original_key_center")), "D"
        )
        cpl_on_save_library_callback()
        self.assertEqual(str(self.library().get("original_key_center")), "C")
        self.assertEqual(_chords(self.library()), ["Dm7", "G7", "Cmaj7"])

    def test_the_refusal_is_reported_to_the_musician(self) -> None:
        commit_user_original_key(st.session_state, "D", source="selectbox")
        cpl_on_save_library_callback()
        flash = str(st.session_state.get(FLASH) or "")
        self.assertTrue(flash.startswith("error"), f"flash={flash!r}")
        self.assertIn("Original Key", flash)


class TestValidSavesAreStillAccepted(_SaveCase):
    def test_unchanged_c_major_draft_is_not_refused(self) -> None:
        """The guard must not make ordinary saving impossible."""
        cpl_on_save_library_callback()
        flash = str(st.session_state.get(FLASH) or "")
        self.assertFalse(
            flash.startswith("error"),
            f"an unchanged C-major draft was refused: {flash!r}",
        )

    def test_unchanged_draft_leaves_the_record_intact(self) -> None:
        cpl_on_save_library_callback()
        self.assertEqual(str(self.library().get("original_key_center")), "C")
        self.assertEqual(_chords(self.library()), ["Dm7", "G7", "Cmaj7"])


if __name__ == "__main__":
    unittest.main()
