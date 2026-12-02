"""The saved-key diagnostic is read-only and sorts keys into user choices, Originals, likely leaks and ambiguous."""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "diagnose_saved_practice_keys.py"


def _mod():
    spec = importlib.util.spec_from_file_location("diagnose_saved_practice_keys", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _pick(title):
    from song_catalog.catalog import format_pick_key, load_song_catalog

    lib = load_song_catalog()
    picker = next((x for x in lib if isinstance(x, dict)), {}) if isinstance(lib, tuple) else lib
    for genre, labels in (picker or {}).items():
        for label in labels:
            if str(label).split(" \u2014 ")[0].strip() == title:
                return format_pick_key(genre, label)
    pytest.skip(title)


def test_classes_and_nothing_is_changed():
    perfect, jt, say = _pick("Perfect"), _pick("Just the Two of Us"), _pick("Say")
    state = {"music": {"practice_key_by_source": {perfect: "Bb", jt: "Db", say: "Bb", "custom::trial": "F"},
                       "practice_key_user_override_picks": [say]}}
    before = copy.deepcopy(state)
    rows = {r["pick"]: r["class"] for r in _mod().classify(state)}
    assert rows[perfect] == "likely_leaked"  # Say's B flat on an unmarked Perfect (Original A flat)
    assert rows[jt] == "original"
    assert rows[say] == "user_choice"
    assert rows["custom::trial"] == "not_judged"
    assert state == before
