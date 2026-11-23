"""Whiteboards and their scenes (G8.13)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase


class Whiteboard(ModelBase):
    """A board of a person or of the account's members."""

    __tablename__ = "whiteboards"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 120", name="title_length"),
        Index(
            "ix_whiteboards_org",
            "org_id",
            postgresql_where=text("org_id IS NOT NULL"),
        ),
        Index("ix_whiteboards_user", "user_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    org_id: Mapped[UUID | None] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Scene(ModelBase):
    """One board's elements and images, at the version its editors share."""

    __tablename__ = "whiteboard_scenes"
    __table_args__ = (
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint("jsonb_array_length(elements) <= 20000", name="elements_count"),
        CheckConstraint("pg_column_size(elements) <= 4194304", name="elements_size"),
        CheckConstraint("pg_column_size(files) <= 8388608", name="files_size"),
        Index("ix_whiteboard_scenes_org", "org_id"),
    )

    whiteboard_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("whiteboards.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid)
    org_id: Mapped[UUID | None] = mapped_column(Uuid)
    version: Mapped[int] = mapped_column(BigInteger, server_default="0")
    elements: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    files: Mapped[dict[str, object]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    updated_by: Mapped[UUID | None] = mapped_column(Uuid)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
