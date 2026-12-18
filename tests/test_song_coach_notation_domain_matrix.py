"""Read/write boundaries: continuation, notation, teaching and sounding events."""
from dataclasses import replace
from types import SimpleNamespace
import pytest

from tests.test_song_coach_development import context, build
from song_coach_projection import project_events, display_boundary
from song_coach_development_ui import _notation


@pytest.mark.parametrize('instrument,chart,kind,capo,shift', [
    ('Piano','Bm','',False,0),
    ('Clarinet','C#m','Bb Clarinet',False,2),
    ('Saxophone','C#m','Tenor saxophone (Bb)',False,14),
    ('Saxophone','Abm','Alto saxophone (Eb)',False,9),
    ('Saxophone','Abm','Baritone saxophone (Eb)',False,21),
    ('Guitar','Am','',True,10),
])
def test_continuation_score_projects_once_and_audio_receives_concert_events(monkeypatch,instrument,chart,kind,capo,shift):
    import song_coach_ui
    import improvisation_intelligence_ui
    import song_coach_development_audio as audio
    import song_coach_instrument_audio
    from song_coach_development import DevelopedPhrase
    monkeypatch.setattr(song_coach_ui,'_transposing_type',lambda s,c:kind)
    ctx=replace(context(),instrument=instrument,chart_key=chart)
    first=build(ctx,end=8,instrument=instrument)
    result=build(ctx,end=16,instrument=instrument,previous=first)
    assert result.phrases[:len(first.phrases)]==first.phrases
    events=tuple(replace(e,measure=e.measure+p.start-1) for p in result.phrases for e in p.events)
    complete=DevelopedPhrase(1,16,'connected','',events,(),'')
    original=result.to_dict()
    session={'guitar_capo_enabled':capo}
    shown=project_events(session,ctx,events)
    assert [(a.midi+shift,b.midi) for a,b in zip(events,shown) if not a.is_rest]==[(b.midi,b.midi) for b in shown if not b.is_rest]
    score=[]
    monkeypatch.setattr(improvisation_intelligence_ui,'_render_motif_sheet_music',lambda st,abc,**kw:score.append((abc,kw)))
    # A canonical tempo-only change redraws score pages, retaining the music.
    monkeypatch.setattr('song_coach_settings.current_tempo',lambda s,d:109)
    st=SimpleNamespace(session_state=session,code=lambda *a,**k:None,info=lambda m:pytest.fail(m))
    _notation(st,ctx,complete,title='Connected phrase',page_bars=8,follow_id=result.content_signature)
    abc,options=score[0]
    assert 'Q:1/4=109' in abc
    assert 'K:'+chart in abc
    pages=options['score_follow']['pages']
    assert [(p['start'],p['end']) for p in pages]==[(1,8),(9,16)]
    assert all('Q:1/4=109' in p['abc'] for p in pages)
    assert all('K:'+chart in p['abc'] for p in pages)
    # Exercise the real full-form adapter but spy only on the shared synth input.
    sounding=[]
    def mix(bed,notes,**kwargs):
        sounding.extend(notes)
        assert kwargs['bpm']==109
        assert kwargs['instrument']==result.instrument
        return bed
    monkeypatch.setattr(song_coach_instrument_audio,'mix_notated_melody',mix)
    clip=audio.form_demonstration(ctx,result,bpm=109,mode='Melody')
    assert [e['midi'] for e in sounding if not e['is_rest']]==[e.midi for e in events if not e.is_rest]
    assert clip.request.concert_key=='Bm'
    assert result.to_dict()==original


def test_harmonic_boundary_uses_notation_chords():
    ctx=replace(context(),chart_key='C#m')
    assert display_boundary(ctx,'Harmonic resolution: F#7 to Bm')=='Harmonic resolution: G#7 to C#m'
    assert display_boundary(ctx,'Chart section boundary')=='Chart section boundary'
