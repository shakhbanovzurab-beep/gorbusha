"""Drafts on the platform: autosaved, with their files, until sent (ADR 0100).

A save names the version it was made from; an older version than the stored one is refused
(`draft_conflict`), so a late autosave of a closed tab never overwrites newer text. Files come
as `mail_attachment` uploads: the draft claims the upload and copies its object under the
mail prefix, where it stays until the draft is sent or deleted.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose
from gorbusha.features.mail.application.sync_store import attachment_key
from gorbusha.features.mail.infrastructure.client_records import Draft, DraftAttachment
from gorbusha.features.mail.infrastructure.message_records import Attachment, Message

FILES_MAX_BYTES: Final = 20 * 1024 * 1024
FILES_MAX: Final = 20
DRAFTS_LISTED: Final = 200


@dataclass(frozen=True, slots=True)
class DraftInput:
    mode: str
    source_message_id: UUID | None
    to: tuple[str, ...]
    cc: tuple[str, ...]
    bcc: tuple[str, ...]
    subject: str
    html: str
    text: str


@dataclass(frozen=True, slots=True)
class DraftFile:
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    inline: bool


@dataclass(frozen=True, slots=True)
class DraftFacts:
    id: UUID
    content: DraftInput
    version: int
    updated_at: datetime
    files: tuple[DraftFile, ...]


class MailDrafts:
    """The person's drafts in the account."""

    def __init__(
        self, transactions: Transactions, objects: ObjectStorage, ports: PortDirectory
    ) -> None:
        self._transactions = transactions
        self._objects = objects
        self._ports = ports

    async def create(self, org_id: UUID, user_id: UUID, content: DraftInput) -> DraftFacts:
        draft_id = new_id()
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            if content.source_message_id is not None:
                source = await session.scalar(
                    select(Message.id).where(
                        Message.id == content.source_message_id, Message.org_id == org_id
                    )
                )
                if source is None:
                    raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            row = Draft(id=draft_id, org_id=org_id, user_id=user_id)
            _apply(row, content)
            session.add(row)
            await session.flush()
            if content.mode == "forward" and content.source_message_id is not None:
                await self._forward_files(session, org_id, draft_id, content.source_message_id)
        return await self.get(org_id, user_id, draft_id)

    async def save(
        self, org_id: UUID, user_id: UUID, draft_id: UUID, content: DraftInput, version: int
    ) -> DraftFacts:
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            row = await _own(session, org_id, user_id, draft_id, lock=True)
            if version != row.version:
                raise AppError(
                    "draft_conflict", HTTPStatus.CONFLICT, params={"version": row.version}
                )
            _apply(row, content)
            row.version += 1
            row.updated_at = datetime.now(UTC)
        return await self.get(org_id, user_id, draft_id)

    async def get(self, org_id: UUID, user_id: UUID, draft_id: UUID) -> DraftFacts:
        async with self._transactions.begin(
            TenancyScope(user_id, org_id), read_only=True
        ) as session:
            row = await _own(session, org_id, user_id, draft_id)
            files = list(
                await session.scalars(
                    select(DraftAttachment)
                    .where(DraftAttachment.draft_id == draft_id)
                    .order_by(DraftAttachment.created_at)
                )
            )
        return _facts(row, files)

    async def listed(self, org_id: UUID, user_id: UUID) -> tuple[DraftFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(user_id, org_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(Draft)
                    .where(Draft.org_id == org_id, Draft.user_id == user_id)
                    .order_by(Draft.updated_at.desc())
                    .limit(DRAFTS_LISTED)
                )
            )
        return tuple(_facts(row, []) for row in rows)

    async def delete(self, org_id: UUID, user_id: UUID, draft_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            row = await _own(session, org_id, user_id, draft_id)
            keys = list(
                await session.scalars(
                    select(DraftAttachment.object_key).where(DraftAttachment.draft_id == draft_id)
                )
            )
            await session.delete(row)
        if keys:
            await self._objects.delete_many(keys)

    async def attach(
        self, org_id: UUID, user_id: UUID, draft_id: UUID, upload_id: UUID, *, inline: bool
    ) -> DraftFile:
        """Claim a `mail_attachment` upload as a file of the draft."""
        file_id = new_id()
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            await _own(session, org_id, user_id, draft_id, lock=True)
            used, count = (
                await session.execute(
                    select(
                        func.coalesce(func.sum(DraftAttachment.size_bytes), 0), func.count()
                    ).where(DraftAttachment.draft_id == draft_id)
                )
            ).one()
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.MAIL_ATTACHMENT
            )
            if count >= FILES_MAX:
                raise AppError("attachments_limit", HTTPStatus.CONFLICT)
            if used + claimed.size_bytes > FILES_MAX_BYTES:
                raise AppError("attachments_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            if inline and not claimed.content_type.startswith("image/"):
                raise AppError("inline_not_image", HTTPStatus.UNPROCESSABLE_CONTENT)
            key = attachment_key(org_id, draft_id, file_id.hex, claimed.filename)
            await self._objects.copy(claimed.object_key, key)
            session.add(
                DraftAttachment(
                    id=file_id,
                    org_id=org_id,
                    draft_id=draft_id,
                    filename=claimed.filename[:255],
                    content_type=claimed.content_type,
                    size_bytes=claimed.size_bytes,
                    object_key=key,
                    inline=inline,
                )
            )
        return DraftFile(
            file_id, claimed.filename[:255], claimed.content_type, claimed.size_bytes, inline
        )

    async def detach(self, org_id: UUID, user_id: UUID, draft_id: UUID, file_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            await _own(session, org_id, user_id, draft_id)
            row = await session.scalar(
                select(DraftAttachment).where(
                    DraftAttachment.id == file_id, DraftAttachment.draft_id == draft_id
                )
            )
            if row is None:
                raise AppError("attachment_not_found", HTTPStatus.NOT_FOUND)
            key = row.object_key
            await session.delete(row)
        await self._objects.delete(key)

    async def file_link(self, org_id: UUID, user_id: UUID, draft_id: UUID, file_id: UUID) -> str:
        """A short-lived link to show a draft's picture in the editor."""
        async with self._transactions.begin(
            TenancyScope(user_id, org_id), read_only=True
        ) as session:
            await _own(session, org_id, user_id, draft_id)
            row = await session.scalar(
                select(DraftAttachment).where(
                    DraftAttachment.id == file_id, DraftAttachment.draft_id == draft_id
                )
            )
        if row is None:
            raise AppError("attachment_not_found", HTTPStatus.NOT_FOUND)
        link = await self._objects.presign_get(
            row.object_key,
            filename=row.filename,
            disposition=Disposition.INLINE,
            content_type=row.content_type,
        )
        return link.url

    async def _forward_files(
        self, session: AsyncSession, org_id: UUID, draft_id: UUID, message_id: UUID
    ) -> None:
        files = list(
            await session.scalars(
                select(Attachment).where(
                    Attachment.message_id == message_id, Attachment.org_id == org_id
                )
            )
        )
        total = 0
        for item in files:
            total += item.size_bytes
            if total > FILES_MAX_BYTES or len(files) > FILES_MAX:
                break
            file_id = new_id()
            key = attachment_key(org_id, draft_id, file_id.hex, item.filename)
            await self._objects.copy(item.object_key, key)
            session.add(
                DraftAttachment(
                    id=file_id,
                    org_id=org_id,
                    draft_id=draft_id,
                    filename=item.filename,
                    content_type=item.content_type,
                    size_bytes=max(item.size_bytes, 1),
                    object_key=key,
                    inline=False,
                )
            )


def _apply(row: Draft, content: DraftInput) -> None:
    row.mode = content.mode
    row.source_message_id = content.source_message_id
    row.to_addresses = list(content.to)
    row.cc_addresses = list(content.cc)
    row.bcc_addresses = list(content.bcc)
    row.subject, row.html, row.text = content.subject, content.html, content.text


async def _own(
    session: AsyncSession, org_id: UUID, user_id: UUID, draft_id: UUID, *, lock: bool = False
) -> Draft:
    statement = select(Draft).where(
        Draft.id == draft_id, Draft.org_id == org_id, Draft.user_id == user_id
    )
    row = await session.scalar(statement.with_for_update() if lock else statement)
    if row is None:
        raise AppError("draft_not_found", HTTPStatus.NOT_FOUND)
    return row


def _facts(row: Draft, files: list[DraftAttachment]) -> DraftFacts:
    return DraftFacts(
        id=row.id,
        content=DraftInput(
            row.mode,
            row.source_message_id,
            tuple(row.to_addresses),
            tuple(row.cc_addresses),
            tuple(row.bcc_addresses),
            row.subject,
            row.html,
            row.text,
        ),
        version=row.version,
        updated_at=row.updated_at,
        files=tuple(
            DraftFile(item.id, item.filename, item.content_type, item.size_bytes, item.inline)
            for item in files
        ),
    )
