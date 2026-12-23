"""The SFU's egress reports: each moves its recording or its channel forward only.

The first `complete` of the composite adopts the file, and the recording is published once
its channels settled; a failure keeps its code. Each recording that ends is counted once by
its outcome — `complete` or its failure's code — for the alerts on failing and lost egress
(§3.7, A15c).
"""

from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording_parts import RecordingParts
from gorbusha.features.meetings.application.recording_publishing import publish_when_settled
from gorbusha.features.meetings.application.recording_rules import CHANNEL_STATES, FAILURES, STATES
from gorbusha.features.meetings.application.recording_voices import VoiceChannels
from gorbusha.features.meetings.domain.recording_channels import TERMINAL, Channel, channels_of
from gorbusha.features.meetings.domain.recordings import (
    ACTIVE_STATES,
    RecordingFailure,
    RecordingState,
    advanced,
)
from gorbusha.features.meetings.domain.video_server import EgressReport
from gorbusha.features.meetings.domain.wire import RoomMarks, room_metadata
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord


@dataclass(frozen=True, slots=True)
class _Moved:
    """A composite recording after its report: where it stands and the room that shows it."""

    recording_id: UUID
    state: RecordingState
    failure: RecordingFailure | None
    room_name: str
    notes_on: bool


class RecordingReports:
    """Applies the egress reports of a capture."""

    def __init__(self, parts: RecordingParts, voices: VoiceChannels) -> None:
        self._parts = parts
        self._voices = voices

    async def apply(self, found: FoundRoom, report: EgressReport) -> None:
        """Move the recording of the egress forward; its first `complete` becomes a file."""
        if report.status not in STATES:
            return
        scope = TenancyScope(found.owner_id, found.org_id)
        async with self._parts.transactions.begin(scope) as session:
            record = await session.scalar(
                select(RoomRecordingRecord)
                .where(RoomRecordingRecord.egress_id == report.egress_id)
                .with_for_update()
            )
            if record is None:
                await self._channel(session, found, report)
                return
            moved = await self._composite(session, found, record, report)
        if moved is None or moved.state in ACTIVE_STATES:
            return
        self._parts.metrics.recording_ended(moved.failure)
        marks = RoomMarks(moved.notes_on, recording=False)
        await self._parts.server.set_metadata(
            moved.room_name, room_metadata(found.room_id, found.owner_id, marks)
        )
        await self._voices.stop_all(scope, moved.recording_id)

    async def _composite(
        self,
        session: AsyncSession,
        found: FoundRoom,
        record: RoomRecordingRecord,
        report: EgressReport,
    ) -> _Moved | None:
        """The composite's row after the report, or None when it changes nothing."""
        before = RecordingState(record.state)
        after = advanced(before, STATES[report.status])
        if after is before:
            return None
        failure = None
        if report.started_at is not None and record.egress_started_at is None:
            record.egress_started_at = report.started_at
        # Время конца — раньше состояния: проверка базы связывает конец с завершённой записью.
        if after not in ACTIVE_STATES:
            record.ended_at = self._parts.clock()
        if after is RecordingState.FAILED:
            failure = FAILURES.get(report.status, RecordingFailure.EGRESS_FAILED)
            record.error_code = failure.value
        record.state = after.value
        if after is RecordingState.COMPLETE:
            record.size_bytes = report.size_bytes
            record.duration_seconds = report.duration_seconds
            await publish_when_settled(self._parts, session, found, record)
        room = await session.get_one(RoomRecord, record.room_id)
        return _Moved(record.id, after, failure, room.lk_room_name, room.notes_on)

    async def _channel(self, session: AsyncSession, found: FoundRoom, report: EgressReport) -> None:
        """Move a channel's egress forward; when the recording is complete, maybe publish it."""
        record = await session.scalar(
            select(RoomRecordingRecord)
            .where(RoomRecordingRecord.channels.contains([{"egress_id": report.egress_id}]))
            .with_for_update()
        )
        if record is None:
            return
        record.channels = [
            (
                self._settled(channel, report) if channel.egress_id == report.egress_id else channel
            ).as_json()
            for channel in channels_of(record.channels)
        ]
        await publish_when_settled(self._parts, session, found, record)

    def _settled(self, channel: Channel, report: EgressReport) -> Channel:
        """The channel with the report's facts; one already ended keeps its own."""
        if channel.state in TERMINAL:
            return channel
        return replace(
            channel,
            state=CHANNEL_STATES[report.status],
            started_at=report.started_at or channel.started_at,
            duration_seconds=max(
                channel.duration_seconds,
                report.duration_seconds,
                channel.elapsed_seconds(self._parts.clock()),
            ),
            size_bytes=max(channel.size_bytes, report.size_bytes),
        )
