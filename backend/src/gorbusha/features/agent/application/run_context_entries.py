"""Planning entries and in-place result compression for a compressed turn context (ADR 0103)."""

import json
from dataclasses import dataclass, replace
from typing import Final

from gorbusha.core.ai.requests import ChatMessage, Role, TextPart
from gorbusha.features.agent.application.plain_messages import text_of
from gorbusha.features.agent.application.run_progress_note import (
    CALL,
    EVENT,
    TEXT,
    ProgressEntry,
    build_progress_note,
)
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.context import clip
from gorbusha.features.agent.domain.core_tools import READ_RESULT
from gorbusha.features.agent.domain.run_compaction import (
    FORCED_SHARES,
    MESSAGE_OVERHEAD,
    ParsedResult,
    Unit,
    compressed_result,
    message_tokens,
    parse_result,
    result_excerpt,
    storage_key,
    units_tokens,
)
from gorbusha.features.agent.infrastructure.prompts import (
    CONTEXT_DONE,
    CONTEXT_ERROR,
    CONTEXT_MISSING,
    CONTEXT_RESULT_CUT,
)

EXCERPT_CAPS: Final = (160, 90, 40, 0)
ARGS_CAPS: Final = (160, 80, 40, 20)
SHRINK_BUDGETS: Final = (600, 320, 160, 90)
TEXT_CAPS: Final = (180, 120, 80, 60)
PLACEHOLDER: Final = "00000000-0000-0000-0000-{index:012x}"


@dataclass
class ContextPlan:
    """One planning pass: kept result refs and queued storages."""

    work: RunWork
    offer: TurnOffer | None
    excerpt_cap: int
    args_cap: int
    text_cap: int
    placeholders: dict[str, str]
    reverse: dict[str, str]
    storage: dict[str, tuple[str, str]]

    def ref_for(self, call_id: str, parsed: ParsedResult | None, canonical_tool: str) -> str | None:
        if parsed is None or parsed.error is not None:
            return None
        if parsed.ref is not None:
            return parsed.ref
        key = storage_key(call_id, parsed.payload)
        existing = self.work.result_refs.get(key)
        if existing is not None:
            return existing
        if key not in self.placeholders:
            placeholder = PLACEHOLDER.format(index=len(self.placeholders) + 1)
            self.placeholders[key] = placeholder
            self.reverse[placeholder] = key
            self.storage[key] = (canonical_tool, parsed.payload)
        return self.placeholders[key]

    def canonical_tool(self, wire: str) -> str:
        offered = self.offer.tool(wire) if self.offer is not None else None
        return wire if offered is None else offered.spec.name


@dataclass(frozen=True, slots=True)
class ShrinkOp:
    """A planned in-place compression of one recent tool result."""

    uid: int
    index: int
    parsed: ParsedResult
    budget: int
    note: str
    reference: str


def compact_params(level: int | None) -> tuple[int, int, int, int, int]:
    """The stage index and caps of a proactive or recovery compaction stage."""
    index = 0 if level is None else min(level, len(FORCED_SHARES) - 1)
    return (
        index,
        EXCERPT_CAPS[index],
        ARGS_CAPS[index],
        SHRINK_BUDGETS[index],
        TEXT_CAPS[index],
    )


def real_ref(reference: str | None, mapping: dict[str, str]) -> str | None:
    """Replace a storage placeholder by its freshly kept result id."""
    if reference is None:
        return None
    return mapping.get(reference, reference)


def _call_entry(  # noqa: PLR0913, PLR0917 — одна запись прогресса о вызове
    plan: ContextPlan,
    call_id: str,
    wire: str,
    arguments: str,
    result: ChatMessage | None,
    supplied_ref: str | None = None,
) -> ProgressEntry:
    if result is None:
        return ProgressEntry(CALL, tool=wire, arguments=arguments, outcome=CONTEXT_MISSING)
    parsed = parse_result(text_of(result))
    if parsed.error is not None:
        reference = None
    elif parsed.ref is not None:
        reference = parsed.ref
    elif supplied_ref is not None:
        reference = supplied_ref
    else:
        reference = plan.ref_for(call_id, parsed, plan.canonical_tool(wire))
    outcome = CONTEXT_ERROR.format(code=parsed.error) if parsed.error else CONTEXT_DONE
    excerpt = result_excerpt(parsed, plan.excerpt_cap) if plan.excerpt_cap > 0 else ""
    return ProgressEntry(
        CALL, tool=wire, arguments=arguments, outcome=outcome,
        reference=reference, excerpt=excerpt,
    )  # fmt: skip


def _read_ref(plan: ContextPlan, wire: str, arguments: str) -> str | None:
    """The stored result a paged read named, instead of keeping its page again."""
    if plan.canonical_tool(wire) != READ_RESULT:
        return None
    try:
        value = json.loads(arguments)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    raw = value.get("result_ref")
    return raw if isinstance(raw, str) and raw else None


def _plain_entries(plan: ContextPlan, message: ChatMessage) -> list[ProgressEntry]:
    text = clip(text_of(message), plan.text_cap)
    if message.role is Role.TOOL:
        return [_call_entry(plan, message.tool_call_id or "", "tool", "", message)]
    if not text:
        return []
    kind = TEXT if message.role is Role.ASSISTANT else EVENT
    return [ProgressEntry(kind, text=text)]


def _round_entries(plan: ContextPlan, unit: Unit) -> list[ProgressEntry]:
    first = unit.messages[0]
    entries: list[ProgressEntry] = []
    said = text_of(first)
    if said:
        entries.append(ProgressEntry(TEXT, text=clip(said, plan.text_cap)))
    answers = {m.tool_call_id: m for m in unit.messages[1:] if m.role is Role.TOOL}
    matched: set[int] = set()
    for call in first.tool_calls:
        result = answers.get(call.call_id)
        if result is not None:
            matched.add(id(result))
        entries.append(
            _call_entry(
                plan,
                call.call_id,
                call.name,
                clip(call.arguments, plan.args_cap),
                result,
                _read_ref(plan, call.name, call.arguments),
            )
        )
    for message in unit.messages[1:]:
        if message.role is Role.TOOL and id(message) not in matched:
            call_id = message.tool_call_id or ""
            entries.append(_call_entry(plan, call_id, call_id or "tool", "", message))
    return entries


def entries_for(plan: ContextPlan, unit: Unit) -> list[ProgressEntry]:
    """Turn one folded unit into its chronological progress entries."""
    if unit.round:
        return _round_entries(plan, unit)
    return _plain_entries(plan, unit.messages[0])


def fold_unit(
    plan: ContextPlan, unit: Unit, entries: list[ProgressEntry], released: set[str]
) -> None:
    """Fold one unit into the note and release its read calls to run again."""
    entries.extend(entries_for(plan, unit))
    for message in unit.messages:
        if message.role is Role.TOOL and message.tool_call_id:
            released.add(message.tool_call_id)


def fit_units(  # noqa: PLR0913, PLR0917 — параметры одного прохода сжатия
    plan: ContextPlan,
    kept: list[tuple[int, Unit]],
    entries: list[ProgressEntry],
    budget: int,
    shrink_budget: int,
    ops: dict[tuple[int, int], ShrinkOp],
    shrunk: set[tuple[int, int]],
    released: set[str],
) -> tuple[int, int]:
    """Fold old rounds first; shrink or fold the newest only when it alone overflows."""
    shrunk_count = 0
    folded = 0
    while True:
        kept_tokens = units_tokens([unit for _, unit in kept])
        note_budget = max(budget - kept_tokens - MESSAGE_OVERHEAD, 0)
        note = build_progress_note(tuple(entries), note_budget) if entries else None
        note_tokens = MESSAGE_OVERHEAD + estimate_tokens(note) if note is not None else 0
        if note_tokens + kept_tokens <= budget and (not entries or note is not None):
            return shrunk_count, folded
        if len(kept) > 1:
            _, unit = kept.pop(0)
            fold_unit(plan, unit, entries, released)
            folded += 1
            continue
        changed = shrink_units(plan, kept, ops, shrunk, shrink_budget, released)
        if changed:
            shrunk_count += changed
            continue
        if not kept:
            return shrunk_count, folded
        _, unit = kept.pop(0)
        fold_unit(plan, unit, entries, released)
        folded += 1


def shrink_units(  # noqa: PLR0913, PLR0917 — один проход сжатия результатов
    plan: ContextPlan,
    kept: list[tuple[int, Unit]],
    ops: dict[tuple[int, int], ShrinkOp],
    shrunk: set[tuple[int, int]],
    budget: int,
    released: set[str],
) -> int:
    """Compress large tool results of kept rounds in place; how many changed."""
    changed = 0
    for position, (uid, unit) in enumerate(kept):
        calls = (
            {call.call_id: plan.canonical_tool(call.name) for call in unit.messages[0].tool_calls}
            if unit.round
            else {}
        )
        messages = list(unit.messages)
        for index, message in enumerate(messages):
            key = (uid, index)
            if message.role is not Role.TOOL or key in shrunk:
                continue
            if message_tokens(message) <= budget:
                continue
            shrunk.add(key)
            parsed = parse_result(text_of(message))
            if parsed.error is not None or not parsed.content:
                continue
            call_id = message.tool_call_id or ""
            reference = plan.ref_for(call_id, parsed, calls.get(call_id, "tool"))
            if reference is None:
                continue
            content = compressed_result(parsed, reference, budget, CONTEXT_RESULT_CUT)
            if estimate_tokens(content) >= estimate_tokens(parsed.content):
                continue
            messages[index] = replace(message, parts=(TextPart(content),))
            ops[key] = ShrinkOp(uid, index, parsed, budget, CONTEXT_RESULT_CUT, reference)
            released.add(call_id)
            changed += 1
        if messages != list(unit.messages):
            kept[position] = (
                uid, Unit(tuple(messages), unit.round,
                          sum(message_tokens(m) for m in messages)),
            )  # fmt: skip
    return changed
