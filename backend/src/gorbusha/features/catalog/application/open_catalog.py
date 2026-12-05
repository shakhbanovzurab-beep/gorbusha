"""The catalogue's open projections over the safe market views (G5.2)."""

import base64
import binascii
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Subquery

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import InvalidCursorError
from gorbusha.core.search import parse_search
from gorbusha.features.catalog.application.importer import recompute_listings
from gorbusha.features.catalog.application.market_query import MARKET, MARKET_OFFER
from gorbusha.features.catalog.contracts.events import StockChanged
from gorbusha.features.catalog.contracts.open import (
    OpenCountryOffer,
    OpenPrice,
    OpenProduct,
    OpenProductFilter,
    OpenProductPage,
    OpenSku,
    OpenStock,
    OpenSupplier,
)
from gorbusha.features.catalog.domain.markup import (
    MarkupKind,
    MarkupScope,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.markup import (
    MarkupOverride as MarkupOverrideFacts,
)
from gorbusha.features.catalog.domain.markup import (
    MarkupRule as MarkupRuleFacts,
)
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    MarkupOverride,
    MarkupRule,
    ProductOffer,
)

MAX_LIMIT = 200


class OpenCatalogService:
    """Reads the market for a store and the supplier's own rows for a supplier."""

    def __init__(self, transactions: HomeTransactions, outbox: EventOutbox | None = None) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def products(
        self,
        home: Home,
        org_id: UUID,
        kind: str,
        filters: OpenProductFilter,
    ) -> OpenProductPage:
        size = max(1, min(filters.limit, MAX_LIMIT))
        ranked = _ranked(kind, org_id, filters)
        conditions = _conditions(ranked, filters)
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(ranked)
                    .where(*conditions)
                    .order_by(ranked.c.name, ranked.c.listing_id)
                    .limit(size + 1)
                )
            ).all()
            countries, best = await _countries(
                session, org_id, [row.catalog_product_id for row in rows[:size]]
            )
            rules = tuple(
                await session.scalars(
                    select(MarkupRule).where(
                        MarkupRule.org_id == org_id, MarkupRule.active.is_(True)
                    )
                )
            )
            overrides = {
                row.product_id: row
                for row in await session.scalars(
                    select(MarkupOverride).where(
                        MarkupOverride.org_id == org_id,
                        MarkupOverride.product_id.in_(
                            [row.catalog_product_id for row in rows[:size]]
                        ),
                    )
                )
            }
        extra = len(rows) > size
        rows = rows[:size]
        rule_facts = _rule_facts(rules)
        items = tuple(
            _product(
                row,
                countries.get(row.catalog_product_id, ()),
                best.get(row.catalog_product_id) if kind == "supplier" else None,
                _sale_price(
                    row,
                    best.get(row.catalog_product_id) if kind == "supplier" else None,
                    rule_facts,
                    overrides.get(row.catalog_product_id),
                ),
            )
            for row in rows
        )
        next_cursor = _encode(rows[-1].name, rows[-1].listing_id) if extra and rows else None
        return OpenProductPage(items, next_cursor)

    async def categories(self, home: Home, org_id: UUID) -> tuple[str, ...]:
        """The categories the supplier's published listings belong to."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = await session.scalars(
                select(MARKET.c.category)
                .where(MARKET.c.supplier_id == org_id, MARKET.c.category != "")
                .distinct()
                .order_by(MARKET.c.category)
            )
        return tuple(rows)

    async def stock(
        self, home: Home, org_id: UUID, kind: str, skus: tuple[str, ...]
    ) -> tuple[OpenStock, ...]:
        wanted = tuple(dict.fromkeys(sku.strip() for sku in skus if sku.strip()))
        if not wanted:
            return ()
        conditions: list[Any] = [MARKET.c.sku.in_(wanted)]
        if kind == "supplier":
            conditions.append(MARKET.c.supplier_id == org_id)
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(MARKET.c.sku, MARKET.c.stock, MARKET.c.updated_at)
                    .where(*conditions)
                    .order_by(MARKET.c.sale_price, MARKET.c.listing_id)
                )
            ).all()
        found: dict[str, OpenStock] = {}
        for sku, stock, updated_at in rows:
            if sku not in found:
                found[sku] = OpenStock(sku, stock, updated_at)
        return tuple(found[sku] for sku in wanted if sku in found)

    async def prices(
        self, home: Home, org_id: UUID, kind: str, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenPrice, ...], str | None]:
        """The supplier's own purchase prices; a store never reads them (inv-8)."""
        if kind != "supplier":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        size = max(1, min(limit, MAX_LIMIT))
        conditions: list[Any] = [MARKET_OFFER.c.supplier_id == org_id]
        after = _price_cursor(cursor)
        if after is not None:
            offer_id = after
            conditions.append(MARKET_OFFER.c.offer_id > offer_id)
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(
                        MARKET_OFFER.c.sku,
                        MARKET_OFFER.c.price,
                        MARKET_OFFER.c.supplier_id,
                        MARKET_OFFER.c.uploaded_at,
                        MARKET_OFFER.c.offer_id,
                    )
                    .where(*conditions)
                    .order_by(MARKET_OFFER.c.offer_id)
                    .limit(size + 1)
                )
            ).all()
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(
            OpenPrice(row.sku, row.price, row.supplier_id, row.uploaded_at) for row in rows
        )
        return items, _encode_price(rows[-1].offer_id) if extra and rows else None

    async def offer(
        self,
        home: Home,
        supplier_id: UUID,
        product_id: UUID,
        country: str,
        *,
        price_list_id: UUID | None = None,
    ) -> OpenCountryOffer | None:
        """The supplier's chosen or best offer of one product from one country."""
        code = country.strip().upper()
        async with self._transactions.begin(
            TenancyScope(home, org_id=supplier_id), read_only=True
        ) as session:
            product = await session.get(CatalogProduct, product_id)
            if product is None:
                return None
            chosen = price_list_id
            raw = product.country_preferences.get(code)
            if chosen is None and raw:
                try:
                    chosen = UUID(str(raw))
                except ValueError:
                    chosen = None
            conditions: list[Any] = [
                ProductOffer.org_id == supplier_id,
                ProductOffer.product_id == product_id,
                ProductOffer.place_kind == "country",
                ProductOffer.place_code == code,
            ]
            if chosen is not None:
                conditions.append(ProductOffer.price_list_id == chosen)
            row = (
                await session.execute(
                    select(
                        ProductOffer.price,
                        ProductOffer.currency,
                        ProductOffer.stock,
                        ProductOffer.sku,
                        ProductOffer.vendor_id,
                    )
                    .where(*conditions)
                    .order_by(
                        (ProductOffer.stock > 0).desc(),
                        ProductOffer.price,
                        ProductOffer.id,
                    )
                    .limit(1)
                )
            ).one_or_none()
            rules = tuple(
                await session.scalars(
                    select(MarkupRule).where(
                        MarkupRule.org_id == supplier_id, MarkupRule.active.is_(True)
                    )
                )
            )
            override = await session.get(MarkupOverride, (supplier_id, product_id))
        if row is None:
            return None
        override_facts = (
            None
            if override is None
            else MarkupOverrideFacts(MarkupKind(override.kind), override.value)
        )
        sale = price_with_markup(
            row.price,
            resolve_markup(
                product.key,
                product.category,
                row.vendor_id,
                _rule_facts(rules),
                override_facts,
            ),
        )
        return OpenCountryOffer(code, sale, row.currency, row.stock, row.sku)

    async def suppliers(
        self, home: Home, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenSupplier, ...], str | None]:
        size = max(1, min(limit, MAX_LIMIT))
        distinct = (
            select(
                MARKET.c.supplier_id,
                func.min(MARKET.c.supplier_name).label("supplier_name"),
                func.min(MARKET.c.supplier_city).label("supplier_city"),
                func.min(MARKET.c.supplier_rating).label("supplier_rating"),
                func.min(MARKET.c.delivery_days).label("delivery_days"),
                func.min(MARKET.c.min_order).label("min_order"),
            )
            .group_by(MARKET.c.supplier_id)
            .subquery("suppliers")
        )
        conditions: list[Any] = []
        after = _cursor(cursor)
        if after is not None:
            name, supplier_id = after
            conditions.append(
                sa.or_(
                    distinct.c.supplier_name > name,
                    sa.and_(
                        distinct.c.supplier_name == name,
                        distinct.c.supplier_id > supplier_id,
                    ),
                )
            )
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            rows = (
                await session.execute(
                    select(distinct)
                    .where(*conditions)
                    .order_by(distinct.c.supplier_name, distinct.c.supplier_id)
                    .limit(size + 1)
                )
            ).all()
        extra = len(rows) > size
        rows = rows[:size]
        items = tuple(
            OpenSupplier(
                row.supplier_id,
                row.supplier_name,
                row.supplier_city,
                row.supplier_rating,
                row.delivery_days,
                row.min_order,
            )
            for row in rows
        )
        return items, _encode(rows[-1].supplier_name, rows[-1].supplier_id) if extra else None

    async def skus(
        self, home: Home, supplier_id: UUID, skus: tuple[str, ...]
    ) -> dict[str, OpenSku]:
        wanted = tuple(dict.fromkeys(sku.strip() for sku in skus if sku.strip()))
        if not wanted:
            return {}
        async with self._transactions.begin(
            TenancyScope(home, org_id=supplier_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(
                        ProductOffer.sku,
                        ProductOffer.product_id,
                        MarketListing.name,
                        MarketListing.sale_price,
                        MarketListing.currency,
                    )
                    .join(
                        MarketListing,
                        sa.and_(
                            MarketListing.org_id == ProductOffer.org_id,
                            MarketListing.product_id == ProductOffer.product_id,
                        ),
                    )
                    .where(
                        ProductOffer.org_id == supplier_id,
                        ProductOffer.sku.in_(wanted),
                    )
                )
            ).all()
        found: dict[str, OpenSku] = {}
        for row in rows:
            if row.sku is not None and row.sku not in found:
                found[row.sku] = OpenSku(row.product_id, row.name, row.sale_price, row.currency)
        return found

    async def sku_of(self, session: AsyncSession, org_id: UUID, product_id: UUID) -> str | None:
        return await session.scalar(
            select(MarketListing.sku).where(
                MarketListing.org_id == org_id, MarketListing.product_id == product_id
            )
        )

    async def set_price(self, home: Home, org_id: UUID, sku: str, price: Decimal) -> OpenPrice:
        """Update the SKU's purchase prices and rebuild its listing."""
        if price <= 0:
            raise AppError("price_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            offers = list(
                await session.scalars(
                    select(ProductOffer).where(
                        ProductOffer.org_id == org_id, ProductOffer.sku == sku
                    )
                )
            )
            if not offers:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            products = {offer.product_id for offer in offers}
            for offer in offers:
                offer.price = price
            await session.flush()
            await recompute_listings(session, org_id, products, now, self._outbox)
            session.expire_all()
            listing = await session.scalar(
                select(MarketListing)
                .where(
                    MarketListing.org_id == org_id,
                    MarketListing.product_id.in_(products),
                )
                .order_by(MarketListing.updated_at.desc())
            )
            if listing is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            return OpenPrice(sku, listing.purchase_price, org_id, listing.updated_at)

    async def set_stock(self, home: Home, org_id: UUID, sku: str, stock: int) -> OpenStock:
        """Update the SKU's stock and rebuild its listing."""
        if stock < 0:
            raise AppError("stock_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            offers = list(
                await session.scalars(
                    select(ProductOffer).where(
                        ProductOffer.org_id == org_id, ProductOffer.sku == sku
                    )
                )
            )
            if offers:
                products = {offer.product_id for offer in offers}
                for offer in offers:
                    offer.stock = stock
                await session.flush()
                await recompute_listings(session, org_id, products, now, self._outbox)
            session.expire_all()
            listing = await session.scalar(
                select(MarketListing).where(
                    MarketListing.org_id == org_id, MarketListing.sku == sku
                )
            )
            if listing is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            if not offers:
                listing.stock = stock
                listing.updated_at = now
            if self._outbox is not None:
                await self._outbox.add(
                    session,
                    StockChanged(
                        org_id=org_id,
                        product_id=listing.product_id,
                        stock=listing.stock,
                    ),
                )
            return OpenStock(sku, listing.stock, listing.updated_at)


def _ranked(kind: str, org_id: UUID, filters: OpenProductFilter) -> Subquery:
    """The market rows with one best offer per product, before the filters."""
    supplier_conditions: list[Any] = []
    if kind == "supplier":
        supplier_conditions.append(MARKET.c.supplier_id == org_id)
    elif filters.supplier_id is not None:
        supplier_conditions.append(MARKET.c.supplier_id == filters.supplier_id)
    return (
        select(
            MARKET.c.listing_id,
            MARKET.c.catalog_product_id,
            MARKET.c.product_key,
            MARKET.c.name,
            MARKET.c.brand,
            MARKET.c.sale_price,
            MARKET.c.currency,
            MARKET.c.stock,
            MARKET.c.sku,
            MARKET.c.supplier_id,
            MARKET.c.supplier_name,
            MARKET.c.updated_at,
            MARKET.c.category,
            (
                sa.select(ProductOffer.place_code)
                .where(
                    ProductOffer.org_id == MARKET.c.supplier_id,
                    ProductOffer.product_id == MARKET.c.catalog_product_id,
                    ProductOffer.place_kind == "country",
                    ProductOffer.place_code.is_not(None),
                )
                .order_by(ProductOffer.price, ProductOffer.id)
                .limit(1)
                .correlate(MARKET)
                .scalar_subquery()
                .label("country")
            ),
            func.row_number()
            .over(
                partition_by=MARKET.c.product_key,
                order_by=(MARKET.c.sale_price, MARKET.c.listing_id),
            )
            .label("rank"),
        )
        .where(*supplier_conditions)
        .subquery("ranked")
    )


def _conditions(ranked: Subquery, filters: OpenProductFilter) -> list[Any]:
    """The outer predicates of the ranked market page."""
    conditions: list[Any] = [ranked.c.rank == 1]
    search = parse_search(filters.query or "")
    for token in search.tokens:
        pattern = f"%{token.replace('%', '\\%').replace('_', '\\_')}%"
        conditions.append(
            sa.or_(
                ranked.c.name.ilike(pattern, escape="\\"),
                ranked.c.brand.ilike(pattern, escape="\\"),
                ranked.c.sku.ilike(pattern, escape="\\"),
            )
        )
    if search.min_price is not None:
        conditions.append(ranked.c.sale_price >= search.min_price)
    if search.max_price is not None:
        conditions.append(ranked.c.sale_price <= search.max_price)
    if filters.category:
        conditions.append(
            ranked.c.catalog_product_id.in_(
                select(CatalogProduct.id).where(CatalogProduct.category == filters.category)
            )
        )
    if filters.product_id is not None:
        conditions.append(ranked.c.catalog_product_id == filters.product_id)
    after = _cursor(filters.cursor)
    if after is not None:
        name, listing_id = after
        conditions.append(
            sa.or_(
                ranked.c.name > name,
                sa.and_(ranked.c.name == name, ranked.c.listing_id > listing_id),
            )
        )
    return conditions


async def _countries(
    session: AsyncSession, org_id: UUID, product_ids: list[UUID]
) -> tuple[
    dict[UUID, tuple[str, ...]],
    dict[UUID, tuple[str, Decimal, str, int | None, str | None, UUID | None]],
]:
    """Every country of these products and the best in-stock offer of each product."""
    wanted = list(dict.fromkeys(product_ids))
    if not wanted:
        return {}, {}
    rows = await session.execute(
        select(
            ProductOffer.product_id,
            ProductOffer.place_code,
            ProductOffer.price,
            ProductOffer.currency,
            ProductOffer.stock,
            ProductOffer.sku,
            ProductOffer.vendor_id,
        )
        .where(
            ProductOffer.org_id == org_id,
            ProductOffer.product_id.in_(wanted),
            ProductOffer.place_kind == "country",
            ProductOffer.place_code.is_not(None),
        )
        .order_by(
            ProductOffer.product_id,
            (ProductOffer.stock > 0).desc(),
            ProductOffer.price,
            ProductOffer.id,
        )
    )
    codes: dict[UUID, list[str]] = {}
    best: dict[UUID, tuple[str, Decimal, str, int | None, str | None, UUID | None]] = {}
    for product_id, code, price, currency, stock, sku, vendor_id in rows:
        if code is None:
            continue
        values = codes.setdefault(product_id, [])
        if code not in values:
            values.append(code)
        best.setdefault(product_id, (code, price, currency, stock, sku, vendor_id))
    return {key: tuple(values) for key, values in codes.items()}, best


def _rule_facts(rules: tuple[MarkupRule, ...]) -> tuple[MarkupRuleFacts, ...]:
    """The ORM rules as the pure markup domain reads them, in priority order."""
    return tuple(
        MarkupRuleFacts(
            rule.id,
            MarkupScope(rule.scope),
            rule.target,
            MarkupKind(rule.kind),
            rule.value,
            rule.active,
            rule.priority,
        )
        for rule in sorted(rules, key=lambda rule: rule.priority)
    )


def _sale_price(
    row: Row[tuple[object, ...]],
    best: tuple[str, Decimal, str, int | None, str | None, UUID | None] | None,
    rules: tuple[MarkupRuleFacts, ...],
    override: MarkupOverride | None,
) -> Decimal:
    """The shown offer's price with the account's markup, as the listing computes it."""
    if best is None:
        return Decimal(row.sale_price)
    override_facts = (
        None if override is None else MarkupOverrideFacts(MarkupKind(override.kind), override.value)
    )
    markup = resolve_markup(
        row.product_key,
        row.category or "",
        best[5],
        rules,
        override_facts,
    )
    return price_with_markup(best[1], markup)


def _product(
    row: Row[tuple[object, ...]],
    countries: tuple[str, ...] = (),
    best: tuple[str, Decimal, str, int | None, str | None, UUID | None] | None = None,
    price: Decimal | None = None,
) -> OpenProduct:
    return OpenProduct(
        product_id=row.catalog_product_id,
        sku=row.sku if best is None or best[4] is None else best[4],
        name=row.name,
        brand=row.brand,
        price=(row.sale_price if best is None else best[1]) if price is None else price,
        currency=row.currency if best is None else best[2],
        stock=row.stock if best is None or best[3] is None else best[3],
        supplier_id=row.supplier_id,
        supplier_name=row.supplier_name,
        updated_at=row.updated_at,
        category=row.category or "",
        country=(row.country or "") if best is None else best[0],
        countries=countries,
    )


def _encode(name: str, identifier: UUID) -> str:
    return base64.urlsafe_b64encode(f"{name}|{identifier}".encode()).decode().rstrip("=")


def _cursor(value: str | None) -> tuple[str, UUID] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        name, identifier = raw.split("|", 1)
        return name, UUID(identifier)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error


def _encode_price(identifier: UUID) -> str:
    return base64.urlsafe_b64encode(str(identifier).encode()).decode().rstrip("=")


def _price_cursor(value: str | None) -> UUID | None:
    if not value:
        return None
    try:
        return UUID(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode())
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error
