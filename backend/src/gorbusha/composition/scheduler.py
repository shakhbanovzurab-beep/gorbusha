"""The loops of core in the scheduler: relay and job walk, due-row sources, gauges.

The relay is queued every 5 s (§12: a tick drains the due events). The walk of
the database claims and queues the due periodic jobs — core's daily purges and upkeep and every
slice's jobs — once per interval whatever the restarts (F6 step 1). Each due-row source of
a slice is queued every few seconds. Every queued task is a tick, skipped while
the previous one runs (`send_tick`), so a slow or unreachable database never piles
up work. The gauges are set by this one process: depth, age and the state
of the servers are properties of a queue, the database and Valkey, not of a worker.
"""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Final

from gorbusha.composition.platform import Platform
from gorbusha.core.db.monitor import DatabaseMonitor
from gorbusha.core.email.system import EMAIL_SWEEP_SOURCE
from gorbusha.core.events.monitor import OutboxMonitor
from gorbusha.core.events.system import RELAY_EVERY, RELAY_OUTBOX
from gorbusha.core.kv.monitor import ServerMonitor
from gorbusha.core.kv.server_metrics import ServerGauges
from gorbusha.core.observability.outage_log import OutageLog
from gorbusha.core.runtime.loops import ScheduledLoop
from gorbusha.core.schedule.metrics import ScheduleMetrics
from gorbusha.core.schedule.walker import ScheduleWalker
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.monitor import QueueMonitor
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.sender import TaskSender

# Как часто Prometheus опрашивает процессы: замер чаще ничего не добавит.
MONITOR_EVERY: Final = timedelta(seconds=15)
# Размер базы и статистика таблиц меняются медленно, чаще замерять незачем.
DATABASE_MONITOR_EVERY: Final = timedelta(seconds=30)
# Обход периодических задач: задача с периодом от минуты опоздает не больше чем на 5 с.
WALK_EVERY: Final = timedelta(seconds=5)


def scheduled_tick(
    sender: TaskSender,
    task: TaskDeclaration[ScopedTaskPayload],
) -> Callable[[], Awaitable[bool]]:
    """Queue the task's tick.

    Valkey that does not answer within the tick's 50 ms is an outage the sender already
    counted (`gorbusha_task_send_failures_total`), not a broken iteration: it is logged once
    per interval and the next tick tries again, as the job walk does. A stalled relay still
    shows in the outbox age.
    """
    outages = OutageLog("Такт не поставлен: очередь недоступна, следующий попробует снова")

    async def tick() -> bool:
        try:
            return await sender.send_tick(task, ScopedTaskPayload())
        except TaskQueueUnavailableError as unavailable:
            outages.failed(unavailable, task_name=task.name)
            return False

    return tick


def core_loops(platform: Platform) -> tuple[ScheduledLoop, ...]:
    """The loops every scheduler runs, whatever slices it has."""
    sender = platform.tasks.sender
    queues = QueueMonitor(platform.services.valkey, platform.tasks.metrics)
    outbox = OutboxMonitor(platform.events.transactions, platform.events.metrics)
    database = DatabaseMonitor(platform.events.transactions, platform.services.registry)
    servers = ServerMonitor(platform.servers, ServerGauges(platform.services.registry))
    walker = ScheduleWalker(
        platform.events.transactions,
        sender,
        ScheduleMetrics(platform.services.registry),
        platform.jobs,
    )
    return (
        ScheduledLoop("events.relay_outbox", RELAY_EVERY, scheduled_tick(sender, RELAY_OUTBOX)),
        ScheduledLoop("schedule.walk", WALK_EVERY, walker.walk),
        *(
            ScheduledLoop(source.name, source.every, scheduled_tick(sender, source.sweep))
            for source in (EMAIL_SWEEP_SOURCE, *platform.parts.due_sources)
        ),
        ScheduledLoop("tasks.queue_monitor", MONITOR_EVERY, queues.refresh),
        ScheduledLoop("events.outbox_monitor", MONITOR_EVERY, outbox.refresh),
        ScheduledLoop("db.server_monitor", DATABASE_MONITOR_EVERY, database.refresh),
        ScheduledLoop("kv.server_monitor", MONITOR_EVERY, servers.refresh),
    )
