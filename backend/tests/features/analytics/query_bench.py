"""A store and a supplier with goods and an order, for Leo's analytics queries."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.infrastructure.records import StoreMarkup, StoreProduct
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

MOSCOW = BusinessCalendar.named("Europe/Moscow")


def ports() -> PortDirectory:
    directory = PortDirectory()
    directory.install([ACCOUNT_READER.bind(AccountDirectory())])
    return directory


def context(org: uuid.UUID, user: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(user, org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30)
    )


async def seed_store(
    db: DatabaseAccess,
) -> tuple[uuid.UUID, uuid.UUID, list[tuple[uuid.UUID, uuid.UUID]]]:
    store, user, offers = await seed(db)
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            StoreProduct(
                id=uuid.uuid4(),
                org_id=store,
                product_id=None,
                sku="M-1",
                name="Manual Phone",
                category="phones",
                manual=True,
                purchase_price=Decimal("1000"),
                stock_adjustment=3,
            )
        )
        session.add(StoreMarkup(org_id=store, kind="percent", value=Decimal("5")))
    return store, user, offers


async def order_line(
    db: DatabaseAccess, store: uuid.UUID, user: uuid.UUID, offer: tuple[uuid.UUID, uuid.UUID]
) -> None:
    supplier, product = offer
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        order = Order(
            id=uuid.uuid4(),
            number=f"T-{uuid.uuid4().hex[:8]}",
            org_id=store,
            supplier_org_id=supplier,
            store_name="Store",
            supplier_name="Supplier",
            api_idempotency_key="caller-key",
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
                quantity=2,
                price=Decimal(100),
                cost=Decimal(77),
            )
        )
