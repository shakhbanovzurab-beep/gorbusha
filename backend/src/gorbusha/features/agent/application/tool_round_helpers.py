"""Preparing and dispatching the calls of one tool round (Leo §8.3)."""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

import structlog

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.ai.requests import ChatMessage, Role, TextPart, ToolCall
from gorbusha.features.agent.application.run_work import CallAnswer, RunWork
from gorbusha.features.agent.application.tool_answers import named, refusal_content
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.tool_registry import waits_for_card
from gorbusha.features.agent.application.write_round import WriteOrder, WriteRound
from gorbusha.features.agent.domain.budgets import CALLS_PER_ROUND
from gorbusha.features.agent.infrastructure.prompts import CUT_CALL, EXTRA_CALL, UNKNOWN_TOOL

log = structlog.stdlib.get_logger(__name__)


def named_calls(answer: object, number: int) -> tuple[ToolCall, ...]:
    """The model's calls of the round, each with an id."""
    calls = getattr(answer, "tool_calls", ())
    return tuple(named(call, number, index) for index, call in enumerate(calls))


def card_indices_of(
    offer: TurnOffer, calls: tuple[ToolCall, ...], context: ToolContext
) -> frozenset[int]:
    """Calls that go through the Action Gateway at the round's taint."""
    return frozenset(
        index
        for index, call in enumerate(calls)
        if waits_for_card(offer.tool(call.name), context.taint)
    )


def refusals_of(offer: TurnOffer, calls: tuple[ToolCall, ...], *, cut: bool) -> dict[int, str]:
    """Calls refused before running: over the round cap, unknown, or cut by a length limit."""
    refusals: dict[int, str] = {}
    for index, call in enumerate(calls):
        if index >= CALLS_PER_ROUND:
            refusals[index] = refusal_content("too_many_calls", EXTRA_CALL)
        elif offer.tool(call.name) is None:
            refusals[index] = refusal_content("unknown_tool", UNKNOWN_TOOL)
        elif cut and index == len(calls) - 1:
            refusals[index] = refusal_content("cut_call", CUT_CALL)
    return refusals


@dataclass(frozen=True, slots=True)
class RoundOrder:
    """Everything dispatching one round needs besides its answer callback and write worker."""

    number: int
    offer: TurnOffer
    calls: tuple[ToolCall, ...]
    card: frozenset[int]
    refusals: dict[int, str]
    context: ToolContext
    replay: bool


async def dispatch(
    answer: Callable[[int], Coroutine[Any, Any, CallAnswer]],
    writes: WriteRound,
    order: RoundOrder,
) -> tuple[CallAnswer, ...]:
    """Run reads and card/write calls and return every call's answer in the model's order."""
    reads = tuple(index for index in range(len(order.calls)) if index not in order.card)
    read_tasks: dict[int, asyncio.Task[CallAnswer]] = {
        index: asyncio.create_task(answer(index)) for index in reads
    }
    write_order = WriteOrder(
        order.number, order.offer, order.calls, order.context,
        tuple(sorted(order.card)), order.refusals, order.replay,
    )  # fmt: skip
    write_task = asyncio.create_task(writes.run(write_order)) if order.card else None
    try:
        read_values = await asyncio.gather(*read_tasks.values())
        write_values = (await write_task) if write_task is not None else {}
    except BaseException:
        pending = [*read_tasks.values(), *([write_task] if write_task is not None else [])]
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        raise
    found: dict[int, CallAnswer] = dict(zip(reads, read_values, strict=True))
    found.update(write_values)
    if any(index not in found for index in range(len(order.calls))):
        message = "раунд инструментов потерял ответ вызова"
        raise RuntimeError(message)
    return tuple(found[index] for index in range(len(order.calls)))


def note_chosen(work: RunWork, offer: TurnOffer, calls: tuple[ToolCall, ...], number: int) -> None:
    """Note selected tools in model order for determinism and decisions."""
    for call in calls:
        chosen = offer.tool(call.name)
        if chosen is not None:
            work.note_tool(chosen.spec.name)
            log.info(
                "Leo: выбран инструмент",
                round=number,
                tool=chosen.spec.name,
                effect=chosen.spec.effect.value,
            )


def round_messages(
    answer_text: str, calls: tuple[ToolCall, ...], answers: tuple[CallAnswer, ...]
) -> tuple[ChatMessage, ...]:
    """The assistant message with its calls and each call's answer, in order."""
    parts = (TextPart(answer_text),) if answer_text else ()
    return (
        ChatMessage(Role.ASSISTANT, parts, tool_calls=calls),
        *(
            ChatMessage(Role.TOOL, (TextPart(each.content),), tool_call_id=each.call_id)
            for each in answers
        ),
    )
