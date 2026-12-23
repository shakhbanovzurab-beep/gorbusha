"""Mapping a store's product rows to settings, API facts and manual edits."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.domain.products import (
    ProductPatch,
    Setting,
    SkuTakenError,
    check_manual_sku,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import PurchaseLine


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


def apply_manual(row: StoreProduct, patch: ProductPatch) -> None:
    """Copy the provided manual fields of the patch onto the row."""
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
    if "retail_price" in patch.provided:
        row.retail_price = patch.retail_price


def check_sku(
    sku: str,
    settings: tuple[Setting, ...],
    purchases: tuple[PurchaseLine, ...],
    *,
    exclude_id: UUID | None = None,
) -> None:
    """Refuse a SKU another product of the store already uses (409)."""
    try:
        check_manual_sku(
            sku,
            settings,
            {(line.sku or "").strip().casefold() for line in purchases if line.sku},
            exclude_id=exclude_id,
        )
    except SkuTakenError as error:
        raise AppError("store_product_sku_taken", HTTPStatus.CONFLICT) from error


def setting_of(row: StoreProduct) -> Setting:
    """The domain view of a product row."""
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
        hidden_at=row.hidden_at,
    )


def settings_row(org_id: UUID, product_id: UUID, now: datetime) -> StoreProduct:
    """An empty settings row for a bought product."""
    return StoreProduct(
        id=new_id(), org_id=org_id, product_id=product_id, sku=None, name=None,
        supplier_name=None, category="", memory="", color="", country="", purchase_price=None,
        retail_price=None, stock_adjustment=0, manual=False, created_at=now, updated_at=now,
    )  # fmt: skip


def mark_hidden(row: StoreProduct, now: datetime) -> None:
    """Hide a bought product from the assortment and clear its store settings."""
    row.hidden_at = now
    row.retail_price = None
    row.purchase_price = None
    row.stock_adjustment = 0
    row.category = ""
    row.memory = ""
    row.color = ""
    row.country = ""
    row.updated_at = now


def hidden_purchase_row(org_id: UUID, product_id: UUID, now: datetime) -> StoreProduct:
    """A hidden marker for a bought product that had no settings row yet."""
    row = settings_row(org_id, product_id, now)
    row.hidden_at = now
    return row


def facts_of(row: StoreProduct) -> ProductFacts:
    """The API view of a product row."""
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
