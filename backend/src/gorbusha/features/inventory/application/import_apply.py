"""Applying the rows of a store's price list to its manual products (2026-12-12)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.markup import read_markup
from gorbusha.features.inventory.application.price_changes import (
    notify_price_changes,
    price_change_of,
    repriced_retail,
)
from gorbusha.features.inventory.contracts.prices import ProductPriceChange
from gorbusha.features.inventory.domain.imports import ImportRow, RowProblem
from gorbusha.features.inventory.domain.products import StoreMarkup, normalize_sku
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory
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


@dataclass(frozen=True, slots=True)
class _ApplyContext:
    """The values every row of one write shares."""

    org_id: UUID
    now: datetime
    markup: StoreMarkup | None
    categories: dict[str, str]
    preserve_category: bool


async def apply_import_rows(
    transactions: Transactions,
    ports: PortDirectory,
    org_id: UUID,
    batch: ImportBatch,
) -> ImportSummary:
    """Upsert the file's rows; with `replace`, remove manual goods the file no longer names."""
    now = datetime.now(UTC)
    problems = list(batch.problems)
    created = updated = removed = 0
    skipped = batch.skipped
    unique = _unique_rows(batch.rows, problems)
    skipped += len(batch.rows) - len(unique)
    changes: list[ProductPriceChange] = []
    async with transactions.begin(TenancyScope(org_id=org_id)) as session:
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:org))"), {"org": str(org_id)}
        )
        markup = await read_markup(session, org_id)
        bought = {
            normalize_sku(line.sku)
            for line in await ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
            if line.sku
        }
        context = _ApplyContext(
            org_id,
            now,
            markup,
            await _known_categories(session, org_id),
            batch.replace,
        )
        stored = list(
            await session.scalars(
                select(StoreProduct).where(
                    StoreProduct.org_id == org_id, StoreProduct.manual.is_(True)
                )
            )
        )
        by_sku = {normalize_sku(row.sku): row for row in stored}
        by_name = {row.name.casefold(): row for row in stored if row.name}
        kept: set[UUID] = set()
        applied = 0
        for row in unique:
            key = normalize_sku(row.sku)
            existing = by_sku.get(key)
            if row.generated_sku and existing is None:
                existing = by_name.get(row.name.casefold())
            if key in bought:
                skipped += 1
                problems.append(RowProblem(row.sheet, row.row, "sku_is_bought"))
            elif existing is not None:
                change = _update(existing, row, context)
                if change is not None:
                    changes.append(change)
                kept.add(existing.id)
                updated += 1
                applied += 1
            else:
                session.add(_new(row, context))
                created += 1
                applied += 1
        if batch.replace and applied > 0:
            removed = await _remove_absent(session, org_id, stored, kept)
        await session.flush()
    await notify_price_changes(ports, org_id, changes)
    return ImportSummary(
        created,
        updated,
        skipped,
        tuple(problems[:MAX_REPORTED_PROBLEMS]),
        removed,
    )


async def _known_categories(session: AsyncSession, org_id: UUID) -> dict[str, str]:
    names = await session.scalars(
        select(StoreProductCategory.name).where(StoreProductCategory.org_id == org_id)
    )
    return {key_of(name): name for name in names}


def _category_name(raw: str, known: dict[str, str]) -> str:
    name = raw.strip()
    if not name:
        return ""
    return known.setdefault(key_of(name), name)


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


def _new(row: ImportRow, context: _ApplyContext) -> StoreProduct:
    return StoreProduct(
        id=new_id(),
        org_id=context.org_id,
        product_id=None,
        sku=row.sku,
        name=row.name,
        supplier_name=row.supplier,
        category=_category_name(row.category, context.categories),
        memory=row.memory,
        color=row.color,
        country=row.country,
        purchase_price=row.purchase_price,
        retail_price=row.retail_price,
        stock_adjustment=0 if row.stock is None else row.stock,
        manual=True,
        created_at=context.now,
        updated_at=context.now,
    )


def _update(
    existing: StoreProduct,
    row: ImportRow,
    context: _ApplyContext,
) -> ProductPriceChange | None:
    old_purchase = existing.purchase_price
    old_retail = existing.retail_price
    _copy_import_fields(
        existing, row, context.categories, preserve_category=context.preserve_category
    )
    if row.purchase_price is not None:
        existing.purchase_price = row.purchase_price
    if row.retail_price is not None:
        existing.retail_price = row.retail_price
    elif existing.purchase_price != old_purchase:
        existing.retail_price = repriced_retail(
            existing.purchase_price, context.markup, existing.retail_price
        )
    if row.stock is not None:
        existing.stock_adjustment = row.stock
    existing.updated_at = context.now
    if existing.purchase_price == old_purchase and existing.retail_price == old_retail:
        return None
    return price_change_of(existing)


def _copy_import_fields(
    existing: StoreProduct,
    row: ImportRow,
    categories: dict[str, str],
    *,
    preserve_category: bool,
) -> None:
    existing.name = row.name
    category = _category_name(row.category, categories) if row.category else ""
    if category and not (preserve_category and existing.category.strip()):
        existing.category = category
    for target, value in (
        ("supplier_name", row.supplier),
        ("memory", row.memory),
        ("color", row.color),
        ("country", row.country),
    ):
        if value:
            setattr(existing, target, value)


__all__ = ["MAX_REPORTED_PROBLEMS", "ImportBatch", "ImportSummary", "apply_import_rows"]
