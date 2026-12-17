import copy
from dataclasses import replace
import pytest
from song_coach_context import build_song_coach_context
from song_coach_development import build_development,check_saved_development
from song_coach_idea import capture_idea

FOCUSES=["Motif Development","Melodic Development","Interval Development: Thirds","Pattern Development: Rise, rise, fall"]


def examples(level,groove):
    ctx=build_song_coach_context(identity="custom|focus-review",source_kind="custom",
        concert_sections={"A":["Dm7","G7","Cmaj7","Cmaj7"]*2,"B":["Dm7","G7","Cmaj7","Cmaj7"]*2},
        concert_key="C",instrument="Piano",bpm=100)
    idea=capture_idea("motif",{"midi":[60,64,62,67],"rhythm_events":[{"on":i*.5,"dur":.5,"n":i} for i in range(4)]},title="Same opening",key="C")
    return ctx,idea,{f:build_development(ctx,start=1,end=8,level=level,focus=f,groove=groove,idea=idea) for f in FOCUSES}


@pytest.mark.parametrize("level",["Intermediate","Advanced"])
@pytest.mark.parametrize("groove",["Jazz swing","Bossa nova","Ballad"])
def test_same_idea_has_distinct_musical_objectives_and_immutable_continuations(level,groove):
    ctx,idea,results=examples(level,groove)
    original=copy.deepcopy(idea.to_dict())
    def attacks(result):return [e for p in result.phrases for e in p.events if not e.is_rest]
    def rhythm(result):return [(e.measure,e.beat,e.duration_beats,e.is_rest) for p in result.phrases for e in p.events]
    assert rhythm(results["Melodic Development"])!=rhythm(results["Motif Development"])
    melodic=attacks(results["Melodic Development"])
    assert any(e.duration_beats>=1 for e in melodic)
    if groove=="Ballad":assert any(e.duration_beats>=2 for e in melodic)
    interval=attacks(results[FOCUSES[2]])
    assert sum(abs(b.midi-a.midi) in (3,4) for a,b in zip(interval,interval[1:]))>=4
    pattern=attacks(results[FOCUSES[3]])
    contour=[(b.midi>a.midi)-(b.midi<a.midi) for a,b in zip(pattern,pattern[1:])]
    assert sum(contour[i:i+3]==[1,1,-1] for i in range(len(contour)-2))>=2
    assert [e.midi for e in interval]!=[e.midi for e in pattern]
    for focus,first in results.items():
        check_saved_development(first,ctx,idea)
        second=build_development(ctx,start=1,end=16,level=level,focus=focus,groove=groove,idea=idea,previous=first)
        assert second.phrases[:len(first.phrases)]==first.phrases
    assert idea.to_dict()==original
