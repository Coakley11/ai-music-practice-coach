"""Current user policy supersedes all earlier passage minimums."""
import pytest
from tests.test_song_coach_development import context
from song_coach_form import require_passage, continuation_end, default_range, development_path
from song_coach_scope import coach_sections, suggested_ranges

@pytest.mark.parametrize("level,minimum",[("Beginner",4),("Intermediate",8),("Advanced",16)])
def test_numeric_minimum(level,minimum):
    ctx=context({"A":["Dm7"]*32})
    for length in range(1,minimum):
        with pytest.raises(ValueError): require_passage(1,length,level,ctx)
    require_passage(1,minimum,level,ctx)
    require_passage(1,32,level,ctx)
    assert all(p.end-p.start+1>=minimum for p in development_path(ctx,1,32,level))


def test_advanced_short_section_is_exact_and_occurrence_aware():
    ctx=context({"A":["Dm7"]*8,"B":["G7"]*8,"C":["Cmaj7"]*16})
    require_passage(9,16,"Advanced",ctx)
    with pytest.raises(ValueError): require_passage(7,14,"Advanced",ctx)
    with pytest.raises(ValueError): require_passage(9,15,"Advanced",ctx)
    assert default_range(ctx,"Advanced")== (1,8)
    assert continuation_end(ctx,8,"Advanced",length=8)==16
    assert continuation_end(ctx,16,"Advanced",length=8) is None
    assert continuation_end(ctx,16,"Advanced",length=16)==32
    assert [(p.start,p.end) for p in development_path(ctx,9,16,"Advanced")]==[(9,16)]

@pytest.mark.parametrize("level,minimum",[("Beginner",4),("Intermediate",8),("Advanced",16)])
def test_guided_suggestions(level,minimum):
    for length in (3,4,7,8,12,16,24,32):
        section=coach_sections(context({"A":["Dm7"]*length}))[0]
        ranges=suggested_ranges(section,level=level)
        assert bool(ranges)==(level=="Advanced" or length>=minimum)
        assert all(b-a+1>=minimum or (level=="Advanced" and (a,b)==(1,length)) for a,b in ranges)

@pytest.mark.parametrize("level",["Beginner","Intermediate","Advanced"])
def test_guided_challenges_use_the_complete_valid_practice_unit(level):
    from song_coach_scope import build_scope
    from song_coach_plan import build_coaching_plan, validate_plan
    ctx=context({"A":["Dm7","G7","Cmaj7","Cmaj7"]*4})
    sec=coach_sections(ctx)[0]
    scope=build_scope(ctx,sec.section_id,1,16)
    plan=build_coaching_plan(ctx,scope,level=level,focus="melodic_phrasing")
    assert all((ch.loop_start,ch.loop_end)==(1,16) for ch in plan.challenges)
    assert validate_plan(plan,scope)==[]
