"""Time standard step 2 (2026-12-07): the sites people read show the account's zone (America/New_York by default,
EST / EDT by zoneinfo); what is stored, compared and used as an ID stays UTC. 11:30 PM Eastern on December 7 is
04:30 UTC on December 8 -- it must count, and read, as December 7."""
from __future__ import annotations

from datetime import date, datetime, timezone
from unittest import mock

import pytest

LATE_NIGHT_UTC = "2026-12-08T04:30:00Z"          # 11:30 PM EST, December 7
LATE_NIGHT = datetime(2026, 12, 8, 4, 30, tzinfo=timezone.utc)


# ---- Shared / Backing / song display -------------------------------------------------------------------------------
def test_format_saved_at_feeds_library_rows_in_eastern():
    from studio_history_cloud import format_saved_at, new_history_item_key

    assert format_saved_at("2026-12-07T16:18:00Z") == "December 7, 2026, 11:18 AM EST"
    assert format_saved_at("2026-07-04T15:18:00+00:00") == "July 4, 2026, 11:18 AM EDT"
    assert format_saved_at(LATE_NIGHT_UTC) == "December 7, 2026, 11:30 PM EST"
    assert format_saved_at("") == "Unknown date"
    assert format_saved_at("not a time at all, really") == "not a time at all, "
    # The item key keeps its UTC stamp (an ID, never shown).
    assert new_history_item_key("mt").startswith("mt_")


def test_custom_song_saved_epoch_is_eastern_not_server_local():
    from custom_song_library import _format_saved_at

    epoch = LATE_NIGHT.timestamp()
    assert _format_saved_at(epoch) == "December 7, 2026, 11:30 PM EST"
    assert _format_saved_at(None) == "" and _format_saved_at("") == ""


def test_groove_ledger_clock_is_eastern():
    from backing_groove_ledger import LEDGER_KEY, ledger_lines

    t = datetime(2026, 12, 7, 16, 18, 5, tzinfo=timezone.utc).timestamp()
    line = ledger_lines({LEDGER_KEY: [{"t": t, "component": "card"}]})[0]
    assert line.startswith("11:18:05 AM EST card")


def test_active_song_ledger_keeps_epoch_and_old_rows_stay_readable():
    from activity_time import format_display_clock
    from active_song_change_ledger import LEDGER_KEY, note_active_song

    session: dict = {"active_catalog_pick_key": "JazzSay"}
    note_active_song(session, "test", mark=True)
    rows = session.get(LEDGER_KEY) or []
    if rows:  # a row is written only when there is a song label; when there is one it carries the epoch
        assert isinstance(rows[-1]["ts"], float)
        assert rows[-1]["t"].endswith(("EST", "EDT"))
    # A row from before "ts" keeps its pre-formatted "t" on display.
    assert format_display_clock(None, seconds=True, fallback="09:15:00") == "09:15:00"


# ---- Multitrack / uploads / media ----------------------------------------------------------------------------------
def test_export_and_tone_times_are_eastern():
    from media_multitrack_export_catalog import format_export_display_time
    from media_tone_catalog import format_tone_take_display_time

    for fn in (format_export_display_time, format_tone_take_display_time):
        assert fn(LATE_NIGHT_UTC) == "December 7, 2026, 11:30 PM EST"
        assert fn("") == "—"
        assert fn("garbage-garbage-garbage") == "garbage-garbage-"


class _FixedNow(datetime):
    @classmethod
    def now(cls, tz=None):  # type: ignore[override]
        return LATE_NIGHT if tz is not None else LATE_NIGHT.replace(tzinfo=None)


def test_export_name_keeps_its_layout_in_eastern():
    import media_multitrack_export_catalog as mod

    with mock.patch.object(mod, "datetime", _FixedNow):
        assert mod.suggest_export_name(song_title="Say") == "Say mix 2026-12-07 11:30 PM"


def test_upload_and_multitrack_generated_names_are_eastern():
    import multitrack_history as mh
    import upload_history

    with mock.patch.object(upload_history, "datetime", _FixedNow):
        assert upload_history.default_upload_title({}) == "Practice take — 2026-12-07 23:30"
    with mock.patch.object(mh, "datetime", _FixedNow):
        name = mh.default_project_name({}, song_title="Blue Bossa")
        assert name == "Blue Bossa — 2026-12-07 23:30"
        assert mh.automatic_name_parts(name) == ("Blue Bossa", "2026-12-07")
        ss = {"mt_history_save_name": name}
        assert mh.refresh_new_project_name(ss, song_title="Blue Bossa") is False   # still "today" in Eastern


def test_ami_window_counts_late_night_take_on_its_eastern_day():
    import media_state

    entry = {"created_at": LATE_NIGHT_UTC}
    assert media_state._within_window(entry, window_days=1, today=date(2026, 12, 7)) is True
    assert media_state._within_window(entry, window_days=1, today=date(2026, 12, 8)) is False
    assert media_state._ami_local_date(LATE_NIGHT_UTC) == "2026-12-07"
    assert media_state._ami_local_date("garbage") == "garbage"
    with mock.patch.object(media_state, "display_today", lambda *a, **k: date(2026, 12, 7)):
        assert media_state._within_window(entry, window_days=1) is True


# ---- Practice Log / Analysis ---------------------------------------------------------------------------------------
def test_practice_log_local_date_delegates_to_the_shared_zone():
    from practice_log_state import get_practice_log_timezone, practice_log_local_date

    assert practice_log_local_date({}, now_utc=LATE_NIGHT) == date(2026, 12, 7)
    assert str(get_practice_log_timezone({})) == "America/New_York"
    assert str(get_practice_log_timezone({"user_timezone": "Europe/London"})) == "Europe/London"
    assert practice_log_local_date({"user_timezone": "Europe/London"}, now_utc=LATE_NIGHT) == date(2026, 12, 8)


def test_history_synthesis_dates_are_eastern_days():
    from practice_history_synthesis import _local_day_text, _parse_date

    assert _parse_date(LATE_NIGHT_UTC) == date(2026, 12, 7)
    assert _parse_date("2026-12-07") == date(2026, 12, 7)
    assert _local_day_text(LATE_NIGHT_UTC) == "2026-12-07"
    assert _local_day_text("garbage") == "garbage"


def test_practice_log_ami_context_carries_the_eastern_day():
    from practice_log_ami import _recording_analysis_context_from_summary

    rows = _recording_analysis_context_from_summary({"recent_analyses": [{"created_at": LATE_NIGHT_UTC, "song": "Say"}]})
    assert rows[0]["date"] == "2026-12-07"


def test_analysis_updated_label_and_report_day():
    from activity_time import format_eastern_time_label
    from practice_log_analysis_handoff import _report_day
    from suite_analytical_question import format_practice_analysis_updated_label, report_day

    assert format_practice_analysis_updated_label("2026-06-29T13:28:00+00:00") == "June 29, 2026, 9:28 AM EDT"
    assert format_practice_analysis_updated_label("garbage") == ""
    assert format_eastern_time_label(LATE_NIGHT) == "December 7, 2026, 11:30 PM EST"
    for fn in (report_day, _report_day):
        assert fn(LATE_NIGHT_UTC) == "2026-12-07"
        assert fn("2026-12-07") == "2026-12-07"


def test_stored_records_use_eastern_day_and_utc_moment():
    from ai_performance_history import build_performance_record
    from activity_time import parse_activity_timestamp

    with mock.patch("ai_performance_history.display_today", lambda *a, **k: date(2026, 12, 7)):
        rec = build_performance_record({"ok": True, "scores": {}}, ctx={}, source="Upload Analysis")
    assert rec["date"] == "2026-12-07"
    assert rec["recorded_at"].endswith("Z") and parse_activity_timestamp(rec["recorded_at"]) is not None


@pytest.mark.parametrize("value,shown", [("2026-12-07", "December 7, 2026"), (date(2026, 12, 7), "December 7, 2026")])
def test_a_bare_calendar_day_is_never_read_as_utc_midnight(value, shown):
    from activity_time import display_date, format_display_date

    assert format_display_date(value) == shown
    assert display_date("2026-12-07") == date(2026, 12, 7)


def test_practice_session_plan_since_uses_the_stored_day():
    from practice_studio import build_practice_session_from_logs

    plan = build_practice_session_from_logs([{"song": "Say", "date": "2026-12-07"}], [])
    assert "since December 7, 2026." in plan["summary"]
