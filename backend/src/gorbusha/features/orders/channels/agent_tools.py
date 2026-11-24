"""Leo's `orders` toolset: the account's orders (G8.7).

One read over the orders of the thread's account, from the side the account trades on. The
account comes from the thread, so a question asked in one account never reads another's.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.orders import ActorContext, OrdersView
from gorbusha.features.orders.channels.agent_detail import DETAIL, detail_tool
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "orders"
BUDGET: Final = 4_000
OrderStatusName = Literal["sent", "processing", "packed", "shipped", "delivered", "cancelled"]


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ListOrders(Strict):
    """Which orders to list."""

    status: OrderStatusName | None = Field(
        default=None, description="Only orders in this status; null lists every status."
    )
    limit: int = Field(default=10, ge=1, le=20, description="How many orders to return.")


class FoundOrder(BaseModel):
    """One order as the account sees it."""

    id: UUID = Field(description="The order's id.")
    number: str = Field(description="The order's number.")
    status: str = Field(description="The order's status.")
    total: Decimal = Field(description="The order's total, in its currency.")
    units: int = Field(description="How many units the order holds.")
    counterparty: str = Field(description="The store or the supplier on the other side.")
    created_at: datetime = Field(description="When the order was made.")
    expected_at: datetime | None = Field(description="When delivery is expected; null is unknown.")


class FoundOrders(BaseModel):
    """The orders found, with more of them behind the limit."""

    orders: list[FoundOrder] = Field(description="The orders, newest first.")
    more: bool = Field(description="Whether the account has more orders in this status.")


LIST_ORDERS: Final = ToolSpec(
    name="orders.list",
    toolset=TOOLSET,
    description=(
        "List the account's orders, newest first: their numbers, statuses, totals, units and "
        "the store or supplier on the other side. Filter by status. Use it for questions "
        "about orders, deliveries and what is still on its way."
    ),
    input=ListOrders,
    output=FoundOrders,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
ORDERS_TOOLS: Final = (LIST_ORDERS, DETAIL)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def order_tools(
    transactions: HomeTransactions, ports: PortDirectory, outbox: EventOutbox
) -> tuple[AgentTool, ...]:
    """The bound orders read of Leo's `orders` toolset."""
    views = OrdersView(transactions, ports, outbox)

    async def list_orders(arguments: ListOrders, context: ToolContext) -> ToolResult[FoundOrders]:
        org, user = context.scope.org_id, context.scope.user_id
        if org is None or user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, context.scope.home, org)
        if kind is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        actor = ActorContext(context.scope.home, org, user, kind)
        found = await views.list_orders(actor, status=arguments.status)
        shown = found[: arguments.limit]
        return ToolResult(
            FoundOrders(
                orders=[
                    FoundOrder(
                        id=order.id,
                        number=order.number,
                        status=order.status,
                        total=order.total,
                        units=order.units,
                        counterparty=(
                            order.supplier_name if kind is AccountKind.STORE else order.store_name
                        ),
                        created_at=order.created_at,
                        expected_at=order.expected_at,
                    )
                    for order in shown
                ],
                more=len(found) > len(shown),
            )
        )

    return (
        ReadTool(LIST_ORDERS, list_orders),
        detail_tool(transactions, ports, outbox),
    )
