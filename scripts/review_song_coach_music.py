"""Reproduce six listening examples from one immutable imported idea.

Run from the isolated worktree. Writes only its named evidence directory.
These are review candidates, not a record of a human listening assessment.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from song_catalog.catalog import curated_song_records
from song_coach_context import build_song_coach_context
from song_coach_development import build_development
from song_coach_development_audio import form_demonstration, original_demonstration
from song_coach_development_notation import development_abc
from song_coach_form import form_bars
from song_coach_idea import capture_idea
from music_theory import spell_note_in_key


def main():
    out = Path(__file__).parent / "evidence-song-coach-development" / "musical-review-v3"
    out.mkdir(exist_ok=True)
    idea = capture_idea("motif", {"notes": ["D", "F", "E", "D"], "midi": [62, 65, 64, 62],
        "rhythm_events": [{"on": 0, "dur": 1, "n": 0}, {"on": 1, "dur": .5, "n": 1},
                          {"on": 1.5, "dur": .5, "n": 2}, {"on": 2, "dur": 1, "n": 3},
                          {"on": 3, "dur": 1, "rest": True}]}, title="Rise, turn, return", key="Dm")
    (out / "original.json").write_text(json.dumps(idea.to_dict(), indent=2), encoding="utf-8")
    (out / "original-100bpm.wav").write_bytes(original_demonstration(idea, bpm=100))
    cases = [("Autumn Leaves", "Jazz swing", "Intermediate", "Piano", 0, 120),
             ("Blue Bossa", "Bossa nova", "Beginner", "Flute", 0, 120),
             ("Misty", "Ballad", "Intermediate", "Tenor Sax", 14, 72),
             ("12-Bar Blues in F", "Blues groove", "Beginner", "Guitar", 12, 100),
             ("Sir Duke", "Funk groove", "Advanced", "Piano", 0, 108),
             ("Perfect", "Pop groove", "Intermediate", "Piano", 0, 100)]
    summary = []
    for index, (title, groove, level, instrument, offset, bpm) in enumerate(cases, 1):
        record = next(r for r in curated_song_records() if r["title"] == title)
        ctx = build_song_coach_context(identity="catalog|" + title, source_kind="catalog",
            concert_sections=record["sections"], concert_key=record["key"], record=record,
            section_order=record.get("section_order"), meter="4/4", bpm=bpm, instrument=instrument)
        # Explicit common-meter comparison. Do not imply this overrides song defaults in the app.
        end = min(8, len(form_bars(ctx)))
        result = build_development(ctx, start=1, end=end, level=level, focus="Melodic Phrasing",
            groove=groove, instrument=instrument, written_offset=offset, idea=idea)
        stem = f"{index}-{title.lower().replace(' ', '-')}"
        (out / (stem + ".json")).write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
        events = [{**e.to_dict(), "measure": e.measure + p.start - 1,
                   "pitch": None if e.is_rest else f"{spell_note_in_key(e.midi % 12, ctx.concert_key)}{e.midi // 12 - 1}"}
                  for p in result.phrases for e in p.events]
        abc = development_abc(events, [b.chord for b in form_bars(ctx)[:end]], key=ctx.concert_key,
                              meter=ctx.meter, bpm=bpm, title=title + " concert-pitch review", clef="treble")
        (out / (stem + ".abc")).write_text(abc, encoding="utf-8")
        row = dict(song=title, groove=groove, level=level, instrument=instrument, bpm=bpm,
                   meter="4/4 comparison override", bars=end, notation="concert pitch")
        try:
            audio = form_demonstration(ctx, result, bpm=bpm, mode="Melody and backing")
            (out / (stem + ".wav")).write_bytes(audio.wav)
            row["audio"] = stem + ".wav"
        except ValueError as exc:
            row["audio_refusal"] = str(exc)
            audio = form_demonstration(ctx, result, bpm=bpm, mode="Melody")
            (out / (stem + "-melody-only.wav")).write_bytes(audio.wav)
        summary.append(row)
        if index == 2:
            complete_bossa = build_development(ctx, start=1, end=len(form_bars(ctx)), level="Intermediate",
                focus="Melodic Phrasing", groove=groove, instrument=instrument, idea=idea)
            try:
                complete_audio = form_demonstration(ctx, complete_bossa, bpm=bpm, mode="Melody and backing")
                (out / "blue-bossa-complete-with-backing.wav").write_bytes(complete_audio.wav)
                (out / "blue-bossa-complete.json").write_text(json.dumps(complete_bossa.to_dict(), indent=2), encoding="utf-8")
            except ValueError as exc:
                row["full_form_backing_refusal"] = str(exc)
        if index == 1:
            full = build_development(ctx, start=1, end=len(form_bars(ctx)), level="Advanced",
                focus="Melodic Phrasing", groove=groove, instrument=instrument, idea=idea)
            try:
                full_audio = form_demonstration(ctx, full, bpm=bpm, mode="Melody and backing")
            except ValueError as exc:
                row["full_form_backing_refusal"] = str(exc)
                full_audio = form_demonstration(ctx, full, bpm=bpm, mode="Melody")
            (out / "autumn-leaves-full-form-advanced.json").write_text(json.dumps(full.to_dict(), indent=2), encoding="utf-8")
            (out / "autumn-leaves-full-form-advanced.wav").write_bytes(full_audio.wav)
            for idea_name, pitches in [("repeated-pulse", [62, 62, 65, 62]), ("falling-answer", [69, 67, 64, 62])]:
                from dataclasses import replace
                other = capture_idea("motif", {**idea.original, "midi": pitches,
                    "notes": [spell_note_in_key(n % 12, "Dm") for n in pitches]}, title=idea_name, key="Dm")
                application = build_development(ctx, start=1, end=8, level="Intermediate",
                    focus="Melodic Phrasing", groove=groove, instrument=instrument, idea=other)
                compare_audio = form_demonstration(ctx, application, bpm=bpm, mode="Melody and backing")
                (out / ("autumn-" + idea_name + ".json")).write_text(json.dumps(application.to_dict(), indent=2), encoding="utf-8")
                (out / ("autumn-" + idea_name + ".wav")).write_bytes(compare_audio.wav)
                (out / ("source-" + idea_name + ".wav")).write_bytes(original_demonstration(other, bpm=bpm))
    (out / "review-index.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    from song_coach_mission_coverage import inventory
    (out / "mission-coverage.json").write_text(json.dumps(inventory(), indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
