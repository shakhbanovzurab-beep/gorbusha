"""The store's assortment: reads, manual items and settings (G11.1)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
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
from gorbusha.features.inventory.application.markup import read_markup
from gorbusha.features.inventory.domain.products import (
    AssortmentItem,
    ManualDraft,
    MarkupKind,
    ProductPatch,
    Purchase,
    Setting,
    SkuTakenError,
    Sold,
    StoreMarkup,
    build_assortment,
    check_manual_sku,
    normalize_sku,
    price_with_markup,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES, PurchaseLine
from gorbusha.features.sales.contracts.inventory import STORE_SALES, SoldLine


@dataclass(frozen=True, slots=True)
class ProductFacts:
    """A manual product or a settings row as the API returns it."""

    id: UUID
    product_id: UUID | None
    sku: str
    name: str
    supplier_name: str
    category: str
    memory: str
    color: str
    country: str
    purchase_price: Decimal | None
    retail_price: Decimal | None
    stock_adjustment: int
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class PurchaseSettings:
    """The store's retail price, stock correction and category for a bought product."""

    retail_price: Decimal | None
    stock_adjustment: int
    category: str = ""


@dataclass(frozen=True, slots=True)
class BulkTarget:
    """One selected product: its settings row, or a bought product without one."""

    id: UUID | None = None
    product_id: UUID | None = None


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


class StoreProducts:
    """One store's assortment over orders, sales and its own settings."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def list(self, home: Home, org_id: UUID, filters: AssortmentFilters) -> AssortmentPage:
        """The store's bought and manual goods, filtered and keyset paged."""
        items = await self.assortment(home, org_id)
        visible = filter_items(items, filters)
        page, next_cursor = page_of(visible, filters)
        return AssortmentPage(page, next_cursor, totals_of(visible), len(items))

    async def assortment(self, home: Home, org_id: UUID) -> tuple[AssortmentItem, ...]:
        """Everything the store can sell, before the screen's filters."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            purchases = await self._purchases(session, org_id)
            sold = await self._sold(session, org_id)
            settings = await self._settings(session, org_id)
            markup = await read_markup(session, org_id)
            return build_assortment(
                tuple(
                    Purchase(
                        product_id=line.product_id,
                        sku=line.sku,
                        name=line.name,
                        supplier_name=line.supplier_name,
                        quantity=line.quantity,
                        price=line.price,
                        delivered_at=line.delivered_at,
                    )
                    for line in purchases
                ),
                tuple(Sold(line.sku, line.quantity) for line in sold),
                settings,
                markup,
            )

    async def create_manual(self, home: Home, org_id: UUID, draft: ManualDraft) -> ProductFacts:
        """Add an off-platform item with its own stock and prices."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            purchases = await self._purchases(session, org_id)
            settings = await self._settings(session, org_id)
            _check_sku(draft.sku, settings, purchases)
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
                retail_price=draft.retail_price,
                stock_adjustment=max(0, draft.stock),
                manual=True,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await session.flush()
            return _facts(row)

    async def set_purchase_settings(
        self,
        home: Home,
        org_id: UUID,
        product_id: UUID,
        settings: PurchaseSettings,
    ) -> None:
        """Set the retail price, stock correction and category for a bought product."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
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
                row = StoreProduct(
                    id=new_id(),
                    org_id=org_id,
                    product_id=product_id,
                    sku=None,
                    name=None,
                    supplier_name=None,
                    category=settings.category.strip()[:120],
                    purchase_price=None,
                    retail_price=settings.retail_price,
                    stock_adjustment=settings.stock_adjustment,
                    manual=False,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.retail_price = settings.retail_price
                row.stock_adjustment = settings.stock_adjustment
                row.category = settings.category.strip()[:120]
                row.updated_at = now
            await session.flush()

    async def update(self, home: Home, org_id: UUID, product_id: UUID, patch: ProductPatch) -> None:
        """Change a manual item, or a bought product's retail price and stock correction."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(StoreProduct, product_id)
            if row is None or row.org_id != org_id:
                raise AppError("store_product_not_found", HTTPStatus.NOT_FOUND)
            if not row.manual:
                forbidden = patch.provided - {"retail_price", "stock_adjustment"}
                if forbidden:
                    raise AppError("store_product_settings_only", HTTPStatus.UNPROCESSABLE_ENTITY)
            else:
                if patch.stock_adjustment is not None and patch.stock_adjustment < 0:
                    raise AppError("store_product_stock_negative", HTTPStatus.UNPROCESSABLE_ENTITY)
                await self._update_manual(session, org_id, row, patch)
            if "retail_price" in patch.provided:
                row.retail_price = patch.retail_price
            if "stock_adjustment" in patch.provided and patch.stock_adjustment is not None:
                row.stock_adjustment = patch.stock_adjustment
            row.updated_at = now
            await session.flush()

    async def bulk_update(
        self, home: Home, org_id: UUID, targets: tuple[BulkTarget, ...], edit: BulkEdit
    ) -> int:
        """Apply the same edit to several products; a bought good gets its settings row."""
        now = datetime.now(UTC)
        updated = 0
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            rows = list(
                await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id))
            )
            by_id = {row.id: row for row in rows}
            by_product = {row.product_id: row for row in rows if row.product_id is not None}
            purchases = await self._purchases(session, org_id)
            prices: dict[UUID, Decimal] = {}
            purchased: dict[UUID, int] = {}
            latest_sku: dict[UUID, str] = {}
            for line in purchases:
                prices[line.product_id] = line.price
                purchased[line.product_id] = purchased.get(line.product_id, 0) + line.quantity
                latest_sku[line.product_id] = line.sku or ""
            sold = {
                normalize_sku(line.sku): line.quantity for line in await self._sold(session, org_id)
            }
            context = _BulkContext(
                session, org_id, by_id, by_product, prices, purchased, latest_sku, sold, now
            )
            for target in targets:
                row = _bulk_row(target, context)
                if row is None:
                    continue
                _apply_bulk(row, edit, context)
                row.updated_at = now
                updated += 1
            await session.flush()
        return updated

    async def bulk_delete(self, home: Home, org_id: UUID, targets: tuple[BulkTarget, ...]) -> int:
        """Remove the settings rows of the selected products; bought goods stay in orders."""
        removed = 0
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            rows = list(
                await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id))
            )
            by_id = {row.id: row for row in rows}
            by_product = {row.product_id: row for row in rows if row.product_id is not None}
            for target in targets:
                row = (
                    by_id.get(target.id)
                    if target.id is not None
                    else by_product.get(target.product_id)
                    if target.product_id
                    else None
                )
                if row is None:
                    continue
                await session.delete(row)
                removed += 1
        return removed

    async def delete(self, home: Home, org_id: UUID, product_id: UUID) -> None:
        """Delete a manual item, or clear a bought product's settings."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(StoreProduct, product_id)
            if row is None or row.org_id != org_id:
                raise AppError("store_product_not_found", HTTPStatus.NOT_FOUND)
            await session.delete(row)

    async def _update_manual(
        self, session: AsyncSession, org_id: UUID, row: StoreProduct, patch: ProductPatch
    ) -> None:
        if "sku" in patch.provided:
            if patch.sku is None:
                raise AppError("store_product_sku_required", HTTPStatus.UNPROCESSABLE_ENTITY)
            purchases = await self._purchases(session, org_id)
            settings = await self._settings(session, org_id)
            _check_sku(patch.sku, settings, purchases, exclude_id=row.id)
            row.sku = patch.sku.strip()
        _apply_manual(row, patch)

    async def _purchases(self, session: AsyncSession, org_id: UUID) -> tuple[PurchaseLine, ...]:
        return await self._ports.get(STORE_PURCHASES).delivered_lines(session, org_id)

    async def _sold(self, session: AsyncSession, org_id: UUID) -> tuple[SoldLine, ...]:
        return await self._ports.get(STORE_SALES).sold_lines(session, org_id)

    @staticmethod
    async def _settings(session: AsyncSession, org_id: UUID) -> tuple[Setting, ...]:
        rows = await session.scalars(
            select(StoreProduct)
            .where(StoreProduct.org_id == org_id)
            .order_by(StoreProduct.created_at, StoreProduct.id)
        )
        return tuple(_setting(row) for row in rows)


def _apply_manual(row: StoreProduct, patch: ProductPatch) -> None:
    if "name" in patch.provided:
        if patch.name is None:
            raise AppError("store_product_name_required", HTTPStatus.UNPROCESSABLE_ENTITY)
        row.name = patch.name.strip()
    if "supplier_name" in patch.provided:
        row.supplier_name = (patch.supplier_name or "").strip()
    if "category" in patch.provided:
        row.category = (patch.category or "").strip()[:120]
    if "memory" in patch.provided:
        row.memory = (patch.memory or "").strip()[:40]
    if "color" in patch.provided:
        row.color = (patch.color or "").strip()[:80]
    if "country" in patch.provided:
        row.country = (patch.country or "").strip()[:80]
    if "purchase_price" in patch.provided:
        row.purchase_price = patch.purchase_price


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


def _apply_bulk(row: StoreProduct, edit: BulkEdit, context: _BulkContext) -> None:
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


def _check_sku(
    sku: str,
    settings: tuple[Setting, ...],
    purchases: tuple[PurchaseLine, ...],
    *,
    exclude_id: UUID | None = None,
) -> None:
    try:
        check_manual_sku(
            sku,
            settings,
            {(line.sku or "").strip().casefold() for line in purchases if line.sku},
            exclude_id=exclude_id,
        )
    except SkuTakenError as error:
        raise AppError("store_product_sku_taken", HTTPStatus.CONFLICT) from error


def _setting(row: StoreProduct) -> Setting:
    return Setting(
        id=row.id,
        product_id=row.product_id,
        sku=row.sku,
        name=row.name,
        supplier_name=row.supplier_name,
        category=row.category,
        memory=row.memory,
        color=row.color,
        country=row.country,
        purchase_price=row.purchase_price,
        retail_price=row.retail_price,
        stock_adjustment=row.stock_adjustment,
        manual=row.manual,
        updated_at=row.updated_at,
    )


def _facts(row: StoreProduct) -> ProductFacts:
    return ProductFacts(
        id=row.id,
        product_id=row.product_id,
        sku=row.sku or "",
        name=row.name or "",
        supplier_name=row.supplier_name or "",
        category=row.category or "",
        memory=row.memory or "",
        color=row.color or "",
        country=row.country or "",
        purchase_price=row.purchase_price,
        retail_price=row.retail_price,
        stock_adjustment=row.stock_adjustment,
        updated_at=row.updated_at,
    )
