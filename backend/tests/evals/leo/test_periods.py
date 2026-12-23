"""A window of thirty days is thirty days in every way an answer writes it."""

from datetime import date

import pytest

from tests.evals.leo.periods import odd_months

TODAY = date(2026, 12, 23)


@pytest.mark.parametrize(
    "text",
    ["(24.11–23.12)", "24 ноября — 23 декабря", "с 24 ноября по 23 декабря 2026",
     "2026-11-24 to 2026-12-23", "Nov 24 – Dec 23, 2026", "24 November to 23 December",
     "25.10–23.11.2026", "с 7 по 18 декабря", "17–23 декабря"],
)  # fmt: skip
def test_a_right_window_or_another_period_passes(text: str) -> None:
    assert odd_months(text, TODAY) == []


@pytest.mark.parametrize(
    ("text", "days"),
    [("24.10–23.11", 31), ("26 ноября — 22 декабря", 27), ("Nov 23 to Dec 23", 31)],
)
def test_a_window_a_day_off_is_named(text: str, days: int) -> None:
    assert odd_months(text, TODAY) == [f"{text} is {days} days"]


def test_a_window_over_the_new_year_is_counted() -> None:
    assert odd_months("05.12–03.01", date(2027, 1, 3)) == []
    assert odd_months("04.12–03.01", date(2027, 1, 3)) == ["04.12–03.01 is 31 days"]
