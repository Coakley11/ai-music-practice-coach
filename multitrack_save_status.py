"""Multitrack project status for the musician: "Not saved yet", "Unsaved changes" or "Saved" (2026-12-03).

From the ACTUAL state, never from a button having been pressed:
  - whether there is anything to save, and whether it matches what was last saved or opened
    (``multitrack_work_state.classify_work``: the same fingerprint the switch guard trusts);
  - for a project saved in this session, where its recordings really are (``SAVE_STATUS_KEY``): a recording that
    stayed in this app's own storage instead of the account is not reported as safely saved.
"""

from __future__ import annotations

from typing import Any, Mapping

SAVED_FOR_KEY = "_mt_save_status_for"


def project_status(session_state: Mapping[str, Any]) -> dict[str, str]:
    """``{"state", "label", "detail", "tone"}``; tone is ok / warn / neutral. state "none" = nothing to show."""
    try:
        from multitrack_work_state import (
            WORK_LOADED_CHANGED,
            WORK_SAVED_PROJECT,
            WORK_UNSAVED_TAKE,
            _active_project_id,
            classify_work,
        )
    except ImportError:  # pragma: no cover
        return {"state": "none", "label": "", "detail": "", "tone": "neutral"}
    work = classify_work(session_state)
    if work == WORK_UNSAVED_TAKE:
        return {"state": "not_saved", "label": "Not saved yet",
                "detail": "Save your project to keep your recordings and mix.", "tone": "warn"}
    if work == WORK_LOADED_CHANGED:
        return {"state": "changed", "label": "Unsaved changes",
                "detail": "Save your project to keep your latest changes.", "tone": "warn"}
    if work != WORK_SAVED_PROJECT:
        return {"state": "none", "label": "", "detail": "", "tone": "neutral"}

    try:
        from multitrack_project_audio_restore import SAVE_STATUS_KEY
    except ImportError:  # pragma: no cover
        SAVE_STATUS_KEY = "_mt_project_save_status"
    status = session_state.get(SAVE_STATUS_KEY)
    mine = str(session_state.get(SAVED_FOR_KEY) or "") == _active_project_id(session_state)
    if mine and isinstance(status, Mapping):
        if not status.get("cloud_enabled"):
            return {"state": "saved_here", "label": "Saved in this app only",
                    "detail": "Saving to your account isn't available, so these recordings can be lost if the "
                              "app restarts. Download your recording to keep a copy.", "tone": "warn"}
        layers = status.get("layers") or {}
        behind = sorted(s for s, w in layers.items() if w != "account")
        if behind or status.get("backing") == "server_only":
            return {"state": "partly_saved", "label": "Not fully saved",
                    "detail": "Some recordings didn't reach your account. Press Save project again; until then "
                              "they can be lost if the app restarts.", "tone": "warn"}
    return {"state": "saved", "label": "Saved", "detail": "", "tone": "ok"}


def status_chip_html(status: Mapping[str, str]) -> str:
    """A small pill for the page; empty when there is nothing to say."""
    if not status or status.get("state") == "none":
        return ""
    colors = {"ok": ("#166534", "#dcfce7"), "warn": ("#9a3412", "#ffedd5"), "neutral": ("#475569", "#f1f5f9")}
    fg, bg = colors.get(str(status.get("tone")), colors["neutral"])
    mark = "✓ " if status.get("tone") == "ok" else "● "
    import html

    return (f'<span class="ui-mt-save-status" data-state="{html.escape(str(status.get("state")))}" '
            f'style="display:inline-block;font-size:0.82rem;font-weight:700;border-radius:999px;padding:2px 12px;'
            f'color:{fg};background:{bg}">{mark}{html.escape(str(status.get("label")))}</span>')


__all__ = ["SAVED_FOR_KEY", "project_status", "status_chip_html"]
