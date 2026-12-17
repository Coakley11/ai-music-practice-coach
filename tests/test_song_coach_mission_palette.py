import copy
from dataclasses import replace
import pytest
from tests.test_song_coach_development import context,build
from song_coach_idea import capture_idea,mission_constraints
from song_coach_development import check_saved_development,validate_development,independent_continuation


def source():
    objective='Use only 5 notes in one register'
    return capture_idea('mission',{'midi':[59,62,66,69,73],'rhythm_symbols':['\u2669']*5},
        title=objective,objective=objective,key='Bm',constraints=mission_constraints(objective))


@pytest.mark.parametrize('level',['Beginner','Intermediate','Advanced'])
def test_palette_retained_across_continuation_without_changing_original(level):
    idea=source();original=copy.deepcopy(idea.to_dict());ctx=context(order=['A','A'])
    first=build(ctx,end=8,idea=idea,level=level)
    result=build(ctx,end=16,idea=idea,level=level,previous=first)
    assert result.phrases[:len(first.phrases)]==first.phrases
    notes={e.midi for p in result.phrases for e in p.events if not e.is_rest}
    assert len(notes)<=5 and max(notes)-min(notes)<=11
    assert {n%12 for n in notes}<={11,2,6,9,1}
    check_saved_development(result,ctx,idea)
    assert idea.to_dict()==original
    independent=independent_continuation(ctx,first,end=16,idea=idea)
    assert 'five-note palette' in independent.phrases[-1].challenge


def test_incompatible_harmony_and_combined_rules_are_refused():
    with pytest.raises(ValueError,match='no chord-tone arrival'):
        build(context({'A':['C7']*8}),end=8,idea=source())
    combined=replace(source(),constraints={'five_notes_one_register':True,'quarter_notes_only':True})
    with pytest.raises(ValueError,match='none have been discarded'):
        build(idea=combined)
    short=source()
    short=replace(short,original={**short.original,'midi':[59,62,66], 'rhythm_symbols':['\u2669']*3})
    with pytest.raises(ValueError,match='all five pitch classes'):
        build(idea=short)


def test_validator_rejects_octave_expansion_or_an_added_sixth_note():
    ctx=context();idea=source();result=build(ctx,end=8,idea=idea)
    phrase=result.phrases[0]
    index=next(i for i,e in enumerate(phrase.events) if not e.is_rest)
    events=list(phrase.events);events[index]=replace(events[index],midi=events[index].midi+12)
    changed=replace(result,phrases=(replace(phrase,events=tuple(events)),))
    with pytest.raises(ValueError,match='five-note|five sounding|five-note palette'):
        check_saved_development(changed,ctx,idea)
