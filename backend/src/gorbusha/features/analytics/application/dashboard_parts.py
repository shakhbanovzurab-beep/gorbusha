"""Shared dashboard values: points, periods and folded catalogue totals (G6.3)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from gorbusha.features.analytics.infrastructure.records import AccountDaily


@dataclass(frozen=True, slots=True)
class Point:
    """One chart point: a day or the first day of a month."""

    day: date
    amount: Decimal


def months(start: date, end: date) -> Iterable[date]:
    current = start.replace(day=1)
    while current <= end:
        yield current
        current = date(
            current.year + (1 if current.month == 12 else 0),
            1 if current.month == 12 else current.month + 1,
            1,
        )


def days(start: date, end: date) -> Iterable[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def delta(current: Decimal, previous: Decimal) -> float | None:
    if previous == 0:
        return None
    return float((current - previous) / previous * 100)


def merged(
    rows: Sequence[AccountDaily], field: str, amount_field: str
) -> tuple[dict[str, Any], ...]:
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        for item in getattr(row, field):
            key = str(item["id"]) if "id" in item else str(item["key"])
            current = found.setdefault(key, {**item, amount_field: 0.0})
            current[amount_field] = current.get(amount_field, 0.0) + float(
                item.get(amount_field, 0)
            )
            for name in ("orders", "quantity", "count"):
                if name in item:
                    current[name] = current.get(name, 0) + int(item[name])
    return tuple(
        sorted(
            found.values(), key=lambda item: (-item.get(amount_field, 0), str(item.get("name", "")))
        )
    )
