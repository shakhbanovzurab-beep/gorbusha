"""The rows of a parsed price list in the catalogue: offers replaced, or their stock updated."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.application.listing_rebuild import recompute_listings
from gorbusha.features.catalog.application.product_matching import (
    Purpose,
    ResolvedRow,
    resolve_rows,
)
from gorbusha.features.catalog.application.supplier_groups import file_products
from gorbusha.features.catalog.domain.imports import ParsedRow, RowError
from gorbusha.features.catalog.domain.places import place_key
from gorbusha.features.catalog.infrastructure.records import (
    CatalogAlias,
    CatalogProduct,
    PriceList,
    ProductOffer,
)

BATCH = 1000


@dataclass(frozen=True, slots=True)
class WrittenRows:
    """How many rows the catalogue took and which ones repeat a row above them."""

    written: int
    repeated: tuple[RowError, ...] = ()


async def replace_offers(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    rows: tuple[ParsedRow, ...],
    outbox: EventOutbox,
) -> WrittenRows:
    """Match the rows to products, replace the list's offers and recompute its listings."""
    if not rows:
        return WrittenRows(0)
    now = datetime.now(UTC)
    resolved = await resolve_rows(session, org_id, record.vendor_id, rows)
    if not resolved:
        return WrittenRows(0)
    fresh = [item.new_product for item in resolved if item.new_product is not None]
    await _insert_batches(session, CatalogProduct, fresh)
    await file_products(session, org_id, resolved, now)
    await _store_aliases(session, org_id, resolved, now)
    old_products = set(
        await session.scalars(
            select(ProductOffer.product_id).where(
                ProductOffer.org_id == org_id, ProductOffer.price_list_id == record.id
            )
        )
    )
    await session.execute(
        delete(ProductOffer).where(
            ProductOffer.org_id == org_id, ProductOffer.price_list_id == record.id
        )
    )
    offers: dict[tuple[UUID, str], dict[str, Any]] = {}
    repeated: list[RowError] = []
    for item in resolved:
        key = (item.product_id, place_key(item.row.place))
        if key in offers:
            # Строка не пропадает молча: отчёт импорта называет её и причину.
            same = item.row.sku is not None and item.row.sku == offers[key]["sku"]
            code = "duplicate_sku" if same else "duplicate_product"
            repeated.append(RowError(row=item.row.row, code=code))
            continue
        row = item.row
        offers[key] = {
            "id": new_id(),
            "org_id": org_id,
            "product_id": item.product_id,
            "price_list_id": record.id,
            "vendor_id": record.vendor_id,
            "price": row.price,
            "currency": row.currency,
            "place_kind": None if row.place is None else row.place.kind.value,
            "place_code": None if row.place is None else row.place.code,
            "place_emoji": (None if row.place is None or not row.place.emoji else row.place.emoji),
            "stock": row.stock,
            "sku": row.sku,
            "source_name": row.name,
            "match_method": item.method,
            "match_confidence": item.confidence,
            "uploaded_at": now,
        }
    rows_to_insert = list(offers.values())
    await _insert_batches(session, ProductOffer, rows_to_insert)
    products = {item.product_id for item in resolved}
    await recompute_listings(session, org_id, products | old_products, outbox, now)
    return WrittenRows(len(rows_to_insert), tuple(repeated))


async def _store_aliases(
    session: AsyncSession, org_id: UUID, resolved: list[ResolvedRow], now: datetime
) -> None:
    """Keep one alias per name, so the next import matches it exactly.

    A name that used to mean another product now means this one: the old link would bring the
    row back to the wrong product with every import.
    """
    known = {
        name: product_id
        for name, product_id in await session.execute(
            select(CatalogAlias.normalized, CatalogAlias.product_id).where(
                CatalogAlias.org_id == org_id
            )
        )
    }
    # Два артикула с одним названием не отбирают его друг у друга: порядок строк бывает любым.
    named: dict[str, set[UUID]] = {}
    for item in resolved:
        named.setdefault(item.alias, set()).add(item.product_id)
    aliases: dict[str, dict[str, Any]] = {}
    for item in resolved:
        if item.alias in aliases or known.get(item.alias) in named[item.alias]:
            continue
        aliases[item.alias] = {
            "id": new_id(),
            "org_id": org_id,
            "product_id": item.product_id,
            "name": item.row.name,
            "normalized": item.alias,
            "method": item.method,
            "confidence": item.confidence,
            "created_at": now,
        }
    rows = list(aliases.values())
    for start in range(0, len(rows), BATCH):
        statement = pg_insert(CatalogAlias).values(rows[start : start + BATCH])
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["org_id", "normalized"],
                set_={
                    name: statement.excluded[name]
                    for name in ("product_id", "name", "method", "confidence", "created_at")
                },
            )
        )


def _new_offer(
    item: ResolvedRow, org_id: UUID, record: PriceList, now: datetime, price: Decimal
) -> ProductOffer:
    """A priced offer for a product the vendor did not have yet."""
    row = item.row
    return ProductOffer(
        id=new_id(),
        org_id=org_id,
        product_id=item.product_id,
        price_list_id=record.id,
        vendor_id=record.vendor_id,
        price=price,
        currency=row.currency,
        place_kind=None if row.place is None else row.place.kind.value,
        place_code=None if row.place is None else row.place.code,
        place_emoji=None if row.place is None or not row.place.emoji else row.place.emoji,
        stock=1 if row.stock is None else row.stock,
        in_stock=True,
        sku=row.sku,
        source_name=row.name,
        match_method=item.method,
        match_confidence=item.confidence,
        uploaded_at=now,
    )


def _restock_existing(offer: ProductOffer, row: ParsedRow) -> None:
    """The stored offer takes the file's quantity and, when priced, its price."""
    offer.stock = 1 if row.stock is None else row.stock
    offer.in_stock = True
    if row.price is not None:
        offer.price = row.price


async def _apply_stock(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    resolved: list[ResolvedRow],
    outbox: EventOutbox,
) -> int:
    """Update the vendor's offers and add the priced ones it did not have."""
    offers = list(
        await session.scalars(
            select(ProductOffer).where(
                ProductOffer.org_id == org_id, ProductOffer.vendor_id == record.vendor_id
            )
        )
    )
    by_product = {offer.product_id: offer for offer in offers}
    # У товара предложение на каждую страну: артикул называет, чей это остаток.
    by_article = {(offer.product_id, offer.sku): offer for offer in offers if offer.sku}
    affected: set[UUID] = set()
    changed = 0
    now = datetime.now(UTC)
    for item in resolved:
        offer = by_article.get((item.product_id, item.row.sku or "")) or by_product.get(
            item.product_id
        )
        if offer is None:
            if item.row.price is None:
                continue
            offer = _new_offer(item, org_id, record, now, item.row.price)
            session.add(offer)
            by_product[item.product_id] = offer
        else:
            _restock_existing(offer, item.row)
        affected.add(item.product_id)
        changed += 1
    if affected:
        await recompute_listings(session, org_id, affected, outbox, now)
    return changed


async def restock_offers(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    rows: tuple[ParsedRow, ...],
    outbox: EventOutbox,
) -> int:
    """Update quantities and add the stock list's priced offers; never invent a missing price."""
    priced = tuple(row for row in rows if row.price is not None)
    unpriced = tuple(row for row in rows if row.price is None)
    resolved = [
        *await resolve_rows(session, org_id, record.vendor_id, priced, Purpose.RESTOCK),
        *await resolve_rows(session, org_id, record.vendor_id, unpriced, Purpose.RESTOCK_KNOWN),
    ]
    if not resolved:
        return 0
    fresh = [item.new_product for item in resolved if item.new_product is not None]
    await _insert_batches(session, CatalogProduct, fresh)
    now = datetime.now(UTC)
    await file_products(session, org_id, resolved, now)
    await _store_aliases(session, org_id, resolved, now)
    return await _apply_stock(session, org_id, record, resolved, outbox)


async def _insert_batches(
    session: AsyncSession, model: type[Any], values: Sequence[dict[str, Any]]
) -> None:
    for start in range(0, len(values), BATCH):
        await session.execute(insert(model), list(values[start : start + BATCH]))
