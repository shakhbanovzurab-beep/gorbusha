"""The administrator's Leo answers a support ticket on a card (ADR 0098 LO-D6).

The operator finds the open ticket and reads the person's words; the reply is planned with the
ticket named and its text on the card, reaches the person once — a repeat of the item sends
nothing more — and leaves the ticket waiting on them. A person is refused the inbox.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import PlannedEffect, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.support.application.facts import TicketDraft
from gorbusha.features.support.channels.agent_desk import (
    ReplyIn,
    TicketIn,
    TicketsIn,
    support_desk_tools,
)
from tests.features.catalog.catalog_seats import action_items
from tests.features.orders.test_send import seed
from tests.features.support.test_flow import services
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30))


@pytest_asyncio.fixture
async def numbering(run_slot: RunSlot) -> AsyncIterator[None]:
    """Ticket numbers start again after the test, as the database had them."""
    yield
    await run_slot.claimed.connection.execute(
        "SELECT setval('support_ticket_number_seq', 1, false)"
    )


@pytest.mark.usefixtures("numbering")
async def test_the_operator_reads_a_ticket_and_answers_it_once(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    tickets, operator_tickets, _, mail = services(db)
    opened = await tickets.create(
        store, user, TicketDraft("Не приходит заказ", "bug", "Заказ отправлен неделю назад.")
    )
    bound = support_desk_tools(operator_tickets, (db.transactions, action_items()))
    listing, reading = (tool for tool in bound if isinstance(tool, ReadTool))
    reply: WriteTool[Any, Any] = next(tool for tool in bound if isinstance(tool, WriteTool))
    operator = context_of(PLATFORM_OPERATOR_ID)

    listed = await listing.run(TicketsIn(), operator)
    read = await reading.run(TicketIn(ticket_id=opened.ticket.id), operator)
    planned = await reply.plan(
        ReplyIn(ticket_id=opened.ticket.id, text="Проверяем у поставщика."), operator
    )
    assert isinstance(planned, PlannedEffect)
    card = await reply.preview(planned, operator)
    sent = len(mail.sent)
    done = await reply.execute(planned, operator, "action-1:0")
    again = await reply.execute(planned, operator, "action-1:0")
    after = await operator_tickets.detail(opened.ticket.id)
    refused = await listing.run(TicketsIn(), context_of(user))

    assert listed.output is not None
    assert [t.id for t in listed.output.tickets] == [opened.ticket.id]
    assert read.output is not None
    assert read.output.messages[0].text == "Заказ отправлен неделю назад."
    assert card.key == "agent.admin.reply_ticket"
    assert card.params["text"] == "Проверяем у поставщика."
    assert card.params["subject"] == f"#{opened.ticket.number} Не приходит заказ — Магазин"
    assert done.output is not None
    assert (done.output.status, again.output) == ("pending", done.output)
    assert [m.body for m in after.messages].count("Проверяем у поставщика.") == 1
    assert len(mail.sent) == sent + 1
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
