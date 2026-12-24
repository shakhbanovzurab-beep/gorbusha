"""Push subscriptions, notification switches and the durable delivery queue."""

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.crypto.sealed_columns import RowOwner, sealed_column
from gorbusha.core.db.model_base import ModelBase

CATEGORIES = "'messages', 'calls', 'orders', 'support', 'announcements'"
STATUSES = "'queued', 'sending', 'sent', 'failed', 'expired'"
REASONS = "'gone', 'invalid', 'disabled'"
CODE = "~ '^[a-z0-9_.:-]{1,64}$'"


class PushSubscriptionRecord(ModelBase):
    """One browser push subscription; the endpoint credentials are sealed."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (
        CheckConstraint(
            "char_length(endpoint_host) BETWEEN 1 AND 255", name="endpoint_host_length"
        ),
        CheckConstraint("char_length(device_name) <= 80", name="device_name_length"),
        CheckConstraint("octet_length(secret_sealed) > 0", name="secret_present"),
        CheckConstraint("failure_count >= 0", name="failure_count_non_negative"),
        CheckConstraint(
            f"disabled_reason IS NULL OR disabled_reason IN ({REASONS})", name="reason_known"
        ),
        CheckConstraint("(disabled_at IS NULL) = (disabled_reason IS NULL)", name="reason_matches"),
        CheckConstraint("char_length(endpoint_hash) = 64", name="endpoint_hash_length"),
        UniqueConstraint("endpoint_hash", name="uq_push_subscriptions_endpoint_hash"),
        Index("ix_push_subscriptions_user", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    endpoint_hash: Mapped[str] = mapped_column(Text)
    endpoint_host: Mapped[str] = mapped_column(Text)
    device_name: Mapped[str] = mapped_column(Text, server_default="")
    secret_sealed: Mapped[bytes] = sealed_column(RowOwner(user="user_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_count: Mapped[int] = mapped_column(Integer, server_default="0")
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disabled_reason: Mapped[str | None] = mapped_column(Text)


class NotificationPreferenceRecord(ModelBase):
    """A person's switches; a missing row reads as every switch on."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    messages: Mapped[bool] = mapped_column(Boolean, server_default=true())
    calls: Mapped[bool] = mapped_column(Boolean, server_default=true())
    orders: Mapped[bool] = mapped_column(Boolean, server_default=true())
    support: Mapped[bool] = mapped_column(Boolean, server_default=true())
    announcements: Mapped[bool] = mapped_column(Boolean, server_default=true())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PushDeliveryRecord(ModelBase):
    """One push waiting to be sent, being sent, or finished."""

    __tablename__ = "push_deliveries"
    __table_args__ = (
        CheckConstraint(f"category IN ({CATEGORIES})", name="category_known"),
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("length(title) BETWEEN 1 AND 80", name="title_length"),
        CheckConstraint("length(body) BETWEEN 1 AND 500", name="body_length"),
        CheckConstraint("length(url) BETWEEN 1 AND 512", name="url_length"),
        CheckConstraint("length(tag) <= 128", name="tag_length"),
        CheckConstraint(
            "dedupe_key IS NULL OR length(dedupe_key) BETWEEN 1 AND 128", name="dedupe_length"
        ),
        CheckConstraint("attempts >= 0", name="attempts_not_negative"),
        CheckConstraint(
            f"last_error_code IS NULL OR last_error_code {CODE}", name="error_code_form"
        ),
        CheckConstraint(
            "(status IN ('sent', 'failed', 'expired')) = (finished_at IS NOT NULL)",
            name="finished",
        ),
        CheckConstraint(
            "(status = 'sending') = (sending_until IS NOT NULL)", name="sending_leased"
        ),
        Index(
            "ix_push_deliveries_due",
            "run_at",
            "id",
            postgresql_where=text("status IN ('queued', 'sending')"),
        ),
        Index("ix_push_deliveries_user", "user_id", "created_at"),
        Index(
            "uq_push_deliveries_dedupe",
            "subscription_id",
            "dedupe_key",
            unique=True,
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    subscription_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("push_subscriptions.id", ondelete="CASCADE")
    )
    category: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    tag: Mapped[str] = mapped_column(Text, server_default="")
    dedupe_key: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # После этого времени push бесполезен: вызов уже не звонит. NULL — не устаревает.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sending_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[int | None] = mapped_column(Integer)
    last_error_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


NOTIFICATION_MODELS: Final = (
    PushSubscriptionRecord,
    NotificationPreferenceRecord,
    PushDeliveryRecord,
)
