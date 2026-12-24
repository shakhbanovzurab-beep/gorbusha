"""A meeting goes on only while its organizer is in the call (meetings plan §3.5)."""

import uuid
from datetime import timedelta

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.meetings.application.room_reads import live_call
from gorbusha.features.meetings.domain.video_server import RoomSpec, SfuWebhook, WebhookKind
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord
from tests.features.meetings.room_bench import RoomsBench
from tests.features.meetings.room_kit import add_room, room_row
from tests.features.meetings.sfu_double import NOW
from tests.features.meetings.test_calls_and_sweep import SentTasks, calls_of

GUEST = "guest-0123456789ab__0a1b2c3d"
SID = "RM_presence0001"


async def joined(bench: RoomsBench, room: RoomRecord, identity: str | None, minute: int) -> None:
    """The SFU's webhook: the room opened, or this session joined, at a minute past noon."""
    kind = WebhookKind.ROOM_STARTED if identity is None else WebhookKind.PARTICIPANT_JOINED
    webhook = SfuWebhook(
        id=f"EV_{uuid.uuid4().hex[:8]}", kind=kind, created_at=NOW + timedelta(minutes=minute),
        room_name=room.lk_room_name, room_sid=SID, identity=identity,
    )  # fmt: skip
    assert await calls_of(bench.db, SentTasks()).on_webhook(webhook)


async def shown(bench: RoomsBench, person: uuid.UUID) -> list[tuple[str, int | None]]:
    """The person's meetings going on: when each began and how many are in it."""
    answer = await bench.http.get("/v1/meetings/rooms?state=live", headers=bench.bearer(person))
    assert answer.status_code == 200, answer.text
    calls = [item["call"] for item in answer.json()["items"]]
    return [(call["started_at"], call["participants"]) for call in calls]


async def test_a_meeting_goes_on_only_while_its_organizer_is_in_it(
    rooms_bench: RoomsBench,
) -> None:
    owner, sfu = uuid.uuid4(), rooms_bench.sfu
    room = await add_room(rooms_bench.db, room_row(owner), with_kept=False)
    phone, laptop = f"{owner}__0a1b2c3d", f"{owner}__0a1b2c3e"
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))

    await joined(rooms_bench, room, None, 0)
    lobby = await shown(rooms_bench, owner)
    await joined(rooms_bench, room, GUEST, 3)
    sfu.seat(room.lk_room_name, [GUEST])
    waiting = await shown(rooms_bench, owner)
    sfu.up = False
    unknown_waiting = await shown(rooms_bench, owner)
    sfu.up = True
    await joined(rooms_bench, room, laptop, 9)
    await joined(rooms_bench, room, phone, 5)
    sfu.seat(room.lk_room_name, [GUEST, laptop, "EG_recorder"])
    going_on = await shown(rooms_bench, owner)
    sfu.up = False
    unknown = await shown(rooms_bench, owner)
    sfu.up = True
    sfu.seat(room.lk_room_name, [GUEST])
    left = await shown(rooms_bench, owner)

    assert (lobby, waiting, unknown_waiting) == ([], [], [])
    # Стенд SFU сажает всех в полдень: начало — самый ранний известный вход владельца.
    assert going_on == [("2026-10-27T12:00:00Z", 2)]
    assert unknown == [("2026-10-27T12:05:00Z", None)]
    assert left == []


async def test_a_call_keeps_the_organizers_first_join_and_nobody_elses(
    rooms_bench: RoomsBench,
) -> None:
    owner = uuid.uuid4()
    room = await add_room(rooms_bench.db, room_row(owner), with_kept=False)

    async def since() -> object:
        scope = TenancyScope(owner)
        async with rooms_bench.db.transactions.begin(scope, read_only=True) as session:
            call = await live_call(session, room.id)
        assert call is not None
        return call.owner_joined_at

    await joined(rooms_bench, room, f"{uuid.uuid4()}__0a1b2c3d", 1)
    await joined(rooms_bench, room, GUEST, 2)
    nobody = await since()
    await joined(rooms_bench, room, f"{owner}__0a1b2c3d", 9)
    await joined(rooms_bench, room, f"{owner}__0a1b2c3e", 5)
    await joined(rooms_bench, room, f"{owner}__0a1b2c3d", 20)

    assert nobody is None
    assert await since() == NOW + timedelta(minutes=5)
