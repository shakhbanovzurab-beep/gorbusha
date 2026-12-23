"""The store's assortment: reads, manual items and settings (G11.1)."""

from dataclasses import replace
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import (
    AssortmentFilters,
    AssortmentPage,
    filter_items,
    page_of,
    totals_of,
)
from gorbusha.features.inventory.application.assortment_read import (
    read_assortment,
    read_settings,
)
from gorbusha.features.inventory.application.bulk_products import (
    BulkEdit,
    BulkTarget,
    apply_bulk_edit,
    remove_targets,
)
from gorbusha.features.inventory.application.category_products import (
    load_category_products,
    visible_products,
)
from gorbusha.features.inventory.application.category_rows import category_scope
from gorbusha.features.inventory.application.own_prices import (
    cost_of,
    kept_price,
    reprice_manual,
)
from gorbusha.features.inventory.application.price_changes import announce_prices
from gorbusha.features.inventory.application.product_rows import (
    ProductFacts,
    PurchaseSettings,
    apply_manual,
    check_sku,
    facts_of,
    hidden_purchase_row,
    mark_hidden,
)
from gorbusha.features.inventory.domain.products import (
    AssortmentItem,
    ManualDraft,
    ProductPatch,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES, PurchaseLine
from gorbusha.features.sales.contracts.inventory import STORE_SALES, SoldLine

__all__ = ["PurchaseSettings", "StoreProducts"]


class StoreProducts:
    """One store's assortment over orders, sales and its own settings."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def list(self, org_id: UUID, filters: AssortmentFilters) -> AssortmentPage:
        """The store's bought and manual goods, filtered and keyset paged."""
        scoped = filters
        if filters.category.strip():
            async with self._transactions.begin(
                TenancyScope(org_id=org_id), read_only=True
            ) as session:
                keys = await category_scope(session, org_id, filters.category)
            scoped = replace(filters, category_keys=keys)
        items = await self.assortment(org_id)
        visible = filter_items(items, scoped)
        page, next_cursor = page_of(visible, filters)
        return AssortmentPage(page, next_cursor, totals_of(visible), len(items))

    async def assortment(self, org_id: UUID) -> tuple[AssortmentItem, ...]:
        """Everything the store can sell, before the screen's filters."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            return await read_assortment(session, self._ports, org_id)

    async def create_manual(self, org_id: UUID, draft: ManualDraft) -> ProductFacts:
        """Add an off-platform item with its own stock and prices."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            purchases = await self._purchases(session, org_id)
            settings = await read_settings(session, org_id)
            check_sku(draft.sku, settings, purchases)
            row = StoreProduct(
                id=new_id(),
                org_id=org_id,
                product_id=None,
                sku=draft.sku.strip(),
                name=draft.name.strip(),
                supplier_name=draft.supplier_name.strip(),
                category=draft.category.strip()[:120],
                memory=draft.memory.strip()[:40],
                color=draft.color.strip()[:80],
                country=draft.country.strip()[:80],
                purchase_price=draft.purchase_price,
                retail_price=await kept_price(
                    session, org_id, draft.retail_price, draft.purchase_price
                ),
                stock_adjustment=max(0, draft.stock),
                manual=True,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await announce_prices(session, self._ports, org_id, {row.id})
            return facts_of(row)

    async def set_purchase_settings(
        self,
        org_id: UUID,
        product_id: UUID,
        settings: PurchaseSettings,
    ) -> None:
        """Set the retail price, stock correction and category for a bought product."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            purchases = await self._purchases(session, org_id)
            if not any(line.product_id == product_id for line in purchases):
                raise AppError("store_product_not_bought", HTTPStatus.UNPROCESSABLE_ENTITY)
            cost = cost_of(purchases, product_id)
            retail = await kept_price(session, org_id, settings.retail_price, cost)
            row = await session.scalar(
                select(StoreProduct).where(
                    StoreProduct.org_id == org_id,
                    StoreProduct.product_id == product_id,
                )
            )
            if row is None:
                row = StoreProduct(
                    id=new_id(),
                    org_id=org_id,
                    product_id=product_id,
                    sku=None,
                    name=None,
                    supplier_name=None,
                    category=settings.category.strip()[:120],
                    purchase_price=None,
                    retail_price=retail,
                    stock_adjustment=settings.stock_adjustment,
                    manual=False,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.retail_price = retail
                row.stock_adjustment = settings.stock_adjustment
                row.category = settings.category.strip()[:120]
                row.hidden_at = None
                row.updated_at = now
            await announce_prices(session, self._ports, org_id, {product_id})

    async def update(self, org_id: UUID, product_id: UUID, patch: ProductPatch) -> None:
        """Change a manual item, or a bought product's retail price and stock correction."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            row = await session.get(StoreProduct, product_id)
            if row is None or row.org_id != org_id:
                raise AppError("store_product_not_found", HTTPStatus.NOT_FOUND)
            before = (row.sku, row.purchase_price, row.retail_price)
            if not row.manual:
                forbidden = patch.provided - {"retail_price", "stock_adjustment", "category"}
                if forbidden:
                    raise AppError("store_product_settings_only", HTTPStatus.UNPROCESSABLE_ENTITY)
                if "category" in patch.provided:
                    row.category = (patch.category or "").strip()[:120]
                if "retail_price" in patch.provided:
                    cost = cost_of(await self._purchases(session, org_id), row.product_id)
                    row.retail_price = await kept_price(session, org_id, patch.retail_price, cost)
            else:
                if patch.stock_adjustment is not None and patch.stock_adjustment < 0:
                    raise AppError("store_product_stock_negative", HTTPStatus.UNPROCESSABLE_ENTITY)
                await self._update_manual(session, org_id, row, patch)
            if "stock_adjustment" in patch.provided and patch.stock_adjustment is not None:
                row.stock_adjustment = patch.stock_adjustment
            row.updated_at = datetime.now(UTC)
            if (row.sku, row.purchase_price, row.retail_price) != before:
                await announce_prices(session, self._ports, org_id, {row.id})

    async def bulk_update(
        self, org_id: UUID, targets: tuple[BulkTarget, ...], edit: BulkEdit
    ) -> int:
        """Apply the same edit to several products; a bought good gets its settings row."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            lines = (await self._purchases(session, org_id), await self._sold(session, org_id))
            return await self._bulk_edit(session, org_id, targets, edit, lines)

    async def bulk_update_category(self, org_id: UUID, category: str, edit: BulkEdit) -> int:
        """Apply the same bulk edit to every product in a category and its subcategories."""
        key = category.strip().casefold()
        if not key:
            return 0
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            scope = await category_scope(session, org_id, category)
            purchases = await self._purchases(session, org_id)
            sold = await self._sold(session, org_id)
            visible = visible_products(await load_category_products(session, org_id), purchases)
            targets = tuple(
                BulkTarget(id=row.row_id)
                for row in visible
                if row.category.strip().casefold() in scope
            )
            if not targets:
                return 0
            return await self._bulk_edit(session, org_id, targets, edit, (purchases, sold))

    async def bulk_delete(self, org_id: UUID, targets: tuple[BulkTarget, ...]) -> int:
        """Delete manual items and hide bought products from the assortment."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            purchases = await self._purchases(session, org_id)
            purchased = frozenset(line.product_id for line in purchases)
            return await remove_targets(session, org_id, targets, purchased)

    async def delete(self, org_id: UUID, product_id: UUID) -> None:
        """Delete a manual item, or clear a bought product's settings."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            row = await session.get(StoreProduct, product_id)
            if row is None or row.org_id != org_id:
                raise AppError("store_product_not_found", HTTPStatus.NOT_FOUND)
            await session.delete(row)
            if row.product_id is not None:
                await announce_prices(session, self._ports, org_id, {row.product_id})

    async def hide_purchase(self, org_id: UUID, product_id: UUID) -> None:
        """Hide a bought product from the store assortment; its order history stays."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            purchases = await self._purchases(session, org_id)
            if not any(line.product_id == product_id for line in purchases):
                raise AppError("store_product_not_bought", HTTPStatus.UNPROCESSABLE_ENTITY)
            row = await session.scalar(
                select(StoreProduct).where(
                    StoreProduct.org_id == org_id,
                    StoreProduct.product_id == product_id,
                )
            )
            if row is None:
                session.add(hidden_purchase_row(org_id, product_id, now))
            else:
                mark_hidden(row, now)
            await session.flush()

    async def _bulk_edit(
        self,
        session: AsyncSession,
        org_id: UUID,
        targets: tuple[BulkTarget, ...],
        edit: BulkEdit,
        lines: tuple[tuple[PurchaseLine, ...], tuple[SoldLine, ...]],
    ) -> int:
        updated = await apply_bulk_edit(session, org_id, targets, edit, lines)
        if updated and (edit.retail_price_set or edit.markup_percent is not None):
            goods = {key for item in targets for key in (item.id, item.product_id) if key}
            await announce_prices(session, self._ports, org_id, goods)
        return updated

    async def _update_manual(
        self, session: AsyncSession, org_id: UUID, row: StoreProduct, patch: ProductPatch
    ) -> None:
        if "sku" in patch.provided:
            if patch.sku is None:
                raise AppError("store_product_sku_required", HTTPStatus.UNPROCESSABLE_ENTITY)
            purchases = await self._purchases(session, org_id)
            settings = await read_settings(session, org_id)
            check_sku(patch.sku, settings, purchases, exclude_id=row.id)
            row.sku = patch.sku.strip()
        old_purchase = row.purchase_price
        apply_manual(row, patch)
        if patch.provided & {"purchase_price", "retail_price"}:
            await reprice_manual(session, row, old_purchase)

    async def _purchases(self, session: AsyncSession, org_id: UUID) -> tuple[PurchaseLine, ...]:
        return await self._ports.get(STORE_PURCHASES).delivered_lines(session, org_id)

    async def _sold(self, session: AsyncSession, org_id: UUID) -> tuple[SoldLine, ...]:
        return await self._ports.get(STORE_SALES).sold_lines(session, org_id)
