from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from caltools.events import Event
from caltools.freebusy import DayResult
from caltools.report import render, render_events

TZ = ZoneInfo("Europe/Berlin")


def dt(day, h, m=0):
    return datetime(2026, 10, day, h, m, tzinfo=TZ)


RESULTS = [
    DayResult(date(2026, 10, 12), [(dt(12, 9), dt(12, 11, 30)), (dt(12, 14), dt(12, 17))]),
    DayResult(date(2026, 10, 13), [(dt(13, 9), dt(13, 17))]),
    DayResult(date(2026, 10, 14), []),
    DayResult(date(2026, 10, 15), [(dt(15, 9), dt(15, 10))]),
]


def test_render_de():
    out = render(RESULTS, "de", date(2026, 10, 12), date(2026, 10, 15), time(9), time(17))
    assert out == (
        "Freie Zeiten vom 12.10.2026 bis 15.10.2026 (Arbeitszeit 09:00–17:00):\n"
        "\n"
        "Mo, 12.10.2026: 09:00–11:30, 14:00–17:00\n"
        "Di, 13.10.2026: ganztägig frei\n"
        "Mi, 14.10.2026: keine freien Zeiten\n"
        "Do, 15.10.2026: 09:00–10:00\n"
    )


def test_render_en():
    out = render(RESULTS, "en", date(2026, 10, 12), date(2026, 10, 15), time(9), time(17))
    assert out == (
        "Available times from 12 Oct 2026 to 15 Oct 2026 (working hours 09:00–17:00):\n"
        "\n"
        "Mon, 12 Oct 2026: 09:00–11:30, 14:00–17:00\n"
        "Tue, 13 Oct 2026: free all day\n"
        "Wed, 14 Oct 2026: no free times\n"
        "Thu, 15 Oct 2026: 09:00–10:00\n"
    )


def test_render_no_working_days():
    out = render([], "de", date(2026, 10, 17), date(2026, 10, 18), time(9), time(17))
    assert out.endswith("\n\nKeine Arbeitstage im Zeitraum.\n")
    out = render([], "en", date(2026, 10, 17), date(2026, 10, 18), time(9), time(17))
    assert out.endswith("No working days in this period.\n")


def test_render_unknown_language():
    with pytest.raises(ValueError):
        render([], "fr", date(2026, 10, 17), date(2026, 10, 18), time(9), time(17))


def ev(start, end, summary, all_day=False, rule=None, cancelled=False):
    return Event(start, end, all_day, summary, rule, cancelled)


def dec(day, h=0, m=0):
    return datetime(2026, 12, day, h, m, tzinfo=TZ)


EVENTS = [
    ev(dec(1, 10), dec(1, 11), "Team", rule="wöchentlich (Di)"),
    ev(dec(2, 8), dec(2, 8), "Deadline"),
    ev(dec(3), dec(4), "Messe", all_day=True),
    ev(dec(5), dec(8), "", all_day=True),
    ev(dec(8, 10), dec(8, 11), "Team", rule="wöchentlich (Di)", cancelled=True),
    ev(dec(9, 22), dec(10, 2), "Nachtschicht", cancelled=True),
]


def test_render_events_de():
    out = render_events(EVENTS, "de", "work", date(2026, 11, 30), date(2026, 12, 28))
    assert out == (
        "Termine im Kalender 'work' ab 30.11.2026 "
        "(Serientermine bis 28.12.2026, mindestens der nächste Termin):\n"
        "\n"
        "Di, 01.12.2026 10:00–11:00                   Team  [wöchentlich (Di)]\n"
        "Mi, 02.12.2026 08:00                         Deadline\n"
        "Do, 03.12.2026 ganztägig                     Messe\n"
        "Sa, 05.12.2026 – Mo, 07.12.2026 ganztägig    (ohne Titel)\n"
        "Di, 08.12.2026 10:00–11:00                   Team  [wöchentlich (Di)] (abgesagt)\n"
        "Mi, 09.12.2026 22:00 – Do, 10.12.2026 02:00  Nachtschicht (abgesagt)\n"
    )


def test_render_events_en():
    out = render_events(EVENTS[:3], "en", "work", date(2026, 11, 30), date(2026, 12, 28))
    assert out == (
        "Events in calendar 'work' from 30 Nov 2026 "
        "(recurring events until 28 Dec 2026, at least the next occurrence):\n"
        "\n"
        "Tue, 1 Dec 2026 10:00–11:00  Team  [wöchentlich (Di)]\n"
        "Wed, 2 Dec 2026 08:00        Deadline\n"
        "Thu, 3 Dec 2026 all day      Messe\n"
    )


def test_render_events_empty_and_unknown_language():
    out = render_events([], "de", "work", date(2026, 11, 30), date(2026, 12, 28))
    assert out.endswith("\n\nKeine künftigen Termine.\n") and "'work'" in out
    out = render_events([], "en", "work", date(2026, 11, 30), date(2026, 12, 28))
    assert out.endswith("No upcoming events.\n")
    with pytest.raises(ValueError):
        render_events([], "fr", "work", date(2026, 11, 30), date(2026, 12, 28))
