"""A showcase request appears in the platform's Sales -> API source."""

from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.application.intake import OrderIntakeService
from gorbusha.features.orders.contracts.intake import OpenIncomingLine, OpenIncomingOrder
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


async def test_a_showcase_request_is_recorded_as_an_api_order(db: DatabaseAccess) -> None:
    store, user, offers = await seed(db)
    del store, user
    supplier, product = offers[0]
    now = datetime.now(UTC)
    intake = OrderIntakeService(db.transactions)

    order_id = await intake.record(
        supplier,
        OpenIncomingOrder(
            customer_name="Зураб",
            phone="+79896200015",
            address="Ростов",
            comment="",
            total=Decimal("199550.00"),
            currency="RUB",
            supplier_name="ТехноМир",
            created_at=now,
            lines=(
                OpenIncomingLine(
                    product_id=product,
                    name="MacBook Air 13 M5",
                    sku="A-1",
                    price=Decimal("199550.00"),
                    quantity=1,
                    currency="RUB",
                ),
            ),
        ),
    )

    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        order = await session.get(Order, order_id)
        items = list(await session.scalars(sa.select(OrderItem)))

    assert order is not None
    assert order.source == "api"
    assert order.status == "sent"
    assert order.store_name == "Зураб"
    assert order.supplier_org_id == supplier
    assert [item.name for item in items] == ["MacBook Air 13 M5"]
