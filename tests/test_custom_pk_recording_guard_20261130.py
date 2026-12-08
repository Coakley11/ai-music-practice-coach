"""A Custom song's recording is matched to its own song (browser QA 2026-11-30).

2026-12-05 (user decision): Practice Key changes no longer ask about Multitrack at all, so the source checks of
the old Custom-control question were removed (see test_mt_practice_key_free_20261205). Ownership matching stays:
the Multitrack key card uses it to show a recording's key only on its own song.
"""
import multitrack_work_state as w

CUSTOM = "custom::0f02ac2b-1cd9-497a-85ab-46eaf288881f"


def _session():
    return {"mt_activity_source_context": {"source_type": "custom", "source_id": CUSTOM, "song": "My Custom Tune"},
            "mt_recording_identity": {"song_source_type": "Custom Song", "song_source_id": CUSTOM}}


def test_the_custom_owner_matches_its_own_recording_and_not_another_songs():
    s = _session()
    assert w.recording_owned_by(s, (w.owner_key("custom", CUSTOM),))
    assert w.recording_owned_by(s, (w.owner_key("custom", CUSTOM.split("::", 1)[1]),))
    assert not w.recording_owned_by(s, (w.owner_key("custom", "custom::another-song"),))
