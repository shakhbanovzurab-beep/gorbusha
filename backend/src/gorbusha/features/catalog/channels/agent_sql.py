"""Leo's SQL reads of the catalogue: the schema, one query and the page's editor (G1.6, G8.7).

Leo reads the catalogue's own tables by SQL from its side of the market: a supplier its
catalogue, price lists, markups and listings; a store its market's views and the public
supplier directory. Every statement Leo runs here only reads — a change of rows goes through
`catalog.change_rows`, whose card says how many rows it changes (ADR 0098 LO-D4) — and
row-level security keeps every row inside the thread's account.
"""

from datetime import timedelta
from typing import Final, cast
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.client import SQL
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.sql_query import SqlAnswer
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.schema import CatalogSchema, TableFacts
from gorbusha.features.catalog.application.sql_query import (
    ALLOWED_TABLES,
    MAX_ROWS,
    STORE_ALLOWED_TABLES,
    SqlRunner,
    StoreSqlRunner,
)
from gorbusha.features.catalog.channels.agent_sql_models import (
    ProductQueryOut,
    QueryProducts,
    SchemaArgs,
    SchemaOutput,
    SqlInput,
    SqlOutput,
    TableSchema,
)
from gorbusha.features.catalog.domain.sql_style import format_sql
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "catalog_sql"
BUDGET: Final = 4_000
EDITOR_ROWS: Final = 50


QUERY: Final = ToolSpec(
    name="catalog.query",
    toolset=TOOLSET,
    description=(
        "Run one read-only SQL statement, SELECT or WITH, over the catalogue tables and views "
        "of this account: a supplier's catalog_products, product_offers, vendors, price lists, "
        "markup rules and listings; a store's market_catalog, market_offers, market_listings "
        "and the supplier directory. Call catalog.schema first for the columns and sample "
        "rows. To change rows, use catalog.change_rows."
    ),
    input=QueryProducts,
    output=ProductQueryOut,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=10),
    error_field="error",
)
SCHEMA: Final = ToolSpec(
    name="catalog.schema",
    toolset=TOOLSET,
    description=(
        "Read the catalogue's SQL schema before writing a query: every table and view this "
        "account may query, with its columns. With table='…' it also returns the row count "
        "and a few real rows, so you can see the data's shape and contents."
    ),
    input=SchemaArgs,
    output=SchemaOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
SQL_EDITOR: Final = ToolSpec(
    name=SQL,
    toolset=TOOLSET,
    description=(
        "Change the SQL editor on the products page, and see what a query returns: set or "
        "append formatted SQL, clear it, or run a read-only statement here and in the editor. "
        "A run returns its columns and up to 50 rows; use catalog.query for larger analysis."
    ),
    input=SqlInput,
    output=SqlOutput,
    effect=ToolEffect.CLIENT,
    result_budget=BUDGET,
    step_detail="action",
)
SQL_TOOLS: Final = (QUERY, SCHEMA, SQL_EDITOR)


async def _kind(transactions: Transactions, ports: PortDirectory, org: UUID) -> AccountKind | None:
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def _rows(answer: SqlAnswer) -> list[dict[str, JsonValue]]:
    return [
        {column: cast(JsonValue, value) for column, value in zip(answer.columns, row, strict=True)}
        for row in answer.rows
    ]


class _SqlReads:
    """The account's read-only SQL, by its side of the market."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def answer(self, org: UUID, sql: str, max_rows: int | None = None) -> SqlAnswer | None:
        """The statement's rows as the account reads them; None outside a supplier or a store."""
        kind = await _kind(self._transactions, self._ports, org)
        limit = MAX_ROWS if max_rows is None else max_rows
        if kind is AccountKind.SUPPLIER:
            return await SqlRunner(self._transactions, max_rows=limit).run(org, sql)
        if kind is AccountKind.STORE:
            return await StoreSqlRunner(self._transactions, max_rows=limit).run(org, sql)
        return None

    async def query(
        self, arguments: QueryProducts, context: ToolContext
    ) -> ToolResult[ProductQueryOut]:
        org = context.scope.org_id
        answer = None if org is None else await self.answer(org, arguments.sql)
        if answer is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        rows = _rows(answer)
        return ToolResult(
            ProductQueryOut(
                columns=answer.columns, rows=rows, row_count=len(rows),
                truncated=answer.truncated, duration_ms=answer.duration_ms, error=answer.error,
            ),
            progress_key=answer.data_key(),
        )  # fmt: skip

    async def schema(self, arguments: SchemaArgs, context: ToolContext) -> ToolResult[SchemaOutput]:
        org = context.scope.org_id
        kind = None if org is None else await _kind(self._transactions, self._ports, org)
        if org is None or kind is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        allowed = STORE_ALLOWED_TABLES if kind is AccountKind.STORE else ALLOWED_TABLES
        try:
            tables = await CatalogSchema(self._transactions).read(
                org, arguments.table, arguments.sample_rows, allowed
            )
        except AppError as error:
            code = ToolErrorCode.NOT_FOUND if error.status == 404 else ToolErrorCode.FAILED
            return ToolResult.failed(code)
        return ToolResult(SchemaOutput(tables=[_table(table) for table in tables]))

    async def editor(self, arguments: SqlInput, context: ToolContext) -> ToolResult[SqlOutput]:
        if arguments.action in {"set", "append"} and not arguments.sql.strip():
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="sql")
        if arguments.action != "run":
            sql = format_sql(arguments.sql) if arguments.sql else ""
            return ToolResult(SqlOutput(action=arguments.action, sql=sql))
        org = context.scope.org_id
        statement = format_sql(arguments.sql)
        answer = None if org is None else await self.answer(org, statement, EDITOR_ROWS)
        if answer is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        rows = _rows(answer)
        return ToolResult(
            SqlOutput(
                action="run", sql=statement, columns=answer.columns, rows=rows,
                row_count=len(rows), truncated=answer.truncated,
                duration_ms=answer.duration_ms, error=answer.error,
            ),
            progress_key=answer.data_key(),
        )  # fmt: skip


def _table(table: TableFacts) -> TableSchema:
    """One table of the schema read as the model reads it."""
    sample = (
        None
        if table.row_count is None
        else [
            {key: cast(JsonValue, value) for key, value in row.items()}
            for row in (table.sample or ())
        ]
    )
    return TableSchema(
        name=table.name,
        columns=[column.words() for column in table.columns],
        row_count=table.row_count,
        sample=sample,
    )


def sql_tools(transactions: Transactions, ports: PortDirectory) -> tuple[AgentTool, ...]:
    """The bound schema, query and editor reads."""
    reads = _SqlReads(transactions, ports)
    return (
        ReadTool(QUERY, reads.query),
        ReadTool(SCHEMA, reads.schema),
        ReadTool(SQL_EDITOR, reads.editor),
    )
