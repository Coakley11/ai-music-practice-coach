"""Sign-in off: every browser session works in its own temporary workspace and reaches nobody else's.

Real Streamlit contexts (``tests/browser_sessions.py``), the app's own entry points, synthetic data.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import streamlit as st

from tests.browser_sessions import PRESETS, BrowserSession, isolated_server, together

STORE = {"SUITE_SUPABASE_URL": "https://synthetic.example.test", "SUITE_SUPABASE_KEY": "fake-test-key"}


def save_song(name):
    from suite_user_persistence import save_user_state

    return lambda: save_user_state("music", {"session": {"song": name, "karaoke_queue": [{"entry_id": name}]}})


def load_song():
    from suite_user_persistence import load_user_state

    return (load_user_state("music")[0].get("session") or {}).get("song")


def files_of(data: Path) -> dict[str, str]:
    return {str(p.relative_to(data)): p.read_text(encoding="utf-8") for p in data.rglob("*") if p.is_file()}


class Case(unittest.TestCase):
    ENV: dict = {}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        server = isolated_server(self.root, **self.ENV)
        self.data = server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)

    def preset_files(self):
        """Saved work of the named workspaces, so a test can prove it is neither read nor changed."""
        for ws in PRESETS:
            folder = self.data / "workspaces" / ws
            folder.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "app": "music", "state": {"session": {"song": f"private-{ws}"}}}
            (folder / "music_user_state.json").write_text(json.dumps(payload), encoding="utf-8")
            (folder / "practice_history.json").write_text(json.dumps([{"active_song": f"private-{ws}"}]), encoding="utf-8")
        return {ws: files_of(self.data / "workspaces" / ws) for ws in PRESETS}

    def assert_presets_untouched(self, before):
        self.assertEqual({ws: files_of(self.data / "workspaces" / ws) for ws in PRESETS}, before)


class TestVisitors(Case):
    def test_two_visitors_have_different_workspaces_and_do_not_see_each_others_work(self):
        a, b = BrowserSession(), BrowserSession()
        wa, wb = a.open_app(), b.open_app()
        self.assertNotEqual(wa, wb)
        for ws in (wa, wb):
            self.assertRegex(ws, r"^visitor_[0-9a-f]{32}$")
        a.run(save_song("song-of-a"))
        self.assertIsNone(b.run(load_song))
        b.run(save_song("song-of-b"))
        self.assertEqual((a.run(load_song), b.run(load_song)), ("song-of-a", "song-of-b"))

    def test_both_at_the_same_time_many_times(self):
        sessions = [BrowserSession() for _ in range(4)]
        ids = together(*[(s, lambda s=s: s.open_app()) for s in sessions])
        self.assertEqual(len(set(ids)), 4)

        def work(i):
            def go():
                for n in range(15):
                    save_song(f"{i}-{n}")()
                    if load_song() != f"{i}-{n}":
                        return f"visitor {i} read someone else's work"
                return "ok"
            return go
        self.assertEqual(together(*[(s, work(i)) for i, s in enumerate(sessions)]), ["ok"] * 4)

    def test_a_refresh_starts_empty(self):
        before = BrowserSession()
        before.open_app()
        before.run(save_song("old"))
        after = BrowserSession()  # a browser refresh is a new Streamlit session
        after.open_app()
        self.assertIsNone(after.run(load_song))

    def test_the_address_bar_cannot_choose_a_workspace(self):
        saved = self.preset_files()
        other = BrowserSession()
        other_id = other.open_app()
        other.run(save_song("song-of-other"))
        for asked in (*PRESETS, other_id, "../daniel", "..\\ariel", "%2e%2e/guest", "", "daniel/../test_user"):
            me = BrowserSession()
            mine = me.open_app(suite_workspace=asked)
            self.assertRegex(mine, r"^visitor_[0-9a-f]{32}$", asked)
            self.assertNotEqual(mine, other_id)
            self.assertIsNone(me.run(load_song), asked)
            me.run(save_song("mine"))
        self.assertEqual(other.run(load_song), "song-of-other")
        self.assert_presets_untouched(saved)

    def test_a_changed_active_workspace_value_does_not_move_the_session(self):
        saved = self.preset_files()
        other = BrowserSession()
        other_id = other.open_app()
        other.run(save_song("song-of-other"))
        me = BrowserSession()
        mine = me.open_app()
        for forged in (*PRESETS, other_id):
            def go():
                st.session_state["_suite_active_workspace_id"] = forged
                st.session_state["_suite_owned_workspace_id"] = forged
                st.session_state["_suite_visitor_workspace"] = forged if forged == other_id else st.session_state[
                    "_suite_visitor_workspace"]
                from suite_workspace import get_active_workspace_id

                return get_active_workspace_id(st), load_song(), save_song("mine")()
            active, song, _ok = me.run(go)
            self.assertNotEqual(active, forged)
            self.assertNotIn(song, ("song-of-other", f"private-{forged}"))
            if forged != other_id:
                self.assertEqual(active, mine)
        self.assertEqual(other.run(load_song), "song-of-other")
        self.assert_presets_untouched(saved)

    def test_explicit_workspace_arguments_reach_only_the_own_folder(self):
        saved = self.preset_files()
        other = BrowserSession()
        other_id = other.open_app()
        other.run(save_song("song-of-other"))
        me = BrowserSession()
        mine = me.open_app()
        own = (self.data / "workspaces" / mine).resolve()

        def paths(asked):
            from media_storage import recording_local_abs_path, workspace_contained_path, workspace_root
            from music_workspace_paths import music_data_path, workspace_media_dir
            from suite_user_persistence import state_file_path
            from suite_workspace import resolve_workspace_id, workspace_dir

            out = [workspace_dir(asked), state_file_path("music", asked), music_data_path("practice_history", asked),
                   workspace_media_dir(asked), workspace_root(asked), recording_local_abs_path(asked, "media/x.wav"),
                   workspace_dir(resolve_workspace_id(explicit=asked))]
            contained = workspace_contained_path(asked, "media/x.wav")
            return out + ([contained] if contained else [])
        for asked in (*PRESETS, other_id, "../" + other_id, "..", "/etc", "C:/Windows"):
            for path in me.run(lambda: paths(asked)):
                path = Path(path).resolve()
                self.assertTrue(path == own or own in path.parents, f"{asked!r} -> {path}")
        self.assert_presets_untouched(saved)

    def test_deleting_by_name_removes_nothing_of_anyone_else(self):
        saved = self.preset_files()
        other = BrowserSession()
        other_id = other.open_app()
        other.run(save_song("song-of-other"))
        rec = self.data / "workspaces" / other_id / "media" / "recordings" / "take.wav"
        rec.parent.mkdir(parents=True)
        rec.write_bytes(b"RIFF")
        me = BrowserSession()
        me.open_app()

        def delete_everything():
            from media_storage import delete_recording_local
            from suite_user_persistence import reset_user_state

            for ws in (*PRESETS, other_id):
                for call in (lambda: reset_user_state("nba", workspace_id=ws),
                             lambda: delete_recording_local(ws, "media/recordings/take.wav"),
                             lambda: delete_recording_local(ws, "../" + other_id + "/media/recordings/take.wav")):
                    call()
            from suite_user_persistence import state_file_path

            for ws in (*PRESETS, other_id):
                state_file_path("music", ws).unlink(missing_ok=True)
        me.run(delete_everything)
        self.assertEqual(other.run(load_song), "song-of-other")
        self.assertTrue(rec.is_file())
        self.assert_presets_untouched(saved)

    def test_practice_log_charts_lyrics_drafts_and_exercises_are_separate(self):
        saved = self.preset_files()
        a, b = BrowserSession(), BrowserSession()
        a.open_app(), b.open_app()

        def write():
            from music_coach_ami.exercise_library import _load_local, _save_local, _workspace
            from multitrack_draft_store import write_draft
            from practice_log_persistence import save_practice_logs
            from song_catalog.user_overrides import save_user_override
            from song_catalog.user_song_content import save_user_song_content

            save_practice_logs([{"date": "2026-12-14", "active_song": "song-of-a", "duration_minutes": 5}], st=st)
            save_user_override(title="All of Me", artist="A", genre="Jazz", key="C",
                               sections={"A": ["Cmaj7"]}, override_status="user_corrected")
            save_user_song_content(title="All of Me", artist="A", genre="Jazz", section_lyrics={"A": "words of a"})
            self.assertTrue(write_draft(st.session_state, "Layer 1", b"RIFF-of-a", st=st)["ok"])
            ws = _workspace(st.session_state)
            lib = _load_local(ws)
            lib["items"]["k"] = {"title": "exercise-of-a"}
            _save_local(ws, lib)

        def read():
            from music_coach_ami.exercise_library import _load_local, _workspace
            from multitrack_draft_store import read_draft
            from practice_log_persistence import load_practice_logs
            from song_catalog.user_overrides import list_user_override_keys
            from song_catalog.user_song_content import get_user_song_content

            return (len(load_practice_logs(st=st)), list_user_override_keys(), get_user_song_content("All of Me", "A") is not None,
                    read_draft(st.session_state, "Layer 1", st=st)[0], len(_load_local(_workspace(st.session_state))["items"]))
        a.run(write)
        self.assertEqual(b.run(read), (0, [], False, None, 0))
        self.assertEqual(a.run(read), (1, ["all of me|a"], True, b"RIFF-of-a", 1))
        self.assert_presets_untouched(saved)

    def test_the_catalog_one_visitor_edited_is_not_shown_to_another(self):
        from song_catalog.catalog import clear_catalog_cache, load_song_catalog

        clear_catalog_cache()
        self.addCleanup(clear_catalog_cache)
        a, b = BrowserSession(), BrowserSession()
        a.open_app(), b.open_app()
        record = a.run(lambda: load_song_catalog()[3][0])

        def edit():
            from song_catalog.user_overrides import save_user_override

            save_user_override(title=record["title"], artist=record["artist"], genre=record["genre"], key="C",
                               sections={"Edited by A": ["F#7"]}, override_status="user_corrected")

        def edited():
            row = next(r for r in load_song_catalog()[3] if (r["title"], r["artist"]) == (record["title"], record["artist"]))
            return "user_override" in row
        a.run(edit)

        def many():
            return {edited() for _ in range(5)}
        self.assertEqual(together((a, many), (b, many)), [{True}, {False}])

    def test_key_cycle_position_is_written_to_the_own_workspace(self):
        saved = self.preset_files()
        me = BrowserSession()
        mine = me.open_app()

        def go():
            from backing_key_cycle import persist_key_cycle_position

            st.session_state["_suite_active_workspace_id"] = "daniel"
            st.session_state["backing_key_cycle_enabled"] = True
            return persist_key_cycle_position(st.session_state)
        self.assertTrue(me.run(go))
        self.assertTrue((self.data / "workspaces" / mine / "music_user_state.json").is_file())
        self.assert_presets_untouched(saved)

    def test_shared_files_without_an_owner_are_neither_read_nor_written(self):
        shared = {
            self.data / "suite_active_workspace.json": {"workspace_id": "ariel"},
            self.data / "app_state.json": {"music": {"song": "private-shared", "state": {"session": {"song": "private-shared"}}}},
            self.data / "music_user_state.json": {"version": 1, "state": {"session": {"song": "private-flat"}}},
            self.data / "music_activity_fallback.json": [{"summary": "private-activity"}],
            self.data / "practice_history.json": [{"active_song": "private-log"}],
            self.root / "practice_history.json": [{"active_song": "private-log"}],
            self.root / "analysis_history.json": [{"song": "private-analysis"}],
            self.root / "ai_performance_history.json": [{"song": "private-analysis"}],
            self.root / "mission_analysis_history.json": [{"song": "private-mission"}],
        }
        for path, content in shared.items():
            path.write_text(json.dumps(content), encoding="utf-8")
        device = self.root / "data" / "music_device_id.txt"
        device.write_text("the-owners-device", encoding="utf-8")
        before = {p: p.read_bytes() for p in (*shared, device)}

        def use():
            import suite_activity_client as activity
            from ai_performance_history import load_performance_history
            from mission_analysis import load_mission_history, save_mission_history
            from music_persistent_state import get_music_device_id
            from practice_log_insights import load_analysis_history, save_analysis_history
            from practice_log_persistence import load_practice_logs
            from suite_user_persistence import load_user_state

            seen = [activity.load_local_app_state("music"), load_user_state("music")[0], load_practice_logs(st=st),
                    load_analysis_history(), load_mission_history(), load_performance_history()]
            activity.save_local_app_state("music", {"song": "mine"})
            activity.record_activity("music", "opened", summary="mine")
            save_mission_history([{"song": "mine"}])
            save_analysis_history([{"song": "mine"}])
            return seen, get_music_device_id(st), activity.load_local_app_state("music").get("song")
        a, b = BrowserSession(), BrowserSession()
        a.open_app(), b.open_app()
        seen, device_a, own_song = a.run(use)
        self.assertNotIn("private", json.dumps(seen))
        self.assertEqual(own_song, "mine")
        self.assertNotIn("the-owners-device", (device_a, b.run(use)[1]))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertFalse((self.data / "workspaces" / "_ownership_registry.json").exists())
        self.assertFalse((self.data / "workspaces" / "_active").exists())

    def test_the_last_cloud_result_of_one_visitor_is_not_shown_to_another(self):
        import custom_progression_lab as lab
        import custom_song_library as lib

        a, b = BrowserSession(), BrowserSession()

        def write():
            lib.LAST_CLOUD_MERGE["error"] = "error-of-a"
            lib.LAST_CLOUD_ALL_IDS.add("song-of-a")
            lab.LAST_CLOUD_SAVE_RESULT.update({"error": "error-of-a"})
            lab.LAST_CLOUD_DELETE_RESULT.update({"error": "error-of-a"})

        def read():
            return (lib.LAST_CLOUD_MERGE["error"], sorted(lib.LAST_CLOUD_ALL_IDS), lab.LAST_CLOUD_SAVE_RESULT["error"],
                    lab.LAST_CLOUD_DELETE_RESULT["error"])
        a.run(write)
        self.assertEqual(b.run(read), ("", [], "", ""))
        self.assertEqual(a.run(read), ("error-of-a", ["song-of-a"], "error-of-a", "error-of-a"))

    def test_no_switching_and_only_the_own_workspace_is_listed(self):
        def ask():
            import suite_workspace as sw
            from suite_workspace_registry import can_switch_workspaces, list_owned_workspace_ids, workspace_access_allowed

            return (can_switch_workspaces(session_state=st.session_state), list_owned_workspace_ids(session_state=st.session_state),
                    [p["id"] for p in sw._workspace_presets_for_session(st)],
                    [w for w in PRESETS if workspace_access_allowed(w, session_state=st.session_state)])
        me = BrowserSession()
        mine = me.open_app()
        self.assertEqual(me.run(ask), (False, (mine,), [mine], []))
        self.assertEqual(BrowserSession().run(lambda: __import__("suite_workspace_registry").can_switch_workspaces()), False)

    def test_the_temporary_id_is_not_put_into_links_labels_or_text(self):
        def ask():
            import suite_workspace as sw
            from music_resume_payload import encode_payload_b64, decode_payload_b64
            from suite_command_center_link import command_center_url
            from suite_deep_links import build_music_workstream_url
            from suite_user import get_display_name, get_user_email

            ws = sw.get_active_workspace_id(st)
            return ws, " ".join([
                command_center_url(workspace_id=ws), command_center_url(), build_music_workstream_url("practice", base_url="https://x.test"),
                sw.append_suite_workspace_param("https://x.test/?suite_workspace=" + ws, ws), sw.workspace_label(ws),
                json.dumps(decode_payload_b64(encode_payload_b64({"workspace_id": ws, "song": "x"}))),
                get_display_name(), get_user_email(), repr(dict(st.session_state).get("_suite_visitor_workspace"))])
        me = BrowserSession()
        me.open_app()
        ws, text = me.run(ask)
        self.assertRegex(ws, r"^visitor_")
        self.assertNotIn(ws[8:], text)


class TestVisitorsWithAnOwnerNamedInTheSettings(TestVisitors):
    """The same, on a deployment whose settings name an owner and a cloud store, but with sign-in off."""

    ENV = {**STORE, "SUITE_USER_ID": "daniel", "SUITE_USER_EMAIL": "owner@example.test", "MUSIC_LOCAL_SINGLE_USER": "1"}

    def test_nobody_is_admin(self):
        from suite_workspace_registry import is_admin_user

        for identity in ("coakley11", "daniel", "daniel.cohen11"):
            with mock.patch.dict("os.environ", {"SUITE_USER_ID": identity, "SUITE_USER_EMAIL": f"{identity}@example.test"}):
                me = BrowserSession()
                me.open_app(dev="1")

                def ask():
                    import suite_workspace as sw

                    st.session_state["developer_mode"] = True
                    st.session_state["_suite_auth_user_email"] = f"{identity}@example.test"
                    fake = SimpleNamespace(session_state=st.session_state, query_params={"dev": "1"})
                    sw.sync_developer_mode_session_flags(fake)
                    return (is_admin_user(session_state=st.session_state), is_admin_user(),
                            is_admin_user(external_id=identity, email=f"{identity}@example.test"),
                            sw.can_show_developer_tools(st=fake), st.session_state.get("developer_mode"))
                self.assertEqual(me.run(ask), (False, False, False, False, None), identity)

    def test_the_cloud_store_is_never_contacted(self):
        def use_everything():
            import media_storage
            import suite_account
            import suite_auth
            import suite_storage_supabase as cloud
            import suite_user
            from custom_song_library import cloud_storage_status, list_cloud_custom_songs
            from suite_activity_client import record_activity
            from suite_storage_config import cloud_storage_enabled, get_auth_api_key, get_cloud_config

            record_activity("music", "opened", summary="x", local_state={"song": "x"})
            list_cloud_custom_songs(st=st)
            for call in (lambda: suite_account.load_saved_items(app="music"), lambda: cloud.load_current_state_for_app("music"),
                         lambda: suite_account.remember_saved_item("music", "t", "k", title="x"),
                         lambda: suite_account.save_settings("music", {"a": 1}), cloud.ping, cloud.get_supabase_client,
                         lambda: suite_account.forget_saved_item("music", "t", "k"), lambda: cloud.ensure_user_row("daniel"),
                         suite_auth._create_fresh_supabase_client):
                try:
                    call()
                except Exception:
                    pass
            return (get_cloud_config(), get_auth_api_key(), cloud_storage_enabled(), media_storage._service_storage_client(),
                    media_storage._cloud_storage_enabled(), cloud_storage_status()["durable"], suite_user.account_mode(),
                    suite_user.get_account_user_id().startswith("local:visitor_"))
        me = BrowserSession()
        me.open_app()
        with mock.patch("requests.request") as http, mock.patch("requests.sessions.Session.request") as http2, \
                mock.patch("supabase.create_client") as client:
            self.assertEqual(me.run(use_everything), (None, None, False, None, False, False, "local", True))
        http.assert_not_called()
        http2.assert_not_called()
        client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
