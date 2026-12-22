"""A message's files through the files slice: hold, give back, preview and link (G4.3)."""

from dataclasses import dataclass
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts import UploadPurpose
from gorbusha.features.files.contracts.held_objects import HELD_OBJECTS, HeldObject, ObjectLink
from gorbusha.features.messaging.application.conversation_facts import find_conversation
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.facts import MessageFacts, linked
from gorbusha.features.messaging.application.message_removals import kept_by
from gorbusha.features.messaging.infrastructure.records import MessageAttachment
from gorbusha.features.workspaces.contracts import Viewer


@dataclass(frozen=True, slots=True)
class FromUpload:
    """The sender's ready `message_attachment` upload."""

    upload_id: UUID


@dataclass(frozen=True, slots=True)
class FromFile:
    """A File Manager file the sender may read, held on its object."""

    file_id: UUID


type AttachmentSource = FromUpload | FromFile


class MessageFiles:
    """Holds a send's files before its transaction and gives back what it did not use."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def hold(self, actor: Actor, sources: tuple[AttachmentSource, ...]) -> list[HeldObject]:
        """Hold the sender's files on their objects, in their personal transaction."""
        if not sources:
            return []
        held = self._ports.get(HELD_OBJECTS)
        limit = (
            await held.limit(actor.user_id)
            if any(isinstance(source, FromFile) for source in sources)
            else None
        )
        async with self._transactions.begin(TenancyScope(actor.user_id)) as session:
            kept = []
            for source in sources:
                if isinstance(source, FromUpload):
                    kept.append(
                        await held.from_upload(
                            session, source.upload_id, UploadPurpose.MESSAGE_ATTACHMENT
                        )
                    )
                else:
                    kept.append(
                        await held.from_file(
                            session,
                            Viewer(actor.user_id),
                            source.file_id,
                            (UploadPurpose.MESSAGE_ATTACHMENT, limit),
                        )
                    )
        return kept

    async def release(self, actor: Actor, held: list[HeldObject]) -> None:
        """Give held objects back when a send or a duplicate did not use them."""
        if not held:
            return
        files = self._ports.get(HELD_OBJECTS)
        async with self._transactions.begin(TenancyScope(actor.user_id)) as session:
            keys = await files.release(session, [item.id for item in held])
        await files.discard(keys)

    async def prepare(self, held: list[HeldObject]) -> None:
        """Queue previews of the images among the new files."""
        if any(item.image for item in held):
            await self._ports.get(HELD_OBJECTS).prepare([item.id for item in held])

    async def linked(
        self, actor: Actor, facts: tuple[MessageFacts, ...]
    ) -> tuple[MessageFacts, ...]:
        """Fill the signed links of the attachments, after the reading transaction."""
        held_ids = {item.held_id for fact in facts for item in fact.attachments}
        if not held_ids:
            return facts
        links = await self._ports.get(HELD_OBJECTS).links(TenancyScope(actor.user_id), held_ids)
        return tuple(linked(fact, links) for fact in facts)

    async def download(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, attachment_id: UUID
    ) -> ObjectLink:
        """A 15-minute link to an attachment of a message the account may read."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            held_id = await session.scalar(
                select(MessageAttachment.held_object_id).where(
                    MessageAttachment.id == attachment_id,
                    MessageAttachment.message_id == message_id,
                    MessageAttachment.conversation_id == conversation_id,
                    kept_by(actor.org_id, MessageAttachment.message_id),
                )
            )
        if held_id is None:
            raise AppError("message_attachment_not_found", HTTPStatus.NOT_FOUND)
        link = (
            await self._ports.get(HELD_OBJECTS).links(TenancyScope(actor.user_id), [held_id])
        ).get(held_id)
        if link is None:
            raise AppError("message_attachment_not_found", HTTPStatus.NOT_FOUND)
        return link
