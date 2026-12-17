"""Keyed frontend for the shared coaching transport; audio stays ephemeral."""
from pathlib import Path
import streamlit.components.v1 as components

_component = components.declare_component("song_coach_transport", path=str(Path(__file__).parent / "static" / "song_coach_transport"))


def render_transport(loop, *, revision, repeats, chord_label, style, key, error="", follow_id="", tempo_identity="", update_seq=0):
    from song_coach_player import player_html
    payload={}
    document=player_html(loop,chord_label=chord_label,style_label=style,repeat_count=repeats,
        count_in=True,deferred=True,revision=revision,payload=payload,follow_id=follow_id,tempo_identity=tempo_identity,update_seq=update_seq)
    return _component(document=document,config=payload["config"],audio=payload["audio"],error=error,key=key,default=None)
