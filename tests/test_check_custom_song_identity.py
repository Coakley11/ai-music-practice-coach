"""The offline Custom-song checker: clean files pass, each kind of mix-up is found, and nothing is ever written."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_custom_song_identity.py"


def song(sid: str, name: str, key: str, chords: list) -> dict:
    return {"id": sid, "name": name, "original_key_center": key, "bpm": 100, "progression_style": "Pop",
            "original_sections": {"Verse": [{"chord": c, "bars": 1} for c in chords], "Chorus": []}}


BLUES = song("id-blues", "Fictional Blues", "Fm", ["Fm", "Fm6", "Db7:3|G7:1", "C7", "Fm", "Bbm7", "Bbm6", "Fm7", "C7#9", "Fm"])
CADENCE = song("id-cadence", "Fictional Cadence", "C", ["Dm7", "G7b5", "Cmaj7"])
POP = song("id-pop", "Fictional Pop", "D", ["D", "Bm", "A", "G"])


def workspace(*songs: dict, active: dict | None = None, editor: dict | None = None, **state) -> dict:
    st = {"cpl_saved_progressions": {s["name"]: copy.deepcopy(s) for s in songs}, **state}
    if active:
        st["active_song_state"] = active
    if editor:
        st["cpl_active_progression"] = copy.deepcopy(editor)
    return {"app_id": "music", "state": {"session_extra": st}}


def items(*songs: dict) -> list[dict]:
    return [{"item_type": "custom_song", "item_key": "custom_song::" + s["id"], "title": s["name"], "payload": {"progression": copy.deepcopy(s)}} for s in songs]


class TestChecker(unittest.TestCase):
    def run_on(self, *docs, flags=()) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, d in enumerate(docs):
                p = Path(tmp) / f"b{i}.json"
                p.write_text(json.dumps(d), encoding="utf-8")
                os.chmod(p, 0o444)
                paths.append(str(p))
            before = {p: Path(p).read_bytes() for p in paths}
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), *paths, "--json", *flags], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(sorted(os.listdir(tmp)), sorted(Path(p).name for p in paths), "the checker created a file")
            self.assertEqual({p: Path(p).read_bytes() for p in paths}, before)
            for p in paths:
                os.chmod(p, 0o666)
        self.assertIn(r.returncode, (0, 1, 2), r.stderr)
        return r.returncode, json.loads(r.stdout)

    def kinds(self, out: dict) -> set[str]:
        return {f["kind"] for f in out["findings"]}

    def test_clean_files(self):
        good = workspace(BLUES, CADENCE, POP, active={"pick_key": "custom::id-pop", "custom_progression_name": "Fictional Pop", "custom_home_key": "D"}, editor=POP)
        rc, out = self.run_on(good, items(BLUES, CADENCE, POP))
        self.assertEqual((rc, out["findings"]), (0, []))
        self.assertEqual(out["read"], {"workspace": 3, "saved_item": 3})

    def test_another_songs_progression_in_this_songs_key(self):
        up = {"Fm": "Cm", "Fm6": "Cm6", "Db7:3|G7:1": "Ab7:3|D7:1", "C7": "G7", "Bbm7": "Fm7", "Bbm6": "Fm6", "Fm7": "Cm7", "C7#9": "G7#9"}
        bad = song("id-cadence", "Fictional Cadence", "C", [up[e["chord"]] for e in BLUES["original_sections"]["Verse"]])
        rc, out = self.run_on(workspace(BLUES, bad, POP), items(BLUES, CADENCE, POP))
        self.assertEqual(rc, 1)
        self.assertIn("same-chords-transposed", self.kinds(out))
        self.assertIn("stores-disagree", self.kinds(out))

    def test_another_songs_key_on_this_songs_chords(self):
        rc, out = self.run_on(workspace(BLUES, song("id-cadence", "Fictional Cadence", "Fm", ["Dm7", "G7b5", "Cmaj7"])))
        self.assertEqual((rc, self.kinds(out)), (1, {"key-vs-chords"}))

    def test_one_id_two_contents_and_wrong_row(self):
        twin = song("id-pop", "Fictional Pop (2)", "D", ["Em", "A7", "D", "D"])
        rc, out = self.run_on(workspace(POP, twin))
        self.assertIn("duplicate-id", self.kinds(out))
        rows = items(POP)
        rows[0]["item_key"] = "custom_song::id-blues"
        rc, out = self.run_on(rows)
        self.assertEqual((rc, self.kinds(out)), (1, {"row-key-mismatch"}))

    def test_mixed_active_song(self):
        mixed = workspace(BLUES, CADENCE, active={"pick_key": "custom::id-blues", "custom_progression_name": "Fictional Cadence", "custom_home_key": "C"}, editor=CADENCE)
        rc, out = self.run_on(mixed)
        self.assertEqual((rc, self.kinds(out)), (1, {"active-mixed", "editor-not-active"}))

    def test_json_inside_text_and_titles_hidden(self):
        rc, out = self.run_on([{"state_json": json.dumps(workspace(BLUES, song("x", "Secret Title", "Fm", [e["chord"] for e in BLUES["original_sections"]["Verse"]])))}])
        self.assertIn("same-chords-transposed", self.kinds(out))
        self.assertNotIn("Secret", json.dumps(out))
        _, shown = self.run_on(workspace(song("x", "Secret Title", "Fm", ["Dm7", "G7", "Cmaj7"])), flags=("--names",))
        self.assertIn("Secret Title", json.dumps(shown))

    def test_nothing_found_is_not_a_pass(self):
        rc, out = self.run_on({"rows": [{"app_id": "music", "state": {}}]})
        self.assertEqual((rc, out["findings"]), (2, []))


if __name__ == "__main__":
    unittest.main()
