"""Request and response bodies of the store assortment routes, and their mapping (G11.1)."""

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.application.product_rows import ProductFacts
from gorbusha.features.inventory.channels.http.supply_schemas import (
    ProductSupplyOut,
    product_supply_out,
)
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
    supply: ProductSupplyOut | None = None
    similar_countries: list[str] = Field(default_factory=list)


class StoreProductTotals(BaseModel):
    """The filtered assortment's size and value."""

    count: int
    units: int
    supply_units: int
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
    origin: Literal["all", "own", "supply"] = "all"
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
        supply=product_supply_out(item.supply),
        similar_countries=list(item.similar_countries),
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


def required_text(value: str, field: str) -> str:
    """The trimmed value; an empty one is refused as `store_product_<field>_required`."""
    text = value.strip()
    if not text:
        raise AppError(f"store_product_{field}_required", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text
