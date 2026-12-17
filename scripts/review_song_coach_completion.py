"""Reproducible listening candidates, never an automated musical verdict."""
import json
from dataclasses import replace
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from song_catalog.catalog import curated_song_records
from song_coach_context import build_song_coach_context
from song_coach_development import build_development
from song_coach_development_audio import form_demonstration,original_demonstration
from song_coach_development_notation import development_abc
from song_coach_form import form_bars
from song_coach_idea import capture_idea
from song_coach_projection import project_events
from song_coach_ui import projectors


def main():
    out=Path(__file__).parent/'evidence-song-coach-development'/'completion-v10'
    out.mkdir(exist_ok=True)
    idea=capture_idea('motif',{'midi':[62,65,64,62],'rhythm_events':[
        {'on':0,'dur':.5,'n':0},{'on':.5,'dur':.5,'n':1},{'on':1,'dur':1,'n':2},
        {'on':2,'dur':1,'n':3},{'on':3,'dur':1,'rest':True}]},title='Rise, turn, return',key='Dm')
    (out/'original.json').write_text(json.dumps(idea.to_dict(),indent=2),encoding='utf-8')
    (out/'original-literal-dm.wav').write_bytes(original_demonstration(idea,bpm=100))
    cases=[('Autumn Leaves','Jazz swing','Intermediate','Piano',120,0),
           ('Blue Bossa','Bossa nova','Intermediate','Flute',124,0),
           ('Confirmation','Samba','Advanced','Saxophone',168,14),
           ('Autumn Leaves','Ballad','Advanced','Flute',72,0),
           ('Blue Bossa','Funk groove','Advanced','Piano',108,0),
           ('Blue Bossa','Pop groove','Intermediate','Piano',108,0)]
    rows=[]
    for index,(title,groove,level,instrument,bpm,offset) in enumerate(cases,1):
        r=next(r for r in curated_song_records() if r['title']==title)
        chart='G' if offset else r['key']
        if offset:
            assert r['key']=='F','Update this explicit tenor review key if the catalog changes.'
        ctx=build_song_coach_context(identity='catalog|'+title,source_kind='catalog',record=r,
            concert_sections=r['sections'],concert_key=r['key'],chart_key=chart,section_order=r.get('section_order'),
            meter='4/4',bpm=bpm,instrument=instrument)
        voice='Tenor saxophone (Bb)' if offset else instrument
        kwargs=dict(start=1,level=level,focus='Melodic Phrasing',groove=groove,instrument=voice,written_offset=offset,idea=idea)
        first=build_development(ctx,end=8,**kwargs)
        music=build_development(ctx,end=16,previous=first,**kwargs)
        assert music.phrases[:len(first.phrases)]==first.phrases
        stem=str(index)+'-'+title.lower().replace(' ','-')+'-'+groove.lower().replace(' ','-')
        events=tuple(replace(e,measure=e.measure+p.start-1) for p in music.phrases for e in p.events)
        session={'selected_transposing_instrument':'Tenor saxophone (Bb)'} if offset else {}
        shown=project_events(session,ctx,events)
        chords=[projectors(ctx)[1](b.chord) for b in form_bars(ctx)[:16]]
        (out/(stem+'.abc')).write_text(development_abc([e.to_dict() for e in shown],chords,key=chart,meter='4/4',bpm=bpm,title=title+' - '+groove,clef='treble'),encoding='utf-8')
        (out/(stem+'.json')).write_text(json.dumps(music.to_dict(),indent=2),encoding='utf-8')
        (out/(stem+'-source-current-key.wav')).write_bytes(original_demonstration(idea,bpm=bpm,target_key=ctx.concert_key))
        row=dict(song=title,groove=groove,level=level,instrument=voice,bpm=bpm,concert_key=ctx.concert_key,notation_key=chart,
            bars=16,opening_preserved=True,attacks=sum(not e.is_rest for e in events),file=stem)
        try:
            clip=form_demonstration(ctx,music,bpm=bpm,mode='Melody and backing')
            row['mode']='melody and backing'
        except ValueError as exc:
            row['backing_refusal']=str(exc)
            clip=form_demonstration(ctx,music,bpm=bpm,mode='Melody')
            row['mode']='melody only'
        (out/(stem+'.wav')).write_bytes(clip.wav)
        rows.append(row)
    (out/'manifest.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    (out/'README.txt').write_text('One immutable starting idea across actual catalog songs and grooves. Each 16-bar example preserves its first eight bars exactly. Scores use the stated notation key; audio uses the concert key. Original-literal-dm is unchanged. Source-current-key clips transpose that original once. Generic synth timbres; no browser recording, count-in recording, or human musical assessment. Confirmation has split-bar harmony: backing refusal is recorded, never hidden by a mismatched accompaniment.',encoding='utf-8')
    print(json.dumps(rows,indent=2))


if __name__=='__main__':main()
