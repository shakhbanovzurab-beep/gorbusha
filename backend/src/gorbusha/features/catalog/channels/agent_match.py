"""Leo's `catalog.match`: which catalogue product a raw vendor line means (G1.2).

The importer uses the same matcher; this tool lets Leo resolve a line a person pasted from
a workbook, see the best offer of each candidate, and explain why it chose one.
"""

import asyncio
from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads, CatalogRowFacts
from gorbusha.features.catalog.domain.matching import compare, identity
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "catalog"
BUDGET: Final = 3_500


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class MatchArgs(Strict):
    name: str = Field(
        min_length=1, max_length=300, description="The raw line from a vendor's file."
    )
    brand: str | None = Field(default=None, max_length=120, description="Its brand, when known.")
    limit: int = Field(default=5, ge=1, le=20, description="How many candidates to show.")


class Candidate(BaseModel):
    key: str = Field(description="The catalogue product's key.")
    name: str = Field(description="Its canonical name.")
    brand: str = Field(description="Its brand.")
    storage: str | None = Field(description="Its storage.")
    score: float = Field(description="How close the line is, 0–1.")
    offers: int = Field(description="How many offers the product has.")
    best_price: Decimal = Field(description="The best purchase price.")
    best_supplier: str = Field(description="The supplier of the best price.")
    country: str | None = Field(description="The best offer's country.")


class MatchOutput(BaseModel):
    candidates: list[Candidate] = Field(description="Closest products, best score first.")


MATCH: Final = ToolSpec(
    name="catalog.match",
    toolset=TOOLSET,
    description=(
        "Resolve a raw product line from a vendor's workbook to the account's catalogue: "
        "returns the closest products with their match score, best purchase price and "
        "supplier. Use it before comparing offers or when a file's spelling is unusual."
    ),
    input=MatchArgs,
    output=MatchOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=8),
)


async def _kind(transactions: Transactions, ports: PortDirectory, org: UUID) -> AccountKind | None:
    async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def _closest(arguments: MatchArgs, rows: Sequence[CatalogRowFacts]) -> list[Candidate]:
    """The products the line may mean, best score first."""
    wanted = identity(arguments.name, arguments.brand)
    found: list[tuple[float, CatalogRowFacts]] = []
    for row in rows:
        result = compare(wanted, identity(row.name, row.brand))
        if result is not None:
            found.append((result.score, row))
    found.sort(key=lambda item: item[0], reverse=True)
    return [_candidate(row, score) for score, row in found[: arguments.limit]]


def _candidate(row: CatalogRowFacts, score: float) -> Candidate:
    return Candidate(
        key=row.key,
        name=row.name,
        brand=row.brand,
        storage=row.storage,
        score=score,
        offers=row.offers_count,
        best_price=row.best_offer.price,
        best_supplier=row.best_offer.vendor,
        country=row.best_offer.country,
    )


def match_tool(
    transactions: Transactions, ports: PortDirectory
) -> ReadTool[MatchArgs, MatchOutput]:
    reads = CatalogReads(transactions)

    async def match(arguments: MatchArgs, context: ToolContext) -> ToolResult[MatchOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, org)
        if kind is not AccountKind.SUPPLIER:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        rows = await reads.all_rows(org, CatalogFilters(), limit=10_000)
        # Сравнение с тысячами названий занимает процессор: поток не держит event loop.
        found = await asyncio.to_thread(_closest, arguments, rows)
        return ToolResult(MatchOutput(candidates=found))

    return ReadTool(MATCH, match)
