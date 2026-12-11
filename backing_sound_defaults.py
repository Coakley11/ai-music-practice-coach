"""Backing Engine 2.0 sound switches: which ones are ON unless the server turns them off (BE2 batch 1, 2026-12-05).

The recorded instruments were switched on per server through environment variables / root-level Cloud Secrets, so
an app without those lines still played the synthesized band. Batch 1 makes the five proven base switches (recorded
drum kit, Steinway pianist, recorded upright bass in Jazz swing, recorded Rock guitar in the Rock groove, -22 LUFS
loudness match; proven 2026-11-11, on Dev by Secrets since) the default. A server can still turn any of them off
by setting it to "0" / "off" (an explicit value always wins; an unset or empty one takes the default).

Batch 2 (2026-12-07) adds the recorded horn section (MUSIC_HORNS) and the section-by-section accompaniment
(MUSIC_SECTION_ARRANGEMENT). The other experimental switches (Latin grooves,
Samba ensemble, band balance, arrangement plan) stay OFF by default here; each is its own later batch.
"""
from __future__ import annotations

import os

BASE_DEFAULTS: dict[str, str] = {
    "MUSIC_DRUM_KIT_V2": "1",
    "MUSIC_PIANO_V2": "recorded",
    "MUSIC_UPRIGHT_BASS": "recorded",
    "MUSIC_ROCK_GUITAR": "recorded",
    "MUSIC_BACKING_LOUDNESS": "match",
    # BE2 batch 2 (user 2026-12-07): the recorded horn section (trumpet, tenor sax, trombone) for every source.
    "MUSIC_HORNS": "1",
    # BE2 batch 2 (user 2026-12-07): the song's instrumentation plan played by the rhythm section, section by section
    # (backing_section_accompaniment: piano comping / voicing, drum variations and fills, bass development, Rock
    # guitar parts, the song's dynamic arc). "0" renders every take exactly as before.
    # BE2 batch 2A (2026-12-08): "instruments" -- the plan's guitars and winds by section, the rhythm section as before;
    # "1" (batch 2B) adds the rhythm section's part.
    "MUSIC_SECTION_ARRANGEMENT": "instruments",
}

# Shown on the developer line; OFF unless the server sets them.
EXPERIMENTAL_SWITCHES: tuple[str, ...] = (
    "MUSIC_LATIN_GROOVES",
    "MUSIC_SAMBA_ENSEMBLE",
    "MUSIC_SAMBA_AUTHENTIC",
    "MUSIC_BAND_BALANCE",
    "MUSIC_ARRANGEMENT_PLAN",
)


def sound_switch(name: str) -> str:
    """The switch's value: the server's own setting when it has one, else this build's default ("" = off)."""
    raw = os.environ.get(name)
    if raw is not None and str(raw).strip() != "":
        return str(raw)
    return BASE_DEFAULTS.get(name, "")


def switch_source(name: str) -> str:
    """"server" when the environment sets it, "default" otherwise (developer line)."""
    raw = os.environ.get(name)
    return "server" if raw is not None and str(raw).strip() != "" else "default"


__all__ = ("BASE_DEFAULTS", "EXPERIMENTAL_SWITCHES", "sound_switch", "switch_source")
