"""The event tasks of a process: the relay and the purge, and every delivery.

Every role registers them all, like every other task (§14 rule 9). The scheduler queues
a relay tick every 5 seconds — a tick drains the database's due events in passes of
100 within its budget (§12) — and a purge tick once a day; a tick is skipped while the
previous one runs, so a slow or unreachable database never piles up ticks.
"""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.events.delivery import delivery_handler
from gorbusha.core.events.purge import OutboxPurge
from gorbusha.core.events.relay import DeliverySender, OutboxRelay
from gorbusha.core.events.resources import EventResources
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue

RELAY_EVERY: Final = timedelta(seconds=5)
PURGE_EVERY: Final = timedelta(days=1)

# В critical: события несут письма и деньги, им не место за часовой выгрузкой. Дедлайн
# короче аренды захвата (30 с), чтобы соседний проход не взял строки идущего.
RELAY_OUTBOX: Final = TaskDeclaration(
    name="events.relay_outbox",
    queue=TaskQueue.CRITICAL,
    payload=ScopedTaskPayload,
    deadline=timedelta(seconds=25),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PURGE_OUTBOX: Final = TaskDeclaration(
    name="events.purge_outbox",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)


def event_task_handlers(
    resources: EventResources, sender: DeliverySender
) -> list[TaskHandler[Any]]:
    """The relay, the purge and one delivery task per subscription, bound to the process."""
    relay = OutboxRelay(resources, sender)
    purge = OutboxPurge(resources.transactions, resources.metrics, resources.retention)

    async def relay_outbox(payload: ScopedTaskPayload) -> None:
        await relay.relay()

    async def purge_outbox(payload: ScopedTaskPayload) -> None:
        await purge.purge()

    return [
        TaskHandler(RELAY_OUTBOX, relay_outbox),
        TaskHandler(PURGE_OUTBOX, purge_outbox),
        *(
            delivery_handler(
                route.subscription, route.task, resources.transactions, resources.metrics
            )
            for route in resources.catalog.all_routes()
        ),
    ]
