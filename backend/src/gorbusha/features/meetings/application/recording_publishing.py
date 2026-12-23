"""A finished capture published: its file adopted, its channels numbered, the event written.

A video recording is adopted into File Manager and published; a voices-only capture is
published as it is, and Notes reads its channels. Nothing is published while a channel still
writes, and a capture is published once: `ready_at` is its mark.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.files.contracts.written_files import WRITTEN_FILES, WrittenFile
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording_parts import RecordingParts
from gorbusha.features.meetings.application.recording_rules import CONTENT_TYPE, recording_file_name
from gorbusha.features.meetings.contracts.events import RecordingReady
from gorbusha.features.meetings.domain.recording_channels import channels_of, numbered
from gorbusha.features.meetings.domain.recordings import RecordingFailure, RecordingState
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord


async def publish_when_settled(
    parts: RecordingParts, session: AsyncSession, found: FoundRoom, record: RoomRecordingRecord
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
    if not record.video and not channels:
        _fail_empty(parts, record)
        return
    room = await session.get_one(RoomRecord, record.room_id)
    seconds = record.duration_seconds or max(
        (channel.duration_seconds for channel in channels), default=0
    )
    if record.video:
        record.file_id = await _adopted(parts, session, record, room)
    record.state = RecordingState.COMPLETE.value
    record.ready_at = parts.clock()
    record.ended_at = record.ended_at or record.ready_at
    await parts.outbox.add(
        session,
        RecordingReady(
            recording_id=record.id, room_id=record.room_id, file_id=record.file_id,
            owner_id=found.owner_id, org_id=found.org_id, seconds=seconds,
            notes_on=room.notes_on,
        ),
    )  # fmt: skip
    if not record.video:
        parts.metrics.recording_ended(None)


def _fail_empty(parts: RecordingParts, record: RoomRecordingRecord) -> None:
    """A voices-only capture that recorded no channel has nothing to publish."""
    # Голосов не записалось: заметкам нечего расшифровывать, и файла тоже нет.
    record.state = RecordingState.FAILED.value
    record.error_code = RecordingFailure.EGRESS_FAILED.value
    record.ready_at = record.ended_at = parts.clock()
    parts.metrics.recording_ended(RecordingFailure.EGRESS_FAILED)


async def _adopted(
    parts: RecordingParts, session: AsyncSession, record: RoomRecordingRecord, room: RoomRecord
) -> UUID:
    """The composite MP4 as a file of the owner's File Manager."""
    written = WrittenFile(
        file_id=record.id, user_id=record.owner_id,
        name=recording_file_name(room.title, record.started_at),
        content_type=CONTENT_TYPE, size_bytes=record.size_bytes or 0,
        folder_name="Встречи",
    )  # fmt: skip
    return await parts.ports.get(WRITTEN_FILES).adopt(session, written)
