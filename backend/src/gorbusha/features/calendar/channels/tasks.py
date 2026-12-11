"""Calendar's reminder sweep: one pass every minute (G8.5 upgrade).

The scheduler queues the tick; the sweep writes the deliveries whose moment has come. A tick
is not retried: the next one repeats the pass, and the delivery key keeps it idempotent.
"""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.calendar.application.reminders import CalendarReminders

DELIVER_REMINDERS: Final = TaskDeclaration(
    name="calendar.deliver_reminders",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (PeriodicJob(DELIVER_REMINDERS, every=timedelta(minutes=1)),)


def task_handlers(reminders: CalendarReminders) -> tuple[TaskHandler[Any], ...]:
    """The handlers of calendar's tasks in this process."""

    async def deliver(payload: ScopedTaskPayload) -> None:
        await reminders.sweep()

    return (TaskHandler(DELIVER_REMINDERS, deliver),)
