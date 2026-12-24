"""The account's mailbox: its address, encrypted password and transport endpoints."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.crypto.sealed_columns import RowOwner, sealed_column
from gorbusha.core.db.model_base import ModelBase

STATUSES = "'provisioning', 'ready', 'failed', 'disabled'"


class Mailbox(ModelBase):
    """One mailbox of an account, connected to the platform's IMAP and SMTP."""

    __tablename__ = "mailboxes"
    __table_args__ = (
        CheckConstraint("length(address) BETWEEN 3 AND 254", name="address_length"),
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("length(local_part) BETWEEN 1 AND 40", name="local_part_length"),
        CheckConstraint("imap_port BETWEEN 1 AND 65535", name="imap_port_range"),
        CheckConstraint("smtp_port BETWEEN 1 AND 65535", name="smtp_port_range"),
        UniqueConstraint("org_id", name="uq_mailboxes_org"),
        UniqueConstraint("address", name="uq_mailboxes_address"),
        Index("ix_mailboxes_status", "status", postgresql_where=text("status <> 'ready'")),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    created_by: Mapped[UUID] = mapped_column(Uuid)
    provider: Mapped[str] = mapped_column(Text, server_default="timeweb")
    address: Mapped[str] = mapped_column(Text)
    local_part: Mapped[str] = mapped_column(Text)
    password_ciphertext: Mapped[bytes] = sealed_column(RowOwner(org="org_id"))
    status: Mapped[str] = mapped_column(Text, server_default="provisioning")
    imap_host: Mapped[str] = mapped_column(Text)
    imap_port: Mapped[int] = mapped_column(Integer)
    smtp_host: Mapped[str] = mapped_column(Text)
    smtp_port: Mapped[int] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
