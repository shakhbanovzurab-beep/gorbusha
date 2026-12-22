"""A person's conversations: open, list, pin, hide and block (G4.2)."""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, Select, case, delete, or_, select

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_facts import (
    ConversationFacts,
    ConversationPageFacts,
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
from gorbusha.features.messaging.application.conversation_pages import (
    cursor_of,
    ordered,
    position_of,
)
from gorbusha.features.messaging.application.conversation_search import matches_conversation
from gorbusha.features.messaging.application.last_messages import last_kept, last_seen
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.contracts.events import ConversationBlocked
from gorbusha.features.messaging.domain.messages import ConversationKind
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationPin,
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
        """The first page of the account's conversations, as Leo's tools read them."""
        return (await self.page(actor, query)).items

    async def page(self, actor: Actor, query: ConversationQuery) -> ConversationPageFacts:
        """The account's visible conversations, pinned first, newest message first.

        A conversation shows once its first message is sent: opening a chat creates nothing
        either side sees, and a hidden chat comes back with a newer message.
        """
        after = position_of(query.cursor)
        term = (query.query or "").strip()
        limit = min(query.limit, MAX_LIMIT)
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            statement = ordered(
                self._mine(actor).where(Conversation.last_seq > 0, ~_hidden_exists(actor.org_id)),
                actor.org_id,
                after,
            )
            if term:
                # Sealed previews cannot be matched in SQL, so open them and rank here.
                every = list(await session.scalars(statement))
                kept = await last_kept(session, [row.id for row in every], actor.org_id)
                rows = [
                    row
                    for row in every
                    if matches_conversation(
                        row,
                        actor.org_id,
                        term,
                        last_seen(row, kept, actor.org_id, self._sources.seal),
                    )
                ]
            else:
                rows = list(await session.scalars(statement.limit(limit + 1)))
            more = len(rows) > limit
            facts = await conversation_facts(session, rows[:limit], actor, self._sources)
        cursor = cursor_of(rows[limit - 1], pinned=facts[-1].pinned) if more else None
        return ConversationPageFacts(facts, cursor)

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
        await self._topics.changed((actor.org_id,), conversation_id)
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
            accounts = parties_of(row).accounts
        await self._topics.changed(accounts, conversation_id)
        return await self.get(actor, conversation_id)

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
