"""Leo's `catalog.suppliers`: who stands behind the products (G8.7).

A supplier reads its own upstream vendors with their price lists; a store reads the market's
supplier directory as its "Suppliers" page shows it — the range, the terms and the public
contact card, so a question about a phone or a minimum order is answered from here.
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
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.market_suppliers import MarketSupplierFacts
from gorbusha.features.catalog.application.vendors import VendorFacts, Vendors
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind


class SuppliersArgs(BaseModel):
    """Which suppliers or vendors to list."""

    model_config = {"extra": "forbid"}

    query: str | None = Field(
        default=None, max_length=120, description="Words of a supplier's or vendor's name."
    )
    limit: int = Field(default=20, ge=1, le=50, description="How many suppliers to return.")


class SupplierItem(BaseModel):
    """One upstream vendor of a supplier, or one supplier of the store's market."""

    id: UUID = Field(description="The supplier's or vendor's id.")
    name: str = Field(description="Its name.")
    products: int = Field(
        description="How many distinct products it has in the catalogue or market."
    )
    offers: int = Field(description="How many price offers it has.")
    price_lists: int = Field(
        default=0,
        description="How many price lists were uploaded from it; 0 for a market supplier.",
    )
    last_uploaded_at: datetime | None = Field(
        default=None,
        description="When its latest price list was uploaded; null when there is none.",
    )
    min_price: Decimal | None = Field(
        default=None, description="Its cheapest offer; null when none."
    )
    max_price: Decimal | None = Field(
        default=None, description="Its dearest offer; null when none."
    )
    city: str | None = Field(default=None, description="Its city, for a store's market supplier.")
    status: str | None = Field(
        default=None, description="Its account status, for a market supplier."
    )
    phone: str | None = Field(default=None, description="A market supplier's phone.")
    contact_name: str | None = Field(default=None, description="Who answers there.")
    telegram: str | None = Field(default=None, description="Its Telegram username.")
    min_order: int | None = Field(
        default=None, description="Its minimum order in roubles; null when it set none."
    )
    rating: Decimal | None = Field(default=None, description="Its rating; null when none.")
    categories: list[str] = Field(
        default_factory=list, description="The categories a market supplier sells."
    )


class SuppliersOutput(BaseModel):
    """The suppliers that fit, by name."""

    suppliers: list[SupplierItem] = Field(description="Suppliers or vendors, by name.")
    more: bool = Field(description="Whether more match than were returned.")


SUPPLIERS: Final = ToolSpec(
    name="catalog.suppliers",
    toolset="catalog",
    description=(
        "Read the suppliers behind the products. For a store: the market's suppliers with city, "
        "status, phone, contact, minimum order, rating, categories, price range and product "
        "count. For a supplier: its own upstream vendors with how many price lists were "
        "uploaded from each, when the latest was, and their product and offer counts."
    ),
    input=SuppliersArgs,
    output=SuppliersOutput,
    effect=ToolEffect.READ,
    result_budget=4_000,
    timeout=timedelta(seconds=5),
)


def _vendor(item: VendorFacts) -> SupplierItem:
    return SupplierItem(
        id=item.id,
        name=item.name,
        products=item.products,
        offers=item.offers,
        price_lists=item.price_lists,
        last_uploaded_at=item.last_uploaded_at,
    )


def _market_supplier(item: MarketSupplierFacts) -> SupplierItem:
    return SupplierItem(
        id=item.id,
        name=item.name,
        products=item.products,
        offers=item.offers,
        min_price=item.min_price,
        max_price=item.max_price,
        city=item.city,
        status=item.status,
        phone=item.phone or None,
        contact_name=item.contact_name or None,
        telegram=item.telegram_username or None,
        min_order=item.min_order or None,
        rating=item.rating,
        categories=list(item.categories),
    )


def suppliers_tool(
    transactions: Transactions, ports: PortDirectory, market: MarketReads
) -> ReadTool[SuppliersArgs, SuppliersOutput]:
    """The bound suppliers read of the thread's account."""

    async def suppliers(
        arguments: SuppliersArgs, context: ToolContext
    ) -> ToolResult[SuppliersOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        async with transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            account = await ports.get(ACCOUNT_READER).account(session, org)
        kind = None if account is None else account.kind
        if kind is AccountKind.SUPPLIER:
            found = [_vendor(item) for item in await Vendors(transactions).list(org)]
        elif kind is AccountKind.STORE:
            found = [_market_supplier(item) for item in await market.suppliers()]
        else:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        words = (arguments.query or "").casefold()
        matched = [item for item in found if words in item.name.casefold()]
        return ToolResult(
            SuppliersOutput(
                suppliers=matched[: arguments.limit], more=len(matched) > arguments.limit
            )
        )

    return ReadTool(SUPPLIERS, suppliers)


__all__ = ["SUPPLIERS", "SupplierItem", "SuppliersArgs", "SuppliersOutput", "suppliers_tool"]
