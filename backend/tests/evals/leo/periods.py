"""The windows an answer names: "the last 30 days" must be thirty days, both ends counted.

An answer that names the first and the last day with a sale instead, or starts the window
before a day early, reads as careful and is wrong. Dates are read as digits, or as a day with
its month's name in the two languages the whole suite runs in.
"""

import re
from collections.abc import Iterator
from datetime import date
from typing import Final

MONTH: Final = 30
# Ближе этого к 30 дням — это окно «последние 30 дней» с ошибкой, а не другой период.
NEAR: Final = range(24, 37)
MONTHS: Final = (
    "янв", "фев", "мар", "апр", "ма[йя]", "июн", "июл", "авг", "сен", "окт", "ноя", "дек",
)  # fmt: skip
ENGLISH: Final = (
    "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
)  # fmt: skip
_NAME: Final = "|".join((*MONTHS, *ENGLISH))
_DAY: Final = (
    r"(?:(?P<y{n}>\d{{4}})-(?P<im{n}>\d{{2}})-(?P<id{n}>\d{{2}})"
    r"|(?P<nd{n}>\d{{1,2}})\.(?P<nm{n}>\d{{2}})(?:\.\d{{2,4}})?"
    rf"|(?P<wd{{n}}>\d{{{{1,2}}}})\s+(?P<wm{{n}}>{_NAME})\w*\.?(?:,?\s+\d{{{{4}}}})?"
    rf"|(?P<em{{n}}>{_NAME})\w*\.?\s+(?P<ed{{n}}>\d{{{{1,2}}}})(?:,?\s+\d{{{{4}}}})?)"
)
RANGE: Final = re.compile(
    rf"{_DAY.format(n=1)}\s*(?:–|—|-|\.\.|to|по|through)\s*{_DAY.format(n=2)}", re.IGNORECASE
)


def named_windows(answer: str, today: date) -> Iterator[tuple[str, int]]:
    """Every range of dates in the answer, as written, with its length in days."""
    for found in RANGE.finditer(answer):
        ends = [_day(found, end) for end in ("1", "2")]
        (first_month, first_day), (last_month, last_day) = ends
        try:
            last = date(today.year, last_month, last_day)
            first = date(today.year, first_month, first_day)
        except ValueError:
            continue
        if first > last:
            first = first.replace(year=today.year - 1)
        yield found.group(), (last - first).days + 1


def odd_months(answer: str, today: date) -> list[str]:
    """The ranges that pass for 30 days and are not."""
    return [
        f"{written} is {days} days"
        for written, days in named_windows(answer, today)
        if days in NEAR and days != MONTH
    ]


def _day(found: re.Match[str], end: str) -> tuple[int, int]:
    """The month and the day of one end of a range."""
    part = found.groupdict()
    if part[f"im{end}"]:
        return int(part[f"im{end}"]), int(part[f"id{end}"])
    if part[f"nm{end}"]:
        return int(part[f"nm{end}"]), int(part[f"nd{end}"])
    name = part[f"wm{end}"] or part[f"em{end}"]
    day = part[f"wd{end}"] or part[f"ed{end}"]
    for names in (MONTHS, ENGLISH):
        for number, stem in enumerate(names, start=1):
            if re.match(stem, name, re.IGNORECASE):
                return number, int(day)
    message = f"no month in {found.group()}"
    raise ValueError(message)
