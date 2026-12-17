from dataclasses import replace
import copy
import pytest
from fractions import Fraction
from tests.test_song_coach_development import context,build
from song_coach_idea import capture_idea,source_mission_constraints
from song_coach_development import check_saved_development


def test_compound_budget_is_opt_in_and_keeps_shared_default_identical():
    from span_rhythm_grammar import plan_seed_rhythm
    args=dict(level="Beginner",style="ballad",focus_pref="motif",meter="6/8",seed=42)
    assert plan_seed_rhythm([2,2],**args)==plan_seed_rhythm([2,2],maximum_notes=None,**args)
    calm=plan_seed_rhythm([2,2],maximum_notes=2,**args)
    assert calm.cell.notes<=2
    assert all(b.cell.notes<=2 for b in calm.bars)


def common_idea():
    raw={"mission_id":"one_common_scale","common_scale":{"name":"C major","notes":["C","D","E","F","G","A","B"]},
         "midi":[60,64,67],"rhythm_events":[{"on":0,"dur":1,"n":0},{"on":1,"dur":1,"n":1},{"on":2,"dur":2,"n":2}]}
    label="Use one common scale"
    return capture_idea("mission",raw,title=label,key="C",objective=label,constraints=source_mission_constraints(label,raw))


@pytest.mark.parametrize("key,chords,pcs",[("C",["Dm7","G7","Cmaj7","Cmaj7"],{0,2,4,5,7,9,11}),
    ("D",["Em7","A7","Dmaj7","Dmaj7"],{1,2,4,6,7,9,11})])
def test_transferred_common_scale_is_retained_through_continuation(key,chords,pcs):
    ctx=replace(context({"A":chords*2,"B":chords*2}),concert_key=key,chart_key=key)
    idea=common_idea();source=copy.deepcopy(idea.to_dict())
    first=build(ctx,end=8,level="Intermediate",idea=idea)
    result=build(ctx,end=16,level="Intermediate",idea=idea,previous=first)
    assert result.phrases[:len(first.phrases)]==first.phrases
    assert all(e.midi%12 in pcs for p in result.phrases for e in p.events if not e.is_rest)
    check_saved_development(result,ctx,idea)
    assert idea.to_dict()==source
    p=result.phrases[0];idx=next(i for i,e in enumerate(p.events) if not e.is_rest)
    wrong=next(n for n in range(60,72) if n%12 not in pcs)
    events=list(p.events);events[idx]=replace(events[idx],midi=wrong)
    bad=replace(result,phrases=(replace(p,events=tuple(events)),)+result.phrases[1:])
    with pytest.raises(ValueError,match="original Mission common scale"):
        check_saved_development(bad,ctx,idea)


def test_common_scale_refuses_incompatible_harmony_and_missing_metadata():
    ctx=replace(context({"A":["Cmaj7","F#7","G7","Cmaj7"]*2}),concert_key="C",chart_key="C")
    with pytest.raises(ValueError,match="does not fit"):
        build(ctx,end=8,level="Intermediate",idea=common_idea())
    idea=common_idea();bad=replace(idea,original={"mission_id":"one_common_scale"})
    with pytest.raises(ValueError,match="original seven-note"):
        build(replace(ctx,sections=(("A",tuple(["Cmaj7"]*8)),),form_sections=(("A",tuple(["Cmaj7"]*8)),)),end=8,level="Intermediate",idea=bad)


def test_interval_gestures_leave_connecting_motion_and_keep_rhythm():
    from practice_melody_model import MelodyEvent
    from song_coach_relationships import develop_relationships
    events=[MelodyEvent(bar,beat,1.,False,midi=pitch,chord="Cmaj7")
            for bar in range(4) for beat,pitch in enumerate((67,64,62,67))]
    result,details=develop_relationships(events,focus="Interval Development: Fourths",key="C",window=(55,81),role="statement",start_bar=9)
    moves=[abs(b.midi-a.midi) for a,b in zip(result,result[1:])]
    assert 5 in moves
    assert "bar 9:" in details[0]
    assert sum(m<=2 for m in moves)>=len(moves)//2
    assert sum(m==5 for m in moves)<len(moves)//2
    assert [(e.measure,e.beat,e.duration_beats) for e in result]==[(e.measure,e.beat,e.duration_beats) for e in events]
    assert all(e.midi==p for e,p in zip(events,[67,64,62,67]*4))


def test_actual_span_mission_payload_develops_without_replacing_its_scale():
    from tests.test_mc3_multichord_missions import iivi
    from mission_span_engine import generate_mission_span_example
    raw=generate_mission_span_example("one_common_scale",iivi(),level="Intermediate",style="jazz")
    assert raw["valid"]
    before=copy.deepcopy(raw)
    label="Use one common scale"
    idea=capture_idea("mission",raw,title=label,key="F",objective=label,constraints=source_mission_constraints(label,raw))
    ctx=replace(context({"A":["Gm7","C7","Fmaj7","Fmaj7"]*2}),concert_key="F",chart_key="F")
    result=build(ctx,end=8,level="Intermediate",idea=idea)
    check_saved_development(result,ctx,idea)
    assert raw==before and idea.original==before
    assert all(e.midi%12 in {0,2,4,5,7,9,10} for p in result.phrases for e in p.events if not e.is_rest)
