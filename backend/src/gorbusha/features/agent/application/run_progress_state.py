"""The turn's durable plan and progress accounting, kept outside the model's context.

Every new kind of work the model actually performs — a fresh read fingerprint, a successful
write, or a changed plan — moves `progress_count` and clears the stall counter. A round that
only repeats work already seen, fails tools, or calls the same reads again after compaction
leaves `progress_count` unchanged and raises `stalled_rounds`; the round note and progress
monitor use it to force a strategy change or stop the unproductive loop.
"""

from dataclasses import dataclass, field
from typing import Final

from gorbusha.features.agent.domain.task_plan import TaskPlan

# С какого числа раундов без прогресса модель получает предупреждение, и когда инструменты
# забираются для честного финального ответа. Это не лимит задачи, а детектор зацикливания.
STALL_WARN: Final = 6
STALL_STOP: Final = 12


@dataclass
class ProgressState:
    """The plan, progress counters and stall detector of one turn (checkpointed)."""

    plan: TaskPlan | None = None
    explored_reads: set[str] = field(default_factory=set)
    progress_count: int = 0
    stalled_rounds: int = 0

    def note_progress(self) -> None:
        """A real step was made: count it and reset the stall counter."""
        self.progress_count += 1
        self.stalled_rounds = 0

    def note_read(self, fingerprint: str) -> bool:
        """A successful read happened; True when it asked for data never seen in this turn."""
        if fingerprint in self.explored_reads:
            return False
        self.explored_reads.add(fingerprint)
        self.note_progress()
        return True

    def update_plan(self, plan: TaskPlan) -> bool:
        """Store a changed plan; True when it differs from the previous one."""
        if plan == self.plan:
            return False
        self.plan = plan
        self.note_progress()
        return True

    def finish_round(self, progress_before: int) -> bool:
        """Close one tool round; False when it made no progress."""
        if self.progress_count == progress_before:
            self.stalled_rounds += 1
            return False
        return True
