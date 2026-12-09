"""Derived dashboard rows (G6.1, architecture §7.6).

Every row is rebuilt from orders, the catalogue and sales; nothing here is a source. The
account's rows carry company isolation, so a supplier or a store reads only its own day.
The ecosystem row holds no account id and lives in the platform's home: the operator reads
it without crossing a tenant.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, table_info
from gorbusha.core.kernel.homes import Home

STATUSES = "'sent', 'processing', 'packed', 'shipped', 'delivered', 'cancelled'"
EMPTY_OBJECT = text("'{}'::jsonb")
EMPTY_LIST = text("'[]'::jsonb")


def _money() -> Mapped[Decimal]:
    """A money column of the projection."""
    return mapped_column(Numeric(16, 2), server_default="0")


def _counter() -> Mapped[int]:
    """A counter column of the projection."""
    return mapped_column(Integer, server_default="0")


class AccountDaily(ModelBase):
    """One account's derived numbers for one business day."""

    __tablename__ = "analytics_account_daily"
    __table_args__ = (
        CheckConstraint("orders >= 0 AND draft_orders >= 0", name="counts_not_negative"),
        CheckConstraint("catalog_products >= 0 AND out_of_stock >= 0", name="catalog_not_negative"),
        CheckConstraint(
            "revenue >= 0 AND purchases >= 0 AND margin >= 0", name="money_not_negative"
        ),
        Index("ix_analytics_account_daily_day", "day"),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    orders: Mapped[int] = _counter()
    draft_orders: Mapped[int] = _counter()
    sales: Mapped[int] = _counter()
    pending_positions: Mapped[int] = _counter()
    revenue: Mapped[Decimal] = _money()
    purchases: Mapped[Decimal] = _money()
    average_order: Mapped[Decimal] = _money()
    margin: Mapped[Decimal] = _money()
    catalog_products: Mapped[int] = _counter()
    out_of_stock: Mapped[int] = _counter()
    fresh_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_counts: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)
    top_stores: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    top_categories: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    top_products: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    top_brands: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    top_suppliers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    recent_orders: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    catalog_categories: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=EMPTY_LIST
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderFunnel(ModelBase):
    """One account's orders of a business day by their current status."""

    __tablename__ = "analytics_order_funnel"
    __table_args__ = (
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("count >= 0", name="count_not_negative"),
        CheckConstraint("amount >= 0", name="amount_not_negative"),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    status: Mapped[str] = mapped_column(Text, primary_key=True)
    count: Mapped[int] = _counter()
    amount: Mapped[Decimal] = _money()


class CatalogHealth(ModelBase):
    """One supplier's catalogue at the end of a business day."""

    __tablename__ = "analytics_catalog_health"
    __table_args__ = (
        CheckConstraint(
            "products >= 0 AND in_stock >= 0 AND out_of_stock >= 0 AND no_stock >= 0",
            name="counts_not_negative",
        ),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    products: Mapped[int] = _counter()
    in_stock: Mapped[int] = _counter()
    out_of_stock: Mapped[int] = _counter()
    no_stock: Mapped[int] = _counter()
    last_import_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EcosystemDaily(ModelBase):
    """The platform's derived numbers for one business day, with the day's top lists."""

    __tablename__ = "analytics_ecosystem_daily"
    __table_args__ = (
        CheckConstraint(
            "orders >= 0 AND stores >= 0 AND suppliers >= 0", name="counts_not_negative"
        ),
        CheckConstraint("amount >= 0 AND average_price >= 0", name="money_not_negative"),
        {"info": table_info(homes=(Home.EU,))},
    )

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    stores: Mapped[int] = _counter()
    suppliers: Mapped[int] = _counter()
    orders: Mapped[int] = _counter()
    units: Mapped[int] = _counter()
    amount: Mapped[Decimal] = _money()
    catalog_products: Mapped[int] = _counter()
    out_of_stock: Mapped[int] = _counter()
    attention: Mapped[int] = _counter()
    new_stores: Mapped[int] = _counter()
    active_stores: Mapped[int] = _counter()
    paused_stores: Mapped[int] = _counter()
    pending_stores: Mapped[int] = _counter()
    verified_suppliers: Mapped[int] = _counter()
    in_stock: Mapped[int] = _counter()
    no_stock: Mapped[int] = _counter()
    average_price: Mapped[Decimal] = _money()
    categories: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    status_rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    store_rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    supplier_rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    recent: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    attention_detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProjectionState(ModelBase):
    """The projection's own bookkeeping: pending days, the last rebuild and any drift."""

    __tablename__ = "analytics_projection_state"

    name: Mapped[str] = mapped_column(Text, primary_key=True)
    cursor: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, server_default="ok")
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


ANALYTICS_MODELS = (AccountDaily, OrderFunnel, CatalogHealth, EcosystemDaily, ProjectionState)
