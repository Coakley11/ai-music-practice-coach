"""Drive the real app script (streamlit AppTest) through song / editor switches and record what each surface uses.

Synthetic songs only. Every step records, after the run settles:
  active   - the app's active song (pick, title, key, identity, epoch, practice key, tempo, groove)
  chart    - the chart bundle the pages render and play from (title, Original Key, chords)
  editor   - the draft on the Custom page, and the composition open in the Studio
  page     - which song's harmony is really on the page (found in the rendered text, in any key)
  features - what Song-Aware Coaching and Practice Melody receive, and the Key Cycling sequence
  audio    - the arguments that reach ``backing_audio.generate_backing_track``
  library  - a content hash per stored song (session), and what is on disk
Nothing in the product is changed: recorders wrap module functions from outside.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import html
import io
import json
import logging
import os
import re
import sys
import traceback
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "streamlit_music_practice_app.py")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

NOTES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6,
         "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11, "B#": 0}


def _entries(chords: list) -> list[dict]:
    return [{"chord": c[0], "bars": c[1]} if isinstance(c, tuple) else {"chord": c, "bars": 1} for c in chords]


def custom_song(song_id: str, name: str, key: str, bpm: int, style: str, sections: dict[str, list]) -> dict:
    full = {n: [] for n in ("Intro", "Verse", "Pre-Chorus", "Chorus", "Bridge", "Solo", "Outro")}
    full.update({k: _entries(v) for k, v in sections.items()})
    return {
        "id": song_id, "name": name, "artist": "", "original_key_center": key, "original_sections": full,
        "time_signature": "4/4", "bpm": bpm, "groove_style": "Auto", "loops": 2, "progression_style": style,
        "user_locked_home_key": True, "section_labels": {}, "demo_chart_id": None, "lyrics_by_section": {},
        "created_at": 1765000000.0, "updated_at": 1765000000.0,
    }


def composition(doc_id: str, title: str, key: str, bpm: int, style: str, chords: list[str], groove: str = "Ballad") -> dict:
    """Style Pop with Groove Ballad by default: the two settings differ on purpose (it must play Ballad)."""
    from composition_document import new_composition_document

    doc = new_composition_document(title=title)
    doc["id"] = doc_id
    doc["global"].update({"original_key_center": key, "original_key_label": key + ("" if key.endswith("m") else " major"),
                          "bpm": bpm, "progression_style": style, "groove_style": groove})
    for i, sid in enumerate(doc["form"]["section_order"]):
        doc["form"]["sections"][sid]["chords"] = [
            {"chord": c, "bars": 1, "beats": 4} for c in (chords if i == 0 else chords[::-1])]
    return doc


# The owner's three shapes (fictional names and ids) plus the matrix songs.
# Catalog songs are named by their display label and resolved by the app's own resolver: a pick key is never built here.
# AJ / AL share the title "All of Me": a song is its title AND artist.
CATALOG = {
    "A": {"label": "Blue Bossa \u2014 Kenny Dorham", "title": "Blue Bossa", "artist": "Kenny Dorham", "key": "Cm", "bpm": 135, "groove": "Bossa nova"},
    "AJ": {"label": "All of Me \u2014 Jazz Standard", "title": "All of Me", "artist": "Jazz Standard", "key": "C", "bpm": 0, "groove": ""},
    "AL": {"label": "All of Me \u2014 John Legend", "title": "All of Me", "artist": "John Legend", "key": "Ab", "bpm": 0, "groove": ""},
}
_PICKER: dict[str, Any] = {}


def catalog_pick(token: str) -> str:
    from song_catalog.catalog import resolve_pick_key

    if not _PICKER:
        from song_catalog import load_song_catalog

        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            _PICKER.update(load_song_catalog()[1])
    pick = resolve_pick_key(CATALOG[token]["label"], song_picker_catalog=_PICKER)
    if not pick:
        raise Harness(f"catalog song {CATALOG[token]['label']} not resolved")
    return pick


SONGS = {
    "B": custom_song("custom_bravo", "Song Bravo", "Eb", 135, "Jazz",
                     {"Verse": ["Ebmaj7", "Cm7", "Fm7", "Bb7", "Gm7", "C7b9"]}),
    "C": custom_song("custom_charlie", "Song Charlie", "G", 90, "Blues", {"Verse": ["G", "Bm", "C", "D", "Em", "A7"]}),
    "BL": custom_song("custom_mblues", "Minor Loop", "Fm", 100, "Blues", {"Verse": [
        "Fm", "Fm6", ("Db7:3|G7:1", 1), "C7", "Fm", "Bbm7", "Bbm6", "Fm7", "C7#9", "Fm"]}),
    "TF": custom_song("custom_cadence", "Cadence Study", "C", 120, "Jazz", {"Verse": ["Dm7", "G7b5", "Cmaj7"]}),
    "TR": custom_song("custom_dpop", "Four Chord Trial", "D", 110, "Pop", {"Verse": ["D", "Bm", "A", "G"]}),
}
COMPOSITION_D = ("comp-delta", "Song Delta", "A", 70, "Pop", ["A", "F#m", "Dmaj7", "E7sus4", "C#m", "Bm9"])


def flat(sections: Any) -> list[str]:
    out: list[str] = []
    if isinstance(sections, dict):
        for v in sections.values():
            for e in v or []:
                c = e.get("chord") if isinstance(e, dict) else e
                if c:
                    out.extend(str(c).replace("|", " ").split())
    return [re.sub(r":[0-9.]+[a-z]*$", "", c) for c in out]


def spec(token: str) -> dict[str, Any]:
    if token in CATALOG:
        return {**CATALOG[token], "token": token, "kind": "catalog", "pick": catalog_pick(token), "chords": None}
    if token == "D":
        return {"token": "D", "kind": "composition", "pick": "composition::" + COMPOSITION_D[0], "title": COMPOSITION_D[1],
                "key": COMPOSITION_D[2], "chords": COMPOSITION_D[5], "bpm": COMPOSITION_D[3], "groove": "Ballad"}
    s = SONGS[token]
    return {"token": token, "kind": "custom", "pick": "custom::" + s["id"], "title": s["name"],
            "key": s["original_key_center"], "chords": flat(s["original_sections"]), "bpm": s["bpm"], "name": s["name"],
            "groove": {"B": "Jazz swing", "C": "Blues groove"}.get(token, "")}


# --- harmony fingerprints ---------------------------------------------------------------------------------------------
_CH = re.compile(r"(?<![A-Za-z0-9#])([A-G](?:#|b)?)((?:maj|min|dim|aug|sus|add|m|M|[0-9]|#|b|\+|-)*)(?:/[A-G][#b]?)?(?![A-Za-z])")


def _tok(chord: str) -> tuple[int, str] | None:
    m = _CH.match(str(chord).replace("\u266d", "b").replace("\u266f", "#").strip())
    return (NOTES[m.group(1)], m.group(2)) if m and m.group(1) in NOTES else None


def who(chords: list[str]) -> list[str]:
    """Seeded songs whose harmony (first chords in a row) is in this list; ``BL+7`` = that song 7 semitones up."""
    def runs(cs: list[str]) -> list[tuple[int, str]]:
        toks = [t for t in (_tok(c) for c in cs) if t]
        return [t for i, t in enumerate(toks) if i == 0 or t != toks[i - 1]]  # a held or pushed chord counts once
    seq = runs(chords)
    found: list[str] = []
    for token in ("B", "C", "BL", "TF", "TR", "D"):
        want = runs(spec(token)["chords"])[:4]
        n = len(want)
        for i in range(0, len(seq) - n + 1):
            win = seq[i:i + n]
            if [q for _, q in win] == [q for _, q in want]:
                d = (win[0][0] - want[0][0]) % 12
                if all((w[0] - x[0]) % 12 == d for w, x in zip(win, want)):
                    tag = f"{token}{'+' + str(d) if d else ''}"
                    if tag not in found:
                        found.append(tag)
    return found


def _strip(markup: str) -> str:
    t = re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", markup, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\u266d", "b").replace("\u266f", "#")


def song_hash(rec: dict) -> str:
    core = {"id": rec.get("id"), "name": rec.get("name"), "key": rec.get("original_key_center"), "bpm": rec.get("bpm"),
            "style": rec.get("progression_style"), "groove": rec.get("groove_style"),
            "chords": [[n, [(e.get("chord"), e.get("bars")) for e in v]]
                       for n, v in sorted((rec.get("original_sections") or {}).items()) if v]}
    return hashlib.sha1(json.dumps(core, sort_keys=True).encode()).hexdigest()[:8]


def doc_hash(doc: dict) -> str:
    core = {"t": doc.get("title"),
            "g": {k: (doc.get("global") or {}).get(k) for k in ("original_key_center", "bpm", "progression_style")},
            "c": [[e.get("chord") for e in (s.get("chords") or [])]
                  for s in ((doc.get("form") or {}).get("sections") or {}).values()]}
    return hashlib.sha1(json.dumps(core, sort_keys=True).encode()).hexdigest()[:8]


def describe(rec: dict) -> str:
    return (f"{rec.get('id')}|{rec.get('name')}|{rec.get('original_key_center')}|{rec.get('bpm')}|{rec.get('progression_style')}|"
            f"{' '.join(flat(rec.get('original_sections')))}")


# --- recorders --------------------------------------------------------------------------------------------------------
REC: dict[str, list] = {"audio": [], "chart": [], "coach": [], "melody": []}
TRACE: list[dict] = []
_WATCH: set[str] = set()
_INSTALLED = False


def _swap(mod: Any, name: str, make: Any) -> None:
    orig = getattr(mod, name)
    new = make(orig)
    for m in list(sys.modules.values()):
        try:
            if getattr(m, "__dict__", {}).get(name) is orig:
                setattr(m, name, new)
        except Exception:
            pass


RENDERS: dict[str, dict] = {}   # sha1 of a stand-in take -> what was rendered into it (a Play that reuses a take is measured by it)


def _wav(tag: int = 0) -> bytes:
    import wave

    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * (8000 + tag))
    return b.getvalue()


def _brief(v: Any) -> Any:
    if isinstance(v, dict):
        if "original_sections" in v:
            return f"<{v.get('id')}|{v.get('name')}|{v.get('original_key_center')}|{' '.join(flat(v.get('original_sections'))[:4])}>"
        if "pick_key" in v:
            return {k: v.get(k) for k in ("pick_key", "title", "key")}
        if v and all(isinstance(x, str) and len(x) < 9 for x in v.values()):
            return str({str(k)[-24:]: x for k, x in v.items()})
        return "{..%d}" % len(v)
    return v if isinstance(v, (str, int, float, bool, type(None))) else str(type(v))


def _frames(limit: int = 9) -> list[str]:
    out = []
    for f in reversed(traceback.extract_stack()[:-2]):
        fn = f.filename.replace("\\", "/")
        if "/site-packages/" in fn or fn.endswith("custom_identity_harness.py") or "/lib/" in fn.lower():
            continue
        out.append(f"{Path(fn).name}:{f.lineno} {f.name}")
        if len(out) >= limit:
            break
    return out


def _chord_of(event: Any) -> str:
    if isinstance(event, dict):
        return str(event.get("chord") or event.get("symbol") or "")
    if isinstance(event, (list, tuple)) and event:
        return next((str(x) for x in event if isinstance(x, str) and _tok(x)), str(event[0]))
    return str(getattr(event, "chord", event))


def install_recorders() -> None:
    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True
    import backing_audio
    import practice_melody_source
    import song_coach_context
    import studio_cache

    def rec_audio(orig: Any) -> Any:
        def generate_backing_track(events: Any, *a: Any, **k: Any) -> bytes:
            chords = flat({"x": [_chord_of(e) for e in (events or [])]})
            rec = {"chords": chords[:16], "who": who(chords), "title": k.get("song_title"),
                   "bpm": k.get("bpm"), "style": k.get("style"), "raw": "" if who(chords) else str(events)[:200]}
            REC["audio"].append(rec)
            wav = _wav(len(RENDERS) + 1)
            RENDERS[hashlib.sha1(wav).hexdigest()] = rec
            return wav
        return generate_backing_track

    def rec_cache(orig: Any) -> Any:
        def session_cache_get_or_set(session: Any, name: str, sig: Any, factory: Any, *a: Any, **k: Any) -> Any:
            r = orig(session, name, sig, factory, *a, **k)
            if name == "chart_bundle" and isinstance(r, dict):
                lv = flat(r.get("level_source_sections"))
                REC["chart"].append({"title": r.get("song"), "key": r.get("original_key"), "source": r.get("source"),
                                     "chords": lv[:8], "who": who(lv), "shown": flat(r.get("sections"))[:8],
                                     "bpm": r.get("default_bpm"), "groove": r.get("default_groove")})
            return r
        return session_cache_get_or_set

    def rec_coach(orig: Any) -> Any:
        def song_coach_context_from_session(*a: Any, **k: Any) -> Any:
            r = orig(*a, **k)
            d = r.to_dict() if hasattr(r, "to_dict") else {}
            lists = [v for v in d.values() if isinstance(v, (list, tuple))]
            secs = r.section_map() if hasattr(r, "section_map") else {}
            REC["coach"].append({**{x: y for x, y in d.items() if isinstance(y, (str, int, bool))},
                                 "chords": flat(secs)[:8], "who": who(flat(secs)), "n_lists": len(lists)})
            return r
        return song_coach_context_from_session

    def rec_mel(orig: Any) -> Any:
        def creative_melody_source(*a: Any, **k: Any) -> Any:
            r = orig(*a, **k)
            if r is not None:
                REC["melody"].append({"fn": "creative_melody_source", "title": r.title, "key": r.concert_key,
                                      "who": who(flat(r.sections)), "chords": flat(r.sections)[:8]})
            return r
        return creative_melody_source

    _swap(backing_audio, "generate_backing_track", rec_audio)
    _swap(studio_cache, "session_cache_get_or_set", rec_cache)
    _swap(song_coach_context, "song_coach_context_from_session", rec_coach)
    _swap(practice_melody_source, "creative_melody_source", rec_mel)
    try:
        import practice_melody_session as pms

        def rec_resolve(orig: Any) -> Any:
            def resolve_practice_melody(session_state: Any, *a: Any, **k: Any) -> Any:
                secs = flat(dict(k.get("sections") or {}))
                REC["melody"].append({"fn": "resolve_practice_melody", "title": k.get("song_title"), "key": k.get("key_center"),
                                      "identity": k.get("song_identity"), "gen_id": k.get("song_id_for_generation"),
                                      "bpm": k.get("tempo_bpm"), "style": k.get("style"), "who": who(secs), "chords": secs[:8]})
                return orig(session_state, *a, **k)
            return resolve_practice_melody
        _swap(pms, "resolve_practice_melody", rec_resolve)
    except Exception:
        pass
    import streamlit.runtime.state.session_state_proxy as ssp

    cls = ssp.SessionStateProxy
    set0, del0 = cls.__setitem__, cls.__delitem__

    def _set(self: Any, key: Any, value: Any) -> None:
        if str(key) in _WATCH:
            try:
                old = _brief(self[key]) if key in self else "<absent>"
            except Exception:
                old = "?"
            new = _brief(value)
            if old != new:
                TRACE.append({"key": str(key), "old": old, "new": new, "at": _frames()})
        return set0(self, key, value)

    def _del(self: Any, key: Any) -> None:
        if str(key) in _WATCH and key in self:
            TRACE.append({"key": str(key), "old": _brief(self[key]), "new": "<deleted>", "at": _frames()})
        return del0(self, key)

    cls.__setitem__, cls.__delitem__ = _set, _del  # type: ignore[method-assign]


WATCH_KEYS = ("cpl_active_progression", "selected_song", "active_catalog_pick_key", "_active_song_identity", "display_key",
              "concert_key", "practice_key_by_source", "original_key", "active_music_source", "explicit_music_source_choice", "song",
              "_last_custom_song_state", "cpl_saved_progressions", "_active_song_activation_identity",
              "_active_song_activation_epoch", "composer_active_document", "backing_track_bpm", "bpm",
              "backing_groove_style", "cpl_original_key", "cpl_title_input", "cpl_style_early", "cpl_progression_style",
              "_cpl_reseed_widgets_from_active", "_cpl_widget_owner_id")


class Harness(AssertionError):
    """The harness could not do or measure something (never a pass, never an app finding)."""


class Driver:
    """One browser session of the app (``refresh`` = the same user opening it again on the same data folder)."""

    def __init__(self, data_dir: str, *, seed: bool = True, trace: bool = False,
                 songs: tuple[str, ...] = ("B", "C", "BL", "TF", "TR")) -> None:
        os.environ["MUSIC_APP_DATA_DIR"] = data_dir
        self.data_dir = data_dir
        self.trace = trace
        logging.disable(logging.CRITICAL)
        install_recorders()
        self.rows: list[dict] = []
        self.active = ""  # expected active song (token) by the owner's model
        self.editor = ""  # expected Custom editor song
        self.blocked = ""  # a song the Songs page would not let the user pick
        self._n = 0
        self._open(seed, songs)

    # -- plumbing
    def _open(self, seed: bool, songs: tuple[str, ...] = ()) -> None:
        from streamlit.testing.v1 import AppTest

        self.at = AppTest.from_file(APP, default_timeout=900)
        if seed:
            self.at.session_state["cpl_saved_progressions"] = {SONGS[t]["name"]: copy.deepcopy(SONGS[t]) for t in songs}
            # The Studio already holds another composition (Song Echo); Song Delta is opened from the library.
            other = composition("comp-echo", "Song Echo", "Bb", 95, "Pop", ["Bb", "Eb6", "F9", "Gm9"])
            self.at.session_state["composer_saved_compositions"] = {COMPOSITION_D[0]: composition(*COMPOSITION_D), "comp-echo": other}
            self.at.session_state["composer_active_document"] = copy.deepcopy(other)
            self.at.session_state["composer_library_initialized"] = True
            self.at.session_state["studio_page"] = "picker"
            self.at.session_state["practice_melody_panel_open"] = True
        self.act(lambda: self.at.run())

    def act(self, fn: Any) -> None:
        """One user action = one script run (plus the reruns the app asks for); recorders show only that run."""
        for v in REC.values():
            v.clear()
        sink = io.StringIO()
        _WATCH.clear()
        if self.trace:
            _WATCH.update(WATCH_KEYS)
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                fn()
        finally:
            _WATCH.clear()
        if self.at.exception:
            raise Harness("app raised: " + "; ".join(str(e.value)[:300] for e in self.at.exception))

    def ss(self, key: str, default: Any = None) -> Any:
        s = self.at.session_state
        return s[key] if key in s else default

    def widget(self, kind: str, pred: Any) -> Any:
        return next((w for w in getattr(self.at, kind) if pred(w)), None)

    def click(self, pred: Any, what: str) -> None:
        b = self.widget("button", pred)
        if b is None:
            raise Harness(f"no button for {what} on page {self.ss('studio_page')!r}; have "
                          + ", ".join(f"{x.key}" for x in self.at.button)[:1500])
        self.act(lambda: b.click().run())

    # -- user actions
    def nav(self, page: str) -> None:
        if self.ss("studio_page") != page:
            self.click(lambda b: str(b.key) == f"studio_quick_nav_btn_{page}", f"nav {page}")
        if self.ss("studio_page") != page:
            raise Harness(f"asked for page {page}, on {self.ss('studio_page')}")

    def radio(self, word: str) -> None:
        r = self.widget("radio", lambda r: str(r.key) == "song_picker_active_source")
        if r is None:
            raise Harness("no music source radio")
        opt = next(o for o in r.options if word.lower() in o.lower())
        bare = re.sub(r"^\W+", "", opt)
        if bare not in str(r.value) and str(r.value) not in opt:
            self.act(lambda: r.set_value(opt).run())

    def songs_pick(self, token: str) -> None:
        sp = spec(token)
        self.nav("picker")
        self.blocked = ""
        if sp["kind"] == "catalog":
            self.radio("catalog")
            s = self.widget("selectbox", lambda s: str(s.key) == "matching_song_dropdown")
            if s is None:
                raise Harness("no catalog dropdown")
            if str(s.value) != sp["pick"]:
                self.act(lambda: s.set_value(sp["pick"]).run())
        elif sp["kind"] == "custom":
            self.radio("custom")

            def row(b: Any) -> bool:
                return str(b.key).startswith("custom_lib_pick_") and b.label.startswith(sp["title"])
            if self.widget("button", row) is None:
                # The row of the song the page believes active is plain text, not a button.
                if not any(sp["title"] in c.value for c in self.at.caption):
                    raise Harness(f"{sp['title']} not listed; have " + ", ".join(b.label for b in self.at.button)[:600])
                self.blocked = token
            else:
                self.click(row, sp["title"])
        else:
            self.radio("composition")

            def crow(b: Any) -> bool:
                return sp["title"] in b.label
            if self.widget("button", crow) is None:
                if not any(sp["title"] in c.value for c in self.at.caption):
                    raise Harness(f"{sp['title']} not listed; have " + ", ".join(f"{b.key}:{b.label}" for b in self.at.button)[:1500])
            else:
                self.click(crow, sp["title"])
        self.active = token
        # A row that is already active is text, not a button: nothing is clicked, so the editor keeps the song it holds.
        if sp["kind"] == "custom" and not self.blocked:
            self.editor = token

    def load(self, token: str) -> None:
        """Custom page -> Load selected (editor only, by the owner's model)."""
        self.nav("custom")
        s = self.widget("selectbox", lambda s: str(s.key) == "cpl_load_pick")
        if s is None:
            raise Harness("no saved-song picker on Custom")
        name = spec(token)["name"]
        if s.value != name:
            self.act(lambda: s.set_value(name).run())
        self.click(lambda b: str(b.key) == "cpl_load_btn", "Load selected")
        self.editor = token

    def set_active(self) -> None:
        self.click(lambda b: str(b.key).startswith("cpl_") and "Set as Active Song" in b.label, "Custom: Set as Active Song")
        self.active = self.editor
        self.blocked = ""  # the active song changed on purpose: the earlier "already active" row is no longer the expectation

    def save(self) -> None:
        self.click(lambda b: str(b.key).startswith("cpl_save_prog"), "Save to library")

    def comp_open(self) -> None:
        self.nav("composer")
        key = f"composer_lib_open_{COMPOSITION_D[0]}"
        b = self.widget("button", lambda b: str(b.key) == key)
        if b is not None and not b.disabled:
            self.click(lambda b: str(b.key) == key, "open composition")
        if str((self.ss("composer_active_document") or {}).get("id")) != COMPOSITION_D[0]:
            raise Harness("composition did not open; buttons " + ", ".join(f"{b.key}:{b.label}" for b in self.at.button)[400:2400])

    def comp_activate(self) -> None:
        self.comp_open()

        def pred(b: Any) -> bool:
            return str(b.key) in ("composer_set_active_song", "composer_review_set_active")
        if self.widget("button", pred) is not None:
            self.click(pred, "composition Set as Active")
        elif self.ss("active_catalog_pick_key") != spec("D")["pick"]:
            raise Harness("no Set as Active Song on the composition page")
        self.active = "D"
        self.blocked = ""

    def practice_key(self, key: str) -> None:
        """The sidebar Practice / Concert Key."""
        s = next((w for w in self.at.selectbox if "Practice / Concert Key" in str(w.label) and not str(w.key).startswith("card_")), None)
        if s is None or key not in [str(o).split(" ")[0] for o in s.options]:
            raise Harness(f"Practice Key {key} not offered: " + (str(list(s.options)) if s is not None else "no control"))
        self.act(lambda: s.set_value(key).run())

    def edit_bpm(self, bpm: int) -> None:
        s = self.widget("slider", lambda s: str(s.key) == "cpl_bpm_builder")
        if s is None:
            raise Harness("no BPM slider in the Custom editor")
        self.act(lambda: s.set_value(bpm).run())

    def refresh(self) -> None:
        self._open(False)

    def play(self) -> None:
        """Backing -> Play (the card's command is injected; everything after it is the app's own code)."""
        import backing_card_commands as bcc

        self.nav("backing")
        orig = bcc.pending_card_command
        self._n += 1
        token = f"play-{self._n}-{id(self)}"

        def pending(session: Any) -> tuple[str, str]:
            return ("play", token) if session.get(bcc.BACKING_CARD_TRANSPORT_CONSUMED_KEY) != token else ("", "")
        bcc.pending_card_command = pending
        try:
            self.act(lambda: self.at.run())
        finally:
            bcc.pending_card_command = orig

    def coach(self) -> None:
        """Songs page -> Song-Aware Coaching."""
        self.nav("picker")
        b = self.widget("button", lambda b: str(b.key).endswith("_song_aware_coaching"))
        if b is None:
            raise Harness("no Song-Aware Coaching button on Songs for this song")
        self.click(lambda b: str(b.key).endswith("_song_aware_coaching"), "Song-Aware Coaching")
        if not REC["coach"]:
            raise Harness("Song-Aware Coaching did not build its context; tab " + str(self.ss("improv_intelligence_tab")))

    def coach_here(self) -> None:
        """The Song-Aware Coaching button of the page the user is on (no other page in between)."""
        self.click(lambda b: "Song-Aware Coaching" in b.label and not b.disabled, "Song-Aware Coaching on this page")
        if not REC["coach"]:
            raise Harness("Song-Aware Coaching did not build its context; tab " + str(self.ss("improv_intelligence_tab")))

    def tempo(self, bpm: int) -> None:
        """Backing's Quick BPM slider: the musician's own tempo for this visit."""
        self.nav("backing")
        s = self.widget("slider", lambda s: s.label == "Quick BPM")
        if s is None:
            raise Harness("no Quick BPM slider on Backing")
        self.act(lambda: s.set_value(bpm).run())

    def mt_take(self) -> None:
        """Multitrack with one recorded layer (synthetic bytes put where the recorder puts a take)."""
        from multitrack_slots import MULTITRACK_SLOTS

        self.nav("multitrack")
        tracks = dict(self.ss("mt_tracks") or {})
        tracks[MULTITRACK_SLOTS[0]] = _wav()
        self.at.session_state["mt_tracks"] = tracks
        self.act(lambda: self.at.run())

    def mt_save(self) -> None:
        self.nav("multitrack")
        self.click(lambda b: str(b.key) in ("mt_history_save_new_btn", "mt_history_save_changes_btn") and not b.disabled, "Save project")
        if not self.mt_projects():
            raise Harness("no stored Multitrack project after Save project: " + self.text()[-600:])

    def mt_new(self) -> None:
        self.nav("multitrack")
        self.click(lambda b: str(b.key) == "mt_new_project_btn", "Start a new project")

    def mt_open(self) -> None:
        self.nav("multitrack")
        keys = [(str(b.key), b.label) for b in self.at.button if not b.disabled]
        key = next((k for k, lab in keys if re.search(r"(load|open)", k + lab, re.I) and re.search(r"mt|multitrack", k)
                    and "studio_quick" not in k and "nav" not in k), None)
        if key is None:
            raise Harness(f"no Open button for a saved project; {keys[10:]}"[:1500])
        self.click(lambda b: str(b.key) == key, "open the saved project " + key)

    def mt_projects(self) -> dict[str, str]:
        """multitrack_id -> content hash + key facts of every stored project (files of the data folder)."""
        out: dict[str, str] = {}

        def walk(o: Any) -> None:
            if isinstance(o, dict):
                mid = str(o.get("multitrack_id") or "")
                if mid and ("tracks" in o or "song" in o):
                    facts = {k: o.get(k) for k in sorted(o) if isinstance(o.get(k), (str, int, float, bool)) and re.search(r"key|bpm|groove|song|title|updated", k)}
                    out[mid] = hashlib.sha1(json.dumps(o, sort_keys=True, default=str).encode()).hexdigest()[:10] + " " + json.dumps(facts, sort_keys=True)
                    return
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        for p in Path(self.data_dir).rglob("*.json"):
            if p.name.startswith("music_user_state"):
                continue
            try:
                walk(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                pass
        return out

    def key_cycling(self) -> None:
        """Backing -> Key Cycling On (the page's own control)."""
        self.nav("backing")
        w = next((w for kind in ("segmented_control", "radio", "toggle", "checkbox", "selectbox") for w in getattr(self.at, kind)
                  if "key_cycle_enabled_ui" in str(w.key)), None)
        if w is not None:
            self.act(lambda: w.set_value(True if not hasattr(w, "options") else "On").run())
        else:
            b = self.widget("button", lambda b: "key_cycle_enabled" in str(b.key) and ("On" in b.label or "on" in str(b.key).lower()))
            if b is None:
                raise Harness("no Key Cycling control; keys " + ", ".join(
                    sorted({str(x.key) for k in ("button", "radio", "toggle", "selectbox", "segmented_control") for x in getattr(self.at, k) if "cycle" in str(x.key)})))
            self.act(lambda: b.click().run())
        if not any(isinstance(v, dict) and v.get("enabled") for v in (self.ss("_backing_key_cycle_sessions") or {}).values()):
            raise Harness(f"Key Cycling did not start: {self.ss('_backing_key_cycle_sessions')}")

    def creative_entry(self, mode: str) -> None:
        """Creative -> Entry & Jam -> Style Jam Mode / Jam Session Generator (the tab controls, as a user)."""
        self.nav("creative")
        # Creative opens on the harmony analyzer; the jam tools are under its Improvisation Intelligence mode.
        for key, want in (("creative_lab_analysis_mode", "Improvisation Intelligence"), ("improv_intelligence_tab", "Entry & Jam"), ("improv_entry_mode", mode)):
            w = next((w for kind in ("segmented_control", "button_group", "radio", "selectbox") for w in getattr(self.at, kind)
                      if str(w.key) == key), None)
            if w is None:
                have = [f"{k.key}:{list(k.options)[:4]}" for kind in ("segmented_control", "radio") for k in getattr(self.at, kind)]
                raise Harness((f"no control for {key}; page {self.ss('studio_page')}; have {have}; buttons "
                               + "|".join(b.label for b in self.at.button)[:500] + "; text " + self.text()[:500]
                               + "; exceptions " + "|".join(str(e.value)[:200] for e in self.at.exception))[:1500])
            if want not in str(w.value):
                self.act(lambda: w.set_value(want).run())

    def generate(self) -> None:
        self.click(lambda b: str(b.key) in ("improv_gen_jam", "improv_gen_style") or "Generate progression" in b.label, "Generate progression")

    # -- observation
    def text(self) -> str:
        parts = [m.value for m in self.at.markdown] + [c.value for c in self.at.caption]
        parts += [w.value for w in self.at.warning] + [b.label for b in self.at.button]
        return "  ".join(_strip(str(p)) for p in parts)

    def session_copy(self) -> dict:
        out = {}
        for k in list(self.at.session_state.filtered_state):
            try:
                out[k] = copy.deepcopy(self.at.session_state[k])
            except Exception:
                pass
        return out

    def ui(self) -> dict[str, Any]:
        """What the page's own controls show (label -> value)."""
        out: dict[str, Any] = {}
        for kind in ("selectbox", "slider", "number_input", "toggle", "text_input", "radio"):
            for w in getattr(self.at, kind):
                name = re.sub(r"[^\x20-\x7e]+", "", str(w.label)).strip() or str(w.key)
                out[f"{name} [{str(w.key)[:40]}]"] = str(w.value)[:60]
        return out

    def library(self) -> dict[str, str]:
        out = {}
        for rec in (self.ss("cpl_saved_progressions") or {}).values():
            if isinstance(rec, dict):
                out[str(rec.get("id"))] = f"{song_hash(rec)} {describe(rec)}"
        for did, doc in (self.ss("composer_saved_compositions") or {}).items():
            if isinstance(doc, dict):
                out[str(did)] = f"{doc_hash(doc)} {doc.get('title')}"
        return out

    def disk(self) -> dict[str, Any]:
        """What the workspace state file holds now."""
        out: dict[str, Any] = {}

        def walk(o: Any) -> None:
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == "cpl_saved_progressions" and isinstance(v, dict):
                        out.setdefault("library", {}).update(
                            {str(r.get("id")): f"{song_hash(r)} {describe(r)}" for r in v.values() if isinstance(r, dict)})
                    elif k == "cpl_active_progression" and isinstance(v, dict):
                        out["editor"] = describe(v)
                    elif k == "active_song_state" and isinstance(v, dict):
                        out["active"] = {x: v.get(x) for x in ("pick_key", "custom_progression_name", "custom_home_key", "display_key")}
                    elif k == "selected_song" and isinstance(v, dict):
                        out["selected"] = {x: v.get(x) for x in ("pick_key", "title", "key")}
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        for p in Path(self.data_dir).rglob("music_user_state.json"):
            try:
                walk(json.loads(p.read_text(encoding="utf-8")))
            except Exception as exc:
                out["error"] = str(exc)
        return out

    def cloud(self) -> dict[str, Any]:
        """What the stand-in Supabase holds: one entry per custom_song row, plus the workspace row's song fields."""
        db = os.environ.get("CID_CLOUD_DB", "")
        if not db:
            return {}
        out: dict[str, Any] = {"songs": {}, "tables": {}}
        try:
            tables = json.loads(Path(db).read_text(encoding="utf-8") or "{}")
        except Exception as exc:
            return {"error": str(exc)}
        for table, rows in tables.items():
            out["tables"][table] = len(rows)
            for row in rows:
                prog = (row.get("payload") or {}).get("progression") if isinstance(row.get("payload"), dict) else None
                if isinstance(prog, dict):
                    out["songs"][str(row.get("item_key"))] = f"{song_hash(prog)} {row.get('title')} :: {describe(prog)}"
                blob = json.dumps(row)
                if "cpl_active_progression" in blob:
                    holder: dict[str, Any] = {}

                    def walk(o: Any) -> None:
                        if isinstance(o, dict):
                            for k, v in o.items():
                                if k == "cpl_active_progression" and isinstance(v, dict):
                                    holder["editor"] = describe(v)
                                elif k == "active_song_state" and isinstance(v, dict):
                                    holder["active"] = {x: v.get(x) for x in ("pick_key", "custom_progression_name", "custom_home_key", "display_key")}
                                elif k == "cpl_saved_progressions" and isinstance(v, dict):
                                    holder["library"] = {str(x.get("id")): song_hash(x) for x in v.values() if isinstance(x, dict)}
                                walk(v)
                        elif isinstance(o, list):
                            for v in o:
                                walk(v)
                    walk(row)
                    out["workspace"] = holder
        return out

    def snap(self, label: str) -> dict:
        sel = self.ss("selected_song") or {}
        ed = self.ss("cpl_active_progression") or {}
        doc = self.ss("composer_active_document") or {}
        sess = self.session_copy()
        melody, audio = [dict(m) for m in REC["melody"][-2:]], [dict(a) for a in REC["audio"]]
        if not audio and label.startswith("play"):
            # A Play that is served by the take already built for this song renders nothing new: measure that take (what it was
            # rendered from), so a wrong song's take is still caught by the AUDIO checks.
            take = self.ss("_last_backing_wav")
            if not take and self.ss("_last_backing_wav_path"):
                try:
                    take = Path(str(self.ss("_last_backing_wav_path"))).read_bytes()
                except OSError:
                    take = b""
            used = RENDERS.get(hashlib.sha1(bytes(take)).hexdigest()) if take else None
            if used:
                audio = [dict(used, reused=True)]
        coach = dict(REC["coach"][-1]) if REC["coach"] else {}
        chart = dict(REC["chart"][-1]) if REC["chart"] else None
        if not coach:
            # Not on the coaching tab: what it would be given for this session (a probe on a copy).
            try:
                import song_coach_context as scc

                ch = REC["chart"][-1] if REC["chart"] else {}
                scc.song_coach_context_from_session(copy.deepcopy(sess), concert_sections=None, concert_key=str(ch.get("key") or ""))
                coach = dict(REC["coach"][-1], probe=True)
            except Exception as exc:
                coach = {"error": f"{type(exc).__name__}: {exc}"}
        visit: dict[str, Any] = {}
        try:
            import song_visit_bpm as svb

            s3 = copy.deepcopy(sess)
            visit = {"visit_bpm": svb.song_visit_bpm(s3), "own_bpm": svb.active_song_own_bpm(s3), "practice_tempo": svb.practice_tempo(s3, 0)}
        except Exception as exc:
            visit = {"error": f"{type(exc).__name__}: {exc}"}
        cyc: dict[str, Any] = {}
        try:
            import backing_key_cycle as kc

            # Read-only: start_key_cycle would write the workspace file. What a cycle started now would use as its first key.
            s2 = copy.deepcopy(sess)
            cyc["identity"] = kc._active_song_cycle_identity(s2)
            cyc["first_key"] = kc.current_backing_owner_practice_key(s2)
        except Exception as exc:
            cyc["error"] = f"{type(exc).__name__}: {exc}"
        txt = self.text()
        row = {
            "step": label, "page": self.ss("studio_page"), "expected_active": self.active, "expected_editor": self.editor,
            "blocked": self.blocked,
            "active": {"pick": self.ss("active_catalog_pick_key"), "artist": sel.get("artist"), "title": sel.get("title"), "key": sel.get("key"),
                       "selected_pick": sel.get("pick_key"), "identity": self.ss("_active_song_identity"),
                       "source": self.ss("active_music_source"), "original_key": self.ss("original_key"),
                       "practice": self.ss("display_key"), "concert": self.ss("concert_key"),
                       "epoch": self.ss("_active_song_activation_epoch"), "stamp": self.ss("_active_song_activation_identity"),
                       "bpm": self.ss("backing_track_bpm"), "groove": self.ss("backing_groove_style")},
            "chart": chart, "chart_runs": [dict(c) for c in REC["chart"]],
            "editor": {"id": ed.get("id"), "title": ed.get("name"), "key": ed.get("original_key_center"),
                       "who": who(flat(ed.get("original_sections"))), "chords": flat(ed.get("original_sections"))[:10],
                       "bpm": ed.get("bpm"), "style": ed.get("progression_style")},
            "visit": visit,
            "composition": {"id": doc.get("id"), "title": doc.get("title")},
            "page_harmony": who([m.group(0) for m in _CH.finditer(txt)]),
            "page_titles": [t for t in ("B", "C", "BL", "TF", "TR", "D", "A") if spec(t)["title"].lower() in txt.lower()],
            "coach": coach, "cycle": cyc, "melody": melody, "audio": audio,
            "dbg_keys": {k: (str(self.ss(k))[:300]) for k in ("practice_key_by_source", "_custom_pk_widget_owner_pick", "cpl_original_key", "custom_workspace_practice_key", "_cpl_last_display_key", "_pk_user_commit_pick", "_pk_user_commit_token", "_sbi_custom_visit_pk", "_sbi_custom_last_visit_pk", "_cpl_force_pk_to_home", "display_key_sbi_custom", "_sbi_custom_sidebar_overlay", "custom_session")},
            "wf_activation": {k: (self.ss("_music_workflow_activation_last") or {}).get(k) for k in ("incoming_session", "incoming_blob_restored", "incoming_blob_built_compat", "incoming_blob_discarded_parent_mismatch", "outgoing_owner", "outgoing_session")} if isinstance(self.ss("_music_workflow_activation_last"), dict) else {},
            "jam": {"key": self.ss("improv_jam_key"), "style_key": self.ss("improv_style_key"), "entry": self.ss("improv_entry_mode"),
                    "tab": self.ss("improv_intelligence_tab"),
                    "page_chords": [m.group(0) for m in _CH.finditer(txt)][:24] if self.ss("studio_page") == "creative" else []},
            "mt": {str(k): str(sess[k])[:80] for k in sess if str(k).startswith(("mt_", "multitrack_")) and isinstance(sess[k], (str, int, float, bool))}
            if self.ss("studio_page") == "multitrack" else {},
            "mt_projects": self.mt_projects(), "ui": self.ui(), "kc": copy.deepcopy(self.ss("_backing_key_cycle_sessions") or {}),
            "library": self.library(), "disk": self.disk(), "cloud": self.cloud(),
        }
        self.rows.append(row)
        return row


def self_stamp_stale(row: dict, exp: dict) -> bool:
    """The visit stamp names another song (it is only compared where the app has had a run on this song)."""
    stamp = str(row["active"]["stamp"] or "")
    return bool(stamp) and (exp["pick"].split("::")[-1] if exp["kind"] != "catalog" else exp["title"]) not in stamp


def problems(row: dict, lib0: dict[str, str] | None = None) -> list[str]:
    """Every way this row disagrees with the owner's model. An unmeasured value is reported, never passed."""
    out: list[str] = []
    exp = spec(row["expected_active"]) if row["expected_active"] else None
    a, ch, ed = row["active"], row["chart"], row["editor"]
    if row["blocked"] and row["active"]["pick"] != spec(row["blocked"])["pick"]:
        out.append(f"SONGS row of {row['blocked']} cannot be picked (the page shows it as already active)")
    if exp:
        base = [w.split("+")[0] for w in (ch or {}).get("who", [])]
        if a["pick"] != exp["pick"]:
            out.append(f"ACTIVE pick {a['pick']!r} not {exp['pick']!r}")
        if a["title"] and exp["title"].lower() not in str(a["title"]).lower():
            out.append(f"ACTIVE title {a['title']!r} not {exp['title']!r}")
        if exp.get("artist") and a["artist"] and exp["artist"].lower() not in str(a["artist"]).lower():
            out.append(f"ACTIVE artist {a['artist']!r} not {exp['artist']!r} (another song with this title)")
        if a["key"] and str(a["key"]).split()[0] != exp["key"]:
            out.append(f"ACTIVE key {a['key']!r} not {exp['key']!r}")
        want_pk, got_pk = str(row.get("pk_chosen") or exp["key"]), str(a["concert"] or a["practice"] or "")
        if got_pk and got_pk.split()[0] != want_pk:
            out.append(f"PRACTICE key {got_pk!r} not {want_pk!r}")
        if ch is None:
            out.append("UNMEASURED chart")
        else:
            if exp["title"].lower() not in str(ch["title"]).lower():
                out.append(f"CHART title {ch['title']!r} not {exp['title']!r}")
            if exp["chords"] and ch["who"] != [exp["token"]]:
                out.append(f"CHART chords {ch['who'] or ch['chords'][:4]} not {exp['token']}")
            if not exp["chords"] and base:
                out.append(f"CHART chords {ch['who']} on a catalog song")
            if str(ch["key"]).split()[0] != exp["key"]:
                out.append(f"CHART key {ch['key']!r} not {exp['key']!r}")
        co = row["coach"]
        if co.get("error") or not co:
            out.append(f"UNMEASURED coach {co.get('error')}")
        elif exp["chords"] and co.get("chords") and [w.split("+")[0] for w in co.get("who") or []] != [exp["token"]]:
            out.append(f"COACH chords {co.get('who') or co.get('chords')[:4]} not {exp['token']}")
        elif exp["chords"] and co.get("chords") and "song_title" in co and exp["title"].lower() not in str(co["song_title"]).lower():
            out.append(f"COACH title {co['song_title']!r} not {exp['title']!r}")
        for m in row["melody"]:
            if exp["chords"] and m.get("chords") and [w.split("+")[0] for w in m["who"]] != [exp["token"]]:
                out.append(f"MELODY input {m['who'] or m['chords'][:4]} title {m['title']!r} not {exp['token']}")
            if not exp["chords"] and m.get("who"):
                out.append(f"MELODY input {m['who']} on a catalog song")
        if self_stamp_stale(row, exp):
            out.append(f"VISIT stamp {a['stamp']!r} epoch {a['epoch']} is not this song's; visit {row['visit']} coach bpm {co.get('bpm')}")
        if exp.get("bpm") and not row.get("tempo_chosen") and "bpm" in co and int(co["bpm"] or 0) not in (0, exp["bpm"]):
            out.append(f"COACH bpm {co['bpm']} not {exp['bpm']}")
        cyc = row["cycle"]
        if cyc.get("identity") and exp["pick"].split("::")[-1] not in str(cyc["identity"]) and exp["kind"] != "catalog":
            out.append(f"KEY CYCLING identity {cyc['identity']!r} not {exp['pick']!r}")
        for au in row["audio"]:
            if exp["chords"] and [w.split("+")[0] for w in au["who"]] != [exp["token"]]:
                out.append(f"AUDIO chords {au['who'] or au['chords'][:4]} not {exp['token']}")
            if not exp["chords"] and au["who"]:
                out.append(f"AUDIO chords {au['who']} on a catalog song")
            if exp["title"].lower() not in str(au["title"]).lower():
                out.append(f"AUDIO title {au['title']!r} not {exp['title']!r}")
            if exp.get("groove") and au["style"] != exp["groove"]:
                out.append(f"AUDIO groove {au['style']!r} not {exp['groove']!r}")
            if exp.get("bpm") and not row.get("tempo_chosen") and int(au["bpm"] or 0) != exp["bpm"]:
                out.append(f"AUDIO bpm {au['bpm']} not {exp['bpm']}")
        if row["step"].startswith("play") and not row["audio"]:
            out.append("UNMEASURED audio (Play rendered nothing)")
    for c in row.get("chart_runs") or []:  # every script run of this action, not only the settled one
        own = [t for t in (*SONGS, "D") if spec(t)["title"] == str(c["title"])]
        if own and c["who"] != own:
            out.append(f"MIXED chart: {c['title']!r} in {c['key']} with the chords of {c['who'] or c['chords'][:4]}")
        elif own and str(c["key"]).split()[0] != spec(own[0])["key"]:
            out.append(f"MIXED chart: {c['title']!r} with key {c['key']}")
    if row["expected_editor"]:
        e = spec(row["expected_editor"])
        if "custom::" + str(ed["id"]) != e["pick"]:
            out.append(f"EDITOR id {ed['id']!r} not {e['pick']!r}")
        if ed["title"] != e["title"]:
            out.append(f"EDITOR title {ed['title']!r} not {e['title']!r}")
        if ed["key"] != e["key"]:
            out.append(f"EDITOR key {ed['key']!r} not {e['key']!r}")
        if ed["who"] != [e["token"]]:
            out.append(f"EDITOR chords {ed['who'] or ed['chords'][:4]} not {e['token']}")
        if row["page"] == "custom" and e["token"] not in [w.split("+")[0] for w in row["page_harmony"]]:
            out.append(f"CUSTOM PAGE shows harmony {row['page_harmony']} not {e['token']}")
    for sid, v in (lib0 or {}).items():
        now = row["library"].get(sid)
        if now is None:
            out.append(f"SAVED (session) {sid} missing")
        elif now != v:
            out.append(f"SAVED (session) {v} -> {now}")
        dk = (row["disk"].get("library") or {}).get(sid)
        if dk is not None and dk != v:
            out.append(f"SAVED (disk) {v} -> {dk}")
    return out
