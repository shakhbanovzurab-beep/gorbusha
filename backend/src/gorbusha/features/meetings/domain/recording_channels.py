"""The audio channels of one recording, as `room_recordings.channels` keeps them.

Every microphone track is recorded on its own. A channel is reserved before its egress
starts, gets its egress id and, when the egress ends, its file's facts. Finalising the
recording numbers the people behind the channels by their first channel and gives every
channel of one person the same speaker number.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Final

AUDIO_CONTENT_TYPE: Final = "audio/ogg"
CHANNEL_KEY: Final = "transient/meetings/{recording_id}/channels/{track_sid}.ogg"


class ChannelState(StrEnum):
    """Where a channel's egress stands."""

    STARTING = "starting"
    ACTIVE = "active"
    READY = "ready"
    FAILED = "failed"


TERMINAL: Final = frozenset({ChannelState.READY, ChannelState.FAILED})
RUNNING: Final = frozenset({ChannelState.STARTING, ChannelState.ACTIVE})


@dataclass(frozen=True, slots=True)
class Channel:
    """One microphone track's recording."""

    track_sid: str
    identity: str
    name: str
    key: str
    state: ChannelState = ChannelState.STARTING
    egress_id: str | None = None
    started_at: datetime | None = None
    duration_seconds: int = 0
    size_bytes: int = 0
    speaker: int | None = None

    @property
    def running(self) -> bool:
        """The egress may still write."""
        return self.state in RUNNING

    @property
    def ready(self) -> bool:
        """The file is written and may be transcribed."""
        return self.state is ChannelState.READY and self.duration_seconds > 0

    def failed(self) -> Channel:
        """The channel marked failed, keeping whatever its egress wrote before it stopped."""
        return replace(self, state=ChannelState.FAILED)

    def elapsed_seconds(self, now: datetime) -> int:
        """How long the channel ran, when the SFU's report does not say."""
        if self.started_at is None:
            return 0
        return max(0, int((now - self.started_at).total_seconds()))

    def as_json(self) -> dict[str, Any]:
        """The channel as JSONB keeps it."""
        return {
            "track_sid": self.track_sid,
            "identity": self.identity,
            "name": self.name,
            "key": self.key,
            "state": self.state.value,
            "egress_id": self.egress_id,
            "started_at": None if self.started_at is None else self.started_at.isoformat(),
            "duration_seconds": self.duration_seconds,
            "size_bytes": self.size_bytes,
            "speaker": self.speaker,
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> Channel:
        """A channel read back from JSONB; malformed entries are not channels."""
        return cls(
            track_sid=str(raw["track_sid"]),
            identity=str(raw["identity"]),
            name=str(raw["name"]),
            key=str(raw["key"]),
            state=ChannelState(str(raw.get("state", ChannelState.STARTING.value))),
            egress_id=None if raw.get("egress_id") is None else str(raw["egress_id"]),
            started_at=(
                None if not raw.get("started_at") else datetime.fromisoformat(raw["started_at"])
            ),
            duration_seconds=int(raw.get("duration_seconds") or 0),
            size_bytes=int(raw.get("size_bytes") or 0),
            speaker=None if raw.get("speaker") is None else int(raw["speaker"]),
        )


def channels_of(raw: object) -> list[Channel]:
    """The channels a stored list holds, skipping entries this version cannot read."""
    if not isinstance(raw, list):
        return []
    result: list[Channel] = []
    for item in raw:
        try:
            result.append(Channel.from_json(item))
        except KeyError, TypeError, ValueError:
            continue
    return result


def numbered(channels: list[Channel]) -> list[Channel]:
    """The channels with one speaker number per identity, in the order they started."""
    order: dict[str, int] = {}
    latest = datetime.max.replace(tzinfo=UTC)
    for channel in sorted(channels, key=lambda item: item.started_at or latest):
        if channel.identity not in order:
            order[channel.identity] = len(order)
    return [replace(channel, speaker=order.get(channel.identity, 0)) for channel in channels]
