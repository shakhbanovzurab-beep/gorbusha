"""Sale money and stable ingestion hashes (G3.1)."""

from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.features.sales.domain.sales import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
    cost_of,
    margin_of,
    request_hash,
    total_of,
)

LINES = (
    SaleLine("A-1", "Phone", 2, Decimal("1000.50"), Decimal("800")),
    SaleLine("B-2", "Case", 1, Decimal("500"), Decimal("200")),
)


def draft() -> SaleDraft:
    return SaleDraft(
        external_id="tg-1",
        channel=SaleChannel.TELEGRAM,
        status=SaleStatus.PAID,
        customer="Анна",
        lines=LINES,
        bot_username="shop_bot",
        occurred_at=datetime(2026, 11, 23, 9, tzinfo=UTC),
    )


def test_totals_and_margin_are_money_not_quantities() -> None:
    assert total_of(LINES) == Decimal("2501.00")
    assert cost_of(LINES) == Decimal("1800")
    assert margin_of(LINES) == Decimal("701.00")


def test_the_hash_ignores_formatting_but_not_quantities() -> None:
    first = request_hash(draft())
    second = request_hash(draft())
    changed = SaleDraft(
        external_id="tg-1",
        channel=SaleChannel.TELEGRAM,
        status=SaleStatus.PAID,
        customer="Анна",
        lines=(SaleLine("A-1", "Phone", 3, Decimal("1000.50"), Decimal("800")), LINES[1]),
        bot_username="shop_bot",
        occurred_at=datetime(2026, 11, 23, 9, tzinfo=UTC),
    )

    assert first == second
    assert request_hash(changed) != first
