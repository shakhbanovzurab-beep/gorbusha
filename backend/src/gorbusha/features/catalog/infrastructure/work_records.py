"""What a supplier keeps beside the catalogue: views, exports, automation and its runs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase
from gorbusha.features.catalog.infrastructure.columns import moment, org_id

EXPORT_STATES = "'queued', 'running', 'ready', 'failed'"
EXPORT_FORMATS = "'csv', 'xlsx', 'md'"
EXPORT_SCOPES = "'all', 'filtered', 'selected'"


class CatalogView(ModelBase):
    """A saved catalogue filter and order, personal to one member."""

    __tablename__ = "catalog_views"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        UniqueConstraint("org_id", "user_id", "name", name="uq_catalog_views_org_user_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    user_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    sort: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    system: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class CatalogExport(ModelBase):
    """A server-built catalogue file: its request, its object and its state."""

    __tablename__ = "catalog_exports"
    __table_args__ = (
        CheckConstraint(f"state IN ({EXPORT_STATES})", name="state_known"),
        CheckConstraint(f"format IN ({EXPORT_FORMATS})", name="format_known"),
        CheckConstraint(f"scope IN ({EXPORT_SCOPES})", name="scope_known"),
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="size_not_negative"),
        Index("ix_catalog_exports_org_user", "org_id", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    user_id: Mapped[UUID] = mapped_column(Uuid)
    state: Mapped[str] = mapped_column(Text, server_default="queued")
    format: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text, server_default="all")
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    keys: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    fields: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    object_key: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)
    finished_at: Mapped[datetime | None] = moment(nullable=True)
    expires_at: Mapped[datetime | None] = moment(nullable=True)


class CatalogAutomation(ModelBase):
    """An account's manual recalculation settings and notifications."""

    __tablename__ = "catalog_automation"
    __table_args__ = (
        CheckConstraint("threshold BETWEEN 0 AND 100", name="threshold_range"),
        CheckConstraint("length(schedule) <= 32", name="schedule_length"),
    )

    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    auto_update: Mapped[bool] = mapped_column(Boolean, server_default=false())
    schedule: Mapped[str] = mapped_column(Text, server_default="off")
    recalc: Mapped[bool] = mapped_column(Boolean, server_default=true())
    new_items: Mapped[bool] = mapped_column(Boolean, server_default=true())
    notify: Mapped[bool] = mapped_column(Boolean, server_default=false())
    threshold: Mapped[int] = mapped_column(Integer, server_default="0")
    notify_new_vendors: Mapped[bool] = mapped_column(Boolean, server_default=false())
    updated_at: Mapped[datetime] = moment(default_now=True)


class CatalogRun(ModelBase):
    """One manual recalculation and how it ended."""

    __tablename__ = "catalog_runs"
    __table_args__ = (
        CheckConstraint("length(action) BETWEEN 1 AND 32", name="action_length"),
        CheckConstraint("detail IS NULL OR length(detail) <= 500", name="detail_length"),
        Index("ix_catalog_runs_org_at", "org_id", "at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    at: Mapped[datetime] = moment(default_now=True)
    action: Mapped[str] = mapped_column(Text, server_default="recalculate")
    ok: Mapped[bool] = mapped_column(Boolean, server_default=true())
    detail: Mapped[str | None] = mapped_column(Text)
