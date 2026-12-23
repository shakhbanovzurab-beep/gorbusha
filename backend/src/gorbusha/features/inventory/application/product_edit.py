"""Changing one product of the store: a manual item or a bought product's settings."""

from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment_read import read_settings
from gorbusha.features.inventory.application.bulk_products import BulkTarget
from gorbusha.features.inventory.application.own_prices import (
    cost_of,
    kept_price,
    reprice_manual,
)
from gorbusha.features.inventory.application.position_edit import (
    Positions,
    broadcast_positions,
    set_price_rule,
)
from gorbusha.features.inventory.application.price_changes import announce_prices
from gorbusha.features.inventory.application.product_rows import (
    PurchaseSettings,
    apply_manual,
    check_sku,
    settings_row,
)
from gorbusha.features.inventory.application.supply_accounts import own_rows
from gorbusha.features.inventory.application.supply_rows import decision_rows
from gorbusha.features.inventory.domain.products import AssortmentItem, ProductPatch
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES

SETTINGS_FIELDS = frozenset({"retail_price", "stock_adjustment", "category"})


async def set_purchase(
    session: AsyncSession,
    ports: PortDirectory,
    org_id: UUID,
    product_id: UUID,
    settings: PurchaseSettings,
) -> None:
    """Set the retail price, stock correction and category for a bought product."""
    now = datetime.now(UTC)
    purchases = await ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
    if not any(line.product_id == product_id for line in purchases):
        raise AppError("store_product_not_bought", HTTPStatus.UNPROCESSABLE_ENTITY)
    shown = _shown(await broadcast_positions(session, ports, org_id), BulkTarget(None, product_id))
    retail = settings.retail_price
    if shown is None:
        retail = await kept_price(session, org_id, retail, cost_of(purchases, product_id))
    row = await session.scalar(
        select(StoreProduct).where(
            StoreProduct.org_id == org_id, StoreProduct.product_id == product_id
        )
    )
    if row is None:
        row = settings_row(org_id, product_id, now)
        session.add(row)
    row.retail_price = retail
    row.stock_adjustment = settings.stock_adjustment
    row.category = settings.category.strip()[:120]
    row.hidden_at = None
    row.updated_at = now
    if shown is not None:
        await session.flush()
        await _edit_position(session, org_id, row, shown, frozenset({"retail_price", "category"}))
    await announce_prices(session, ports, org_id, {product_id})


async def edit_product(
    session: AsyncSession, ports: PortDirectory, org_id: UUID, row_id: UUID, patch: ProductPatch
) -> None:
    """Change a manual item, or a bought product's retail price and stock correction."""
    row = await session.get(StoreProduct, row_id)
    if row is None or row.org_id != org_id:
        raise AppError("store_product_not_found", HTTPStatus.NOT_FOUND)
    shown = _shown(await broadcast_positions(session, ports, org_id), BulkTarget(row.id))
    before = (row.sku, row.purchase_price, row.retail_price)
    if row.manual:
        # У объединённой позиции правят её общий остаток: поправка одной строки бывает ниже нуля.
        if shown is None and patch.stock_adjustment is not None and patch.stock_adjustment < 0:
            raise AppError("store_product_stock_negative", HTTPStatus.UNPROCESSABLE_ENTITY)
        await _edit_manual(session, ports, row, patch, priced_by_position=shown is not None)
    else:
        await _edit_purchase(session, ports, row, patch, priced_by_position=shown is not None)
    if "stock_adjustment" in patch.provided and patch.stock_adjustment is not None:
        row.stock_adjustment = patch.stock_adjustment
    row.updated_at = datetime.now(UTC)
    if shown is not None:
        await _edit_position(session, org_id, row, shown, patch.provided)
        await announce_prices(session, ports, org_id, {row.id})
    elif (row.sku, row.purchase_price, row.retail_price) != before:
        await announce_prices(session, ports, org_id, {row.id})


def _shown(positions: Positions | None, target: BulkTarget) -> AssortmentItem | None:
    """The position of the good when it meets the suppliers' goods."""
    if positions is None:
        return None
    found = next(iter(positions.find((target,))), None)
    return None if found is None or found.supply is None else found


async def _edit_position(
    session: AsyncSession,
    org_id: UUID,
    row: StoreProduct,
    shown: AssortmentItem,
    provided: frozenset[str],
) -> None:
    """Carry the row's new price and category to the whole position it belongs to.

    The card sends the price it showed. When it is still that price, the position keeps its
    rule: turning the shown number into a price of its own would stop it following the supplier.
    """
    facts = shown.supply
    if facts is None or not provided & {"retail_price", "category"}:
        return
    now = datetime.now(UTC)
    decision = (await decision_rows(session, org_id, (facts.sku,), now)).edit(facts.sku)
    stored = await own_rows(session, org_id, now)
    others = [found for ref in facts.rows if (found := stored.by_id(ref)) is not None]
    others = [found for found in others if found.id != row.id]
    if "category" in provided and row.category != shown.category:
        decision.category = row.category
        for other in others:
            other.category = row.category
    if "retail_price" in provided:
        price: Decimal | None = row.retail_price
        if price == shown.retail_price and price is not None:
            row.retail_price = shown.own_retail
        else:
            cost = row.purchase_price if row.manual else facts.cost
            price = await kept_price(session, org_id, price, cost)
            set_price_rule(decision, (row, *others), price, None)
            row.retail_price, decision.retail_price = price, None


async def _edit_purchase(
    session: AsyncSession,
    ports: PortDirectory,
    row: StoreProduct,
    patch: ProductPatch,
    *,
    priced_by_position: bool,
) -> None:
    if patch.provided - SETTINGS_FIELDS:
        raise AppError("store_product_settings_only", HTTPStatus.UNPROCESSABLE_ENTITY)
    if "category" in patch.provided:
        row.category = (patch.category or "").strip()[:120]
    if "retail_price" in patch.provided:
        row.retail_price = patch.retail_price
        if not priced_by_position:
            purchases = await ports.get(STORE_PURCHASES).delivered_lines(session, row.org_id)
            cost = cost_of(purchases, row.product_id)
            row.retail_price = await kept_price(session, row.org_id, patch.retail_price, cost)


async def _edit_manual(
    session: AsyncSession,
    ports: PortDirectory,
    row: StoreProduct,
    patch: ProductPatch,
    *,
    priced_by_position: bool,
) -> None:
    if "sku" in patch.provided:
        if patch.sku is None:
            raise AppError("store_product_sku_required", HTTPStatus.UNPROCESSABLE_ENTITY)
        purchases = await ports.get(STORE_PURCHASES).delivered_lines(session, row.org_id)
        settings = await read_settings(session, row.org_id)
        check_sku(patch.sku, settings, purchases, exclude_id=row.id)
        row.sku = patch.sku.strip()
    old_purchase = row.purchase_price
    apply_manual(row, patch)
    if patch.provided & {"purchase_price", "retail_price"} and not priced_by_position:
        await reprice_manual(session, row, old_purchase)
