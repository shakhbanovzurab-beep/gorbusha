"""The conversation list projection: live counterpart names, avatars and unread state."""

from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.facts import NO_MARKS, PeerMarks, peer_marks
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationPin,
    ConversationRead,
    Message,
    MessagePin,
)
from gorbusha.features.messaging.infrastructure.sealing import BodySeal
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS


@dataclass(frozen=True, slots=True)
class LastMessageFacts:
    seq: int
    kind: str
    text: str
    at: datetime
    from_me: bool


@dataclass(frozen=True, slots=True)
class CounterpartFacts:
    account_id: UUID
    name: str
    phone: str
    online: bool
    unread: int
    pinned: bool
    blocked: bool
    avatar_url: str | None = None


@dataclass(frozen=True, slots=True)
class ConversationFacts:
    id: UUID
    kind: str
    counterpart: CounterpartFacts
    last_message: LastMessageFacts | None
    pinned_message_id: UUID | None
    pinned_message_ids: tuple[UUID, ...]
    pinned: bool
    hidden: bool
    # Ревизия сообщений и квитанции: свои «прочитано» и «получено» и те же у собеседника (ADR 0112).
    revision: int
    read_seq: int
    delivered_seq: int
    peer: PeerMarks


@dataclass(frozen=True, slots=True)
class ConversationPageFacts:
    """A page of the list and where the next one starts."""

    items: tuple[ConversationFacts, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class ListSources:
    """Where the list's live parts come from: presence, accounts and the at-rest seal."""

    presence: PresenceReader
    ports: PortDirectory
    seal: BodySeal


def parties_of(row: Conversation) -> Parties:
    """The conversation's two accounts as the live frames address them."""
    return Parties(row.store_org_id, row.supplier_org_id, row.store_name, row.supplier_name)


def not_found() -> AppError:
    """No such conversation this account may read."""
    return AppError("conversation_not_found", HTTPStatus.NOT_FOUND)


async def find_conversation(
    session: AsyncSession, org_id: UUID, conversation_id: UUID, *, lock: bool = False
) -> Conversation:
    """The conversation of this account; a missing or foreign one is indistinguishable."""
    statement = select(Conversation).where(
        Conversation.id == conversation_id,
        or_(Conversation.store_org_id == org_id, Conversation.supplier_org_id == org_id),
    )
    if lock:
        statement = statement.with_for_update(of=Conversation)
    found = await session.scalar(statement)
    if found is None:
        raise not_found()
    return found


async def conversation_facts(
    session: AsyncSession,
    rows: list[Conversation],
    actor: Actor,
    sources: ListSources,
) -> tuple[ConversationFacts, ...]:
    """The list's rows with each account's pin, block, hide and unread state."""
    presence, ports, seal = sources.presence, sources.ports, sources.seal
    org_id = actor.org_id
    user_id = actor.user_id
    ids = [row.id for row in rows]
    pins = await _pins(session, ids, org_id)
    pinned_messages = await _message_pins(session, ids)
    hidden = await _hidden(session, rows, org_id)
    blocks = await _blocks(session, ids)
    unread = await _unread(session, ids, org_id, user_id)
    own = await _receipts(session, ids, user_id)
    peers = await peer_marks(session, ids, org_id)
    others = tuple({_counterpart(row, org_id) for row in rows})
    online = await presence.online(org_id, set(others))
    accounts = await ports.get(PUBLIC_ACCOUNTS).public_accounts(session, others)
    avatars = await ports.get(ACCOUNT_AVATAR_URLS).urls(others, session=session)
    return tuple(
        ConversationFacts(
            id=row.id,
            kind=row.kind,
            counterpart=CounterpartFacts(
                account_id=other,
                name=(
                    accounts[other].name
                    if other in accounts
                    else row.store_name
                    if other == row.store_org_id
                    else row.supplier_name
                ),
                phone=(
                    accounts[other].phone
                    if other in accounts
                    else row.store_phone
                    if other == row.store_org_id
                    else row.supplier_phone
                ),
                online=online.get(other, False),
                unread=unread.get(row.id, 0),
                pinned=pins.get(row.id, False),
                blocked=blocks.get(row.id, False),
                avatar_url=avatars.get(other),
            ),
            last_message=_last(row, org_id, seal),
            pinned_message_id=row.pinned_message_id,
            pinned_message_ids=pinned_messages.get(row.id, ()),
            pinned=pins.get(row.id, False),
            hidden=hidden.get(row.id, False),
            revision=row.revision,
            read_seq=own.get(row.id, NO_MARKS).read,
            delivered_seq=own.get(row.id, NO_MARKS).delivered,
            peer=peers.get(row.id, NO_MARKS),
        )
        for row in rows
        for other in (_counterpart(row, org_id),)
    )


def _counterpart(row: Conversation, org_id: UUID) -> UUID:
    return row.supplier_org_id if org_id == row.store_org_id else row.store_org_id


def _last(row: Conversation, org_id: UUID, seal: BodySeal) -> LastMessageFacts | None:
    if row.last_message_at is None or row.last_message_kind is None:
        return None
    return LastMessageFacts(
        seq=row.last_seq,
        kind=row.last_message_kind,
        text=seal.open_text(row.last_message_text, row.last_message_sealed),
        at=row.last_message_at,
        from_me=row.last_message_sender_org_id == org_id,
    )


async def _pins(session: AsyncSession, ids: list[UUID], org_id: UUID) -> dict[UUID, bool]:
    if not ids:
        return {}
    rows = await session.execute(
        select(ConversationPin.conversation_id, ConversationPin.pinned).where(
            ConversationPin.conversation_id.in_(ids), ConversationPin.org_id == org_id
        )
    )
    return {conversation_id: pinned for conversation_id, pinned in rows}


async def _message_pins(session: AsyncSession, ids: list[UUID]) -> dict[UUID, tuple[UUID, ...]]:
    if not ids:
        return {}
    rows = await session.execute(
        select(MessagePin.conversation_id, MessagePin.message_id)
        .where(MessagePin.conversation_id.in_(ids))
        .order_by(MessagePin.conversation_id, MessagePin.position, MessagePin.created_at)
    )
    found: dict[UUID, list[UUID]] = {}
    for conversation_id, message_id in rows:
        found.setdefault(conversation_id, []).append(message_id)
    return {conversation_id: tuple(items) for conversation_id, items in found.items()}


async def _hidden(
    session: AsyncSession, conversations: list[Conversation], org_id: UUID
) -> dict[UUID, bool]:
    """Hidden is the account's choice until a message newer than the one it hid at."""
    if not conversations:
        return {}
    last = {row.id: row.last_seq for row in conversations}
    rows = await session.execute(
        select(
            ConversationPin.conversation_id,
            ConversationPin.hidden,
            ConversationPin.hidden_through_seq,
        ).where(ConversationPin.conversation_id.in_(last), ConversationPin.org_id == org_id)
    )
    return {
        conversation_id: hidden and through >= last[conversation_id]
        for conversation_id, hidden, through in rows
    }


async def _blocks(session: AsyncSession, ids: list[UUID]) -> dict[UUID, bool]:
    if not ids:
        return {}
    rows = await session.scalars(
        select(ConversationBlock.conversation_id).where(ConversationBlock.conversation_id.in_(ids))
    )
    return {conversation_id: True for conversation_id in rows}


async def _receipts(session: AsyncSession, ids: list[UUID], user_id: UUID) -> dict[UUID, PeerMarks]:
    """How far this person has read and received each conversation."""
    if not ids:
        return {}
    rows = await session.scalars(
        select(ConversationRead).where(
            ConversationRead.conversation_id.in_(ids), ConversationRead.user_id == user_id
        )
    )
    return {
        row.conversation_id: PeerMarks(
            row.last_read_seq, max(row.last_read_seq, row.last_delivered_seq)
        )
        for row in rows
    }


async def _unread(
    session: AsyncSession, ids: list[UUID], org_id: UUID, user_id: UUID
) -> dict[UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(Message.conversation_id, func.count())
        .outerjoin(
            ConversationRead,
            and_(
                ConversationRead.conversation_id == Message.conversation_id,
                ConversationRead.user_id == user_id,
            ),
        )
        .where(
            Message.conversation_id.in_(ids),
            Message.sender_org_id != org_id,
            Message.deleted_at.is_(None),
            Message.seq > func.coalesce(ConversationRead.last_read_seq, 0),
        )
        .group_by(Message.conversation_id)
    )
    return {conversation_id: count for conversation_id, count in rows}
