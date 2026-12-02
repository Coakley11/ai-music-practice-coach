"""MusicXML import for AMI (phase 2, Stage D): a single-line melody read exactly, or a reason it is not.

Read from the file itself, never assumed:
* every pitch as SPELLED in the file (step / alter / octave - F# stays F#, never respelled to Gb);
* every duration from ``<duration>`` and ``<divisions>`` as an exact fraction of a quarter note - rests of every length included;
* ties (kept as notated, and merged into one sounding note where AMI talks about sound), dots, the key signature
  (``<fifths>`` / ``<mode>``), the time signature, a pickup bar, the clef, the part's transposition (``<transpose>``) and chord
  symbols (``<harmony>``).

What this first version cannot represent is NAMED, never dropped: chords (two notes at once), a second voice, grace notes,
tuplets, key or time changes after the first bar and over- or under-filled bars BLOCK the melody from becoming an AMI exercise;
other parts, lyrics, dynamics, articulations, slurs and other markings are listed as warnings (the melody's notes and rhythm are
complete without them, and the review says what was not imported).

Untrusted input: size limits (file, zip members, uncompressed total, notes, bars); any ``<!ENTITY`` or inline DTD is refused
before parsing; no DTD, entity or file reference is ever fetched (``xml.etree`` + expat do not resolve external entities); a
``.mxl`` is read in memory only, its rootfile chosen from ``META-INF/container.xml``.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Any
from xml.etree import ElementTree as ET

MUSICXML_MIME = "application/vnd.recordare.musicxml+xml"
MXL_MIME = "application/vnd.recordare.musicxml"
MUSICXML_MIMES = frozenset({MUSICXML_MIME, MXL_MIME})
MUSICXML_EXTENSIONS = ("musicxml", "xml", "mxl")

MAX_FILE_BYTES = 3 * 1024 * 1024          # a melody is kilobytes; a whole orchestral score is the most anyone sends
MAX_UNCOMPRESSED_BYTES = 12 * 1024 * 1024
MAX_ZIP_MEMBERS = 64
MAX_NOTES = 3000
MAX_MEASURES = 600

_STEPS = "CDEFGAB"
_STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_MAJOR_BY_FIFTHS = {-7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F", 0: "C", 1: "G", 2: "D", 3: "A", 4: "E",
                    5: "B", 6: "F#", 7: "C#"}
_MINOR_BY_FIFTHS = {-7: "Ab", -6: "Eb", -5: "Bb", -4: "F", -3: "C", -2: "G", -1: "D", 0: "A", 1: "E", 2: "B", 3: "F#", 4: "C#",
                    5: "G#", 6: "D#", 7: "A#"}
_SHARP_ORDER, _FLAT_ORDER = "FCGDAEB", "BEADGCF"
_TYPE_NAMES = {Fraction(4): "whole", Fraction(2): "half", Fraction(1): "quarter", Fraction(1, 2): "eighth", Fraction(1, 4): "16th",
               Fraction(1, 8): "32nd"}


# ------------------------------------------------------------------------------------------------------------------ model
@dataclass
class ImportedNote:
    index: int
    measure: int                 # 0-based bar index in the part (bar 1 is index 0, a pickup included)
    beat: Fraction               # quarter notes from the start of its bar
    duration: Fraction           # quarter notes
    rest: bool
    step: str = ""
    alter: int = 0
    octave: int = 4
    tie_start: bool = False
    tie_stop: bool = False
    dots: int = 0
    note_type: str = ""

    @property
    def name(self) -> str:
        if self.rest:
            return "rest"
        return self.step + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[self.alter]

    @property
    def midi(self) -> int:
        return 12 * (self.octave + 1) + _STEP_PC[self.step] + self.alter if not self.rest else -1

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["beat"], d["duration"] = str(self.beat), str(self.duration)
        return d

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "ImportedNote":
        return ImportedNote(**{**d, "beat": Fraction(str(d["beat"])), "duration": Fraction(str(d["duration"]))})


@dataclass
class ImportedMeasure:
    index: int
    label: str                   # the file's own measure number ("0" for many pickups)
    expected: Fraction           # quarter notes the time signature gives this bar
    filled: Fraction             # quarter notes its notes and rests actually take
    pickup: bool = False


@dataclass
class ImportedScore:
    title: str = ""
    composer: str = ""
    part_name: str = ""
    instrument_name: str = ""
    parts_total: int = 1
    key_fifths: int = 0
    key_mode: str = "major"
    beats: int = 4
    beat_type: int = 4
    clef: str = "treble"
    transpose_chromatic: int = 0      # written -> sounding, semitones (alto sax: -9); 0 = concert pitch as written
    transpose_diatonic: int = 0
    transpose_octave: int = 0
    measures: list[ImportedMeasure] = field(default_factory=list)
    notes: list[ImportedNote] = field(default_factory=list)
    harmonies: list[dict[str, Any]] = field(default_factory=list)   # {measure, beat, text}

    @property
    def meter(self) -> str:
        return f"{self.beats}/{self.beat_type}"

    @property
    def key_label(self) -> str:
        return key_name(self.key_fifths, self.key_mode)

    @property
    def sounding_shift(self) -> int:
        return int(self.transpose_chromatic) + 12 * int(self.transpose_octave)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["measures"] = [{**asdict(m), "expected": str(m.expected), "filled": str(m.filled)} for m in self.measures]
        d["notes"] = [n.to_dict() for n in self.notes]
        d["harmonies"] = [{**h, "beat": str(h["beat"])} for h in self.harmonies]
        return d

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "ImportedScore":
        sc = ImportedScore(**{k: v for k, v in d.items() if k not in ("measures", "notes", "harmonies")})
        sc.measures = [ImportedMeasure(**{**m, "expected": Fraction(str(m["expected"])), "filled": Fraction(str(m["filled"]))})
                       for m in d.get("measures") or []]
        sc.notes = [ImportedNote.from_dict(n) for n in d.get("notes") or []]
        sc.harmonies = [{**h, "beat": Fraction(str(h["beat"]))} for h in d.get("harmonies") or []]
        return sc


@dataclass
class ImportResult:
    ok: bool                                   # parsed into a score (it may still be blocked)
    error: str = ""                            # why nothing could be read (too_large, unsafe_xml, not_musicxml ...)
    message: str = ""
    score: ImportedScore | None = None
    warnings: list[dict[str, str]] = field(default_factory=list)   # read, but something was not imported - shown in the review
    blocking: list[dict[str, str]] = field(default_factory=list)   # this melody cannot become an AMI exercise as it is
    container: str = ""                        # "musicxml" | "mxl"

    @property
    def usable(self) -> bool:
        return self.ok and self.score is not None and not self.blocking


def key_name(fifths: int, mode: str) -> str:
    fifths = max(-7, min(7, int(fifths)))
    if str(mode or "").lower() == "minor":
        return _MINOR_BY_FIFTHS[fifths] + "m"
    return _MAJOR_BY_FIFTHS[fifths]


def key_signature_alters(fifths: int) -> dict[str, int]:
    out = {s: 0 for s in _STEPS}
    if fifths > 0:
        for s in _SHARP_ORDER[:fifths]:
            out[s] = 1
    elif fifths < 0:
        for s in _FLAT_ORDER[:-fifths]:
            out[s] = -1
    return out


# ------------------------------------------------------------------------------------------------------------------ safety
def sniff_mime(data: Any) -> str:
    """MusicXML by CONTENT: a zip holding a MusicXML rootfile, or XML whose root is ``score-partwise``. "" otherwise."""
    blob = bytes(data or b"")
    if blob[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                names = zf.namelist()
        except Exception:
            return ""
        if "META-INF/container.xml" in names or any(n.lower().endswith(".musicxml") for n in names):
            return MXL_MIME
        return ""
    head = _decode_head(blob[:4096])
    if re.search(r"<\s*score-(?:partwise|timewise)\b", head):
        return MUSICXML_MIME
    return ""


def _decode_head(raw: bytes) -> str:
    return _xml_text_for_checks(raw)


def _xml_text_for_checks(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="ignore")
    return raw.decode("utf-8", errors="ignore")


def _unsafe_reason(raw: bytes) -> str:
    text = _xml_text_for_checks(raw)
    if re.search(r"<!\s*ENTITY", text, re.I):
        return "the file declares XML entities, which are refused"
    m = re.search(r"<!\s*DOCTYPE[^>\[]*\[", text, re.I)
    if m:
        return "the file carries an inline DTD, which is refused"
    if re.search(r"<\s*xi:include\b", text, re.I):
        return "the file includes other files, which is refused"
    return ""


def _safe_root(raw: bytes) -> ET.Element:
    why = _unsafe_reason(raw)
    if why:
        raise _Refused("unsafe_xml", why)
    parser = ET.XMLParser()          # expat: external entities and DTDs are never fetched
    try:
        parser.feed(raw)
        return parser.close()
    except ET.ParseError as exc:
        raise _Refused("invalid_xml", f"the XML could not be read ({exc})") from exc


class _Refused(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _xml_from_mxl(blob: bytes) -> bytes:
    try:
        zf = zipfile.ZipFile(io.BytesIO(blob))
    except Exception as exc:
        raise _Refused("invalid_mxl", "the compressed MusicXML (.mxl) file could not be opened") from exc
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_MEMBERS:
            raise _Refused("unsafe_mxl", f"the .mxl holds {len(infos)} files (at most {MAX_ZIP_MEMBERS})")
        if sum(max(0, i.file_size) for i in infos) > MAX_UNCOMPRESSED_BYTES:
            raise _Refused("too_large", "the .mxl expands to more than 12 MB")
        names = [i.filename for i in infos]
        target = ""
        if "META-INF/container.xml" in names:
            container = _safe_root(_read_member(zf, "META-INF/container.xml"))
            for el in container.iter():
                if el.tag.split("}")[-1] == "rootfile" and el.get("full-path"):
                    target = str(el.get("full-path"))
                    break
        if not target:
            target = next((n for n in names if not n.startswith("META-INF/") and n.lower().endswith((".musicxml", ".xml"))), "")
        if not target or target not in names:
            raise _Refused("not_musicxml", "the .mxl does not contain a MusicXML score")
        return _read_member(zf, target)


def _read_member(zf: zipfile.ZipFile, name: str) -> bytes:
    with zf.open(name) as fh:
        data = fh.read(MAX_UNCOMPRESSED_BYTES + 1)     # never trust the header's size alone
    if len(data) > MAX_UNCOMPRESSED_BYTES:
        raise _Refused("too_large", "a file inside the .mxl expands to more than 12 MB")
    return data


# ------------------------------------------------------------------------------------------------------------------ parse
def _t(el: ET.Element | None, path: str, default: str = "") -> str:
    if el is None:
        return default
    found = el.find(path)
    return (found.text or "").strip() if found is not None and found.text is not None else default


def _int(text: str, default: int = 0) -> int:
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return default


def _strip_ns(root: ET.Element) -> None:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def parse_musicxml(data: Any, *, filename: str = "") -> ImportResult:
    """Never raises. ``ok`` with a score (perhaps ``blocking``), or ``ok=False`` with an error code and the reason."""
    blob = bytes(data or b"") if isinstance(data, (bytes, bytearray)) else b""
    if not blob:
        return ImportResult(False, "empty", "The file is empty.")
    if len(blob) > MAX_FILE_BYTES:
        return ImportResult(False, "too_large", f"The file is {len(blob) / 1048576:.1f} MB; MusicXML melodies are limited to 3 MB.")
    mime = sniff_mime(blob)
    if not mime:
        return ImportResult(False, "not_musicxml", "That file is not MusicXML (a .musicxml, .xml or .mxl score).")
    try:
        raw = _xml_from_mxl(blob) if mime == MXL_MIME else blob
        root = _safe_root(raw)
        _strip_ns(root)
        res = _read_score(root)
    except _Refused as exc:
        return ImportResult(False, exc.code, exc.message)
    except Exception as exc:          # a malformed but well-formed file must not take the page down
        return ImportResult(False, "unreadable", f"The score could not be read ({type(exc).__name__}).")
    res.container = "mxl" if mime == MXL_MIME else "musicxml"
    return res


def _warn(res: ImportResult, code: str, message: str, *, block: bool = False) -> None:
    target = res.blocking if block else res.warnings
    if not any(w["code"] == code for w in target):
        target.append({"code": code, "message": message})


def _read_score(root: ET.Element) -> ImportResult:
    if root.tag == "score-timewise":
        raise _Refused("unsupported_layout", "This is a time-wise MusicXML score; only part-wise scores (what notation apps export) "
                                             "can be read.")
    if root.tag != "score-partwise":
        raise _Refused("not_musicxml", "The file is XML but not a MusicXML score.")
    res = ImportResult(True)
    sc = ImportedScore()
    sc.title = _t(root, "work/work-title") or _t(root, "movement-title")
    for cr in root.findall("identification/creator"):
        if (cr.get("type") or "") == "composer" and (cr.text or "").strip():
            sc.composer = cr.text.strip()
    score_parts = root.findall("part-list/score-part")
    parts = root.findall("part")
    if not parts:
        raise _Refused("no_parts", "The score has no parts.")
    sc.parts_total = len(parts)
    part = parts[0]
    pid = part.get("id") or ""
    sp = next((p for p in score_parts if p.get("id") == pid), None)
    sc.part_name = _t(sp, "part-name")
    sc.instrument_name = _t(sp, "score-instrument/instrument-name") or sc.part_name
    if len(parts) > 1:
        others = [(_t(p, "part-name") or p.get("id") or "?") for p in score_parts[1:]] or [f"{len(parts) - 1} more"]
        _warn(res, "other_parts", f"This score has {len(parts)} parts; only the first ({sc.part_name or pid}) was read. Not imported: "
                                  f"{', '.join(others)}.")

    divisions = 1
    beat_unit_q = Fraction(4, 4)
    key_seen = time_seen = False
    counts: dict[str, int] = {}
    note_index = 0
    for m_index, measure in enumerate(part.findall("measure")):
        if m_index >= MAX_MEASURES:
            raise _Refused("too_long", f"The part is longer than {MAX_MEASURES} bars.")
        cursor = Fraction(0)
        span_end = Fraction(0)
        voice_first = ""
        for child in list(measure):
            tag = child.tag
            if tag == "attributes":
                d = _t(child, "divisions")
                if d:
                    divisions = max(1, _int(d, 1))
                key_el = child.find("key")
                if key_el is not None and key_el.find("fifths") is not None:
                    fifths, mode = _int(_t(key_el, "fifths")), (_t(key_el, "mode") or "major").lower()
                    if key_seen and (fifths, mode) != (sc.key_fifths, sc.key_mode):
                        _warn(res, "key_change", f"The key changes in bar {m_index + 1}; key changes are not supported yet.", block=True)
                    elif not key_seen:
                        sc.key_fifths, sc.key_mode, key_seen = max(-7, min(7, fifths)), ("minor" if mode == "minor" else "major"), True
                        if mode not in ("major", "minor", ""):
                            _warn(res, "modal_key", f"The key is marked as {mode}; it is shown by its key signature "
                                                    f"({key_name(fifths, 'major')} major's).")
                time_el = child.find("time")
                if time_el is not None and time_el.find("beats") is not None:
                    beats_txt, bt = _t(time_el, "beats"), _int(_t(time_el, "beat-type"), 4)
                    if "+" in beats_txt or not beats_txt.isdigit():
                        _warn(res, "complex_meter", f"The time signature {beats_txt}/{bt} is not supported yet.", block=True)
                    beats = _int(beats_txt, 4) if beats_txt.isdigit() else 4
                    if time_seen and (beats, bt) != (sc.beats, sc.beat_type):
                        _warn(res, "time_change", f"The time signature changes in bar {m_index + 1}; time changes are not supported "
                                                  "yet.", block=True)
                    elif not time_seen:
                        sc.beats, sc.beat_type, time_seen = beats, bt, True
                    if time_el.get("symbol") in ("common", "cut"):
                        _warn(res, "time_symbol", f"The time signature is written as the '{time_el.get('symbol')}' symbol; it is "
                                                  f"shown as {sc.beats}/{sc.beat_type}.")
                clef_el = child.find("clef")
                if clef_el is not None and m_index == 0:
                    sign, line = _t(clef_el, "sign"), _int(_t(clef_el, "line"), 2)
                    sc.clef = {"G": "treble", "F": "bass", "C": "alto" if line == 3 else "tenor"}.get(sign, "treble")
                    if _int(_t(clef_el, "clef-octave-change"), 0):
                        _warn(res, "octave_clef", "The clef carries an octave mark (e.g. guitar's treble-8); notes are shown at "
                                                  "the written octave.")
                elif clef_el is not None:
                    _warn(res, "clef_change", f"The clef changes in bar {m_index + 1}; it is shown in the first clef.")
                tr = child.find("transpose")
                if tr is not None:
                    sc.transpose_chromatic = _int(_t(tr, "chromatic"))
                    sc.transpose_diatonic = _int(_t(tr, "diatonic"))
                    sc.transpose_octave = _int(_t(tr, "octave-change"))
                if child.find("staves") is not None and _int(_t(child, "staves"), 1) > 1:
                    _warn(res, "multiple_staves", "This part is written on more than one staff (e.g. piano); only single-staff "
                                                  "melodies are supported.", block=True)
            elif tag == "harmony":
                text = _harmony_text(child)
                off = Fraction(_int(_t(child, "offset")), divisions) if _t(child, "offset") else Fraction(0)
                if text:
                    sc.harmonies.append({"measure": m_index, "beat": cursor + off, "text": text})
            elif tag == "backup":
                cursor -= Fraction(_int(_t(child, "duration")), divisions)
            elif tag == "forward":
                dur = Fraction(_int(_t(child, "duration")), divisions)
                voice = _t(child, "voice") or voice_first or "1"
                if voice_first and voice != voice_first:
                    cursor += dur
                    continue
                # an invisible rest in the melody's own voice: it is time the melody does not play
                sc.notes.append(ImportedNote(note_index, m_index, cursor, dur, True, note_type=_TYPE_NAMES.get(dur, "")))
                note_index += 1
                _warn(res, "hidden_rest", "The file has a hidden rest (a 'forward' gap); it is shown as a visible rest.")
                cursor += dur
            elif tag == "note":
                voice = _t(child, "voice") or "1"
                voice_first = voice_first or voice
                if child.find("grace") is not None:
                    _warn(res, "grace_notes", "The file has grace notes; they are not supported yet.", block=True)
                    continue
                if child.find("cue") is not None:
                    _warn(res, "cue_notes", "The file has cue notes; they are not supported yet.", block=True)
                    continue
                if voice != voice_first:
                    _warn(res, "multiple_voices", f"Bar {m_index + 1} has a second voice; only single-line melodies are supported.",
                          block=True)
                    continue
                if child.find("chord") is not None:
                    _warn(res, "chords", f"Bar {m_index + 1} has notes sounding together (a chord); only single-line melodies are "
                                         "supported.", block=True)
                    continue
                if child.find("time-modification") is not None:
                    _warn(res, "tuplets", f"Bar {m_index + 1} has a tuplet (e.g. a triplet); tuplets are not supported yet.",
                          block=True)
                dur = Fraction(_int(_t(child, "duration")), divisions)
                if dur <= 0:
                    _warn(res, "zero_duration", f"A note in bar {m_index + 1} has no duration.", block=True)
                    continue
                rest_el = child.find("rest")
                ties = [t.get("type") for t in child.findall("tie")] + [t.get("type") for t in child.findall("notations/tied")]
                n = ImportedNote(note_index, m_index, cursor, dur, rest_el is not None,
                                 tie_start="start" in ties, tie_stop="stop" in ties,
                                 dots=len(child.findall("dot")), note_type=_t(child, "type"))
                if rest_el is None:
                    pitch = child.find("pitch")
                    if pitch is None:
                        _warn(res, "unpitched", f"Bar {m_index + 1} has an unpitched (percussion) note; it is not supported.",
                              block=True)
                        continue
                    step = _t(pitch, "step").upper()
                    if step not in _STEP_PC:
                        _warn(res, "bad_pitch", f"A pitch in bar {m_index + 1} could not be read.", block=True)
                        continue
                    alter_txt = _t(pitch, "alter") or "0"
                    try:
                        alter_f = Fraction(alter_txt)
                    except (ValueError, ZeroDivisionError):
                        alter_f = Fraction(0)
                    if alter_f.denominator != 1 or abs(alter_f) > 2:
                        _warn(res, "microtones", f"Bar {m_index + 1} has a microtonal pitch; it is not supported.", block=True)
                        continue
                    n.step, n.alter, n.octave = step, int(alter_f), _int(_t(pitch, "octave"), 4)
                sc.notes.append(n)
                note_index += 1
                if note_index > MAX_NOTES:
                    raise _Refused("too_long", f"The part has more than {MAX_NOTES} notes.")
                for kind, label in (("notations/articulations", "articulations"), ("notations/ornaments", "ornaments"),
                                    ("notations/slur", "slurs"), ("notations/fermata", "fermatas"), ("lyric", "lyrics"),
                                    ("notations/technical", "technique marks")):
                    if child.find(kind) is not None:
                        counts[label] = counts.get(label, 0) + 1
                cursor += dur
            elif tag == "direction":
                for kind, label in (("direction-type/dynamics", "dynamics"), ("direction-type/words", "text directions"),
                                    ("direction-type/wedge", "hairpins"), ("direction-type/metronome", "metronome marks")):
                    if child.find(kind) is not None:
                        counts[label] = counts.get(label, 0) + 1
            elif tag == "barline":
                if child.find("repeat") is not None or child.find("ending") is not None:
                    counts["repeat signs"] = counts.get("repeat signs", 0) + 1
            span_end = max(span_end, cursor)
        filled = sum((n.duration for n in sc.notes if n.measure == m_index), Fraction(0))
        expected = Fraction(sc.beats * 4, sc.beat_type)
        sc.measures.append(ImportedMeasure(m_index, measure.get("number") or str(m_index + 1), expected, filled,
                                           pickup=bool(m_index == 0 and (measure.get("implicit") == "yes" or filled < expected))))
    if not sc.notes or all(n.rest for n in sc.notes):
        raise _Refused("no_notes", "The first part has no notes to read.")
    _check_bars(res, sc)
    _check_ties(res, sc)
    onsets = {(n.measure, n.beat) for n in sc.notes}
    loose = [h for h in sc.harmonies if (h["measure"], h["beat"]) not in onsets]
    if loose:
        _warn(res, "chord_symbols_between_notes",
              "Chord symbols that fall inside a held note are listed but not drawn on the staff: "
              + ", ".join(f"{h['text']} (bar {h['measure'] + 1})" for h in loose[:8]) + ("..." if len(loose) > 8 else "") + ".")
    if counts:
        listed = ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
        _warn(res, "markings_not_imported", f"Not imported (the notes and rhythm are complete without them): {listed}.")
    res.score = sc
    return res


def _check_bars(res: ImportResult, sc: ImportedScore) -> None:
    last = len(sc.measures) - 1
    for m in sc.measures:
        if m.filled == m.expected:
            continue
        if m.filled > m.expected:
            _warn(res, f"overfull_{m.index}", f"Bar {m.index + 1} holds {_beats(m.filled, sc)} but {sc.meter} gives {_beats(m.expected, sc)}.",
                  block=True)
        elif m.index == 0 and m.pickup:
            continue                                               # a pickup bar
        elif m.index == last and sc.measures[0].pickup:
            _warn(res, "short_last_bar", f"The last bar holds {_beats(m.filled, sc)}, balancing the pickup.")
        else:
            _warn(res, f"underfull_{m.index}", f"Bar {m.index + 1} holds {_beats(m.filled, sc)} but {sc.meter} gives "
                                               f"{_beats(m.expected, sc)}.", block=True)


def _check_ties(res: ImportResult, sc: ImportedScore) -> None:
    notes = [n for n in sc.notes]
    for i, n in enumerate(notes):
        if n.tie_start and not n.rest:
            nxt = next((x for x in notes[i + 1:]), None)
            if nxt is None or nxt.rest or (nxt.step, nxt.alter, nxt.octave) != (n.step, n.alter, n.octave):
                _warn(res, "broken_tie", f"A tie in bar {n.measure + 1} does not connect to the same pitch.", block=True)


def _beats(q: Fraction, sc: ImportedScore) -> str:
    units = q * Fraction(sc.beat_type, 4)
    unit = {1: "whole", 2: "half", 4: "quarter", 8: "eighth", 16: "sixteenth"}.get(sc.beat_type, f"1/{sc.beat_type}")
    num = f"{units.numerator}/{units.denominator}" if units.denominator != 1 else str(units.numerator)
    return f"{num} {unit} beat{'s' if units != 1 else ''}"


_KIND_SUFFIX = {"major": "", "minor": "m", "augmented": "+", "diminished": "dim", "dominant": "7", "major-seventh": "maj7",
                "minor-seventh": "m7", "diminished-seventh": "dim7", "augmented-seventh": "+7", "half-diminished": "m7b5",
                "major-minor": "m(maj7)", "major-sixth": "6", "minor-sixth": "m6", "dominant-ninth": "9", "major-ninth": "maj9",
                "minor-ninth": "m9", "dominant-11th": "11", "minor-11th": "m11", "dominant-13th": "13", "suspended-second": "sus2",
                "suspended-fourth": "sus4", "power": "5"}


def _harmony_text(el: ET.Element) -> str:
    step = _t(el, "root/root-step")
    if not step:
        return ""
    alter = _int(_t(el, "root/root-alter"), 0)
    kind_el = el.find("kind")
    kind = (kind_el.text or "").strip() if kind_el is not None and kind_el.text else ""
    suffix = kind_el.get("text") if kind_el is not None and kind_el.get("text") is not None else _KIND_SUFFIX.get(kind, kind)
    bass = _t(el, "bass/bass-step")
    out = step + {-1: "b", 1: "#", -2: "bb", 2: "##"}.get(alter, "") + (suffix or "")
    if bass:
        out += "/" + bass + {-1: "b", 1: "#"}.get(_int(_t(el, "bass/bass-alter"), 0), "")
    return out


# ------------------------------------------------------------------------------------------------------------------ views
def sounding_notes(sc: ImportedScore) -> list[dict[str, Any]]:
    """The melody as heard: tied notes merged into one; rests kept. Written pitch (the file's), with its onset in the piece."""
    starts = {m.index: Fraction(0) for m in sc.measures}
    acc = Fraction(0)
    for m in sc.measures:
        starts[m.index] = acc
        acc += m.filled if m.index == 0 and m.pickup else m.expected
    out: list[dict[str, Any]] = []
    for n in sc.notes:
        onset = starts.get(n.measure, Fraction(0)) + n.beat
        if not n.rest and n.tie_stop and out and not out[-1]["rest"] and out[-1]["midi"] == n.midi and out[-1]["tie_open"]:
            out[-1]["duration"] += n.duration
            out[-1]["tie_open"] = n.tie_start
            continue
        out.append({"name": n.name, "octave": n.octave, "midi": n.midi, "rest": n.rest, "onset": onset, "duration": n.duration,
                    "measure": n.measure, "beat": n.beat, "tie_open": n.tie_start and not n.rest})
    return out


def _abc_pitch(n: ImportedNote, bar_state: dict[tuple[str, int], int], key_alters: dict[str, int]) -> str:
    current = bar_state.get((n.step, n.octave), key_alters[n.step])
    acc = ""
    if n.alter != current:
        acc = {-2: "__", -1: "_", 0: "=", 1: "^", 2: "^^"}[n.alter]
        bar_state[(n.step, n.octave)] = n.alter
    letter = n.step if n.octave <= 4 else n.step.lower()
    marks = "," * max(0, 4 - n.octave) if n.octave <= 4 else "'" * (n.octave - 5)
    return acc + letter + marks


def _abc_len(q: Fraction) -> str:
    units = q * 4                               # L:1/16
    if units == 1:
        return ""
    if units.denominator == 1:
        return str(units.numerator)
    return f"{units.numerator}/{units.denominator}"


def to_abc(sc: ImportedScore, *, title: str = "", bars_per_line: int = 4, bpm: int | None = None) -> str:
    """The melody exactly as read, as ABC (L:1/16): the file's key and time signatures, spellings, rests, ties and chord symbols.
    ``bpm``: the working tempo marking (Q:1/4=bpm, as AMI's other notation), when the melody is an AMI exercise."""
    abc_key = sc.key_label
    clef = {"treble": "treble", "bass": "bass", "alto": "alto", "tenor": "tenor"}.get(sc.clef, "treble")
    header = [f"X:1", f"T:{title or sc.title or 'Imported melody'}", f"M:{sc.meter}", "L:1/16"] \
        + ([f"Q:1/4={int(bpm)}"] if bpm else []) + [f"K:{abc_key} clef={clef}"]
    key_alters = key_signature_alters(sc.key_fifths)
    beat_q = Fraction(3, 2) if sc.beat_type == 8 and sc.beats % 3 == 0 and sc.beats > 3 else Fraction(4, sc.beat_type)
    by_bar: dict[int, list[ImportedNote]] = {}
    for n in sc.notes:
        by_bar.setdefault(n.measure, []).append(n)
    chords = {(h["measure"], Fraction(h["beat"])): h["text"] for h in sc.harmonies}
    lines, cur = [], []
    for m in sc.measures:
        bar_state: dict[tuple[str, int], int] = {}
        toks, last_group = [], None
        for n in by_bar.get(m.index, []):
            group = n.beat // beat_q
            sep = " " if last_group is not None and (group != last_group or n.rest or n.duration >= beat_q) else ""
            last_group = group
            ch = chords.get((m.index, n.beat))
            tok = (f'"{ch}"' if ch else "") + ("z" if n.rest else _abc_pitch(n, bar_state, key_alters)) + _abc_len(n.duration)
            if n.tie_start and not n.rest:
                tok += "-"
            toks.append(sep + tok)
        cur.append("".join(toks).strip() or f"z{_abc_len(m.expected)}")
        if len(cur) == bars_per_line:
            lines.append(" | ".join(cur) + " |")
            cur = []
    if cur:
        lines.append(" | ".join(cur) + " |")
    if lines:
        lines[-1] = lines[-1][:-1] + "|]"
    return "\n".join(header + lines)


def transposition_text(sc: ImportedScore) -> str:
    shift = sc.sounding_shift
    if not shift:
        return "Written at concert pitch (no transposition in the file)."
    names = {1: "a minor 2nd", 2: "a major 2nd", 3: "a minor 3rd", 4: "a major 3rd", 5: "a perfect 4th", 6: "a tritone",
             7: "a perfect 5th", 8: "a minor 6th", 9: "a major 6th", 10: "a minor 7th", 11: "a major 7th", 12: "an octave"}
    a = abs(shift)
    octaves, rem = divmod(a, 12)
    if rem == 0:
        what = f"{octaves} octave{'s' if octaves > 1 else ''}"
    else:
        what = names[rem] + (f" plus {octaves} octave{'s' if octaves > 1 else ''}" if octaves else "")
    return f"Written for a transposing instrument: it sounds {what} {'lower' if shift < 0 else 'higher'} than written."
