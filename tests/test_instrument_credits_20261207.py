"""Every recorded instrument's licence is established and the credits that licences require are shown in the app
(user 2026-12-07: correct the licensing / attribution gaps; never distribute recordings whose rights or credits cannot
be established)."""
from __future__ import annotations

import json
import pathlib

import instrument_credits as ic

ROOT = pathlib.Path(__file__).resolve().parents[1]
INST = ROOT / "assets" / "instruments"


def test_every_pack_has_a_licence_file_and_established_rights():
    rows = {r["pack"]: r for r in ic.instrument_licences()}
    folders = sorted(p.name for p in INST.iterdir() if p.is_dir())
    assert sorted(rows) == folders
    for pack, r in rows.items():
        assert (INST / pack / "LICENSE").is_file(), pack
        assert r["commercial_use"] and r["modification"] and r["redistribution"], pack
        assert "not recorded in the pack" not in json.dumps(r), pack


def test_samba_licence_names_the_cc_by_files_and_their_credit():
    text = (INST / "samba_authentic" / "LICENSE").read_text(encoding="utf-8")
    for n in range(1, 5):
        assert f"surdo_low_open_v1_r{n}.flac" in text
    assert "Vivabarca1899" in text and "creativecommons.org/licenses/by/3.0" in text


def test_the_app_shows_every_required_credit():
    html = ic.credits_html()
    needed = [line for _inst, line in ic.required_credits()]
    assert needed and all(line[:40].replace('"', "&quot;") in html for line in needed)
    assert {"Baritone", "Soprano", "Samba"} <= {w for inst, _ in ic.required_credits() for w in inst.split()[:1]}
    app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    assert "from instrument_credits import render_instrument_credits" in app
