"""Shared performance verbs for the currently selected instrument."""

def practice_verb(instrument, *, capitalized=True):
    verb = "sing" if str(instrument or "").strip().casefold() == "voice" else "play"
    return verb.capitalize() if capitalized else verb


def instrument_instruction(text, instrument):
    import re
    verb = practice_verb(instrument, capitalized=False)
    return re.sub(r"\b(?:sing|play)\b", lambda m: verb.capitalize() if m[0][0].isupper() else verb, text, flags=re.I)
