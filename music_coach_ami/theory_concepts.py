"""Deterministic explanations of common music-theory concepts ("What is a ii-V-I?", "Explain the Dorian mode").

Before this module every theory question received the same generic paragraph (``music_theory_coaching``: "I = home,
IV = lift ...") whatever was asked, and "Explain the Dorian mode" fell through to the Command Center hand-off. Each
concept here is a small fixed text plus examples COMPUTED from the letter-based speller (never typed in by hand): the
mode on its white-note root, the same mode / progression in the session's Practice Key, and - for a transposing
instrument - the written key the musician reads. The staff example is decoded and checked against the spelled notes
before it is shown; if it does not match, the answer is given without notation.

Only questions are answered (what is / explain / tell me about ...); requests for exercises, licks or anything about
"this" exercise or song are left to the handlers that own them. Nothing is written to the session.
"""

from __future__ import annotations

import re
from typing import Any

from music_coach_ami.types import CoachIntent, CoachResponse

_ASK = re.compile(
    r"^\s*(?:(?:so|ok|okay|and|hey|please|now)[,\s]+)?(?:"
    r"what(?:'s|s|\s+is|\s+are|\s+does|\s+do)?\b|explain\b|can\s+you\s+explain|could\s+you\s+explain|"
    r"tell\s+me\s+(?:about|what)|describe\b|define\b|how\s+(?:does|do)\b|teach\s+me\b|help\s+me\s+understand|"
    r"i\s+don'?t\s+(?:really\s+)?understand|why\s+(?:does|do|is)\b|what\s+notes\s+are\s+in\b)",
    re.I,
)
# Requests that belong to an exercise / song / chord handler, even when they mention a concept.
_NOT_A_CONCEPT_QUESTION = re.compile(
    r"\b(?:exercises?|licks?|drills?|etudes?|warm[\s-]?ups?|give\s+me|write\s+me|show\s+me|generate|make\s+me|"
    r"this\s+song|my\s+song|the\s+song|this\s+tune|this\s+exercise|that\s+exercise|exercise\s+\d|"
    r"over\s+(?:this|that|the|my)\s+(?:chord|changes|progression|section|bridge|chorus|verse)|"
    r"over\s+[A-G][#b♭♯]?(?:m|maj|min|dim|ø|7|6|9|13|sus)?\d*\b)",
    re.I,
)
_APP_MODE = re.compile(r"\b(?:practice|key|fixed|notation|creative|jam|karaoke|display|exercise|edit(?:ing)?|view|play|"
                       r"study|focus|dark|light|loop|recording|developer|coach|song|backing|style|entry|melody)\s+modes?\b",
                       re.I)
_DEMONSTRATIVE = re.compile(r"\b(?:this|that|these|those|my)\s+(?:\w+\s+){0,2}"
                            r"(?:arpeggio|motif|scale|chord\s+tones?|guide\s+tones?|pentatonic|blues|line|pattern)", re.I)

_MODE_ROWS: dict[str, dict[str, Any]] = {
    "ionian": dict(name="Ionian", degree=1, root="C", ints=(0, 2, 4, 5, 7, 9, 11), formula="1 2 3 4 5 6 7",
                   what="the major scale itself", chord="major 7th chords — the I chord of a major key (Cmaj7 in C)",
                   sound="bright and stable"),
    "dorian": dict(name="Dorian", degree=2, root="D", ints=(0, 2, 3, 5, 7, 9, 10), formula="1 2 ♭3 4 5 6 ♭7",
                   what="a minor scale with a **natural 6th** — that 6th is what separates it from natural minor "
                        "(Aeolian has ♭6)",
                   chord="minor 7th chords — the usual sound for the ii chord of a ii–V–I (Dm7 in C major) and for "
                         "minor vamps",
                   sound="minor, but warm and open rather than sad",
                   heard="Miles Davis's “So What” (D Dorian, then E♭ Dorian), Santana's “Oye Como Va” "
                         "(A Dorian vamp) and the folk song “Scarborough Fair”"),
    "phrygian": dict(name="Phrygian", degree=3, root="E", ints=(0, 1, 3, 5, 7, 8, 10), formula="1 ♭2 ♭3 4 5 ♭6 ♭7",
                     what="a minor scale with a **♭2** — the half step just above the root",
                     chord="minor chords and sus4(♭9) voicings",
                     sound="dark, with a Spanish / flamenco flavour (flamenco often raises the 3rd — that variant "
                           "is a different scale, Phrygian dominant)"),
    "lydian": dict(name="Lydian", degree=4, root="F", ints=(0, 2, 4, 6, 7, 9, 11), formula="1 2 3 ♯4 5 6 7",
                   what="a major scale with a **♯4** — the raised 4th removes the major scale's clash between "
                        "the 4th and the 3rd",
                   chord="major 7th chords, especially maj7(♯11) and the IV chord of a major key (Fmaj7 in C)",
                   sound="bright, floating, dreamy"),
    "mixolydian": dict(name="Mixolydian", degree=5, root="G", ints=(0, 2, 4, 5, 7, 9, 10), formula="1 2 3 4 5 6 ♭7",
                       what="a major scale with a **♭7**",
                       chord="dominant 7th chords — the V chord of a major key (G7 in C)",
                       sound="major with a bluesy, rock or funk edge",
                       heard="the Beatles' “Norwegian Wood” and Lynyrd Skynyrd's “Sweet Home Alabama”"),
    "aeolian": dict(name="Aeolian", degree=6, root="A", ints=(0, 2, 3, 5, 7, 8, 10), formula="1 2 ♭3 4 5 ♭6 ♭7",
                    what="the **natural minor** scale — the ♭6 gives it its darker sound",
                    chord="minor triads and minor 7th chords — the vi chord of a major key (Am7 in C)",
                    sound="sad or serious; most minor-key pop and rock uses it"),
    "locrian": dict(name="Locrian", degree=7, root="B", ints=(0, 1, 3, 5, 6, 8, 10), formula="1 ♭2 ♭3 4 ♭5 ♭6 ♭7",
                    what="the only mode with a **diminished (♭5) fifth**, so its own tonic chord is unstable",
                    chord="half-diminished (m7♭5) chords — Bm7♭5 in C, and the ii chord of a minor ii–V–i",
                    sound="tense and unresolved — used over a chord rather than as a home key"),
}
_MODE_ORDER = ("ionian", "dorian", "phrygian", "lydian", "mixolydian", "aeolian", "locrian")
_ORDINAL = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 5: "5th", 6: "6th", 7: "7th"}

_CONCEPTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("unsupported", re.compile(r"\b(?:phrygian|lydian)\s+dominant\b|\bmelodic\s+minor\s+modes\b|\baltered\s+(?:scale|dominant)\b|"
                               r"\bbebop\s+scale\b|\bwhole[\s-]?tone\b|\bdiminished\s+scale\b|\boctatonic\b", re.I)),
    ("mode", re.compile(r"\b(?:ionian|dorian|phrygian|lydian|mixolydian|aeolian|locrian)\b", re.I)),
    ("ii_v_i", re.compile(r"\b(?:ii|2|two)\s*[-–—/ ]\s*(?:v|5|five)7?(?:\s*[-–—/ ]\s*(?:i|1|one))?\b", re.I)),
    ("tritone_sub", re.compile(r"\btritone\s+sub", re.I)),
    ("guide_tones", re.compile(r"\bguide[\s-]*tones?\b", re.I)),
    ("chord_tones", re.compile(r"\bchord[\s-]*tones?\b", re.I)),
    # Musical modes only - "Fixed Key mode", "practice mode", "Karaoke mode" ... are app features (see _APP_MODE).
    ("modes", re.compile(r"\b(?:musical\s+|church\s+|greek\s+|the\s+seven\s+|the\s+)?modes\b|\bwhat\s+is\s+a\s+mode\b|"
                         r"\bmodes?\s+of\s+the\s+major\s+scale\b|\bwhat\s+(?:is|are)\s+(?:musical\s+)?modes?\s+in\s+music\b", re.I)),
    ("circle_of_fifths", re.compile(r"\bcircle\s+of\s+(?:fifths|fourths|5ths|4ths)\b", re.I)),
    ("blues_scale", re.compile(r"\bblues\s+scale\b", re.I)),
    ("pentatonic", re.compile(r"\bpentatonic", re.I)),
    ("minor_scales", re.compile(r"\b(?:natural|harmonic|melodic)\s+minor\b|\bminor\s+scales?\b", re.I)),
    ("major_scale", re.compile(r"\bmajor\s+scales?\b", re.I)),
    ("syncopation", re.compile(r"\bsyncopat", re.I)),
    ("phrasing", re.compile(r"\bphrasing\b", re.I)),
    ("motif", re.compile(r"\bmotifs?\b", re.I)),
    ("transposition", re.compile(r"\btranspos|\bconcert\s+pitch\b|\bwritten\s+pitch\b", re.I)),
    ("arpeggio", re.compile(r"\barpeggios?\b", re.I)),
)
_GENERIC_OBJECTS = frozenset({"arpeggio", "motif", "major_scale", "minor_scales", "pentatonic", "blues_scale",
                              "chord_tones", "guide_tones"})
TOPICS_TEXT = ("ii–V–I progressions, the seven modes (Ionian … Locrian), major, minor, pentatonic and blues scales, chord "
               "tones, guide tones, tritone substitution, the circle of fifths, syncopation, phrasing, motifs, "
               "arpeggios and transposition")

_LETTERS = "CDEFGAB"
_LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


# ---------------------------------------------------------------------------------------------------------- detection
def concept_of(question: str) -> str:
    """The concept a question asks about, '' when it is not a concept question this module answers."""
    q = str(question or "").strip()
    if not q or not _ASK.search(q) or _NOT_A_CONCEPT_QUESTION.search(q):
        return ""
    for key, rx in _CONCEPTS:
        if rx.search(q):
            if key == "unsupported":
                return ""
            if key in _GENERIC_OBJECTS and _DEMONSTRATIVE.search(q):
                return ""   # "explain this arpeggio" is about the exercise on screen
            if key == "modes" and _APP_MODE.search(q):
                return ""   # an app feature, not the musical modes
            return key
    return ""


def _mode_in(question: str) -> tuple[str, str]:
    """(mode key, explicit root or '') - "E Phrygian" names its root, "the Dorian mode" does not."""
    m = re.search(r"\b(?:([A-G])(\s*(?:#|b|♯|♭|sharp|flat))?\s+)?(ionian|dorian|phrygian|lydian|mixolydian|aeolian|locrian)\b",
                  str(question or ""), re.I)
    if not m:
        return "", ""
    root = ""
    if m.group(1) and m.group(1).isupper():
        acc = (m.group(2) or "").strip().lower()
        root = m.group(1) + ("#" if acc in ("#", "♯", "sharp") else "b" if acc in ("b", "♭", "flat") else "")
    return m.group(3).lower(), root


# ----------------------------------------------------------------------------------------------------------- spelling
def _pc(name: str) -> int:
    return (_LETTER_PC[name[0]] + name[1:].count("#") - name[1:].count("b")) % 12


def _spell(root: str, intervals: tuple[int, ...]) -> list[str]:
    """One letter per degree from ``root`` (heptatonic), e.g. ('Eb', dorian) -> Eb F Gb Ab Bb C Db."""
    out = []
    li = _LETTERS.index(root[0])
    for i, semi in enumerate(intervals):
        letter = _LETTERS[(li + i) % 7]
        diff = ((_pc(root) + semi) - _LETTER_PC[letter]) % 12
        diff = diff - 12 if diff > 6 else diff
        out.append(letter + ("#" * diff if diff > 0 else "b" * (-diff)))
    return out


def _practical(root: str, intervals: tuple[int, ...]) -> tuple[str, list[str]]:
    """The spelling without double accidentals (Gb Dorian would need Fb and Bbb's neighbours -> F# Dorian)."""
    notes = _spell(root, intervals)
    if not any(len(n) > 2 for n in notes):
        return root, notes
    enh = {"C#": "Db", "Db": "C#", "D#": "Eb", "Eb": "D#", "F#": "Gb", "Gb": "F#", "G#": "Ab", "Ab": "G#",
           "A#": "Bb", "Bb": "A#", "B": "Cb", "Cb": "B", "E": "Fb", "Fb": "E", "F": "E#", "E#": "F", "C": "B#", "B#": "C"}.get(root)
    if enh:
        alt = _spell(enh, intervals)
        if not any(len(n) > 2 for n in alt):
            return enh, alt
    return root, notes


def _show(name: str) -> str:
    return name[0] + name[1:].replace("#", "♯").replace("b", "♭")


def _row(notes: list[str]) -> str:
    return " ".join(_show(n) for n in notes)


def _steps(intervals: tuple[int, ...]) -> str:
    full = list(intervals) + [12]
    return " ".join("W" if b - a == 2 else "H" if b - a == 1 else f"{b - a}" for a, b in zip(full, full[1:]))


def _major(root: str) -> list[str]:
    return _spell(root, (0, 2, 4, 5, 7, 9, 11))


def _chord(scale: list[str], degree: int, qualities: str) -> tuple[str, list[str]]:
    """Diatonic 7th chord on ``degree`` (1-based) of a spelled heptatonic scale, named with ``qualities``."""
    tones = [scale[(degree - 1 + k) % 7] for k in (0, 2, 4, 6)]
    return _show(tones[0]) + qualities, tones


# ------------------------------------------------------------------------------------------------------------ context
def _context(question: str, session: Any, ami_ctx: dict[str, Any] | None) -> dict[str, Any]:
    """Practice Key, instrument facts and - when they can be verified - the player the staff is written for."""
    out: dict[str, Any] = {"practice_key": "", "player": None, "display": "", "level": "Intermediate"}
    try:
        from music_coach_ami.router import route_question

        ctx = route_question(question, session, ami_ctx=ami_ctx).context
        out["practice_key"] = str(ctx.current_practice_key or "").strip()
        out["level"] = str(ctx.level or "Intermediate").strip().capitalize() or "Intermediate"
    except Exception:
        pass
    try:
        from music_coach_ami import warmup_plan as wp

        req = wp.parse_request(question)
        page, _ = wp._page_values(question, session, ami_ctx)
        player, _why, facts = wp.resolve_player(req, session, page, out["practice_key"] or "C")
        if player is not None and not facts.get("sax_assumed"):
            out["player"] = player
            out["display"] = str(getattr(player, "label", "") or "")
    except Exception:
        out["player"] = None
    return out


def _written_root(concert_root: str, player: Any) -> str:
    """The written spelling of a concert root for ``player`` (letter interval from the app's own transposition)."""
    semis = int(getattr(player, "semitones", 0) or 0) % 12
    if not semis:
        return concert_root
    letter_steps = {2: 1, 9: 5, 7: 4, 5: 3, 10: 6, 3: 2, 4: 2, 8: 5, 11: 6, 1: 1, 6: 3}[semis]
    letter = _LETTERS[(_LETTERS.index(concert_root[0]) + letter_steps) % 7]
    diff = ((_pc(concert_root) + semis) - _LETTER_PC[letter]) % 12
    diff = diff - 12 if diff > 6 else diff
    return letter + ("#" * diff if diff > 0 else "b" * (-diff))


# ----------------------------------------------------------------------------------------------------------- notation
_SIG_FIFTHS = {"Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1, "C": 0, "G": 1, "D": 2, "A": 3,
               "E": 4, "B": 5, "F#": 6, "C#": 7}


def _signature(major_root: str) -> dict[str, int] | None:
    fifths = _SIG_FIFTHS.get(major_root)
    if fifths is None:
        return None
    sig = {letter: 0 for letter in _LETTERS}
    for letter in ("FCGDAEB"[:fifths] if fifths > 0 else "BEADGCF"[:-fifths]):
        sig[letter] = 1 if fifths > 0 else -1
    return sig


def _midi(name: str, octave: int) -> int:
    return (octave + 1) * 12 + _LETTER_PC[name[0]] + name[1:].count("#") - name[1:].count("b")


def _place(notes: list[str], lo: int, hi: int) -> list[tuple[str, int]] | None:
    """Ascending octaves by LETTER (Cb after Bb is the next octave's C-flat), in the start octave whose span sits
    nearest the middle of [lo, hi] and fits inside it."""
    best = None
    for start in range(1, 7):
        octave, placed, prev = start, [], None
        for n in notes:
            if prev is not None and _LETTERS.index(n[0]) <= _LETTERS.index(prev[0]):
                octave += 1
            placed.append((n, octave))
            prev = n
        mids = [_midi(n, o) for n, o in placed]
        if min(mids) < lo or max(mids) > hi:
            continue
        score = abs((min(mids) + max(mids)) / 2 - (lo + hi) / 2)
        if best is None or score < best[0]:
            best = (score, placed)
    return best[1] if best else None


def _abc_token(name: str, octave: int, sig: dict[str, int], carried: dict[tuple[str, int], int], length: str) -> str:
    letter, alter = name[0], name[1:].count("#") - name[1:].count("b")
    have = carried.get((letter, octave), sig[letter])
    prefix = "" if have == alter else {2: "^^", 1: "^", 0: "=", -1: "_", -2: "__"}[alter]
    carried[(letter, octave)] = alter
    body = letter if octave == 4 else letter.lower() if octave == 5 else letter.lower() + "'" * (octave - 5) if octave > 5 else letter + "," * (4 - octave)
    return f"{prefix}{body}{length}"


def _abc(title: str, key_root: str, bars: list[tuple[str, list[tuple[str, int]]]], clef: str, length: str = "") -> str:
    sig = _signature(key_root)
    if sig is None:
        return ""
    body = []
    for chord_name, notes in bars:
        carried: dict[tuple[str, int], int] = {}
        toks = [_abc_token(n, o, sig, carried, length) for n, o in notes]
        if chord_name:
            toks[0] = f'"{chord_name}"' + toks[0]
        body.append(" ".join(toks))
    clef_txt = " clef=bass" if clef == "bass" else ""
    return f"X:1\nT:{title}\nM:4/4\nL:1/4\nQ:1/4=72\nK:{key_root}{clef_txt}\n" + " | ".join(body) + " |\n"


def notation_pitch_classes(abc: str) -> list[int]:
    """Pitch classes the ABC above encodes (K: signature + bar-carried accidentals) - the self-check."""
    from music_coach_ami.scale_engine import abc_pitch_classes

    return list(abc_pitch_classes(abc) or [])


def _checked(abc: str, expected: list[str]) -> str:
    """The ABC if it decodes to exactly the expected spelled pitches (as pitch classes, in order), else ''."""
    if not abc:
        return ""
    try:
        got = notation_pitch_classes(abc)
    except Exception:
        return ""
    return abc if got == [_pc(n) for n in expected] else ""


def _window(ctx: dict[str, Any]) -> tuple[int, int, str]:
    player = ctx.get("player")
    if player is not None:
        try:
            lo, hi = player.window(ctx.get("level") or "Intermediate")
            return int(lo), int(hi), str(getattr(player, "clef", "treble") or "treble")
        except Exception:
            pass
    return 60, 84, "treble"


# ------------------------------------------------------------------------------------------------------------ answers
def _mode_answer(question: str, ctx: dict[str, Any]) -> tuple[str, list[str], str, list[dict[str, str]]]:
    mode, asked_root = _mode_in(question)
    row = _MODE_ROWS[mode]
    root = asked_root or row["root"]
    root, notes = _practical(root, row["ints"])
    white = _spell(row["root"], row["ints"])
    parent = _spell(row["root"], row["ints"])[(8 - row["degree"]) % 7] if row["degree"] != 1 else row["root"]
    lines = [
        f"**{row['name']}** is the {_ORDINAL[row['degree']]} mode of the major scale: play a major scale starting on "
        f"its {_ORDINAL[row['degree']]} note. {row['root']} {row['name']} uses the white notes from {row['root']} to "
        f"{row['root']} — **{_row(white + [white[0]])}** (the notes of {parent} major).",
    ]
    steps = [
        f"**Formula:** {row['formula']}",
        f"**Steps:** {_steps(row['ints'])} (W = whole step, H = half step)",
        f"**What makes it {row['name']}:** {row['what']}.",
        f"**Chords:** {row['chord']}.",
        f"**Sound:** {row['sound']}.",
    ]
    if row.get("heard"):
        steps.append(f"**Hear it in:** {row['heard']}.")
    if root != row["root"]:
        steps.insert(0, f"**{_show(root)} {row['name']}:** {_row(notes + [notes[0]])}")
    pk = str(ctx.get("practice_key") or "")
    if pk:
        from music_coach_ami import warmup_engine as we

        tonic = we.split_key(pk)[0]
        if tonic and tonic[0] in _LETTERS and tonic != root:
            pk_root, pk_notes = _practical(tonic, row["ints"])
            steps.append(f"**In your Practice Key ({_show(tonic)}):** {_show(pk_root)} {row['name']} = {_row(pk_notes)}.")
    steps.append(f"**Try it:** hold a {_show(root)} drone (or loop one chord) and play the mode slowly, leaning on its "
                 f"colour note so you hear what makes it {row['name']}.")
    # staff: the example mode, in the written pitch the musician reads
    player = ctx.get("player")
    written_root = _written_root(root, player) if player is not None else root
    w_root, w_notes = _practical(written_root, row["ints"])
    abc, note = "", ""
    if _pc(w_root) == (_pc(root) + int(getattr(player, "semitones", 0) or 0)) % 12 if player is not None else True:
        from music_theory import parent_major_root_for_mode

        key_root = parent_major_root_for_mode(w_root, mode) if mode not in ("ionian",) else w_root
        lo, hi, clef = _window(ctx)
        placed = _place(w_notes + [w_notes[0]], lo, hi)
        if placed and _signature(key_root) is not None:
            abc = _checked(_abc(f"{_show(w_root)} {row['name']}", key_root, [("", placed[:4]), ("", placed[4:])], clef),
                           w_notes + [w_notes[0]])
        if abc and player is not None and w_root != root:
            note = (f"_Staff written for **{ctx.get('display') or 'your instrument'}**: {_show(w_root)} {row['name']} "
                    f"(sounds as concert {_show(root)} {row['name']})._")
        elif abc:
            note = f"_Staff: {_show(root)} {row['name']}, one octave._"
    i = _MODE_ORDER.index(mode)
    nxt = _MODE_ROWS[_MODE_ORDER[(i + 1) % 7]]["name"]
    follow = [
        {"text": f"Explain the {nxt} mode", "kind": "continue"},
        {"text": "What are the modes?", "kind": "modify"},
        {"text": "What is a ii-V-I?" if mode in ("dorian", "mixolydian", "ionian", "locrian") else "What are guide tones?", "kind": "explore"},
    ]
    if note:
        lines.append(note)
    return "\n\n".join(lines), steps, abc, follow


def _modes_answer(question: str, ctx: dict[str, Any]) -> tuple[str, list[str], str, list[dict[str, str]]]:
    lines = ["**Modes** are the seven scales you get by starting the major scale on each of its notes. They share "
             "the same notes as their parent major scale but each has a different home note, so the pattern of whole "
             "and half steps — and the sound — changes. In C major (white notes only):"]
    steps = []
    for key in _MODE_ORDER:
        row = _MODE_ROWS[key]
        notes = _spell(row["root"], row["ints"])
        steps.append(f"**{row['root']} {row['name']}** ({_ORDINAL[row['degree']]} mode, {row['formula']}): {_row(notes)}")
    steps.append("**Brightest to darkest:** Lydian, Ionian, Mixolydian, Dorian, Aeolian, Phrygian, Locrian — each "
                 "step lowers one more note.")
    steps.append("**How musicians use them:** match the mode to the chord — Dorian over minor 7th chords, Mixolydian "
                 "over dominant 7ths, Ionian or Lydian over major 7ths, Locrian over m7♭5.")
    follow = [{"text": "Explain the Dorian mode", "kind": "explore"},
              {"text": "Explain the Mixolydian mode", "kind": "continue"},
              {"text": "What is a ii-V-I?", "kind": "modify"}]
    return lines[0], steps, "", follow


def _ii_v_i_answer(question: str, ctx: dict[str, Any]) -> tuple[str, list[str], str, list[dict[str, str]]]:
    from music_coach_ami import warmup_engine as we

    pk = str(ctx.get("practice_key") or "")
    tonic, tonality = we.split_key(pk) if pk else ("C", "major")
    minor_key = "minor" in str(tonality)
    lines = [
        "A **ii–V–I** is the chord progression built on the **2nd, 5th and 1st degrees** of a key — the most common "
        "cadence in jazz. In **C major**: **Dm7 → G7 → Cmaj7**.",
    ]
    steps = [
        "**ii — Dm7 (D F A C):** the *predominant*; it shares F, A and C with the IV chord and moves the ear away from home.",
        "**V — G7 (G B D F):** the *dominant*; its 3rd and 7th (B and F) form a **tritone** that wants to resolve.",
        "**I — Cmaj7 (C E G B):** the *tonic* — home. The tritone resolves inward: B rises to C, F falls to E.",
        "**Root motion:** each root moves up a 4th (down a 5th): D → G → C, around the circle of fifths.",
        "**Guide tones:** the 7th of each chord falls a half step to the 3rd of the next — C (7th of Dm7) → B (3rd of "
        "G7); F (7th of G7) → E (3rd of Cmaj7).",
        "**Minor ii–V–i (C minor):** Dm7♭5 (D F A♭ C) → G7 (G B D F) → Cm7 (C E♭ G B♭); the V chord "
        "borrows B♮ from harmonic minor.",
        "**Where you'll meet it:** standards such as “Autumn Leaves” and “All the Things You Are” are built from "
        "chains of ii–V–Is.",
    ]
    if minor_key and tonic[0] in _LETTERS:
        nat = _spell(tonic, (0, 2, 3, 5, 7, 8, 10))
        harm = _spell(tonic, (0, 2, 3, 5, 7, 8, 11))
        ii, ii_t = _chord(nat, 2, "m7♭5")
        v, v_t = _chord(harm, 5, "7")
        i, i_t = _chord(nat, 1, "m7")
        bars_names = [(ii, ii_t), (v, v_t), (i, i_t)]
        key_root_concert = nat[2]   # relative major = the key signature
        label = f"{_show(tonic)} minor"
    else:
        tonic = tonic if tonic and tonic[0] in _LETTERS else "C"
        maj = _major(tonic)
        bars_names = [_chord(maj, 2, "m7"), _chord(maj, 5, "7"), _chord(maj, 1, "maj7")]
        key_root_concert = tonic
        label = f"{_show(tonic)} major"
    if pk and label not in ("C major", "C minor"):
        steps.insert(0, f"**In your Practice Key ({label}):** " + " → ".join(
            f"{name} ({_row(tones)})" for name, tones in bars_names))
    # staff: the progression as arpeggios in the musician's written key
    player = ctx.get("player")
    w_key = _written_root(key_root_concert, player) if player is not None else key_root_concert
    shift = (lambda n: _written_root(n, player)) if player is not None else (lambda n: n)
    lo, hi, clef = _window(ctx)
    bars, expected, names = [], [], []
    for name, tones in bars_names:
        w_tones = [shift(t) for t in tones]
        placed = _place(w_tones, lo, hi)
        if placed is None:
            bars = []
            break
        w_name = _show(w_tones[0]) + name[len(_show(tones[0])):]
        bars.append((w_name, placed))
        expected += w_tones
        names.append(w_name)
    abc = ""
    if bars and _signature(w_key) is not None and not any(len(t) > 2 for t in expected):
        abc = _checked(_abc(f"ii-V-I in {label}", w_key, bars, clef), expected)
    if abc and player is not None and _written_root(key_root_concert, player) != key_root_concert:
        lines.append(f"_Staff written for **{ctx.get('display') or 'your instrument'}**: {' → '.join(names)} "
                     f"(sounds as concert {' → '.join(n for n, _ in bars_names)})._")
    elif abc:
        lines.append(f"_Staff: {' → '.join(n for n, _ in bars_names)} as arpeggios (root, 3rd, 5th, 7th)._")
    follow = [{"text": "What are guide tones?", "kind": "explore"},
              {"text": "Explain the Dorian mode", "kind": "modify"},
              {"text": "What is a tritone substitution?", "kind": "continue"}]
    return "\n\n".join(lines), steps, abc, follow


_TEXT: dict[str, tuple[str, list[str], list[dict[str, str]]]] = {
    "tritone_sub": (
        "A **tritone substitution** replaces a dominant 7th chord with the dominant 7th a tritone (three whole steps) "
        "away: **G7 → D♭7**.",
        ["**Why it works:** G7's 3rd and 7th are B and F; D♭7's 3rd and 7th are F and C♭ (= B). Same tritone, "
         "so it resolves to C just like G7 does.",
         "**What it changes:** the bass. Dm7 → D♭7 → Cmaj7 moves down by half steps instead of in 4ths.",
         "**Try it:** play the 3rd and 7th of G7 and D♭7 back to back — the same two notes, swapped."],
        [{"text": "What is a ii-V-I?", "kind": "explore"}, {"text": "What are guide tones?", "kind": "continue"},
         {"text": "Explain the Mixolydian mode", "kind": "modify"}]),
    "guide_tones": (
        "**Guide tones** are the **3rd and 7th** of each chord — the two notes that define its quality (major or "
        "minor 3rd; major or minor 7th).",
        ["**Example (Dm7 → G7 → Cmaj7):** F and C, then F and B, then E and B.",
         "**Voice leading:** the 7th of one chord usually falls a half step to the 3rd of the next (C → B, F → E), so "
         "a guide-tone line moves smoothly through the changes.",
         "**Practice:** play one guide tone per chord as whole notes through a tune, then two per bar, then "
         "decorate them."],
        [{"text": "What is a ii-V-I?", "kind": "explore"}, {"text": "What are chord tones?", "kind": "modify"},
         {"text": "What is a tritone substitution?", "kind": "continue"}]),
    "chord_tones": (
        "**Chord tones** are the notes of the chord itself: **root, 3rd, 5th and 7th** (and, in extended chords, the "
        "9th, 11th and 13th).",
        ["**Examples:** Cmaj7 = C E G B · G7 = G B D F · Dm7 = D F A C.",
         "**Why they matter:** landing on chord tones on strong beats makes a line outline the harmony; other notes "
         "then work as passing or approach tones.",
         "**Practice:** arpeggiate each chord of a tune, then improvise landing on a chord tone on beat 1 of every bar."],
        [{"text": "What are guide tones?", "kind": "explore"}, {"text": "What is an arpeggio?", "kind": "modify"},
         {"text": "What is a ii-V-I?", "kind": "continue"}]),
    "circle_of_fifths": (
        "The **circle of fifths** arranges the 12 keys a perfect fifth apart: **C G D A E B F♯/G♭ D♭ "
        "A♭ E♭ B♭ F** and back to C.",
        ["**Key signatures:** each step clockwise adds a sharp (G has 1, D has 2 …); each step counter-clockwise adds "
         "a flat (F has 1, B♭ has 2 …).",
         "**Neighbours are related:** adjacent keys differ by one note; each major key shares its signature with its "
         "relative minor (C and A minor).",
         "**In harmony:** going counter-clockwise (in 4ths) is the strongest root motion — it is the ii → V → I path."],
        [{"text": "What is a ii-V-I?", "kind": "explore"}, {"text": "What is transposition?", "kind": "modify"},
         {"text": "What are the modes?", "kind": "continue"}]),
    "blues_scale": (
        "The **blues scale** is the minor pentatonic plus one extra note, the **♭5 (blue note)**: in C, **C E♭ F "
        "G♭ G B♭**.",
        ["**Formula:** 1 ♭3 4 ♭5 5 ♭7.",
         "**The blue note:** G♭ is a passing colour between F and G — slide through it rather than landing on it.",
         "**Major blues:** 1 2 ♭3 3 5 6 (C D E♭ E G A) — the major pentatonic plus the ♭3."],
        [{"text": "What is a pentatonic scale?", "kind": "explore"}, {"text": "Explain the Mixolydian mode", "kind": "continue"},
         {"text": "What are chord tones?", "kind": "modify"}]),
    "pentatonic": (
        "A **pentatonic** scale has five notes. **Major pentatonic** = 1 2 3 5 6 (C D E G A); **minor pentatonic** = "
        "1 ♭3 4 5 ♭7 (A C D E G).",
        ["**No half steps:** it leaves out the 4th and 7th of the major scale, so almost every note sounds good over "
         "the key's chords.",
         "**Relative pair:** C major pentatonic and A minor pentatonic contain the same five notes.",
         "**Blues scale:** add the ♭5 to minor pentatonic (A C D E♭ E G)."],
        [{"text": "What is the blues scale?", "kind": "explore"}, {"text": "What is the major scale?", "kind": "modify"},
         {"text": "What are the modes?", "kind": "continue"}]),
    "minor_scales": (
        "There are three common **minor scales**, all with a ♭3. In A: **natural** A B C D E F G · **harmonic** A B "
        "C D E F G♯ · **melodic** A B C D E F♯ G♯.",
        ["**Natural minor (Aeolian):** W H W W H W W — same notes as its relative major (A minor / C major).",
         "**Harmonic minor:** raises the 7th to make a leading tone and a dominant V7 (E7 in A minor); it leaves an "
         "augmented 2nd between the 6th and 7th (F → G♯).",
         "**Melodic minor:** raises the 6th and 7th going up; classical practice descends as natural minor, jazz uses "
         "the raised form both ways."],
        [{"text": "What is the major scale?", "kind": "modify"}, {"text": "Explain the Dorian mode", "kind": "explore"},
         {"text": "What are the modes?", "kind": "continue"}]),
    "major_scale": (
        "The **major scale** is seven notes in the pattern **W W H W W W H**: C D E F G A B C.",
        ["**Scale degrees:** 1 2 3 4 5 6 7; the half steps fall between 3–4 and 7–8.",
         "**Key signatures** come from it: G major needs F♯ to keep the pattern, F major needs B♭.",
         "**Chords on each degree:** I ii iii IV V vi vii° (Cmaj7 Dm7 Em7 Fmaj7 G7 Am7 Bm7♭5)."],
        [{"text": "What are the modes?", "kind": "explore"}, {"text": "What is a ii-V-I?", "kind": "continue"},
         {"text": "What are minor scales?", "kind": "modify"}]),
    "syncopation": (
        "**Syncopation** puts emphasis where the beat doesn't: on off-beats (the “ands”), or by holding a note across "
        "a strong beat.",
        ["**Examples in 4/4:** accents on the “and” of 2 and 4; a note tied over beat 3; an *anticipation* — "
         "playing the next chord an eighth note early (a “push”).",
         "**Practice:** set the metronome on 2 and 4, count eighths out loud, and clap only the “ands”; then play a "
         "scale starting each note on an off-beat."],
        [{"text": "What is phrasing?", "kind": "explore"}, {"text": "What is a motif?", "kind": "continue"},
         {"text": "What are chord tones?", "kind": "modify"}]),
    "phrasing": (
        "**Phrasing** is shaping a melody into musical sentences: where each phrase starts and ends, where you "
        "breathe, which notes lead and which resolve.",
        ["**Tools:** dynamics within the line, articulation (legato vs. detached), small timing choices, and space "
         "between phrases.",
         "**Practice:** sing a phrase first, mark where you'd breathe, then play it matching the singing — "
         "including the rests."],
        [{"text": "What is syncopation?", "kind": "explore"}, {"text": "What is a motif?", "kind": "continue"},
         {"text": "What are guide tones?", "kind": "modify"}]),
    "motif": (
        "A **motif** is a short, recognisable musical idea — a few notes with a distinct rhythm and contour — that is "
        "repeated and developed.",
        ["**Classic example:** the opening of Beethoven's Fifth Symphony — short-short-short-long (G G G E♭).",
         "**Ways to develop one:** repeat it, *sequence* it (same shape from another note), change its rhythm, "
         "invert it (upside down), play it backwards, or use just a fragment.",
         "**In improvisation:** state a motif, then adapt it to each new chord instead of starting fresh every bar."],
        [{"text": "What is phrasing?", "kind": "explore"}, {"text": "What is syncopation?", "kind": "continue"},
         {"text": "What are chord tones?", "kind": "modify"}]),
    "transposition": (
        "**Transposition** moves music to another key, keeping every interval the same. Transposing instruments read a "
        "**written** pitch that differs from the sounding (**concert**) pitch.",
        ["**B♭ instruments** (trumpet, clarinet, soprano sax): written a major 2nd above concert; **tenor sax** a "
         "major 9th above.",
         "**E♭ instruments:** alto sax written a major 6th above concert; baritone sax an octave plus a major 6th "
         "above.",
         "**F horn:** written a perfect 5th above concert."],
        [{"text": "What is the circle of fifths?", "kind": "explore"}, {"text": "What is the major scale?", "kind": "modify"},
         {"text": "What is a ii-V-I?", "kind": "continue"}]),
    "arpeggio": (
        "An **arpeggio** plays a chord's notes one at a time instead of together: C major = **C E G C**; Cmaj7 = "
        "**C E G B**.",
        ["**Why practise them:** they put chord tones under your fingers, so lines outline the harmony.",
         "**Practice:** arpeggiate each chord of a progression up and down, then start each from the 3rd or the 7th."],
        [{"text": "What are chord tones?", "kind": "explore"}, {"text": "What are guide tones?", "kind": "continue"},
         {"text": "What is a ii-V-I?", "kind": "modify"}]),
}


# (degree letter offsets, semitones) for the named-scale line; pentatonic / blues share letters the musician's way.
_NAMED_SCALES = {
    "major": ((0, 1, 2, 3, 4, 5, 6), (0, 2, 4, 5, 7, 9, 11)),
    "natural minor": ((0, 1, 2, 3, 4, 5, 6), (0, 2, 3, 5, 7, 8, 10)),
    "harmonic minor": ((0, 1, 2, 3, 4, 5, 6), (0, 2, 3, 5, 7, 8, 11)),
    "melodic minor": ((0, 1, 2, 3, 4, 5, 6), (0, 2, 3, 5, 7, 9, 11)),
    "major pentatonic": ((0, 1, 2, 4, 5), (0, 2, 4, 7, 9)),
    "minor pentatonic": ((0, 2, 3, 4, 6), (0, 3, 5, 7, 10)),
    "blues": ((0, 2, 3, 4, 4, 6), (0, 3, 5, 6, 7, 10)),
}


def _spell_by_letters(root: str, offsets: tuple[int, ...], semis: tuple[int, ...]) -> list[str]:
    li, out = _LETTERS.index(root[0]), []
    for off, semi in zip(offsets, semis):
        letter = _LETTERS[(li + off) % 7]
        diff = ((_pc(root) + semi) - _LETTER_PC[letter]) % 12
        diff = diff - 12 if diff > 6 else diff
        out.append(letter + ("#" * diff if diff > 0 else "b" * (-diff)))
    return out


def _named_scale_line(question: str, concept: str) -> str:
    """"What notes are in the G major scale?" - spell the scale actually named (letter-based, no double accidentals)."""
    if concept not in ("major_scale", "minor_scales", "pentatonic", "blues_scale"):
        return ""
    m = re.search(r"\b([A-G])(\s*(?:#|b|♯|♭|sharp|flat))?\s+(major\s+pentatonic|minor\s+pentatonic|pentatonic|"
                  r"natural\s+minor|harmonic\s+minor|melodic\s+minor|major|minor|blues)\b", str(question or ""))
    if not m:
        return ""
    acc = (m.group(2) or "").strip().lower()
    root = m.group(1) + ("#" if acc in ("#", "♯", "sharp") else "b" if acc in ("b", "♭", "flat") else "")
    kind = re.sub(r"\s+", " ", m.group(3).lower())
    kind = {"minor": "natural minor", "pentatonic": "major pentatonic"}.get(kind, kind)
    offsets, semis = _NAMED_SCALES[kind]
    notes = _spell_by_letters(root, offsets, semis)
    if any(len(n) > 2 for n in notes):
        return ""   # a theoretical spelling: leave it to the general explanation rather than print double flats
    return f"**{_show(root)} {kind}:** {_row(notes + [notes[0]])}"


def _instrument_line(concept: str, ctx: dict[str, Any]) -> str:
    """For transposition: what the Practice Key is on the musician's own (verified) instrument."""
    player, pk = ctx.get("player"), str(ctx.get("practice_key") or "")
    if concept != "transposition" or player is None or not pk:
        return ""
    from music_coach_ami import warmup_engine as we

    tonic, tonality = we.split_key(pk)
    if not tonic or tonic[0] not in _LETTERS or not int(getattr(player, "semitones", 0) or 0) % 12:
        return ""
    written = _written_root(tonic, player)
    kind = "minor" if "minor" in str(tonality) else "major"
    return (f"**On your {ctx.get('display') or 'instrument'}:** your Practice Key, concert {_show(tonic)} {kind}, is "
            f"written in {_show(written)} {kind}.")


def explain(question: str, session: Any = None, ami_ctx: dict[str, Any] | None = None) -> CoachResponse | None:
    concept = concept_of(question)
    if not concept:
        return None
    ctx = _context(question, session, ami_ctx)
    abc = ""
    if concept == "mode":
        direct, steps, abc, follow = _mode_answer(question, ctx)
    elif concept == "modes":
        direct, steps, abc, follow = _modes_answer(question, ctx)
    elif concept == "ii_v_i":
        direct, steps, abc, follow = _ii_v_i_answer(question, ctx)
    else:
        direct, steps, follow = _TEXT[concept]
        steps = list(steps)
        named = _named_scale_line(question, concept)
        if named:
            steps.insert(0, named)
        extra = _instrument_line(concept, ctx)
        if extra:
            steps.append(extra)
    return CoachResponse(
        intent=CoachIntent.THEORY_EXPLANATION,
        direct_answer=direct,
        practice_steps=list(steps),
        notation_abc=abc,
        notation_abc_sections=[abc] if abc else [],
        source_solver="TheoryConcepts",
        confidence=0.95,
        diagnostics={"theory_concept": concept, "theory_followups": [dict(f) for f in follow]},
    )


def unknown_topic_response() -> CoachResponse:
    """A theory question this module has no verified explanation for: say so instead of generic advice."""
    return CoachResponse(
        intent=CoachIntent.THEORY_EXPLANATION,
        direct_answer=("I don't have a verified explanation of that topic built in yet, so I won't guess. I can explain "
                       f"{TOPICS_TEXT}."),
        source_solver="TheoryConcepts",
        confidence=0.9,
        diagnostics={"theory_concept": "", "theory_concept_unknown": True},
    )
