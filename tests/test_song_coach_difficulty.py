"""Difficulty is an engine contract, including continuation and uneven forms."""
import pytest
from tests.test_song_coach_development import context, build
from song_coach_form import development_path, continuation_end
from song_coach_variation import develop_reference
from practice_melody_model import MelodyEvent

@pytest.mark.parametrize("level,minimum", [("Beginner",4),("Intermediate",8),("Advanced",16)])
def test_every_suggested_unit_meets_minimum(level, minimum):
    for count in range(minimum, 41):
        ctx = context({"A":["Dm7","G7","Cmaj7"] * 14})
        units = development_path(ctx, 1, count, level)
        assert units[0].start == 1 and units[-1].end == count
        assert all(p.end-p.start+1 >= minimum for p in units)

@pytest.mark.parametrize("level,end", [("Intermediate",1),("Intermediate",2),("Advanced",4),("Advanced",7)])
def test_short_request_is_rejected_by_engine(level,end):
    with pytest.raises(ValueError, match="at least"):
        build(level=level,end=end)


@pytest.mark.parametrize('level,minimum',[('Beginner',4),('Intermediate',8),('Advanced',16)])
def test_guided_suggestions_never_offer_undersized_tail(level,minimum):
    from song_coach_scope import coach_sections,suggested_ranges
    for length in range(1,50):
        ctx=context({'A':['Dm7']*length})
        section=coach_sections(ctx)[0]
        ranges=suggested_ranges(section,level=level)
        assert bool(ranges)==(length>=minimum or level=="Advanced")
        assert all(end-start+1>=minimum or (level=="Advanced" and (start,end)==(1,length)) for start,end in ranges)
        if ranges:
            assert ranges[0][0]==1 and ranges[-1][1]==length

def test_advanced_continuation_keeps_opening_and_refuses_short_append():
    original=build(end=8)
    with pytest.raises(ValueError,match="at least 16"):
        build(end=12,previous=original)
    extended=build(end=16,previous=original)
    assert extended.phrases[:len(original.phrases)] == original.phrases
    assert all(p.end-p.start+1 >= 8 for p in extended.phrases)
    assert continuation_end(context(),12,"Advanced") is None
    assert continuation_end(context(),8,"Advanced") == 16

def test_development_preserves_offbeat_source_and_internal_space():
    source=(MelodyEvent(0,.5,.5,False,midi=60),MelodyEvent(0,2,.5,False,midi=64))
    events,_=develop_reference(source,bars=8,beats=4,role="develop",level="Intermediate",
        groove="Jazz swing",tempo=100,anchor=60,instrument="Piano",ordinal=1)
    assert [(e.beat,e.midi) for e in events if e.measure==0 and not e.is_rest] == [(.5,60),(2,64)]
    assert any(e.is_rest and e.beat==1 and e.duration_beats==1 for e in events if e.measure==0)


def test_finite_player_count_is_explicit_and_old_loop_default_is_preserved():
    from types import SimpleNamespace
    from song_coach_player import player_html
    req=SimpleNamespace(range_key=lambda:"test", bar_count=8,start_bar=1,end_bar=8,
        meter="4/4",bpm=100,concert_key="C")
    clip=SimpleNamespace(request=req,events=[],signature="test",loop_seconds=19.2,bar_seconds=2.4,wav=b"test")
    finite=player_html(clip,repeat_count=4)
    assert '"repeats": 4' in finite
    assert 'src.start(at + Math.max(0, -offset), from, Math.max(0, remaining))' in finite
    assert 'CFG.loop * CFG.repeats - Math.max(0, offset)' in finite
    assert 'src !== playingSource' in finite  # paused/stopped sources cannot complete a new player
    assert '"repeats": null' in player_html(clip)
    with pytest.raises(ValueError):
        player_html(clip,repeat_count=0)
