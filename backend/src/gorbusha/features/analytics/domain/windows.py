"""The windows the three dashboards count in (G6.1).

The supplier dashboard reads a day, a week, 30 days, 12 months or everything; the store and
ecosystem dashboards read their day counts or everything. Every window ends today and its previous
window is the same length immediately before it, so a delta compares like with like. The
boundaries are business days, never UTC (ADR 0058).
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

DAYS_IN_MONTH = 30
MONTHS_IN_YEAR = 12


class SupplierPeriod(StrEnum):
    """The supplier dashboard's period, as its query names it."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"
    ALL = "all"


class StorePeriod(StrEnum):
    """The store dashboard's period, as its query names it."""

    DAY = "1"
    WEEK = "7"
    MONTH = "30"
    QUARTER = "90"
    YEAR = "365"
    ALL = "all"


class EcosystemPeriod(StrEnum):
    """The operator dashboard's period."""

    WEEK = "7d"
    MONTH = "30d"
    QUARTER = "90d"
    ALL = "all"


@dataclass(frozen=True, slots=True)
class Window:
    """A closed range of business days and the window before it."""

    start: date
    end: date
    previous_start: date
    previous_end: date

    @property
    def days(self) -> int:
        """How many days the window holds, both ends counted."""
        return (self.end - self.start).days + 1

    def contains(self, day: date) -> bool:
        """Whether a business day is inside the window."""
        return self.start <= day <= self.end


def supplier_window(period: SupplierPeriod, today: date) -> Window:
    """The supplier window: the last day, 7 days, 30 days or 12 months."""
    if period is SupplierPeriod.DAY:
        return _window(today, today)
    if period is SupplierPeriod.WEEK:
        return _window(today - timedelta(days=6), today)
    if period is SupplierPeriod.MONTH:
        return _window(today - timedelta(days=29), today)
    if period is SupplierPeriod.ALL:
        return Window(start=date.min, end=today, previous_start=date.min, previous_end=date.min)
    start = _months_back(today, MONTHS_IN_YEAR - 1).replace(day=1)
    return _window(start, today)


def store_window(period: StorePeriod, today: date) -> Window:
    """The store window: 7, 30, 90 days or everything the projection holds."""
    return _days_window(period.value, today)


def ecosystem_window(period: EcosystemPeriod, today: date) -> Window:
    """The operator window, in the same three lengths or everything."""
    return _days_window(period.value.removesuffix("d"), today)


def _days_window(period: str, today: date) -> Window:
    if period == "all":
        return Window(start=date.min, end=today, previous_start=date.min, previous_end=date.min)
    days = int(period)
    return _window(today - timedelta(days=days - 1), today)


def _window(start: date, end: date) -> Window:
    length = (end - start).days + 1
    return Window(
        start=start,
        end=end,
        previous_start=start - timedelta(days=length),
        previous_end=start - timedelta(days=1),
    )


def _months_back(day: date, months: int) -> date:
    total = day.year * MONTHS_IN_YEAR + (day.month - 1) - months
    return date(total // MONTHS_IN_YEAR, total % MONTHS_IN_YEAR + 1, 1)
