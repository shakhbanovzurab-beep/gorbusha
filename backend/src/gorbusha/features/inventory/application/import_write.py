"""Turning parsed store price-list rows into manual product rows."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.price_changes import (
    price_change_of,
    repriced_retail,
)
from gorbusha.features.inventory.contracts.prices import ProductPriceChange
from gorbusha.features.inventory.domain.imports import ImportRow, RowProblem
from gorbusha.features.inventory.domain.products import StoreMarkup, normalize_sku
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory


@dataclass(frozen=True, slots=True)
class ApplyContext:
    """The values every row of one import shares."""

    org_id: UUID
    now: datetime
    markup: StoreMarkup | None
    categories: dict[str, str]
    preserve_category: bool


@dataclass(frozen=True, slots=True)
class WriteInput:
    """The rows and existing state one write operation works over."""

    rows: list[ImportRow]
    stored: list[StoreProduct]
    bought: set[str]
    context: ApplyContext


@dataclass(slots=True)
class ImportWriteState:
    """Counters and side effects collected while writing the rows."""

    problems: list[RowProblem]
    skipped: int
    created: int = 0
    updated: int = 0
    applied: int = 0
    kept: set[UUID] = field(default_factory=set)
    changes: list[ProductPriceChange] = field(default_factory=list)


async def known_categories(session: AsyncSession, org_id: UUID) -> dict[str, str]:
    """Existing category spellings of the store, by case-insensitive key."""
    known: dict[str, str] = {}
    names = await session.scalars(
        select(StoreProductCategory.name).where(StoreProductCategory.org_id == org_id)
    )
    for name in names:
        known.setdefault(key_of(name), name)
    used = await session.scalars(
        select(StoreProduct.category).where(
            StoreProduct.org_id == org_id,
            StoreProduct.manual.is_(True),
            StoreProduct.category != "",
        )
    )
    for name in used:
        known.setdefault(key_of(name), name)
    return known


def unique_rows(rows: tuple[ImportRow, ...], problems: list[RowProblem]) -> list[ImportRow]:
    """One row per normalized SKU; duplicates are named as skipped problems."""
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


def apply_rows(session: AsyncSession, data: WriteInput, state: ImportWriteState) -> None:
    """Upsert every row and record its counters and price changes in the state."""
    by_sku = {normalize_sku(row.sku): row for row in data.stored}
    by_name = {row.name.casefold(): row for row in data.stored if row.name}
    for row in data.rows:
        key = normalize_sku(row.sku)
        existing = by_sku.get(key)
        if row.generated_sku and existing is None:
            existing = by_name.get(row.name.casefold())
        if key in data.bought:
            state.skipped += 1
            state.problems.append(RowProblem(row.sheet, row.row, "sku_is_bought"))
        elif existing is not None:
            change = _update(existing, row, data.context)
            if change is not None:
                state.changes.append(change)
            state.kept.add(existing.id)
            state.updated += 1
            state.applied += 1
        else:
            row_record = _new(row, data.context)
            session.add(row_record)
            state.kept.add(row_record.id)
            state.created += 1
            state.applied += 1


def _category_name(raw: str, known: dict[str, str]) -> str:
    name = raw.strip()
    if not name:
        return ""
    return known.setdefault(key_of(name), name)


def _new(row: ImportRow, context: ApplyContext) -> StoreProduct:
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
    context: ApplyContext,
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


__all__ = [
    "ApplyContext",
    "ImportWriteState",
    "WriteInput",
    "apply_rows",
    "known_categories",
    "unique_rows",
]
