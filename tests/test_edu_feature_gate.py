"""With the education feature off, Music Practice Coach is what it was before.

The owner's requirement: ordinary users experience no unintended changes, and disabling the feature
restores the existing experience. The navigation entry originally appeared regardless of the flag —
`STUDIO_PAGE_META` is a module-level dict — so this is asserted rather than assumed, in a
subprocess, because the flag is read at import time.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

PROBE = """
import json
import app_ui
import home_page
import home_destinations

journeys = [d.key for d in home_page._journey_cards()]
print(json.dumps({
    "nav": [p for p, _ in app_ui.STUDIO_PAGES],
    "top_nav": list(app_ui.TOP_NAV_PAGE_IDS),
    "simple_nav": list(app_ui.SIMPLE_NAV_PAGE_IDS),
    "quick_primary": list(app_ui.QUICK_NAV_ROW_PRIMARY),
    "quick_secondary": list(app_ui.QUICK_NAV_ROW_SECONDARY),
    "journey_cards": journeys,
}))
"""


def _probe(flag: str | None) -> dict:
    import json

    env = dict(os.environ)
    env.pop("EDU_FEATURE_ENABLED", None)
    if flag is not None:
        env["EDU_FEATURE_ENABLED"] = flag
    result = subprocess.run(
        [sys.executable, "-c", PROBE], capture_output=True, text=True, cwd=str(REPO), env=env
    )
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_feature_off_hides_the_navigation_entry():
    off = _probe(None)
    assert "education" not in off["nav"]
    assert "education" not in off["top_nav"]
    assert "education" not in off["simple_nav"]


def test_feature_off_hides_the_home_card():
    off = _probe(None)
    assert "journey_education" not in off["journey_cards"]


def test_feature_on_shows_both():
    on = _probe("1")
    assert "education" in on["nav"]
    assert "education" in on["simple_nav"]
    assert "journey_education" in on["journey_cards"]


def test_the_feature_changes_nothing_else_about_navigation():
    """Everything except the one entry and the one card must be identical either way."""
    off, on = _probe(None), _probe("1")
    assert [p for p in on["nav"] if p != "education"] == off["nav"]
    assert [p for p in on["simple_nav"] if p != "education"] == off["simple_nav"]
    assert on["quick_primary"] == off["quick_primary"]
    assert on["quick_secondary"] == off["quick_secondary"]
    assert [c for c in on["journey_cards"] if c != "journey_education"] == off["journey_cards"]


def test_quick_nav_rows_are_untouched_in_both_states():
    """A sixth quick-nav item would reflow the row for every user on every page."""
    for flag in (None, "1"):
        probe = _probe(flag)
        assert len(probe["quick_primary"]) == 5
        assert len(probe["quick_secondary"]) == 5
        assert "education" not in probe["quick_primary"]
        assert "education" not in probe["quick_secondary"]


def test_app_ui_and_edu_store_agree_on_the_flag():
    """app_ui reads the environment directly to avoid importing the education package; the two
    readings must not drift."""
    import app_ui

    import edu_store

    for value, expected in (("1", True), ("true", True), ("on", True), ("yes", True),
                            ("", False), ("0", False), ("off", False), ("no", False)):
        os.environ["EDU_FEATURE_ENABLED"] = value
        try:
            assert app_ui._education_feature_on() is expected, value
            assert edu_store.feature_enabled() is expected, value
        finally:
            os.environ.pop("EDU_FEATURE_ENABLED", None)
