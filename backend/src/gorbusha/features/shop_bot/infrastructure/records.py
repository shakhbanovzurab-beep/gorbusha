"""The Telegram showcase: settings, customers, carts, requests and dialog state.

Every row belongs to a supplier or a store account. A customer is a Telegram person, not a
platform account; a request is recorded as a Telegram sale in the store's sales section.
The cart and the checkout state survive a process restart so a buyer never loses the basket.
"""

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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

CART_STATES = "'open', 'ordered'"
ORDER_STATES = "'new', 'confirmed', 'packed', 'shipped', 'done', 'cancelled'"
SESSION_STATES = (
    "'browse', 'name', 'username', 'phone', 'address', 'confirm', 'ai', "
    "'profile_name', 'profile_username', 'profile_phone', 'profile_address'"
)


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class ShopSettings(ModelBase):
    """One account's storefront: whether it is open and what the buyer sees."""

    __tablename__ = "shop_bot_settings"
    __table_args__ = (
        CheckConstraint("length(title) <= 120", name="title_length"),
        CheckConstraint("length(description) <= 2000", name="description_length"),
        CheckConstraint("length(contact_phone) <= 32", name="phone_length"),
        CheckConstraint("length(payment_terms) <= 1000", name="payment_length"),
        CheckConstraint("length(delivery_terms) <= 1000", name="delivery_length"),
        CheckConstraint(
            "manager_username IS NULL OR length(manager_username) <= 32",
            name="manager_username_length",
        ),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    title: Mapped[str] = mapped_column(Text, server_default="")
    description: Mapped[str] = mapped_column(Text, server_default="")
    # Колонка оставлена для отката прежнего образа; новая логика читает manager_username.
    manager_chat_id: Mapped[str | None] = mapped_column(Text)
    manager_username: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str] = mapped_column(Text, server_default="")
    payment_terms: Mapped[str] = mapped_column(Text, server_default="")
    delivery_terms: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ShopCustomer(ModelBase):
    """A Telegram person who has spoken to this account's showcase."""

    __tablename__ = "shop_customers"
    __table_args__ = (
        UniqueConstraint("account_id", "telegram_user_id", name="uq_shop_customers_person"),
        CheckConstraint("length(first_name) <= 120", name="first_name_length"),
        CheckConstraint("length(username) <= 64", name="username_length"),
        CheckConstraint("length(name) <= 120", name="name_length"),
        CheckConstraint("length(address) <= 500", name="address_length"),
        Index("ix_shop_customers_account", "account_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger)
    username: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str] = mapped_column(Text, server_default="")
    last_name: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text, server_default="")
    phone: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str] = mapped_column(Text, server_default="")
    ai_consent_at: Mapped[datetime | None] = moment(nullable=True)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ShopCart(ModelBase):
    """One open basket of one customer in one account."""

    __tablename__ = "shop_carts"
    __table_args__ = (
        CheckConstraint(f"status IN ({CART_STATES})", name="status_known"),
        Index(
            "uq_shop_carts_open",
            "customer_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_shop_carts_account", "account_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("shop_customers.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(Text, server_default="open")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ShopCartItem(ModelBase):
    """One sellable line of a basket, snapshotted from the storefront."""

    __tablename__ = "shop_cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "ref", name="uq_shop_cart_items_ref"),
        CheckConstraint("quantity BETWEEN 1 AND 9999", name="quantity_range"),
        CheckConstraint("price >= 0", name="price_not_negative"),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        Index("ix_shop_cart_items_cart", "cart_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    cart_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("shop_carts.id", ondelete="CASCADE"))
    account_id: Mapped[UUID] = mapped_column(Uuid)
    ref: Mapped[str] = mapped_column(Text)
    sku: Mapped[str] = mapped_column(Text, server_default="")
    name: Mapped[str] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    quantity: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ShopOrder(ModelBase):
    """A request a buyer submitted; the manager confirms it outside the platform."""

    __tablename__ = "shop_orders"
    __table_args__ = (
        CheckConstraint(f"status IN ({ORDER_STATES})", name="status_known"),
        UniqueConstraint("number", name="uq_shop_orders_number"),
        CheckConstraint("total >= 0", name="total_not_negative"),
        CheckConstraint("length(bot_username) <= 64", name="bot_username_length"),
        CheckConstraint("length(customer_username) <= 64", name="customer_username_length"),
        Index("ix_shop_orders_account_status", "account_id", "status", "created_at"),
        Index("ix_shop_orders_customer", "customer_id", "created_at"),
        Index(
            "uq_shop_orders_platform_order",
            "platform_order_id",
            unique=True,
            postgresql_where=text("platform_order_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    number: Mapped[str] = mapped_column(Text)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("shop_customers.id", ondelete="CASCADE")
    )
    # Legacy link to an old purchase-order mirror; new requests never fill it.
    platform_order_id: Mapped[UUID | None] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(Text, server_default="new")
    customer_name: Mapped[str] = mapped_column(Text)
    customer_username: Mapped[str] = mapped_column(Text, server_default="")
    phone: Mapped[str] = mapped_column(Text)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger)
    bot_username: Mapped[str] = mapped_column(Text, server_default="")
    address: Mapped[str] = mapped_column(Text, server_default="")
    comment: Mapped[str] = mapped_column(Text, server_default="")
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ShopOrderItem(ModelBase):
    """One line of a submitted request, snapshotted at checkout."""

    __tablename__ = "shop_order_items"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 9999", name="quantity_range"),
        CheckConstraint("price >= 0", name="price_not_negative"),
        CheckConstraint("cost >= 0", name="cost_not_negative"),
        Index("ix_shop_order_items_order", "order_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("shop_orders.id", ondelete="CASCADE"))
    account_id: Mapped[UUID] = mapped_column(Uuid)
    sku: Mapped[str] = mapped_column(Text, server_default="")
    name: Mapped[str] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    quantity: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    created_at: Mapped[datetime] = moment(default_now=True)


class ShopSession(ModelBase):
    """The checkout step of one Telegram person in one account."""

    __tablename__ = "shop_sessions"
    __table_args__ = (
        CheckConstraint(f"state IN ({SESSION_STATES})", name="state_known"),
        CheckConstraint("length(payload::text) <= 8000", name="payload_length"),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    state: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = moment(default_now=True)


class ShopFavorite(ModelBase):
    """One good a buyer kept for later; a snapshot so a vanished product still shows."""

    __tablename__ = "shop_favorites"
    __table_args__ = (
        UniqueConstraint("customer_id", "ref", name="uq_shop_favorites_customer_ref"),
        CheckConstraint("length(ref) BETWEEN 1 AND 120", name="ck_shop_favorites_ref"),
        CheckConstraint("length(name) BETWEEN 1 AND 300", name="ck_shop_favorites_name"),
        CheckConstraint("price >= 0", name="ck_shop_favorites_price"),
        CheckConstraint("length(currency) = 3", name="ck_shop_favorites_currency"),
        Index("ix_shop_favorites_account", "account_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("shop_customers.id", ondelete="CASCADE")
    )
    ref: Mapped[str] = mapped_column(Text)
    sku: Mapped[str] = mapped_column(Text, server_default="")
    name: Mapped[str] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    created_at: Mapped[datetime] = moment(default_now=True)


SHOP_BOT_MODELS = (
    ShopSettings,
    ShopCustomer,
    ShopCart,
    ShopCartItem,
    ShopOrder,
    ShopOrderItem,
    ShopSession,
    ShopFavorite,
)
