"""The tools and server note for one model round (Leo §8.3; ADR 0104; Task Manager)."""

from gorbusha.core.ai.requests import ToolSchema
from gorbusha.features.agent.application.run_progress_state import STALL_STOP, STALL_WARN
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.domain.budgets import RoundPolicy
from gorbusha.features.agent.infrastructure.prompts import (
    CONCLUDE,
    PLAN_NOTE,
    PROGRESS_STALLED_NOTE,
    PROGRESS_STOP_NOTE,
    TASK_COMPLETE_NOTE,
)


def model_tools_and_note(
    offer: TurnOffer | None, policy: RoundPolicy, work: RunWork
) -> tuple[tuple[ToolSchema, ...], str | None]:
    """The round's schemas and the server notes: saved plan, progress warning, sufficiency.

    The sufficiency note asks whether what is read already answers the request; it is left out
    once the task is verified complete or the tools are withheld, where it would contradict the
    note that says so.
    """
    progress = work.progress
    stop = progress.stalled_rounds >= STALL_STOP
    notes: list[str] = []
    if progress.plan is not None:
        notes.append(PLAN_NOTE.format(plan=progress.plan.summary()))
    if progress.completed_by is not None:
        notes.append(TASK_COMPLETE_NOTE.format(tool=progress.completed_by))
    if progress.stalled_rounds >= STALL_WARN and not stop:
        notes.append(PROGRESS_STALLED_NOTE.format(rounds=progress.stalled_rounds))
    if stop:
        notes.append(PROGRESS_STOP_NOTE.format(rounds=progress.stalled_rounds))
    if policy.conclude and not stop and progress.completed_by is None:
        notes.append(CONCLUDE.format(rounds=work.round_number))
    tools = () if stop or offer is None else offer.schemas()
    note = "\n\n".join(notes) or None
    return tools, note
