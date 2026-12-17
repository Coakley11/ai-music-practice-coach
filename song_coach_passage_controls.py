"""One authoritative range, with separate form-section and free-range selectors."""
import hashlib
from song_coach_form import form_bars, section_passages, minimum_passage, default_range, passage_allowed


def first_choice(choices, minimum):
    """The section to open with: a full-length one that is not just the way in or out of the song."""
    edge=('intro','outro','ending','coda','tag','pickup')
    size=lambda c:c[1]-c[0]+1
    sections=[c for c in choices if c[2]!='Entire Song']
    body=[c for c in sections if not str(c[2]).strip().lower().startswith(edge)]
    return (next((c for c in body if size(c)>=minimum),None)            # a section as long as this level asks for
            or next((c for c in body if size(c)>=8),None)               # else the first real eight bars
            or next((c for c in choices if c[2]=='Entire Song'),None)
            or max(choices,key=size))


def render_passage(st, session, ctx, level, prefix, initial_range=None):
    total=len(form_bars(ctx));minimum=minimum_passage(level)
    token=hashlib.sha256((ctx.identity+ctx.fingerprint+level).encode()).hexdigest()[:12]
    key=prefix+'_range_'+token
    pending=session.pop(prefix+'_pending_range',None)
    mode_key=key+'_mode';first_key=key+'_from';last_key=key+'_to'
    if mode_key not in session and initial_range:
        a,b=initial_range
        if passage_allowed(a,b,level,ctx):
            matching=next(((p.start,p.end,p.label) for p in section_passages(ctx) if (p.start,p.end)==(a,b)),None)
            session[mode_key]='Select a Song Section' if matching else 'Select a Custom Bar Range'
            session[first_key],session[last_key]=a,b
            if matching:
                session[key+'_section']=matching
    if pending:
        session[mode_key]='Select a Custom Bar Range'
        session[first_key],session[last_key]=pending
    mode=st.radio('Passage selection',['Select a Song Section','Select a Custom Bar Range'],key=mode_key,horizontal=True)
    sections=[p for p in section_passages(ctx) if passage_allowed(p.start,p.end,level,ctx)]
    if mode=='Select a Song Section':
        choices=[(p.start,p.end,p.label) for p in sections]+[(1,total,'Entire Song')]
        if session.get(key+'_section') not in choices:
            session[key+'_section']=first_choice(choices,minimum)
        selected=st.selectbox('Song section',choices,format_func=lambda p:f'{p[2]} - Bars {p[0]}-{p[1]}',key=key+'_section')
        first,last=selected[:2]
        # Section mode is exact. These are read-only projections, never competing
        # editable widgets whose retained values can override the section.
        session[first_key]=first;session[last_key]=last
        a,b=st.columns(2)
        a.number_input('From song bar',1,total,value=first,key=first_key,disabled=True)
        b.number_input('Through song bar',1,total,value=last,key=last_key,disabled=True)
    else:
        initial=session.get(prefix+'_selected_range') or default_range(ctx,level)
        # Custom selections may also name an exact short Advanced section;
        # reject arbitrary short ranges below rather than silently expanding them.
        first=max(1,min(total,int(session.get(first_key,initial[0]))))
        session[first_key]=first
        a,b=st.columns(2)
        first=int(a.number_input('From song bar',1,total,value=first,key=first_key))
        last=max(first,min(total,int(session.get(last_key,initial[1]))))
        session[last_key]=last
        last=int(b.number_input('Through song bar',first,total,value=last,key=last_key))
    if not passage_allowed(first,last,level,ctx):
        st.info('Choose a longer passage or a complete Advanced song section.')
        return 0,0
    session[prefix+'_selected_range']=(first,last)
    st.caption(f'{level}: at least {minimum} bars' + (' or one complete song section' if level == 'Advanced' else '') + f'. Selected song bars {first}-{last}.')
    return first,last
