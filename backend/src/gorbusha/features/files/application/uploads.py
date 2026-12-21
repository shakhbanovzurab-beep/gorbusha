"""Uploads straight to the bucket: create, resume, complete, cancel (§10; FL-D1).

Create reserves a File Manager upload's declared bytes against the person's plan, starts
the multipart upload on its final key and signs a link per part for its exact length. The
browser PUTs the parts; a replayed part overwrites. Complete assembles the planned parts
and checks the object by `HEAD`: a size other than the declared one is REJECTED, its
object deleted and its reservation released. Every storage call runs outside any
transaction and no body ever passes through the API (§14 rules 1 and 8). States change
by conditional updates, so a completion and the sweep never both win.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import StorageRejectedError
from gorbusha.core.storage.port import MultipartUpload, UploadedPart
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.application.upload_links import (
    FileStorage,
    UploadView,
    links_for,
    view_of,
)
from gorbusha.features.files.application.upload_rules import UploadRequest, checked_request
from gorbusha.features.files.domain.keys import PersonOwner, file_key, held_key, transient_key
from gorbusha.features.files.domain.purposes import PURPOSES, UploadPurpose
from gorbusha.features.files.domain.quota import storage_limit
from gorbusha.features.files.domain.uploads import (
    UploadState,
    completed_size_matches,
    deadline,
    part_sizes,
)
from gorbusha.features.files.infrastructure import usage_store
from gorbusha.features.files.infrastructure.object_deleter import ObjectDeleter, record_deletions
from gorbusha.features.files.infrastructure.upload_records import UploadRecord
from gorbusha.features.identity.contracts import Principal

OPEN: Final = (UploadState.PENDING.value, UploadState.READY.value)


def not_found() -> AppError:
    """No such upload of the person."""
    return AppError("upload_not_found", HTTPStatus.NOT_FOUND)


def closed() -> AppError:
    """The upload was rejected, cancelled or expired."""
    return AppError("upload_closed", HTTPStatus.CONFLICT)


class UploadService:
    """The person's uploads."""

    def __init__(
        self,
        transactions: Transactions,
        storage: FileStorage,
        services: tuple[PortDirectory, ObjectDeleter],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        upload_base: str | None = None,
    ) -> None:
        self._transactions = transactions
        self._storage = storage
        self._ports, self._deleter = services
        self._clock = clock
        self._upload_base = upload_base

    async def create(self, principal: Principal, raw: UploadRequest) -> UploadView:
        """Reserve, start the multipart upload and sign a link per part."""
        request = checked_request(raw)
        rules = PURPOSES[request.purpose]
        limit = await self._limit(principal) if rules.counted else None
        upload_id, now = new_id(), self._clock()
        key = _key_of(request.purpose, PersonOwner(principal.user_id), upload_id)
        multipart = await self._storage.uploads.create(key, content_type=request.content_type)
        record = UploadRecord(
            id=upload_id, user_id=principal.user_id, purpose=request.purpose.value,
            object_key=key, multipart_id=multipart.upload_id, filename=request.filename,
            content_type=request.content_type, size_bytes=request.size_bytes,
            state=UploadState.PENDING.value, created_at=now, expires_at=deadline(now),
        )  # fmt: skip
        try:
            async with self._transactions.begin(principal.scope()) as session:
                if rules.counted and not await usage_store.reserve(
                    session, principal.user_id, request.size_bytes, limit
                ):
                    raise storage_refusal(limit)
                session.add(record)
        except Exception:
            await self._storage.uploads.abort(multipart)
            raise
        links = await links_for(
            self._storage.uploads, multipart, record, done=(), upload_base=self._upload_base
        )
        return view_of(record, (), links)

    async def status(self, principal: Principal, upload_id: UUID) -> UploadView:
        """The upload's state; while pending, the parts done and links for the rest."""
        record = await self._record(principal, upload_id)
        if record.state != UploadState.PENDING.value:
            return view_of(record, (), ())
        uploads = self._storage.uploads
        multipart = MultipartUpload(record.object_key, record.multipart_id)
        # Хранилище может перечислить повторённую часть дважды: номер считается один раз.
        done = tuple(sorted({part.number for part in await uploads.list_parts(multipart)}))
        return view_of(
            record,
            done,
            await links_for(uploads, multipart, record, done=done, upload_base=self._upload_base),
        )

    async def complete(self, principal: Principal, upload_id: UUID) -> UploadView:
        """Assemble the parts and check the object; READY, or REJECTED over its size."""
        record = await self._record(principal, upload_id)
        if record.state in {UploadState.READY.value, UploadState.CLAIMED.value}:
            return view_of(record, (), ())
        if record.state != UploadState.PENDING.value or self._clock() >= record.expires_at:
            raise closed()
        uploads = self._storage.uploads
        multipart = MultipartUpload(record.object_key, record.multipart_id)
        parts: dict[int, UploadedPart] = {}
        # S3 хранит одну версию части; SeaweedFS после повтора перечисляет обе, новую первой.
        for part in await uploads.list_parts(multipart):
            parts.setdefault(part.number, part)
        planned = range(1, len(part_sizes(record.size_bytes)) + 1)
        if any(number not in parts for number in planned):
            raise AppError("upload_incomplete", HTTPStatus.CONFLICT)
        try:
            await uploads.complete(multipart, [parts[number] for number in planned])
        except StorageRejectedError:
            return await self._reject(principal, record)
        info = await self._storage.objects.head(record.object_key)
        if not completed_size_matches(record.size_bytes, None if info is None else info.size):
            return await self._reject(principal, record)
        moved = await self._move(principal, record, UploadState.PENDING, UploadState.READY)
        return view_of(moved, (), ())

    async def cancel(self, principal: Principal, upload_id: UUID) -> None:
        """Abandon an open upload: abort it, release its bytes and delete what was stored."""
        record = await self._record(principal, upload_id)
        if record.state not in OPEN:
            return
        if record.state == UploadState.PENDING.value:
            multipart = MultipartUpload(record.object_key, record.multipart_id)
            await self._storage.uploads.abort(multipart)
        await self._close(principal, record, UploadState.EXPIRED)

    async def _reject(self, principal: Principal, record: UploadRecord) -> UploadView:
        return view_of(await self._close(principal, record, UploadState.REJECTED), (), ())

    async def _close(
        self, principal: Principal, record: UploadRecord, to: UploadState
    ) -> UploadRecord:
        """Close an open upload in one transaction; its object goes after the commit."""
        async with self._transactions.begin(principal.scope()) as session:
            closed_record = await move_state(session, record.id, UploadState(record.state), to)
            if closed_record is not None:
                if PURPOSES[UploadPurpose(record.purpose)].counted:
                    await usage_store.release(session, record.user_id, record.size_bytes)
                await record_deletions(session, [record.object_key])
        if closed_record is None:
            return await self._record(principal, record.id)
        await self._deleter.discard([record.object_key])
        return closed_record

    async def _move(
        self, principal: Principal, record: UploadRecord, source: UploadState, to: UploadState
    ) -> UploadRecord:
        async with self._transactions.begin(principal.scope()) as session:
            moved = await move_state(session, record.id, source, to)
        if moved is None:
            raise closed()
        return moved

    async def _record(self, principal: Principal, upload_id: UUID) -> UploadRecord:
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            record = await session.scalar(
                select(UploadRecord).where(
                    UploadRecord.id == upload_id, UploadRecord.user_id == principal.user_id
                )
            )
        if record is None:
            raise not_found()
        return record

    async def _limit(self, principal: Principal) -> int | None:
        snapshot = await self._ports.get(ENTITLEMENTS).snapshot(principal.user_id)
        return storage_limit(snapshot.limits.file_manager_gb)


def _key_of(purpose: UploadPurpose, owner: PersonOwner, upload_id: UUID) -> str:
    """Where an upload's object lands: a File Manager file's or a held object's final key in
    the owner's prefix, or a transient key its claimer moves."""
    rules = PURPOSES[purpose]
    if rules.in_file_manager:
        return file_key(owner, upload_id)
    if rules.held:
        return held_key(owner, upload_id)
    return transient_key(purpose, upload_id)


def storage_refusal(limit: int | None) -> AppError:
    """A File Manager upload the plan does not cover: not included at all, or over the limit."""
    if limit == 0:
        return AppError("storage_not_included", HTTPStatus.FORBIDDEN)
    return AppError("storage_limit", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)


async def move_state(
    session: AsyncSession, upload_id: UUID, source: UploadState, to: UploadState
) -> UploadRecord | None:
    """Move the upload from `source` to `to` if it is still there; the row, or None."""
    statement = (
        update(UploadRecord)
        .where(UploadRecord.id == upload_id, UploadRecord.state == source.value)
        .values(state=to.value, finished_at=datetime.now(UTC))
        .returning(UploadRecord)
    )
    return await session.scalar(statement)
