"""A person's conversations: open, list, pin, hide, block and read (G4.2)."""

import base64
import binascii
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, case, delete, func, or_, select

from gorbusha.core.db.search import search_condition, term_condition
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_facts import (
    ConversationFacts,
    ListSources,
    conversation_facts,
    find_conversation,
    parties_of,
)
from gorbusha.features.messaging.application.conversation_models import (
    Actor,
    ConversationQuery,
    Parties,
)
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.contracts.events import ConversationBlocked, MessageRead
from gorbusha.features.messaging.domain.messages import ConversationKind
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationPin,
    ConversationRead,
)
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
)

MAX_LIMIT = 100


class Conversations:
    """Opens and manages one account's conversations."""

    def __init__(self, parts: MessagingParts, presence: PresenceReader) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._outbox = parts.outbox
        self._topics = parts.topics
        self._sources = ListSources(presence, parts.ports, parts.seal)

    async def list(self, actor: Actor, query: ConversationQuery) -> tuple[ConversationFacts, ...]:
        """The account's visible conversations, pinned first, newest message first.

        A conversation shows once its first message is sent: opening a chat creates nothing
        either side sees, and a hidden chat comes back with a newer message.
        """
        after = _cursor(query.cursor)
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            statement = self._mine(actor).where(
                Conversation.last_seq > 0, ~_hidden_exists(actor.org_id)
            )
            if term := (query.query or "").strip():
                name = case(
                    (
                        Conversation.store_org_id == actor.org_id,
                        Conversation.supplier_name,
                    ),
                    else_=Conversation.store_name,
                )
                statement = statement.where(
                    search_condition(term, lambda word: term_condition(name, word))
                )
            key = func.coalesce(Conversation.last_message_at, Conversation.created_at)
            if after is not None:
                at, conversation_id = after
                statement = statement.where(
                    or_(key < at, and_(key == at, Conversation.id < conversation_id))
                )
            rows = list(
                await session.scalars(
                    statement.order_by(key.desc(), Conversation.id.desc()).limit(
                        min(query.limit, MAX_LIMIT) + 1
                    )
                )
            )
            if len(rows) > min(query.limit, MAX_LIMIT):
                rows = rows[: min(query.limit, MAX_LIMIT)]
            facts = await conversation_facts(session, rows, actor, self._sources)
        ordered = sorted(facts, key=lambda item: not item.pinned)
        return tuple(ordered)

    async def get(self, actor: Actor, conversation_id: UUID) -> ConversationFacts:
        """One conversation of the account; a foreign one is 404."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            [facts] = await conversation_facts(session, [row], actor, self._sources)
        return facts

    async def parties(self, actor: Actor, conversation_id: UUID) -> Parties:
        """Both accounts of a conversation of this account; a foreign one is 404."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            return parties_of(await find_conversation(session, actor.org_id, conversation_id))

    async def create(self, actor: Actor, counterpart_id: UUID) -> ConversationFacts:
        """The direct conversation with this account; a repeat returns the one that exists."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            reader = self._ports.get(PUBLIC_ACCOUNT_READER)
            mine = await reader.public_account(session, actor.org_id)
            other = await reader.public_account(session, counterpart_id)
        if mine is None or other is None or other.status is not AccountStatus.ACTIVE:
            raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
        if mine.kind is other.kind:
            raise AppError("conversation_kind_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        store, supplier = (mine, other) if mine.kind is AccountKind.STORE else (other, mine)
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            existing = await session.scalar(
                select(Conversation).where(
                    Conversation.store_org_id == store.org_id,
                    Conversation.supplier_org_id == supplier.org_id,
                )
            )
            if existing is None:
                existing = Conversation(
                    id=new_id(),
                    kind=ConversationKind.DIRECT.value,
                    store_org_id=store.org_id,
                    supplier_org_id=supplier.org_id,
                    store_name=store.name,
                    store_phone=store.phone,
                    supplier_name=supplier.name,
                    supplier_phone=supplier.phone,
                )
                session.add(existing)
                await session.flush()
            conversation_id = existing.id
        return await self.get(actor, conversation_id)

    async def update(
        self, actor: Actor, conversation_id: UUID, *, pinned: bool | None, hidden: bool | None
    ) -> ConversationFacts:
        """Pin, hide or restore a conversation in this account's list."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            record = await session.get(ConversationPin, (conversation_id, actor.org_id))
            if record is None:
                record = ConversationPin(
                    conversation_id=conversation_id,
                    org_id=actor.org_id,
                    store_org_id=row.store_org_id,
                    supplier_org_id=row.supplier_org_id,
                )
                session.add(record)
            if pinned is not None:
                record.pinned = pinned
            if hidden is not None:
                record.hidden = hidden
                record.hidden_through_seq = row.last_seq if hidden else 0
        return await self.get(actor, conversation_id)

    async def block(
        self, actor: Actor, conversation_id: UUID, *, blocked: bool
    ) -> ConversationFacts:
        """Block the counterpart, or lift this account's block."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            if blocked:
                if await session.get(ConversationBlock, (conversation_id, actor.org_id)) is None:
                    session.add(
                        ConversationBlock(
                            conversation_id=conversation_id,
                            org_id=actor.org_id,
                            store_org_id=row.store_org_id,
                            supplier_org_id=row.supplier_org_id,
                        )
                    )
                    await self._outbox.add(
                        session,
                        ConversationBlocked(
                            conversation_id=conversation_id,
                            store_org_id=row.store_org_id,
                            supplier_org_id=row.supplier_org_id,
                            blocker_org_id=actor.org_id,
                        ),
                    )
            else:
                await session.execute(
                    delete(ConversationBlock).where(
                        ConversationBlock.conversation_id == conversation_id,
                        ConversationBlock.org_id == actor.org_id,
                    )
                )
        return await self.get(actor, conversation_id)

    async def read(self, actor: Actor, conversation_id: UUID, seq: int) -> None:
        """Mark the conversation read up to `seq`; a receipt goes to the other side."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            wanted = max(0, min(seq, row.last_seq))
            record = await session.get(ConversationRead, (conversation_id, actor.user_id))
            if record is None:
                record = ConversationRead(
                    conversation_id=conversation_id,
                    user_id=actor.user_id,
                    store_org_id=row.store_org_id,
                    supplier_org_id=row.supplier_org_id,
                    org_id=actor.org_id,
                    last_read_seq=wanted,
                )
                session.add(record)
            elif wanted > record.last_read_seq:
                record.last_read_seq = wanted
                record.updated_at = datetime.now(UTC)
            await self._outbox.add(
                session,
                MessageRead(
                    conversation_id=conversation_id,
                    store_org_id=row.store_org_id,
                    supplier_org_id=row.supplier_org_id,
                    reader_org_id=actor.org_id,
                    reader_user_id=actor.user_id,
                    seq=record.last_read_seq,
                ),
            )
            read_seq, parties = record.last_read_seq, parties_of(row)
        await self._topics.read(parties, conversation_id, actor.user_id, actor.org_id, read_seq)

    async def counterparts(self, actor: Actor) -> frozenset[UUID]:
        """The accounts this account talks to, for presence frames."""
        other = case(
            (Conversation.store_org_id == actor.org_id, Conversation.supplier_org_id),
            else_=Conversation.store_org_id,
        )
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            return frozenset(
                await session.scalars(self._mine(actor).with_only_columns(other).distinct())
            )

    def _mine(self, actor: Actor) -> Select[Conversation]:
        return select(Conversation).where(
            or_(
                Conversation.store_org_id == actor.org_id,
                Conversation.supplier_org_id == actor.org_id,
            )
        )


def _hidden_exists(org_id: UUID) -> ColumnElement[bool]:
    return (
        select(ConversationPin.conversation_id)
        .where(
            ConversationPin.conversation_id == Conversation.id,
            ConversationPin.org_id == org_id,
            ConversationPin.hidden.is_(True),
            ConversationPin.hidden_through_seq >= Conversation.last_seq,
        )
        .exists()
    )


def _cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, conversation_id = raw.split("|", 1)
        return datetime.fromisoformat(at), UUID(conversation_id)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise AppError("conversation_cursor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
