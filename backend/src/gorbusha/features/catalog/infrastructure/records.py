"""Catalogue tables of each account (G1.1, architecture §7.2).

The bridge column is `org_id` until G0.2b renames it to `account_id`. The API already
exposes an account. Vendors, price lists and imports keep the supplier's private side.
Products and offers merge the lists. Markup turns the best purchase into a sale price. The
market listing is the only row a store reads. Every table carries company isolation.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

KINDS = "'price', 'preorder', 'stock'"
STATUSES = "'processing', 'ready', 'failed'"
PLACE_KINDS = "'country', 'category'"
MARKUP_SCOPES = "'all', 'category', 'vendor', 'product'"
MARKUP_KINDS = "'percent', 'fixed'"
EXPORT_STATES = "'queued', 'running', 'ready', 'failed'"
EXPORT_FORMATS = "'csv', 'xlsx', 'md'"
EXPORT_SCOPES = "'all', 'filtered', 'selected'"


def org_id() -> Mapped[UUID]:
    """The account of a row. G0.2b renames the column, not the API."""
    return mapped_column(Uuid)


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    """A timestamp with a time zone, optionally defaulting to now."""
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class Vendor(ModelBase):
    """An upstream vendor whose price list a supplier imports."""

    __tablename__ = "vendors"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("length(normalized_name) BETWEEN 1 AND 120", name="normalized_length"),
        UniqueConstraint("org_id", "normalized_name", name="uq_vendors_org_normalized"),
        Index("ix_vendors_org", "org_id"),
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
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    brand: Mapped[str] = mapped_column(Text)
    storage: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, server_default="accessories")
    # Прайс, чьё предложение показывается магазинам; NULL — самое дешёвое.
    preferred_price_list_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("price_lists.id", ondelete="SET NULL"), nullable=True
    )
    # Место оффера внутри прайса: country:KZ, category:📱 или none.
    preferred_place: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Выбранный прайс по странам: {"JP": "uuid", "AE": null}; null — самое дешёвое.
    country_preferences: Mapped[dict[str, str | None]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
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
    # The offer's own sale price with the account's markup; recomputed beside the listing.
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


class MarkupRule(ModelBase):
    """A rule that turns the best purchase price into a sale price."""

    __tablename__ = "markup_rules"
    __table_args__ = (
        CheckConstraint(f"scope IN ({MARKUP_SCOPES})", name="scope_known"),
        CheckConstraint(f"kind IN ({MARKUP_KINDS})", name="kind_known"),
        CheckConstraint("value >= 0", name="value_not_negative"),
        CheckConstraint("priority >= 0", name="priority_not_negative"),
        Index("ix_markup_rules_org_scope_target", "org_id", "scope", "target"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    scope: Mapped[str] = mapped_column(Text)
    target: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    priority: Mapped[int] = mapped_column(Integer, server_default="0")


class MarkupOverride(ModelBase):
    """A product's own markup. It beats every rule."""

    __tablename__ = "markup_overrides"
    __table_args__ = (
        CheckConstraint(f"kind IN ({MARKUP_KINDS})", name="kind_known"),
        CheckConstraint("value >= 0", name="value_not_negative"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("catalog_products.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    updated_at: Mapped[datetime] = moment(default_now=True)


class MarketListing(ModelBase):
    """The row a store reads: the best purchase, the sale price and the stock."""

    __tablename__ = "market_listings"
    __table_args__ = (
        CheckConstraint("purchase_price >= 0", name="purchase_not_negative"),
        CheckConstraint("sale_price >= 0", name="sale_not_negative"),
        CheckConstraint("stock IS NULL OR stock >= 0", name="stock_not_negative"),
        CheckConstraint("reserved_stock >= 0", name="reserved_not_negative"),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        UniqueConstraint("org_id", "product_id", name="uq_market_listings_org_product"),
        Index("ix_market_listings_category_sale", "category", "sale_price"),
        Index("ix_market_listings_sale", "sale_price"),
        Index(
            "ix_market_listings_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "ix_market_listings_brand_trgm",
            "brand",
            postgresql_using="gin",
            postgresql_ops={"brand": "gin_trgm_ops"},
        ),
        Index("ix_market_listings_org", "org_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("catalog_products.id", ondelete="CASCADE")
    )
    best_offer_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    brand: Mapped[str] = mapped_column(Text)
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    sale_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    stock: Mapped[int | None] = mapped_column(Integer)
    reserved_stock: Mapped[int] = mapped_column(Integer, server_default="0")
    sku: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    updated_at: Mapped[datetime] = moment(default_now=True)


class CatalogView(ModelBase):
    """A saved catalogue filter and order, personal to one member."""

    __tablename__ = "catalog_views"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        UniqueConstraint("org_id", "user_id", "name", name="uq_catalog_views_org_user_name"),
        Index("ix_catalog_views_org_user", "org_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    user_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    sort: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    system: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class CatalogExport(ModelBase):
    """A server-built catalogue file: its request, its object and its state."""

    __tablename__ = "catalog_exports"
    __table_args__ = (
        CheckConstraint(f"state IN ({EXPORT_STATES})", name="state_known"),
        CheckConstraint(f"format IN ({EXPORT_FORMATS})", name="format_known"),
        CheckConstraint(f"scope IN ({EXPORT_SCOPES})", name="scope_known"),
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="size_not_negative"),
        Index("ix_catalog_exports_org_user", "org_id", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    user_id: Mapped[UUID] = mapped_column(Uuid)
    state: Mapped[str] = mapped_column(Text, server_default="queued")
    format: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text, server_default="all")
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    keys: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    fields: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    object_key: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)
    finished_at: Mapped[datetime | None] = moment(nullable=True)
    expires_at: Mapped[datetime | None] = moment(nullable=True)


class CatalogAutomation(ModelBase):
    """An account's manual recalculation settings and notifications."""

    __tablename__ = "catalog_automation"
    __table_args__ = (
        CheckConstraint("threshold BETWEEN 0 AND 100", name="threshold_range"),
        CheckConstraint("length(schedule) <= 32", name="schedule_length"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    auto_update: Mapped[bool] = mapped_column(Boolean, server_default=false())
    schedule: Mapped[str] = mapped_column(Text, server_default="off")
    recalc: Mapped[bool] = mapped_column(Boolean, server_default=true())
    new_items: Mapped[bool] = mapped_column(Boolean, server_default=true())
    notify: Mapped[bool] = mapped_column(Boolean, server_default=false())
    threshold: Mapped[int] = mapped_column(Integer, server_default="0")
    notify_new_vendors: Mapped[bool] = mapped_column(Boolean, server_default=false())
    updated_at: Mapped[datetime] = moment(default_now=True)


class CatalogRun(ModelBase):
    """One manual recalculation and how it ended."""

    __tablename__ = "catalog_runs"
    __table_args__ = (
        CheckConstraint("length(action) BETWEEN 1 AND 32", name="action_length"),
        CheckConstraint("detail IS NULL OR length(detail) <= 500", name="detail_length"),
        Index("ix_catalog_runs_org_at", "org_id", "at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    at: Mapped[datetime] = moment(default_now=True)
    action: Mapped[str] = mapped_column(Text, server_default="recalculate")
    ok: Mapped[bool] = mapped_column(Boolean, server_default=true())
    detail: Mapped[str | None] = mapped_column(Text)


CATALOG_MODELS = (
    Vendor,
    PriceList,
    PriceListImport,
    CatalogProduct,
    CatalogAlias,
    ProductOffer,
    MarkupRule,
    MarkupOverride,
    MarketListing,
    CatalogView,
    CatalogExport,
    CatalogAutomation,
    CatalogRun,
)
