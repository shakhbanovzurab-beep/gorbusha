"""A call's video recording (MR-D4, meetings plan §3.5 flow 5).

The owner starts it on a paid plan with storage left, while a call goes on, when the room has
none running and the platform is under its concurrent limit — the checks in the domain's order.
The row is committed `starting` before the egress starts, so an early webhook finds it; the
egress writes the MP4 straight at the owner's File Manager key for the recording's id, and the
marks tell everyone it records. Reports move the row only forward; the first `complete` adopts
the file into File Manager and publishes `meetings.recording.ready`; a failure keeps its code.
The sweep stops a recording at its length limit and settles one whose webhook was lost.
Each recording that ends is counted once by its outcome — `complete` or its failure's code —
for the alerts on failing and lost egress (§3.7, A15c).
"""

from collections.abc import Callable
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.contracts.written_files import WRITTEN_FILES, WrittenFile
from gorbusha.features.identity.contracts import Principal as Person
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording_rules import (
    CONTENT_TYPE,
    FAILURES,
    REFUSAL_STATUS,
    SETTLING,
    STATES,
    RecordingLimits,
    recording_file_name,
)
from gorbusha.features.meetings.application.room_reads import live_call, owned_room
from gorbusha.features.meetings.application.video_server import (
    BucketTarget,
    EgressReport,
    VideoServer,
    VideoUnavailableError,
)
from gorbusha.features.meetings.contracts.events import RecordingReady
from gorbusha.features.meetings.domain.recordings import (
    ACTIVE_STATES,
    RecordingFailure,
    RecordingState,
    StartFacts,
    advanced,
    start_refusal,
)
from gorbusha.features.meetings.domain.wire import RoomMarks, room_metadata
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.meetings_metrics import MeetingsMetrics
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord

log = structlog.stdlib.get_logger(__name__)


class Recordings:
    """Video recordings of the owner's calls."""

    def __init__(
        self,
        transactions: HomeTransactions,
        services: tuple[VideoServer, PortDirectory, EventOutbox, MeetingsMetrics],
        limits: RecordingLimits,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._server, self._ports, self._outbox, self._metrics = services
        self._limits = limits
        self._clock = clock

    async def start(self, person: Person, room_id: UUID) -> RoomRecordingRecord:
        """Start the room's recording, or refuse with the first check it fails."""
        snapshot = await self._ports.get(ENTITLEMENTS).snapshot(person.home, person.user_id)
        left = await self._ports.get(WRITTEN_FILES).bytes_left(person.home, person.user_id)
        running = len(await self._server.egresses())
        async with self._transactions.begin(person.scope(), read_only=True) as session:
            room = await owned_room(session, person.user_id, room_id, account_id=person.account_id)
        scope = TenancyScope(person.home, person.user_id, room.org_id)
        async with self._transactions.begin(scope) as session:
            room = await owned_room(
                session, person.user_id, room_id, account_id=person.account_id, lock=True
            )
            active = await self._active(session, room_id)
            refusal = start_refusal(
                StartFacts(
                    is_owner=True, room_open=room.state == "open",
                    call_live=await live_call(session, room_id) is not None,
                    in_plan=snapshot.paid, storage_left_bytes=1 if left is None else left,
                    room_recording=active is not None, platform_active=running,
                    platform_concurrent=self._limits.concurrent,
                )
            )  # fmt: skip
            if refusal is not None:
                raise AppError(refusal.value, REFUSAL_STATUS[refusal])
            record = RoomRecordingRecord(
                id=new_id(), room_id=room_id, owner_id=person.user_id, org_id=room.org_id,
                state=RecordingState.STARTING.value, started_at=self._clock(),
            )  # fmt: skip
            record.s3_key = self._ports.get(WRITTEN_FILES).key_for(person.user_id, record.id)
            session.add(record)
            lk_room_name, notes_on = room.lk_room_name, room.notes_on
        target = self._target(person.home, record.s3_key)
        try:
            egress_id = await self._server.record(lk_room_name, target)
        except AppError:
            await self._settle(
                scope, record.id, RecordingState.FAILED, RecordingFailure.START_REFUSED
            )
            raise
        async with self._transactions.begin(scope) as session:
            await session.execute(
                update(RoomRecordingRecord)
                .where(RoomRecordingRecord.id == record.id)
                .values(egress_id=egress_id)
            )
        marks = RoomMarks(notes=notes_on, recording=True)
        await self._server.set_metadata(lk_room_name, room_metadata(room_id, person.user_id, marks))
        log.info("Запись звонка начата", room_id=str(room_id), recording_id=str(record.id))
        return record

    async def stop(self, person: Person, room_id: UUID) -> RoomRecordingRecord:
        """Stop the room's recording; one already ending is answered as it is."""
        async with self._transactions.begin(person.scope(), read_only=True) as session:
            room = await owned_room(session, person.user_id, room_id, account_id=person.account_id)
            active = await self._active(session, room_id)
        if active is None:
            raise AppError("recording_not_active", HTTPStatus.CONFLICT)
        if active.egress_id is not None:
            await self._server.stop_egress(active.egress_id)
        scope = TenancyScope(person.home, person.user_id, room.org_id)
        return await self._settle(scope, active.id, RecordingState.ENDING, None)

    async def on_report(self, found: FoundRoom, report: EgressReport) -> None:
        """Move the recording of the egress forward; its first `complete` becomes a file."""
        state = STATES.get(report.status)
        if state is None:
            return
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        async with self._transactions.begin(scope) as session:
            record = await session.scalar(
                select(RoomRecordingRecord)
                .where(RoomRecordingRecord.egress_id == report.egress_id)
                .with_for_update()
            )
            if record is None:
                return
            before = RecordingState(record.state)
            after = advanced(before, state)
            if after is before:
                return
            # Время конца — раньше состояния: проверка базы связывает конец с завершённой записью.
            if after not in ACTIVE_STATES:
                record.ended_at = self._clock()
            failure = None
            if after is RecordingState.FAILED:
                failure = FAILURES.get(report.status, RecordingFailure.EGRESS_FAILED)
                record.error_code = failure.value
            record.state = after.value
            if after is RecordingState.COMPLETE:
                await self._complete(session, found, record, report)
            room = await session.get_one(RoomRecord, record.room_id)
            lk_room_name, notes_on = room.lk_room_name, room.notes_on
        if after not in ACTIVE_STATES:
            self._metrics.recording_ended(failure)
            await self._server.set_metadata(
                lk_room_name,
                room_metadata(found.room_id, found.owner_id, RoomMarks(notes_on, recording=False)),
            )

    async def reconcile(self, home: Home, now: datetime) -> None:
        """Stop recordings at their length limit and settle those whose webhook was lost."""
        try:
            running = {report.egress_id for report in await self._server.egresses()}
        except VideoUnavailableError:
            return
        scope = TenancyScope(home)
        async with self._transactions.begin(scope, read_only=True, sweep=True) as session:
            rows = (
                await session.execute(
                    select(RoomRecordingRecord, RoomRecord.lk_room_name)
                    .join(RoomRecord, RoomRecord.id == RoomRecordingRecord.room_id)
                    .where(RoomRecordingRecord.state.in_([state.value for state in ACTIVE_STATES]))
                )
            ).all()
        for record, _lk_room_name in rows:
            found = FoundRoom(home, record.room_id, record.owner_id, record.org_id)
            owner = TenancyScope(home, record.owner_id, record.org_id)
            settled = now - record.started_at > SETTLING
            if record.egress_id is None:
                if settled:
                    await self._settle(
                        owner, record.id, RecordingState.FAILED, RecordingFailure.START_REFUSED
                    )
            elif record.egress_id not in running and settled:
                report = await self._server.egress(record.egress_id)
                if report is None:
                    await self._settle(
                        owner, record.id, RecordingState.FAILED, RecordingFailure.EGRESS_LOST
                    )
                else:
                    await self.on_report(found, report)
            elif now - record.started_at >= self._limits.length:
                await self._server.stop_egress(record.egress_id)
                log.info("Запись остановлена на пределе длины", recording_id=str(record.id))

    async def _complete(
        self,
        session: AsyncSession,
        found: FoundRoom,
        record: RoomRecordingRecord,
        report: EgressReport,
    ) -> None:
        room = await session.get_one(RoomRecord, record.room_id)
        record.size_bytes = report.size_bytes
        record.duration_seconds = report.duration_seconds
        written = WrittenFile(
            file_id=record.id, user_id=record.owner_id,
            name=recording_file_name(room.title, record.started_at),
            content_type=CONTENT_TYPE, size_bytes=report.size_bytes,
        )  # fmt: skip
        record.file_id = await self._ports.get(WRITTEN_FILES).adopt(session, written)
        await self._outbox.add(
            session,
            RecordingReady(
                recording_id=record.id, room_id=record.room_id, file_id=record.file_id,
                owner_id=found.owner_id, org_id=found.org_id, seconds=report.duration_seconds,
            ),
        )  # fmt: skip

    async def _active(self, session: AsyncSession, room_id: UUID) -> RoomRecordingRecord | None:
        return await session.scalar(
            select(RoomRecordingRecord).where(
                RoomRecordingRecord.room_id == room_id,
                RoomRecordingRecord.state.in_([state.value for state in ACTIVE_STATES]),
            )
        )

    async def _settle(
        self,
        scope: TenancyScope,
        recording_id: UUID,
        state: RecordingState,
        failure: RecordingFailure | None,
    ) -> RoomRecordingRecord:
        async with self._transactions.begin(scope) as session:
            record = await session.get_one(RoomRecordingRecord, recording_id, with_for_update=True)
            before = RecordingState(record.state)
            after = advanced(before, state)
            if after is RecordingState.FAILED and record.error_code is None:
                record.error_code = (failure or RecordingFailure.EGRESS_FAILED).value
                record.ended_at = self._clock()
            record.state = after.value
            ended = after is RecordingState.FAILED and before is not RecordingState.FAILED
            code = record.error_code or RecordingFailure.EGRESS_FAILED.value
        if ended:
            self._metrics.recording_ended(RecordingFailure(code))
        return record

    def _target(self, home: Home, key: str | None) -> BucketTarget:
        bucket = self._limits.buckets[home]
        return BucketTarget(
            endpoint=self._limits.endpoints.get(home) or str(bucket.s3_endpoint_url).rstrip("/"),
            region=bucket.s3_region, bucket=bucket.s3_bucket,
            access_key=bucket.s3_access_key_id,
            secret=bucket.s3_secret_access_key.get_secret_value(),
            key=key or "",
        )  # fmt: skip
