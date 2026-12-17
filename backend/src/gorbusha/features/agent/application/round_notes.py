"""The tools and server note for one model round, including the repeat guard."""

from gorbusha.core.ai.requests import ToolSchema
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.domain.budgets import RoundPolicy
from gorbusha.features.agent.infrastructure.prompts import (
    CONCLUDE,
    LAST_ROUND,
    REPEATED_READS,
    REPEATED_TOOL_STOP,
)


def model_tools_and_note(
    offer: TurnOffer | None, work: RunWork, policy: RoundPolicy
) -> tuple[tuple[ToolSchema, ...], str | None]:
    """The round's schemas and its optional server note."""
    stopped = work.reads.limit_reached
    tools = offer.schemas() if policy.tools and not stopped and offer is not None else ()
    note: str | None
    if not policy.tools:
        note = LAST_ROUND
    elif stopped:
        note = REPEATED_TOOL_STOP
    elif policy.conclude:
        note = CONCLUDE
    elif work.reads.warning is not None:
        note = REPEATED_READS.format(tool=work.reads.warning)
    else:
        note = None
    return tools, note
