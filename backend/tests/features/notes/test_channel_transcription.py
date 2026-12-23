"""A call's channels transcribed: each speaker's own words, cost and failures."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.errors import StorageUnavailableError
from gorbusha.core.storage.port import ObjectStream
from gorbusha.features.notes.application.import_rows import ImportSource, open_import
from gorbusha.features.notes.domain.recordings import ChannelAudio
from gorbusha.features.notes.domain.runs import RunState, Stage
from gorbusha.features.notes.infrastructure.run_records import RunRecord
from tests.features.notes.recording_bench import RecordingBench
from tests.features.notes.scribe_answers import scribe
from tests.features.notes.test_call_recordings import ogg
from tests.features.notes.test_imports import TRANSCRIPTIONS, raw_of
from tests.harness.connections import fetch_rows
from tests.harness.run_slot import RunSlot


def channel_of(key: str, size: int, *, speaker: int = 0) -> ChannelAudio:
    return ChannelAudio(
        object_key=key, content_type="audio/ogg", size_bytes=size,
        start_ms=0, duration_ms=2_000, speaker=speaker,
    )  # fmt: skip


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
            ImportSource(channels=(channel_of(key, len(body)),), recording_id=recording_id),
            recording_bench.clock.now,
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


async def test_every_channel_has_its_own_cost_row_and_its_own_speaker(
    recording_bench: RecordingBench, tmp_path: Path, run_slot: RunSlot
) -> None:
    owner, recording_id = uuid.uuid4(), uuid.uuid4()
    body = ogg(tmp_path / "channel.ogg")
    keys = [f"transient/meetings/{recording_id}/channels/TR_{n}.ogg" for n in range(3)]
    for key in keys:
        await recording_bench.storage.put(key, body, content_type="audio/ogg")
        recording_bench.ai.openrouter.answer(
            TRANSCRIPTIONS, scribe((0.0, 1.0, 0, "Hello, team."), seconds=2.0)
        )
    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        rows = await open_import(
            session,
            owner,
            ImportSource(
                channels=tuple(channel_of(key, len(body), speaker=n) for n, key in enumerate(keys)),
                recording_id=recording_id,
            ),
            recording_bench.clock.now,
        )
    await recording_bench.engine.kick(TenancyScope(owner), rows.run_id, Stage.INTAKE)
    await recording_bench.drive()

    async with recording_bench.db.transactions.begin(TenancyScope(owner)) as session:
        run = await session.get(RunRecord, rows.run_id)
        assert run is not None
        assert (RunState(run.state), run.error_code) == (RunState.SUCCEEDED, None)
    raw = await raw_of(recording_bench, run)
    costs = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT effect_key FROM provider_costs WHERE feature = 'notes.transcribe'",
    )
    # У дорожек раньше совпадал ключ расхода: из трёх обращений в расходах оставалось одно.
    assert len(costs) == len(keys)
    assert [part["segments"][0]["speaker"] for part in raw["parts"]] == [0, 1, 2]
