"""The store's choices about the suppliers' goods in its showcase (ADR 0125)."""

from datetime import datetime
from decimal import Decimal
from typing import Final
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Integer,
    Numeric,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

KEY_SHAPE: Final = "sku ~ '^GB-[0-9A-F]{12}$'"


class StoreSupplySettings(ModelBase):
    """Whether the suppliers' goods stand in the showcase, whose and under which categories."""

    __tablename__ = "store_supply_settings"
    __table_args__ = (
        CheckConstraint("scope IN ('all', 'selected')", name="scope_known"),
        CheckConstraint("jsonb_typeof(suppliers_off) = 'array'", name="suppliers_array"),
        CheckConstraint("jsonb_typeof(categories) = 'object'", name="categories_object"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    scope: Mapped[str] = mapped_column(Text, server_default="all")
    suppliers_off: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Код категории рынка → категория магазина; пустая строка — без категории.
    categories: Mapped[dict[str, str]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StoreSupplyGood(ModelBase):
    """What the store decided about one product, whoever supplies it."""

    __tablename__ = "store_supply_goods"
    __table_args__ = (
        CheckConstraint(KEY_SHAPE, name="sku_shape"),
        CheckConstraint(
            "markup_kind IS NULL OR markup_kind IN ('percent', 'fixed')", name="markup_known"
        ),
        CheckConstraint("(markup_kind IS NULL) = (markup_value IS NULL)", name="markup_whole"),
        CheckConstraint("markup_value IS NULL OR markup_value >= 0", name="markup_not_negative"),
        CheckConstraint("retail_price IS NULL OR retail_price >= 0", name="retail_not_negative"),
        CheckConstraint("retail_price IS NULL OR markup_kind IS NULL", name="one_price_rule"),
        CheckConstraint("category IS NULL OR length(category) <= 120", name="category_length"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sku: Mapped[str] = mapped_column(Text, primary_key=True)
    # None — как решает охват трансляции.
    included: Mapped[bool | None] = mapped_column(Boolean)
    supplier_id: Mapped[UUID | None] = mapped_column(Uuid)
    markup_kind: Mapped[str | None] = mapped_column(Text)
    markup_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    retail_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    category: Mapped[str | None] = mapped_column(Text)
    # Поправка к учёту продаж под артикулом трансляции: проданное, что уже закрыто.
    settled: Mapped[int] = mapped_column(Integer, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StoreSupplyLink(ModelBase):
    """Which product a supplier's catalogue item was when the store ordered it."""

    __tablename__ = "store_supply_links"
    __table_args__ = (CheckConstraint(KEY_SHAPE, name="sku_shape"),)

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    product_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sku: Mapped[str] = mapped_column(Text)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


SUPPLY_MODELS = (StoreSupplySettings, StoreSupplyGood, StoreSupplyLink)
