"""Leo's `catalog` toolset: the account's products and the market (G8.7).

One read over the products the account trades: a supplier's own catalogue, or the market a
store buys from. The account is the thread's, never an id the model names, so a question
asked in one account never reads another's rows.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.market_query import MarketFilters
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.channels.agent_match import MATCH, match_tool
from gorbusha.features.catalog.channels.agent_product import PRODUCT, product_tool
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "catalog"
BUDGET: Final = 4_000


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class SearchProducts(Strict):
    """Which products to find."""

    query: str = Field(
        min_length=1, max_length=120, description="Words of a product's name, brand or SKU."
    )
    limit: int = Field(default=10, ge=1, le=20, description="How many products to return.")


class FoundProduct(BaseModel):
    """One product the account trades."""

    key: str = Field(description="The product's key in the catalogue.")
    name: str = Field(description="The product's name.")
    brand: str = Field(description="The brand.")
    category: str = Field(description="The category.")
    price: Decimal = Field(description="The price the account sees, in the account's currency.")
    stock: int | None = Field(description="Units in stock; null when unknown.")
    offers: int = Field(description="How many offers of the product the account has.")
    supplier: str | None = Field(description="The supplier, for a store's market row.")
    listing_id: UUID | None = Field(description="The listing id, for a store's market row.")


class FoundProducts(BaseModel):
    """The products found, with more of them behind the limit."""

    products: list[FoundProduct] = Field(description="The products, best match first.")
    more: bool = Field(description="Whether the account has more products matching.")


SEARCH_PRODUCTS: Final = ToolSpec(
    name="catalog.search_products",
    toolset=TOOLSET,
    description=(
        "Find products in the account's catalogue: its own products when the account sells, "
        "or the suppliers' offers when it buys. Returns names, categories, prices, stock and "
        "suppliers. Use it for questions about products, prices and availability."
    ),
    input=SearchProducts,
    output=FoundProducts,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
CATALOG_TOOLS: Final = (SEARCH_PRODUCTS, PRODUCT, MATCH)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def catalog_tools(transactions: HomeTransactions, ports: PortDirectory) -> tuple[AgentTool, ...]:
    """The bound catalogue read of Leo's `catalog` toolset."""
    reads, market = CatalogReads(transactions), MarketReads(transactions)

    async def search(arguments: SearchProducts, context: ToolContext) -> ToolResult[FoundProducts]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, context.scope.home, org)
        if kind is AccountKind.SUPPLIER:
            own = await reads.products(
                context.scope.home,
                org,
                CatalogFilters(query=arguments.query),
                PageRequest(arguments.limit),
            )
            mine = [
                FoundProduct(
                    key=item.key,
                    name=item.name,
                    brand=item.brand,
                    category=item.category,
                    price=item.sale,
                    stock=item.stock,
                    offers=item.offers_count,
                    supplier=None,
                    listing_id=None,
                )
                for item in own.items
            ]
            return ToolResult(FoundProducts(products=mine, more=own.next_cursor is not None))
        if kind is AccountKind.STORE:
            offers = await market.rows(
                context.scope.home,
                MarketFilters(query=arguments.query),
                PageRequest(arguments.limit),
            )
            bought = [
                FoundProduct(
                    key=item.key,
                    name=item.name,
                    brand=item.brand,
                    category=item.category,
                    price=item.price,
                    stock=item.stock,
                    offers=item.offers_count,
                    supplier=item.supplier.name,
                    listing_id=item.listing_id,
                )
                for item in offers.items
            ]
            return ToolResult(FoundProducts(products=bought, more=offers.next_cursor is not None))
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)

    return (
        ReadTool(SEARCH_PRODUCTS, search),
        product_tool(transactions, ports),
        match_tool(transactions, ports),
    )
