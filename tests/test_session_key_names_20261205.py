"""session_key_names: the key list Backing's tempo helpers scan, without Streamlit rebuilding every value (12-05)."""
from session_key_names import session_key_names, session_key_names_with_prefix


def test_a_plain_dict_returns_its_keys():
    s = {"a": 1, "backing_track_bpm::x": 100, "backing_track_bpm::y": 90}
    assert sorted(session_key_names(s)) == sorted(s)
    assert sorted(session_key_names_with_prefix(s, "backing_track_bpm::")) == ["backing_track_bpm::x", "backing_track_bpm::y"]


def test_the_list_is_a_snapshot_safe_to_mutate_the_session_over():
    s = {"backing_track_bpm::x": 1, "backing_track_bpm::y": 2}
    for k in session_key_names(s):
        s.pop(k)
    assert s == {}


def test_the_backing_scans_use_it():
    import inspect

    import backing_play_session as bps

    assert "list(session.keys())" not in inspect.getsource(bps).replace(
        inspect.getsource(bps._session_key_names), ""
    )
