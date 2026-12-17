"""A call's meeting card at its end, and its channel transcription without swallowing failures."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import StorageUnavailableError
from gorbusha.core.storage.port import ObjectStream
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.meetings.contracts.events import RecordingEnded, RecordingReady
from gorbusha.features.meetings.contracts.recordings import (
    RECORDING_CHANNELS,
    RecordingChannel,
)
from gorbusha.features.notes.application.call_recordings import (
    IMPORT_CALL_RECORDING,
    CallRecordings,
    CallRecordingTask,
)
from gorbusha.features.notes.application.import_rows import open_import, reserve_call_import
from gorbusha.features.notes.application.run_recovery import RunRecovery
from gorbusha.features.notes.channels.subscriptions import subscriptions
from gorbusha.features.notes.domain.recordings import ChannelAudio
from gorbusha.features.notes.domain.runs import RunState, Stage
from gorbusha.features.notes.infrastructure.meeting_records import MeetingRecord
from gorbusha.features.notes.infrastructure.pipeline_metrics import PipelineMetrics
from gorbusha.features.notes.infrastructure.run_records import RunRecord
from tests.features.notes.recording_bench import RecordingBench, ffmpeg
from tests.features.notes.scribe_answers import scribe
from tests.features.notes.test_imports import TRANSCRIPTIONS
from tests.harness.database_access import ProcessShape, open_database_access, slot_url
from tests.harness.run_slot import RunSlot


@dataclass
class Kicks:
    """The stages a run starter was asked to send."""

    calls: list[tuple[TenancyScope, uuid.UUID, Stage]] = field(default_factory=list)

    async def kick(self, scope: TenancyScope, run_id: uuid.UUID, stage: Stage) -> None:
        self.calls.append((scope, run_id, stage))


class Channels:
    """The ready channels of one recording."""

    def __init__(self, channels: tuple[RecordingChannel, ...]) -> None:
        self._channels = channels

    async def channels(
        self, session: AsyncSession, recording_id: uuid.UUID
    ) -> tuple[RecordingChannel, ...]:
        del session, recording_id
        return self._channels


@dataclass
class Sent:
    """The tasks an event subscription queued."""

    sent: list[tuple[str, CallRecordingTask]] = field(default_factory=list)

    async def send(
        self, task: TaskDeclaration[CallRecordingTask], payload: CallRecordingTask
    ) -> str:
        self.sent.append((task.name, payload))
        return str(len(self.sent))


def ogg(path: Path) -> bytes:
    """Two seconds of mono speech-like tone in Ogg Opus, as a channel carries."""
    ffmpeg(
        "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=16000", "-t", "2",
        "-c:a", "libopus", "-b:a", "24k", "-f", "ogg", str(path),
    )  # fmt: skip
    return path.read_bytes()


def channel_of(key: str, size: int) -> ChannelAudio:
    return ChannelAudio(
        object_key=key, content_type="audio/ogg", size_bytes=size,
        start_ms=0, duration_ms=2_000, speaker=0,
    )  # fmt: skip


def ready_channel(key: str, size: int) -> RecordingChannel:
    return RecordingChannel(
        object_key=key, content_type="audio/ogg", size_bytes=size,
        start_ms=0, duration_ms=2_000, speaker=0,
    )  # fmt: skip


async def test_the_card_opens_at_room_end_and_intake_waits_for_the_audio(
    recording_bench: RecordingBench, tmp_path: Path, run_slot: RunSlot
) -> None:
    owner, recording_id = uuid.uuid4(), uuid.uuid4()
    body = ogg(tmp_path / "channel.ogg")
    key = f"transient/meetings/{recording_id}/channels/TR_call.ogg"
    await recording_bench.storage.put(key, body, content_type="audio/ogg")
    ports = PortDirectory()
    ports.install([RECORDING_CHANNELS.bind(Channels((ready_channel(key, len(body)),)))])
    kicks = Kicks()
    calls = CallRecordings(recording_bench.db.transactions, (ports, kicks))
    at = recording_bench.clock.now

    await calls.open(
        CallRecordingTask(
            user_id=owner, recording_id=recording_id, ready=False, occurred_at=at, seconds=120
        )
    )

    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        run = await session.scalar(select(RunRecord).where(RunRecord.user_id == owner))
        assert run is not None
        meeting = await session.get(MeetingRecord, run.session_id)
        assert meeting is not None
        assert (meeting.source, meeting.seconds, meeting.latest_run_id) == (
            "import",
            120,
            run.id,
        )
        assert (run.audio_expires_at, run.channels, run.stage_state["intake"]["status"]) == (
            None,
            [],
            "pending",
        )
    later = at + timedelta(hours=1)
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        recovery = RunRecovery(
            workers.transactions,
            (recording_bench.engine, PipelineMetrics(CollectorRegistry())),
            lambda: later,
        )
        assert await recovery.run() == 0
    assert (kicks.calls, recording_bench.sent.payloads) == ([], [])

    await calls.open(
        CallRecordingTask(
            user_id=owner,
            recording_id=recording_id,
            ready=True,
            occurred_at=at + timedelta(seconds=32),
            seconds=120,
        )
    )

    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        bound = await session.get(RunRecord, run.id)
        assert bound is not None
        assert [channel["object_key"] for channel in bound.channels] == [key]
        assert bound.audio_expires_at is not None
    assert [(expected[1], expected[2]) for expected in kicks.calls] == [(run.id, Stage.INTAKE)]


async def test_a_ready_event_racing_the_reservation_binds_the_one_meeting_and_run(
    recording_bench: RecordingBench, tmp_path: Path
) -> None:
    owner, recording_id = uuid.uuid4(), uuid.uuid4()
    body = ogg(tmp_path / "channel.ogg")
    key = f"transient/meetings/{recording_id}/channels/TR_call.ogg"
    await recording_bench.storage.put(key, body, content_type="audio/ogg")
    ports = PortDirectory()
    ports.install([RECORDING_CHANNELS.bind(Channels((ready_channel(key, len(body)),)))])
    kicks = Kicks()
    calls = CallRecordings(recording_bench.db.transactions, (ports, kicks))
    at = recording_bench.clock.now
    ready = CallRecordingTask(
        user_id=owner, recording_id=recording_id, ready=True,
        occurred_at=at + timedelta(seconds=1), seconds=120,
    )  # fmt: skip

    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        reserved = await reserve_call_import(session, owner, recording_id, at, 120)
        completing = asyncio.create_task(calls.open(ready))
        await asyncio.sleep(0.2)
    await completing

    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        meetings = (await session.scalars(select(MeetingRecord.id))).all()
        runs = (await session.scalars(select(RunRecord))).all()
    assert meetings == [reserved.meeting_id]
    assert [run.id for run in runs] == [reserved.run_id]
    assert runs[0].idempotency_key == f"import:{recording_id}"
    assert [channel["object_key"] for channel in runs[0].channels] == [key]
    assert runs[0].audio_expires_at is not None
    assert [(call[1], call[2]) for call in kicks.calls] == [(reserved.run_id, Stage.INTAKE)]


async def test_a_channel_is_transcribed_and_a_broken_storage_read_is_retried(
    recording_bench: RecordingBench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, recording_id = uuid.uuid4(), uuid.uuid4()
    body = ogg(tmp_path / "channel.ogg")
    key = f"transient/meetings/{recording_id}/channels/TR_call.ogg"
    await recording_bench.storage.put(key, body, content_type="audio/ogg")
    recording_bench.ai.openrouter.answer(
        TRANSCRIPTIONS, scribe((0.0, 1.0, 0, "Hello, team."), seconds=2.0)
    )
    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        rows = await open_import(
            session,
            owner,
            None,
            recording_bench.clock.now,
            recording_id=recording_id,
            channels=(channel_of(key, len(body)),),
        )
    original = recording_bench.storage.open
    remaining = [1]

    @asynccontextmanager
    async def flaky_open(name: str) -> AsyncIterator[ObjectStream]:
        if remaining[0]:
            remaining[0] -= 1
            raise StorageUnavailableError
        async with original(name) as stream:
            yield stream

    monkeypatch.setattr(recording_bench.storage, "open", flaky_open)
    await recording_bench.engine.kick(TenancyScope(owner), rows.run_id, Stage.INTAKE)

    ran = await recording_bench.drive()

    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        run = await session.get(RunRecord, rows.run_id)
        assert run is not None
        assert RunState(run.state) is RunState.SUCCEEDED
    assert ran == [
        Stage.INTAKE, Stage.TRANSCRIBE, Stage.TRANSCRIBE, Stage.ALIGN,
        Stage.FINDINGS, Stage.WRITE_UP,
    ]  # fmt: skip


async def test_both_recording_events_queue_one_idempotent_import_task() -> None:
    sent = Sent()
    subs = subscriptions(cast("TaskSender", sent))
    ended = next(sub for sub in subs if sub.event is RecordingEnded)
    ready = next(sub for sub in subs if sub.event is RecordingReady)
    owner, org, recording_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    at = datetime.now(UTC)
    scope = TenancyScope(owner, org)
    ended_event = RecordingEnded(
        recording_id=recording_id, room_id=uuid.uuid4(), owner_id=owner, org_id=org,
        seconds=60, notes_on=True,
    )  # fmt: skip
    ready_event = RecordingReady(
        recording_id=recording_id, room_id=ended_event.room_id, owner_id=owner, org_id=org,
        seconds=60, notes_on=True,
    )  # fmt: skip
    ended_received = ReceivedEvent(
        event=ended_event, event_id=uuid.uuid4(), version=1, occurred_at=at, scope=scope
    )
    ready_received = ReceivedEvent(
        event=ready_event, event_id=uuid.uuid4(), version=1, occurred_at=at, scope=scope
    )

    await ended.handle(cast("AsyncSession", None), ended_received)
    await ready.handle(cast("AsyncSession", None), ready_received)

    assert [name for name, _ in sent.sent] == [IMPORT_CALL_RECORDING.name] * 2
    assert [(payload.ready, payload.recording_id) for _, payload in sent.sent] == [
        (False, recording_id),
        (True, recording_id),
    ]
