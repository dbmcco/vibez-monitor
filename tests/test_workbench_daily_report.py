"""Tests for the Workbench daily vibez report's overnight room summary."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import workbench_daily_report as report  # noqa: E402

ET = ZoneInfo("America/New_York")


def test_night_window_is_the_last_completed_21_to_5():
    # 05:10 ET on 31 Dec: the night is 30 Dec 21:00 -> 31 Dec 05:00 ET
    when = datetime(2026, 12, 31, 5, 10, tzinfo=ET)
    start, end = report.night_window(when)
    assert (start.month, start.day, start.hour) == (12, 30, 21)
    assert (end.month, end.day, end.hour) == (12, 31, 5)


def test_night_window_before_5_is_the_night_that_just_ended():
    when = datetime(2026, 12, 31, 3, 0, tzinfo=ET)
    start, end = report.night_window(when)
    assert (end.month, end.day, end.hour) == (12, 30, 5)
    assert (start.month, start.day, start.hour) == (12, 29, 21)


def _day(**over):
    day = {
        "figures": {
            "messages_24h": 1200,
            "messages_prev_24h": 1000,
            "rooms_24h": 9,
            "senders_24h": 40,
            "links_24h": 3,
            "messages_7d": 5000,
        },
        "senders": [("Ana", 20)],
        "overnight": [
            {
                "room": "Show and Tell",
                "messages": 13,
                "voices": 5,
                "first": "23:14",
                "last": "04:41",
                "top_voices": [("Ana", 4), ("Ben", 3)],
            }
        ],
    }
    day.update(over)
    return day


def test_render_has_an_overnight_section_per_active_room_only():
    text = report.render(_day(), datetime(2026, 12, 31, 5, 10, tzinfo=ET))
    assert "## Overnight by room" in text
    assert "**Show and Tell**" in text
    assert "13 messages" in text and "5 voices" in text
    assert "23:14" in text and "04:41" in text
    assert "Ana (4)" in text
    # the raw 24h fastest-rooms list is gone; the room view is the night only
    assert "Fastest rooms" not in text


def test_render_says_so_when_no_room_was_active_overnight():
    text = report.render(_day(overnight=[]), datetime(2026, 12, 31, 5, 10, tzinfo=ET))
    assert "## Overnight by room" in text
    assert "No room was active overnight" in text


def test_overnight_reads_rows_into_rooms_with_top_voices_and_et_times():
    class Cursor:
        def __init__(self, rows):
            self.rows = rows

        def fetchall(self):
            return self.rows

    rows = [
        ("Show and Tell", 13, 5, datetime(2026, 12, 31, 4, 14, tzinfo=ZoneInfo("UTC")),
         datetime(2026, 12, 31, 9, 41, tzinfo=ZoneInfo("UTC"))),
    ]
    voices = [("Show and Tell", "Ana", 4), ("Show and Tell", "Ben", 3)]

    class Conn:
        def __init__(self):
            self.n = 0

        def execute(self, sql, params=None):
            self.n += 1
            if "count(DISTINCT sender_name)" in sql:
                return Cursor(rows)
            return Cursor(voices)

    when = datetime(2026, 12, 31, 5, 10, tzinfo=ET)
    overnight = report.overnight_rooms(Conn(), *report.night_window(when))
    assert len(overnight) == 1
    one = overnight[0]
    assert one["room"] == "Show and Tell"
    assert one["messages"] == 13 and one["voices"] == 5
    assert one["first"] == "23:14" and one["last"] == "04:41"
    assert one["top_voices"][0] == ("Ana", 4)
