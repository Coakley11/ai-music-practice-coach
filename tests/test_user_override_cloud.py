"""Cloud persistence of personal catalog overrides: isolation, restart survival, migration, revert, safety."""

from __future__ import annotations

import copy
import itertools
from pathlib import Path

import pytest

from song_catalog import user_override_cloud as oc
from song_catalog import user_overrides as uo
from song_catalog import user_song_content as usc

_clock = itertools.count(1)


def _ts() -> str:
    return f"2026-12-21T10:{next(_clock):02d}:00+00:00"


class FakeCloud:
    """Per-account saved items, like suite_saved_items (user_id is part of every key)."""

    def __init__(self) -> None:
        self.rows: dict[tuple, dict] = {}
        self.user = "A"
        self.fail_reads = False
        self.tick = 0

    def _now(self) -> str:
        from datetime import datetime, timedelta, timezone

        self.tick += 1  # server clock: real time, strictly increasing, slightly after the app's own stamp
        return (datetime.now(timezone.utc) + timedelta(milliseconds=self.tick)).isoformat()

    def remember(self, app, itype, key, *, title, payload=None):
        self.rows[(self.user, app, itype, key)] = {
            "valid": True, "title": title, "payload": copy.deepcopy(payload), "updated_at": self._now(), "item_key": key,
        }
        return {"write_mode": "upsert"}

    def forget(self, app, itype, key):
        row = self.rows.get((self.user, app, itype, key))
        if row:
            row["valid"], row["updated_at"] = False, self._now()

    def items(self, *, app=None, item_type=None, limit=100, **_):
        if self.fail_reads:
            raise RuntimeError("down")
        return [dict(r) for (u, a, t, _k), r in self.rows.items() if u == self.user and a == app and t == item_type and r["valid"]]

    def deleted(self, item_type, *, app=None):
        if self.fail_reads:
            raise RuntimeError("down")
        return {k for (u, a, t, k), r in self.rows.items() if u == self.user and a == app and t == item_type and not r["valid"]}

    def state(self, item_type, item_key, *, app=None):
        r = self.rows.get((self.user, app, item_type, item_key))
        return dict(r) if r else None


@pytest.fixture()
def env(tmp_path, monkeypatch):
    cloud = FakeCloud()
    import suite_account

    monkeypatch.setattr(suite_account, "remember_saved_item", cloud.remember)
    monkeypatch.setattr(suite_account, "forget_saved_item", cloud.forget)
    monkeypatch.setattr(suite_account, "load_saved_items", cloud.items)
    monkeypatch.setattr(suite_account, "load_deleted_item_keys", cloud.deleted)
    monkeypatch.setattr(suite_account, "load_saved_item_state", cloud.state)
    monkeypatch.setattr(oc, "_cloud_available", lambda: True)
    monkeypatch.setattr(oc, "_durable", lambda: True)
    disk = {"dir": tmp_path / "server1"}

    def _path(workspace_id=None):
        return disk["dir"] / f"{cloud.user}_overrides.json"  # one disk folder per account, like workspaces

    monkeypatch.setattr(uo, "overrides_path", _path)
    monkeypatch.setattr(usc, "user_content_path", lambda workspace_id=None: disk["dir"] / f"{cloud.user}_content.json")
    monkeypatch.setattr(oc, "_SYNCED_FLAG", "_x", raising=False)
    monkeypatch.setattr(uo, "_utc_now_iso", _ts)  # strictly increasing app clock (second-resolution ties are not under test)
    monkeypatch.setattr(usc, "_utc_now_iso", _ts)
    return cloud, disk, tmp_path


def _save(title="Blue Bossa", artist="Kenny Dorham", chords=("Cm7", "Fm7"), status=uo.USER_VERIFIED):
    return uo.save_user_override(
        title=title, artist=artist, genre="Jazz", key="C", sections={"A": list(chords)}, override_status=status
    )


def _restart(disk, tmp_path, n):
    """A redeploy: the server disk is replaced, the cloud survives."""
    disk["dir"] = tmp_path / f"server{n}"


def test_edit_is_private_to_the_account_and_catalog_untouched(env):
    cloud, _disk, _tmp = env
    record = {"title": "Blue Bossa", "artist": "Kenny Dorham", "key": "Cm", "sections": {"A": ["Cm7"]}}
    before = copy.deepcopy(record)
    cloud.user = "A"
    _save()
    cloud.user = "B"
    assert uo.apply_user_override_to_record(record) == before  # B still sees the original
    assert oc.sync_overrides()["pulled"] == 0
    assert uo.apply_user_override_to_record(record) == before
    cloud.user = "A"
    assert uo.apply_user_override_to_record(record)["sections"] == {"A": ["Cm7", "Fm7"]}
    assert record == before  # applying an override never mutates the shared record


def test_override_and_verified_status_survive_restart_and_signout(env):
    cloud, disk, tmp = env
    _save(status=uo.USER_VERIFIED)
    _restart(disk, tmp, 2)  # server disk gone
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham") is None
    st = oc.sync_overrides()
    assert st["ok"] and st["pulled"] == 1
    got = uo.get_user_override("Blue Bossa", "Kenny Dorham")
    assert got["override_status"] == uo.USER_VERIFIED and got["sections"] == {"A": ["Cm7", "Fm7"]}


def test_existing_local_edits_are_migrated_not_lost(env):
    cloud, disk, tmp = env
    monkey_off = oc._cloud_available
    oc._cloud_available = lambda: False  # edit made before this feature existed: local only
    try:
        _save()
    finally:
        oc._cloud_available = monkey_off
    assert not cloud.rows
    st = oc.sync_overrides()
    assert st["pushed"] == 1 and len(cloud.rows) == 1
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham") is not None


def test_revert_to_catalog_survives_restart_and_is_undoable(env):
    cloud, disk, tmp = env
    _save()
    assert uo.delete_user_override("Blue Bossa", "Kenny Dorham")
    _restart(disk, tmp, 2)
    oc.sync_overrides()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham") is None  # stays reverted
    undo = oc.restore_previous_version("blue bossa|kenny dorham")
    assert undo and undo["sections"] == {"A": ["Cm7", "Fm7"]}  # tombstone kept the payload


def test_stale_device_cannot_resurrect_a_reverted_song(env):
    cloud, disk, tmp = env
    _save()
    stale = (disk["dir"] / "A_overrides.json").read_text()
    uo.delete_user_override("Blue Bossa", "Kenny Dorham")
    (disk["dir"] / "A_overrides.json").write_text(stale)  # another device still holds the old edit
    oc.sync_overrides()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham") is None


def test_newer_edit_wins_and_previous_version_is_kept(env):
    cloud, disk, tmp = env
    _save(chords=("Cm7",))
    _save(chords=("Cm7", "Fm7", "Dm7b5"))
    row = cloud.state("chart_override", "ovr|blue bossa|kenny dorham", app="music")
    assert row["payload"]["previous"]["sections"] == {"A": ["Cm7"]}
    assert row["payload"]["entry"]["sections"] == {"A": ["Cm7", "Fm7", "Dm7b5"]}


def test_failed_cloud_read_leaves_local_untouched(env):
    cloud, disk, tmp = env
    _save()
    cloud.fail_reads = True
    st = oc.sync_overrides()
    assert not st["ok"] and uo.get_user_override("Blue Bossa", "Kenny Dorham")


def test_empty_cloud_never_wipes_local_edits(env):
    cloud, disk, tmp = env
    _save()
    cloud.rows.clear()  # e.g. the wrong project, or rows lost
    oc.sync_overrides()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")
    assert len(cloud.rows) == 1  # and it was re-uploaded


def test_empty_chart_is_never_uploaded(env):
    cloud, *_ = env
    ok, err = oc.push_override("blue bossa|kenny dorham", {"sections": {}})
    assert not ok and not cloud.rows


def test_cloud_off_keeps_local_save_working(env, monkeypatch):
    cloud, *_ = env
    monkeypatch.setattr(oc, "_cloud_available", lambda: False)
    _save()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham") and not cloud.rows
    assert oc.sync_overrides()["error"] == "cloud_unavailable"


def test_imported_edits_are_pushed_to_importing_account_only(env):
    cloud, disk, tmp = env
    cloud.user = "A"
    _save()
    exported = uo.export_overrides_json()
    cloud.user = "B"
    assert uo.import_overrides_json(exported) == 1
    assert {k[0] for k in cloud.rows} == {"A", "B"}  # B's copy is B's own row
    cloud.user = "A"
    uo.delete_user_override("Blue Bossa", "Kenny Dorham")
    cloud.user = "B"
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")  # A's revert does not touch B


def test_merge_is_pure_and_keeps_local_when_only_local():
    e = {"saved_at": "2026-12-21T10:00:00+00:00", "sections": {"A": ["C"]}}
    merged, upload = oc.merge_overrides({"k|a": e}, {}, {})
    assert merged == {"k|a": e} and upload == ["k|a"]


# ----------------------------------------------------------------------------------------- lyrics store
def _lyrics(text="Zebramoon fictional line", cues=None, title="Blue Bossa", artist="Kenny Dorham"):
    return usc.save_user_song_content(title=title, artist=artist, genre="Jazz", section_lyrics={"Verse": text},
                                      lyric_cues={"Verse": cues or ["breath"]}, performance_notes="fictional note")


def test_lyrics_use_their_own_cloud_item_type_not_the_chart_override(env):
    cloud, *_ = env
    _save()
    _lyrics()
    types = sorted({k[2] for k in cloud.rows})
    assert types == ["chart_override", "song_content"]


def test_lyrics_private_per_account_and_catalog_neutral(env):
    cloud, disk, tmp = env
    cloud.user = "A"
    _lyrics("Zebramoon A")
    cloud.user = "B"
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham") is None
    oc.sync_overrides(kind=oc.KIND_CONTENT)
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham") is None  # B never pulls A's lyrics
    _lyrics("Cobaltfern B")
    cloud.user = "C"
    oc.sync_all()
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham") is None  # a third account sees the original
    cloud.user = "A"
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham")["section_lyrics"] == {"Verse": "Zebramoon A"}


def test_lyrics_survive_restart_verify_and_revert_independently_of_chords(env):
    cloud, disk, tmp = env
    _save(chords=("Cm7", "Fm7"))
    _lyrics("Zebramoon A")
    usc.mark_content_user_verified("Blue Bossa", "Kenny Dorham")
    _restart(disk, tmp, 2)
    oc.sync_all()
    got = usc.get_user_song_content("Blue Bossa", "Kenny Dorham")
    assert got["section_lyrics"] == {"Verse": "Zebramoon A"} and got["content_status"] == usc.CONTENT_USER_VERIFIED
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")["sections"] == {"A": ["Cm7", "Fm7"]}
    assert usc.delete_user_song_content("Blue Bossa", "Kenny Dorham")  # revert lyrics only
    _restart(disk, tmp, 3)
    oc.sync_all()
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham") is None
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")["sections"] == {"A": ["Cm7", "Fm7"]}  # chords untouched
    undo = oc.restore_previous_version("blue bossa|kenny dorham", oc.KIND_CONTENT)
    assert undo and undo["section_lyrics"] == {"Verse": "Zebramoon A"}


def test_empty_lyrics_never_uploaded_and_cloud_read_failure_keeps_local_lyrics(env):
    cloud, *_ = env
    ok, _ = oc.push_override("blue bossa|kenny dorham", {"section_lyrics": {}}, oc.KIND_CONTENT)
    assert not ok and not cloud.rows
    _lyrics()
    cloud.fail_reads = True
    assert not oc.sync_overrides(kind=oc.KIND_CONTENT)["ok"]
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham")


def test_local_only_lyrics_are_migrated_up(env, monkeypatch):
    cloud, *_ = env
    monkeypatch.setattr(oc, "_cloud_available", lambda: False)
    _lyrics()
    monkeypatch.setattr(oc, "_cloud_available", lambda: True)
    assert not cloud.rows
    assert oc.sync_overrides(kind=oc.KIND_CONTENT)["pushed"] == 1 and len(cloud.rows) == 1


def _device(disk, tmp, name):
    disk["dir"] = tmp / name


def test_existing_local_lyrics_notes_cues_markers_are_preserved_exactly(env, monkeypatch):
    cloud, disk, tmp = env
    monkeypatch.setattr(oc, "_cloud_available", lambda: False)  # content saved before cloud sync existed
    usc.save_user_song_content(title="Blue Bossa", artist="Kenny Dorham", genre="Jazz",
                               section_lyrics={"Verse": "Zebramoon fictional", "Chorus": "Cobaltfern"},
                               lyric_cues={"Verse": ["breath", "slow"]}, section_layout=["Verse", "Chorus"],
                               performance_notes="fictional note", karaoke_markers={"Verse": 12.5, "Chorus": 40})
    before = usc.get_user_song_content("Blue Bossa", "Kenny Dorham")
    monkeypatch.setattr(oc, "_cloud_available", lambda: True)
    assert oc.sync_overrides(kind=oc.KIND_CONTENT)["pushed"] == 1
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham") == before  # local copy untouched
    _device(disk, tmp, "newdisk")
    oc.sync_all()
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham") == before  # every field survives the round trip


def test_two_devices_editing_chart_and_lyrics_at_once_overwrite_nothing(env):
    cloud, disk, tmp = env
    _device(disk, tmp, "laptop")
    _save(chords=("Cm7",))
    _device(disk, tmp, "phone")
    oc.sync_all()
    _lyrics("Zebramoon from the phone")  # phone edits lyrics
    _device(disk, tmp, "laptop")
    _save(chords=("Cm7", "Gm7"))  # laptop (stale, has not seen the lyrics) edits the chart
    oc.sync_all()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")["sections"] == {"A": ["Cm7", "Gm7"]}
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham")["section_lyrics"] == {"Verse": "Zebramoon from the phone"}
    _device(disk, tmp, "phone")
    oc.sync_all()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")["sections"] == {"A": ["Cm7", "Gm7"]}
    assert usc.get_user_song_content("Blue Bossa", "Kenny Dorham")["section_lyrics"] == {"Verse": "Zebramoon from the phone"}


def test_different_songs_edited_on_two_devices_both_survive(env):
    cloud, disk, tmp = env
    _device(disk, tmp, "laptop")
    _save(title="Blue Bossa", chords=("Cm7",))
    _device(disk, tmp, "phone")
    _save(title="Autumn Leaves", artist="Kosma", chords=("Am7",))  # phone never synced the laptop's edit
    oc.sync_all()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham") and uo.get_user_override("Autumn Leaves", "Kosma")
    _device(disk, tmp, "laptop")
    oc.sync_all()
    assert uo.get_user_override("Autumn Leaves", "Kosma") and uo.get_user_override("Blue Bossa", "Kenny Dorham")


def test_same_song_edited_on_two_devices_newest_wins_and_older_is_kept(env):
    cloud, disk, tmp = env
    _device(disk, tmp, "laptop")
    _save(chords=("Cm7", "older"))
    _device(disk, tmp, "phone")
    _save(chords=("Cm7", "newer"))  # later in time, on a device that never synced
    row = cloud.state("chart_override", "ovr|blue bossa|kenny dorham", app="music")
    assert row["payload"]["entry"]["sections"] == {"A": ["Cm7", "newer"]}
    assert row["payload"]["previous"]["sections"] == {"A": ["Cm7", "older"]}  # recoverable
    _device(disk, tmp, "laptop")
    oc.sync_all()
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")["sections"] == {"A": ["Cm7", "newer"]}


def test_lyrics_edit_does_not_touch_chart_override_row(env):
    cloud, *_ = env
    _save()
    chart_row = copy.deepcopy(cloud.state("chart_override", "ovr|blue bossa|kenny dorham", app="music"))
    _lyrics()
    assert cloud.state("chart_override", "ovr|blue bossa|kenny dorham", app="music") == chart_row


def _melody(sections):
    from practice_melody_generator import generate_practice_melody

    m = generate_practice_melody(song_id="qa-blue-bossa", song_title="Blue Bossa", sections=sections, key_center="C",
                                 level="Intermediate", tempo_bpm=100.0, seed=7)
    import dataclasses

    return repr(dataclasses.asdict(m)) if dataclasses.is_dataclass(m) else repr(m)


def _notation(sections):
    from practice_notation import generate_practice_notation

    r = generate_practice_notation(song_title="Blue Bossa", artist="Kenny Dorham", display_key="C", original_key="C", bpm=100,
                                   groove_style="Swing", instrument="Piano", focus="Voicings", section_focus=None, sections=sections)
    return repr(r)


def test_personal_chart_edit_gives_personal_melody_and_notation_only(env):
    cloud, *_ = env
    catalog = {"title": "Blue Bossa", "artist": "Kenny Dorham", "key": "C", "sections": {"A": ["Cm7", "Fm7", "Dm7b5", "G7"]}}
    base_m, base_n = _melody(catalog["sections"]), _notation(catalog["sections"])
    assert _melody(catalog["sections"]) == base_m and _notation(catalog["sections"]) == base_n  # generators are deterministic
    cloud.user = "A"
    uo.save_user_override(title="Blue Bossa", artist="Kenny Dorham", genre="Jazz", key="C",
                          sections={"A": ["Abmaj7", "Dbmaj7", "Gm7b5", "C7alt"]}, override_status=uo.USER_VERIFIED)
    a_rec = uo.apply_user_override_to_record(copy.deepcopy(catalog))
    cloud.user = "B"
    b_rec = uo.apply_user_override_to_record(copy.deepcopy(catalog))
    assert b_rec["sections"] == catalog["sections"]  # B's chart is the catalog chart
    assert _melody(b_rec["sections"]) == base_m and _notation(b_rec["sections"]) == base_n  # B's melody/notation unchanged
    assert _melody(a_rec["sections"]) != base_m  # A's chart edit changes A's melody
    assert _notation(a_rec["sections"]) != base_n  # ... and A's notation
    cloud.user = "A"
    assert _melody(uo.apply_user_override_to_record(copy.deepcopy(catalog))["sections"]) == _melody(a_rec["sections"])


def test_first_sync_that_changes_local_files_reruns_once_so_the_page_is_not_stale(env, monkeypatch):
    cloud, disk, tmp = env
    _save()
    _device(disk, tmp, "fresh-server")  # a restart: empty disk, cloud has the edit
    import streamlit

    calls = []

    class Rerun(BaseException):
        pass

    def fake_rerun():
        calls.append(1)
        raise Rerun()

    monkeypatch.setattr(streamlit, "rerun", fake_rerun)
    session: dict = {}
    with pytest.raises(Rerun):
        oc.ensure_overrides_synced(session)
    assert calls == [1] and session[oc._SYNCED_FLAG] is True
    assert session["_user_chart_overrides_revision"] == 1
    assert uo.get_user_override("Blue Bossa", "Kenny Dorham")  # the file is already rebuilt when the rerun starts
    assert oc.ensure_overrides_synced(session) is None and calls == [1]  # never loops


def test_sync_that_changes_nothing_does_not_rerun(env, monkeypatch):
    cloud, *_ = env
    _save()
    import streamlit

    monkeypatch.setattr(streamlit, "rerun", lambda: (_ for _ in ()).throw(AssertionError("must not rerun")))
    assert oc.ensure_overrides_synced({}) is not None


def test_revert_clears_the_editors_stale_text_boxes_for_that_song_only():
    import song_chart_editor as sce

    ss = {
        "chart_edit_cell::Blue Bossa::Kenny Dorham::A::0": "Gmaj7",
        "chart_edit_quick::Blue Bossa::Kenny Dorham::A": "Gmaj7 | C",
        "chart_edit_draft::Blue Bossa::Kenny Dorham::Beginner": {"A": ["Gmaj7"]},
        "chart_edit_draft::Blue Bossa::Kenny Dorham::Advanced": {"A": ["Gmaj7"]},
        "chart_edit_all_levels::Blue Bossa": True,
        "chart_edit_cell::Autumn Leaves::Kosma::A::0": "Am7",  # another song: untouched
        "unrelated": 1,
    }
    assert sce.clear_editor_widget_state(ss, "Blue Bossa", "Kenny Dorham") == 5
    assert set(ss) == {"chart_edit_cell::Autumn Leaves::Kosma::A::0", "unrelated"}


def test_save_notice_is_honest_about_durability(env, monkeypatch):
    assert "kept across restarts and redeploys" in oc.storage_note()
    monkeypatch.setattr(oc, "_cloud_available", lambda: False)
    assert "restart or redeploy can reset it" in oc.storage_note()


def test_revert_and_reset_give_the_editor_boxes_new_keys():
    import song_chart_editor as sce

    ss: dict = {}
    assert sce._reset_suffix(ss, "Blue Bossa", "Kenny Dorham") == ""  # untouched songs keep their old keys
    sce._bump_reset(ss, "Blue Bossa", "Kenny Dorham")
    assert sce._reset_suffix(ss, "Blue Bossa", "Kenny Dorham") == "::r1"
    assert sce._reset_suffix(ss, "Autumn Leaves", "Kosma") == ""  # other songs unaffected
    sce._bump_reset(ss, "Blue Bossa", "Kenny Dorham")
    assert sce._reset_suffix(ss, "Blue Bossa", "Kenny Dorham") == "::r2"
