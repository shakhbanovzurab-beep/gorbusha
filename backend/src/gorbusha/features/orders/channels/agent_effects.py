"""The planned order writes applied: a draft's lines, a sent draft, an order's status."""

from collections.abc import Mapping
from typing import Final
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolErrorCode, ToolResult
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.channels.agent_actor import actor_of
from gorbusha.features.orders.channels.agent_models import OrderWriteOut
from gorbusha.features.orders.channels.agent_services import OrderServices

type _Planned = Mapping[str, JsonValue]


def _lines(raw: JsonValue) -> list[AddLine]:
    """The planned lines read back from the item's stored effect."""
    return [
        AddLine(
            UUID(str(item["supplier_id"])),
            UUID(str(item["product_id"])),
            int(str(item["quantity"])),
        )
        for item in (raw if isinstance(raw, list) else [])
        if isinstance(item, dict)
    ]


async def _draft(planned: _Planned, actor: ActorContext, orders: OrderServices) -> OrderWriteOut:
    """The lines added to the named draft, or to a new one."""
    draft_id = planned.get("draft_id")
    found = (
        await orders.drafts.create(actor.org_id, actor.user_id)
        if draft_id is None
        else await orders.drafts.get(actor.org_id, UUID(str(draft_id)))
    )
    changed = await orders.drafts.add_items(actor.org_id, found.id, _lines(planned.get("items")))
    return OrderWriteOut(
        action="draft",
        draft_id=changed.id,
        order_ids=[],
        order_id=None,
        status=None,
        items=len(changed.items),
        total=changed.total,
    )


async def _send(planned: _Planned, actor: ActorContext, orders: OrderServices) -> OrderWriteOut:
    """The draft sent: one order per supplier."""
    made = await orders.sender.send(actor.org_id, actor.user_id, UUID(str(planned["draft_id"])))
    return OrderWriteOut(
        action="send",
        draft_id=None,
        order_ids=[item.id for item in made],
        order_id=None,
        status=None,
        items=None,
        total=None,
    )


async def _status(planned: _Planned, actor: ActorContext, orders: OrderServices) -> OrderWriteOut:
    """The order moved to its planned status."""
    changed = await orders.views.transition(
        actor, UUID(str(planned["order_id"])), str(planned["status"])
    )
    return OrderWriteOut(
        action="status",
        draft_id=None,
        order_ids=[],
        order_id=changed.id,
        status=changed.status,
        items=None,
        total=None,
    )


_EFFECTS: Final = {"draft": _draft, "send": _send, "status": _status}


async def applied(
    planned: PlannedEffect, context: ToolContext, key: str, orders: OrderServices
) -> ToolResult[OrderWriteOut]:
    """The planned draft, send or status change applied once for the item's key."""
    actor = await actor_of(context, orders.transactions, orders.ports)
    if isinstance(actor, ToolErrorCode):
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    action = str(planned.data["action"])
    apply = _EFFECTS[action]
    async with orders.transactions.begin(context.scope) as session:
        outcome = await orders.items.once(
            session,
            (key, f"orders.{action}", int(str(planned.data.get("count") or 1))),
            OrderWriteOut,
            lambda: apply(planned.data, actor, orders),
        )
    return ToolResult(outcome)
