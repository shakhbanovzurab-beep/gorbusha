"""The open catalogue's products: the ranked page, the categories and one country's offer."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import Row, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.account_markup import account_markup
from gorbusha.features.catalog.application.market_query import MARKET
from gorbusha.features.catalog.application.open_cursors import named_cursor
from gorbusha.features.catalog.application.open_offers import (
    CountryOffer,
    chosen_offer,
    country_offers,
)
from gorbusha.features.catalog.application.open_ranking import page_conditions, ranked_market
from gorbusha.features.catalog.contracts.open import (
    OpenCountryOffer,
    OpenProduct,
    OpenProductFilter,
    OpenProductPage,
)
from gorbusha.features.catalog.domain.markup import price_with_markup, resolve_markup
from gorbusha.features.catalog.infrastructure.records import CatalogProduct

MAX_LIMIT = 200


class OpenProducts:
    """Reads the market for a store and the supplier's own rows for a supplier."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def page(self, org_id: UUID, kind: str, filters: OpenProductFilter) -> OpenProductPage:
        """Products with the best offer; a supplier's own offers carry its markup."""
        size = max(1, min(filters.limit, MAX_LIMIT))
        ranked = ranked_market(kind, org_id, filters)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = (
                await session.execute(
                    select(ranked)
                    .where(*page_conditions(ranked, filters))
                    .order_by(ranked.c.name, ranked.c.listing_id)
                    .limit(size + 1)
                )
            ).all()
            shown = rows[:size]
            product_ids = [row.catalog_product_id for row in shown]
            countries, best = await country_offers(session, org_id, product_ids)
            rules, overrides = await account_markup(session, org_id, product_ids)
        own = best if kind == "supplier" else {}
        items: list[OpenProduct] = []
        for row in shown:
            offer = own.get(row.catalog_product_id)
            price = (
                Decimal(row.sale_price)
                if offer is None
                else price_with_markup(
                    offer.price,
                    resolve_markup(
                        row.product_key,
                        row.category or "",
                        offer.vendor_id,
                        rules,
                        overrides.get(row.catalog_product_id),
                    ),
                )
            )
            items.append(_product(row, countries.get(row.catalog_product_id, ()), offer, price))
        more = len(rows) > size
        return OpenProductPage(
            tuple(items), named_cursor(shown[-1].name, shown[-1].listing_id) if more else None
        )

    async def categories(self, org_id: UUID) -> tuple[str, ...]:
        """The categories the supplier's published listings belong to."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = await session.scalars(
                select(MARKET.c.category)
                .where(MARKET.c.supplier_id == org_id, MARKET.c.category != "")
                .distinct()
                .order_by(MARKET.c.category)
            )
        return tuple(rows)

    async def offer(
        self, supplier_id: UUID, product_id: UUID, country: str, price_list_id: UUID | None
    ) -> OpenCountryOffer | None:
        """The supplier's chosen or best offer of one product from one country."""
        async with self._transactions.begin(
            TenancyScope(org_id=supplier_id), read_only=True
        ) as session:
            product = await session.get(CatalogProduct, product_id)
            if product is None:
                return None
            offer = await chosen_offer(session, product, country.strip().upper(), price_list_id)
            if offer is None:
                return None
            rules, overrides = await account_markup(session, supplier_id, (product_id,))
        markup = resolve_markup(
            product.key, product.category, offer.vendor_id, rules, overrides.get(product_id)
        )
        return OpenCountryOffer(
            offer.country,
            price_with_markup(offer.price, markup),
            offer.currency,
            offer.stock,
            offer.sku,
        )


def _product(
    row: Row[tuple[object, ...]],
    countries: tuple[str, ...],
    offer: CountryOffer | None,
    price: Decimal,
) -> OpenProduct:
    """The market row, with the terms of the supplier's own best offer over it."""
    return OpenProduct(
        product_id=row.catalog_product_id,
        sku=row.sku if offer is None or offer.sku is None else offer.sku,
        name=row.name,
        brand=row.brand,
        price=price,
        currency=row.currency if offer is None else offer.currency,
        stock=row.stock if offer is None or offer.stock is None else offer.stock,
        supplier_id=row.supplier_id,
        supplier_name=row.supplier_name,
        updated_at=row.updated_at,
        category=row.category or "",
        country=(row.country or "") if offer is None else offer.country,
        countries=countries,
    )
