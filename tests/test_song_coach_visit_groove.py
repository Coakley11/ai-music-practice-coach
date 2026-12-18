"""Active-song visit groove boundaries and shared Backing/Coaching views."""
import pytest
import song_visit_groove as svg
from active_song_transition import ACTIVE_SONG_ACTIVATION_EPOCH_KEY as EPOCH, ACTIVE_SONG_ACTIVATION_ID_KEY as ID

@pytest.fixture
def visit(monkeypatch):
    import song_visit_bpm
    monkeypatch.setattr(song_visit_bpm, "backing_plays_the_active_song", lambda s: not s.get("workflow"))
    monkeypatch.setattr(svg, "backing_plays_the_active_song", lambda s: not s.get("workflow"))  # imported by name
    monkeypatch.setattr(song_visit_bpm, "active_song_is_editable", lambda s: True)  # an active song exists in these sessions
    monkeypatch.setattr(svg, "active_song_is_editable", lambda s: True)
    monkeypatch.setattr(svg, "original_groove", lambda s: "Jazz swing" if s[ID] == "Autumn Leaves" else "Pop groove")
    return {ID:"Autumn Leaves", EPOCH:1}

def test_song_switch_and_return_reset_defaults_even_with_stale_backing(visit):
    from song_coach_settings import current_groove
    assert current_groove(visit,None)=="Jazz swing"
    assert svg.note_groove(visit,"Funk groove")
    assert current_groove(visit,None)=="Funk groove"
    visit["studio_page"]="multitrack"
    assert current_groove(visit,None)=="Funk groove"
    visit[ID]="Rude";visit[EPOCH]=2
    assert current_groove(visit,None)=="Pop groove"
    visit[ID]="Autumn Leaves";visit[EPOCH]=3
    visit["backing_groove_style"]="Funk groove"
    assert current_groove(visit,None)=="Jazz swing"
    assert svg.project_filters(visit,{"backing_groove_style":"Funk groove","backing_track_bpm":112})=={"backing_groove_style":"Jazz swing","backing_track_bpm":112}

def test_active_song_editor_preserves_separate_workflow(visit):
    from song_coach_settings import change_groove,current_groove
    visit.update(workflow=True,backing_groove_style="Funk groove")
    assert not svg.note_groove(visit,"Pop groove")
    change_groove(visit,"Ballad")
    assert current_groove(visit,None)=="Ballad"
    assert visit["backing_groove_style"]=="Funk groove"
    assert svg.backing_groove(visit)==""

def test_actual_backing_edit_reaches_both_views(visit,monkeypatch):
    import backing_track_state as bts
    from song_coach_settings import current_groove
    monkeypatch.setattr(bts,"backing_state_owner",lambda s:"catalog|autumn")
    bts.note_backing_edit_fields(visit,"backing_groove_style")
    bts.write_canonical_backing_state(visit,{"backing_groove_style":"Pop groove","backing_track_bpm":112},reason="backing_edit")
    svg.note_groove(visit,"Pop groove")  # the Backing Feel widget's callback records the visit's choice (canonical architecture)
    assert current_groove(visit,None)=="Pop groove"
    assert bts.own_settings_record(visit)["backing_groove_style"]=="Pop groove"
    visit["backing_groove_style"]="Jazz swing"
    assert bts.coerce_backing_groove_for_widget(visit)=="Pop groove"
    assert visit["backing_track_bpm"]==112

def test_voice_language_follows_current_instrument():
    from song_coach_language import practice_verb
    assert practice_verb("Voice")=="Sing"
    for instrument in ["Flute","Piano","Tenor saxophone (Bb)","Bass guitar",""]:
        assert practice_verb(instrument)=="Play"


def test_practice_uses_same_visit_while_backing_holds_workflow(visit):
    from practice_state import resolve_practice_groove_style
    svg.note_groove(visit,"Pop groove")
    visit.update(workflow=True,backing_groove_style="Ballad",practice_groove_style="Jazz swing")
    assert resolve_practice_groove_style(visit,default_groove="Jazz swing")=="Pop groove"
    assert visit["backing_groove_style"]=="Ballad"


def test_refresh_retains_epoch_tagged_choices_not_per_song_defaults(visit):
    from music_persistent_state import _PERSIST_KEYS
    from song_visit_bpm import SONG_VISIT_BPM_KEY
    assert svg.KEY in _PERSIST_KEYS and SONG_VISIT_BPM_KEY in _PERSIST_KEYS
    svg.note_groove(visit,"Pop groove")
    refreshed={k:v for k,v in visit.items() if k in _PERSIST_KEYS}
    assert svg.visit_groove(refreshed)=="Pop groove"
    refreshed[EPOCH]+=1
    assert svg.visit_groove(refreshed)==""


@pytest.mark.parametrize("instrument,verb",[("Voice","Sing"),("Flute","Play"),("Clarinet","Play")])
def test_full_guided_phrase_addresses_current_instrument(instrument,verb):
    from dataclasses import replace
    from tests.test_song_coach_development import context
    from song_coach_state import default_selection,build_plan_for
    from song_coach_plan import plan_text
    ctx=replace(context(),instrument=instrument)
    plan,_=build_plan_for(ctx,default_selection(ctx,level="Advanced",focus="motif_development"))
    text=plan_text(plan)
    assert verb+" the complete statement" in text
    assert ("then sing its ending" if instrument=="Voice" else "then play its ending") in text


def test_shared_practice_banner_uses_voice_verb_without_changing_instrument_copy():
    from instrument_aware import instrument_practice_mode_hint
    voice=instrument_practice_mode_hint("Voice",{"instrument":"Voice","focus":"Dynamics"})
    flute=instrument_practice_mode_hint("Flute",{"instrument":"Flute","focus":"Dynamics"})
    assert "Sing the phrase three times" in voice
    assert "Play the phrase three times" in flute
