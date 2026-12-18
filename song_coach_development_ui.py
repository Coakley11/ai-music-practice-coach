"""Long-form idea development inside the existing Creative coaching destination."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from song_coach_development import Development, METHODOLOGY, build_development, generation_signature
from song_coach_form import default_range, form_bars, section_passages
from song_coach_idea import MusicalIdea
from song_coach_state import commit
from song_coach_language import practice_verb, instrument_instruction


def _save(session: Any, state: Any, payload: dict[str, Any], interaction: str) -> None:
    commit(session, replace(state, development=payload), interaction=interaction)


def _notation(st: Any, ctx: Any, phrase: Any, *, title: str, page_bars=0, follow_id="", initial_start=None, independent_ranges=(), continuation_start=None) -> None:
    from song_coach_settings import current_tempo
    from song_coach_development_notation import development_abc
    from improvisation_intelligence_ui import _render_motif_sheet_music
    from improvisation_motif import notation_clef_for_instrument
    from music_theory import spell_note_in_key
    from song_coach_projection import notation_shift, project_events
    shift = notation_shift(st.session_state, ctx)
    key = ctx.chart_key or ctx.concert_key
    events = []
    events = [{**e.to_dict(),"practice_space":phrase.role=="independent" or any(a<=phrase.start+e.measure<=b for a,b in independent_ranges)}
              for e in project_events(st.session_state,ctx,phrase.events)]
    tokens = [b.chord for b in form_bars(ctx)[phrase.start - 1:phrase.end]]
    # Project the chord tokens through the same theory transpose used by charts.
    from music_theory import transpose_sections_dict
    shown = transpose_sections_dict({"passage": tokens}, ctx.concert_key, key)["passage"] if shift else tokens
    labels = {p.start:p.label for p in section_passages(ctx)}
    if continuation_start:
        labels[phrase.start] = labels.get(phrase.start, "") + " / Original"
        labels[continuation_start] = labels.get(continuation_start, "") + " / Written continuation"
    for a,b in independent_ranges:
        labels[a] = labels.get(a, "") + " / Try It Yourself"
    try:
        abc = development_abc(events, shown, key=key, meter=ctx.meter, bpm=current_tempo(st.session_state, ctx.bpm or 100),
                              title=title, clef=notation_clef_for_instrument(ctx.instrument), start_bar=phrase.start, bar_labels=labels)
        follow = {"id":follow_id,"start":phrase.start,"initialStart":phrase.start}
        if page_bars:
            from improvisation_intelligence_ui import _split_abc_title
            pages=[]
            for start in range(phrase.start,phrase.end+1,page_bars):
                end=min(start+page_bars-1,phrase.end)
                offset=start-phrase.start
                selected=[{**e,"measure":e["measure"]-offset} for e in events if offset<=e["measure"]<=end-phrase.start]
                page_abc=development_abc(selected,shown[offset:offset+end-start+1],key=key,meter=ctx.meter,
                    bpm=current_tempo(st.session_state,ctx.bpm or 100),title=f"{ctx.song_title} — song bars {start}-{end}",
                    clef=notation_clef_for_instrument(ctx.instrument), start_bar=start, bar_labels=labels)
                heading,body=_split_abc_title(page_abc)
                pages.append({"start":start,"end":end,"title":heading,"abc":body})
            follow={"id":follow_id,"pages":pages,"initialStart":initial_start or phrase.start}
        from song_coach_scope import harmony_events, _beats_per_bar
        bpb = _beats_per_bar(ctx.meter)
        follow["changes"] = [{"bar":phrase.start+h.start_bar-1,"fraction":h.beat_in_bar/bpb}
                             for h in harmony_events(tokens,meter=ctx.meter)]
        follow["start"] = phrase.start
        _render_motif_sheet_music(st, abc, responsive=True, score_follow=follow)
    except ValueError as exc:
        st.info(str(exc))
    if "guitar" in ctx.instrument.lower() and "bass" not in ctx.instrument.lower():
        from improvisation_motif import build_motif_guitar_tab
        from music_theory import spell_note_in_key
        pitches = [e.midi + shift - 12 for e in phrase.events if not e.is_rest]
        st.code(build_motif_guitar_tab({"midi": pitches, "notes": [spell_note_in_key(n % 12, key) for n in pitches]}), language=None)


def generation_instrument(session, ctx):
    from instrument_transposition import selected_transposing_type
    instrument = selected_transposing_type(session, ctx.instrument) or ctx.instrument
    from song_coach_examples import written_semitones
    # Generate concert pitches in an instrument's actual written-register window.
    offset = written_semitones(ctx.concert_key, ctx.chart_key, instrument)
    if not offset:
        from instrument_transposition import semitone_steps_for_label
        offset = semitone_steps_for_label(instrument)
        if "tenor" in instrument.lower():
            offset += 12
        elif "baritone" in instrument.lower():
            offset = 21
    if any(x in instrument.lower() for x in ("guitar", "bass")):
        offset = 12
    return instrument, offset


#: Choices made on this page. Streamlit drops a widget's value while the page is not drawn, so the choice itself
#: is kept here and put back before the widget is drawn again.
CHOICES_KEY = "_song_coach_dev_choices"


def song_token(identity: str) -> str:
    import hashlib

    return hashlib.sha256(str(identity).encode("utf-8")).hexdigest()[:16]


def keep_choice(session: Any, key: str, options: list[str]) -> None:
    saved = (session.get(CHOICES_KEY) or {}).get(key)
    if key not in session and saved in options:
        session[key] = saved
    elif key in session and session[key] not in options:
        session.pop(key)


def remember_choice(session: Any, key: str, value: str) -> None:
    kept = dict(session.get(CHOICES_KEY) or {})
    if kept.get(key) != value:
        kept[key] = value
        session[CHOICES_KEY] = kept


def render_development(st: Any, session: Any, ctx: Any, rec: Any, groove: str) -> None:
    from music_feature_icons import semantic_action_icon
    from song_coach_instrument_audio import RENDERER_VERSION
    state = rec.state
    # Store choices and generated note events only after a user action. Nothing
    # synthesizes on render, and the old guided lesson remains independently intact.
    saved = state.development or {}
    # Per song, not per chart fingerprint: the fingerprint contains the Practice Key, so a key change used to
    # reset every choice on this page. Generated music still checks the full fingerprint itself.
    prefix = "song_coach_dev_" + song_token(ctx.identity)
    from practice_setup_globals import get_active_level
    from song_coach_settings import canonical_level_changed
    from practice_ui_labels import level_label
    initial_level = get_active_level(session)
    if not isinstance(initial_level, str) or initial_level not in METHODOLOGY:
        initial_level = "Intermediate"
    from song_coach_controls import selection_buttons
    session[prefix + "_level"] = initial_level
    level = selection_buttons(st, session, "Development level", list(METHODOLOGY),
                              default=initial_level, key=prefix + "_level", format_func=level_label,
                              on_change=canonical_level_changed, args=(session, prefix + "_level"))
    title, method = METHODOLOGY[level]
    st.markdown(f"#### {title}")
    st.caption(method)
    with st.expander("Mission compatibility and limitations", expanded=False):
        from song_coach_mission_coverage import inventory
        st.dataframe([{k: row[k] for k in ("mission", "origin", "coverage", "limitation")}
                      for row in inventory()], hide_index=True, use_container_width=True)
    from song_coach_plan import FOCUS_LABELS
    choices = ["Use Practice Focus", *FOCUS_LABELS.values(), "Scales", "Articulation", "Dynamics", "Space and breathing",
               "Interval Development", "Pattern Development", "Melodic Development"]
    keep_choice(session, prefix + "_focus", choices)
    focus_choice = st.selectbox("Coaching Focus", choices, key=prefix + "_focus")
    remember_choice(session, prefix + "_focus", focus_choice)
    focus = str(session.get("focus") or "Melodic Phrasing") if focus_choice == choices[0] else focus_choice
    if focus in {"Interval Development", "Pattern Development"}:
        from song_coach_relationships import INTERVALS, PATTERNS
        relationships = INTERVALS if focus == "Interval Development" else PATTERNS
        relationship_key = prefix + "_" + focus
        keep_choice(session, relationship_key, list(relationships))
        relationship = st.selectbox("Musical relationship", list(relationships), key=relationship_key)
        remember_choice(session, relationship_key, relationship)
        focus += ": " + relationship
    directions = ["Develop", "Answer", "Contrast", "More space", "Return to the opening"]
    keep_choice(session, prefix + "_direction", directions)
    direction = st.selectbox("Musical direction", directions, key=prefix + "_direction")
    remember_choice(session, prefix + "_direction", direction)
    st.caption(f"Practice Focus: {focus} · Groove: {groove} · Concert key: {ctx.concert_key}")
    idea = None
    if state.idea:
        try:
            idea = MusicalIdea.from_dict(state.idea)
        except ValueError as exc:
            st.warning(str(exc))
    if idea:
        st.info(f"Starting point: {idea.title} · imported from {idea.source}. The original stays unchanged.")
        with st.expander("Starting Musical Idea", expanded=False):
            st.write(idea.objective or "Develop this idea into music over the active song.")
            st.caption(f"Original key: {idea.key or 'not supplied'} · Instrument: {idea.instrument or 'not supplied'}")
            if idea.constraints:
                st.write(idea.constraints)
            motif = idea.original.get("motif", idea.original)
            try:
                from song_coach_development_audio import audition_events
                from song_coach_scope import _beats_per_bar
                from song_coach_projection import project_events
                from song_coach_development_notation import development_abc
                from improvisation_motif import notation_clef_for_instrument
                from improvisation_intelligence_ui import _render_motif_sheet_music
                notes = audition_events(idea,_beats_per_bar(ctx.meter),target_key=ctx.concert_key)
                if notes:
                    shown=project_events(session,ctx,notes)
                    abc=development_abc([e.to_dict() for e in shown], ["N.C."]*(max(e.measure for e in shown)+1),
                        key=ctx.chart_key or ctx.concert_key,meter=ctx.meter,bpm=ctx.bpm or 100,
                        title="Starting idea in your notation key",clef=notation_clef_for_instrument(ctx.instrument),show_chords=False)
                    _render_motif_sheet_music(st,abc)
                else:
                    st.caption("This starting point is a concept or exercise objective without a timed melody.")
            except ValueError as exc:
                st.info(str(exc))
            source_bpm = ctx.bpm or 100
            if st.button("Hear Starting Musical Idea", icon=semantic_action_icon("play"), key=prefix + "_source_audio"):
                try:
                    from song_coach_development_audio import original_demonstration
                    session["_song_coach_original_audio"] = {
                        "key": (idea.idea_id, source_bpm, ctx.meter, ctx.concert_key, generation_instrument(session,ctx)[0],RENDERER_VERSION),
                        "wav": original_demonstration(idea, bpm=source_bpm, meter=ctx.meter,target_key=ctx.concert_key,instrument=generation_instrument(session,ctx)[0])}
                except ValueError as exc:
                    st.info(str(exc))
            original_audio = session.get("_song_coach_original_audio", {})
            if original_audio.get("key") == (idea.idea_id, source_bpm, ctx.meter, ctx.concert_key, generation_instrument(session,ctx)[0],RENDERER_VERSION):
                st.audio(original_audio["wav"], format="audio/wav")
                st.caption("The starting idea sounds in the current Practice Key, retaining its intervals and timing. The stored original remains unchanged.")
            if st.button("Clear imported material", icon=semantic_action_icon("remove"), key=prefix + "_clear"):
                commit(session, replace(state, idea={}, development={}), interaction="clear_import")
                st.rerun()
    bars = form_bars(ctx)
    if not bars:
        st.info("No charted bars are available.")
        return
    from song_coach_form import minimum_passage, continuation_end
    minimum = minimum_passage(level)
    if len(bars) < minimum and level != "Advanced":
        st.info(f"{level} needs at least {minimum} charted bars. Choose a longer song or a lower difficulty.")
        return
    from song_coach_passage_controls import render_passage
    saved_range=saved.get("original") or saved.get("result") or {}
    initial_range=(saved_range.get("start"),saved_range.get("end")) if saved_range.get("start") and saved_range.get("end") else None
    if initial_range and not saved.get("original") and saved.get("unit_length"):
        initial_range=(initial_range[0],initial_range[0]+int(saved["unit_length"])-1)
    first,last=render_passage(st,session,ctx,level,prefix,initial_range=initial_range)
    if not first:
        return
    try:
        nonce = max(0, min(1000000, int(saved.get("nonce") or 0)))
    except (ValueError, TypeError, OverflowError):
        nonce = 0
    result = None
    if saved.get("result"):
        try:
            result = Development.from_dict(saved["result"])
        except (ValueError, KeyError, TypeError, OverflowError):
            st.warning("The saved practice music could not be read. Your original idea is still available.")
    instrument, offset = generation_instrument(session, ctx)
    expected = generation_signature(ctx, level=level, focus=focus, groove=groove, instrument=instrument,
                                     written_offset=offset, idea=idea, nonce=nonce, direction=direction)
    original = result
    if result and not saved.get("original"):
        from song_coach_continuation import original_passage
        try:
            original = original_passage(result, saved.get("unit_length") or result.end-result.start+1)
        except ValueError as exc:
            st.info(str(exc))
            result = None
    if saved.get("original"):
        try:
            original = Development.from_dict(saved["original"])
        except (ValueError, KeyError, TypeError, OverflowError):
            st.warning("The saved opening could not be read. Generate a new exercise; your source idea remains saved.")
            result = None
    if result and (result.signature != expected or (original.start,original.end)!=(first,last)):
        st.info("Generate updated music for your current practice choices. Your starting idea stays saved.")
        result = None
    if result:
        from song_coach_development import check_saved_development
        try:
            check_saved_development(result, ctx, idea)
        except ValueError as exc:
            st.warning(str(exc))
            result = None
    c1, c2 = st.columns(2)
    with c1:
        build = st.button("Turn the idea into music", icon=semantic_action_icon("build"), key=prefix + "_build", type="primary", use_container_width=True)
    with c2:
        another = st.button("Another musical direction", icon=semantic_action_icon("idea"), key=prefix + "_another", use_container_width=True)
    extend = False
    unit_length = int(saved.get("unit_length") or (last-first+1))
    next_end = continuation_end(ctx, original.end, level, length=unit_length) if result else None
    continuation = "Written example"
    if result and result.signature == expected and next_end is not None:
        st.caption(f"Keep song bars {original.start}-{original.end}; choose a challenge for bars {original.end+1}-{next_end}.")
        learn,independent=st.columns(2)
        from studio_page_state import CREATIVE_TOOL_ICONS
        with learn:
            extend=st.button("Learn the Next Phrase",icon=CREATIVE_TOOL_ICONS["Song-Aware Coaching"],key=prefix+"_extend")
        with independent:
            do_independent=st.button("Try It Yourself",icon=CREATIVE_TOOL_ICONS["Song-Aware Coaching"],key=prefix+"_independent")
        if do_independent:
            extend=True;continuation="Independent"
    if build or another or extend:
        if another:
            nonce += 1
        if extend:
            first, last = original.start, next_end
        try:
            if extend and continuation != "Written example":
                from song_coach_development import independent_continuation
                result = independent_continuation(ctx, original, end=last, idea=idea)
            else:
                result = build_development(ctx, start=first, end=last, level=level, focus=focus, groove=groove,
                             instrument=instrument, written_offset=offset, idea=idea, nonce=nonce,
                             previous=original if extend else None, direction=direction)
            if not extend:
                original = result
            _save(session, state, {"level": level, "nonce": nonce, "unit_length": unit_length if extend else last-first+1, "original": original.to_dict(), "result": result.to_dict()}, "develop_idea")
            st.rerun()
        except ValueError as exc:
            st.warning(str(exc))
    if result is None:
        return
    st.markdown(f"#### Play the Idea Through the Song · bars {result.start}–{result.end}")
    st.caption("Follow how your starting idea develops through the selected song bars.")
    for limitation in result.limitations:
        st.info(limitation)
    index = st.selectbox("Study a phrase", range(len(result.phrases)),
             format_func=lambda i: f"{result.phrases[i].start}–{result.phrases[i].end} · {result.phrases[i].role}", key=prefix + "_phrase")
    phrase = result.phrases[index]
    if any(p.role == "independent" for p in result.phrases):
        st.info("Play the written opening, then improvise over the chord-only bars. The empty measures have no supplied melody; the backing continues. Select the independent passage in Study a phrase for its challenge.")
    from song_coach_projection import display_boundary
    st.caption(display_boundary(ctx,phrase.boundary_reason))
    audio_prepared=render_playback(st, session, ctx, result, phrase, prefix)
    if st.checkbox("Show complete sheet music", value=True, key=prefix + "_complete_score"):
        from song_coach_development import DevelopedPhrase
        events = tuple(replace(e, measure=e.measure + p.start - result.start) for p in result.phrases for e in p.events)
        score_start, score_end = result.start, result.end
        page_size, initial_page = 0, None
        if result.end - result.start + 1 > 8:
            layout = st.radio("Sheet music view", ["Complete passage", "8-bar pages", "16-bar pages"],
                              horizontal=True, key=prefix + "_score_layout")
            if layout != "Complete passage":
                size = 8 if layout == "8-bar pages" else 16
                pages = [(a, min(a + size - 1, result.end)) for a in range(result.start, result.end + 1, size)]
                score_start, score_end = st.selectbox("Score page", pages,
                    format_func=lambda p: f"Bars {p[0]}–{p[1]}", key=prefix + "_score_page_" + str(size))
                following = st.checkbox("Follow playback automatically",value=True,key=prefix+"_score_follow")
                if following:
                    page_size, initial_page = size, score_start
                    score_start, score_end = result.start,result.end
                else:
                    events = tuple(replace(e, measure=e.measure - (score_start - result.start)) for e in events
                                   if score_start - result.start <= e.measure <= score_end - result.start)
                st.caption("Score pages change only what is displayed. Complete-passage playback continues across every selected bar.")
        complete = DevelopedPhrase(score_start, score_end, "connected", "", events, (), "")
        _notation(st, ctx, complete, title=f"{ctx.song_title} - bars {score_start}-{score_end}",
                  page_bars=page_size,follow_id=result.content_signature,initial_start=initial_page,
                  independent_ranges=[(p.start,p.end) for p in result.phrases if p.role=="independent"],
                  continuation_start=original.end+1 if result.end>original.end else None)
    else:
        _notation(st, ctx, phrase, title=f"{ctx.song_title} - bars {phrase.start}-{phrase.end}", follow_id=result.content_signature)
    with st.expander("Practice Tips", expanded=False):
        st.write(f"1. Listen to the Starting Musical Idea above. {practice_verb(ctx.instrument)} its rhythm and name one feature you want to keep.")
        st.write("2. Practice the new rhythm on one pitch. Feel how the rhythm fits the groove before choosing which notes to land on.")
        from song_coach_rhythm_reference import rhythm_reference
        from song_coach_settings import current_tempo
        teaching_bpm = current_tempo(session, ctx.bpm or 100)
        scaffold, rhythm_instruction = rhythm_reference(session,ctx,phrase,result.instrument,level,result.written_offset)
        st.caption(rhythm_instruction)
        if st.button("Practice the Rhythm", icon=semantic_action_icon("rhythm"), key=prefix + "_scaffold_prepare"):
            from song_coach_development_audio import demonstration
            try:
                clip = demonstration(ctx, scaffold, groove=result.groove, bpm=teaching_bpm,
                                     mode="Melody", level=level,instrument=result.instrument)
                session["_song_coach_scaffold"] = {"key": (result.signature, result.content_signature, phrase.start, phrase.end, teaching_bpm, result.instrument, ctx.concert_key,RENDERER_VERSION), "wav": clip.wav}
            except ValueError as exc:
                st.info(str(exc))
        scaffold_audio = session.get("_song_coach_scaffold", {})
        if scaffold_audio.get("key") == (result.signature, result.content_signature, phrase.start, phrase.end, teaching_bpm, result.instrument, ctx.concert_key,RENDERER_VERSION):
            st.audio(scaffold_audio["wav"], format="audio/wav")
        st.write("3. Choose the ending before filling the phrase. Hear where the example lands on each new chord, then invent a different route to the same arrival.")
        if st.button("Hear the Landing Notes", icon=semantic_action_icon("play"), key=prefix + "_arrivals_prepare"):
            from song_coach_development_audio import demonstration
            from song_coach_scope import harmony_events
            tokens = [b.chord for b in form_bars(ctx)[phrase.start - 1:phrase.end]]
            timeline = harmony_events(tokens, meter=ctx.meter)
            beats = float(harmony_events(["C"], meter=ctx.meter)[0].beats)
            arrivals = {round(h.start_beat, 7) for h in timeline if h.chord}
            arrival_phrase = replace(phrase, events=tuple(
                e if round(e.measure * beats + e.beat, 7) in arrivals else
                replace(e, is_rest=True, midi=None, pitch=None, tone_role="rest", slur="")
                for e in phrase.events))
            try:
                clip = demonstration(ctx, arrival_phrase, groove=result.groove, bpm=teaching_bpm,
                                     mode="Melody", level=level,instrument=result.instrument)
                session["_song_coach_arrivals"] = {"key": (result.signature, result.content_signature, phrase.start, phrase.end, teaching_bpm, result.instrument, ctx.concert_key,RENDERER_VERSION), "wav": clip.wav}
            except ValueError as exc:
                st.info(str(exc))
        arrival_audio = session.get("_song_coach_arrivals", {})
        if arrival_audio.get("key") == (result.signature, result.content_signature, phrase.start, phrase.end, teaching_bpm, result.instrument, ctx.concert_key,RENDERER_VERSION):
            st.audio(arrival_audio["wav"], format="audio/wav")
            st.caption(f"Hear only the example's notes where a new chord begins. A silent arrival stays silent. {practice_verb(ctx.instrument)} these landing notes, then invent your own connections.")
        if phrase.role == "contrast":
            st.write("This new section contrasts with the opening. Compare its rhythm and contour, then plan where your opening idea should return.")
        st.write("4. Try your own version with backing only. Keep the opening rhythm or contour, change the ending, and listen for its arrival on the next chord.")
        from song_coach_projection import display_challenge
        st.info(instrument_instruction(display_challenge(session,ctx,phrase), ctx.instrument))
    st.caption("Note explanations follow the displayed notation key; audio remains at concert pitch.")
    with st.expander("Musical details", expanded=False):
        from song_coach_projection import display_decisions
        for decision in display_decisions(session,ctx,phrase):
            st.write(decision)
    from song_coach_projection import display_challenge
    st.info(instrument_instruction(display_challenge(session,ctx,phrase), ctx.instrument))
    with st.expander("The musical path across this passage"):
        for phrase in result.phrases:
            st.write(f"Bars {phrase.start}–{phrase.end}: {phrase.role} · {display_boundary(ctx,phrase.boundary_reason)}")
    if audio_prepared is True:
        # Mount every score widget before rerunning. An early rerun inside the
        # player lets Streamlit clean up the later page/follow widget state.
        st.rerun()


def render_playback(st, session, ctx, result, phrase, prefix):
    prepared=False
    from song_coach_controls import selection_buttons
    with st.container(border=True):
        from song_coach_development_audio import demonstration, form_demonstration
        from song_coach_player import player_html
        from song_coach_ui import projectors
        import streamlit.components.v1 as components
        heard = selection_buttons(st, session, "Playback", ["Melody and backing", "Backing only", "Melody only"], key=prefix + "_audio_choice")
        mode = {"Backing only": "Backing", "Melody only": "Melody"}.get(heard, heard)
        from song_coach_settings import current_tempo, tempo_changed
        canonical_bpm = current_tempo(session, ctx.bpm or 100)
        from active_song_transition import active_song_activation_epoch
        tempo_key = f"{prefix}_audio_bpm_{active_song_activation_epoch(session)}_{canonical_bpm}"
        # A retained/restored widget token is a projection, never tempo authority.
        # Callbacks run first, so intentional edits already reached the canon.
        session[tempo_key]=canonical_bpm
        from music_feature_icons import semantic_field_icon
        tempo_col, repeat_col = st.columns([3, 2])
        with tempo_col:
            bpm = st.slider(f"{semantic_field_icon('bpm')} Tempo", 20, 240, value=canonical_bpm, key=tempo_key, on_change=tempo_changed, args=(session, tempo_key, ctx))
        if session.get("_song_coach_tempo_error"):
            st.warning(session.pop("_song_coach_tempo_error"))
        melody_gain, backing_gain = .55, .65
        with repeat_col:
            repeats = st.selectbox(f"{semantic_field_icon('repeats')} Repeats", [1, 2, 4, 8, 10], index=1, format_func=lambda n: "Once" if n == 1 else "Twice" if n == 2 else f"{n} times", key=prefix + "_repeats")
        connected = st.checkbox("Play the complete selected passage", value=True, key=prefix + "_audio_connected")
        playing_start, playing_end = (result.start, result.end) if connected else (phrase.start, phrase.end)
        from song_coach_instrument_audio import RENDERER_VERSION,sound_label
        st.caption("Melody sound: "+sound_label(result.instrument))
        clip_key = f"{RENDERER_VERSION}|{result.signature}|{result.content_signature}|{playing_start}|{playing_end}|{mode}|{bpm}|{melody_gain}|{backing_gain}|{connected}"
        from dataclasses import replace
        from types import SimpleNamespace
        from song_coach_backing import PracticeLoop, loop_request, loop_events, LOOP_SAMPLE_RATE
        from song_coach_scope import bar_seconds
        from song_coach_transport import render_transport
        playing_start, playing_end = (result.start, result.end) if connected else (phrase.start, phrase.end)
        tokens = tuple(b.chord for b in form_bars(ctx)[playing_start-1:playing_end])
        scope = SimpleNamespace(bars=tokens, key_center=ctx.concert_key, meter=ctx.meter, section_label="Coaching",
                                start_bar=playing_start, end_bar=playing_end)
        request = loop_request(ctx, scope, start_bar=playing_start, end_bar=playing_end,
                               bpm=bpm, style=result.groove, level=result.level)
        seconds = bar_seconds(bpm, ctx.meter)
        stub = PracticeLoop(request, b"", LOOP_SAMPLE_RATE, seconds,
                            seconds * len(tokens), loop_events(request), 1)
        cache = session.setdefault("_song_coach_audio_cache", {})
        cached_audio = cache.pop(clip_key,None)
        if cached_audio is not None:
            cache[clip_key]=cached_audio  # keep the most recently practiced variants
        audio = cached_audio or session.get("_song_coach_development_audio")
        ready = isinstance(audio, dict) and audio.get("key") == clip_key
        revision = clip_key + "|repeats=" + str(repeats)
        transport_token = prefix + "_transport_revision"
        previous_revision, update_seq = session.get(transport_token, (None, 0))
        if previous_revision != revision:
            update_seq += 1
            session[transport_token] = (revision, update_seq)
        tempo_identity = f"{result.signature}|{result.content_signature}|{playing_start}|{playing_end}|{mode}|{melody_gain}|{backing_gain}|{connected}|{repeats}"
        error_key = "_song_coach_transport_error"
        previous_error = session.get(error_key, {})
        error = previous_error.get("message", "") if previous_error.get("revision") == revision else ""
        action = render_transport(audio["loop"] if ready else stub, revision=revision, repeats=repeats,
            chord_label=projectors(ctx)[1], style=result.groove, key=prefix + "_transport", error=error,follow_id=result.content_signature,tempo_identity=tempo_identity,update_seq=update_seq)
        if isinstance(action, dict) and action.get("revision") == revision and not ready:
            action_id = (revision, action.get("nonce"))
            if session.get("_song_coach_transport_handled") != action_id:
                session["_song_coach_transport_handled"] = action_id
                try:
                    with st.spinner("Preparing practice audio..."):
                        if connected:
                            loop = form_demonstration(ctx, result, bpm=bpm, mode=mode,
                                                      melody_gain=melody_gain, backing_gain=backing_gain)
                        else:
                            loop = demonstration(ctx, phrase, groove=result.groove, bpm=bpm, mode=mode,
                                                 level=result.level, melody_gain=melody_gain, backing_gain=backing_gain,instrument=result.instrument)
                    session["_song_coach_development_audio"] = {"key": clip_key, "loop": loop}
                    cache.pop(clip_key, None)
                    cache[clip_key] = session["_song_coach_development_audio"]
                    while len(cache)>3 or sum(len(v["loop"].wav) for v in cache.values())>64*1024*1024:
                        cache.pop(next(iter(cache)))
                    session.pop(error_key, None)
                except ValueError as exc:
                    session[error_key] = {"revision": revision, "message": str(exc)}
                except Exception:
                    import logging
                    logging.getLogger(__name__).exception("Song-aware audio preparation failed")
                    session[error_key] = {"revision": revision, "message": "Practice audio could not be prepared. Please try Play again."}
                prepared=True
        playing_start, playing_end = (result.start, result.end) if connected else (phrase.start, phrase.end)
        st.caption(f"Bars {playing_start}-{playing_end} | {repeats} repeat{'s' if repeats != 1 else ''}. The player shows the current repeat. Sheet music stays visible in either playback mode.")
    return prepared
