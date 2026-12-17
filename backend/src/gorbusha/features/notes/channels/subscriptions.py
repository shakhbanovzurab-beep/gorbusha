"""Notes follows identity's deletion window and picks up a room's call recording.

Identity writes both deletion events in the person's scope, so each delivery's transaction
is the person's and writes their setting row. A redelivered or late event changes nothing.

`RecordingEnded` opens the owner's meeting card as soon as the room ends, and `RecordingReady`
binds its finished audio and starts the intake. Both queue one idempotent task; the meeting
and run are written outside the delivery's transaction. A video file stays the person's
File Manager object (`keep_audio`) and is never deleted by the run.
"""

from datetime import timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import (
    EventHandler,
    EventSubscription,
    ReceivedEvent,
)
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.identity.contracts import AccountDeletionCancelled, AccountDeletionScheduled
from gorbusha.features.meetings.contracts.events import RecordingEnded, RecordingReady
from gorbusha.features.notes.application.account_window import apply_account_window
from gorbusha.features.notes.application.call_recordings import (
    IMPORT_CALL_RECORDING,
    CallRecordingTask,
)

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


def transcribe_meeting_recording(tasks: TaskSender) -> EventHandler[RecordingReady]:
    """A finished call recording becomes a meeting in Notes when the room takes notes."""

    async def handle(session: AsyncSession, received: ReceivedEvent[RecordingReady]) -> None:
        del session
        event = received.event
        if not event.notes_on:
            return
        await tasks.send(
            IMPORT_CALL_RECORDING,
            CallRecordingTask(
                user_id=event.owner_id,
                org_id=event.org_id,
                recording_id=event.recording_id,
                file_id=event.file_id,
                ready=True,
                seconds=event.seconds,
                occurred_at=received.occurred_at,
            ),
        )

    return handle


def open_call_recording(tasks: TaskSender) -> EventHandler[RecordingEnded]:
    """Open the meeting card as soon as a call with notes ends."""

    async def handle(session: AsyncSession, received: ReceivedEvent[RecordingEnded]) -> None:
        del session
        event = received.event
        if not event.notes_on:
            return
        await tasks.send(
            IMPORT_CALL_RECORDING,
            CallRecordingTask(
                user_id=event.owner_id,
                org_id=event.org_id,
                recording_id=event.recording_id,
                ready=False,
                seconds=event.seconds,
                occurred_at=received.occurred_at,
            ),
        )

    return handle


def subscriptions(tasks: TaskSender) -> tuple[EventSubscription[Any], ...]:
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
            handle=transcribe_meeting_recording(tasks),
        ),
        EventSubscription(
            consumer="notes.open_call_recording",
            event=RecordingEnded,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=open_call_recording(tasks),
        ),
    )
