"""The administrator's Leo reads every supplier's offers (ADR 0098 LO-D6).

`marketplace.offers` finds the market's orderable listings by the words of a product — each
supplier's price, stock left after reservations, country and minimum order — as a store's
purchase plan reads them, optionally of one supplier only. It is the operator's alone.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.features.catalog.contracts.market_offers import MarketOffers

# Поиск берёт с запасом: фильтр по поставщику идёт после него.
SEARCHED: Final = 500


class OffersIn(BaseModel):
    model_config = {"extra": "forbid"}

    query: str = Field(min_length=1, max_length=200, description="Words of a product.")
    supplier_id: UUID | None = Field(default=None, description="Only this supplier's offers.")
    limit: int = Field(default=40, ge=1, le=200, description="How many offers, cheapest first.")


class OfferOut(BaseModel):
    supplier_id: UUID = Field(description="The supplier's account.")
    supplier: str = Field(description="The supplier's name.")
    product_id: UUID = Field(description="The supplier's catalogue product.")
    name: str = Field(description="The product.")
    country: str | None = Field(description="The country of the offer priced.")
    price: Decimal = Field(description="The price an order is charged now.")
    currency: str = Field(description="Its currency.")
    available: int | None = Field(description="Units left after reservations; null if untracked.")
    min_order: int = Field(description="The supplier's minimum order; 0 for none.")


class OffersOut(BaseModel):
    offers: list[OfferOut] = Field(description="Cheapest first.")


MARKET_OFFERS_SPEC: Final = ToolSpec(
    name="marketplace.offers", toolset="marketplace",
    description=(
        "Find every supplier's offers of a product on the platform: price, stock left, "
        "country and minimum order, cheapest first; optionally of one supplier."
    ),
    input=OffersIn, output=OffersOut, effect=ToolEffect.READ, result_budget=6_000,
    timeout=timedelta(seconds=20), step_detail="query", operator=True, mcp=False,
)  # fmt: skip


def market_admin_tools(offers: MarketOffers) -> tuple[AgentTool, ...]:
    """The operator's search of the market's offers."""

    async def find(arguments: OffersIn, context: ToolContext) -> ToolResult[OffersOut]:
        del context
        found = await offers.find(arguments.query, SEARCHED)
        chosen = [
            offer
            for offer in found
            if arguments.supplier_id is None or offer.supplier_id == arguments.supplier_id
        ]
        return ToolResult(
            OffersOut(
                offers=[
                    OfferOut(
                        supplier_id=offer.supplier_id,
                        supplier=offer.supplier_name,
                        product_id=offer.product_id,
                        name=offer.name,
                        country=offer.country,
                        price=offer.price,
                        currency=offer.currency,
                        available=offer.available,
                        min_order=offer.min_order,
                    )
                    for offer in chosen[: arguments.limit]
                ]
            )
        )

    return (ReadTool(MARKET_OFFERS_SPEC, operator_only(find)),)
