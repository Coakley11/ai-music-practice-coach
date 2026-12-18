"""Opening a saved Multitrack project brings back its song as well as its recordings (owner 2026-12-17)."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import multitrack_open_song as mos
import multitrack_session_context as ctx
from media_multitrack_catalog import PENDING_CATALOG_LOAD_ID_KEY
from song_catalog import format_pick_key

CATALOG = {"Pop": {"Say — John Mayer": {"title": "Say", "artist": "John Mayer", "key": "G", "sections": {"Verse": ["G", "C"]}},
                   "Shallow — Lady Gaga": {"title": "Shallow", "artist": "Lady Gaga", "key": "G", "sections": {"Verse": ["G", "D"]}}}}
SAY, SHALLOW = format_pick_key("Pop", "Say — John Mayer"), format_pick_key("Pop", "Shallow — Lady Gaga")


def session(pick=SAY, page="multitrack", **over):
    ss = dict(workspace_id="guest", studio_page=page, active_music_source="catalog_song", active_catalog_pick_key=pick,
              selected_song={"title": "Say", "artist": "John Mayer", "key": "G", "pick_key": pick}, instrument="Piano",
              display_key="G", concert_key="G", concert_practice_key="G", _music_workspace_empty_confirmed=True)
    ss[PENDING_CATALOG_LOAD_ID_KEY] = "mt-1"
    ss.update(over)
    return ss


def project(source_type="catalog", source_id=SHALLOW, song="Shallow", key="A"):
    return {"multitrack_id": "mt-1", "title": "My take", "song": song, "practice_concert_key": key,
            "activity_source_context": {"source_type": source_type, "source_id": source_id},
            "tracks": [{"slot": "Piano / Keys", "recording_concert_key": key}]}


def run(ss, row):
    with patch.object(ctx, "_project_row", return_value=row), patch("songs.state.persist_music_local_state"), \
            patch("suite_activity_client.record_activity"):
        return mos.activate_opened_project_song(SimpleNamespace(session_state=ss), CATALOG)


def test_the_projects_song_becomes_the_active_song():
    ss = session()
    assert run(ss, project()) is True
    assert ss["active_catalog_pick_key"] == SHALLOW
    assert ss["selected_song"]["title"] == "Shallow"
    assert ss[PENDING_CATALOG_LOAD_ID_KEY] == "mt-1", "the project itself is still to be loaded"
    assert mos.opened_song_note(ss) == "Shallow is now your active song."
    assert mos.opened_song_note(ss) == ""


def test_the_projects_key_is_then_restored_for_the_active_song():
    from multitrack_project_key_restore import restore_practice_key_for_project
    from songs.practice_key_state import get_practice_concert_key

    ss = session()
    run(ss, project())
    restore_practice_key_for_project(ss, project())
    assert get_practice_concert_key(ss, pick_key=SHALLOW) == "A"


def test_a_custom_song_owner_gives_way_to_the_projects_catalog_song():
    ss = session(pick="custom::c-1", active_music_source="custom_progression", song="My Progression",
                 selected_song={"title": "Mine", "key": "C", "pick_key": "custom::c-1"})
    assert run(ss, project()) is True
    assert ss["active_catalog_pick_key"] == SHALLOW


def test_a_projects_custom_song_becomes_active():
    mine = {"id": "c-9", "name": "Two Five One", "key": "C", "original_key": "C", "sections": {"A": ["Dm7", "G7", "Cmaj7"]}}
    ss = session(cpl_saved_progressions={"Two Five One": mine})
    from songs.music_source import custom_pick_key_for

    pick = custom_pick_key_for(mine)
    assert run(ss, project("custom", pick, "Two Five One", "D")) is True
    assert ss["active_catalog_pick_key"] == pick


@pytest.mark.parametrize("row", [project("custom", "custom::gone", "Gone"), project("composition", "composition::gone", "Gone"),
                                 project("catalog", "Pop\x1fNo Such Song — Nobody", "Gone")])
def test_a_deleted_song_leaves_the_active_song_alone_and_says_so(row):
    ss = session()
    assert run(ss, row) is False
    assert ss["active_catalog_pick_key"] == SAY
    assert mos.opened_song_note(ss) == mos.MISSING_SONG_NOTE


def test_nothing_happens_for_the_same_song_an_unnamed_song_another_page_or_no_open():
    for ss, row in ((session(), project(source_id=SAY, song="Say")), (session(), {"multitrack_id": "mt-1", "title": "old"}),
                    (session(page="practice"), project()), (session(**{PENDING_CATALOG_LOAD_ID_KEY: ""}), project())):
        before = {k: v for k, v in ss.items()}
        assert run(ss, row) is False
        assert ss == before


def test_it_runs_before_widgets_and_before_the_project_is_loaded():
    from pathlib import Path

    app = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    here = app.index("activate_opened_project_song(st, SONG_PICKER_CATALOG, SONG_LIBRARY)")
    assert app.index("handle_studio_page_transition(st.session_state)\n# Explicit activity entry") < here
    assert here < app.index("_mt_enforce_ctx")
    assert here < app.index("from studio_history_bootstrap import apply_pending_studio_history")
