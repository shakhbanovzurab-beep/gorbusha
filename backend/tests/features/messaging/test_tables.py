"""The messaging tables and the two-sided isolation (G4.1)."""

import uuid

import sqlalchemy as sa

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationPin,
    ConversationRead,
    Message,
    MessageAttachment,
    MessageReaction,
)
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

TABLES = (
    "conversations",
    "messages",
    "message_attachments",
    "message_attachment_releases",
    "message_reactions",
    "conversation_reads",
    "conversation_pins",
    "message_pins",
    "conversation_blocks",
)


async def test_the_messaging_tables_exist_in_both_homes(run_slot: RunSlot) -> None:
    for home in Home:
        for table in TABLES:
            assert await fetch_value(
                run_slot.claimed.connections[home],
                "SELECT to_regclass(%s) IS NOT NULL",
                (f"public.{table}",),
            )


async def test_both_sides_read_a_conversation_and_a_foreign_account_does_not(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    store, supplier, foreign = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    conversation_id, message_id = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        session.add(
            Conversation(
                id=conversation_id,
                store_org_id=store,
                supplier_org_id=supplier,
                store_name="Техномир",
                supplier_name="Поставщик",
            )
        )
        await session.flush()
        session.add(
            Message(
                id=message_id,
                conversation_id=conversation_id,
                store_org_id=store,
                supplier_org_id=supplier,
                sender_org_id=store,
                sender_user_id=user,
                seq=1,
                client_id="client-1",
                kind="text",
                body={"text": "Привет"},
            )
        )
        await session.flush()
        session.add(
            MessageAttachment(
                id=uuid.uuid4(),
                message_id=message_id,
                conversation_id=conversation_id,
                store_org_id=store,
                supplier_org_id=supplier,
                user_id=user,
                held_object_id=uuid.uuid4(),
                name="Схема.pdf",
                content_type="application/pdf",
                size_bytes=10,
            )
        )
        session.add(
            MessageReaction(
                message_id=message_id,
                user_id=user,
                conversation_id=conversation_id,
                store_org_id=store,
                supplier_org_id=supplier,
                org_id=store,
                emoji="👍",
            )
        )
        session.add(
            ConversationRead(
                conversation_id=conversation_id,
                user_id=user,
                store_org_id=store,
                supplier_org_id=supplier,
                org_id=store,
                last_read_seq=1,
            )
        )
        session.add(
            ConversationPin(
                conversation_id=conversation_id,
                org_id=store,
                store_org_id=store,
                supplier_org_id=supplier,
                pinned=True,
            )
        )
        session.add(
            ConversationBlock(
                conversation_id=conversation_id,
                org_id=store,
                store_org_id=store,
                supplier_org_id=supplier,
            )
        )

    for side in (store, supplier):
        async with homes.transactions.begin(
            TenancyScope(Home.RU, user, side), read_only=True
        ) as session:
            assert [row.store_name for row in await session.scalars(sa.select(Conversation))] == [
                "Техномир"
            ]
            assert len(list(await session.scalars(sa.select(Message)))) == 1
            assert len(list(await session.scalars(sa.select(MessageAttachment)))) == 1
            assert len(list(await session.scalars(sa.select(MessageReaction)))) == 1
            assert len(list(await session.scalars(sa.select(ConversationRead)))) == 1
            assert len(list(await session.scalars(sa.select(ConversationPin)))) == 1
            assert len(list(await session.scalars(sa.select(ConversationBlock)))) == 1

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, foreign), read_only=True
    ) as session:
        assert list(await session.scalars(sa.select(Conversation))) == []
        assert list(await session.scalars(sa.select(Message))) == []
        assert list(await session.scalars(sa.select(MessageAttachment))) == []
        assert list(await session.scalars(sa.select(ConversationRead))) == []
