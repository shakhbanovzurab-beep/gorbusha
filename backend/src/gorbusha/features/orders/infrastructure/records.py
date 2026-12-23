"""Orders, drafts, their items, events and reservations (G2.1)."""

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
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

STATUSES = "'sent', 'processing', 'packed', 'shipped', 'delivered', 'cancelled'"
SOURCES = "'cabinet', 'api'"
DRAFT_STATUSES = "'open', 'sending', 'split'"
DELIVERY = "'pickup', 'courier', 'transport'"
PAYMENT = "'pending', 'paid'"
ACTOR_SIDES = "'store', 'supplier', 'system'"
RESERVATION_STATES = "'held', 'consumed', 'released'"


def org_id() -> Mapped[UUID]:
    """The store account of the row; G0.2b renames the column, not the API."""
    return mapped_column(Uuid)


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    """A timestamp with a time zone, optionally defaulting to now."""
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class OrderDraft(ModelBase):
    """A store's editable multi-supplier basket."""

    __tablename__ = "order_drafts"
    __table_args__ = (
        CheckConstraint(f"status IN ({DRAFT_STATUSES})", name="status_known"),
        CheckConstraint(f"delivery IN ({DELIVERY})", name="delivery_known"),
        CheckConstraint(f"payment IN ({PAYMENT})", name="payment_known"),
        CheckConstraint("length(comment) <= 2000", name="comment_length"),
        Index("ix_order_drafts_org_status", "org_id", "status"),
        Index(
            "uq_order_drafts_open",
            "org_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    user_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    delivery: Mapped[str] = mapped_column(Text, server_default="courier")
    payment: Mapped[str] = mapped_column(Text, server_default="pending")
    comment: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class OrderDraftItem(ModelBase):
    """One product of one supplier, from one country when it is named, inside a draft."""

    __tablename__ = "order_draft_items"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 9999", name="quantity_range"),
        CheckConstraint("price >= 0", name="price_not_negative"),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        CheckConstraint("length(supplier_name) BETWEEN 0 AND 120", name="supplier_name_length"),
        CheckConstraint("length(country) <= 2", name="country_length"),
        UniqueConstraint(
            "draft_id",
            "supplier_org_id",
            "product_id",
            "country",
            name="uq_order_draft_items_line",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    draft_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("order_drafts.id", ondelete="CASCADE"))
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_name: Mapped[str] = mapped_column(Text, server_default="")
    product_id: Mapped[UUID] = mapped_column(Uuid)
    # Код страны, из которой заказан товар; пусто — поставщик её не назвал, NULL — не указана.
    country: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    sku: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class Order(ModelBase):
    """One store's purchase order to one supplier."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint(f"source IN ({SOURCES})", name="source_known"),
        CheckConstraint(f"payment IN ({PAYMENT})", name="payment_known"),
        CheckConstraint(f"delivery IN ({DELIVERY})", name="delivery_known"),
        CheckConstraint("length(comment) <= 2000", name="comment_length"),
        CheckConstraint("length(store_name) BETWEEN 1 AND 120", name="store_name_length"),
        CheckConstraint("length(store_profile) <= 300", name="store_profile_length"),
        CheckConstraint("length(store_address) <= 300", name="store_address_length"),
        CheckConstraint("length(store_telegram) <= 64", name="store_telegram_length"),
        CheckConstraint("length(supplier_name) BETWEEN 1 AND 120", name="supplier_name_length"),
        UniqueConstraint("number", name="uq_orders_number"),
        Index("ix_orders_org_status", "org_id", "status", "created_at"),
        Index("ix_orders_supplier_status", "supplier_org_id", "status", "created_at"),
        Index("ix_orders_draft", "draft_id"),
        Index(
            "uq_orders_api_idempotency",
            "org_id",
            "api_idempotency_key",
            unique=True,
            postgresql_where=text("api_idempotency_key IS NOT NULL"),
        ),
        Index(
            "ix_orders_number_trgm",
            "number",
            postgresql_using="gin",
            postgresql_ops={"number": "gin_trgm_ops"},
        ),
        Index(
            "ix_orders_store_name_trgm",
            "store_name",
            postgresql_using="gin",
            postgresql_ops={"store_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_orders_supplier_name_trgm",
            "supplier_name",
            postgresql_using="gin",
            postgresql_ops={"supplier_name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    number: Mapped[str] = mapped_column(Text)
    draft_id: Mapped[UUID | None] = mapped_column(Uuid)
    org_id: Mapped[UUID] = org_id()
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    store_name: Mapped[str] = mapped_column(Text)
    store_city: Mapped[str] = mapped_column(Text, server_default="")
    store_contact: Mapped[str] = mapped_column(Text, server_default="")
    store_phone: Mapped[str] = mapped_column(Text, server_default="")
    store_profile: Mapped[str] = mapped_column(Text, server_default="")
    store_address: Mapped[str] = mapped_column(Text, server_default="")
    store_telegram: Mapped[str] = mapped_column(Text, server_default="")
    supplier_name: Mapped[str] = mapped_column(Text)
    supplier_city: Mapped[str] = mapped_column(Text, server_default="")
    supplier_contact: Mapped[str] = mapped_column(Text, server_default="")
    supplier_phone: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(Text, server_default="sent")
    source: Mapped[str] = mapped_column(Text, server_default="cabinet")
    api_idempotency_key: Mapped[str | None] = mapped_column(Text)
    api_idempotency_hash: Mapped[str | None] = mapped_column(Text)
    payment: Mapped[str] = mapped_column(Text, server_default="pending")
    delivery: Mapped[str] = mapped_column(Text, server_default="courier")
    comment: Mapped[str] = mapped_column(Text, server_default="")
    expected_at: Mapped[datetime | None] = moment(nullable=True)
    store_deleted_at: Mapped[datetime | None] = moment(nullable=True)
    supplier_deleted_at: Mapped[datetime | None] = moment(nullable=True)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class OrderItem(ModelBase):
    """One snapshotted line of an order."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 9999", name="quantity_range"),
        CheckConstraint("price >= 0", name="price_not_negative"),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        CheckConstraint("length(country) <= 2", name="country_length"),
        Index("ix_order_items_order", "order_id"),
        Index("ix_order_items_org_product", "org_id", "product_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("orders.id", ondelete="CASCADE"))
    org_id: Mapped[UUID] = org_id()
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    product_id: Mapped[UUID] = mapped_column(Uuid)
    # Код страны, из которой заказан товар; пусто — поставщик её не назвал, NULL — не указана.
    country: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    sku: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # The supplier's purchase price when the order was sent; zero for orders written earlier.
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    created_at: Mapped[datetime] = moment(default_now=True)


class OrderEvent(ModelBase):
    """One status change or creation of an order."""

    __tablename__ = "order_events"
    __table_args__ = (
        CheckConstraint(f"from_status IS NULL OR from_status IN ({STATUSES})", name="from_known"),
        CheckConstraint(f"to_status IN ({STATUSES})", name="to_known"),
        CheckConstraint(f"actor_side IN ({ACTOR_SIDES})", name="actor_side_known"),
        CheckConstraint("length(note) <= 1000", name="note_length"),
        Index("ix_order_events_order", "order_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("orders.id", ondelete="CASCADE"))
    org_id: Mapped[UUID] = org_id()
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str] = mapped_column(Text)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    actor_side: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = moment(default_now=True)


class OrderReservation(ModelBase):
    """The stock a sent order holds until it is delivered or cancelled."""

    __tablename__ = "order_reservations"
    __table_args__ = (
        CheckConstraint("length(country) <= 2", name="country_length"),
        UniqueConstraint(
            "order_id",
            "product_id",
            "country",
            name="uq_order_reservations_order_product",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("quantity BETWEEN 1 AND 9999", name="quantity_range"),
        CheckConstraint(f"state IN ({RESERVATION_STATES})", name="state_known"),
        Index(
            "ix_order_reservations_held",
            "supplier_org_id",
            "product_id",
            "state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("orders.id", ondelete="CASCADE"))
    org_id: Mapped[UUID] = org_id()
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    product_id: Mapped[UUID] = mapped_column(Uuid)
    # Код страны, из которой заказан товар; пусто — поставщик её не назвал, NULL — не указана.
    country: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(Text, server_default="held")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


ORDERS_MODELS = (OrderDraft, OrderDraftItem, Order, OrderItem, OrderEvent, OrderReservation)
