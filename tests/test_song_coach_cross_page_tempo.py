"""Evaluate the actual page tempo expressions against repeated canonical edits.

This is source/local verification, not browser navigation or audible acceptance.
"""
import ast
from pathlib import Path
from types import SimpleNamespace
from sidebar_tempo_controls import adjust_tempo,current_bpm
from song_visit_bpm import practice_tempo
from tests.test_sidebar_tempo_controls import session


def test_practice_and_new_multitrack_suggestion_read_same_canonical_visit(monkeypatch):
    import song_visit_bpm
    monkeypatch.setattr(song_visit_bpm,"backing_plays_the_active_song",lambda s:False)
    tree=ast.parse(Path("streamlit_music_practice_app.py").read_text(encoding="utf-8"))
    def expression(name):
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id==name for t in n.targets))
        return compile(ast.Expression(node.value),"actual-page-tempo","eval")
    practice=expression("_practice_bpm");multitrack=expression("_mt_bpm_default")
    s=session()
    scope={"st":SimpleNamespace(session_state=s),"_practice_visit_tempo":practice_tempo,
           "_mt_visit_tempo":practice_tempo,"_default_song_bpm":82}
    for delta,expected in [(5,105),(5,110),(-5,105)]:
        adjust_tempo(s,delta)
        assert current_bpm(s)==eval(practice,scope)==eval(multitrack,scope)==expected
    s["multitrack_bpm"]=81
    adjust_tempo(s,5)
    assert eval(practice,scope)==110
    assert eval(multitrack,scope)==81  # existing independent project never re-timed
