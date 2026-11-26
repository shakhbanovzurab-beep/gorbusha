"""Notes follows identity's deletion window and transcribes a room's finished recording.

Identity writes both deletion events in the person's scope, so each delivery's transaction
is the person's and writes their setting row. A redelivered or late event changes nothing.

`RecordingReady` is the meeting's finished egress: when Leo's notes are on for the room,
the recording file that meetings adopted becomes an import run. The file stays the person's
File Manager object; the run points at its key and never deletes it (`keep_audio`).
"""

from datetime import timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import (
    EventHandler,
    EventSubscription,
    ReceivedEvent,
)
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.files.contracts import FILE_READER
from gorbusha.features.identity.contracts import AccountDeletionCancelled, AccountDeletionScheduled
from gorbusha.features.meetings.contracts.events import RecordingReady
from gorbusha.features.meetings.contracts.recordings import RECORDING_CHANNELS
from gorbusha.features.notes.application.account_window import apply_account_window
from gorbusha.features.notes.application.import_rows import (
    MeetingsNotKeptError,
    RecordingObject,
    open_import,
)
from gorbusha.features.notes.domain.recordings import ChannelAudio
from gorbusha.features.workspaces.contracts import Viewer

DEADLINE: Final = timedelta(seconds=30)


async def hide_with_account(
    session: AsyncSession, received: ReceivedEvent[AccountDeletionScheduled]
) -> None:
    """Mark the person's window."""
    await apply_account_window(
        session, received.event.user_id, hidden=True, occurred_at=received.occurred_at
    )


async def show_with_account(
    session: AsyncSession, received: ReceivedEvent[AccountDeletionCancelled]
) -> None:
    """Clear the person's window."""
    await apply_account_window(
        session, received.event.user_id, hidden=False, occurred_at=received.occurred_at
    )


def transcribe_meeting_recording(ports: PortDirectory) -> EventHandler[RecordingReady]:
    """A finished call recording becomes a meeting in Notes when the room takes notes."""

    async def handle(session: AsyncSession, received: ReceivedEvent[RecordingReady]) -> None:
        event = received.event
        if not event.notes_on:
            return
        recording = None
        if event.file_id is not None:
            reader = ports.get(FILE_READER)
            facts = await reader.facts(session, Viewer(event.owner_id), [event.file_id])
            fact = facts.get(event.file_id)
            if fact is None or not fact.object_key:
                return
            recording = RecordingObject(
                object_id=event.file_id,
                object_key=fact.object_key,
                content_type=fact.content_type,
                size_bytes=fact.size_bytes,
                filename=fact.name,
            )
        channels = await ports.get(RECORDING_CHANNELS).channels(session, event.recording_id)
        try:
            await open_import(
                session,
                event.owner_id,
                recording,
                received.occurred_at,
                keep_audio=event.file_id is not None,
                recording_id=event.recording_id,
                channels=tuple(
                    ChannelAudio(
                        object_key=channel.object_key,
                        content_type=channel.content_type,
                        size_bytes=channel.size_bytes,
                        start_ms=channel.start_ms,
                        duration_ms=channel.duration_ms,
                        speaker=channel.speaker,
                    )
                    for channel in channels
                ),
            )
        except MeetingsNotKeptError:
            return

    return handle


def subscriptions(ports: PortDirectory) -> tuple[EventSubscription[Any], ...]:
    """The slice's consumers, by names that never change."""
    return (
        EventSubscription(
            consumer="notes.hide_with_account",
            event=AccountDeletionScheduled,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=hide_with_account,
        ),
        EventSubscription(
            consumer="notes.show_with_account",
            event=AccountDeletionCancelled,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=show_with_account,
        ),
        EventSubscription(
            consumer="notes.transcribe_meeting_recording",
            event=RecordingReady,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=transcribe_meeting_recording(ports),
        ),
    )
