"""Leo's `catalog.match`: which catalogue product a raw vendor line means (G1.2).

The importer uses the same matcher; this tool lets Leo resolve a line a person pasted from
a workbook, see the best offer of each candidate, and explain why it chose one.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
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
MATCH_TOOLS: Final = (MATCH,)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def match_tool(
    transactions: HomeTransactions, ports: PortDirectory
) -> ReadTool[MatchArgs, MatchOutput]:
    reads = CatalogReads(transactions)

    async def match(arguments: MatchArgs, context: ToolContext) -> ToolResult[MatchOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, context.scope.home, org)
        if kind is not AccountKind.SUPPLIER:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        wanted = identity(arguments.name, arguments.brand)
        rows = await reads.all_rows(context.scope.home, org, CatalogFilters(), limit=10_000)
        found: list[tuple[float, Candidate]] = []
        for row in rows:
            result = compare(wanted, identity(row.name, row.brand))
            if result is None:
                continue
            found.append(
                (
                    result.score,
                    Candidate(
                        key=row.key,
                        name=row.name,
                        brand=row.brand,
                        storage=row.storage,
                        score=result.score,
                        offers=row.offers_count,
                        best_price=row.best_offer.price,
                        best_supplier=row.best_offer.vendor,
                        country=row.best_offer.country,
                    ),
                )
            )
        found.sort(key=lambda item: item[0], reverse=True)
        return ToolResult(MatchOutput(candidates=[item[1] for item in found[: arguments.limit]]))

    return ReadTool(MATCH, match)
