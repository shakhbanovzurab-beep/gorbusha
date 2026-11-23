"""Account calendars, events, recurrence, attendees and external links (G8.5)."""

from typing import Any

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    runs_in,
)

revision: str = "e7f8a9b0c1d2"
down_revision: str | None = "d6e7f8a9b0c1"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLES = (
    "calendars",
    "calendar_events",
    "calendar_recurrences",
    "calendar_attendees",
    "calendar_external_links",
)


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the account calendar tables, their grants and isolation."""
    _calendars()
    _events()
    _recurrences()
    _attendees()
    _links()
    for table in TABLES:
        enable_company_isolation(table, "account_id")
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the calendar tables."""
    for table in reversed(TABLES):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
        op.drop_table(table)


def _calendars() -> None:
    table = "calendars"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("timezone", sa.Text(), server_default="UTC", nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        check(table, "length(name) BETWEEN 1 AND 120", "name_length"),
    )
    op.create_index("ix_calendars_account", table, ["account_id"])
    op.create_index(
        "uq_calendars_default",
        table,
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )


def _events() -> None:
    table = "calendar_events"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("calendar_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        moment("starts_at"),
        moment("ends_at", nullable=True),
        sa.Column("all_day", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("display", sa.Text(), server_default="auto", nullable=False),
        sa.Column("group_id", sa.Text(), nullable=True),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["calendar_id"],
            ["calendars.id"],
            name=op.f(f"fk_{table}_calendar_id_calendars"),
            ondelete="CASCADE",
        ),
        check(table, "length(title) BETWEEN 1 AND 200", "title_length"),
        check(table, "length(description) <= 10000", "description_length"),
        check(table, "ends_at IS NULL OR ends_at >= starts_at", "end_after_start"),
        check(table, "display IN ('auto', 'background')", "display_known"),
        check(table, "length(group_id) <= 120", "group_length"),
    )
    op.create_index("ix_calendar_events_account_time", table, ["account_id", "starts_at"])
    op.create_index("ix_calendar_events_calendar_time", table, ["calendar_id", "starts_at"])


def _recurrences() -> None:
    table = "calendar_recurrences"
    op.create_table(
        table,
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("frequency", sa.Text(), nullable=False),
        sa.Column("interval", sa.Integer(), server_default="1", nullable=False),
        moment("until", nullable=True),
        sa.Column("count", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("event_id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["calendar_events.id"],
            name=op.f(f"fk_{table}_event_id_calendar_events"),
            ondelete="CASCADE",
        ),
        check(table, "frequency IN ('daily', 'weekly', 'monthly', 'yearly')", "freq"),
        check(table, "interval >= 1", "interval_positive"),
    )


def _attendees() -> None:
    table = "calendar_attendees"
    op.create_table(
        table,
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("response", sa.Text(), server_default="needs_action", nullable=False),
        sa.PrimaryKeyConstraint("event_id", "user_id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["calendar_events.id"],
            name=op.f(f"fk_{table}_event_id_calendar_events"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("event_id", "user_id", name=op.f(f"uq_{table}_event_user")),
        check(
            table,
            "response IN ('accepted', 'declined', 'tentative', 'needs_action')",
            "response_known",
        ),
    )


def _links() -> None:
    table = "calendar_external_links"
    op.create_table(
        table,
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("event_id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["calendar_events.id"],
            name=op.f(f"fk_{table}_event_id_calendar_events"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("provider", "external_id", name=op.f(f"uq_{table}_provider_id")),
    )
