"""A call's capture (MR-D4, meetings plan §3.5 flow 5; owner's rule of 2026-11-25).

Two things are recorded. The person's «record the meeting» is the room's composite video, and
it starts only when they ask for it. Leo's notes need the voices alone: on a room that takes
notes, the owner's arrival starts a capture without the composite, and every microphone track
is recorded as its own channel; guests waiting for the owner are not recorded. The owner's
video may join that capture later. `Recordings` is what the routes, the SFU's webhook and the
sweep call; the work is its collaborators': `recording_start`, `recording_voices`,
`recording_reports` with `recording_publishing`, and `recording_sweep`.
"""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import structlog

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal as Person
from gorbusha.features.meetings.application.joining import FoundRoom
from gorbusha.features.meetings.application.recording_parts import Capture, RecordingParts
from gorbusha.features.meetings.application.recording_reports import RecordingReports
from gorbusha.features.meetings.application.recording_rows import ACTIVE, recent_recording
from gorbusha.features.meetings.application.recording_rules import RecordingLimits
from gorbusha.features.meetings.application.recording_start import CaptureControl
from gorbusha.features.meetings.application.recording_sweep import RecordingSweep
from gorbusha.features.meetings.application.recording_voices import (
    VoiceChannels,
    VoiceTrack,
    microphone,
)
from gorbusha.features.meetings.domain.video_server import (
    EgressReport,
    SfuWebhook,
    TrackKind,
    VideoServer,
)
from gorbusha.features.meetings.infrastructure.call_records import RoomRecordingRecord
from gorbusha.features.meetings.infrastructure.meetings_metrics import MeetingsMetrics
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord

log = structlog.stdlib.get_logger(__name__)
# Вебхук дорожки может обогнать создание записи: сколько раз и с какой паузой её ждать.
CAPTURE_LOOKS: Final = 3
CAPTURE_PAUSE_S: Final = 0.15


class Recordings:
    """Video recordings of the owner's calls and the voices behind their notes."""

    def __init__(
        self,
        transactions: Transactions,
        services: tuple[VideoServer, PortDirectory, EventOutbox, MeetingsMetrics],
        limits: RecordingLimits,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._parts = RecordingParts(transactions, *services, limits, clock)
        self._voices = VoiceChannels(self._parts)
        self._control = CaptureControl(self._parts, self._voices)
        self._reports = RecordingReports(self._parts, self._voices)
        self._sweep = RecordingSweep(self._parts, self._voices, self._reports)

    async def start(
        self, person: Person, room_id: UUID, *, video: bool = True
    ) -> RoomRecordingRecord:
        """Start the room's capture, or refuse with the first check it fails.

        `video` is the person's own «record the meeting»: the composite MP4. Notes start the
        capture with `video=False` and keep only the voices, the channels of each microphone.
        """
        return await self._control.start(person, room_id, video=video)

    async def start_automatically(self, found: FoundRoom) -> bool:
        """Start the voices of a room that takes notes; False while it waits for its owner."""
        return await self._control.start_for_notes(found)

    async def stop(self, person: Person, room_id: UUID) -> RoomRecordingRecord:
        """Stop the room's recording; one already ending is answered as it is."""
        return await self._control.stop(person, room_id)

    async def finish_capture(self, found: FoundRoom) -> None:
        """The room is over: stop every channel still writing and settle the capture."""
        await self._control.finish(found)

    async def on_report(self, found: FoundRoom, report: EgressReport) -> None:
        """Move the recording or the channel of the egress forward."""
        await self._reports.apply(found, report)

    async def release_track(self, found: FoundRoom, track_sid: str) -> None:
        """Stop the channel of an unpublished track; its report settles the file."""
        await self._voices.release_track(found, track_sid)

    async def release_participant(self, found: FoundRoom, identity: str) -> None:
        """Stop every channel of a session that left; track events normally did already."""
        await self._voices.release_participant(found, identity)

    async def reconcile(self, now: datetime) -> None:
        """Stop captures at their length limit and settle those whose webhook was lost."""
        await self._sweep.run(now)

    async def capture_track(self, found: FoundRoom, event: SfuWebhook) -> None:
        """Record a newly published microphone track as its own channel, when a call records.

        The SFU may post the track before the room's capture exists, or while it is still
        being made; then the capture is started here, and its own listing of the room's
        tracks takes this one too.
        """
        if not microphone(event.track_source) or event.track_kind in {
            TrackKind.VIDEO,
            TrackKind.SCREEN,
        }:
            return
        capture = await self._capture_of(found)
        if capture is None:
            if not await self.start_automatically(found):
                return
            capture = await self._capture_of(found)
        if capture is None:
            log.warning("Записи для дорожки нет", room_id=str(found.room_id))
            return
        # Дорожка из вебхука — сразу; список комнаты — чтобы нашлись и потерянные.
        track = VoiceTrack(
            event.track_sid or "", event.identity or "", event.participant_name or ""
        )
        await self._voices.start(capture, track)
        await self._voices.start_all(capture)

    async def _capture_of(self, found: FoundRoom) -> Capture | None:
        """The room's running capture, waiting out a capture being made."""
        scope = TenancyScope(found.owner_id, found.org_id)
        for attempt in range(CAPTURE_LOOKS):
            if attempt:
                await asyncio.sleep(CAPTURE_PAUSE_S)
            async with self._parts.transactions.begin(scope, read_only=True) as session:
                record = await recent_recording(session, found.room_id)
                if record is None or record.state not in ACTIVE:
                    continue
                room = await session.get_one(RoomRecord, found.room_id)
                return Capture(scope, record.id, room.lk_room_name)
        return None
