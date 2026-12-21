"""Importing a store's price-list upload into its manual products (2026-12-08, 2026-12-12).

The upload is claimed in the request and read in the background on the bulk queue: the
catalogue's reader (`PRICE_LIST_READER`) may ask a model, which takes longer than a request
may. The cabinet follows the job until it is done. Rows are upserted by SKU, so a retried
task or a repeated upload updates the same products.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import select, text

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose
from gorbusha.features.inventory.application.import_rows import import_row
from gorbusha.features.inventory.application.markup import read_markup
from gorbusha.features.inventory.application.price_changes import (
    notify_price_changes,
    price_change_of,
    repriced_retail,
)
from gorbusha.features.inventory.application.tasks import (
    IMPORT_PRICE_LIST,
    ImportPriceListPayload,
    InventoryTaskSender,
)
from gorbusha.features.inventory.contracts.prices import ProductPriceChange
from gorbusha.features.inventory.domain.imports import MAX_ROWS, ImportRow, RowProblem
from gorbusha.features.inventory.domain.products import StoreMarkup, normalize_sku
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJob, ImportJobs
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES

MAX_BYTES = 20 * 1024 * 1024
MAX_REPORTED_PROBLEMS = 50
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ImportSummary:
    """What a price-list import changed and which rows it skipped."""

    created: int
    updated: int
    skipped: int
    problems: tuple[RowProblem, ...]


class StoreProductImports:
    """Claims a price-list upload, reads it in the background and upserts the products."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        storage: tuple[ObjectStorage, ImportJobs],
        tasks: InventoryTaskSender,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._objects, self._jobs = storage
        self._tasks = tasks

    async def start(self, org_id: UUID, user_id: UUID, upload_id: UUID) -> ImportJob:
        """Claim the upload and queue its import; the job answers how far it got."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.PRICE_LIST
            )
        if claimed.size_bytes > MAX_BYTES:
            raise AppError("store_import_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        job = ImportJob(id=new_id(), status="processing")
        await self._jobs.put(org_id, job)
        payload = ImportPriceListPayload(
            org_id=org_id,
            user_id=user_id,
            job_id=job.id,
            object_key=claimed.object_key,
            filename=claimed.filename,
        )
        await self._tasks.send(IMPORT_PRICE_LIST, payload)
        return job

    async def job(self, org_id: UUID, job_id: UUID) -> ImportJob:
        """The account's job; an unknown or expired one is 404."""
        job = await self._jobs.get(org_id, job_id)
        if job is None:
            raise AppError("store_import_not_found", HTTPStatus.NOT_FOUND)
        return job

    async def run(self, payload: ImportPriceListPayload) -> None:
        """Read the upload and write its rows; the job ends done or failed with a code."""
        if payload.org_id is None:
            return
        org_id = payload.org_id
        try:
            data = await _bytes_of(self._objects, payload.object_key)
        except ObjectNotFoundError:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error="file_missing"))
            return
        try:
            summary = await self.import_bytes(org_id, payload.filename, data)
        except AppError as error:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error=error.code))
            return
        except Exception:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error="import_failed"))
            raise
        done = ImportJob(
            payload.job_id, "done", summary.created, summary.updated, summary.skipped,
            summary.problems,
        )  # fmt: skip
        await self._jobs.put(org_id, done)

    async def import_bytes(self, org_id: UUID, filename: str, data: bytes) -> ImportSummary:
        """Read a file with the catalogue's reader and apply its rows."""
        read = await self._ports.get(PRICE_LIST_READER).read(filename, data)
        if read.fatal is not None and not read.offers:
            raise AppError(f"store_import_{read.fatal}", HTTPStatus.UNPROCESSABLE_ENTITY)
        problems = [RowProblem(item.sheet, item.row, item.code) for item in read.problems]
        rows: list[ImportRow] = []
        for offer in read.offers:
            made = import_row(offer)
            if isinstance(made, RowProblem):
                problems.append(made)
            elif len(rows) >= MAX_ROWS:
                problems.append(RowProblem(offer.sheet, offer.row, "too_many_rows"))
            else:
                rows.append(made)
        skipped = read.skipped + (len(problems) - len(read.problems))
        log.info("Прайс магазина прочитан", rows=len(rows), skipped=skipped, model=read.used_model)
        return await self._write(org_id, tuple(rows), tuple(problems), skipped)

    async def _write(
        self,
        org_id: UUID,
        rows: tuple[ImportRow, ...],
        parsed_problems: tuple[RowProblem, ...],
        parsed_skipped: int,
    ) -> ImportSummary:
        now = datetime.now(UTC)
        problems = list(parsed_problems)
        created = updated = 0
        skipped = parsed_skipped
        unique = _unique_rows(rows, problems)
        skipped += len(rows) - len(unique)
        changes: list[ProductPriceChange] = []
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:org))"), {"org": str(org_id)}
            )
            markup = await read_markup(session, org_id)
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
                    if (change := _update(existing, row, now, markup)) is not None:
                        changes.append(change)
                    updated += 1
                else:
                    session.add(_new(org_id, row, now))
                    created += 1
            await session.flush()
        await notify_price_changes(self._ports, org_id, changes)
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


def _update(
    existing: StoreProduct, row: ImportRow, now: datetime, markup: StoreMarkup | None
) -> ProductPriceChange | None:
    old_purchase = existing.purchase_price
    _copy_import_fields(existing, row)
    if row.purchase_price is not None:
        existing.purchase_price = row.purchase_price
    if row.retail_price is not None:
        existing.retail_price = row.retail_price
    elif existing.purchase_price != old_purchase:
        existing.retail_price = repriced_retail(
            existing.purchase_price, markup, existing.retail_price
        )
    if row.stock is not None:
        existing.stock_adjustment = row.stock
    existing.updated_at = now
    if existing.purchase_price == old_purchase:
        return None
    return price_change_of(existing)


def _copy_import_fields(existing: StoreProduct, row: ImportRow) -> None:
    existing.name = row.name
    for target, value in (
        ("supplier_name", row.supplier),
        ("category", row.category),
        ("memory", row.memory),
        ("color", row.color),
        ("country", row.country),
    ):
        if value:
            setattr(existing, target, value)


async def _bytes_of(objects: ObjectStorage, key: str) -> bytes:
    async with objects.open(key) as stream:
        chunks = [chunk async for chunk in stream.chunks(1024 * 1024)]
    return b"".join(chunks)


__all__ = ["MAX_BYTES", "ImportSummary", "StoreProductImports"]
