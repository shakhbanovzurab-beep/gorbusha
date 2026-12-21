"""Request and response bodies of the store assortment routes, and their mapping (G11.1)."""

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.application.bulk_products import BulkEdit, BulkTarget
from gorbusha.features.inventory.application.product_rows import ProductFacts
from gorbusha.features.inventory.domain.products import AssortmentItem, ManualDraft, ProductPatch


class StoreProductOut(BaseModel):
    """One row of the store's assortment."""

    id: UUID | None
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
    purchased: int
    sold: int
    stock_adjustment: int
    stock: int
    source: str
    updated_at: datetime | None


class StoreProductTotals(BaseModel):
    """The filtered assortment's size and value."""

    count: int
    units: int
    purchase_value: Decimal
    retail_value: Decimal


class StoreProductList(BaseModel):
    """One page of the assortment."""

    items: list[StoreProductOut]
    next_cursor: str | None
    totals: StoreProductTotals
    total_count: int


class ManualIn(BaseModel):
    """A new off-platform item."""

    model_config = ConfigDict(extra="forbid")

    sku: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=300)
    supplier_name: str = Field(default="", max_length=120)
    category: str = Field(default="", max_length=120)
    memory: str = Field(default="", max_length=40)
    color: str = Field(default="", max_length=80)
    country: str = Field(default="", max_length=80)
    purchase_price: Decimal | None = Field(default=None, ge=0)
    retail_price: Decimal | None = Field(default=None, ge=0)
    stock: int = Field(default=0, ge=0, le=999999)

    def draft(self) -> ManualDraft:
        return ManualDraft(
            sku=required_text(self.sku, "sku"),
            name=required_text(self.name, "name"),
            supplier_name=self.supplier_name.strip(),
            category=self.category.strip(),
            memory=self.memory.strip(),
            color=self.color.strip(),
            country=self.country.strip(),
            purchase_price=self.purchase_price,
            retail_price=self.retail_price,
            stock=self.stock,
        )


class StoreImportIn(BaseModel):
    """The uploaded price list; `replace` removes manual goods the new list does not name."""

    model_config = ConfigDict(extra="forbid")

    upload_id: UUID
    replace: bool = False


class StoreImportProblemOut(BaseModel):
    """A row the import skipped and the reason it can act on."""

    sheet: str
    row: int
    code: str


class BulkTargetIn(BaseModel):
    """A selected product: its settings row or a bought product without one."""

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    product_id: UUID | None = None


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


class StoreImportOut(BaseModel):
    """A price-list import: how far it got, then what it changed and skipped.

    `status` is `processing` while the file is read, then `done` or `failed`; a failed
    import names its reason in `error`.
    """

    id: UUID
    status: Literal["processing", "done", "failed"]
    created: int
    updated: int
    removed: int
    skipped: int
    problems: list[StoreImportProblemOut]
    error: str | None = None


class ProductsQueryIn(BaseModel):
    """The store assortment's search, stock, category and cursor."""

    q: Annotated[str, Field(max_length=200)] = ""
    stock: Annotated[str, Field()] = "all"
    category: Annotated[str, Field(max_length=120)] = ""
    limit: Annotated[int, Field(ge=1, le=200)] = 100
    cursor: Annotated[str | None, Field()] = None


class PurchaseSettingsIn(BaseModel):
    """The store's retail price and stock correction for a bought product."""

    model_config = ConfigDict(extra="forbid")

    retail_price: Decimal | None = Field(default=None, ge=0)
    stock_adjustment: int = Field(default=0, ge=-999999, le=999999)
    category: str | None = Field(default=None, max_length=120)


class ProductPatchIn(BaseModel):
    """The fields a manual item or a bought product's settings may change."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=300)
    sku: str | None = Field(default=None, min_length=1, max_length=120)
    supplier_name: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=120)
    memory: str | None = Field(default=None, max_length=40)
    color: str | None = Field(default=None, max_length=80)
    country: str | None = Field(default=None, max_length=80)
    purchase_price: Decimal | None = Field(default=None, ge=0)
    retail_price: Decimal | None = Field(default=None, ge=0)
    stock_adjustment: int | None = Field(default=None, ge=-999999, le=999999)

    def patch(self) -> ProductPatch:
        return ProductPatch(
            provided=frozenset(self.model_fields_set),
            name=self.name,
            sku=self.sku,
            supplier_name=self.supplier_name,
            category=self.category,
            memory=self.memory,
            color=self.color,
            country=self.country,
            purchase_price=self.purchase_price,
            retail_price=self.retail_price,
            stock_adjustment=self.stock_adjustment,
        )


def item_out(item: AssortmentItem) -> StoreProductOut:
    """One read-model row as the API returns it."""
    return StoreProductOut(
        id=item.id,
        product_id=item.product_id,
        sku=item.sku,
        name=item.name,
        supplier_name=item.supplier_name,
        category=item.category,
        memory=item.memory,
        color=item.color,
        country=item.country,
        purchase_price=item.purchase_price,
        retail_price=item.retail_price,
        purchased=item.purchased,
        sold=item.sold,
        stock_adjustment=item.stock_adjustment,
        stock=item.stock,
        source=item.source,
        updated_at=item.updated_at,
    )


def facts_out(facts: ProductFacts) -> StoreProductOut:
    """A manual item just created."""
    return StoreProductOut(
        id=facts.id,
        product_id=facts.product_id,
        sku=facts.sku,
        name=facts.name,
        supplier_name=facts.supplier_name,
        category=facts.category,
        memory=facts.memory,
        color=facts.color,
        country=facts.country,
        purchase_price=facts.purchase_price,
        retail_price=facts.retail_price,
        purchased=0,
        sold=0,
        stock_adjustment=facts.stock_adjustment,
        stock=facts.stock_adjustment,
        source="manual",
        updated_at=facts.updated_at,
    )


def bulk_targets(values: list[BulkTargetIn]) -> tuple[BulkTarget, ...]:
    """The selected products; each names its settings row or its bought product."""
    targets: list[BulkTarget] = []
    for value in values:
        if value.id is None and value.product_id is None:
            raise AppError("store_product_target_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        targets.append(BulkTarget(value.id, value.product_id))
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


def required_text(value: str, field: str) -> str:
    """The trimmed value; an empty one is refused as `store_product_<field>_required`."""
    text = value.strip()
    if not text:
        raise AppError(f"store_product_{field}_required", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text
