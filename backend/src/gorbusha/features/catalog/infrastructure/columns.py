"""The columns every catalogue table shares: the account and a moment in time."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column


def org_id() -> Mapped[UUID]:
    """The account of a row. G0.2b renames the column, not the API."""
    return mapped_column(Uuid)


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    """A timestamp with a time zone, optionally defaulting to now."""
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )
