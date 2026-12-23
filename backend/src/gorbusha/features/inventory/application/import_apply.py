"""Applying the rows of a store's price list to its manual products (2026-12-12)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.import_links import sync_price_list_products
from gorbusha.features.inventory.application.import_write import (
    ApplyContext,
    ImportWriteState,
    WriteInput,
    apply_rows,
    known_categories,
    unique_rows,
)
from gorbusha.features.inventory.application.markup_row import read_markup
from gorbusha.features.inventory.application.price_changes import announce_prices
from gorbusha.features.inventory.domain.imports import ImportRow, RowProblem
from gorbusha.features.inventory.domain.products import normalize_sku
from gorbusha.features.inventory.infrastructure.records import StorePriceList, StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES

MAX_REPORTED_PROBLEMS = 50


@dataclass(frozen=True, slots=True)
class ImportSummary:
    """What a price-list import changed and which rows it skipped."""

    created: int
    updated: int
    skipped: int
    problems: tuple[RowProblem, ...]
    removed: int = 0


@dataclass(frozen=True, slots=True)
class ImportBatch:
    """The readable rows and skip report of one parsed price list."""

    rows: tuple[ImportRow, ...]
    problems: tuple[RowProblem, ...]
    skipped: int
    replace: bool = False
    price_list_id: UUID | None = None
    file_key: str | None = None


async def apply_import_rows(
    transactions: Transactions,
    ports: PortDirectory,
    org_id: UUID,
    batch: ImportBatch,
) -> ImportSummary:
    """Upsert the file's rows; with `replace`, refresh the goods of the replacing list.

    The sales awaiting payment take the new prices in the same transaction.
    """
    now = datetime.now(UTC)
    state = ImportWriteState(list(batch.problems), batch.skipped)
    unique = unique_rows(batch.rows, state.problems)
    state.skipped += len(batch.rows) - len(unique)
    async with transactions.begin(TenancyScope(org_id=org_id)) as session:
        await lock_account_trade(session, org_id)
        record = None
        if batch.price_list_id is not None:
            record = await session.get(StorePriceList, batch.price_list_id, with_for_update=True)
            if record is None or record.org_id != org_id or record.file_key != batch.file_key:
                return ImportSummary(0, 0, 0, (), 0)
        markup = await read_markup(session, org_id)
        bought = {
            normalize_sku(line.sku)
            for line in await ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
            if line.sku
        }
        stored = await _stored_products(session, org_id)
        context = ApplyContext(
            org_id,
            now,
            markup,
            await known_categories(session, org_id),
            batch.replace,
        )
        apply_rows(session, WriteInput(unique, stored, bought, context), state)
        removed = 0
        if record is not None and batch.price_list_id is not None:
            if state.applied > 0:
                removed = await sync_price_list_products(
                    session, org_id, batch.price_list_id, state.kept, replace=batch.replace
                )
            record.status = "ready" if state.applied > 0 else "failed"
            record.error_code = None if state.applied > 0 else "no_rows"
            record.items_count = state.applied
            record.processed_at = now
        elif batch.replace and state.applied > 0:
            removed = await _remove_absent(session, org_id, stored, state.kept)
        # Вместе с товарами: импорт, чьи продажи остались при старых ценах, готовым не станет.
        await announce_prices(session, ports, org_id)
    return ImportSummary(
        state.created,
        state.updated,
        state.skipped,
        tuple(state.problems[:MAX_REPORTED_PROBLEMS]),
        removed,
    )


async def _stored_products(session: AsyncSession, org_id: UUID) -> list[StoreProduct]:
    return list(
        await session.scalars(
            select(StoreProduct).where(StoreProduct.org_id == org_id, StoreProduct.manual.is_(True))
        )
    )


async def _remove_absent(
    session: AsyncSession,
    org_id: UUID,
    stored: list[StoreProduct],
    kept: set[UUID],
) -> int:
    absent = [row.id for row in stored if row.id not in kept]
    if not absent:
        return 0
    await session.execute(
        delete(StoreProduct).where(
            StoreProduct.org_id == org_id,
            StoreProduct.manual.is_(True),
            StoreProduct.id.in_(absent),
        )
    )
    return len(absent)


__all__ = ["MAX_REPORTED_PROBLEMS", "ImportBatch", "ImportSummary", "apply_import_rows"]
