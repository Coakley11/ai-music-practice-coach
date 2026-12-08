"""AMI M2 revision (owner 2026-12-07): a named chart section is honoured or explicitly refused - "over the Head" was silently built
over the Intro - and a generated improvisation is titled for what it is, not "Natural Minor In F# (written)"."""

from __future__ import annotations

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami.musical_idea_knowledge import extract_requested_section, resolve_chart_section
from tests.test_ami_song_improv_editable import _ask, _no_live_api, _session  # noqa: F401

HEAD_CHART = {"Intro": ["Am9", "Am9", "Am9", "Am9"], "Head": ["Am9", "Am9", "Cm9", "F13", "Bbmaj9", "Bbmaj9", "Bm7b5", "E7"]}
HEAD_CTX = {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96, "display_key": "Am",
            "active_song": {"title": "Head Test", "key": "Am", "default_key": "Am"},
            "chart_sections": HEAD_CHART, "chart_sections_key": "Am", "active_section": "Intro"}
NO_HEAD_CTX = {**HEAD_CTX, "chart_sections": {"Intro": HEAD_CHART["Intro"], "A": HEAD_CHART["Head"]}}


@pytest.mark.parametrize("q", ["Create a four-bar improvisation over the Head", "Give me a lick over the head",
                               "Write an improvisation through the head", "Practice the head"])
def test_the_head_is_a_section_name(q):
    assert extract_requested_section(q) == "head"
    assert extract_requested_section(q, HEAD_CHART) == "head"
    assert resolve_chart_section("head", chart_sections=HEAD_CHART)["section"] == "Head"


def test_any_section_name_on_the_chart_counts_longest_first():
    chart = {"Intro": ["C"], "Shout Chorus": ["F"], "Chorus": ["G"]}
    assert extract_requested_section("A lick over the shout chorus", chart) == "shout chorus"
    assert extract_requested_section("A lick over the chorus", chart) == "chorus"
    assert extract_requested_section("A lick over part B", chart) == "b"          # lettered parts keep their own rule


def test_a_missing_head_is_refused_by_name_not_replaced():
    res = resolve_chart_section("head", chart_sections=NO_HEAD_CTX["chart_sections"])
    assert res["ok"] is False and "**head**" in res["message"].lower() and "Intro" in res["message"]     # the word as asked (dev convention)


def _title(s):
    return str(((cs.current_version(s) or {}).get("exercise") or {}).get("provenance", {}).get("title") or "")


def test_an_improvisation_over_the_head_is_built_over_the_head_and_named_for_it():
    s = _session("alto")
    r = _ask(s, "Create a four-bar improvisation over the Head", HEAD_CTX)
    assert "Intro" not in r.direct_answer.split("\n")[0], r.direct_answer[:200]
    assert "Head" in r.direct_answer.split("\n")[0], r.direct_answer[:200]
    title = _title(s) or r.direct_answer
    assert "Natural Minor" not in title and "(written)" not in title, title


def test_an_improvisation_over_a_head_the_chart_lacks_is_refused_and_nothing_is_built():
    s = _session("alto")
    r = _ask(s, "Create a four-bar improvisation over the Head", NO_HEAD_CTX)
    assert "doesn't have a section labeled **head**" in r.direct_answer.lower(), r.direct_answer[:200]
    assert cs.current_version(s) is None or not (cs.current_version(s) or {}).get("exercise")


def test_an_improvisation_with_no_section_named_is_not_titled_after_a_scale():
    s = _session("alto")
    r = _ask(s, "Create a four-bar improvisation", HEAD_CTX)
    title = _title(s)
    for text in (title, r.direct_answer.split("\n")[0]):
        assert "Natural Minor" not in text and "(written)" not in text, text
