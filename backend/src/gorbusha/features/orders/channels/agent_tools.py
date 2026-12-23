"""Leo's `orders` toolset: the thread's account's orders, from its side (G8.7, ADR 0098 LO-D5):
a store's draft and send, either side's status moves — each on a card, since the other side
sees them."""

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode, ToolResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import Drafts
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.application.realtime import OrderTopics
from gorbusha.features.orders.application.send_live import draft_sender
from gorbusha.features.orders.channels.agent_actor import actor_of
from gorbusha.features.orders.channels.agent_detail import detail_tool
from gorbusha.features.orders.channels.agent_effects import applied
from gorbusha.features.orders.channels.agent_models import (
    ChangeDraft,
    ChangeOrder,
    FoundOrder,
    FoundOrders,
    ListOrders,
    OrderWriteOut,
    SendDraft,
)
from gorbusha.features.orders.channels.agent_plans import plan_of, preview_of
from gorbusha.features.orders.channels.agent_services import OrderServices
from gorbusha.features.orders.channels.agent_specs import (
    CHANGE_DRAFT,
    CHANGE_ORDER,
    LIST_ORDERS,
    SEND_DRAFT,
)
from gorbusha.features.workspaces.contracts import AccountKind


async def _found(
    arguments: ListOrders, context: ToolContext, orders: OrderServices
) -> ToolResult[FoundOrders]:
    """The account's orders, newest first, filtered by status."""
    actor = await actor_of(context, orders.transactions, orders.ports)
    if isinstance(actor, ToolErrorCode):
        return ToolResult.failed(actor)
    found = await orders.views.list_orders(
        actor, status=arguments.status, limit=arguments.limit + 1
    )
    store = actor.kind is AccountKind.STORE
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
                    counterparty=(order.supplier_name if store else order.store_name),
                    counterparty_role="supplier" if store else "store",
                    created_at=order.created_at,
                    expected_at=order.expected_at,
                )
                for order in shown
            ],
            more=len(found) > len(shown),
        )
    )


def _reads(orders: OrderServices) -> AgentTool:
    """The account's orders read."""

    async def list_orders(arguments: ListOrders, context: ToolContext) -> ToolResult[FoundOrders]:
        return await _found(arguments, context, orders)

    return ReadTool(LIST_ORDERS, list_orders)


def _writes(orders: OrderServices) -> tuple[AgentTool, ...]:
    """The store's draft, send and status writes sharing one plan and preview."""

    async def plan(
        arguments: ChangeDraft | SendDraft | ChangeOrder, context: ToolContext
    ) -> PlannedEffect | ToolError:
        return await plan_of(arguments, context, orders)

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[OrderWriteOut]:
        return await applied(planned, context, key, orders)

    return (
        WriteTool(CHANGE_DRAFT, plan, preview_of, execute),
        WriteTool(SEND_DRAFT, plan, preview_of, execute),
        WriteTool(CHANGE_ORDER, plan, preview_of, execute),
    )


def order_tools(
    transactions: Transactions,
    ports: PortDirectory,
    outbox: EventOutbox,
    items: ActionItems,
    topics: OrderTopics | None = None,
) -> tuple[AgentTool, ...]:
    """The bound orders read and store writes of Leo's `orders` toolset."""
    orders = OrderServices(
        views=OrdersView(transactions, ports, outbox, topics),
        drafts=Drafts(transactions, ports),
        sender=draft_sender(transactions, ports, outbox, topics),
        transactions=transactions,
        ports=ports,
        items=items,
    )
    return (
        _reads(orders),
        detail_tool(transactions, ports, outbox),
        *_writes(orders),
    )
