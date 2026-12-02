"""Structural form guard for Beginner AND Intermediate.

``test_beginner_form_guard.py`` guards Beginner only.  Kiss Me lost its FINAL
chorus at Intermediate as well and no test caught it - it was found by reading
the chart.  46 songs still drop whole sections at Intermediate with nothing
watching them, so this file adds the missing half and keeps the two levels
independent.

How it works, and why it is a ratchet rather than an approval:

* ``level_form_baseline.py`` lists, per level, every song that drops whole
  sections **today**, with the exact section names.  Those are recorded
  defects, not blessed behaviour.
* A song that starts dropping a section it did not drop before **fails**.
* A song that stops dropping (because it was fixed) also **fails**, with a
  message telling you to delete its baseline line.  A fix cannot leave a stale
  exception behind, so the allow-list can only shrink.
* The baseline sizes are asserted against literal expected counts, so the
  allowance cannot grow quietly: widening it means editing a number here, in
  the diff, where a reviewer sees it.
* Losing the song's **last chorus** is tracked separately and more strictly:
  a new instance fails even when the song already has an entry for some other
  section, because "the song stops before its final chorus" is the severest
  shape of this defect and must never hide behind an unrelated exception.

Retiring an exception (the supported fix, per song):

1. Give the song ``extensions.full_form_levels`` including that level - then
   the level keeps the whole stored form.  Only do that once the form itself is
   verified; Kiss Me was safe because 88 bars matched the record's duration,
   and Thinking Out Loud is NOT safe because its stored form is 1.55x too long.
2. Or, if the chart is deliberately a short practice excerpt rather than a
   truncation, set ``extensions.practice_excerpt`` to a non-empty reason.
3. Then delete its line from the baseline.

Nothing here changes any chart.  The guard is deliberately blind to WHY a
section is missing - that judgement belongs in the accuracy tracker.
"""

from __future__ import annotations

import pytest

from beginner_arrangement import ROLE_CHORUS, classify_section_role
from chart_level_arrangement import keeps_full_form, resolve_level_chart
from song_catalog.catalog import curated_song_records
from tests.level_form_baseline import (
    BEGINNER_FINAL_CHORUS_LOSS,
    BEGINNER_OMISSIONS,
    INTERMEDIATE_FINAL_CHORUS_LOSS,
    INTERMEDIATE_OMISSIONS,
)

LEVELS = ("Beginner", "Intermediate")

BASELINE = {
    "Beginner": BEGINNER_OMISSIONS,
    "Intermediate": INTERMEDIATE_OMISSIONS,
}
FINAL_CHORUS_BASELINE = {
    "Beginner": BEGINNER_FINAL_CHORUS_LOSS,
    "Intermediate": INTERMEDIATE_FINAL_CHORUS_LOSS,
}

# Measured on origin/dev 983e5692 (2026-11-28).  These are the sizes of the
# recorded defect, and they are asserted so the allowance cannot grow in
# silence.  Lower them when songs are fixed; raising one needs a reason in the
# accuracy tracker and a reviewer's eyes on this line.
EXPECTED_BASELINE_SIZE = {"Beginner": 69, "Intermediate": 46}
EXPECTED_FINAL_CHORUS_SIZE = {"Beginner": 28, "Intermediate": 7}

# The marker that distinguishes a deliberate short practice excerpt from a
# truncation.  No catalog row sets it yet; the guard honours it when one does,
# so a genuine excerpt can be retired from the baseline without being dressed
# up as a full-form fix.
EXCERPT_KEY = "practice_excerpt"


def _key(rec) -> str:
    return "%s|%s" % (rec.get("title") or "", rec.get("artist") or "")


def _is_documented_excerpt(rec) -> bool:
    ext = rec.get("extensions") or {}
    return bool(ext.get(EXCERPT_KEY))


def dropped_sections(rec, level) -> tuple[str, ...]:
    """Whole sections the level's chart does not contain, in chart order.

    Factored out so the mutation tests can drive it with fabricated records
    instead of the real catalog.
    """
    sections = rec.get("sections") or {}
    if not sections:
        return ()
    order = rec.get("section_order") or list(sections)
    if keeps_full_form(rec, level):
        return ()
    _version, resolved = resolve_level_chart(rec, level)
    return tuple(name for name in order if name not in resolved)


def last_chorus_name(rec) -> str | None:
    sections = rec.get("sections") or {}
    order = rec.get("section_order") or list(sections)
    choruses = [n for n in order if classify_section_role(n) == ROLE_CHORUS]
    return choruses[-1] if choruses else None


def loses_final_chorus(rec, level) -> bool:
    last = last_chorus_name(rec)
    return bool(last) and last in dropped_sections(rec, level)


@pytest.fixture(scope="module")
def records():
    return list(curated_song_records())


# --------------------------------------------------------------------------
# the ratchet
# --------------------------------------------------------------------------


@pytest.mark.parametrize("level", LEVELS)
def test_no_new_structural_omissions(records, level):
    """A song may not start dropping a section that is not already recorded."""
    baseline = BASELINE[level]
    problems = []
    for rec in records:
        if _is_documented_excerpt(rec):
            continue
        dropped = dropped_sections(rec, level)
        if not dropped:
            continue
        allowed = baseline.get(_key(rec))
        if allowed is None:
            problems.append(
                "%s: NEW omission at %s - drops %s. If this is correct, give the "
                "song extensions.full_form_levels for %s instead of widening the "
                "baseline." % (_key(rec), level, list(dropped), level)
            )
            continue
        unexpected = [name for name in dropped if name not in allowed]
        if unexpected:
            problems.append(
                "%s: drops %s at %s, which is not in its recorded baseline %s"
                % (_key(rec), unexpected, level, list(allowed))
            )
    assert not problems, "new structural omissions at %s:\n  %s" % (
        level,
        "\n  ".join(problems),
    )


@pytest.mark.parametrize("level", LEVELS)
def test_no_new_final_chorus_loss(records, level):
    """Stopping before the last chorus is tracked separately and strictly.

    A song already listed for dropping, say, a Vamp must not quietly begin
    dropping its final chorus under cover of that entry.
    """
    allowed = FINAL_CHORUS_BASELINE[level]
    offenders = sorted(
        _key(rec)
        for rec in records
        if not _is_documented_excerpt(rec)
        and loses_final_chorus(rec, level)
        and _key(rec) not in allowed
    )
    assert not offenders, (
        "these songs newly stop before their FINAL chorus at %s: %s" % (level, offenders)
    )


@pytest.mark.parametrize("level", LEVELS)
def test_baseline_entries_are_still_real(records, level):
    """A fixed song must have its baseline line deleted, not left behind."""
    baseline = BASELINE[level]
    by_key = {_key(rec): rec for rec in records}
    stale = []
    for key, expected in baseline.items():
        rec = by_key.get(key)
        if rec is None:
            stale.append("%s: no longer in the catalog - delete its line" % key)
            continue
        dropped = dropped_sections(rec, level)
        if not dropped:
            stale.append(
                "%s: no longer drops anything at %s - delete its line (it was %s)"
                % (key, level, list(expected))
            )
            continue
        gone = [name for name in expected if name not in dropped]
        if gone:
            stale.append(
                "%s: %s now kept at %s - narrow its line to %s"
                % (key, gone, level, list(dropped))
            )
    assert not stale, "stale baseline entries at %s:\n  %s" % (level, "\n  ".join(stale))


@pytest.mark.parametrize("level", LEVELS)
def test_the_allowance_does_not_grow_silently(level):
    assert len(BASELINE[level]) == EXPECTED_BASELINE_SIZE[level], (
        "the %s baseline now holds %d songs, expected %d. Shrinking it is the "
        "goal; growing it must be deliberate and reviewed."
        % (level, len(BASELINE[level]), EXPECTED_BASELINE_SIZE[level])
    )
    assert len(FINAL_CHORUS_BASELINE[level]) == EXPECTED_FINAL_CHORUS_SIZE[level], (
        "%d songs now lose their final chorus at %s, expected %d"
        % (len(FINAL_CHORUS_BASELINE[level]), level, EXPECTED_FINAL_CHORUS_SIZE[level])
    )


def test_the_two_levels_are_tracked_independently():
    """Fixing one level must not be mistaken for fixing the other.

    Kiss Me is the worked example: its final chorus was missing at Beginner
    AND Intermediate, and a Beginner-only guard saw only half the defect.
    """
    assert BASELINE["Beginner"] is not BASELINE["Intermediate"]
    only_intermediate = set(BASELINE["Intermediate"]) - set(BASELINE["Beginner"])
    assert only_intermediate, (
        "no song drops at Intermediate without also dropping at Beginner - "
        "suspicious: this guard exists because those cases are unguarded"
    )


@pytest.mark.parametrize("level", LEVELS)
def test_full_form_levels_is_honoured_per_level(records, level):
    """A song listing this level in full_form_levels drops nothing there."""
    for rec in records:
        declared = (rec.get("extensions") or {}).get("full_form_levels") or []
        if level in declared:
            assert dropped_sections(rec, level) == (), (
                "%s declares full_form_levels %s but still drops %s at %s"
                % (_key(rec), list(declared), list(dropped_sections(rec, level)), level)
            )


def test_full_form_at_one_level_does_not_imply_the_other(records):
    """The field is per level, so a song may keep full form at one only."""
    seen = False
    for rec in records:
        declared = (rec.get("extensions") or {}).get("full_form_levels") or []
        if not declared:
            continue
        seen = True
        for level in LEVELS:
            if level not in declared:
                continue
            assert keeps_full_form(rec, level), (
                "%s lists %s in full_form_levels but keeps_full_form() says no"
                % (_key(rec), level)
            )
    assert seen, "no catalog song declares full_form_levels - the fix path is dead"


@pytest.mark.parametrize("level", LEVELS)
def test_documented_excerpts_are_not_also_baselined(records, level):
    """An excerpt is a separate category, not a second kind of exception."""
    doubled = sorted(
        _key(rec)
        for rec in records
        if _is_documented_excerpt(rec) and _key(rec) in BASELINE[level]
    )
    assert not doubled, (
        "these songs are marked %s AND listed in the %s baseline; delete the "
        "baseline line so the excerpt is the single source of truth: %s"
        % (EXCERPT_KEY, level, doubled)
    )


def test_every_baseline_entry_names_sections_not_an_empty_tuple():
    """An entry with no sections would allow anything for that song."""
    for level in LEVELS:
        for key, sections in BASELINE[level].items():
            assert sections, "%s has an empty %s baseline entry" % (key, level)
            assert all(isinstance(s, str) and s for s in sections), (
                "%s has a non-string section in its %s entry" % (key, level)
            )


# --------------------------------------------------------------------------
# mutation tests: prove the guard actually detects what it claims to
# --------------------------------------------------------------------------


def _fake_record(*, title, sections, order, level_charts=None, extensions=None):
    """A catalog-shaped record.  chart_versions drives resolve_level_chart."""
    rec = {
        "title": title,
        "artist": "Test Artist",
        "genre": "Jazz",
        "key": "C",
        "sections": sections,
        "section_order": list(order),
        "chart_versions": level_charts or {},
        "chart_status": "practice_level_verified",
        "extensions": extensions or {},
    }
    return rec


FULL = {
    "Verse 1": ["C"],
    "Chorus 1": ["F"],
    "Verse 2": ["C"],
    "Bridge": ["Am"],
    "Chorus 2": ["F"],
}
ORDER = ["Verse 1", "Chorus 1", "Verse 2", "Bridge", "Chorus 2"]

# Same song with no bridge.  Needed because the Beginner level applies a
# ROLE-BASED TRIM on top of whatever chart it is given - see
# test_the_beginner_trim_applies_on_top_of_a_supplied_chart - so a fixture
# containing a Bridge can never be "clean" at Beginner.
NO_BRIDGE = {
    "Verse 1": ["C"],
    "Chorus 1": ["F"],
    "Verse 2": ["C"],
    "Chorus 2": ["F"],
}
NO_BRIDGE_ORDER = ["Verse 1", "Chorus 1", "Verse 2", "Chorus 2"]


def test_mutation_a_missing_intermediate_section_is_detected():
    """Strip a section from the Intermediate chart only."""
    trimmed = {k: v for k, v in FULL.items() if k != "Bridge"}
    rec = _fake_record(
        title="Mutant Intermediate",
        sections=FULL,
        order=ORDER,
        level_charts={
            "Beginner": FULL,
            "Intermediate": trimmed,
            "Advanced": FULL,
        },
    )
    control = _fake_record(
        title="Control Intermediate",
        sections=FULL,
        order=ORDER,
        level_charts={"Beginner": FULL, "Intermediate": FULL, "Advanced": FULL},
    )
    # The mutation is detected at the level it was made...
    assert dropped_sections(control, "Intermediate") == ()
    assert dropped_sections(rec, "Intermediate") == ("Bridge",)
    # ...and changes nothing at the other level.  Compared against the control
    # rather than against (), because Beginner trims a Bridge by role anyway.
    assert dropped_sections(rec, "Beginner") == dropped_sections(control, "Beginner")
    assert _key(rec) not in BASELINE["Intermediate"], "fixture name must be unlisted"


def test_mutation_a_missing_final_chorus_is_detected_at_intermediate():
    """The severe case: the Intermediate chart stops before the last chorus."""
    trimmed = {k: v for k, v in FULL.items() if k != "Chorus 2"}
    rec = _fake_record(
        title="Mutant Final Chorus",
        sections=FULL,
        order=ORDER,
        level_charts={
            "Beginner": FULL,
            "Intermediate": trimmed,
            "Advanced": FULL,
        },
    )
    assert last_chorus_name(rec) == "Chorus 2"
    assert loses_final_chorus(rec, "Intermediate") is True
    assert loses_final_chorus(rec, "Beginner") is False


def test_mutation_full_form_levels_suppresses_the_finding_for_that_level_only():
    """The documented fix works, and only where it is declared."""
    trimmed = {k: v for k, v in FULL.items() if k != "Chorus 2"}
    charts = {"Beginner": trimmed, "Intermediate": trimmed, "Advanced": FULL}
    rec = _fake_record(
        title="Mutant Declared",
        sections=FULL,
        order=ORDER,
        level_charts=charts,
        extensions={"full_form_levels": ["Intermediate"]},
    )
    assert dropped_sections(rec, "Intermediate") == ()
    # Beginner also trims the Bridge by role, so assert on the chorus itself.
    assert "Chorus 2" in dropped_sections(rec, "Beginner")
    assert loses_final_chorus(rec, "Beginner") is True
    assert loses_final_chorus(rec, "Intermediate") is False


def test_mutation_an_unmutated_record_is_clean_at_both_levels():
    """The guard must not fire on a song that keeps everything.

    Uses the bridge-less fixture: with a Bridge present, Beginner would trim it
    by role and no record could be clean there.
    """
    rec = _fake_record(
        title="Control",
        sections=NO_BRIDGE,
        order=NO_BRIDGE_ORDER,
        level_charts={
            "Beginner": NO_BRIDGE,
            "Intermediate": NO_BRIDGE,
            "Advanced": NO_BRIDGE,
        },
    )
    for level in LEVELS:
        assert dropped_sections(rec, level) == (), level
        assert loses_final_chorus(rec, level) is False, level


def test_the_beginner_trim_applies_on_top_of_a_supplied_chart():
    """Measured, and worth stating: a per-song Beginner chart is NOT final.

    Giving ``chart_versions['Beginner']`` the complete form does not make
    Beginner play the complete form - the role-based trim still removes a
    Bridge. That is why 69 songs drop sections at Beginner: most of those
    omissions are generated by the trim rather than authored per song. It also
    means ``extensions.full_form_levels`` is the only per-song override that
    actually works, which is exactly what this guard tells people to use.
    """
    rec = _fake_record(
        title="Trim Probe",
        sections=FULL,
        order=ORDER,
        level_charts={"Beginner": FULL, "Intermediate": FULL, "Advanced": FULL},
    )
    assert dropped_sections(rec, "Beginner") == ("Bridge",)
    assert dropped_sections(rec, "Intermediate") == ()

    declared = _fake_record(
        title="Trim Probe Declared",
        sections=FULL,
        order=ORDER,
        level_charts={"Beginner": FULL, "Intermediate": FULL, "Advanced": FULL},
        extensions={"full_form_levels": ["Beginner"]},
    )
    assert dropped_sections(declared, "Beginner") == ()


def test_mutation_the_excerpt_marker_is_recognised():
    trimmed = {k: v for k, v in FULL.items() if k != "Chorus 2"}
    rec = _fake_record(
        title="Mutant Excerpt",
        sections=FULL,
        order=ORDER,
        level_charts={"Beginner": trimmed, "Intermediate": trimmed, "Advanced": FULL},
        extensions={EXCERPT_KEY: "16-bar teaching excerpt, not a truncation"},
    )
    assert _is_documented_excerpt(rec) is True
    # the marker does not change the measurement, only how callers treat it
    assert "Chorus 2" in dropped_sections(rec, "Beginner")
