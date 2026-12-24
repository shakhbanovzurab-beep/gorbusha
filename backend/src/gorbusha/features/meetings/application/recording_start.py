"""Starting and stopping a capture: the row first, then the egress, then the marks (MR-D4).

The row is committed `starting` before its egress starts, so an early webhook finds it; the
egress writes the MP4 straight at the owner's File Manager key for the recording's id, and
the marks tell everyone it records. Notes keep only the voices: a capture without video, to
which the owner's «record the meeting» may add the composite later.
"""

from dataclasses import dataclass
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import update

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.contracts.written_files import WRITTEN_FILES
from gorbusha.features.identity.contracts import Principal as Person
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.presence import owner_in_room
from gorbusha.features.meetings.application.recording_parts import Capture, RecordingParts
from gorbusha.features.meetings.application.recording_rows import (
    active_recording,
    keep_voices_only,
    recent_recording,
    settle,
)
from gorbusha.features.meetings.application.recording_rules import REFUSAL_STATUS
from gorbusha.features.meetings.application.recording_voices import VoiceChannels
from gorbusha.features.meetings.application.room_reads import live_call, owned_room
from gorbusha.features.meetings.domain.recordings import (
    RecordingFailure,
    RecordingRefusal,
    RecordingState,
    StartFacts,
    start_refusal,
)
from gorbusha.features.meetings.domain.wire import RoomMarks, room_metadata
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class _StartPlan:
    """What a start prepared under the lock, before the egress and its marks."""

    scope: TenancyScope
    record: RoomRecordingRecord
    room_name: str
    notes_on: bool
    upgraded: bool


class CaptureControl:
    """Starts and stops a room's capture, for its owner and for the room's notes."""

    def __init__(self, parts: RecordingParts, voices: VoiceChannels) -> None:
        self._parts = parts
        self._voices = voices

    async def start(self, person: Person, room_id: UUID, *, video: bool) -> RoomRecordingRecord:
        """Start the room's capture, or refuse with the first check it fails."""
        running = len(await self._parts.server.egresses())
        plan = await self._prepare(person, room_id, video=video, running=running)
        if video:
            await self._start_video(plan)
        # Метка «идёт запись» — только у видео: голоса для заметок людям не показываются.
        marks = RoomMarks(notes=plan.notes_on, recording=video)
        await self._parts.server.set_metadata(
            plan.room_name, room_metadata(room_id, person.user_id, marks)
        )
        await self._voices.start_all(Capture(plan.scope, plan.record.id, plan.room_name))
        log.info(
            "Запись звонка начата",
            room_id=str(room_id),
            recording_id=str(plan.record.id),
            video=video,
        )
        return plan.record

    async def start_for_notes(self, found: FoundRoom) -> bool:
        """Record a room that takes notes once its owner is in the call; False while waiting.

        Guests waiting for the organizer are not a meeting, so nothing of theirs is recorded.
        Every participant's webhook runs this: notes are not a manual switch beyond the
        room's own notes flag, and the recording is the source of the transcript. A refusal
        (an active recording, a missing call) is logged and never fails the SFU's webhook;
        the next participant may retry it while the call is live.
        """
        async with self._parts.transactions.begin(
            TenancyScope(found.owner_id, found.org_id), read_only=True
        ) as session:
            room = await session.get(RoomRecord, found.room_id)
            if room is None or not room.notes_on:
                return True
            call = await live_call(session, found.room_id)
            came, room_name = call is not None and call.owner_joined_at, room.lk_room_name
        # Вебхук о входе организатора мог потеряться: тогда о нём знает сам SFU.
        if not came and not await owner_in_room(self._parts.server, room_name, found.owner_id):
            log.info("Автозапись ждёт организатора", room_id=str(found.room_id))
            return False
        owner = Person(user_id=found.owner_id, token_version=0, account_id=found.org_id)
        try:
            # Заметкам нужны только голоса: композитное видео — действие человека.
            await self.start(owner, found.room_id, video=False)
        except AppError as refused:
            log.info("Автозапись не начата", room_id=str(found.room_id), code=refused.code)
        return True

    async def stop(self, person: Person, room_id: UUID) -> RoomRecordingRecord:
        """Stop the room's recording; one already ending is answered as it is."""
        async with self._parts.transactions.begin(person.scope(), read_only=True) as session:
            room = await owned_room(session, person.user_id, room_id, account_id=person.account_id)
            active = await active_recording(session, room_id)
        if active is None:
            raise AppError("recording_not_active", HTTPStatus.CONFLICT)
        if active.egress_id is not None:
            await self._parts.server.stop_egress(active.egress_id)
        scope = TenancyScope(person.user_id, room.org_id)
        await self._voices.stop_all(scope, active.id)
        return await settle(self._parts, scope, active.id, RecordingState.ENDING)

    async def finish(self, found: FoundRoom) -> None:
        """The room is over: stop every channel still writing and settle the capture."""
        scope = TenancyScope(found.owner_id, found.org_id)
        async with self._parts.transactions.begin(scope, read_only=True) as session:
            record = await recent_recording(session, found.room_id)
            if record is None:
                return
            recording_id, video = record.id, record.video
        await self._voices.stop_all(scope, recording_id)
        if not video:
            await settle(self._parts, scope, recording_id, RecordingState.ENDING)

    async def _prepare(
        self, person: Person, room_id: UUID, *, video: bool, running: int
    ) -> _StartPlan:
        """Lock the room, check the refusal order and prepare the row before the egress."""
        account_id = person.account_id
        async with self._parts.transactions.begin(person.scope(), read_only=True) as session:
            room = await owned_room(session, person.user_id, room_id, account_id=account_id)
        scope = TenancyScope(person.user_id, room.org_id)
        async with self._parts.transactions.begin(scope) as session:
            room = await owned_room(
                session, person.user_id, room_id, account_id=account_id, lock=True
            )
            active = await active_recording(session, room_id)
            call_live = await live_call(session, room_id) is not None
            # Голоса уже пишутся для заметок: «записать встречу» добавляет к ним видео.
            if video and active is not None and not active.video and room.state == "open":
                self._add_video(active, call_live=call_live)
                return _StartPlan(scope, active, room.lk_room_name, room.notes_on, upgraded=True)
            refusal = start_refusal(
                StartFacts(
                    is_owner=True, room_open=room.state == "open", call_live=call_live,
                    in_plan=True, storage_left_bytes=1,
                    room_recording=active is not None, platform_active=running,
                    platform_concurrent=self._parts.limits.concurrent,
                )
            )  # fmt: skip
            if refusal is not None:
                raise AppError(refusal.value, REFUSAL_STATUS[refusal])
            record = self._new_record(person, room, video=video)
            session.add(record)
            return _StartPlan(scope, record, room.lk_room_name, room.notes_on, upgraded=False)

    def _add_video(self, active: RoomRecordingRecord, *, call_live: bool) -> None:
        """Add video to a voices-only capture of a live call."""
        if not call_live:
            refusal = RecordingRefusal.NO_LIVE_CALL
            raise AppError(refusal.value, REFUSAL_STATUS[refusal])
        active.video = True
        active.state = RecordingState.STARTING.value
        active.s3_key = self._parts.ports.get(WRITTEN_FILES).key_for(active.owner_id, active.id)

    def _new_record(self, person: Person, room: RoomRecord, *, video: bool) -> RoomRecordingRecord:
        """The row a new capture starts with, before its egress is asked for."""
        record = RoomRecordingRecord(
            id=new_id(), room_id=room.id, owner_id=person.user_id, org_id=room.org_id,
            state=(RecordingState.STARTING.value if video else RecordingState.ACTIVE.value),
            started_at=self._parts.clock(), video=video,
        )  # fmt: skip
        if video:
            record.s3_key = self._parts.ports.get(WRITTEN_FILES).key_for(person.user_id, record.id)
        return record

    async def _start_video(self, plan: _StartPlan) -> None:
        """Ask the SFU for the composite and record its egress id on the row."""
        recording_id = plan.record.id
        try:
            egress_id = await self._parts.server.record(
                plan.room_name, self._parts.target(plan.record.s3_key)
            )
        except AppError:
            if plan.upgraded:
                await keep_voices_only(self._parts, plan.scope, recording_id)
            else:
                failure = RecordingFailure.START_REFUSED
                await settle(self._parts, plan.scope, recording_id, RecordingState.FAILED, failure)
            raise
        async with self._parts.transactions.begin(plan.scope) as session:
            await session.execute(
                update(RoomRecordingRecord)
                .where(RoomRecordingRecord.id == recording_id)
                .values(egress_id=egress_id)
            )
