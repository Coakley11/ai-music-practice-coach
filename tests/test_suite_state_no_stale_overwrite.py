"""No save path may silently replace newer saved work with stale, empty or lower-revision data.

Regression suite for the 2026-12-08 loss of a saved composition and the Karaoke setlist (synthetic data only):

* Fix 1 - a page/activity save never writes after a failed read, never carries, lowers or removes the stored
  workspace / revision / writer token, and only writes while the row is unchanged since its read.
* Fix 2 - a fresh session can no longer take over a row that once held a workspace; revisions never move
  backward.

Every test checks what is STORED afterwards, not only what the API reported. The fake below applies the same
PostgREST filters the real table does (eq / is.null on columns and JSON paths, upsert resolutions, the unique
(user_id, app) key), so a write the real service would refuse is refused here too.
"""
from __future__ import annotations

import copy
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import suite_storage_supabase as s

TABLE = "suite_app_current_state"
UID = "u-synthetic-1"
_MISSING = object()


class FakeStateTable:
    """In-memory ``suite_app_current_state`` behind a fake ``_request``."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.fail_gets = 0
        self.hooks: list = []
        self.log: list[tuple] = []

    def __call__(self, method, path, *, cfg=None, params=None, json_body=None, prefer="return=minimal"):
        method = str(method).upper()
        params = dict(params or {})
        self.log.append((method, path, params, copy.deepcopy(json_body), prefer))
        for hook in list(self.hooks):
            hook(self, method, path, params)
        if path != TABLE:
            return [{"id": "event"}] if method == "POST" else []
        # Same per-session read cache as the real ``_request``: GETs are served from it, writes invalidate it.
        bucket = s._read_cache_bucket()
        cache_key = s._cache_key(method, path, params)
        if method == "GET":
            if cache_key in bucket:
                self.log.append(("CACHE-HIT", path, params, None, ""))
                return copy.deepcopy(bucket[cache_key][1])
            if self.fail_gets:
                self.fail_gets -= 1
                raise RuntimeError("Supabase GET suite_app_current_state failed (503): upstream request timeout")
            rows = [copy.deepcopy(r) for r in self.rows if self._match(r, params)]
            if "limit" in params:
                rows = rows[: int(params["limit"])]
            bucket[cache_key] = (1, copy.deepcopy(rows))
            return rows
        s._invalidate_read_cache_for_table(path)
        if method == "PATCH":
            out = []
            for row in self.rows:
                if self._match(row, params):
                    row.update(copy.deepcopy(json_body))
                    out.append(copy.deepcopy(row))
            return out
        if method == "POST":
            body = copy.deepcopy(json_body)
            body.setdefault("user_id", None)
            same = [r for r in self.rows if r["app"] == body["app"] and r.get("user_id") == body.get("user_id")]
            if same:
                if "merge-duplicates" in prefer:
                    same[0].update(body)
                    return [copy.deepcopy(same[0])]
                if "ignore-duplicates" in prefer:
                    return []
                raise RuntimeError("Supabase POST suite_app_current_state failed (409): duplicate key value "
                                   "violates unique constraint")
            self.rows.append(body)
            return [copy.deepcopy(body)]
        raise AssertionError(f"unexpected method {method}")

    @staticmethod
    def _value(row: dict, path: str):
        cur = row
        for part in re.split("->>|->", path):
            if not isinstance(cur, dict) or part not in cur:
                return _MISSING
            cur = cur[part]
        return cur

    def _match(self, row: dict, params: dict) -> bool:
        for key, cond in params.items():
            if key in ("select", "limit", "order"):
                continue
            op, _, arg = str(cond).partition(".")
            val = self._value(row, key)
            if op == "eq":
                if val is _MISSING or val is None or str(val) != arg:
                    return False
            elif op == "is" and arg == "null":
                if not (val is _MISSING or val is None):
                    return False
            else:
                raise AssertionError(f"filter not modelled: {key}={cond}")
        return True


def workspace(rev: int, titles: list[str], *, setlist: list[dict] | None = None) -> dict:
    lib = {f"id-{t}": {"id": f"id-{t}", "title": t, "chords": ["Dm7", "G7", "Cmaj7"]} for t in titles}
    session: dict = {"composer_saved_compositions": copy.deepcopy(lib)}
    if setlist is not None:
        session["karaoke_queue"] = copy.deepcopy(setlist)
    return {
        "session": session,
        "composition_workspace_state": {"library": copy.deepcopy(lib)},
        "workspace_revision": rev,
        "music_workspace_state": {"workspace_revision": rev},
    }


SETLIST = [
    {"entry_id": "e-1", "title": "Synthetic Song One", "pick_key": "Rock|Synthetic Song One", "practice_key": "E"},
    {"entry_id": "e-2", "title": "Synthetic Tune A", "pick_key": "composition::id-Synthetic Tune A",
     "practice_key": "C"},
]


class StoreTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.db = FakeStateTable()
        self._t = datetime(2026, 12, 9, 6, 0, 0, tzinfo=timezone.utc)
        bucket = s._read_cache_bucket()
        bucket.clear()
        self.addCleanup(bucket.clear)
        refusals = getattr(s, "STATE_WRITE_REFUSALS", None)
        if refusals is not None:
            refusals.clear()
        for target, value in (
            ("_request", self.db),
            ("_cloud_user_id", lambda: UID),
            ("_scoped_storage_app", lambda app: app),
            ("_now_iso", self._tick),
        ):
            p = mock.patch.object(s, target, value)
            p.start()
            self.addCleanup(p.stop)

    def _tick(self) -> str:
        self._t += timedelta(seconds=1)
        return self._t.isoformat(timespec="seconds")

    # -- helpers ----------------------------------------------------------------------------------------------
    def seed(self, metrics: dict, *, app: str = "music") -> None:
        self.db.rows.append({"app": app, "user_id": UID, "page": "Home", "summary": "seed",
                             "metrics": copy.deepcopy(metrics), "updated_at": self._tick()})

    def seed_music(self, rev: int, titles: list[str], *, writer: str = "writer-A", setlist=None, **extra) -> None:
        self.seed({"full_session": workspace(rev, titles, setlist=setlist), "workspace_revision": rev,
                   "writer_session": writer, **extra})

    def row(self, app: str = "music") -> dict:
        rows = [r for r in self.db.rows if r["app"] == app]
        self.assertEqual(len(rows), 1, f"expected exactly one {app} row, found {len(rows)}")
        return rows[0]

    def titles(self, app: str = "music") -> list[str]:
        fs = self.row(app)["metrics"].get("full_session") or {}
        lib = (fs.get("session") or {}).get("composer_saved_compositions") or {}
        return sorted(d.get("title") for d in lib.values())

    def revision(self, app: str = "music") -> int:
        return s.metrics_workspace_revision(self.row(app)["metrics"])

    def cas(self, expected: int, candidate: int, titles: list[str], *, writer: str = "writer-A") -> dict:
        return s.save_current_state_conditional_cas(
            "music", page="Composition", summary="workspace save",
            metrics={"full_session": workspace(candidate, titles), "writer_session": writer},
            expected_workspace_revision=expected, candidate_workspace_revision=candidate)

    def activity(self, **metrics) -> object:
        return s.save_current_state("music", page="Songs", summary="Practice",
                                    metrics=metrics or {"song": "Synthetic Song One", "pick_key": "Rock|x"})

    def refusal_reasons(self) -> list[str]:
        return [r["reason"] for r in getattr(s, "STATE_WRITE_REFUSALS", [])]

    def run_once_before_write(self, action) -> None:
        """Run ``action`` once, just before the next PATCH/POST reaches the table (another device's save)."""
        def hook(db, method, path, params):
            if path == TABLE and method in ("PATCH", "POST"):
                db.hooks.remove(hook)
                action()
        self.db.hooks.append(hook)


class FailedReadThenActivitySave(StoreTestBase):
    def test_failed_read_skips_the_save_and_keeps_the_workspace(self) -> None:
        self.seed_music(2142, ["Synthetic Tune A", "My Composition"], setlist=SETLIST)
        before = copy.deepcopy(self.row())
        self.db.fail_gets = 1
        self.activity()
        self.assertEqual(self.row(), before, "a save after a failed read changed the stored row")
        self.assertIn("prior_read_failed", self.refusal_reasons())

    def test_december_8_sequence_cannot_restart_the_workspace(self) -> None:
        """Failed read -> page save -> a fresh session's first save. Before the fix this left revision 1 with
        only the fresh session's library (the saved composition and the setlist were gone)."""
        self.seed_music(2142, ["Synthetic Tune A", "My Composition"], setlist=SETLIST)
        self.db.fail_gets = 1
        self.activity()
        result = self.cas(0, 1, ["My Composition"], writer="fresh-session")
        self.assertFalse(result.get("accepted"))
        self.assertEqual(self.revision(), 2142)
        self.assertEqual(self.titles(), ["My Composition", "Synthetic Tune A"])
        self.assertEqual(self.row()["metrics"]["full_session"]["session"]["karaoke_queue"], SETLIST)

    def test_failed_read_inside_a_workspace_save_writes_nothing(self) -> None:
        self.seed_music(10, ["Synthetic Tune A"])
        before = copy.deepcopy(self.row())
        self.db.fail_gets = 1
        with self.assertRaises(RuntimeError):
            self.cas(10, 11, ["Synthetic Tune A", "Synthetic Tune B"])
        self.assertEqual(self.row(), before)

    def test_row_that_once_held_a_workspace_is_never_adopted(self) -> None:
        self.seed({"song": "Synthetic Song One", "workspace_revision_high_water": 2142})
        result = self.cas(0, 1, ["My Composition"], writer="fresh-session")
        self.assertFalse(result.get("accepted"))
        self.assertNotIn("full_session", self.row()["metrics"])


    def test_each_failed_read_of_a_workspace_save_is_an_outage_and_writes_nothing(self) -> None:
        for path in ("cas", "cas_merge"):
            with self.subTest(read=path):
                self.db.rows.clear()
                self.seed_music(10, ["Tune A"])
                before = copy.deepcopy(self.row())
                real, n = s._read_state_row_strict, []

                def flaky(key):
                    n.append(1)
                    if len(n) == (1 if path == "cas" else 2):
                        raise s.StateRowReadError("state row read failed: Supabase GET failed (503)")
                    return real(key)
                with mock.patch.object(s, "_read_state_row_strict", flaky), self.assertRaises(s.StateRowReadError):
                    self.cas(10, 11, ["Tune A", "Edit"])
                self.assertEqual(s.STATE_WRITE_REFUSALS[-1]["path"], path)
                self.assertEqual(self.row(), before)

    def test_an_outage_is_not_reported_as_another_devices_save(self) -> None:
        """The user is told to reload and merge after a conflict; after an outage they only need to retry."""
        import suite_cloud_state as scs
        import suite_storage_config as cfg
        from music_device_applied_revision import set_device_applied_revision_from_authoritative_hydrate

        ss: dict = {}
        set_device_applied_revision_from_authoritative_hydrate(ss, 100, stage="hydrate")
        self.seed_music(100, ["Tune A"])
        before = copy.deepcopy(self.row())
        with mock.patch("streamlit.session_state", ss), mock.patch.object(scs, "_scoped_storage_app_key", lambda a: "music"), \
                mock.patch.object(scs, "_cloud_storage_app_id", lambda a: "music"), \
                mock.patch.object(cfg, "cloud_storage_enabled", lambda *a, **k: True), \
                mock.patch.object(cfg, "get_cloud_config", lambda *a, **k: object()):
            self.db.fail_gets = 99
            result = scs.save_cloud_full_session("music", workspace(101, ["Tune A", "Edit"]))
            self.assertFalse(result)
            self.assertEqual((result.failure_stage, result.stale_write_blocked), ("supabase_http_error", False))
            self.assertFalse(ss.get("_suite_workspace_conflict_detected"))
            self.assertEqual(self.row(), before)
            self.db.fail_gets = 0
            self.assertTrue(scs.save_cloud_full_session("music", workspace(101, ["Tune A", "Edit"])))
        self.assertEqual((self.revision(), self.titles()), (101, ["Edit", "Tune A"]))


class TwoDevicesConcurrently(StoreTestBase):
    def test_page_save_racing_a_workspace_save_keeps_the_newer_workspace(self) -> None:
        """Desktop page save reads revision 100; the phone saves 101; the desktop write lands last."""
        self.seed_music(100, ["Synthetic Tune A"])
        self.run_once_before_write(
            lambda: self.assertTrue(self.cas(100, 101, ["Synthetic Tune A", "Phone Song"], writer="phone")["accepted"]))
        self.activity(song="Desktop Pick")
        self.assertEqual(self.revision(), 101, "the page save moved the workspace revision backward")
        self.assertEqual(self.titles(), ["Phone Song", "Synthetic Tune A"])
        self.assertEqual(self.row()["metrics"].get("song"), "Desktop Pick")  # the page save still landed (retry)
        self.assertEqual(self.row()["metrics"].get("writer_session"), "phone")

    def test_two_workspace_saves_from_one_revision_only_one_wins(self) -> None:
        self.seed_music(100, ["Synthetic Tune A"])
        self.assertTrue(self.cas(100, 101, ["Synthetic Tune A", "Phone Song"], writer="phone")["accepted"])
        self.assertFalse(self.cas(100, 101, ["Synthetic Tune A", "Desktop Song"], writer="desktop")["accepted"])
        self.assertEqual(self.titles(), ["Phone Song", "Synthetic Tune A"])


class PhoneNewerThanDesktop(StoreTestBase):
    def test_older_desktop_cannot_replace_the_phone_workspace(self) -> None:
        self.seed_music(100, ["Synthetic Tune A"])
        self.assertTrue(self.cas(100, 101, ["Synthetic Tune A", "Phone Song"], writer="phone")["accepted"])
        self.assertFalse(self.cas(100, 101, ["Synthetic Tune A"], writer="desktop")["accepted"])
        self.activity(song="Desktop Pick")
        self.assertEqual(self.revision(), 101)
        self.assertEqual(self.titles(), ["Phone Song", "Synthetic Tune A"])

    def test_a_cached_read_cannot_carry_an_old_workspace(self) -> None:
        """This session cached the row at revision 100; the phone then saved 101 from another server process."""
        self.seed_music(100, ["Synthetic Tune A"])
        stale = [copy.deepcopy(self.row())]
        bucket = s._read_cache_bucket()
        for params in (
            {"select": "metrics", "app": "eq.music", "user_id": f"eq.{UID}"},
            {"select": "metrics,updated_at", "app": "eq.music", "limit": "2", "user_id": f"eq.{UID}"},
            {"select": "metrics", "app": "eq.music", "limit": "1", "user_id": f"eq.{UID}"},
        ):
            bucket[s._cache_key("GET", TABLE, params)] = (1, copy.deepcopy(stale))
        newer = workspace(101, ["Synthetic Tune A", "Phone Song"])
        self.row()["metrics"] = {"full_session": newer, "workspace_revision": 101, "writer_session": "phone"}
        self.row()["updated_at"] = self._tick()
        self.activity(song="Desktop Pick")
        self.assertEqual(self.revision(), 101)
        self.assertEqual(self.titles(), ["Phone Song", "Synthetic Tune A"])


class BackwardRevision(StoreTestBase):
    def test_workspace_save_numbered_below_the_stored_revision_is_refused(self) -> None:
        self.seed_music(101, ["Synthetic Tune A", "Phone Song"])
        result = self.cas(101, 100, ["Synthetic Tune A"])
        self.assertFalse(result["accepted"])
        self.assertEqual(self.revision(), 101)
        self.assertEqual(self.titles(), ["Phone Song", "Synthetic Tune A"])

    def test_page_save_cannot_set_the_revision(self) -> None:
        self.seed_music(101, ["Synthetic Tune A"])
        self.activity(song="x", workspace_revision=100)
        self.assertEqual(self.revision(), 101)
        self.assertEqual(self.row()["metrics"]["workspace_revision"], 101)

    def test_music_workspace_is_never_written_without_compare_and_swap(self) -> None:
        self.seed_music(101, ["Synthetic Tune A"])
        before = copy.deepcopy(self.row())
        s.save_current_state("music", page="x", summary="x", metrics={"full_session": workspace(102, [])})
        self.assertEqual(self.row(), before)
        self.assertIn("workspace_save_requires_cas", self.refusal_reasons())

    def test_apps_without_compare_and_swap_refuse_an_older_workspace(self) -> None:
        self.seed({"full_session": {"portfolio": "v5"}, "workspace_revision": 5}, app="investment")
        s.save_current_state("investment", metrics={"full_session": {"portfolio": "v4"}, "workspace_revision": 4})
        self.assertEqual(self.row("investment")["metrics"]["full_session"], {"portfolio": "v5"})
        s.save_current_state("investment", metrics={"full_session": {"portfolio": "v6"}, "workspace_revision": 6})
        self.assertEqual(self.row("investment")["metrics"]["full_session"], {"portfolio": "v6"})
        self.assertEqual(self.row("investment")["metrics"]["workspace_revision"], 6)


class StaleClientRestoringOlderLibrary(StoreTestBase):
    def test_session_hydrated_from_an_old_copy_cannot_restore_it(self) -> None:
        self.seed_music(1456, ["My Composition", "Synthetic Tune A"])
        self.assertFalse(self.cas(1400, 1401, ["My Composition"], writer="old-tab")["accepted"])
        self.assertFalse(self.cas(0, 1, ["My Composition"], writer="old-tab")["accepted"])
        self.assertEqual(self.revision(), 1456)
        self.assertEqual(self.titles(), ["My Composition", "Synthetic Tune A"])


class SurvivesRestartAndHydrationFailure(StoreTestBase):
    def test_workspace_survives_failed_startup_reads_and_a_restart(self) -> None:
        self.seed_music(50, ["Synthetic Tune A", "Synthetic Tune B"], setlist=SETLIST)
        self.db.fail_gets = 3
        for song in ("one", "two", "three"):
            self.activity(song=song)
        s._read_cache_bucket().clear()  # restart: a new server process
        state = s.load_current_state_for_app("music")
        fs = state["metrics"]["full_session"]
        self.assertEqual(sorted(d["title"] for d in fs["session"]["composer_saved_compositions"].values()),
                         ["Synthetic Tune A", "Synthetic Tune B"])
        self.assertEqual(fs["session"]["karaoke_queue"], SETLIST)
        self.assertEqual(s.metrics_workspace_revision(state["metrics"]), 50)
        self.activity(song="after restart")
        self.assertEqual(self.titles(), ["Synthetic Tune A", "Synthetic Tune B"])
        self.assertEqual(self.row()["metrics"]["song"], "after restart")


class FirstSave(StoreTestBase):
    def test_first_save_into_an_empty_workspace_inserts(self) -> None:
        result = self.cas(0, 1, ["Synthetic Tune A"])
        self.assertTrue(result["accepted"])
        self.assertEqual(self.revision(), 1)
        self.assertEqual(self.titles(), ["Synthetic Tune A"])

    def test_first_save_adopts_a_row_made_by_page_saves(self) -> None:
        self.activity(song="Synthetic Song One")
        self.assertNotIn("full_session", self.row()["metrics"])
        result = self.cas(0, 1, ["Synthetic Tune A"])
        self.assertTrue(result["accepted"])
        self.assertEqual(result["write_mode"], "adopt_metadata_row")
        self.assertEqual(self.titles(), ["Synthetic Tune A"])
        self.assertEqual(self.row()["metrics"]["song"], "Synthetic Song One")

    def test_two_first_page_saves_leave_one_row_with_both(self) -> None:
        def other_session_creates_row():
            self.db.rows.append({"app": "music", "user_id": UID, "page": "Home", "summary": "",
                                 "metrics": {"focus": "other device"}, "updated_at": self._tick()})
        self.run_once_before_write(other_session_creates_row)
        self.activity(song="Synthetic Song One")
        self.assertEqual(self.row()["metrics"].get("focus"), "other device")
        self.assertEqual(self.row()["metrics"].get("song"), "Synthetic Song One")


class RetryAfterConflict(StoreTestBase):
    def test_page_save_retries_after_another_device_saved(self) -> None:
        self.seed_music(100, ["Synthetic Tune A"])

        def other_device_page_save():
            self.row()["metrics"]["focus"] = "other device"
            self.row()["updated_at"] = self._tick()
        self.run_once_before_write(other_device_page_save)
        result = self.activity(song="Desktop Pick")
        self.assertTrue(result["accepted"])
        self.assertEqual(result["attempts"], 2)
        metrics = self.row()["metrics"]
        self.assertEqual((metrics["focus"], metrics["song"]), ("other device", "Desktop Pick"))
        self.assertEqual(self.titles(), ["Synthetic Tune A"])

    def test_retries_are_bounded_and_logged(self) -> None:
        self.seed_music(100, ["Synthetic Tune A"])

        def always_changes(db, method, path, params):
            if path == TABLE and method == "PATCH":
                self.row()["updated_at"] = self._tick()
        self.db.hooks.append(always_changes)
        result = self.activity(song="Desktop Pick")
        self.assertFalse(result["accepted"])
        self.assertEqual(result["reason"], "conflict_retries_exhausted")
        self.assertIn("conflict_retries_exhausted", self.refusal_reasons())
        self.assertNotIn("song", self.row()["metrics"])
        self.assertEqual(self.titles(), ["Synthetic Tune A"])


class PreservesUnrelatedFields(StoreTestBase):
    def test_page_save_changes_only_its_own_fields(self) -> None:
        self.seed_music(321, ["Synthetic Tune A", "Synthetic Tune B"], setlist=SETLIST,
                        song="Old Pick", custom_flag={"nested": [1, 2, {"x": "y"}]}, practice_minutes=30)
        before = copy.deepcopy(self.row()["metrics"])
        self.activity(song="New Pick", pick_key="Rock|New Pick")
        after = self.row()["metrics"]
        self.assertEqual(json.dumps(after["full_session"], sort_keys=True),
                         json.dumps(before["full_session"], sort_keys=True))
        for key, value in before.items():
            if key != "song":
                self.assertEqual(after[key], value, f"page save changed unrelated field {key!r}")
        self.assertEqual((after["song"], after["pick_key"]), ("New Pick", "Rock|New Pick"))
        self.assertEqual(after.get("workspace_revision_high_water"), 321)


if __name__ == "__main__":
    unittest.main()
