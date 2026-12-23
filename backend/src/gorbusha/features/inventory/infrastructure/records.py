"""The store's own products: manual items and settings for bought goods (G11.1)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase
from gorbusha.features.inventory.infrastructure.supply_records import SUPPLY_MODELS


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class StoreProduct(ModelBase):
    """A manual item or the store's settings for a bought product."""

    __tablename__ = "store_products"
    __table_args__ = (
        CheckConstraint("sku IS NULL OR length(sku) BETWEEN 1 AND 120", name="sku_length"),
        CheckConstraint("name IS NULL OR length(name) BETWEEN 1 AND 300", name="name_length"),
        CheckConstraint(
            "supplier_name IS NULL OR length(supplier_name) <= 120", name="supplier_length"
        ),
        CheckConstraint(
            "purchase_price IS NULL OR purchase_price >= 0", name="purchase_not_negative"
        ),
        CheckConstraint("retail_price IS NULL OR retail_price >= 0", name="retail_not_negative"),
        CheckConstraint(
            "stock_adjustment BETWEEN -999999 AND 999999", name="stock_adjustment_range"
        ),
        CheckConstraint("manual = (product_id IS NULL)", name="manual_has_no_product"),
        CheckConstraint(
            "NOT manual OR (sku IS NOT NULL AND name IS NOT NULL)", name="manual_fields"
        ),
        CheckConstraint("length(memory) <= 40", name="memory_length"),
        CheckConstraint("length(color) <= 80", name="color_length"),
        CheckConstraint("length(country) <= 80", name="country_length"),
        UniqueConstraint("org_id", "product_id", name="uq_store_products_org_product"),
        UniqueConstraint("org_id", "sku", name="uq_store_products_org_sku"),
        Index("ix_store_products_org_name", "org_id", "name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid)
    product_id: Mapped[UUID | None] = mapped_column(Uuid)
    sku: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, server_default="")
    memory: Mapped[str] = mapped_column(Text, server_default="")
    color: Mapped[str] = mapped_column(Text, server_default="")
    country: Mapped[str] = mapped_column(Text, server_default="")
    supplier_name: Mapped[str | None] = mapped_column(Text)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    retail_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    stock_adjustment: Mapped[int] = mapped_column(Integer, server_default="0")
    manual: Mapped[bool] = mapped_column(Boolean, server_default="false")
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class StoreMarkup(ModelBase):
    """The store's global markup over the purchase price; a retail price on a product beats it."""

    __tablename__ = "store_markups"
    __table_args__ = (
        CheckConstraint("kind IN ('percent', 'fixed')", name="kind_known"),
        CheckConstraint("value >= 0", name="value_not_negative"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, server_default="percent")
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    updated_at: Mapped[datetime] = moment(default_now=True)


class StoreProductCategory(ModelBase):
    """A category the store keeps even before any product is filed into it; it may nest."""

    __tablename__ = "store_product_categories"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="no_self_parent"),
        UniqueConstraint("org_id", "name", name="uq_store_product_categories_org_name"),
        Index("ix_store_product_categories_org_parent", "org_id", "parent_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("store_product_categories.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class StorePriceList(ModelBase):
    """One uploaded store price list and how far its import has got."""

    __tablename__ = "store_price_lists"
    __table_args__ = (
        CheckConstraint("status IN ('processing', 'ready', 'failed')", name="status_known"),
        CheckConstraint("file_size >= 0", name="file_size_not_negative"),
        CheckConstraint("items_count >= 0", name="items_count_not_negative"),
        CheckConstraint("length(file_name) BETWEEN 1 AND 500", name="file_name_length"),
        CheckConstraint("length(file_key) BETWEEN 1 AND 1024", name="file_key_length"),
        CheckConstraint(
            "error_code IS NULL OR length(error_code) <= 120", name="error_code_length"
        ),
        Index("ix_store_price_lists_org_uploaded", "org_id", "uploaded_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid)
    file_name: Mapped[str] = mapped_column(Text)
    file_key: Mapped[str] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(BigInteger, server_default="0")
    status: Mapped[str] = mapped_column(Text, server_default="processing")
    items_count: Mapped[int] = mapped_column(Integer, server_default="0")
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime] = moment(default_now=True)
    processed_at: Mapped[datetime | None] = moment(nullable=True)


class StorePriceListProduct(ModelBase):
    """A manual product the store's price list brought or updated."""

    __tablename__ = "store_price_list_products"
    __table_args__ = (
        Index("ix_store_price_list_products_org_product", "org_id", "product_id"),
        Index("ix_store_price_list_products_org_list", "org_id", "price_list_id"),
        # Каскад от удалённого товара ищет строки только по нему (ADR 0126).
        Index("ix_store_price_list_products_product", "product_id"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid)
    price_list_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("store_price_lists.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("store_products.id", ondelete="CASCADE"), primary_key=True
    )


STORE_PRODUCT_MODELS = (
    StoreProduct,
    StoreMarkup,
    StoreProductCategory,
    StorePriceList,
    StorePriceListProduct,
    *SUPPLY_MODELS,
)
