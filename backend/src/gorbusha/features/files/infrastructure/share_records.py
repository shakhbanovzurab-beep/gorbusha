"""Public share links of personal files (2026-12-09)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase


class FileShareRecord(ModelBase):
    """A token and an optional password that open one personal file."""

    __tablename__ = "file_share_links"
    __table_args__ = (
        CheckConstraint("length(token_hash) = 64", name="token_hash_length"),
        CheckConstraint(
            "password_hash IS NULL OR length(password_hash) BETWEEN 1 AND 255",
            name="password_hash_length",
        ),
        UniqueConstraint("token_hash", name="uq_file_share_links_token_hash"),
        Index("ix_file_share_links_file", "file_id"),
        Index("ix_file_share_links_user", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    file_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("storage_files.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
