"""A call's capture (MR-D4, meetings plan §3.5 flow 5; owner's rule of 2026-11-25).

Two things are recorded. The person's «record the meeting» is the room's composite video, and
it starts only when they ask for it. Leo's notes need the voices alone: on a room that takes
notes, the first participant's arrival starts a capture without the composite, and every
microphone track is recorded as its own channel. The owner's video may join that capture
later. When the capture ends, a video recording is adopted into File Manager and published;
a voices-only capture is published as it is, and Notes reads its channels.
The video row is committed `starting` before its egress starts, so an early webhook finds it;
the egress writes the MP4 straight at the owner's File Manager key for the recording's id, and
the marks tell everyone it records. Reports move the row only forward; the first `complete`
adopts the file into File Manager, and the recording is published once its channels settled;
a failure keeps its code. The sweep stops a capture at its length limit and settles one whose
webhook was lost. Each recording that ends is counted once by its outcome — `complete` or its
failure's code — for the alerts on failing and lost egress (§3.7, A15c).
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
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
    SfuWebhook,
    TrackKind,
    VideoServer,
    VideoUnavailableError,
)
from gorbusha.features.meetings.contracts.events import RecordingReady
from gorbusha.features.meetings.domain.recording_channels import (
    CHANNEL_KEY,
    Channel,
    ChannelState,
    channels_of,
    numbered,
)
from gorbusha.features.meetings.domain.recordings import (
    ACTIVE_STATES,
    RecordingFailure,
    RecordingRefusal,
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
# Сколько ждём последний канал после конца композита, прежде чем закрыть запись без него.
CHANNEL_WAIT: Final = timedelta(minutes=2)
CHANNEL_STATES: Final = {
    "EGRESS_STARTING": ChannelState.STARTING,
    "EGRESS_ACTIVE": ChannelState.ACTIVE,
    "EGRESS_ENDING": ChannelState.ACTIVE,
    "EGRESS_COMPLETE": ChannelState.READY,
    "EGRESS_LIMIT_REACHED": ChannelState.READY,
    "EGRESS_FAILED": ChannelState.FAILED,
    "EGRESS_ABORTED": ChannelState.FAILED,
}


@dataclass(frozen=True, slots=True)
class _StartPlan:
    """What a start prepared under the lock, before the egress and its marks."""

    scope: TenancyScope
    record: RoomRecordingRecord
    room_name: str
    notes_on: bool
    upgraded: bool


class _RecordingBase:
    """The services and clock every recording collaborator shares."""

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


class _RecordingPorts(_RecordingBase):
    """The calls the capture collaborators make across their split."""

    async def start_automatically(self, found: FoundRoom, room_id: UUID) -> None:
        raise NotImplementedError

    async def _capture_tracks(
        self, scope: TenancyScope, recording_id: UUID, room_name: str, home: Home
    ) -> None:
        raise NotImplementedError

    async def _active(self, session: AsyncSession, room_id: UUID) -> RoomRecordingRecord | None:
        raise NotImplementedError

    def _target(self, home: Home, key: str | None) -> BucketTarget:
        raise NotImplementedError

    async def _settle(
        self,
        scope: TenancyScope,
        recording_id: UUID,
        state: RecordingState,
        failure: RecordingFailure | None,
    ) -> RoomRecordingRecord:
        raise NotImplementedError

    async def _downgrade(self, scope: TenancyScope, recording_id: UUID) -> None:
        raise NotImplementedError

    async def _stop_channels(self, scope: TenancyScope, recording_id: UUID) -> None:
        raise NotImplementedError

    async def _recent(self, session: AsyncSession, room_id: UUID) -> RoomRecordingRecord | None:
        raise NotImplementedError

    async def _stop_egresses(self, egresses: list[str]) -> None:
        raise NotImplementedError

    @staticmethod
    async def _room_name(session: AsyncSession, room_id: UUID) -> str:
        raise NotImplementedError


class _RecordingStart(_RecordingPorts):
    """Starting and stopping the owner's capture."""

    async def start(
        self, person: Person, room_id: UUID, *, video: bool = True
    ) -> RoomRecordingRecord:
        """Start the room's capture, or refuse with the first check it fails.

        `video` is the person's own «record the meeting»: the composite MP4. Notes start the
        capture with `video=False` and keep only the voices, the channels of each microphone.
        """
        running = len(await self._server.egresses())
        plan = await self._prepare_start(person, room_id, video=video, running=running)
        if video:
            await self._start_video(plan, person)
        # Метка «идёт запись» — только у видео: голоса для заметок людям не показываются.
        marks = RoomMarks(notes=plan.notes_on, recording=video)
        await self._server.set_metadata(
            plan.room_name, room_metadata(room_id, person.user_id, marks)
        )
        await self._capture_tracks(plan.scope, plan.record.id, plan.room_name, person.home)
        log.info(
            "Запись звонка начата",
            room_id=str(room_id),
            recording_id=str(plan.record.id),
            video=video,
        )
        return plan.record

    async def _prepare_start(
        self, person: Person, room_id: UUID, *, video: bool, running: int
    ) -> _StartPlan:
        """Lock the room, check the refusal order and prepare the row before the egress."""
        async with self._transactions.begin(person.scope(), read_only=True) as session:
            room = await owned_room(session, person.user_id, room_id, account_id=person.account_id)
        scope = TenancyScope(person.home, person.user_id, room.org_id)
        async with self._transactions.begin(scope) as session:
            room = await owned_room(
                session, person.user_id, room_id, account_id=person.account_id, lock=True
            )
            active = await self._active(session, room_id)
            call_live = await live_call(session, room_id) is not None
            upgraded = (
                self._upgrade_if_asked(person, room, active, call_live=call_live) if video else None
            )
            if upgraded is None:
                refusal = start_refusal(
                    StartFacts(
                        is_owner=True, room_open=room.state == "open",
                        call_live=call_live,
                        in_plan=True, storage_left_bytes=1,
                        room_recording=active is not None, platform_active=running,
                        platform_concurrent=self._limits.concurrent,
                    )
                )  # fmt: skip
                if refusal is not None:
                    raise AppError(refusal.value, REFUSAL_STATUS[refusal])
                record = self._new_record(person, room_id, room.org_id, video=video)
                session.add(record)
            else:
                record = upgraded
            return _StartPlan(scope, record, room.lk_room_name, room.notes_on, upgraded is not None)

    def _upgrade_if_asked(
        self,
        person: Person,
        room: RoomRecord,
        active: RoomRecordingRecord | None,
        *,
        call_live: bool,
    ) -> RoomRecordingRecord | None:
        """Add video to a voices-only capture, or None when this is not that case."""
        # Голоса уже пишутся для заметок: «записать встречу» добавляет к ним видео.
        if active is None or active.video or room.state != "open":
            return None
        if not call_live:
            raise AppError(
                RecordingRefusal.NO_LIVE_CALL.value,
                REFUSAL_STATUS[RecordingRefusal.NO_LIVE_CALL],
            )
        active.video = True
        active.state = RecordingState.STARTING.value
        active.s3_key = self._ports.get(WRITTEN_FILES).key_for(person.user_id, active.id)
        return active

    def _new_record(
        self, person: Person, room_id: UUID, org_id: UUID | None, *, video: bool
    ) -> RoomRecordingRecord:
        """The row a new capture starts with, before its egress is asked for."""
        record = RoomRecordingRecord(
            id=new_id(), room_id=room_id, owner_id=person.user_id, org_id=org_id,
            state=(RecordingState.STARTING.value if video else RecordingState.ACTIVE.value),
            started_at=self._clock(), video=video,
        )  # fmt: skip
        if video:
            record.s3_key = self._ports.get(WRITTEN_FILES).key_for(person.user_id, record.id)
        return record

    async def _start_video(self, plan: _StartPlan, person: Person) -> None:
        """Ask the SFU for the composite and record its egress id on the row."""
        target = self._target(person.home, plan.record.s3_key)
        try:
            egress_id = await self._server.record(plan.room_name, target)
        except AppError:
            if plan.upgraded:
                await self._downgrade(plan.scope, plan.record.id)
            else:
                await self._settle(
                    plan.scope,
                    plan.record.id,
                    RecordingState.FAILED,
                    RecordingFailure.START_REFUSED,
                )
            raise
        async with self._transactions.begin(plan.scope) as session:
            await session.execute(
                update(RoomRecordingRecord)
                .where(RoomRecordingRecord.id == plan.record.id)
                .values(egress_id=egress_id)
            )

    async def start_automatically(self, found: FoundRoom, room_id: UUID) -> None:
        """Start recording for a room that takes notes when its call is already live.

        The first participant's webhook runs this: notes are not a manual switch beyond the
        room's own notes flag, and the recording is the source of the transcript. A refusal
        (no paid plan, an active recording, a missing call) is logged and never fails the
        SFU's webhook; the next participant may retry it while the call is live.
        """
        async with self._transactions.begin(
            TenancyScope(found.home, found.owner_id, found.org_id), read_only=True
        ) as session:
            room = await session.get(RoomRecord, room_id)
            if room is None or not room.notes_on:
                return
        owner = Person(
            user_id=found.owner_id,
            home=found.home,
            token_version=0,
            account_id=found.org_id,
        )
        try:
            # Заметкам нужны только голоса: композитное видео — действие человека.
            await self.start(owner, room_id, video=False)
        except AppError as refused:
            log.info("Автозапись не начата", room_id=str(room_id), code=refused.code)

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
        await self._stop_channels(scope, active.id)
        return await self._settle(scope, active.id, RecordingState.ENDING, None)

    async def finish_capture(self, found: FoundRoom) -> None:
        """The room is over: stop every channel still writing and settle the capture."""
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            record = await self._recent(session, found.room_id)
            if record is None:
                return
            recording_id, video = record.id, record.video
        await self._stop_channels(scope, recording_id)
        if not video:
            await self._settle(scope, recording_id, RecordingState.ENDING, None)


class _ChannelCapture(_RecordingPorts):
    """The composite and the per-microphone channels of a running capture."""

    async def on_report(self, found: FoundRoom, report: EgressReport) -> None:
        """Move the recording of the egress forward; its first `complete` becomes a file."""
        state = STATES.get(report.status)
        if state is None:
            return
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        after: RecordingState | None = None
        failure: RecordingFailure | None = None
        async with self._transactions.begin(scope) as session:
            record = await session.scalar(
                select(RoomRecordingRecord)
                .where(RoomRecordingRecord.egress_id == report.egress_id)
                .with_for_update()
            )
            if record is None:
                await self._channel_report(session, found, report)
                return
            before = RecordingState(record.state)
            after = advanced(before, state)
            if after is before:
                return
            if report.started_at is not None and record.egress_started_at is None:
                record.egress_started_at = report.started_at
            # Время конца — раньше состояния: проверка базы связывает конец с завершённой записью.
            if after not in ACTIVE_STATES:
                record.ended_at = self._clock()
            if after is RecordingState.FAILED:
                failure = FAILURES.get(report.status, RecordingFailure.EGRESS_FAILED)
                record.error_code = failure.value
            record.state = after.value
            if after is RecordingState.COMPLETE:
                record.size_bytes = report.size_bytes
                record.duration_seconds = report.duration_seconds
                await self._finalize(session, found, record)
            room = await session.get_one(RoomRecord, record.room_id)
            lk_room_name, notes_on = room.lk_room_name, room.notes_on
            recording_id = record.id
        if after not in ACTIVE_STATES:
            self._metrics.recording_ended(failure)
            await self._server.set_metadata(
                lk_room_name,
                room_metadata(found.room_id, found.owner_id, RoomMarks(notes_on, recording=False)),
            )
            await self._stop_channels(scope, recording_id)

    async def capture_track(self, found: FoundRoom, event: SfuWebhook) -> None:
        """Record a newly published microphone track as its own channel, when a call records.

        The SFU may post the track before the room's capture exists, or while it is still
        being made; then the capture is started here, and its own listing of the room's
        tracks takes this one too.
        """
        if not microphone(event.track_source) or event.track_kind in {
            TrackKind.VIDEO,
            TrackKind.SCREEN,
        }:
            return
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        capture = await self._capture_of(found)
        if capture is None:
            await self.start_automatically(found, found.room_id)
            capture = await self._capture_of(found)
        if capture is None:
            log.warning("Записи для дорожки нет", room_id=str(found.room_id))
            return
        recording_id, room_name = capture
        # Дорожка из вебхука — сразу; список комнаты — чтобы нашлись и потерянные.
        await self._start_channel(
            scope,
            recording_id,
            room_name,
            found.home,
            event.track_sid or "",
            event.identity or "",
            event.participant_name or "",
        )
        await self._capture_tracks(scope, recording_id, room_name, found.home)

    async def release_track(self, found: FoundRoom, track_sid: str) -> None:
        """Stop the channel of an unpublished track; its report settles the file."""
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            record = await self._recent(session, found.room_id)
            if record is None:
                return
            egresses = [
                channel.egress_id
                for channel in channels_of(record.channels)
                if channel.track_sid == track_sid and channel.egress_id is not None
            ]
        await self._stop_egresses(egresses)

    async def release_participant(self, found: FoundRoom, identity: str) -> None:
        """Stop every channel of a session that left; track events normally did already."""
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            record = await self._recent(session, found.room_id)
            if record is None:
                return
            egresses = [
                channel.egress_id
                for channel in channels_of(record.channels)
                if channel.identity == identity and channel.egress_id is not None
            ]
        await self._stop_egresses(egresses)

    async def reconcile(self, home: Home, now: datetime) -> None:
        """Stop captures at their length limit and settle those whose webhook was lost."""
        try:
            running = {report.egress_id for report in await self._server.egresses()}
        except VideoUnavailableError:
            return
        rows, stale = await self._open(home, now)
        for record, lk_room_name in rows:
            await self._capture_tracks(
                TenancyScope(home, record.owner_id, record.org_id),
                record.id,
                lk_room_name,
                home,
            )
            if record.video:
                await self._sweep_video(home, record, lk_room_name, running, now)
            else:
                await self._sweep_voices(home, record, lk_room_name, now)
        for record in stale:
            await self._sweep_stale(home, record)

    async def _open(
        self, home: Home, now: datetime
    ) -> tuple[Sequence[tuple[RoomRecordingRecord, str]], Sequence[RoomRecordingRecord]]:
        """The captures still going and those whose channel reports never came."""
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
            rows = (
                await session.execute(
                    select(RoomRecordingRecord, RoomRecord.lk_room_name)
                    .join(RoomRecord, RoomRecord.id == RoomRecordingRecord.room_id)
                    .where(RoomRecordingRecord.state.in_([state.value for state in ACTIVE_STATES]))
                )
            ).all()
            stale = (
                await session.scalars(
                    select(RoomRecordingRecord).where(
                        RoomRecordingRecord.ready_at.is_(None),
                        RoomRecordingRecord.state.in_(
                            [RecordingState.ENDING.value, RecordingState.COMPLETE.value]
                        ),
                        RoomRecordingRecord.started_at <= now - CHANNEL_WAIT,
                    )
                )
            ).all()
        return rows, stale

    async def _sweep_voices(
        self, home: Home, record: RoomRecordingRecord, lk_room_name: str, now: datetime
    ) -> None:
        """A capture without video ends with its room, not with an egress."""
        owner = TenancyScope(home, record.owner_id, record.org_id)
        too_long = now - record.started_at >= self._limits.length
        emptied = now - record.started_at > SETTLING and not await self._occupied(lk_room_name)
        if too_long or emptied:
            await self._stop_channels(owner, record.id)
            await self._settle(owner, record.id, RecordingState.ENDING, None)

    async def _sweep_video(
        self,
        home: Home,
        record: RoomRecordingRecord,
        lk_room_name: str,
        running: set[str],
        now: datetime,
    ) -> None:
        """A video recording settles by its egress: a lost one fails, a long one is stopped."""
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
            await self._stop_channels(owner, record.id)
            log.info("Запись остановлена на пределе длины", recording_id=str(record.id))

    async def _sweep_stale(self, home: Home, record: RoomRecordingRecord) -> None:
        """A capture whose channels never reported: close it and publish what it has."""
        found = FoundRoom(home, record.room_id, record.owner_id, record.org_id)
        owner = TenancyScope(home, record.owner_id, record.org_id)
        await self._stop_channels(owner, record.id)
        async with self._transactions.begin(owner) as session:
            locked = await session.get(RoomRecordingRecord, record.id, with_for_update=True)
            if locked is None or locked.ready_at is not None:
                return
            if any(channel.running for channel in channels_of(locked.channels)):
                return
            locked.channels = [
                _failed_channel(channel).as_json() for channel in channels_of(locked.channels)
            ]
            await self._finalize(session, found, locked)

    async def _capture_of(self, found: FoundRoom) -> tuple[UUID, str] | None:
        """The room's running capture and its SFU name, waiting out a capture being made."""
        scope = TenancyScope(found.home, found.owner_id, found.org_id)
        for attempt in range(3):
            if attempt:
                await asyncio.sleep(0.15)
            async with self._transactions.begin(scope, read_only=True) as session:
                record = await self._recent(session, found.room_id)
                if record is None or record.state not in {state.value for state in ACTIVE_STATES}:
                    continue
                return record.id, await self._room_name(session, found.room_id)
        return None

    async def _occupied(self, room_name: str) -> bool:
        """Whether anyone is still in the SFU's room; an unreachable SFU counts as occupied."""
        try:
            return bool(await self._server.participants(room_name))
        except VideoUnavailableError:
            return True

    async def _finalize(
        self, session: AsyncSession, found: FoundRoom, record: RoomRecordingRecord
    ) -> None:
        """Adopt the file, if there is one, and publish the recording once its channels settled."""
        if record.ready_at is not None:
            return
        if record.video and record.state != RecordingState.COMPLETE.value:
            return
        channels = channels_of(record.channels)
        if any(channel.running for channel in channels):
            return
        record.channels = [channel.as_json() for channel in numbered(channels)]
        room = await session.get_one(RoomRecord, record.room_id)
        if not record.video and not channels:
            self._fail_empty(record)
            return
        seconds = record.duration_seconds or max(
            (channel.duration_seconds for channel in channels), default=0
        )
        if record.video:
            seconds = await self._adopt_recording(session, record, room, seconds)
        await self._publish(session, found, room, record, seconds)

    def _fail_empty(self, record: RoomRecordingRecord) -> None:
        """A voices-only capture that recorded no channel has nothing to publish."""
        # Голосов не записалось: заметкам нечего расшифровывать, и файла тоже нет.
        record.state = RecordingState.FAILED.value
        record.error_code = RecordingFailure.EGRESS_FAILED.value
        record.ready_at = record.ended_at = self._clock()
        self._metrics.recording_ended(RecordingFailure.EGRESS_FAILED)

    async def _adopt_recording(
        self,
        session: AsyncSession,
        record: RoomRecordingRecord,
        room: RoomRecord,
        seconds: int,
    ) -> int:
        """Adopt the composite MP4 into File Manager and answer its duration."""
        written = WrittenFile(
            file_id=record.id, user_id=record.owner_id,
            name=recording_file_name(room.title, record.started_at),
            content_type=CONTENT_TYPE, size_bytes=record.size_bytes or 0,
            folder_name="Встречи",
        )  # fmt: skip
        record.file_id = await self._ports.get(WRITTEN_FILES).adopt(session, written)
        return record.duration_seconds or seconds

    async def _publish(
        self,
        session: AsyncSession,
        found: FoundRoom,
        room: RoomRecord,
        record: RoomRecordingRecord,
        seconds: int,
    ) -> None:
        """Mark the recording complete and publish it to the other slices."""
        record.state = RecordingState.COMPLETE.value
        record.ready_at = self._clock()
        record.ended_at = record.ended_at or record.ready_at
        await self._outbox.add(
            session,
            RecordingReady(
                recording_id=record.id, room_id=record.room_id, file_id=record.file_id,
                owner_id=found.owner_id, org_id=found.org_id, seconds=seconds,
                notes_on=room.notes_on,
            ),
        )  # fmt: skip
        if not record.video:
            self._metrics.recording_ended(None)

    async def _channel_report(
        self, session: AsyncSession, found: FoundRoom, report: EgressReport
    ) -> None:
        """Move a channel's egress forward; when the recording is complete, maybe publish it."""
        state = CHANNEL_STATES.get(report.status)
        if state is None:
            return
        record = await session.scalar(
            select(RoomRecordingRecord)
            .where(RoomRecordingRecord.channels.contains([{"egress_id": report.egress_id}]))
            .with_for_update()
        )
        if record is None:
            return
        channels = channels_of(record.channels)
        changed = False
        for item in channels:
            if item.egress_id != report.egress_id:
                continue
            changed = True
            if item.state not in {ChannelState.READY, ChannelState.FAILED}:
                moved = Channel(
                    track_sid=item.track_sid,
                    identity=item.identity,
                    name=item.name,
                    key=item.key,
                    state=state,
                    egress_id=item.egress_id,
                    started_at=report.started_at or item.started_at,
                    duration_seconds=max(
                        item.duration_seconds,
                        report.duration_seconds,
                        _elapsed_seconds(item, self._clock()),
                    ),
                    size_bytes=max(item.size_bytes, report.size_bytes),
                )
                channels = [left for left in channels if left.egress_id != report.egress_id]
                channels.append(moved)
            break
        if not changed:
            return
        record.channels = [channel.as_json() for channel in channels]
        await self._finalize(session, found, record)

    async def _capture_tracks(
        self,
        scope: TenancyScope,
        recording_id: UUID,
        room_name: str,
        home: Home,
    ) -> None:
        """Start a channel for every microphone already published in the room."""
        try:
            participants = await self._server.participants(room_name)
        except VideoUnavailableError:
            return
        for participant in participants:
            for track in participant.tracks:
                if track.kind is TrackKind.AUDIO and microphone(track.source):
                    await self._start_channel(
                        scope,
                        recording_id,
                        room_name,
                        home,
                        track.sid,
                        participant.identity,
                        participant.name,
                    )

    async def _start_channel(  # noqa: PLR0913, PLR0917
        self,
        scope: TenancyScope,
        recording_id: UUID,
        room_name: str,
        home: Home,
        track_sid: str,
        identity: str,
        name: str,
    ) -> None:
        """Reserve a track's channel, start its egress and keep its id."""
        key = await self._reserve_channel(scope, recording_id, track_sid, identity, name)
        if key is None:
            return
        try:
            egress_id = await self._server.record_track(
                room_name, track_sid, self._target(home, key)
            )
        except VideoUnavailableError:
            await self._channel_failed(scope, recording_id, track_sid)
            return
        async with self._transactions.begin(scope) as session:
            record = await session.get(RoomRecordingRecord, recording_id, with_for_update=True)
            if record is None:
                return
            channels = channels_of(record.channels)
            record.channels = [
                Channel(
                    track_sid=channel.track_sid,
                    identity=channel.identity,
                    name=channel.name,
                    key=channel.key,
                    state=ChannelState.ACTIVE
                    if channel.state is ChannelState.STARTING
                    else channel.state,
                    egress_id=egress_id if channel.track_sid == track_sid else channel.egress_id,
                    started_at=channel.started_at,
                    duration_seconds=channel.duration_seconds,
                    size_bytes=channel.size_bytes,
                ).as_json()
                for channel in channels
            ]

    async def _reserve_channel(
        self,
        scope: TenancyScope,
        recording_id: UUID,
        track_sid: str,
        identity: str,
        name: str,
    ) -> str | None:
        """The channel's key after adding it to the recording; None when it is already there."""
        async with self._transactions.begin(scope) as session:
            record = await session.get(RoomRecordingRecord, recording_id, with_for_update=True)
            if record is None or record.state not in {state.value for state in ACTIVE_STATES}:
                return None
            channels = channels_of(record.channels)
            if any(channel.track_sid == track_sid for channel in channels):
                return None
            key = CHANNEL_KEY.format(recording_id=recording_id, track_sid=track_sid)
            channel = Channel(
                track_sid=track_sid,
                identity=identity,
                name=name,
                key=key,
                started_at=self._clock(),
            )
            record.channels = [item.as_json() for item in (*channels, channel)]
            return key

    async def _channel_failed(
        self, scope: TenancyScope, recording_id: UUID, track_sid: str
    ) -> None:
        async with self._transactions.begin(scope) as session:
            record = await session.get(RoomRecordingRecord, recording_id, with_for_update=True)
            if record is None:
                return
            record.channels = [
                _failed_channel(channel).as_json()
                if channel.track_sid == track_sid
                else channel.as_json()
                for channel in channels_of(record.channels)
            ]


class _RecordingStore(_RecordingPorts):
    """The rows, egresses and buckets a capture reads and settles."""

    async def _recent(self, session: AsyncSession, room_id: UUID) -> RoomRecordingRecord | None:
        """The room's running recording, else the newest finished one: a late channel report
        still finds the recording it belongs to."""
        running = [state.value for state in ACTIVE_STATES]
        active_first = case((RoomRecordingRecord.state.in_(running), 0), else_=1)
        return await session.scalar(
            select(RoomRecordingRecord)
            .where(
                RoomRecordingRecord.room_id == room_id,
                RoomRecordingRecord.state.in_([*running, RecordingState.COMPLETE.value]),
            )
            .order_by(active_first, RoomRecordingRecord.started_at.desc())
            .limit(1)
        )

    @staticmethod
    async def _room_name(session: AsyncSession, room_id: UUID) -> str:
        room = await session.get_one(RoomRecord, room_id)
        return room.lk_room_name

    async def _stop_channels(self, scope: TenancyScope, recording_id: UUID) -> None:
        """Stop every channel still writing; its report settles the channel."""
        async with self._transactions.begin(scope, read_only=True) as session:
            record = await session.get(RoomRecordingRecord, recording_id)
            if record is None:
                return
            egresses = [
                channel.egress_id
                for channel in channels_of(record.channels)
                if channel.running and channel.egress_id is not None
            ]
        await self._stop_egresses(egresses)

    async def _stop_egresses(self, egresses: list[str]) -> None:
        for egress_id in egresses:
            try:
                await self._server.stop_egress(egress_id)
            except VideoUnavailableError:
                log.warning("Канал записи не остановлен", egress_id=egress_id)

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

    async def _downgrade(self, scope: TenancyScope, recording_id: UUID) -> None:
        """The video egress did not start: the voices go on recording without it."""
        async with self._transactions.begin(scope) as session:
            record = await session.get_one(RoomRecordingRecord, recording_id, with_for_update=True)
            record.video = False
            record.egress_id = None
            record.s3_key = None
            record.state = RecordingState.ACTIVE.value

    def _target(self, home: Home, key: str | None) -> BucketTarget:
        bucket = self._limits.buckets[home]
        return BucketTarget(
            endpoint=self._limits.endpoints.get(home) or str(bucket.s3_endpoint_url).rstrip("/"),
            region=bucket.s3_region, bucket=bucket.s3_bucket,
            access_key=bucket.s3_access_key_id,
            secret=bucket.s3_secret_access_key.get_secret_value(),
            key=key or "",
        )  # fmt: skip


class Recordings(_RecordingStart, _ChannelCapture, _RecordingStore):
    """Video recordings of the owner's calls."""


def microphone(source: str | None) -> bool:
    """Whether a track carries a person's microphone; screen share audio is not a voice."""
    return source in {None, "", "MICROPHONE"}


def _failed_channel(channel: Channel) -> Channel:
    """The channel marked failed, keeping whatever its egress wrote before it stopped."""
    return Channel(
        track_sid=channel.track_sid,
        identity=channel.identity,
        name=channel.name,
        key=channel.key,
        state=ChannelState.FAILED,
        egress_id=channel.egress_id,
        started_at=channel.started_at,
        duration_seconds=channel.duration_seconds,
        size_bytes=channel.size_bytes,
    )


def _elapsed_seconds(channel: Channel, now: datetime) -> int:
    """How long the channel ran, when the SFU's report does not say."""
    if channel.started_at is None:
        return 0
    return max(0, int((now - channel.started_at).total_seconds()))
