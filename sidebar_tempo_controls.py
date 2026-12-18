"""Small active-song tempo commands; values live only in canonical song state."""
from song_visit_bpm import active_song_own_bpm, practice_tempo
from songs.bpm_state import BACKING_BPM_MIN, BACKING_BPM_MAX


def current_bpm(session):
    return int(practice_tempo(session, active_song_own_bpm(session)) or 0)


def adjust_tempo(session, delta, *, on_backing_change=None):
    if delta not in (-5, 5):
        raise ValueError("Tempo steps must be minus or plus five.")
    current = current_bpm(session)
    if current <= 0:
        return
    bpm = max(BACKING_BPM_MIN, min(BACKING_BPM_MAX, current + delta))
    if bpm == current:
        return
    # Same canonical writer as Coaching's main tempo slider. This explicitly
    # records the current visit before projecting Backing controls, including
    # when a separate Mission/Jam currently owns Backing's transport.
    from song_coach_settings import change_tempo
    from song_visit_bpm import backing_plays_the_active_song
    change_tempo(session, bpm)
    if backing_plays_the_active_song(session):
        # The regular Backing slider's domain pathway and safe settings-change
        # callback. Recording/upload/project audio is deliberately untouched.
        from types import SimpleNamespace
        from songs.playback_defaults import sync_backing_bpm_from_slider
        sync_backing_bpm_from_slider(SimpleNamespace(session_state=session), slider_bpm=bpm)
        if on_backing_change is not None:
            on_backing_change()


def render_tempo_header(target, session, label, on_adjust):
    from music_feature_icons import semantic_field_icon
    bpm = current_bpm(session)
    import streamlit as st
    import html
    # Style-only HTML uses Streamlit's event container, so injecting CSS does
    # not add a blank row between the Original Key and Practice Key.
    st.html("""<style>
    .st-key-sidebar_original_key {margin-top:12px;margin-bottom:4px}
    .st-key-sidebar_original_key .ui-sidebar-key-caption {font-size:15px;line-height:1.3;margin:0}
    .st-key-sidebar_song_tempo {margin-bottom:0}
    .st-key-sidebar_song_tempo [data-testid="stHorizontalBlock"] {
      display:grid!important;grid-template-columns:minmax(0,1fr) 24px max-content 24px;
      gap:3px!important;align-items:center}
    .st-key-sidebar_song_tempo [data-testid="stColumn"] {min-width:0!important;width:auto!important}
    .st-key-sidebar_song_tempo .sidebar-practice-key-label {font-size:15px;font-weight:600;line-height:1.25;margin:0}
    .st-key-sidebar_song_tempo .sidebar-bpm-value {font-size:13px;font-weight:600;white-space:nowrap;line-height:1.1;margin:0}
    .st-key-sidebar_song_tempo button {min-height:24px;height:24px;min-width:24px;width:24px;
      padding:0!important;border-color:transparent;background:transparent;box-shadow:none}
    .st-key-sidebar_song_tempo button p {font-size:11px;line-height:1;margin:0;font-weight:400}
    .st-key-sidebar_song_tempo button:hover {background:rgba(128,128,128,.12)}
    </style>""")
    with target.container(key="sidebar_song_tempo"):
        text,minus,tempo,plus=st.columns([1,1,1,1],gap=None,vertical_alignment="center")
        text.markdown(f'<p class="sidebar-practice-key-label">{html.escape(label)}</p>',unsafe_allow_html=True)
        tempo.markdown(f'<p class="sidebar-bpm-value">{semantic_field_icon("bpm")} {bpm}</p>' if bpm else "",unsafe_allow_html=True)
        minus.button("\u22125",key="sidebar_bpm_minus",help="Decrease active song tempo by 5 BPM",disabled=bpm<=BACKING_BPM_MIN,on_click=on_adjust,args=(-5,),use_container_width=True)
        plus.button("+5",key="sidebar_bpm_plus",help="Increase active song tempo by 5 BPM",disabled=bpm<=0 or bpm>=BACKING_BPM_MAX,on_click=on_adjust,args=(5,),use_container_width=True)
