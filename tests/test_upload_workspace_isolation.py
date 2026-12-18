"""My Uploaded Melodies: workspace isolation, with the REAL workspace resolver and access check (2026-12-02 security fix).

Before: ``except Exception: return "daniel"`` routed uploads and reads into the shared default workspace whenever the active
workspace could not be resolved, and rename/retag/delete looked a row up by id alone. These tests run the real
``suite_workspace.resolve_workspace_id`` and ``suite_workspace_registry.workspace_access_allowed`` against two real preset
workspaces (``ariel`` and ``guest``); only the storage ROOT is redirected to a temporary folder and the cloud is off.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import media_persistence
import media_storage
import song_document_catalog as sdc
import suite_auth
import suite_workspace
import upload_workspace_guard as guard

PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\ntrailer\n%%EOF\n"
OWNER = {"source_type": "catalog", "source_id": "Jazz\x1fRecorda Me", "song_title": "Recorda Me"}


def session_for(ws: str) -> dict:
    return {suite_workspace.SESSION_KEY: ws}


class IsolationCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

        def catalog_path(**kw):
            ws = media_persistence._resolve_workspace_id(st=kw.get("st"))
            path = self.tmp / ws
            path.mkdir(parents=True, exist_ok=True)
            return path / "media_catalog.json"

        patches = [
            mock.patch.object(suite_auth, "is_auth_enabled", lambda: False),   # local presets are the allowed workspaces
            mock.patch.object(media_persistence, "_local_path", catalog_path),
            mock.patch.object(media_persistence, "_cloud_authoritative", lambda: False),
            mock.patch.object(media_persistence, "_load_cloud_catalog", lambda **kw: ({}, None)),
            mock.patch.object(media_persistence, "_save_cloud_catalog", lambda c, **kw: (False, "cloud_disabled")),
            mock.patch.object(media_storage, "recording_local_abs_path", lambda ws, rel: self.tmp / str(ws) / rel),
            mock.patch.object(media_storage, "_cloud_storage_enabled", lambda: False),
            mock.patch.object(media_storage, "_resolve_user_id", lambda: "user-test"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.ariel, self.guest = session_for("ariel"), session_for("guest")
        self.saved = self.save(self.ariel)

    def save(self, session, title="Recorda lead sheet"):
        with mock.patch.object(sdc, "active_song_owner", lambda sess, st=None: dict(OWNER)):
            return sdc.save_song_document(session, PDF, filename="recorda.pdf", title=title, st=session)

    def listed(self, session):
        return [r["document_id"] for r in sdc.documents_for_owner(dict(OWNER), st=session)]

    def raw_rows(self, ws):
        path = self.tmp / ws / "media_catalog.json"
        return json.loads(path.read_text(encoding="utf-8")).get("song_documents", []) if path.exists() else []


class TheOwnerKeepsFullUse(IsolationCase):
    def test_save_list_read_rename_retag_delete_in_the_own_workspace(self):
        self.assertTrue(self.saved["ok"], self.saved)
        did = self.saved["row"]["document_id"]
        self.assertEqual(self.saved["row"]["workspace_id"], "ariel")
        self.assertEqual(self.listed(self.ariel), [did])
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.ariel), (PDF, ""))
        self.assertTrue(sdc.rename_song_document(did, "Renamed", st=self.ariel)["ok"])
        self.assertTrue(sdc.retag_song_document(did, instrument_tag="Alto", key_tag="F#m", st=self.ariel)["ok"])
        row = sdc.documents_for_owner(dict(OWNER), st=self.ariel)[0]
        self.assertEqual((row["title"], row["instrument_tag"], row["key_tag"], row["workspace_id"]), ("Renamed", "Alto", "F#m", "ariel"))
        self.assertTrue(sdc.delete_song_document(did, st=self.ariel)["ok"])
        self.assertEqual(self.listed(self.ariel), [])


class AnotherWorkspaceCannotTouchIt(IsolationCase):
    def test_another_workspace_cannot_list_read_rename_retag_or_delete_it(self):
        did = self.saved["row"]["document_id"]
        self.assertEqual(self.listed(self.guest), [])
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.guest), (None, "document_not_found"))
        self.assertEqual(sdc.rename_song_document(did, "Mine now", st=self.guest)["error"], "document_not_found")
        self.assertEqual(sdc.retag_song_document(did, key_tag="C", st=self.guest)["error"], "document_not_found")
        self.assertEqual(sdc.delete_song_document(did, st=self.guest)["error"], "document_not_found")
        self.assertEqual(media_persistence.update_song_document(self.guest, did, {"title": "x"})["error"], "document_not_found")
        self.assertEqual(media_persistence.delete_song_document(self.guest, did)["error"], "document_not_found")
        # the owner's row and file are exactly as they were; the other workspace wrote nothing about it
        self.assertEqual(self.listed(self.ariel), [did])
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.ariel), (PDF, ""))
        self.assertEqual(sdc.documents_for_owner(dict(OWNER), st=self.ariel)[0]["title"], "Recorda lead sheet")
        self.assertEqual(self.raw_rows("guest"), [])

    def test_a_row_naming_another_workspace_inside_this_catalog_is_not_usable(self):
        # A synced or hand-edited catalog row claiming ariel's document, planted in guest's own catalog file.
        did = self.saved["row"]["document_id"]
        foreign = dict(self.raw_rows("ariel")[0])
        (self.tmp / "guest").mkdir(parents=True, exist_ok=True)
        (self.tmp / "guest" / "media_catalog.json").write_text(json.dumps({"workspace_id": "guest", "song_documents": [foreign]}),
                                                                encoding="utf-8")
        self.assertEqual(self.listed(self.guest), [])
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.guest), (None, "document_not_found"))
        self.assertEqual(sdc.rename_song_document(did, "x", st=self.guest)["error"], "document_not_found")
        self.assertEqual(sdc.delete_song_document(did, st=self.guest)["error"], "document_not_found")
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.ariel), (PDF, ""))      # ariel's file survives


class AMissingOrForbiddenWorkspaceFailsClosed(IsolationCase):
    def _unresolvable(self):
        def boom(*a, **kw):
            raise RuntimeError("workspace store offline")
        return mock.patch.object(suite_workspace, "resolve_workspace_id", boom)

    def test_nothing_is_saved_listed_read_or_changed_without_a_workspace(self):
        did = self.saved["row"]["document_id"]
        before = self.raw_rows("ariel")
        with self._unresolvable():
            out = self.save(self.ariel, title="should not exist")
            self.assertEqual((out["ok"], out["error"]), (False, "workspace_unavailable"))
            self.assertEqual(self.listed(self.ariel), [])
            self.assertEqual(sdc.load_song_document_bytes(did, st=self.ariel), (None, "workspace_unavailable"))
            self.assertEqual(sdc.rename_song_document(did, "x", st=self.ariel)["error"], "workspace_unavailable")
            self.assertEqual(sdc.delete_song_document(did, st=self.ariel)["error"], "workspace_unavailable")
            self.assertEqual(media_persistence.list_song_documents(st=self.ariel), [])
        self.assertEqual(self.raw_rows("ariel"), before)                 # untouched
        self.assertFalse((self.tmp / "daniel").exists())                 # and nothing went to the old stand-in

    def test_a_workspace_this_account_may_not_use_is_refused(self):
        did = self.saved["row"]["document_id"]
        before = self.raw_rows("ariel")
        for allowed, workspace, answer in ((("coakley11",), "coakley11", "document_not_found"), ((), None, "workspace_unavailable")):
            signed_in = {suite_workspace.SESSION_KEY: "ariel"}  # an active workspace the account does not own
            with mock.patch.object(suite_auth, "is_auth_enabled", lambda: True), \
                    mock.patch.object(suite_auth, "is_authenticated", lambda s: True), \
                    mock.patch.object(suite_auth, "allowed_workspaces_for_session", lambda s: allowed):
                if workspace:
                    self.assertEqual(guard.authorized_workspace_id(signed_in), workspace)  # its own one, not the one named
                else:
                    with self.assertRaises(guard.WorkspaceUnavailable):
                        guard.authorized_workspace_id(signed_in)
                self.assertEqual(sdc.load_song_document_bytes(did, st=signed_in), (None, answer))
                self.assertEqual(sdc.delete_song_document(did, st=signed_in)["error"], answer)
        self.assertEqual(self.raw_rows("ariel"), before)
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.ariel), (PDF, ""))

    def test_the_guard_itself(self):
        self.assertEqual(guard.authorized_workspace_id(self.ariel), "ariel")
        with self._unresolvable(), self.assertRaises(guard.WorkspaceUnavailable):
            guard.authorized_workspace_id(self.ariel)
        with mock.patch.object(suite_workspace, "resolve_workspace_id", lambda **kw: ""), self.assertRaises(guard.WorkspaceUnavailable):
            guard.authorized_workspace_id(self.ariel)
        self.assertTrue(guard.row_in_workspace({"workspace_id": "ariel"}, "ariel"))
        self.assertFalse(guard.row_in_workspace({"workspace_id": "guest"}, "ariel"))
        self.assertFalse(guard.row_in_workspace({}, "ariel"))

    def test_storage_keys_never_default_to_the_shared_workspace(self):
        with self.assertRaises(ValueError):
            media_storage.build_song_document_object_key("user-test", "", "doc1")
        ref = media_storage.build_storage_ref("music-media", "user-test/daniel/song_documents/doc1.pdf")
        self.assertFalse(media_storage.song_document_key_belongs_to(ref, "user-test", ""))


class TheCatalogFileAndTheRowAgree(IsolationCase):
    def test_a_session_mapping_resolves_to_its_own_workspace_not_the_shared_default(self):
        self.assertEqual(media_persistence._resolve_workspace_id(st=self.guest), "guest")
        self.assertTrue((self.tmp / "ariel" / "media_catalog.json").is_file())     # ariel's save went to ariel's file
        self.assertFalse((self.tmp / "daniel").exists())

    def test_an_operation_is_refused_if_the_catalog_would_come_from_another_workspace(self):
        did = self.saved["row"]["document_id"]
        with mock.patch.object(guard, "authorized_workspace_id", lambda st=None: "guest"):   # disagrees with the session (ariel)
            self.assertEqual(media_persistence.list_song_documents(st=self.ariel), [])
            self.assertEqual(sdc.delete_song_document(did, st=self.ariel)["error"], "workspace_unavailable")
        self.assertEqual(sdc.load_song_document_bytes(did, st=self.ariel), (PDF, ""))


class TheSharedPreviewCacheIsKeyedByWorkspace(IsolationCase):
    """``st.cache_data`` is shared by every session in the process; a cached document must not reach another workspace."""

    class _Cache:
        store: dict = {}

        def cache_data(self, **_kw):
            def deco(fn):
                def wrapped(*args):
                    key = (fn.__name__,) + args
                    if key not in self.store:
                        self.store[key] = fn(*args)
                    return self.store[key]
                return wrapped
            return deco

    def _st(self, session):
        st = self._Cache()
        st.session_state = session
        return st

    def test_bytes_cached_for_one_workspace_are_not_served_to_another(self):
        import song_document_panel as panel

        did, digest = self.saved["row"]["document_id"], self.saved["row"]["sha256"]
        self._Cache.store = {}
        fetch_a = panel._cached_helpers(self._st(self.ariel))[0]
        self.assertEqual(fetch_a(did, digest), PDF)                       # cached now, for ariel
        fetch_b = panel._cached_helpers(self._st(self.guest))[0]
        self.assertIsNone(fetch_b(did, digest))                           # same id and digest, other workspace: nothing
        with mock.patch.object(suite_workspace, "resolve_workspace_id", lambda **kw: (_ for _ in ()).throw(RuntimeError())):
            self.assertIsNone(panel._cached_helpers(self._st(self.ariel))[0](did, digest))   # no workspace: nothing, cache or not


class LegacyRowsStayWithTheirOwnWorkspace(IsolationCase):
    def test_a_row_without_a_workspace_belongs_to_the_catalog_that_holds_it_and_is_not_rewritten(self):
        rows = self.raw_rows("ariel")
        legacy = {k: v for k, v in rows[0].items() if k != "workspace_id"}
        path = self.tmp / "ariel" / "media_catalog.json"
        path.write_text(json.dumps({"workspace_id": "ariel", "song_documents": [legacy]}), encoding="utf-8")
        self.assertEqual(self.listed(self.ariel), [legacy["document_id"]])                 # still the owner's
        self.assertEqual(self.listed(self.guest), [])                                       # and nobody else's
        self.assertNotIn("workspace_id", self.raw_rows("ariel")[0])                         # listing did not rewrite it


if __name__ == "__main__":
    unittest.main()
