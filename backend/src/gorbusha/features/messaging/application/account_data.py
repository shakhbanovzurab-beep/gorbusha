"""A person's messages, for export and erasure (G4.2).

A person's messages are the ones they sent; the conversations and the other side's
messages stay. Export gives one JSON Lines file per personal table. Erasure hides the
person's messages in every account they talked in, removes their reactions and read
states, gives the held files back to files, and refreshes each conversation's last line.
The release queue carries identifiers only and empties itself, so it expires.
"""

from collections.abc import AsyncIterator
from typing import Final, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Table, delete, exists, or_, select

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PAGE_ROWS, PersonRows, json_lines, person_lines
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts.held_objects import HELD_OBJECTS
from gorbusha.features.messaging.application.message_store import refresh_last
from gorbusha.features.messaging.infrastructure.call_records import ConversationCall
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationRead,
    Message,
    MessageAttachment,
    MessageAttachmentRelease,
    MessageReaction,
)
from gorbusha.features.messaging.infrastructure.sealing import BodySeal

OWNER: Final = "messaging"
MESSAGING_ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER,
    (
        TableCoverage("messages", Treatment.ERASE),
        TableCoverage("message_attachments", Treatment.ERASE),
        TableCoverage("message_reactions", Treatment.ERASE),
        TableCoverage("conversation_reads", Treatment.ERASE),
        TableCoverage("conversation_calls", Treatment.ERASE),
        TableCoverage("message_attachment_releases", Treatment.EXPIRES),
    ),
)
# Сообщения выгружаются отдельно: тело раскрывается из шифртекста (ADR 0099).
MESSAGE_COLUMNS: Final = ("id", "conversation_id", "seq", "kind", "created_at")
EXPORTED: Final = (
    PersonRows(
        cast("Table", MessageAttachment.__table__),
        ("id", "message_id", "conversation_id", "name", "content_type", "size_bytes", "created_at"),
        key="id",
    ),
    PersonRows(
        cast("Table", MessageReaction.__table__),
        ("message_id", "conversation_id", "emoji", "created_at"),
        key="message_id",
    ),
    PersonRows(
        cast("Table", ConversationRead.__table__),
        ("conversation_id", "last_read_seq", "updated_at"),
        key="conversation_id",
    ),
    PersonRows(
        cast("Table", ConversationCall.__table__),
        ("id", "conversation_id", "media", "outcome", "started_at", "answered_at", "ended_at"),
        key="id",
        person="caller_user_id",
    ),
)
TABLES: Final = (
    ("messages", Message.sender_user_id),
    ("message_attachments", MessageAttachment.user_id),
    ("message_reactions", MessageReaction.user_id),
    ("conversation_reads", ConversationRead.user_id),
    ("conversation_calls", ConversationCall.caller_user_id),
    ("conversation_calls", ConversationCall.answerer_user_id),
    ("message_attachment_releases", MessageAttachmentRelease.user_id),
)


def _calls_of(user_id: UUID) -> ColumnElement[bool]:
    """The calls the person made or answered."""
    return or_(
        ConversationCall.caller_user_id == user_id, ConversationCall.answerer_user_id == user_id
    )


class MessagingAccountData:
    """The `core.account_data_handlers` binding of messaging."""

    def __init__(self, transactions: Transactions, ports: PortDirectory, *, seal: BodySeal) -> None:
        self._transactions = transactions
        self._ports = ports
        self._seal = seal

    @property
    def owner(self) -> str:
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """One JSON Lines file per personal table."""
        scope = TenancyScope(account.user_id)
        yield ExportFile("messages.jsonl", self._message_lines(account.user_id))
        for rows in EXPORTED:
            yield ExportFile(
                f"{rows.table.name}.jsonl",
                person_lines(self._transactions, scope, rows, account.user_id),
            )

    async def erase(self, account: AccountRef) -> None:
        """Hide the person's messages and give their files back; a repeat changes nothing."""
        orgs, conversations, held = await self._collect(account)
        for org_id in orgs:
            await self._remove(account, org_id)
        if held:
            await self._release(account, held)
        for conversation_id, store_org_id in conversations:
            await self._refresh(account, store_org_id, conversation_id)

    async def purge(self, account: AccountRef) -> None:
        del account

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """The tables still holding a row of the person."""
        async with self._transactions.begin(
            TenancyScope(account.user_id), read_only=True
        ) as session:
            checks = [
                exists().where(column == account.user_id).label(name) for name, column in TABLES
            ]
            found = (await session.execute(select(*checks))).one()
        return tuple(name for (name, _), holds in zip(TABLES, found, strict=True) if holds)

    async def _collect(
        self, account: AccountRef
    ) -> tuple[set[UUID], set[tuple[UUID, UUID]], list[UUID]]:
        async with self._transactions.begin(
            TenancyScope(account.user_id), read_only=True
        ) as session:
            orgs = set(
                await session.scalars(
                    select(Message.store_org_id)
                    .where(Message.sender_user_id == account.user_id)
                    .union(
                        select(Message.supplier_org_id).where(
                            Message.sender_user_id == account.user_id
                        )
                    )
                )
            )
            orgs |= set(
                await session.scalars(
                    select(ConversationRead.org_id).where(
                        ConversationRead.user_id == account.user_id
                    )
                )
            )
            orgs |= set(
                await session.scalars(
                    select(ConversationCall.store_org_id).where(_calls_of(account.user_id))
                )
            )
            conversations = {
                (row.id, row.store_org_id)
                for row in await session.scalars(
                    select(Conversation).where(
                        Conversation.id.in_(
                            select(Message.conversation_id).where(
                                Message.sender_user_id == account.user_id
                            )
                        )
                    )
                )
            }
            held = list(
                await session.scalars(
                    select(MessageAttachment.held_object_id).where(
                        MessageAttachment.user_id == account.user_id
                    )
                )
            )
        return orgs, conversations, held

    async def _remove(self, account: AccountRef, org_id: UUID) -> None:
        user_id = account.user_id
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            side = or_(Message.store_org_id == org_id, Message.supplier_org_id == org_id)
            await session.execute(delete(Message).where(Message.sender_user_id == user_id, side))
            await session.execute(
                delete(MessageReaction).where(
                    MessageReaction.user_id == user_id, MessageReaction.org_id == org_id
                )
            )
            await session.execute(
                delete(ConversationRead).where(
                    ConversationRead.user_id == user_id, ConversationRead.org_id == org_id
                )
            )
            await session.execute(delete(ConversationCall).where(_calls_of(user_id)))
            await session.execute(
                delete(MessageAttachmentRelease).where(MessageAttachmentRelease.user_id == user_id)
            )

    async def _release(self, account: AccountRef, held: list[UUID]) -> None:
        files = self._ports.get(HELD_OBJECTS)
        async with self._transactions.begin(TenancyScope(account.user_id)) as session:
            keys = await files.release(session, held)
        await files.discard(keys)

    async def _refresh(
        self, account: AccountRef, store_org_id: UUID, conversation_id: UUID
    ) -> None:
        async with self._transactions.begin(TenancyScope(account.user_id, store_org_id)) as session:
            row = await session.get(Conversation, conversation_id)
            if row is not None:
                await refresh_last(session, row, self._seal)

    async def _message_lines(self, user_id: UUID) -> AsyncIterator[bytes]:
        """The person's messages with their opened bodies, one JSON object per line."""
        columns = [getattr(Message, name) for name in MESSAGE_COLUMNS]
        last: UUID | None = None
        while True:
            query = select(*columns, Message.body, Message.sealed_body).where(
                Message.sender_user_id == user_id
            )
            if last is not None:
                query = query.where(Message.id > last)
            async with self._transactions.begin(TenancyScope(user_id), read_only=True) as session:
                page = (await session.execute(query.order_by(Message.id).limit(PAGE_ROWS))).all()
            if not page:
                return
            yield json_lines(
                [
                    {
                        **dict(zip(MESSAGE_COLUMNS, row[: len(MESSAGE_COLUMNS)], strict=True)),
                        "body": self._seal.open_body(row.body, row.sealed_body),
                    }
                    for row in page
                ]
            )
            if len(page) < PAGE_ROWS:
                return
            last = page[-1].id
