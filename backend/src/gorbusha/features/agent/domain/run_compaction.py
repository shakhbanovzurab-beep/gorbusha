"""Compressing a long turn's earlier work within the model's input budget (Leo §7.3).

A turn can spend many rounds reading data; the conversation grows with every call and result.
This module is the pure part of keeping it within the turn's budget: token estimates that count
messages, images, tool calls and tool schemas; parsing a tool result that may be wrapped as
untrusted text and may already name a kept `result_ref`; safe short excerpts that preserve the
wrapper; and grouping the run's messages into atomic rounds (a model message with its tool
answers) that can be folded as one unit. Nothing here touches storage or the network.
"""

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from pydantic import JsonValue

from gorbusha.core.ai.requests import (
    ChatMessage,
    ChatRequest,
    ImagePart,
    Role,
    TextPart,
    ToolSchema,
)
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.context import clip
from gorbusha.features.agent.domain.digests import compact, digest

# A 512-pixel image tile costs 765 input tokens at the vision models (core.spend.estimates).
IMAGE_TOKENS: Final = 765
MESSAGE_OVERHEAD: Final = 4
CALL_OVERHEAD: Final = 8
# Proactive compaction starts at 95% of the configured input ceiling: the remaining 5% is the
# margin between our UTF-8 estimate and a provider's tokenizer.
PROACTIVE_SHARE: Final = 0.95
# The stages of recovery when a provider still refuses a request as too long. Each stage
# shrinks both the configured ceiling and the request that just failed, and keeps fewer units.
FORCED_SHARES: Final = (0.72, 0.58, 0.45, 0.35)
FORCED_REDUCTIONS: Final = (0.7, 0.55, 0.4, 0.3)
# The newest units kept verbatim at each recovery stage (by FORCED_SHARES index).
FORCED_KEEP_UNITS: Final = (1, 0, 0, 0)

_WRAP_OPEN: Final = re.compile(r"^<<untrusted source=[^>\n]+ id=[0-9a-fA-F]+>>$")
_WRAP_CLOSE: Final = re.compile(r"^<<end id=[0-9a-fA-F]+>>$")


@dataclass(frozen=True, slots=True)
class ParsedResult:
    """A tool answer's content, its wrapper when present, its JSON value and its references."""

    content: str
    opening: str | None
    closing: str | None
    inner: str
    value: JsonValue | None
    ref: str | None
    error: str | None

    @property
    def wrapped(self) -> bool:
        """Whether the result is wrapped as untrusted text."""
        return self.opening is not None and self.closing is not None

    @property
    def payload(self) -> str:
        """The result without wrapper markers, as the stored result keeps it."""
        return self.inner


def parse_result(content: str) -> ParsedResult:
    """Parse a tool answer: wrapper markers, JSON, an existing result_ref and error code."""
    opening: str | None = None
    closing: str | None = None
    inner = content
    lines = content.split("\n")
    if len(lines) >= 2 and _WRAP_OPEN.fullmatch(lines[0]) and _WRAP_CLOSE.fullmatch(lines[-1]):
        opening, closing = lines[0], lines[-1]
        inner = "\n".join(lines[1:-1])
    value: JsonValue | None = None
    try:
        value = json.loads(inner)
    except ValueError:
        value = None
    ref: str | None = None
    error: str | None = None
    if isinstance(value, dict):
        raw_ref = value.get("result_ref")
        if isinstance(raw_ref, str) and raw_ref:
            ref = raw_ref
        raw_error = value.get("error")
        if (
            set(value) == {"error"}
            and isinstance(raw_error, dict)
            and isinstance(raw_error.get("code"), str)
        ):
            error = str(raw_error["code"])
    return ParsedResult(content, opening, closing, inner, value, ref, error)


def storage_key(call_id: str, content: str) -> str:
    """A stable key of one stored result, from its call and its content without text."""
    digest = hashlib.sha256(f"{call_id}\0{content}".encode()).hexdigest()
    return digest[:32]


def message_tokens(message: ChatMessage) -> int:
    """A conservative token estimate of one message: text, images, calls and its envelope."""
    total = MESSAGE_OVERHEAD
    for part in message.parts:
        if isinstance(part, TextPart):
            total += estimate_tokens(part.text)
        elif isinstance(part, ImagePart):
            total += IMAGE_TOKENS
    for call in message.tool_calls:
        total += CALL_OVERHEAD + estimate_tokens(f"{call.call_id} {call.name} {call.arguments}")
    if message.tool_call_id:
        total += CALL_OVERHEAD // 2 + estimate_tokens(message.tool_call_id)
    return total


def tools_tokens(tools: Sequence[ToolSchema]) -> int:
    """The token estimate of the offered tool schemas as the provider sees them."""
    return sum(
        estimate_tokens(compact({"name": tool.name, "description": tool.description,
                                 "parameters": tool.parameters}))
        + CALL_OVERHEAD
        for tool in tools
    )  # fmt: skip


def request_tokens(request: ChatRequest) -> int:
    """The input token estimate of a whole chat request, tool schemas included."""
    messages = sum(message_tokens(message) for message in request.messages)
    return tools_tokens(request.tools) + messages


@dataclass(frozen=True, slots=True)
class Unit:
    """An atomic part of the run's conversation: one model round with its answers, or a note."""

    messages: tuple[ChatMessage, ...]
    round: bool
    tokens: int


def units_of(messages: Sequence[ChatMessage]) -> tuple[Unit, ...]:
    """Group the runtime messages into rounds and single notes, preserving order."""
    units: list[Unit] = []
    index = 0
    while index < len(messages):
        message = messages[index]
        if message.role is Role.ASSISTANT and message.tool_calls:
            group = [message]
            index += 1
            while index < len(messages) and messages[index].role is Role.TOOL:
                group.append(messages[index])
                index += 1
            items = tuple(group)
            units.append(
                Unit(items, round=True, tokens=sum(message_tokens(item) for item in items))
            )
            continue
        units.append(Unit((message,), round=False, tokens=message_tokens(message)))
        index += 1
    return tuple(units)


def units_tokens(units: Sequence[Unit]) -> int:
    """The token estimate of a sequence of units."""
    return sum(unit.tokens for unit in units)


def wrap_like(parsed: ParsedResult, inner: str) -> str:
    """Put an inner text inside the same wrapper markers the original result had."""
    if parsed.opening is None or parsed.closing is None:
        return inner
    return f"{parsed.opening}\n{inner}\n{parsed.closing}"


def _target_value(parsed: ParsedResult) -> JsonValue | None:
    """The value worth cutting: the already cut result inside an existing digest envelope."""
    value = parsed.value
    if isinstance(value, dict) and value.get("truncated") is True and "result" in value:
        return value["result"]
    return value


def _original_omitted(parsed: ParsedResult) -> dict[str, int]:
    """The omitted counts an existing digest envelope carried."""
    value = parsed.value
    if not isinstance(value, dict):
        return {}
    raw = value.get("omitted")
    if not isinstance(raw, dict):
        return {}
    return {str(key): int(count) for key, count in raw.items() if isinstance(count, int)}


def result_excerpt(parsed: ParsedResult, budget: int) -> str:
    """A safe short excerpt of a tool result, keeping its wrapper and list counts."""
    if budget <= 0:
        return ""
    wrapper = parsed.opening is not None and parsed.closing is not None
    overhead = estimate_tokens(f"{parsed.opening}\n\n{parsed.closing}") if wrapper else 0
    room = max(budget - overhead - 2, 1)
    if parsed.value is not None:
        target = _target_value(parsed)
        cut = digest(target, room)
        if cut is not None:
            data: JsonValue = cut.value
            omitted = _original_omitted(parsed) or dict(cut.omitted)
            if omitted:
                omitted_json: dict[str, JsonValue] = {
                    str(key): int(count) for key, count in omitted.items()
                }
                data = {"omitted": omitted_json, "result": cut.value}
            text = wrap_like(parsed, compact(data))
            if estimate_tokens(text) <= budget:
                return text
    clipped = wrap_like(parsed, clip(parsed.inner, room))
    if estimate_tokens(clipped) <= budget:
        return clipped
    return clip(clipped, budget)


def compressed_result(parsed: ParsedResult, ref: str, budget: int, note: str) -> str:
    """A result replaced in place by its reference and a short digest within `budget`."""
    envelope: dict[str, JsonValue] = {
        "truncated": True, "result_ref": ref, "note": note,
    }  # fmt: skip
    value = parsed.value
    if isinstance(value, dict) and isinstance(value.get("sources"), list):
        envelope["sources"] = value["sources"]
    omitted = _original_omitted(parsed)
    if omitted:
        envelope["omitted"] = {str(key): int(count) for key, count in omitted.items()}
    wrapper = estimate_tokens(f"{parsed.opening}\n\n{parsed.closing}") if parsed.wrapped else 0
    room = budget - wrapper - estimate_tokens(compact(envelope)) - 4
    target = _target_value(parsed)
    if room > 0 and target is not None:
        cut = digest(target, room)
        if cut is not None:
            envelope["result"] = cut.value
            if not omitted and cut.omitted:
                envelope["omitted"] = {str(key): int(count) for key, count in cut.omitted.items()}
    text = wrap_like(parsed, compact(envelope))
    if estimate_tokens(text) <= budget:
        return text
    envelope.pop("result", None)
    minimal = wrap_like(parsed, compact(envelope))
    if estimate_tokens(minimal) <= budget:
        return minimal
    return minimal
