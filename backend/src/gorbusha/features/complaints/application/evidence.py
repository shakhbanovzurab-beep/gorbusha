"""The evidence of complaints: checked, kept in the storage and read by short-lived links."""

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.complaints.application.facts import IncomingFile
from gorbusha.features.complaints.domain.complaints import (
    MAX_ATTACHMENT_BYTES,
    MAX_ATTACHMENTS,
    MAX_TOTAL_ATTACHMENT_BYTES,
)
from gorbusha.features.complaints.infrastructure.records import Complaint, ComplaintAttachment

SAFE_NAME = re.compile(r"[^0-9A-Za-z._-]+")
log = structlog.stdlib.get_logger(__name__)

type StoredFile = tuple[str, IncomingFile]


def check_files(files: Sequence[IncomingFile]) -> None:
    """Refuse too many files, an empty or oversized one, and too much altogether."""
    if len(files) > MAX_ATTACHMENTS:
        raise AppError("too_many_attachments", HTTPStatus.UNPROCESSABLE_ENTITY)
    total = 0
    for file in files:
        if not 1 <= len(file.body) <= MAX_ATTACHMENT_BYTES:
            raise AppError("attachment_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)
        total += len(file.body)
    if total > MAX_TOTAL_ATTACHMENT_BYTES:
        raise AppError("attachments_total_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)


class ComplaintFiles:
    """Stores a complaint's evidence before its transaction and links to it after."""

    def __init__(self, objects: ObjectStorage) -> None:
        self._objects = objects

    async def store(
        self, account_id: UUID, complaint_id: UUID, files: Sequence[IncomingFile]
    ) -> tuple[StoredFile, ...]:
        """Put every file under the complaint's prefix; a failure leaves none behind."""
        stored: list[StoredFile] = []
        try:
            for file in files:
                key = _key(account_id, complaint_id, file.name)
                await self._objects.put(key, file.body, content_type=file.content_type)
                stored.append((key, file))
        except Exception:
            await self.forget(stored)
            raise
        return tuple(stored)

    async def forget(self, stored: Sequence[StoredFile]) -> None:
        """Remove the evidence of a complaint that was not written."""
        for key, _ in stored:
            try:
                await self._objects.delete(key)
            except Exception:
                # Исходная ошибка важнее: файл без жалобы никому не виден.
                log.warning("Файл несохранённой жалобы не удалён", key=key, exc_info=True)

    async def links(
        self, attachments: Mapping[UUID, Sequence[ComplaintAttachment]]
    ) -> dict[UUID, str]:
        """A short-lived download link per file."""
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
    session: AsyncSession, row: Complaint, stored: Sequence[StoredFile], now: datetime
) -> None:
    """Write the stored files as the complaint's evidence."""
    for key, file in stored:
        session.add(
            ComplaintAttachment(
                id=new_id(),
                complaint_id=row.id,
                account_id=row.account_id,
                name=file.name[:255],
                size_bytes=len(file.body),
                content_type=file.content_type[:255],
                object_key=key,
                created_at=now,
            )
        )


async def attachments_of(
    session: AsyncSession, complaint_ids: Sequence[UUID]
) -> dict[UUID, list[ComplaintAttachment]]:
    """The evidence of these complaints, by complaint."""
    if not complaint_ids:
        return {}
    rows = list(
        await session.scalars(
            select(ComplaintAttachment)
            .where(ComplaintAttachment.complaint_id.in_(list(complaint_ids)))
            .order_by(ComplaintAttachment.created_at, ComplaintAttachment.id)
        )
    )
    grouped: dict[UUID, list[ComplaintAttachment]] = {}
    for row in rows:
        grouped.setdefault(row.complaint_id, []).append(row)
    return grouped


def _key(account_id: UUID, complaint_id: UUID, name: str) -> str:
    safe = SAFE_NAME.sub("_", name.rsplit("/", 1)[-1])[-120:]
    return f"complaints/{account_id}/{complaint_id}/{new_id().hex}-{safe}"
