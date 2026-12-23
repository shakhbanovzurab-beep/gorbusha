"""Leo's `orders.detail`: one order with its lines and timeline (G8.7).

The list names an order; this one opens it: what was bought, at what price, where it is and
what happened to it. The account comes from the thread, so a store and a supplier see the
same row from their own side and never another account's.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.channels.agent_actor import actor_of
from gorbusha.features.workspaces.contracts import AccountKind

TOOLSET: Final = "orders"
BUDGET: Final = 4_000


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class OrderDetailArgs(Strict):
    order_id: UUID = Field(description="The order id from orders.list.")


class OrderLine(BaseModel):
    name: str = Field(description="The product's name as the order snapshotted it.")
    sku: str | None = Field(description="The product's SKU.")
    quantity: int = Field(description="Units ordered.")
    price: Decimal = Field(description="The unit price.")
    currency: str = Field(description="The line's currency.")
    country: str | None = Field(
        description="ISO code of the country the units come from; null when the order names none."
    )


class OrderEvent(BaseModel):
    at: datetime = Field(description="When it happened.")
    from_status: str | None = Field(description="The status before it; null at the start.")
    to_status: str = Field(description="The status after it.")
    actor_side: str = Field(description="Who acted: the store, the supplier or the platform.")
    note: str = Field(description="The note the actor left.")


class OrderDetail(BaseModel):
    id: UUID = Field(description="The order's id.")
    number: str = Field(description="The order's number.")
    status: str = Field(description="Its status.")
    payment: str = Field(description="Its payment state.")
    delivery: str = Field(description="Its delivery method.")
    comment: str = Field(description="The buyer's comment.")
    total: Decimal = Field(description="The order's total.")
    units: int = Field(description="How many units it holds.")
    counterparty: str = Field(
        description=(
            "The name of the other side: supplier for a store's purchase, store for a "
            "supplier's sale."
        )
    )
    counterparty_role: Literal["store", "supplier"] = Field(
        description=(
            "The other side's role: supplier for a store's purchase, store for a supplier's sale."
        )
    )
    counterparty_city: str = Field(description="The counterparty's city.")
    counterparty_contact: str = Field(description="The counterparty's contact person.")
    created_at: datetime = Field(description="When it was made.")
    expected_at: datetime | None = Field(description="When delivery is expected; null is unknown.")
    items: list[OrderLine] = Field(description="The order's lines.")
    events: list[OrderEvent] = Field(description="Its timeline, oldest first.")


DETAIL: Final = ToolSpec(
    name="orders.detail",
    toolset=TOOLSET,
    description=(
        "Open one order from orders.list: its lines with quantities and prices, its total, "
        "payment and delivery, the other side, and its timeline. Use it to explain an order, "
        "check what was bought or see where it is."
    ),
    input=OrderDetailArgs,
    output=OrderDetail,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)


def detail_tool(
    transactions: Transactions, ports: PortDirectory, outbox: EventOutbox
) -> ReadTool[OrderDetailArgs, OrderDetail]:
    views = OrdersView(transactions, ports, outbox)

    async def detail(arguments: OrderDetailArgs, context: ToolContext) -> ToolResult[OrderDetail]:
        actor = await actor_of(context, transactions, ports)
        if isinstance(actor, ToolErrorCode):
            return ToolResult.failed(actor)
        try:
            found = await views.get(actor, arguments.order_id)
        except AppError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        store = actor.kind is AccountKind.STORE
        return ToolResult(
            OrderDetail(
                id=found.id,
                number=found.number,
                status=found.status,
                payment=found.payment,
                delivery=found.delivery,
                comment=found.comment,
                total=found.total,
                units=found.units,
                counterparty=found.supplier_name if store else found.store_name,
                counterparty_role="supplier" if store else "store",
                counterparty_city=found.supplier_city if store else found.store_city,
                counterparty_contact=found.supplier_contact if store else found.store_contact,
                created_at=found.created_at,
                expected_at=found.expected_at,
                items=[
                    OrderLine(
                        name=item.name,
                        sku=item.sku,
                        quantity=item.quantity,
                        price=item.price,
                        currency=item.currency,
                        country=item.country or None,
                    )
                    for item in found.items
                ],
                events=[
                    OrderEvent(
                        at=event.created_at,
                        from_status=event.from_status,
                        to_status=event.to_status,
                        actor_side=event.actor_side,
                        note=event.note,
                    )
                    for event in found.events
                ],
            )
        )

    return ReadTool(DETAIL, detail)
