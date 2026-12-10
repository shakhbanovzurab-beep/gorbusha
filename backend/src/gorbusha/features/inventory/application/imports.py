"""Bulk importing a store's price-list upload into manual products (2026-12-08)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select, text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose
from gorbusha.features.inventory.domain.import_values import normalize_sku
from gorbusha.features.inventory.domain.imports import (
    ImportRow,
    RowProblem,
    parse_product_sheets,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.inventory.infrastructure.tables import read_sheets
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES

MAX_BYTES = 20 * 1024 * 1024
MAX_REPORTED_PROBLEMS = 50


@dataclass(frozen=True, slots=True)
class ImportSummary:
    """What a price-list import changed and which rows it skipped."""

    created: int
    updated: int
    skipped: int
    problems: tuple[RowProblem, ...]


class StoreProductImports:
    """Claims a price-list upload, parses it and upserts the store's manual products."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ports: PortDirectory,
        objects: Mapping[Home, ObjectStorage],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._objects = objects

    async def from_upload(
        self, home: Home, org_id: UUID, user_id: UUID, upload_id: UUID
    ) -> ImportSummary:
        """The store's own price-list upload, parsed in this request."""
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.PRICE_LIST
            )
        if claimed.size_bytes > MAX_BYTES:
            raise AppError("store_import_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        try:
            data = await _bytes_of(self._objects[home], claimed.object_key)
        except ObjectNotFoundError as error:
            raise AppError("store_import_file_missing", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        return await self.import_bytes(home, org_id, claimed.filename, claimed.content_type, data)

    async def import_bytes(
        self, home: Home, org_id: UUID, filename: str, content_type: str, data: bytes
    ) -> ImportSummary:
        """Parse bytes and apply the rows; useful to both the upload path and tests."""
        sheets = read_sheets(filename, content_type, data)
        outcome = parse_product_sheets(sheets)
        if outcome.fatal is not None:
            raise AppError("store_import_no_header", HTTPStatus.UNPROCESSABLE_ENTITY)
        return await self._write(home, org_id, outcome.rows, outcome.problems, outcome.skipped)

    async def _write(
        self,
        home: Home,
        org_id: UUID,
        rows: tuple[ImportRow, ...],
        parsed_problems: tuple[RowProblem, ...],
        parsed_skipped: int,
    ) -> ImportSummary:
        now = datetime.now(UTC)
        problems = list(parsed_problems)
        created = updated = skipped = parsed_skipped
        unique = _unique_rows(rows, problems)
        skipped += len(rows) - len(unique)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:org))"), {"org": str(org_id)}
            )
            bought = {
                normalize_sku(line.sku)
                for line in await self._ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
                if line.sku
            }
            stored = list(
                await session.scalars(
                    select(StoreProduct).where(
                        StoreProduct.org_id == org_id, StoreProduct.manual.is_(True)
                    )
                )
            )
            by_sku = {normalize_sku(row.sku or ""): row for row in stored}
            by_name = {row.name.casefold(): row for row in stored if row.name}
            for row in unique:
                key = normalize_sku(row.sku)
                existing = by_sku.get(key)
                if row.generated_sku and existing is None:
                    existing = by_name.get(row.name.casefold())
                if key in bought:
                    skipped += 1
                    problems.append(RowProblem(row.sheet, row.row, "sku_is_bought"))
                elif existing is not None:
                    _update(existing, row, now)
                    updated += 1
                else:
                    session.add(_new(org_id, row, now))
                    created += 1
            await session.flush()
        return ImportSummary(created, updated, skipped, tuple(problems[:MAX_REPORTED_PROBLEMS]))


def _unique_rows(rows: tuple[ImportRow, ...], problems: list[RowProblem]) -> list[ImportRow]:
    seen: set[str] = set()
    unique: list[ImportRow] = []
    for row in rows:
        key = normalize_sku(row.sku)
        if key in seen:
            problems.append(RowProblem(row.sheet, row.row, "duplicate_sku"))
            continue
        seen.add(key)
        unique.append(row)
    return unique


def _new(org_id: UUID, row: ImportRow, now: datetime) -> StoreProduct:
    return StoreProduct(
        id=new_id(),
        org_id=org_id,
        product_id=None,
        sku=row.sku,
        name=row.name,
        supplier_name=row.supplier,
        category=row.category,
        memory=row.memory,
        color=row.color,
        country=row.country,
        purchase_price=row.purchase_price,
        retail_price=row.retail_price,
        stock_adjustment=0 if row.stock is None else row.stock,
        manual=True,
        created_at=now,
        updated_at=now,
    )


def _update(existing: StoreProduct, row: ImportRow, now: datetime) -> None:
    existing.name = row.name
    if row.supplier:
        existing.supplier_name = row.supplier
    if row.category:
        existing.category = row.category
    if row.memory:
        existing.memory = row.memory
    if row.color:
        existing.color = row.color
    if row.country:
        existing.country = row.country
    if row.purchase_price is not None:
        existing.purchase_price = row.purchase_price
    if row.retail_price is not None:
        existing.retail_price = row.retail_price
    if row.stock is not None:
        existing.stock_adjustment = row.stock
    existing.updated_at = now


async def _bytes_of(objects: ObjectStorage, key: str) -> bytes:
    async with objects.open(key) as stream:
        chunks = [chunk async for chunk in stream.chunks(1024 * 1024)]
    return b"".join(chunks)


__all__ = ["MAX_BYTES", "ImportSummary", "StoreProductImports"]
