"""What a supplier may change in a catalogue product by hand (the Excel-like catalogue).

Name, brand, category, storage and colour are the product's own columns; the purchase price
and the stock belong to the cheapest offer the catalogue picked; the sale price is kept as
the product's fixed markup so it survives the next import. A rename recomputes the product's
key — the identity two vendors' price lists meet under — and refuses a key another product
already holds. Every change rebuilds the market listing, so the storefront sees the same row.
"""

from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.importer import recompute_listings
from gorbusha.features.catalog.domain.categories import ProductCategory
from gorbusha.features.catalog.domain.markup import MarkupKind
from gorbusha.features.catalog.domain.places import stored_place_key
from gorbusha.features.catalog.domain.products import product_key
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    MarkupOverride,
    PriceList,
    ProductOffer,
    Vendor,
)

# What the editor may write: the product's columns, its best offer's price and stock, its sale.
EDITABLE: frozenset[str] = frozenset(
    {
        "name",
        "brand",
        "category",
        "storage",
        "color",
        "purchase",
        "sale",
        "stock",
        "preferred_price_list_id",
        "preferred_place",
        "country_preferences",
    }
)
NAME_MAX = 300
BRAND_MAX = 120


class ProductEdits:
    """A catalogue product's own columns, written by the supplier."""

    def __init__(self, transactions: HomeTransactions, outbox: EventOutbox | None = None) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def update(  # noqa: C901 — one branch per editable field of the product
        self, home: Home, org_id: UUID, key: str, changes: dict[str, object]
    ) -> None:
        """Write the given fields of the product; `product_not_found` for another's or none."""
        unknown = set(changes) - EDITABLE
        if unknown:
            message = f"поля товара не редактируются: {sorted(unknown)}"
            raise ValueError(message)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            product = await session.scalar(
                select(CatalogProduct)
                .where(CatalogProduct.org_id == org_id, CatalogProduct.key == key)
                .with_for_update()
            )
            if product is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            renamed = "name" in changes or "brand" in changes
            if renamed:
                await _renamed(session, org_id, product, changes)
            if "category" in changes:
                product.category = checked_category(changes["category"])
            for field in ("storage", "color"):
                if field in changes:
                    setattr(product, field, text_or_none(changes[field], field))
            if "country_preferences" in changes:
                product.country_preferences = _country_preferences(changes["country_preferences"])
            if "preferred_price_list_id" in changes:
                chosen = await preferred_list(
                    session,
                    org_id,
                    product,
                    changes["preferred_price_list_id"],
                    changes.get("preferred_place"),
                )
                product.preferred_price_list_id = chosen[0] if chosen else None
                product.preferred_place = chosen[1] if chosen else None
            product.updated_at = now
            await session.flush()
            if "purchase" in changes or "stock" in changes:
                await _offer_edited(session, org_id, product, changes)
            await recompute_listings(session, org_id, {product.id}, now, self._outbox)
            if "sale" in changes:
                await _sale_edited(session, org_id, product, changes, now)
                await recompute_listings(session, org_id, {product.id}, now, self._outbox)

    async def update_offer(
        self, home: Home, org_id: UUID, offer_id: UUID, changes: dict[str, object]
    ) -> str:
        """Change one offer's country or vendor and rebuild its product's listing."""
        unknown = set(changes) - {"country", "vendor_id"}
        if unknown:
            message = f"поля предложения не редактируются: {sorted(unknown)}"
            raise ValueError(message)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            offer = await session.scalar(
                select(ProductOffer)
                .where(ProductOffer.org_id == org_id, ProductOffer.id == offer_id)
                .with_for_update()
            )
            if offer is None:
                raise AppError("product_offer_not_found", HTTPStatus.NOT_FOUND)
            product = await session.scalar(
                select(CatalogProduct).where(
                    CatalogProduct.org_id == org_id, CatalogProduct.id == offer.product_id
                )
            )
            if product is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            if "country" in changes:
                raw_country = changes["country"]
                country = "" if raw_country is None else str(raw_country).strip().upper()
                if country == "":
                    offer.place_kind = None
                    offer.place_code = None
                    offer.place_emoji = None
                elif len(country) == 2 and country.isalpha():
                    offer.place_kind = "country"
                    offer.place_code = country
                    offer.place_emoji = None
                else:
                    raise AppError("country_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
            if "vendor_id" in changes:
                raw_vendor = changes["vendor_id"]
                try:
                    vendor_id = UUID(str(raw_vendor))
                except ValueError as error:
                    raise AppError("vendor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
                vendor = await session.scalar(
                    select(Vendor).where(Vendor.org_id == org_id, Vendor.id == vendor_id)
                )
                if vendor is None:
                    raise AppError("vendor_not_found", HTTPStatus.NOT_FOUND)
                offer.vendor_id = vendor.id
            product.updated_at = now
            key = product.key
            await session.flush()
            await recompute_listings(session, org_id, {product.id}, now, self._outbox)
        return key


def _country_preferences(value: object) -> dict[str, str | None]:
    """The chosen price list of each country, with a two-letter code as the key."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise AppError("country_preferences_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    found: dict[str, str | None] = {}
    for raw_country, raw_list in value.items():
        country = str(raw_country).strip().upper()
        if len(country) != 2 or not country.isalpha():
            raise AppError("country_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if raw_list is None:
            found[country] = None
            continue
        try:
            found[country] = str(UUID(str(raw_list)))
        except ValueError as error:
            raise AppError("price_list_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
    return found


async def _renamed(
    session: AsyncSession, org_id: UUID, product: CatalogProduct, changes: dict[str, object]
) -> None:
    """The new name and brand, and the key they make; another product's key is refused."""
    name = str(changes.get("name", product.name)).strip()
    brand = str(changes.get("brand", product.brand)).strip()
    if not 1 <= len(name) <= NAME_MAX or len(brand) > BRAND_MAX:
        raise AppError("product_name_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    key = product_key(brand, name)
    if key != product.key:
        taken = await session.scalar(
            select(CatalogProduct.id).where(
                CatalogProduct.org_id == org_id,
                CatalogProduct.key == key,
                CatalogProduct.id != product.id,
            )
        )
        if taken is not None:
            raise AppError("product_key_taken", HTTPStatus.CONFLICT)
        product.key = key
    product.name, product.brand = name, brand


async def _offer_edited(
    session: AsyncSession, org_id: UUID, product: CatalogProduct, changes: dict[str, object]
) -> None:
    """The price and the stock of the offer the catalogue calls the best purchase."""
    listing = await session.scalar(
        select(MarketListing).where(
            MarketListing.org_id == org_id, MarketListing.product_id == product.id
        )
    )
    offer = (
        None
        if listing is None
        else await session.scalar(
            select(ProductOffer).where(
                ProductOffer.org_id == org_id, ProductOffer.id == listing.best_offer_id
            )
        )
    )
    if offer is None:
        raise AppError("product_offer_not_found", HTTPStatus.CONFLICT)
    if "purchase" in changes:
        offer.price = money(changes["purchase"])
    if "stock" in changes:
        offer.stock = stock(changes["stock"])


async def _sale_edited(
    session: AsyncSession,
    org_id: UUID,
    product: CatalogProduct,
    changes: dict[str, object],
    now: datetime,
) -> None:
    """Keep the typed sale price as the product's fixed markup over its purchase price."""
    listing = await session.scalar(
        select(MarketListing).where(
            MarketListing.org_id == org_id, MarketListing.product_id == product.id
        )
    )
    purchase = listing.purchase_price if listing is not None else Decimal(0)
    value = money(changes["sale"]) - purchase
    if value < 0:
        raise AppError("sale_below_purchase", HTTPStatus.UNPROCESSABLE_CONTENT)
    statement = insert(MarkupOverride).values(
        org_id=org_id,
        product_id=product.id,
        kind=MarkupKind.FIXED.value,
        value=value,
        updated_at=now,
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["org_id", "product_id"],
            set_={"kind": MarkupKind.FIXED.value, "value": value, "updated_at": now},
        )
    )


async def preferred_list(
    session: AsyncSession,
    org_id: UUID,
    product: CatalogProduct,
    value: object,
    place: object,
) -> tuple[UUID, str] | None:
    """The chosen price list and place when they name this product's offer here."""
    if value is None or str(value).strip() == "":
        return None
    try:
        price_list_id = UUID(str(value))
    except ValueError as error:
        raise AppError("price_list_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    owned = await session.scalar(
        select(PriceList.id).where(PriceList.id == price_list_id, PriceList.org_id == org_id)
    )
    if owned is None:
        raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
    offers = list(
        await session.scalars(
            select(ProductOffer).where(
                ProductOffer.org_id == org_id,
                ProductOffer.product_id == product.id,
                ProductOffer.price_list_id == price_list_id,
            )
        )
    )
    if not offers:
        raise AppError("price_list_has_no_offer", HTTPStatus.UNPROCESSABLE_CONTENT)
    chosen_place = "none" if place is None or str(place).strip() == "" else str(place).strip()
    keys = {
        stored_place_key(offer.place_kind, offer.place_code, offer.place_emoji) for offer in offers
    }
    if chosen_place not in keys:
        raise AppError("price_list_has_no_offer", HTTPStatus.UNPROCESSABLE_CONTENT)
    return price_list_id, chosen_place


def checked_category(value: object) -> str:
    """The category as its column keeps it."""
    try:
        return ProductCategory(str(value)).value
    except ValueError as error:
        raise AppError("category_unknown", HTTPStatus.UNPROCESSABLE_CONTENT) from error


def text_or_none(value: object, field: str) -> str | None:
    """A trimmed text or none; an overlong one is refused."""
    limit = 32 if field == "storage" else 60
    text = "" if value is None else str(value).strip()
    if len(text) > limit:
        raise AppError("product_text_too_long", HTTPStatus.UNPROCESSABLE_CONTENT)
    return text or None


def money(value: object) -> Decimal:
    """A non-negative price with kopecks."""
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (ArithmeticError, ValueError) as error:
        raise AppError("product_money_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    if amount < 0:
        raise AppError("product_money_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return amount


def stock(value: object) -> int:
    """A non-negative whole quantity."""
    try:
        amount = int(str(value))
    except ValueError as error:
        raise AppError("product_stock_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    if amount < 0:
        raise AppError("product_stock_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return amount
