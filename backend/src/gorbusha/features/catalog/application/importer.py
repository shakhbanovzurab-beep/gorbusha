"""Writing a parsed price list into the catalogue (G1.2).

One task parses one file. A price or pre-order list replaces its own offers atomically and
recomputes the affected market listings; a stock list updates the quantities of the
existing offers without inventing a price. The workbook is read outside a transaction and
the write is one transaction, so a failed run leaves the previous catalogue untouched.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.catalog.application.listing_rebuild import lock_catalogue, recompute_listings
from gorbusha.features.catalog.application.price_intake_adapter import parse_price_list_intake
from gorbusha.features.catalog.application.product_matching import ResolvedRow, resolve_rows
from gorbusha.features.catalog.contracts.events import PriceListUpdated
from gorbusha.features.catalog.contracts.price_lists import PriceListReader
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult, PriceListKind, RowError
from gorbusha.features.catalog.domain.places import place_key
from gorbusha.features.catalog.infrastructure.records import (
    CatalogAlias,
    CatalogProduct,
    PriceList,
    PriceListImport,
    ProductOffer,
)

BATCH = 1000


class PriceListImporter:
    """Runs one price-list parse in the database."""

    def __init__(
        self,
        transactions: Transactions,
        objects: ObjectStorage,
        outbox: EventOutbox,
        reader: PriceListReader,
    ) -> None:
        self._transactions = transactions
        self._objects = objects
        self._outbox = outbox
        self._reader = reader

    async def run(self, org_id: UUID, price_list_id: UUID, file_key: str) -> None:
        """Read the object, parse it and commit the result; a stale run and a repeated
        delivery of a finished one do nothing."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            record = await session.get(PriceList, price_list_id)
            if record is None or record.file_key != file_key or record.status == "ready":
                return
            kind, filename = record.kind, record.file_name
        try:
            data = await self._bytes(file_key)
        except ObjectNotFoundError:
            await self._fail(org_id, price_list_id, "file_missing", file_key)
            return
        result = await parse_price_list_intake(self._reader, filename, data, PriceListKind(kind))
        try:
            await self._write(org_id, price_list_id, result, file_key)
        except Exception:
            await self._fail(org_id, price_list_id, "import_failed", file_key)
            raise

    async def abandon(self, org_id: UUID, price_list_id: UUID, file_key: str) -> None:
        """Mark a list failed whose run is lost, unless it has finished since."""
        await self._fail(org_id, price_list_id, "import_failed", file_key, only_running=True)

    async def _bytes(self, key: str) -> bytes:
        async with self._objects.open(key) as stream:
            chunks = [chunk async for chunk in stream.chunks(1024 * 1024)]
        return b"".join(chunks)

    async def _fail(
        self,
        org_id: UUID,
        price_list_id: UUID,
        code: str,
        file_key: str,
        *,
        only_running: bool = False,
    ) -> None:
        """Mark the list and its run failed without touching the catalogue; the run of a
        replaced file changes nothing."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None or record.file_key != file_key:
                return
            if only_running and record.status != "processing":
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
        self, org_id: UUID, price_list_id: UUID, result: ParseResult, file_key: str | None = None
    ) -> None:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            # Один импорт на аккаунт: иначе два файла одновременно создают один и тот же продукт.
            await lock_catalogue(session, org_id)
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            # Пока файл разбирали, его могли заменить: строки старого не ложатся поверх нового.
            if record is None or file_key not in {None, record.file_key}:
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
        if kind is PriceListKind.STOCK:
            return await _restock(session, org_id, record, rows, self._outbox)
        return await _replace(session, org_id, record, rows, self._outbox)


async def _replace(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    rows: tuple[ParsedRow, ...],
    outbox: EventOutbox | None,
) -> int:
    """Match the rows to products, replace the list's offers and recompute its listings."""
    if not rows:
        return 0
    now = datetime.now(UTC)
    resolved = await resolve_rows(session, org_id, record.vendor_id, rows)
    if not resolved:
        return 0
    fresh = [item.new_product for item in resolved if item.new_product is not None]
    await _insert_batches(session, CatalogProduct, fresh)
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
    for item in resolved:
        key = (item.product_id, place_key(item.row.place))
        if key in offers:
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
    await recompute_listings(session, org_id, products | old_products, now, outbox)
    return len(rows_to_insert)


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
    aliases: dict[str, dict[str, Any]] = {}
    for item in resolved:
        if item.alias in aliases or known.get(item.alias) == item.product_id:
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


async def _restock_offers(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    resolved: list[ResolvedRow],
    outbox: EventOutbox | None,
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
    affected: set[UUID] = set()
    changed = 0
    now = datetime.now(UTC)
    for item in resolved:
        offer = by_product.get(item.product_id)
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
        await recompute_listings(session, org_id, affected, now, outbox)
    return changed


async def _restock(
    session: AsyncSession,
    org_id: UUID,
    record: PriceList,
    rows: tuple[ParsedRow, ...],
    outbox: EventOutbox | None,
) -> int:
    """Update quantities and add the stock list's priced offers; never invent a missing price."""
    priced = tuple(row for row in rows if row.price is not None)
    unpriced = tuple(row for row in rows if row.price is None)
    resolved = [
        *await resolve_rows(session, org_id, record.vendor_id, priced, create=True),
        *await resolve_rows(session, org_id, record.vendor_id, unpriced, create=False),
    ]
    if not resolved:
        return 0
    fresh = [item.new_product for item in resolved if item.new_product is not None]
    await _insert_batches(session, CatalogProduct, fresh)
    await _store_aliases(session, org_id, resolved, datetime.now(UTC))
    return await _restock_offers(session, org_id, record, resolved, outbox)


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
        .where(PriceListImport.org_id == org_id, PriceListImport.price_list_id == price_list_id)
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
