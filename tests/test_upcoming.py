from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import icalendar
import pytest

from caltools.events import describe_rule, upcoming_events

TZ = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=TZ)  # a Monday
HORIZON = NOW + timedelta(weeks=4)


def cal(*vevents):
    body = "".join(f"BEGIN:VEVENT\n{v.strip()}\nEND:VEVENT\n" for v in vevents)
    return icalendar.Calendar.from_ical(f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//test//EN\n{body}END:VCALENDAR\n")


def upcoming(*vevents, lang="de", include_cancelled=False):
    return upcoming_events([cal(*vevents)], NOW, HORIZON, TZ, lang, include_cancelled)


def starts(events):
    return [e.start.strftime("%Y-%m-%d %H:%M") for e in events]


WEEKLY = """
UID:weekly
SUMMARY:Team
DTSTART;TZID=Europe/Berlin:20261006T100000
DTEND;TZID=Europe/Berlin:20261006T110000
RRULE:FREQ=WEEKLY;BYDAY=TU
"""


def test_one_off_events_have_no_time_limit():
    events = upcoming(
        "UID:past\nSUMMARY:Past\nDTSTART:20261130T090000Z\nDTEND:20261130T100000Z",
        "UID:far\nSUMMARY:Far\nDTSTART:20280317T130000Z\nDTEND:20280317T140000Z",
    )
    assert [(e.summary, e.rule) for e in events] == [("Far", None)]
    assert starts(events) == ["2028-03-17 14:00"]


def test_running_events_are_listed():
    events = upcoming(
        "UID:running\nSUMMARY:Running\nDTSTART:20261130T100000Z\nDTEND:20261130T120000Z",
        "UID:ends-now\nSUMMARY:Ends now\nDTSTART:20261130T100000Z\nDTEND:20261130T110000Z",
        "UID:daily\nSUMMARY:Daily\nDTSTART;TZID=Europe/Berlin:20261101T113000\n"
        "DTEND;TZID=Europe/Berlin:20261101T123000\nRRULE:FREQ=DAILY;COUNT=31",
    )
    assert [e.summary for e in events] == ["Running", "Daily", "Daily"]
    assert starts(events) == ["2026-11-30 11:00", "2026-11-30 11:30", "2026-12-01 11:30"]


def test_weekly_series_within_horizon_with_rule():
    events = upcoming(WEEKLY)
    assert starts(events) == ["2026-12-01 10:00", "2026-12-08 10:00", "2026-12-15 10:00", "2026-12-22 10:00"]
    assert {e.rule for e in events} == {"wöchentlich (Di)"}
    assert not any(e.all_day or e.cancelled for e in events)


def test_exdate_and_override():
    events = upcoming(
        WEEKLY.strip() + "\nEXDATE;TZID=Europe/Berlin:20261208T100000",
        "UID:weekly\nSUMMARY:Team (moved)\nRECURRENCE-ID;TZID=Europe/Berlin:20261215T100000\n"
        "DTSTART;TZID=Europe/Berlin:20261216T140000\nDTEND;TZID=Europe/Berlin:20261216T150000",
    )
    assert starts(events) == ["2026-12-01 10:00", "2026-12-16 14:00", "2026-12-22 10:00"]
    assert events[1].summary == "Team (moved)" and events[1].rule == "wöchentlich (Di)"


def test_ended_series_yields_nothing():
    assert upcoming(WEEKLY.replace("BYDAY=TU", "BYDAY=TU;UNTIL=20261124T230000Z")) == []


def test_next_occurrence_beyond_horizon_is_listed():
    events = upcoming(
        "UID:yearly\nSUMMARY:Birthday\nDTSTART;VALUE=DATE:20200615\nRRULE:FREQ=YEARLY",
        WEEKLY,
    )
    yearly = [e for e in events if e.summary == "Birthday"]
    assert starts(yearly) == ["2027-06-15 00:00"]
    assert yearly[0].all_day and yearly[0].end == datetime(2027, 6, 16, tzinfo=TZ)
    assert yearly[0].rule == "jährlich"
    assert len(events) == 5 and events[-1] is yearly[0]


def test_cancelled_one_off_and_series():
    vevents = (
        "UID:c1\nSUMMARY:Off\nSTATUS:CANCELLED\nDTSTART:20261205T090000Z\nDTEND:20261205T100000Z",
        WEEKLY.strip() + "\nSTATUS:CANCELLED",
    )
    assert upcoming(*vevents) == []
    events = upcoming(*vevents, include_cancelled=True)
    assert [e.summary for e in events] == ["Team", "Off", "Team", "Team", "Team"]
    assert all(e.cancelled for e in events)


def test_cancelled_occurrence():
    override = (
        "UID:weekly\nSUMMARY:Team\nSTATUS:CANCELLED\nRECURRENCE-ID;TZID=Europe/Berlin:20261201T100000\n"
        "DTSTART;TZID=Europe/Berlin:20261201T100000\nDTEND;TZID=Europe/Berlin:20261201T110000"
    )
    assert starts(upcoming(WEEKLY, override)) == ["2026-12-08 10:00", "2026-12-15 10:00", "2026-12-22 10:00"]
    events = upcoming(WEEKLY, override, include_cancelled=True)
    assert [e.cancelled for e in events] == [True, False, False, False]


def test_cancelled_next_occurrence_beyond_horizon_is_skipped():
    yearly = "UID:y\nSUMMARY:Review\nDTSTART:20200301T090000Z\nDTEND:20200301T100000Z\nRRULE:FREQ=YEARLY"
    override = (
        "UID:y\nSUMMARY:Review\nSTATUS:CANCELLED\nRECURRENCE-ID:20270301T090000Z\n"
        "DTSTART:20270301T090000Z\nDTEND:20270301T100000Z"
    )
    for include_cancelled in (False, True):
        events = upcoming(yearly, override, include_cancelled=include_cancelled)
        assert starts(events) == ["2028-03-01 10:00"]


def test_zero_length_and_floating_events():
    events = upcoming(
        "UID:z\nSUMMARY:Deadline\nDTSTART:20261201T080000Z",
        "UID:f\nSUMMARY:Floating\nDTSTART:20261202T080000\nDTEND:20261202T090000",
    )
    assert starts(events) == ["2026-12-01 09:00", "2026-12-02 08:00"]
    assert events[0].start == events[0].end


@pytest.mark.parametrize("rrule, de, en", [
    ("FREQ=DAILY", "täglich", "daily"),
    ("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE", "alle 2 Wochen (Mo, Mi)", "every 2 weeks (Mon, Wed)"),
    ("FREQ=MONTHLY;COUNT=6", "monatlich, 6 Termine", "monthly, 6 times"),
    ("FREQ=WEEKLY;UNTIL=20270331T220000Z", "wöchentlich bis 01.04.2027", "weekly until 1 Apr 2027"),
    ("FREQ=YEARLY;INTERVAL=3;UNTIL=20300101", "alle 3 Jahre bis 01.01.2030", "every 3 years until 1 Jan 2030"),
    ("FREQ=MONTHLY;BYDAY=1MO", "FREQ=MONTHLY;BYDAY=1MO", "FREQ=MONTHLY;BYDAY=1MO"),
    ("FREQ=MONTHLY;BYMONTHDAY=15", "FREQ=MONTHLY;BYMONTHDAY=15", "FREQ=MONTHLY;BYMONTHDAY=15"),
])
def test_describe_rule(rrule, de, en):
    vevent = cal(f"UID:r\nSUMMARY:R\nDTSTART:20261006T080000Z\nRRULE:{rrule}").walk("VEVENT")[0]
    assert describe_rule(vevent, "de", TZ) == de
    assert describe_rule(vevent, "en", TZ) == en


def test_describe_rule_rdate_and_none():
    vevent = cal("UID:r\nSUMMARY:R\nDTSTART:20261006T080000Z\nRDATE:20261207T080000Z").walk("VEVENT")[0]
    assert describe_rule(vevent, "de", TZ) == "einzelne Wiederholungstermine"
    assert describe_rule(vevent, "en", TZ) == "additional dates"
    vevent = cal("UID:r\nSUMMARY:R\nDTSTART:20261006T080000Z").walk("VEVENT")[0]
    assert describe_rule(vevent, "de", TZ) is None
