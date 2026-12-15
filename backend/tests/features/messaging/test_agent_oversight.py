"""The administrator's Leo reads companies' correspondence, audited (ADR 0098 LO-D6).

The operator lists a store's conversations — with whom and when, no words — and reads one:
every message comes back, and each person whose words were shown gets one row of the admin's
audit log naming the conversation. A person, whoever offered them the tool, is refused.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import OPERATOR_AUDIT, OperatorAction
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.message_sending import IncomingMessage
from gorbusha.features.messaging.channels.agent_oversight import (
    AccountConversationsIn,
    CorrespondenceIn,
    oversight_messaging_tools,
)
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind, AccountReader
from tests.features.messaging.bench import Messaging
from tests.harness.run_slot import RunSlot


@dataclass
class Journal:
    """The admin's audit log as the slice writes to it."""

    rows: list[tuple[uuid.UUID, OperatorAction, uuid.UUID | None]] = field(default_factory=list)

    async def acted(
        self,
        session: AsyncSession,
        target: AccountRef,
        action: OperatorAction,
        subject_id: uuid.UUID | None = None,
    ) -> None:
        del session
        self.rows.append((target.user_id, action, subject_id))


def reads_of(messaging: Messaging, journal: Journal) -> tuple[ReadTool[Any, Any], ...]:
    """The operator's two reads, bound over the bench, writing to the journal."""
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(cast("AccountReader", messaging.accounts)),
            OPERATOR_AUDIT.bind(journal),
        ]
    )
    tools = oversight_messaging_tools(
        (messaging.conversations, messaging.messages), messaging.db.transactions, ports
    )
    return tuple(tool for tool in tools if isinstance(tool, ReadTool))


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=60))


async def test_the_operator_reads_a_conversation_and_each_author_is_audited(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    journal = Journal()
    store = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier = messaging.accounts.add("Восток", AccountKind.SUPPLIER)
    buyer, seller = uuid.uuid4(), uuid.uuid4()
    messaging.accounts.join(buyer, store)
    messaging.accounts.join(seller, supplier)
    store_side = Actor(store, buyer, AccountKind.STORE)
    supplier_side = Actor(supplier, seller, AccountKind.SUPPLIER)
    conversation = await messaging.conversations.create(store_side, supplier)
    for actor, text in ((store_side, "Есть iPhone 18?"), (supplier_side, "Есть, 40 штук")):
        await messaging.messages.send(
            actor,
            conversation.id,
            IncomingMessage(uuid.uuid4().hex, MessageKind.TEXT, {"text": text}),
        )
    listing, reading = reads_of(messaging, journal)
    operator = context_of(PLATFORM_OPERATOR_ID)

    listed = await listing.run(AccountConversationsIn(account_id=store), operator)
    read = await reading.run(
        CorrespondenceIn(account_id=store, conversation_id=conversation.id), operator
    )

    assert listed.output is not None
    assert [(c.id, c.counterpart) for c in listed.output.conversations] == [
        (conversation.id, "Восток")
    ]
    assert read.output is not None
    assert [m.text for m in read.output.messages] == ["Есть iPhone 18?", "Есть, 40 штук"]
    assert sorted(journal.rows) == sorted(
        [
            (buyer, OperatorAction.CONVERSATION_READ, conversation.id),
            (seller, OperatorAction.CONVERSATION_READ, conversation.id),
        ]
    )


async def test_a_person_is_refused_the_operator_s_reads(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store = messaging.accounts.add("Техномир", AccountKind.STORE)
    _, reading = reads_of(messaging, Journal())

    refused = await reading.run(
        CorrespondenceIn(account_id=store, conversation_id=uuid.uuid4()), context_of(uuid.uuid4())
    )

    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
