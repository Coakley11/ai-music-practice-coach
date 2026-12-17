"""The owner's song-identity matrix through the whole running app (AppTest on ``streamlit_music_practice_app.py``).

Catalog songs A (and two songs both titled "All of Me"), Custom songs B, C and the owner's three shapes, Composition D:
edit, save, activate, navigate, refresh and play in combinations. One process and one data folder per scenario
(``tests/custom_identity_walk.py``); after every user action each surface is compared with the owner's model
(``custom_identity_harness.problems``). A step that could not be done or measured FAILS.

Slow: about a minute per scenario. ``CID_SCENARIOS=all`` runs every scenario of the walk, ``CID_SCENARIOS=a,b`` those.
Without it, the core set below runs. Nothing is marked xfail: on d43d672a the ones in ``FAILS_ON_D43D672A`` fail.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WALK = HERE / "custom_identity_walk.py"

#: Kept as a statement of today's behaviour (a fix must empty it); not used to change any result.
FAILS_ON_D43D672A = (
    "load_B_C", "own_load_BL_TF", "refresh_on_practice", "save_after_load", "visit_custom_direct_B", "visit_own_direct_BL_TF", "visit_comp_direct_B",
)
#: Correct today and must stay correct.
GUARDS = ("songs_B_C", "load_A_C", "dup_AL_C_AJ", "compopen_B", "fresh_songs_custom", "mt_saved")


def chosen() -> list[str]:
    want = os.environ.get("CID_SCENARIOS", "").strip()
    if not want:
        return [*FAILS_ON_D43D672A, *GUARDS]
    if want != "all":
        return [n for n in want.split(",") if n]
    out = subprocess.run([sys.executable, str(WALK), "--out", tempfile.gettempdir(), "--list"], capture_output=True, text=True, encoding="utf-8")
    return out.stdout.split()


class TestSongIdentityMatrix(unittest.TestCase):
    def test_every_surface_follows_the_active_song(self) -> None:
        for name in chosen():
            with self.subTest(scenario=name), tempfile.TemporaryDirectory() as out:
                env = dict(os.environ, PYTHONIOENCODING="utf-8")
                subprocess.run([sys.executable, str(WALK), "--out", out, "--only", name], env=env, capture_output=True, timeout=1800, check=False)
                path = Path(out) / f"{name}.json"
                self.assertTrue(path.exists(), "the scenario produced no result")
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(data["error"], "")
                self.assertEqual(len(data["rows"]), len(data["steps"]))
                bad = [f"[{r['step']} @{r['page']}] {p}" for r in data["rows"] for p in r["problems"]]
                self.assertEqual(bad, [], " -> ".join(data["steps"]))


if __name__ == "__main__":
    unittest.main()
