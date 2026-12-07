"""Full-song listening samples for BE2 batch 2 (the section-by-section arrangement + the rebalanced musician's room).

Renders ~6 complete songs (2-4 minutes each) across styles, before / after, with and without a tenor-sax player, and
writes WAVs plus a manifest (render times, the plan, horn phrases played for a pianist vs a tenor player) to a folder.

    python tools/render_be2_batch2_samples.py OUT_DIR [--songs jazz,pop] [--sr 44100] [--baseline-repo DIR]

* "before" = the same code with ``MUSIC_SECTION_ARRANGEMENT=0`` (today's rhythm section); "after" = the switch on.
  The tenor player's "before" already has the rebalanced room (that change is not behind the switch): pass
  ``--baseline-repo`` (a checkout of the commit before batch 2's accompaniment work, e.g. a worktree at 78989787) to
  render "before" there instead -- the script then also checks that this repo with the switch off renders the
  pianist's takes byte-identical to the baseline (the rollback switch restores today's sound exactly).
* Heavy: every song is a full render (~10-40 s each on a laptop). Run it only while holding the shared test slot.

Nothing here changes the app; the songs are generic practice charts (no catalog data, no lyrics).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve()


def _sec(name, bars, chords):
    chords = chords if isinstance(chords, (list, tuple)) else [chords]
    return [(name, bars, chords)]


_A = ["Dm7", "G7", "Cmaj7", "Cmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7"]
_B = ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7", "G7", "Cmaj7", "A7"]
_BLUES = ["F7", "Bb7", "F7", "F7", "Bb7", "Bb7", "F7", "D7", "Gm7", "C7", "F7", "C7"]
_PV, _PC, _PB = ["C", "Am", "F", "G"], ["F", "G", "Em7", "Am"], ["Dm7", "Em7", "Fmaj7", "G"]

# name -> (title, style, BPM, sections [(label, bars, chords)], loops, horn style?)
SONGS = {
    # A jazz AABA standard: head, solo choruses (the passes in between), out head -- 3 x 32 bars at 160 = 2.4 min.
    "jazz": ("BE2 sample - jazz AABA", "Jazz swing", 160,
             [("A1", 8, _A), ("A2", 8, _A), ("B", 8, _B), ("A3", 8, _A)], 3),
    # Pop verse / chorus with a bridge and a solo -- 72 bars at 104 = 2.8 min.
    "pop": ("BE2 sample - pop verse chorus", "Pop groove", 104,
            [("Intro", 4, "C"), ("Verse 1", 8, _PV), ("Pre-Chorus", 4, ["Dm7", "G"]), ("Chorus", 8, _PC),
             ("Verse 2", 8, _PV), ("Pre-Chorus", 4, ["Dm7", "G"]), ("Chorus", 8, _PC), ("Bridge", 8, _PB),
             ("Solo", 8, _PV), ("Final Chorus", 8, _PC), ("Outro", 4, "C")], 1),
    # 12-bar blues: two heads, two solo choruses, two out choruses -- 72 bars at 112 = 2.6 min.
    "blues": ("BE2 sample - 12-bar blues", "Blues groove", 112,
              [("Chorus 1", 12, _BLUES), ("Chorus 2", 12, _BLUES), ("Solo 1", 12, _BLUES), ("Solo 2", 12, _BLUES),
               ("Chorus 3", 12, _BLUES), ("Chorus 4", 12, _BLUES)], 1),
    # Funk -- 68 bars at 100 = 2.7 min.
    "funk": ("BE2 sample - funk", "Funk groove", 100,
             [("Intro", 4, "Ebm7"), ("Verse 1", 8, ["Ebm7", "Ab7"]), ("Chorus", 8, ["Abm7", "Db7"]),
              ("Verse 2", 8, ["Ebm7", "Ab7"]), ("Chorus", 8, ["Abm7", "Db7"]), ("Bridge", 8, ["Bmaj7", "Bbm7"]),
              ("Solo", 12, ["Ebm7", "Ab7"]), ("Chorus", 8, ["Abm7", "Db7"]), ("Outro", 4, "Ebm7")], 1),
    # Bossa -- 2 x 40 bars at 136 = 2.4 min.
    "bossa": ("BE2 sample - bossa", "Bossa nova", 136,
              [("Intro", 4, ["Cm7", "D7"]), ("Verse", 8, ["Cm7", "Fm7", "D7", "G7"]),
               ("Chorus", 8, ["Ebmaj7", "Abmaj7", "Dm7b5", "G7"]), ("Verse", 8, ["Cm7", "Fm7", "D7", "G7"]),
               ("Solo", 8, ["Cm7", "Fm7", "Dm7b5", "G7"]), ("Outro", 4, ["Cm7", "D7"])], 2),
    # Ballad -- 52 bars at 72 = 2.9 min.
    "ballad": ("BE2 sample - ballad", "Ballad", 72,
               [("Intro", 4, ["C", "G/B"]), ("Verse 1", 8, ["Am", "F", "C", "G"]), ("Chorus 1", 8, ["F", "G7", "C", "Am"]),
                ("Verse 2", 8, ["Am", "F", "C", "G"]), ("Chorus 2", 8, ["F", "G7", "C", "Am"]),
                ("Bridge", 8, ["Dm7", "Em7", "Fmaj7", "G"]), ("Final Chorus", 8, ["F", "G7", "C", "Am"]),
                ("Outro", 4, ["C", "G/B"])], 1),
    # User 2026-12-07: Rock and Jewish music in the listening comparisons.
    # Rock verse / chorus with a solo -- 72 bars at 120 = 2.4 min.
    "rock": ("BE2 sample - rock", "Rock groove", 120,
             [("Intro", 4, ["E5", "D5"]), ("Verse 1", 8, ["E5", "G5", "A5", "E5"]), ("Chorus", 8, ["A5", "B5", "E5", "E5"]),
              ("Verse 2", 8, ["E5", "G5", "A5", "E5"]), ("Chorus", 8, ["A5", "B5", "E5", "E5"]),
              ("Bridge", 8, ["C5", "D5", "A5", "B5"]), ("Solo", 12, ["E5", "G5", "A5", "E5"]),
              ("Final Chorus", 8, ["A5", "B5", "E5", "E5"]), ("Outro", 8, ["E5", "D5"])], 1),
    # A hora in D freygish (Ahava Rabbah): verse / chorus / instrumental -- 80 bars at 132 = 2.4 min.
    "jewish_hora": ("BE2 sample - Jewish hora", "Jewish hora", 132,
                    [("Intro", 4, ["D", "Cm"]), ("Verse 1", 8, ["D", "D", "Gm", "D"]), ("Chorus", 8, ["Gm", "Cm", "D", "D"]),
                     ("Verse 2", 8, ["D", "D", "Gm", "D"]), ("Chorus", 8, ["Gm", "Cm", "D", "D"]),
                     ("Interlude", 8, ["D", "Eb", "D", "Cm"]), ("Solo", 16, ["D", "Gm", "D", "D"]),
                     ("Final Chorus", 12, ["Gm", "Cm", "D", "D"]), ("Outro", 8, ["D", "Cm"])], 1),
    # A Jewish ballad (minor, slow) -- 52 bars at 70 = 3.0 min.
    "jewish_ballad": ("BE2 sample - Jewish ballad", "Jewish ballad", 70,
                      [("Intro", 4, ["Am", "E7"]), ("Verse 1", 8, ["Am", "Dm", "E7", "Am"]),
                       ("Chorus 1", 8, ["F", "G", "C", "E7"]), ("Verse 2", 8, ["Am", "Dm", "E7", "Am"]),
                       ("Chorus 2", 8, ["F", "G", "C", "E7"]), ("Bridge", 8, ["Dm", "Am", "Bb", "E7"]),
                       ("Final Chorus", 8, ["F", "G", "C", "Am"])], 1),
}
PLAYERS = {"pianist": ("", ""), "tenor": ("horn", "sax")}  # musician -> (space, wind family)


def _events(secs):
    out = []
    for name, n, chords in secs:
        chords = chords if isinstance(chords, (list, tuple)) else [chords]
        for i in range(n):
            out.append({"chord": chords[i % len(chords)], "section": name, "bar_in_section": i, "section_bars": n})
    return out


def _import(repo: pathlib.Path):
    sys.path.insert(0, str(repo))
    os.chdir(repo)
    import backing_audio as ba  # noqa: E402
    import backing_catalog_horns as ch  # noqa: E402

    return ba, ch


def render_one(repo: pathlib.Path, song: str, player: str, switch: str, sr: int):
    """``(audio float array, seconds, horns tuple, extra)`` for one song in ``repo`` (this process)."""
    os.environ["MUSIC_SECTION_ARRANGEMENT"] = switch
    ba, ch = _import(repo)
    title, style, bpm, secs, loops = SONGS[song]
    space, fam = PLAYERS[player]
    horns = ch.horns_for_take(True, style, "4/4", space=space, player=fam) if hasattr(ch, "horns_for_take") else ()
    events = _events(secs)
    t0 = time.perf_counter()
    audio, _sr = ba.synthesize_chords_to_numpy(events, bpm=bpm, loops=loops, sr=sr, style=style, song_title=title,
                                               song_artist="BE2 samples", horns=horns or None)
    took = time.perf_counter() - t0
    extra = {k: v for k, v in dict(getattr(ba, "LAST_MIX_STATS", {})).items() if isinstance(v, (int, float, str))}
    return audio, took, horns, extra


def horn_balance(repo: pathlib.Path, song: str) -> dict:
    """Horn phrases that play for a pianist vs a tenor player (the plan only: no audio)."""
    _ba, ch = _import(repo)
    title, style, _bpm, secs, loops = SONGS[song]
    if not ch.style_supported(style):
        return {}
    events = _events(secs) * loops
    n = len(events) // loops
    import zlib

    seed = zlib.crc32(repr((title, "BE2 samples", style, [e["chord"] for e in events[:n]])).encode())
    out = {}
    for player, (space, fam) in PLAYERS.items():
        arr = ch.build_arrangement(events, n, style=style, seed=seed, trombone=style in ch.TROMBONE_STYLES,
                                   space=ch.SPACE_HORN if space else "", player=fam, available=ch.available_winds())
        out[player] = sum(1 for _b, t in arr.phrases if t != "rest") if arr else 0
    out["phrases"] = len(arr.phrases) if arr else 0
    return out


def _digest(audio) -> str:
    import numpy as np

    return hashlib.sha256(np.ascontiguousarray(audio).tobytes()).hexdigest()[:16]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir", nargs="?")
    ap.add_argument("--songs", default=",".join(SONGS))
    ap.add_argument("--sr", type=int, default=44100)
    ap.add_argument("--repo", default=str(HERE.parents[1]))
    ap.add_argument("--baseline-repo", default="")
    # Internal: render one take in another checkout and print its digest / write its WAV (the baseline).
    ap.add_argument("--one", default="")  # song:player:switch
    ap.add_argument("--wav", default="")
    args = ap.parse_args(argv)
    repo = pathlib.Path(args.repo).resolve()

    if args.one:
        song, player, switch = args.one.split(":")
        audio, took, _h, _x = render_one(repo, song, player, switch, args.sr)
        ba, _ch = _import(repo)
        if args.wav:
            pathlib.Path(args.wav).write_bytes(ba.pcm16_wav_bytes_from_float(audio, args.sr))
        print(json.dumps({"digest": _digest(audio), "seconds": round(took, 2)}))
        return 0

    if not args.out_dir:
        ap.error("OUT_DIR is required")
    out = pathlib.Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ba, ch = _import(repo)
    manifest: dict = {"repo": str(repo), "baseline_repo": args.baseline_repo, "sr": args.sr, "songs": {}}
    for song in [s.strip() for s in args.songs.split(",") if s.strip()]:
        title, style, bpm, secs, loops = SONGS[song]
        entry: dict = {"title": title, "style": style, "bpm": bpm, "bars": sum(n for _s, n, _c in secs) * loops,
                       "horn_phrases": horn_balance(repo, song)}
        players = ["pianist", "tenor"] if ch.style_supported(style) else ["pianist"]
        for player in players:
            for label, switch in (("before", "0"), ("after", "1")):
                wav = out / f"{song}_{player}_{label}.wav"
                if label == "before" and args.baseline_repo:
                    res = subprocess.run(
                        [sys.executable, str(HERE), "--repo", args.baseline_repo, "--one", f"{song}:{player}:0",
                         "--wav", str(wav), "--sr", str(args.sr)],
                        cwd=args.baseline_repo, capture_output=True, text=True, check=True)
                    info = json.loads(res.stdout.strip().splitlines()[-1])
                    entry[f"{player}_{label}"] = {"wav": wav.name, **info}
                    if player == "pianist":
                        # The rollback switch: this repo with "0" must equal the baseline byte for byte.
                        audio0, _t, _h, _x = render_one(repo, song, player, "0", args.sr)
                        entry["switch_off_identical_to_baseline"] = _digest(audio0) == info["digest"]
                    continue
                audio, took, horns, extra = render_one(repo, song, player, switch, args.sr)
                wav.write_bytes(ba.pcm16_wav_bytes_from_float(audio, args.sr))
                entry[f"{player}_{label}"] = {"wav": wav.name, "seconds": round(took, 2), "digest": _digest(audio),
                                              "minutes": round(len(audio) / args.sr / 60.0, 2), "horns": list(horns),
                                              "section_plan": extra.get("section_plan", "")}
                print(f"{song:7s} {player:7s} {label:6s} {took:6.1f} s -> {wav.name}", flush=True)
            b, a = entry.get(f"{player}_before", {}), entry.get(f"{player}_after", {})
            if b.get("seconds") and a.get("seconds"):
                entry[f"{player}_render_cost_pct"] = round(100.0 * (a["seconds"] / b["seconds"] - 1.0), 1)
        manifest["songs"][song] = entry
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({k: {kk: v.get(kk) for kk in ("horn_phrases", "pianist_render_cost_pct",
                                                    "switch_off_identical_to_baseline")}
                      for k, v in manifest["songs"].items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
