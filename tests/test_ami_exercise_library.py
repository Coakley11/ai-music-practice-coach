"""Stage F: saving and reopening imported melodies and their adapted versions - exactly, honestly, per workspace.

Storage is real files in a temporary data folder (``suite_workspace.DATA_DIR``) and, for the cloud path, a stand-in for the
account's saved-items table; nothing here talks to a real service.
"""

from __future__ import annotations

import json
import sys
import tempfile
import types
from pathlib import Path

import pytest

import ami_backing_exercise as abe
import suite_auth
import suite_workspace
from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import exercise_library as lib
from music_coach_ami import musicxml_import as mx
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

FIX = Path(__file__).parent / "fixtures" / "musicxml"
HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
CTX = {"level": "Intermediate", "bpm": 96, "display_key": "Am", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
       "chart_sections": {"Head": HEAD}, "chart_sections_key": "Am", "instrument": "Flute"}


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))
    monkeypatch.setattr(suite_workspace, "DATA_DIR", tmp_path)
    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: False)
    monkeypatch.setattr(lib, "cloud_status", lambda: {"durable": False, "state": "not_configured"})
    return tmp_path


def session(ws="ariel"):
    return {"_suite_auth_user_id": "u", suite_workspace.SESSION_KEY: ws, "instrument": "Flute"}


def imported(s):
    sc = mx.parse_musicxml((FIX / "ii_v_i_lick_c_major.musicxml").read_bytes()).score
    exd = ei.build_exercise(sc, source={"document_id": "lick-doc", "filename": "lick.musicxml", "song_title": "Recorda Me",
                                        "title": "ii-V-I lick"}, session=s, corrected=False)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    return exd


def ask(s, q):
    return run_coach_submit(q, s, ami_ctx=CTX)[1]


def test_saving_a_version_saves_it_and_its_original_on_this_server_and_says_so(tmp_path):
    s = session()
    imported(s)
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    r = ask(s, "Save this exercise as Recorda bebop")
    assert r.direct_answer == "**Saved:** Recorda bebop."
    assert "Saved on this server only" in r.practice_steps[0] and "won't follow you to another device" in r.practice_steps[0]
    assert "The original melody was saved too" in r.practice_steps[1]
    items = lib.list_items(s)
    assert [(i["title"], i["kind"], i["status"]) for i in items] == [("Recorda bebop", "version", "local_only"),
                                                                    ("ii-V-I lick (original)", "original", "local_only")]
    on_disk = json.loads((tmp_path / "workspaces" / "ariel" / lib.LOCAL_FILE).read_text(encoding="utf-8"))
    assert on_disk["workspace_id"] == "ariel" and len(on_disk["items"]) == 2
    v = items[0]
    assert (v["song_title"], v["instrument"], v["music_key"], v["tempo_bpm"]) == ("Recorda Me", "Flute", "Bb", 96)
    assert v["exercise"]["provenance"]["state"]["adapt"]["first_bar"] == 8
    ask(s, "Save this exercise")                                         # the same version again: no duplicate, no second original
    assert len(lib.list_items(s)) == 2


def test_reopening_after_a_restart_is_exact_and_never_regenerated():
    s = session()
    imported(s)
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    ask(s, "Make this pattern slower")                                   # a tempo the saved copy must keep
    saved_ver = cs.current_version(s)
    ask(s, "Save this exercise")
    fresh = session()                                                    # a new session after a restart: only the files remain
    assert cs.current_version(fresh) is None
    r = ask(fresh, "Show my saved exercises")
    assert "1. **ii-V-I lick — adapted to the ii–V–I in Head, bars 8–9 of Recorda Me**" in r.practice_steps[0]
    r = ask(fresh, "Open saved exercise 1")
    assert r.direct_answer.endswith("exactly as saved.")
    ver = cs.current_version(fresh)
    canon = lambda x: json.dumps(x, sort_keys=True, default=str)          # stored as JSON: tuples come back as lists, nothing else
    assert canon(ver["exercise"]) == canon(saved_ver["exercise"]) and ver["sections"] == saved_ver["sections"]
    assert r.notation_abc == saved_ver["abc"]
    assert "Q:1/4=86" in r.notation_abc
    assert abe.practice_target(ver["exercise"]) and abe.eligibility(ver["exercise"], active_song_title="Recorda Me") == (True, "")
    r = ask(fresh, "Open saved exercise 2")                              # the original, on its own
    assert ei.score_of(cs.current_version(fresh)["exercise"]).key_label == "C"
    ask(fresh, "Undo")
    assert canon(cs.current_version(fresh)["exercise"]) == canon(saved_ver["exercise"])


@pytest.mark.parametrize("damage", ["note", "notation"])
def test_a_changed_saved_copy_is_refused_not_opened(tmp_path, damage):
    s = session()
    imported(s)
    ask(s, "Save this exercise")
    path = tmp_path / "workspaces" / "ariel" / lib.LOCAL_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    rec = next(iter(data["items"].values()))
    if damage == "note":
        rec["exercise"]["provenance"]["score"]["notes"][0]["step"] = "G"
    else:
        rec["sections"][0] = rec["sections"][0].replace("F2", "G2", 1)
    path.write_text(json.dumps(data), encoding="utf-8")
    fresh = session()
    r = ask(fresh, "Open saved exercise 1")
    assert r.direct_answer.startswith("I couldn't do that") and "can't be reopened exactly" in r.direct_answer
    assert cs.current_version(fresh) is None


def test_workspaces_and_missing_workspaces():
    s = session("ariel")
    imported(s)
    ask(s, "Save this exercise")
    other = session("guest")
    assert lib.list_items(other) == []
    assert "no saved exercise" in ask(other, "Open saved exercise 1").direct_answer
    lost = {"_suite_auth_user_id": "u", "instrument": "Flute"}
    import upload_workspace_guard as guard

    real = guard.authorized_workspace_id
    guard.authorized_workspace_id = lambda st=None: (_ for _ in ()).throw(guard.WorkspaceUnavailable("offline"))
    try:
        r = ask(lost, "Show my saved exercises")
        assert "workspace could not be confirmed" in r.direct_answer
    finally:
        guard.authorized_workspace_id = real
    assert len(lib.list_items(s)) == 1


def test_the_original_stays_while_versions_need_it():
    s = session()
    imported(s)
    ask(s, "Transpose it to D major")
    ask(s, "Save this exercise")
    items = lib.list_items(s)
    assert [i["kind"] for i in items] == ["version", "original"]
    r = ask(s, "Delete saved exercise 2")
    assert "original of saved versions" in r.direct_answer and len(lib.list_items(s)) == 2
    ask(s, "Delete saved exercise 1")
    ask(s, "Delete saved exercise 1")
    assert lib.list_items(s) == []


def test_the_cloud_path_when_the_account_really_holds_it(monkeypatch):
    rows: dict[tuple, dict] = {}
    fake = types.SimpleNamespace(
        upsert_saved_item=lambda app, t, k, title, payload: rows.__setitem__((app, t, k), {"item_key": k, "title": title, "payload": payload})
        or {"write_mode": "upsert"},
        load_saved_items=lambda app, item_type, limit: [r for (a, t, _k), r in rows.items() if a == app and t == item_type],
        invalidate_saved_item=lambda app, t, k: rows.pop((app, t, k), None))
    monkeypatch.setitem(sys.modules, "suite_storage", fake)
    monkeypatch.setattr(lib, "cloud_status", lambda: {"durable": True, "state": "durable"})
    monkeypatch.setenv(lib.ACCOUNT_SWITCH, "1")            # only when explicitly switched on (see the test below)
    s = session("ariel")
    imported(s)
    r = ask(s, "Save this exercise")
    assert r.practice_steps[0] == "Saved to your account."
    assert all(app == "music__ariel" for (app, _t, _k) in rows)
    # a row in this account's table that claims another workspace is never listed here
    rows[("music__ariel", lib.ITEM_TYPE, "x")] = {"item_key": "x", "payload": {"schema": 1, "workspace_id": "guest", "title": "not mine"}}
    assert [i["title"] for i in lib.list_items(s)] == ["ii-V-I lick (original)"]
    # the cloud refusing a write is never reported as saved to the account
    monkeypatch.setattr(lib, "_cloud_put", lambda *a, **k: "HTTP 503")
    ask(s, "Transpose it to D major")
    r = ask(s, "Save this exercise")
    assert "Saved on this server only" in r.practice_steps[0]


def test_account_saving_is_off_unless_switched_on_even_when_the_cloud_is_durable(monkeypatch):
    """Not verified against a real backend yet: no read or write reaches the account store, and the save says where it is."""
    touched = []
    fake = types.SimpleNamespace(upsert_saved_item=lambda *a, **k: touched.append("write"),
                                 load_saved_items=lambda *a, **k: touched.append("read") or [],
                                 invalidate_saved_item=lambda *a, **k: touched.append("delete"))
    monkeypatch.setitem(sys.modules, "suite_storage", fake)
    monkeypatch.setattr(lib, "cloud_status", lambda: {"durable": True, "state": "durable"})
    monkeypatch.delenv(lib.ACCOUNT_SWITCH, raising=False)
    s = session("ariel")
    imported(s)
    r = ask(s, "Save this exercise")
    assert "Saved on this server only" in r.practice_steps[0] and "saving to your account isn't available yet" in r.practice_steps[0]
    assert "Saved to your account" not in " ".join(r.practice_steps)
    assert [i["status"] for i in lib.list_items(s)] == ["local_only"]
    ask(s, "Delete saved exercise 1")
    assert touched == []


def test_only_imported_material_and_ordinary_words_are_not_taken():
    s = session()
    r = ask(s, "Save this exercise")
    assert "no exercise in this conversation" in r.direct_answer
    cs.push_version(s, {"id": "ex-drill", "engine": "scale_pattern", "engine_detail": "scale"}, tempo_bpm=96, abc="X:1\nK:C\nC4|]")
    r = ask(s, "Save this exercise")                                      # a stored drill: neither an import nor a song improvisation
    assert "improvisations AMI made over a song" in r.direct_answer
    for q in ("What is a ii-V-I?", "Give me a C major scale"):
        r = ask(s, q)
        assert not str((r.diagnostics if r else {}).get("ami_library") or "")


def test_an_ami_generated_improvisation_saves_and_reopens_exactly_after_a_restart(tmp_path):
    """M2 (owner 2026-12-05): "save it for later" for music AMI made, not only imports."""
    s = session()
    r = ask(s, "Give me a lick over the ii-V-I in this song")
    assert r.diagnostics.get("generated_exercise"), "the lick should be a stored song improvisation"
    ask(s, "Make it easier")
    shown = cs.current_version(s)
    r = ask(s, "Save this exercise")
    assert r.direct_answer.startswith("**Saved:**") and "easier" in r.direct_answer
    fresh = session()
    r = ask(fresh, "Show my saved exercises")
    assert "AMI improvisation" in r.practice_steps[0]
    r = ask(fresh, "Open saved exercise 1")
    assert r.direct_answer.endswith("exactly as saved.")
    canon = lambda x: json.dumps(x, sort_keys=True, default=str)          # noqa: E731
    assert canon(cs.current_version(fresh)["exercise"]) == canon(shown["exercise"]) and r.notation_abc == shown["abc"]
    path = tmp_path / "workspaces" / "ariel" / lib.LOCAL_FILE               # a changed copy is refused, not opened
    data = json.loads(path.read_text(encoding="utf-8"))
    rec = next(iter(data["items"].values()))
    rec["sections"][0] = rec["sections"][0].replace("|", "||", 1)
    path.write_text(json.dumps(data), encoding="utf-8")
    r = ask(session(), "Open saved exercise 1")
    assert "can't be reopened exactly" in r.direct_answer
