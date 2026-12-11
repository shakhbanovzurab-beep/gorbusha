"""What a slice or core declares to run on time: a periodic job or a due-row source (§12).

A **periodic job** runs once per interval, however many scheduler processes run and however
often they restart: its last run is a row of `schedule_runs`, claimed by one conditional
update (F6-C13). A missed interval runs once, never as
a backlog, and a deploy does not run a daily job again (draft lesson: "daily" sub-jobs ran
on every deploy).

A **due-row source** is a slice's table of rows that fall due (errands, proactive
triggers): the scheduler queues the slice's sweep task every few seconds, and the
sweep claims its due rows with `claim_due` (F6-C14). Both queue tick tasks, so a slow run is
never stacked under the next one.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from gorbusha.core.tasks.declaration import TaskDeclaration, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload

# Чаще раза в минуту — это источник строк к сроку или цикл, а не запись в schedule_runs.
SHORTEST_JOB_INTERVAL: Final = timedelta(minutes=1)
SHORTEST_SWEEP_INTERVAL: Final = timedelta(seconds=1)


def _check_tick(task: TaskDeclaration[ScopedTaskPayload]) -> None:
    if task.kind is not TaskKind.TICK or task.payload is not ScopedTaskPayload:
        message = f"задача {task.name}: по расписанию ставится такт с ScopedTaskPayload"
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class PeriodicJob:
    """A tick task queued once per interval; its name is the task's."""

    task: TaskDeclaration[ScopedTaskPayload]
    every: timedelta

    def __post_init__(self) -> None:
        _check_tick(self.task)
        if self.every < SHORTEST_JOB_INTERVAL:
            message = f"задача {self.task.name}: период не короче минуты"
            raise ValueError(message)

    @property
    def name(self) -> str:
        """The job's key in `schedule_runs`."""
        return self.task.name


@dataclass(frozen=True, slots=True)
class DueRowSource:
    """A slice's sweep task, queued every few seconds to claim its due rows."""

    sweep: TaskDeclaration[ScopedTaskPayload]
    every: timedelta

    def __post_init__(self) -> None:
        _check_tick(self.sweep)
        if self.every < SHORTEST_SWEEP_INTERVAL:
            message = f"обход {self.sweep.name}: период не короче секунды"
            raise ValueError(message)

    @property
    def name(self) -> str:
        """The source's name: its sweep task's."""
        return self.sweep.name
