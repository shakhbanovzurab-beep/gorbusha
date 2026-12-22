"""How far a person has received and read a conversation (G4.2, ADR 0112).

Both marks only move forward. A mark that does not move writes nothing and tells nobody: a
client repeats its receipts after every reconnect, and a repeat must cost one read.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_facts import (
    find_conversation,
    parties_of,
)
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.contracts.events import MessageRead
from gorbusha.features.messaging.infrastructure.records import Conversation, ConversationRead


class Receipts:
    """Moves a person's marks and tells the other side."""

    def __init__(self, parts: MessagingParts) -> None:
        self._transactions = parts.transactions
        self._outbox = parts.outbox
        self._topics = parts.topics

    async def read(self, actor: Actor, conversation_id: UUID, seq: int) -> None:
        """Mark the conversation read up to `seq`; what is read is also delivered."""
        await self._read(actor, conversation_id, seq, after=0)

    async def read_next(self, actor: Actor, conversation_id: UUID, seq: int) -> None:
        """Mark one message read only when nothing before it is still unread."""
        await self._read(actor, conversation_id, seq, after=seq - 1)

    async def _read(self, actor: Actor, conversation_id: UUID, seq: int, *, after: int) -> None:
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            wanted = max(0, min(seq, row.last_seq))
            record = await _locked(session, actor, row)
            if wanted <= record.last_read_seq or record.last_read_seq < after:
                return
            record.last_read_seq = wanted
            record.last_delivered_seq = max(record.last_delivered_seq, wanted)
            record.updated_at = datetime.now(UTC)
            await self._outbox.add(
                session,
                MessageRead(
                    conversation_id=conversation_id,
                    store_org_id=row.store_org_id,
                    supplier_org_id=row.supplier_org_id,
                    reader_org_id=actor.org_id,
                    reader_user_id=actor.user_id,
                    seq=wanted,
                ),
            )
            parties = parties_of(row)
        await self._topics.read(parties, conversation_id, actor.user_id, actor.org_id, wanted)

    async def delivered(self, actor: Actor, conversation_id: UUID, seq: int) -> None:
        """A device of the person received the conversation up to `seq`."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            wanted = max(0, min(seq, row.last_seq))
            record = await _locked(session, actor, row)
            if wanted <= max(record.last_delivered_seq, record.last_read_seq):
                return
            record.last_delivered_seq = wanted
            record.updated_at = datetime.now(UTC)
            parties = parties_of(row)
        await self._topics.delivered(parties, conversation_id, actor.org_id, wanted)


async def _locked(session: AsyncSession, actor: Actor, row: Conversation) -> ConversationRead:
    """The person's marks, made on the first receipt; two tabs at once make one row."""
    key = (row.id, actor.user_id)
    record = await session.get(ConversationRead, key, with_for_update=True)
    if record is None:
        await session.execute(
            insert(ConversationRead)
            .values(
                conversation_id=row.id,
                user_id=actor.user_id,
                store_org_id=row.store_org_id,
                supplier_org_id=row.supplier_org_id,
                org_id=actor.org_id,
            )
            .on_conflict_do_nothing()
        )
        record = await session.get_one(ConversationRead, key, with_for_update=True)
    return record
