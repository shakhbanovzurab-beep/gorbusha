"""Identity's tables (identity plan §3.5; DATA_MAPPING §5.1).

`users` and `user_consents` hold the person's data; `directory_entries` holds nothing
personal: the address's HMAC, the account id, and its state (§6, nfr-4).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Text,
    Uuid,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, table_info
from gorbusha.core.i18n.locales import SUPPORTED_LANGUAGES

ACCOUNT_STATES = "'active', 'frozen', 'banned', 'deletion_scheduled', 'deleting', 'deleted'"
DIRECTORY_STATES = "'claimed', 'active', 'frozen', 'banned', 'deletion_scheduled', 'deleted'"
CONSENT_KINDS = "'personal_data', 'cross_border', 'marketing', 'improve_models', 'share_location'"
LANGUAGES = ", ".join(f"'{code}'" for code in SUPPORTED_LANGUAGES)


class User(ModelBase):
    """An account: who the person is and how they sign in."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"state IN ({ACCOUNT_STATES})", name="state_known"),
        CheckConstraint("length(email) BETWEEN 3 AND 254", name="email_length"),
        CheckConstraint("length(full_name) BETWEEN 1 AND 80", name="full_name_length"),
        CheckConstraint(
            "display_name IS NULL OR length(display_name) BETWEEN 1 AND 80",
            name="display_name_length",
        ),
        CheckConstraint("country IS NULL OR country ~ '^[A-Z]{2}$'", name="country_code"),
        CheckConstraint(f"language IN ({LANGUAGES})", name="language_known"),
        CheckConstraint("token_version >= 0", name="token_version_not_negative"),
        Index("uq_users_email", "email", unique=True),
        # Поиск оператора по имени: ILIKE '%…%' по триграммам (шаг 8b).
        Index(
            "ix_users_full_name_trgm",
            "full_name",
            postgresql_using="gin",
            postgresql_ops={"full_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_users_display_name_trgm",
            "display_name",
            postgresql_using="gin",
            postgresql_ops={"display_name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(Text)
    # Пусто у аккаунта только со входом через соцсеть.
    password_hash: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str | None] = mapped_column(Text)
    work_role: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text)
    timezone: Mapped[str | None] = mapped_column(Text)
    # Пояс следует за браузером, пока человек не выбрал его сам (ADR 0058).
    timezone_auto: Mapped[bool] = mapped_column(Boolean, server_default=true())
    avatar_key: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, server_default="active")
    token_version: Mapped[int] = mapped_column(Integer, server_default="0")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserConsent(ModelBase):
    """One change of one consent: the journal is append-only, the latest row is current."""

    __tablename__ = "user_consents"
    __table_args__ = (
        CheckConstraint(f"kind IN ({CONSENT_KINDS})", name="kind_known"),
        CheckConstraint("source IN ('registration', 'settings', 'migration')", name="source_known"),
        CheckConstraint(
            "user_agent IS NULL OR length(user_agent) <= 512", name="user_agent_length"
        ),
        Index("ix_user_consents_current", "user_id", "kind", "recorded_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    granted: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DirectoryEntry(ModelBase):
    """Which account an address belongs to, and its state (§6)."""

    __tablename__ = "directory_entries"
    __table_args__ = (
        CheckConstraint(f"state IN ({DIRECTORY_STATES})", name="state_known"),
        CheckConstraint("length(email_hmac) = 32", name="email_hmac_length"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("uq_directory_entries_user", "user_id", unique=True),
        Index(
            "ix_directory_entries_claimed", "updated_at", postgresql_where=text("state = 'claimed'")
        ),
        {"info": table_info()},
    )

    email_hmac: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    state: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


IDENTITY_MODELS = (User, UserConsent, DirectoryEntry)
