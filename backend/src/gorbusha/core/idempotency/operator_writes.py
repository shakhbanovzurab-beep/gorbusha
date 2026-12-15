"""An admin operation bound as Leo's write: planned, carded, then run once (ADR 0098 LO-D6).

The plan checks the caller is the platform operator, freezes the target and how the card names
it; the card shows whom it concerns, the details and the text it sends, in the operator's
words; the operation runs once per idempotency key, in the transaction that keeps the key. A
refusal of the slice — an unknown target, a state that forbids the move — is the tool's error.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import structlog
from pydantic import BaseModel, JsonValue

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import (
    DETAILS,
    SUBJECT,
    TEXT,
    error_of,
    is_platform_operator,
)
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Planned:
    """An admin operation as the operator approves it: the target, how the card names it, and
    what the operation needs, as JSON."""

    targets: tuple[str, ...]
    subject: str
    details: str
    data: dict[str, JsonValue] = field(default_factory=dict)
    text: str | None = None


type Describe[I] = Callable[[I], Awaitable[Planned | ToolError]]
type Act[O] = Callable[[dict[str, JsonValue]], Awaitable[O]]


class OperatorWrite[I: BaseModel, O: BaseModel]:
    """One admin operation bound as a write: planned and carded, then run once per key."""

    def __init__(
        self,
        spec: ToolSpec[I, O],
        steps: tuple[Describe[I], Act[O]],
        ledger: tuple[Transactions, ActionItems],
    ) -> None:
        self._spec = spec
        self._describe, self._act = steps
        self._transactions, self._items = ledger
        self._wording = spec.previews[0]

    async def plan(self, arguments: I, context: ToolContext) -> PlannedEffect | ToolError:
        """The target checked and frozen with its name; nothing changes yet."""
        if not is_platform_operator(context.scope):
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            planned = await self._describe(arguments)
        except AppError as error:
            return ToolError(error_of(error))
        if isinstance(planned, ToolError):
            return planned
        data: dict[str, JsonValue] = {
            **planned.data, SUBJECT: planned.subject, DETAILS: planned.details,
        }  # fmt: skip
        if planned.text is not None:
            data[TEXT] = planned.text
        return PlannedEffect(planned.targets, data)

    async def preview(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        """The card: whom it concerns, the details, the text it sends."""
        del context
        params = {name: _text(planned.data.get(name)) for name in self._wording.params}
        return Preview(self._wording.key, params)

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[O]:
        """The operation, once under the key; a refusal of its slice is the tool's error."""
        if not is_platform_operator(context.scope):
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        data = dict(planned.data)
        try:
            async with self._transactions.begin(context.scope) as session:
                item = (key, self._spec.name, len(planned.targets))
                outcome = await self._items.once(
                    session, item, self._spec.output, lambda: self._act(data)
                )
        except AppError as error:
            log.info("Операция администратора отклонена", tool=self._spec.name, code=error.code)
            return ToolResult.failed(error_of(error))
        return ToolResult(outcome)

    def tool(self) -> WriteTool[Any, Any]:
        """The bound write."""
        return WriteTool(self._spec, self.plan, self.preview, self.execute)


def _text(value: JsonValue | None) -> str | None:
    return None if value is None else str(value)
