"""Music AMI voice input: speak a question, get editable text in the AMI question box.

The browser's own speech recognition (``SpeechRecognition`` / ``webkitSpeechRecognition``) runs inside a small component
frame and returns TEXT only. Nothing here records, keeps or uploads audio; the browser's recognizer may send audio to its
own speech service (Chrome: Google, Edge: Microsoft, Safari: Apple) - approved by the musician 2026-12-02, no paid API.

Rules this module keeps:
- The transcript goes into the EXISTING keyed question box and is never submitted; the musician edits it and presses the
  normal "Ask the Music Coach" button, so a spoken question passes every check a typed one does.
- Typed text is never replaced: speech is appended after it, and "Undo voice text" puts the box back exactly as it was
  (offered only while the box still holds what voice wrote).
- Each transcript has a unique id and is applied once, however many reruns follow; a transcript meant for a box that has
  since been replaced (the question was sent) is dropped.
- Musical words are tidied conservatively (e.g. "B flat" -> "Bb", "two five one" -> "ii-V-I", "record a me" -> "Recorda
  Me") and every change is shown, so nothing is rewritten silently.
"""

from __future__ import annotations

import functools
import os
import re
from pathlib import Path
from typing import Any, Iterable

APPLIED_KEY = "_ami_voice_applied_ids"
_NOTICE_PREFIX = "_ami_voice_notice_"
_MAX_IDS = 64
_COMPONENT = None


def voice_enabled() -> bool:
    """On unless switched off (``MUSIC_AMI_VOICE=0``) - a kill switch, not a default-off flag."""
    return str(os.environ.get("MUSIC_AMI_VOICE", "1")).strip().lower() not in {"0", "false", "off", "no"}


# --------------------------------------------------------------------------------------------- musical words
_LETTER_CONTEXT = (
    r"(?=\s*(?:$|[.,;:?!)]|major\b|minor\b|maj\b|min\b|m7\b|7\b|seven\w*\b|key\b|chord\b|scale\b|blues\b|dorian\b|mixolydian\b|"
    r"lydian\b|phrygian\b|locrian\b|aeolian\b|ionian\b|diminished\b|augmented\b|sus\w*\b|triad\b|arpeggio\w*\b|pentatonic\b|"
    r"bebop\b|to\b|and\b|or\b|in\b|on\b|instead\b|clarinet\b|trumpet\b|tenor\b|alto\b|horn\b))"
)
_EXT_WORD = {"five": "5", "nine": "9", "eleven": "11", "thirteen": "13"}
_ACC = {"flat": "b", "sharp": "#"}
_PROGRESSIONS = {
    (2, 5, 1): "ii-V-I",
    (1, 6, 2, 5): "I-vi-ii-V",
    (3, 6, 2, 5): "iii-vi-ii-V",
    (1, 4, 5): "I-IV-V",
    (1, 5, 6, 4): "I-V-vi-IV",
}
_NUMWORD = {"one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4, "five": 5, "six": 6}


def _progressions(text: str) -> tuple[str, list[tuple[str, str]]]:
    changes: list[tuple[str, str]] = []
    word = r"(?:one|two|three|four|five|six|[1-6])"
    # three or four degrees in a row, spoken as words or digits ("two five one", "2 5 1", "2-5-1"), or run together ("251")
    pat = re.compile(rf"(?<![\w-])((?:{word})(?:[\s-]+(?:{word})){{2,3}}|[1-6]{{3,4}})(?![\w-])", re.I)
    guard = re.compile(r"(?:bar|bars|measure|measures|bpm|tempo|at|of|page|track|number|minute|minutes|second|seconds)\s*$", re.I)

    def sub(m: re.Match) -> str:
        raw = m.group(1)
        if guard.search(text[: m.start()]):
            return raw
        parts = list(raw) if raw.isdigit() else re.split(r"[\s-]+", raw)
        degrees = tuple(int(p) if p.isdigit() else _NUMWORD[p.lower()] for p in parts)
        name = _PROGRESSIONS.get(degrees)
        if not name:
            return raw
        changes.append((raw, name))
        return name

    return pat.sub(sub, text), changes


def _accidentals(text: str) -> tuple[str, list[tuple[str, str]]]:
    changes: list[tuple[str, str]] = []

    def ext(m: re.Match) -> str:                     # "C7 flat nine" -> "C7b9", "seven sharp eleven" -> "7#11"
        new = f"{m.group(1)}{_ACC[m.group(2).lower()]}{_EXT_WORD.get(m.group(3).lower(), m.group(3))}"
        changes.append((m.group(0), new))
        return new

    text = re.sub(r"(?<=\w)(7|9|13|m7|maj7)\s+(flat|sharp)\s+(5|9|11|13|five|nine|eleven|thirteen)\b", ext, text, flags=re.I)

    def note(m: re.Match) -> str:                    # "B flat" / "b-flat" -> "Bb", "F sharp" -> "F#"
        letter = m.group(1)
        if letter.islower() and not re.match(_LETTER_CONTEXT, text[m.end():]):
            return m.group(0)                         # "play a flat note" stays as it is
        new = letter.upper() + _ACC[m.group(2).lower()]
        changes.append((m.group(0), new))
        return new

    out, last = [], 0
    for m in re.finditer(r"\b([A-Ga-g])[\s-]?(flat|sharp)\b", text, flags=re.I):
        out.append(text[last:m.start()])
        out.append(note(m))
        last = m.end()
    out.append(text[last:])
    return "".join(out), changes


def _chords(text: str) -> tuple[str, list[tuple[str, str]]]:
    changes: list[tuple[str, str]] = []
    root = r"\b([A-G][b#]?)"
    rules = [
        (rf"{root}\s+(?:minor|min)\s+(?:seven(?:th)?|7(?:th)?)\s+flat\s+(?:five|5)\b", r"\1m7b5"),
        (rf"{root}\s+half[\s-]diminished(?:\s+(?:seven(?:th)?|7(?:th)?))?\b", r"\1m7b5"),
        # "diminished seventh" is deliberately NOT rewritten to "dim7": AMI answers "C diminished seventh arpeggio" with an
        # honest refusal but misreads "Cdim7 arpeggio" (probe 2026-12-02), so the rewrite would make an answer worse.
        (rf"{root}\s+(?:major|maj)\s+(?:seven(?:th)?|7(?:th)?)\b", r"\1maj7"),
        (rf"{root}\s+(?:minor|min)\s+(?:seven(?:th)?|7(?:th)?)\b", r"\1m7"),
        (rf"{root}\s+(?:dominant\s+)?(?:seven(?:th)?|7(?:th)?)(?!\s*(?:bars?|measures?|times|notes|beats))\b", r"\g<1>7"),
    ]
    for pat, rep in rules:
        def sub(m: re.Match, rep=rep) -> str:
            new = m.expand(rep)
            changes.append((m.group(0), new))
            return new

        text = re.sub(pat, sub, text)
    return text, changes


def _squash(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


@functools.lru_cache(maxsize=4)
def _title_index(titles: tuple[str, ...]) -> dict[str, str]:
    idx: dict[str, str] = {}
    for t in titles:
        t = str(t or "").strip()
        k = _squash(t)
        if len(k) >= 6 and len(t.split()) >= 1:
            idx.setdefault(k, t)
    return idx


def _song_titles(text: str, titles: Iterable[str]) -> tuple[str, list[tuple[str, str]]]:
    """Fix how a song title was SPLIT or punctuated ("record a me" -> "Recorda Me", "dont know why" -> "Don't Know Why").
    Only spacing/punctuation is corrected; a title heard correctly is left exactly as heard (AMI matches case-insensitively)."""
    idx = _title_index(tuple(sorted({str(t) for t in titles if t})))
    if not idx:
        return text, []
    changes: list[tuple[str, str]] = []
    spans = [(m.start(), m.end()) for m in re.finditer(r"[\w'’]+", text)]
    out, i, last = [], 0, 0
    while i < len(spans):
        hit = None
        for n in range(min(8, len(spans) - i), 1, -1):              # longest window first, two words or more
            a, b = spans[i][0], spans[i + n - 1][1]
            title = idx.get(_squash(text[a:b]))
            if title and re.sub(r"\s+", " ", text[a:b]).lower() != title.lower():
                hit = (n, a, b, title)
                break
        if hit:
            n, a, b, title = hit
            out.append(text[last:a])
            out.append(title)
            changes.append((text[a:b], title))
            last = b
            i += n
        else:
            i += 1
    out.append(text[last:])
    return "".join(out), changes


def normalize(heard: str, titles: Iterable[str] = ()) -> tuple[str, list[tuple[str, str]]]:
    """(text to put in the box, [(heard, written), ...]) - every rewrite is listed so it can be shown."""
    text = re.sub(r"\s+", " ", str(heard or "")).strip()
    changes: list[tuple[str, str]] = []
    for step in (lambda t: _song_titles(t, titles), _accidentals, _chords, _progressions):
        text, c = step(text)
        changes.extend(c)
    return text, changes


def merge(existing: str, spoken: str) -> str:
    """Typed text stays first and untouched; speech is added after it."""
    spoken = str(spoken or "").strip()
    if not spoken:
        return str(existing or "")
    base = str(existing or "").rstrip()
    if not base:
        return spoken[:1].upper() + spoken[1:]
    return f"{base} {spoken}"


# --------------------------------------------------------------------------------------------- titles
def catalog_titles() -> tuple[str, ...]:
    try:
        from song_catalog.catalog import load_song_catalog

        cat = load_song_catalog()
    except Exception:
        return ()
    found: set[str] = set()

    def walk(x: Any, depth: int = 0) -> None:
        if depth > 4:
            return
        if isinstance(x, dict):
            t = x.get("title")
            if isinstance(t, str) and t.strip():
                found.add(t.strip())
            for v in x.values():
                if isinstance(v, (dict, list, tuple)):
                    walk(v, depth + 1)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v, depth + 1)

    walk(cat)
    return tuple(sorted(found))


# --------------------------------------------------------------------------------------------- Streamlit
def _component():
    global _COMPONENT
    if _COMPONENT is None:
        import streamlit.components.v1 as components

        _COMPONENT = components.declare_component(
            "ami_voice_input", path=str(Path(__file__).resolve().parent / "ami_voice_input_component"))
    return _COMPONENT


def notice_key(surface: str) -> str:
    return f"{_NOTICE_PREFIX}{surface}"


def apply_transcript(ss: Any, value: Any, *, question_key: str, surface: str, titles: Iterable[str] = ()) -> bool:
    """Put one transcript into the question box - once. Returns True when the box changed."""
    if not isinstance(value, dict):
        return False
    tid = str(value.get("id") or "")
    heard = str(value.get("text") or "").strip()
    applied = list(ss.get(APPLIED_KEY) or [])
    if not tid or not heard or tid in applied:
        return False
    applied = (applied + [tid])[-_MAX_IDS:]
    ss[APPLIED_KEY] = applied
    if str(value.get("context") or "") != question_key:          # heard for a box that was replaced (question sent)
        return False
    written, changes = normalize(heard, titles)
    before = str(ss.get(question_key) or "")
    after = merge(before, written)
    ss[question_key] = after
    ss[notice_key(surface)] = {"id": tid, "question_key": question_key, "before": before, "after": after,
                               "heard": heard, "written": written, "changes": changes}
    return True


def _on_transcript(ss: Any, component_key: str, question_key: str, surface: str, song_title: str) -> None:
    titles = tuple(catalog_titles()) + ((song_title,) if song_title else ())
    apply_transcript(ss, ss.get(component_key), question_key=question_key, surface=surface, titles=titles)


def undo_label() -> str:
    """The app's own undo arrow (the Composition / progression-lab "↩️ Undo ..." buttons) - not exercise Undo/Redo."""
    try:
        from music_feature_icons import FEATURE_ICONS

        icon = FEATURE_ICONS.get("action_undo") or "↩️"
    except Exception:
        icon = "↩️"
    return f"{icon} Undo voice text"


def _undo(ss: Any, surface: str) -> None:
    n = ss.get(notice_key(surface))
    if isinstance(n, dict) and ss.get(n.get("question_key")) == n.get("after"):
        ss[n["question_key"]] = n.get("before", "")
    ss[notice_key(surface)] = None


def render_voice_input(container: Any, ss: Any, *, question_key: str, surface: str, page_suffix: str,
                       song_title: str = "") -> None:
    """The microphone control and, after speech, what was written (with Undo). Call it just above the question box.
    Any failure leaves typing exactly as it was."""
    if not voice_enabled():
        return
    if not song_title:
        try:
            from global_active_song_state import get_active_song

            song_title = str(get_active_song(ss).get("title") or "")
        except Exception:
            song_title = ""
    component_key = f"ami_voice_{surface}_{page_suffix}"
    try:
        holder = container.container()          # ``st`` itself is not a context manager; a container is, on page and sidebar
        with holder:
            # Components take no callback ``args=`` (that name would be sent to the browser as data): bind them here.
            _component()(context=question_key, tone="dark" if surface == "sidebar" else "light", key=component_key, default=None,
                         on_change=functools.partial(_on_transcript, ss, component_key, question_key, surface,
                                                     str(song_title or "")))
    except Exception as exc:
        ss["_ami_voice_render_error"] = f"{type(exc).__name__}: {exc}"[:300]   # diagnosable, never on the musician's page
        return
    container = holder
    n = ss.get(notice_key(surface))
    if not (isinstance(n, dict) and n.get("question_key") == question_key and ss.get(question_key) == n.get("after")):
        return
    # The question itself is shown ONCE - in the editable box (musician's acceptance test 2026-12-02: a "Heard: ..." copy
    # above the box was a confusing duplicate). The spelling tidy-ups are already in that text; only Undo is offered here.
    container.button(undo_label(), key=f"ami_voice_undo_{surface}_{page_suffix}", on_click=_undo, args=(ss, surface),
                     help="Put the question box back exactly as it was before the last spoken words were added.")
