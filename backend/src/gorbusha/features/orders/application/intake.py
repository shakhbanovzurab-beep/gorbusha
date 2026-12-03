"""Incoming orders from the public Telegram showcase, recorded as API orders."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.contracts.intake import OpenIncomingOrder
from gorbusha.features.orders.domain.orders import (
    ActorSide,
    DeliveryKind,
    OrderSource,
    OrderStatus,
    PaymentStatus,
)
from gorbusha.features.orders.infrastructure.records import Order, OrderEvent, OrderItem

EXPECTED_DAYS = 3


class OrderIntakeService:
    """Writes one showcase request into the platform's API source list."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def record(self, home: Home, org_id: UUID, order: OpenIncomingOrder) -> UUID:
        """Write the order with its lines and the creation event."""
        now = order.created_at
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            number = await session.scalar(text("SELECT nextval('order_number_seq')"))
            identifier = new_id()
            record = Order(
                id=identifier,
                number=f"ЗК-{int(number):05d}",
                draft_id=None,
                org_id=org_id,
                supplier_org_id=org_id,
                store_name=order.customer_name[:120],
                store_city="",
                store_contact=order.customer_name[:120],
                store_phone=order.phone[:32],
                supplier_name=order.supplier_name[:120],
                supplier_city="",
                supplier_contact="",
                supplier_phone="",
                status=OrderStatus.SENT.value,
                source=OrderSource.API.value,
                api_idempotency_key=None,
                api_idempotency_hash=None,
                payment=PaymentStatus.PENDING.value,
                delivery=DeliveryKind.COURIER.value,
                comment=_comment(order)[:2000],
                expected_at=now + timedelta(days=EXPECTED_DAYS),
                created_at=now,
                updated_at=now,
            )
            session.add(record)
            await session.flush()
            for line in order.lines:
                session.add(
                    OrderItem(
                        id=new_id(),
                        order_id=identifier,
                        org_id=org_id,
                        supplier_org_id=org_id,
                        product_id=line.product_id,
                        name=line.name,
                        sku=line.sku or None,
                        quantity=line.quantity,
                        price=line.price,
                        cost=Decimal("0"),
                        currency=line.currency,
                        created_at=now,
                        updated_at=now,
                    )
                )
            session.add(
                OrderEvent(
                    id=new_id(),
                    order_id=identifier,
                    org_id=org_id,
                    supplier_org_id=org_id,
                    from_status=None,
                    to_status=OrderStatus.SENT.value,
                    actor_user_id=None,
                    actor_side=ActorSide.SYSTEM.value,
                    note="shop_bot",
                    created_at=now,
                )
            )
            await session.flush()
        return identifier


def _comment(order: OpenIncomingOrder) -> str:
    parts = []
    if order.address:
        parts.append(f"Адрес: {order.address}")
    if order.comment:
        parts.append(order.comment)
    return "\n".join(parts)
