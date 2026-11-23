"""Writing a parsed price list into the catalogue (G1.2).

One task parses one file. A price or pre-order list replaces its own offers atomically and
recomputes the affected market listings; a stock list updates the quantities of the
existing offers without inventing a price. The workbook is read outside a transaction and
the write is one transaction, so a failed run leaves the previous catalogue untouched.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.categories import category_of
from gorbusha.features.catalog.domain.imports import (
    ParsedRow,
    ParseResult,
    PriceListKind,
    RowError,
    parse_price_list,
)
from gorbusha.features.catalog.domain.listings import (
    ListingTerms,
    Offer,
    build_listing,
)
from gorbusha.features.catalog.domain.markup import (
    MarkupKind,
    MarkupOverride,
    MarkupRule,
    MarkupScope,
)
from gorbusha.features.catalog.domain.places import (
    OfferPlace,
    PlaceCategory,
    PlaceKind,
    place_key,
)
from gorbusha.features.catalog.domain.products import product_key
from gorbusha.features.catalog.infrastructure.readers import (
    UnreadablePriceListError,
    read_sheets,
)
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    PriceList,
    PriceListImport,
    ProductOffer,
)
from gorbusha.features.catalog.infrastructure.records import (
    MarkupOverride as MarkupOverrideRecord,
)
from gorbusha.features.catalog.infrastructure.records import (
    MarkupRule as MarkupRuleRecord,
)

BATCH = 1000


class PriceListImporter:
    """Runs one price-list parse in the account's home."""

    def __init__(
        self,
        transactions: HomeTransactions,
        objects: Mapping[Home, ObjectStorage],
        outbox: EventOutbox,
    ) -> None:
        self._transactions = transactions
        self._objects = objects
        self._outbox = outbox

    async def run(self, home: Home, org_id: UUID, price_list_id: UUID, file_key: str) -> None:
        """Read the object, parse it and commit the result; a stale run does nothing."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            record = await session.get(PriceList, price_list_id)
            if record is None or record.file_key != file_key:
                return
            kind, filename = record.kind, record.file_name
        try:
            data = await self._bytes(home, file_key)
        except ObjectNotFoundError:
            await self._fail(home, org_id, price_list_id, "file_missing")
            return
        try:
            sheets = read_sheets(filename, "", data)
        except UnreadablePriceListError as error:
            await self._fail(home, org_id, price_list_id, error.code)
            return
        result = parse_price_list(PriceListKind(kind), sheets)
        await self._write(home, org_id, price_list_id, result)

    async def _bytes(self, home: Home, key: str) -> bytes:
        async with self._objects[home].open(key) as stream:
            chunks = [chunk async for chunk in stream.chunks(1024 * 1024)]
        return b"".join(chunks)

    async def _fail(self, home: Home, org_id: UUID, price_list_id: UUID, code: str) -> None:
        """Mark the list and its run failed without touching the catalogue."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None:
                return
            record.status = "failed"
            record.error_code = code
            record.items_count = 0
            record.processed_at = now
            await _finish_import(
                session,
                org_id,
                price_list_id,
                ImportOutcome("failed", 0, 0, code, now),
            )
            await self._outbox.add(
                session,
                PriceListUpdated(
                    org_id=org_id,
                    price_list_id=price_list_id,
                    status="failed",
                    items_count=0,
                ),
            )

    async def _write(
        self, home: Home, org_id: UUID, price_list_id: UUID, result: ParseResult
    ) -> None:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None:
                return
            if result.fatal is not None:
                record.status = "failed"
                record.error_code = result.fatal
                record.items_count = 0
                record.processed_at = now
                await _finish_import(
                    session,
                    org_id,
                    price_list_id,
                    ImportOutcome("failed", 0, result.skipped, result.fatal, now),
                )
                await self._outbox.add(
                    session,
                    PriceListUpdated(
                        org_id=org_id, price_list_id=price_list_id, status="failed", items_count=0
                    ),
                )
                return
            imported = await self._import_rows(session, org_id, record, result.rows, now)
            status = "ready" if imported else "failed"
            record.status = status
            record.error_code = None if imported else "no_rows"
            record.items_count = imported
            record.processed_at = now
            await _finish_import(
                session,
                org_id,
                price_list_id,
                ImportOutcome(
                    status,
                    imported,
                    result.skipped,
                    None if imported else "no_rows",
                    now,
                    result.errors,
                ),
            )
            await self._outbox.add(
                session,
                PriceListUpdated(
                    org_id=org_id, price_list_id=price_list_id, status=status, items_count=imported
                ),
            )

    async def _import_rows(
        self,
        session: AsyncSession,
        org_id: UUID,
        record: PriceList,
        rows: tuple[ParsedRow, ...],
        now: datetime,
    ) -> int:
        kind = PriceListKind(record.kind)
        deduped = _dedupe(rows)
        if kind is PriceListKind.STOCK:
            return await _restock(session, org_id, record, deduped, self._outbox)
        return await _replace(session, org_id, record, deduped, self._outbox)


def _dedupe(rows: tuple[ParsedRow, ...]) -> list[ParsedRow]:
    seen: dict[tuple[str, str], ParsedRow] = {}
    for row in rows:
        key = row.sku or product_key(row.brand, row.name)
        seen[(key, place_key(row.place))] = row
    return list(seen.values())


async def _replace(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    rows: Sequence[ParsedRow],
    outbox: EventOutbox | None,
) -> int:
    """Replace the list's offers and recompute its products' listings."""
    if not rows:
        return 0
    now = datetime.now(UTC)
    keys = {product_key(row.brand, row.name) for row in rows}
    existing = {
        product.key: product
        for product in await session.scalars(
            select(CatalogProduct).where(
                CatalogProduct.org_id == org_id, CatalogProduct.key.in_(keys)
            )
        )
    }
    products: dict[str, UUID] = {key: item.id for key, item in existing.items()}
    new_products: list[dict[str, Any]] = []
    for row in rows:
        key = product_key(row.brand, row.name)
        if key in products:
            continue
        product_id = new_id()
        products[key] = product_id
        new_products.append(
            {
                "id": product_id,
                "org_id": org_id,
                "key": key,
                "name": row.name,
                "brand": row.brand,
                "storage": row.storage,
                "category": category_of(row.name, row.brand).value,
            }
        )
    await _insert_batches(session, CatalogProduct, new_products)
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
    offers = [
        {
            "id": new_id(),
            "org_id": org_id,
            "product_id": products[product_key(row.brand, row.name)],
            "price_list_id": record.id,
            "vendor_id": record.vendor_id,
            "price": row.price,
            "place_kind": None if row.place is None else row.place.kind.value,
            "place_code": None if row.place is None else row.place.code,
            "place_emoji": (None if row.place is None or not row.place.emoji else row.place.emoji),
            "stock": row.stock,
            "sku": row.sku,
            "uploaded_at": now,
        }
        for row in rows
    ]
    await _insert_batches(session, ProductOffer, offers)
    await _recompute(session, org_id, set(products.values()) | old_products, now, outbox)
    return len(offers)


async def _restock(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    rows: Sequence[ParsedRow],
    outbox: EventOutbox | None,
) -> int:
    """Update the quantities of the vendor's existing offers; never create a price."""
    offers = list(
        await session.scalars(
            select(ProductOffer).where(
                ProductOffer.org_id == org_id, ProductOffer.vendor_id == record.vendor_id
            )
        )
    )
    by_sku = {offer.sku: offer for offer in offers if offer.sku is not None}
    by_product = {offer.product_id: offer for offer in offers}
    affected: set[UUID] = set()
    changed = 0
    for row in rows:
        offer = by_sku.get(row.sku) if row.sku is not None else None
        if offer is None:
            product = await session.scalar(
                select(CatalogProduct).where(
                    CatalogProduct.org_id == org_id,
                    CatalogProduct.key == product_key(row.brand, row.name),
                )
            )
            offer = None if product is None else by_product.get(product.id)
        if offer is None:
            continue
        offer.stock = row.stock
        if row.price is not None:
            offer.price = row.price
        affected.add(offer.product_id)
        changed += 1
    if affected:
        await _recompute(session, org_id, affected, datetime.now(UTC), outbox)
    return changed


async def recompute_listings(
    session: AsyncSession,
    org_id: UUID,
    product_ids: set[UUID],
    now: datetime | None = None,
    outbox: EventOutbox | None = None,
) -> None:
    """Rebuild the listings of these products in the caller's transaction."""
    await _recompute(session, org_id, product_ids, now or datetime.now(UTC), outbox)


async def _recompute(
    session: AsyncSession,
    org_id: UUID,
    product_ids: set[UUID],
    now: datetime,
    outbox: EventOutbox | None,
) -> None:
    """Rebuild the market listing of every affected product."""
    if not product_ids:
        return
    offers = list(
        await session.scalars(
            select(ProductOffer).where(
                ProductOffer.org_id == org_id, ProductOffer.product_id.in_(product_ids)
            )
        )
    )
    products = {
        product.id: product
        for product in await session.scalars(
            select(CatalogProduct).where(
                CatalogProduct.org_id == org_id, CatalogProduct.id.in_(product_ids)
            )
        )
    }
    grouped: dict[UUID, list[ProductOffer]] = {}
    for offer in offers:
        grouped.setdefault(offer.product_id, []).append(offer)
    existing = {
        row.product_id: row
        for row in await session.scalars(
            select(MarketListing).where(
                MarketListing.org_id == org_id, MarketListing.product_id.in_(product_ids)
            )
        )
    }
    rules, overrides = await _markup(session, org_id)
    listings, without = _listing_rows(
        ListingInput(org_id, product_ids, grouped, products, rules, overrides, now)
    )
    await _write_listings(session, org_id, listings, without)
    if outbox is not None:
        for values in listings:
            old = existing.get(values["product_id"])
            if old is None:
                continue
            if (
                old.purchase_price == values["purchase_price"]
                and old.sale_price == values["sale_price"]
            ):
                continue
            await outbox.add(
                session,
                PriceChanged(
                    org_id=org_id,
                    product_id=values["product_id"],
                    old_purchase=old.purchase_price,
                    old_sale=old.sale_price,
                    new_purchase=values["purchase_price"],
                    new_sale=values["sale_price"],
                ),
            )


@dataclass(frozen=True, slots=True)
class ListingInput:
    """What one recompute reads: the offers, products, markup and time."""

    org_id: UUID
    product_ids: set[UUID]
    grouped: Mapping[UUID, list[ProductOffer]]
    products: Mapping[UUID, CatalogProduct]
    rules: tuple[MarkupRule, ...]
    overrides: Mapping[UUID, MarkupOverride]
    now: datetime


def _listing_rows(data: ListingInput) -> tuple[list[dict[str, Any]], set[UUID]]:
    listings: list[dict[str, Any]] = []
    without: set[UUID] = set()
    for product_id in data.product_ids:
        rows = data.grouped.get(product_id, [])
        product = data.products.get(product_id)
        if not rows or product is None:
            without.add(product_id)
            continue
        listing = build_listing(
            product_id,
            product.category,
            tuple(_offer(item) for item in rows),
            ListingTerms(rules=data.rules, override=data.overrides.get(product_id), currency="RUB"),
        )
        if listing is None:
            without.add(product_id)
            continue
        listings.append(
            {
                "id": new_id(),
                "org_id": data.org_id,
                "product_id": product_id,
                "best_offer_id": listing.best_offer_id,
                "name": product.name,
                "brand": product.brand,
                "purchase_price": listing.purchase_price,
                "sale_price": listing.sale_price,
                "stock": listing.stock,
                "sku": listing.sku,
                "category": listing.category,
                "currency": listing.currency,
                "updated_at": data.now,
            }
        )
    return listings, without


async def _write_listings(
    session: AsyncSession,
    org_id: UUID,
    listings: Sequence[dict[str, Any]],
    without: set[UUID],
) -> None:
    if listings:
        statement = pg_insert(MarketListing).values(listings)
        statement = statement.on_conflict_do_update(
            index_elements=["org_id", "product_id"],
            set_={
                "best_offer_id": statement.excluded.best_offer_id,
                "name": statement.excluded.name,
                "brand": statement.excluded.brand,
                "purchase_price": statement.excluded.purchase_price,
                "sale_price": statement.excluded.sale_price,
                "stock": statement.excluded.stock,
                "sku": statement.excluded.sku,
                "category": statement.excluded.category,
                "currency": statement.excluded.currency,
                "updated_at": statement.excluded.updated_at,
            },
        )
        await session.execute(statement)
    if without:
        await session.execute(
            delete(MarketListing).where(
                MarketListing.org_id == org_id, MarketListing.product_id.in_(without)
            )
        )


async def _markup(
    session: AsyncSession, org_id: UUID
) -> tuple[tuple[MarkupRule, ...], Mapping[UUID, MarkupOverride]]:
    rules = tuple(
        MarkupRule(
            id=row.id,
            scope=MarkupScope(row.scope),
            target=row.target,
            kind=MarkupKind(row.kind),
            value=row.value,
            active=row.active,
            priority=row.priority,
        )
        for row in await session.scalars(
            select(MarkupRuleRecord).where(MarkupRuleRecord.org_id == org_id)
        )
    )
    overrides = {
        row.product_id: MarkupOverride(MarkupKind(row.kind), row.value)
        for row in await session.scalars(
            select(MarkupOverrideRecord).where(MarkupOverrideRecord.org_id == org_id)
        )
    }
    return rules, overrides


def _offer(row: ProductOffer) -> Offer:
    place = None
    if row.place_kind == PlaceKind.COUNTRY.value and row.place_code:
        place = OfferPlace(PlaceKind.COUNTRY, code=row.place_code)
    elif row.place_kind == PlaceKind.CATEGORY.value and row.place_emoji:
        try:
            place = OfferPlace(
                PlaceKind.CATEGORY,
                category=PlaceCategory.OTHER,
                emoji=row.place_emoji,
            )
        except ValueError:
            place = None
    return Offer(
        id=row.id,
        product_id=row.product_id,
        vendor_id=row.vendor_id,
        price_list_id=row.price_list_id,
        price=row.price,
        stock=row.stock,
        sku=row.sku,
        place=place,
        uploaded_at=row.uploaded_at,
    )


async def _insert_batches(
    session: AsyncSession, model: type[Any], values: Sequence[dict[str, Any]]
) -> None:
    for start in range(0, len(values), BATCH):
        await session.execute(insert(model), list(values[start : start + BATCH]))


@dataclass(frozen=True, slots=True)
class ImportOutcome:
    """What one run writes into its import row."""

    status: str
    imported: int
    skipped: int
    error_code: str | None
    at: datetime
    errors: tuple[RowError, ...] = ()


async def _finish_import(
    session: AsyncSession,
    org_id: UUID,
    price_list_id: UUID,
    outcome: ImportOutcome,
) -> None:
    record = await session.scalar(
        select(PriceListImport)
        .where(
            PriceListImport.org_id == org_id,
            PriceListImport.price_list_id == price_list_id,
        )
        .order_by(PriceListImport.started_at.desc())
        .limit(1)
        .with_for_update()
    )
    if record is None:
        record = PriceListImport(id=new_id(), org_id=org_id, price_list_id=price_list_id)
        session.add(record)
    record.status = outcome.status
    record.stats = {
        "imported": outcome.imported,
        "skipped": outcome.skipped,
        "rows": outcome.imported + outcome.skipped,
    }
    record.errors = [
        {"row": item.row, "code": item.code, "field": item.field} for item in outcome.errors
    ]
    record.finished_at = outcome.at
