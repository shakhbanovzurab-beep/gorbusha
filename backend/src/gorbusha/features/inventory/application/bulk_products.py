"""Bulk edits of a store's assortment: one change applied to many selected products."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.application.product_rows import hidden_purchase_row, mark_hidden
from gorbusha.features.inventory.domain.markup import (
    MarkupKind,
    StoreMarkup,
    price_with_markup,
)
from gorbusha.features.inventory.domain.products import AssortmentItem, normalize_sku
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import PurchaseLine
from gorbusha.features.sales.contracts.inventory import SoldLine


@dataclass(frozen=True, slots=True)
class BulkTarget:
    """One selected product: its settings row, a bought product without one, or a supplier's
    good of the showcase."""

    id: UUID | None = None
    product_id: UUID | None = None
    supply_sku: str | None = None


def target_of(item: AssortmentItem) -> BulkTarget:
    """How an edit names a good of the assortment."""
    if item.id is None and item.product_id is None and item.supply is not None:
        return BulkTarget(supply_sku=item.supply.sku)
    return BulkTarget(item.id, item.product_id)


@dataclass(slots=True)
class _BulkContext:
    """The transaction and the maps a bulk row may need."""

    session: AsyncSession
    org_id: UUID
    by_id: dict[UUID, StoreProduct]
    by_product: dict[UUID, StoreProduct]
    prices: dict[UUID, Decimal]
    purchased: dict[UUID, int]
    latest_sku: dict[UUID, str]
    sold: dict[str, int]
    now: datetime


@dataclass(frozen=True, slots=True)
class BulkEdit:
    """The fields a bulk update applies; an absent field stays as it was."""

    stock: int | None = None
    stock_delta: int | None = None
    category: str | None = None
    retail_price_set: bool = False
    retail_price: Decimal | None = None
    markup_percent: Decimal | None = None


async def apply_bulk_edit(
    session: AsyncSession,
    org_id: UUID,
    targets: tuple[BulkTarget, ...],
    edit: BulkEdit,
    lines: tuple[tuple[PurchaseLine, ...], tuple[SoldLine, ...]],
) -> int:
    """Apply the edit to every found target; a bought good gets its settings row."""
    now = datetime.now(UTC)
    purchases, sold_lines = lines
    rows = list(await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id)))
    prices: dict[UUID, Decimal] = {}
    purchased: dict[UUID, int] = {}
    latest_sku: dict[UUID, str] = {}
    for line in purchases:
        prices[line.product_id] = line.price
        purchased[line.product_id] = purchased.get(line.product_id, 0) + line.quantity
        latest_sku[line.product_id] = line.sku or ""
    context = _BulkContext(
        session,
        org_id,
        {row.id: row for row in rows},
        {row.product_id: row for row in rows if row.product_id is not None},
        prices,
        purchased,
        latest_sku,
        {normalize_sku(line.sku): line.quantity for line in sold_lines},
        now,
    )
    updated = 0
    for target in targets:
        row = _bulk_row(target, context)
        if row is None:
            continue
        if not _apply_bulk(row, edit, context):
            continue
        row.updated_at = now
        updated += 1
    await session.flush()
    return updated


async def remove_targets(
    session: AsyncSession,
    org_id: UUID,
    targets: tuple[BulkTarget, ...],
    purchased_product_ids: frozenset[UUID],
) -> int:
    """Delete manual items and hide bought products; order history stays untouched."""
    now = datetime.now(UTC)
    rows = list(await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id)))
    by_id = {row.id: row for row in rows}
    by_product = {row.product_id: row for row in rows if row.product_id is not None}
    seen: set[UUID] = set()
    removed = 0
    for target in targets:
        if target.id is not None:
            row = by_id.get(target.id)
        elif target.product_id is not None:
            row = by_product.get(target.product_id)
        else:
            continue
        if row is not None:
            if row.id in seen:
                continue
            seen.add(row.id)
            if row.manual:
                await session.delete(row)
            else:
                mark_hidden(row, now)
            removed += 1
            continue
        if target.product_id is None or target.product_id not in purchased_product_ids:
            continue
        if target.product_id in by_product:
            continue
        row = hidden_purchase_row(org_id, target.product_id, now)
        session.add(row)
        by_product[target.product_id] = row
        removed += 1
    return removed


def _bulk_row(target: BulkTarget, context: _BulkContext) -> StoreProduct | None:
    if target.id is not None:
        return context.by_id.get(target.id)
    if target.product_id is None:
        return None
    found = context.by_product.get(target.product_id)
    if found is not None or target.product_id not in context.prices:
        return found
    row = StoreProduct(
        id=new_id(),
        org_id=context.org_id,
        product_id=target.product_id,
        sku=None,
        name=None,
        supplier_name=None,
        category="",
        purchase_price=None,
        retail_price=None,
        stock_adjustment=0,
        manual=False,
        created_at=context.now,
        updated_at=context.now,
    )
    context.session.add(row)
    context.by_product[target.product_id] = row
    return row


def _apply_bulk(row: StoreProduct, edit: BulkEdit, context: _BulkContext) -> bool:
    before = (row.category, row.stock_adjustment, row.retail_price)
    if edit.category is not None:
        row.category = edit.category.strip()[:120]
    if edit.stock is not None:
        row.stock_adjustment = _adjustment_for(row, edit.stock, context)
    elif edit.stock_delta is not None:
        floor = 0 if row.manual else -999999
        row.stock_adjustment = max(floor, min(999999, row.stock_adjustment + edit.stock_delta))
    if edit.retail_price_set:
        row.retail_price = edit.retail_price
    elif edit.markup_percent is not None:
        base = (
            row.purchase_price
            if row.manual
            else (None if row.product_id is None else context.prices.get(row.product_id))
        )
        if base is not None:
            row.retail_price = price_with_markup(
                base, StoreMarkup(MarkupKind.PERCENT, edit.markup_percent)
            )
    return (row.category, row.stock_adjustment, row.retail_price) != before


def _adjustment_for(row: StoreProduct, stock: int, context: _BulkContext) -> int:
    if row.manual:
        base = -context.sold.get(normalize_sku(row.sku or ""), 0)
    else:
        product = row.product_id
        base = (
            0
            if product is None
            else context.purchased.get(product, 0)
            - context.sold.get(normalize_sku(context.latest_sku.get(product, "")), 0)
        )
    return max(-999999, min(999999, stock - base))
