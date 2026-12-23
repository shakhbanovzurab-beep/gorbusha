"""One sound file heard by the transcription model in parts (§3.4 flow 5, MT-D10).

The file's audio is cut into parts of at most 90 minutes, ending in a pause where there is
one; each part is heard a minute past its cuts on either side. The parts go to the model at
once, under one gate and each under its own effect key. A part's segments come back on the
meeting's timeline; a part answered without segments is one.
"""

import asyncio
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, Final

from gorbusha.core.ai.calls import CallClass, CallContext, CallOrigin, ModelRoute
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import AudioFile, TranscriptionRequest
from gorbusha.features.notes.application.pipeline import StageWork
from gorbusha.features.notes.domain.recordings import Part, parts_of
from gorbusha.features.notes.domain.runs import effect_key
from gorbusha.features.notes.infrastructure.media_tools import PART_MEDIA_TYPE, MediaTools

type Answer = dict[str, Any]

PARTS_AT_ONCE: Final = 4
# 90 минут записи Scribe отвечает примерно за 75 с; запас — на отправку и очередь провайдера.
CALL_DEADLINE: Final = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class Ask:
    """For whom the model is asked: the stage's work, the consent and the model's route."""

    work: StageWork
    consent: bool
    route: ModelRoute


@dataclass(frozen=True, slots=True)
class Sound:
    """A readable sound file, its length and the directory its parts are cut into."""

    path: Path
    duration_ms: int
    directory: Path


@dataclass(frozen=True, slots=True)
class Voice:
    """Whose sound it is and where it stands: a channel has one known speaker and its own
    start on the timeline; the whole recording leaves the speakers to the model."""

    speaker: int | None = None
    offset_ms: int = 0
    # С какого номера считать части: ключ расхода у каждого обращения к модели свой.
    first_part: int = 0


@dataclass(frozen=True, slots=True)
class _Cut:
    number: int
    part: Part
    heard: Part
    file: Path


class PartListener:
    """Cuts a sound file and asks the model for the timed words of every part."""

    def __init__(self, ai: AiProviders, tools: MediaTools) -> None:
        self._ai = ai
        self._tools = tools

    async def listen(
        self, ask: Ask, sound: Sound, voice: Voice, gate: asyncio.Semaphore
    ) -> list[Answer]:
        """The answer of every part, in order; the first failure once all have ended."""
        parts = parts_of(sound.duration_ms, await self._tools.silences(sound.path))
        cuts = [
            await self._cut(sound, part, index, voice.first_part)
            for index, part in enumerate(parts)
        ]
        asked = await asyncio.gather(
            *(self._answer(ask, cut, voice, gate) for cut in cuts), return_exceptions=True
        )
        answers: list[Answer] = []
        for answer in asked:
            if isinstance(answer, BaseException):
                raise answer
            answers.append(answer)
        return answers

    async def _cut(self, sound: Sound, part: Part, index: int, first: int) -> _Cut:
        heard = part.heard(sound.duration_ms)
        target = sound.directory / f"part-{index}.ogg"
        return _Cut(first + index, part, heard, await self._tools.cut(sound.path, heard, target))

    async def _answer(self, ask: Ask, cut: _Cut, voice: Voice, gate: asyncio.Semaphore) -> Answer:
        work, heard = ask.work, cut.heard
        context = CallContext(
            effect_key=effect_key(work.run_id, work.stage, cut.number), feature="notes.transcribe",
            call_class=CallClass.ESSENTIAL, origin=CallOrigin.BACKGROUND, scope=work.scope,
            cross_border_consent=ask.consent, deadline=CALL_DEADLINE,
        )  # fmt: skip
        data = await asyncio.to_thread(cut.file.read_bytes)
        audio = AudioFile(data, PART_MEDIA_TYPE, heard.duration_ms / 1000)
        request = TranscriptionRequest(audio, timestamps=True, speakers=voice.speaker is None)
        async with gate:
            answer = await self._ai.transcribe(context, ask.route, request)
        start = voice.offset_ms + heard.start_ms
        segments = [
            {
                "start_ms": start + said.start_ms,
                "end_ms": start + said.end_ms,
                "text": said.text,
                "speaker": said.speaker if voice.speaker is None else voice.speaker,
            }
            for said in answer.segments
            if said.text.strip()
        ]
        if not segments and answer.text.strip():
            segments = [
                {
                    "start_ms": start,
                    "end_ms": voice.offset_ms + heard.end_ms,
                    "text": answer.text,
                    "speaker": voice.speaker,
                }
            ]
        return {
            "start_ms": voice.offset_ms + cut.part.start_ms,
            "end_ms": voice.offset_ms + cut.part.end_ms,
            "segments": segments,
        }
