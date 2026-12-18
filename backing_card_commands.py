"""Backing card commands (Play / Stop / Pause / Resume): applied, then acknowledged.

Every ``st.session_state`` access can end a Streamlit run: with fastReruns a
click (or any component update) during a run stops it at its next session
access with a ``StopException``, a ``BaseException`` no handler catches. The
card's command used to be marked consumed before it was handled, so a run cut
off in between lost it for good -- a Play left the card on Stop with nothing
armed and no audio, a Stop could leave the session playing.

Here a command stays *pending* until :func:`commit_card_command`, which the
Backing page calls once the command's authoritative mutation is complete. A
run cut off earlier handles the same command again on the next run, and
applying it again changes nothing:

* Play starts its playback session once per command: the session is
  decided in one write before anything changes, and a retry completes it.
* Stop and Pause are idempotent.
* Resume and Stop record their decisions per command (``_plan``) before they
  mutate anything, so a retry decides exactly as the first attempt did even
  though that attempt already cleared the flags it read.

A newer click replaces the pending command (each click carries its own
nonce), so a superseded command is never applied later. ``ended`` (a take
finishing) stays consumed on receipt: it advances a Karaoke set, which must
happen at most once.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from backing_card_transport import (
    BACKING_CARD_TRANSPORT_CONSUMED_KEY,
    BACKING_CARD_TRANSPORT_KEY,
    TRANSPORT_ACTIONS,
)
from backing_transport_intent import (
    begin_playback,
    continue_playback,
    pause_playback,
    restart_on_resume,
)

# The command whose authoritative mutation the server has applied: echoed to
# the card (ends its "Starting…" state) before the command is committed.
CARD_HANDLED_KEY = "_backing_card_transport_handled"
# A card Play the page reran for before arming it (Key Cycling Play after the cycle finished). The
# card's own value is gone in the next run (browser trace 2026-11-21: ``backing_card_transport`` was
# None in the run after the rerun, so the Play was never armed and nothing sounded), so the command is
# carried here until it is committed. A newer card command, or a Stop, drops it.
CARD_CARRIED_PLAY_KEY = "_backing_card_carried_play"
CARD_PLAN_KEY = "_backing_card_command_plan"
BACKING_AUTOPLAY_KEY = "_backing_autoplay"
BACKING_PLAY_FEEDBACK_KEY = "_backing_play_feedback"


@dataclass(frozen=True)
class CardCommandOutcome:
    """What the Backing page does next for one handled command.

    ``play``: run the Play path (arm the follow-along, build or mount the take)
    and commit once it is armed. ``commit``: the command is complete; commit it
    now. ``rerun``: rerun after committing.
    """

    play: bool = False
    commit: bool = False
    rerun: bool = False


def pending_card_command(session: Any) -> tuple[str, str]:
    """The card's newest command and its token, until it is committed."""
    raw = session.get(BACKING_CARD_TRANSPORT_KEY)
    if not isinstance(raw, dict):
        return "", ""
    action = str(raw.get("action") or "").strip()
    if action not in TRANSPORT_ACTIONS:
        return "", ""
    token = f"{raw.get('session') or ''}:{raw.get('nonce') or ''}"
    if session.get(BACKING_CARD_TRANSPORT_CONSUMED_KEY) == token:
        return "", ""
    return action, token


def pending_card_play_take(session: Any) -> str:
    """The take a pending Play says the browser already started itself (responsive playback, 2026-12-07), or "".

    Additive and optional like ``kc``: only a Play the card started from the mounted page player carries ``take``
    (the server's name for that take); every other Play is the ordinary server-started one.
    """
    action, _token = card_command_for_this_run(session)
    if action != "play":
        return ""
    raw = session.get(BACKING_CARD_TRANSPORT_KEY)
    take = raw.get("take") if isinstance(raw, dict) else None
    return str(take or "").strip()[:64]


def pending_card_cycle_report(session: Any) -> dict[str, str]:
    """Key Cycling's optional ``kc`` field on the pending Pause, or {}.

    Additive and optional: the card sends it only with a Pause while cycling is
    active (the key that was sounding at the press). Every other command, and a
    Pause from an older page, carries none and is handled as before.
    """
    raw = session.get(BACKING_CARD_TRANSPORT_KEY)
    kc = raw.get("kc") if isinstance(raw, dict) else None
    if not isinstance(kc, dict):
        return {}
    sounding = str(kc.get("sounding") or "").strip()
    if not sounding:
        return {}
    out = {"sounding": sounding, "cycleId": str(kc.get("cycleId") or "").strip()}
    finished = str(kc.get("from") or "").strip()
    if finished:  # optional: the take that finished when the paused position moved on
        out["from"] = finished
    return out


def commit_card_command(session: Any, token: str) -> None:
    """The command is fully applied: never handle it again."""
    if token and session.get(BACKING_CARD_TRANSPORT_CONSUMED_KEY) != token:
        session[BACKING_CARD_TRANSPORT_CONSUMED_KEY] = token
    if token and session.get(CARD_CARRIED_PLAY_KEY) == token:
        session.pop(CARD_CARRIED_PLAY_KEY, None)
    _mark_handled(session, token)


def carry_card_play_over_rerun(session: Any, token: str) -> None:
    """The page reruns before arming this Play: the next runs handle it again until it is committed."""
    if token:
        session[CARD_CARRIED_PLAY_KEY] = str(token)


def drop_carried_card_play(session: Any) -> None:
    """A Stop outranks a Play still carried over a rerun."""
    session.pop(CARD_CARRIED_PLAY_KEY, None)


def card_command_for_this_run(session: Any) -> tuple[str, str]:
    """The card command this run handles: the pending one, else a Play carried over a rerun."""
    action, token = pending_card_command(session)
    carried = str(session.get(CARD_CARRIED_PLAY_KEY) or "")
    if action:
        if carried and carried != token:
            session.pop(CARD_CARRIED_PLAY_KEY, None)  # a newer command (e.g. Stop) wins
        return action, token
    if not carried:
        return "", ""
    if session.get(BACKING_CARD_TRANSPORT_CONSUMED_KEY) == carried:
        session.pop(CARD_CARRIED_PLAY_KEY, None)
        return "", ""
    return "play", carried


def commit_handled_card_command(session: Any) -> None:
    """Commit the pending command if its mutation was applied (Play once armed).

    The component value cannot change during a run, so this is the command
    this run handled.
    """
    _action, token = card_command_for_this_run(session)
    if token and session.get(CARD_HANDLED_KEY) == token:
        commit_card_command(session, token)


def apply_pending_card_pause(session: Any) -> None:
    """Apply a pending Pause before a setting change is noted.

    Widget callbacks run before the page handles the card's command, so when
    the run that handled Pause was cut off by the next edit, the edit was
    noted as a change while playing (rebuild and continue) and the Pause
    applied after it. The musician paused first: the change must be noted
    against the paused session (Resume then starts the changed selection).
    """
    action, token = pending_card_command(session)
    if action != "pause":
        return
    apply_card_command(session, action, token, has_chords=True, stop_backing=lambda _i: False)
    commit_card_command(session, token)


def card_echo_token(session: Any) -> str:
    """The newest command the server applied, for the card's state machine."""
    return str(
        session.get(CARD_HANDLED_KEY) or session.get(BACKING_CARD_TRANSPORT_CONSUMED_KEY) or ""
    )


def _plan(session: Any, token: str, decide: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """This command's decisions, made on its first attempt (one atomic write)."""
    plan = session.get(CARD_PLAN_KEY)
    if isinstance(plan, dict) and plan.get("token") == token:
        return plan
    plan = dict(decide(), token=token)
    session[CARD_PLAN_KEY] = plan
    return plan


def _mark_handled(session: Any, token: str) -> None:
    if session.get(CARD_HANDLED_KEY) != token:
        session[CARD_HANDLED_KEY] = token


def apply_card_command(
    session: Any,
    action: str,
    token: str,
    *,
    has_chords: bool,
    stop_backing: Callable[[int], bool],
    karaoke_index: Callable[[], int] = lambda: 0,
    selection_changed: Callable[[], bool] = lambda: False,
) -> CardCommandOutcome:
    """Apply one card command; safe to call again for the same command.

    ``stop_backing(karaoke_index_before)`` is the Backing page's Stop (it ends
    key cycling and a Karaoke set too) and returns True when the page must
    rerun. ``karaoke_index`` reads Now Singing's index before Stop moves it.
    ``selection_changed`` is True when the paused take no longer matches the
    selection (it needs a rebuild): Resume then starts the new selection even
    if no setting change was noted.
    """
    if action == "play":
        if not has_chords:
            return CardCommandOutcome(commit=True)
        # Idempotent per command: a retry completes the same session.
        begin_playback(session, reason="card_play", command=token)
        # A Stop left by a source switch ends here, as Resume clears it: the Play run then does the switch's deferred
        # first-run work (re-seeding, song id settling) BEFORE it installs its take, not on the mount run after
        # (cached-take fix 2026-12-07).
        session.pop("_backing_transport_user_stopped", None)
        try:
            from backing_source_switch import stamp_transport_owner

            stamp_transport_owner(session)  # this session belongs to the source on the card
        except Exception:  # noqa: BLE001
            pass
        _mark_handled(session, token)
        return CardCommandOutcome(play=True)
    if action == "stop":
        plan = _plan(session, token, lambda: {"karaoke_index": int(karaoke_index() or 0)})
        rerun = bool(stop_backing(int(plan.get("karaoke_index") or 0)))
        _mark_handled(session, token)
        return CardCommandOutcome(commit=True, rerun=rerun)
    if action == "pause":
        # The browser already paused the take where it was; the session stays.
        pause_playback(session, reason="card_pause")
        session[BACKING_AUTOPLAY_KEY] = False
        session.pop("_backing_play_request", None)
        session.pop("_backing_take_awaiting_mount", None)
        session[BACKING_PLAY_FEEDBACK_KEY] = "Paused"
        _key_moved = False
        try:
            from backing_key_cycle import (
                adopt_sounding_key_at_pause,
                is_cycle_active,
                pause_key_cycle,
                temporary_playback_key,
            )

            if is_cycle_active(session):
                _key_before = str(temporary_playback_key(session) or "")
                pause_key_cycle(session, user=True)
                # Freeze the key that was sounding: a Pause right after an
                # automatic key change carries the new key the page was playing
                # (idempotent; only the cycle's next key is adopted).
                report = pending_card_cycle_report(session)
                if report:
                    adopt_sounding_key_at_pause(
                        session,
                        report["sounding"],
                        cycle_id=report.get("cycleId", ""),
                        from_key=report.get("from", ""),
                    )
                _key_moved = str(temporary_playback_key(session) or "") != _key_before
        except Exception:
            pass
        _mark_handled(session, token)
        # Key cycling: this runs before the cycle bar, its bridge and the player
        # are built, so they already draw the held cycle -- a second full run
        # (0.5-1.5 MB to the phone, which delayed the next press) is needed only
        # when the Pause adopted the key the page had already moved to: the take
        # this run prepared above is for the key before.
        return CardCommandOutcome(commit=True, rerun=_key_moved)
    if action == "resume":
        # A setting changed while paused: the paused take is obsolete, so the
        # new selection starts from its first chord. Otherwise the browser has
        # already resumed the paused take from where it stopped.
        plan = _plan(
            session,
            token,
            lambda: {"restart": bool(restart_on_resume(session) or selection_changed())},
        )
        continue_playback(session, reason="card_resume")
        session.pop("_backing_transport_user_stopped", None)
        session[BACKING_PLAY_FEEDBACK_KEY] = "Resumed"
        _cycle = False
        try:
            from backing_key_cycle import is_cycle_active, resume_key_cycle

            if is_cycle_active(session):
                _cycle = True
                resume_key_cycle(session)
        except Exception:
            pass
        if _cycle:
            # Rerun (see Pause): a setting changed while paused is rebuilt and
            # started from its first chord by the run that sees RUNNING.
            _mark_handled(session, token)
            return CardCommandOutcome(commit=True, rerun=True)
        _mark_handled(session, token)
        if plan.get("restart") and has_chords:
            return CardCommandOutcome(play=True)
        session[BACKING_AUTOPLAY_KEY] = True
        return CardCommandOutcome(commit=True)
    return CardCommandOutcome(commit=True)


__all__ = [
    "CARD_HANDLED_KEY",
    "CARD_PLAN_KEY",
    "CardCommandOutcome",
    "apply_card_command",
    "apply_pending_card_pause",
    "card_echo_token",
    "commit_card_command",
    "pending_card_command",
    "card_command_for_this_run",
    "carry_card_play_over_rerun",
    "drop_carried_card_play",
    "pending_card_cycle_report",
    "pending_card_play_take",
]
