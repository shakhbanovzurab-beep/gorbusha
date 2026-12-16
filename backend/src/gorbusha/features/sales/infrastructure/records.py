"""A store's consumer sales (G3.1)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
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

STATUSES = "'paid', 'pending', 'refunded'"
CHANNELS = "'telegram', 'site', 'retail', 'api', 'manual'"


def org_id() -> Mapped[UUID]:
    """The store account; G0.2b renames the column, not the API."""
    return mapped_column(Uuid)


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class Sale(ModelBase):
    """One consumer sale of a store."""

    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint(f"channel IN ({CHANNELS})", name="channel_known"),
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("length(number) BETWEEN 1 AND 32", name="number_length"),
        CheckConstraint(
            "external_id IS NULL OR length(external_id) <= 120", name="external_length"
        ),
        CheckConstraint(
            "idempotency_key IS NULL OR length(idempotency_key) <= 128", name="key_length"
        ),
        CheckConstraint("request_hash IS NULL OR length(request_hash) = 64", name="hash_length"),
        CheckConstraint("length(customer) <= 200", name="customer_length"),
        CheckConstraint(
            "customer_phone IS NULL OR length(customer_phone) <= 32", name="customer_phone_length"
        ),
        CheckConstraint(
            "customer_username IS NULL OR length(customer_username) <= 64",
            name="customer_username_length",
        ),
        CheckConstraint(
            "customer_address IS NULL OR length(customer_address) <= 500",
            name="customer_address_length",
        ),
        CheckConstraint("bot_username IS NULL OR length(bot_username) <= 64", name="bot_length"),
        CheckConstraint("manager IS NULL OR length(manager) <= 120", name="manager_length"),
        CheckConstraint(
            "status_reason IS NULL OR length(status_reason) <= 300", name="status_reason_length"
        ),
        CheckConstraint("total >= 0 AND cost >= 0", name="money_not_negative"),
        UniqueConstraint("number", name="uq_sales_number"),
        UniqueConstraint("org_id", "external_id", name="uq_sales_org_external"),
        UniqueConstraint("org_id", "idempotency_key", name="uq_sales_org_idempotency"),
        Index("ix_sales_org_time", "org_id", "occurred_at", "id"),
        Index("ix_sales_org_channel", "org_id", "channel", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    number: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    request_hash: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="paid")
    status_reason: Mapped[str | None] = mapped_column(Text)
    customer: Mapped[str] = mapped_column(Text, server_default="")
    customer_phone: Mapped[str | None] = mapped_column(Text)
    customer_username: Mapped[str | None] = mapped_column(Text)
    customer_address: Mapped[str | None] = mapped_column(Text)
    bot_username: Mapped[str | None] = mapped_column(Text)
    manager: Mapped[str | None] = mapped_column(Text)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    margin: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    occurred_at: Mapped[datetime] = moment(default_now=True)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class SaleItem(ModelBase):
    """One line of a sale."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 9999", name="quantity_range"),
        CheckConstraint("price >= 0 AND cost >= 0", name="money_not_negative"),
        CheckConstraint("length(sku) <= 120", name="sku_length"),
        CheckConstraint("length(name) BETWEEN 1 AND 300", name="name_length"),
        Index("ix_sale_items_sale", "sale_id"),
        Index("ix_sale_items_org_sku", "org_id", "sku"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sale_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("sales.id", ondelete="CASCADE"))
    org_id: Mapped[UUID] = org_id()
    sku: Mapped[str] = mapped_column(Text, server_default="")
    name: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    created_at: Mapped[datetime] = moment(default_now=True)


SALES_MODELS = (Sale, SaleItem)
