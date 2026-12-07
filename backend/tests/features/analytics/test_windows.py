"""The dashboard windows (G6.1)."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import cast

from gorbusha.features.analytics.application.supplier import _points
from gorbusha.features.analytics.domain.windows import SupplierPeriod, supplier_window
from gorbusha.features.analytics.infrastructure.records import AccountDaily


def test_the_supplier_all_time_window_reaches_before_any_history() -> None:
    today = date(2026, 12, 7)

    window = supplier_window(SupplierPeriod.ALL, today)

    assert (window.start, window.end) == (date.min, today)
    assert (window.previous_start, window.previous_end) == (date.min, date.min)


def test_all_time_points_aggregate_history_by_month() -> None:
    rows = [
        SimpleNamespace(day=date(2026, 1, 15), revenue=Decimal("100")),
        SimpleNamespace(day=date(2026, 2, 1), revenue=Decimal("50")),
    ]
    points = _points(
        cast("Sequence[AccountDaily]", rows), date.min, date(2026, 2, 28), SupplierPeriod.ALL
    )

    assert [(point.day, point.amount) for point in points] == [
        (date(2026, 1, 1), Decimal("100")),
        (date(2026, 2, 1), Decimal("50")),
    ]
