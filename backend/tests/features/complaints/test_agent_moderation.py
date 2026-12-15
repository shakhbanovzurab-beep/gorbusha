"""The administrator's Leo works a complaint on cards (ADR 0098 LO-D6).

The operator finds a new complaint and reads the reporter's words; the sanction blocks the
reported supplier once — a repeat of the item does not block it twice — and the decision moves
the status and tells the reporter. A person is refused the queue.
"""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import PlannedEffect, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.complaints.application.facts import ComplaintDraft
from gorbusha.features.complaints.channels.agent_moderation import (
    ComplaintIn,
    ComplaintsIn,
    SanctionIn,
    SettleIn,
    moderation_tools,
)
from gorbusha.features.complaints.domain.complaints import Status
from tests.features.catalog.catalog_seats import action_items
from tests.features.complaints.test_complaints import services
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30))


async def test_the_operator_sanctions_and_settles_a_complaint(db: DatabaseAccess) -> None:
    store, user, suppliers = await seed(db)
    supplier, _ = suppliers[0]
    complaints, admin, _, mail, moderation = services(db)
    filed = await complaints.create(
        store, user, ComplaintDraft("supplier", supplier, "fraud", "Не отправил заказ.")
    )
    bound = moderation_tools(admin, (db.transactions, action_items()))
    listing, reading = (tool for tool in bound if isinstance(tool, ReadTool))
    settle, sanction = (tool for tool in bound if isinstance(tool, WriteTool))
    operator = context_of(PLATFORM_OPERATOR_ID)
    complaint_id = filed.complaint.id

    listed = await listing.run(ComplaintsIn(), operator)
    read = await reading.run(ComplaintIn(complaint_id=complaint_id), operator)
    blocking = await sanction.plan(
        SanctionIn(complaint_id=complaint_id, kind="block", reason="Мошенничество"), operator
    )
    assert isinstance(blocking, PlannedEffect)
    await sanction.execute(blocking, operator, "action-1:0")
    await sanction.execute(blocking, operator, "action-1:0")
    deciding = await settle.plan(
        SettleIn(complaint_id=complaint_id, status=Status.CONFIRMED, resolution="Подтверждено"),
        operator,
    )
    assert isinstance(deciding, PlannedEffect)
    card = await settle.preview(deciding, operator)
    told = len(mail.sent)
    settled = await settle.execute(deciding, operator, "action-2:0")
    refused = await listing.run(ComplaintsIn(), context_of(user))

    assert listed.output is not None
    assert [c.id for c in listed.output.complaints] == [complaint_id]
    assert read.output is not None
    assert read.output.description == "Не отправил заказ."
    assert moderation.calls == [("block", supplier, "Мошенничество")]
    assert (card.params["details"], card.params["text"]) == ("confirmed", "Подтверждено")
    assert settled.output is not None
    assert settled.output.status == "confirmed"
    assert len(mail.sent) == told + 1
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
