"""Practice Focus ideas in plain English: the musical goal behind a focus and one exercise (2026-12-17).

Used by the coaching report (Package 3) and by the per-instrument coaching of a Multitrack mix (Package 4).
A Beginner never reads chord symbols or unexplained terms here, and a chosen focus is introduced, never
replaced by an easier one. Drums have their own ideas at every level: there are no notes of the song to practice.
"""

from __future__ import annotations

from typing import Any

# Beginner ideas (owner 2026-12-17): the musical goal behind each Practice Focus in everyday words - no chord
# symbols and no unexplained terms. A chosen focus is never swapped for an easier one; it is introduced.
# focus kind -> (what it is, one small exercise). "{slow}" is a slow tempo for this recording.
_BEGINNER_IDEAS: dict[str, tuple[str, str]] = {
    "tone": ("Listen for a clear, steady sound.",
             "Hold one comfortable note for four slow beats. Rest for four beats, then try the next note."),
    "vibrato": ("Make the note steady first, then let it move gently.",
                "Hold one note straight for four beats, then add a slow, even wave for four beats."),
    "intonation": ("Help each note settle in the middle of its pitch.",
                   "Play one long note with a tuner. Close your eyes, play it again, then check."),
    "pitch": ("Hear the note in your head before you make it.",
              "Play or hum one note, wait two beats, then match it."),
    "bebop": ("Bebop is a jazz style with flowing notes and small surprises. Start with short, relaxed phrases.",
              "Play a short phrase, leave a little space, and then play another phrase. Let the notes swing, "
              "like saying \u201cdoo-ba, doo-ba\u201d."),
    "phrasing": ("Play music in short sentences, with a small breath between them.",
                 "Play a short phrase, leave a little space, and then play another phrase."),
    "breath": ("Plan where you breathe so every phrase has enough air.",
               "Breathe in for two beats and play one short phrase. Breathe again before the next one."),
    "endurance": ("Build strength a little at a time, with rest in between.",
                  "Play for one minute, rest for one minute, and do that three times."),
    "range": ("Grow your range slowly from notes that already feel easy.",
              "Start on an easy note and go up one note at a time. Stop before it feels tight, then come back down."),
    "articulation": ("Give every note a clean, clear start.",
                     "Play the same note four times: first smooth and connected, then short and light."),
    "dynamics": ("Make a clear difference between soft and loud.",
                 "Play one phrase softly. Play the same phrase again, a little louder."),
    "scales": ("Know the notes that belong to this song.",
               "Play the song's scale slowly, up five notes and back down, with every note the same length."),
    "pentatonics": ("Make up music with just five notes that sound good together.",
                    "Choose three of the five notes and make a short tune. Play it twice, then change the ending."),
    "guide_tones": ("Some notes tell you that the chord has changed. Learn to hear them.",
                    "Play one long note for each chord. Move to the closest note that fits when the chord changes."),
    "voice_leading": ("Move from one chord to the next with small steps.",
                      "Play two chords of the song. Find which fingers can stay where they are."),
    "melody": ("Know the tune well enough to sing it.",
               "Hum four bars of the melody, then play them slowly."),
    "harmony": ("Make every note of each chord sound clearly.",
                "Play one chord, listen to every note in it, then move slowly to the next chord."),
    "chord_changes": ("Change chords smoothly, without stopping the beat.",
                      "Practice changing between just two chords, one strum or press every four beats."),
    "voicings": ("Find a comfortable hand shape for each chord.",
                 "Play each chord once and hold it for a full bar. Keep your hands relaxed."),
    "comping": ("Support the other players with a simple, steady part.",
                "Play each chord once at the start of the bar and leave the rest of the bar open."),
    "reharmonization": ("Changing a chord changes the mood of the tune. First, know the original chords well.",
                        "Play the song's chords slowly and name the mood of each one: bright, sad or tense."),
    "triads": ("Find the three main notes of a chord.",
               "Play the three notes one at a time, then together. Do it for two chords of the song."),
    "strumming": ("Keep your strumming hand moving with the beat.",
                  "Strum down on every beat with one chord. Add a chord change when it feels easy."),
    "fingerstyle": ("Let each finger play its own string evenly.",
                    "Hold one chord and play the strings one at a time, slowly and evenly."),
    "walking_bass": ("A walking bass line plays one note on every beat.",
                     "Play the lowest note of each chord on all four beats. Change when the chord changes."),
    "root_motion": ("Play the main note of each chord with a solid sound.",
                    "Play the main note of each chord on beat one and let it ring for the whole bar."),
    "rhythm": ("Feel the beat in your body before you play.",
               "Tap your foot and clap the rhythm of one phrase. Then play the same rhythm on one note."),
    "timing": ("Let each note arrive with the beat.",
               "Set the metronome to {slow} BPM and play one note on every click for one minute."),
    "improvisation": ("Make up your own music with only a few notes.",
                      "Choose three notes. Play a short idea, leave some space, then answer it."),
    "technique": ("Move slowly enough to stay relaxed.",
                  "Pick the hardest two bars. Play them slowly three times without stopping."),
    "ear": ("Learn the sound before you look at the notes.",
            "Listen to two bars of the recording, sing them, then find them on your instrument."),
    "harmony_singing": ("Hold your own note while the tune moves.",
                        "Sing one long note while the melody plays. Notice when it feels restful and when it does not."),
}

# Drums have no notes of the song to practice: their own ideas, at every level.
_DRUM_IDEAS: dict[str, dict[str, tuple[str, str]]] = {
    "time": {
        "Beginner": ("Keep a steady beat that the others can lean on.",
                     "Set the metronome to {slow} BPM. Play a simple beat for one minute without stopping."),
        "Intermediate": ("Keep the groove steady when the pattern changes.",
                         "Play four bars of groove and four bars with a small change. Keep the click on beats 2 and 4."),
        "Advanced": ("Hold the time inside yourself, not in the click.",
                     "Set the click to beat 1 of every other bar. Play sixteen bars and see whether you still meet it."),
    },
    "dynamics": {
        "Beginner": ("Play soft and loud on purpose.",
                     "Play your beat very softly for four bars, then at a normal volume for four bars."),
        "Intermediate": ("Let some hits stand out and keep the others light.",
                         "Accent beats 2 and 4 and keep every other snare note soft."),
        "Advanced": ("Balance each limb on its own, and shape whole sections.",
                     "Play one groove at three volumes without changing its feel or its tempo."),
    },
    "fills": {
        "Beginner": ("A fill leads the band into the next part.",
                     "Play three bars of your beat and a very simple fill in the fourth. Land on beat 1."),
        "Intermediate": ("Use fills to announce the next phrase, and keep them in time.",
                         "Play a fill every eighth bar, then record it and check that beat 1 is never late."),
        "Advanced": ("Let a fill grow out of what the band has just played.",
                     "Take one rhythm from the song and turn it into a fill at the end of each section."),
    },
    "coordination": {
        "Beginner": ("Teach one hand or foot at a time.",
                     "Play the cymbal alone, then add the snare, then the bass drum, all very slowly."),
        "Intermediate": ("Keep one limb steady while another one plays freely.",
                         "Keep the ride pattern going and play one rhythm from the song on the snare."),
        "Advanced": ("Keep the time flowing while the other limbs hold a conversation.",
                     "Keep the ride and hi-hat going and trade two-bar ideas between the snare and the bass drum."),
    },
}


def _slow_bpm(practice: int | None) -> int:
    """A comfortable slow tempo for this recording: about 60 % of it, between 50 and 80 BPM."""
    return int(max(50, min(80, round((practice or 100) * 0.6 / 5.0) * 5)))


def _idea_kind(focus: str) -> str:
    low = str(focus or "").lower()
    for word in ("vibrato", "endurance", "intonation"):
        if word in low:
            return word
    try:
        from song_card_guidance import focus_kind

        kind = focus_kind(focus)
    except Exception:
        kind = ""
    return {"general": "phrasing"}.get(kind, kind)


def _is_drums(instrument: str) -> bool:
    return any(w in str(instrument or "").lower() for w in ("drum", "percussion", "cajon", "conga", "bongo"))


def _drum_idea(focus: str, level: str, slow: int) -> tuple[str, str]:
    low = str(focus or "").lower()
    kind = ("dynamics" if "dynamic" in low else "fills" if any(w in low for w in ("fill", "solo", "improv", "transition")) else
            "coordination" if any(w in low for w in ("coordination", "technique")) else "time")
    what, how = _DRUM_IDEAS[kind][level]
    return what, how.format(slow=slow)


def focus_exercise(instrument: str, focus: str, level: str, *, bpm: float | None = None) -> tuple[str, str]:
    """``(what to work on, one exercise)`` without needing the song's chords."""
    practice = int(round(bpm)) if bpm else None
    slow = _slow_bpm(practice)
    if _is_drums(instrument):
        return _drum_idea(focus, level if level in ("Beginner", "Advanced") else "Intermediate", slow)
    kind = _idea_kind(focus)
    if level == "Beginner":
        what, how = _BEGINNER_IDEAS.get(kind, _BEGINNER_IDEAS["phrasing"])
        return what, how.format(slow=slow)
    what, middle, high = _FURTHER_IDEAS.get(kind) or _FURTHER_IDEAS["phrasing"]
    return what, (high if level == "Advanced" else middle)


# Intermediate and Advanced: (goal, Intermediate exercise, Advanced exercise).
_FURTHER_IDEAS: dict[str, tuple[str, str, str]] = {
    "tone": ("Keep the same sound from your lowest to your highest notes.",
             "Play the first phrase low, then the same phrase an octave higher. Match the sound.",
             "Record the section twice, once dark and once bright, and keep each sound even from start to end."),
    "vibrato": ("Use vibrato as a choice, not a habit.",
                "Hold each long note straight for two beats, then add an even vibrato.",
                "Play the section once with no vibrato, then add it only to the three notes that matter most."),
    "intonation": ("Keep each note centered when the line moves.",
                   "Play the phrase slowly against one long background note, and fix the leaps first.",
                   "Play the section against its root as a steady background note, and adjust each 3rd by ear."),
    "pitch": ("Hear the note before you make it.", "Sing the first note of each phrase before you start it.",
              "Sing the section on one vowel with no accompaniment, then check where you ended."),
    "bebop": ("Let the line lead the ear into the next chord.",
              "Play four bars of swung eighth notes. Arrive on a chord note each time the chord changes.",
              "Circle one important note of each new chord: play the notes just above and below it, then land on it."),
    "phrasing": ("Give each phrase a beginning, a direction and an end.",
                 "Play a two-bar idea, leave one bar of space, then answer it.",
                 "Build the chorus from one short idea. Change its rhythm the first time, and its ending the next."),
    "breath": ("Breathe where the music breathes.", "Mark your breaths in the section, and play it twice without adding any.",
               "Play the section in phrases of four, then six, then eight bars, with the same full sound at the end."),
    "endurance": ("Stay relaxed for longer.", "Play the section three times with one minute of rest in between.",
                  "Play two choruses, the second one softer, and keep the same clear start on every note."),
    "range": ("Bring your easy sound into the higher notes.", "Play one phrase, move it up one step, and stop before it feels tight.",
              "Play the climax of the section an octave higher, with no extra pressure."),
    "articulation": ("Let the start of each note shape the phrase.",
                     "Play the phrase all slurred, then all tongued or separate, then choose a mix that swings.",
                     "Accent the top note of each line, and make the notes around it lighter."),
    "dynamics": ("Give the volume a direction.", "Grow through the first four bars and relax through the next four.",
                 "Plan one high point for the chorus, and keep something in reserve until you reach it."),
    "scales": ("Turn the scale into music.", "Play the scale in groups of three notes up and down, in time.",
               "Start the scale on a different note for each chord, and keep the line moving without a break."),
    "pentatonics": ("Make five notes sound like a tune.", "Make a two-bar idea from the five notes, then change only its rhythm.",
                    "Move the same five-note idea to another starting note, and find where it fits the next chord."),
    "guide_tones": ("Follow the notes that change when the chord changes.",
                    "Play only the 3rd of each chord as a long note, moving as little as possible.",
                    "Improvise, but land on the 3rd or 7th of every new chord on its first beat."),
    "voice_leading": ("Move each voice as little as you can.", "Play the section with three-note chords, keeping the top note "
                      "within two steps.", "Keep one inner note moving by step through the whole section."),
    "melody": ("Let the melody speak.", "Play the melody plainly, then add one small change in every fourth bar.",
               "Play the melody with your own rhythm, so that it can still be recognized."),
    "harmony": ("Make every chord sound complete and balanced.", "Play the section slowly, and listen to the top note of every chord.",
                "Play the section with three different chord shapes, and keep the top line singing."),
    "chord_changes": ("Let the chord change on time without an accent.", "Loop the two hardest changes with the click for two minutes.",
                      "Change chords half a beat early, as a drummer would push, and stay relaxed."),
    "voicings": ("Choose shapes that leave room for the others.", "Leave out the root when there is a bass player.",
                 "Play each chord with only three notes, and choose the top note like a melody."),
    "comping": ("Support the soloist with rhythm and space.", "Use one short rhythm for four bars, then leave one bar almost empty.",
                "Answer the end of the soloist's phrases, and stay out of the middle of them."),
    "reharmonization": ("Change the color without losing the tune.", "Change one chord in the last four bars, and check it against the melody.",
                        "Approach one target chord a half step from above, and keep the melody note in every chord."),
    "triads": ("Use small chords as melodic material.", "Play the three notes of each chord in a different order every bar.",
               "Use a triad that starts on the 3rd of the chord, and resolve it into the next bar."),
    "strumming": ("Keep the arm moving and choose what sounds.", "Play the pattern and leave out beat 3 without stopping your arm.",
                  "Move one accent to the off-beat in every second bar, and keep the rest light."),
    "fingerstyle": ("Balance the melody, the bass and the inner notes.", "Play the bass alone, then add the top notes softly.",
                    "Bring out the top voice, and play everything below it at half the volume."),
    "walking_bass": ("Let the line lead to the next chord.", "Play a step or half step into the root of each new chord.",
                     "Reach each new chord on its 3rd or 5th sometimes, so the line does not always start from the root."),
    "root_motion": ("Make the change of chord clear.", "Play root and 5th, and lead into the next root by step.",
                    "Vary the octave of the root, and keep the length of every note the same."),
    "rhythm": ("Make the rhythm itself interesting.", "Play one phrase's rhythm on a single note, then add one off-beat.",
               "Take a three-beat idea and repeat it across the bar line until it comes back to beat 1."),
    "timing": ("Be comfortable with less help from the click.", "Play the section with the click on beats 2 and 4 only.",
               "Play the section with one click every two bars."),
    "improvisation": ("Develop one idea instead of finding many.", "Play a short idea, repeat it with a new ending, then leave space.",
                      "Keep one rhythm for the whole first half, and let the notes change with the harmony."),
    "technique": ("Solve the hard spot, then put it back into music.", "Loop the two hardest bars in three different rhythms.",
                  "Play the hard spot starting from its last note backwards, adding one note at a time."),
    "ear": ("Trust your ear first.", "Find the first phrase by ear, then check it.",
            "Sing the lowest note of each chord through the section, then play it."),
    "harmony_singing": ("Hold your part against the tune.", "Sing your line while the melody plays, then without it.",
                        "Sing your line and tap the rhythm of the melody at the same time."),
}


__all__ = ["focus_exercise"]
