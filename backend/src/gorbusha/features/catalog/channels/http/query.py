"""The supplier's catalogue SQL (`/v1/catalog/query`, G1.6)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.sql_query import (
    SqlAnswer,
    SqlRunner,
    StoreSqlRunner,
)
from gorbusha.features.catalog.channels.http.access import (
    AccountAccess,
    require_prices,
    require_store,
)


class SqlBody(BaseModel):
    """The statement the supplier writes."""

    model_config = ConfigDict(extra="forbid")

    sql: Annotated[str, Field(min_length=1, max_length=4000)]


class SqlResultOut(BaseModel):
    """Columns, rows and a readable refusal; a malformed statement is not a 500."""

    columns: list[str]
    rows: list[list[object]]
    error: str | None
    duration_ms: int


def answer_out(answer: SqlAnswer) -> SqlResultOut:
    return SqlResultOut(
        columns=answer.columns,
        rows=answer.rows,
        error=answer.error,
        duration_ms=answer.duration_ms,
    )


def build_query_router(
    runner: SqlRunner, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """One allowed statement over the supplier's catalogue tables."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)

    @router.post("/query")
    async def run_query(
        body: SqlBody,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> SqlResultOut:
        """Run one statement; row-level security keeps every row inside the account."""
        return answer_out(await runner.run(access.home, access.account_id, body.sql))

    return router


def build_store_query_router(
    runner: StoreSqlRunner, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The shop's read-only SQL over the market views and the public supplier directory."""
    router = APIRouter(prefix="/v1/store", tags=["catalog"])
    dependency = require_store(transactions, ports)

    @router.post("/query")
    async def run_store_query(
        body: SqlBody,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> SqlResultOut:
        """Run one read-only statement; writes and internal tables are refused."""
        return answer_out(await runner.run(access.home, access.account_id, body.sql))

    return router
