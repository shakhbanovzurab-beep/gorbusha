"""A desktop recording sent in parts (plan step 11, MT-D3): begin, parts, state, complete.

`init` is the meeting owner's, on a live meeting that is kept (409 `private_meeting` for
one that is not), and idempotent: the meeting's one `recording` run answers with the
upload it has open, a new one when it has none or its upload is gone, or `completed` when
its audio is bound. The run waits — the recovery sweep passes it by — until its audio is
bound and its meeting has ended. A part streams to its presigned link; the state is the
bucket's list of parts. `complete` assembles the object, binds it to the run and commits
before it answers: the receipt lets the client delete its copy. The intake goes after the
commit when the meeting has ended, else the recovery sweep sends it once it ends.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import MultipartUpload, MultipartUploads, ObjectStorage
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.notes.application.import_rows import AUDIO_KEPT_FOR
from gorbusha.features.notes.application.lifecycle import RunStarter
from gorbusha.features.notes.application.recording_storage import (
    abort_quietly,
    assembled,
    listed,
)
from gorbusha.features.notes.application.run_rows import ensure_run
from gorbusha.features.notes.application.visibility import meeting_scope
from gorbusha.features.notes.contracts import MeetingNotFoundError
from gorbusha.features.notes.domain.meetings import PRIVATE_MEETING, MeetingSource, MeetingStatus
from gorbusha.features.notes.domain.recording_upload import (
    NO_UPLOAD,
    UploadRequest,
    UploadState,
    object_key,
    part_refusal,
)
from gorbusha.features.notes.domain.runs import RunSource, Stage, idempotency_key
from gorbusha.features.notes.infrastructure.meeting_records import MeetingRecord
from gorbusha.features.notes.infrastructure.part_links import PartBody, PartLinks
from gorbusha.features.notes.infrastructure.run_records import RunRecord
from gorbusha.features.workspaces.contracts import ACCESS_POLICY

log = structlog.stdlib.get_logger(__name__)


def bound(run: RunRecord) -> bool:
    """Whether the run's recording is assembled and bound to it."""
    return run.multipart_id is None and run.audio_expires_at is not None


def receipt(run: RunRecord) -> UploadState:
    """The state of a bound recording: complete, its size the object's."""
    return UploadState(run.id, "", bytes_received=run.audio_size_bytes or 0, completed=True)


@dataclass(frozen=True, slots=True)
class _Pending:
    """The owned recording run a new bucket upload will belong to."""

    scope: TenancyScope
    principal: Principal
    meeting_id: UUID
    run_id: UUID
    request: UploadRequest


class RecordingUploads:
    """The desktop clients' resumable upload of a meeting's recording."""

    def __init__(
        self,
        transactions: Transactions,
        collaborators: tuple[PortDirectory, RunStarter, PartLinks],
        buckets: tuple[MultipartUploads, ObjectStorage],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._ports, self._starter, self._links = collaborators
        self._uploads, self._objects = buckets
        self._clock = clock

    async def begin(
        self, principal: Principal, meeting_id: UUID, request: UploadRequest
    ) -> UploadState:
        """The meeting's upload, begun once; its state when it is already under way."""
        scope = await self._scope(principal, meeting_id)
        run_id, replaces, ready = await self._opening(scope, principal, meeting_id)
        if ready is not None:
            return ready
        pending = _Pending(scope, principal, meeting_id, run_id, request)
        upload = await self._uploads.create(object_key(run_id), content_type=request.mimetype)
        claimed, other, done = False, None, None
        try:
            claimed, other, done = await self._claim(pending, upload, replaces)
        finally:
            if not claimed:
                await abort_quietly(self._uploads, upload)
        if done is not None:
            return done
        if other is not None:
            found = await listed(self._uploads, run_id, other)
            if found is not None:
                return found
            raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
        log.info("Загрузка записи начата", run_id=str(run_id), lead_ms=request.lead_ms)
        return UploadState(run_id, upload.upload_id)

    async def _opening(
        self, scope: TenancyScope, principal: Principal, meeting_id: UUID
    ) -> tuple[UUID, MultipartUpload | None, UploadState | None]:
        """A ready state, or the stale upload the new bucket upload replaces."""
        async with self._transactions.begin(scope) as session:
            meeting = await self._owned(session, principal, meeting_id)
            if not meeting.kept:
                raise AppError(PRIVATE_MEETING, HTTPStatus.CONFLICT)
            key = idempotency_key(RunSource.RECORDING)
            run_id = await ensure_run(session, meeting, RunSource.RECORDING, key)
            run = await session.get(RunRecord, run_id, with_for_update=True)
            if run is None:
                raise MeetingNotFoundError
            if bound(run):
                return run_id, None, receipt(run)
            existing = _open(run)
        if existing is None:
            return run_id, None, None
        found = await listed(self._uploads, run_id, existing)
        if found is not None:
            return run_id, None, found
        return run_id, existing, None

    async def _claim(
        self, pending: _Pending, upload: MultipartUpload, replaces: MultipartUpload | None
    ) -> tuple[bool, MultipartUpload | None, UploadState | None]:
        """Bind the new upload under lock; a concurrent winner or bound run answers instead."""
        async with self._transactions.begin(pending.scope) as session:
            meeting = await self._owned(session, pending.principal, pending.meeting_id)
            if not meeting.kept:
                raise AppError(PRIVATE_MEETING, HTTPStatus.CONFLICT)
            run = await session.get(RunRecord, pending.run_id, with_for_update=True)
            if run is None:
                raise MeetingNotFoundError
            if bound(run):
                return False, None, receipt(run)
            current = _open(run)
            if current is not None and current != replaces:
                return False, current, None
            run.audio_key, run.multipart_id = upload.key, upload.upload_id
            run.audio_content_type, run.audio_lead_ms = (
                pending.request.mimetype,
                pending.request.lead_ms,
            )
            run.updated_at = self._clock()
        return True, None, None

    async def state(self, principal: Principal, meeting_id: UUID, run_id: UUID) -> UploadState:
        """What the bucket has of the upload."""
        _, run = await self._run(principal, meeting_id, run_id)
        if bound(run):
            return receipt(run)
        if run.multipart_id is None or run.audio_key is None:
            return UploadState(run.id, "")
        found = await listed(
            self._uploads, run.id, MultipartUpload(run.audio_key, run.multipart_id)
        )
        if found is None:
            raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
        return found

    async def part(
        self, principal: Principal, ids: tuple[UUID, UUID], number: int, body: tuple[int, PartBody]
    ) -> UploadState:
        """Send one part on to the bucket; a repeat of its number replaces it."""
        length, content = body
        _, run = await self._run(principal, *ids)
        if bound(run) or run.multipart_id is None or run.audio_key is None:
            raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
        refusal = part_refusal(number, length)
        if refusal is not None:
            raise AppError(refusal, HTTPStatus.CONFLICT)
        uploads = self._uploads
        upload = MultipartUpload(run.audio_key, run.multipart_id)
        link = await uploads.presign_part(upload, number, content_length=length)
        await self._links.send(link, content)
        found = await listed(uploads, run.id, upload)
        if found is None:
            raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
        return found

    async def complete(self, principal: Principal, meeting_id: UUID, run_id: UUID) -> UploadState:
        """Assemble and bind the recording; the receipt only after the commit."""
        scope = await self._scope(principal, meeting_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            run = await self._owned_run(session, principal, (meeting_id, run_id), lock=False)
            if bound(run):
                return receipt(run)
            upload = _open(run)
            if upload is None:
                raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
        size = await assembled(self._uploads, self._objects, upload)
        async with self._transactions.begin(scope) as session:
            run = await self._owned_run(session, principal, (meeting_id, run_id), lock=True)
            if bound(run):
                return receipt(run)
            if _open(run) != upload:
                raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
            now = self._clock()
            run.multipart_id, run.audio_size_bytes = None, size
            run.audio_expires_at, run.updated_at = now + AUDIO_KEPT_FOR, now
            meeting = await session.get(MeetingRecord, meeting_id, with_for_update=True)
            if meeting is None:
                raise MeetingNotFoundError
            meeting.latest_run_id = run.id
            ended = meeting.status != MeetingStatus.ACTIVE.value
        if ended:
            await self._starter.kick(scope, run_id, Stage.INTAKE)
        log.info("Запись встречи принята", run_id=str(run_id), size_bytes=size, ended=ended)
        return UploadState(run_id, "", bytes_received=size, completed=True)

    async def discard(self, principal: Principal, meeting_id: UUID, run_id: UUID) -> None:
        """Drop the upload under way and its parts; a bound recording stays."""
        scope = await self._scope(principal, meeting_id)
        async with self._transactions.begin(scope) as session:
            run = await self._owned_run(session, principal, (meeting_id, run_id), lock=True)
            if bound(run):
                return
            upload = _open(run)
            run.multipart_id = run.audio_key = run.audio_content_type = None
            run.updated_at = self._clock()
        if upload is not None:
            await abort_quietly(self._uploads, upload)
        log.info("Загрузка записи брошена", run_id=str(run_id))

    async def _scope(self, principal: Principal, meeting_id: UUID) -> TenancyScope:
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            return await meeting_scope(
                session, self._ports.get(ACCESS_POLICY), principal.scope(), meeting_id
            )

    async def _owned(
        self, session: AsyncSession, principal: Principal, meeting_id: UUID
    ) -> MeetingRecord:
        """The person's own live meeting, locked; `meeting_not_found` for any other.

        A meeting whose transcript is archived takes no recording: its lines no longer change.
        """
        meeting = await session.scalar(
            select(MeetingRecord)
            .where(
                MeetingRecord.id == meeting_id, MeetingRecord.user_id == principal.user_id,
                MeetingRecord.source == MeetingSource.LIVE.value,
                MeetingRecord.deleted_at.is_(None),
                MeetingRecord.transcript_archive_key.is_(None),
            )
            .with_for_update()
        )  # fmt: skip
        if meeting is None:
            raise MeetingNotFoundError
        return meeting

    async def _run(
        self, principal: Principal, meeting_id: UUID, run_id: UUID
    ) -> tuple[TenancyScope, RunRecord]:
        scope = await self._scope(principal, meeting_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            run = await self._owned_run(session, principal, (meeting_id, run_id), lock=False)
        return scope, run

    async def _owned_run(
        self, session: AsyncSession, principal: Principal, ids: tuple[UUID, UUID], *, lock: bool
    ) -> RunRecord:
        """The person's recording run of the meeting; `upload_not_found` for any other."""
        meeting_id, run_id = ids
        statement = select(RunRecord).where(
            RunRecord.id == run_id, RunRecord.session_id == meeting_id,
            RunRecord.user_id == principal.user_id,
            RunRecord.source == RunSource.RECORDING.value,
        )  # fmt: skip
        run = await session.scalar(statement.with_for_update() if lock else statement)
        if run is None:
            raise AppError("upload_not_found", HTTPStatus.NOT_FOUND)
        return run


def _open(run: RunRecord) -> MultipartUpload | None:
    if run.multipart_id is None or run.audio_key is None:
        return None
    return MultipartUpload(run.audio_key, run.multipart_id)
