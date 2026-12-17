"""A finished notes call announces its active recording so Notes opens the meeting at once."""

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import cast

from sqlalchemy import select

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.meetings.application.calls import Calls
from gorbusha.features.meetings.application.handover import CallTask
from gorbusha.features.meetings.application.video_server import SfuWebhook, WebhookKind
from gorbusha.features.meetings.contracts.events import (
    CallEnded,
    CallStarted,
    RecordingEnded,
    RecordingReady,
)
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord
from tests.features.meetings.room_bench import NOW
from tests.features.meetings.room_kit import add_room, room_row
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


@dataclass
class Sent:
    """The handover task the call queued."""

    sent: list[CallTask] = field(default_factory=list)

    async def send(self, task: TaskDeclaration[CallTask], payload: CallTask) -> str:
        del task
        self.sent.append(payload)
        return str(uuid.uuid4())


def finish(room: RoomRecord) -> SfuWebhook:
    return SfuWebhook(
        id=f"EV_{uuid.uuid4().hex[:8]}",
        kind=WebhookKind.ROOM_FINISHED,
        created_at=NOW + timedelta(minutes=5),
        room_name=room.lk_room_name,
        room_sid=f"RM_{uuid.uuid4().hex[:12]}",
        ceiling=4,
        participants=1,
    )


async def call_events(run_slot: RunSlot, room: RoomRecord) -> list[str]:
    rows = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT event_type, payload->>'room_id' AS room_id FROM outbox_messages "
        "WHERE event_type LIKE 'meetings.%' ORDER BY occurred_at, id",
    )
    return [str(row["event_type"]) for row in rows if row["room_id"] == str(room.id)]


async def test_only_a_notes_call_announces_its_recording(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    noted_owner, quiet_owner = uuid.uuid4(), uuid.uuid4()
    noted = await add_room(db, room_row(noted_owner))
    quiet = await add_room(db, room_row(quiet_owner, notes_on=False))

    for room in (noted, quiet):
        outbox = EventOutbox(EventTypes([CallStarted, CallEnded, RecordingEnded, RecordingReady]))
        calls = Calls(db.transactions, (outbox, cast("TaskSender", Sent())), lambda: NOW)
        assert await calls.on_webhook(finish(room))

    records = {}
    for room in (noted, quiet):
        async with db.transactions.begin(TenancyScope(room.owner_id), read_only=True) as session:
            record = await session.scalar(
                select(RoomRecordingRecord).where(RoomRecordingRecord.room_id == room.id)
            )
            assert record is not None
            records[room.id] = record.id
    ended = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT payload->>'recording_id' AS recording_id FROM outbox_messages "
        "WHERE event_type = 'meetings.recording.ended'",
    )

    assert await call_events(run_slot, noted) == [
        "meetings.call.started",
        "meetings.call.ended",
        "meetings.recording.ended",
    ]
    assert await call_events(run_slot, quiet) == ["meetings.call.started", "meetings.call.ended"]
    assert [str(row["recording_id"]) for row in ended] == [str(records[noted.id])]
