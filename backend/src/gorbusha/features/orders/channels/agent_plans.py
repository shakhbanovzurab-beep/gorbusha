"""What Leo's order writes will do, frozen before the person sees the card."""

from pydantic import JsonValue

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, Preview, ToolError, ToolErrorCode
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.channels import agent_previews as words
from gorbusha.features.orders.channels.agent_actor import actor_of
from gorbusha.features.orders.channels.agent_models import ChangeDraft, ChangeOrder, SendDraft
from gorbusha.features.orders.channels.agent_services import OrderServices
from gorbusha.features.workspaces.contracts import AccountKind


async def draft_plan(
    arguments: ChangeDraft, actor: ActorContext, orders: OrderServices
) -> PlannedEffect | ToolError:
    """Adding lines to the store's open draft, or to a new one."""
    if arguments.draft_id is not None:
        try:
            await orders.drafts.get(actor.org_id, arguments.draft_id)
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


async def send_plan(
    arguments: SendDraft, actor: ActorContext, orders: OrderServices
) -> PlannedEffect | ToolError:
    """Sending the store's open draft once its lines are known."""
    try:
        draft_found = await orders.drafts.get(actor.org_id, arguments.draft_id)
    except AppError:
        return ToolError(ToolErrorCode.NOT_FOUND)
    data: dict[str, JsonValue] = {
        "action": "send",
        "draft_id": str(arguments.draft_id),
        "count": len(draft_found.items),
        "number": None,
    }
    return PlannedEffect((str(arguments.draft_id),), data, org_id=actor.org_id)


async def status_plan(
    arguments: ChangeOrder, actor: ActorContext, orders: OrderServices
) -> PlannedEffect | ToolError:
    """Moving one order to another status of its side."""
    try:
        order_found = await orders.views.get(actor, arguments.order_id)
    except AppError:
        return ToolError(ToolErrorCode.NOT_FOUND)
    data: dict[str, JsonValue] = {
        "action": "status",
        "order_id": str(arguments.order_id),
        "status": arguments.status,
        "count": 1,
        "number": order_found.number,
    }
    return PlannedEffect((str(arguments.order_id),), data, org_id=actor.org_id)


async def plan_of(
    arguments: ChangeDraft | SendDraft | ChangeOrder,
    context: ToolContext,
    orders: OrderServices,
) -> PlannedEffect | ToolError:
    """A store's draft or send, or either side's status move, frozen into its effect."""
    actor = await actor_of(context, orders.transactions, orders.ports)
    if isinstance(actor, ToolErrorCode):
        return ToolError(ToolErrorCode.FORBIDDEN)
    if isinstance(arguments, ChangeOrder):
        return await status_plan(arguments, actor, orders)
    if actor.kind is not AccountKind.STORE:
        return ToolError(ToolErrorCode.FORBIDDEN)
    if isinstance(arguments, ChangeDraft):
        return await draft_plan(arguments, actor, orders)
    return await send_plan(arguments, actor, orders)


async def preview_of(planned: PlannedEffect, context: ToolContext) -> Preview:
    """The action, count and order number shown on the approval card."""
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
