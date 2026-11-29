"""Leo's `orders` toolset: the account's orders (G8.7).

One read over the orders of the thread's account, from the side the account trades on. The
account comes from the thread, so a question asked in one account never reads another's.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import AddLine, Drafts
from gorbusha.features.orders.application.orders import ActorContext, OrdersView
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.channels import agent_previews as words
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


class DraftLine(Strict):
    supplier_id: UUID = Field(description="The market supplier's id.")
    product_id: UUID = Field(description="The market product's id.")
    quantity: int = Field(ge=1, le=999, description="How many units.")


class ChangeDraft(Strict):
    draft_id: UUID | None = Field(
        default=None, description="The open draft's id; null makes or reuses one."
    )
    items: list[DraftLine] = Field(min_length=1, max_length=50, description="The lines to add.")


class SendDraft(Strict):
    draft_id: UUID = Field(description="The open draft's id.")


class ChangeOrder(Strict):
    order_id: UUID = Field(description="The order's id from orders.list.")
    status: OrderStatusName = Field(description="Its new status.")


class OrderWriteOut(BaseModel):
    """What a store-order write made or changed."""

    action: str = Field(description="draft, send or status.")
    draft_id: UUID | None = Field(description="The draft touched, when there is one.")
    order_ids: list[UUID] = Field(description="The orders a draft became.")
    order_id: UUID | None = Field(description="The order changed, when there is one.")
    status: str | None = Field(description="The order's status now.")
    items: int | None = Field(description="The draft's lines now.")
    total: Decimal | None = Field(description="The draft's total now.")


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
CHANGE_DRAFT: Final = ToolSpec(
    name="orders.draft",
    toolset=TOOLSET,
    description=(
        "Add market products to the store's open order draft, creating it when none is named. "
        "The person approves the card with the lines first."
    ),
    input=ChangeDraft,
    output=OrderWriteOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("orders",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(words.ORDER,),
)
SEND_DRAFT: Final = ToolSpec(
    name="orders.send",
    toolset=TOOLSET,
    description=(
        "Send the store's open draft, making one order per supplier. The person approves the "
        "card with the draft's lines first."
    ),
    input=SendDraft,
    output=OrderWriteOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("orders",),
    result_budget=600,
    timeout=timedelta(seconds=20),
    previews=(words.ORDER,),
)
CHANGE_ORDER: Final = ToolSpec(
    name="orders.status",
    toolset=TOOLSET,
    description=(
        "Move an order to another status this side may set, including cancelling it. The "
        "person approves the card with the order's number first."
    ),
    input=ChangeOrder,
    output=OrderWriteOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("orders",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(words.ORDER,),
)
ORDERS_TOOLS: Final = (LIST_ORDERS, DETAIL, CHANGE_DRAFT, SEND_DRAFT, CHANGE_ORDER)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def order_tools(  # noqa: C901, PLR0915 — three writes share one plan

    transactions: HomeTransactions,
    ports: PortDirectory,
    outbox: EventOutbox,
    items: ActionItems,
) -> tuple[AgentTool, ...]:
    """The bound orders read and store writes of Leo's `orders` toolset."""
    views = OrdersView(transactions, ports, outbox)
    drafts = Drafts(transactions, ports)
    sender = DraftSender(transactions, ports, outbox)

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

    async def actor_of(context: ToolContext) -> ActorContext | None:
        org, user = context.scope.org_id, context.scope.user_id
        if org is None or user is None:
            return None
        kind = await _kind(transactions, ports, context.scope.home, org)
        return None if kind is None else ActorContext(context.scope.home, org, user, kind)

    async def plan(  # noqa: PLR0911 — a refusal per branch
        arguments: ChangeDraft | SendDraft | ChangeOrder, context: ToolContext
    ) -> PlannedEffect | ToolError:
        actor = await actor_of(context)
        if actor is None or actor.kind is not AccountKind.STORE:
            return ToolError(ToolErrorCode.FORBIDDEN)
        if isinstance(arguments, ChangeDraft):
            if arguments.draft_id is not None:
                try:
                    await drafts.get(actor.home, actor.org_id, arguments.draft_id)
                except AppError:
                    return ToolError(ToolErrorCode.NOT_FOUND)
            data: dict[str, JsonValue] = {
                "action": "draft",
                "draft_id": None if arguments.draft_id is None else str(arguments.draft_id),
                "items": [item.model_dump(mode="json") for item in arguments.items],
                "count": len(arguments.items),
                "number": None,
            }
            return PlannedEffect((str(arguments.draft_id or "new"),), data, org_id=actor.org_id)
        if isinstance(arguments, SendDraft):
            try:
                draft_found = await drafts.get(actor.home, actor.org_id, arguments.draft_id)
            except AppError:
                return ToolError(ToolErrorCode.NOT_FOUND)
            data = {
                "action": "send",
                "draft_id": str(arguments.draft_id),
                "count": len(draft_found.items),
                "number": None,
            }
            return PlannedEffect((str(arguments.draft_id),), data, org_id=actor.org_id)
        try:
            order_found = await views.get(actor, arguments.order_id)
        except AppError:
            return ToolError(ToolErrorCode.NOT_FOUND)
        data = {
            "action": "status",
            "order_id": str(arguments.order_id),
            "status": arguments.status,
            "count": 1,
            "number": order_found.number,
        }
        return PlannedEffect((str(arguments.order_id),), data, org_id=actor.org_id)

    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        data = dict(planned.data)
        raw_number = data.get("number")
        return Preview(
            words.ORDER.key,
            {
                "action": str(data.get("action")),
                "count": int(str(data.get("count") or 0)),
                "number": raw_number if isinstance(raw_number, str) else None,
            },
        )

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[OrderWriteOut]:
        actor = await actor_of(context)
        if actor is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        data = dict(planned.data)
        action = str(data["action"])
        async with transactions.begin(context.scope) as session:

            async def effect() -> OrderWriteOut:
                if action == "draft":
                    raw_lines = data.get("items")
                    lines = [
                        AddLine(
                            UUID(str(item["supplier_id"])),
                            UUID(str(item["product_id"])),
                            int(str(item["quantity"])),
                        )
                        for item in (raw_lines if isinstance(raw_lines, list) else [])
                        if isinstance(item, dict)
                    ]
                    draft_id = data.get("draft_id")
                    found = (
                        await drafts.create(actor.home, actor.org_id, actor.user_id)
                        if draft_id is None
                        else await drafts.get(actor.home, actor.org_id, UUID(str(draft_id)))
                    )
                    changed = await drafts.add_items(
                        actor.home, actor.org_id, found.id, lines
                    )
                    return OrderWriteOut(
                        action="draft",
                        draft_id=changed.id,
                        order_ids=[],
                        order_id=None,
                        status=None,
                        items=len(changed.items),
                        total=changed.total,
                    )
                if action == "send":
                    made = await sender.send(
                        actor.home, actor.org_id, actor.user_id, UUID(str(data["draft_id"]))
                    )
                    return OrderWriteOut(
                        action="send",
                        draft_id=None,
                        order_ids=[item.id for item in made],
                        order_id=None,
                        status=None,
                        items=None,
                        total=None,
                    )
                changed_order = await views.transition(
                    actor, UUID(str(data["order_id"])), str(data["status"])
                )
                return OrderWriteOut(
                    action="status",
                    draft_id=None,
                    order_ids=[],
                    order_id=changed_order.id,
                    status=changed_order.status,
                    items=None,
                    total=None,
                )

            # The three effects produce different models; the gateway stores the JSON outcome.
            outcome = await items.once(
                session,
                (key, f"orders.{action}", int(str(data.get("count") or 1))),
                OrderWriteOut,
                effect,
            )
        return ToolResult(outcome)

    return (
        ReadTool(LIST_ORDERS, list_orders),
        detail_tool(transactions, ports, outbox),
        WriteTool(CHANGE_DRAFT, plan, preview, execute),
        WriteTool(SEND_DRAFT, plan, preview, execute),
        WriteTool(CHANGE_ORDER, plan, preview, execute),
    )
