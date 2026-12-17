from dataclasses import replace
import copy
import pytest
from tests.test_song_coach_development import build,context
from song_coach_idea import capture_idea,mission_constraints,source_mission_constraints
from song_coach_development import check_saved_development,independent_continuation
from song_coach_mission_rhythm import signature

OBJECTIVE='Focus on rhythm over note choice'


@pytest.mark.parametrize('level,groove',[('Beginner','Ballad'),('Intermediate','Jazz swing'),('Advanced','Bossa nova'),('Advanced','Funk groove')])
def test_rhythm_focus_has_a_recurring_cell_simple_pitches_and_chord_arrivals(level,groove):
    idea=capture_idea('mission',{},title=OBJECTIVE,objective=OBJECTIVE,constraints=mission_constraints(OBJECTIVE))
    ctx=context();result=build(ctx,level=level,groove=groove,idea=idea)
    check_saved_development(result,ctx,idea)
    for p in result.phrases:
        assert len({signature([e for e in p.events if e.measure==bar]) for bar in {e.measure for e in p.events}})==1
        assert signature(p.rhythmic_events)==signature(p.events)
        assert [e.midi for e in p.rhythmic_events]==[e.midi for e in p.events]
    for chord in {e.chord for p in result.phrases for e in p.events}:
        assert len({e.midi%12 for p in result.phrases for e in p.events if e.chord==chord and not e.is_rest})<=3


def explicit_source():
    payload={'mission_id':'rhythm_over_notes','mission_label':OBJECTIVE,'difficulty':'normal','motif':{
        'midi':[60,64,62,67,64], 'rhythm_events':[{'on':0,'dur':.5,'n':0},{'on':.5,'dur':1,'n':1},
        {'on':1.5,'dur':.5,'n':2},{'on':2,'dur':1,'n':3},{'on':3,'dur':.5,'n':4},{'on':3.5,'dur':.5,'rest':True}]}}
    return capture_idea('mission',payload,title=OBJECTIVE,objective=OBJECTIVE,key='C',constraints=source_mission_constraints(OBJECTIVE,payload))


def test_imported_rhythm_and_previous_music_survive_continuation_and_independent_challenge():
    ctx=context();idea=explicit_source();original=copy.deepcopy(idea.to_dict())
    first=build(ctx,end=8,level='Intermediate',groove='Bossa nova',idea=idea)
    result=build(ctx,end=16,level='Intermediate',groove='Bossa nova',idea=idea,previous=first)
    assert result.phrases[:len(first.phrases)]==first.phrases
    check_saved_development(result,ctx,idea)
    independent=independent_continuation(ctx,first,end=16,idea=idea)
    assert 'rhythmic cell' in independent.phrases[-1].challenge
    assert idea.to_dict()==original


def test_no_substitute_cell_when_source_cannot_meet_syncopation():
    idea=capture_idea('mission',{'midi':[60,62,64,67],'rhythm_symbols':['\u2669']*4},
        title=OBJECTIVE,objective=OBJECTIVE,constraints=mission_constraints(OBJECTIVE))
    with pytest.raises(ValueError,match='no unrelated rhythm was substituted'):
        build(idea=idea,level='Intermediate',groove='Jazz swing')


def test_saved_rhythm_cannot_be_replaced_by_another_coherent_cell():
    ctx=context();idea=explicit_source();music=build(ctx,end=8,level='Intermediate',idea=idea)
    p=music.phrases[0]
    # A different but still coherent and harmonic pattern is not the imported cell.
    changed=replace(music,phrases=(replace(p,events=tuple(replace(e,beat=e.beat+.1) for e in p.events)),))
    with pytest.raises(ValueError,match='rhythmic cell'):
        check_saved_development(changed,ctx,idea)


@pytest.mark.parametrize('identifier',['guide_tone_voice_leading','resolve_to_third'])
def test_legacy_label_only_span_transfer_does_not_silently_relax_stricter_brief(identifier):
    payload={'mission_id':identifier,'kind':'span_mission'}
    objective="Resolve convincingly to the chord's 3rd"
    old=capture_idea('mission',payload,title=objective,objective=objective,constraints={'resolve_to_third':True})
    with pytest.raises(ValueError,match='span_objective'):
        build(idea=old)


def test_harder_variant_is_preserved_and_refused_until_its_extra_rules_are_supported():
    objective='Use quarter notes only'
    idea=capture_idea('mission',{'variant':'harder'},title=objective,objective=objective,constraints={'quarter_notes_only':True})
    with pytest.raises(ValueError,match='mission_variant'):
        build(idea=idea)


@pytest.mark.parametrize('groove',['Ballad','Pop groove','Funk groove','Jazz swing'])
def test_span_syncopation_requires_a_repeated_cell_and_chord_arrivals_even_outside_jazz(groove):
    payload={'mission_id':'syncopated_phrase','difficulty':'normal'}
    objective='Create a phrase using a syncopated rhythm'
    # Also exercise revalidation of old transfers carrying just one weak rule.
    idea=capture_idea('mission',payload,title=objective,objective=objective,constraints={'require_syncopation':True})
    ctx=context();music=build(ctx,end=16,level='Advanced',groove=groove,idea=idea)
    check_saved_development(music,ctx,idea)
    from song_coach_mission_rhythm import syncopated
    assert all(syncopated(p.events) for p in music.phrases)
