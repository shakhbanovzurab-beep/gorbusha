"""Company-isolated catalogue tables of each account (G1.1); `org_id` is the G0.2b bridge."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, trigram_index
from gorbusha.features.catalog.infrastructure.columns import moment, org_id

KINDS = "'price', 'preorder', 'stock'"
STATUSES = "'processing', 'ready', 'failed'"
PLACE_KINDS = "'country', 'category'"


class Vendor(ModelBase):
    """An upstream vendor whose price list a supplier imports."""

    __tablename__ = "vendors"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("length(normalized_name) BETWEEN 1 AND 120", name="normalized_length"),
        UniqueConstraint("org_id", "normalized_name", name="uq_vendors_org_normalized"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    name: Mapped[str] = mapped_column(Text)
    normalized_name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)


class PriceList(ModelBase):
    """One uploaded file of a vendor and how far its import has got."""

    __tablename__ = "price_lists"
    __table_args__ = (
        CheckConstraint(f"kind IN ({KINDS})", name="kind_known"),
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("file_size >= 0", name="file_size_not_negative"),
        CheckConstraint("items_count >= 0", name="items_count_not_negative"),
        CheckConstraint("length(file_name) BETWEEN 1 AND 500", name="file_name_length"),
        CheckConstraint("length(file_key) BETWEEN 1 AND 1024", name="file_key_length"),
        CheckConstraint("length(comment) <= 2000", name="comment_length"),
        Index("ix_price_lists_org_vendor", "org_id", "vendor_id"),
        Index("ix_price_lists_org_status", "org_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    vendor_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("vendors.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(Text, server_default="price")
    file_name: Mapped[str] = mapped_column(Text)
    file_key: Mapped[str] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(BigInteger, server_default="0")
    comment: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(Text, server_default="processing")
    items_count: Mapped[int] = mapped_column(Integer, server_default="0")
    error_code: Mapped[str | None] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = moment(default_now=True)
    processed_at: Mapped[datetime | None] = moment(nullable=True)


class PriceListImport(ModelBase):
    """One parse run of a price list, with its counters and row errors."""

    __tablename__ = "price_list_imports"
    __table_args__ = (
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        Index("ix_price_list_imports_list", "org_id", "price_list_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    price_list_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("price_lists.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(Text, server_default="processing")
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    started_at: Mapped[datetime] = moment(default_now=True)
    finished_at: Mapped[datetime | None] = moment(nullable=True)


class CatalogProduct(ModelBase):
    """One canonical product of an account: brand and normalized name."""

    __tablename__ = "catalog_products"
    __table_args__ = (
        CheckConstraint("length(key) BETWEEN 1 AND 400", name="key_length"),
        CheckConstraint("length(name) BETWEEN 1 AND 300", name="name_length"),
        CheckConstraint("length(brand) <= 120", name="brand_length"),
        CheckConstraint("storage IS NULL OR length(storage) <= 32", name="storage_length"),
        CheckConstraint("color IS NULL OR length(color) <= 60", name="color_length"),
        UniqueConstraint("org_id", "key", name="uq_catalog_products_org_key"),
        Index("ix_catalog_products_org_category", "org_id", "category"),
        Index("ix_catalog_products_key", "key"),
        Index("ix_catalog_products_supplier_group_id", "supplier_group_id"),
        Index("ix_catalog_products_name_id", "name", "id"),
        trigram_index("ix_catalog_products_name_trgm", "name"),
        trigram_index("ix_catalog_products_brand_trgm", "brand"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    brand: Mapped[str] = mapped_column(Text)
    storage: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, server_default="accessories")
    preferred_price_list_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("price_lists.id", ondelete="SET NULL"), nullable=True
    )
    preferred_place: Mapped[str | None] = mapped_column(Text, nullable=True)
    country_preferences: Mapped[dict[str, str | None]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    # Группа товара у самого поставщика: подсказка, а не категория (ADR 0128).
    supplier_group_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("catalog_supplier_groups.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ProductOffer(ModelBase):
    """One vendor's price for a canonical product from one price list."""

    __tablename__ = "product_offers"
    __table_args__ = (
        CheckConstraint("price >= 0", name="price_not_negative"),
        CheckConstraint("stock IS NULL OR stock >= 0", name="stock_not_negative"),
        CheckConstraint(
            f"place_kind IS NULL OR place_kind IN ({PLACE_KINDS})", name="place_kind_known"
        ),
        CheckConstraint(
            "(place_kind = 'country') = (place_code IS NOT NULL)", name="country_has_code"
        ),
        CheckConstraint(
            "(place_kind = 'category') = (place_emoji IS NOT NULL)", name="category_has_emoji"
        ),
        CheckConstraint(
            "place_kind IS NOT NULL OR (place_code IS NULL AND place_emoji IS NULL)",
            name="place_without_kind_empty",
        ),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        CheckConstraint(
            "source_sheet IS NULL OR length(source_sheet) <= 120", name="source_sheet_length"
        ),
        CheckConstraint("source_row IS NULL OR source_row > 0", name="source_row_positive"),
        CheckConstraint("raw_line IS NULL OR length(raw_line) <= 2000", name="raw_line_length"),
        Index("ix_product_offers_org_product_price", "org_id", "product_id", "price"),
        Index("ix_product_offers_org_sku", "org_id", "sku"),
        Index("ix_product_offers_org_list", "org_id", "price_list_id"),
        Index("ix_product_offers_org_price_date", "org_id", "price_date"),
        trigram_index("ix_product_offers_sku_trgm", "sku"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("catalog_products.id", ondelete="CASCADE")
    )
    price_list_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("price_lists.id", ondelete="CASCADE")
    )
    vendor_id: Mapped[UUID] = mapped_column(Uuid)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    sale_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    price_date: Mapped[date | None] = mapped_column(Date)
    in_stock: Mapped[bool | None] = mapped_column(Boolean)
    source_sheet: Mapped[str | None] = mapped_column(Text)
    source_row: Mapped[int | None] = mapped_column(Integer)
    raw_line: Mapped[str | None] = mapped_column(Text)
    source_name: Mapped[str | None] = mapped_column(Text)
    match_method: Mapped[str | None] = mapped_column(Text)
    match_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    place_kind: Mapped[str | None] = mapped_column(Text)
    place_code: Mapped[str | None] = mapped_column(Text)
    place_emoji: Mapped[str | None] = mapped_column(Text)
    stock: Mapped[int | None] = mapped_column(Integer)
    sku: Mapped[str | None] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = moment(default_now=True)


class CatalogAlias(ModelBase):
    """A vendor's spelling of a product that the matcher resolved to one catalogue row."""

    __tablename__ = "catalog_product_aliases"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 300", name="name_length"),
        CheckConstraint("length(normalized) BETWEEN 1 AND 400", name="normalized_length"),
        CheckConstraint("length(method) <= 20", name="method_length"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        UniqueConstraint("org_id", "normalized", name="uq_catalog_aliases_org_normalized"),
        Index("ix_catalog_aliases_org_product", "org_id", "product_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("catalog_products.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(Text)
    normalized: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    created_at: Mapped[datetime] = moment(default_now=True)
