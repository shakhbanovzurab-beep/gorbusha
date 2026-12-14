"""Leo's `catalog.change_rows`: a supplier's catalogue rows changed by SQL, on a card (ADR 0098
LO-D4).

The SQL console lets the person change their own rows by hand; Leo does it only through a card
that shows the exact statement and how many rows it changes. The count is the database's: the
plan rehearses the statement in a savepoint that is rolled back, under the account's row-level
security. On approval the statement runs once under the item's key and must change exactly the
rows the card showed — rows that moved since then make it a conflict, rolled back, never a
blind change. A change can only be undone by another one, so the card is irreversible. After
it the account's market listings are rebuilt, so the stores see the new prices and stock.
"""

from datetime import timedelta
from typing import Final
from uuid import UUID

import structlog
from pydantic import BaseModel, Field, JsonValue
from sqlalchemy import exc

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.sql_guard import SqlRefusalError
from gorbusha.core.db.sql_writes import SqlWrites
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.sql_query import catalog_writes
from gorbusha.features.catalog.application.tasks import (
    RECOMPUTE_LISTINGS,
    CatalogTaskSender,
    RecomputePayload,
)
from gorbusha.features.catalog.channels.agent_rows_words import ROWS_WORDING
from gorbusha.features.catalog.domain.markup import MarkupScope
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

log = structlog.stdlib.get_logger(__name__)
TOOL: Final = "catalog.change_rows"


class ChangeRows(BaseModel):
    """One statement that changes the supplier's own catalogue rows."""

    model_config = {"extra": "forbid"}

    sql: str = Field(
        min_length=1,
        max_length=4_000,
        description=(
            "One INSERT, UPDATE, DELETE or TRUNCATE over the tables catalog.schema lists, such "
            "as catalog_products, product_offers, markup_rules or markup_overrides. Narrow it "
            "with WHERE to exactly the rows the person means. No comments, semicolons or "
            "schema changes."
        ),
    )


class RowsChanged(BaseModel):
    """What the statement did."""

    rows: int = Field(description="How many rows it changed.")


ROWS: Final = ToolSpec(
    name=TOOL,
    toolset="catalog_sql",
    description=(
        "Change rows of the supplier's own catalogue with one SQL statement: prices, stock, "
        "names, categories, markups. Read the rows with catalog.query first. The person "
        "approves a card with the statement and how many rows it changes; it runs only if it "
        "still changes exactly that many, and the market listings are rebuilt after it."
    ),
    input=ChangeRows,
    output=RowsChanged,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("catalog",),
    result_budget=400,
    timeout=timedelta(seconds=20),
    previews=(ROWS_WORDING,),
)


class _RefusedError(Exception):
    """The statement did not run: the transaction rolls back, the item fails with the code."""

    def __init__(self, code: ToolErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


class _Rows:
    """The rehearsal, the change and the rebuild one bound tool shares."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[ActionItems, CatalogTaskSender],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._items, self._tasks = parts
        self._writes: SqlWrites = catalog_writes(transactions)

    async def plan(self, arguments: ChangeRows, context: ToolContext) -> PlannedEffect | ToolError:
        """The statement frozen with the rows it changes now, for a supplier only."""
        org = context.scope.org_id
        if org is None or not await self._supplier(org):
            return ToolError(ToolErrorCode.FORBIDDEN)
        rehearsal = await self._writes.rehearse(org, arguments.sql)
        if rehearsal.error is not None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "sql"})
        if rehearsal.rows == 0:
            return ToolError(ToolErrorCode.NOT_FOUND)
        data: dict[str, JsonValue] = {"sql": rehearsal.statement, "rows": rehearsal.rows}
        return PlannedEffect((f"rows:{rehearsal.rows}",), data, org_id=org)

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        """The statement and the count the card shows."""
        del context
        return Preview(
            ROWS_WORDING.key,
            {"rows": int(str(planned.data["rows"])), "sql": str(planned.data["sql"])},
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[RowsChanged]:
        """The statement applied once, if it still changes the rows the card showed."""
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        sql, rows = str(planned.data["sql"]), int(str(planned.data["rows"]))
        try:
            async with self._transactions.begin(context.scope) as session:

                async def effect() -> RowsChanged:
                    try:
                        changed = await self._writes.apply(session, sql)
                    except SqlRefusalError as refusal:
                        raise _RefusedError(ToolErrorCode.INVALID_ARGUMENTS) from refusal
                    except exc.DBAPIError as error:
                        raise _RefusedError(ToolErrorCode.FAILED) from error
                    if changed != rows:
                        raise _RefusedError(ToolErrorCode.CONFLICT)
                    return RowsChanged(rows=changed)

                outcome = await self._items.once(session, (key, TOOL, rows), RowsChanged, effect)
        except _RefusedError as refused:
            log.info("Правка строк каталога отклонена", code=refused.code.value)
            return ToolResult.failed(refused.code)
        await self._rebuild(org)
        return ToolResult(outcome)

    async def _supplier(self, org: UUID) -> bool:
        async with self._transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, org)
        return facts is not None and facts.kind is AccountKind.SUPPLIER

    async def _rebuild(self, org: UUID) -> None:
        """Queue the rebuild of the account's listings; the change stands without it, and the
        next recompute catches up."""
        payload = RecomputePayload(org_id=org, markup_scope=MarkupScope.ALL.value, target=None)
        try:
            await self._tasks.send(RECOMPUTE_LISTINGS, payload)
        except TaskQueueUnavailableError:
            log.warning("Пересборка витрины после правки строк не поставлена в очередь")


def rows_tool(
    transactions: Transactions,
    ports: PortDirectory,
    parts: tuple[ActionItems, CatalogTaskSender],
) -> WriteTool[ChangeRows, RowsChanged]:
    """The bound row change of Leo's `catalog_sql` toolset."""
    rows = _Rows(transactions, ports, parts)
    return WriteTool(ROWS, rows.plan, rows.preview, rows.execute)
