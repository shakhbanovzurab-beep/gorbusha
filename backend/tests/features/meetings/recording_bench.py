"""A call's recordings over the slot's database, with the SFU and plan doubles (meetings A7)."""

import uuid
from datetime import timedelta

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import update

from gorbusha.core.config.sections import StorageSettings
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.application.written_files import WrittenFilesService
from gorbusha.features.files.contracts.events import FileUploaded
from gorbusha.features.files.contracts.written_files import WRITTEN_FILES
from gorbusha.features.meetings.application.recording import Recordings
from gorbusha.features.meetings.application.recording_rules import RecordingLimits
from gorbusha.features.meetings.contracts.events import CallEnded, CallStarted, RecordingReady
from gorbusha.features.meetings.domain.video_server import RoomSpec
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.meetings_metrics import MeetingsMetrics
from tests.features.meetings.room_bench import People
from tests.features.meetings.room_kit import add_room, room_row
from tests.features.meetings.sfu_double import NOW, SfuDouble
from tests.harness.database_access import DatabaseAccess

BUCKET = StorageSettings.model_validate(
    {
        "s3_endpoint_url": "http://127.0.0.1:18333",
        "s3_region": "local",
        "s3_bucket": "gorbusha",
        "s3_access_key_id": "local-s3-access",
        "s3_secret_access_key": "local-s3-secret",
    }
)
LIMITS = RecordingLimits(
    concurrent=1,
    length=timedelta(minutes=30),
    buckets=BUCKET,
    endpoint="http://s3:8333",
)


def recordings_of(
    db: DatabaseAccess,
    sfu: SfuDouble,
    people: People,
    limits: RecordingLimits = LIMITS,
    registry: CollectorRegistry | None = None,
) -> Recordings:
    """The recordings over the slot's database, the SFU double and the plan double."""
    ports = PortDirectory()
    outbox = EventOutbox(EventTypes([CallStarted, CallEnded, RecordingReady, FileUploaded]))
    ports.install(
        [
            ENTITLEMENTS.bind(people),
            WRITTEN_FILES.bind(WrittenFilesService(db.transactions, ports, outbox)),
        ]
    )
    metrics = MeetingsMetrics(registry or CollectorRegistry())
    return Recordings(db.transactions, (sfu, ports, outbox, metrics), limits, lambda: NOW)


def ended(registry: CollectorRegistry, outcome: str) -> float | None:
    """How many recordings ended with this outcome, by the process's metric."""
    return registry.get_sample_value("gorbusha_meetings_recordings_total", {"outcome": outcome})


async def live_room(db: DatabaseAccess, sfu: SfuDouble, owner: uuid.UUID) -> uuid.UUID:
    """An open room of the owner with a live call, held by the SFU."""
    room = await add_room(db, room_row(owner))
    async with db.transactions.begin(TenancyScope(owner)) as session:
        await session.execute(update(RoomRecordingRecord).values(state="complete", ended_at=NOW))
    await sfu.create_room(RoomSpec(room.lk_room_name, 4, "{}"))
    return room.id


def code_of(error: pytest.ExceptionInfo[AppError]) -> tuple[int, str]:
    """The status and code of a refusal."""
    return int(error.value.status), error.value.code
