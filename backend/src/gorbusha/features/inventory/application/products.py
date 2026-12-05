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
    ProductPatch,
    Purchase,
    Setting,
    SkuTakenError,
    Sold,
    build_assortment,
    check_manual_sku,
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
        return AssortmentPage(page, next_cursor, totals_of(visible))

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
                purchase_price=draft.purchase_price,
                retail_price=draft.retail_price,
                stock_adjustment=draft.stock,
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
                await self._update_manual(session, org_id, row, patch)
            if "retail_price" in patch.provided:
                row.retail_price = patch.retail_price
            if "stock_adjustment" in patch.provided and patch.stock_adjustment is not None:
                row.stock_adjustment = patch.stock_adjustment
            row.updated_at = now
            await session.flush()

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
        if "name" in patch.provided:
            if patch.name is None:
                raise AppError("store_product_name_required", HTTPStatus.UNPROCESSABLE_ENTITY)
            row.name = patch.name.strip()
        if "supplier_name" in patch.provided:
            row.supplier_name = (patch.supplier_name or "").strip()
        if "category" in patch.provided:
            row.category = (patch.category or "").strip()[:120]
        if "purchase_price" in patch.provided:
            row.purchase_price = patch.purchase_price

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
        purchase_price=row.purchase_price,
        retail_price=row.retail_price,
        stock_adjustment=row.stock_adjustment,
        updated_at=row.updated_at,
    )
