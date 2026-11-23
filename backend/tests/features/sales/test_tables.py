"""The sales tables and their store isolation (G3.1)."""

import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_sales_tables_exist_in_both_homes(run_slot: RunSlot) -> None:
    for home in Home:
        for table in ("sales", "sale_items"):
            assert await fetch_value(
                run_slot.claimed.connections[home],
                "SELECT to_regclass(%s) IS NOT NULL",
                (f"public.{table}",),
            )


async def test_a_foreign_store_cannot_read_a_sale(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, mine, theirs = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    sale_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
        session.add(
            Sale(
                id=sale_id,
                org_id=mine,
                number="ПР-00001",
                channel="site",
                status="paid",
                customer="Анна",
                total=Decimal("1000"),
                cost=Decimal("700"),
                margin=Decimal("300"),
            )
        )
        await session.flush()
        session.add(
            SaleItem(
                id=uuid.uuid4(),
                sale_id=sale_id,
                org_id=mine,
                sku="A-1",
                name="Phone",
                quantity=1,
                price=Decimal("1000"),
                cost=Decimal("700"),
            )
        )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, mine), read_only=True
    ) as session:
        assert [row.number for row in await session.scalars(sa.select(Sale))] == ["ПР-00001"]
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, theirs), read_only=True
    ) as session:
        assert list(await session.scalars(sa.select(Sale))) == []
        assert list(await session.scalars(sa.select(SaleItem))) == []

    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
            session.add(
                Sale(
                    id=uuid.uuid4(),
                    org_id=theirs,
                    number="ПР-00002",
                    channel="site",
                    status="paid",
                    total=Decimal("1"),
                    cost=Decimal("0"),
                    margin=Decimal("1"),
                )
            )
