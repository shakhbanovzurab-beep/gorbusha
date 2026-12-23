"""The files of support messages: checked, kept in the storage and read by short-lived links."""

import re
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.support.application.facts import IncomingFile
from gorbusha.features.support.domain.tickets import MAX_ATTACHMENT_BYTES, MAX_ATTACHMENTS
from gorbusha.features.support.infrastructure.records import Attachment, Message, Ticket

SAFE_NAME = re.compile(r"[^0-9A-Za-z._-]+")
log = structlog.stdlib.get_logger(__name__)

type StoredFile = tuple[str, IncomingFile]


def check_files(files: Sequence[IncomingFile]) -> None:
    """Refuse too many files, and an empty or oversized one."""
    if len(files) > MAX_ATTACHMENTS:
        raise AppError("too_many_attachments", HTTPStatus.UNPROCESSABLE_ENTITY)
    for file in files:
        if not 1 <= len(file.body) <= MAX_ATTACHMENT_BYTES:
            raise AppError("attachment_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)


class TicketFiles:
    """Stores the files of a message before its transaction and links to them after."""

    def __init__(self, objects: ObjectStorage) -> None:
        self._objects = objects

    async def store(
        self, account_id: UUID, ticket_id: UUID, files: Sequence[IncomingFile]
    ) -> tuple[StoredFile, ...]:
        """Put every file under the ticket's prefix; a failure leaves none behind."""
        stored: list[StoredFile] = []
        try:
            for file in files:
                key = _key(account_id, ticket_id, file.name)
                await self._objects.put(key, file.body, content_type=file.content_type)
                stored.append((key, file))
        except Exception:
            await self.forget(stored)
            raise
        return tuple(stored)

    async def forget(self, stored: Sequence[StoredFile]) -> None:
        """Remove the files of a message that was not written."""
        for key, _ in stored:
            try:
                await self._objects.delete(key)
            except Exception:
                # Исходная ошибка важнее: файл без сообщения никому не виден.
                log.warning("Файл несохранённого обращения не удалён", key=key, exc_info=True)

    async def links(self, attachments: Mapping[UUID, Sequence[Attachment]]) -> dict[UUID, str]:
        """A short-lived download link per attachment."""
        links: dict[UUID, str] = {}
        for rows in attachments.values():
            for row in rows:
                links[row.id] = (
                    await self._objects.presign_get(
                        row.object_key, filename=row.name, disposition=Disposition.ATTACHMENT
                    )
                ).url
        return links


def attach(
    session: AsyncSession,
    ticket: Ticket,
    message: Message,
    stored: Sequence[StoredFile],
) -> None:
    """Write the stored files as the message's attachments."""
    for key, file in stored:
        session.add(
            Attachment(
                id=new_id(),
                message_id=message.id,
                ticket_id=ticket.id,
                account_id=ticket.account_id,
                name=file.name[:255],
                size_bytes=len(file.body),
                content_type=file.content_type[:255],
                object_key=key,
                created_at=message.created_at,
            )
        )


async def attachments_of(
    session: AsyncSession, message_ids: Sequence[UUID]
) -> dict[UUID, list[Attachment]]:
    """The attachments of these messages, by message."""
    if not message_ids:
        return {}
    rows = list(
        await session.scalars(
            select(Attachment)
            .where(Attachment.message_id.in_(list(message_ids)))
            .order_by(Attachment.created_at, Attachment.id)
        )
    )
    grouped: dict[UUID, list[Attachment]] = {}
    for row in rows:
        grouped.setdefault(row.message_id, []).append(row)
    return grouped


def _key(account_id: UUID, ticket_id: UUID, name: str) -> str:
    safe = SAFE_NAME.sub("_", name.rsplit("/", 1)[-1])[-120:]
    return f"support/{account_id}/{ticket_id}/{new_id().hex}-{safe}"
