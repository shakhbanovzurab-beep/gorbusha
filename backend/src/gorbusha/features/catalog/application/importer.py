"""Writing a parsed price list into the catalogue (G1.2).

One task parses one file. A price or pre-order list replaces its own offers atomically and
recomputes the affected market listings; a stock list updates the quantities of the
existing offers without inventing a price. The workbook is read outside a transaction and
the write is one transaction, so a failed run leaves the previous catalogue untouched.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.catalog.application.import_rows import (
    WrittenRows,
    replace_offers,
    restock_offers,
)
from gorbusha.features.catalog.application.listing_rebuild import lock_catalogue
from gorbusha.features.catalog.application.price_intake_adapter import parse_price_list_intake
from gorbusha.features.catalog.contracts.events import PriceListUpdated
from gorbusha.features.catalog.contracts.price_lists import PriceListReader
from gorbusha.features.catalog.domain.imports import (
    MAX_ERRORS,
    ParsedRow,
    ParseResult,
    PriceListKind,
    RowError,
)
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport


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
            rows = await self._import_rows(session, org_id, record, result.rows)
            imported = rows.written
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
                    result.skipped + len(rows.repeated),
                    None if imported else "no_rows",
                    now,
                    (*result.errors, *rows.repeated)[:MAX_ERRORS],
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
    ) -> WrittenRows:
        kind = PriceListKind(record.kind)
        if kind is PriceListKind.STOCK:
            return WrittenRows(await restock_offers(session, org_id, record, rows, self._outbox))
        return await replace_offers(session, org_id, record, rows, self._outbox)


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
