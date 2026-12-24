"""Leo's notes record a call only once its organizer is in it (owner's rule, 2026-12-24)."""

import uuid
from collections.abc import Sequence
from dataclasses import replace

from sqlalchemy import select, update

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.channels.http.webhook import record_events
from gorbusha.features.meetings.domain.video_server import (
    RoomSpec,
    SfuTrack,
    SfuWebhook,
    TrackKind,
    WebhookKind,
)
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.room_records import RoomCallRecord, RoomRecord
from tests.features.meetings.recording_bench import recordings_of
from tests.features.meetings.room_bench import People
from tests.features.meetings.room_kit import add_room, room_row
from tests.features.meetings.sfu_double import NOW, SfuDouble
from tests.harness.database_access import DatabaseAccess

GUEST = "guest-0123456789ab__0a1b2c3d"


class Hall:
    """A room taking notes, its call open in the SFU and nobody recorded yet."""

    def __init__(self, db: DatabaseAccess, room: RoomRecord, sfu: SfuDouble) -> None:
        self.db, self.room, self.sfu = db, room, sfu
        self.owner = f"{room.owner_id}__0a1b2c3d"
        self.recordings = recordings_of(db, sfu, People())

    def seat(self, identities: Sequence[str]) -> None:
        """These sessions are in the room, each with a microphone on."""
        name = self.room.lk_room_name
        self.sfu.seat(name, identities)
        self.sfu.sessions[name] = [
            replace(person, tracks=(SfuTrack(f"TR_{person.identity[:5]}", TrackKind.AUDIO,
                                             muted=False, source="MICROPHONE"),))
            for person in self.sfu.sessions[name]
        ]  # fmt: skip

    async def event(self, kind: WebhookKind, identity: str) -> None:
        """The recording's part of a webhook about this session."""
        webhook = SfuWebhook(
            f"EV_{uuid.uuid4().hex[:8]}", kind, NOW, self.room.lk_room_name, "RM_hall",
            identity=identity, track_sid=f"TR_{identity[:5]}", track_kind=TrackKind.AUDIO,
            track_source="MICROPHONE",
        )  # fmt: skip
        found = FoundRoom(self.room.id, self.room.owner_id, None)
        await record_events(found, webhook, self.recordings)

    async def owner_came(self) -> None:
        """The call as the owner's own webhook leaves it."""
        async with self.db.transactions.begin(TenancyScope(self.room.owner_id)) as session:
            await session.execute(update(RoomCallRecord).values(owner_joined_at=NOW))

    async def voices(self) -> set[str]:
        """Whose microphones are being recorded for the notes."""
        scope = TenancyScope(self.room.owner_id)
        async with self.db.transactions.begin(scope, read_only=True) as session:
            rows = await session.scalars(
                select(RoomRecordingRecord).where(RoomRecordingRecord.state == "active")
            )
            return {str(channel["identity"]) for row in rows for channel in row.channels}


async def hall(db: DatabaseAccess, *, notes_on: bool = True) -> Hall:
    room, sfu = await add_room(db, room_row(uuid.uuid4(), notes_on=notes_on)), SfuDouble()
    async with db.transactions.begin(TenancyScope(room.owner_id)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    return Hall(db, room, sfu)


async def test_waiting_guests_are_not_recorded_until_the_organizer_comes(
    db: DatabaseAccess,
) -> None:
    place = await hall(db)

    place.seat([GUEST])
    await place.event(WebhookKind.PARTICIPANT_JOINED, GUEST)
    await place.event(WebhookKind.TRACK_PUBLISHED, GUEST)
    waiting = (await place.voices(), dict(place.sfu.targets))
    place.seat([GUEST, place.owner])
    await place.owner_came()
    await place.event(WebhookKind.PARTICIPANT_JOINED, place.owner)

    assert waiting == (set(), {})
    assert await place.voices() == {GUEST, place.owner}


async def test_a_lost_webhook_of_the_organizer_does_not_lose_the_notes(db: DatabaseAccess) -> None:
    place = await hall(db)
    place.seat([GUEST, place.owner])

    place.sfu.up = False
    await place.event(WebhookKind.PARTICIPANT_JOINED, GUEST)
    unknown = await place.voices()
    place.sfu.up = True
    await place.event(WebhookKind.TRACK_PUBLISHED, GUEST)

    assert unknown == set()
    assert await place.voices() == {GUEST, place.owner}


async def test_a_room_without_notes_records_nobody(db: DatabaseAccess) -> None:
    place = await hall(db, notes_on=False)
    place.seat([place.owner])
    await place.owner_came()

    await place.event(WebhookKind.PARTICIPANT_JOINED, place.owner)

    assert await place.voices() == set()
