"""Key Cycling may silence other iframe audio only while it really owns the audio (2026-12-02).

Karaoke report: the Key Cycling tick (``enforceAudibleSurfaces``) is installed once per tab by any
render of the persistent-player bridge -- including the Off / teardown *disable* command -- and is
never cleared. Its "Lead-sheet iframe must not double the audible mix" step paused every unmuted
playing iframe ``<audio>`` with Key Cycling Off, so the Karaoke countdown's ``#live-audio`` stopped
after 0.23 s. The step now needs Key Cycling enabled AND one of its own ``kc-*`` elements sounding
(or a Key Cycling Pause being held).
"""

from __future__ import annotations

import re

from backing_key_cycle import cycle_persistent_player_bridge_html


def _enforce_body() -> str:
    html = cycle_persistent_player_bridge_html(cmd_json='{"enabled": false, "epoch": 0}')
    start = html.index("function enforceAudibleSurfaces()")
    end = html.index("let hold = String(parentWin.__kcAudibleHold", start)
    return html[start:end]


def _iframe_step(body: str) -> tuple[str, str]:
    """(text before the iframe loop, the statement that starts the loop)."""
    loop = body.index("parentDoc.querySelectorAll('iframe')")
    line_start = body.rindex("\n", 0, loop)
    return body[:line_start], body[line_start:loop]


def test_iframe_pause_is_gated_on_cycling_owning_audio():
    body = _enforce_body()
    before, lead_in = _iframe_step(body)
    assert lead_in.strip() == "", lead_in
    assert re.search(r"if \(kcOwnsAudio\) try \{\s*$", before), "the iframe pause must run only when kcOwnsAudio"
    assert "let kcOwnsAudio = false;" in before


def test_owns_audio_needs_enabled_and_a_sounding_kc_element_or_held_pause():
    body = _enforce_body()
    before, _ = _iframe_step(body)
    own = before[before.index("let kcOwnsAudio = false;"):]
    # Disabled Key Cycling (the Off / teardown command sets state.enabled = false) never owns audio.
    assert re.search(r"if \(state\.enabled\) \{\s*kcOwnsAudio =", own)
    # Its own elements only: audio[id^="kc-"], unmuted and sounding.
    assert "audio[id^=\"kc-\"]" in own
    for cond in ("!k.paused", "!k.ended", "!k.muted", "Number(k.volume || 0) > 0.01"):
        assert cond in own, cond
    # A held Key Cycling Pause still keeps every surface silent.
    assert "!!state.userPaused" in own
    # Failure to inspect must not silence other players.
    assert "catch (eOwn) { kcOwnsAudio = false; }" in own


def test_disable_command_still_marks_cycling_disabled():
    """The gate relies on the disable command setting state.enabled = false."""
    html = cycle_persistent_player_bridge_html(cmd_json='{"enabled": false, "epoch": 0}')
    i = html.index("if (!cmd.enabled) {")
    assert "state.enabled = false;" in html[i:i + 200]
