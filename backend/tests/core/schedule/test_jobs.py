"""A periodic job or a due-row source is a scoped tick task."""

from datetime import timedelta
from typing import cast

import pytest

from gorbusha.core.schedule.jobs import DueRowSource, PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload, TaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from tests.core.schedule.jobs_bench import tick


class OtherPayload(TaskPayload):
    """A payload without a scope."""


def test_a_job_is_named_by_its_task() -> None:
    job = PeriodicJob(tick("probe.hourly_digest"), timedelta(hours=1))

    assert job.name == "probe.hourly_digest"


def test_a_job_must_be_a_scoped_tick_of_at_least_a_minute() -> None:
    work = TaskDeclaration(
        name="probe.mail", queue=TaskQueue.DEFAULT, payload=ScopedTaskPayload,
        deadline=timedelta(minutes=1), retry=NO_RETRY,
    )  # fmt: skip
    homeless = TaskDeclaration(
        name="probe.tick", queue=TaskQueue.DEFAULT, payload=OtherPayload,
        deadline=timedelta(minutes=1), retry=NO_RETRY, kind=TaskKind.TICK,
    )  # fmt: skip

    # Чужой тип нагрузки — сам предмет проверки: время выполнения ловит то, что cast скрыл.
    for task in (work, cast("TaskDeclaration[ScopedTaskPayload]", homeless)):
        with pytest.raises(ValueError, match="такт с ScopedTaskPayload"):
            PeriodicJob(task, timedelta(hours=1))
    with pytest.raises(ValueError, match="не короче минуты"):
        PeriodicJob(tick("probe.often"), timedelta(seconds=30))


def test_a_due_row_source_is_a_tick_of_at_least_a_second() -> None:
    source = DueRowSource(tick("probe.sweep_due"), timedelta(seconds=5))

    assert source.name == "probe.sweep_due"
    with pytest.raises(ValueError, match="не короче секунды"):
        DueRowSource(tick("probe.sweep_due"), timedelta(milliseconds=500))
