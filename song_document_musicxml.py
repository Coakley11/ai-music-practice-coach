"""My Uploaded Melodies: MusicXML preview, review and "Analyze with AMI" (AMI phase 2, Stage D).

The flow a musician sees:
1. A saved MusicXML reference shows its notation, read from the stored original (which is never changed).
2. **Analyze with AMI** opens a review: file details, the notation as read, key and time signatures, bars (pickup included),
   instrument and transposition, every warning and every reason the melody cannot be used yet, and a table of the notes.
3. The musician compares it with their music, corrects pitches / lengths / ties or the key or time signature if the file is
   wrong, and confirms. Only then does **Use this melody in AMI** store it as a NEW AMI exercise version - the exercise that was
   there stays in AMI's history (Undo brings it back); opening or selecting an upload never replaces anything.
4. **Ask AMI to explain it** sends a question through the AMI box's own path.

PDFs and photos: AMI does not read notes from them, and says so rather than offering an analysis it cannot do.

Workspace isolation: rows come from ``documents_for_owner`` and bytes from ``load_song_document_bytes`` (both checked against the
authorized workspace); the review state is stamped with the AMI owner token and keyed by document id, and is dropped when it
does not belong to the current owner or document.
"""

from __future__ import annotations

import html
import json
import re
from fractions import Fraction
from typing import Any, Callable

REVIEW_KEY = "song_doc_musicxml_review"
NOTICE_KEY = "song_doc_musicxml_notice"
KEY_PREFIX = "song_doc_mx_"

_LENGTHS = [("whole", Fraction(4)), ("dotted half", Fraction(3)), ("half", Fraction(2)), ("dotted quarter", Fraction(3, 2)),
            ("quarter", Fraction(1)), ("dotted eighth", Fraction(3, 4)), ("eighth", Fraction(1, 2)), ("dotted 16th", Fraction(3, 8)),
            ("16th", Fraction(1, 4)), ("32nd", Fraction(1, 8))]
_LENGTH_BY_NAME = dict(_LENGTHS)
_PITCH_RE = re.compile(r"^\s*([A-Ga-g])\s*(##|bb|#|b|x)?\s*(-?\d)\s*$")


def is_musicxml_row(row: dict[str, Any]) -> bool:
    from upload_media import is_document_musicxml_mime

    return is_document_musicxml_mime(row.get("mime_type"))


# ------------------------------------------------------------------------------------------------------------- notation
def draw_abc(st: Any, abc: str, *, key: str, height: int = 0) -> None:
    """abcjs (the same CDN build the AMI cards load). The drawn note count is exposed for checking: ``window.__importRenders``."""
    body = " ".join(l for l in abc.splitlines() if not re.match(r"^[A-Z]:", l))
    bars = max(1, body.count("|"))
    lines = max(1, -(-bars // 4))
    h = height or min(900, 90 + 90 * lines)
    width = min(680, 150 + 135 * min(bars, 4))     # a short line is drawn at a readable size on a phone, not shrunk to fit 680 px
    doc = f"""<div id="paper" style="width:100%"></div>
<script src="https://cdn.jsdelivr.net/npm/abcjs@6.4.4/dist/abcjs-basic-min.js"></script>
<script>
  const abc = {json.dumps(abc)};
  try {{
    const v = ABCJS.renderAbc("paper", abc, {{responsive: "resize", add_classes: true, staffwidth: {width}}});
    window.__importRenders = (window.__importRenders || []).concat([{{key: {json.dumps(key)}, abc: abc,
        notes: document.querySelectorAll('#paper .abcjs-note').length, rests: document.querySelectorAll('#paper .abcjs-rest').length,
        ts: Date.now()}}]);
  }} catch (e) {{ document.getElementById("paper").innerText = "The notation could not be drawn: " + e; }}
</script>"""
    try:
        import streamlit.components.v1 as components

        components.html(doc, height=h, scrolling=False)
    except Exception:
        st.code(abc, language=None)


# ------------------------------------------------------------------------------------------------------------- preview
def render_musicxml_preview(st: Any, row: dict[str, Any], data: bytes | None, *, reader: str = "") -> None:
    """The saved MusicXML, drawn as read. Never raises into the page."""
    from music_coach_ami.musicxml_import import parse_musicxml, to_abc

    if not data:
        st.error("That reference could not be loaded from storage.")
        return
    res = parse_musicxml(data)
    if not res.ok or res.score is None:
        st.error(f"This MusicXML file could not be read: {res.message}")
        return
    sc = res.score
    st.caption(f"MusicXML · {sc.title or row.get('title') or 'Untitled'} · {sc.part_name or 'part 1'} · key signature {sc.key_label} · "
               f"{sc.meter} · {len(sc.measures)} bar{'s' if len(sc.measures) != 1 else ''}")
    draw_abc(st, to_abc(sc, title=str(row.get("title") or sc.title or "")), key=f"preview::{reader}{row.get('document_id')}")
    if res.blocking:
        st.warning("AMI can't use this melody as it is: " + " ".join(b["message"] for b in res.blocking))


def render_analyze_action(st: Any, row: dict[str, Any]) -> None:
    """The **Analyze with AMI** action for one saved reference, or the honest reason there is none."""
    did = str(row.get("document_id") or "")
    if is_musicxml_row(row):
        try:
            from music_feature_icons import action_label

            label = action_label("analyze", "Analyze with AMI")
        except Exception:
            label = "Analyze with AMI"
        if st.button(label, key=f"{KEY_PREFIX}analyze_{did}", type="primary"):
            _start_review(st, did)
            st.rerun()
        render_saved_versions(st, row)
        return
    st.caption("AMI can't read the notes in a PDF or a photo, so it doesn't offer to analyze them. "
               "Save the music as MusicXML (most notation apps can export it) to have AMI read it.")


def render_saved_versions(st: Any, row: dict[str, Any]) -> None:
    """Stage F: the AMI versions of THIS upload saved in this workspace (the original first), each reopened exactly as saved through
    the AMI box's own path. Nothing opens by itself; selecting the upload never changes AMI's exercise."""
    did = str(row.get("document_id") or "")
    try:
        from music_coach_ami import exercise_library as lib

        items = [r for r in lib.list_items(st.session_state) if str(r.get("document_id") or "") == did]
    except Exception as exc:
        st.caption(f"Saved AMI versions couldn't be listed ({type(exc).__name__}).")
        return
    if not items:
        return
    items.sort(key=lambda r: (r.get("kind") != "original", -int(r.get("saved_ns") or 0)))
    st.markdown("**Saved AMI versions of this melody**")
    for r in items:
        where = "in your account" if r.get("status") == lib.STATUS_CLOUD else "on this server only"
        cols = st.columns([3, 1])
        cols[0].markdown(f"{'⭐ ' if r.get('kind') == 'original' else ''}{html.escape(str(r.get('title') or ''))}  \n"
                         f"<span style='opacity:.7;font-size:.85em'>{html.escape(str(r.get('music_key') or ''))} · "
                         f"{html.escape(str(r.get('instrument') or ''))} · {where}</span>", unsafe_allow_html=True)
        if cols[1].button("Open in AMI", key=f"{KEY_PREFIX}open_saved_{str(r.get('key'))[-16:]}", use_container_width=True):
            from music_coach_ami.followup_suggestions import queue_question

            queue_question(st.session_state, f"Open saved exercise {r.get('key')}", f"library::{r.get('key')}")
            st.rerun()


def _owner(session: Any) -> str:
    try:
        from music_coach_ami.session_scope import owner_token

        return owner_token(session)
    except Exception:
        return ""


def _start_review(st: Any, document_id: str) -> None:
    st.session_state[REVIEW_KEY] = {"document_id": document_id, "owner": _owner(st.session_state), "score": None,
                                    "corrections": [], "accepted_id": ""}


def active_review(st: Any, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The review in progress, if it is this owner's and its document is still one of this song's (this workspace's) rows."""
    state = st.session_state.get(REVIEW_KEY)
    if not isinstance(state, dict):
        return None
    ids = {str(r.get("document_id") or "") for r in rows}
    if state.get("owner") != _owner(st.session_state) or str(state.get("document_id") or "") not in ids:
        st.session_state.pop(REVIEW_KEY, None)
        return None
    return state


# ------------------------------------------------------------------------------------------------------------- review
def _note_rows(sc: Any) -> list[dict[str, Any]]:
    out = []
    first_bar = 0 if sc.measures and sc.measures[0].pickup else 1
    for n in sc.notes:
        length = next((name for name, q in _LENGTHS if q == n.duration), f"{n.duration} quarter")
        out.append({"#": n.index + 1, "Bar": ("pickup" if sc.measures[n.measure].pickup else str(n.measure + first_bar)),
                    "Beat": float(n.beat + 1), "Pitch": "rest" if n.rest else f"{n.name}{n.octave}", "Length": length,
                    "Tied to next": bool(n.tie_start and not n.rest)})
    return out


def parse_pitch(text: str) -> tuple[str, int, int] | None:
    """'F#4' -> ('F', 1, 4); 'Bb3' -> ('B', -1, 3); 'rest' -> None. Raises ValueError on anything else."""
    t = str(text or "").strip()
    if t.lower() == "rest":
        return None
    m = _PITCH_RE.match(t)
    if not m:
        raise ValueError(f"“{t}” is not a pitch (write it like F#4, Bb3 or rest)")
    acc = {None: 0, "#": 1, "x": 2, "##": 2, "b": -1, "bb": -2}[m.group(2)]
    return m.group(1).upper(), acc, int(m.group(3))


def apply_corrections(sc: Any, table: list[dict[str, Any]], *, key_label: str, meter: str) -> tuple[Any, list[str]]:
    """A corrected copy of the score from the edited table (same notes in the same bars; pitch, length and tie editable) and the
    key / time signature. Returns (score, human-readable list of what changed). Raises ValueError on an unreadable entry."""
    import copy

    from music_coach_ami.musicxml_import import ImportedMeasure, key_name

    new = copy.deepcopy(sc)
    changes: list[str] = []
    if len(table) != len(new.notes):
        raise ValueError("notes can be corrected, not added or removed")
    for n, row in zip(new.notes, table):
        bar = row.get("Bar")
        before = "rest" if n.rest else f"{n.name}{n.octave}"
        pitch = parse_pitch(row.get("Pitch"))
        length = str(row.get("Length") or "")
        if length not in _LENGTH_BY_NAME:
            raise ValueError(f"note {n.index + 1}: “{length}” is not a length")
        dur = _LENGTH_BY_NAME[length]
        tie = bool(row.get("Tied to next"))
        if pitch is None:
            if not n.rest:
                changes.append(f"Note {n.index + 1} (bar {bar}): {before} → rest")
            n.rest, n.step, n.alter, n.tie_start = True, "", 0, False
        else:
            step, alter, octave = pitch
            if n.rest or (step, alter, octave) != (n.step, n.alter, n.octave):
                after = step + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[alter] + str(octave)
                changes.append(f"Note {n.index + 1} (bar {bar}): {before} → {after}")
            n.rest, n.step, n.alter, n.octave = False, step, alter, octave
            if tie != n.tie_start:
                changes.append(f"Note {n.index + 1} (bar {bar}): tie {'added' if tie else 'removed'}")
            n.tie_start = tie
        if dur != n.duration:
            changes.append(f"Note {n.index + 1} (bar {bar}): length {next((k for k, q in _LENGTHS if q == n.duration), n.duration)} → {length}")
            n.duration = dur
    for i, n in enumerate(new.notes):                     # a tie stop follows a tie start
        n.tie_stop = bool(i and new.notes[i - 1].tie_start and not n.rest)
    m = re.match(r"^\s*(\d{1,2})\s*/\s*(1|2|4|8|16)\s*$", str(meter or ""))
    if not m:
        raise ValueError(f"“{meter}” is not a time signature (write it like 3/4 or 6/8)")
    beats, beat_type = int(m.group(1)), int(m.group(2))
    if (beats, beat_type) != (new.beats, new.beat_type):
        changes.append(f"Time signature: {new.meter} → {beats}/{beat_type}")
        new.beats, new.beat_type = beats, beat_type
    if key_label and key_label != new.key_label:
        found = next(((f, mode) for f in range(-7, 8) for mode in ("major", "minor") if key_name(f, mode) == key_label), None)
        if found is None:
            raise ValueError(f"“{key_label}” is not a key signature")
        changes.append(f"Key signature: {new.key_label} → {key_label}")
        new.key_fifths, new.key_mode = found
    # beats inside each bar, and how full each bar is, follow from the (possibly corrected) lengths
    expected = Fraction(new.beats * 4, new.beat_type)
    measures = []
    for mm in new.measures:
        cursor = Fraction(0)
        for n in [x for x in new.notes if x.measure == mm.index]:
            n.beat = cursor
            cursor += n.duration
        measures.append(ImportedMeasure(mm.index, mm.label, expected, cursor,
                                        pickup=bool(mm.index == 0 and (mm.pickup or cursor < expected))))
    new.measures = measures
    return new, changes


def recheck(sc: Any, original_blocking: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """(warnings, blocking) for a corrected score: bar fill and ties checked again; what the table cannot fix (chords, voices,
    grace notes, tuplets ...) stays blocking."""
    from music_coach_ami import musicxml_import as mx

    res = mx.ImportResult(True)
    mx._check_bars(res, sc)
    mx._check_ties(res, sc)
    structural = [b for b in original_blocking if not re.match(r"^(?:overfull|underfull)_\d+$|^broken_tie$", b["code"])]
    return res.warnings, structural + res.blocking


def _key_options() -> list[str]:
    from music_coach_ami.musicxml_import import key_name

    return [key_name(f, "major") for f in range(-7, 8)] + [key_name(f, "minor") for f in range(-7, 8)]


def render_review(st: Any, session: Any, row: dict[str, Any], state: dict[str, Any], data: bytes | None, *,
                  bpm: int = 96) -> None:
    """The review screen for one MusicXML reference (see the module docstring)."""
    from music_coach_ami import exercise_imported as ei
    from music_coach_ami.musicxml_import import ImportedScore, parse_musicxml, to_abc, transposition_text

    did = str(row.get("document_id") or "")
    with st.container(border=True, key=f"{KEY_PREFIX}review_{re.sub(r'[^A-Za-z0-9_-]', '_', did)}"):
        st.markdown("#### Review before AMI uses it")
        if not data:
            st.error("The file could not be loaded from storage, so there is nothing to review.")
            return
        res = parse_musicxml(data)
        if not res.ok or res.score is None:
            st.error(f"This MusicXML file could not be read: {res.message}")
            return
        sc = ImportedScore.from_dict(state["score"]) if isinstance(state.get("score"), dict) else res.score
        if state.get("corrections"):
            # bar fill and ties are judged again on the corrected notes; what the file said about everything else still stands
            rechecked, blocking = recheck(sc, res.blocking)
            warnings = [w for w in res.warnings if w["code"] != "short_last_bar"] + rechecked
        else:
            warnings, blocking = res.warnings, res.blocking
        player = ei.player_context(session)

        # 1. the file
        size = int(row.get("byte_size") or len(data))
        st.markdown(
            f"**File:** {html.escape(str(row.get('filename') or 'file'))} · {'compressed MusicXML (.mxl)' if res.container == 'mxl' else 'MusicXML'}"
            f" · {size / 1024:.1f} KB · fingerprint `{str(row.get('sha256') or '')[:12]}` · the original is kept unchanged")
        st.markdown(f"**Score:** {html.escape(sc.title or '(no title)')}" + (f" · {html.escape(sc.composer)}" if sc.composer else "")
                    + f" · part: {html.escape(sc.part_name or 'part 1')}" + (f" ({sc.parts_total} parts in the file)" if sc.parts_total > 1 else ""))
        # 2. what was read
        pickup = sc.measures and sc.measures[0].pickup
        st.markdown(f"**Key signature:** {sc.key_label} · **Time signature:** {sc.meter} · **Bars:** {len(sc.measures)}"
                    + (" (the first is a pickup)" if pickup else "") + f" · **Clef:** {sc.clef} · "
                    f"**Notes:** {sum(1 for n in sc.notes if not n.rest)} · **Rests:** {sum(1 for n in sc.notes if n.rest)} · "
                    f"**Ties:** {sum(1 for n in sc.notes if n.tie_start and not n.rest)}")
        st.markdown(f"**Instrument:** {transposition_text(sc)}"
                    + (f" Concert key: **{ei.concert_key_of(sc)}**." if sc.sounding_shift else "") + " " + ei.instrument_note(sc, player))
        if sc.harmonies:
            st.markdown("**Chord symbols in the file:** " + ", ".join(
                f"{h['text']} (bar {h['measure'] + (0 if pickup else 1)})" for h in sc.harmonies[:24]))
        # 3. warnings and blockers - all of them, in words
        for w in warnings:
            st.info(w["message"])
        for b in blocking:
            st.error(b["message"])
        if state.get("corrections"):
            st.success("Your corrections: " + "; ".join(state["corrections"]))
        # 4. the notation as read (or as corrected)
        named = str(row.get("title") or "") not in ("", str(row.get("filename") or ""))
        abc = to_abc(sc, title=str(row.get("title")) if named else (sc.title or str(row.get("title") or "")))
        draw_abc(st, abc, key=f"review::{did}")

        # 5. correct
        st.caption("Compare the notes with your music. If the file is wrong, correct a pitch (e.g. F#4, Bb3, rest), a length or a "
                   "tie below, or the key or time signature, then apply.")
        try:
            edited = st.data_editor(
                _note_rows(sc), key=f"{KEY_PREFIX}table_{did}", hide_index=True, num_rows="fixed", use_container_width=True,
                disabled=["#", "Bar", "Beat"],
                column_config={"Length": st.column_config.SelectboxColumn("Length", options=[k for k, _ in _LENGTHS], required=True),
                               "Pitch": st.column_config.TextColumn("Pitch", required=True),
                               "Tied to next": st.column_config.CheckboxColumn("Tied to next")},
            )
        except Exception:
            edited = _note_rows(sc)
        cols = st.columns(2)
        opts = _key_options()
        key_label = cols[0].selectbox("Key signature", opts, index=opts.index(sc.key_label) if sc.key_label in opts else 7,
                                      key=f"{KEY_PREFIX}key_{did}")
        meter = cols[1].text_input("Time signature", value=sc.meter, key=f"{KEY_PREFIX}meter_{did}")
        rows_now = edited.to_dict("records") if hasattr(edited, "to_dict") else list(edited)
        if st.button("Apply corrections", key=f"{KEY_PREFIX}apply_{did}"):
            try:
                fixed, changes = apply_corrections(sc, rows_now, key_label=key_label, meter=meter)
            except ValueError as exc:
                st.error(f"Not applied: {exc}.")
            else:
                if changes:
                    state["score"] = fixed.to_dict()
                    state["corrections"] = list(state.get("corrections") or []) + changes
                    st.session_state[REVIEW_KEY] = state
                    st.rerun()
                st.info("Nothing to change - the notes are as read.")

        # 6. use it
        if blocking:
            st.warning("AMI can't use this melody until the problems above are fixed in the file (or corrected here, where a "
                       "table entry can fix them).")
        checked = st.checkbox("I've compared these notes with my music", key=f"{KEY_PREFIX}checked_{did}")
        if st.button("Use this melody in AMI", key=f"{KEY_PREFIX}use_{did}", type="primary", disabled=bool(blocking) or not checked):
            try:
                exd = ei.build_exercise(
                    sc, source={"document_id": did, "filename": row.get("filename"), "sha256": row.get("sha256"),
                                # the musician's own name for it; when they gave none (the name is just the file name), the score's title
                                "title": (row.get("title") if str(row.get("title") or "") not in ("", str(row.get("filename") or ""))
                                          else (sc.title or row.get("title"))),
                                "song_title": row.get("song_title"),
                                "source_type": row.get("source_type"), "source_id": row.get("source_id")},
                    session=session, corrected=bool(state.get("corrections")), corrections=state.get("corrections"),
                    warnings=warnings, bpm=bpm)
            except ValueError as exc:
                st.error(f"AMI could not take this melody: {exc}.")
            else:
                from music_coach_ami import conversation_state as cs

                had = cs.current_version(session) is not None
                cs.push_version(session, exd, tempo_bpm=int(bpm or 96), abc=ei.render(exd), label=f"Imported: {exd['collection_label']}")
                state["accepted_id"] = exd["id"]
                st.session_state[REVIEW_KEY] = state
                st.session_state[NOTICE_KEY] = (
                    f"**{exd['collection_label']}** is now AMI's current exercise."
                    + (" Your previous AMI exercise is still in its history - Undo brings it back." if had else ""))
                st.rerun()
        if state.get("accepted_id"):
            note = st.session_state.get(NOTICE_KEY)
            if note:
                st.success(note)
            if st.button("Ask AMI to explain its intervals", key=f"{KEY_PREFIX}ask_{did}"):
                from music_coach_ami.followup_suggestions import queue_question

                queue_question(st.session_state, "Explain the intervals in this imported melody", f"import::{state['accepted_id']}")
                st.rerun()
        if st.button("Close the review", key=f"{KEY_PREFIX}close_{did}"):
            st.session_state.pop(REVIEW_KEY, None)
            st.session_state.pop(NOTICE_KEY, None)
            st.rerun()
