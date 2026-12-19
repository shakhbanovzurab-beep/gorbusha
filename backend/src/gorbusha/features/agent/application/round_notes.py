"""The tools and server note for one model round (Leo §8.3; ADR 0104)."""

from gorbusha.core.ai.requests import ToolSchema
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.domain.budgets import RoundPolicy
from gorbusha.features.agent.infrastructure.prompts import CONCLUDE


def model_tools_and_note(
    offer: TurnOffer | None, policy: RoundPolicy
) -> tuple[tuple[ToolSchema, ...], str | None]:
    """The round's schemas and its optional reminder to continue unfinished stages."""
    tools = offer.schemas() if offer is not None else ()
    note = CONCLUDE if policy.conclude else None
    return tools, note
