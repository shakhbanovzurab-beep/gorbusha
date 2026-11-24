"""Leo's `catalog.product`: one product with its prices, cost, margin and offers (G8.7).

The search tool names a product; this one opens it. A supplier sees cost, sale, markup and
the price history the catalogue keeps; a store sees the supplier's offer. The account comes
from the thread, never from the model.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "catalog"
BUDGET: Final = 4_000


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class ProductArgs(Strict):
    key: str | None = Field(
        default=None,
        max_length=80,
        description=(
            "The product's key from catalog.search_products; for a supplier's own catalogue."
        ),
    )
    listing_id: UUID | None = Field(
        default=None,
        description="The listing id from catalog.search_products; for a store's market row.",
    )


class ProductOffer(BaseModel):
    vendor: str | None = Field(description="The supplier whose offer this is, for a supplier.")
    price: Decimal = Field(description="The offer's price, in the account's currency.")
    stock: int | None = Field(description="Units in stock; null when unknown.")
    sku: str | None = Field(description="The vendor's SKU.")
    country: str | None = Field(description="The offer's country.")
    uploaded_at: datetime | None = Field(description="When the price list gave this offer.")


class ProductDetail(BaseModel):
    key: str = Field(description="The product's key.")
    name: str = Field(description="The product's name.")
    brand: str = Field(description="The brand.")
    storage: str | None = Field(description="The storage or variant.")
    category: str = Field(description="The category.")
    purchase: Decimal | None = Field(description="Purchase cost, for a supplier.")
    sale: Decimal | None = Field(description="Sale price or the market price.")
    margin: Decimal | None = Field(description="Money between purchase and sale, for a supplier.")
    margin_percent: Decimal | None = Field(
        description="Margin as a percent of the sale, for a supplier."
    )
    markup_kind: str | None = Field(description="How the sale price is marked up, for a supplier.")
    markup_value: Decimal | None = Field(description="The markup's value, for a supplier.")
    stock: int | None = Field(description="Units in stock; null when unknown.")
    currency: str | None = Field(description="The market row's currency, for a store.")
    supplier: str | None = Field(description="The supplier's name, for a store.")
    supplier_city: str | None = Field(description="The supplier's city, for a store.")
    supplier_rating: Decimal | None = Field(description="The supplier's rating, for a store.")
    delivery_days: int | None = Field(description="The supplier's delivery days, for a store.")
    offers: list[ProductOffer] = Field(description="Every offer of the product, cheapest first.")
    updated_at: datetime | None = Field(description="When the product last changed.")


PRODUCT: Final = ToolSpec(
    name="catalog.product",
    toolset=TOOLSET,
    description=(
        "Open one product from catalog.search_products: its name, category, stock, every "
        "offer and — for a supplier — the purchase cost, sale price, margin and markup. Use "
        "it to compare offers and reason about a product's profitability."
    ),
    input=ProductArgs,
    output=ProductDetail,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def product_tool(
    transactions: HomeTransactions, ports: PortDirectory
) -> ReadTool[ProductArgs, ProductDetail]:
    own_reads = CatalogReads(transactions)
    market = MarketReads(transactions)

    async def product(arguments: ProductArgs, context: ToolContext) -> ToolResult[ProductDetail]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, context.scope.home, org)
        try:
            if kind is AccountKind.SUPPLIER and arguments.key:
                own_found = await own_reads.product(context.scope.home, org, arguments.key)
                return ToolResult(
                    ProductDetail(
                        key=own_found.key,
                        name=own_found.name,
                        brand=own_found.brand,
                        storage=own_found.storage,
                        category=own_found.category,
                        purchase=own_found.purchase,
                        sale=own_found.sale,
                        margin=own_found.margin,
                        margin_percent=own_found.margin_percent,
                        markup_kind=own_found.markup_kind,
                        markup_value=own_found.markup_value,
                        stock=own_found.stock,
                        currency=None,
                        supplier=None,
                        supplier_city=None,
                        supplier_rating=None,
                        delivery_days=None,
                        offers=[
                            ProductOffer(
                                vendor=offer.vendor,
                                price=offer.price,
                                stock=offer.stock,
                                sku=offer.sku,
                                country=offer.country,
                                uploaded_at=offer.uploaded_at,
                            )
                            for offer in own_found.offers
                        ],
                        updated_at=own_found.updated_at,
                    )
                )
            if kind is AccountKind.STORE and arguments.listing_id:
                market_found = await market.detail(context.scope.home, arguments.listing_id)
                return ToolResult(
                    ProductDetail(
                        key=market_found.key,
                        name=market_found.name,
                        brand=market_found.brand,
                        storage=market_found.storage,
                        category=market_found.category,
                        purchase=None,
                        sale=market_found.price,
                        margin=None,
                        margin_percent=None,
                        markup_kind=None,
                        markup_value=None,
                        stock=market_found.stock,
                        currency=market_found.currency,
                        supplier=market_found.supplier.name,
                        supplier_city=market_found.supplier.city,
                        supplier_rating=market_found.supplier.rating,
                        delivery_days=market_found.supplier.delivery_days,
                        offers=[
                            ProductOffer(
                                vendor=None,
                                price=offer.price,
                                stock=offer.stock,
                                sku=offer.sku,
                                country=offer.country,
                                uploaded_at=offer.uploaded_at,
                            )
                            for offer in market_found.offers
                        ],
                        updated_at=None,
                    )
                )
        except AppError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="key, listing_id")

    return ReadTool(PRODUCT, product)
