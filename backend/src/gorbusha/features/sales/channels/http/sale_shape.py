"""One sale as every sales route returns it."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.sales.application.reads import SaleFacts


class SaleItemOut(BaseModel):
    id: UUID
    sku: str
    name: str
    quantity: int
    price: Decimal
    cost: Decimal


class SaleOut(BaseModel):
    id: UUID
    number: str
    external_id: str | None
    channel: str
    status: str
    status_reason: str | None
    customer: str
    customer_phone: str | None
    customer_username: str | None
    customer_address: str | None
    bot_username: str | None
    manager: str | None
    total: Decimal
    cost: Decimal
    margin: Decimal
    occurred_at: datetime
    items: list[SaleItemOut]


def sale_out(facts: SaleFacts) -> SaleOut:
    return SaleOut(
        id=facts.id,
        number=facts.number,
        external_id=facts.external_id,
        channel=facts.channel,
        status=facts.status,
        status_reason=facts.status_reason,
        customer=facts.customer,
        customer_phone=facts.customer_phone,
        customer_username=facts.customer_username,
        customer_address=facts.customer_address,
        bot_username=facts.bot_username,
        manager=facts.manager,
        total=facts.total,
        cost=facts.cost,
        margin=facts.margin,
        occurred_at=facts.occurred_at,
        items=[
            SaleItemOut(
                id=item.id,
                sku=item.sku,
                name=item.name,
                quantity=item.quantity,
                price=item.price,
                cost=item.cost,
            )
            for item in facts.items
        ],
    )
