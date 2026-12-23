"""Leo's `catalog.search_products`: the products the account trades, by words (G8.7).

A supplier's own catalogue, or the market a store buys from. The account is the thread's,
never an id the model names, so a question asked in one account never reads another's rows.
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
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.market_query import MarketFilters
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.channels.agent_account import Strict, account_kind
from gorbusha.features.workspaces.contracts import AccountKind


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
    toolset="catalog",
    description=(
        "Find products in the account's catalogue: its own products when the account sells, "
        "or the suppliers' offers when it buys. Returns names, categories, prices, stock and "
        "suppliers. Use it for questions about products, prices and availability."
    ),
    input=SearchProducts,
    output=FoundProducts,
    effect=ToolEffect.READ,
    result_budget=4_000,
    timeout=timedelta(seconds=5),
)


async def _own(reads: CatalogReads, org: UUID, arguments: SearchProducts) -> FoundProducts:
    """The supplier's own products the words fit."""
    page = await reads.products(
        org, CatalogFilters(query=arguments.query), PageRequest(arguments.limit)
    )
    found = [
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
        for item in page.items
    ]
    return FoundProducts(products=found, more=page.next_cursor is not None)


async def _bought(market: MarketReads, arguments: SearchProducts) -> FoundProducts:
    """The market's rows the words fit, as a store sees them."""
    page = await market.rows(MarketFilters(query=arguments.query), PageRequest(arguments.limit))
    found = [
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
        for item in page.items
    ]
    return FoundProducts(products=found, more=page.next_cursor is not None)


def search_tool(
    transactions: Transactions, ports: PortDirectory, market: MarketReads
) -> ReadTool[SearchProducts, FoundProducts]:
    """The bound product search of the thread's account."""
    reads = CatalogReads(transactions)

    async def search(arguments: SearchProducts, context: ToolContext) -> ToolResult[FoundProducts]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await account_kind(transactions, ports, org)
        if kind is AccountKind.SUPPLIER:
            return ToolResult(await _own(reads, org, arguments))
        if kind is AccountKind.STORE:
            return ToolResult(await _bought(market, arguments))
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)

    return ReadTool(SEARCH_PRODUCTS, search)
