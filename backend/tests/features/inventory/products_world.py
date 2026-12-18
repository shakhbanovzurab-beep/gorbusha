"""Seed data for the store assortment tests."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess


async def seed(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    store_user, store, supplier, product = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope(store_user, store)) as session:
        session.add(
            Organization(
                id=store,
                slug=f"store-{store.hex[:8]}",
                name="Магазин",
                kind="store",
                created_by=store_user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=store,
                user_id=store_user,
                role="owner",
                job_title="head",
            )
        )
        order = Order(
            id=uuid.uuid4(),
            number="ЗК-10001",
            org_id=store,
            supplier_org_id=supplier,
            store_name="Магазин",
            supplier_name="Поставщик",
            status="delivered",
            source="cabinet",
            payment="paid",
            delivery="courier",
            created_at=now,
            updated_at=now,
        )
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                id=uuid.uuid4(),
                order_id=order.id,
                org_id=store,
                supplier_org_id=supplier,
                product_id=product,
                name="Phone",
                sku="A-1",
                quantity=2,
                price=Decimal("1000"),
                cost=Decimal("900"),
                currency="RUB",
                created_at=now,
            )
        )
        sale = Sale(
            id=uuid.uuid4(),
            org_id=store,
            number="ПР-10001",
            channel="site",
            status="paid",
            customer="Анна",
            total=Decimal("1500"),
            cost=Decimal("1000"),
            margin=Decimal("500"),
            occurred_at=now,
            created_at=now,
            updated_at=now,
        )
        session.add(sale)
        await session.flush()
        session.add(
            SaleItem(
                id=uuid.uuid4(),
                sale_id=sale.id,
                org_id=store,
                sku="A-1",
                name="Phone",
                quantity=1,
                price=Decimal("1500"),
                cost=Decimal("1000"),
                created_at=now,
            )
        )
    return store, store_user, product
