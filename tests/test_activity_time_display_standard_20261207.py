"""One time standard for Music Practice Coach (user, 2026-12-07): stored in UTC, shown in the account's zone
(America/New_York: EST / EDT by zoneinfo), e.g. "December 7, 2026, 11:18 AM EST"."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import activity_time as at

NY = ZoneInfo("America/New_York")


@pytest.mark.parametrize("stored,shown", [
    ("2026-12-07T16:18:00Z", "December 7, 2026, 11:18 AM EST"),        # winter
    ("2026-07-04T15:18:00+00:00", "July 4, 2026, 11:18 AM EDT"),        # summer
    ("2026-12-07T05:30:00Z", "December 7, 2026, 12:30 AM EST"),         # just after midnight Eastern
    ("2026-12-08T04:59:00Z", "December 7, 2026, 11:59 PM EST"),         # late night: still the 7th
    ("2026-03-08T06:59:00Z", "March 8, 2026, 1:59 AM EST"),             # spring forward: last EST minute
    ("2026-03-08T07:00:00Z", "March 8, 2026, 3:00 AM EDT"),             # ... the next minute is 3:00 EDT
    ("2026-11-01T05:30:00Z", "November 1, 2026, 1:30 AM EDT"),          # fall back: first 1:30
    ("2026-11-01T06:30:00Z", "November 1, 2026, 1:30 AM EST"),          # ... second 1:30
    ("2006-04-01T12:00:00Z", "April 1, 2006, 7:00 AM EST"),             # historical: before 2007 DST began in April
    ("2006-04-02T12:00:00Z", "April 2, 2006, 8:00 AM EDT"),
])
def test_winter_summer_midnight_dst_and_history(stored, shown):
    assert at.format_display_datetime(stored) == shown


@pytest.mark.parametrize("stored", [
    "2026-12-07T16:18:00.12345+00:00",     # Supabase drops trailing zeros (the old [:26] cut failed: None)
    "2026-12-07T11:18:00.123456-05:00",    # the old cut dropped this offset: five hours off
    "2026-12-07T16:18:00Z",
    "2026-12-07 16:18:00",                 # legacy naive = UTC
    "2026-12-07T16:18:00.1Z",
    1796660280,                            # epoch seconds
    1796660280000,                         # epoch milliseconds
    "1796660280",
])
def test_every_stored_form_reads_as_the_same_instant(stored):
    assert at.format_display_datetime(stored) == "December 7, 2026, 11:18 AM EST"


def test_an_aware_time_is_never_converted_twice():
    eastern = datetime(2026, 12, 7, 11, 18, tzinfo=NY)          # already Eastern
    utc = datetime(2026, 12, 7, 16, 18, tzinfo=timezone.utc)
    naive_utc = datetime(2026, 12, 7, 16, 18)                    # legacy naive = UTC
    for v in (eastern, utc, naive_utc):
        assert at.format_display_datetime(v) == "December 7, 2026, 11:18 AM EST"
    assert at.to_utc(eastern) == utc
    # The stored UTC form round-trips unchanged.
    assert at.normalize_timestamp_iso("2026-12-07T11:18:00-05:00") == "2026-12-07T16:18:00Z"


def test_late_night_activity_lands_on_the_eastern_date():
    assert at.display_date("2026-12-08T03:30:00Z") == date(2026, 12, 7)   # 10:30 PM EST on the 7th
    assert at.display_date("2026-07-05T03:30:00Z") == date(2026, 7, 4)    # 11:30 PM EDT on the 4th
    assert at.display_today(now=datetime(2026, 12, 8, 3, 30, tzinfo=timezone.utc)) == date(2026, 12, 7)
    assert at.display_today(now=datetime(2026, 12, 8, 5, 0, tzinfo=timezone.utc)) == date(2026, 12, 8)


def test_date_clock_and_name_stamp():
    assert at.format_display_date("2026-12-08T03:30:00Z") == "December 7, 2026"
    assert at.format_display_date(date(2026, 12, 7)) == "December 7, 2026"       # a date is shown as it is
    assert at.format_display_clock("2026-12-07T16:18:05Z") == "11:18 AM EST"
    assert at.format_display_clock("2026-12-07T16:18:05Z", seconds=True) == "11:18:05 AM EST"
    assert at.display_stamp("2026-12-08T03:30:00Z") == "2026-12-07 22:30"
    import re

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", at.display_stamp())  # Multitrack's automatic-name shape


def test_unreadable_values_fall_back():
    for v in (None, "", "not a time", True, date(2026, 1, 1)):
        assert at.format_display_datetime(v, fallback="—") == "—"
    assert at.display_date("garbage") is None


def test_the_account_zone_is_the_single_answer_and_falls_back_to_new_york():
    assert at.display_timezone() == NY and at.display_timezone({}) == NY
    assert at.display_timezone({at.USER_TIMEZONE_KEY: "Europe/London"}) == ZoneInfo("Europe/London")
    assert at.display_timezone({"practice_log_timezone": "America/Chicago"}) == ZoneInfo("America/Chicago")
    assert at.display_timezone({at.USER_TIMEZONE_KEY: "Not/AZone"}) == NY
    london = {at.USER_TIMEZONE_KEY: "Europe/London"}
    assert at.format_display_datetime("2026-12-07T16:18:00Z", london) == "December 7, 2026, 4:18 PM GMT"


def test_no_fixed_offsets_in_the_standard():
    src = open(at.__file__, encoding="utf-8").read()
    assert "timedelta(hours=-5)" not in src and "timedelta(hours=-4)" not in src
    assert "UTC-5" not in src and "UTC-4" not in src
