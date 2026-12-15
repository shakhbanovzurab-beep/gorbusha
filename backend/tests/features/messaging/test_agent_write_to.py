"""Leo writes to counterparts with no conversation yet, on one card (ADR 0098).

A supplier writes to two stores it never talked to: the plan names them, the card lists them
with the text, and the message lands once in each newly opened conversation — a repeat of
the same item sends nothing more. A recipient of the supplier's own side is refused.
"""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.messages import MessagePage
from gorbusha.features.messaging.channels.agent_write_to import WriteTo, write_to_tool
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.catalog.catalog_seats import action_items
from tests.features.messaging.bench import Messaging
from tests.harness.run_slot import RunSlot


async def test_a_supplier_writes_to_stores_it_never_talked_to(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    first = messaging.accounts.add("Техномир", AccountKind.STORE)
    second = messaging.accounts.add("Гаджет", AccountKind.STORE)
    user = uuid.uuid4()
    messaging.accounts.join(user, supplier)
    tool = write_to_tool(
        (messaging.conversations, messaging.messages, action_items()),
        messaging.db.transactions,
        messaging.ports,
    )
    context = ToolContext(
        TenancyScope(user, supplier), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=60)
    )
    arguments = WriteTo(account_ids=[first, second], text="Новые цены на iPhone 18")

    planned = await tool.plan(arguments, context)
    assert isinstance(planned, PlannedEffect)
    card = await tool.preview(planned, context)
    done = await tool.execute(planned, context, "action-1:0")
    again = await tool.execute(planned, context, "action-1:0")
    actor = Actor(supplier, user, AccountKind.SUPPLIER)
    opened = await messaging.conversations.list(actor, ConversationQuery())

    assert (card.params["count"], card.params["to"]) == (2, "Техномир, Гаджет")
    assert done.output is not None
    assert [d.sent for d in done.output.deliveries] == [True, True]
    assert again.output == done.output
    assert {c.counterpart.account_id for c in opened} == {first, second}
    for conversation in opened:
        page = await messaging.messages.history(actor, conversation.id, MessagePage(limit=10))
        assert [m.body.get("text") for m in page.items] == ["Новые цены на iPhone 18"]


async def test_a_recipient_of_one_s_own_side_is_refused(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    rival = messaging.accounts.add("Другой поставщик", AccountKind.SUPPLIER)
    user = uuid.uuid4()
    messaging.accounts.join(user, supplier)
    tool = write_to_tool(
        (messaging.conversations, messaging.messages, action_items()),
        messaging.db.transactions,
        messaging.ports,
    )
    context = ToolContext(
        TenancyScope(user, supplier), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=60)
    )

    refused = await tool.plan(WriteTo(account_ids=[rival], text="Привет"), context)

    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.INVALID_ARGUMENTS
