"""A supplier's markup and the market listing it produces (G1.1)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, trigram_index
from gorbusha.features.catalog.infrastructure.columns import moment, org_id

MARKUP_SCOPES = "'all', 'category', 'vendor', 'product'"
MARKUP_KINDS = "'percent', 'fixed'"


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
        CheckConstraint(
            "jsonb_typeof(reserved_countries) = 'object'", name="reserved_countries_object"
        ),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        UniqueConstraint("org_id", "product_id", name="uq_market_listings_org_product"),
        Index("ix_market_listings_category_sale", "category", "sale_price"),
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
        Index("ix_market_listings_product", "product_id"),
        trigram_index("ix_market_listings_sku_trgm", "sku"),
        Index("ix_market_listings_sale_id", "sale_price", "id"),
        Index("ix_market_listings_stock_id", "stock", "id"),
        Index("ix_market_listings_updated_id", "updated_at", "id"),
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
    # Часть резерва по странам, которые назвали заказы; остаток резерва держит лучшую страну.
    reserved_countries: Mapped[dict[str, int]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    sku: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    updated_at: Mapped[datetime] = moment(default_now=True)
