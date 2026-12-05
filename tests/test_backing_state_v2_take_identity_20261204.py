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
