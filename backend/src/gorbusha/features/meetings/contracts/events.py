"""The events meetings publishes (meetings plan §3.2): ids, counts and seconds, nothing personal.

Consumers: proactive, later, notices a call that began or ended and a recording that is
ready. Each event names one room; a consumer reads what it needs through the slices' ports
before it acts.
"""

from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent


class CallStarted(DomainEvent):
    """A room's call began: its first participant reached the SFU."""

    event_type: ClassVar[str] = "meetings.call.started"
    version: ClassVar[int] = 1
    room_id: UUID
    call_id: UUID
    owner_id: UUID
    org_id: UUID | None = None


class CallEnded(DomainEvent):
    """A room's call ended: everyone left, and the SFU finished the room."""

    event_type: ClassVar[str] = "meetings.call.ended"
    version: ClassVar[int] = 1
    room_id: UUID
    call_id: UUID
    owner_id: UUID
    org_id: UUID | None = None
    seconds: int
    participants: int


class RecordingEnded(DomainEvent):
    """A call's capture stopped with its room; its channel files are still finalizing.

    Notes opens the owner's meeting as soon as it arrives, so the meeting appears when the
    call ends; `RecordingReady` follows once the egress reports complete and starts its run.
    """

    event_type: ClassVar[str] = "meetings.recording.ended"
    version: ClassVar[int] = 1
    recording_id: UUID
    room_id: UUID
    owner_id: UUID
    org_id: UUID | None = None
    seconds: int
    notes_on: bool = False


class RecordingReady(DomainEvent):
    """A call's recording is finished: the file of the room's owner, or the voices alone.

    A room recorded for notes has no video file (`file_id` is none): its audio channels are
    the recording, and Notes reads them from the recording itself.
    """

    event_type: ClassVar[str] = "meetings.recording.ready"
    version: ClassVar[int] = 1
    recording_id: UUID
    room_id: UUID
    file_id: UUID | None = None
    owner_id: UUID
    org_id: UUID | None = None
    seconds: int
    # Leo takes notes of this room: the recording is worth transcribing for the person.
    notes_on: bool = False
