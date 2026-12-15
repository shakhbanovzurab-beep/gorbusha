"""Leo's `catalog.compare`: the same product across a store's suppliers (ADR 0097, 0098 LO-D7).

The listings that fit the words are grouped by the sameness key — the same brand, model,
memory, RAM and colour — so a store sees where the very same product overlaps between
suppliers, at which price, stock and country, and where one supplier lists it twice. The
prices are those an order is charged now, and the stock is what is left to order.
"""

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
from gorbusha.features.catalog.application.market_offer_search import MarketOfferSearch
from gorbusha.features.catalog.contracts.market_offers import MarketOffer
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

OFFERS_LIMIT: Final = 400


class CompareArgs(BaseModel):
    """Which product to compare across suppliers."""

    model_config = {"extra": "forbid"}

    query: str = Field(
        min_length=2,
        max_length=200,
        description="The product in the words its listings carry, e.g. 'iPhone 18 256GB Black'.",
    )
    country: str | None = Field(
        default=None, pattern=r"^[A-Za-z]{2}$", description="Only offers from this country code."
    )
    limit: int = Field(default=8, ge=1, le=20, description="How many products to return.")


class SupplierOffer(BaseModel):
    """One supplier's listing of the product."""

    supplier_id: UUID = Field(description="The supplier's id.")
    supplier: str = Field(description="The supplier's name.")
    product_id: UUID = Field(description="The listing's product id.")
    name: str = Field(description="The name this supplier gives it.")
    price: Decimal = Field(description="Unit price an order is charged now.")
    available: int | None = Field(description="Units left to order; null when not counted.")
    country: str | None = Field(description="Country of the listing's goods.")
    countries: list[str] = Field(description="Every country this supplier has it from.")
    min_order: int = Field(description="The supplier's minimum order; 0 for none.")


class ProductGroup(BaseModel):
    """One exact product and every supplier's offer of it."""

    product: str = Field(description="Its key; orders.plan_purchase takes it as `product`.")
    name: str = Field(description="Its name at the cheapest supplier.")
    storage: str | None = Field(description="Its memory.")
    color: str | None = Field(description="Its colour.")
    offers: list[SupplierOffer] = Field(description="Every listing, cheapest first.")
    best_price: Decimal = Field(description="The lowest price.")
    best_supplier: str = Field(description="Who offers it.")
    spread: Decimal = Field(description="Highest minus lowest price.")
    suppliers: int = Field(description="How many suppliers list it: more than one is an overlap.")
    duplicates: int = Field(description="Extra listings of it at the same supplier.")


class CompareOutput(BaseModel):
    """The products that fit, each with its suppliers' offers."""

    products: list[ProductGroup] = Field(description="Products, most suppliers first.")
    more: bool = Field(description="Whether more products fit the words.")


COMPARE: Final = ToolSpec(
    name="catalog.compare",
    toolset="catalog",
    description=(
        "Compare one product across a store's suppliers: groups the market's listings that fit "
        "the words by exact product (model, memory, colour; the country per offer) and gives "
        "each supplier's current price, stock and country, the cheapest offer, the price spread, "
        "overlaps between suppliers and duplicate listings. Use it before buying."
    ),
    input=CompareArgs,
    output=CompareOutput,
    effect=ToolEffect.READ,
    result_budget=5_000,
    timeout=timedelta(seconds=15),
)


def _group(product: str, offers: Sequence[MarketOffer]) -> ProductGroup:
    ordered = sorted(offers, key=lambda offer: (offer.price, offer.supplier_name))
    suppliers = {offer.supplier_id for offer in ordered}
    return ProductGroup(
        product=product, name=ordered[0].name, storage=ordered[0].storage,
        color=ordered[0].color,
        offers=[
            SupplierOffer(
                supplier_id=o.supplier_id, supplier=o.supplier_name, product_id=o.product_id,
                name=o.name, price=o.price, available=o.available, country=o.country,
                countries=list(o.countries), min_order=o.min_order,
            )
            for o in ordered
        ],
        best_price=ordered[0].price, best_supplier=ordered[0].supplier_name,
        spread=ordered[-1].price - ordered[0].price, suppliers=len(suppliers),
        duplicates=len(ordered) - len(suppliers),
    )  # fmt: skip


def compare_tool(
    transactions: Transactions, ports: PortDirectory
) -> ReadTool[CompareArgs, CompareOutput]:
    """The bound comparison of Leo's `catalog` toolset, for a store."""
    search = MarketOfferSearch(transactions)

    async def compare(arguments: CompareArgs, context: ToolContext) -> ToolResult[CompareOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            facts = await ports.get(ACCOUNT_READER).account(session, org)
        if facts is None or facts.kind is not AccountKind.STORE:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        country = arguments.country.upper() if arguments.country else None
        groups: dict[str, list[MarketOffer]] = {}
        for offer in await search.find(arguments.query, OFFERS_LIMIT):
            if country is None or offer.country == country:
                groups.setdefault(offer.sameness, []).append(offer)
        ranked = sorted(
            (_group(product, offers) for product, offers in groups.items()),
            key=lambda group: (-group.suppliers, group.best_price),
        )
        return ToolResult(
            CompareOutput(products=ranked[: arguments.limit], more=len(ranked) > arguments.limit)
        )

    return ReadTool(COMPARE, compare)
