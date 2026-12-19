"""Fitting a running turn's model input into its context budget (Leo §7.3; ADR 0103).

The first round already obeys the segment caps; later rounds add every tool call and answer.
Before each model call this module estimates the complete request — messages, images, calls and
tool schemas — and, once it reaches the configured share of the input ceiling, folds the oldest
rounds into a deterministic progress note or shrinks large recent results in place. Every full
result is kept in `agent_tool_results` and named by a `result_ref`, so compression loses no
data: the model can page any earlier result with `core.read_result`. The canonical conversation
stays in the database and in memory; only the request sent to the model is compacted, and the
same history deterministically yields the same compacted request on a later segment.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Final

import structlog

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.ai.requests import ChatMessage, ChatRequest, Role, TextPart
from gorbusha.features.agent.application.run_context import text_of
from gorbusha.features.agent.application.run_context_entries import (
    ContextPlan,
    ShrinkOp,
    compact_params,
    entries_for,
    real_ref,
    shrink_units,
)
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_progress_note import (
    ProgressEntry,
    build_progress_note,
)
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.thinking import THINK_LONGER_NOTE
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.run_compaction import (
    FORCED_KEEP_UNITS,
    FORCED_REDUCTIONS,
    FORCED_SHARES,
    MESSAGE_OVERHEAD,
    PROACTIVE_SHARE,
    Unit,
    compressed_result,
    message_tokens,
    request_tokens,
    tools_tokens,
    units_of,
    units_tokens,
)
from gorbusha.features.agent.domain.runs import TURN_DEADLINE

log = structlog.stdlib.get_logger(__name__)
# Keep at least a minimal progress note when a recovery stage still has runtime work to keep.
MIN_RUNTIME_TOKENS = 256
# Below this remaining room a proactive fit uses the hard ceiling, not the 95% target.
MIN_NOTE_BUDGET = 512


@dataclass(frozen=True, slots=True)
class FitStage:
    """Which compaction stage a call asks for; None fits proactively."""

    level: int | None = None
    previous_tokens: int | None = None


PROACTIVE_FIT: Final = FitStage()


@dataclass(frozen=True, slots=True)
class FitResult:
    """The request ready for a model call and what fitting changed."""

    request: ChatRequest
    tokens_before: int
    tokens_after: int
    compacted: bool
    folded_units: int = 0
    shrunk_results: int = 0
    dropped_history: int = 0
    level: int | None = None


async def _resolve(parts: EngineParts, run: RunState, plan: ContextPlan) -> dict[str, str]:
    pending = [
        (key, tool, payload)
        for key, (tool, payload) in plan.storage.items()
        if key not in plan.work.result_refs
    ]
    if not pending:
        return {}
    context = ToolContext(
        run.payload.scope(), run.payload.run_id, datetime.now(UTC) + TURN_DEADLINE
    )
    refs = await parts.tools.pages.keep_many(
        context, tuple((tool, payload) for _, tool, payload in pending)
    )
    mapping: dict[str, str] = {}
    for (key, _, _), ref in zip(pending, refs, strict=True):
        real = str(ref)
        plan.work.result_refs[key] = real
        mapping[plan.placeholders[key]] = real
    return mapping


async def _compact_runtime(
    parts: EngineParts,
    run: RunState,
    runtime: tuple[ChatMessage, ...],
    budget: int,
    level: int | None,
) -> tuple[tuple[ChatMessage, ...], int, int]:
    units = units_of(runtime)
    _, excerpt_cap, args_cap, shrink_budget, text_cap = compact_params(level)
    plan = ContextPlan(run.work, run.work.offer, excerpt_cap, args_cap, text_cap, {}, {}, {})
    entries: list[ProgressEntry] = []
    folded = 0
    if level is None:
        kept = list(enumerate(units))
    else:
        keep = FORCED_KEEP_UNITS[min(level, len(FORCED_KEEP_UNITS) - 1)]
        cut = max(len(units) - keep, 0)
        for unit in units[:cut]:
            entries.extend(entries_for(plan, unit))
        folded = cut
        kept = list(enumerate(units))[cut:]
    shrunk: set[tuple[int, int]] = set()
    ops: dict[tuple[int, int], ShrinkOp] = {}
    shrunk_count = _fit_loop(plan, kept, entries, budget, shrink_budget, ops, shrunk)
    mapping = await _resolve(parts, run, plan)
    messages: list[ChatMessage] = []
    for uid, unit in kept:
        built = list(unit.messages)
        for operation in ops.values():
            if operation.uid != uid:
                continue
            reference = real_ref(operation.reference, mapping) or operation.reference
            content = compressed_result(
                operation.parsed, reference, operation.budget, operation.note
            )
            built[operation.index] = replace(built[operation.index], parts=(TextPart(content),))
        messages.extend(built)
    resolved = tuple(
        replace(entry, reference=real_ref(entry.reference, mapping)) for entry in entries
    )
    kept_tokens = sum(message_tokens(message) for message in messages)
    note = (
        build_progress_note(resolved, max(budget - kept_tokens - MESSAGE_OVERHEAD, 0))
        if resolved
        else None
    )
    fitted: list[ChatMessage] = []
    if note is not None:
        fitted.append(ChatMessage(Role.USER, (TextPart(note),)))
    fitted.extend(messages)
    return tuple(fitted), folded, shrunk_count


def _fit_loop(  # noqa: PLR0913, PLR0917 — параметры одного прохода сжатия
    plan: ContextPlan,
    kept: list[tuple[int, Unit]],
    entries: list[ProgressEntry],
    budget: int,
    shrink_budget: int,
    ops: dict[tuple[int, int], ShrinkOp],
    shrunk: set[tuple[int, int]],
) -> int:
    count = 0
    while True:
        kept_tokens = units_tokens([unit for _, unit in kept])
        note_budget = max(budget - kept_tokens - MESSAGE_OVERHEAD, 0)
        note = build_progress_note(tuple(entries), note_budget) if entries else None
        note_tokens = MESSAGE_OVERHEAD + estimate_tokens(note) if note is not None else 0
        if note_tokens + kept_tokens <= budget and (not entries or note is not None):
            return count
        changed = shrink_units(plan, kept, ops, shrunk, shrink_budget)
        if changed:
            count += changed
            continue
        if not kept:
            return count
        _, unit = kept.pop(0)
        entries.extend(entries_for(plan, unit))


def _trim_base(
    request: ChatRequest, base: list[ChatMessage], runtime: tuple[ChatMessage, ...], target: int
) -> tuple[list[ChatMessage], int]:
    dropped = 0
    if len(base) <= 1:
        return base, dropped
    tail = 2 if text_of(base[-1]) == THINK_LONGER_NOTE else 1
    if tail >= len(base):
        return base, dropped
    head, middle, end = base[:1], base[1:-tail], base[-tail:]
    while (
        middle
        and request_tokens(replace(request, messages=(*head, *middle, *end, *runtime))) > target
    ):
        middle.pop(0)
        dropped += 1
    return [*head, *middle, *end], dropped


def _target_for(limit: int, before: int, stage: FitStage) -> int | None:
    if limit <= 0:
        return None
    if stage.level is None:
        target = max(int(limit * PROACTIVE_SHARE), 1)
        return None if before <= target else target
    index = min(stage.level, len(FORCED_SHARES) - 1)
    target = max(int(limit * FORCED_SHARES[index]), 1)
    if stage.previous_tokens is None:
        return target
    relative = max(int(stage.previous_tokens * FORCED_REDUCTIONS[index]), 1)
    return min(target, relative)


def _target_with_floor(target: int, stage: FitStage, base_tokens: int) -> int:
    if stage.level is None or stage.previous_tokens is None:
        return target
    floor = base_tokens + MIN_RUNTIME_TOKENS
    if stage.previous_tokens > floor and target < floor:
        return floor
    return target


def _capacity(target: int, stage: FitStage, base_tokens: int, limit: int) -> int:
    if stage.level is None and target - base_tokens < MIN_NOTE_BUDGET:
        return limit
    return target


def _note_compaction(result: FitResult) -> None:
    log.info(
        "Leo: контекст хода сжат",
        level=result.level,
        folded_units=result.folded_units,
        shrunk_results=result.shrunk_results,
        dropped_history=result.dropped_history,
        tokens_before=result.tokens_before,
        tokens_after=result.tokens_after,
    )


async def fit_context(
    parts: EngineParts,
    run: RunState,
    request: ChatRequest,
    base_count: int,
    stage: FitStage = PROACTIVE_FIT,
) -> FitResult:
    """Fit one model request into the turn's context budget and a recovery stage."""
    limit = parts.context_tokens
    before = request_tokens(request)
    target = _target_for(limit, before, stage)
    if target is None:
        return FitResult(request, before, before, compacted=False, level=stage.level)
    base = list(request.messages[:base_count])
    runtime = tuple(request.messages[base_count:])
    base_tokens = sum(message_tokens(message) for message in base) + tools_tokens(request.tools)
    target = _target_with_floor(target, stage, base_tokens)
    capacity = _capacity(target, stage, base_tokens, limit)
    compacted, folded, shrunk = await _compact_runtime(
        parts, run, runtime, max(capacity - base_tokens, 0), stage.level
    )
    dropped = 0
    if stage.level is not None:
        base, dropped = _trim_base(request, base, compacted, target)
    fitted = replace(request, messages=(*base, *compacted))
    after = request_tokens(fitted)
    changed = bool(folded or shrunk or dropped)
    result = FitResult(fitted, before, after, changed, folded, shrunk, dropped, stage.level)
    if changed:
        _note_compaction(result)
    return result
