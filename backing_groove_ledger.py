"""Developer diagnostic: who last changed Backing's groove and tempo (user, 2026-11-30).

The user's Cloud sessions showed a Jazz Swing jam playing "Ballad · 100 BPM" while local runs never did. Every
component that sets Backing's Feel / tempo (or renders a take with them) adds one short row here: the component,
the source it acted for, and the previous and new groove / BPM. Rows hold no personal data (no names, keys of the
account, file paths or lyrics) -- only groove labels, tempos, a source token and a reason. The list is bounded and
lives only in the session; Developer mode shows it under Advanced playback settings.
"""
from __future__ import annotations

import time
from typing import Any, Mapping

LEDGER_KEY = "_dev_groove_bpm_ledger"
MAX_ROWS = 40


def _source_token(session: Mapping[str, Any]) -> str:
    try:
        from backing_track_state import backing_state_owner

        tok = str(backing_state_owner(session) or "")
    except Exception:
        tok = ""
    # Song picks carry titles ("Jazz\x1fBlue Bossa — ..."): keep them readable, short and free of control bytes.
    return tok.replace("\x1f", " / ")[:80]


def _live(session: Mapping[str, Any]) -> tuple[str, int]:
    groove = str(session.get("backing_groove_style") or "")
    try:
        bpm = int(session.get("backing_track_bpm") or 0)
    except (TypeError, ValueError):
        bpm = 0
    return groove, bpm


def record(
    session: Any,
    component: str,
    *,
    reason: str = "",
    groove: Any = None,
    bpm: Any = None,
    before: tuple[str, int] | None = None,
    meter: Any = None,
    take: str = "",
) -> None:
    """Add one row. ``groove`` / ``bpm`` are the values this component set or used (None = untouched).

    A rendered take also names its ``meter`` and a short ``take`` id (a hash of its signature, never a path), so the
    Developer "Now sounding" line can tell whether the player is sounding that take or an older file (2026-12-03).
    """
    try:
        prev_g, prev_b = before if before is not None else _live(session)
        row = {
            "t": round(time.time(), 2),
            "component": str(component)[:60],
            "reason": str(reason or "")[:60],
            "source": _source_token(session),
            "groove": (prev_g, str(groove)) if groove is not None else None,
            "bpm": (int(prev_b or 0), int(bpm or 0)) if bpm is not None else None,
        }
        if meter is not None:
            row["meter"] = str(meter)[:8]
        if take:
            row["take"] = str(take)[:12]
        rows = list(session.get(LEDGER_KEY) or [])
        if rows:
            last = dict(rows[-1])
            last.pop("t", None)
            same = dict(row)
            same.pop("t", None)
            if last == same:  # an identical write on every rerun is one row
                return
        rows.append(row)
        session[LEDGER_KEY] = rows[-MAX_ROWS:]
    except Exception:
        pass


def last_change(session: Mapping[str, Any], field: str) -> dict[str, Any] | None:
    """The newest row whose ``field`` ("groove" / "bpm") actually changed value."""
    for row in reversed(list(session.get(LEDGER_KEY) or [])):
        pair = row.get(field)
        if pair and str(pair[0]) != str(pair[1]):
            return dict(row)
    return None


def ledger_lines(session: Mapping[str, Any], limit: int = 12) -> list[str]:
    from activity_time import format_display_clock

    out = []
    for row in list(session.get(LEDGER_KEY) or [])[-limit:][::-1]:
        # row["t"] stays an epoch; shown in the account's zone (not the server's, which is UTC on Cloud).
        parts = [format_display_clock(float(row.get("t") or 0), session, seconds=True), str(row.get("component"))]
        if row.get("reason"):
            parts.append(f"({row['reason']})")
        if row.get("groove"):
            g0, g1 = row["groove"]
            parts.append(f"groove {g0 or '—'} → {g1 or '—'}")
        if row.get("bpm"):
            b0, b1 = row["bpm"]
            parts.append(f"BPM {b0 or '—'} → {b1 or '—'}")
        if row.get("meter"):
            parts.append(f"meter {row['meter']}")
        if row.get("take"):
            parts.append(f"take {row['take']}")
        parts.append(f"· source {row.get('source') or 'unknown'}")
        out.append(" ".join(parts))
    return out


__all__ = ["LEDGER_KEY", "MAX_ROWS", "last_change", "ledger_lines", "record"]
