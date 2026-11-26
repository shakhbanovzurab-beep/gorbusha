"""Meetings' answer to Notes: a recording's ready audio channels (`RECORDING_CHANNELS`).

Only channels whose egress wrote a file and which carry a speaker number are answered. The
offset is the channel egress's own start against the composite recording's start, so the
transcript lands on the meeting's timeline; a missing start counts as the recording's.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.meetings.contracts.recordings import RecordingChannel
from gorbusha.features.meetings.domain.recording_channels import AUDIO_CONTENT_TYPE, channels_of
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord


class RecordingChannelReader:
    """`RECORDING_CHANNELS` over `room_recordings`."""

    async def channels(
        self, session: AsyncSession, recording_id: UUID
    ) -> tuple[RecordingChannel, ...]:
        """The ready channels, in speaker order, with their offsets from the recording's start."""
        record = await session.get(RoomRecordingRecord, recording_id)
        if record is None:
            return ()
        origin = record.egress_started_at or record.started_at
        result: list[RecordingChannel] = []
        for channel in channels_of(record.channels):
            if not channel.ready or channel.speaker is None or not channel.started_at:
                continue
            start_ms = max(0, int((channel.started_at - origin).total_seconds() * 1_000))
            result.append(
                RecordingChannel(
                    object_key=channel.key,
                    content_type=AUDIO_CONTENT_TYPE,
                    size_bytes=channel.size_bytes,
                    start_ms=start_ms,
                    duration_ms=max(1, channel.duration_seconds * 1_000),
                    speaker=channel.speaker,
                )
            )
        return tuple(sorted(result, key=lambda item: (item.speaker, item.start_ms)))
