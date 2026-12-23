"""A call's meeting card and its run: opened at the room's end, started when its audio is ready.

`RecordingEnded` reserves the owner's meeting at once, so the meeting appears in Notes when
the call ends; its run waits with no audio bound, beyond the recovery sweep. `RecordingReady`
binds the finished channels or the adopted file and sends the first stage after the commit.
Both calls are idempotent: either event can arrive first or again without making a second
meeting or starting a run twice.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

import structlog

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.declaration import (
    MAX_DELIVERIES,
    TRANSIENT_FAILURES,
    RetryPolicy,
    TaskDeclaration,
)
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.files.contracts import FILE_READER
from gorbusha.features.meetings.contracts.recordings import RECORDING_CHANNELS
from gorbusha.features.notes.application.import_rows import (
    ImportRows,
    ImportSource,
    MeetingsNotKeptError,
    RecordingObject,
    complete_call_import,
    reserve_call_import,
)
from gorbusha.features.notes.application.lifecycle import RunStarter
from gorbusha.features.notes.domain.recordings import ChannelAudio
from gorbusha.features.notes.domain.runs import Stage
from gorbusha.features.workspaces.contracts import Viewer

log = structlog.stdlib.get_logger(__name__)
DEADLINE: Final = timedelta(seconds=30)


class CallRecordingTask(ScopedTaskPayload):
    """A call's recording at the room's end (`ready` false) or once its files are ready."""

    recording_id: UUID
    ready: bool
    occurred_at: datetime
    file_id: UUID | None = None
    seconds: int = 0


IMPORT_CALL_RECORDING: Final = TaskDeclaration(
    name="notes.import_call_recording",
    queue=TaskQueue.DEFAULT,
    payload=CallRecordingTask,
    deadline=DEADLINE,
    retry=RetryPolicy(MAX_DELIVERIES, TRANSIENT_FAILURES),
)


class CallRecordings:
    """Reserves a call's meeting when it ends, then starts its run once the audio is ready."""

    def __init__(
        self,
        transactions: Transactions,
        collaborators: tuple[PortDirectory, RunStarter],
    ) -> None:
        self._transactions = transactions
        self._ports, self._starter = collaborators

    async def open(self, task: CallRecordingTask) -> None:
        """Open the meeting card, or bind the finished audio and send intake after commit."""
        if task.user_id is None:
            return
        scope = task.scope()
        if not task.ready:
            await self._reserve(scope, task.user_id, task)
            return
        rows = await self._complete(scope, task.user_id, task)
        if rows is None:
            return
        await self._starter.kick(scope, rows.run_id, Stage.INTAKE)
        log.info(
            "Запись звонка готова к заметкам",
            meeting_id=str(rows.meeting_id),
            run_id=str(rows.run_id),
        )

    async def _reserve(self, scope: TenancyScope, user_id: UUID, task: CallRecordingTask) -> None:
        async with self._transactions.begin(scope) as session:
            try:
                rows = await reserve_call_import(
                    session, user_id, task.recording_id, task.occurred_at, task.seconds
                )
            except MeetingsNotKeptError:
                return
        if rows.created:
            log.info(
                "Встреча звонка открыта",
                meeting_id=str(rows.meeting_id),
                run_id=str(rows.run_id),
            )

    async def _complete(
        self, scope: TenancyScope, user_id: UUID, task: CallRecordingTask
    ) -> ImportRows | None:
        async with self._transactions.begin(scope) as session:
            recording = None
            if task.file_id is not None:
                reader = self._ports.get(FILE_READER)
                facts = await reader.facts(session, Viewer(user_id), [task.file_id])
                fact = facts.get(task.file_id)
                if fact is None or not fact.object_key:
                    return None
                recording = RecordingObject(
                    object_id=task.file_id,
                    object_key=fact.object_key,
                    content_type=fact.content_type,
                    size_bytes=fact.size_bytes,
                    filename=fact.name,
                )
            channels = await self._ports.get(RECORDING_CHANNELS).channels(
                session, task.recording_id
            )
            try:
                return await complete_call_import(
                    session,
                    user_id,
                    ImportSource(
                        recording=recording,
                        channels=tuple(
                            ChannelAudio(
                                object_key=channel.object_key,
                                content_type=channel.content_type,
                                size_bytes=channel.size_bytes,
                                start_ms=channel.start_ms,
                                duration_ms=channel.duration_ms,
                                speaker=channel.speaker,
                            )
                            for channel in channels
                        ),
                        recording_id=task.recording_id,
                        keep_audio=task.file_id is not None,
                    ),
                    task.occurred_at,
                )
            except MeetingsNotKeptError:
                return None
