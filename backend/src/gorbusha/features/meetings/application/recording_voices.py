"""The voices of a capture: every microphone track recorded as its own channel (MR-D4).

A channel is reserved on the recording's row before its egress starts, so two webhooks of one
track start it once. A channel whose egress the SFU refused is kept as failed, and stopping an
egress is best effort: its report settles the channel.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from uuid import UUID

import structlog

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording_parts import Capture, RecordingParts
from gorbusha.features.meetings.application.recording_rows import ACTIVE, recent_recording
from gorbusha.features.meetings.domain.recording_channels import (
    CHANNEL_KEY,
    Channel,
    ChannelState,
    channels_of,
)
from gorbusha.features.meetings.domain.video_server import TrackKind, VideoUnavailableError
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class VoiceTrack:
    """A published microphone track and the participant behind it."""

    sid: str
    identity: str
    name: str


def microphone(source: str | None) -> bool:
    """Whether a track carries a person's microphone; screen share audio is not a voice."""
    return source in {None, "", "MICROPHONE"}


class VoiceChannels:
    """Starts and stops the per-microphone channels of a capture."""

    def __init__(self, parts: RecordingParts) -> None:
        self._parts = parts

    async def start_all(self, capture: Capture) -> None:
        """Start a channel for every microphone already published in the room."""
        try:
            participants = await self._parts.server.participants(capture.room_name)
        except VideoUnavailableError:
            return
        for participant in participants:
            for track in participant.tracks:
                if track.kind is TrackKind.AUDIO and microphone(track.source):
                    voice = VoiceTrack(track.sid, participant.identity, participant.name)
                    await self.start(capture, voice)

    async def start(self, capture: Capture, track: VoiceTrack) -> None:
        """Reserve a track's channel, start its egress and keep its id."""
        key = await self._reserve(capture, track)
        if key is None:
            return
        try:
            egress_id = await self._parts.server.record_track(
                capture.room_name, track.sid, self._parts.target(key)
            )
        except VideoUnavailableError:
            await self._change(capture, track, Channel.failed)
            return
        await self._change(
            capture,
            track,
            lambda channel: replace(channel, state=ChannelState.ACTIVE, egress_id=egress_id),
        )

    async def stop_all(self, scope: TenancyScope, recording_id: UUID) -> None:
        """Stop every channel still writing; its report settles the channel."""
        async with self._parts.transactions.begin(scope, read_only=True) as session:
            record = await session.get(RoomRecordingRecord, recording_id)
            channels = [] if record is None else channels_of(record.channels)
        await self._stop(channel for channel in channels if channel.running)

    async def release_track(self, found: FoundRoom, track_sid: str) -> None:
        """Stop the channel of an unpublished track; its report settles the file."""
        channels = await self._recent_channels(found)
        await self._stop(channel for channel in channels if channel.track_sid == track_sid)

    async def release_participant(self, found: FoundRoom, identity: str) -> None:
        """Stop every channel of a session that left; track events normally did already."""
        channels = await self._recent_channels(found)
        await self._stop(channel for channel in channels if channel.identity == identity)

    async def _recent_channels(self, found: FoundRoom) -> list[Channel]:
        scope = TenancyScope(found.owner_id, found.org_id)
        async with self._parts.transactions.begin(scope, read_only=True) as session:
            record = await recent_recording(session, found.room_id)
            return [] if record is None else channels_of(record.channels)

    async def _stop(self, channels: Iterable[Channel]) -> None:
        for channel in channels:
            if channel.egress_id is None:
                continue
            try:
                await self._parts.server.stop_egress(channel.egress_id)
            except VideoUnavailableError:
                log.warning("Канал записи не остановлен", egress_id=channel.egress_id)

    async def _reserve(self, capture: Capture, track: VoiceTrack) -> str | None:
        """The channel's key after adding it to the recording; None when it is already there."""
        async with self._parts.transactions.begin(capture.scope) as session:
            record = await session.get(
                RoomRecordingRecord, capture.recording_id, with_for_update=True
            )
            if record is None or record.state not in ACTIVE:
                return None
            channels = channels_of(record.channels)
            if any(channel.track_sid == track.sid for channel in channels):
                return None
            key = CHANNEL_KEY.format(recording_id=capture.recording_id, track_sid=track.sid)
            channel = Channel(
                track_sid=track.sid,
                identity=track.identity,
                name=track.name,
                key=key,
                started_at=self._parts.clock(),
            )
            record.channels = [item.as_json() for item in (*channels, channel)]
            return key

    async def _change(
        self, capture: Capture, track: VoiceTrack, change: Callable[[Channel], Channel]
    ) -> None:
        """Rewrite the track's channel under the recording's row lock."""
        async with self._parts.transactions.begin(capture.scope) as session:
            record = await session.get(
                RoomRecordingRecord, capture.recording_id, with_for_update=True
            )
            if record is not None:
                record.channels = [
                    (change(channel) if channel.track_sid == track.sid else channel).as_json()
                    for channel in channels_of(record.channels)
                ]
