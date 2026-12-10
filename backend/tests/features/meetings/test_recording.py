"""A call's video recording (meetings A7, MR-D4, §3.6)."""

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import select, update

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.config.sections import StorageSettings
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.application.written_files import WrittenFilesService
from gorbusha.features.files.contracts.events import FileUploaded
from gorbusha.features.files.contracts.written_files import WRITTEN_FILES
from gorbusha.features.files.infrastructure.file_records import (
    FileFolderRecord,
    StorageFileRecord,
)
from gorbusha.features.identity.contracts import Principal as Person
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording import Recordings
from gorbusha.features.meetings.application.recording_rules import RecordingLimits
from gorbusha.features.meetings.application.video_server import (
    EgressReport,
    RoomSpec,
    SfuTrack,
    SfuWebhook,
    TrackKind,
    WebhookKind,
)
from gorbusha.features.meetings.contracts.events import CallEnded, CallStarted, RecordingReady
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.meetings_metrics import MeetingsMetrics
from tests.features.meetings.room_bench import NOW, People, SfuDouble
from tests.features.meetings.room_kit import add_room, room_row
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_urls,
)
from tests.harness.run_slot import RunSlot


@pytest.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    async with open_database_access(
        slot_urls(run_slot), ProcessShape(ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        yield access


BUCKET = StorageSettings.model_validate(
    {
        "s3_endpoint_url": "http://127.0.0.1:18333",
        "s3_region": "local",
        "s3_bucket": "gorbusha-ru",
        "s3_access_key_id": "local-s3-access",
        "s3_secret_access_key": "local-s3-secret",
    }
)
LIMITS = RecordingLimits(
    concurrent=1,
    length=timedelta(minutes=30),
    buckets={Home.RU: BUCKET},
    endpoints={Home.RU: "http://s3:8333"},
)


def recordings_of(
    homes: DatabaseAccess,
    sfu: SfuDouble,
    people: People,
    limits: RecordingLimits = LIMITS,
    registry: CollectorRegistry | None = None,
) -> Recordings:
    """The recordings over the slot's homes, the SFU double and the plan double."""
    ports = PortDirectory()
    outbox = EventOutbox(EventTypes([CallStarted, CallEnded, RecordingReady, FileUploaded]))
    ports.install(
        [
            ENTITLEMENTS.bind(people),
            WRITTEN_FILES.bind(WrittenFilesService(homes.transactions, ports, outbox)),
        ]
    )
    metrics = MeetingsMetrics(registry or CollectorRegistry())
    return Recordings(homes.transactions, (sfu, ports, outbox, metrics), limits, lambda: NOW)


def ended(registry: CollectorRegistry, outcome: str) -> float | None:
    """How many recordings ended with this outcome, by the process's metric."""
    return registry.get_sample_value("gorbusha_meetings_recordings_total", {"outcome": outcome})


async def live_room(homes: DatabaseAccess, sfu: SfuDouble, owner: uuid.UUID) -> uuid.UUID:
    """An open room of the owner with a live call, held by the SFU."""
    room = await add_room(homes, room_row(owner))
    async with homes.transactions.begin(TenancyScope(Home.RU, owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    return room.id


def code_of(error: pytest.ExceptionInfo[AppError]) -> tuple[int, str]:
    """The status and code of a refusal."""
    return int(error.value.status), error.value.code


async def test_a_paid_owner_records_into_their_file_key_and_the_file_lands_in_file_manager(
    homes: DatabaseAccess,
) -> None:
    owner, sfu, people, registry = uuid.uuid4(), SfuDouble(), People(), CollectorRegistry()
    room_id = await live_room(homes, sfu, owner)
    recordings = recordings_of(homes, sfu, people, registry=registry)
    person = Person(owner, Home.RU, 0)

    record = await recordings.start(person, room_id)
    egress_id, target = next(iter(sfu.targets.items()))
    assert (record.state, target.key) == ("starting", f"u/{owner}/f/{record.id}")
    assert (target.endpoint, target.bucket) == ("http://s3:8333", "gorbusha-ru")
    assert json.loads(next(iter(sfu.metadata.values())))["marks"]["recording"] is True

    with pytest.raises(AppError) as busy:
        await recordings.start(person, room_id)
    assert code_of(busy) == (409, "recording_active")

    found = FoundRoom(Home.RU, room_id, owner, None)
    report = EgressReport(egress_id, "", "EGRESS_COMPLETE", size_bytes=5_000, duration_seconds=90)
    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_ACTIVE"))
    await recordings.on_report(found, report)
    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_ACTIVE"))
    await recordings.on_report(found, report)

    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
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


async def test_only_the_platform_s_concurrency_still_refuses_a_start(
    homes: DatabaseAccess,
) -> None:
    owner, sfu = uuid.uuid4(), SfuDouble()
    room_id = await live_room(homes, sfu, owner)
    sfu.egress_reports["EG_busy"] = EgressReport("EG_busy", "r-other", "EGRESS_ACTIVE")
    recordings = recordings_of(homes, sfu, People(paid=False, file_manager_gb=0))

    with pytest.raises(AppError) as refused:
        await recordings.start(Person(owner, Home.RU, 0), room_id)

    assert code_of(refused) == (503, "recordings_busy")


async def test_a_failed_egress_keeps_its_code(
    homes: DatabaseAccess,
) -> None:
    owner, sfu, people, registry = uuid.uuid4(), SfuDouble(), People(), CollectorRegistry()
    room_id = await live_room(homes, sfu, owner)
    recordings = recordings_of(homes, sfu, people, registry=registry)
    record = await recordings.start(Person(owner, Home.RU, 0), room_id)
    egress_id = next(iter(sfu.targets))
    found = FoundRoom(Home.RU, room_id, owner, None)

    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_ABORTED"))
    await recordings.on_report(found, EgressReport(egress_id, "", "EGRESS_FAILED"))

    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    assert (row.state, row.error_code) == ("failed", "egress_aborted")
    assert (ended(registry, "egress_aborted"), ended(registry, "egress_failed")) == (1, None)


async def test_the_sweep_settles_a_lost_webhook_and_stops_a_recording_at_its_limit(
    homes: DatabaseAccess, workers: DatabaseAccess
) -> None:
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    first_room = await live_room(homes, sfu, owner)
    second_room = await live_room(homes, sfu, owner)
    two = replace(LIMITS, concurrent=2)
    recordings = recordings_of(homes, sfu, people, two)
    person = Person(owner, Home.RU, 0)
    lost = await recordings.start(person, first_room)
    long = await recordings.start(person, second_room)
    lost_egress, long_egress = list(sfu.targets)
    sfu.egress_reports[lost_egress] = EgressReport(
        lost_egress, "", "EGRESS_COMPLETE", size_bytes=10, duration_seconds=5
    )
    async with homes.transactions.begin(TenancyScope(Home.RU, owner)) as session:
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

    await recordings_of(workers, sfu, people, two).reconcile(Home.RU, NOW)

    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        settled = await session.get_one(RoomRecordingRecord, lost.id)
    assert (settled.state, settled.file_id) == ("complete", lost.id)
    assert sfu.egress_reports[long_egress].status == "EGRESS_ENDING"


async def test_a_recording_whose_egress_vanished_fails_as_lost_and_is_counted_once(
    homes: DatabaseAccess, workers: DatabaseAccess
) -> None:
    owner, sfu, people, registry = uuid.uuid4(), SfuDouble(), People(), CollectorRegistry()
    room_id = await live_room(homes, sfu, owner)
    record = await recordings_of(homes, sfu, people).start(Person(owner, Home.RU, 0), room_id)
    sfu.egress_reports.clear()
    async with homes.transactions.begin(TenancyScope(Home.RU, owner)) as session:
        await session.execute(
            update(RoomRecordingRecord)
            .where(RoomRecordingRecord.id == record.id)
            .values(started_at=NOW - timedelta(minutes=3))
        )
    sweep = recordings_of(workers, sfu, people, registry=registry)

    await sweep.reconcile(Home.RU, NOW)
    await sweep.reconcile(Home.RU, NOW)

    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    assert (row.state, row.error_code) == ("failed", "egress_lost")
    assert ended(registry, "egress_lost") == 1


async def test_a_published_microphone_becomes_its_own_channel_and_the_recording_waits_for_it(
    homes: DatabaseAccess,
) -> None:
    """Diarization is the channel a voice came on, not a guess over the mixed recording."""
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    room = await add_room(homes, room_row(owner))
    async with homes.transactions.begin(TenancyScope(Home.RU, owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    recordings = recordings_of(homes, sfu, people)
    found = FoundRoom(Home.RU, room.id, owner, None)
    person = Person(owner, Home.RU, 0)
    record = await recordings.start(person, room.id)
    composite = next(iter(sfu.targets))
    sfu.seat(room.lk_room_name, ["u1"])
    sfu.sessions[room.lk_room_name] = [
        replace(
            sfu.sessions[room.lk_room_name][0],
            tracks=(SfuTrack("TR_a1", TrackKind.AUDIO, muted=False, source="MICROPHONE"),),
        )
    ]

    await recordings.capture_track(
        found,
        SfuWebhook(
            "EV_track",
            WebhookKind.TRACK_PUBLISHED,
            NOW,
            room.lk_room_name,
            "RM_room",
            identity="u1",
            participant_name="Анна",
            track_sid="TR_a1",
            track_kind=TrackKind.AUDIO,
            track_source="MICROPHONE",
        ),
    )

    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    channels = row.channels
    assert len(channels) == 1
    channel = channels[0]
    assert (channel["track_sid"], channel["identity"], channel["state"]) == (
        "TR_a1",
        "u1",
        "active",
    )
    assert channel["key"].endswith("/channels/TR_a1.ogg")
    channel_egress = channel["egress_id"]
    assert channel_egress is not None
    assert channel_egress in sfu.targets

    # The composite ends first: the file is adopted only once the channel's egress has settled.
    await recordings.on_report(found, EgressReport(composite, "", "EGRESS_COMPLETE", 5_000, 90))
    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        waiting = await session.get_one(RoomRecordingRecord, record.id)
    assert (waiting.state, waiting.file_id) == ("complete", None)

    await recordings.on_report(
        found, EgressReport(channel_egress, "", "EGRESS_COMPLETE", 1_000, 88)
    )
    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        done = await session.get_one(RoomRecordingRecord, record.id)
        file = await session.get_one(StorageFileRecord, record.id)
    assert (done.file_id, file.folder_id is not None) == (record.id, True)
    assert (done.channels[0]["state"], done.channels[0]["speaker"]) == ("ready", 0)


async def test_notes_start_only_the_voices_and_the_video_joins_when_the_owner_asks(
    homes: DatabaseAccess,
) -> None:
    """“Record the meeting” is the person's action: notes record the voices alone."""
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    room = await add_room(homes, room_row(owner, notes_on=True))
    async with homes.transactions.begin(TenancyScope(Home.RU, owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    sfu.seat(room.lk_room_name, ["u1"])
    sfu.sessions[room.lk_room_name] = [
        replace(
            sfu.sessions[room.lk_room_name][0],
            tracks=(SfuTrack("TR_a1", TrackKind.AUDIO, muted=False, source="MICROPHONE"),),
        )
    ]
    recordings = recordings_of(homes, sfu, people)
    person = Person(owner, Home.RU, 0)

    record = await recordings.start(person, room.id, video=False)

    # Никакого композитного egress: только канал микрофона.
    assert len(sfu.targets) == 1
    assert "/channels/TR_a1.ogg" in next(iter(sfu.targets.values())).key
    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    assert (row.video, row.egress_id, row.s3_key, row.state) == (False, None, None, "active")

    # “Record the meeting” добавляет видео к уже идущим голосам, не начиная вторую запись.
    await recordings.start(person, room.id, video=True)
    composite = [key for key, target in sfu.targets.items() if "/channels/" not in target.key]
    assert len(composite) == 1
    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        upgraded = await session.get_one(RoomRecordingRecord, record.id)
        rows = (await session.scalars(select(RoomRecordingRecord))).all()
    assert (upgraded.video, upgraded.egress_id, upgraded.s3_key) == (
        True,
        composite[0],
        f"u/{owner}/f/{record.id}",
    )
    assert [row.id for row in rows if row.state in {"starting", "active", "ending"}] == [record.id]


async def test_a_voices_only_capture_is_published_without_a_file(
    homes: DatabaseAccess,
) -> None:
    """Notes read the channels; nothing lands in File Manager without a video recording."""
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    room = await add_room(homes, room_row(owner, notes_on=True))
    async with homes.transactions.begin(TenancyScope(Home.RU, owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    sfu.seat(room.lk_room_name, ["u1"])
    sfu.sessions[room.lk_room_name] = [
        replace(
            sfu.sessions[room.lk_room_name][0],
            tracks=(SfuTrack("TR_a1", TrackKind.AUDIO, muted=False, source="MICROPHONE"),),
        )
    ]
    recordings = recordings_of(homes, sfu, people)
    record = await recordings.start(Person(owner, Home.RU, 0), room.id, video=False)
    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    channel_egress = row.channels[0]["egress_id"]

    found = FoundRoom(Home.RU, room.id, owner, None)
    await recordings.finish_capture(found)
    await recordings.on_report(found, EgressReport(channel_egress, "", "EGRESS_COMPLETE", 900, 42))

    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        done = await session.get_one(RoomRecordingRecord, record.id)
        files = (await session.scalars(select(StorageFileRecord))).all()
    assert (done.state, done.file_id, done.ready_at is not None) == ("complete", None, True)
    assert files == []
    assert (done.channels[0]["state"], done.channels[0]["speaker"]) == ("ready", 0)
