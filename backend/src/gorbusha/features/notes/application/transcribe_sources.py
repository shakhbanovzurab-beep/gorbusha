"""What a run's transcript is heard from: the speakers' own channels, or the whole recording.

Each channel is heard alone and its words are placed on the meeting's timeline under its
known speaker. A channel whose media cannot be read is left out; when no channel has
speech, the composite recording is heard instead, its speakers marked by the model.
"""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import structlog

from gorbusha.core.ai.port import AiProviders
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.notes.application.pipeline import StageFailedError
from gorbusha.features.notes.application.scratch import fetched, scratch
from gorbusha.features.notes.application.transcribe_parts import (
    PARTS_AT_ONCE,
    Answer,
    Ask,
    PartListener,
    Sound,
    Voice,
)
from gorbusha.features.notes.domain.recordings import ChannelAudio, readable
from gorbusha.features.notes.infrastructure.media_tools import UNREADABLE, MediaError, MediaTools

# Частей у десятичасовой записи не больше семи: номера дорожек не пересекаются ни между
# собой, ни с частями общей записи, которую слушают, когда дорожки молчат.
CHANNEL_PARTS: Final = 100
log = structlog.stdlib.get_logger(__name__)


class SoundSources:
    """Hears a recording from the storage, by its channels or as a whole."""

    def __init__(self, storage: ObjectStorage, tools: MediaTools, ai: AiProviders) -> None:
        self._storage = storage
        self._tools = tools
        self._listener = PartListener(ai, tools)

    async def recording(self, ask: Ask, key: str, duration_ms: int) -> list[Answer]:
        """The whole recording's parts with their timed segments, in order."""
        try:
            async with scratch() as directory:
                path = await fetched(self._storage, key, directory)
                return await self._listener.listen(
                    ask,
                    Sound(path, duration_ms, directory),
                    Voice(),
                    asyncio.Semaphore(PARTS_AT_ONCE),
                )
        except MediaError as error:
            raise StageFailedError(error.code) from error

    async def channels(self, ask: Ask, channels: Sequence[ChannelAudio]) -> list[Answer]:
        """Each channel with speech as one part; none when every channel is silent.

        Only unreadable media leaves a channel out. Other failures propagate, so a
        transient fault is retried rather than called unreadable media.
        """
        gate = asyncio.Semaphore(PARTS_AT_ONCE)
        async with scratch() as directory:
            heard = await asyncio.gather(
                *(
                    self._channel(ask, channel, number, directory / f"channel-{number}", gate)
                    for number, channel in enumerate(channels)
                ),
                return_exceptions=True,
            )
        parts: list[Answer] = []
        for number, answer in enumerate(heard):
            if isinstance(answer, MediaError):
                log.warning(
                    "Дорожка участника не прочитана",
                    run_id=str(ask.work.run_id),
                    channel=number,
                    code=answer.code,
                )
            elif isinstance(answer, BaseException):
                raise answer
            elif answer["segments"]:
                parts.append(answer)
        return parts

    async def _channel(
        self,
        ask: Ask,
        channel: ChannelAudio,
        number: int,
        place: Path,
        gate: asyncio.Semaphore,
    ) -> Answer:
        """One channel's speech as a single part on the meeting's timeline."""
        await asyncio.to_thread(place.mkdir)
        path = await fetched(self._storage, channel.object_key, place)
        facts = await self._tools.probe(path)
        if not readable(facts) or facts.duration_ms <= 0:
            raise MediaError(UNREADABLE)
        voice = Voice(channel.speaker, channel.start_ms, CHANNEL_PARTS * (number + 1))
        parts = await self._listener.listen(ask, Sound(path, facts.duration_ms, place), voice, gate)
        # Соседние части слышат минуту друг друга: слово остаётся у той, где его середина.
        segments = [
            segment
            for part in parts
            for segment in part["segments"]
            if part["start_ms"] <= (segment["start_ms"] + segment["end_ms"]) // 2 < part["end_ms"]
        ]
        return {
            "start_ms": channel.start_ms,
            "end_ms": channel.start_ms + facts.duration_ms,
            "segments": sorted(segments, key=lambda item: (item["start_ms"], item["end_ms"])),
        }
