"""The rows a capture reads and settles; a state only ever moves forward."""

from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.meetings.application.recording_parts import RecordingParts
from gorbusha.features.meetings.domain.recordings import (
    ACTIVE_STATES,
    RecordingFailure,
    RecordingState,
    advanced,
)
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord

ACTIVE = tuple(state.value for state in ACTIVE_STATES)


async def recent_recording(session: AsyncSession, room_id: UUID) -> RoomRecordingRecord | None:
    """The room's running recording, else the newest finished one: a late channel report
    still finds the recording it belongs to."""
    active_first = case((RoomRecordingRecord.state.in_(ACTIVE), 0), else_=1)
    return await session.scalar(
        select(RoomRecordingRecord)
        .where(
            RoomRecordingRecord.room_id == room_id,
            RoomRecordingRecord.state.in_([*ACTIVE, RecordingState.COMPLETE.value]),
        )
        .order_by(active_first, RoomRecordingRecord.started_at.desc())
        .limit(1)
    )


async def active_recording(session: AsyncSession, room_id: UUID) -> RoomRecordingRecord | None:
    """The room's running recording, if one is going."""
    return await session.scalar(
        select(RoomRecordingRecord).where(
            RoomRecordingRecord.room_id == room_id, RoomRecordingRecord.state.in_(ACTIVE)
        )
    )


async def settle(
    parts: RecordingParts,
    scope: TenancyScope,
    recording_id: UUID,
    state: RecordingState,
    failure: RecordingFailure | None = None,
) -> RoomRecordingRecord:
    """Move the recording forward; a failure keeps its first code and is counted once."""
    async with parts.transactions.begin(scope) as session:
        record = await session.get_one(RoomRecordingRecord, recording_id, with_for_update=True)
        before = RecordingState(record.state)
        after = advanced(before, state)
        if after is RecordingState.FAILED and record.error_code is None:
            record.error_code = (failure or RecordingFailure.EGRESS_FAILED).value
            record.ended_at = parts.clock()
        record.state = after.value
        ended = after is RecordingState.FAILED and before is not RecordingState.FAILED
        code = record.error_code or RecordingFailure.EGRESS_FAILED.value
    if ended:
        parts.metrics.recording_ended(RecordingFailure(code))
    return record


async def keep_voices_only(parts: RecordingParts, scope: TenancyScope, recording_id: UUID) -> None:
    """The video egress did not start: the voices go on recording without it."""
    async with parts.transactions.begin(scope) as session:
        record = await session.get_one(RoomRecordingRecord, recording_id, with_for_update=True)
        record.video = False
        record.egress_id = None
        record.s3_key = None
        record.state = RecordingState.ACTIVE.value
