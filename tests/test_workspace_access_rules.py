"""Who may use which workspace: sign-in on (enforced on the server), the modes, the notice and folder clean-up."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import streamlit as st

from tests.browser_sessions import PRESETS, BrowserSession
from tests.test_visitors_are_isolated import STORE, Case, files_of, load_song, save_song

UID_OWNER = "6cfe63ee-4323-4e14-abd4-3ecd504c0789"
UID_B = "95a54d11-aaaa-4bbb-8ccc-0123456789ab"
UID_C = "11111111-2222-4333-8444-555555555555"
OWN_B = "u" + UID_B.replace("-", "")[:20]
OWN_C = "u" + UID_C.replace("-", "")[:20]
REPO = Path(__file__).resolve().parents[1]


def signed_in(uid: str, email: str = "someone@example.test") -> BrowserSession:
    import suite_auth

    s = BrowserSession()
    s.run(lambda: suite_auth._apply_authenticated_user(st.session_state, SimpleNamespace(id=uid, email=email)))
    return s


def ids_seen(session: BrowserSession):
    def ask():
        from suite_workspace import get_active_workspace_id
        from suite_workspace_registry import list_owned_workspace_ids

        return get_active_workspace_id(st), list_owned_workspace_ids(session_state=st.session_state)
    return session.run(ask)


class TestSignInOn(Case):
    ENV = {"SUITE_AUTH_ENABLED": "1", "SUITE_ADMIN_USER_IDS": UID_OWNER,
           "SUITE_PERSONAL_ACCOUNTS": json.dumps({UID_OWNER: "daniel"}), "SUITE_USER_ID": "daniel",
           "SUITE_USER_EMAIL": "coakley11@example.test", "MUSIC_LOCAL_SINGLE_USER": "1"}

    def test_a_signed_out_session_has_no_workspace_and_leaves_no_file(self):
        saved = self.preset_files()
        before = files_of(self.data)
        for query in ({}, {"suite_workspace": "daniel"}, {"suite_workspace": OWN_B}):
            me = BrowserSession()
            me.open_app(**query)

            def ask():
                from media_storage import recording_local_abs_path
                from music_workspace_paths import music_data_path
                from suite_user_persistence import load_user_state, save_user_state, state_file_path
                from suite_workspace import workspace_dir
                from suite_workspace_registry import can_switch_workspaces, is_admin_user, workspace_access_allowed

                st.session_state["_suite_active_workspace_id"] = "daniel"
                st.session_state["_suite_owned_workspace_id"] = "daniel"
                for ws in (None, "daniel", OWN_B):
                    for call in (lambda: workspace_dir(ws), lambda: state_file_path("music", ws),
                                 lambda: music_data_path("practice_history", ws), lambda: load_user_state("music"),
                                 lambda: recording_local_abs_path(ws, "media/x.wav"),
                                 lambda: save_user_state("music", {"a": 1}, workspace_id=ws)):
                        with self.assertRaises(PermissionError):
                            call()
                return (can_switch_workspaces(session_state=st.session_state), is_admin_user(session_state=st.session_state),
                        [w for w in (*PRESETS, OWN_B) if workspace_access_allowed(w, session_state=st.session_state)])
            self.assertEqual(me.run(ask), (False, False, []))
            self.assertEqual(ids_seen(me)[1], ())
            self.assertNotIn(ids_seen(me)[0], PRESETS)
        self.assertEqual(files_of(self.data), before)
        self.assert_presets_untouched(saved)

    def test_a_member_works_in_their_own_workspace_only(self):
        saved = self.preset_files()
        b, c = signed_in(UID_B), signed_in(UID_C)
        for s, own in ((b, OWN_B), (c, OWN_C)):
            s.open_app(suite_workspace="daniel")
            self.assertEqual(ids_seen(s), (own, (own,)))
        c.run(save_song("song-of-c"))
        b.run(save_song("song-of-b"))

        def reach():
            from backing_key_cycle import persist_key_cycle_position
            from media_storage import delete_recording_local, recording_local_abs_path, workspace_contained_path
            from music_workspace_paths import music_data_path
            from suite_user_persistence import reset_user_state, save_user_state, state_file_path
            from suite_workspace import resolve_workspace_id, workspace_dir

            for ws in (*PRESETS, OWN_C, "../" + OWN_C):
                for call in (lambda: workspace_dir(ws), lambda: state_file_path("music", ws),
                             lambda: resolve_workspace_id(explicit=ws), lambda: music_data_path("practice_history", ws),
                             lambda: recording_local_abs_path(ws, "x.wav"), lambda: workspace_contained_path(ws, "x.wav"),
                             lambda: delete_recording_local(ws, "music_user_state.json"),
                             lambda: save_user_state("music", {"a": 1}, workspace_id=ws),
                             lambda: reset_user_state("music", workspace_id=ws)):
                    with self.assertRaises(PermissionError, msg=ws):
                        call()
                st.session_state["_suite_active_workspace_id"] = ws
                st.session_state["_suite_owned_workspace_id"] = ws
                st.session_state["backing_key_cycle_enabled"] = True
                self.assertEqual(resolve_workspace_id(), OWN_B)
                self.assertEqual(load_song(), "song-of-b")
                persist_key_cycle_position(st.session_state)
        b.run(reach)
        self.assertEqual(c.run(load_song), "song-of-c")
        self.assert_presets_untouched(saved)

    def test_admin_keeps_the_admin_workspaces_and_tools(self):
        owner = signed_in(UID_OWNER, "owner@example.test")
        self.assertEqual(owner.open_app(), "daniel")
        self.assertEqual(ids_seen(owner), ("daniel", PRESETS))

        def ask():
            import suite_workspace as sw
            from suite_user_persistence import state_file_path
            from suite_workspace_registry import can_switch_workspaces, is_admin_user

            sw.set_active_workspace_id(st, "ariel")
            fake = SimpleNamespace(session_state=st.session_state, query_params={"dev": "1"})
            return (is_admin_user(session_state=st.session_state), can_switch_workspaces(session_state=st.session_state),
                    state_file_path("music").parent.name, sw.can_show_developer_tools(st=fake))
        self.assertEqual(owner.run(ask), (True, True, "ariel", True))
        self.assertEqual(signed_in(UID_B, "coakley11@example.test").run(
            lambda: __import__("suite_workspace_registry").is_admin_user(session_state=st.session_state)), False)

    def test_cloud_keys_are_refused_when_they_cannot_be_checked(self):
        import suite_storage_supabase as cloud

        b = signed_in(UID_B)
        self.assertEqual(b.run(lambda: cloud._enforce_owned_app_key(f"music__{OWN_B}")), f"music__{OWN_B}")
        for key in ("music", "music__ariel", f"music__{OWN_C}"):
            with self.assertRaises(PermissionError):
                b.run(lambda: cloud._enforce_owned_app_key(key))
        with mock.patch.dict(sys.modules, {"suite_auth": None}), self.assertRaises(PermissionError):
            b.run(lambda: cloud._enforce_owned_app_key(f"music__{OWN_B}"))

    def test_the_shared_files_of_the_old_app_do_not_reach_a_new_account(self):
        (self.data / "app_state.json").write_text(json.dumps({"music": {"song": "private", "state": {"session": {"song": "private"}}}}))
        b = signed_in(UID_B)
        b.open_app()

        def ask():
            from suite_activity_client import load_local_app_state

            return load_local_app_state("music"), load_song()
        self.assertEqual(b.run(ask), ({}, None))

    def test_an_old_media_row_without_a_workspace_does_not_break_the_page(self):
        """Such a row names the default workspace, which an ordinary account does not own."""
        from media_storage import mix_export_playback_status, tone_take_playback_status

        self.preset_files()
        wav = self.data / "workspaces" / "daniel" / "media" / "x.wav"
        wav.parent.mkdir(parents=True)
        wav.write_bytes(b"RIFF")
        b = signed_in(UID_B)
        for check in (tone_take_playback_status, mix_export_playback_status):
            self.assertEqual(b.run(lambda: check({"local_path": "media/x.wav"})), "metadata_only", check.__name__)

    def test_no_notice_and_no_visitor_workspace(self):
        import suite_workspace_access as access

        b = signed_in(UID_B)
        self.assertFalse(b.run(lambda: access.render_temporary_work_notice(st)))
        self.assertFalse(b.run(lambda: access.signed_out(st)))
        self.assertTrue(BrowserSession().run(lambda: access.signed_out(st)))


class TestModes(Case):
    def mode(self, **env):
        import suite_storage_config
        import suite_workspace_access as access

        with mock.patch.dict(os.environ, env):
            suite_storage_config.reset_cloud_config_cache()
            try:
                return access.access_mode(), suite_storage_config.cloud_identity_misconfigured()
            finally:
                suite_storage_config.reset_cloud_config_cache()

    def test_isolated_unless_signed_in_or_explicitly_local(self):
        on = {"SUITE_AUTH_ENABLED": "1"}
        local = {"MUSIC_LOCAL_SINGLE_USER": "1"}
        self.assertEqual(self.mode(), ("visitor", False))
        self.assertEqual(self.mode(**STORE), ("visitor", True))
        self.assertEqual(self.mode(**STORE, SUITE_AUTH_ENABLED="flase"), ("visitor", True))
        self.assertEqual(self.mode(**STORE, **on), ("account", False))
        self.assertEqual(self.mode(**on), ("account", False))
        self.assertEqual(self.mode(**local), ("local", False))
        self.assertEqual(self.mode(**local, **STORE), ("visitor", True))
        self.assertEqual(self.mode(**local, **on), ("account", False))
        self.assertEqual(self.mode(MUSIC_LOCAL_SINGLE_USER="0"), ("visitor", False))

    def test_the_local_opt_in_is_ignored_on_community_cloud(self):
        import suite_storage_config as config

        for folder, expected in (("/mount/src/ai-music-practice-coach", "visitor"), ("/mount/srcs/app", "local")):
            with mock.patch.object(config, "_APP_DIR", Path(folder)):
                self.assertEqual(self.mode(MUSIC_LOCAL_SINGLE_USER="1")[0], expected, folder)

    def test_checks_that_fail_count_as_the_closed_answer(self):
        import suite_auth
        import suite_storage_config as config

        with mock.patch.object(config, "_configured_cloud_config", side_effect=RuntimeError("x")):
            self.assertTrue(config.cloud_identity_misconfigured())
            self.assertIsNone(config.get_cloud_config())
            self.assertFalse(config.cloud_storage_enabled())
        with mock.patch.object(suite_auth, "is_auth_enabled", side_effect=RuntimeError("x")):
            self.assertEqual(self.mode(MUSIC_LOCAL_SINGLE_USER="1")[0], "visitor")
            with mock.patch.dict(os.environ, STORE):
                config.reset_cloud_config_cache()
                self.assertIsNone(config.get_cloud_config())
                self.assertIsNone(config.get_auth_api_key())

    def test_cloud_keys_are_refused_while_the_store_is_off(self):
        import suite_storage_config
        import suite_storage_supabase as cloud

        with mock.patch.dict(os.environ, STORE):
            suite_storage_config.reset_cloud_config_cache()
            with self.assertRaises(PermissionError):
                BrowserSession().run(lambda: cloud._enforce_owned_app_key("music"))

    def test_local_single_user_keeps_the_persistent_workspace(self):
        with mock.patch.dict(os.environ, {"MUSIC_LOCAL_SINGLE_USER": "1"}):
            a = BrowserSession()
            self.assertEqual(a.open_app(), "daniel")
            a.run(save_song("kept"))
            again = BrowserSession()
            self.assertEqual(again.open_app(suite_workspace="guest"), "guest")
            self.assertEqual(again.open_app(suite_workspace="daniel"), "daniel")
            self.assertEqual(again.run(load_song), "kept")
            self.assertTrue((self.data / "suite_active_workspace.json").is_file())
            from suite_workspace_registry import is_admin_user

            with mock.patch.dict(os.environ, {"SUITE_USER_EMAIL": "coakley11@example.test", "SUITE_USER_ID": "coakley11"}):
                self.assertFalse(a.run(lambda: is_admin_user(session_state=st.session_state)))

    def test_work_outside_a_session_has_no_workspace(self):
        """A background thread of the running server belongs to nobody, so it opens no folder."""
        from suite_workspace import resolve_workspace_id, workspace_dir

        seen = {}

        def background():
            seen["active"] = resolve_workspace_id()
            for ws in (None, "daniel"):
                try:
                    workspace_dir(ws)
                except PermissionError:
                    seen[ws] = "refused"
        with mock.patch("streamlit.runtime.Runtime.exists", return_value=True):
            t = threading.Thread(target=background)
            t.start()
            t.join(30)
        self.assertEqual(seen, {"active": "signed_out", None: "refused", "daniel": "refused"})

    def test_ids_are_random_server_made_objects(self):
        import suite_workspace_access as access

        ids = {access.VisitorWorkspaceToken().workspace_id for _ in range(200)}
        self.assertEqual(len(ids), 200)
        self.assertTrue(all(access.is_visitor_workspace_id(i) for i in ids))
        token = access.VisitorWorkspaceToken()
        self.assertNotIn(token.workspace_id[8:], f"{token} {token!r} {json.dumps({'t': token}, default=str)}")
        for bad in ("visitor_", "visitor_" + "g" * 32, "visitor_" + "a" * 31, "visitor_" + "a" * 33, "visitor_" + "a" * 32 + "\n",
                    "../visitor_" + "a" * 32, "VISITOR_" + "a" * 32, None, "daniel"):
            self.assertFalse(access.is_visitor_workspace_id(bad), repr(bad))


class TestNotice(Case):
    def test_words_and_when(self):
        import suite_workspace_access as access

        fake = mock.Mock()
        self.assertTrue(access.render_temporary_work_notice(fake))
        fake.warning.assert_called_once_with(access.TEMPORARY_WORK_NOTICE)
        for word in ("Cloud saving is off", "sign-in is not set up", "temporary", "lost when you refresh", "close the tab",
                     "server restarts"):
            self.assertIn(word, access.TEMPORARY_WORK_NOTICE)
        with mock.patch.dict(os.environ, {"MUSIC_LOCAL_SINGLE_USER": "1"}):
            self.assertFalse(access.render_temporary_work_notice(mock.Mock()))

    def test_the_app_shows_it_once_after_the_sign_in_gate(self):
        source = (REPO / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("render_temporary_work_notice(st)"), 1)
        self.assertLess(source.index("apply_suite_auth_gate(st)"), source.index("render_temporary_work_notice(st)"))
        self.assertLess(source.index("if signed_out(st):"), source.index("# GLOBAL CONSTANTS + SONG CATALOG"))


class TestFolderCleanup(Case):
    def folder(self, name, *, age=0.0, size=10, session=""):
        f = self.data / "workspaces" / name
        f.mkdir(parents=True)
        (f / "work.json").write_bytes(b"x" * size)
        (f / ".visitor_session").write_text(json.dumps({"session": session}))
        old = time.time() - age
        for p in (f / "work.json", f / ".visitor_session", f):
            os.utime(p, (old, old))
        return f

    def clean(self, *, active=(), own=""):
        import suite_workspace_access as access

        with mock.patch.object(access, "_session_active", side_effect=lambda s: s in active):
            return set(access.cleanup_visitor_folders(own=own, force=True))

    def test_only_old_folders_of_visitors_who_left(self):
        hour = 3600
        v = ["visitor_" + c * 32 for c in "abcdef"]
        gone = self.folder(v[0], age=3 * hour)
        self.folder(v[1], age=1 * hour)                       # inside the grace time
        self.folder(v[2], age=30 * hour, session="open-tab")  # still connected
        self.folder(v[3], age=30 * hour)                      # the one asking
        others = ["daniel", "guest", "visitor_abc", "visitor_" + "a" * 33, "visitor_" + "A" * 31 + "g", "_active",
                  "xvisitor_" + "a" * 32, OWN_B]
        for name in others:
            self.folder(name, age=90 * hour)
        self.assertEqual(self.clean(active={"open-tab"}, own=v[3]), {v[0]})
        self.assertFalse(gone.exists())
        for name in (*v[1:4], *others):
            self.assertTrue((self.data / "workspaces" / name / "work.json").is_file(), name)

    def test_links_are_not_followed(self):
        target = self.folder("daniel", age=0)
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_text("keep")
        link = self.data / "workspaces" / ("visitor_" + "a" * 32)
        inner = self.folder("visitor_" + "b" * 32, age=99999)

        def make_link(at, to):
            try:
                os.symlink(to, at, target_is_directory=True)
            except OSError:
                if os.name != "nt":
                    raise
                subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(to)], check=True, capture_output=True)
        make_link(link, target)
        make_link(inner / "shortcut", outside)
        old = time.time() - 99999
        os.utime(inner, (old, old))
        self.assertEqual(self.clean(), {inner.name})
        self.assertTrue((target / "work.json").is_file())
        self.assertTrue((outside / "keep.txt").is_file())

    def test_the_total_is_bounded(self):
        import suite_workspace_access as access

        names = ["visitor_" + f"{i:032x}" for i in range(6)]
        for i, name in enumerate(names):
            self.folder(name, age=(60 - i) * 60, size=100, session="open-tab" if i == 0 else "")
        with mock.patch.object(access, "VISITOR_MAX_FOLDERS", 3):
            self.assertEqual(self.clean(active={"open-tab"}), set(names[1:4]))
        with mock.patch.object(access, "VISITOR_MAX_BYTES", 250):
            self.assertEqual(self.clean(active={"open-tab"}), {names[4]})

    def test_a_visitors_folder_notes_the_session_that_uses_it(self):
        me = BrowserSession()
        mine = me.open_app()
        me.run(save_song("x"))
        me.run(load_song)
        marker = json.loads((self.data / "workspaces" / mine / ".visitor_session").read_text())
        self.assertEqual(marker, {"session": me.session_id})


if __name__ == "__main__":
    unittest.main()
