"""The `invoice_links` table: one row per shared invoice snapshot."""

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

SUBJECTS: Final = "'order', 'sale'"


class InvoiceLinkRecord(ModelBase):
    """A token's hash, whose account made it and where the PDF snapshot lies."""

    __tablename__ = "invoice_links"
    __table_args__ = (
        CheckConstraint("length(token_hash) = 64", name="token_hash_length"),
        CheckConstraint(f"subject IN ({SUBJECTS})", name="subject_known"),
        CheckConstraint("length(filename) BETWEEN 1 AND 255", name="filename_length"),
        CheckConstraint("expires_at > created_at", name="expires_after_creation"),
        UniqueConstraint("token_hash", name="uq_invoice_links_token_hash"),
        Index("ix_invoice_links_expires_at", "expires_at"),
        Index("ix_invoice_links_org", "org_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid)
    created_by: Mapped[UUID] = mapped_column(Uuid)
    subject: Mapped[str] = mapped_column(Text)
    subject_id: Mapped[UUID] = mapped_column(Uuid)
    token_hash: Mapped[str] = mapped_column(Text)
    object_key: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


INVOICE_MODELS: Final = (InvoiceLinkRecord,)
