"""A call's video recording (meetings A7, MR-D4, §3.6)."""

import json
import uuid
from dataclasses import replace
from datetime import timedelta

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import select, update

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.infrastructure.file_records import FileFolderRecord, StorageFileRecord
from gorbusha.features.identity.contracts import Principal as Person
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.domain.video_server import EgressReport
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from tests.features.meetings.recording_bench import LIMITS, code_of, ended, live_room, recordings_of
from tests.features.meetings.room_bench import People
from tests.features.meetings.sfu_double import NOW, SfuDouble
from tests.harness.database_access import DatabaseAccess


async def test_a_paid_owner_records_into_their_file_key_and_the_file_lands_in_file_manager(
    db: DatabaseAccess,
) -> None:
    owner, sfu, people, registry = uuid.uuid4(), SfuDouble(), People(), CollectorRegistry()
    room_id = await live_room(db, sfu, owner)
    recordings = recordings_of(db, sfu, people, registry=registry)
    person = Person(owner, 0)

    record = await recordings.start(person, room_id)
    egress_id, target = next(iter(sfu.targets.items()))
    assert (record.state, target.key) == ("starting", f"u/{owner}/f/{record.id}")
    assert (target.endpoint, target.bucket) == ("http://s3:8333", "gorbusha")
    assert json.loads(next(iter(sfu.metadata.values())))["marks"]["recording"] is True

    with pytest.raises(AppError) as busy:
        await recordings.start(person, room_id)
    assert code_of(busy) == (409, "recording_active")

    found = FoundRoom(room_id, owner, None)
    report = EgressReport(egress_id, "", "EGRESS_COMPLETE", size_bytes=5_000, duration_seconds=90)
    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_ACTIVE"))
    await recordings.on_report(found, report)
    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_ACTIVE"))
    await recordings.on_report(found, report)

    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
        files = (await session.scalars(select(StorageFileRecord))).all()
        folders = (await session.scalars(select(FileFolderRecord))).all()
    assert (row.state, row.size_bytes, row.duration_seconds, row.file_id) == (
        "complete", 5_000, 90, record.id,
    )  # fmt: skip
    assert [(item.id, item.object_key, item.content_type) for item in files] == [
        (record.id, target.key, "video/mp4")
    ]
    # Запись лежит в папке «Встречи», которую файлы заводят сами при первом сохранении.
    assert [(folder.user_id, folder.name) for folder in folders] == [(owner, "Встречи")]
    assert files[0].folder_id == folders[0].id
    assert json.loads(next(iter(sfu.metadata.values())))["marks"]["recording"] is False
    # Повторный отчёт о конце запись не считает дважды.
    assert ended(registry, "complete") == 1


async def test_only_the_platform_s_concurrency_still_refuses_a_start(db: DatabaseAccess) -> None:
    owner, sfu = uuid.uuid4(), SfuDouble()
    room_id = await live_room(db, sfu, owner)
    sfu.egress_reports["EG_busy"] = EgressReport("EG_busy", "r-other", "EGRESS_ACTIVE")
    recordings = recordings_of(db, sfu, People(paid=False, file_manager_gb=0))

    with pytest.raises(AppError) as refused:
        await recordings.start(Person(owner, 0), room_id)

    assert code_of(refused) == (503, "recordings_busy")


async def test_a_failed_egress_keeps_its_code(db: DatabaseAccess) -> None:
    owner, sfu, people, registry = uuid.uuid4(), SfuDouble(), People(), CollectorRegistry()
    room_id = await live_room(db, sfu, owner)
    recordings = recordings_of(db, sfu, people, registry=registry)
    record = await recordings.start(Person(owner, 0), room_id)
    egress_id = next(iter(sfu.targets))
    found = FoundRoom(room_id, owner, None)

    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_ABORTED"))
    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_FAILED"))

    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    assert (row.state, row.error_code) == ("failed", "egress_aborted")
    assert (ended(registry, "egress_aborted"), ended(registry, "egress_failed")) == (1, None)


async def test_the_sweep_settles_a_lost_webhook_and_stops_a_recording_at_its_limit(
    db: DatabaseAccess, workers: DatabaseAccess
) -> None:
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    first_room = await live_room(db, sfu, owner)
    second_room = await live_room(db, sfu, owner)
    two = replace(LIMITS, concurrent=2)
    recordings = recordings_of(db, sfu, people, two)
    person = Person(owner, 0)
    lost = await recordings.start(person, first_room)
    long = await recordings.start(person, second_room)
    lost_egress, long_egress = list(sfu.targets)
    sfu.egress_reports[lost_egress] = EgressReport(
        lost_egress, "", "EGRESS_COMPLETE", size_bytes=10, duration_seconds=5
    )
    async with db.transactions.begin(TenancyScope(owner)) as session:
        await session.execute(
            update(RoomRecordingRecord)
            .where(RoomRecordingRecord.id == lost.id)
            .values(started_at=NOW - timedelta(minutes=3))
        )
        await session.execute(
            update(RoomRecordingRecord)
            .where(RoomRecordingRecord.id == long.id)
            .values(started_at=NOW - timedelta(minutes=31))
        )

    await recordings_of(workers, sfu, people, two).reconcile(NOW)

    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        settled = await session.get_one(RoomRecordingRecord, lost.id)
    assert (settled.state, settled.file_id) == ("complete", lost.id)
    assert sfu.egress_reports[long_egress].status == "EGRESS_ENDING"


async def test_a_recording_whose_egress_vanished_fails_as_lost_and_is_counted_once(
    db: DatabaseAccess, workers: DatabaseAccess
) -> None:
    owner, sfu, people, registry = uuid.uuid4(), SfuDouble(), People(), CollectorRegistry()
    room_id = await live_room(db, sfu, owner)
    record = await recordings_of(db, sfu, people).start(Person(owner, 0), room_id)
    sfu.egress_reports.clear()
    async with db.transactions.begin(TenancyScope(owner)) as session:
        await session.execute(
            update(RoomRecordingRecord)
            .where(RoomRecordingRecord.id == record.id)
            .values(started_at=NOW - timedelta(minutes=3))
        )
    sweep = recordings_of(workers, sfu, people, registry=registry)

    await sweep.reconcile(NOW)
    await sweep.reconcile(NOW)

    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    assert (row.state, row.error_code) == ("failed", "egress_lost")
    assert ended(registry, "egress_lost") == 1
