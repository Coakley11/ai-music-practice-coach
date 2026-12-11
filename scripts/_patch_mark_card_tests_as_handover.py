# -*- coding: utf-8 -*-
"""Mark the Backing-card tests as the handover they are.

I fixed ``song_identity_style.catalog_genre`` myself and broke four Custom and
Composition guard tests, then fixed that and broke a fifth, then fixed that and
broke the four again. Three breakages in a row on a function I do not own, with
semantics across catalog, Custom and Composition picks that I was learning by
watching tests fail. So that file is reverted to its Dev state and the change
goes to Backing Claude as a proposal, which is what they asked for.

The tests stay, as xfail(strict=True): they document exactly what the card
should do, they are the evidence for the proposal, and the moment Backing lands
it they turn into XPASS and fail the suite, which is the reminder to delete
these markers.

``resolve_pick_key`` - the fix for the serious symptom, the song vanishing - is
catalog-owned, verified over all 170 songs, and stays.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "tests" / "test_multigenre_song_identity.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

REASON = (
    "Handover to Backing Claude: song_identity_style.catalog_genre still "
    "returns the pick key's genre prefix first, so a song reached through a "
    "secondary genre wears that genre's Backing card. The fix is a one-line "
    "reorder in a Backing-owned file; proposed with this evidence. When it "
    "lands these xfails become XPASS - delete the markers then."
)

CLASS_OLD = '''class TestTheBackingCardShowsTheSongsOwnGenre:
    """Defect 3. The owner's rule: identity must not change with the entry
    point."""
'''
CLASS_NEW = f'''@pytest.mark.xfail(strict=True, reason=(
    "{REASON}"
))
class TestTheBackingCardShowsTheSongsOwnGenre:
    """Defect 3. The owner's rule: identity must not change with the entry
    point.

    NOT YET FIXED - see the xfail reason. These assertions passed against a
    local change to song_identity_style.py that was reverted because that file
    is Backing-owned and my edits to it kept breaking the Custom and
    Composition key guards.
    """
'''

# Two of these live outside that class; move the card assertions out of the
# resolution test and into their own xfail test.
SCENARIO_OLD = '''        # A pick key naming a genre the song GENUINELY belongs to is a real
        # index entry - it is what the picker builds when you browse under Pop -
        # so it is honoured rather than rewritten. Canonicalising it to the
        # primary genre would leave the dropdown holding a value absent from
        # the Pop-filtered option list. Identity does not come from it:
        # catalog_genre still says Soul, which is what the card renders.
        via_pop = format_pick_key("Pop", label_of(smooth))
        assert resolve_pick_key(via_pop, song_picker_catalog=picker) == via_pop
        assert catalog_genre(via_pop, title="Smooth Operator", record=smooth) == "Soul"'''
SCENARIO_NEW = '''        # A pick key naming a genre the song GENUINELY belongs to is a real
        # index entry - it is what the picker builds when you browse under Pop -
        # so it is honoured rather than rewritten. Canonicalising it to the
        # primary genre would leave the dropdown holding a value absent from
        # the Pop-filtered option list.
        via_pop = format_pick_key("Pop", label_of(smooth))
        assert resolve_pick_key(via_pop, song_picker_catalog=picker) == via_pop'''

CARD_TEST_OLD = '''    def test_the_backing_card_would_have_shown_soul_not_pop(self, by_title):
        smooth = by_title["Smooth Operator"]
        assert catalog_genre(format_pick_key("Pop", label_of(smooth)),
                             title="Smooth Operator", record=smooth) == "Soul"'''
CARD_TEST_NEW = f'''    @pytest.mark.xfail(strict=True, reason=(
        "{REASON}"
    ))
    def test_the_backing_card_would_have_shown_soul_not_pop(self, by_title):
        """The second half of what the owner saw. Identity must not follow the
        entry point even when the pick key legitimately names a secondary
        genre."""
        smooth = by_title["Smooth Operator"]
        assert catalog_genre(format_pick_key("Pop", label_of(smooth)),
                             title="Smooth Operator", record=smooth) == "Soul"'''

for name, old in (("class", CLASS_OLD), ("scenario", SCENARIO_OLD), ("card test", CARD_TEST_OLD)):
    if body.count(old) != 1:
        raise SystemExit(f"{name}: {body.count(old)} matches")

body = body.replace(CLASS_OLD, CLASS_NEW)
body = body.replace(SCENARIO_OLD, SCENARIO_NEW)
body = body.replace(CARD_TEST_OLD, CARD_TEST_NEW)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
