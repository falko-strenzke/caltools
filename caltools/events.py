"""Upcoming events: expansion of recurring events and description of their rules. No I/O."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, tzinfo
from typing import Iterable

from .caldav_client import _event_end, _to_aware
from .report import _WEEKDAYS, format_date

# Occurrences skipped in a row (cancelled ones) before a series is given up on.
_MAX_SKIPPED = 1000

_BYDAY = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
_RULE_KEYS = {"FREQ", "INTERVAL", "BYDAY", "UNTIL", "COUNT", "WKST"}

_RULE_TEXT = {
    "de": {
        "DAILY": ("täglich", "alle {n} Tage"),
        "WEEKLY": ("wöchentlich", "alle {n} Wochen"),
        "MONTHLY": ("monatlich", "alle {n} Monate"),
        "YEARLY": ("jährlich", "alle {n} Jahre"),
        "until": " bis {date}",
        "count": ", {n} Termine",
        "rdate": "einzelne Wiederholungstermine",
    },
    "en": {
        "DAILY": ("daily", "every {n} days"),
        "WEEKLY": ("weekly", "every {n} weeks"),
        "MONTHLY": ("monthly", "every {n} months"),
        "YEARLY": ("yearly", "every {n} years"),
        "until": " until {date}",
        "count": ", {n} times",
        "rdate": "additional dates",
    },
}


@dataclass(frozen=True)
class Event:
    start: datetime
    end: datetime  # exclusive; midnight after the last day for all-day events
    all_day: bool
    summary: str
    rule: str | None = None  # description of the repetition rule, None for one-off events
    cancelled: bool = False


def _is_cancelled(vevent) -> bool:
    return str(vevent.get("STATUS", "")).upper() == "CANCELLED"


def _describe_rrule(rrule, lang: str, tz: tzinfo) -> str | None:
    """Describe a simple RRULE in words, or return None if it is not a simple one."""
    text = _RULE_TEXT[lang]
    if not set(rrule) <= _RULE_KEYS:
        return None
    freq = str((rrule.get("FREQ") or [""])[0]).upper()
    if freq not in text:
        return None
    interval = int((rrule.get("INTERVAL") or [1])[0])
    result = text[freq][0] if interval == 1 else text[freq][1].format(n=interval)
    days = [str(d).upper() for d in rrule.get("BYDAY") or []]
    if days:
        if freq != "WEEKLY" or any(d not in _BYDAY for d in days):
            return None
        result += f" ({', '.join(_WEEKDAYS[lang][_BYDAY.index(d)] for d in days)})"
    until = (rrule.get("UNTIL") or [None])[0]
    if until is not None:
        if isinstance(until, datetime):
            until = _to_aware(until, tz).date()
        result += text["until"].format(date=format_date(until, lang))
    elif rrule.get("COUNT"):
        result += text["count"].format(n=int(rrule["COUNT"][0]))
    return result


def describe_rule(vevent, lang: str, tz: tzinfo) -> str | None:
    """Describe the repetition rule of a master VEVENT, None if it does not recur.

    Common rules are put in words; anything else is shown as the raw RRULE.
    """
    rrule = vevent.get("RRULE")
    if rrule is None:
        return _RULE_TEXT[lang]["rdate"] if vevent.get("RDATE") is not None else None
    if isinstance(rrule, list):  # several RRULE properties
        return "; ".join(r.to_ical().decode() for r in rrule)
    return _describe_rrule(rrule, lang, tz) or rrule.to_ical().decode()


def _to_event(vevent, tz: tzinfo, rule: str | None) -> Event | None:
    dtstart = vevent.get("DTSTART")
    if dtstart is None:
        return None
    start = dtstart.dt
    end = _event_end(vevent, start)
    summary = str(vevent.get("SUMMARY", ""))
    cancelled = _is_cancelled(vevent)
    if isinstance(start, datetime):
        start_aware = _to_aware(start, tz)
        if isinstance(end, datetime):
            end_aware = _to_aware(end, tz)
        else:  # mixed value types are invalid; be lenient
            end_aware = datetime.combine(end, time.min, tz)
        return Event(start_aware, max(start_aware, end_aware), False, summary, rule, cancelled)
    end_date = end.date() if isinstance(end, datetime) else end
    start_aware = datetime.combine(start, time.min, tz)
    end_aware = datetime.combine(end_date, time.min, tz)
    return Event(start_aware, max(start_aware, end_aware), True, summary, rule, cancelled)


def _split_by_uid(calendar) -> list:
    """Return one calendar per UID, so that every series can be expanded on its own."""
    from icalendar import Calendar

    groups: dict[str, list] = {}
    others = []
    for component in calendar.subcomponents:
        if component.name == "VEVENT":
            groups.setdefault(str(component.get("UID", "")), []).append(component)
        else:
            others.append(component)  # VTIMEZONE definitions
    result = []
    for vevents in groups.values():
        single = Calendar()
        for key, value in calendar.items():
            single[key] = value
        for component in others + vevents:
            single.add_component(component)
        result.append(single)
    return result


def _series_events(
    calendar, now: datetime, horizon: datetime, tz: tzinfo, lang: str, include_cancelled: bool
) -> list[Event]:
    import recurring_ical_events

    vevents = calendar.walk("VEVENT")
    all_cancelled = all(_is_cancelled(v) for v in vevents)
    if all_cancelled and not include_cancelled:
        return []
    rule = None
    for vevent in vevents:
        if vevent.get("RECURRENCE-ID") is None:
            rule = rule or describe_rule(vevent, lang, tz)

    events: list[Event] = []
    have_next = False  # a not cancelled occurrence of the series is listed
    skipped = 0
    for occurrence in recurring_ical_events.of(calendar).after(now):
        event = _to_event(occurrence, tz, rule)
        if event is None or not (event.end > now or event.start >= now):
            continue
        beyond = rule is not None and event.start >= horizon
        if beyond and (have_next or all_cancelled):
            break
        if event.cancelled and (beyond or not include_cancelled):
            skipped += 1
            if skipped > _MAX_SKIPPED:
                break
            continue
        events.append(event)
        if not event.cancelled:
            have_next = True
            skipped = 0
        if beyond:
            break
    return events


def upcoming_events(
    calendars: Iterable,
    now: datetime,
    horizon: datetime,
    tz: tzinfo,
    lang: str,
    include_cancelled: bool = False,
) -> list[Event]:
    """Return the events of the icalendar `calendars` that are not completed at `now`.

    One-off events are returned without a time limit. Of a recurring event the occurrences
    starting before `horizon` are returned, and always its next occurrence. Cancelled events
    are left out unless `include_cancelled` is set.
    """
    events: list[Event] = []
    for calendar in calendars:
        for single in _split_by_uid(calendar):
            events.extend(_series_events(single, now, horizon, tz, lang, include_cancelled))
    return sorted(events, key=lambda e: (e.start, e.end, e.summary))
