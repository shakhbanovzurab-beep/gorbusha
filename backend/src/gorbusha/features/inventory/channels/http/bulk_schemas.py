"""Bulk edits of the store's assortment as the API speaks of them."""

from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.application.bulk_products import BulkEdit, BulkTarget
from gorbusha.features.inventory.channels.http.supply_schemas import SupplySku


class BulkTargetIn(BaseModel):
    """A selected product: its settings row, a bought product without one, or a supplier's good."""

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    product_id: UUID | None = None
    supply_sku: SupplySku | None = None


class BulkEditIn(BaseModel):
    """The fields one bulk edit applies to the selected products."""

    model_config = ConfigDict(extra="forbid")

    targets: list[BulkTargetIn] = Field(min_length=1, max_length=500)
    retail_price: Decimal | None = Field(default=None, ge=0)
    markup_percent: Decimal | None = Field(default=None, ge=0, le=10000)
    stock: int | None = Field(default=None, ge=0, le=999999)
    stock_delta: int | None = Field(default=None, ge=-999999, le=999999)
    category: str | None = Field(default=None, max_length=120)


class BulkDeleteIn(BaseModel):
    """The selected products whose settings are removed."""

    model_config = ConfigDict(extra="forbid")

    targets: list[BulkTargetIn] = Field(min_length=1, max_length=500)


class BulkResultOut(BaseModel):
    """How many selected products the bulk action changed."""

    updated: int = 0
    deleted: int = 0


def bulk_targets(values: list[BulkTargetIn]) -> tuple[BulkTarget, ...]:
    """The selected products; each names its settings row or its bought product."""
    targets: list[BulkTarget] = []
    for value in values:
        if value.id is None and value.product_id is None and value.supply_sku is None:
            raise AppError("store_product_target_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        targets.append(BulkTarget(value.id, value.product_id, value.supply_sku))
    return tuple(targets)


def bulk_edit_of(body: BulkEditIn) -> BulkEdit:
    """The bulk edit the body asks for; an empty or contradictory body is refused (422)."""
    provided = body.model_fields_set
    if not provided & {
        "retail_price",
        "markup_percent",
        "stock",
        "stock_delta",
        "category",
    }:
        raise AppError("store_bulk_empty", HTTPStatus.UNPROCESSABLE_ENTITY)
    if "retail_price" in provided and "markup_percent" in provided:
        raise AppError("store_bulk_price_conflict", HTTPStatus.UNPROCESSABLE_ENTITY)
    if "stock" in provided and "stock_delta" in provided:
        raise AppError("store_bulk_stock_conflict", HTTPStatus.UNPROCESSABLE_ENTITY)
    return BulkEdit(
        stock=body.stock,
        stock_delta=body.stock_delta,
        category=body.category,
        retail_price_set="retail_price" in provided,
        retail_price=body.retail_price,
        markup_percent=body.markup_percent,
    )
