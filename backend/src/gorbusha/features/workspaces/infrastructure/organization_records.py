"""Workspaces, memberships, teams and projects (workspaces plan §3.4; revision `c41d7e9a2b85`).

Every table lives in the workspace's home and carries company isolation; a membership
references the person's global user id without a foreign key across slices (§5).
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

ROLES = "'owner', 'admin', 'member', 'guest'"
REMOVAL_REASONS = "'removed_by_admin', 'left', 'account_erased', 'workspace_deleted'"
TEAM_COLORS = "'blue', 'green', 'amber', 'violet', 'rose', 'sky'"
KINDS = "'supplier', 'store'"
STATUSES = "'pending', 'active', 'paused', 'frozen'"
JOB_TITLES = "'head', 'sales'"
DIRECTORY_STATUSES = "'verified', 'new'"


def org_reference() -> Mapped[UUID]:
    """The company of a row; deleting the workspace removes it."""
    return mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))


def member_reference(ondelete: str) -> Mapped[UUID | None]:
    """An optional membership a row names."""
    return mapped_column(Uuid, ForeignKey("memberships.id", ondelete=ondelete))


class Organization(ModelBase):
    """A workspace: its name, slug, state and sharing defaults; seats are billing's."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 60", name="name_length"),
        CheckConstraint(
            "slug ~ '^[^-/[:space:]]([^/[:space:]]{0,38}[^-/[:space:]])?$'", name="slug_form"
        ),
        CheckConstraint("slug <> 'new'", name="slug_not_reserved"),
        CheckConstraint(f"kind IN ({KINDS})", name="kind_known"),
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("length(legal_name) BETWEEN 0 AND 200", name="legal_name_length"),
        CheckConstraint("length(inn) IN (0, 10, 12)", name="inn_length"),
        CheckConstraint("length(kpp) = 0 OR length(kpp) = 9", name="kpp_length"),
        CheckConstraint("length(ogrn) = 0 OR length(ogrn) IN (13, 15)", name="ogrn_length"),
        CheckConstraint("length(city) <= 120", name="city_length"),
        CheckConstraint("length(address) <= 300", name="address_length"),
        CheckConstraint("length(contact_name) <= 120", name="contact_name_length"),
        CheckConstraint("length(phone) <= 40", name="phone_length"),
        CheckConstraint("length(email) <= 254", name="email_length"),
        CheckConstraint(
            "state IN ('active', 'suspended', 'deletion_scheduled')", name="state_known"
        ),
        CheckConstraint(
            "sharing_default IN ('private', 'participants', 'workspace')",
            name="sharing_default_known",
        ),
        CheckConstraint(
            "(state = 'suspended') = (suspended_at IS NOT NULL)", name="suspended_when_suspended"
        ),
        CheckConstraint(
            "suspension_reason IS NULL OR length(suspension_reason) BETWEEN 3 AND 300",
            name="suspension_reason_length",
        ),
        CheckConstraint(
            "(state = 'deletion_scheduled') = (erase_at IS NOT NULL)",
            name="erase_at_when_scheduled",
        ),
        CheckConstraint(
            "join_domain IS NULL OR length(join_domain) BETWEEN 3 AND 253",
            name="join_domain_length",
        ),
        Index("uq_organizations_slug", "slug", unique=True),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    slug: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text, server_default="supplier")
    status: Mapped[str] = mapped_column(Text, server_default="active")
    legal_name: Mapped[str] = mapped_column(Text, server_default="")
    inn: Mapped[str] = mapped_column(Text, server_default="")
    kpp: Mapped[str] = mapped_column(Text, server_default="")
    ogrn: Mapped[str] = mapped_column(Text, server_default="")
    city: Mapped[str] = mapped_column(Text, server_default="")
    address: Mapped[str] = mapped_column(Text, server_default="")
    contact_name: Mapped[str] = mapped_column(Text, server_default="")
    avatar_key: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str] = mapped_column(Text, server_default="")
    email: Mapped[str] = mapped_column(Text, server_default="")
    since: Mapped[date | None] = mapped_column(Date)
    plan_id: Mapped[UUID | None] = mapped_column(Uuid)
    state: Mapped[str] = mapped_column(Text, server_default="active")
    sharing_default: Mapped[str] = mapped_column(Text, server_default="participants")
    share_transcripts: Mapped[bool] = mapped_column(Boolean, server_default=false())
    members_can_invite: Mapped[bool] = mapped_column(Boolean, server_default=true())
    sharing_reviewed: Mapped[bool] = mapped_column(Boolean, server_default=false())
    join_domain: Mapped[str | None] = mapped_column(Text)
    # Выключенные рабочие инструменты; пустой объект — все включены (ADR 0083).
    tool_modules: Mapped[dict[str, bool]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    suspension_reason: Mapped[str | None] = mapped_column(Text)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erase_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Согласие компании как оператора данных (nfr-14): пусто до первого договора (ADR 0053 п. 6).
    operator_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Membership(ModelBase):
    """A person in a workspace with a role; kept as `removed` after it ends (§8.1)."""

    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint(f"role IN ({ROLES})", name="role_known"),
        CheckConstraint(f"job_title IN ({JOB_TITLES})", name="job_title_known"),
        CheckConstraint(
            "permissions IS NULL OR permissions <@ ARRAY"
            "['cabinet', 'prices', 'orders', 'billing', 'team']::text[]",
            name="permissions_known",
        ),
        CheckConstraint("state IN ('active', 'hidden', 'removed')", name="state_known"),
        CheckConstraint(
            f"removal_reason IS NULL OR removal_reason IN ({REMOVAL_REASONS})",
            name="removal_reason_known",
        ),
        CheckConstraint(
            "(state = 'removed') = (removed_at IS NOT NULL AND removal_reason IS NOT NULL)",
            name="removed_when_removed",
        ),
        CheckConstraint("title IS NULL OR length(title) BETWEEN 1 AND 80", name="title_length"),
        Index("uq_memberships_org_user", "org_id", "user_id", unique=True),
        Index("ix_memberships_active_user", "user_id", postgresql_where=text("state = 'active'")),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_reference()
    user_id: Mapped[UUID] = mapped_column(Uuid)
    role: Mapped[str] = mapped_column(Text)
    job_title: Mapped[str] = mapped_column(Text, server_default="sales")
    # Права сверх должности: NULL — по должности, иначе ровно этот набор.
    permissions: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    is_owner: Mapped[bool] = mapped_column(
        Boolean, Computed("role = 'owner'::text", persisted=True)
    )
    state: Mapped[str] = mapped_column(Text, server_default="active")
    title: Mapped[str | None] = mapped_column(Text)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removal_reason: Mapped[str | None] = mapped_column(Text)
    # Раз в день при открытии пространства (план §3.6, поток 8).
    last_active_on: Mapped[date | None] = mapped_column(Date)
    # Время последнего применённого события аккаунта: старое событие не перекрывает новое.
    account_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Team(ModelBase):
    """A group of members; a private team shows only to its members and admins."""

    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 40", name="name_length"),
        CheckConstraint("length(description) <= 140", name="description_length"),
        CheckConstraint(f"color IN ({TEAM_COLORS})", name="color_known"),
        Index("ix_teams_org_id", "org_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_reference()
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default="")
    color: Mapped[str] = mapped_column(Text)
    private: Mapped[bool] = mapped_column(Boolean, server_default=false())
    lead_membership_id: Mapped[UUID | None] = member_reference("SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeamMember(ModelBase):
    """A member of a team; the company column lets row-level security guard it."""

    __tablename__ = "team_members"
    __table_args__ = (Index("ix_team_members_membership_id", "membership_id"),)

    team_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    membership_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("memberships.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[UUID] = org_reference()


class SupplierProfile(ModelBase):
    """The public profile of a supplier account; a store has no row here."""

    __tablename__ = "supplier_profiles"
    __table_args__ = (
        CheckConstraint("length(specialization) <= 120", name="specialization_length"),
        CheckConstraint("length(description) <= 1000", name="description_length"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("delivery_days BETWEEN 0 AND 365", name="delivery_days_range"),
        CheckConstraint("min_order >= 0", name="min_order_non_negative"),
        CheckConstraint(
            f"directory_status IN ({DIRECTORY_STATUSES})", name="directory_status_known"
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    specialization: Mapped[str] = mapped_column(Text, server_default="")
    description: Mapped[str] = mapped_column(Text, server_default="")
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1), server_default="0")
    delivery_days: Mapped[int] = mapped_column(Integer, server_default="0")
    min_order: Mapped[int] = mapped_column(Integer, server_default="0")
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'::text[]"))
    directory_status: Mapped[str] = mapped_column(Text, server_default="new")


class StoreProfile(ModelBase):
    """The public profile of a store account; a supplier has no row here."""

    __tablename__ = "store_profiles"
    __table_args__ = (
        CheckConstraint("length(profile) <= 300", name="profile_length"),
        CheckConstraint("length(telegram_username) <= 64", name="telegram_username_length"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    profile: Mapped[str] = mapped_column(Text, server_default="")
    telegram_username: Mapped[str] = mapped_column(Text, server_default="")


class Project(ModelBase):
    """The shared context of a piece of work: its meetings, tasks, decisions and files."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 60", name="name_length"),
        CheckConstraint("length(description) <= 400", name="description_length"),
        CheckConstraint(
            "status IN ('planned', 'active', 'paused', 'completed')", name="status_known"
        ),
        Index("ix_projects_org_id", "org_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_reference()
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(Text, server_default="planned")
    lead_membership_id: Mapped[UUID | None] = member_reference("SET NULL")
    team_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("teams.id", ondelete="SET NULL"))
    target_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
