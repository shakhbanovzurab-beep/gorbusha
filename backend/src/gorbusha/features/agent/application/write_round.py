"""The card and auto-write calls of one round: prepared in call order, executed in parallel.

All calls that wait for a card are planned one at a time, so the one-card rule and the model's
order hold. Changes Leo may make itself are then carried out by `write_schedule`: independent
targets run at once under the database bulkhead, overlapping targets keep the model's order.
A retried round reuses the action stored for a call by its origin key instead of proposing or
applying it twice.
"""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog

from gorbusha.core.agent_tools.arguments import parse_arguments
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolError
from gorbusha.core.ai.requests import ToolCall
from gorbusha.features.agent.application.card_proposals import (
    CallSource,
    CardProposals,
    PreparedWrite,
)
from gorbusha.features.agent.application.run_work import CallAnswer, RunWork
from gorbusha.features.agent.application.tool_answers import error_content, tool_failed_repeatedly
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.turn_task import Emitter, TurnPayload
from gorbusha.features.agent.application.write_schedule import run_independent
from gorbusha.features.agent.domain.budgets import FAILED_CALLS_PER_TOOL
from gorbusha.features.agent.domain.runs import TURN_DEADLINE

if TYPE_CHECKING:
    from gorbusha.features.agent.application.tool_round import ToolParts

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class WriteOrder:
    """The calls of one round that go through the Action Gateway."""

    number: int
    offer: TurnOffer
    calls: tuple[ToolCall, ...]
    context: ToolContext
    selected: tuple[int, ...]
    refusals: Mapping[int, str]
    replay: bool


class WriteRound:
    """Proposes and carries out the calls of a round that need the gateway."""

    def __init__(
        self,
        parts: ToolParts,
        run: tuple[TurnPayload, RunWork, Emitter],
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._parts = parts
        self._run = run
        self._clock = clock
        self._wall_clock = wall_clock

    async def run(self, order: WriteOrder) -> dict[int, CallAnswer]:
        """Answers for the selected card calls, by their place in the model's answer."""
        proposals = CardProposals(
            (self._parts.proposer, self._parts.metrics, self._parts.bulkhead),
            self._run,
            self._clock,
        )
        answers: dict[int, CallAnswer] = {}
        prepared: list[tuple[int, PreparedWrite]] = []
        for index in order.selected:
            result = await self._one(proposals, order, index)
            if isinstance(result, PreparedWrite):
                prepared.append((index, result))
            else:
                answers[index] = result
        if not prepared:
            return answers

        async def execute(position: int) -> CallAnswer:
            return await proposals.execute(prepared[position][1])

        results = await run_independent([item.locks for _, item in prepared], execute)
        for position, (index, _) in enumerate(prepared):
            outcome = results[position]
            if outcome.error is not None:
                raise outcome.error
            if outcome.value is None:
                message = "запись раунда осталась без ответа"
                raise RuntimeError(message)
            answers[index] = outcome.value
        return answers

    async def _one(
        self, proposals: CardProposals, order: WriteOrder, index: int
    ) -> PreparedWrite | CallAnswer:
        """One selected call: refused, parsed or handed to the gateway."""
        call = order.calls[index]
        offered = order.offer.tool(call.name)
        refused = order.refusals.get(index)
        if refused is not None or offered is None:
            return CallAnswer(call.call_id, call.name, refused or "")
        if self._run[1].failure_streak(offered.spec.name) >= FAILED_CALLS_PER_TOOL:
            log.info("Leo: запись уже падала подряд, повтор отклонена", tool=offered.spec.name)
            return CallAnswer(call.call_id, offered.spec.name, tool_failed_repeatedly())
        arguments = parse_arguments(offered.spec, call.arguments)
        if isinstance(arguments, ToolError):
            return CallAnswer(call.call_id, offered.spec.name, error_content(arguments))
        payload = self._run[0]
        origin_key = f"turn:{payload.run_id}:{order.number}:{index}"
        context = replace(order.context, deadline=self._wall_clock() + TURN_DEADLINE)
        return await proposals.prepare(
            call, offered.tool, arguments, context, CallSource(origin_key, order.replay)
        )
