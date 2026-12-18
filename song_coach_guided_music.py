"""Guided lessons use the same musical development, notation and audio engines."""
from dataclasses import replace


def guided_form_ranges(ctx, scope):
    """Map a grouped lesson section onto real occurrences in the played form."""
    from song_coach_form import form_bars
    bars = form_bars(ctx)
    if scope.section_id == "song-form":
        return [(scope.start_bar,scope.end_bar)]
    names = set(scope.names or (scope.section_label,))
    result = []
    for bar in bars:
        if bar.section not in names or bar.local_bar != scope.start_bar:
            continue
        end = bar.number + len(scope.bars) - 1
        selected = bars[bar.number-1:end]
        if (len(selected) == len(scope.bars) and all(b.section == bar.section and b.occurrence == bar.occurrence for b in selected)
                and tuple(b.chord for b in selected) == tuple(scope.bars)):
            result.append((bar.number, end))
    return result


def render_guided_music(st, session, ctx, rec):
    from song_coach_development import build_development
    from song_coach_development_ui import _notation, render_playback, generation_instrument
    from song_coach_plan import FOCUS_LABELS
    from song_coach_settings import effective_groove
    scope, plan = rec.scope, rec.plan
    ranges = guided_form_ranges(ctx, scope)
    if not ranges:
        st.info("This lesson passage could not be located in the played song form. Re-select the section before continuing.")
        return
    selected = ranges[0]
    if len(ranges) > 1:
        selected = st.selectbox("Guided passage occurrence", ranges,
            format_func=lambda r: f"Song bars {r[0]}–{r[1]}", key="song_coach_guided_occurrence_"+plan.plan_id)
    first, last = selected
    groove = effective_groove(session, ctx)
    instrument, offset = generation_instrument(session, ctx)
    from song_coach_idea import MusicalIdea
    idea = MusicalIdea.from_dict(rec.state.idea) if rec.state.idea else None
    if idea and idea.song_identity and idea.song_identity != ctx.identity:
        # Sent while another song was open: it stays saved for "Develop an idea", and never shapes this song's
        # guided lesson without the musician asking for it here.
        idea = None
    if idea:
        st.caption(f"Built on your starting idea: {idea.title}. You can clear it under \u201cDevelop an idea through the song\u201d.")
    key = (plan.plan_id, groove, ctx.projection_fingerprint, first, last, idea.idea_id if idea else "")
    cache = session.get("_song_coach_guided_music")
    if not cache or cache[0] != key:
        try:
            music = build_development(ctx, start=first, end=last, level=plan.level,
                focus=FOCUS_LABELS[plan.focus], groove=groove, instrument=instrument,
                written_offset=offset, idea=idea)
        except ValueError as exc:
            st.info(str(exc))
            return
        session["_song_coach_guided_music"] = (key, music, music)
    else:
        music = cache[1]
    from song_coach_continuation import original_passage
    try:
        original = cache[2] if cache and cache[0] == key and len(cache)>2 else original_passage(music,last-first+1)
    except ValueError as exc:
        st.info(str(exc))
        return
    from song_coach_form import continuation_end
    next_end = continuation_end(ctx, original.end, plan.level, length=last-first+1)
    if next_end is not None:
        from studio_page_state import CREATIVE_TOOL_ICONS
        left,right=st.columns(2)
        st.caption(f"Keep song bars {original.start}-{original.end}; choose a challenge for bars {original.end+1}-{next_end}.")
        with left:
            learn=st.button("Learn the Next Phrase",icon=CREATIVE_TOOL_ICONS["Song-Aware Coaching"],key="song_coach_guided_continue_"+plan.plan_id)
        with right:
            independent=st.button("Try It Yourself",icon=CREATIVE_TOOL_ICONS["Song-Aware Coaching"],key="song_coach_guided_independent_"+plan.plan_id)
        if learn or independent:
            try:
                if independent:
                    from song_coach_development import independent_continuation
                    music=independent_continuation(ctx,original,end=next_end,idea=idea)
                else:
                    music = build_development(ctx, start=original.start, end=next_end, level=plan.level,
                        focus=FOCUS_LABELS[plan.focus], groove=groove, instrument=instrument,
                        written_offset=offset, idea=idea, previous=original)
                session["_song_coach_guided_music"] = (key, music, original)
            except ValueError as exc:
                st.info(str(exc))
    from song_coach_development import DevelopedPhrase
    events = tuple(replace(e, measure=e.measure+p.start-music.start) for p in music.phrases for e in p.events)
    complete = DevelopedPhrase(music.start,music.end,"connected","",events,(),"")
    audio_prepared=render_playback(st, session, ctx, music, complete, "song_coach_guided_"+plan.plan_id)
    follow = music.end-music.start+1 > 8 and st.checkbox("Follow playback in 8-bar score pages",value=True,key="song_coach_guided_follow_"+plan.plan_id)
    _notation(st, ctx, complete, title=f"{ctx.song_title}: song bars {music.start}-{music.end}",
        page_bars=8 if follow else 0,follow_id=music.content_signature,
        independent_ranges=[(p.start,p.end) for p in music.phrases if p.role=="independent"],
        continuation_start=original.end+1 if music.end>original.end else None)
    if any(p.role=="independent" for p in music.phrases):
        st.info("Play the written opening, then develop the idea yourself over the chord-only bars. Empty measures mark space for your improvisation; the backing continues.")
    st.caption("The written opening is retained when you continue. Both passages play together over one continuous backing track; bar positions follow the played song form.")
    with st.expander("Musical decisions in this example"):
        from song_coach_projection import display_decisions
        for phrase in music.phrases:
            for decision in display_decisions(session,ctx,phrase):
                st.write(decision)
    if audio_prepared is True:
        st.rerun()
