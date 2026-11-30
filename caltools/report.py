"""Render free-time overviews and event lists as plain text in German or English."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from .freebusy import DayResult

if TYPE_CHECKING:
    from .events import Event

_WEEKDAYS = {
    "de": ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
}
_MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_TEXT = {
    "de": {
        "header": "Freie Zeiten vom {first} bis {last} (Arbeitszeit {start}–{end}):",
        "all_day": "ganztägig frei",
        "none": "keine freien Zeiten",
        "no_days": "Keine Arbeitstage im Zeitraum.",
        "events_header": "Termine im Kalender '{calendar}' ab {today} "
        "(Serientermine bis {until}, mindestens der nächste Termin):",
        "no_events": "Keine künftigen Termine.",
        "event_all_day": "ganztägig",
        "no_title": "(ohne Titel)",
        "cancelled": "abgesagt",
    },
    "en": {
        "header": "Available times from {first} to {last} (working hours {start}–{end}):",
        "all_day": "free all day",
        "none": "no free times",
        "no_days": "No working days in this period.",
        "events_header": "Events in calendar '{calendar}' from {today} "
        "(recurring events until {until}, at least the next occurrence):",
        "no_events": "No upcoming events.",
        "event_all_day": "all day",
        "no_title": "(no title)",
        "cancelled": "cancelled",
    },
}


def format_date(day: date, lang: str) -> str:
    if lang == "de":
        return f"{day.day:02d}.{day.month:02d}.{day.year}"
    return f"{day.day} {_MONTHS_EN[day.month - 1]} {day.year}"


def format_time(value: time | datetime) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def format_day_line(result: DayResult, lang: str, work_start: time, work_end: time) -> str:
    text = _TEXT[lang]
    label = f"{_WEEKDAYS[lang][result.day.weekday()]}, {format_date(result.day, lang)}"
    if not result.free:
        body = text["none"]
    elif (
        len(result.free) == 1
        and result.free[0][0].time() == work_start
        and result.free[0][1].time() == work_end
    ):
        body = text["all_day"]
    else:
        body = ", ".join(f"{format_time(s)}–{format_time(e)}" for s, e in result.free)
    return f"{label}: {body}"


def render(
    results: list[DayResult],
    lang: str,
    first: date,
    last: date,
    work_start: time,
    work_end: time,
) -> str:
    if lang not in _TEXT:
        raise ValueError(f"unsupported language '{lang}'")
    text = _TEXT[lang]
    lines = [
        text["header"].format(
            first=format_date(first, lang),
            last=format_date(last, lang),
            start=format_time(work_start),
            end=format_time(work_end),
        ),
        "",
    ]
    if not results:
        lines.append(text["no_days"])
    for result in results:
        lines.append(format_day_line(result, lang, work_start, work_end))
    return "\n".join(lines) + "\n"


def _day_label(day: date, lang: str) -> str:
    return f"{_WEEKDAYS[lang][day.weekday()]}, {format_date(day, lang)}"


def _format_when(event: Event, lang: str) -> str:
    first = event.start.date()
    if event.all_day:
        last = max(first, event.end.date() - timedelta(days=1))
        days = _day_label(first, lang)
        if last != first:
            days += f" – {_day_label(last, lang)}"
        return f"{days} {_TEXT[lang]['event_all_day']}"
    start = f"{_day_label(first, lang)} {format_time(event.start)}"
    if event.end == event.start:
        return start
    if event.end.date() == first:
        return f"{start}–{format_time(event.end)}"
    return f"{start} – {_day_label(event.end.date(), lang)} {format_time(event.end)}"


def render_events(
    events: list[Event], lang: str, calendar: str, today: date, recurring_until: date
) -> str:
    if lang not in _TEXT:
        raise ValueError(f"unsupported language '{lang}'")
    text = _TEXT[lang]
    lines = [
        text["events_header"].format(
            calendar=calendar,
            today=format_date(today, lang),
            until=format_date(recurring_until, lang),
        ),
        "",
    ]
    if not events:
        lines.append(text["no_events"])
    whens = [_format_when(event, lang) for event in events]
    width = max(map(len, whens), default=0)
    for event, when in zip(events, whens):
        line = f"{when:<{width}}  {event.summary or text['no_title']}"
        if event.rule:
            line += f"  [{event.rule}]"
        if event.cancelled:
            line += f" ({text['cancelled']})"
        lines.append(line)
    return "\n".join(lines) + "\n"
