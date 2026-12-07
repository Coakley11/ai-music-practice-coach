"""Matched-loudness A/B excerpts: Horn section OFF vs ON (recorded trumpet + tenor sax).

For the listening review of backing_catalog_horns (Catalog songs) and Style Jam's Horn section (the Jazz quintet's
horns over a Style Jam). Each pair is the same take rendered twice -- once as today, once with the horns -- through
the same renderer the app uses (backing_audio.synthesize_chords_to_numpy), with Dev's sound switches.

    python scripts/render_horns_ab_20261130.py OUT_DIR [--seconds 75] [--only fly,blues] [--mp3] [--target -18]

Writes ``<name>_A_off.wav`` / ``<name>_B_horns.wav`` (and .mp3 with --mp3 when ffmpeg is on PATH) plus
``summary.json`` (style, BPM, bars, the horns' phrase plan, loudness, peaks; for a song's Horn section also what each
playing phrase plays -- ``horn_figures`` -- its note count and the horns that played, the trombone included when its
pack is present) into OUT_DIR.

Memory: renders ONE take at a time and frees it (and collects) before the next; peak = one full take plus its horn
stage (the same as a Jam Session Generator quintet take). Run it alone (heavy-job lock), not beside a test suite.

Songs (verified in the catalog 2026-11-30): Fly Me to the Moon (Bart Howard, Jazz swing), All of Me (Jazz Standard,
Jazz swing -- not the John Legend ballad), Blue Bossa (Kenny Dorham, Bossa nova), 12-Bar Blues in F (Traditional,
Blues groove), Superstition (Stevie Wonder, Funk groove), and a generated Style Jam (Jazz Swing, Bb, Mellow, Medium).
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import time

# Dev's sound switches (the Horn section needs MUSIC_HORNS and the trumpet + tenor packs). Set before any backing
# module is imported: several read them at import time.
DEV_ENV = {
    "MUSIC_DRUM_KIT_V2": "1",
    "MUSIC_PIANO_V2": "recorded",
    "MUSIC_UPRIGHT_BASS": "recorded",
    "MUSIC_ROCK_GUITAR": "recorded",
    "MUSIC_BACKING_LOUDNESS": "match",
    "MUSIC_HORNS": "1",
}

ROOT = pathlib.Path(__file__).resolve().parents[1]

# (name, title, artist, loops)
SONGS = (
    ("fly", "Fly Me to the Moon", "Bart Howard", 1),
    ("allofme", "All of Me", "Jazz Standard", 1),
    ("bluebossa", "Blue Bossa", "Kenny Dorham", 1),
    ("blues", "12-Bar Blues in F", "Traditional", 3),
    ("superstition", "Superstition", "Stevie Wonder", 2),
)
STYLE_JAM = ("stylejam", "Jazz Swing", "Bb", 132, 3)  # (name, Style Jam style, key, BPM, passes)
LEVEL = "Intermediate"


def _setup_env(keep_env: bool) -> None:
    for k, v in DEV_ENV.items():
        if keep_env:
            os.environ.setdefault(k, v)
        else:
            os.environ[k] = v
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)


def _catalog_song(title: str, artist: str) -> dict:
    from song_catalog.catalog import load_song_catalog

    records = load_song_catalog()[3]
    for r in records:
        if r.get("title") == title and r.get("artist") == artist:
            return dict(r)
    raise SystemExit(f"not in the catalog: {title} / {artist}")


def _events(sections: dict, song_data: dict | None, style: str, meter: str) -> list[dict]:
    """The chord events the Backing page builds for a full-song take (harmonic-rhythm feel as the app applies it)."""
    from harmonic_rhythm_intelligence import apply_harmonic_rhythm_intelligence
    from songs.form import section_names_from_song, section_order

    names = section_names_from_song(song_data)
    try:
        sections = apply_harmonic_rhythm_intelligence(
            sections, groove_style=style, time_signature=meter, humanize_level="Strong", preserve_exact_timing=False,
            section_names=names, song_data=song_data,
        ).sections
    except Exception as err:  # the A/B stays matched either way: both takes use the same events
        print(f"  (harmonic-rhythm feel skipped: {err})")
    out = []
    for name, chords in section_order(sections, section_names=names):
        for i, chord in enumerate(chords):
            out.append({"chord": chord, "section": name, "bar_in_section": i, "section_bars": len(chords)})
    return out


def _profile(style: str, bpm: int, key: str, meter: str, mood: str = "", intensity: str = ""):
    try:
        from backing_musical_profile import resolve_backing_musical_profile

        return resolve_backing_musical_profile(style=style, mood=mood, intensity=intensity, tempo=int(bpm), key=key,
                                               level=LEVEL, time_signature=meter)
    except Exception:
        return None


def _match(audio, sr: int, target: float, seconds: float):
    """The excerpt at ``target`` LUFS, peaks under -1 dBFS (the app's own limiter)."""
    import numpy as np

    import backing_loudness as bl

    x = np.asarray(audio[: int(seconds * sr)] if seconds > 0 else audio, dtype=np.float64).copy()
    before = bl.integrated_lufs(x, sr)
    if not math.isfinite(before):
        return x, before, before
    x *= 10 ** ((target - before) / 20.0)
    x, _st = bl.limit(x, sr, 10 ** (bl.CEILING_DBFS / 20.0), owned=True)
    return x, before, bl.integrated_lufs(x, sr)


def _write(path: pathlib.Path, audio, sr: int, mp3: bool) -> None:
    import backing_audio as ba

    path.write_bytes(ba.pcm16_wav_bytes_from_float(audio, sr))
    if mp3 and shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-codec:a", "libmp3lame", "-b:a", "192k",
                        str(path.with_suffix(".mp3"))], check=False)


def _render_pair(name: str, out_dir: pathlib.Path, args, render_off, render_on, info: dict) -> dict:
    import backing_audio as ba

    row = dict(info)
    for tag, render in (("A_off", render_off), ("B_horns", render_on)):
        t0 = time.perf_counter()
        audio, sr = render()
        stats = dict(ba.LAST_MIX_STATS)
        seconds_total = len(audio) / sr
        excerpt, lufs_in, lufs_out = _match(audio, sr, args.target, args.seconds)
        del audio
        _write(out_dir / f"{name}_{tag}.wav", excerpt, sr, args.mp3)
        row[tag] = {
            "render_sec": round(time.perf_counter() - t0, 1),
            "take_sec": round(seconds_total, 1),
            "excerpt_lufs_before_match": round(lufs_in, 2) if math.isfinite(lufs_in) else None,
            "excerpt_lufs": round(lufs_out, 2) if math.isfinite(lufs_out) else None,
            "horns_rms": stats.get("horns_rms"),
            "horn_textures": stats.get("horn_textures"),
            # A song's Horn section: what each phrase that plays plays, how many notes it wrote, which horns played.
            "horn_figures": stats.get("horn_figures"),
            "horn_note_counts": stats.get("horn_note_counts"),
            "horn_parts": stats.get("horn_parts"),
            "catalog_horns": stats.get("catalog_horns", False),
            "master_lufs_out": stats.get("master_lufs_out"),
        }
        del excerpt
        gc.collect()
        print(f"  {name} {tag}: {row[tag]['render_sec']} s render, take {row[tag]['take_sec']} s, "
              f"textures {row[tag]['horn_textures']}")
        if row[tag]["horn_figures"]:
            counts = dict(row[tag]["horn_note_counts"] or ())
            print("    " + " | ".join(f"bar {b + 1}: {f} ({counts.get(b, 0)} notes)"
                                      for b, f in row[tag]["horn_figures"] if f != "rest"))
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir")
    ap.add_argument("--seconds", type=float, default=75.0, help="excerpt length from the top (0 = the whole take)")
    ap.add_argument("--target", type=float, default=-18.0, help="LUFS both excerpts of a pair are matched to")
    ap.add_argument("--only", default="", help="comma list of names: fly,allofme,bluebossa,blues,superstition,stylejam")
    ap.add_argument("--mp3", action="store_true", help="also write .mp3 (needs ffmpeg on PATH)")
    ap.add_argument("--keep-env", action="store_true", help="keep sound switches already set in the environment")
    args = ap.parse_args()
    _setup_env(args.keep_env)
    out_dir = pathlib.Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    only = {s.strip() for s in args.only.split(",") if s.strip()}

    import backing_audio as ba
    import backing_catalog_horns as ch
    from songs.playback_defaults import default_bpm_for_song_data, default_groove_for_song

    if not ch.horns_playable():
        raise SystemExit("the horns cannot play here: MUSIC_HORNS and assets/instruments/{trumpet,tenor_sax} needed")
    print(f"trombone third part (Jazz / Blues / Funk): {'on' if ch.trombone_playable() else 'off (no pack)'}")

    summary = {"env": {k: os.environ.get(k) for k in DEV_ENV} | {
        "MUSIC_ARRANGEMENT_PLAN": os.environ.get("MUSIC_ARRANGEMENT_PLAN"),
        "MUSIC_BAND_BALANCE": os.environ.get("MUSIC_BAND_BALANCE")}, "pairs": []}
    for name, title, artist, loops in SONGS:
        if only and name not in only:
            continue
        song = _catalog_song(title, artist)
        style = default_groove_for_song(song, infer_fn=ba.infer_groove_style)
        meter = str((song.get("extensions") or {}).get("time_signature") or "4/4")
        bpm = int(default_bpm_for_song_data(song) or 100)
        horns = ch.horns_for_take(True, style, meter, genre=song.get("genre"))
        print(f"{name}: {title} - {artist} | {style} | {bpm} BPM | {meter} | horns {horns or 'NOT ELIGIBLE'}")
        if not horns:
            summary["pairs"].append({"name": name, "title": title, "style": style, "skipped": "not eligible"})
            continue
        events = _events(dict(song["sections"]), song, style, meter)
        profile = _profile(style, bpm, str(song.get("key") or "C"), meter)
        kw = dict(bpm=bpm, loops=loops, style=style, level=LEVEL, song_title=title, song_artist=artist,
                  time_signature=meter, musical_profile=profile, strings=True)  # Strings: the Backing default
        # The phrase plan actually played is in each take's horn_textures (LAST_MIX_STATS), seeded as the app seeds it.
        info = {"name": name, "title": title, "artist": artist, "style": style, "bpm": bpm, "meter": meter,
                "loops": loops, "bars": len(events) * loops, "sections": [e["section"] for e in events if e["bar_in_section"] == 0]}
        summary["pairs"].append(_render_pair(
            name, out_dir, args,
            lambda: ba.synthesize_chords_to_numpy(events, **kw),
            lambda: ba.synthesize_chords_to_numpy(events, horns=horns, **kw),
            info,
        ))
        del events, profile
        gc.collect()

    name, sj_style, key, bpm, passes = STYLE_JAM
    if not only or name in only:
        from backing_performance_plan import resolve_performance_plan
        from improvisation_intelligence import generate_style_progression
        from songs.playback_defaults import normalize_groove_label

        sections = generate_style_progression(style=sj_style, key_center=key, difficulty=LEVEL, mood="Mellow", seed=11)
        style = normalize_groove_label(sj_style)
        events = _events(dict(sections), None, style, "4/4")
        ensemble = ch.style_jam_ensemble("On", sj_style)
        print(f"{name}: Style Jam {sj_style} in {key} | {style} | {bpm} BPM | ensemble {ensemble or 'NOT PLAYABLE'}")
        plans = {e: resolve_performance_plan(style=style, mood="Mellow", intensity="Medium", level=LEVEL, ensemble=e)
                 for e in ("", ensemble)}
        kw = dict(bpm=bpm, loops=passes, style=style, level=LEVEL, song_title="", song_artist="", time_signature="4/4",
                  musical_profile=_profile(style, bpm, key, "4/4", "Mellow", "Medium"), strings=True)
        info = {"name": name, "title": f"Style Jam {sj_style}", "style": style, "bpm": bpm, "loops": passes,
                "bars": len(events) * passes, "sections": list(sections), "plan_off": plans[""].tag(),
                "plan_on": plans[ensemble].tag()}
        summary["pairs"].append(_render_pair(
            name, out_dir, args,
            lambda: ba.synthesize_chords_to_numpy(events, performance=plans[""], **kw),
            lambda: ba.synthesize_chords_to_numpy(events, performance=plans[ensemble], **kw),
            info,
        ))
        del events, plans
        gc.collect()

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"wrote {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
