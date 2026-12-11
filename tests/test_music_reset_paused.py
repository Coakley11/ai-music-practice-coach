"""Reset to default is paused: no button, and no way to run it - not even from a tab opened before the update."""
from __future__ import annotations

import ast
import copy
import json
import subprocess
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

import music_persistent_state as mps
import music_reset_pause as pause
import suite_cloud_state as scs
import suite_user_persistence as sup

ROOT = Path(__file__).resolve().parents[1]
#: The last version with a working Reset: what an already-open tab is still holding.
BEFORE_PAUSE = "11505e3f"


def module_before_pause(name: str) -> types.ModuleType | None:
    """The previous version of a module, loaded beside the current one (as an open session keeps it)."""
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE_PAUSE}:{name}.py"], capture_output=True)
    if r.returncode:
        return None
    module = types.ModuleType(name)
    module.__file__ = str(ROOT / f"{name}.py")
    exec(compile(r.stdout.decode("utf-8"), f"{name}@{BEFORE_PAUSE}", "exec"), module.__dict__)
    return module


class PausedReset(unittest.TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.disk = Path(folder.name) / "music_user_state.json"
        self.disk.write_text(json.dumps({"local": "copy"}), encoding="utf-8")
        self.ss = {"instrument": "Trumpet", "karaoke_queue": [{"title": "Song"}], "catalog_favorite_pick_keys": ["a"],
                   "cpl_saved_progressions": {"Only Copy": {"id": "c1"}},
                   "composer_saved_compositions": {"t": {"id": "t", "title": "Tune"}},
                   sup.reset_confirm_session_key("music"): True}
        self.before = {k: copy.deepcopy(v) for k, v in self.ss.items() if k != sup.reset_confirm_session_key("music")}
        self.cloud: list = []
        for target, name in ((scs, "clear_cloud_full_session"), (scs, "save_cloud_full_session")):
            p = mock.patch.object(target, name, side_effect=lambda *a, _n=name, **k: self.cloud.append(_n))
            p.start()
            self.addCleanup(p.stop)

    def assert_nothing_changed(self) -> None:
        self.assertEqual({k: self.ss.get(k) for k in self.before}, self.before, "the refused reset cleared the session")
        self.assertEqual(json.loads(self.disk.read_text(encoding="utf-8")), {"local": "copy"})
        self.assertEqual(self.cloud, [], "the refused reset reached the cloud")
        self.assertNotIn(sup.reset_confirm_session_key("music"), self.ss, "the old confirmation stayed open")

    def run_reset(self, sup_module, mps_module) -> None:
        st = SimpleNamespace(session_state=self.ss)
        with mock.patch.object(sup_module, "state_file_path", lambda *a, **k: self.disk), \
                mock.patch("streamlit.session_state", self.ss), self.assertRaises(pause.ResetPausedError):
            sup_module.execute_suite_reset(st, "music", mps_module.default_reset_music_session)

    def test_current_code_refuses_before_changing_anything(self) -> None:
        self.run_reset(sup, mps)
        self.assert_nothing_changed()
        self.assertEqual(self.ss["_suite_persist_invalid_warn"], pause.PAUSED_MESSAGE)

    def test_an_open_tab_holding_the_previous_functions_is_refused_too(self) -> None:
        old_sup, old_mps = module_before_pause("suite_user_persistence"), module_before_pause("music_persistent_state")
        if old_sup is None or old_mps is None:
            self.skipTest(f"commit {BEFORE_PAUSE} is not available in this checkout")
        self.assertNotIn("refuse_reset", old_mps.default_reset_music_session.__code__.co_names)
        self.run_reset(old_sup, old_mps)
        self.assert_nothing_changed()

    def test_calling_the_reset_directly_is_refused(self) -> None:
        self.ss.pop(sup.reset_confirm_session_key("music"))
        with self.assertRaises(pause.ResetPausedError):
            mps.default_reset_music_session(SimpleNamespace(session_state=self.ss))
        self.assert_nothing_changed()

    def test_other_apps_state_files_are_not_affected(self) -> None:
        for path, music in (("C:\\data\\music_user_state.json", True), ("/data/ws/ana/music_user_state.json", True),
                            ("/music/nba_user_state.json", False), ("C:\\music\\baseball_user_state.json", False)):
            self.assertEqual(pause.is_music_state_file(path), music, path)

    def test_the_app_offers_no_reset(self) -> None:
        tree = ast.parse((ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8"))
        values = [k.value for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords
                  if k.arg == "saved_session_on_reset"]
        self.assertTrue(values)
        self.assertTrue(all(isinstance(v, ast.Constant) and v.value is None for v in values))


if __name__ == "__main__":
    unittest.main()
