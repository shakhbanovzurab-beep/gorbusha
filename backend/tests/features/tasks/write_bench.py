"""Leo's task writes over the bench: their handlers, a call's context and the rows they leave."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from prometheus_client import CollectorRegistry
from sqlalchemy import select

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.agent_tools.results import PlannedEffect
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.notes.module import NOTES
from gorbusha.features.tasks.application.task_edits import TaskEdits
from gorbusha.features.tasks.application.task_reads import TaskReads
from gorbusha.features.tasks.application.task_writes import TaskWrites
from gorbusha.features.tasks.channels.agent_task_changes import TaskChanges
from gorbusha.features.tasks.channels.agent_task_creates import TaskCreates
from gorbusha.features.tasks.infrastructure.task_records import TaskRecord
from gorbusha.features.tasks.module import TASKS
from gorbusha.features.workspaces.module import WORKSPACES
from tests.features.tasks.task_bench import TaskBench

OUTBOX = EventOutbox(
    EventTypes([*TASKS.events, *NOTES.events, *WORKSPACES.events, ActionItemExecuted])
)


@dataclass(frozen=True, slots=True)
class Writes:
    """The toolset's writes over the bench."""

    creates: TaskCreates
    changes: TaskChanges


def writes(bench: TaskBench) -> Writes:
    """The write tools' handlers on the bench's database and ports."""
    transactions = bench.db.transactions
    ledger = EffectLedger(EffectKeyMetrics(CollectorRegistry()))
    items = ActionItems(ledger, OUTBOX)
    task_writes = TaskWrites(transactions, bench.ports, (OUTBOX, ledger), bench.clock)
    edits = TaskEdits(transactions, bench.ports, OUTBOX, bench.clock)
    return Writes(
        TaskCreates(
            transactions,
            (task_writes, items, TaskReads(transactions, bench.ports)),
            bench.clock,
        ),
        TaskChanges(transactions, bench.ports, (edits, items), bench.clock),
    )


def context(who: uuid.UUID) -> ToolContext:
    """A call of the person's run."""
    return ToolContext(TenancyScope(who), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30))


def planned(result: object) -> PlannedEffect:
    """The plan, which the test expects to be one."""
    assert isinstance(result, PlannedEffect), result
    return result


async def rows(bench: TaskBench, who: uuid.UUID, org: uuid.UUID | None = None) -> list[TaskRecord]:
    """The person's tasks in the space, oldest first."""
    async with bench.db.transactions.begin(TenancyScope(who, org), read_only=True) as s:
        return list(
            await s.scalars(
                select(TaskRecord).where(TaskRecord.user_id == who).order_by(TaskRecord.created_at)
            )
        )
