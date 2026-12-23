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

import json
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.calls import ModelRoute
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.notes.application.enhance_stage import EnhanceStage
from gorbusha.features.notes.application.pipeline import StageFailedError, StageWork
from gorbusha.features.notes.application.stage_reads import cross_border, present_meeting
from gorbusha.features.notes.application.transcribe_parts import Answer, Ask
from gorbusha.features.notes.application.transcribe_sources import SoundSources
from gorbusha.features.notes.domain.recordings import channel_audios
from gorbusha.features.notes.infrastructure.media_tools import UNREADABLE, MediaTools
from gorbusha.features.notes.infrastructure.run_records import RunRecord
from gorbusha.features.studio.contracts import (
    MODEL_ROUTES,
    ModelRole,
    ModelRoleUnconfiguredError,
    RoutePerson,
)

TRANSCRIPT_EMPTY: Final = "transcript_empty"
log = structlog.stdlib.get_logger(__name__)


def raw_key(run_id: UUID) -> str:
    """Where a run's raw transcript (O4) is kept, for at most 72 hours."""
    return f"transient/transcript/{run_id}.json"


class TranscribeStage:
    """Turns a run's recording into its raw transcript."""

    def __init__(
        self,
        transactions: Transactions,
        collaborators: tuple[PortDirectory, ObjectStorage, MediaTools],
        model: tuple[AiProviders, ModelRoute | None],
        enhancer: EnhanceStage | None = None,
    ) -> None:
        self._transactions = transactions
        self._ports, self._storage, tools = collaborators
        ai, self._fallback = model
        self._sources = SoundSources(self._storage, tools, ai)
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
        parts, channelized = await self._heard(
            Ask(work, consent, route), run, run.audio_duration_ms
        )
        key = raw_key(work.run_id)
        body = json.dumps({"channelized": channelized, "parts": parts}, ensure_ascii=False).encode()
        await self._storage.put(key, body, content_type="application/json")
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

    async def _heard(self, ask: Ask, run: RunRecord, duration_ms: int) -> tuple[list[Answer], bool]:
        """The transcript's parts and whether they came from the speakers' own channels."""
        channels = channel_audios(run.channels)
        if channels and (parts := await self._sources.channels(ask, channels)):
            return parts, True
        if run.audio_key is None:
            raise StageFailedError(TRANSCRIPT_EMPTY)
        return await self._sources.recording(ask, run.audio_key, duration_ms), False

    async def _route(
        self, session: AsyncSession, work: StageWork, user_id: UUID
    ) -> ModelRoute | None:
        """The operator's transcript role; the environment's model while it has no default."""
        routes = self._ports.all(MODEL_ROUTES)
        if routes:
            plan = await self._ports.get(ENTITLEMENTS).snapshot(user_id)
            try:
                resolved = await routes[0].route(
                    session, RoutePerson(user_id, plan), ModelRole.TRANSCRIPT
                )
                return resolved.route
            except ModelRoleUnconfiguredError:
                log.warning("У роли транскрибации нет модели: беру NOTES_TRANSCRIBE_MODEL")
        return self._fallback
