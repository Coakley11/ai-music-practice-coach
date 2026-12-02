""""What key am I practicing in?" - answered from the session's own Practice Key, read-only.

These plain questions used to fall through every solver to the Command Center hand-off, so the musician got no answer
on the page although the coach context already holds the facts. The answer states only what the context verifies:
the Practice Key (concert), the written key for a transposing instrument (the same helper the lead sheet uses), and
the song's original key when the song is known. Nothing is written to the session.
"""

from __future__ import annotations

import re
from typing import Any

from music_coach_ami.types import CoachIntent, CoachResponse

_KEY_QUESTION = re.compile(
    r"^\s*(?:(?:so|ok|okay|hey|and)[,\s]+)?(?:"
    r"(?:what|which)\s+key\s+(?:am\s+i|are\s+we|is\s+(?:this|it))\s+(?:currently\s+|now\s+)?(?:practi[cs]ing|playing|singing|working|in)\b(?:\s+in)?"
    r"|(?:what|which)\s+key\s+is\s+(?:this|the|my)\s+(?:song|tune|chart|piece)(?:\s+in)?"
    r"|(?:what|which)(?:'s|\s+is)\s+(?:my|the)\s+(?:current\s+)?practi[cs]e\s+key"
    r"|(?:what|which)\s+key\s+should\s+i\s+(?:read|play)\s+in(?:\s+for\s+this\s+song)?"
    r")\s*(?:right\s+now|now|for\s+this\s+song)?\s*[?.!]*\s*$",
    re.I,
)


def is_key_question(question: str) -> bool:
    return bool(_KEY_QUESTION.match(str(question or "")))


def _key_text(key: str) -> str:
    from music_coach_ami import warmup_engine as we

    try:
        return we.key_text(*we.split_key(key))
    except Exception:
        return str(key)


def handle(question: str, session: Any, ami_ctx: dict[str, Any] | None = None) -> CoachResponse | None:
    if not is_key_question(question):
        return None
    from music_coach_ami.router import route_question

    req = route_question(question, session, ami_ctx=ami_ctx)
    ctx = req.context
    practice = str(ctx.current_practice_key or "").strip()
    if not practice:
        return CoachResponse(
            intent=CoachIntent.SONG_COACHING, source_solver="PracticeKeyFacts", confidence=0.9,
            direct_answer="I can't see a Practice Key for this session yet. Load a song on **Song Selection** (or pick a key in the sidebar) and ask again.",
            diagnostics={"practice_key_facts": True, "practice_key_facts_failed": "no_practice_key"},
        )
    title = str(ctx.active_song_title or "").strip()
    original = str(ctx.song_original_key or "").strip()
    instrument = str(ctx.instrument or "").strip()
    written = display = ""
    try:
        from instrument_transposition import is_transposing_instrument, written_key_for_instrument
        from practice_setup_globals import get_active_instrument_display_name

        if instrument and is_transposing_instrument(instrument):
            written = str(written_key_for_instrument(practice, instrument, session if session is not None else {}) or "")
            display = str(get_active_instrument_display_name(session) or instrument) if session is not None else instrument
    except Exception:
        written = ""
    lines = [f"**Practice Key: {_key_text(practice)}** (concert pitch)."]
    if written and written != practice:
        lines.append(f"On your **{display or instrument}** that is **{_key_text(written)}** written - the key your lead sheet shows.")
    if title and original:
        if original == practice:
            lines.append(f"That is **{title}**'s original key.")
        else:
            lines.append(f"**{title}** is originally in **{_key_text(original)}**; you are practicing it in {_key_text(practice)}.")
    elif title:
        lines.append(f"Song: **{title}**.")
    return CoachResponse(
        intent=CoachIntent.SONG_COACHING, direct_answer=" ".join(lines), source_solver="PracticeKeyFacts", confidence=0.95,
        diagnostics={"practice_key_facts": True, "practice_key": practice, "written_key": written, "original_key": original, "song": title},
    )
