"""Acquirer payments: the registration invoice and its provider state (EU home)."""

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, table_info
from gorbusha.core.kernel.homes import Home

STATUSES: Final = "'pending', 'paid', 'failed', 'refunded'"
PROVIDERS: Final = "'tbank'"


class PaymentRecord(ModelBase):
    """One attempt to pay a subscription; the provider's order id is the join key."""

    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint(f"provider IN ({PROVIDERS})", name="provider_known"),
        CheckConstraint("amount_minor > 0", name="amount_positive"),
        CheckConstraint("length(currency) = 3", name="currency_length"),
        CheckConstraint("length(order_id) BETWEEN 1 AND 64", name="order_id_length"),
        UniqueConstraint("order_id", name="uq_payment_transactions_order"),
        Index("ix_payment_transactions_account", "account_id", "created_at"),
        {"info": table_info(homes=(Home.EU,))},
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    home: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(Text, server_default="tbank")
    order_id: Mapped[str] = mapped_column(Text)
    payment_id: Mapped[str | None] = mapped_column(Text)
    payment_url: Mapped[str | None] = mapped_column(Text)
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(Text, server_default="RUB")
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    description: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
