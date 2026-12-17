from dataclasses import replace
import copy
import pytest
from song_coach_context import build_song_coach_context
from song_coach_idea import capture_idea,mission_constraints
from song_coach_development import build_development,check_saved_development
from song_coach_mission_pentatonic import collection

LABEL="Improvise using a pentatonic scale that fits the chord"

@pytest.mark.parametrize("origin",["single","span"])
@pytest.mark.parametrize("level",["Intermediate","Advanced"])
def test_pentatonic_mission_preserves_objective_through_continuation_and_rejects_wrong_notes(origin,level):
    ctx=build_song_coach_context(identity="custom|pentatonic",source_kind="custom",
        concert_sections={"A":["Dm7","G7","Cmaj7","Cmaj7"]*2,"B":["Dm7","G7","Cmaj7","Cmaj7"]*2},
        concert_key="C",instrument="Piano",bpm=100)
    raw={"mission_id":"pentatonic_per_chord"} if origin=="span" else {}
    raw.update(motif={"midi":[60,62,64,67],"rhythm_events":[{"on":i*.5,"dur":.5,"n":i} for i in range(4)]})
    idea=capture_idea("mission",raw,title=LABEL,objective=LABEL,key="C",constraints=mission_constraints(LABEL))
    original=copy.deepcopy(idea.to_dict())
    def build(end,previous=None):
        return build_development(ctx,start=1,end=end,level=level,focus="Motif Development",groove="Bossa nova",idea=idea,previous=previous)
    first=build(8);second=build(16,first)
    assert second.phrases[:len(first.phrases)]==first.phrases
    assert idea.to_dict()==original
    for phrase in second.phrases:
        for event in phrase.events:
            if not event.is_rest:assert event.midi%12 in collection(event.chord,"C")
    phase=second.phrases[0]
    index=next(i for i,e in enumerate(phase.events) if not e.is_rest)
    event=phase.events[index]
    wrong=next(n for n in range(60,72) if n%12 not in collection(event.chord,"C"))
    events=list(phase.events);events[index]=replace(event,midi=wrong)
    broken=replace(second,phrases=(replace(phase,events=tuple(events)),)+second.phrases[1:])
    with pytest.raises(ValueError,match="pentatonic"):
        check_saved_development(broken,ctx,idea)


def test_full_scale_fallback_is_refused():
    with pytest.raises(ValueError,match="not replaced with a full scale"):
        collection("A7","C")
