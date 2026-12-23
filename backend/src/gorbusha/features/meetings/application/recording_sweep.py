"""The sweep of captures: a length limit, a lost webhook and channels that never reported."""

from collections.abc import Sequence
from datetime import datetime

import structlog
from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording_parts import Capture, RecordingParts
from gorbusha.features.meetings.application.recording_publishing import publish_when_settled
from gorbusha.features.meetings.application.recording_reports import RecordingReports
from gorbusha.features.meetings.application.recording_rows import ACTIVE, settle
from gorbusha.features.meetings.application.recording_rules import CHANNEL_WAIT, SETTLING
from gorbusha.features.meetings.application.recording_voices import VoiceChannels
from gorbusha.features.meetings.domain.recording_channels import channels_of
from gorbusha.features.meetings.domain.recordings import RecordingFailure, RecordingState
from gorbusha.features.meetings.domain.video_server import VideoUnavailableError
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord

log = structlog.stdlib.get_logger(__name__)


class RecordingSweep:
    """Settles the captures whose end the SFU never told."""

    def __init__(
        self, parts: RecordingParts, voices: VoiceChannels, reports: RecordingReports
    ) -> None:
        self._parts = parts
        self._voices = voices
        self._reports = reports

    async def run(self, now: datetime) -> None:
        """Stop captures at their length limit and settle those whose webhook was lost."""
        try:
            running = {report.egress_id for report in await self._parts.server.egresses()}
        except VideoUnavailableError:
            return
        rows, stale = await self._open(now)
        for record, room_name in rows:
            capture = Capture(_owner(record), record.id, room_name)
            await self._voices.start_all(capture)
            if record.video:
                await self._video(record, running, now)
            else:
                await self._voices_only(record, room_name, now)
        for record in stale:
            await self._close_stale(record)

    async def _open(
        self, now: datetime
    ) -> tuple[Sequence[tuple[RoomRecordingRecord, str]], Sequence[RoomRecordingRecord]]:
        """The captures still going and those whose channel reports never came."""
        ended = [RecordingState.ENDING.value, RecordingState.COMPLETE.value]
        async with self._parts.transactions.begin(
            TenancyScope(), read_only=True, sweep=True
        ) as session:
            rows = await session.execute(
                select(RoomRecordingRecord, RoomRecord.lk_room_name)
                .join(RoomRecord, RoomRecord.id == RoomRecordingRecord.room_id)
                .where(RoomRecordingRecord.state.in_(ACTIVE))
            )
            going = [(record, room_name) for record, room_name in rows]
            stale = await session.scalars(
                select(RoomRecordingRecord).where(
                    RoomRecordingRecord.ready_at.is_(None),
                    RoomRecordingRecord.state.in_(ended),
                    RoomRecordingRecord.started_at <= now - CHANNEL_WAIT,
                )
            )
            return going, stale.all()

    async def _voices_only(
        self, record: RoomRecordingRecord, room_name: str, now: datetime
    ) -> None:
        """A capture without video ends with its room, not with an egress."""
        lasted = now - record.started_at
        too_long = lasted >= self._parts.limits.length
        if too_long or (lasted > SETTLING and not await self._occupied(room_name)):
            await self._voices.stop_all(_owner(record), record.id)
            await settle(self._parts, _owner(record), record.id, RecordingState.ENDING)

    async def _video(self, record: RoomRecordingRecord, running: set[str], now: datetime) -> None:
        """A video recording settles by its egress: a lost one fails, a long one is stopped."""
        lasted = now - record.started_at
        if record.egress_id is None:
            if lasted > SETTLING:
                await self._fail(record, RecordingFailure.START_REFUSED)
        elif record.egress_id not in running and lasted > SETTLING:
            report = await self._parts.server.egress(record.egress_id)
            if report is None:
                await self._fail(record, RecordingFailure.EGRESS_LOST)
            else:
                await self._reports.apply(_room(record), report)
        elif lasted >= self._parts.limits.length:
            await self._parts.server.stop_egress(record.egress_id)
            await self._voices.stop_all(_owner(record), record.id)
            log.info("Запись остановлена на пределе длины", recording_id=str(record.id))

    async def _fail(self, record: RoomRecordingRecord, failure: RecordingFailure) -> None:
        await settle(self._parts, _owner(record), record.id, RecordingState.FAILED, failure)

    async def _close_stale(self, record: RoomRecordingRecord) -> None:
        """A capture whose channels never reported: close it and publish what it has."""
        await self._voices.stop_all(_owner(record), record.id)
        async with self._parts.transactions.begin(_owner(record)) as session:
            locked = await session.get(RoomRecordingRecord, record.id, with_for_update=True)
            if locked is None or locked.ready_at is not None:
                return
            channels = channels_of(locked.channels)
            if any(channel.running for channel in channels):
                return
            locked.channels = [channel.failed().as_json() for channel in channels]
            await publish_when_settled(self._parts, session, _room(record), locked)

    async def _occupied(self, room_name: str) -> bool:
        """Whether anyone is still in the SFU's room; an unreachable SFU counts as occupied."""
        try:
            return bool(await self._parts.server.participants(room_name))
        except VideoUnavailableError:
            return True


def _owner(record: RoomRecordingRecord) -> TenancyScope:
    return TenancyScope(record.owner_id, record.org_id)


def _room(record: RoomRecordingRecord) -> FoundRoom:
    return FoundRoom(record.room_id, record.owner_id, record.org_id)
