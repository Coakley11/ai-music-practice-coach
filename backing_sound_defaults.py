"""Backing Engine 2.0 sound switches: which ones are ON unless the server turns them off (BE2 batch 1, 2026-12-05).

The recorded instruments were switched on per server through environment variables / root-level Cloud Secrets, so
an app without those lines still played the synthesized band. Batch 1 makes the five proven base switches (recorded
drum kit, Steinway pianist, recorded upright bass in Jazz swing, recorded Rock guitar in the Rock groove, -22 LUFS
loudness match; proven 2026-11-11, on Dev by Secrets since) the default. A server can still turn any of them off
by setting it to "0" / "off" (an explicit value always wins; an unset or empty one takes the default).

Experimental switches (horns, Latin grooves, Samba ensemble, band balance, arrangement plan) stay OFF by default
here; each is its own later batch.
"""
from __future__ import annotations

import os

BASE_DEFAULTS: dict[str, str] = {
    "MUSIC_DRUM_KIT_V2": "1",
    "MUSIC_PIANO_V2": "recorded",
    "MUSIC_UPRIGHT_BASS": "recorded",
    "MUSIC_ROCK_GUITAR": "recorded",
    "MUSIC_BACKING_LOUDNESS": "match",
}

# Shown on the developer line; OFF unless the server sets them.
EXPERIMENTAL_SWITCHES: tuple[str, ...] = (
    "MUSIC_HORNS",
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
