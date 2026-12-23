"""The tools of Leo's `orders` toolset as the model sees them (G8.7, ADR 0098 LO-D5)."""

from datetime import timedelta
from typing import Final

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.orders.channels import agent_previews as words
from gorbusha.features.orders.channels.agent_detail import DETAIL
from gorbusha.features.orders.channels.agent_models import (
    ChangeDraft,
    ChangeOrder,
    FoundOrders,
    ListOrders,
    OrderWriteOut,
    SendDraft,
)

TOOLSET: Final = "orders"
BUDGET: Final = 4_000

LIST_ORDERS: Final = ToolSpec(
    name="orders.list",
    toolset=TOOLSET,
    description=(
        "List the account's orders, newest first: their numbers, statuses, totals, units and "
        "the store or supplier on the other side. Filter by status. Use it for questions "
        "about orders, deliveries and what is still on its way; for sums, take analytics.query."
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
        "Add market products to the store's open order draft, creating it when none is named; "
        "nothing reaches the suppliers until the draft is sent."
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
        "Move an order to a status this side may set: a supplier processes, packs, ships and "
        "delivers it or cancels it early; a store confirms delivery or cancels it early."
    ),
    input=ChangeOrder,
    output=OrderWriteOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE,
    invalidates=("orders",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(words.ORDER,),
)
ORDERS_TOOLS: Final = (LIST_ORDERS, DETAIL, CHANGE_DRAFT, SEND_DRAFT, CHANGE_ORDER)
