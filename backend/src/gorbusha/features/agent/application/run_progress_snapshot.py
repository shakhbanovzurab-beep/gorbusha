"""Saving and restoring the durable task plan across a pause and resume."""

import structlog
from pydantic import JsonValue

from gorbusha.features.agent.application.run_progress_state import ProgressState
from gorbusha.features.agent.domain.task_plan import TaskPlan

log = structlog.stdlib.get_logger(__name__)


def progress_snapshot(progress: ProgressState) -> dict[str, JsonValue] | None:
    """The plan and verified completion of a paused run, or None when there is none."""
    saved: dict[str, JsonValue] = {}
    if progress.plan is not None:
        saved["plan"] = progress.plan.to_dict()
    if progress.completed_by is not None:
        saved["completed_by"] = progress.completed_by
    return saved or None


def restore_progress(saved: dict[str, JsonValue]) -> ProgressState:
    """The durable plan from a paused answer's digest; malformed state is ignored."""
    raw_plan = saved.get("plan")
    plan: TaskPlan | None = None
    if isinstance(raw_plan, dict):
        try:
            plan = TaskPlan.from_dict(raw_plan)
        except ValueError:
            log.warning("Leo: сохранённый план хода не читается")
    completed = saved.get("completed_by")
    return ProgressState(plan=plan, completed_by=completed if isinstance(completed, str) else None)
