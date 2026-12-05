"""Backing state v2, stage 3: a take belongs to the source that requested it (user, 2026-12-04).

"An audio render must be associated with the source identity and settings revision that requested it. A delayed
render from an earlier song, jam or settings revision must not replace the current take." The take signature (WAV
cache key, installed-take comparison, Now-sounding check) now ends with the requesting source's owner; the settings
revision a take was built from is recorded when it is installed.
"""
from __future__ import annotations

import pathlib

SRC = (pathlib.Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def test_the_take_signature_ends_with_the_requesting_sources_owner():
    i = SRC.index("    def _backing_signature_for_bpm(bpm_val: int) -> tuple:")
    body = SRC[i:SRC.index("render_scroll_anchor_marker(st, ANCHOR_BACKING_MAIN_CONTROLS)", i)]
    assert body.rstrip().endswith("_backing_take_owner_tag,\n        )") or "_backing_take_owner_tag,\n        )" in body
    pre = SRC[SRC.rindex("_backing_take_owner_tag = ", 0, i) - 200:i]
    assert "backing_state_owner" in pre


def test_an_installed_take_records_its_settings_revision():
    assert SRC.count('st.session_state["_last_backing_take_settings_rev"] = int(_take_rev_fn(st.session_state))') == 2


def test_signatures_differ_only_by_owner_are_different_takes():
    from songs.key_state import backing_signatures_equal

    base = ("Jam", "C#", "Advanced", "Jazz swing", 125, "4/4", 2, (), "", False, "", 1, 1, 0, "d", "tag")
    assert not backing_signatures_equal(base + ("owner:entry_jam:g1",), base + ("owner:entry_jam:g2",))
    assert backing_signatures_equal(base + ("owner:entry_jam:g1",), list(base) + ["owner:entry_jam:g1"])


def test_requested_line_reads_the_active_sources_own_settings_record(monkeypatch):
    """Backing state v2: the developer "Requested" line shows the record the controls and renderer use (Key Cycling
    run 12-04: Tenor Madness at Ballad 130 read "Requested Ballad 140", the song's generated default)."""
    import backing_context
    import backing_dev_sounding as ds
    import backing_track_state as bts

    ctx = type("Ctx", (), {"source": "regular_song", "groove": "Jazz swing", "bpm": 140, "meter": "4/4"})()
    monkeypatch.setattr(backing_context, "get_backing_context", lambda s: ctx)
    owner = "pk::Jazz\x1fTenor Madness — Sonny Rollins"
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: owner)
    s: dict = {bts.BACKING_STATE_KEY: {"backing_groove_style": "Ballad", "backing_track_bpm": 130,
                                       bts.BACKING_STATE_OWNER_FIELD: owner}}
    assert "Requested (regular_song): Ballad · 130 BPM" in ds.requested_line(s)
    s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] = "entry_jam:other"  # another source's record: defaults
    assert "Requested (regular_song): Jazz swing · 140 BPM" in ds.requested_line(s)
