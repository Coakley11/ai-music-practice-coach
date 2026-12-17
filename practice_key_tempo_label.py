"""Compact read-only key/tempo label; no additional sidebar control or state."""
def practice_key_tempo_label(session, label):
    from song_visit_bpm import active_song_own_bpm, practice_tempo
    from music_feature_icons import semantic_field_icon
    own = active_song_own_bpm(session)
    bpm = practice_tempo(session, own)
    return f"{label}  {semantic_field_icon('bpm')} {bpm}" if bpm > 0 else label
