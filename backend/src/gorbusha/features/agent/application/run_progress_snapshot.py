"""What a paused run keeps of its progress for the turn that resumes it."""

from pydantic import JsonValue

from gorbusha.features.agent.application.run_progress_state import ProgressState


def progress_snapshot(progress: ProgressState) -> dict[str, JsonValue] | None:
    """The verified completion of a paused run, or None when there is none."""
    return None if progress.completed_by is None else {"completed_by": progress.completed_by}


def restore_progress(saved: dict[str, JsonValue]) -> ProgressState:
    """The progress from a paused answer's digest; what this version does not know is ignored."""
    completed = saved.get("completed_by")
    return ProgressState(completed_by=completed if isinstance(completed, str) else None)
