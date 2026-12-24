"""Recurrence arithmetic: which occurrences of a series fall in a window (G8.5 upgrade).

A series is stored once, in the calendar's time zone, so a weekly 09:00 meeting stays at 09:00
across a daylight-saving change. The window is asked in UTC; the answer gives each occurrence's
start and end in UTC. The first occurrence near the window is computed directly instead of
walking the whole history, so a series that began years ago still expands in a few steps.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, NamedTuple, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_OCCURRENCES: Final = 1_000


class RecurrenceLike(Protocol):
    """What the expansion needs from a stored or a proposed recurrence."""

    @property
    def frequency(self) -> str: ...

    @property
    def interval(self) -> int: ...

    @property
    def until(self) -> datetime | None: ...

    @property
    def count(self) -> int | None: ...


@dataclass(frozen=True, slots=True)
class Occurrence:
    """One time the event takes place."""

    starts_at: datetime
    ends_at: datetime | None


class Window(NamedTuple):
    """The asked stretch of time: the start inside it, the end outside."""

    start: datetime
    end: datetime


def as_utc(moment: datetime) -> datetime:
    """A wall-clock time without a zone is read as UTC; one with a zone is converted."""
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def zone_of(name: str | None) -> ZoneInfo:
    """The calendar's zone; an unknown one falls back to UTC rather than failing a read."""
    try:
        return ZoneInfo(name or "UTC")
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def occurrences(
    original: Occurrence, recurrence: RecurrenceLike, zone: ZoneInfo, window: Window
) -> list[Occurrence]:
    """The series of the original occurrence overlapping the window, earliest first."""
    duration = None if original.ends_at is None else original.ends_at - original.starts_at
    base = original.starts_at.astimezone(zone)
    first = window.start - (duration or timedelta(0))
    index = _first_index(base, recurrence, first)
    found: list[Occurrence] = []
    for number in range(index, index + MAX_OCCURRENCES):
        if recurrence.count is not None and number >= recurrence.count:
            break
        occurrence = _at(base, recurrence.frequency, recurrence.interval * number).astimezone(UTC)
        if recurrence.until is not None and occurrence > recurrence.until:
            break
        if occurrence >= window.end:
            break
        occurrence_end = None if duration is None else occurrence + duration
        if occurrence_end is not None and occurrence_end < window.start:
            continue
        found.append(Occurrence(occurrence, occurrence_end))
    return found


def has_occurrence_from(
    original: Occurrence, recurrence: RecurrenceLike, zone: ZoneInfo, moment: datetime
) -> bool:
    """Whether some turn of the series ends at or after the moment."""
    duration = timedelta(0) if original.ends_at is None else original.ends_at - original.starts_at
    base = original.starts_at.astimezone(zone)
    index = _first_index(base, recurrence, moment - duration)
    if recurrence.count is not None and index >= recurrence.count:
        return False
    starts_at = _at(base, recurrence.frequency, recurrence.interval * index).astimezone(UTC)
    return recurrence.until is None or starts_at <= recurrence.until


def _first_index(base: datetime, recurrence: RecurrenceLike, first: datetime) -> int:
    """The number of the first occurrence whose end is at or after `first`."""
    if first <= base.astimezone(UTC):
        return 0
    step = recurrence.interval
    frequency = recurrence.frequency
    if frequency == "daily":
        estimate = (first - base).days // step
    elif frequency == "weekly":
        estimate = (first - base).days // (7 * step)
    elif frequency == "monthly":
        estimate = _months_between(base, first) // step
    else:
        estimate = _months_between(base, first) // (12 * step)
    estimate = max(0, estimate)
    while estimate > 0 and _at(base, frequency, step * (estimate - 1)).astimezone(UTC) >= first:
        estimate -= 1
    while _at(base, frequency, step * estimate).astimezone(UTC) < first:
        estimate += 1
    return estimate


def _months_between(base: datetime, moment: datetime) -> int:
    return (moment.year - base.year) * 12 + moment.month - base.month


def _at(base: datetime, frequency: str, amount: int) -> datetime:
    if frequency == "daily":
        return base + timedelta(days=amount)
    if frequency == "weekly":
        return base + timedelta(days=7 * amount)
    if frequency == "monthly":
        return _add_months(base, amount)
    return _add_months(base, 12 * amount)


def _add_months(base: datetime, months: int) -> datetime:
    month = base.month - 1 + months
    year, month = base.year + month // 12, month % 12 + 1
    day = min(base.day, _days_in_month(year, month))
    return base.replace(year=year, month=month, day=day)


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return 31
    return (datetime(year, month + 1, 1, tzinfo=UTC) - datetime(year, month, 1, tzinfo=UTC)).days
