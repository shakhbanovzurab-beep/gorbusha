"""The operator's `platform` toolset bound to its reads (ADR 0068 AG-D5; agent step 16).

What platform services already serve their operator is read for Leo in the admin panel (see
`platform_reads`). No tool reads a person's content or changes anything, and each refuses any
caller but the platform operator, whatever offered it. Other owners add their aggregates
through their contracts.
"""

from typing import Any

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, RunHandler
from gorbusha.core.agent_tools.operator import operator_only
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.features.agent.application.platform_images import PlatformImages
from gorbusha.features.agent.channels.image_specs import DRAW_IMAGE
from gorbusha.features.agent.channels.platform_reads import PlatformReads
from gorbusha.features.agent.channels.platform_specs import (
    ACCOUNTS,
    ANSWER_RATINGS,
    OPENROUTER_BALANCE,
    PLANS,
    PROMO_CODES,
    SPEND_DAILY,
    SPEND_FORECAST,
    SPEND_SUMMARY,
)


def platform_tools(reads: PlatformReads, images: PlatformImages) -> tuple[AgentTool, ...]:
    """The toolset bound to the operator's reads and pictures, each for the operator alone."""
    handlers: tuple[tuple[ToolSpec[Any, Any], RunHandler[Any, Any]], ...] = (
        (SPEND_SUMMARY, reads.spend_summary), (SPEND_DAILY, reads.spend_daily),
        (SPEND_FORECAST, reads.spend_forecast), (OPENROUTER_BALANCE, reads.openrouter_balance),
        (ANSWER_RATINGS, reads.answer_ratings), (PLANS, reads.plans),
        (PROMO_CODES, reads.promo_codes), (ACCOUNTS, reads.accounts),
        (DRAW_IMAGE, images.draw),
    )  # fmt: skip
    return tuple(ReadTool(spec, operator_only(run)) for spec, run in handlers)
