"""A finished recording's audio channels, as Notes reads them (ADR 0073, owner's rule).

The SFU records every microphone track on its own, so a speaker is the channel that carried
their voice rather than a guess from the mixed audio. Meetings keeps the channels of a
recording and gives Notes only what it needs to fetch and place them: never a name or an
identity, only the channel's speaker number, its object and where it starts.
"""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class RecordingChannel:
    """One audio channel of a recording: an object and its place on the meeting's timeline."""

    object_key: str
    content_type: str
    size_bytes: int
    start_ms: int
    duration_ms: int
    # The channel's speaker number, one per person; two tracks of one person share it.
    speaker: int


class RecordingChannels(Protocol):
    """The channels of a recording that are ready to be transcribed."""

    async def channels(
        self, session: AsyncSession, recording_id: UUID
    ) -> tuple[RecordingChannel, ...]:
        """The ready channels in the caller's transaction; empty when there are none."""
        ...


RECORDING_CHANNELS: Final = PortKey[RecordingChannels]("meetings.recording_channels")
