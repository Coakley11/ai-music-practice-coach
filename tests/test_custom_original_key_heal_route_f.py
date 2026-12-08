"""The app-reachable route that makes the Original Key repair transpose a saved song.

Reproduced 2026-12-08.  Route (the app's own loader only, no Practice Key):

  1. The musician opens a Custom song whose Original Key is D.
     The Original Key selectbox commits ``cpl_original_key = "D"``.
  2. The musician opens a different saved Custom song whose Original Key is C.
     Streamlit keeps the selectbox session key across the switch.
  3. On the next script run the app shell asks
     ``resolve_custom_saved_original_key`` for the song's saved Original Key.
     That helper prefers a non-C ``cpl_original_key`` widget value over a live
     draft reading C, so it answers "D" for the C-major song.
  4. The app shell then "heals" the draft: C -> D, and TRANSPOSES the chords.

No Practice Key is involved: the musician does not have to change a key or press
the re-home button for this to happen.  The saved library record is not rewritten
by the repair itself, but the editor, the charts and the Original Key caption all
show D for a song composed in C.

``cpl_original_key_heal_is_blocked`` must refuse the repair whenever the Custom
library holds an authoritative Original Key for the live draft.
"""

from __future__ import annotations

import os
import tempfile
import unittest

os.environ.setdefault(
    "MUSIC_APP_DATA_DIR", tempfile.mkdtemp(prefix="origkey_route_f_")
)

from custom_progression_lab import (  # noqa: E402
    CPL_ACTIVE_KEY,
    CPL_SAVED_KEY,
    cpl_original_key_heal_is_blocked,
    load_saved_progression,
    set_original_key_center,
)
from creative_source_ownership_contract import (  # noqa: E402
    resolve_custom_saved_original_key,
)
from songs.music_source import (  # noqa: E402
    set_custom_source,
    snapshot_last_custom_state,
)

SONG = "Two Five One practice"
CHORDS = ["Dm7", "G7", "Cmaj7"]
TRANSPOSED_TO_D = ["Em7", "A7", "Dmaj7"]


def _blob(key: str, name: str, sid: str) -> dict:
    return {
        "name": name,
        "id": sid,
        "original_key_center": key,
        "original_sections": {
            "Verse": [{"chord": c, "bars": 1} for c in CHORDS]
        },
        "progression_style": "Latin jazz",
        "time_signature": "4/4",
        "bpm": 130,
    }


def _chords(active: dict) -> list[str]:
    return [
        str(bar.get("chord") or "")
        for bars in (active.get("original_sections") or {}).values()
        for bar in (bars or [])
    ]


def _route_f(other_key: str = "D") -> dict:
    """Open a Custom song in ``other_key``, then open the saved C-major song."""
    session: dict = {
        CPL_SAVED_KEY: {
            SONG: _blob("C", SONG, "two-five-one-practice"),
            "Some Other Song": _blob(other_key, "Some Other Song", "some-other-song"),
        },
        CPL_ACTIVE_KEY: _blob("C", SONG, "two-five-one-practice"),
        "studio_page": "custom",
    }
    set_custom_source(session)
    session[CPL_ACTIVE_KEY] = load_saved_progression(
        session[CPL_SAVED_KEY], "Some Other Song"
    )
    session["cpl_original_key"] = other_key
    snapshot_last_custom_state(session)
    session[CPL_ACTIVE_KEY] = load_saved_progression(session[CPL_SAVED_KEY], SONG)
    return session


def _app_shell_heal(session: dict) -> tuple[str, bool, bool]:
    """The app shell's own repair step, in its own order.

    Mirrors streamlit_music_practice_app.py: resolve the owned Original Key, ask
    the guard, and only then rewrite the live draft.
    """
    owned = str(resolve_custom_saved_original_key(session) or "").strip()
    live = session.get(CPL_ACTIVE_KEY)
    if not isinstance(live, dict) or not owned:
        return owned, False, False
    blocked = bool(cpl_original_key_heal_is_blocked(session, live, owned))
    center = str(live.get("original_key_center") or "").strip()
    fired = False
    if (
        center in {"", "C", "C major"}
        and owned not in {"", "C", "C major"}
        and not blocked
    ):
        session[CPL_ACTIVE_KEY] = set_original_key_center(dict(live), owned)
        fired = True
    return owned, blocked, fired


class TestOriginalKeyHealRouteF(unittest.TestCase):
    def test_route_f_really_reaches_the_repairs_preconditions(self) -> None:
        """Without this the rest of the file would prove nothing."""
        session = _route_f()
        self.assertEqual(session["cpl_original_key"], "D")
        self.assertEqual(session[CPL_ACTIVE_KEY]["original_key_center"], "C")
        self.assertEqual(
            resolve_custom_saved_original_key(session),
            "D",
            "the app's own resolver must answer D for the C-major song, or this "
            "route no longer reproduces the defect",
        )

    def test_repair_is_refused_for_the_saved_c_major_song(self) -> None:
        session = _route_f()
        owned, blocked, fired = _app_shell_heal(session)
        self.assertEqual(owned, "D")
        self.assertTrue(blocked, "the library holds C: the repair must be refused")
        self.assertFalse(fired)

    def test_draft_key_and_chords_survive_the_route(self) -> None:
        session = _route_f()
        _app_shell_heal(session)
        live = session[CPL_ACTIVE_KEY]
        self.assertEqual(live["original_key_center"], "C")
        self.assertEqual(_chords(live), CHORDS)
        self.assertNotEqual(_chords(live), TRANSPOSED_TO_D)

    def test_library_record_survives_the_route(self) -> None:
        session = _route_f()
        _app_shell_heal(session)
        record = session[CPL_SAVED_KEY][SONG]
        self.assertEqual(record["original_key_center"], "C")
        self.assertEqual(_chords(record), CHORDS)

    def test_route_is_refused_for_every_other_lingering_key(self) -> None:
        """Not a C-or-D special case: any other song's key must be refused."""
        for other in ("D", "Eb", "F#", "A", "Bb", "Bm", "G minor", "Abm"):
            with self.subTest(lingering=other):
                session = _route_f(other)
                owned, blocked, fired = _app_shell_heal(session)
                self.assertEqual(owned, other)
                self.assertTrue(blocked)
                self.assertFalse(fired)
                self.assertEqual(
                    session[CPL_ACTIVE_KEY]["original_key_center"], "C"
                )
                self.assertEqual(_chords(session[CPL_ACTIVE_KEY]), CHORDS)

    def test_an_unsaved_draft_can_still_be_recovered(self) -> None:
        """The guard must not disable recovery for a draft with no library record."""
        session = _route_f()
        session[CPL_SAVED_KEY].pop(SONG)
        owned, blocked, fired = _app_shell_heal(session)
        self.assertEqual(owned, "D")
        self.assertFalse(
            blocked, "no authoritative record exists, so recovery stays available"
        )
        self.assertTrue(fired)


if __name__ == "__main__":
    unittest.main()
