"""The voices of a recording: every microphone its own channel, with or without the video."""

import uuid
from dataclasses import replace

from sqlalchemy import select, update

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.infrastructure.file_records import StorageFileRecord
from gorbusha.features.identity.contracts import Principal as Person
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.domain.video_server import (
    EgressReport,
    RoomSpec,
    SfuTrack,
    SfuWebhook,
    TrackKind,
    WebhookKind,
)
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from tests.features.meetings.recording_bench import recordings_of
from tests.features.meetings.room_bench import People
from tests.features.meetings.room_kit import add_room, room_row
from tests.features.meetings.sfu_double import NOW, SfuDouble
from tests.harness.database_access import DatabaseAccess


async def test_a_published_microphone_becomes_its_own_channel_and_the_recording_waits_for_it(
    db: DatabaseAccess,
) -> None:
    """Diarization is the channel a voice came on, not a guess over the mixed recording."""
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    room = await add_room(db, room_row(owner))
    async with db.transactions.begin(TenancyScope(owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    recordings = recordings_of(db, sfu, people)
    found = FoundRoom(room.id, owner, None)
    person = Person(owner, 0)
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

    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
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
    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        waiting = await session.get_one(RoomRecordingRecord, record.id)
    assert (waiting.state, waiting.file_id) == ("complete", None)

    await recordings.on_report(
        found, EgressReport(channel_egress, "", "EGRESS_COMPLETE", 1_000, 88)
    )
    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        done = await session.get_one(RoomRecordingRecord, record.id)
        file = await session.get_one(StorageFileRecord, record.id)
    assert (done.file_id, file.folder_id is not None) == (record.id, True)
    assert (done.channels[0]["state"], done.channels[0]["speaker"]) == ("ready", 0)


async def test_notes_start_only_the_voices_and_the_video_joins_when_the_owner_asks(
    db: DatabaseAccess,
) -> None:
    """“Record the meeting” is the person's action: notes record the voices alone."""
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    room = await add_room(db, room_row(owner, notes_on=True))
    async with db.transactions.begin(TenancyScope(owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    sfu.seat(room.lk_room_name, ["u1"])
    sfu.sessions[room.lk_room_name] = [
        replace(
            sfu.sessions[room.lk_room_name][0],
            tracks=(SfuTrack("TR_a1", TrackKind.AUDIO, muted=False, source="MICROPHONE"),),
        )
    ]
    recordings = recordings_of(db, sfu, people)
    person = Person(owner, 0)

    record = await recordings.start(person, room.id, video=False)

    # Никакого композитного egress: только канал микрофона.
    assert len(sfu.targets) == 1
    assert "/channels/TR_a1.ogg" in next(iter(sfu.targets.values())).key
    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    assert (row.video, row.egress_id, row.s3_key, row.state) == (False, None, None, "active")

    # “Record the meeting” добавляет видео к уже идущим голосам, не начиная вторую запись.
    await recordings.start(person, room.id, video=True)
    composite = [key for key, target in sfu.targets.items() if "/channels/" not in target.key]
    assert len(composite) == 1
    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        upgraded = await session.get_one(RoomRecordingRecord, record.id)
        rows = (await session.scalars(select(RoomRecordingRecord))).all()
    assert (upgraded.video, upgraded.egress_id, upgraded.s3_key) == (
        True,
        composite[0],
        f"u/{owner}/f/{record.id}",
    )
    assert [row.id for row in rows if row.state in {"starting", "active", "ending"}] == [record.id]


async def test_a_voices_only_capture_is_published_without_a_file(db: DatabaseAccess) -> None:
    """Notes read the channels; nothing lands in File Manager without a video recording."""
    owner, sfu, people = uuid.uuid4(), SfuDouble(), People()
    room = await add_room(db, room_row(owner, notes_on=True))
    async with db.transactions.begin(TenancyScope(owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    sfu.seat(room.lk_room_name, ["u1"])
    sfu.sessions[room.lk_room_name] = [
        replace(
            sfu.sessions[room.lk_room_name][0],
            tracks=(SfuTrack("TR_a1", TrackKind.AUDIO, muted=False, source="MICROPHONE"),),
        )
    ]
    recordings = recordings_of(db, sfu, people)
    record = await recordings.start(Person(owner, 0), room.id, video=False)
    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        row = await session.get_one(RoomRecordingRecord, record.id)
    channel_egress = row.channels[0]["egress_id"]

    found = FoundRoom(room.id, owner, None)
    await recordings.finish_capture(found)
    await recordings.on_report(found, EgressReport(channel_egress, "", "EGRESS_COMPLETE", 900, 42))

    async with db.transactions.begin(TenancyScope(owner), read_only=True) as session:
        done = await session.get_one(RoomRecordingRecord, record.id)
        files = (await session.scalars(select(StorageFileRecord))).all()
    assert (done.state, done.file_id, done.ready_at is not None) == ("complete", None, True)
    assert files == []
    assert (done.channels[0]["state"], done.channels[0]["speaker"]) == ("ready", 0)
