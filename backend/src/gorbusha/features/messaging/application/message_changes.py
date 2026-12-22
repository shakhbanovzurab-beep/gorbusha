"""What changed in a conversation since a client last looked (ADR 0112).

History pages answer "the messages around N"; they cannot say that an old message was edited,
reacted to or deleted while the client was away. This feed answers that: every change bumps
the conversation's revision and stamps it on the message, so "after revision N" is the exact
list of messages to replace or remove.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_facts import find_conversation
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.facts import (
    MessageFacts,
    message_facts,
    message_scope,
)
from gorbusha.features.messaging.application.message_files import MessageFiles
from gorbusha.features.messaging.application.message_removals import kept_by
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.infrastructure.records import Message
from gorbusha.features.messaging.infrastructure.removal_records import MessageRemoval


@dataclass(frozen=True, slots=True)
class ChangesFacts:
    """Messages to replace, identifiers to remove and the revision to ask from next."""

    items: tuple[MessageFacts, ...]
    deleted: tuple[UUID, ...]
    revision: int
    more: bool


class MessageChanges:
    """Reads a conversation's changes in the order they were made."""

    def __init__(self, parts: MessagingParts) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._seal = parts.seal
        self._files = MessageFiles(parts.transactions, parts.ports)

    async def after(
        self, actor: Actor, conversation_id: UUID, revision: int, limit: int
    ) -> ChangesFacts:
        """Up to `limit` messages changed after `revision`; whole revisions only."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            current = (await find_conversation(session, actor.org_id, conversation_id)).revision
            changed = select(Message).where(
                Message.conversation_id == conversation_id, Message.revision > revision
            )
            rows = list(
                await session.scalars(
                    changed.order_by(Message.revision, Message.seq).limit(limit + 1)
                )
            )
            more = len(rows) > limit
            if more:
                # Пакетное удаление — одна ревизия на много сообщений: страница её не делит.
                last = rows[limit - 1].revision
                rows = list(
                    await session.scalars(
                        changed.where(Message.revision <= last).order_by(
                            Message.revision, Message.seq
                        )
                    )
                )
                current = last
            removed = set(
                await session.scalars(
                    select(MessageRemoval.message_id).where(
                        MessageRemoval.conversation_id == conversation_id,
                        MessageRemoval.org_id == actor.org_id,
                        MessageRemoval.revision > revision,
                        MessageRemoval.revision <= current,
                    )
                )
            )
            # Убранное у себя раньше правит собеседник: в ленту аккаунта оно не возвращается.
            seen = set(
                await session.scalars(
                    select(Message.id).where(
                        Message.id.in_([row.id for row in rows]), kept_by(actor.org_id)
                    )
                )
            )
            live = [row for row in rows if row.deleted_at is None and row.id in seen]
            removed |= {row.id for row in rows if row.deleted_at is not None}
            scope = await message_scope(session, conversation_id, actor.org_id, actor.user_id)
            facts = await message_facts(session, self._ports, live, scope, self._seal)
        return ChangesFacts(
            await self._files.linked(actor, facts),
            tuple(removed),
            current,
            more,
        )
