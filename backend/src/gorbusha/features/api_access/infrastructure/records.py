"""Keys, request logs, webhook endpoints and deliveries, Telegram connections (G5.1).

Every row belongs to a supplier or a store account and is company-isolated. The key's digest
is the only form of its secret stored; webhook and Telegram secrets are Fernet ciphertexts.
Request logs are monthly partitions kept for four months; the other rows stay until the
account deletes them or disconnects the integration.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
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
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.crypto.sealed_columns import RowOwner, sealed_column
from gorbusha.core.db.model_base import ModelBase
from gorbusha.core.db.partitions.policy import monthly_partition_range

STATUSES = "'active', 'revoked', 'expired'"
ENVIRONMENTS = "'live', 'test'"
DELIVERY_STATES = "'pending', 'delivered', 'failed'"
TELEGRAM_STATES = "'active', 'paused', 'disconnected'"
TELEGRAM_MODES = "'webhook', 'polling'"
# Владелец строк — аккаунт: по этому столбцу их охраняет политика компании.
ACCOUNT_ROWS = RowOwner(org="account_id")


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class ApiKeyRecord(ModelBase):
    """One external key of one account."""

    __tablename__ = "api_keys"
    __table_args__ = (
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint(f"environment IN ({ENVIRONMENTS})", name="environment_known"),
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("length(prefix) BETWEEN 1 AND 64", name="prefix_length"),
        CheckConstraint("length(secret_hash) = 64", name="hash_length"),
        CheckConstraint("rate_limit_per_minute > 0", name="rate_positive"),
        CheckConstraint("request_count >= 0", name="count_not_negative"),
        UniqueConstraint("prefix", name="uq_api_keys_prefix"),
        Index("ix_api_keys_account_status", "account_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    prefix: Mapped[str] = mapped_column(Text)
    secret_hash: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(Text, server_default="live")
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'::text[]"))
    status: Mapped[str] = mapped_column(Text, server_default="active")
    created_by: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = moment(default_now=True)
    last_used_at: Mapped[datetime | None] = moment(nullable=True)
    expires_at: Mapped[datetime | None] = moment(nullable=True)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, server_default=text("60"))
    request_count: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))


class ApiIdempotencyRecord(ModelBase):
    """The answer of one open write, replayed for the same account and key."""

    __tablename__ = "api_idempotency"
    __table_args__ = (
        CheckConstraint("length(key) BETWEEN 1 AND 128", name="key_length"),
        CheckConstraint("length(path) BETWEEN 1 AND 512", name="path_length"),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    path: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str | None] = mapped_column(Text)
    status: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = moment(default_now=True)


class ApiRequestLogRecord(ModelBase):
    """One external call, partitioned by month and kept for four months."""

    __tablename__ = "api_request_logs"
    __table_args__ = (
        CheckConstraint("duration_ms >= 0", name="duration_not_negative"),
        CheckConstraint("status BETWEEN 100 AND 599", name="status_range"),
        Index("ix_api_request_logs_account_time", "account_id", "at"),
        Index("ix_api_request_logs_key_time", "key_id", "at"),
        {"postgresql_partition_by": monthly_partition_range("at")},
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, server_default=func.now()
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    key_id: Mapped[UUID | None] = mapped_column(Uuid)
    key_name: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(Text)
    status: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(Text)


class WebhookEndpointRecord(ModelBase):
    """A receiver of this account's events."""

    __tablename__ = "webhook_endpoints"
    __table_args__ = (
        CheckConstraint("length(url) BETWEEN 1 AND 2048", name="url_length"),
        CheckConstraint("length(description) <= 300", name="description_length"),
        CheckConstraint("length(secret_prefix) <= 64", name="secret_prefix_length"),
        CheckConstraint("failure_count >= 0", name="failure_not_negative"),
        Index("ix_webhook_endpoints_account", "account_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    url: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default="")
    events: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'::text[]"))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    secret_ciphertext: Mapped[bytes] = sealed_column(ACCOUNT_ROWS)
    secret_prefix: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)
    last_delivery_at: Mapped[datetime | None] = moment(nullable=True)
    failure_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class WebhookDeliveryRecord(ModelBase):
    """One attempt series to deliver one event to one endpoint."""

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        CheckConstraint(f"status IN ({DELIVERY_STATES})", name="status_known"),
        CheckConstraint("attempts BETWEEN 0 AND 10", name="attempts_range"),
        CheckConstraint(
            "response_status IS NULL OR response_status BETWEEN 100 AND 599",
            name="response_status_range",
        ),
        CheckConstraint("duration_ms >= 0", name="duration_not_negative"),
        UniqueConstraint("endpoint_id", "event_id", name="uq_webhook_deliveries_event"),
        Index("ix_webhook_deliveries_account_time", "account_id", "at"),
        Index(
            "ix_webhook_deliveries_due",
            "next_attempt_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    endpoint_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("webhook_endpoints.id", ondelete="CASCADE")
    )
    event_id: Mapped[UUID | None] = mapped_column(Uuid)
    event: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    at: Mapped[datetime] = moment(default_now=True)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    response_status: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = moment(nullable=True)
    error: Mapped[str | None] = mapped_column(Text)


class TelegramConnectionRecord(ModelBase):
    """An account's bot, its encrypted token and the chat it talks to."""

    __tablename__ = "telegram_connections"
    __table_args__ = (
        CheckConstraint(f"status IN ({TELEGRAM_STATES})", name="status_known"),
        CheckConstraint(f"mode IN ({TELEGRAM_MODES})", name="mode_known"),
        CheckConstraint("length(bot_username) <= 64", name="username_length"),
        CheckConstraint("length(token_prefix) <= 64", name="token_prefix_length"),
        CheckConstraint("length(webhook_secret_prefix) <= 64", name="secret_prefix_length"),
        CheckConstraint("length(chat_id) <= 64", name="chat_length"),
        CheckConstraint("last_update_id >= 0", name="update_not_negative"),
    )

    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    status: Mapped[str] = mapped_column(Text, server_default="disconnected")
    bot_username: Mapped[str | None] = mapped_column(Text)
    token_ciphertext: Mapped[bytes | None] = sealed_column(ACCOUNT_ROWS)
    token_prefix: Mapped[str | None] = mapped_column(Text)
    webhook_secret_ciphertext: Mapped[bytes | None] = sealed_column(ACCOUNT_ROWS)
    webhook_secret_prefix: Mapped[str | None] = mapped_column(Text)
    chat_id: Mapped[str | None] = mapped_column(Text)
    events: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'::text[]"))
    mode: Mapped[str] = mapped_column(Text, server_default="webhook")
    created_by: Mapped[UUID | None] = mapped_column(Uuid)
    last_update_at: Mapped[datetime | None] = moment(nullable=True)
    last_update_id: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


API_ACCESS_MODELS = (
    ApiKeyRecord,
    ApiIdempotencyRecord,
    ApiRequestLogRecord,
    WebhookEndpointRecord,
    WebhookDeliveryRecord,
    TelegramConnectionRecord,
)
