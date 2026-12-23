"""Leo's `analytics.summary`: each side's own money over a period and the equal one before."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.application.account_summary import SummaryPeriod
from gorbusha.features.analytics.channels.agent_tools import (
    SummaryArgs,
    SummaryOutput,
    analytics_tools,
)
from gorbusha.features.analytics.infrastructure.records import AccountDaily
from tests.doubles.business_calendar import MOSCOW
from tests.features.analytics.test_agent_query import context, ports, seed_store
from tests.harness.database_access import DatabaseAccess


def day_row(account: uuid.UUID, day: date, **figures: int) -> AccountDaily:
    """One projected day of an account; money and counts by name."""
    return AccountDaily(account_id=account, day=day, **figures)


async def summary(
    db: DatabaseAccess, org: uuid.UUID, user: uuid.UUID, period: SummaryPeriod
) -> SummaryOutput:
    tool = analytics_tools(db.transactions, ports(), MOSCOW)[0]
    assert isinstance(tool, ReadTool)
    answer = await tool.run(SummaryArgs(period=period), context(org, user))
    assert isinstance(answer.output, SummaryOutput)
    return answer.output


async def test_a_store_s_sales_and_purchases_are_different_money(db: DatabaseAccess) -> None:
    store, user, _offers = await seed_store(db)
    today = MOSCOW.date_of(datetime.now(UTC))
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add_all(
            [
                day_row(store, today, revenue=300, margin=90, sales=3, purchases=1000, orders=2),
                day_row(store, today - timedelta(days=29), revenue=100, margin=10, sales=1),
                day_row(store, today - timedelta(days=30), revenue=200, margin=50, sales=2),
                day_row(store, today - timedelta(days=60), revenue=7000, sales=1),
            ]
        )

    month = await summary(db, store, user, "month")

    assert (month.start, month.end) == (today - timedelta(days=29), today)
    assert (month.previous_start, month.previous_end) == (
        today - timedelta(days=59),
        today - timedelta(days=30),
    )
    assert (month.revenue.value, month.revenue.previous) == (Decimal(400), Decimal(200))
    assert month.revenue.delta_percent == 100.0
    assert (month.margin.value, month.margin.delta_percent) == (Decimal(100), 100.0)
    assert month.purchases is not None
    assert (month.purchases.value, month.purchases.delta_percent) == (Decimal(1000), None)
    assert month.average_sale is not None
    assert month.average_sale.value == Decimal(100)
    assert month.average_order.value == Decimal(500)
    assert (month.products, month.out_of_stock) == (None, None)


async def test_a_supplier_s_quarter_is_a_quarter(db: DatabaseAccess) -> None:
    _store, _user, offers = await seed_store(db)
    supplier, person = offers[0][0], uuid.uuid4()
    today = MOSCOW.date_of(datetime.now(UTC))
    async with db.transactions.begin(TenancyScope(person, supplier)) as session:
        session.add_all(
            [
                day_row(supplier, today, revenue=500, margin=50, orders=1, catalog_products=8),
                day_row(supplier, today - timedelta(days=60), revenue=1500, margin=1, orders=3),
                day_row(supplier, today - timedelta(days=100), revenue=1000, orders=1),
            ]
        )

    quarter = await summary(db, supplier, person, "quarter")
    month = await summary(db, supplier, person, "month")

    assert (quarter.revenue.value, quarter.revenue.previous) == (Decimal(2000), Decimal(1000))
    assert (month.revenue.value, month.revenue.previous) == (Decimal(500), Decimal())
    assert quarter.average_order.value == Decimal(500)
    assert (quarter.purchases, quarter.sales, quarter.open_drafts) == (None, None, None)
    assert quarter.products == 8
