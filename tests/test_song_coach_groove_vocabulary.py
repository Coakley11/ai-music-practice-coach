import copy
import pytest
from practice_melody_model import MelodyEvent
from song_coach_variation import develop_reference
from song_coach_mission_rhythm import signature


@pytest.mark.parametrize('level',['Intermediate','Advanced'])
def test_same_source_keeps_identity_but_has_distinct_groove_development(level):
    source=tuple(MelodyEvent(0,i,1,False,midi=n) for i,n in enumerate([62,65,64,62]))
    original=copy.deepcopy(source)
    versions={}
    for groove in ['Jazz swing','Bossa nova','Samba','Ballad','Blues groove','Funk groove','Pop groove']:
        events,decisions=develop_reference(source,bars=8,beats=4,role='develop',level=level,
            groove=groove,tempo=120,anchor=62,instrument='Piano',ordinal=1)
        for bar in range(8):
            local=[e for e in events if e.measure==bar]
            cursor=0
            for e in local:
                assert abs(e.beat-cursor)<1e-7
                cursor+=e.duration_beats
            assert abs(cursor-4)<1e-7
        versions[groove]=signature(events)
        assert decisions
        # Statement identity is recognizable; Advanced ballad deliberately
        # augments rhythm but still draws its contour from the same pitches.
        opening=[e.midi for e in events if e.measure==0 and not e.is_rest]
        assert opening[:3]==[62,65,64]
    assert len(set(versions.values()))==len(versions)
    assert source==original


def test_advanced_eight_bar_arc_recalls_opening_and_develops_second_half():
    source=tuple(MelodyEvent(0,i,1,False,midi=n) for i,n in enumerate([62,65,64,62]))
    events,_=develop_reference(source,bars=8,beats=4,role='develop',level='Advanced',groove='Jazz swing',
        tempo=120,anchor=62,instrument='Piano',ordinal=1)
    pitches=lambda bar:[e.midi for e in events if e.measure==bar and not e.is_rest]
    assert pitches(0)==pitches(4)
    assert max(pitches(5))>max(pitches(1))
    assert pitches(3)==pitches(7)
