"""The transcribe stage of a recording's run (§3.4 flow 5, MT-D10, ADR 0073).

The recording is fetched to a scratch directory, its pauses found and its audio cut into
parts of at most 90 minutes, ending in a pause where there is one; a shorter recording is
one part. Each part is heard a minute past its cuts on either side. The parts go to the
transcription model through the AI port at once — at most four at a time, each under its
own effect key, `ESSENTIAL` — asking for timed segments with their speakers; a part
answered without segments is one. The segments, moved by where their part was heard from,
are kept with each part's voices as the raw transcript (O4, at most 72 hours) and named on
the run; the align stage joins the voices across the cuts and writes the meeting's lines.
A model that marks no speakers (a fallback) leaves the segments without voices, and the
stage says so in its log. A redelivered stage that finds the raw transcript named asks
nothing again.
"""

import asyncio
import json
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any, Final
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.calls import CallClass, CallContext, CallOrigin, ModelRoute
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import AudioFile, TranscriptionRequest
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.notes.application.enhance_stage import EnhanceStage
from gorbusha.features.notes.application.pipeline import StageFailedError, StageWork
from gorbusha.features.notes.application.scratch import fetched, scratch
from gorbusha.features.notes.application.stage_reads import cross_border, present_meeting
from gorbusha.features.notes.domain.recordings import (
    ChannelAudio,
    Part,
    channel_audios,
    parts_of,
    readable,
)
from gorbusha.features.notes.domain.runs import effect_key
from gorbusha.features.notes.infrastructure.media_tools import (
    PART_MEDIA_TYPE,
    UNREADABLE,
    MediaError,
    MediaTools,
)
from gorbusha.features.notes.infrastructure.run_records import RunRecord
from gorbusha.features.studio.contracts import (
    MODEL_ROUTES,
    ModelRole,
    ModelRoleUnconfiguredError,
    RoutePerson,
)

PARTS_AT_ONCE: Final = 4
# 90 минут записи Scribe отвечает примерно за 75 с; запас — на отправку и очередь провайдера.
CALL_DEADLINE: Final = timedelta(minutes=5)
log = structlog.stdlib.get_logger(__name__)


def raw_key(run_id: UUID) -> str:
    """Where a run's raw transcript (O4) is kept, for at most 72 hours."""
    return f"transient/transcript/{run_id}.json"


class TranscribeStage:
    """Turns a run's recording into its raw transcript."""

    def __init__(
        self,
        transactions: HomeTransactions,
        collaborators: tuple[PortDirectory, Mapping[Home, ObjectStorage], MediaTools],
        model: tuple[AiProviders, ModelRoute | None],
        enhancer: EnhanceStage | None = None,
    ) -> None:
        self._transactions = transactions
        self._ports, self._storage, self._tools = collaborators
        self._ai, self._fallback = model
        self._enhancer = enhancer

    async def run(self, work: StageWork) -> None:
        """Transcribe the recording and keep the raw transcript, once per run."""
        async with self._transactions.begin(work.scope, read_only=True) as session:
            meeting = await present_meeting(session, work.meeting_id)
            run = await session.get(RunRecord, work.run_id)
            consent = await cross_border(session, self._ports, meeting.user_id)
            route = await self._route(session, work, meeting.user_id)
        if run is None or not run.audio_duration_ms:
            raise StageFailedError(UNREADABLE)
        if run.audio_key is None and not run.channels:
            raise StageFailedError(UNREADABLE)
        if run.raw_transcript_key is not None:
            return
        if route is None:
            raise StageFailedError("model_role_unconfigured")
        parts, channelized = await self._parts(
            work, (run.audio_key, run.audio_duration_ms), consent=consent, route=route
        )
        key = raw_key(work.run_id)
        body = json.dumps(
            {"channelized": channelized, "parts": parts}, ensure_ascii=False
        ).encode()
        await self._storage[work.scope.home].put(key, body, content_type="application/json")
        async with self._transactions.begin(work.scope) as session:
            locked = await session.get(RunRecord, work.run_id, with_for_update=True)
            if locked is None:
                raise StageFailedError(UNREADABLE)
            locked.raw_transcript_key = key
        if self._enhancer is not None:
            await self._enhancer.enhance(work, key)
        segments = [s for part in parts for s in part["segments"]]
        voiced = any(s["speaker"] is not None for s in segments)
        log.info(
            "Запись расшифрована", run_id=str(work.run_id), segments=len(segments),
            parts=len(parts), speakers_marked=voiced,
        )  # fmt: skip
        if segments and not voiced:
            log.warning("Запись расшифрована без говорящих", run_id=str(work.run_id))

    async def _parts(
        self,
        work: StageWork,
        recording: tuple[str | None, int],
        *,
        consent: bool,
        route: ModelRoute,
    ) -> tuple[list[dict[str, Any]], bool]:
        """The transcript's parts and whether they came from the voices' own channels."""
        async with self._transactions.begin(work.scope, read_only=True) as session:
            run = await session.get(RunRecord, work.run_id)
        channels = channel_audios(run.channels) if run is not None else []
        if channels:
            parts = await self._transcribed_channels(
                work, channels, consent=consent, route=route
            )
            if parts is not None:
                return parts, True
        key, duration_ms = recording
        if key is None:
            raise StageFailedError(UNREADABLE)
        return await self._transcribed(
            work, (key, duration_ms), consent=consent, route=route
        ), False

    async def _route(
        self, session: AsyncSession, work: StageWork, user_id: UUID
    ) -> ModelRoute | None:
        """The operator's transcript role; the environment's model while it has no default."""
        routes = self._ports.all(MODEL_ROUTES)
        if routes:
            plan = await self._ports.get(ENTITLEMENTS).snapshot(work.scope.home, user_id)
            try:
                resolved = await routes[0].route(
                    session, RoutePerson(work.scope.home, user_id, plan), ModelRole.TRANSCRIPT
                )
                return resolved.route
            except ModelRoleUnconfiguredError:
                log.warning("У роли транскрибации нет модели: беру NOTES_TRANSCRIBE_MODEL")
        return self._fallback

    async def _transcribed(
        self,
        work: StageWork,
        recording: tuple[str, int],
        *,
        consent: bool,
        route: ModelRoute,
    ) -> list[dict[str, Any]]:
        """The recording's parts with their timed segments, in order."""
        key, duration_ms = recording
        try:
            async with scratch() as directory:
                path = await fetched(self._storage, work.scope.home, key, directory)
                cuts = parts_of(duration_ms, await self._tools.silences(path))
                heard = [part.heard(duration_ms) for part in cuts]
                files = [
                    await self._tools.cut(path, span, directory / f"part-{n}.ogg")
                    for n, span in enumerate(heard)
                ]
                gate = asyncio.Semaphore(PARTS_AT_ONCE)
                asked = await asyncio.gather(
                    *(
                        self._part(work, (n, part, span, file), gate, consent=consent, route=route)
                        for n, (part, span, file) in enumerate(zip(cuts, heard, files, strict=True))
                    ),
                    return_exceptions=True,
                )
        except MediaError as error:
            raise StageFailedError(error.code) from error
        answers: list[dict[str, Any]] = []
        for answer in asked:
            if isinstance(answer, BaseException):
                raise answer
            answers.append(answer)
        return answers

    async def _transcribed_channels(
        self,
        work: StageWork,
        channels: list[ChannelAudio],
        *,
        consent: bool,
        route: ModelRoute,
    ) -> list[dict[str, Any]] | None:
        """Each channel heard alone, its segments placed on the meeting's timeline.

        A channel that cannot be read is left out; when no channel has speech, None asks
        the caller to transcribe the composite recording instead.
        """
        gate = asyncio.Semaphore(PARTS_AT_ONCE)
        async with scratch() as directory:
            heard = await asyncio.gather(
                *(
                    self._channel(
                        work, channel, number, directory, gate, consent=consent, route=route
                    )
                    for number, channel in enumerate(channels)
                ),
                return_exceptions=True,
            )
        parts = [part for part in heard if isinstance(part, dict) and part["segments"]]
        return parts or None

    async def _channel(  # noqa: PLR0913
        self,
        work: StageWork,
        channel: ChannelAudio,
        number: int,
        directory: Path,
        gate: asyncio.Semaphore,
        *,
        consent: bool,
        route: ModelRoute,
    ) -> dict[str, Any] | None:
        """One channel's speech as a single part, already moved to the meeting's time."""
        place = directory / f"channel-{number}"
        try:
            place.mkdir()
            path = await fetched(self._storage, work.scope.home, channel.object_key, place)
            facts = await self._tools.probe(path)
            if not readable(facts) or facts.duration_ms <= 0:
                log.warning(
                    "Дорожка участника не читается", run_id=str(work.run_id), channel=number
                )
                return None
            cuts = parts_of(facts.duration_ms, await self._tools.silences(path))
            heard = [part.heard(facts.duration_ms) for part in cuts]
            files = [
                await self._tools.cut(path, span, place / f"part-{index}.ogg")
                for index, span in enumerate(heard)
            ]
            asked = await asyncio.gather(
                *(
                    self._part(
                        work,
                        (index, part, span, file),
                        gate,
                        consent=consent,
                        route=route,
                        speakers=False,
                        speaker=channel.speaker,
                        offset_ms=channel.start_ms,
                    )
                    for index, (part, span, file) in enumerate(zip(cuts, heard, files, strict=True))
                ),
                return_exceptions=True,
            )
        except MediaError as error:
            log.warning(
                "Дорожка участника не прочитана",
                run_id=str(work.run_id),
                channel=number,
                code=error.code,
            )
            return None
        segments: list[dict[str, Any]] = []
        for index, answer in enumerate(asked):
            if isinstance(answer, BaseException):
                log.warning(
                    "Часть дорожки не расшифрована",
                    run_id=str(work.run_id),
                    channel=number,
                    part=index,
                )
                continue
            low = channel.start_ms + (cuts[index].start_ms if index > 0 else 0)
            high = channel.start_ms + (
                cuts[index].end_ms if index < len(cuts) - 1 else facts.duration_ms
            )
            segments.extend(
                segment
                for segment in answer["segments"]
                if low <= (segment["start_ms"] + segment["end_ms"]) // 2 < high
            )
        if not segments:
            return None
        return {
            "start_ms": channel.start_ms,
            "end_ms": channel.start_ms + facts.duration_ms,
            "segments": sorted(segments, key=lambda item: (item["start_ms"], item["end_ms"])),
        }

    async def _part(  # noqa: PLR0913
        self,
        work: StageWork,
        cut: tuple[int, Part, Part, Path],
        gate: asyncio.Semaphore,
        *,
        consent: bool,
        route: ModelRoute,
        speakers: bool = True,
        speaker: int | None = None,
        offset_ms: int = 0,
    ) -> dict[str, Any]:
        number, part, heard, file = cut
        context = CallContext(
            effect_key=effect_key(work.run_id, work.stage, number), feature="notes.transcribe",
            call_class=CallClass.ESSENTIAL, origin=CallOrigin.BACKGROUND, scope=work.scope,
            cross_border_consent=consent, deadline=CALL_DEADLINE,
        )  # fmt: skip
        data = await asyncio.to_thread(file.read_bytes)
        audio = AudioFile(data, PART_MEDIA_TYPE, heard.duration_ms / 1000)
        request = TranscriptionRequest(audio, timestamps=True, speakers=speakers)
        async with gate:
            answer = await self._ai.transcribe(context, route, request)
        segments = [
            {
                "start_ms": offset_ms + heard.start_ms + s.start_ms,
                "end_ms": offset_ms + heard.start_ms + s.end_ms,
                "text": s.text,
                "speaker": speaker if speaker is not None else s.speaker,
            }
            for s in answer.segments
            if s.text.strip()
        ]
        if not segments and answer.text.strip():
            segments = [
                {
                    "start_ms": offset_ms + heard.start_ms,
                    "end_ms": offset_ms + heard.end_ms,
                    "text": answer.text,
                    "speaker": speaker,
                }
            ]
        return {
            "start_ms": offset_ms + part.start_ms,
            "end_ms": offset_ms + part.end_ms,
            "segments": segments,
        }
