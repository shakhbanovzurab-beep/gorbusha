"""The turn's durable plan and progress accounting, kept outside the model's context.

Every new kind of work the model actually performs — a read that brought data not seen in this
turn, a write that changed data, a changed plan or the server's verified completion — moves
`progress_count` and clears the stall counter. A read is told by what it brought, not by how it
was asked: another wording of a search that finds nothing again is no progress, and neither is
loading a toolset. A round that only repeats work already seen, returns an error, makes no-op
writes, or calls anything after the server verified the task complete leaves `progress_count`
unchanged and raises `stalled_rounds`; the round note and progress monitor use it to force a
strategy change or stop the unproductive loop.
"""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Final

import structlog
from pydantic import BaseModel

from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.features.agent.domain.task_plan import TaskPlan

log = structlog.stdlib.get_logger(__name__)

# С какого числа раундов без прогресса модель получает предупреждение, и когда инструменты
# забираются для честного финального ответа. Это не лимит задачи, а детектор зацикливания.
STALL_WARN: Final = 3
STALL_STOP: Final = 6


def read_error(spec: ToolSpec[Any, Any], output: BaseModel | None) -> str | None:
    """The read's error text from its output model, or None when the output is data."""
    if spec.error_field is None or output is None:
        return None
    value = getattr(output, spec.error_field, None)
    return str(value) if value else None


def read_progress_key(spec: ToolSpec[Any, Any], result: ToolResult[Any]) -> str | None:
    """The identity of the data a read brought, or None when its output carries an error."""
    output = result.output
    if output is None or read_error(spec, output) is not None:
        return None
    if result.progress_key is not None:
        return result.progress_key
    data = json.dumps(output.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(f"{spec.name}:{data}".encode()).hexdigest()


def output_changed(spec: ToolSpec[Any, Any], output: BaseModel | None) -> bool:
    """Whether a successful write actually changed data; no marker means it counts."""
    if output is None:
        return False
    if spec.changed_field is None:
        return True
    return bool(getattr(output, spec.changed_field, False))


def output_completed(spec: ToolSpec[Any, Any], output: BaseModel | None) -> bool:
    """Whether a successful write reports the server-verified end of the task."""
    if output is None or spec.complete_field is None:
        return False
    return bool(getattr(output, spec.complete_field, False))


@dataclass
class ProgressState:
    """The plan, progress counters and stall detector of one turn (checkpointed)."""

    plan: TaskPlan | None = None
    explored_reads: set[str] = field(default_factory=set)
    progress_count: int = 0
    stalled_rounds: int = 0
    completed_by: str | None = None

    def note_progress(self) -> None:
        """A real step was made: count it and reset the stall counter."""
        self.progress_count += 1
        self.stalled_rounds = 0

    def note_read(self, fingerprint: str) -> bool:
        """A successful read happened; True when it brought data never seen in this turn."""
        if self.completed_by is not None:
            return False
        if fingerprint in self.explored_reads:
            return False
        self.explored_reads.add(fingerprint)
        self.note_progress()
        return True

    def update_plan(self, plan: TaskPlan) -> bool:
        """Store a changed plan; True when it differs from the previous one."""
        if self.completed_by is not None or plan == self.plan:
            return False
        self.plan = plan
        self.note_progress()
        return True

    def note_write(self, spec: ToolSpec[Any, Any], result: ToolResult[Any] | None) -> None:
        """Count a write only when it changed data and the task is not already complete."""
        if self.completed_by is not None:
            return
        output = None if result is None or result.error is not None else result.output
        changed = output_changed(spec, output)
        if changed:
            self.note_progress()
        elif output is not None:
            log.info("Leo: запись не изменила данные", tool=spec.name)
        if output_completed(spec, output) and self.mark_completed(spec.name, progressed=changed):
            log.info("Leo: задача выполнена", tool=spec.name)

    def mark_completed(self, tool: str, *, progressed: bool) -> bool:
        """Mark the task verified complete; True when this call first marked it."""
        if self.completed_by is not None:
            return False
        self.completed_by = tool
        if not progressed:
            self.note_progress()
        return True

    def finish_round(self, progress_before: int) -> bool:
        """Close one tool round; False when it made no progress."""
        if self.progress_count == progress_before:
            self.stalled_rounds += 1
            return False
        return True
