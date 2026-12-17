"""Coverage inventory derives its rows from the actual Mission registries.

The inventory is a review contract, not a permissive replacement validator.
"""
from song_coach_idea import mission_constraints


def inventory():
    from improvisation_intelligence import PRACTICE_MISSIONS
    from mission_span_engine import SPAN_MISSIONS
    rows = []
    for identifier, label, origin in [
        *((label, label, "single chord") for label in PRACTICE_MISSIONS),
        *((m.id, m.label, "span") for m in SPAN_MISSIONS),
    ]:
        rules = mission_constraints(label,mission_id=identifier if origin=="span" else "")
        supported = "mission_objective" not in rules
        note = ("Exact listed rules are checked across the selected song bars. Generation can refuse incompatible harmony, register or combined rules."
                if supported else "Original is preserved; audition requires readable concert-note data. Song-wide development is refused: no verified generator/validator for this complete objective.")
        if identifier == "guide_tone_voice_leading":
            note += " Requires the specified 7th-to-3rd voice leading. This complete span objective is not verified and is refused."
        if rules.get("one_common_scale"):
            note += " Requires the transferred seven-note scale and source key; retains that exact collection under concert-key transposition. Every selected chord must fit it and chord changes must have played chord-tone arrivals. Incompatible changes, missing scale metadata and additional hard rules are refused."
        if rules.get("resolve_phrase_beat_one"):
            note += " Each complete practice phrase resolves on beat one of its final bar, then leaves space. Original passage length and earlier phrases are retained. Additional hard rules/variants are refused."
        if rules.get("pentatonic_per_chord"):
            note += " Uses the existing Mission engine five-note collection for each sounding chord. Full-scale fallbacks and combined hard rules are refused; notes are independently rechecked against actual chord timing."
        if rules.get("five_notes_one_register"):
            note += " Requires an explicit original five-note palette and source key. The same pitch classes are retained in one sounding octave throughout the song. Incompatible harmony or combined hard rules are refused."
        if rules.get("rhythm_focus"):
            note += " One explicit rhythmic cell recurs, with at most three chord-tone pitch classes per harmony and played chord arrivals. Syncopation is checked for appropriate grooves above Beginner. Incompatible source rhythm, split-bar harmony and harder/easier variants are refused."
        rows.append(dict(id=identifier, mission=label, origin=origin,
                         coverage="checked rule subset" if supported else "unsupported", rules=rules, limitation=note))
    return rows
